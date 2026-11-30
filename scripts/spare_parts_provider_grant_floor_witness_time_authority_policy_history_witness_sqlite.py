#!/usr/bin/env python3
"""SQLite persistence adapter for the Time Authority policy-history Witness.

This is a single-host local reference implementation. It persists the Witness
record chain and idempotency journal atomically, but is not WORM and does not
protect against replacement or rollback of the database file or backup domain.
"""
from __future__ import annotations

import base64
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history import (
    TrustPolicyHistoryAnchorCheckpoint,
    _time_text,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness import (
    PolicyHistoryCheckpointWitnessRecord,
    PolicyHistoryWitnessConflict,
    PolicyHistoryWitnessError,
    PolicyHistoryWitnessMissing,
    _MAX_SEQUENCE,
    _ZERO,
    _assert_checkpoint_progression,
    _identity,
    _make_record,
    _request_digest,
    _validate_checkpoint,
    _validate_record,
)

_SCHEMA_VERSION = 1
_MAX_RECORDS_PER_POLICY = 2048
_MAX_CHECKPOINT_BYTES = 64 * 1024
_META_TABLE = "policy_history_witness_meta"
_RECORD_TABLE = "policy_history_witness_records"
_REQUEST_TABLE = "policy_history_witness_requests"
_HEX = frozenset("0123456789abcdef")
_CHECKPOINT_FIELDS = {
    "policy_id",
    "first_revision",
    "head_revision",
    "head_record_digest",
    "head_snapshot_sha256",
    "created_at",
    "authority_id",
    "authority_revision",
    "authority_snapshot_digest",
    "signature_algorithm",
    "signature_base64",
}


class SQLitePolicyHistoryWitnessError(PolicyHistoryWitnessError):
    """SQLite Witness persistence, schema, or read-back integrity failure."""


def _is_sha256(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in _HEX for character in value)
    )


def _canonical_json(value: object) -> bytes:
    try:
        return json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise SQLitePolicyHistoryWitnessError("checkpoint serialization failed") from exc


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise SQLitePolicyHistoryWitnessError("checkpoint contains a duplicate JSON field")
        result[key] = value
    return result


def _checkpoint_bytes(checkpoint: TrustPolicyHistoryAnchorCheckpoint) -> bytes:
    if not isinstance(checkpoint, TrustPolicyHistoryAnchorCheckpoint):
        raise SQLitePolicyHistoryWitnessError("signed TrustPolicyHistoryAnchorCheckpoint is required")
    if type(checkpoint.signature) is not bytes or not checkpoint.signature:
        raise SQLitePolicyHistoryWitnessError("checkpoint signature must be non-empty immutable bytes")
    fields = {
        "policy_id": checkpoint.policy_id,
        "first_revision": checkpoint.first_revision,
        "head_revision": checkpoint.head_revision,
        "head_record_digest": checkpoint.head_record_digest,
        "head_snapshot_sha256": checkpoint.head_snapshot_sha256,
        "created_at": _time_text(checkpoint.created_at),
        "authority_id": checkpoint.authority_id,
        "authority_revision": checkpoint.authority_revision,
        "authority_snapshot_digest": checkpoint.authority_snapshot_digest,
        "signature_algorithm": checkpoint.signature_algorithm,
        "signature_base64": base64.b64encode(checkpoint.signature).decode("ascii"),
    }
    return _canonical_json(fields)


