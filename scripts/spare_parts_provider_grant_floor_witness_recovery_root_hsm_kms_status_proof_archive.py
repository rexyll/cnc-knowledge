#!/usr/bin/env python3
"""Immutable archive and read-only verifier for Provider operation-status proofs.

This is a local/reference protocol model. It never deletes source journal rows and
does not commit the archive head to an external authority. Production callers
must CAS the returned head into an independently protected monotonic pointer.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence, runtime_checkable

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_signer import (
    provider_operation_status_proof_digest,
    provider_operation_status_proof_signing_bytes,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_lifecycle import (
    StatusAuthorityKeyLifecyclePin,
    StatusAuthorityPinSet,
    StatusAuthorityPinSetCheckpoint,
    StatusAuthorityPinSetJournal,
    StatusAuthorityPinSetTrustAnchor,
    StatusLifecycleError,
    verify_pinset_update,
)

_ARCHIVE_FORMAT = "cnc-provider-status-proof-archive-v1"
_ARCHIVE_SIGNATURE_DOMAIN = b"cnc-provider-status-proof-archive-signature-v1\x00"
_ARCHIVE_DIGEST_DOMAIN = b"cnc-provider-status-proof-archive-digest-v1\x00"
_HISTORY_FORMAT = "cnc-provider-status-authority-pinset-history-v1"
_ZERO = "0" * 64
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,255}\Z")
_HEX_RE = re.compile(r"[0-9a-f]{64}\Z")
_UTC_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")
_PROOF_BODY_FIELDS = frozenset({
    "format", "proof_id", "authority_id", "status_key_id",
    "status_key_version", "status_key_epoch", "provider_id",
    "provider_account_id", "lookup_contract_id", "operation_id",
    "key_id", "key_version", "key_epoch", "message_sha256", "status",
    "failure_code", "not_found_is_final", "result_signature_sha256",
    "request_nonce", "issued_at_utc", "expires_at_utc",
})
_ARCHIVE_RECORD_FIELDS = frozenset({
    "proof_id", "operation_id", "request_nonce", "proof_digest", "status",
    "status_authority_id", "proof_body_base64", "proof_signature_base64",
    "issued_at_utc", "expires_at_utc", "verified_at_utc", "recorded_at_utc",
    "status_key_id", "status_key_version", "status_key_epoch",
    "status_pinset_sequence", "status_pinset_digest",
})


class StatusProofArchiveError(RuntimeError):
    """Base error for status-proof archive operations."""


class StatusProofArchivePolicyError(StatusProofArchiveError):
    """The archive batch or retention disposition is outside policy."""


class StatusProofArchiveUnavailableError(StatusProofArchiveError):
    """Immutable archive storage is unavailable."""


class StatusProofArchiveIntegrityError(StatusProofArchiveError):
    """A signed manifest, pin-set history or archived proof does not verify."""


class StatusProofArchiveConflictError(StatusProofArchiveError):
    """An archive batch or predecessor conflicts with existing history."""


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise StatusProofArchiveIntegrityError(f"{field.upper()}_INVALID")
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _HEX_RE.fullmatch(value):
        raise StatusProofArchiveIntegrityError(f"{field.upper()}_INVALID")
    return value


def _utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not _UTC_RE.fullmatch(value):
        raise StatusProofArchiveIntegrityError(f"{field.upper()}_INVALID")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
    except ValueError as exc:
        raise StatusProofArchiveIntegrityError(f"{field.upper()}_INVALID") from exc


def _canonical(value: Any) -> bytes:
    try:
        return bytes(rfc8785.dumps(value))
    except Exception as exc:
        raise StatusProofArchiveIntegrityError(
            "ARCHIVE_CANONICAL_JSON_ENCODING_FAILED"
        ) from exc


def _decode_b64(value: Any, field: str, expected_length: int | None = None) -> bytes:
    if not isinstance(value, str):
        raise StatusProofArchiveIntegrityError(f"{field.upper()}_ENCODING_INVALID")
    try:
        decoded = base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as exc:
        raise StatusProofArchiveIntegrityError(f"{field.upper()}_ENCODING_INVALID") from exc
    if base64.b64encode(decoded).decode("ascii") != value:
        raise StatusProofArchiveIntegrityError(f"{field.upper()}_ENCODING_NONCANONICAL")
    if expected_length is not None and len(decoded) != expected_length:
        raise StatusProofArchiveIntegrityError(f"{field.upper()}_LENGTH_INVALID")
    return decoded


def _record_field(record: Any, name: str) -> Any:
    aliases = {
        "proof_issued_at_utc": "issued_at_utc",
        "proof_expires_at_utc": "expires_at_utc",
    }
    if isinstance(record, Mapping):
        if name in record:
            return record[name]
        return record.get(aliases.get(name, name))
    if hasattr(record, name):
        return getattr(record, name)
    return getattr(record, aliases.get(name, name), None)


@dataclass(frozen=True)
class StatusProofArchiveHead:
    generation: int
    manifest_digest: str
    object_sha256: str

    def __post_init__(self) -> None:
        if isinstance(self.generation, bool) or not isinstance(self.generation, int) or self.generation < 1:
            raise StatusProofArchiveIntegrityError("ARCHIVE_HEAD_GENERATION_INVALID")
        _digest(self.manifest_digest, "archive_manifest_digest")
        _digest(self.object_sha256, "archive_object_sha256")

    def to_dict(self) -> dict[str, Any]:
        return {
            "generation": self.generation,
            "manifest_digest": self.manifest_digest,
            "object_sha256": self.object_sha256,
        }


@dataclass(frozen=True)
class StatusProofArchiveVerificationReport:
    generation: int
    manifest_count: int
    proof_count: int
    head: StatusProofArchiveHead
    proof_ids: tuple[str, ...]
    proof_digests: tuple[str, ...]
    read_only: bool = True
    previous_head: StatusProofArchiveHead | None = None


@runtime_checkable
class ImmutableStatusProofArchiveStore(Protocol):
    """Minimal content-addressed immutable object-store contract."""

    def put_immutable(self, payload: bytes) -> str:
        """Create an object if absent and return its SHA-256 address."""

    def read(self, object_sha256: str) -> bytes:
        """Read an object by its SHA-256 address."""


class FileSystemImmutableStatusProofArchiveStore:
    """Durable local content-addressed reference store with create-only objects.

    Files are created with O_EXCL and mode 0600 and are never overwritten or
    deleted through this API. Reopening the store verifies the digest on read.
    The implementation is not WORM, not rollback-resistant, and not a remote
    multi-node storage service; privileged filesystem administrators can still
    replace or remove objects and the containing directory.
    """

    reference_only = True
    durable_local_storage = True
    immutable_objects = True
    no_delete_api = True
    rollback_resistant = False
    cross_node_supported = False

    def __init__(self, directory: str | Path) -> None:
        requested = Path(directory).expanduser()
        if requested.exists() and requested.is_symlink():
            raise StatusProofArchivePolicyError("ARCHIVE_STORAGE_DIRECTORY_SYMLINK_FORBIDDEN")
        try:
            created = False
            if not requested.exists():
                requested.mkdir(parents=True, exist_ok=False, mode=0o700)
                created = True
            self.directory = requested.resolve(strict=True)
            info = self.directory.stat()
            if not stat.S_ISDIR(info.st_mode):
                raise StatusProofArchivePolicyError("ARCHIVE_STORAGE_DIRECTORY_REQUIRED")
            if created:
                os.chmod(self.directory, 0o700)
            if stat.S_IMODE(self.directory.stat().st_mode) & 0o077:
                raise StatusProofArchivePolicyError(
                    "ARCHIVE_STORAGE_DIRECTORY_PERMISSIONS_UNSAFE"
                )
        except StatusProofArchiveError:
            raise
        except OSError as exc:
            raise StatusProofArchiveUnavailableError(
                "ARCHIVE_STORAGE_DIRECTORY_UNAVAILABLE"
            ) from exc

    @staticmethod
    def _directory_flags() -> int:
        return os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)

    @staticmethod
    def _file_flags() -> int:
        return os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)

    def _open_directory(self) -> int:
        try:
            return os.open(self.directory, self._directory_flags())
        except OSError as exc:
            raise StatusProofArchiveUnavailableError(
                "ARCHIVE_STORAGE_DIRECTORY_OPEN_FAILED"
            ) from exc

    def put_immutable(self, payload: bytes) -> str:
        if not isinstance(payload, bytes) or not payload:
            raise StatusProofArchivePolicyError(
                "ARCHIVE_OBJECT_MUST_BE_NONEMPTY_BYTES"
            )
        object_sha256 = hashlib.sha256(payload).hexdigest()
        directory_fd = self._open_directory()
        flags = (
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
        )
        try:
            try:
                file_fd = os.open(
                    object_sha256, flags, 0o600, dir_fd=directory_fd
                )
            except FileExistsError:
                existing = self.read(object_sha256)
                if existing != payload:
                    raise StatusProofArchiveIntegrityError(
                        "ARCHIVE_CONTENT_ADDRESS_COLLISION"
                    )
                return object_sha256
            try:
                with os.fdopen(file_fd, "wb") as stream:
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.fsync(directory_fd)
            except OSError as exc:
                raise StatusProofArchiveUnavailableError(
                    "ARCHIVE_OBJECT_DURABLE_WRITE_FAILED"
                ) from exc
        except StatusProofArchiveError:
            raise
        except OSError as exc:
            raise StatusProofArchiveUnavailableError(
                "ARCHIVE_OBJECT_CREATE_FAILED"
            ) from exc
        finally:
            os.close(directory_fd)

        readback = self.read(object_sha256)
        if readback != payload or hashlib.sha256(readback).hexdigest() != object_sha256:
            raise StatusProofArchiveIntegrityError(
                "ARCHIVE_OBJECT_READBACK_MISMATCH"
            )
        return object_sha256

    def read(self, object_sha256: str) -> bytes:
        _digest(object_sha256, "archive_object_sha256")
        directory_fd = self._open_directory()
        try:
            try:
                file_fd = os.open(
                    object_sha256, self._file_flags(), dir_fd=directory_fd
                )
            except FileNotFoundError as exc:
                raise StatusProofArchiveIntegrityError(
                    "ARCHIVE_POINTER_REFERENCES_MISSING_OBJECT"
                ) from exc
            except OSError as exc:
                raise StatusProofArchiveIntegrityError(
                    "ARCHIVE_OBJECT_OPEN_OR_SYMLINK_REJECTED"
                ) from exc
            try:
                info = os.fstat(file_fd)
                if not stat.S_ISREG(info.st_mode):
                    raise StatusProofArchiveIntegrityError(
                        "ARCHIVE_OBJECT_NOT_REGULAR_FILE"
                    )
                if stat.S_IMODE(info.st_mode) & 0o077:
                    raise StatusProofArchiveIntegrityError(
                        "ARCHIVE_OBJECT_PERMISSIONS_UNSAFE"
                    )
                with os.fdopen(file_fd, "rb") as stream:
                    payload = stream.read()
            except StatusProofArchiveError:
                os.close(file_fd)
                raise
            except OSError as exc:
                raise StatusProofArchiveUnavailableError(
                    "ARCHIVE_OBJECT_READ_FAILED"
                ) from exc
        finally:
            os.close(directory_fd)
        if not payload or hashlib.sha256(payload).hexdigest() != object_sha256:
            raise StatusProofArchiveIntegrityError(
                "ARCHIVE_OBJECT_DIGEST_MISMATCH"
            )
        return payload

    @property
    def object_count(self) -> int:
        directory_fd = self._open_directory()
        try:
            names = os.listdir(directory_fd)
        except OSError as exc:
            raise StatusProofArchiveUnavailableError(
                "ARCHIVE_STORAGE_DIRECTORY_LIST_FAILED"
            ) from exc
        finally:
            os.close(directory_fd)
        return sum(1 for name in names if _HEX_RE.fullmatch(name))


class InMemoryImmutableStatusProofArchiveStore:
    """Content-addressed immutable store test double; there is no delete API."""

    reference_only = True
    immutable_objects = True

    def __init__(self) -> None:
        self._objects: dict[str, bytes] = {}
        self.fail_next_put = False
        self.fail_next_read = False
        self.lose_next_put_response = False

    def put_immutable(self, payload: bytes) -> str:
        if not isinstance(payload, bytes) or not payload:
            raise StatusProofArchivePolicyError("ARCHIVE_OBJECT_MUST_BE_NONEMPTY_BYTES")
        object_sha256 = hashlib.sha256(payload).hexdigest()
        if self.fail_next_put:
            self.fail_next_put = False
            raise StatusProofArchiveUnavailableError("ARCHIVE_OBJECT_WRITE_UNAVAILABLE")
        existing = self._objects.get(object_sha256)
        if existing is not None and existing != payload:
            raise StatusProofArchiveIntegrityError("CONTENT_ADDRESS_COLLISION")
        self._objects.setdefault(object_sha256, payload)
        if self.lose_next_put_response:
            self.lose_next_put_response = False
            raise StatusProofArchiveUnavailableError("ARCHIVE_OBJECT_PUT_OUTCOME_UNKNOWN")
        return object_sha256

    def read(self, object_sha256: str) -> bytes:
        _digest(object_sha256, "archive_object_sha256")
        if self.fail_next_read:
            self.fail_next_read = False
            raise StatusProofArchiveUnavailableError("ARCHIVE_OBJECT_READ_UNAVAILABLE")
        value = self._objects.get(object_sha256)
        if value is None:
            raise StatusProofArchiveIntegrityError("ARCHIVE_POINTER_REFERENCES_MISSING_OBJECT")
        return value

    def corrupt_for_test(self, object_sha256: str, payload: bytes) -> None:
        if object_sha256 not in self._objects:
            raise KeyError(object_sha256)
        self._objects[object_sha256] = payload

    @property
    def object_count(self) -> int:
        return len(self._objects)


def _verify_pinset_history(
    history: Mapping[str, Any],
    trust_anchor: StatusAuthorityPinSetTrustAnchor,
) -> dict[int, StatusAuthorityPinSet]:
    expected = {
        "format", "provider_id", "provider_account_id", "authority_id",
        "update_signer_id", "update_signer_public_key_base64",
        "update_signer_public_key_sha256", "genesis_pinset", "updates",
        "head_sequence", "head_digest",
    }
    if not isinstance(history, Mapping) or set(history) != expected:
        raise StatusProofArchiveIntegrityError("PINSET_HISTORY_FIELDS_INVALID")
    if history.get("format") != _HISTORY_FORMAT:
        raise StatusProofArchiveIntegrityError("PINSET_HISTORY_FORMAT_INVALID")
    identity = (
        history["provider_id"], history["provider_account_id"], history["authority_id"]
    )
    anchor_identity = (
        trust_anchor.provider_id, trust_anchor.provider_account_id, trust_anchor.authority_id
    )
    if identity != anchor_identity or history["update_signer_id"] != trust_anchor.update_signer_id:
        raise StatusProofArchiveIntegrityError("PINSET_HISTORY_TRUST_ANCHOR_IDENTITY_MISMATCH")
    update_public = _decode_b64(
        history["update_signer_public_key_base64"], "pinset_update_signer_public_key", 32
    )
    if (
        update_public != trust_anchor.update_signer_public_key
        or history["update_signer_public_key_sha256"]
        != hashlib.sha256(update_public).hexdigest()
    ):
        raise StatusProofArchiveIntegrityError("PINSET_HISTORY_UPDATE_SIGNER_MISMATCH")

    genesis = StatusAuthorityPinSet.from_body(history["genesis_pinset"])
    if (
        genesis.sequence != 0
        or genesis.previous_digest != _ZERO
        or (genesis.provider_id, genesis.provider_account_id, genesis.authority_id) != identity
    ):
        raise StatusProofArchiveIntegrityError("PINSET_HISTORY_GENESIS_INVALID")
    if any(key.public_key == update_public for key in genesis.keys):
        raise StatusProofArchiveIntegrityError("PINSET_UPDATE_SIGNER_KEY_DOMAIN_COLLISION")

    versions: dict[int, StatusAuthorityPinSet] = {0: genesis}
    current = genesis
    updates = history["updates"]
    if not isinstance(updates, list):
        raise StatusProofArchiveIntegrityError("PINSET_HISTORY_UPDATES_INVALID")
    for item in updates:
        if not isinstance(item, Mapping) or set(item) != {
            "body", "signature_base64", "digest", "previous_digest"
        }:
            raise StatusProofArchiveIntegrityError("PINSET_HISTORY_UPDATE_RECORD_INVALID")
        proposed = StatusAuthorityPinSet.from_body(item["body"])
        envelope = {"body": item["body"], "signature_base64": item["signature_base64"]}
        try:
            verify_pinset_update(
                previous=current,
                proposed=proposed,
                envelope=envelope,
                trust_anchor=trust_anchor,
            )
        except Exception as exc:
            raise StatusProofArchiveIntegrityError("PINSET_HISTORY_UPDATE_SIGNATURE_INVALID") from exc
        if (
            proposed.digest != item["digest"]
            or item["previous_digest"] != current.digest
        ):
            raise StatusProofArchiveIntegrityError("PINSET_HISTORY_UPDATE_DIGEST_CHAIN_INVALID")
        if any(key.public_key == update_public for key in proposed.keys):
            raise StatusProofArchiveIntegrityError("PINSET_UPDATE_SIGNER_KEY_DOMAIN_COLLISION")
        current = proposed
        versions[current.sequence] = current

    if (
        history["head_sequence"] != current.sequence
        or history["head_digest"] != current.digest
    ):
        raise StatusProofArchiveIntegrityError("PINSET_HISTORY_HEAD_MISMATCH")
    return versions


def _verify_proof_record(
    record: Mapping[str, Any],
    *,
    scope: Mapping[str, str],
    pinsets: Mapping[int, StatusAuthorityPinSet],
) -> dict[str, Any]:
    if not isinstance(record, Mapping) or set(record) != _ARCHIVE_RECORD_FIELDS:
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_RECORD_FIELDS_INVALID")
    proof_id = _identity(record["proof_id"], "proof_id")
    operation_id = _identity(record["operation_id"], "operation_id")
    nonce = _digest(record["request_nonce"], "request_nonce")
    proof_digest = _digest(record["proof_digest"], "proof_digest")
    status = record["status"]
    if status not in {"SUCCEEDED", "PENDING", "FAILED", "NOT_FOUND"}:
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_STATUS_INVALID")
    authority_id = _identity(record["status_authority_id"], "status_authority_id")
    proof_body_bytes = _decode_b64(record["proof_body_base64"], "proof_body")
    proof_signature = _decode_b64(
        record["proof_signature_base64"], "proof_signature", 64
    )
    try:
        body = json.loads(proof_body_bytes.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_BODY_INVALID") from exc
    if (
        not isinstance(body, dict)
        or set(body) != _PROOF_BODY_FIELDS
        or body.get("format") != "cnc-hsm-kms-provider-operation-status-proof-v1"
    ):
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_BODY_FIELDS_INVALID")
    if (
        isinstance(body.get("status_key_epoch"), bool)
        or not isinstance(body.get("status_key_epoch"), int)
        or body["status_key_epoch"] < 1
        or not isinstance(body.get("status_key_id"), str)
        or not isinstance(body.get("status_key_version"), str)
    ):
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_STATUS_KEY_IDENTITY_INVALID")
    if _canonical(body) != proof_body_bytes:
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_BODY_NOT_CANONICAL")
    calculated_digest = provider_operation_status_proof_digest(body)
    if calculated_digest != proof_digest:
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_DIGEST_MISMATCH")

    for field, expected in {
        "proof_id": proof_id,
        "operation_id": operation_id,
        "request_nonce": nonce,
        "status": status,
        "authority_id": authority_id,
        "provider_id": scope["provider_id"],
        "provider_account_id": scope["provider_account_id"],
        "lookup_contract_id": scope["lookup_contract_id"],
        "status_key_id": record["status_key_id"],
        "status_key_version": record["status_key_version"],
        "status_key_epoch": record["status_key_epoch"],
        "issued_at_utc": record["issued_at_utc"],
        "expires_at_utc": record["expires_at_utc"],
    }.items():
        if body.get(field) != expected:
            raise StatusProofArchiveIntegrityError(f"ARCHIVE_PROOF_BINDING_MISMATCH:{field}")
    if authority_id != scope["authority_id"]:
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_AUTHORITY_SCOPE_MISMATCH")
    message_digest = _digest(body.get("message_sha256"), "proof_message_sha256")
    del message_digest

    if (
        isinstance(record["status_key_epoch"], bool)
        or not isinstance(record["status_key_epoch"], int)
        or record["status_key_epoch"] < 1
    ):
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_STATUS_KEY_EPOCH_INVALID")
    sequence = record["status_pinset_sequence"]
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_PINSET_SEQUENCE_INVALID")
    pinset = pinsets.get(sequence)
    if pinset is None or pinset.digest != _digest(
        record["status_pinset_digest"], "proof_pinset_digest"
    ):
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_PINSET_REFERENCE_MISMATCH")

    issued = _utc(record["issued_at_utc"], "proof_issued_at_utc")
    expires = _utc(record["expires_at_utc"], "proof_expires_at_utc")
    verified = _utc(record["verified_at_utc"], "proof_verified_at_utc")
    recorded = _utc(record["recorded_at_utc"], "proof_recorded_at_utc")
    if not issued < expires:
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_VALIDITY_WINDOW_INVALID")
    if verified < issued or verified >= expires:
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_VERIFICATION_TIME_INVALID")

    try:
        lifecycle_key = pinset.authorize_key(
            key_id=record["status_key_id"],
            key_version=record["status_key_version"],
            key_epoch=record["status_key_epoch"],
            proof_issued_at_utc=record["issued_at_utc"],
            trusted_now_utc=record["verified_at_utc"],
        )
    except (StatusLifecycleError, Exception) as exc:
        raise StatusProofArchiveIntegrityError(
            "ARCHIVE_PROOF_KEY_NOT_AUTHORIZED_AT_RECORDED_PINSET"
        ) from exc
    if (expires - issued).total_seconds() > lifecycle_key.max_validity_seconds:
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_EXCEEDS_KEY_MAX_VALIDITY")
    try:
        Ed25519PublicKey.from_public_bytes(lifecycle_key.public_key).verify(
            proof_signature, provider_operation_status_proof_signing_bytes(body)
        )
    except (InvalidSignature, ValueError) as exc:
        raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_SIGNATURE_INVALID") from exc

    if status == "SUCCEEDED":
        _digest(body.get("result_signature_sha256"), "result_signature_sha256")
    elif body.get("result_signature_sha256") is not None:
        raise StatusProofArchiveIntegrityError("ARCHIVE_NON_SUCCESS_HAS_RESULT_SIGNATURE_DIGEST")
    if status == "NOT_FOUND":
        if body.get("failure_code") is not None or not isinstance(body.get("not_found_is_final"), bool):
            raise StatusProofArchiveIntegrityError("ARCHIVE_NOT_FOUND_STATUS_INVALID")
    elif body.get("not_found_is_final") is not False:
        raise StatusProofArchiveIntegrityError("ARCHIVE_NON_NOT_FOUND_FINALITY_FLAG_INVALID")
    if status == "FAILED":
        if not isinstance(body.get("failure_code"), str) or not body["failure_code"]:
            raise StatusProofArchiveIntegrityError("ARCHIVE_FAILED_STATUS_CODE_INVALID")
    elif body.get("failure_code") is not None:
        raise StatusProofArchiveIntegrityError("ARCHIVE_NON_FAILED_HAS_FAILURE_CODE")

    return {
        "proof_id": proof_id,
        "operation_id": operation_id,
        "request_nonce": nonce,
        "proof_digest": proof_digest,
        "status": status,
        "verified_at_utc": record["verified_at_utc"],
        "recorded_at_utc": record["recorded_at_utc"],
    }


def _validate_retention_policy(value: Mapping[str, Any]) -> dict[str, Any]:
    fields = {
        "policy_id", "policy_version", "approval_status",
        "retain_until_utc", "legal_hold",
    }
    if not isinstance(value, Mapping) or set(value) != fields:
        raise StatusProofArchivePolicyError("RETENTION_POLICY_FIELDS_INVALID")
    policy_id = _identity(value["policy_id"], "retention_policy_id")
    policy_version = _identity(value["policy_version"], "retention_policy_version")
    approval = value["approval_status"]
    if approval not in {"NOT_APPROVED", "APPROVED"}:
        raise StatusProofArchivePolicyError("RETENTION_POLICY_APPROVAL_STATUS_INVALID")
    if not isinstance(value["legal_hold"], bool):
        raise StatusProofArchivePolicyError("RETENTION_POLICY_LEGAL_HOLD_INVALID")
    retain_until = value["retain_until_utc"]
    if retain_until is not None:
        _utc(retain_until, "retain_until_utc")
    if approval == "NOT_APPROVED" and (retain_until is not None or value["legal_hold"]):
        raise StatusProofArchivePolicyError("UNAPPROVED_RETENTION_CANNOT_CLAIM_DISPOSITION")
    if approval == "APPROVED" and retain_until is None and not value["legal_hold"]:
        raise StatusProofArchivePolicyError("APPROVED_RETENTION_REQUIRES_END_OR_LEGAL_HOLD")
    return {
        "policy_id": policy_id,
        "policy_version": policy_version,
        "approval_status": approval,
        "retain_until_utc": retain_until,
        "legal_hold": value["legal_hold"],
    }


class StatusProofArchiveWriter:
    """Build immutable signed batches; never mutates source proof journals or head pointers."""

    reference_only = True
    deletes_source_rows = False
    commits_external_head = False

    def __init__(
        self,
        store: ImmutableStatusProofArchiveStore,
        *,
        archive_signer_id: str,
        archive_signing_key: Ed25519PrivateKey,
        trust_anchor: StatusAuthorityPinSetTrustAnchor,
        additional_forbidden_public_keys: Sequence[bytes] = (),
    ) -> None:
        if not isinstance(trust_anchor, StatusAuthorityPinSetTrustAnchor):
            raise StatusProofArchivePolicyError("PINSET_TRUST_ANCHOR_REQUIRED")
        if not isinstance(store, ImmutableStatusProofArchiveStore):
            raise StatusProofArchivePolicyError("IMMUTABLE_ARCHIVE_STORE_REQUIRED")
        if not isinstance(archive_signing_key, Ed25519PrivateKey):
            raise StatusProofArchivePolicyError("ARCHIVE_ED25519_SIGNER_REQUIRED")
        self.store = store
        self.archive_signer_id = _identity(archive_signer_id, "archive_signer_id")
        self.archive_signing_key = archive_signing_key
        self.archive_public_key = archive_signing_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        self.archive_public_key_sha256 = hashlib.sha256(self.archive_public_key).hexdigest()
        self.trust_anchor = trust_anchor
        forbidden = [trust_anchor.update_signer_public_key]
        for key in additional_forbidden_public_keys:
            if not isinstance(key, bytes) or len(key) != 32:
                raise StatusProofArchivePolicyError("ARCHIVE_FORBIDDEN_PUBLIC_KEY_INVALID")
            forbidden.append(key)
        if len(additional_forbidden_public_keys) < 2:
            raise StatusProofArchivePolicyError(
                "ARCHIVE_BUSINESS_AND_ATTESTATION_KEY_PINS_REQUIRED"
            )
        if len(set(forbidden)) != len(forbidden):
            raise StatusProofArchivePolicyError("ARCHIVE_FORBIDDEN_PUBLIC_KEYS_NOT_DISTINCT")
        if self.archive_public_key in forbidden:
            raise StatusProofArchivePolicyError("ARCHIVE_SIGNER_KEY_DOMAIN_COLLISION")
        self.additional_forbidden_public_keys = tuple(forbidden)

    def append_journal_snapshot(
        self,
        journal: Any,
        *,
        pinset_checkpoint: StatusAuthorityPinSetCheckpoint,
        archive_batch_id: str,
        created_at_utc: str,
        retention_policy: Mapping[str, Any],
        previous_head: StatusProofArchiveHead | None = None,
        max_records: int = 10_000,
        max_batch_bytes: int = 32 * 1024 * 1024,
    ) -> StatusProofArchiveHead:
        """Archive an immutable proof inventory from a schema-v5 lifecycle journal.

        The caller must supply the checkpoint obtained independently from the
        trusted monotonic floor. This method reads but never mutates/deletes
        source journal rows or commits the external archive-head pointer.
        """
        if getattr(journal, "schema_version", None) != 5:
            raise StatusProofArchivePolicyError(
                "STATUS_PROOF_ARCHIVE_REQUIRES_JOURNAL_SCHEMA_V5"
            )
        pinset_journal = getattr(journal, "status_authority_pinset_journal", None)
        if not isinstance(pinset_journal, StatusAuthorityPinSetJournal):
            raise StatusProofArchivePolicyError(
                "STATUS_PROOF_ARCHIVE_REQUIRES_LIFECYCLE_PINSET_JOURNAL"
            )
        if (
            pinset_journal.trust_anchor != self.trust_anchor
            or getattr(journal, "provider_id", None) != self.trust_anchor.provider_id
            or getattr(journal, "provider_account_id", None)
            != self.trust_anchor.provider_account_id
            or getattr(journal, "status_authority_id", None)
            != self.trust_anchor.authority_id
        ):
            raise StatusProofArchiveIntegrityError(
                "STATUS_PROOF_ARCHIVE_JOURNAL_TRUST_CONTEXT_MISMATCH"
            )
        if not callable(
            getattr(journal, "status_authority_pinset_checkpoint_provider", None)
        ):
            raise StatusProofArchivePolicyError(
                "STATUS_PROOF_ARCHIVE_EXTERNAL_CHECKPOINT_PROVIDER_REQUIRED"
            )
        if not isinstance(pinset_checkpoint, StatusAuthorityPinSetCheckpoint):
            raise StatusProofArchiveIntegrityError(
                "ARCHIVE_EXTERNAL_PINSET_CHECKPOINT_REQUIRED"
            )
        try:
            pinset_history = pinset_journal.export_history(pinset_checkpoint)
            records = journal.all_status_proofs()
        except Exception as exc:
            raise StatusProofArchiveIntegrityError(
                "STATUS_PROOF_ARCHIVE_SOURCE_SNAPSHOT_FAILED"
            ) from exc
        if not records:
            raise StatusProofArchivePolicyError(
                "STATUS_PROOF_ARCHIVE_SOURCE_HAS_NO_PROOFS"
            )
        return self.append_batch(
            records,
            pinset_history=pinset_history,
            archive_batch_id=archive_batch_id,
            created_at_utc=created_at_utc,
            retention_policy=retention_policy,
            pinset_checkpoint=pinset_checkpoint,
            previous_head=previous_head,
            max_records=max_records,
            max_batch_bytes=max_batch_bytes,
        )

    def append_batch(
        self,
        records: Sequence[Any],
        *,
        pinset_history: Mapping[str, Any],
        archive_batch_id: str,
        created_at_utc: str,
        retention_policy: Mapping[str, Any],
        pinset_checkpoint: StatusAuthorityPinSetCheckpoint,
        previous_head: StatusProofArchiveHead | None = None,
        max_records: int = 10_000,
        max_batch_bytes: int = 32 * 1024 * 1024,
    ) -> StatusProofArchiveHead:
        _identity(archive_batch_id, "archive_batch_id")
        _utc(created_at_utc, "archive_created_at_utc")
        retention = _validate_retention_policy(retention_policy)
        if isinstance(max_records, bool) or not isinstance(max_records, int) or max_records < 1:
            raise StatusProofArchivePolicyError("ARCHIVE_MAX_RECORDS_INVALID")
        if isinstance(max_batch_bytes, bool) or not isinstance(max_batch_bytes, int) or max_batch_bytes < 1:
            raise StatusProofArchivePolicyError("ARCHIVE_MAX_BATCH_BYTES_INVALID")
        if not isinstance(records, Sequence) or isinstance(records, (str, bytes, bytearray)) or not records:
            raise StatusProofArchivePolicyError("ARCHIVE_PROOF_RECORDS_REQUIRED")
        if len(records) > max_records:
            raise StatusProofArchivePolicyError("ARCHIVE_MAX_RECORDS_EXCEEDED")

        pinsets = _verify_pinset_history(pinset_history, self.trust_anchor)
        if not isinstance(pinset_checkpoint, StatusAuthorityPinSetCheckpoint) or (
            pinset_checkpoint.sequence != pinset_history["head_sequence"]
            or pinset_checkpoint.digest != pinset_history["head_digest"]
        ):
            raise StatusProofArchiveIntegrityError(
                "ARCHIVE_PINSET_EXTERNAL_CHECKPOINT_MISMATCH"
            )
        if any(
            key.public_key == self.archive_public_key
            for pinset in pinsets.values()
            for key in pinset.keys
        ):
            raise StatusProofArchivePolicyError(
                "ARCHIVE_SIGNER_COLLIDES_WITH_STATUS_AUTHORITY_KEY"
            )
        scope = {
            "provider_id": pinset_history["provider_id"],
            "provider_account_id": pinset_history["provider_account_id"],
            "authority_id": pinset_history["authority_id"],
            "lookup_contract_id": "",
        }
        archived_records = []
        seen_proof_ids: set[str] = set()
        seen_nonces: set[str] = set()
        for item in records:
            values = {
                name: _record_field(item, name)
                for name in (
                    "proof_id", "operation_id", "request_nonce", "proof_digest",
                    "status", "status_authority_id", "proof_body", "proof_signature",
                    "proof_issued_at_utc", "proof_expires_at_utc", "verified_at_utc",
                    "recorded_at_utc", "status_key_id", "status_key_version",
                    "status_key_epoch", "status_pinset_sequence", "status_pinset_digest",
                )
            }
            if not isinstance(values["proof_body"], bytes) or not isinstance(
                values["proof_signature"], bytes
            ):
                raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_RAW_BYTES_REQUIRED")
            try:
                signed_body = json.loads(values["proof_body"].decode("utf-8"))
            except (UnicodeError, json.JSONDecodeError) as exc:
                raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_BODY_INVALID") from exc
            if not isinstance(signed_body, dict):
                raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_BODY_INVALID")
            if (
                signed_body.get("provider_id") != scope["provider_id"]
                or signed_body.get("provider_account_id") != scope["provider_account_id"]
                or values["status_authority_id"] != scope["authority_id"]
            ):
                raise StatusProofArchiveIntegrityError("ARCHIVE_PROOF_RECORD_SCOPE_MISMATCH")
            lookup_id = _identity(signed_body.get("lookup_contract_id"), "lookup_contract_id")
            if scope["lookup_contract_id"] and lookup_id != scope["lookup_contract_id"]:
                raise StatusProofArchiveIntegrityError("ARCHIVE_BATCH_LOOKUP_CONTRACT_MISMATCH")
            scope["lookup_contract_id"] = lookup_id
            archived = {
                "proof_id": values["proof_id"],
                "operation_id": values["operation_id"],
                "request_nonce": values["request_nonce"],
                "proof_digest": values["proof_digest"],
                "status": values["status"],
                "status_authority_id": values["status_authority_id"],
                "proof_body_base64": base64.b64encode(values["proof_body"]).decode("ascii"),
                "proof_signature_base64": base64.b64encode(values["proof_signature"]).decode("ascii"),
                "issued_at_utc": values["proof_issued_at_utc"],
                "expires_at_utc": values["proof_expires_at_utc"],
                "verified_at_utc": values["verified_at_utc"],
                "recorded_at_utc": values["recorded_at_utc"],
                "status_key_id": values["status_key_id"],
                "status_key_version": values["status_key_version"],
                "status_key_epoch": values["status_key_epoch"],
                "status_pinset_sequence": values["status_pinset_sequence"],
                "status_pinset_digest": values["status_pinset_digest"],
            }
            check = _verify_proof_record(archived, scope=scope, pinsets=pinsets)
            if check["proof_id"] in seen_proof_ids or check["request_nonce"] in seen_nonces:
                raise StatusProofArchiveConflictError("DUPLICATE_PROOF_ID_OR_NONCE_IN_BATCH")
            seen_proof_ids.add(check["proof_id"])
            seen_nonces.add(check["request_nonce"])
            archived_records.append(archived)

        archived_records.sort(key=lambda item: (item["recorded_at_utc"], item["proof_id"]))
        if previous_head is None:
            generation = 1
            previous_digest = None
            previous_object_sha256 = None
        else:
            if not isinstance(previous_head, StatusProofArchiveHead):
                raise StatusProofArchiveIntegrityError("ARCHIVE_PREVIOUS_HEAD_INVALID")
            previous_verifier = StatusProofArchiveVerifier(
                self.store,
                archive_signer_id=self.archive_signer_id,
                archive_signer_public_key=self.archive_public_key,
                trust_anchor=self.trust_anchor,
                additional_forbidden_public_keys=self.additional_forbidden_public_keys[1:],
            )
            previous_raw = self.store.read(previous_head.object_sha256)
            try:
                previous_envelope = json.loads(previous_raw.decode("utf-8"))
                previous_checkpoint_body = previous_envelope["body"]["pinset_checkpoint"]
                previous_checkpoint = StatusAuthorityPinSetCheckpoint(
                    sequence=previous_checkpoint_body["sequence"],
                    digest=previous_checkpoint_body["digest"],
                )
            except Exception as exc:
                raise StatusProofArchiveIntegrityError(
                    "ARCHIVE_PREVIOUS_PINSET_CHECKPOINT_INVALID"
                ) from exc
            predecessor_pinset = pinsets.get(previous_checkpoint.sequence)
            if (
                previous_checkpoint.sequence > pinset_checkpoint.sequence
                or predecessor_pinset is None
                or predecessor_pinset.digest != previous_checkpoint.digest
            ):
                raise StatusProofArchiveIntegrityError(
                    "ARCHIVE_NEW_PINSET_HISTORY_NOT_DESCENDANT_OF_PREVIOUS"
                )
            previous_report, previous_records = previous_verifier.verify_chain(
                previous_head,
                expected_provider_id=scope["provider_id"],
                expected_provider_account_id=scope["provider_account_id"],
                expected_authority_id=scope["authority_id"],
                expected_lookup_contract_id=scope["lookup_contract_id"],
                expected_pinset_checkpoint=previous_checkpoint,
            )
            if previous_report.generation != previous_head.generation:
                raise StatusProofArchiveIntegrityError("ARCHIVE_PREVIOUS_HEAD_GENERATION_MISMATCH")
            existing_proof_ids = {item["proof_id"] for item in previous_records}
            existing_nonces = {item["request_nonce"] for item in previous_records}
            if existing_proof_ids.intersection(seen_proof_ids) or existing_nonces.intersection(seen_nonces):
                raise StatusProofArchiveConflictError("ARCHIVE_CHAIN_DUPLICATE_PROOF_OR_NONCE")
            generation = previous_head.generation + 1
            previous_digest = previous_head.manifest_digest
            previous_object_sha256 = previous_head.object_sha256

        body = {
            "format": _ARCHIVE_FORMAT,
            "archive_batch_id": archive_batch_id,
            "generation": generation,
            "previous_manifest_digest": previous_digest,
            "previous_object_sha256": previous_object_sha256,
            "provider_id": scope["provider_id"],
            "provider_account_id": scope["provider_account_id"],
            "authority_id": scope["authority_id"],
            "lookup_contract_id": scope["lookup_contract_id"],
            "archive_signer_id": self.archive_signer_id,
            "archive_signer_public_key_sha256": self.archive_public_key_sha256,
            "pinset_history": dict(pinset_history),
            "pinset_head_sequence": pinset_history["head_sequence"],
            "pinset_head_digest": pinset_history["head_digest"],
            "pinset_checkpoint": {
                "sequence": pinset_checkpoint.sequence,
                "digest": pinset_checkpoint.digest,
            },
            "retention_policy": retention,
            "created_at_utc": created_at_utc,
            "record_count": len(archived_records),
            "records": archived_records,
        }
        body_bytes = _canonical(body)
        if len(body_bytes) > max_batch_bytes:
            raise StatusProofArchivePolicyError("ARCHIVE_MAX_BATCH_BYTES_EXCEEDED")
        manifest_digest = hashlib.sha256(
            _ARCHIVE_DIGEST_DOMAIN + body_bytes
        ).hexdigest()
        signature = self.archive_signing_key.sign(
            _ARCHIVE_SIGNATURE_DOMAIN + bytes.fromhex(manifest_digest)
        )
        envelope = {
            "body": body,
            "manifest_digest": manifest_digest,
            "signature_base64": base64.b64encode(signature).decode("ascii"),
        }
        raw = _canonical(envelope)
        expected_object_sha256 = hashlib.sha256(raw).hexdigest()
        try:
            object_sha256 = self.store.put_immutable(raw)
        except StatusProofArchiveUnavailableError as exc:
            # A put may have committed before its response was lost. Reconcile
            # by content address; never infer failure or repeat with new bytes.
            try:
                readback = self.store.read(expected_object_sha256)
            except Exception:
                raise exc
            if readback != raw:
                raise StatusProofArchiveIntegrityError(
                    "ARCHIVE_PUT_OUTCOME_READBACK_MISMATCH"
                ) from exc
            object_sha256 = expected_object_sha256
        except Exception as exc:
            raise StatusProofArchiveUnavailableError("ARCHIVE_OBJECT_PUT_FAILED") from exc
        try:
            readback = self.store.read(object_sha256)
        except Exception as exc:
            raise StatusProofArchiveUnavailableError(
                "ARCHIVE_OBJECT_READBACK_UNAVAILABLE"
            ) from exc
        if readback != raw or hashlib.sha256(readback).hexdigest() != object_sha256:
            raise StatusProofArchiveIntegrityError("ARCHIVE_OBJECT_READBACK_MISMATCH")
        return StatusProofArchiveHead(
            generation=generation,
            manifest_digest=manifest_digest,
            object_sha256=object_sha256,
        )


class StatusProofArchiveVerifier:
    """Read-only verifier for a content-addressed manifest chain and proof rows."""

    reference_only = True
    writes_data = False

    def __init__(
        self,
        store: ImmutableStatusProofArchiveStore,
        *,
        archive_signer_id: str,
        archive_signer_public_key: bytes,
        trust_anchor: StatusAuthorityPinSetTrustAnchor,
        additional_forbidden_public_keys: Sequence[bytes] = (),
    ) -> None:
        if not isinstance(store, ImmutableStatusProofArchiveStore):
            raise StatusProofArchivePolicyError("IMMUTABLE_ARCHIVE_STORE_REQUIRED")
        self.store = store
        self.archive_signer_id = _identity(archive_signer_id, "archive_signer_id")
        if not isinstance(archive_signer_public_key, bytes) or len(archive_signer_public_key) != 32:
            raise StatusProofArchivePolicyError("ARCHIVE_SIGNER_PUBLIC_KEY_INVALID")
        try:
            Ed25519PublicKey.from_public_bytes(archive_signer_public_key)
        except ValueError as exc:
            raise StatusProofArchivePolicyError("ARCHIVE_SIGNER_PUBLIC_KEY_INVALID") from exc
        self.archive_signer_public_key = archive_signer_public_key
        self.archive_signer_public_key_sha256 = hashlib.sha256(archive_signer_public_key).hexdigest()
        self.trust_anchor = trust_anchor
        forbidden = [trust_anchor.update_signer_public_key]
        for key in additional_forbidden_public_keys:
            if not isinstance(key, bytes) or len(key) != 32:
                raise StatusProofArchivePolicyError("ARCHIVE_FORBIDDEN_PUBLIC_KEY_INVALID")
            forbidden.append(key)
        if len(additional_forbidden_public_keys) < 2:
            raise StatusProofArchivePolicyError(
                "ARCHIVE_BUSINESS_AND_ATTESTATION_KEY_PINS_REQUIRED"
            )
        if len(set(forbidden)) != len(forbidden):
            raise StatusProofArchivePolicyError("ARCHIVE_FORBIDDEN_PUBLIC_KEYS_NOT_DISTINCT")
        if archive_signer_public_key in forbidden:
            raise StatusProofArchivePolicyError("ARCHIVE_SIGNER_KEY_DOMAIN_COLLISION")
        self.additional_forbidden_public_keys = tuple(forbidden)

    def verify_chain(
        self,
        head: StatusProofArchiveHead,
        *,
        expected_provider_id: str,
        expected_provider_account_id: str,
        expected_authority_id: str,
        expected_lookup_contract_id: str,
        expected_pinset_checkpoint: StatusAuthorityPinSetCheckpoint,
    ) -> tuple[StatusProofArchiveVerificationReport, tuple[dict[str, Any], ...]]:
        if not isinstance(head, StatusProofArchiveHead):
            raise StatusProofArchiveIntegrityError("ARCHIVE_HEAD_REQUIRED")
        if not isinstance(expected_pinset_checkpoint, StatusAuthorityPinSetCheckpoint):
            raise StatusProofArchiveIntegrityError("ARCHIVE_EXTERNAL_PINSET_CHECKPOINT_REQUIRED")
        expected_scope = {
            "provider_id": _identity(expected_provider_id, "expected_provider_id"),
            "provider_account_id": _identity(expected_provider_account_id, "expected_provider_account_id"),
            "authority_id": _identity(expected_authority_id, "expected_authority_id"),
            "lookup_contract_id": _identity(expected_lookup_contract_id, "expected_lookup_contract_id"),
        }
        object_sha = head.object_sha256
        expected_manifest_digest = head.manifest_digest
        expected_generation = head.generation
        seen_objects: set[str] = set()
        seen_proof_ids: set[str] = set()
        seen_nonces: set[str] = set()
        all_records: list[dict[str, Any]] = []
        manifest_count = 0
        predecessor_head: StatusProofArchiveHead | None = None
        newer_pinsets: dict[int, StatusAuthorityPinSet] | None = None
        while True:
            if object_sha in seen_objects:
                raise StatusProofArchiveIntegrityError("ARCHIVE_MANIFEST_CHAIN_CYCLE")
            seen_objects.add(object_sha)
            raw = self.store.read(object_sha)
            if hashlib.sha256(raw).hexdigest() != object_sha:
                raise StatusProofArchiveIntegrityError("ARCHIVE_OBJECT_DIGEST_MISMATCH")
            try:
                envelope = json.loads(raw.decode("utf-8"))
            except (UnicodeError, json.JSONDecodeError) as exc:
                raise StatusProofArchiveIntegrityError("ARCHIVE_ENVELOPE_INVALID") from exc
            if not isinstance(envelope, dict) or set(envelope) != {
                "body", "manifest_digest", "signature_base64"
            } or _canonical(envelope) != raw:
                raise StatusProofArchiveIntegrityError("ARCHIVE_ENVELOPE_SCHEMA_OR_CANONICAL_INVALID")
            body = envelope["body"]
            if not isinstance(body, dict):
                raise StatusProofArchiveIntegrityError("ARCHIVE_MANIFEST_BODY_INVALID")
            calculated_digest = hashlib.sha256(
                _ARCHIVE_DIGEST_DOMAIN + _canonical(body)
            ).hexdigest()
            if (
                envelope["manifest_digest"] != calculated_digest
                or calculated_digest != expected_manifest_digest
            ):
                raise StatusProofArchiveIntegrityError("ARCHIVE_MANIFEST_DIGEST_MISMATCH")
            signature = _decode_b64(envelope["signature_base64"], "archive_signature", 64)
            try:
                Ed25519PublicKey.from_public_bytes(self.archive_signer_public_key).verify(
                    signature,
                    _ARCHIVE_SIGNATURE_DOMAIN + bytes.fromhex(calculated_digest),
                )
            except (InvalidSignature, ValueError) as exc:
                raise StatusProofArchiveIntegrityError("ARCHIVE_MANIFEST_SIGNATURE_INVALID") from exc
            required_fields = {
                "format", "archive_batch_id", "generation", "previous_manifest_digest",
                "previous_object_sha256", "provider_id", "provider_account_id",
                "authority_id", "lookup_contract_id", "archive_signer_id",
                "archive_signer_public_key_sha256", "pinset_history",
                "pinset_head_sequence", "pinset_head_digest", "pinset_checkpoint",
                "retention_policy", "created_at_utc", "record_count", "records",
            }
            if set(body) != required_fields or body.get("format") != _ARCHIVE_FORMAT:
                raise StatusProofArchiveIntegrityError("ARCHIVE_MANIFEST_FIELDS_OR_FORMAT_INVALID")
            _identity(body["archive_batch_id"], "archive_batch_id")
            _utc(body["created_at_utc"], "archive_created_at_utc")
            if (
                body["generation"] != expected_generation
                or any(body.get(k) != v for k, v in expected_scope.items())
                or body["archive_signer_id"] != self.archive_signer_id
                or body["archive_signer_public_key_sha256"] != self.archive_signer_public_key_sha256
            ):
                raise StatusProofArchiveIntegrityError("ARCHIVE_MANIFEST_SCOPE_OR_SIGNER_MISMATCH")
            _validate_retention_policy(body["retention_policy"])
            pinsets = _verify_pinset_history(body["pinset_history"], self.trust_anchor)
            if newer_pinsets is not None:
                for sequence, historical_pinset in pinsets.items():
                    newer = newer_pinsets.get(sequence)
                    if newer is None or newer.digest != historical_pinset.digest:
                        raise StatusProofArchiveIntegrityError(
                            "ARCHIVE_PINSET_HISTORY_PREFIX_CHANGED"
                        )
                if max(pinsets) > max(newer_pinsets):
                    raise StatusProofArchiveIntegrityError(
                        "ARCHIVE_PINSET_HISTORY_SEQUENCE_REGRESSED"
                    )
            else:
                newer_pinsets = pinsets
            checkpoint_body = body["pinset_checkpoint"]
            if (
                not isinstance(checkpoint_body, dict)
                or set(checkpoint_body) != {"sequence", "digest"}
                or checkpoint_body["sequence"] != body["pinset_head_sequence"]
                or checkpoint_body["digest"] != body["pinset_head_digest"]
                or checkpoint_body["sequence"] != body["pinset_history"]["head_sequence"]
                or checkpoint_body["digest"] != body["pinset_history"]["head_digest"]
            ):
                raise StatusProofArchiveIntegrityError("ARCHIVE_PINSET_CHECKPOINT_BODY_MISMATCH")
            if body["generation"] == head.generation and (
                checkpoint_body["sequence"] != expected_pinset_checkpoint.sequence
                or checkpoint_body["digest"] != expected_pinset_checkpoint.digest
            ):
                raise StatusProofArchiveIntegrityError("ARCHIVE_EXTERNAL_PINSET_CHECKPOINT_MISMATCH")
            if body["generation"] != head.generation and (
                checkpoint_body["sequence"] > expected_pinset_checkpoint.sequence
                or (
                    checkpoint_body["sequence"] == expected_pinset_checkpoint.sequence
                    and checkpoint_body["digest"] != expected_pinset_checkpoint.digest
                )
            ):
                raise StatusProofArchiveIntegrityError("ARCHIVE_PINSET_CHECKPOINT_ROLLBACK_OR_FORK")
            if any(
                key.public_key == self.archive_signer_public_key
                for pinset in pinsets.values()
                for key in pinset.keys
            ):
                raise StatusProofArchiveIntegrityError(
                    "ARCHIVE_SIGNER_COLLIDES_WITH_STATUS_AUTHORITY_KEY"
                )
            if (
                body["pinset_head_sequence"] != body["pinset_history"]["head_sequence"]
                or body["pinset_head_digest"] != body["pinset_history"]["head_digest"]
            ):
                raise StatusProofArchiveIntegrityError("ARCHIVE_PINSET_HEAD_METADATA_MISMATCH")
            records = body["records"]
            if not isinstance(records, list) or len(records) != body["record_count"]:
                raise StatusProofArchiveIntegrityError("ARCHIVE_RECORD_COUNT_MISMATCH")
            for record in records:
                checked = _verify_proof_record(record, scope=expected_scope, pinsets=pinsets)
                if checked["proof_id"] in seen_proof_ids or checked["request_nonce"] in seen_nonces:
                    raise StatusProofArchiveIntegrityError("ARCHIVE_CHAIN_DUPLICATE_PROOF_OR_NONCE")
                seen_proof_ids.add(checked["proof_id"])
                seen_nonces.add(checked["request_nonce"])
                all_records.append(dict(record))
            if manifest_count == 0 and expected_generation > 1:
                previous_digest = body["previous_manifest_digest"]
                previous_object = body["previous_object_sha256"]
                if (
                    not isinstance(previous_digest, str)
                    or not _HEX_RE.fullmatch(previous_digest)
                    or not isinstance(previous_object, str)
                    or not _HEX_RE.fullmatch(previous_object)
                ):
                    raise StatusProofArchiveIntegrityError("ARCHIVE_PREDECESSOR_POINTER_INVALID")
                predecessor_head = StatusProofArchiveHead(
                    generation=expected_generation - 1,
                    manifest_digest=previous_digest,
                    object_sha256=previous_object,
                )
            manifest_count += 1
            previous_digest = body["previous_manifest_digest"]
            previous_object = body["previous_object_sha256"]
            if expected_generation == 1:
                if previous_digest is not None or previous_object is not None:
                    raise StatusProofArchiveIntegrityError("ARCHIVE_GENESIS_PREDECESSOR_INVALID")
                break
            if (
                not isinstance(previous_digest, str)
                or not _HEX_RE.fullmatch(previous_digest)
                or not isinstance(previous_object, str)
                or not _HEX_RE.fullmatch(previous_object)
            ):
                raise StatusProofArchiveIntegrityError("ARCHIVE_PREDECESSOR_POINTER_INVALID")
            expected_manifest_digest = previous_digest
            object_sha = previous_object
            expected_generation -= 1

        all_records.reverse()
        all_records.sort(key=lambda item: (item["recorded_at_utc"], item["proof_id"]))
        report = StatusProofArchiveVerificationReport(
            generation=head.generation,
            manifest_count=manifest_count,
            proof_count=len(all_records),
            head=head,
            proof_ids=tuple(item["proof_id"] for item in all_records),
            proof_digests=tuple(item["proof_digest"] for item in all_records),
            previous_head=predecessor_head,
        )
        return report, tuple(all_records)
