#!/usr/bin/env python3
"""Durable HSM/KMS signing intent journal and unknown-outcome coordinator.

The journal stores only public key identity, the exact signing payload and
public signature result. It never stores private-key material. A separate
SQLite file is required so the intent is committed before provider I/O.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_lifecycle import (
    StatusAuthorityPinSetCheckpoint,
    StatusAuthorityPinSetJournal,
    StatusLifecycleError,
)

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_signer import (
    HsmKmsProviderOutcomeUnknown,
    HsmKmsProviderSignatureError,
    HsmKmsSigningError,
    NonExportableEd25519HsmKmsSigningAdapter,
    VerifiedHsmKmsSignature,
    VerifiedProviderOperationStatus,
    provider_operation_status_proof_digest,
    provider_operation_status_proof_signing_bytes,
)

_APPLICATION_ID = 0x43484A31
_SCHEMA_VERSION = 3
_STATUS_PINSET_SCHEMA_VERSION = 5
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,255}\Z")
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_ALLOWED_PURPOSES = frozenset({"record", "receipt"})
_ALLOWED_STATES = frozenset({
    "PREPARED", "DISPATCHING", "UNKNOWN", "SIGNED", "COMMITTED", "FAILED_FINAL"
})


class HsmKmsOperationJournalError(RuntimeError):
    """Persistent signer journal failed closed."""


@dataclass(frozen=True)
class SigningOperationRecord:
    operation_id: str
    root_id: str
    purpose: str
    provider_id: str
    provider_account_id: str
    operation_lookup_contract_id: str
    key_id: str
    key_version: str
    key_epoch: int
    public_key_sha256: str
    message_sha256: str
    message: bytes
    state: str
    dispatch_count: int
    signature: bytes | None
    signature_metadata: dict[str, Any] | None
    last_error_code: str | None
    created_at_utc: str
    updated_at_utc: str


@dataclass(frozen=True)
class SigningOperationStatusProofRecord:
    proof_id: str
    operation_id: str
    request_nonce: str
    proof_digest: str
    status: str
    status_authority_id: str
    proof_body: bytes
    proof_signature: bytes
    issued_at_utc: str
    expires_at_utc: str
    recorded_at_utc: str
    status_key_id: str = ""
    status_key_version: str = ""
    status_key_epoch: int = 0
    status_pinset_sequence: int = 0
    status_pinset_digest: str = ""
    verified_at_utc: str = ""


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise HsmKmsOperationJournalError(f"{field.upper()}_INVALID")
    return value


def _now_utc() -> str:
    # Audit timestamp only; never used to validate attestation freshness.
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _signature_metadata(result: VerifiedHsmKmsSignature) -> dict[str, Any]:
    return {
        "provider_id": result.provider_id,
        "provider_account_id": result.provider_account_id,
        "key_id": result.key_id,
        "key_version": result.key_version,
        "algorithm": result.algorithm,
        "key_epoch": result.key_epoch,
        "public_key_sha256": result.public_key_sha256,
        "operation_id": result.operation_id,
        "message_sha256": result.message_sha256,
        "signature_sha256": result.signature_sha256,
        "attestation_id": result.attestation_id,
        "attestation_digest": result.attestation_digest,
        "attestation_authority_id": result.attestation_authority_id,
        "attestation_verified": result.attestation_verified,
        "cryptographic_signature_verified": result.cryptographic_signature_verified,
    }


class HsmKmsSigningOperationJournal:
    """Append-audited state journal pinned to one Recovery Root and one key epoch."""

    reference_only = True
    durable_sqlite = True

    def __init__(
        self,
        database: str | Path,
        *,
        root_id: str,
        provider_id: str,
        provider_account_id: str,
        key_id: str,
        key_version: str,
        key_epoch: int,
        public_key: bytes,
        operation_lookup_contract_id: str,
        status_authority_id: str,
        status_key_id: str,
        status_key_version: str,
        status_key_epoch: int,
        status_public_key: bytes,
        status_authority_pinset_journal: StatusAuthorityPinSetJournal | None = None,
        status_authority_pinset_checkpoint_provider: Callable[
            [], StatusAuthorityPinSetCheckpoint
        ] | None = None,
        timeout: float = 5.0,
    ) -> None:
        self.path = Path(database).expanduser().resolve()
        if str(database) == ":memory:" or not self.path.name:
            raise HsmKmsOperationJournalError("FILE_DATABASE_REQUIRED")
        self.root_id = _identity(root_id, "root_id")
        self.provider_id = _identity(provider_id, "provider_id")
        self.provider_account_id = _identity(provider_account_id, "provider_account_id")
        self.key_id = _identity(key_id, "key_id")
        self.key_version = _identity(key_version, "key_version")
        self.operation_lookup_contract_id = _identity(
            operation_lookup_contract_id, "operation_lookup_contract_id"
        )
        self.status_authority_id = _identity(status_authority_id, "status_authority_id")
        self.status_key_id = _identity(status_key_id, "status_key_id")
        self.status_key_version = _identity(status_key_version, "status_key_version")
        if isinstance(status_key_epoch, bool) or not isinstance(status_key_epoch, int) or status_key_epoch < 1:
            raise HsmKmsOperationJournalError("STATUS_KEY_EPOCH_INVALID")
        if not isinstance(status_public_key, bytes) or len(status_public_key) != 32:
            raise HsmKmsOperationJournalError("STATUS_PUBLIC_KEY_INVALID")
        try:
            Ed25519PublicKey.from_public_bytes(status_public_key)
        except ValueError as exc:
            raise HsmKmsOperationJournalError("STATUS_PUBLIC_KEY_INVALID") from exc
        self.status_key_epoch = status_key_epoch
        self.status_public_key = status_public_key
        self.status_public_key_sha256 = hashlib.sha256(status_public_key).hexdigest()
        if status_authority_pinset_journal is None:
            if status_authority_pinset_checkpoint_provider is not None:
                raise HsmKmsOperationJournalError(
                    "STATUS_PINSET_CHECKPOINT_PROVIDER_WITHOUT_JOURNAL"
                )
        else:
            if not isinstance(status_authority_pinset_journal, StatusAuthorityPinSetJournal):
                raise HsmKmsOperationJournalError("STATUS_AUTHORITY_PINSET_JOURNAL_REQUIRED")
            if not callable(status_authority_pinset_checkpoint_provider):
                raise HsmKmsOperationJournalError(
                    "STATUS_AUTHORITY_PINSET_EXTERNAL_CHECKPOINT_PROVIDER_REQUIRED"
                )
            genesis_active = next(
                (item for item in status_authority_pinset_journal.genesis.keys if item.state == "ACTIVE"),
                None,
            )
            if (
                status_authority_pinset_journal.genesis.provider_id != self.provider_id
                or status_authority_pinset_journal.genesis.provider_account_id != self.provider_account_id
                or status_authority_pinset_journal.genesis.authority_id != self.status_authority_id
                or genesis_active is None
                or genesis_active.key_id != self.status_key_id
                or genesis_active.key_version != self.status_key_version
                or genesis_active.key_epoch != self.status_key_epoch
                or hashlib.sha256(genesis_active.public_key).hexdigest() != self.status_public_key_sha256
            ):
                raise HsmKmsOperationJournalError("STATUS_AUTHORITY_PINSET_GENESIS_IDENTITY_MISMATCH")
        self.status_authority_pinset_journal = status_authority_pinset_journal
        self.status_authority_pinset_checkpoint_provider = status_authority_pinset_checkpoint_provider
        self.schema_version = (
            _STATUS_PINSET_SCHEMA_VERSION
            if status_authority_pinset_journal is not None
            else _SCHEMA_VERSION
        )
        if isinstance(key_epoch, bool) or not isinstance(key_epoch, int) or key_epoch < 1:
            raise HsmKmsOperationJournalError("KEY_EPOCH_INVALID")
        if not isinstance(public_key, bytes) or len(public_key) != 32:
            raise HsmKmsOperationJournalError("PUBLIC_KEY_INVALID")
        try:
            Ed25519PublicKey.from_public_bytes(public_key)
        except ValueError as exc:
            raise HsmKmsOperationJournalError("PUBLIC_KEY_INVALID") from exc
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0 or timeout > 120:
            raise HsmKmsOperationJournalError("SQLITE_TIMEOUT_INVALID")
        self.key_epoch = key_epoch
        self.public_key_sha256 = hashlib.sha256(public_key).hexdigest()
        self.timeout = float(timeout)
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

    def _restrict_permissions(self) -> None:
        for candidate in (self.path, Path(str(self.path) + "-wal"), Path(str(self.path) + "-shm")):
            if candidate.exists():
                try:
                    os.chmod(candidate, 0o600)
                except OSError:
                    pass

    def _initialize(self) -> None:
        connection = self._connect()
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            app_id = int(connection.execute("PRAGMA application_id").fetchone()[0])
            if version == 0:
                tables = connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
                if tables or app_id not in {0, _APPLICATION_ID}:
                    raise HsmKmsOperationJournalError("UNVERSIONED_DATABASE_NOT_EMPTY")
                connection.executescript("""
                    BEGIN EXCLUSIVE;
                    CREATE TABLE journal_config (
                        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                        provider_id TEXT NOT NULL,
                        provider_account_id TEXT NOT NULL,
                        root_id TEXT NOT NULL,
                        key_id TEXT NOT NULL,
                        key_version TEXT NOT NULL,
                        key_epoch INTEGER NOT NULL,
                        public_key_sha256 TEXT NOT NULL,
                        operation_lookup_contract_id TEXT NOT NULL,
                        status_authority_id TEXT NOT NULL,
                        status_key_id TEXT NOT NULL,
                        status_key_version TEXT NOT NULL,
                        status_key_epoch INTEGER NOT NULL,
                        status_public_key_sha256 TEXT NOT NULL,
                        schema_version INTEGER NOT NULL
                    );
                    CREATE TABLE signing_operations (
                        operation_id TEXT PRIMARY KEY,
                        root_id TEXT NOT NULL,
                        purpose TEXT NOT NULL,
                        provider_id TEXT NOT NULL,
                        provider_account_id TEXT NOT NULL,
                        operation_lookup_contract_id TEXT NOT NULL,
                        key_id TEXT NOT NULL,
                        key_version TEXT NOT NULL,
                        key_epoch INTEGER NOT NULL,
                        public_key_sha256 TEXT NOT NULL,
                        message_sha256 TEXT NOT NULL,
                        message BLOB NOT NULL,
                        state TEXT NOT NULL,
                        dispatch_count INTEGER NOT NULL,
                        signature BLOB,
                        signature_metadata_json BLOB,
                        last_error_code TEXT,
                        created_at_utc TEXT NOT NULL,
                        updated_at_utc TEXT NOT NULL
                    );
                    CREATE TABLE operation_events (
                        event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        operation_id TEXT NOT NULL REFERENCES signing_operations(operation_id),
                        from_state TEXT,
                        to_state TEXT NOT NULL,
                        detail_code TEXT NOT NULL,
                        occurred_at_utc TEXT NOT NULL
                    );
                    CREATE TABLE operation_status_proofs (
                        proof_id TEXT PRIMARY KEY,
                        operation_id TEXT NOT NULL REFERENCES signing_operations(operation_id),
                        request_nonce TEXT NOT NULL UNIQUE,
                        proof_digest TEXT NOT NULL,
                        status TEXT NOT NULL,
                        status_authority_id TEXT NOT NULL,
                        proof_body BLOB NOT NULL,
                        proof_signature BLOB NOT NULL,
                        issued_at_utc TEXT NOT NULL,
                        expires_at_utc TEXT NOT NULL,
                        recorded_at_utc TEXT NOT NULL,
                        UNIQUE(operation_id, request_nonce)
                    );
                    CREATE INDEX signing_operations_state_idx
                        ON signing_operations(state, updated_at_utc);
                    CREATE INDEX operation_status_proofs_operation_idx
                        ON operation_status_proofs(operation_id, recorded_at_utc);
                    CREATE TRIGGER operation_events_no_update
                        BEFORE UPDATE ON operation_events BEGIN
                            SELECT RAISE(ABORT,'operation events are append-only');
                        END;
                    CREATE TRIGGER operation_events_no_delete
                        BEFORE DELETE ON operation_events BEGIN
                            SELECT RAISE(ABORT,'operation events are append-only');
                        END;
                    CREATE TRIGGER signing_operations_no_delete
                        BEFORE DELETE ON signing_operations BEGIN
                            SELECT RAISE(ABORT,'signing operations are retained');
                        END;
                    CREATE TRIGGER operation_status_proofs_no_update
                        BEFORE UPDATE ON operation_status_proofs BEGIN
                            SELECT RAISE(ABORT,'operation status proofs are append-only');
                        END;
                    CREATE TRIGGER operation_status_proofs_no_delete
                        BEFORE DELETE ON operation_status_proofs BEGIN
                            SELECT RAISE(ABORT,'operation status proofs are retained');
                        END;
                    CREATE TRIGGER signing_operations_identity_immutable
                        BEFORE UPDATE OF operation_id,root_id,purpose,provider_id,
                                         provider_account_id,operation_lookup_contract_id,
                                         key_id,key_version,
                                         key_epoch,public_key_sha256,message_sha256,message,
                                         created_at_utc
                        ON signing_operations BEGIN
                            SELECT RAISE(ABORT,'signing operation identity is immutable');
                        END;
                    INSERT INTO journal_config(
                        singleton,provider_id,provider_account_id,root_id,key_id,
                        key_version,key_epoch,public_key_sha256,
                        operation_lookup_contract_id,status_authority_id,status_key_id,
                        status_key_version,status_key_epoch,status_public_key_sha256,
                        schema_version
                    ) VALUES(1,'','','','','',1,'','','','','',1,'',3);
                    PRAGMA application_id=1128811057;
                    PRAGMA user_version=3;
                    COMMIT;
                """)
                connection.execute(
                    "UPDATE journal_config SET provider_id=?,provider_account_id=?,"
                    "root_id=?,key_id=?,key_version=?,key_epoch=?,public_key_sha256=?,"
                    "operation_lookup_contract_id=?,status_authority_id=?,status_key_id=?,"
                    "status_key_version=?,status_key_epoch=?,status_public_key_sha256=? "
                    "WHERE singleton=1",
                    (
                        self.provider_id, self.provider_account_id, self.root_id,
                        self.key_id, self.key_version, self.key_epoch,
                        self.public_key_sha256, self.operation_lookup_contract_id,
                        self.status_authority_id, self.status_key_id,
                        self.status_key_version, self.status_key_epoch,
                        self.status_public_key_sha256,
                    ),
                )
                connection.commit()
                if self.schema_version == _STATUS_PINSET_SCHEMA_VERSION:
                    connection.execute(
                        "ALTER TABLE journal_config ADD COLUMN status_pinset_genesis_digest "
                        "TEXT NOT NULL DEFAULT ''"
                    )
                    connection.execute(
                        "ALTER TABLE journal_config ADD COLUMN status_pinset_update_signer_sha256 "
                        "TEXT NOT NULL DEFAULT ''"
                    )
                    connection.execute(
                        "ALTER TABLE operation_status_proofs ADD COLUMN verified_at_utc "
                        "TEXT NOT NULL DEFAULT ''"
                    )
                    connection.execute(
                        "ALTER TABLE operation_status_proofs ADD COLUMN status_key_id "
                        "TEXT NOT NULL DEFAULT ''"
                    )
                    connection.execute(
                        "ALTER TABLE operation_status_proofs ADD COLUMN status_key_version "
                        "TEXT NOT NULL DEFAULT ''"
                    )
                    connection.execute(
                        "ALTER TABLE operation_status_proofs ADD COLUMN status_key_epoch "
                        "INTEGER NOT NULL DEFAULT 0"
                    )
                    connection.execute(
                        "ALTER TABLE operation_status_proofs ADD COLUMN status_pinset_sequence "
                        "INTEGER NOT NULL DEFAULT 0"
                    )
                    connection.execute(
                        "ALTER TABLE operation_status_proofs ADD COLUMN status_pinset_digest "
                        "TEXT NOT NULL DEFAULT ''"
                    )
                    connection.execute(
                        "UPDATE journal_config SET status_pinset_genesis_digest=?,"
                        "status_pinset_update_signer_sha256=?,schema_version=? WHERE singleton=1",
                        (
                            self.status_authority_pinset_journal.genesis.digest,
                            hashlib.sha256(
                                self.status_authority_pinset_journal.trust_anchor.update_signer_public_key
                            ).hexdigest(),
                            _STATUS_PINSET_SCHEMA_VERSION,
                        ),
                    )
                    connection.execute(f"PRAGMA user_version={_STATUS_PINSET_SCHEMA_VERSION}")
            elif version in {1, 2} and app_id == _APPLICATION_ID:
                raise HsmKmsOperationJournalError(
                    f"LEGACY_JOURNAL_V{version}_REQUIRES_STATUS_PROOF_RECONCILIATION"
                )
            elif version == _SCHEMA_VERSION and self.schema_version == _STATUS_PINSET_SCHEMA_VERSION:
                raise HsmKmsOperationJournalError(
                    "LEGACY_JOURNAL_V3_REQUIRES_STATUS_PINSET_RECONCILIATION"
                )
            elif version == 4 and self.schema_version == _STATUS_PINSET_SCHEMA_VERSION:
                raise HsmKmsOperationJournalError(
                    "LEGACY_JOURNAL_V4_REQUIRES_STATUS_PROOF_ARCHIVE_RECONCILIATION"
                )
            elif version == _STATUS_PINSET_SCHEMA_VERSION and self.schema_version != _STATUS_PINSET_SCHEMA_VERSION:
                raise HsmKmsOperationJournalError("STATUS_PINSET_JOURNAL_REQUIRED_FOR_SCHEMA_V5")
            elif version != self.schema_version or app_id != _APPLICATION_ID:
                raise HsmKmsOperationJournalError("SCHEMA_OR_APPLICATION_ID_INVALID")
            self._validate_config(connection)
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()
            self._restrict_permissions()

    def _validate_config(self, connection: sqlite3.Connection) -> None:
        row = connection.execute(
            "SELECT * FROM journal_config WHERE singleton=1"
        ).fetchone()
        if row is None or (
            row["provider_id"] != self.provider_id
            or row["provider_account_id"] != self.provider_account_id
            or row["root_id"] != self.root_id
            or row["key_id"] != self.key_id
            or row["key_version"] != self.key_version
            or int(row["key_epoch"]) != self.key_epoch
            or row["public_key_sha256"] != self.public_key_sha256
            or row["operation_lookup_contract_id"] != self.operation_lookup_contract_id
            or row["status_authority_id"] != self.status_authority_id
            or row["status_key_id"] != self.status_key_id
            or row["status_key_version"] != self.status_key_version
            or int(row["status_key_epoch"]) != self.status_key_epoch
            or row["status_public_key_sha256"] != self.status_public_key_sha256
            or int(row["schema_version"]) != self.schema_version
        ):
            raise HsmKmsOperationJournalError("PINNED_JOURNAL_IDENTITY_DRIFT")
        if self.schema_version == _STATUS_PINSET_SCHEMA_VERSION:
            if (
                row["status_pinset_genesis_digest"]
                != self.status_authority_pinset_journal.genesis.digest
                or row["status_pinset_update_signer_sha256"]
                != hashlib.sha256(
                    self.status_authority_pinset_journal.trust_anchor.update_signer_public_key
                ).hexdigest()
            ):
                raise HsmKmsOperationJournalError("STATUS_PINSET_JOURNAL_IDENTITY_DRIFT")

    def _event(
        self,
        connection: sqlite3.Connection,
        operation_id: str,
        old_state: str | None,
        new_state: str,
        detail_code: str,
    ) -> None:
        connection.execute(
            "INSERT INTO operation_events(operation_id,from_state,to_state,detail_code,occurred_at_utc) "
            "VALUES(?,?,?,?,?)",
            (operation_id, old_state, new_state, detail_code, _now_utc()),
        )

    def _record(self, row: sqlite3.Row | None) -> SigningOperationRecord | None:
        if row is None:
            return None
        try:
            metadata = (
                json.loads(bytes(row["signature_metadata_json"]).decode("utf-8"))
                if row["signature_metadata_json"] is not None else None
            )
            return SigningOperationRecord(
                operation_id=row["operation_id"],
                root_id=row["root_id"],
                purpose=row["purpose"],
                provider_id=row["provider_id"],
                provider_account_id=row["provider_account_id"],
                operation_lookup_contract_id=row["operation_lookup_contract_id"],
                key_id=row["key_id"],
                key_version=row["key_version"],
                key_epoch=int(row["key_epoch"]),
                public_key_sha256=row["public_key_sha256"],
                message_sha256=row["message_sha256"],
                message=bytes(row["message"]),
                state=row["state"],
                dispatch_count=int(row["dispatch_count"]),
                signature=bytes(row["signature"]) if row["signature"] is not None else None,
                signature_metadata=metadata,
                last_error_code=row["last_error_code"],
                created_at_utc=row["created_at_utc"],
                updated_at_utc=row["updated_at_utc"],
            )
        except (UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
            raise HsmKmsOperationJournalError("JOURNAL_RECORD_CORRUPT") from exc

    def get(self, operation_id: str) -> SigningOperationRecord | None:
        operation_id = _identity(operation_id, "operation_id")
        connection = self._connect()
        try:
            self._validate_config(connection)
            return self._record(connection.execute(
                "SELECT * FROM signing_operations WHERE operation_id=?",
                (operation_id,),
            ).fetchone())
        finally:
            connection.close()

    def prepare(self, operation_id: str, purpose: str, message: bytes) -> SigningOperationRecord:
        operation_id = _identity(operation_id, "operation_id")
        if purpose not in _ALLOWED_PURPOSES:
            raise HsmKmsOperationJournalError("PURPOSE_INVALID")
        if not isinstance(message, bytes) or not message:
            raise HsmKmsOperationJournalError("MESSAGE_MUST_BE_NONEMPTY_BYTES")
        message_sha256 = hashlib.sha256(message).hexdigest()
        now = _now_utc()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            self._validate_config(connection)
            row = connection.execute(
                "SELECT * FROM signing_operations WHERE operation_id=?",
                (operation_id,),
            ).fetchone()
            if row is None:
                connection.execute(
                    "INSERT INTO signing_operations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        operation_id, self.root_id, purpose,
                        self.provider_id, self.provider_account_id,
                        self.operation_lookup_contract_id, self.key_id, self.key_version,
                        self.key_epoch, self.public_key_sha256, message_sha256, message,
                        "PREPARED", 0, None, None, None, now, now,
                    ),
                )
                self._event(connection, operation_id, None, "PREPARED", "INTENT_DURABLE")
            else:
                if (
                    row["root_id"] != self.root_id
                    or row["purpose"] != purpose
                    or row["provider_id"] != self.provider_id
                    or row["provider_account_id"] != self.provider_account_id
                    or row["operation_lookup_contract_id"] != self.operation_lookup_contract_id
                    or row["key_id"] != self.key_id
                    or row["key_version"] != self.key_version
                    or int(row["key_epoch"]) != self.key_epoch
                    or row["public_key_sha256"] != self.public_key_sha256
                    or row["message_sha256"] != message_sha256
                    or bytes(row["message"]) != message
                ):
                    raise HsmKmsOperationJournalError("OPERATION_ID_REUSE_WITH_DIFFERENT_PAYLOAD")
            connection.execute("COMMIT")
            self._restrict_permissions()
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()
        result = self.get(operation_id)
        if result is None:
            raise HsmKmsOperationJournalError("PREPARED_OPERATION_MISSING")
        return result

    def claim_dispatch(self, operation_id: str) -> bool:
        operation_id = _identity(operation_id, "operation_id")
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            self._validate_config(connection)
            row = connection.execute(
                "SELECT state,dispatch_count FROM signing_operations WHERE operation_id=?",
                (operation_id,),
            ).fetchone()
            if row is None:
                raise HsmKmsOperationJournalError("OPERATION_NOT_PREPARED")
            if row["state"] != "PREPARED":
                connection.execute("COMMIT")
                return False
            connection.execute(
                "UPDATE signing_operations SET state='DISPATCHING',dispatch_count=?,"
                "updated_at_utc=?,last_error_code=NULL WHERE operation_id=?",
                (int(row["dispatch_count"]) + 1, _now_utc(), operation_id),
            )
            self._event(connection, operation_id, "PREPARED", "DISPATCHING", "PROVIDER_CALL_CLAIMED")
            connection.execute("COMMIT")
            self._restrict_permissions()
            return True
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    def mark_unknown(self, operation_id: str, detail_code: str) -> None:
        self._transition(
            operation_id,
            {"DISPATCHING", "UNKNOWN"},
            "UNKNOWN",
            detail_code,
            terminal_noop={"SIGNED", "COMMITTED", "FAILED_FINAL"},
        )

    def mark_failed_final(self, operation_id: str, detail_code: str) -> None:
        self._transition(
            operation_id,
            {"DISPATCHING", "UNKNOWN"},
            "FAILED_FINAL",
            detail_code,
            terminal_noop={"SIGNED", "COMMITTED"},
        )

    def rearm_after_confirmed_not_found(
        self,
        operation_id: str,
        *,
        confirmed_not_found: bool,
        approval_ref: str,
    ) -> None:
        if confirmed_not_found is not True:
            raise HsmKmsOperationJournalError("EXPLICIT_NOT_FOUND_CONFIRMATION_REQUIRED")
        approval_ref = _identity(approval_ref, "approval_ref")
        self._transition(
            operation_id, {"DISPATCHING", "UNKNOWN"}, "PREPARED",
            "OPERATOR_REARM_AFTER_PROVIDER_CONFIRMED_NOT_FOUND:" + approval_ref,
        )

    def mark_signed(self, operation_id: str, result: VerifiedHsmKmsSignature) -> None:
        operation_id = _identity(operation_id, "operation_id")
        if not isinstance(result, VerifiedHsmKmsSignature):
            raise HsmKmsOperationJournalError("VERIFIED_SIGNATURE_RESULT_REQUIRED")
        if (
            result.operation_id != operation_id
            or result.provider_id != self.provider_id
            or result.provider_account_id != self.provider_account_id
            or result.key_id != self.key_id
            or result.key_version != self.key_version
            or result.key_epoch != self.key_epoch
            or result.public_key_sha256 != self.public_key_sha256
            or result.algorithm != "Ed25519"
            or result.attestation_verified is not True
            or result.cryptographic_signature_verified is not True
            or not isinstance(result.signature, bytes)
            or len(result.signature) != 64
            or result.signature_sha256 != hashlib.sha256(result.signature).hexdigest()
            or not isinstance(result.attestation_id, str)
            or not result.attestation_id
            or not isinstance(result.attestation_digest, str)
            or not _DIGEST_RE.fullmatch(result.attestation_digest)
        ):
            raise HsmKmsOperationJournalError("VERIFIED_SIGNATURE_IDENTITY_MISMATCH")
        metadata = json.dumps(_signature_metadata(result), sort_keys=True, separators=(",", ":")).encode()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            self._validate_config(connection)
            row = connection.execute(
                "SELECT state,message_sha256 FROM signing_operations WHERE operation_id=?",
                (operation_id,),
            ).fetchone()
            if row is None:
                raise HsmKmsOperationJournalError("SIGNATURE_RESULT_STATE_INVALID")
            if row["state"] in {"SIGNED", "COMMITTED"}:
                saved = connection.execute(
                    "SELECT signature,signature_metadata_json FROM signing_operations WHERE operation_id=?",
                    (operation_id,),
                ).fetchone()
                if bytes(saved["signature"]) != result.signature:
                    raise HsmKmsOperationJournalError("SIGNATURE_RESULT_CONFLICT")
                connection.execute("COMMIT")
                return
            if row["state"] not in {"DISPATCHING", "UNKNOWN"}:
                raise HsmKmsOperationJournalError("SIGNATURE_RESULT_STATE_INVALID")
            if row["message_sha256"] != result.message_sha256:
                raise HsmKmsOperationJournalError("SIGNATURE_RESULT_MESSAGE_MISMATCH")
            old = row["state"]
            connection.execute(
                "UPDATE signing_operations SET state='SIGNED',signature=?,"
                "signature_metadata_json=?,updated_at_utc=?,last_error_code=NULL "
                "WHERE operation_id=?",
                (result.signature, metadata, _now_utc(), operation_id),
            )
            self._event(connection, operation_id, old, "SIGNED", "PROVIDER_SIGNATURE_VERIFIED_AND_DURABLE")
            connection.execute("COMMIT")
            self._restrict_permissions()
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    def record_status_proof(
        self,
        operation_id: str,
        status: VerifiedProviderOperationStatus,
    ) -> SigningOperationStatusProofRecord:
        """Persist a successfully verified, nonce-bound Provider status proof."""
        operation_id = _identity(operation_id, "operation_id")
        if not isinstance(status, VerifiedProviderOperationStatus):
            raise HsmKmsOperationJournalError("VERIFIED_PROVIDER_STATUS_PROOF_REQUIRED")
        if (
            status.operation_id != operation_id
            or status.provider_id != self.provider_id
            or status.provider_account_id != self.provider_account_id
            or status.status_authority_id != self.status_authority_id
            or status.lookup_contract_id != self.operation_lookup_contract_id
            or status.key_id != self.key_id
            or status.key_version != self.key_version
            or status.key_epoch != self.key_epoch
            or (
                self.schema_version == _SCHEMA_VERSION
                and (
                    status.status_key_id != self.status_key_id
                    or status.status_key_version != self.status_key_version
                    or status.status_key_epoch != self.status_key_epoch
                )
            )
            or (
                self.schema_version == _STATUS_PINSET_SCHEMA_VERSION
                and (
                    not _DIGEST_RE.fullmatch(status.status_pinset_digest)
                    or status.status_pinset_sequence < 0
                    or not status.status_key_id
                    or not status.status_key_version
                    or status.status_key_epoch < 1
                    or not status.verified_at_utc
                )
            )
            or not _DIGEST_RE.fullmatch(status.request_nonce)
            or not _DIGEST_RE.fullmatch(status.proof_digest)
            or not isinstance(status.proof_signature, bytes)
            or len(status.proof_signature) != 64
            or not isinstance(status.proof_body, bytes)
            or not status.proof_body
        ):
            raise HsmKmsOperationJournalError("STATUS_PROOF_JOURNAL_BINDING_MISMATCH")
        try:
            body = json.loads(status.proof_body.decode("utf-8"))
            digest = provider_operation_status_proof_digest(body)
        except (UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
            raise HsmKmsOperationJournalError("STATUS_PROOF_BODY_INVALID") from exc
        if (
            digest != status.proof_digest
            or body.get("proof_id") != status.proof_id
            or body.get("request_nonce") != status.request_nonce
            or body.get("status") != status.status
            or body.get("message_sha256") != status.message_sha256
            or body.get("authority_id") != status.status_authority_id
            or body.get("status_key_id") != (
                status.status_key_id if self.schema_version == _STATUS_PINSET_SCHEMA_VERSION
                else self.status_key_id
            )
            or body.get("status_key_version") != (
                status.status_key_version if self.schema_version == _STATUS_PINSET_SCHEMA_VERSION
                else self.status_key_version
            )
            or body.get("status_key_epoch") != (
                status.status_key_epoch if self.schema_version == _STATUS_PINSET_SCHEMA_VERSION
                else self.status_key_epoch
            )
            or body.get("provider_id") != self.provider_id
            or body.get("provider_account_id") != self.provider_account_id
            or body.get("lookup_contract_id") != self.operation_lookup_contract_id
            or body.get("operation_id") != operation_id
            or body.get("key_id") != self.key_id
            or body.get("key_version") != self.key_version
            or body.get("key_epoch") != self.key_epoch
            or body.get("failure_code") != status.failure_code
            or body.get("not_found_is_final") is not status.not_found_is_final
            or body.get("result_signature_sha256") != (
                status.signature.signature_sha256
                if isinstance(status.signature, VerifiedHsmKmsSignature)
                else None
            )
            or body.get("issued_at_utc") != status.proof_issued_at_utc
            or body.get("expires_at_utc") != status.proof_expires_at_utc
        ):
            raise HsmKmsOperationJournalError("STATUS_PROOF_BODY_DIGEST_MISMATCH")
        proof_public_key = self.status_public_key
        if self.schema_version == _STATUS_PINSET_SCHEMA_VERSION:
            try:
                pinset = self.status_authority_pinset_journal.refresh(
                    self.status_authority_pinset_checkpoint_provider()
                )
                lifecycle_key = pinset.authorize_key(
                    key_id=status.status_key_id,
                    key_version=status.status_key_version,
                    key_epoch=status.status_key_epoch,
                    proof_issued_at_utc=status.proof_issued_at_utc,
                    trusted_now_utc=status.verified_at_utc,
                )
            except Exception as exc:
                raise HsmKmsOperationJournalError(
                    "STATUS_PINSET_KEY_OR_CHECKPOINT_REVALIDATION_FAILED"
                ) from exc
            if (
                pinset.sequence != status.status_pinset_sequence
                or pinset.digest != status.status_pinset_digest
            ):
                raise HsmKmsOperationJournalError("STATUS_PINSET_HEAD_CHANGED_BEFORE_PROOF_INSERT")
            proof_public_key = lifecycle_key.public_key
        try:
            Ed25519PublicKey.from_public_bytes(proof_public_key).verify(
                status.proof_signature,
                provider_operation_status_proof_signing_bytes(body),
            )
        except Exception as exc:
            raise HsmKmsOperationJournalError(
                "STATUS_PROOF_SIGNATURE_REVERIFICATION_FAILED"
            ) from exc
        recorded = _now_utc()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            self._validate_config(connection)
            operation = connection.execute(
                "SELECT state,root_id,provider_id,provider_account_id,message_sha256,"
                "operation_lookup_contract_id,key_id,key_version,key_epoch "
                "FROM signing_operations WHERE operation_id=?",
                (operation_id,),
            ).fetchone()
            if operation is None or operation["state"] not in {"DISPATCHING", "UNKNOWN"}:
                raise HsmKmsOperationJournalError("STATUS_PROOF_OPERATION_STATE_INVALID")
            if (
                operation["root_id"] != self.root_id
                or operation["provider_id"] != self.provider_id
                or operation["provider_account_id"] != self.provider_account_id
                or operation["message_sha256"] != status.message_sha256
                or operation["operation_lookup_contract_id"] != self.operation_lookup_contract_id
                or operation["key_id"] != self.key_id
                or operation["key_version"] != self.key_version
                or int(operation["key_epoch"]) != self.key_epoch
            ):
                raise HsmKmsOperationJournalError("STATUS_PROOF_OPERATION_CONTEXT_MISMATCH")
            if self.schema_version == _STATUS_PINSET_SCHEMA_VERSION:
                connection.execute(
                    "INSERT INTO operation_status_proofs("
                    "proof_id,operation_id,request_nonce,proof_digest,status,status_authority_id,"
                    "proof_body,proof_signature,issued_at_utc,expires_at_utc,recorded_at_utc,"
                    "status_key_id,status_key_version,status_key_epoch,status_pinset_sequence,status_pinset_digest,"
                    "verified_at_utc"
                    ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        status.proof_id, operation_id, status.request_nonce, status.proof_digest,
                        status.status, status.status_authority_id, status.proof_body,
                        status.proof_signature, status.proof_issued_at_utc,
                        status.proof_expires_at_utc, recorded, status.status_key_id,
                        status.status_key_version, status.status_key_epoch,
                        status.status_pinset_sequence, status.status_pinset_digest,
                        status.verified_at_utc,
                    ),
                )
            else:
                connection.execute(
                    "INSERT INTO operation_status_proofs VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        status.proof_id, operation_id, status.request_nonce, status.proof_digest,
                        status.status, status.status_authority_id, status.proof_body,
                        status.proof_signature, status.proof_issued_at_utc,
                        status.proof_expires_at_utc, recorded,
                    ),
                )
            self._event(
                connection,
                operation_id,
                operation["state"],
                operation["state"],
                (
                    f"STATUS_PROOF_RECORDED:{status.status}:{status.proof_id}:"
                    f"PINSET={status.status_pinset_sequence}:{status.status_pinset_digest[:16]}"
                    if self.schema_version == _STATUS_PINSET_SCHEMA_VERSION
                    else f"STATUS_PROOF_RECORDED:{status.status}:{status.proof_id}"
                ),
            )
            connection.execute("COMMIT")
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()
            self._restrict_permissions()
        result = self.status_proof(status.proof_id)
        if result is None:
            raise HsmKmsOperationJournalError("STATUS_PROOF_NOT_DURABLE")
        return result

    def status_proof(
        self, proof_id: str
    ) -> SigningOperationStatusProofRecord | None:
        proof_id = _identity(proof_id, "proof_id")
        connection = self._connect()
        try:
            self._validate_config(connection)
            row = connection.execute(
                "SELECT * FROM operation_status_proofs WHERE proof_id=?",
                (proof_id,),
            ).fetchone()
            if row is None:
                return None
            return SigningOperationStatusProofRecord(
                proof_id=row["proof_id"],
                operation_id=row["operation_id"],
                request_nonce=row["request_nonce"],
                proof_digest=row["proof_digest"],
                status=row["status"],
                status_authority_id=row["status_authority_id"],
                proof_body=bytes(row["proof_body"]),
                proof_signature=bytes(row["proof_signature"]),
                issued_at_utc=row["issued_at_utc"],
                expires_at_utc=row["expires_at_utc"],
                recorded_at_utc=row["recorded_at_utc"],
                status_key_id=row["status_key_id"] if "status_key_id" in row.keys() else self.status_key_id,
                status_key_version=row["status_key_version"] if "status_key_version" in row.keys() else self.status_key_version,
                status_key_epoch=int(row["status_key_epoch"]) if "status_key_epoch" in row.keys() else self.status_key_epoch,
                status_pinset_sequence=int(row["status_pinset_sequence"]) if "status_pinset_sequence" in row.keys() else 0,
                status_pinset_digest=row["status_pinset_digest"] if "status_pinset_digest" in row.keys() else "",
                verified_at_utc=row["verified_at_utc"] if "verified_at_utc" in row.keys() else "",
            )
        finally:
            connection.close()

    def status_proofs_for_operation(
        self, operation_id: str
    ) -> tuple[SigningOperationStatusProofRecord, ...]:
        operation_id = _identity(operation_id, "operation_id")
        connection = self._connect()
        try:
            self._validate_config(connection)
            rows = connection.execute(
                "SELECT proof_id FROM operation_status_proofs "
                "WHERE operation_id=? ORDER BY recorded_at_utc,proof_id",
                (operation_id,),
            ).fetchall()
            return tuple(
                proof for row in rows
                if (proof := self.status_proof(row["proof_id"])) is not None
            )
        finally:
            connection.close()

    def all_status_proofs(self) -> tuple[SigningOperationStatusProofRecord, ...]:
        """Return a consistent read-only inventory of every durable status proof."""
        connection = self._connect()
        try:
            self._validate_config(connection)
            rows = connection.execute(
                "SELECT proof_id FROM operation_status_proofs "
                "ORDER BY recorded_at_utc,proof_id"
            ).fetchall()
            proof_ids = tuple(str(row["proof_id"]) for row in rows)
        finally:
            connection.close()
        proofs = tuple(
            proof for proof_id in proof_ids
            if (proof := self.status_proof(proof_id)) is not None
        )
        if len(proofs) != len(proof_ids):
            raise HsmKmsOperationJournalError("STATUS_PROOF_INVENTORY_CHANGED_DURING_READ")
        return proofs

    def all_status_proofs(self) -> tuple[SigningOperationStatusProofRecord, ...]:
        """Return a read-only inventory of every durable status proof."""
        connection = self._connect()
        try:
            self._validate_config(connection)
            rows = connection.execute(
                "SELECT proof_id FROM operation_status_proofs "
                "ORDER BY recorded_at_utc,proof_id"
            ).fetchall()
            proof_ids = tuple(str(row["proof_id"]) for row in rows)
        finally:
            connection.close()
        proofs = tuple(
            proof for proof_id in proof_ids
            if (proof := self.status_proof(proof_id)) is not None
        )
        if len(proofs) != len(proof_ids):
            raise HsmKmsOperationJournalError(
                "STATUS_PROOF_INVENTORY_CHANGED_DURING_READ"
            )
        return proofs

    def mark_committed(self, operation_id: str) -> None:
        self._transition(operation_id, {"SIGNED", "COMMITTED"}, "COMMITTED", "ROOT_OR_RECEIPT_COMMIT_CONFIRMED")

    def _transition(
        self,
        operation_id: str,
        allowed_states: set[str],
        new_state: str,
        detail_code: str,
        terminal_noop: set[str] | None = None,
    ) -> None:
        operation_id = _identity(operation_id, "operation_id")
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            self._validate_config(connection)
            row = connection.execute(
                "SELECT state FROM signing_operations WHERE operation_id=?",
                (operation_id,),
            ).fetchone()
            if row is None:
                raise HsmKmsOperationJournalError("OPERATION_NOT_FOUND")
            old = row["state"]
            if old == new_state or (terminal_noop is not None and old in terminal_noop):
                connection.execute("COMMIT")
                return
            if old not in allowed_states:
                raise HsmKmsOperationJournalError(f"INVALID_STATE_TRANSITION:{old}:{new_state}")
            detail = detail_code[:240]
            connection.execute(
                "UPDATE signing_operations SET state=?,updated_at_utc=?,last_error_code=? "
                "WHERE operation_id=?",
                (new_state, _now_utc(), None if new_state in {"PREPARED", "SIGNED", "COMMITTED"} else detail, operation_id),
            )
            self._event(connection, operation_id, old, new_state, detail)
            connection.execute("COMMIT")
            self._restrict_permissions()
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    def events(self, operation_id: str) -> tuple[dict[str, Any], ...]:
        operation_id = _identity(operation_id, "operation_id")
        connection = self._connect()
        try:
            self._validate_config(connection)
            rows = connection.execute(
                "SELECT event_id,from_state,to_state,detail_code,occurred_at_utc "
                "FROM operation_events WHERE operation_id=? ORDER BY event_id",
                (operation_id,),
            ).fetchall()
            return tuple(dict(row) for row in rows)
        finally:
            connection.close()


class DurableHsmKmsSigningCoordinator:
    """Idempotent signer facade that journals before provider I/O and never guesses unknown outcomes."""

    reference_only = True
    durable_operation_journal = True

    def __init__(
        self,
        *,
        adapter: NonExportableEd25519HsmKmsSigningAdapter,
        journal: HsmKmsSigningOperationJournal,
        root_id: str,
        status_proof_nonce_ledger: Any | None = None,
        node_id: str | None = None,
    ) -> None:
        self.adapter = adapter
        self.journal = journal
        self.root_id = _identity(root_id, "root_id")
        if (
            adapter.operation_lookup_contract_pin is None
            or journal.root_id != self.root_id
            or journal.provider_id != adapter.provider_id
            or journal.provider_account_id != adapter.provider_account_id
            or journal.operation_lookup_contract_id != adapter.operation_lookup_contract_pin.contract_id
            or journal.key_id != adapter.key_id
            or journal.key_version != adapter.key_version
            or journal.key_epoch != adapter.key_epoch
            or journal.public_key_sha256 != hashlib.sha256(adapter.public_key).hexdigest()
            or journal.status_authority_id != adapter.operation_lookup_contract_pin.status_authority_pin.authority_id
            or journal.status_key_id != adapter.operation_lookup_contract_pin.status_authority_pin.key_id
            or journal.status_key_version != adapter.operation_lookup_contract_pin.status_authority_pin.key_version
            or journal.status_key_epoch != adapter.operation_lookup_contract_pin.status_authority_pin.key_epoch
            or (
                adapter.status_authority_pinset_journal is None
                and (
                    journal.status_key_id != adapter.operation_lookup_contract_pin.status_authority_pin.key_id
                    or journal.status_key_version != adapter.operation_lookup_contract_pin.status_authority_pin.key_version
                    or journal.status_key_epoch != adapter.operation_lookup_contract_pin.status_authority_pin.key_epoch
                    or journal.status_public_key_sha256 != hashlib.sha256(
                        adapter.operation_lookup_contract_pin.status_authority_pin.public_key
                    ).hexdigest()
                )
            )
            or (
                adapter.status_authority_pinset_journal is not None
                and (
                    journal.status_authority_pinset_journal is not adapter.status_authority_pinset_journal
                    or journal.schema_version != _STATUS_PINSET_SCHEMA_VERSION
                )
            )
            or (
                adapter.status_authority_pinset_journal is None
                and journal.status_authority_pinset_journal is not None
            )
        ):
            raise HsmKmsOperationJournalError("ADAPTER_JOURNAL_PIN_MISMATCH")
        if status_proof_nonce_ledger is not None:
            for method in ("reserve", "mark_dispatched", "record_verified"):
                if not callable(getattr(status_proof_nonce_ledger, method, None)):
                    raise HsmKmsOperationJournalError("STATUS_PROOF_NONCE_LEDGER_INVALID")
            if node_id is None:
                raise HsmKmsOperationJournalError("STATUS_PROOF_NONCE_LEDGER_NODE_ID_REQUIRED")
            self.node_id = _identity(node_id, "node_id")
        else:
            if node_id is not None:
                raise HsmKmsOperationJournalError("NODE_ID_WITHOUT_STATUS_PROOF_NONCE_LEDGER")
            self.node_id = None
        self.status_proof_nonce_ledger = status_proof_nonce_ledger
        self.provider_id = adapter.provider_id
        self.provider_account_id = adapter.provider_account_id
        self.key_id = adapter.key_id
        self.key_version = adapter.key_version
        self.key_epoch = adapter.key_epoch
        self.public_key = adapter.public_key
        self.journal_path = journal.path

    def _cached_result(
        self,
        operation_id: str,
        message: bytes,
        record: SigningOperationRecord,
    ) -> VerifiedHsmKmsSignature:
        if record.signature is None or record.signature_metadata is None:
            raise HsmKmsOperationJournalError("SIGNED_OPERATION_RESULT_MISSING")
        metadata = record.signature_metadata
        signature = record.signature
        if (
            hashlib.sha256(message).hexdigest() != record.message_sha256
            or hashlib.sha256(signature).hexdigest() != metadata.get("signature_sha256")
            or metadata.get("operation_id") != operation_id
            or metadata.get("provider_id") != self.provider_id
            or metadata.get("provider_account_id") != self.provider_account_id
            or metadata.get("algorithm") != "Ed25519"
            or metadata.get("key_id") != self.key_id
            or metadata.get("key_version") != self.key_version
            or metadata.get("key_epoch") != self.key_epoch
            or metadata.get("public_key_sha256") != hashlib.sha256(self.public_key).hexdigest()
            or metadata.get("message_sha256") != record.message_sha256
            or metadata.get("attestation_verified") is not True
            or metadata.get("cryptographic_signature_verified") is not True
        ):
            raise HsmKmsOperationJournalError("CACHED_SIGNATURE_DIGEST_MISMATCH")
        try:
            Ed25519PublicKey.from_public_bytes(self.public_key).verify(signature, message)
        except Exception as exc:
            raise HsmKmsOperationJournalError("CACHED_SIGNATURE_VERIFICATION_FAILED") from exc
        return VerifiedHsmKmsSignature(
            provider_id=metadata["provider_id"],
            provider_account_id=metadata["provider_account_id"],
            key_id=metadata["key_id"],
            key_version=metadata["key_version"],
            algorithm=metadata["algorithm"],
            key_epoch=int(metadata["key_epoch"]),
            public_key_sha256=metadata["public_key_sha256"],
            operation_id=metadata["operation_id"],
            message_sha256=metadata["message_sha256"],
            signature_sha256=metadata["signature_sha256"],
            signature=signature,
            attestation_id=metadata["attestation_id"],
            attestation_digest=metadata["attestation_digest"],
            attestation_authority_id=metadata["attestation_authority_id"],
            attestation_verified=metadata["attestation_verified"] is True,
            cryptographic_signature_verified=metadata["cryptographic_signature_verified"] is True,
        )

    def _lookup_and_record_status(
        self, message: bytes, *, operation_id: str, trusted_now_utc: str
    ) -> VerifiedProviderOperationStatus:
        request_nonce = secrets.token_hex(32)
        ledger = self.status_proof_nonce_ledger
        if ledger is not None:
            request_id = hashlib.sha256(
                f"{operation_id}:{request_nonce}".encode("utf-8")
            ).hexdigest()
            ledger.reserve(
                nonce=request_nonce,
                request_id=request_id,
                operation_id=operation_id,
                node_id=self.node_id,
                occurred_at_utc=trusted_now_utc,
            )
            ledger.mark_dispatched(
                request_nonce, occurred_at_utc=trusted_now_utc
            )
        status = self.adapter.get_operation_status(
            message,
            operation_id=operation_id,
            trusted_now_utc=trusted_now_utc,
            request_nonce=request_nonce,
        )
        self.journal.record_status_proof(operation_id, status)
        if ledger is not None:
            ledger.record_verified(
                request_nonce,
                proof_digest=status.proof_digest,
                occurred_at_utc=trusted_now_utc,
            )
        return status

    def sign(
        self,
        message: bytes,
        *,
        operation_id: str,
        trusted_now_utc: str,
    ) -> VerifiedHsmKmsSignature:
        prepared = self.journal.prepare(operation_id, "record" if operation_id.startswith("recovery-root-record-") else "receipt", message)
        if prepared.state in {"SIGNED", "COMMITTED"}:
            return self._cached_result(operation_id, message, prepared)
        if prepared.state == "FAILED_FINAL":
            raise HsmKmsSigningError("JOURNALED_OPERATION_FAILED_FINAL")

        if prepared.state in {"DISPATCHING", "UNKNOWN"}:
            status = self._lookup_and_record_status(
                message, operation_id=operation_id, trusted_now_utc=trusted_now_utc
            )
            if status.status == "SUCCEEDED":
                assert status.signature is not None
                self.journal.mark_signed(operation_id, status.signature)
                saved = self.journal.get(operation_id)
                assert saved is not None
                return self._cached_result(operation_id, message, saved)
            if status.status == "FAILED":
                self.journal.mark_failed_final(operation_id, status.failure_code or "PROVIDER_FINAL_FAILURE")
                raise HsmKmsProviderSignatureError("PROVIDER_OPERATION_FAILED_FINAL")
            if status.status == "NOT_FOUND":
                self.journal.mark_unknown(operation_id, "PROVIDER_CONFIRMED_NOT_FOUND_REARM_REQUIRED")
                raise HsmKmsProviderOutcomeUnknown(
                    "PROVIDER_CONFIRMED_NOT_FOUND_REQUIRES_EXPLICIT_REARM"
                )
            self.journal.mark_unknown(operation_id, "PROVIDER_OPERATION_STILL_PENDING")
            raise HsmKmsProviderOutcomeUnknown("PROVIDER_OPERATION_STILL_PENDING")

        if not self.journal.claim_dispatch(operation_id):
            self.journal.mark_unknown(operation_id, "DISPATCH_OWNED_BY_ANOTHER_WORKER")
            raise HsmKmsProviderOutcomeUnknown("SIGNING_OPERATION_DISPATCH_IN_PROGRESS")
        try:
            result = self.adapter.sign(
                message,
                operation_id=operation_id,
                trusted_now_utc=trusted_now_utc,
            )
            self.journal.mark_signed(operation_id, result)
            saved = self.journal.get(operation_id)
            assert saved is not None
            return self._cached_result(operation_id, message, saved)
        except Exception as exc:
            # After DISPATCHING is durable, any exception may follow provider acceptance.
            self.journal.mark_unknown(operation_id, type(exc).__name__)
            raise

    def rearm_after_confirmed_not_found(
        self,
        operation_id: str,
        *,
        message: bytes,
        trusted_now_utc: str,
        confirmed_not_found: bool,
        approval_ref: str,
    ) -> None:
        status = self._lookup_and_record_status(
            message, operation_id=operation_id, trusted_now_utc=trusted_now_utc
        )
        if status.status != "NOT_FOUND" or status.not_found_is_final is not True:
            raise HsmKmsOperationJournalError("PROVIDER_NOT_FOUND_NOT_CONFIRMED")
        self.journal.rearm_after_confirmed_not_found(
            operation_id,
            confirmed_not_found=confirmed_not_found,
            approval_ref=approval_ref,
        )

    def mark_committed(self, operation_id: str) -> None:
        # Legacy Root records created before journal adoption have no intent row.
        if self.journal.get(operation_id) is not None:
            self.journal.mark_committed(operation_id)
