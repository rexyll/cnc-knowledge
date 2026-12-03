from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any, Mapping

from cryptography.hazmat.primitives import serialization

from scripts.spare_parts_provider_status_proof_archive_external_floor import (
    StatusProofArchiveExternalFloor,
    StatusProofArchiveExternalFloorAuthorityTrustPin,
    StatusProofArchiveExternalFloorConflict,
    StatusProofArchiveExternalFloorError,
    StatusProofArchiveExternalFloorIntegrityError,
    _canonical,
    _decode_object,
    _domain_digest,
    _private_key,
    _RECEIPT_DOMAIN,
    archive_external_floor_digest,
    archive_membership_digest,
    archive_external_floor_request_digest,
    normalize_archive_external_floor,
    normalize_archive_external_floor_request,
    sign_archive_external_floor_receipt,
    verify_archive_external_floor_receipt,
    verify_archive_floor_source_receipt,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_quorum import (
    StatusProofArchiveHeadQuorumMembership,
)

_SCHEMA_VERSION = 1
_RECORD_DOMAIN = b"MCA/CH17/STATUS-PROOF-ARCHIVE-EXTERNAL-FLOOR-RECORD/v1\0"
_EVENT_DOMAIN = b"MCA/CH17/STATUS-PROOF-ARCHIVE-EXTERNAL-FLOOR-JOURNAL/v1\0"
_ZERO = "0" * 64

_SCHEMA = """
CREATE TABLE IF NOT EXISTS archive_floor_authority_config(
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    config_digest TEXT NOT NULL,
    config_json BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS archive_floor_records(
    external_sequence INTEGER PRIMARY KEY CHECK(external_sequence>=1),
    floor_json BLOB NOT NULL,
    floor_digest TEXT NOT NULL,
    previous_record_digest TEXT NOT NULL,
    record_digest TEXT NOT NULL UNIQUE,
    request_id TEXT NOT NULL UNIQUE,
    request_digest TEXT NOT NULL,
    receipt_json BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS archive_floor_requests(
    request_id TEXT PRIMARY KEY,
    request_digest TEXT NOT NULL,
    request_json BLOB NOT NULL,
    receipt_json BLOB NOT NULL,
    external_sequence INTEGER NOT NULL UNIQUE,
    FOREIGN KEY(external_sequence) REFERENCES archive_floor_records(external_sequence)
);
CREATE TABLE IF NOT EXISTS archive_floor_journal(
    journal_sequence INTEGER PRIMARY KEY CHECK(journal_sequence>=1),
    event_json BLOB NOT NULL,
    previous_event_digest TEXT NOT NULL,
    event_digest TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS archive_floor_head(
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    external_sequence INTEGER NOT NULL,
    floor_digest TEXT NOT NULL,
    record_digest TEXT NOT NULL,
    FOREIGN KEY(external_sequence) REFERENCES archive_floor_records(external_sequence)
);
"""

_TRIGGERS = (
    "CREATE TRIGGER IF NOT EXISTS archive_floor_records_no_update BEFORE UPDATE ON archive_floor_records BEGIN SELECT RAISE(ABORT,'ARCHIVE_FLOOR_RECORDS_APPEND_ONLY'); END",
    "CREATE TRIGGER IF NOT EXISTS archive_floor_records_no_delete BEFORE DELETE ON archive_floor_records BEGIN SELECT RAISE(ABORT,'ARCHIVE_FLOOR_RECORDS_APPEND_ONLY'); END",
    "CREATE TRIGGER IF NOT EXISTS archive_floor_requests_no_update BEFORE UPDATE ON archive_floor_requests BEGIN SELECT RAISE(ABORT,'ARCHIVE_FLOOR_REQUESTS_APPEND_ONLY'); END",
    "CREATE TRIGGER IF NOT EXISTS archive_floor_requests_no_delete BEFORE DELETE ON archive_floor_requests BEGIN SELECT RAISE(ABORT,'ARCHIVE_FLOOR_REQUESTS_APPEND_ONLY'); END",
    "CREATE TRIGGER IF NOT EXISTS archive_floor_journal_no_update BEFORE UPDATE ON archive_floor_journal BEGIN SELECT RAISE(ABORT,'ARCHIVE_FLOOR_JOURNAL_APPEND_ONLY'); END",
    "CREATE TRIGGER IF NOT EXISTS archive_floor_journal_no_delete BEFORE DELETE ON archive_floor_journal BEGIN SELECT RAISE(ABORT,'ARCHIVE_FLOOR_JOURNAL_APPEND_ONLY'); END",
)
class SQLiteStatusProofArchiveExternalFloorAuthority:
    """Single-host durable SQLite reference; not a remote or rollback-resistant authority."""

    local_reference_only = True
    rollback_resistant = False
    cross_node_supported = False

    def __init__(
        self,
        database: str | Path,
        *,
        pin: StatusProofArchiveExternalFloorAuthorityTrustPin,
        membership: StatusProofArchiveHeadQuorumMembership,
        signing_key,
        timeout: float = 15.0,
    ) -> None:
        if not isinstance(pin, StatusProofArchiveExternalFloorAuthorityTrustPin):
            raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_AUTHORITY_TRUST_PIN_REQUIRED")
        if not isinstance(membership, StatusProofArchiveHeadQuorumMembership):
            raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_QUORUM_MEMBERSHIP_REQUIRED")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0 or timeout > 300:
            raise StatusProofArchiveExternalFloorIntegrityError("SQLITE_TIMEOUT_INVALID")
        if isinstance(database, bool) or not str(database).strip() or str(database) == ":memory:" or str(database).startswith("file:"):
            raise StatusProofArchiveExternalFloorIntegrityError("PERSISTENT_DATABASE_REQUIRED")
        self.database = str(Path(database).expanduser().resolve())
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        if archive_membership_digest(membership) != pin.archive_membership_digest:
            raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_MEMBERSHIP_TRUST_PIN_MISMATCH")
        self.pin = pin
        self.membership = membership
        self.signing_key = _private_key(signing_key)
        authority_public = self.signing_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        if authority_public != pin.public_key:
            raise StatusProofArchiveExternalFloorIntegrityError("AUTHORITY_SIGNING_KEY_DOES_NOT_MATCH_TRUST_PIN")
        self.timeout = float(timeout)
        self._lock = RLock()
        self._config_json = _canonical(self._configuration())
        self._config_digest = hashlib.sha256(self._config_json).hexdigest()
        self._initialize_database()
        self._initialize_configuration_and_validate()

    def _configuration(self) -> dict[str, Any]:
        raw_public = self.signing_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        root = self.pin.root_of_roots_pin
        return {
            "authority_id": self.pin.authority_id,
            "authority_epoch": self.pin.authority_epoch,
            "cluster_id": self.pin.cluster_id,
            "key_id": self.pin.key_id,
            "trust_revision": self.pin.trust_revision,
            "authority_public_key_sha256": hashlib.sha256(self.pin.public_key).hexdigest(),
            "signing_key_public_sha256": hashlib.sha256(raw_public).hexdigest(),
            "root_of_roots_pin": {
                "service_id": root.service_id, "service_epoch": root.service_epoch,
                "cluster_id": root.cluster_id, "key_id": root.key_id,
                "trust_revision": root.trust_revision,
                "public_key_sha256": hashlib.sha256(root.public_key).hexdigest(),
            },
            "archive_membership_id": self.pin.archive_membership_id,
            "archive_membership_epoch": self.pin.archive_membership_epoch,
            "archive_membership_digest": self.pin.archive_membership_digest,
            "provider_id": self.pin.provider_id,
            "provider_account_id": self.pin.provider_account_id,
            "provider_authority_id": self.pin.provider_authority_id,
            "lookup_contract_id": self.pin.lookup_contract_id,
            "archive_id": self.pin.archive_id,
            "witness_id": self.pin.witness_id,
            "namespace_id": self.pin.namespace_id,
            "namespace_generation": self.pin.namespace_generation,
        }

    def _connect(self) -> sqlite3.Connection:
        db = None
        try:
            db = sqlite3.connect(self.database, timeout=self.timeout, isolation_level=None)
            db.row_factory = sqlite3.Row
            db.execute(f"PRAGMA busy_timeout={max(1, int(self.timeout * 1000))}")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            return db
        except sqlite3.Error as exc:
            if db is not None:
                db.close()
            raise StatusProofArchiveExternalFloorError("ARCHIVE_FLOOR_SQLITE_UNAVAILABLE") from exc

    def _initialize_database(self) -> None:
        db = self._connect()
        try:
            mode = str(db.execute("PRAGMA journal_mode=WAL").fetchone()[0]).lower()
            if mode != "wal":
                raise StatusProofArchiveExternalFloorError("ARCHIVE_FLOOR_SQLITE_WAL_REQUIRED")
            db.execute("BEGIN IMMEDIATE")
            version = int(db.execute("PRAGMA user_version").fetchone()[0])
            if version not in (0, _SCHEMA_VERSION):
                raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SQLITE_SCHEMA_VERSION_UNSUPPORTED")
            for statement in _SCHEMA.split(";"):
                if statement.strip():
                    db.execute(statement)
            for statement in _TRIGGERS:
                db.execute(statement)
            if version == 0:
                db.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")
            db.execute("COMMIT")
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise StatusProofArchiveExternalFloorError("ARCHIVE_FLOOR_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def _assert_config(self, db: sqlite3.Connection) -> None:
        row = db.execute("SELECT config_digest,config_json FROM archive_floor_authority_config WHERE singleton=1").fetchone()
        if row is None:
            raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SQLITE_CONFIG_MISSING")
        if bytes(row["config_json"]) != self._config_json or str(row["config_digest"]) != self._config_digest:
            raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_TRUST_OR_MEMBERSHIP_PIN_MISMATCH")

    def _initialize_configuration_and_validate(self) -> None:
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT 1 FROM archive_floor_authority_config WHERE singleton=1").fetchone()
            if row is None:
                has_data = any(
                    db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone() is not None
                    for table in ("archive_floor_records", "archive_floor_requests", "archive_floor_journal", "archive_floor_head")
                )
                if has_data:
                    raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SQLITE_CONFIG_MISSING")
                db.execute(
                    "INSERT INTO archive_floor_authority_config(singleton,config_digest,config_json) VALUES(1,?,?)",
                    (self._config_digest, self._config_json),
                )
            else:
                self._assert_config(db)
            self._load_and_verify(db)
            db.execute("COMMIT")
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise StatusProofArchiveExternalFloorError("ARCHIVE_FLOOR_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    @staticmethod
    def _record_digest(sequence: int, floor: Mapping[str, Any], previous_record_digest: str,
                       request_id: str, request_digest: str, receipt_digest: str) -> str:
        body = {
            "external_sequence": sequence,
            "floor": dict(floor),
            "previous_record_digest": previous_record_digest,
            "request_id": request_id,
            "request_digest": request_digest,
            "receipt_digest": receipt_digest,
        }
        return _domain_digest(_RECORD_DOMAIN, body)

    @staticmethod
    def _event_digest(event: Mapping[str, Any]) -> str:
        return _domain_digest(_EVENT_DOMAIN, event)

    def _load_and_verify(self, db: sqlite3.Connection) -> StatusProofArchiveExternalFloor:
        rows = db.execute("SELECT * FROM archive_floor_records ORDER BY external_sequence").fetchall()
        requests = db.execute("SELECT * FROM archive_floor_requests ORDER BY external_sequence").fetchall()
        events = db.execute("SELECT * FROM archive_floor_journal ORDER BY journal_sequence").fetchall()
        head = db.execute("SELECT * FROM archive_floor_head WHERE singleton=1").fetchone()
        if not rows:
            if requests or events or head is not None:
                raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SQLITE_ORPHAN_STATE")
            return StatusProofArchiveExternalFloor()
        if len(rows) != len(requests) or len(rows) != len(events) or head is None:
            raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SQLITE_CHAIN_OR_JOURNAL_GAP")
        previous_floor = StatusProofArchiveExternalFloor()
        previous_record_digest = _ZERO
        previous_event_digest = _ZERO
        for sequence, row in enumerate(rows, 1):
            floor_raw = bytes(row["floor_json"])
            floor = normalize_archive_external_floor(_decode_object(floor_raw, "persisted_floor"))
            if int(row["external_sequence"]) != sequence or _canonical(floor) != floor_raw or floor["external_sequence"] != sequence:
                raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SQLITE_FLOOR_SEQUENCE_OR_CANONICAL_INVALID")
            floor_digest = archive_external_floor_digest(floor)
            request_row = requests[sequence - 1]
            request_raw = bytes(request_row["request_json"])
            request = normalize_archive_external_floor_request(_decode_object(request_raw, "persisted_request"))
            request_digest = archive_external_floor_request_digest(request)
            if _canonical(request) != request_raw or (
                str(request_row["request_id"]) != request["request_id"]
                or str(request_row["request_digest"]) != request_digest
                or int(request_row["external_sequence"]) != sequence
                or str(row["request_id"]) != request["request_id"]
                or str(row["request_digest"]) != request_digest
            ):
                raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SQLITE_REQUEST_BINDING_INVALID")
            operation = "INITIALIZE_FLOOR" if sequence == 1 else "ADVANCE_FLOOR_CAS"
            if request["operation"] != operation or normalize_archive_external_floor(request["expected_floor"]) != previous_floor.to_dict():
                raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SQLITE_PREDECESSOR_REQUEST_INVALID")
            self._assert_request_scope(request)
            source = verify_archive_floor_source_receipt(
                request["root_typed_receipt"], self.pin, self.membership,
                operation=operation, expected_nonce=request["nonce"], previous_floor=previous_floor,
            )
            if source.previous_floor != previous_floor or source.floor.to_dict() != floor:
                raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SQLITE_SOURCE_PROOF_MISMATCH")
            receipt_raw = bytes(row["receipt_json"])
            if receipt_raw != bytes(request_row["receipt_json"]):
                raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SQLITE_RECEIPT_COPY_MISMATCH")
            receipt = _decode_object(receipt_raw, "persisted_floor_receipt")
            verified = verify_archive_external_floor_receipt(
                receipt, self.pin, expected_nonce=request["nonce"], expected_operation=operation,
                expected_request_id=request["request_id"], expected_request_digest=request_digest,
            )
            if (
                verified["floor"] != floor
                or verified["previous_floor"] != previous_floor.to_dict()
                or verified["source_receipt_digest"] != source.source_receipt_digest
                or verified["source_record_digest"] != source.source_record_digest
            ):
                raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SQLITE_RECEIPT_FLOOR_OR_SOURCE_MISMATCH")
            receipt_digest = hashlib.sha256(_canonical(receipt)).hexdigest()
            record_digest = self._record_digest(
                sequence, floor, previous_record_digest, request["request_id"], request_digest, receipt_digest
            )
            if (
                str(row["floor_digest"]) != floor_digest
                or str(row["previous_record_digest"]) != previous_record_digest
                or str(row["record_digest"]) != record_digest
            ):
                raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SQLITE_RECORD_CHAIN_INVALID")
            event_raw = bytes(events[sequence - 1]["event_json"])
            event = _decode_object(event_raw, "persisted_journal_event")
            event_digest = self._event_digest(event)
            if _canonical(event) != event_raw or (
                int(events[sequence - 1]["journal_sequence"]) != sequence
                or str(events[sequence - 1]["previous_event_digest"]) != previous_event_digest
                or str(events[sequence - 1]["event_digest"]) != event_digest
                or event != {
                    "external_sequence": sequence, "operation": operation,
                    "request_id": request["request_id"], "request_digest": request_digest,
                    "floor_digest": floor_digest, "record_digest": record_digest,
                    "previous_event_digest": previous_event_digest,
                }
            ):
                raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SQLITE_JOURNAL_CHAIN_INVALID")
            previous_floor = StatusProofArchiveExternalFloor(**{
                key: floor[key] for key in (
                    "external_sequence", "archive_generation", "manifest_digest", "object_sha256",
                    "archive_checkpoint_digest", "root_record_digest"
                )
            })
            previous_record_digest = record_digest
            previous_event_digest = event_digest
        if (
            int(head["external_sequence"]) != len(rows)
            or str(head["floor_digest"]) != archive_external_floor_digest(previous_floor)
            or str(head["record_digest"]) != previous_record_digest
        ):
            raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SQLITE_HEAD_MISMATCH")
        return previous_floor

    def _assert_request_scope(self, request: Mapping[str, Any]) -> None:
        expected = {
            "authority_id": self.pin.authority_id, "authority_epoch": self.pin.authority_epoch,
            "archive_id": self.pin.archive_id, "provider_id": self.pin.provider_id,
            "provider_account_id": self.pin.provider_account_id,
            "provider_authority_id": self.pin.provider_authority_id,
            "lookup_contract_id": self.pin.lookup_contract_id, "witness_id": self.pin.witness_id,
            "namespace_id": self.pin.namespace_id, "namespace_generation": self.pin.namespace_generation,
        }
        if any(request[key] != value for key, value in expected.items()):
            raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_REQUEST_TRUST_SCOPE_MISMATCH")

    def _mutate(self, value: Mapping[str, Any], operation: str) -> dict[str, Any]:
        request = normalize_archive_external_floor_request(value)
        if request["operation"] != operation:
            raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_OPERATION_MISMATCH")
        self._assert_request_scope(request)
        request_raw = _canonical(request)
        request_digest = archive_external_floor_request_digest(request)
        with self._lock:
            db = self._connect()
            try:
                db.execute("BEGIN IMMEDIATE")
                self._assert_config(db)
                current = self._load_and_verify(db)
                prior = db.execute(
                    "SELECT request_digest,request_json,receipt_json FROM archive_floor_requests WHERE request_id=?",
                    (request["request_id"],),
                ).fetchone()
                if prior is not None:
                    if str(prior["request_digest"]) != request_digest or bytes(prior["request_json"]) != request_raw:
                        raise StatusProofArchiveExternalFloorConflict("IDEMPOTENCY_KEY_REUSE")
                    receipt = _decode_object(bytes(prior["receipt_json"]), "persisted_floor_receipt")
                    db.execute("COMMIT")
                    return receipt
                expected_floor = normalize_archive_external_floor(request["expected_floor"])
                if expected_floor != current.to_dict():
                    raise StatusProofArchiveExternalFloorConflict("ARCHIVE_EXTERNAL_FLOOR_CAS_CONFLICT")
                if operation == "INITIALIZE_FLOOR" and current.external_sequence != 0:
                    raise StatusProofArchiveExternalFloorConflict("INITIALIZE_REQUIRES_GENESIS_FLOOR")
                if operation == "ADVANCE_FLOOR_CAS" and current.external_sequence == 0:
                    raise StatusProofArchiveExternalFloorConflict("ADVANCE_REQUIRES_INITIALIZED_FLOOR")
                source = verify_archive_floor_source_receipt(
                    request["root_typed_receipt"], self.pin, self.membership,
                    operation=operation, expected_nonce=request["nonce"], previous_floor=current,
                )
                if source.previous_floor != current or source.floor.external_sequence != current.external_sequence + 1:
                    raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_SOURCE_PREDECESSOR_INVALID")
                receipt_body = {
                    "format": "status-proof-archive-external-floor-receipt/v1",
                    "authority_id": self.pin.authority_id, "authority_epoch": self.pin.authority_epoch,
                    "cluster_id": self.pin.cluster_id, "key_id": self.pin.key_id,
                    "trust_revision": self.pin.trust_revision, "operation": operation,
                    "outcome": "COMMITTED", "archive_id": self.pin.archive_id,
                    "provider_id": self.pin.provider_id, "provider_account_id": self.pin.provider_account_id,
                    "provider_authority_id": self.pin.provider_authority_id,
                    "lookup_contract_id": self.pin.lookup_contract_id, "witness_id": self.pin.witness_id,
                    "namespace_id": self.pin.namespace_id, "namespace_generation": self.pin.namespace_generation,
                    "request_id": request["request_id"], "request_digest": request_digest,
                    "nonce": request["nonce"], "floor": source.floor.to_dict(),
                    "previous_floor": current.to_dict(), "source_receipt_digest": source.source_receipt_digest,
                    "source_record_digest": source.source_record_digest,
                }
                receipt = sign_archive_external_floor_receipt(receipt_body, self.signing_key)
                receipt_raw = _canonical(receipt)
                receipt_digest = hashlib.sha256(receipt_raw).hexdigest()
                sequence = source.floor.external_sequence
                floor = source.floor.to_dict()
                floor_digest = archive_external_floor_digest(floor)
                previous_record = db.execute(
                    "SELECT record_digest FROM archive_floor_records ORDER BY external_sequence DESC LIMIT 1"
                ).fetchone()
                previous_record_digest = str(previous_record["record_digest"]) if previous_record else _ZERO
                record_digest = self._record_digest(
                    sequence, floor, previous_record_digest, request["request_id"], request_digest, receipt_digest
                )
                event = {
                    "external_sequence": sequence, "operation": operation,
                    "request_id": request["request_id"], "request_digest": request_digest,
                    "floor_digest": floor_digest, "record_digest": record_digest,
                    "previous_event_digest": _ZERO,
                }
                previous_event = db.execute(
                    "SELECT event_digest FROM archive_floor_journal ORDER BY journal_sequence DESC LIMIT 1"
                ).fetchone()
                previous_event_digest = str(previous_event["event_digest"]) if previous_event else _ZERO
                event["previous_event_digest"] = previous_event_digest
                event_raw = _canonical(event)
                event_digest = self._event_digest(event)
                db.execute(
                    """INSERT INTO archive_floor_records
                    (external_sequence,floor_json,floor_digest,previous_record_digest,record_digest,request_id,request_digest,receipt_json)
                    VALUES(?,?,?,?,?,?,?,?)""",
                    (sequence, _canonical(floor), floor_digest, previous_record_digest, record_digest,
                     request["request_id"], request_digest, receipt_raw),
                )
                db.execute(
                    """INSERT INTO archive_floor_requests
                    (request_id,request_digest,request_json,receipt_json,external_sequence)
                    VALUES(?,?,?,?,?)""",
                    (request["request_id"], request_digest, request_raw, receipt_raw, sequence),
                )
                db.execute(
                    """INSERT INTO archive_floor_journal
                    (journal_sequence,event_json,previous_event_digest,event_digest) VALUES(?,?,?,?)""",
                    (sequence, event_raw, previous_event_digest, event_digest),
                )
                db.execute(
                    """INSERT INTO archive_floor_head(singleton,external_sequence,floor_digest,record_digest)
                    VALUES(1,?,?,?)
                    ON CONFLICT(singleton) DO UPDATE SET external_sequence=excluded.external_sequence,
                    floor_digest=excluded.floor_digest,record_digest=excluded.record_digest""",
                    (sequence, floor_digest, record_digest),
                )
                db.execute("COMMIT")
                return receipt
            except sqlite3.Error as exc:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise StatusProofArchiveExternalFloorError("ARCHIVE_FLOOR_SQLITE_UNAVAILABLE") from exc
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
            finally:
                db.close()

    def initialize_floor(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._mutate(request, "INITIALIZE_FLOOR")

    def advance_floor_cas(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._mutate(request, "ADVANCE_FLOOR_CAS")


__all__ = ["SQLiteStatusProofArchiveExternalFloorAuthority"]
