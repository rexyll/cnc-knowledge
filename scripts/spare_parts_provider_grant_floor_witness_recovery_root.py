#!/usr/bin/env python3
"""Second-level anti-rollback recovery root for the Round139 durable Witness.

The recovery root is an independently provisioned monotonic checkpoint store.
The SQLite adapter here is a local reference implementation only: a separate
file is not an independent host, administrator, storage, key, or backup domain.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol, runtime_checkable

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness import (
    TrustedUtcSourceSequenceWitnessBootstrapRequired,
    TrustedUtcSourceSequenceWitnessConflict,
    TrustedUtcSourceSequenceWitnessError,
    TrustedUtcSourceSequenceWitnessIntegrityError,
    TrustedUtcSourceSequenceWitnessRecord,
    TrustedUtcSourceSequenceWitnessRollbackDetected,
    TrustedUtcSourceSequenceWitnessUnavailable,
)

_SCHEMA_VERSION = 1
_APPLICATION_ID = 0x43545231
_ZERO = "0" * 64
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_HEX_RE = re.compile(r"[0-9a-f]{64}\Z")
_ROOT_DOMAIN = b"cnc-trusted-utc-source-sequence-recovery-root-v1\x00"
_ROOT_FORMAT = "cnc-trusted-utc-source-sequence-recovery-root-record-v1"
_ROOT_RECEIPT_DOMAIN = bytes.fromhex("636e632d7769746e6573732d7265636f766572792d726f6f742d726563656970742d763100")


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise TrustedUtcSourceSequenceWitnessIntegrityError(
            f"RECOVERY_ROOT_{field.upper()}_INVALID"
        )
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _HEX_RE.fullmatch(value):
        raise TrustedUtcSourceSequenceWitnessIntegrityError(
            f"RECOVERY_ROOT_{field.upper()}_INVALID"
        )
    return value


def _sha256(value: bytes) -> str:
    return hashlib.sha256(_ROOT_DOMAIN + value).hexdigest()


@dataclass(frozen=True)
class WitnessRecoveryRootHead:
    root_id: str
    witness_id: str
    namespace_id: str
    root_sequence: int
    root_record_digest: str
    witness_sequence: int
    witness_record_digest: str


@runtime_checkable
class RecoveryRootSigningAdapter(Protocol):
    """Provider-neutral online Root signer backed by a pinned Ed25519 public key."""

    key_id: str
    public_key: bytes

    def sign(
        self,
        message: bytes,
        *,
        operation_id: str,
        trusted_now_utc: str,
    ) -> Any:
        """Sign one exact message; provider errors and unknown outcomes must propagate."""


class SQLiteWitnessRecoveryRoot:
    """Signed append-only root ledger with explicit zero-floor provisioning.

    The database must be stored and administered independently of the durable
    Witness in production. This reference adapter cannot enforce that topology.
    """

    reference_only = True
    durable_sqlite = True
    independent_fault_domain = False

    def __init__(
        self,
        database: str | Path,
        *,
        root_id: str,
        signing_key_id: str,
        signing_key: Ed25519PrivateKey | bytes | None = None,
        signer: RecoveryRootSigningAdapter | None = None,
        trusted_utc_now: Callable[[], str] | None = None,
        timeout: float = 5.0,
    ) -> None:
        self.path = Path(database).expanduser()
        if str(database) == ":memory:" or not self.path.name:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_FILE_DATABASE_REQUIRED"
            )
        self.root_id = _identity(root_id, "root_id")
        self.signing_key_id = _identity(signing_key_id, "signing_key_id")
        if (signing_key is None) == (signer is None):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_EXACTLY_ONE_SIGNER_REQUIRED"
            )

        self._signer: RecoveryRootSigningAdapter | None = None
        self._signing_key: Ed25519PrivateKey | None = None
        self._trusted_utc_now = trusted_utc_now
        if signer is not None:
            if (
                not isinstance(getattr(signer, "key_id", None), str)
                or signer.key_id != self.signing_key_id
                or not isinstance(getattr(signer, "public_key", None), bytes)
                or len(signer.public_key) != 32
                or not callable(getattr(signer, "sign", None))
            ):
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_PROVIDER_SIGNER_PIN_OR_CONTRACT_INVALID"
                )
            if not callable(trusted_utc_now):
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_TRUSTED_UTC_PROVIDER_REQUIRED_FOR_HSM_KMS"
                )
            if getattr(signer, "durable_operation_journal", False) is not True:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_HSM_DURABLE_OPERATION_JOURNAL_REQUIRED"
                )
            journal_path = getattr(signer, "journal_path", None)
            if journal_path is None or Path(journal_path).resolve() == self.path.resolve():
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_SIGNING_JOURNAL_MUST_BE_SEPARATE_DATABASE"
                )
            if getattr(signer, "root_id", None) != self.root_id:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_SIGNER_JOURNAL_ROOT_ID_MISMATCH"
                )
            self._signer = signer
            self.public_key = signer.public_key
        elif isinstance(signing_key, bytes):
            if len(signing_key) != 32:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_SIGNING_KEY_LENGTH_INVALID"
                )
            self._signing_key = Ed25519PrivateKey.from_private_bytes(signing_key)
            self.public_key = self._signing_key.public_key().public_bytes(
                serialization.Encoding.Raw,
                serialization.PublicFormat.Raw,
            )
        elif isinstance(signing_key, Ed25519PrivateKey):
            self._signing_key = signing_key
            self.public_key = self._signing_key.public_key().public_bytes(
                serialization.Encoding.Raw,
                serialization.PublicFormat.Raw,
            )
        else:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_SIGNING_KEY_REQUIRED"
            )
        self.public_key_sha256 = hashlib.sha256(self.public_key).hexdigest()
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or timeout <= 0
            or timeout > 120
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_SQLITE_TIMEOUT_INVALID"
            )
        self.timeout = float(timeout)
        self.after_commit_hook = None
        self.unavailable = False
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            str(self.path), timeout=self.timeout, isolation_level=None
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute(f"PRAGMA busy_timeout={int(self.timeout * 1000)}")
        return connection

    def _initialize(self) -> None:
        connection = self._connect()
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            app_id = int(connection.execute("PRAGMA application_id").fetchone()[0])
            if version == 0:
                existing = connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' "
                    "AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
                if existing:
                    raise TrustedUtcSourceSequenceWitnessIntegrityError(
                        "RECOVERY_ROOT_UNVERSIONED_SCHEMA_PRESENT"
                    )
                if app_id not in {0, _APPLICATION_ID}:
                    raise TrustedUtcSourceSequenceWitnessIntegrityError(
                        "RECOVERY_ROOT_APPLICATION_ID_INVALID"
                    )
                connection.executescript("""
                    BEGIN EXCLUSIVE;
                    CREATE TABLE root_config (
                        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                        root_id TEXT NOT NULL,
                        signing_key_id TEXT NOT NULL,
                        public_key_sha256 TEXT NOT NULL,
                        public_key BLOB NOT NULL,
                        schema_version INTEGER NOT NULL
                    );
                    CREATE TABLE root_heads (
                        witness_id TEXT NOT NULL,
                        namespace_id TEXT NOT NULL,
                        root_sequence INTEGER NOT NULL CHECK(root_sequence>=0),
                        root_record_digest TEXT NOT NULL,
                        witness_sequence INTEGER NOT NULL CHECK(witness_sequence>=0),
                        witness_record_digest TEXT NOT NULL,
                        PRIMARY KEY(witness_id,namespace_id)
                    );
                    CREATE TABLE root_records (
                        witness_id TEXT NOT NULL,
                        namespace_id TEXT NOT NULL,
                        root_sequence INTEGER NOT NULL CHECK(root_sequence>=1),
                        request_id TEXT NOT NULL,
                        request_digest TEXT NOT NULL,
                        root_record_digest TEXT NOT NULL,
                        record_json BLOB NOT NULL,
                        signature BLOB NOT NULL,
                        PRIMARY KEY(witness_id,namespace_id,root_sequence),
                        UNIQUE(witness_id,namespace_id,request_id),
                        FOREIGN KEY(witness_id,namespace_id)
                            REFERENCES root_heads(witness_id,namespace_id)
                    );
                    CREATE TRIGGER root_records_no_update
                    BEFORE UPDATE ON root_records BEGIN
                        SELECT RAISE(ABORT,'Recovery root records are append-only');
                    END;
                    CREATE TRIGGER root_records_no_delete
                    BEFORE DELETE ON root_records BEGIN
                        SELECT RAISE(ABORT,'Recovery root records are append-only');
                    END;
                    CREATE TRIGGER root_config_no_update
                    BEFORE UPDATE ON root_config BEGIN
                        SELECT RAISE(ABORT,'Recovery root identity is pinned');
                    END;
                    CREATE TRIGGER root_config_no_delete
                    BEFORE DELETE ON root_config BEGIN
                        SELECT RAISE(ABORT,'Recovery root identity is pinned');
                    END;
                """)
                connection.execute(
                    "INSERT INTO root_config VALUES(1,?,?,?,?,?)",
                    (
                        self.root_id,
                        self.signing_key_id,
                        self.public_key_sha256,
                        self.public_key,
                        _SCHEMA_VERSION,
                    ),
                )
                connection.execute(f"PRAGMA application_id={_APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")
                connection.execute("COMMIT")
                try:
                    os.chmod(self.path, 0o600)
                except OSError:
                    pass
            elif version != _SCHEMA_VERSION or app_id != _APPLICATION_ID:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_SCHEMA_OR_APPLICATION_ID_INVALID"
                )
            self._validate_config(connection)
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    def _validate_config(self, connection: sqlite3.Connection) -> None:
        row = connection.execute(
            "SELECT * FROM root_config WHERE singleton=1"
        ).fetchone()
        if row is None or (
            row["root_id"] != self.root_id
            or row["signing_key_id"] != self.signing_key_id
            or row["public_key_sha256"] != self.public_key_sha256
            or bytes(row["public_key"]) != self.public_key
            or row["schema_version"] != _SCHEMA_VERSION
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_PINNED_IDENTITY_OR_SIGNER_DRIFT"
            )

    def _check_available(self) -> None:
        if self.unavailable:
            raise TrustedUtcSourceSequenceWitnessUnavailable(
                "RECOVERY_ROOT_UNAVAILABLE"
            )

    @staticmethod
    def _head_from_row(row: sqlite3.Row) -> WitnessRecoveryRootHead:
        return WitnessRecoveryRootHead(
            root_id=row["root_id"],
            witness_id=row["witness_id"],
            namespace_id=row["namespace_id"],
            root_sequence=int(row["root_sequence"]),
            root_record_digest=row["root_record_digest"],
            witness_sequence=int(row["witness_sequence"]),
            witness_record_digest=row["witness_record_digest"],
        )

    def _validate_history(
        self,
        connection: sqlite3.Connection,
        witness_id: str,
        namespace_id: str,
    ) -> WitnessRecoveryRootHead | None:
        row = connection.execute(
            "SELECT * FROM root_heads WHERE witness_id=? AND namespace_id=?",
            (witness_id, namespace_id),
        ).fetchone()
        if row is None:
            count = connection.execute(
                "SELECT COUNT(*) FROM root_records WHERE witness_id=? AND namespace_id=?",
                (witness_id, namespace_id),
            ).fetchone()[0]
            if count:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_ORPHAN_RECORDS"
                )
            return None
        records = connection.execute(
            "SELECT * FROM root_records WHERE witness_id=? AND namespace_id=? "
            "ORDER BY root_sequence",
            (witness_id, namespace_id),
        ).fetchall()
        root_sequence = 0
        witness_sequence = 0
        root_digest = _ZERO
        witness_digest = _ZERO
        for item in records:
            root_sequence += 1
            try:
                record = json.loads(bytes(item["record_json"]).decode("utf-8"))
                raw = bytes(item["record_json"])
                if not isinstance(record, dict) or rfc8785.dumps(record) != raw:
                    raise ValueError("noncanonical recovery root record")
                expected_fields = {
                    "format", "root_id", "witness_id", "namespace_id",
                    "root_sequence", "witness_sequence", "witness_record_digest",
                    "witness_previous_record_digest", "previous_root_record_digest",
                    "request_id",
                }
                if set(record) != expected_fields or record["format"] != _ROOT_FORMAT:
                    raise ValueError("recovery root record fields or format invalid")
                if (
                    record["root_id"] != self.root_id
                    or record["witness_id"] != witness_id
                    or record["namespace_id"] != namespace_id
                    or record["root_sequence"] != root_sequence
                    or record["witness_sequence"] != witness_sequence + 1
                    or record["previous_root_record_digest"] != root_digest
                    or record["witness_previous_record_digest"] != witness_digest
                    or item["root_sequence"] != root_sequence
                    or item["request_id"] != record["request_id"]
                ):
                    raise ValueError("recovery root chain continuity invalid")
                _digest(record["witness_record_digest"], "witness_record_digest")
                signature = bytes(item["signature"])
                Ed25519PublicKey.from_public_bytes(self.public_key).verify(
                    signature, _ROOT_DOMAIN + raw
                )
                root_digest = _sha256(raw)
                if (
                    item["root_record_digest"] != root_digest
                    or item["request_digest"] != self._request_digest(
                        record["witness_sequence"],
                        record["witness_record_digest"],
                        root_sequence - 1,
                        record["previous_root_record_digest"],
                    )
                ):
                    raise ValueError("recovery root record digest or request index invalid")
                witness_sequence += 1
                witness_digest = record["witness_record_digest"]
            except (UnicodeError, json.JSONDecodeError, ValueError, InvalidSignature, TypeError, KeyError) as exc:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_RECORD_CHAIN_OR_SIGNATURE_INVALID"
                ) from exc
        head = self._head_from_row({
            "root_id": self.root_id,
            "witness_id": witness_id,
            "namespace_id": namespace_id,
            **dict(row),
        })
        if (
            int(row["root_sequence"]) != root_sequence
            or int(row["witness_sequence"]) != witness_sequence
            or row["root_record_digest"] != root_digest
            or row["witness_record_digest"] != witness_digest
            or (root_sequence == 0 and (witness_sequence != 0 or root_digest != _ZERO or witness_digest != _ZERO))
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_HEAD_DOES_NOT_MATCH_SIGNED_CHAIN"
            )
        return head

    @staticmethod
    def _request_digest(
        witness_sequence: int,
        witness_record_digest: str,
        expected_root_sequence: int,
        expected_root_record_digest: str,
    ) -> str:
        value = {
            "format": "cnc-trusted-utc-source-sequence-recovery-root-request-v1",
            "witness_sequence": witness_sequence,
            "witness_record_digest": witness_record_digest,
            "expected_root_sequence": expected_root_sequence,
            "expected_root_record_digest": expected_root_record_digest,
        }
        return hashlib.sha256(_ROOT_DOMAIN + rfc8785.dumps(value)).hexdigest()

    def bootstrap(self, witness_id: str, namespace_id: str) -> WitnessRecoveryRootHead:
        """Explicitly provision the zero high-water; never perform TOFU in the adapter."""
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _identity(namespace_id, "namespace_id")
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            self._validate_config(connection)
            self._check_available()
            current = self._validate_history(connection, witness_id, namespace_id)
            if current is None:
                connection.execute(
                    "INSERT INTO root_heads VALUES(?,?,?,?,?,?)",
                    (witness_id, namespace_id, 0, _ZERO, 0, _ZERO),
                )
            connection.execute("COMMIT")
        except TrustedUtcSourceSequenceWitnessError:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        except sqlite3.Error as exc:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise TrustedUtcSourceSequenceWitnessUnavailable(
                "RECOVERY_ROOT_BOOTSTRAP_UNAVAILABLE"
            ) from exc
        finally:
            connection.close()
        head = self.read(witness_id, namespace_id)
        assert head is not None
        return head

    def read(
        self, witness_id: str, namespace_id: str
    ) -> WitnessRecoveryRootHead | None:
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _identity(namespace_id, "namespace_id")
        connection = self._connect()
        try:
            connection.execute("BEGIN")
            self._validate_config(connection)
            self._check_available()
            head = self._validate_history(connection, witness_id, namespace_id)
            connection.execute("COMMIT")
            return head
        except TrustedUtcSourceSequenceWitnessError:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        except sqlite3.Error as exc:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise TrustedUtcSourceSequenceWitnessUnavailable(
                "RECOVERY_ROOT_READ_UNAVAILABLE"
            ) from exc
        finally:
            connection.close()

    def advance(
        self,
        record: TrustedUtcSourceSequenceWitnessRecord,
        *,
        expected_root_sequence: int,
        expected_root_record_digest: str,
        request_id: str,
    ) -> WitnessRecoveryRootHead:
        if not isinstance(record, TrustedUtcSourceSequenceWitnessRecord):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_WITNESS_RECORD_REQUIRED"
            )
        _identity(request_id, "request_id")
        if (
            isinstance(expected_root_sequence, bool)
            or not isinstance(expected_root_sequence, int)
            or expected_root_sequence < 0
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_EXPECTED_SEQUENCE_INVALID"
            )
        _digest(expected_root_record_digest, "expected_root_record_digest")
        witness_id = record.witness_id
        namespace_id = record.namespace_id
        request_digest = self._request_digest(
            record.sequence,
            record.record_digest,
            expected_root_sequence,
            expected_root_record_digest,
        )

        # Phase 1: validate a consistent read snapshot and build the exact
        # canonical payload. This transaction is read-only and is closed
        # before any HSM/KMS network call is made.
        preflight = self._connect()
        try:
            preflight.execute("BEGIN")
            self._validate_config(preflight)
            self._check_available()
            current = self._validate_history(preflight, witness_id, namespace_id)
            if current is None:
                raise TrustedUtcSourceSequenceWitnessBootstrapRequired(
                    "RECOVERY_ROOT_EXPLICIT_BOOTSTRAP_REQUIRED"
                )
            existing = preflight.execute(
                "SELECT request_digest,root_sequence,root_record_digest,record_json "
                "FROM root_records WHERE witness_id=? AND namespace_id=? AND request_id=?",
                (witness_id, namespace_id, request_id),
            ).fetchone()
            if existing is not None:
                if existing["request_digest"] != request_digest:
                    raise TrustedUtcSourceSequenceWitnessConflict(
                        "RECOVERY_ROOT_REQUEST_ID_REUSE"
                    )
                original_raw = bytes(existing["record_json"])
                original = json.loads(original_raw.decode("utf-8"))
                replay_head = WitnessRecoveryRootHead(
                    root_id=self.root_id,
                    witness_id=witness_id,
                    namespace_id=namespace_id,
                    root_sequence=int(existing["root_sequence"]),
                    root_record_digest=existing["root_record_digest"],
                    witness_sequence=int(original["witness_sequence"]),
                    witness_record_digest=original["witness_record_digest"],
                )
                preflight.execute("COMMIT")
                self._mark_signing_operation_committed(
                    _ROOT_DOMAIN + original_raw, purpose="record"
                )
                return replay_head
            if (
                current.root_sequence != expected_root_sequence
                or current.root_record_digest != expected_root_record_digest
            ):
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "RECOVERY_ROOT_EXPECTED_HEAD_MISMATCH"
                )
            if (
                record.sequence != current.witness_sequence + 1
                or record.previous_record_digest != current.witness_record_digest
                or (current.witness_sequence == 0 and record.operation != "BOOTSTRAP")
                or (current.witness_sequence > 0 and record.operation != "ADVANCE")
            ):
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "RECOVERY_ROOT_WITNESS_SUCCESSOR_INVALID"
                )
            preflight_root_sequence = current.root_sequence + 1
            body = {
                "format": _ROOT_FORMAT,
                "root_id": self.root_id,
                "witness_id": witness_id,
                "namespace_id": namespace_id,
                "root_sequence": preflight_root_sequence,
                "witness_sequence": record.sequence,
                "witness_record_digest": record.record_digest,
                "witness_previous_record_digest": record.previous_record_digest,
                "previous_root_record_digest": current.root_record_digest,
                "request_id": request_id,
            }
            raw = rfc8785.dumps(body)
            signed_message = _ROOT_DOMAIN + raw
            root_record_digest = _sha256(raw)
            preflight_head = current
            preflight.execute("COMMIT")
        except TrustedUtcSourceSequenceWitnessError:
            if preflight.in_transaction:
                preflight.execute("ROLLBACK")
            raise
        except sqlite3.Error as exc:
            if preflight.in_transaction:
                preflight.execute("ROLLBACK")
            raise TrustedUtcSourceSequenceWitnessUnavailable(
                "RECOVERY_ROOT_PREFLIGHT_UNAVAILABLE"
            ) from exc
        finally:
            preflight.close()

        # Phase 2: durable journal intent + provider I/O. For HSM/KMS mode
        # this is deliberately outside every Root SQLite write transaction.
        signature = self._sign_payload(signed_message, purpose="record")

        # Phase 3: revalidate the head under the write lock, then atomically
        # append the signed record and compare-and-swap the Root high-water.
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            self._validate_config(connection)
            self._check_available()
            current = self._validate_history(connection, witness_id, namespace_id)
            if current is None:
                raise TrustedUtcSourceSequenceWitnessBootstrapRequired(
                    "RECOVERY_ROOT_EXPLICIT_BOOTSTRAP_REQUIRED"
                )
            existing = connection.execute(
                "SELECT request_digest,root_sequence,root_record_digest,record_json "
                "FROM root_records WHERE witness_id=? AND namespace_id=? AND request_id=?",
                (witness_id, namespace_id, request_id),
            ).fetchone()
            if existing is not None:
                if existing["request_digest"] != request_digest:
                    raise TrustedUtcSourceSequenceWitnessConflict(
                        "RECOVERY_ROOT_REQUEST_ID_REUSE"
                    )
                original = json.loads(bytes(existing["record_json"]).decode("utf-8"))
                replay_head = WitnessRecoveryRootHead(
                    root_id=self.root_id,
                    witness_id=witness_id,
                    namespace_id=namespace_id,
                    root_sequence=int(existing["root_sequence"]),
                    root_record_digest=existing["root_record_digest"],
                    witness_sequence=int(original["witness_sequence"]),
                    witness_record_digest=original["witness_record_digest"],
                )
                connection.execute("COMMIT")
                self._mark_signing_operation_committed(signed_message, purpose="record")
                return replay_head
            if (
                current.root_sequence != preflight_head.root_sequence
                or current.root_record_digest != preflight_head.root_record_digest
                or current.witness_sequence != preflight_head.witness_sequence
                or current.witness_record_digest != preflight_head.witness_record_digest
            ):
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "RECOVERY_ROOT_HEAD_CHANGED_DURING_EXTERNAL_SIGNING"
                )
            if (
                current.root_sequence != expected_root_sequence
                or current.root_record_digest != expected_root_record_digest
                or record.sequence != current.witness_sequence + 1
                or record.previous_record_digest != current.witness_record_digest
            ):
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "RECOVERY_ROOT_EXPECTED_HEAD_MISMATCH"
                )
            root_sequence = current.root_sequence + 1
            body = {
                "format": _ROOT_FORMAT,
                "root_id": self.root_id,
                "witness_id": witness_id,
                "namespace_id": namespace_id,
                "root_sequence": root_sequence,
                "witness_sequence": record.sequence,
                "witness_record_digest": record.record_digest,
                "witness_previous_record_digest": record.previous_record_digest,
                "previous_root_record_digest": current.root_record_digest,
                "request_id": request_id,
            }
            raw = rfc8785.dumps(body)
            if raw != signed_message[len(_ROOT_DOMAIN):] or root_sequence != preflight_root_sequence:
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "RECOVERY_ROOT_SIGNED_PAYLOAD_CHANGED"
                )
            root_record_digest = _sha256(raw)
            connection.execute(
                "INSERT INTO root_records VALUES(?,?,?,?,?,?,?,?)",
                (
                    witness_id,
                    namespace_id,
                    root_sequence,
                    request_id,
                    request_digest,
                    root_record_digest,
                    raw,
                    signature,
                ),
            )
            cursor = connection.execute(
                "UPDATE root_heads SET root_sequence=?,root_record_digest=?,"
                "witness_sequence=?,witness_record_digest=? "
                "WHERE witness_id=? AND namespace_id=? AND root_sequence=? "
                "AND root_record_digest=? AND witness_sequence=? "
                "AND witness_record_digest=?",
                (
                    root_sequence,
                    root_record_digest,
                    record.sequence,
                    record.record_digest,
                    witness_id,
                    namespace_id,
                    expected_root_sequence,
                    expected_root_record_digest,
                    record.sequence - 1,
                    record.previous_record_digest,
                ),
            )
            if cursor.rowcount != 1:
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "RECOVERY_ROOT_COMPARE_AND_SWAP_FAILED"
                )
            connection.execute("COMMIT")
        except TrustedUtcSourceSequenceWitnessError:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        except sqlite3.Error as exc:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise TrustedUtcSourceSequenceWitnessUnavailable(
                "RECOVERY_ROOT_ADVANCE_UNAVAILABLE"
            ) from exc
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

        self._mark_signing_operation_committed(signed_message, purpose="record")
        if self.after_commit_hook is not None:
            try:
                self.after_commit_hook("ADVANCE")
            except Exception as exc:
                raise TrustedUtcSourceSequenceWitnessUnavailable(
                    "RECOVERY_ROOT_RESPONSE_LOST_AFTER_COMMIT"
                ) from exc
        head = self.read(witness_id, namespace_id)
        assert head is not None
        return head

    @staticmethod
    def _signing_operation_id(message: bytes, *, purpose: str) -> str:
        return f"recovery-root-{purpose}-{hashlib.sha256(message).hexdigest()}"

    def _mark_signing_operation_committed(self, message: bytes, *, purpose: str) -> None:
        if self._signer is None:
            return
        mark_committed = getattr(self._signer, "mark_committed", None)
        if callable(mark_committed):
            operation_id = self._signing_operation_id(message, purpose=purpose)
            mark_committed(operation_id)

    def _sign_payload(self, message: bytes, *, purpose: str) -> bytes:
        """Sign once with the configured adapter and verify against the pinned key.

        The HSM/KMS path obtains fresh UTC from an injected trusted source. It
        never falls back to the legacy software-key path or retries an unknown
        provider outcome.
        """
        if not isinstance(message, bytes) or not message:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_SIGNING_MESSAGE_INVALID"
            )
        if self._signer is None:
            if self._signing_key is None:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_SOFTWARE_SIGNER_MISSING"
                )
            signature = self._signing_key.sign(message)
        else:
            trusted_now = self._trusted_utc_now()
            if not isinstance(trusted_now, str):
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_TRUSTED_UTC_RESULT_INVALID"
                )
            operation_id = self._signing_operation_id(message, purpose=purpose)
            result = self._signer.sign(
                message,
                operation_id=operation_id,
                trusted_now_utc=trusted_now,
            )
            result_key_id = getattr(result, "key_id", None)
            if result_key_id != self.signing_key_id:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_PROVIDER_RESULT_KEY_ID_MISMATCH"
                )
            signature = getattr(result, "signature", None)

        if not isinstance(signature, bytes) or len(signature) != 64:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_SIGNATURE_BYTES_INVALID"
            )
        try:
            Ed25519PublicKey.from_public_bytes(self.public_key).verify(
                signature, message
            )
        except (InvalidSignature, ValueError) as exc:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_PINNED_PUBLIC_KEY_SIGNATURE_INVALID"
            ) from exc
        return signature

    def sign_receipt(self, body: dict[str, Any]) -> str:
        """Sign a canonical transport receipt with the pinned Recovery Root key."""
        signed_message = _ROOT_RECEIPT_DOMAIN + rfc8785.dumps(dict(body))
        signature = self._sign_payload(signed_message, purpose="receipt")
        self._mark_signing_operation_committed(signed_message, purpose="receipt")
        return base64.b64encode(signature).decode("ascii")


class RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness:
    """Round139 Witness Protocol decorator enforcing a separately stored root head."""

    reference_only = True
    durable = True
    independent_fault_domain = False

    def __init__(self, witness, recovery_root) -> None:
        required = ("root_id", "signing_key_id", "public_key", "read", "bootstrap", "advance")
        if any(not hasattr(recovery_root, name) for name in required) or any(
            not callable(getattr(recovery_root, name, None))
            for name in ("read", "bootstrap", "advance")
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_ADAPTER_CONTRACT_REQUIRED"
            )
        witness_path = getattr(witness, "path", None)
        recovery_root_path = getattr(recovery_root, "path", None)
        if (
            witness_path is not None
            and recovery_root_path is not None
            and Path(witness_path).resolve() == Path(recovery_root_path).resolve()
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_AND_RECOVERY_ROOT_DATABASES_MUST_DIFFER"
            )
        self.witness = witness
        self.recovery_root = recovery_root
        self._lock = threading.RLock()

    @staticmethod
    def _recovery_request_id(record: TrustedUtcSourceSequenceWitnessRecord) -> str:
        return f"recover-{record.sequence}-{record.record_digest[:32]}"

    def _anchor_one(
        self,
        head: WitnessRecoveryRootHead,
        record: TrustedUtcSourceSequenceWitnessRecord,
    ) -> WitnessRecoveryRootHead:
        try:
            anchored = self.recovery_root.advance(
                record,
                expected_root_sequence=head.root_sequence,
                expected_root_record_digest=head.root_record_digest,
                request_id=self._recovery_request_id(record),
            )
        except TrustedUtcSourceSequenceWitnessConflict:
            refreshed = self.recovery_root.read(record.witness_id, record.namespace_id)
            if (
                refreshed is not None
                and refreshed.witness_sequence == record.sequence
                and refreshed.witness_record_digest == record.record_digest
            ):
                return refreshed
            raise
        if (
            anchored.witness_sequence != record.sequence
            or anchored.witness_record_digest != record.record_digest
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_ACKNOWLEDGED_DIFFERENT_WITNESS_HEAD"
            )
        return anchored

    def _reconcile(self, witness_id: str, namespace_id: str):
        head = self.recovery_root.read(witness_id, namespace_id)
        if head is None:
            raise TrustedUtcSourceSequenceWitnessBootstrapRequired(
                "RECOVERY_ROOT_EXPLICIT_BOOTSTRAP_REQUIRED"
            )
        local = self.witness.read(witness_id, namespace_id)
        if head.witness_sequence == 0:
            if local is None:
                return None
            if (
                local.sequence == 1
                and local.operation == "BOOTSTRAP"
                and local.previous_record_digest == _ZERO
            ):
                self._anchor_one(head, local)
                return local
            raise TrustedUtcSourceSequenceWitnessRollbackDetected(
                "RECOVERY_ROOT_LOCAL_WITNESS_FORK_OR_UNEXPECTED_GENESIS"
            )
        if local is None or local.sequence < head.witness_sequence:
            raise TrustedUtcSourceSequenceWitnessRollbackDetected(
                "RECOVERY_ROOT_WITNESS_ROLLBACK_DETECTED"
            )
        if local.sequence == head.witness_sequence:
            if local.record_digest != head.witness_record_digest:
                raise TrustedUtcSourceSequenceWitnessRollbackDetected(
                    "RECOVERY_ROOT_WITNESS_FORK_DETECTED"
                )
            return local
        if local.sequence == head.witness_sequence + 1:
            if local.previous_record_digest != head.witness_record_digest:
                raise TrustedUtcSourceSequenceWitnessRollbackDetected(
                    "RECOVERY_ROOT_UNANCHORED_SUCCESSOR_PREDECESSOR_MISMATCH"
                )
            if local.operation != "ADVANCE":
                raise TrustedUtcSourceSequenceWitnessRollbackDetected(
                    "RECOVERY_ROOT_UNEXPECTED_UNANCHORED_OPERATION"
                )
            self._anchor_one(head, local)
            return local
        raise TrustedUtcSourceSequenceWitnessRollbackDetected(
            "RECOVERY_ROOT_MULTIPLE_UNANCHORED_WITNESS_RECORDS"
        )

    def read(self, witness_id: str, namespace_id: str):
        with self._lock:
            return self._reconcile(witness_id, namespace_id)

    def initialize(self, checkpoint, *, request_id: str):
        with self._lock:
            self._reconcile(checkpoint.witness_id, checkpoint.namespace_id)
            record = self.witness.initialize(checkpoint, request_id=request_id)
            current = self._reconcile(checkpoint.witness_id, checkpoint.namespace_id)
            if current is None or current.record_digest != record.record_digest:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_BOOTSTRAP_ACK_MISMATCH"
                )
            return record

    def advance(
        self,
        checkpoint,
        *,
        expected_sequence: int,
        expected_record_digest: str,
        request_id: str,
    ):
        with self._lock:
            current = self._reconcile(checkpoint.witness_id, checkpoint.namespace_id)
            if current is None:
                raise TrustedUtcSourceSequenceWitnessBootstrapRequired(
                    "WITNESS_BOOTSTRAP_REQUIRED"
                )
            record = self.witness.advance(
                checkpoint,
                expected_sequence=expected_sequence,
                expected_record_digest=expected_record_digest,
                request_id=request_id,
            )
            anchored = self._reconcile(checkpoint.witness_id, checkpoint.namespace_id)
            if anchored is None or anchored.record_digest != record.record_digest:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_ADVANCE_ACK_MISMATCH"
                )
            return record
