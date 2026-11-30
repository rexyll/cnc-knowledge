#!/usr/bin/env python3
"""SQLite persistence adapter for signed TrustPolicySnapshot history.

This is a single-host local adapter. The trusted head checkpoint and policy-history
authority pin are always supplied by the caller and are never persisted here.
"""
from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Mapping

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history import (
    PolicyHistoryAuthoritySnapshot,
    TrustPolicyHistoryAnchorCheckpoint,
    TrustPolicyHistoryVerificationResult,
    TrustPolicySnapshotHistoryRecord,
    _as_utc,
    _authority_certificate,
    _snapshot_from_canonical_bytes,
    _time_text,
    _verify_signature,
    trust_policy_snapshot_record_signing_bytes,
    verify_trust_policy_snapshot_history,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    TimeAuthorityIntegrityError,
)

_SCHEMA_VERSION = 1
_MAX_HISTORY_RECORDS = 512
_TABLE = "trust_policy_snapshot_history"


class SQLiteTrustPolicyHistoryError(TimeAuthorityIntegrityError):
    """SQLite history append, schema, or persisted-record integrity failure."""


@dataclass(frozen=True)
class SQLiteTrustPolicyHistoryReadback:
    """A consistent ordered read of one policy history and its stored snapshot bytes."""

    policy_id: str
    records: tuple[TrustPolicySnapshotHistoryRecord, ...]
    readback_snapshots: Mapping[int, bytes]