def _checkpoint_from_bytes(raw: bytes) -> TrustPolicyHistoryAnchorCheckpoint:
    if type(raw) is not bytes or not raw or len(raw) > _MAX_CHECKPOINT_BYTES:
        raise SQLitePolicyHistoryWitnessError("persisted checkpoint bytes are missing or oversized")
    try:
        parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except SQLitePolicyHistoryWitnessError:
        raise
    except (UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise SQLitePolicyHistoryWitnessError("persisted checkpoint JSON is malformed") from exc
    if not isinstance(parsed, dict) or set(parsed) != _CHECKPOINT_FIELDS:
        raise SQLitePolicyHistoryWitnessError("persisted checkpoint field set is invalid")
    for field in ("first_revision", "head_revision", "authority_revision"):
        value = parsed[field]
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise SQLitePolicyHistoryWitnessError(f"persisted checkpoint {field} is invalid")
    if not isinstance(parsed["created_at"], str):
        raise SQLitePolicyHistoryWitnessError("persisted checkpoint timestamp is invalid")
    try:
        created_at = datetime.fromisoformat(parsed["created_at"].replace("Z", "+00:00"))
    except ValueError as exc:
        raise SQLitePolicyHistoryWitnessError("persisted checkpoint timestamp is malformed") from exc
    encoded_signature = parsed["signature_base64"]
    if not isinstance(encoded_signature, str):
        raise SQLitePolicyHistoryWitnessError("persisted checkpoint signature encoding is invalid")
    try:
        signature = base64.b64decode(encoded_signature, validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise SQLitePolicyHistoryWitnessError("persisted checkpoint signature encoding is malformed") from exc
    if not signature:
        raise SQLitePolicyHistoryWitnessError("persisted checkpoint signature is empty")
    try:
        checkpoint = TrustPolicyHistoryAnchorCheckpoint(
            policy_id=parsed["policy_id"],
            first_revision=parsed["first_revision"],
            head_revision=parsed["head_revision"],
            head_record_digest=parsed["head_record_digest"],
            head_snapshot_sha256=parsed["head_snapshot_sha256"],
            created_at=created_at,
            authority_id=parsed["authority_id"],
            authority_revision=parsed["authority_revision"],
            authority_snapshot_digest=parsed["authority_snapshot_digest"],
            signature_algorithm=parsed["signature_algorithm"],
            signature=signature,
        )
    except Exception as exc:
        raise SQLitePolicyHistoryWitnessError("persisted checkpoint claims are invalid") from exc
    if _checkpoint_bytes(checkpoint) != raw:
        raise SQLitePolicyHistoryWitnessError("persisted checkpoint JSON is not canonical")
    return checkpoint


class SQLitePolicyHistoryCheckpointWitness:
    """Persistent, single-host implementation of PolicyHistoryCheckpointWitness.

    Each mutation uses BEGIN IMMEDIATE and writes both the monotonic record and
    request-id/payload-digest mapping in one transaction. Separate instances and
    processes therefore serialize CAS decisions through SQLite's writer lock.
    Reads rebuild the complete sequence and request journal before returning.
    UPDATE/DELETE triggers are defense in depth, not WORM: a database owner can
    replace the file, alter the schema, or restore an older backup.
    """

    local_only = True

    def __init__(
        self,
        database: str | Path,
        witness_id: str,
        *,
        timeout: float = 15.0,
    ) -> None:
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise SQLitePolicyHistoryWitnessError("timeout must be a positive number")
        raw_path = str(database)
        if raw_path == ":memory:" or raw_path.startswith("file::memory:"):
            raise SQLitePolicyHistoryWitnessError("a persistent SQLite file path is required")
        self.database = str(Path(raw_path).expanduser().resolve())
        self.witness_id = _identity(witness_id, "witness_id")
        self.timeout = float(timeout)
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            self.database,
            timeout=self.timeout,
            isolation_level=None,
        )
        db.row_factory = sqlite3.Row
        db.execute(f"PRAGMA busy_timeout={int(self.timeout * 1000)}")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _initialize(self) -> None:
        db = self._connect()
        try:
            mode = str(db.execute("PRAGMA journal_mode=WAL").fetchone()[0]).lower()
            if mode != "wal":
                raise SQLitePolicyHistoryWitnessError("SQLite WAL mode is required")
            db.execute("BEGIN IMMEDIATE")
            version = int(db.execute("PRAGMA user_version").fetchone()[0])
            if version not in (0, _SCHEMA_VERSION):
                raise SQLitePolicyHistoryWitnessError("unsupported Witness SQLite schema version")
            db.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {_META_TABLE} (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    witness_id TEXT NOT NULL,
                    schema_version INTEGER NOT NULL
                )
                """
            )
            db.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {_RECORD_TABLE} (
                    policy_id TEXT NOT NULL,
                    sequence INTEGER NOT NULL CHECK (sequence >= 0),
                    witness_id TEXT NOT NULL,
                    request_id TEXT NOT NULL UNIQUE,
                    checkpoint_bytes BLOB NOT NULL,
                    checkpoint_digest TEXT NOT NULL,
                    previous_record_digest TEXT NOT NULL,
                    record_digest TEXT NOT NULL,
                    PRIMARY KEY (policy_id, sequence)
                ) WITHOUT ROWID
                """
            )
            db.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {_REQUEST_TABLE} (
                    request_id TEXT PRIMARY KEY,
                    payload_digest TEXT NOT NULL,
                    policy_id TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    record_digest TEXT NOT NULL,
                    FOREIGN KEY (policy_id, sequence)
                        REFERENCES {_RECORD_TABLE}(policy_id, sequence)
                ) WITHOUT ROWID
                """
            )
            metadata = db.execute(
                f"SELECT witness_id, schema_version FROM {_META_TABLE} WHERE singleton=1"
            ).fetchone()
            if metadata is None:
                db.execute(
                    f"INSERT INTO {_META_TABLE}(singleton, witness_id, schema_version) VALUES(1, ?, ?)",
                    (self.witness_id, _SCHEMA_VERSION),
                )
            elif metadata["witness_id"] != self.witness_id or int(metadata["schema_version"]) != _SCHEMA_VERSION:
                raise SQLitePolicyHistoryWitnessError("database is pinned to another Witness identity or schema")
            for table, prefix in (
                (_META_TABLE, "meta"),
                (_RECORD_TABLE, "records"),
                (_REQUEST_TABLE, "requests"),
            ):
                db.execute(
                    f"""
                    CREATE TRIGGER IF NOT EXISTS {prefix}_no_update
                    BEFORE UPDATE ON {table}
                    BEGIN
                        SELECT RAISE(ABORT, 'policy-history Witness store is append-only');
                    END
                    """
                )
                db.execute(
                    f"""
                    CREATE TRIGGER IF NOT EXISTS {prefix}_no_delete
                    BEFORE DELETE ON {table}
                    BEGIN
                        SELECT RAISE(ABORT, 'policy-history Witness store is append-only');
                    END
                    """
                )
            if version == 0:
                db.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")
            db.execute("COMMIT")
        except Exception as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            if isinstance(exc, PolicyHistoryWitnessError):
                raise
            if isinstance(exc, sqlite3.DatabaseError):
                raise SQLitePolicyHistoryWitnessError("Witness SQLite schema initialization failed") from exc
            raise
        finally:
            db.close()

    def _row_to_record(self, row: sqlite3.Row) -> PolicyHistoryCheckpointWitnessRecord:
        try:
            witness_id = str(row["witness_id"])
            if witness_id != self.witness_id:
                raise SQLitePolicyHistoryWitnessError("persisted Witness identity differs from configured identity")
            checkpoint = _checkpoint_from_bytes(bytes(row["checkpoint_bytes"]))
            record = _make_record(
                witness_id=witness_id,
                checkpoint=checkpoint,
                sequence=int(row["sequence"]),
                request_id=str(row["request_id"]),
                previous_record_digest=str(row["previous_record_digest"]),
                checkpoint_digest=str(row["checkpoint_digest"]),
            )
            _validate_record(record)
            if record.record_digest != str(row["record_digest"]):
                raise SQLitePolicyHistoryWitnessError("persisted Witness record digest mismatch")
            if record.policy_id != str(row["policy_id"]):
                raise SQLitePolicyHistoryWitnessError("persisted Witness policy identity mismatch")
            return record
        except PolicyHistoryWitnessError:
            raise
        except Exception as exc:
            raise SQLitePolicyHistoryWitnessError("persisted Witness record is malformed") from exc

    @staticmethod
    def _request_payload_digest(row: sqlite3.Row) -> str:
        digest = row["payload_digest"]
        if not _is_sha256(digest):
            raise SQLitePolicyHistoryWitnessError("persisted request payload digest is malformed")
        return str(digest)

    def _load_chain(
        self,
        db: sqlite3.Connection,
        policy_id: str,
    ) -> tuple[PolicyHistoryCheckpointWitnessRecord, ...]:
        rows = db.execute(
            f"SELECT * FROM {_RECORD_TABLE} WHERE policy_id=? ORDER BY sequence ASC",
            (policy_id,),
        ).fetchall()
        if not rows:
            raise PolicyHistoryWitnessMissing("independent policy-history checkpoint is missing")
        if len(rows) > _MAX_RECORDS_PER_POLICY:
            raise SQLitePolicyHistoryWitnessError("persisted Witness chain exceeds the bounded record count")
        request_count = int(
            db.execute(
                f"SELECT COUNT(*) FROM {_REQUEST_TABLE} WHERE policy_id=?",
                (policy_id,),
            ).fetchone()[0]
        )
        if request_count != len(rows):
            raise SQLitePolicyHistoryWitnessError("persisted Witness request journal has missing or extra entries")

        records: list[PolicyHistoryCheckpointWitnessRecord] = []
        previous_digest = _ZERO
        previous_checkpoint: TrustPolicyHistoryAnchorCheckpoint | None = None
        for expected_sequence, row in enumerate(rows):
            record = self._row_to_record(row)
            if record.sequence != expected_sequence:
                raise SQLitePolicyHistoryWitnessError("persisted Witness sequence is missing, duplicated, or reordered")
            if record.previous_record_digest != previous_digest:
                raise SQLitePolicyHistoryWitnessError("persisted Witness previous-record chain is broken")
            if previous_checkpoint is not None:
                _assert_checkpoint_progression(previous_checkpoint, record.checkpoint)

            request = db.execute(
                f"SELECT * FROM {_REQUEST_TABLE} WHERE request_id=?",
                (record.request_id,),
            ).fetchone()
            if request is None:
                raise SQLitePolicyHistoryWitnessError("persisted Witness record has no request journal entry")
            stored_payload_digest = self._request_payload_digest(request)
            if record.sequence == 0:
                expected_payload_digest = _request_digest(
                    "INITIALIZE",
                    record.policy_id,
                    record.request_id,
                    record.checkpoint_digest,
                    None,
                    None,
                )
            else:
                expected_payload_digest = _request_digest(
                    "ADVANCE",
                    record.policy_id,
                    record.request_id,
                    record.checkpoint_digest,
                    record.sequence - 1,
                    record.previous_record_digest,
                )
            if stored_payload_digest != expected_payload_digest:
                raise SQLitePolicyHistoryWitnessError("persisted request payload digest differs from its record")
            if (
                str(request["policy_id"]) != record.policy_id
                or int(request["sequence"]) != record.sequence
                or str(request["record_digest"]) != record.record_digest
            ):
                raise SQLitePolicyHistoryWitnessError("persisted request journal does not match its Witness record")
            records.append(record)
            previous_digest = record.record_digest
            previous_checkpoint = record.checkpoint
        return tuple(records)

    def _request_record(
        self,
        db: sqlite3.Connection,
        request_id: str,
    ) -> tuple[str, PolicyHistoryCheckpointWitnessRecord] | None:
        request = db.execute(
            f"SELECT * FROM {_REQUEST_TABLE} WHERE request_id=?",
            (request_id,),
        ).fetchone()
        if request is None:
            return None
        payload_digest = self._request_payload_digest(request)
        policy_id = str(request["policy_id"])
        records = self._load_chain(db, policy_id)
        sequence = int(request["sequence"])
        if sequence < 0 or sequence >= len(records):
            raise SQLitePolicyHistoryWitnessError("request journal references a missing Witness sequence")
        record = records[sequence]
        if (
            record.request_id != request_id
            or record.record_digest != str(request["record_digest"])
            or record.policy_id != policy_id
        ):
            raise SQLitePolicyHistoryWitnessError("request journal target does not match its Witness record")
        return payload_digest, record

    @staticmethod
    def _insert_record(
        db: sqlite3.Connection,
        record: PolicyHistoryCheckpointWitnessRecord,
        payload_digest: str,
    ) -> None:
        checkpoint_bytes = _checkpoint_bytes(record.checkpoint)
        db.execute(
            f"""
            INSERT INTO {_RECORD_TABLE}(
                policy_id, sequence, witness_id, request_id, checkpoint_bytes,
                checkpoint_digest, previous_record_digest, record_digest
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.policy_id,
                record.sequence,
                record.witness_id,
                record.request_id,
                sqlite3.Binary(checkpoint_bytes),
                record.checkpoint_digest,
                record.previous_record_digest,
                record.record_digest,
            ),
        )
        db.execute(
            f"""
            INSERT INTO {_REQUEST_TABLE}(
                request_id, payload_digest, policy_id, sequence, record_digest
            ) VALUES(?, ?, ?, ?, ?)
            """,
            (
                record.request_id,
                payload_digest,
                record.policy_id,
                record.sequence,
                record.record_digest,
            ),
        )

    def initialize(
        self,
        checkpoint: TrustPolicyHistoryAnchorCheckpoint,
        *,
        authority_snapshot,
        request_id: str,
        expected_absent: bool,
    ) -> PolicyHistoryCheckpointWitnessRecord:
        _identity(request_id, "request_id")
        if expected_absent is not True:
            raise PolicyHistoryWitnessConflict("bootstrap requires explicit expected_absent=True")
        checkpoint_digest = _validate_checkpoint(checkpoint, authority_snapshot)
        payload_digest = _request_digest(
            "INITIALIZE",
            checkpoint.policy_id,
            request_id,
            checkpoint_digest,
            None,
            None,
        )
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            replay = self._request_record(db, request_id)
            if replay is not None:
                if replay[0] == payload_digest:
                    db.execute("COMMIT")
                    return replay[1]
                raise PolicyHistoryWitnessConflict("request_id was reused for a different Witness operation")
            existing = db.execute(
                f"SELECT 1 FROM {_RECORD_TABLE} WHERE policy_id=? LIMIT 1",
                (checkpoint.policy_id,),
            ).fetchone()
            if existing is not None:
                raise PolicyHistoryWitnessConflict("policy history Witness is already initialized")
            record = _make_record(
                self.witness_id,
                checkpoint,
                0,
                request_id,
                _ZERO,
                checkpoint_digest,
            )
            _validate_record(record)
            self._insert_record(db, record, payload_digest)
            db.execute("COMMIT")
            return record
        except Exception as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            if isinstance(exc, PolicyHistoryWitnessError):
                raise
            if isinstance(exc, sqlite3.DatabaseError):
                raise SQLitePolicyHistoryWitnessError("Witness bootstrap transaction failed") from exc
            raise
        finally:
            db.close()

    def read(self, policy_id: str) -> PolicyHistoryCheckpointWitnessRecord:
        _identity(policy_id, "policy_id")
        db = self._connect()
        try:
            db.execute("BEGIN")
            records = self._load_chain(db, policy_id)
            result = records[-1]
            db.execute("COMMIT")
            return result
        except Exception as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            if isinstance(exc, PolicyHistoryWitnessError):
                raise
            if isinstance(exc, sqlite3.DatabaseError):
                raise SQLitePolicyHistoryWitnessError("Witness read transaction failed") from exc
            raise
        finally:
            db.close()

    def advance(
        self,
        expected_sequence: int,
        expected_record_digest: str,
        checkpoint: TrustPolicyHistoryAnchorCheckpoint,
        *,
        authority_snapshot,
        request_id: str,
    ) -> PolicyHistoryCheckpointWitnessRecord:
        _identity(request_id, "request_id")
        if isinstance(expected_sequence, bool) or not isinstance(expected_sequence, int):
            raise PolicyHistoryWitnessError("expected_sequence must be an integer")
        if expected_sequence < 0 or expected_sequence >= _MAX_SEQUENCE:
            raise PolicyHistoryWitnessError("expected_sequence is outside the supported range")
        if not _is_sha256(expected_record_digest):
            raise PolicyHistoryWitnessError("expected_record_digest must be lowercase SHA-256 hex")
        checkpoint_digest = _validate_checkpoint(checkpoint, authority_snapshot)
        payload_digest = _request_digest(
            "ADVANCE",
            checkpoint.policy_id,
            request_id,
            checkpoint_digest,
            expected_sequence,
            expected_record_digest,
        )
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            replay = self._request_record(db, request_id)
            if replay is not None:
                if replay[0] == payload_digest:
                    db.execute("COMMIT")
                    return replay[1]
                raise PolicyHistoryWitnessConflict("request_id was reused for a different Witness operation")
            current_chain = self._load_chain(db, checkpoint.policy_id)
            current = current_chain[-1]
            if current.sequence != expected_sequence or current.record_digest != expected_record_digest:
                raise PolicyHistoryWitnessConflict("monotonic checkpoint CAS mismatch")
            if current.sequence >= _MAX_SEQUENCE:
                raise PolicyHistoryWitnessConflict("monotonic checkpoint sequence is exhausted")
            if len(current_chain) >= _MAX_RECORDS_PER_POLICY:
                raise PolicyHistoryWitnessConflict("monotonic Witness record limit is exhausted")
            _assert_checkpoint_progression(current.checkpoint, checkpoint)
            record = _make_record(
                self.witness_id,
                checkpoint,
                current.sequence + 1,
                request_id,
                current.record_digest,
                checkpoint_digest,
            )
            _validate_record(record)
            self._insert_record(db, record, payload_digest)
            db.execute("COMMIT")
            return record
        except Exception as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            if isinstance(exc, PolicyHistoryWitnessError):
                raise
            if isinstance(exc, sqlite3.DatabaseError):
                raise SQLitePolicyHistoryWitnessError("Witness advance transaction failed") from exc
            raise
        finally:
            db.close()

    def get_request(self, request_id: str) -> PolicyHistoryCheckpointWitnessRecord | None:
        _identity(request_id, "request_id")
        db = self._connect()
        try:
            db.execute("BEGIN")
            result = self._request_record(db, request_id)
            db.execute("COMMIT")
            return None if result is None else result[1]
        except Exception as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            if isinstance(exc, PolicyHistoryWitnessError):
                raise
            if isinstance(exc, sqlite3.DatabaseError):
                raise SQLitePolicyHistoryWitnessError("Witness request lookup failed") from exc
            raise
        finally:
            db.close()


__all__ = [
    "SQLitePolicyHistoryWitnessError",
    "SQLitePolicyHistoryCheckpointWitness",
]
