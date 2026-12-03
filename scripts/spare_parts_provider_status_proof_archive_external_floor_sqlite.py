from __future__ import annotations

import base64
import hashlib
import re
import sqlite3
from types import MappingProxyType
from pathlib import Path
from threading import RLock
from typing import Any, Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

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
    verify_archive_floor_minimum_and_catch_up,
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

    def _read_receipt(self, body: Mapping[str, Any]) -> dict[str, Any]:
        normalized = dict(body)
        signature = self.signing_key.sign(
            _READ_RECEIPT_DOMAIN + _canonical(normalized)
        )
        return {
            **normalized,
            "signature_base64": base64.b64encode(signature).decode("ascii"),
        }

    def _read_receipt_scope(self, operation: str, outcome: str, nonce: str, **values) -> dict[str, Any]:
        return {
            "format": _READ_RECEIPT_FORMAT,
            "authority_id": self.pin.authority_id,
            "authority_epoch": self.pin.authority_epoch,
            "cluster_id": self.pin.cluster_id,
            "key_id": self.pin.key_id,
            "trust_revision": self.pin.trust_revision,
            "operation": operation,
            "outcome": outcome,
            "archive_id": self.pin.archive_id,
            "provider_id": self.pin.provider_id,
            "provider_account_id": self.pin.provider_account_id,
            "provider_authority_id": self.pin.provider_authority_id,
            "lookup_contract_id": self.pin.lookup_contract_id,
            "witness_id": self.pin.witness_id,
            "namespace_id": self.pin.namespace_id,
            "namespace_generation": self.pin.namespace_generation,
            "nonce": nonce,
            "floor": None,
            "floor_record_digest": _ZERO,
            "source_receipt_digest": _ZERO,
            "source_record_digest": _ZERO,
            "request_id": None,
            "request_digest": None,
            "request": None,
            "mutation_receipt": None,
            "external_sequence": None,
            "record": None,
            "previous_floor": None,
            "previous_record_digest": None,
            "source_root_typed_receipt": None,
            "rollback_resistant": False,
            "cross_node_supported": False,
            **values,
        }

    @staticmethod
    def _validate_read_nonce(nonce: str) -> None:
        if not isinstance(nonce, str) or not re.fullmatch(r"[0-9a-f]{64}", nonce):
            raise StatusProofArchiveExternalFloorIntegrityError("READ_NONCE_INVALID")

    def get_floor(self, nonce: str) -> dict[str, Any]:
        """Return a nonce-bound signed read receipt for the current local floor."""
        self._validate_read_nonce(nonce)
        with self._lock:
            db = self._connect()
            try:
                db.execute("BEGIN")
                self._assert_config(db)
                floor = self._load_and_verify(db)
                row = db.execute(
                    "SELECT * FROM archive_floor_records WHERE external_sequence=?",
                    (floor.external_sequence,),
                ).fetchone() if floor.external_sequence else None
                if row is None:
                    body = self._read_receipt_scope(
                        "GET_FLOOR", "NOT_INITIALIZED", nonce,
                        floor=floor.to_dict(),
                    )
                else:
                    request_row = db.execute(
                        "SELECT request_json FROM archive_floor_requests WHERE request_id=?",
                        (str(row["request_id"]),),
                    ).fetchone()
                    request = _decode_object(bytes(request_row["request_json"]), "persisted_request")
                    mutation_receipt = _decode_object(bytes(row["receipt_json"]), "persisted_floor_receipt")
                    body = self._read_receipt_scope(
                        "GET_FLOOR", "FLOOR", nonce,
                        floor=floor.to_dict(),
                        floor_record_digest=str(row["record_digest"]),
                        source_receipt_digest=mutation_receipt["source_receipt_digest"],
                        source_record_digest=mutation_receipt["source_record_digest"],
                        request_id=str(row["request_id"]),
                        request=request,
                        request_digest=str(row["request_digest"]),
                        mutation_receipt=mutation_receipt,
                        external_sequence=floor.external_sequence,
                        source_root_typed_receipt=request["root_typed_receipt"],
                    )
                db.execute("COMMIT")
                return self._read_receipt(body)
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

    def get_request(self, request_id: str, request_digest: str, nonce: str) -> dict[str, Any]:
        """Resolve a mutation's outcome without changing the original request."""
        if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,191}", request_id):
            raise StatusProofArchiveExternalFloorIntegrityError("REQUEST_ID_INVALID")
        if not isinstance(request_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", request_digest):
            raise StatusProofArchiveExternalFloorIntegrityError("REQUEST_DIGEST_INVALID")
        self._validate_read_nonce(nonce)
        with self._lock:
            db = self._connect()
            try:
                db.execute("BEGIN")
                self._assert_config(db)
                self._load_and_verify(db)
                row = db.execute(
                    """SELECT q.request_digest,q.request_json,q.receipt_json,q.external_sequence,
                              r.floor_digest,r.record_digest
                       FROM archive_floor_requests q
                       JOIN archive_floor_records r ON r.external_sequence=q.external_sequence
                       WHERE q.request_id=?""",
                    (request_id,),
                ).fetchone()
                if row is None:
                    body = self._read_receipt_scope(
                        "GET_REQUEST", "NOT_FOUND", nonce,
                        request_id=request_id, request_digest=request_digest,
                    )
                else:
                    if str(row["request_digest"]) != request_digest:
                        raise StatusProofArchiveExternalFloorConflict("IDEMPOTENCY_KEY_REUSE")
                    request = _decode_object(bytes(row["request_json"]), "persisted_request")
                    mutation_receipt = _decode_object(bytes(row["receipt_json"]), "persisted_floor_receipt")
                    if archive_external_floor_request_digest(request) != request_digest:
                        raise StatusProofArchiveExternalFloorIntegrityError("REQUEST_DIGEST_REVALIDATION_FAILED")
                    body = self._read_receipt_scope(
                        "GET_REQUEST", "COMMITTED", nonce,
                        floor=mutation_receipt["floor"],
                        floor_record_digest=str(row["record_digest"]),
                        source_receipt_digest=mutation_receipt["source_receipt_digest"],
                        source_record_digest=mutation_receipt["source_record_digest"],
                        request_id=request_id,
                        request_digest=request_digest,
                        request=request,
                        mutation_receipt=mutation_receipt,
                        external_sequence=int(row["external_sequence"]),
                        source_root_typed_receipt=request["root_typed_receipt"],
                    )
                db.execute("COMMIT")
                return self._read_receipt(body)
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

    def get_record(self, external_sequence: int, nonce: str) -> dict[str, Any]:
        """Return one verified historical floor record; gaps below head fail closed."""
        if isinstance(external_sequence, bool) or not isinstance(external_sequence, int) or external_sequence < 1:
            raise StatusProofArchiveExternalFloorIntegrityError("EXTERNAL_SEQUENCE_INVALID")
        self._validate_read_nonce(nonce)
        with self._lock:
            db = self._connect()
            try:
                db.execute("BEGIN")
                self._assert_config(db)
                head = self._load_and_verify(db)
                if external_sequence > head.external_sequence:
                    body = self._read_receipt_scope(
                        "GET_RECORD", "NOT_FOUND", nonce,
                        external_sequence=external_sequence,
                    )
                else:
                    row = db.execute(
                        "SELECT * FROM archive_floor_records WHERE external_sequence=?",
                        (external_sequence,),
                    ).fetchone()
                    if row is None:
                        raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_RECORD_GAP_BELOW_HEAD")
                    request_row = db.execute(
                        "SELECT request_json FROM archive_floor_requests WHERE request_id=?",
                        (str(row["request_id"]),),
                    ).fetchone()
                    request = _decode_object(bytes(request_row["request_json"]), "persisted_request")
                    mutation_receipt = _decode_object(bytes(row["receipt_json"]), "persisted_floor_receipt")
                    if external_sequence == 1:
                        previous_floor = StatusProofArchiveExternalFloor().to_dict()
                    else:
                        previous_row = db.execute(
                            "SELECT floor_json FROM archive_floor_records WHERE external_sequence=?",
                            (external_sequence - 1,),
                        ).fetchone()
                        if previous_row is None:
                            raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_FLOOR_RECORD_PREDECESSOR_MISSING")
                        previous_floor = normalize_archive_external_floor(
                            _decode_object(bytes(previous_row["floor_json"]), "previous_floor")
                        )
                    body = self._read_receipt_scope(
                        "GET_RECORD", "RECORD", nonce,
                        floor=_decode_object(bytes(row["floor_json"]), "persisted_floor"),
                        floor_record_digest=str(row["record_digest"]),
                        source_receipt_digest=mutation_receipt["source_receipt_digest"],
                        source_record_digest=mutation_receipt["source_record_digest"],
                        request_id=str(row["request_id"]),
                        request_digest=str(row["request_digest"]),
                        mutation_receipt=mutation_receipt,
                        external_sequence=external_sequence,
                        record={
                            "external_sequence": external_sequence,
                            "floor": _decode_object(bytes(row["floor_json"]), "persisted_floor"),
                            "floor_digest": str(row["floor_digest"]),
                            "record_digest": str(row["record_digest"]),
                            "previous_record_digest": str(row["previous_record_digest"]),
                        },
                        previous_floor=previous_floor,
                        previous_record_digest=str(row["previous_record_digest"]),
                        source_root_typed_receipt=request["root_typed_receipt"],
                    )
                db.execute("COMMIT")
                return self._read_receipt(body)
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

    def recover_unknown_outcome(self, original_request: Mapping[str, Any], recovery_nonce: str) -> dict[str, Any]:
        """Query first; replay only an exact original request after signed NOT_FOUND."""
        request = normalize_archive_external_floor_request(original_request)
        digest = archive_external_floor_request_digest(request)
        read_receipt = self.get_request(request["request_id"], digest, recovery_nonce)
        verified = verify_archive_external_floor_read_receipt(
            _canonical(read_receipt), self.pin, expected_operation="GET_REQUEST",
            expected_nonce=recovery_nonce, expected_request_id=request["request_id"],
            expected_request_digest=digest,
        )
        if verified["outcome"] == "COMMITTED":
            return dict(verified["mutation_receipt"])
        if verified["outcome"] != "NOT_FOUND":
            raise StatusProofArchiveExternalFloorIntegrityError("UNKNOWN_OUTCOME_READ_STATUS_INVALID")
        # Preserve the original bytes, nonce, request ID and digest; do not mint a replacement request.
        if request["operation"] == "INITIALIZE_FLOOR":
            return self.initialize_floor(request)
        return self.advance_floor_cas(request)

    def initialize_floor(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._mutate(request, "INITIALIZE_FLOOR")

    def advance_floor_cas(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._mutate(request, "ADVANCE_FLOOR_CAS")



_READ_RECEIPT_FORMAT = "status-proof-archive-external-floor-read-receipt/v1"
_READ_RECEIPT_DOMAIN = b"MCA/CH17/STATUS-PROOF-ARCHIVE-EXTERNAL-FLOOR-READ-RECEIPT/v1\0"


def verify_archive_external_floor_read_receipt(
    value: Mapping[str, Any] | bytes | str,
    pin: StatusProofArchiveExternalFloorAuthorityTrustPin,
    *,
    expected_operation: str,
    expected_nonce: str,
    expected_request_id: str | None = None,
    expected_request_digest: str | None = None,
) -> Mapping[str, Any]:
    receipt = dict(value) if isinstance(value, Mapping) else _decode_object(value, "archive_floor_read_receipt")
    signature_text = receipt.pop("signature_base64", None)
    required = {
        "format", "authority_id", "authority_epoch", "cluster_id", "key_id", "trust_revision",
        "operation", "outcome", "archive_id", "provider_id", "provider_account_id",
        "provider_authority_id", "lookup_contract_id", "witness_id", "namespace_id",
        "namespace_generation", "nonce", "floor", "floor_record_digest",
        "source_receipt_digest", "source_record_digest", "request_id", "request_digest",
        "request", "mutation_receipt", "external_sequence", "record", "previous_floor",
        "previous_record_digest", "source_root_typed_receipt", "rollback_resistant",
        "cross_node_supported",
    }
    if set(receipt) != required or receipt["format"] != _READ_RECEIPT_FORMAT:
        raise StatusProofArchiveExternalFloorIntegrityError("READ_RECEIPT_FIELDS_OR_FORMAT_INVALID")
    if (
        receipt["authority_id"], receipt["authority_epoch"], receipt["cluster_id"],
        receipt["key_id"], receipt["trust_revision"], receipt["archive_id"],
        receipt["provider_id"], receipt["provider_account_id"], receipt["provider_authority_id"],
        receipt["lookup_contract_id"], receipt["witness_id"], receipt["namespace_id"],
        receipt["namespace_generation"],
    ) != (
        pin.authority_id, pin.authority_epoch, pin.cluster_id, pin.key_id,
        pin.trust_revision, pin.archive_id, pin.provider_id, pin.provider_account_id,
        pin.provider_authority_id, pin.lookup_contract_id, pin.witness_id,
        pin.namespace_id, pin.namespace_generation,
    ):
        raise StatusProofArchiveExternalFloorIntegrityError("READ_RECEIPT_TRUST_SCOPE_MISMATCH")
    if (receipt["operation"], receipt["nonce"]) != (expected_operation, expected_nonce):
        raise StatusProofArchiveExternalFloorIntegrityError("READ_RECEIPT_OPERATION_OR_NONCE_MISMATCH")
    if (
        (expected_request_id is not None and receipt["request_id"] != expected_request_id)
        or (expected_request_digest is not None and receipt["request_digest"] != expected_request_digest)
    ):
        raise StatusProofArchiveExternalFloorIntegrityError("READ_RECEIPT_REQUEST_BINDING_MISMATCH")
    if receipt["rollback_resistant"] is not False or receipt["cross_node_supported"] is not False:
        raise StatusProofArchiveExternalFloorIntegrityError("READ_RECEIPT_CAPABILITY_CLAIM_INVALID")
    allowed = {
        "GET_FLOOR": {"FLOOR", "NOT_INITIALIZED"},
        "GET_REQUEST": {"COMMITTED", "NOT_FOUND"},
        "GET_RECORD": {"RECORD", "NOT_FOUND"},
    }
    if receipt["outcome"] not in allowed.get(expected_operation, set()):
        raise StatusProofArchiveExternalFloorIntegrityError("READ_RECEIPT_OUTCOME_INVALID")
    for field in ("floor_record_digest", "source_receipt_digest", "source_record_digest"):
        if not isinstance(receipt[field], str) or not re.fullmatch(r"[0-9a-f]{64}", receipt[field]):
            raise StatusProofArchiveExternalFloorIntegrityError("READ_RECEIPT_DIGEST_INVALID")
    try:
        signature = base64.b64decode(signature_text, validate=True)
        Ed25519PublicKey.from_public_bytes(pin.public_key).verify(
            signature, _READ_RECEIPT_DOMAIN + _canonical(receipt)
        )
    except (ValueError, TypeError, InvalidSignature) as exc:
        raise StatusProofArchiveExternalFloorIntegrityError("READ_RECEIPT_SIGNATURE_INVALID") from exc
    if receipt["floor"] is not None:
        normalized_floor = normalize_archive_external_floor(receipt["floor"])
        if normalized_floor != receipt["floor"]:
            raise StatusProofArchiveExternalFloorIntegrityError("READ_RECEIPT_FLOOR_CANONICAL_INVALID")
    if receipt["outcome"] == "COMMITTED":
        if not isinstance(receipt["request"], Mapping) or not isinstance(receipt["mutation_receipt"], Mapping):
            raise StatusProofArchiveExternalFloorIntegrityError("READ_RECEIPT_COMMITTED_EVIDENCE_MISSING")
        request = normalize_archive_external_floor_request(receipt["request"])
        if archive_external_floor_request_digest(request) != receipt["request_digest"]:
            raise StatusProofArchiveExternalFloorIntegrityError("READ_RECEIPT_REQUEST_DIGEST_MISMATCH")
        verify_archive_external_floor_receipt(
            _canonical(receipt["mutation_receipt"]), pin, expected_nonce=request["nonce"],
            expected_operation=request["operation"], expected_request_id=request["request_id"],
            expected_request_digest=receipt["request_digest"],
        )
    if expected_operation == "GET_RECORD" and receipt["outcome"] == "RECORD":
        if not isinstance(receipt["record"], Mapping) or not isinstance(receipt["previous_floor"], Mapping):
            raise StatusProofArchiveExternalFloorIntegrityError("READ_RECEIPT_RECORD_EVIDENCE_MISSING")
        if int(receipt["record"]["external_sequence"]) != receipt["external_sequence"]:
            raise StatusProofArchiveExternalFloorIntegrityError("READ_RECEIPT_RECORD_SEQUENCE_MISMATCH")
    return MappingProxyType(receipt)


def verify_signed_local_floor_and_minimum_catch_up(
    read_receipt: Mapping[str, Any] | bytes | str,
    pin: StatusProofArchiveExternalFloorAuthorityTrustPin,
    minimum_floor: StatusProofArchiveExternalFloor,
    head_receipt: Mapping[str, Any] | bytes | str,
    record_receipts: list[Mapping[str, Any] | bytes | str] | tuple[Mapping[str, Any] | bytes | str, ...],
    root_pin,
    membership: StatusProofArchiveHeadQuorumMembership,
    *,
    expected_read_nonce: str,
    expected_head_nonce: str,
    record_nonces: list[str] | tuple[str, ...],
    witness_id: str,
    namespace_id: str,
    namespace_generation: str,
    archive_id: str,
) -> StatusProofArchiveExternalFloor:
    """Verify a signed local SQLite floor read, then bind it to an out-of-band minimum and Root chain.

    This is a verification-only composition. It does not persist the returned floor,
    perform CAS, or turn the SQLite reference into a rollback-resistant authority.
    """
    observed = verify_archive_external_floor_read_receipt(
        read_receipt, pin, expected_operation="GET_FLOOR",
        expected_nonce=expected_read_nonce,
    )
    if observed["outcome"] == "NOT_INITIALIZED":
        genesis = StatusProofArchiveExternalFloor()
        if (
            observed["floor"] != genesis.to_dict()
            or observed["floor_record_digest"] != _ZERO
            or observed["source_receipt_digest"] != _ZERO
            or observed["source_record_digest"] != _ZERO
            or observed["mutation_receipt"] is not None
            or observed["request"] is not None
            or observed["request_id"] is not None
            or observed["request_digest"] is not None
            or observed["source_root_typed_receipt"] is not None
            or observed["external_sequence"] is not None
        ):
            raise StatusProofArchiveExternalFloorIntegrityError(
                "SIGNED_LOCAL_GENESIS_READ_EVIDENCE_INVALID"
            )
        observed_floor = genesis
    else:
        if observed["outcome"] != "FLOOR":
            raise StatusProofArchiveExternalFloorIntegrityError("SIGNED_LOCAL_FLOOR_OUTCOME_INVALID")
        request = normalize_archive_external_floor_request(observed["request"])
        request_digest = archive_external_floor_request_digest(request)
        if (
            observed["request_id"] != request["request_id"]
            or observed["request_digest"] != request_digest
            or observed["external_sequence"] != observed["floor"]["external_sequence"]
            or observed["source_root_typed_receipt"] != request["root_typed_receipt"]
            or observed["mutation_receipt"] is None
        ):
            raise StatusProofArchiveExternalFloorIntegrityError(
                "SIGNED_LOCAL_FLOOR_REQUEST_BINDING_INVALID"
            )
        mutation = verify_archive_external_floor_receipt(
            observed["mutation_receipt"], pin,
            expected_nonce=request["nonce"],
            expected_operation=request["operation"],
            expected_request_id=request["request_id"],
            expected_request_digest=request_digest,
        )
        if (
            mutation["floor"] != observed["floor"]
            or mutation["previous_floor"] != request["expected_floor"]
            or mutation["source_receipt_digest"] != observed["source_receipt_digest"]
            or mutation["source_record_digest"] != observed["source_record_digest"]
            or observed["source_record_digest"] != observed["floor"]["root_record_digest"]
            or observed["floor_record_digest"] == _ZERO
            or observed["external_sequence"] < 1
        ):
            raise StatusProofArchiveExternalFloorIntegrityError(
                "SIGNED_LOCAL_FLOOR_MUTATION_BINDING_INVALID"
            )
        observed_floor = StatusProofArchiveExternalFloor(**{
            key: observed["floor"][key] for key in (
                "external_sequence", "archive_generation", "manifest_digest",
                "object_sha256", "archive_checkpoint_digest", "root_record_digest",
            )
        })
    return verify_archive_floor_minimum_and_catch_up(
        observed_floor, minimum_floor, head_receipt, record_receipts,
        root_pin, membership,
        expected_head_nonce=expected_head_nonce,
        record_nonces=record_nonces,
        witness_id=witness_id,
        namespace_id=namespace_id,
        namespace_generation=namespace_generation,
        archive_id=archive_id,
    )


__all__ = ["SQLiteStatusProofArchiveExternalFloorAuthority", "verify_archive_external_floor_read_receipt", "verify_signed_local_floor_and_minimum_catch_up"]