class SQLiteTrustPolicySnapshotHistoryStore:
    """Append-only, single-host SQLite storage for signed policy history records.

    Every append uses BEGIN IMMEDIATE, so separate connections/processes serialize
    their revision checks and inserts. Exact duplicate retries are idempotent.
    SQLite triggers reject ordinary UPDATE and DELETE statements. This is not WORM:
    a database owner can replace the file, alter the schema, or restore a backup.
    """

    local_only = True

    def __init__(self, database: str | Path, *, timeout: float = 15.0) -> None:
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise SQLiteTrustPolicyHistoryError("timeout must be a positive number")
        self.database = str(database)
        if self.database == ":memory:" or self.database.startswith("file::memory:"):
            raise SQLiteTrustPolicyHistoryError(
                "a persistent SQLite path is required; per-operation connections do not support :memory:"
            )
        self.timeout = float(timeout)
        Path(self.database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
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
                raise SQLiteTrustPolicyHistoryError("SQLite WAL mode is required")
            db.execute("BEGIN IMMEDIATE")
            version = int(db.execute("PRAGMA user_version").fetchone()[0])
            if version not in (0, _SCHEMA_VERSION):
                raise SQLiteTrustPolicyHistoryError("unsupported policy-history SQLite schema version")
            db.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {_TABLE} (
                    policy_id TEXT NOT NULL,
                    revision INTEGER NOT NULL CHECK (revision > 0),
                    snapshot_bytes BLOB NOT NULL,
                    snapshot_sha256 TEXT NOT NULL,
                    previous_record_digest TEXT,
                    recorded_at TEXT NOT NULL,
                    authority_id TEXT NOT NULL,
                    authority_revision INTEGER NOT NULL CHECK (authority_revision > 0),
                    authority_snapshot_digest TEXT NOT NULL,
                    signature_algorithm TEXT NOT NULL,
                    signature BLOB NOT NULL,
                    record_digest TEXT NOT NULL,
                    PRIMARY KEY (policy_id, revision)
                ) WITHOUT ROWID
                """
            )
            db.execute(
                f"""
                CREATE TRIGGER IF NOT EXISTS policy_history_no_update
                BEFORE UPDATE ON {_TABLE}
                BEGIN
                    SELECT RAISE(ABORT, 'TrustPolicySnapshot history is append-only');
                END
                """
            )
            db.execute(
                f"""
                CREATE TRIGGER IF NOT EXISTS policy_history_no_delete
                BEFORE DELETE ON {_TABLE}
                BEGIN
                    SELECT RAISE(ABORT, 'TrustPolicySnapshot history is append-only');
                END
                """
            )
            if version == 0:
                db.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")
            db.execute("COMMIT")
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    @staticmethod
    def _validate_record(
        record: TrustPolicySnapshotHistoryRecord,
        authority_snapshot: PolicyHistoryAuthoritySnapshot,
    ) -> tuple[object, ...]:
        if not isinstance(record, TrustPolicySnapshotHistoryRecord):
            raise SQLiteTrustPolicyHistoryError("TrustPolicySnapshotHistoryRecord is required")
        if not isinstance(authority_snapshot, PolicyHistoryAuthoritySnapshot):
            raise SQLiteTrustPolicyHistoryError("out-of-band PolicyHistoryAuthoritySnapshot is required")
        try:
            payload = trust_policy_snapshot_record_signing_bytes(record)
            snapshot = _snapshot_from_canonical_bytes(record.snapshot_bytes)
            if snapshot.policy_id != record.policy_id or snapshot.revision != record.revision:
                raise SQLiteTrustPolicyHistoryError("snapshot identity differs from signed history record")
            if (
                record.authority_id != authority_snapshot.authority_id
                or record.authority_revision != authority_snapshot.revision
                or record.authority_snapshot_digest != authority_snapshot.snapshot_digest
                or record.signature_algorithm not in authority_snapshot.allowed_signature_algorithms
            ):
                raise SQLiteTrustPolicyHistoryError("record authority does not match the caller's pinned authority")
            signer = _authority_certificate(authority_snapshot, record.recorded_at)
            _verify_signature(signer, record.signature_algorithm, record.signature, payload)
            record_digest = record.record_digest
            recorded_at = _time_text(_as_utc(record.recorded_at, "recorded_at"))
        except TimeAuthorityIntegrityError:
            raise
        except Exception as exc:
            raise SQLiteTrustPolicyHistoryError("policy-history record validation failed") from exc

        return (
            record.policy_id,
            record.revision,
            sqlite3.Binary(record.snapshot_bytes),
            record.snapshot_sha256,
            record.previous_record_digest,
            recorded_at,
            record.authority_id,
            record.authority_revision,
            record.authority_snapshot_digest,
            record.signature_algorithm,
            sqlite3.Binary(record.signature),
            record_digest,
        )

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> TrustPolicySnapshotHistoryRecord:
        try:
            record = TrustPolicySnapshotHistoryRecord(
                policy_id=str(row["policy_id"]),
                revision=int(row["revision"]),
                snapshot_bytes=bytes(row["snapshot_bytes"]),
                snapshot_sha256=str(row["snapshot_sha256"]),
                previous_record_digest=(
                    None if row["previous_record_digest"] is None else str(row["previous_record_digest"])
                ),
                recorded_at=datetime.fromisoformat(str(row["recorded_at"].replace("Z", "+00:00"))),
                authority_id=str(row["authority_id"]),
                authority_revision=int(row["authority_revision"]),
                authority_snapshot_digest=str(row["authority_snapshot_digest"]),
                signature_algorithm=str(row["signature_algorithm"]),
                signature=bytes(row["signature"]),
            )
            trust_policy_snapshot_record_signing_bytes(record)
            if hashlib.sha256(record.snapshot_bytes).hexdigest() != record.snapshot_sha256:
                raise SQLiteTrustPolicyHistoryError("persisted snapshot bytes do not match signed snapshot digest")
            snapshot = _snapshot_from_canonical_bytes(record.snapshot_bytes)
            if snapshot.policy_id != record.policy_id or snapshot.revision != record.revision:
                raise SQLiteTrustPolicyHistoryError("persisted snapshot identity differs from its history row")
            if record.record_digest != str(row["record_digest"]):
                raise SQLiteTrustPolicyHistoryError("persisted history record digest mismatch")
            return record
        except SQLiteTrustPolicyHistoryError:
            raise
        except Exception as exc:
            raise SQLiteTrustPolicyHistoryError("persisted policy-history row is malformed") from exc

    def append(
        self,
        record: TrustPolicySnapshotHistoryRecord,
        *,
        authority_snapshot: PolicyHistoryAuthoritySnapshot,
    ) -> bool:
        """Append one signed revision; return False only for an exact idempotent retry."""
        values = self._validate_record(record, authority_snapshot)
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                f"SELECT * FROM {_TABLE} WHERE policy_id=? AND revision=?",
                (record.policy_id, record.revision),
            ).fetchone()
            if existing is not None:
                stored = self._row_to_record(existing)
                if stored == record:
                    db.execute("COMMIT")
                    return False
                raise SQLiteTrustPolicyHistoryError("same policy revision already exists with different content")

            latest = db.execute(
                f"SELECT * FROM {_TABLE} WHERE policy_id=? ORDER BY revision DESC LIMIT 1",
                (record.policy_id,),
            ).fetchone()
            count = int(
                db.execute(f"SELECT COUNT(*) FROM {_TABLE} WHERE policy_id=?", (record.policy_id,)).fetchone()[0]
            )
            if count >= _MAX_HISTORY_RECORDS:
                raise SQLiteTrustPolicyHistoryError("policy history exceeds the bounded local record count")

            if latest is None:
                if record.previous_record_digest is not None:
                    raise SQLiteTrustPolicyHistoryError("first policy-history record must not have a previous digest")
            else:
                previous = self._row_to_record(latest)
                if record.revision < previous.revision:
                    raise SQLiteTrustPolicyHistoryError("policy-history revision rollback is not allowed")
                if record.revision != previous.revision + 1:
                    raise SQLiteTrustPolicyHistoryError("policy-history revision gap is not allowed")
                if record.previous_record_digest != previous.record_digest:
                    raise SQLiteTrustPolicyHistoryError("policy-history previous record digest is broken")
                if _as_utc(record.recorded_at, "recorded_at") < _as_utc(previous.recorded_at, "previous recorded_at"):
                    raise SQLiteTrustPolicyHistoryError("policy-history record time must be monotonic")

            db.execute(
                f"""
                INSERT INTO {_TABLE} (
                    policy_id, revision, snapshot_bytes, snapshot_sha256, previous_record_digest,
                    recorded_at, authority_id, authority_revision, authority_snapshot_digest,
                    signature_algorithm, signature, record_digest
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                values,
            )
            db.execute("COMMIT")
            return True
        except sqlite3.IntegrityError as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise SQLiteTrustPolicyHistoryError("SQLite rejected a policy-history append") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def load_history(self, policy_id: str) -> SQLiteTrustPolicyHistoryReadback:
        """Read a policy chain and its exact stored snapshot bytes in one SQLite snapshot."""
        if not isinstance(policy_id, str) or not policy_id:
            raise SQLiteTrustPolicyHistoryError("policy_id must be a non-empty string")
        db = self._connect()
        try:
            db.execute("BEGIN")
            rows = db.execute(
                f"SELECT * FROM {_TABLE} WHERE policy_id=? ORDER BY revision ASC",
                (policy_id,),
            ).fetchall()
            records = tuple(self._row_to_record(row) for row in rows)
            readback = {record.revision: record.snapshot_bytes for record in records}
            db.execute("COMMIT")
            return SQLiteTrustPolicyHistoryReadback(
                policy_id=policy_id,
                records=records,
                readback_snapshots=readback,
            )
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def verify_history(
        self,
        policy_id: str,
        *,
        trusted_checkpoint: TrustPolicyHistoryAnchorCheckpoint,
        authority_snapshot: PolicyHistoryAuthoritySnapshot,
    ) -> TrustPolicyHistoryVerificationResult:
        """Reload and verify history using caller-supplied out-of-band trust inputs."""
        readback = self.load_history(policy_id)
        return verify_trust_policy_snapshot_history(
            readback.records,
            readback_snapshots=readback.readback_snapshots,
            trusted_checkpoint=trusted_checkpoint,
            authority_snapshot=authority_snapshot,
        )


__all__ = [
    "SQLiteTrustPolicyHistoryError",
    "SQLiteTrustPolicyHistoryReadback",
    "SQLiteTrustPolicySnapshotHistoryStore",
]
