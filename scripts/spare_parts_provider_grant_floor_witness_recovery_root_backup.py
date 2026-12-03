#!/usr/bin/env python3
"""OTR-signed SQLite Recovery Root backup and read-only restore verifier.

This is a local reference tool. It creates a SQLite online-backup snapshot and
an offline-OTR-signed manifest. It does not encrypt data, provide WORM storage,
or perform a restore. Restore verification requires an independently supplied
OTR pin, manifest digest, predecessor digest, and exact namespace high-waters.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from scripts.spare_parts_provider_grant_floor_witness_recovery_root import (
    _APPLICATION_ID,
    _ROOT_DOMAIN,
    _ROOT_FORMAT,
    _SCHEMA_VERSION,
    _ZERO,
    SQLiteWitnessRecoveryRoot,
    _sha256 as _root_record_sha256,
)

_MANIFEST_FORMAT = "cnc-recovery-root-backup-manifest-v1"
_MANIFEST_DOMAIN = b"cnc-recovery-root-backup-manifest-digest-v1\x00"
_OTR_SIGNATURE_DOMAIN = b"cnc-recovery-root-backup-otr-signature-v1\x00"
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_HEX_RE = re.compile(r"[0-9a-f]{64}\Z")
_PACKAGE_FILES = frozenset({"manifest.json", "root.sqlite3"})
_TRIGGER_NAMES = frozenset({
    "root_records_no_update",
    "root_records_no_delete",
    "root_config_no_update",
    "root_config_no_delete",
})


class RecoveryRootBackupError(Exception):
    """Backup package or restore verification failed closed."""


@dataclass(frozen=True)
class RecoveryRootNamespaceHead:
    witness_id: str
    namespace_id: str
    root_sequence: int
    root_record_digest: str
    witness_sequence: int
    witness_record_digest: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "witness_id": self.witness_id,
            "namespace_id": self.namespace_id,
            "root_sequence": self.root_sequence,
            "root_record_digest": self.root_record_digest,
            "witness_sequence": self.witness_sequence,
            "witness_record_digest": self.witness_record_digest,
        }


@dataclass(frozen=True)
class RecoveryRootBackupVerificationReport:
    backup_id: str
    manifest_digest: str
    previous_manifest_digest: str
    root_id: str
    root_signing_key_id: str
    root_public_key_sha256: str
    snapshot_sha256: str
    namespace_heads: tuple[RecoveryRootNamespaceHead, ...]
    read_only: bool = True
    restore_performed: bool = False
    encryption_verified: bool = False
    worm_verified: bool = False


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise RecoveryRootBackupError(f"{field.upper()}_INVALID")
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _HEX_RE.fullmatch(value):
        raise RecoveryRootBackupError(f"{field.upper()}_INVALID")
    return value


def _canonical(value: Mapping[str, Any]) -> bytes:
    try:
        return rfc8785.dumps(dict(value))
    except (TypeError, ValueError) as exc:
        raise RecoveryRootBackupError("CANONICAL_JSON_ENCODING_FAILED") from exc


def _fsync_directory(path: Path) -> None:
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _sqlite_uri_read_only(path: Path, *, immutable: bool = False) -> str:
    uri = path.resolve().as_uri() + "?mode=ro"
    return uri + "&immutable=1" if immutable else uri


def _inspect_root_database(path: Path) -> tuple[
    str, str, str, tuple[RecoveryRootNamespaceHead, ...], int, int
]:
    """Verify SQLite integrity, pinned config, all signed chains and every head."""
    if not path.is_file() or path.is_symlink():
        raise RecoveryRootBackupError("SNAPSHOT_FILE_INVALID")
    try:
        connection = sqlite3.connect(
            _sqlite_uri_read_only(path, immutable=True), uri=True, timeout=5.0
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only=ON")
        integrity = connection.execute("PRAGMA integrity_check").fetchone()
        if integrity is None or integrity[0] != "ok":
            raise RecoveryRootBackupError("SQLITE_INTEGRITY_CHECK_FAILED")
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise RecoveryRootBackupError("SQLITE_FOREIGN_KEY_CHECK_FAILED")
        application_id = int(connection.execute("PRAGMA application_id").fetchone()[0])
        schema_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if application_id != _APPLICATION_ID or schema_version != _SCHEMA_VERSION:
            raise RecoveryRootBackupError("ROOT_SCHEMA_OR_APPLICATION_ID_INVALID")

        table_names = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        if table_names != {"root_config", "root_heads", "root_records"}:
            raise RecoveryRootBackupError("ROOT_TABLE_SET_INVALID")
        trigger_names = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger'"
            ).fetchall()
        }
        if not _TRIGGER_NAMES.issubset(trigger_names):
            raise RecoveryRootBackupError("ROOT_APPEND_ONLY_TRIGGER_SET_INVALID")

        config = connection.execute(
            "SELECT * FROM root_config WHERE singleton=1"
        ).fetchone()
        if config is None:
            raise RecoveryRootBackupError("ROOT_CONFIG_MISSING")
        root_id = _identity(config["root_id"], "root_id")
        root_key_id = _identity(config["signing_key_id"], "root_signing_key_id")
        public_key = bytes(config["public_key"])
        public_key_sha256 = hashlib.sha256(public_key).hexdigest()
        if (
            len(public_key) != 32
            or config["public_key_sha256"] != public_key_sha256
            or int(config["schema_version"]) != _SCHEMA_VERSION
        ):
            raise RecoveryRootBackupError("ROOT_CONFIG_PUBLIC_KEY_OR_SCHEMA_INVALID")
        verifier = Ed25519PublicKey.from_public_bytes(public_key)

        heads_rows = connection.execute(
            "SELECT * FROM root_heads ORDER BY witness_id,namespace_id"
        ).fetchall()
        heads: list[RecoveryRootNamespaceHead] = []
        head_keys: set[tuple[str, str]] = set()
        for head_row in heads_rows:
            witness_id = _identity(head_row["witness_id"], "witness_id")
            namespace_id = _identity(head_row["namespace_id"], "namespace_id")
            key = (witness_id, namespace_id)
            if key in head_keys:
                raise RecoveryRootBackupError("DUPLICATE_NAMESPACE_HEAD")
            head_keys.add(key)
            records = connection.execute(
                "SELECT * FROM root_records WHERE witness_id=? AND namespace_id=? "
                "ORDER BY root_sequence",
                key,
            ).fetchall()
            root_sequence = 0
            witness_sequence = 0
            root_digest = _ZERO
            witness_digest = _ZERO
            for item in records:
                root_sequence += 1
                raw = bytes(item["record_json"])
                try:
                    record = json.loads(raw.decode("utf-8"))
                    if not isinstance(record, dict) or _canonical(record) != raw:
                        raise ValueError("noncanonical body")
                    required = {
                        "format", "root_id", "witness_id", "namespace_id",
                        "root_sequence", "witness_sequence",
                        "witness_record_digest", "witness_previous_record_digest",
                        "previous_root_record_digest", "request_id",
                    }
                    if set(record) != required or record["format"] != _ROOT_FORMAT:
                        raise ValueError("record shape or format invalid")
                    if (
                        record["root_id"] != root_id
                        or record["witness_id"] != witness_id
                        or record["namespace_id"] != namespace_id
                        or record["root_sequence"] != root_sequence
                        or record["witness_sequence"] != witness_sequence + 1
                        or record["previous_root_record_digest"] != root_digest
                        or record["witness_previous_record_digest"] != witness_digest
                        or int(item["root_sequence"]) != root_sequence
                        or item["request_id"] != record["request_id"]
                    ):
                        raise ValueError("record chain continuity invalid")
                    _digest(record["witness_record_digest"], "witness_record_digest")
                    verifier.verify(bytes(item["signature"]), _ROOT_DOMAIN + raw)
                    calculated_root_digest = _root_record_sha256(raw)
                    expected_request_digest = SQLiteWitnessRecoveryRoot._request_digest(
                        int(record["witness_sequence"]),
                        record["witness_record_digest"],
                        root_sequence - 1,
                        record["previous_root_record_digest"],
                    )
                    if (
                        item["root_record_digest"] != calculated_root_digest
                        or item["request_digest"] != expected_request_digest
                    ):
                        raise ValueError("record digest or idempotency index invalid")
                except (
                    UnicodeError, json.JSONDecodeError, ValueError, TypeError,
                    KeyError, InvalidSignature,
                ) as exc:
                    raise RecoveryRootBackupError(
                        "ROOT_RECORD_CHAIN_OR_SIGNATURE_INVALID"
                    ) from exc
                root_digest = calculated_root_digest
                witness_sequence += 1
                witness_digest = record["witness_record_digest"]

            stored_root_sequence = int(head_row["root_sequence"])
            stored_witness_sequence = int(head_row["witness_sequence"])
            if (
                stored_root_sequence != root_sequence
                or stored_witness_sequence != witness_sequence
                or head_row["root_record_digest"] != root_digest
                or head_row["witness_record_digest"] != witness_digest
                or (
                    root_sequence == 0
                    and (
                        witness_sequence != 0
                        or root_digest != _ZERO
                        or witness_digest != _ZERO
                    )
                )
            ):
                raise RecoveryRootBackupError("ROOT_HEAD_DOES_NOT_MATCH_SIGNED_CHAIN")
            heads.append(RecoveryRootNamespaceHead(
                witness_id=witness_id,
                namespace_id=namespace_id,
                root_sequence=root_sequence,
                root_record_digest=root_digest,
                witness_sequence=witness_sequence,
                witness_record_digest=witness_digest,
            ))

        orphan_count = int(connection.execute(
            "SELECT COUNT(*) FROM root_records AS r LEFT JOIN root_heads AS h "
            "ON h.witness_id=r.witness_id AND h.namespace_id=r.namespace_id "
            "WHERE h.witness_id IS NULL"
        ).fetchone()[0])
        if orphan_count:
            raise RecoveryRootBackupError("ROOT_ORPHAN_RECORDS")
        if not heads:
            raise RecoveryRootBackupError("ROOT_HAS_NO_EXPLICITLY_BOOTSTRAPPED_NAMESPACE")
        return (
            root_id, root_key_id, public_key_sha256, tuple(heads),
            schema_version, application_id,
        )
    except RecoveryRootBackupError:
        raise
    except (sqlite3.Error, OSError, ValueError, TypeError) as exc:
        raise RecoveryRootBackupError("ROOT_DATABASE_READ_OR_SCHEMA_FAILED") from exc
    finally:
        try:
            connection.close()
        except (UnboundLocalError, sqlite3.Error):
            pass


def _copy_sqlite_snapshot(source: Path, destination: Path) -> None:
    source_connection = None
    destination_connection = None
    try:
        source_connection = sqlite3.connect(
            _sqlite_uri_read_only(source), uri=True, timeout=15.0
        )
        source_connection.execute("PRAGMA query_only=ON")
        destination_connection = sqlite3.connect(str(destination), timeout=15.0)
        source_connection.backup(destination_connection, pages=256, sleep=0.01)
        destination_connection.commit()
        checkpoint = destination_connection.execute(
            "PRAGMA wal_checkpoint(TRUNCATE)"
        ).fetchone()
        if checkpoint is not None and int(checkpoint[0]) != 0:
            raise RecoveryRootBackupError("SNAPSHOT_WAL_CHECKPOINT_FAILED")
        journal_mode = destination_connection.execute(
            "PRAGMA journal_mode=DELETE"
        ).fetchone()
        if journal_mode is None or str(journal_mode[0]).lower() != "delete":
            raise RecoveryRootBackupError("SNAPSHOT_DELETE_JOURNAL_REQUIRED")
        destination_connection.commit()
        destination_connection.close()
        destination_connection = None
        source_connection.close()
        source_connection = None
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(destination) + suffix)
            if sidecar.exists():
                sidecar.unlink()
        with destination.open("r+b") as stream:
            os.fsync(stream.fileno())
        os.chmod(destination, 0o600)
    except (sqlite3.Error, OSError) as exc:
        raise RecoveryRootBackupError("SQLITE_ONLINE_BACKUP_FAILED") from exc
    finally:
        if destination_connection is not None:
            destination_connection.close()
        if source_connection is not None:
            source_connection.close()


def create_recovery_root_backup(
    source_database: str | Path,
    destination_directory: str | Path,
    *,
    root_id: str,
    root_signing_key_id: str,
    root_public_key_sha256: str,
    otr_key_id: str,
    otr_signing_key: Ed25519PrivateKey,
    backup_id: str,
    previous_manifest_digest: str = _ZERO,
    created_at_utc_claim: str | None = None,
    encryption_key_id: str | None = None,
) -> dict[str, Any]:
    """Create an atomic snapshot package signed by a separately supplied OTR key.

    The OTR signing key must be obtained through an independent offline approval
    process. This function cannot prove that custody or approval happened.
    """
    source_input = Path(source_database).expanduser()
    destination_input = Path(destination_directory).expanduser()
    if source_input.is_symlink() or destination_input.is_symlink():
        raise RecoveryRootBackupError("SOURCE_OR_DESTINATION_SYMLINK_REJECTED")
    source = source_input.resolve()
    destination = destination_input.resolve()
    if not source.is_file():
        raise RecoveryRootBackupError("SOURCE_DATABASE_INVALID")
    if destination.exists():
        raise RecoveryRootBackupError("DESTINATION_ALREADY_EXISTS")
    root_id = _identity(root_id, "root_id")
    root_signing_key_id = _identity(root_signing_key_id, "root_signing_key_id")
    root_public_key_sha256 = _digest(root_public_key_sha256, "root_public_key_sha256")
    otr_key_id = _identity(otr_key_id, "otr_key_id")
    backup_id = _identity(backup_id, "backup_id")
    previous_manifest_digest = _digest(
        previous_manifest_digest, "previous_manifest_digest"
    )
    if not isinstance(otr_signing_key, Ed25519PrivateKey):
        raise RecoveryRootBackupError("INDEPENDENT_OTR_ED25519_SIGNER_REQUIRED")
    if created_at_utc_claim is not None and (
        not isinstance(created_at_utc_claim, str) or len(created_at_utc_claim) > 64
    ):
        raise RecoveryRootBackupError("CREATED_AT_CLAIM_INVALID")
    if encryption_key_id is not None:
        encryption_key_id = _identity(encryption_key_id, "encryption_key_id")

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_directory = Path(tempfile.mkdtemp(
        prefix=".recovery-root-backup-", dir=destination.parent
    ))
    try:
        snapshot_path = temporary_directory / "root.sqlite3"
        _copy_sqlite_snapshot(source, snapshot_path)
        (
            actual_root_id, actual_root_key_id, actual_root_key_sha256,
            namespace_heads, schema_version, application_id,
        ) = _inspect_root_database(snapshot_path)
        if (
            actual_root_id != root_id
            or actual_root_key_id != root_signing_key_id
            or actual_root_key_sha256 != root_public_key_sha256
        ):
            raise RecoveryRootBackupError("SOURCE_ROOT_IDENTITY_OR_KEY_PIN_MISMATCH")

        snapshot_bytes = snapshot_path.stat().st_size
        snapshot_sha256 = hashlib.sha256(snapshot_path.read_bytes()).hexdigest()
        otr_public_key = otr_signing_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        if hashlib.sha256(otr_public_key).hexdigest() == actual_root_key_sha256:
            raise RecoveryRootBackupError("OTR_SIGNER_MUST_BE_INDEPENDENT_OF_ROOT_SIGNER")
        body = {
            "format": _MANIFEST_FORMAT,
            "backup_id": backup_id,
            "previous_manifest_digest": previous_manifest_digest,
            "root_id": actual_root_id,
            "root_signing_key_id": actual_root_key_id,
            "root_public_key_sha256": actual_root_key_sha256,
            "otr_key_id": otr_key_id,
            "otr_public_key_sha256": hashlib.sha256(otr_public_key).hexdigest(),
            "schema_version": schema_version,
            "application_id": application_id,
            "snapshot_consistency": "SQLITE_ONLINE_BACKUP_API",
            "snapshot_file": "root.sqlite3",
            "snapshot_bytes": snapshot_bytes,
            "snapshot_sha256": snapshot_sha256,
            "namespace_heads": [head.to_dict() for head in namespace_heads],
            "created_at_utc_claim": created_at_utc_claim,
            "created_at_claim_trust": "OPERATOR_CLAIM_ONLY_NOT_TRUSTED_TIME",
            "encryption_status": "NOT_ENCRYPTED_BY_THIS_REFERENCE_TOOL",
            "encryption_key_id": encryption_key_id,
            "worm_status": "NOT_PROVEN_BY_THIS_REFERENCE_TOOL",
        }
        manifest_digest = hashlib.sha256(
            _MANIFEST_DOMAIN + _canonical(body)
        ).hexdigest()
        signature = otr_signing_key.sign(
            _OTR_SIGNATURE_DOMAIN + bytes.fromhex(manifest_digest)
        )
        envelope = {
            "body": body,
            "manifest_digest": manifest_digest,
            "signature_base64": base64.b64encode(signature).decode("ascii"),
        }
        manifest_path = temporary_directory / "manifest.json"
        with manifest_path.open("xb") as stream:
            stream.write(_canonical(envelope))
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(manifest_path, 0o600)
        _fsync_directory(temporary_directory)
        os.replace(temporary_directory, destination)
        _fsync_directory(destination.parent)
        return envelope
    except Exception:
        shutil.rmtree(temporary_directory, ignore_errors=True)
        raise


def verify_recovery_root_backup(
    backup_directory: str | Path,
    *,
    expected_root_id: str,
    expected_root_signing_key_id: str,
    expected_root_public_key_sha256: str,
    expected_otr_key_id: str,
    expected_otr_public_key: bytes,
    expected_manifest_digest: str,
    expected_previous_manifest_digest: str,
    expected_namespace_heads: Sequence[Mapping[str, Any]],
) -> RecoveryRootBackupVerificationReport:
    """Verify backup bytes/signatures/high-waters without writing or restoring.

    All expected pins and floors must come from an independent OTR control
    plane, not from the package being verified.
    """
    directory_input = Path(backup_directory).expanduser()
    if directory_input.is_symlink():
        raise RecoveryRootBackupError("BACKUP_DIRECTORY_SYMLINK_REJECTED")
    directory = directory_input.resolve()
    if not directory.is_dir():
        raise RecoveryRootBackupError("BACKUP_DIRECTORY_INVALID")
    if {item.name for item in directory.iterdir()} != _PACKAGE_FILES:
        raise RecoveryRootBackupError("BACKUP_PACKAGE_FILE_SET_INVALID")
    manifest_path = directory / "manifest.json"
    snapshot_path = directory / "root.sqlite3"
    if manifest_path.is_symlink() or snapshot_path.is_symlink():
        raise RecoveryRootBackupError("BACKUP_PACKAGE_SYMLINK_REJECTED")
    try:
        raw_manifest = manifest_path.read_bytes()
        envelope = json.loads(raw_manifest.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RecoveryRootBackupError("MANIFEST_READ_OR_PARSE_FAILED") from exc
    if not isinstance(envelope, dict) or _canonical(envelope) != raw_manifest:
        raise RecoveryRootBackupError("MANIFEST_NOT_CANONICAL")
    if set(envelope) != {"body", "manifest_digest", "signature_base64"}:
        raise RecoveryRootBackupError("MANIFEST_ENVELOPE_FIELDS_INVALID")
    body = envelope["body"]
    if not isinstance(body, dict):
        raise RecoveryRootBackupError("MANIFEST_BODY_INVALID")
    expected_body_fields = {
        "format", "backup_id", "previous_manifest_digest", "root_id",
        "root_signing_key_id", "root_public_key_sha256", "otr_key_id",
        "otr_public_key_sha256", "schema_version", "application_id",
        "snapshot_consistency", "snapshot_file", "snapshot_bytes",
        "snapshot_sha256", "namespace_heads", "created_at_utc_claim",
        "created_at_claim_trust", "encryption_status", "encryption_key_id",
        "worm_status",
    }
    if set(body) != expected_body_fields or body["format"] != _MANIFEST_FORMAT:
        raise RecoveryRootBackupError("MANIFEST_BODY_FIELDS_OR_FORMAT_INVALID")

    manifest_digest = _digest(envelope["manifest_digest"], "manifest_digest")
    calculated_manifest_digest = hashlib.sha256(
        _MANIFEST_DOMAIN + _canonical(body)
    ).hexdigest()
    if manifest_digest != calculated_manifest_digest:
        raise RecoveryRootBackupError("MANIFEST_DIGEST_MISMATCH")
    expected_manifest_digest = _digest(
        expected_manifest_digest, "expected_manifest_digest"
    )
    if manifest_digest != expected_manifest_digest:
        raise RecoveryRootBackupError("OTR_APPROVED_MANIFEST_DIGEST_MISMATCH")
    expected_previous_manifest_digest = _digest(
        expected_previous_manifest_digest, "expected_previous_manifest_digest"
    )
    if body["previous_manifest_digest"] != expected_previous_manifest_digest:
        raise RecoveryRootBackupError("MANIFEST_PREDECESSOR_MISMATCH")

    expected_root_id = _identity(expected_root_id, "expected_root_id")
    expected_root_signing_key_id = _identity(
        expected_root_signing_key_id, "expected_root_signing_key_id"
    )
    expected_root_public_key_sha256 = _digest(
        expected_root_public_key_sha256, "expected_root_public_key_sha256"
    )
    expected_otr_key_id = _identity(expected_otr_key_id, "expected_otr_key_id")
    if (
        body["root_id"] != expected_root_id
        or body["root_signing_key_id"] != expected_root_signing_key_id
        or body["root_public_key_sha256"] != expected_root_public_key_sha256
        or body["otr_key_id"] != expected_otr_key_id
    ):
        raise RecoveryRootBackupError("OUT_OF_BAND_IDENTITY_PIN_MISMATCH")
    if not isinstance(expected_otr_public_key, bytes) or len(expected_otr_public_key) != 32:
        raise RecoveryRootBackupError("OUT_OF_BAND_OTR_PUBLIC_KEY_INVALID")
    otr_fingerprint = hashlib.sha256(expected_otr_public_key).hexdigest()
    if body["otr_public_key_sha256"] != otr_fingerprint:
        raise RecoveryRootBackupError("OUT_OF_BAND_OTR_KEY_FINGERPRINT_MISMATCH")
    if otr_fingerprint == expected_root_public_key_sha256:
        raise RecoveryRootBackupError("OTR_SIGNER_MUST_BE_INDEPENDENT_OF_ROOT_SIGNER")
    signature_text = envelope["signature_base64"]
    if not isinstance(signature_text, str):
        raise RecoveryRootBackupError("OTR_SIGNATURE_ENCODING_INVALID")
    try:
        signature = base64.b64decode(signature_text, validate=True)
        if base64.b64encode(signature).decode("ascii") != signature_text:
            raise ValueError("noncanonical base64")
        Ed25519PublicKey.from_public_bytes(expected_otr_public_key).verify(
            signature, _OTR_SIGNATURE_DOMAIN + bytes.fromhex(manifest_digest)
        )
    except (ValueError, InvalidSignature) as exc:
        raise RecoveryRootBackupError("OTR_SIGNATURE_INVALID") from exc

    if (
        body["snapshot_consistency"] != "SQLITE_ONLINE_BACKUP_API"
        or body["snapshot_file"] != "root.sqlite3"
        or body["created_at_claim_trust"] != "OPERATOR_CLAIM_ONLY_NOT_TRUSTED_TIME"
        or body["encryption_status"] != "NOT_ENCRYPTED_BY_THIS_REFERENCE_TOOL"
        or body["worm_status"] != "NOT_PROVEN_BY_THIS_REFERENCE_TOOL"
        or body["schema_version"] != _SCHEMA_VERSION
        or body["application_id"] != _APPLICATION_ID
    ):
        raise RecoveryRootBackupError("MANIFEST_CAPABILITY_OR_SCHEMA_CLAIM_INVALID")
    try:
        snapshot_bytes = snapshot_path.read_bytes()
    except OSError as exc:
        raise RecoveryRootBackupError("SNAPSHOT_READ_FAILED") from exc
    snapshot_sha256 = hashlib.sha256(snapshot_bytes).hexdigest()
    if (
        not isinstance(body["snapshot_bytes"], int)
        or isinstance(body["snapshot_bytes"], bool)
        or body["snapshot_bytes"] != len(snapshot_bytes)
        or body["snapshot_sha256"] != snapshot_sha256
    ):
        raise RecoveryRootBackupError("SNAPSHOT_SIZE_OR_DIGEST_MISMATCH")

    (
        actual_root_id, actual_root_key_id, actual_root_key_sha256,
        actual_heads, schema_version, application_id,
    ) = _inspect_root_database(snapshot_path)
    if (
        actual_root_id != expected_root_id
        or actual_root_key_id != expected_root_signing_key_id
        or actual_root_key_sha256 != expected_root_public_key_sha256
        or schema_version != body["schema_version"]
        or application_id != body["application_id"]
    ):
        raise RecoveryRootBackupError("SNAPSHOT_ROOT_IDENTITY_OR_SCHEMA_MISMATCH")

    manifest_heads = body["namespace_heads"]
    if not isinstance(manifest_heads, list):
        raise RecoveryRootBackupError("MANIFEST_NAMESPACE_HEADS_INVALID")
    computed_heads = [head.to_dict() for head in actual_heads]
    if _canonical({"heads": manifest_heads}) != _canonical({"heads": computed_heads}):
        raise RecoveryRootBackupError("MANIFEST_NAMESPACE_HEADS_DO_NOT_MATCH_SNAPSHOT")
    if not isinstance(expected_namespace_heads, Sequence) or isinstance(
        expected_namespace_heads, (str, bytes, bytearray)
    ):
        raise RecoveryRootBackupError("OUT_OF_BAND_NAMESPACE_FLOORS_INVALID")
    expected_heads = [dict(item) for item in expected_namespace_heads]
    if _canonical({"heads": expected_heads}) != _canonical({"heads": computed_heads}):
        raise RecoveryRootBackupError("SNAPSHOT_DOES_NOT_MATCH_OTR_NAMESPACE_HIGH_WATERS")

    return RecoveryRootBackupVerificationReport(
        backup_id=_identity(body["backup_id"], "backup_id"),
        manifest_digest=manifest_digest,
        previous_manifest_digest=body["previous_manifest_digest"],
        root_id=actual_root_id,
        root_signing_key_id=actual_root_key_id,
        root_public_key_sha256=actual_root_key_sha256,
        snapshot_sha256=snapshot_sha256,
        namespace_heads=actual_heads,
    )
