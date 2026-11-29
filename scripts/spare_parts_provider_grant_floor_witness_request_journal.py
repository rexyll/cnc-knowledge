#!/usr/bin/env python3
"""Local SQLite durable request journal for Round110.

The journal persists exact client requests across process restarts. It is not an
independent anti-rollback authority and does not authenticate service receipts.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import rfc8785

FORMAT = "cnc-monotonicity-witness-service-v1"
JOURNAL_FORMAT = "cnc-monotonicity-client-request-journal-v1"
REQUEST_DOMAIN = b"cnc-monotonicity-service-request-v1\x00"
EVENT_DOMAIN = b"cnc-monotonicity-client-journal-event-v1\x00"
ZERO = "0" * 64
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
NAMESPACE = re.compile(r"/cnc/migration/isolated/[A-Za-z0-9][A-Za-z0-9._-]{0,63}/\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
STATES = {"PENDING", "OUTCOME_UNKNOWN", "COMMITTED", "REJECTED"}


class RequestJournalError(ValueError):
    """Base journal validation or storage error."""


class RequestJournalConflict(RequestJournalError):
    """Request ID reuse or illegal state transition."""


class RequestJournalCorruption(RequestJournalError):
    """Canonical request or append-only event chain failed verification."""


@dataclass(frozen=True)
class JournalRequest:
    request_id: str
    operation: str
    witness_id: str
    namespace_id: str
    canonical_request: bytes
    request_digest: str
    state: str
    receipt_digest: str | None
    rejection_reason: str | None
    event_count: int


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not IDENTITY.fullmatch(value):
        raise RequestJournalError(f"{field} has invalid identity syntax")
    return value


def _canonical(value: Any) -> bytes:
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise RequestJournalError("request is not RFC 8785 canonicalizable JSON") from exc



def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise RequestJournalCorruption(f"duplicate JSON key in journal: {key}")
        result[key] = value
    return result


def _request_digest(canonical_request: bytes) -> str:
    return hashlib.sha256(REQUEST_DOMAIN + canonical_request).hexdigest()


def _event_digest(fields: Mapping[str, Any]) -> str:
    return hashlib.sha256(EVENT_DOMAIN + _canonical(dict(fields))).hexdigest()


class SQLiteClientRequestJournal:
    """Append-only local request journal with crash-safe SQLite transactions."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.path, timeout=10, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA busy_timeout=10000")
        if self.path != ":memory:":
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=FULL")
        self._initialize_schema()

    def _initialize_schema(self) -> None:
        with self._lock:
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS journal_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS journal_requests (
                    request_id TEXT PRIMARY KEY,
                    operation TEXT NOT NULL,
                    witness_id TEXT NOT NULL,
                    namespace_id TEXT NOT NULL,
                    canonical_request BLOB NOT NULL,
                    request_digest TEXT NOT NULL,
                    created_at_ms INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS journal_events (
                    request_id TEXT NOT NULL REFERENCES journal_requests(request_id),
                    sequence INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    state TEXT NOT NULL,
                    details_json BLOB NOT NULL,
                    previous_event_digest TEXT NOT NULL,
                    event_digest TEXT NOT NULL,
                    created_at_ms INTEGER NOT NULL,
                    PRIMARY KEY(request_id, sequence)
                );
                CREATE TRIGGER IF NOT EXISTS journal_requests_no_update
                BEFORE UPDATE ON journal_requests BEGIN
                    SELECT RAISE(ABORT, 'journal request rows are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS journal_requests_no_delete
                BEFORE DELETE ON journal_requests BEGIN
                    SELECT RAISE(ABORT, 'journal request rows are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS journal_events_no_update
                BEFORE UPDATE ON journal_events BEGIN
                    SELECT RAISE(ABORT, 'journal event rows are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS journal_events_no_delete
                BEFORE DELETE ON journal_events BEGIN
                    SELECT RAISE(ABORT, 'journal event rows are immutable');
                END;
            """)
            row = self._db.execute("SELECT value FROM journal_meta WHERE key='format'").fetchone()
            if row is None:
                self._db.execute("INSERT INTO journal_meta(key,value) VALUES('format',?)", (JOURNAL_FORMAT,))
            elif row["value"] != JOURNAL_FORMAT:
                raise RequestJournalCorruption("unsupported request journal format")

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _append_event(self, request_id: str, event_type: str, state: str, details: Mapping[str, Any]) -> None:
        row = self._db.execute(
            "SELECT sequence,event_digest FROM journal_events WHERE request_id=? ORDER BY sequence DESC LIMIT 1",
            (request_id,),
        ).fetchone()
        sequence = 1 if row is None else row["sequence"] + 1
        previous = ZERO if row is None else row["event_digest"]
        created = time.time_ns() // 1_000_000
        details_json = _canonical(dict(details))
        fields = {
            "request_id": request_id, "sequence": sequence, "event_type": event_type,
            "state": state, "details": dict(details), "previous_event_digest": previous,
            "created_at_ms": created,
        }
        digest = _event_digest(fields)
        self._db.execute(
            """INSERT INTO journal_events
               (request_id,sequence,event_type,state,details_json,previous_event_digest,event_digest,created_at_ms)
               VALUES(?,?,?,?,?,?,?,?)""",
            (request_id, sequence, event_type, state, details_json, previous, digest, created),
        )

    def prepare_request(
        self,
        *,
        request_id: str,
        operation: str,
        witness_id: str,
        namespace_id: str,
        payload: Mapping[str, Any],
    ) -> JournalRequest:
        rid = _identity(request_id, "request_id")
        op = _identity(operation, "operation")
        if op not in {"Initialize", "AdvanceCAS"}:
            raise RequestJournalError("operation must be Initialize or AdvanceCAS")
        wid = _identity(witness_id, "witness_id")
        if not isinstance(namespace_id, str) or not NAMESPACE.fullmatch(namespace_id):
            raise RequestJournalError("namespace_id must be one isolated migration namespace")
        if not isinstance(payload, Mapping):
            raise RequestJournalError("payload must be a JSON object")
        canonical_request = _canonical({
            "format": FORMAT, "operation": op, "witness_id": wid,
            "namespace_id": namespace_id, "payload": dict(payload),
        })
        digest = _request_digest(canonical_request)
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                prior = self._db.execute(
                    "SELECT request_digest FROM journal_requests WHERE request_id=?", (rid,)
                ).fetchone()
                if prior is not None:
                    if prior["request_digest"] != digest:
                        raise RequestJournalConflict("IDEMPOTENCY_KEY_REUSE")
                    self._db.execute("COMMIT")
                    self.verify_integrity(rid)
                    return self.get_request(rid)
                self._db.execute(
                    """INSERT INTO journal_requests
                       (request_id,operation,witness_id,namespace_id,canonical_request,request_digest,created_at_ms)
                       VALUES(?,?,?,?,?,?,?)""",
                    (rid, op, wid, namespace_id, canonical_request, digest, time.time_ns() // 1_000_000),
                )
                self._append_event(rid, "REQUEST_PERSISTED", "PENDING", {"request_digest": digest})
                self._db.execute("COMMIT")
            except Exception:
                self._db.execute("ROLLBACK")
                raise
        return self.get_request(rid)

    def _state(self, request_id: str) -> str:
        row = self._db.execute(
            "SELECT state FROM journal_events WHERE request_id=? ORDER BY sequence DESC LIMIT 1",
            (request_id,),
        ).fetchone()
        if row is None:
            raise RequestJournalCorruption("request has no initial journal event")
        return row["state"]

    def mark_outcome_unknown(self, request_id: str, *, reason: str) -> JournalRequest:
        rid = _identity(request_id, "request_id")
        if not isinstance(reason, str) or not reason.strip():
            raise RequestJournalError("reason must be non-empty")
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                state = self._state(rid)
                if state == "OUTCOME_UNKNOWN":
                    self._db.execute("COMMIT")
                    return self.get_request(rid)
                if state != "PENDING":
                    raise RequestJournalConflict(f"cannot mark outcome unknown from {state}")
                self._append_event(rid, "OUTCOME_UNKNOWN", "OUTCOME_UNKNOWN", {"reason": reason})
                self._db.execute("COMMIT")
            except Exception:
                self._db.execute("ROLLBACK")
                raise
        return self.get_request(rid)

    def authorize_exact_retry(self, request_id: str, *, service_proved_not_committed: bool) -> JournalRequest:
        rid = _identity(request_id, "request_id")
        if service_proved_not_committed is not True:
            raise RequestJournalError("retry requires explicit proof that the original request was not committed")
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                state = self._state(rid)
                if state != "OUTCOME_UNKNOWN":
                    raise RequestJournalConflict(f"cannot authorize retry from {state}")
                self._append_event(
                    rid, "RETRY_AUTHORIZED", "PENDING",
                    {"evidence": "SERVICE_PROVED_NOT_COMMITTED", "request_id": rid},
                )
                self._db.execute("COMMIT")
            except Exception:
                self._db.execute("ROLLBACK")
                raise
        return self.get_request(rid)

    def mark_committed(self, request_id: str, *, receipt_digest: str) -> JournalRequest:
        rid = _identity(request_id, "request_id")
        if not isinstance(receipt_digest, str) or not DIGEST.fullmatch(receipt_digest):
            raise RequestJournalError("receipt_digest must be lowercase SHA-256 hex")
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                state = self._state(rid)
                if state == "COMMITTED":
                    current = self.get_request(rid)
                    if current.receipt_digest != receipt_digest:
                        raise RequestJournalConflict("committed receipt digest cannot be replaced")
                    self._db.execute("COMMIT")
                    return current
                if state not in {"PENDING", "OUTCOME_UNKNOWN"}:
                    raise RequestJournalConflict(f"cannot mark committed from {state}")
                self._append_event(rid, "COMMITTED", "COMMITTED", {"receipt_digest": receipt_digest})
                self._db.execute("COMMIT")
            except Exception:
                self._db.execute("ROLLBACK")
                raise
        return self.get_request(rid)

    def mark_rejected(self, request_id: str, *, reason: str) -> JournalRequest:
        rid = _identity(request_id, "request_id")
        if not isinstance(reason, str) or not reason.strip():
            raise RequestJournalError("reason must be non-empty")
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                state = self._state(rid)
                if state not in {"PENDING", "OUTCOME_UNKNOWN"}:
                    raise RequestJournalConflict(f"cannot mark rejected from {state}")
                self._append_event(rid, "REJECTED", "REJECTED", {"reason": reason})
                self._db.execute("COMMIT")
            except Exception:
                self._db.execute("ROLLBACK")
                raise
        return self.get_request(rid)

    def find_request(
        self, *, operation: str, witness_id: str, namespace_id: str,
        payload: Mapping[str, Any],
    ) -> JournalRequest | None:
        """Find a previously journaled exact request after adapter/process restart."""
        op = _identity(operation, "operation")
        wid = _identity(witness_id, "witness_id")
        if not isinstance(namespace_id, str) or not NAMESPACE.fullmatch(namespace_id):
            raise RequestJournalError("namespace_id must be one isolated migration namespace")
        canonical = _canonical({
            "format": FORMAT, "operation": op, "witness_id": wid,
            "namespace_id": namespace_id, "payload": dict(payload),
        })
        digest = _request_digest(canonical)
        with self._lock:
            row = self._db.execute(
                """SELECT request_id FROM journal_requests
                   WHERE operation=? AND witness_id=? AND namespace_id=? AND request_digest=?""",
                (op, wid, namespace_id, digest),
            ).fetchone()
            if row is None:
                return None
            self.verify_integrity(row["request_id"])
            return self.get_request(row["request_id"])

    def find_advance_request(
        self, *, witness_id: str, namespace_id: str,
        expected_sequence: int, next_state: Mapping[str, Any],
    ) -> JournalRequest | None:
        """Find a previously persisted AdvanceCAS by its Round107 client-side intent."""
        wid = _identity(witness_id, "witness_id")
        if not isinstance(namespace_id, str) or not NAMESPACE.fullmatch(namespace_id):
            raise RequestJournalError("namespace_id must be one isolated migration namespace")
        if isinstance(expected_sequence, bool) or not isinstance(expected_sequence, int) or expected_sequence < 0:
            raise RequestJournalError("expected_sequence must be a non-negative integer")
        matches = []
        with self._lock:
            rows = self._db.execute(
                """SELECT request_id,canonical_request FROM journal_requests
                   WHERE operation='AdvanceCAS' AND witness_id=? AND namespace_id=?""",
                (wid, namespace_id),
            ).fetchall()
            for row in rows:
                self.verify_integrity(row["request_id"])
                try:
                    request = json.loads(bytes(row["canonical_request"]).decode("utf-8"), object_pairs_hook=_unique_object)
                except (UnicodeError, json.JSONDecodeError) as exc:
                    raise RequestJournalCorruption("stored AdvanceCAS request cannot be decoded") from exc
                payload = request["payload"]
                if (payload.get("expected_sequence") == expected_sequence
                        and payload.get("next_state") == dict(next_state)):
                    self.verify_integrity(row["request_id"])
                    matches.append(self.get_request(row["request_id"]))
        if len(matches) > 1:
            raise RequestJournalConflict("multiple journaled AdvanceCAS requests match the same expected head and next state")
        return matches[0] if matches else None

    def get_request(self, request_id: str) -> JournalRequest:
        rid = _identity(request_id, "request_id")
        with self._lock:
            row = self._db.execute("SELECT * FROM journal_requests WHERE request_id=?", (rid,)).fetchone()
            if row is None:
                raise RequestJournalError("request_id is not present in the journal")
            events = self._db.execute(
                "SELECT * FROM journal_events WHERE request_id=? ORDER BY sequence", (rid,)
            ).fetchall()
            state = self._state(rid)
            details = json.loads(bytes(events[-1]["details_json"]).decode("utf-8"))
            return JournalRequest(
                request_id=rid, operation=row["operation"], witness_id=row["witness_id"],
                namespace_id=row["namespace_id"], canonical_request=bytes(row["canonical_request"]),
                request_digest=row["request_digest"], state=state,
                receipt_digest=details.get("receipt_digest") if state == "COMMITTED" else None,
                rejection_reason=details.get("reason") if state == "REJECTED" else None,
                event_count=len(events),
            )

    def list_unresolved(self) -> tuple[JournalRequest, ...]:
        with self._lock:
            rows = self._db.execute(
                """SELECT r.request_id FROM journal_requests r
                   JOIN journal_events e ON e.request_id=r.request_id
                   WHERE e.sequence=(SELECT MAX(x.sequence) FROM journal_events x WHERE x.request_id=r.request_id)
                     AND e.state IN ('PENDING','OUTCOME_UNKNOWN')
                   ORDER BY r.created_at_ms,r.request_id"""
            ).fetchall()
            return tuple(self.get_request(row["request_id"]) for row in rows)

    def verify_integrity(self, request_id: str | None = None) -> bool:
        with self._lock:
            quick_check = self._db.execute("PRAGMA quick_check").fetchone()[0]
            if quick_check != "ok":
                raise RequestJournalCorruption("SQLite quick_check failed")
            if request_id is None:
                rows = self._db.execute("SELECT request_id FROM journal_requests ORDER BY request_id").fetchall()
                request_ids = [row["request_id"] for row in rows]
            else:
                request_ids = [_identity(request_id, "request_id")]
            for rid in request_ids:
                row = self._db.execute("SELECT * FROM journal_requests WHERE request_id=?", (rid,)).fetchone()
                if row is None:
                    raise RequestJournalError("request_id is not present in the journal")
                canonical = bytes(row["canonical_request"])
                try:
                    decoded = json.loads(canonical.decode("utf-8"), object_pairs_hook=_unique_object)
                except (UnicodeError, json.JSONDecodeError) as exc:
                    raise RequestJournalCorruption("stored canonical request is not valid JSON") from exc
                if not isinstance(decoded, dict) or set(decoded) != {"format", "operation", "witness_id", "namespace_id", "payload"}:
                    raise RequestJournalCorruption("stored canonical request fields are invalid")
                if not isinstance(decoded["payload"], dict):
                    raise RequestJournalCorruption("canonical request payload must be an object")
                if (decoded["format"] != FORMAT or decoded["operation"] != row["operation"]
                        or decoded["witness_id"] != row["witness_id"]
                        or decoded["namespace_id"] != row["namespace_id"]):
                    raise RequestJournalCorruption("request columns do not match canonical request")
                if _canonical(decoded) != canonical or _request_digest(canonical) != row["request_digest"]:
                    raise RequestJournalCorruption("stored canonical request or digest was modified")
                events = self._db.execute(
                    "SELECT * FROM journal_events WHERE request_id=? ORDER BY sequence", (rid,)
                ).fetchall()
                previous = ZERO
                expected_sequence = 1
                for event in events:
                    details = json.loads(bytes(event["details_json"]).decode("utf-8"), object_pairs_hook=_unique_object)
                    fields = {
                        "request_id": rid, "sequence": event["sequence"],
                        "event_type": event["event_type"], "state": event["state"],
                        "details": details, "previous_event_digest": event["previous_event_digest"],
                        "created_at_ms": event["created_at_ms"],
                    }
                    expected_states = {
                        "REQUEST_PERSISTED": "PENDING",
                        "OUTCOME_UNKNOWN": "OUTCOME_UNKNOWN",
                        "RETRY_AUTHORIZED": "PENDING",
                        "COMMITTED": "COMMITTED",
                        "REJECTED": "REJECTED",
                    }
                    if (event["event_type"] not in expected_states
                            or event["state"] != expected_states[event["event_type"]]
                            or event["sequence"] != expected_sequence
                            or event["previous_event_digest"] != previous
                            or _event_digest(fields) != event["event_digest"]):
                        raise RequestJournalCorruption("journal event hash chain or event type is invalid")
                    if event["event_type"] == "REQUEST_PERSISTED" and (
                            event["sequence"] != 1 or details.get("request_digest") != row["request_digest"]):
                        raise RequestJournalCorruption("initial event does not bind the persisted request digest")
                    if event["event_type"] == "RETRY_AUTHORIZED" and (
                            details.get("evidence") != "SERVICE_PROVED_NOT_COMMITTED"
                            or details.get("request_id") != rid):
                        raise RequestJournalCorruption("retry event lacks exact non-commit evidence")
                    if event["event_type"] == "COMMITTED" and (
                            not isinstance(details.get("receipt_digest"), str)
                            or not DIGEST.fullmatch(details["receipt_digest"])):
                        raise RequestJournalCorruption("committed event has an invalid receipt digest")
                    previous = event["event_digest"]
                    expected_sequence += 1
                if not events or events[0]["event_type"] != "REQUEST_PERSISTED" or events[0]["state"] != "PENDING":
                    raise RequestJournalCorruption("journal request is missing its initial PENDING event")
                state = events[-1]["state"]
                allowed = {
                    "PENDING": {"OUTCOME_UNKNOWN", "COMMITTED", "REJECTED"},
                    "OUTCOME_UNKNOWN": {"PENDING", "COMMITTED", "REJECTED"},
                }
                for previous_event, next_event in zip(events, events[1:]):
                    if next_event["state"] not in allowed.get(previous_event["state"], set()):
                        raise RequestJournalCorruption("journal state transition is invalid")
                if state not in STATES:
                    raise RequestJournalCorruption("journal contains an unknown request state")
            return True


__all__ = [
    "JournalRequest", "RequestJournalConflict", "RequestJournalCorruption",
    "RequestJournalError", "SQLiteClientRequestJournal",
]
