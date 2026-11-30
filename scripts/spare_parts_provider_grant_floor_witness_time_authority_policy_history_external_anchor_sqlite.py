#!/usr/bin/env python3
"""Durable single-host adapters for the external policy-history anchor protocol.

Root, Continuity and client journal use separate SQLite files to exercise
restart/recovery ordering. Separate files are NOT independent security or
administrative failure domains and do not provide remote quorum/WORM guarantees.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Optional

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_reference import (
    AnchorError, Commit, ContinuityProof, Head, canonical_bytes, digest,
)

_SCHEMA_VERSION = 1
_ZERO = "0" * 64


def _path(value: str | Path) -> str:
    raw = str(value)
    if raw == ":memory:" or raw.startswith("file::memory:"):
        raise AnchorError("PERSISTENT_DATABASE_REQUIRED")
    path = str(Path(raw).expanduser().resolve())
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    return path


def _connect(path: str, timeout: float) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=timeout, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute(f"PRAGMA busy_timeout={int(timeout * 1000)}")
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA synchronous=FULL")
    return db


def _initialize_database(path: str, timeout: float, schema: str, version: int) -> None:
    db = _connect(path, timeout)
    try:
        mode = str(db.execute("PRAGMA journal_mode=WAL").fetchone()[0]).lower()
        if mode != "wal":
            raise AnchorError("SQLITE_WAL_REQUIRED")
        db.execute("BEGIN IMMEDIATE")
        current = int(db.execute("PRAGMA user_version").fetchone()[0])
        if current not in (0, version):
            raise AnchorError("UNSUPPORTED_SCHEMA_VERSION")
        for statement in schema.split(';'):
            if statement.strip():
                db.execute(statement)
        if current == 0:
            db.execute(f"PRAGMA user_version={version}")
        db.execute("COMMIT")
    except Exception:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise
    finally:
        db.close()


def _commit_from_row(row: sqlite3.Row) -> Commit:
    return Commit(
        generation=int(row["generation"]), sequence=int(row["sequence"]),
        request_id=str(row["request_id"]), request_digest=str(row["request_digest"]),
        record_digest=str(row["record_digest"]), envelope_digest=str(row["envelope_digest"]),
        previous_record_digest=str(row["previous_record_digest"]),
        root_position=int(row["root_position"]),
    )


class SQLiteExternalMonotonicRoot:
    """Durable local Root adapter with transactional CAS and request outcomes."""

    local_only = True
    _SCHEMA = """
    CREATE TABLE IF NOT EXISTS anchor_root_meta(
        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
        root_id TEXT NOT NULL, generation INTEGER NOT NULL, epoch INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS anchor_root_commits(
        root_position INTEGER PRIMARY KEY, generation INTEGER NOT NULL,
        sequence INTEGER NOT NULL UNIQUE, request_id TEXT NOT NULL UNIQUE,
        request_digest TEXT NOT NULL, record_digest TEXT NOT NULL,
        envelope_digest TEXT NOT NULL, previous_record_digest TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS anchor_root_requests(
        request_id TEXT PRIMARY KEY, request_digest TEXT NOT NULL,
        root_position INTEGER NOT NULL UNIQUE,
        FOREIGN KEY(root_position) REFERENCES anchor_root_commits(root_position)
    );
    """

    def __init__(self, database: str | Path, root_id: str, generation: int = 1,
                 epoch: int = 1, timeout: float = 15.0) -> None:
        if not root_id or generation < 1 or epoch < 1 or timeout <= 0:
            raise AnchorError("INVALID_ROOT_CONFIGURATION")
        self.database, self.root_id = _path(database), root_id
        self.timeout = float(timeout)
        _initialize_database(self.database, self.timeout, self._SCHEMA, _SCHEMA_VERSION)
        db = _connect(self.database, self.timeout)
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM anchor_root_meta WHERE singleton=1").fetchone()
            if row is None:
                db.execute("INSERT INTO anchor_root_meta VALUES(1,?,?,?)",
                           (root_id, generation, epoch))
            elif (row["root_id"], int(row["generation"]), int(row["epoch"])) != (root_id, generation, epoch):
                raise AnchorError("ROOT_IDENTITY_OR_EPOCH_MISMATCH")
            db.execute("COMMIT")
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def head(self) -> Optional[Head]:
        db = _connect(self.database, self.timeout)
        try:
            row = db.execute("SELECT * FROM anchor_root_commits ORDER BY root_position DESC LIMIT 1").fetchone()
            if row is None:
                return None
            c = _commit_from_row(row)
            return Head(c.generation, c.sequence, c.record_digest, c.envelope_digest, c.root_position)
        finally:
            db.close()

    def append_cas(self, commit: Commit, *, expected_sequence: int,
                   expected_record_digest: str, expected_epoch: int) -> Commit:
        db = _connect(self.database, self.timeout)
        try:
            db.execute("BEGIN IMMEDIATE")
            meta = db.execute("SELECT * FROM anchor_root_meta WHERE singleton=1").fetchone()
            if meta is None or commit.generation != int(meta["generation"]) or expected_epoch != int(meta["epoch"]):
                raise AnchorError("EPOCH_ROLLBACK")
            prior = db.execute("SELECT * FROM anchor_root_requests WHERE request_id=?",
                               (commit.request_id,)).fetchone()
            if prior:
                if prior["request_digest"] != commit.request_digest:
                    raise AnchorError("IDEMPOTENCY_KEY_REUSE")
                row = db.execute("SELECT * FROM anchor_root_commits WHERE root_position=?",
                                 (prior["root_position"],)).fetchone()
                result = _commit_from_row(row)
                if result != commit:
                    raise AnchorError("TRUST_DOMAIN_CONFLICT")
                db.execute("COMMIT")
                return result
            row = db.execute("SELECT * FROM anchor_root_commits ORDER BY root_position DESC LIMIT 1").fetchone()
            current_sequence = int(row["sequence"]) if row else 0
            current_digest = str(row["record_digest"]) if row else _ZERO
            if expected_sequence != current_sequence or expected_record_digest != current_digest:
                raise AnchorError("CAS_CONFLICT")
            expected_position = int(row["root_position"]) + 1 if row else 1
            if (commit.sequence != current_sequence + 1 or
                commit.previous_record_digest != current_digest or
                commit.root_position != expected_position):
                raise AnchorError("INVALID_ROOT_SUCCESSOR")
            db.execute("""INSERT INTO anchor_root_commits VALUES(?,?,?,?,?,?,?,?)""",
                (commit.root_position, commit.generation, commit.sequence, commit.request_id,
                 commit.request_digest, commit.record_digest, commit.envelope_digest,
                 commit.previous_record_digest))
            db.execute("INSERT INTO anchor_root_requests VALUES(?,?,?)",
                       (commit.request_id, commit.request_digest, commit.root_position))
            db.execute("COMMIT")
            return commit
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def get_commits(self) -> list[Commit]:
        """Return the ordered durable Root log for integrity-checked recovery."""
        db = _connect(self.database, self.timeout)
        try:
            return [_commit_from_row(row) for row in db.execute(
                "SELECT * FROM anchor_root_commits ORDER BY root_position").fetchall()]
        finally:
            db.close()

    def get_request(self, request_id: str, request_digest: str) -> Optional[Commit]:
        db = _connect(self.database, self.timeout)
        try:
            row = db.execute("""SELECT c.* FROM anchor_root_requests r
                JOIN anchor_root_commits c USING(root_position) WHERE r.request_id=?""",
                (request_id,)).fetchone()
            if row is None:
                return None
            if row["request_digest"] != request_digest:
                raise AnchorError("IDEMPOTENCY_KEY_REUSE")
            return _commit_from_row(row)
        finally:
            db.close()


class SQLiteRootContinuityAnchor:
    """Durable local continuity log; its database must not be confused with WORM."""

    local_only = True
    _SCHEMA = """
    CREATE TABLE IF NOT EXISTS anchor_continuity_meta(
        singleton INTEGER PRIMARY KEY CHECK(singleton=1), continuity_id TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS anchor_continuity_proofs(
        continuity_position INTEGER PRIMARY KEY, root_position INTEGER NOT NULL UNIQUE,
        commit_digest TEXT NOT NULL
    );
    """

    def __init__(self, database: str | Path, continuity_id: str,
                 timeout: float = 15.0) -> None:
        if not continuity_id or timeout <= 0:
            raise AnchorError("INVALID_CONTINUITY_CONFIGURATION")
        self.database, self.continuity_id = _path(database), continuity_id
        self.timeout = float(timeout)
        _initialize_database(self.database, self.timeout, self._SCHEMA, _SCHEMA_VERSION)
        db = _connect(self.database, self.timeout)
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT continuity_id FROM anchor_continuity_meta WHERE singleton=1").fetchone()
            if row is None:
                db.execute("INSERT INTO anchor_continuity_meta VALUES(1,?)", (continuity_id,))
            elif row["continuity_id"] != continuity_id:
                raise AnchorError("CONTINUITY_IDENTITY_MISMATCH")
            db.execute("COMMIT")
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def append(self, commit: Commit) -> ContinuityProof:
        db = _connect(self.database, self.timeout)
        try:
            db.execute("BEGIN IMMEDIATE")
            commit_digest = digest("TAI-ROOT-COMMIT-v1", canonical_bytes(commit.__dict__))
            existing = db.execute("SELECT * FROM anchor_continuity_proofs WHERE root_position=?",
                                  (commit.root_position,)).fetchone()
            if existing:
                if existing["commit_digest"] != commit_digest:
                    raise AnchorError("TRUST_DOMAIN_CONFLICT")
                proof = ContinuityProof(int(existing["root_position"]), commit_digest,
                                        int(existing["continuity_position"]))
                db.execute("COMMIT")
                return proof
            last = db.execute("SELECT * FROM anchor_continuity_proofs ORDER BY continuity_position DESC LIMIT 1").fetchone()
            last_root = int(last["root_position"]) if last else 0
            if commit.root_position != last_root + 1:
                raise AnchorError("CONTINUITY_PROOF_INCOMPLETE")
            position = int(last["continuity_position"]) + 1 if last else 1
            db.execute("INSERT INTO anchor_continuity_proofs VALUES(?,?,?)",
                       (position, commit.root_position, commit_digest))
            db.execute("COMMIT")
            return ContinuityProof(commit.root_position, commit_digest, position)
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def get_proofs(self) -> list[ContinuityProof]:
        """Return the complete ordered continuity log for prefix comparison."""
        db = _connect(self.database, self.timeout)
        try:
            rows = db.execute(
                "SELECT * FROM anchor_continuity_proofs ORDER BY continuity_position").fetchall()
            return [ContinuityProof(int(row["root_position"]), str(row["commit_digest"]),
                                    int(row["continuity_position"])) for row in rows]
        finally:
            db.close()

    def verify(self, commit: Commit) -> ContinuityProof:
        db = _connect(self.database, self.timeout)
        try:
            row = db.execute("SELECT * FROM anchor_continuity_proofs WHERE root_position=?",
                             (commit.root_position,)).fetchone()
            if row is None:
                raise AnchorError("CONTINUITY_PROOF_INCOMPLETE")
            expected = digest("TAI-ROOT-COMMIT-v1", canonical_bytes(commit.__dict__))
            if row["commit_digest"] != expected:
                raise AnchorError("TRUST_DOMAIN_CONFLICT")
            return ContinuityProof(commit.root_position, expected, int(row["continuity_position"]))
        finally:
            db.close()


class SQLiteClientRequestJournal:
    """Append-only local request journal for exact bytes and restart recovery."""

    local_only = True
    _SCHEMA = """
    CREATE TABLE IF NOT EXISTS anchor_client_requests(
        request_id TEXT PRIMARY KEY, request_digest TEXT NOT NULL,
        request_bytes BLOB NOT NULL, state TEXT NOT NULL,
        root_position INTEGER, continuity_position INTEGER
    );
    CREATE TABLE IF NOT EXISTS anchor_client_recovery_audit(
        audit_position INTEGER PRIMARY KEY,
        request_id TEXT NOT NULL, event TEXT NOT NULL, details_json TEXT NOT NULL,
        previous_digest TEXT NOT NULL, event_digest TEXT NOT NULL UNIQUE
    );
    """

    def __init__(self, database: str | Path, timeout: float = 15.0) -> None:
        if timeout <= 0:
            raise AnchorError("INVALID_JOURNAL_CONFIGURATION")
        self.database, self.timeout = _path(database), float(timeout)
        _initialize_database(self.database, self.timeout, self._SCHEMA, _SCHEMA_VERSION)

    def prepare(self, request_id: str, request: object) -> str:
        if not request_id:
            raise AnchorError("INVALID_REQUEST")
        raw = canonical_bytes(request)
        request_digest = digest("TAI-REQUEST-v1", raw)
        db = _connect(self.database, self.timeout)
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM anchor_client_requests WHERE request_id=?",
                             (request_id,)).fetchone()
            if row:
                if row["request_digest"] != request_digest or bytes(row["request_bytes"]) != raw:
                    raise AnchorError("IDEMPOTENCY_KEY_REUSE")
            else:
                db.execute("""INSERT INTO anchor_client_requests
                    (request_id,request_digest,request_bytes,state) VALUES(?,?,?,'PREPARED')""",
                    (request_id, request_digest, raw))
            db.execute("COMMIT")
            return request_digest
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def mark_root_committed(self, request_id: str, root_position: int) -> None:
        self._transition(request_id, "ROOT_COMMITTED", root_position, None)

    def mark_acknowledged(self, request_id: str, root_position: int,
                          continuity_position: int) -> None:
        self._transition(request_id, "ACKNOWLEDGED", root_position, continuity_position)

    def _transition(self, request_id: str, state: str, root_position: int,
                    continuity_position: Optional[int]) -> None:
        if root_position < 1 or (continuity_position is not None and continuity_position < 1):
            raise AnchorError("INVALID_JOURNAL_POSITION")
        db = _connect(self.database, self.timeout)
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM anchor_client_requests WHERE request_id=?",
                             (request_id,)).fetchone()
            if row is None:
                raise AnchorError("JOURNAL_REQUEST_MISSING")
            if row["state"] == "ACKNOWLEDGED":
                if (int(row["root_position"]) != root_position or
                    int(row["continuity_position"]) != continuity_position):
                    raise AnchorError("JOURNAL_TRANSITION_CONFLICT")
            elif state == "ROOT_COMMITTED":
                if row["state"] not in ("PREPARED", "ROOT_COMMITTED"):
                    raise AnchorError("JOURNAL_TRANSITION_CONFLICT")
                db.execute("""UPDATE anchor_client_requests SET state=?,root_position=?
                    WHERE request_id=?""", (state, root_position, request_id))
            else:
                if row["state"] not in ("PREPARED", "ROOT_COMMITTED") or (
                    row["root_position"] is not None and int(row["root_position"]) != root_position):
                    raise AnchorError("JOURNAL_TRANSITION_CONFLICT")
                db.execute("""UPDATE anchor_client_requests SET state=?,root_position=?,
                    continuity_position=? WHERE request_id=?""",
                    (state, root_position, continuity_position, request_id))
            db.execute("COMMIT")
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def append_recovery_audit(self, request_id: str, event: str,
                               details: Optional[dict] = None) -> dict:
        """Persist one hash-chained local recovery event (not WORM)."""
        if not request_id or not event:
            raise AnchorError("INVALID_RECOVERY_AUDIT_EVENT")
        details = details or {}
        details_json = canonical_bytes(details).decode("utf-8")
        db = _connect(self.database, self.timeout)
        try:
            db.execute("BEGIN IMMEDIATE")
            last = db.execute(
                "SELECT audit_position,event_digest FROM anchor_client_recovery_audit "
                "ORDER BY audit_position DESC LIMIT 1").fetchone()
            position = int(last["audit_position"]) + 1 if last else 1
            previous = str(last["event_digest"]) if last else _ZERO
            payload = {"audit_position": position, "request_id": request_id,
                       "event": event, "details_json": details_json,
                       "previous_digest": previous}
            event_digest = digest("TAI-RECOVERY-AUDIT-v1", canonical_bytes(payload))
            db.execute("""INSERT INTO anchor_client_recovery_audit
                VALUES(?,?,?,?,?,?)""",
                (position, request_id, event, details_json, previous, event_digest))
            db.execute("COMMIT")
            return {**payload, "event_digest": event_digest,
                    "details": json.loads(details_json)}
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def get_recovery_audit(self, request_id: Optional[str] = None) -> list[dict]:
        db = _connect(self.database, self.timeout)
        try:
            if request_id is None:
                rows = db.execute(
                    "SELECT * FROM anchor_client_recovery_audit ORDER BY audit_position").fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM anchor_client_recovery_audit WHERE request_id=? "
                    "ORDER BY audit_position", (request_id,)).fetchall()
            return [{"audit_position": int(row["audit_position"]),
                     "request_id": str(row["request_id"]), "event": str(row["event"]),
                     "details": json.loads(row["details_json"]),
                     "details_json": str(row["details_json"]),
                     "previous_digest": str(row["previous_digest"]),
                     "event_digest": str(row["event_digest"])} for row in rows]
        finally:
            db.close()

    def verify_recovery_audit(self) -> dict:
        """Verify the complete local audit hash chain and contiguous positions."""
        entries = self.get_recovery_audit()
        previous = _ZERO
        for position, entry in enumerate(entries, 1):
            payload = {"audit_position": position, "request_id": entry["request_id"],
                       "event": entry["event"], "details_json": entry["details_json"],
                       "previous_digest": previous}
            expected = digest("TAI-RECOVERY-AUDIT-v1", canonical_bytes(payload))
            if (entry["audit_position"] != position or
                    entry["previous_digest"] != previous or
                    entry["event_digest"] != expected):
                raise AnchorError("RECOVERY_AUDIT_CHAIN_INVALID")
            previous = entry["event_digest"]
        return {"valid": True, "entries": len(entries), "head_digest": previous}

    def get(self, request_id: str) -> Optional[dict]:
        db = _connect(self.database, self.timeout)
        try:
            row = db.execute("SELECT * FROM anchor_client_requests WHERE request_id=?",
                             (request_id,)).fetchone()
            if row is None:
                return None
            raw = bytes(row["request_bytes"])
            if digest("TAI-REQUEST-v1", raw) != row["request_digest"]:
                raise AnchorError("CLIENT_JOURNAL_CORRUPT")
            return {"request_id": request_id, "request_digest": row["request_digest"],
                    "request_bytes": raw, "state": row["state"],
                    "root_position": row["root_position"],
                    "continuity_position": row["continuity_position"]}
        finally:
            db.close()
