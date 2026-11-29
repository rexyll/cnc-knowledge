#!/usr/bin/env python3
"""Durable client adapter for the Round111 Root commit reference model.

The Root request envelope has a different canonical schema and digest domain
from the Round110 Witness Service v1 journal. This adapter deliberately keeps
those formats separate while reusing Round110's persist-before-send,
GetRequest-first and exact-retry lifecycle. It is a local test adapter only.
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

from scripts.spare_parts_provider_grant_floor_witness_root_commit_reference import (
    RootCommitCoordinator,
    RootCommitError,
    RootCommitIntegrityError,
    RootGenerationMismatch,
    SimulatedCrash,
    build_root_request,
    root_request_digest,
)

ZERO = "0" * 64
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
JOURNAL_FORMAT = "cnc-root-commit-client-journal-v1"
EVENT_DOMAIN = b"cnc-root-commit-client-journal-event-v1\x00"
UNRESOLVED = {"PENDING", "OUTCOME_UNKNOWN"}
TERMINAL = {"COMMITTED", "REJECTED"}


class RootClientJournalError(ValueError):
    """Root client journal validation or storage error."""


class RootClientJournalConflict(RootClientJournalError):
    """Immutable request ID reuse or illegal journal state transition."""


class RootClientJournalCorruption(RootClientJournalError):
    """Root client journal canonical request or event chain failed verification."""


@dataclass(frozen=True)
class RootClientContext:
    service_id: str
    service_epoch: int
    cluster_id: str
    key_id: str
    trust_revision: int
    policy_revision: int


@dataclass(frozen=True)
class RootClientJournalRequest:
    request_id: str
    canonical_request: bytes
    request_digest: str
    state: str
    event_count: int
    request: Mapping[str, Any]


def _canonical(value: Any) -> bytes:
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise RootClientJournalError("Root request is not RFC 8785 canonicalizable JSON") from exc


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise RootClientJournalCorruption("duplicate JSON key in Root client journal")
        value[key] = item
    return value


def _decode(raw: bytes) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise RootClientJournalCorruption("stored Root request cannot be decoded") from exc
    if not isinstance(value, dict):
        raise RootClientJournalCorruption("stored Root request must be a JSON object")
    return value


def _event_digest(fields: Mapping[str, Any]) -> str:
    return hashlib.sha256(EVENT_DOMAIN + _canonical(dict(fields))).hexdigest()


class SQLiteRootCommitClientJournal:
    """Append-only local journal storing the exact Round111 Root request bytes."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(
            self.path, timeout=15, check_same_thread=False, isolation_level=None
        )
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA busy_timeout=15000")
        if self.path != ":memory:":
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=FULL")
        self._initialize()

    def _initialize(self) -> None:
        with self._lock:
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS root_client_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS root_client_requests (
                    request_id TEXT PRIMARY KEY,
                    canonical_request BLOB NOT NULL,
                    request_digest TEXT NOT NULL,
                    created_at_ms INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS root_client_events (
                    request_id TEXT NOT NULL REFERENCES root_client_requests(request_id),
                    sequence INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    state TEXT NOT NULL,
                    details_json BLOB NOT NULL,
                    previous_event_digest TEXT NOT NULL,
                    event_digest TEXT NOT NULL,
                    created_at_ms INTEGER NOT NULL,
                    PRIMARY KEY(request_id, sequence)
                );
                CREATE TRIGGER IF NOT EXISTS root_client_requests_no_update
                BEFORE UPDATE ON root_client_requests BEGIN
                    SELECT RAISE(ABORT, 'Root client requests are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS root_client_requests_no_delete
                BEFORE DELETE ON root_client_requests BEGIN
                    SELECT RAISE(ABORT, 'Root client requests are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS root_client_events_no_update
                BEFORE UPDATE ON root_client_events BEGIN
                    SELECT RAISE(ABORT, 'Root client events are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS root_client_events_no_delete
                BEFORE DELETE ON root_client_events BEGIN
                    SELECT RAISE(ABORT, 'Root client events are immutable');
                END;
            """)
            row = self._db.execute(
                "SELECT value FROM root_client_meta WHERE key='format'"
            ).fetchone()
            if row is None:
                self._db.execute(
                    "INSERT INTO root_client_meta(key,value) VALUES('format',?)",
                    (JOURNAL_FORMAT,),
                )
            elif row["value"] != JOURNAL_FORMAT:
                raise RootClientJournalCorruption("unsupported Root client journal format")

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _append_event(
        self, request_id: str, event_type: str, state: str, details: Mapping[str, Any]
    ) -> None:
        previous_row = self._db.execute(
            """SELECT sequence,event_digest FROM root_client_events
               WHERE request_id=? ORDER BY sequence DESC LIMIT 1""",
            (request_id,),
        ).fetchone()
        sequence = 1 if previous_row is None else int(previous_row["sequence"]) + 1
        previous = ZERO if previous_row is None else str(previous_row["event_digest"])
        created = time.time_ns() // 1_000_000
        details_dict = dict(details)
        fields = {
            "request_id": request_id,
            "sequence": sequence,
            "event_type": event_type,
            "state": state,
            "details": details_dict,
            "previous_event_digest": previous,
            "created_at_ms": created,
        }
        digest = _event_digest(fields)
        self._db.execute(
            """INSERT INTO root_client_events
               (request_id,sequence,event_type,state,details_json,previous_event_digest,
                event_digest,created_at_ms) VALUES(?,?,?,?,?,?,?,?)""",
            (
                request_id, sequence, event_type, state, _canonical(details_dict),
                previous, digest, created,
            ),
        )

    def prepare_request(
        self,
        *,
        request_id: str,
        context: RootClientContext,
        witness_id: str,
        namespace_id: str,
        namespace_generation: str,
        operation: str,
        expected_sequence: int,
        expected_record_digest: str,
        payload: Mapping[str, Any],
    ) -> RootClientJournalRequest:
        if not isinstance(request_id, str) or not IDENTITY.fullmatch(request_id):
            raise RootClientJournalError("request_id has invalid identity syntax")
        request = build_root_request(
            service_id=context.service_id,
            service_epoch=context.service_epoch,
            cluster_id=context.cluster_id,
            key_id=context.key_id,
            trust_revision=context.trust_revision,
            policy_revision=context.policy_revision,
            witness_id=witness_id,
            namespace_id=namespace_id,
            namespace_generation=namespace_generation,
            operation=operation,
            expected_sequence=expected_sequence,
            expected_record_digest=expected_record_digest,
            payload=payload,
        )
        canonical = _canonical(request)
        digest = root_request_digest(request)
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                prior = self._db.execute(
                    "SELECT canonical_request,request_digest FROM root_client_requests WHERE request_id=?",
                    (request_id,),
                ).fetchone()
                if prior is not None:
                    if prior["request_digest"] != digest or bytes(prior["canonical_request"]) != canonical:
                        raise RootClientJournalConflict("IDEMPOTENCY_KEY_REUSE")
                    self._db.execute("COMMIT")
                    self.verify_integrity(request_id)
                    return self.get_request(request_id)
                self._db.execute(
                    """INSERT INTO root_client_requests
                       (request_id,canonical_request,request_digest,created_at_ms)
                       VALUES(?,?,?,?)""",
                    (request_id, canonical, digest, time.time_ns() // 1_000_000),
                )
                self._append_event(
                    request_id, "REQUEST_PERSISTED", "PENDING",
                    {"request_digest": digest, "service_epoch": context.service_epoch},
                )
                self._db.execute("COMMIT")
            except Exception:
                self._db.execute("ROLLBACK")
                raise
        return self.get_request(request_id)

    def _state(self, request_id: str) -> str:
        row = self._db.execute(
            """SELECT state FROM root_client_events WHERE request_id=?
               ORDER BY sequence DESC LIMIT 1""",
            (request_id,),
        ).fetchone()
        if row is None:
            raise RootClientJournalCorruption("Root client request lacks its initial event")
        return str(row["state"])

    def get_request(self, request_id: str) -> RootClientJournalRequest:
        with self._lock:
            row = self._db.execute(
                "SELECT canonical_request,request_digest FROM root_client_requests WHERE request_id=?",
                (request_id,),
            ).fetchone()
            if row is None:
                raise RootClientJournalError("request_id is not present in the Root client journal")
            events = self._db.execute(
                "SELECT sequence FROM root_client_events WHERE request_id=? ORDER BY sequence",
                (request_id,),
            ).fetchall()
            raw = bytes(row["canonical_request"])
            request = _decode(raw)
            return RootClientJournalRequest(
                request_id=request_id,
                canonical_request=raw,
                request_digest=str(row["request_digest"]),
                state=self._state(request_id),
                event_count=len(events),
                request=request,
            )

    def _transition(
        self,
        request_id: str,
        *,
        event_type: str,
        state: str,
        allowed: set[str],
        details: Mapping[str, Any],
    ) -> RootClientJournalRequest:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                current = self._state(request_id)
                if current not in allowed:
                    raise RootClientJournalConflict(
                        f"cannot transition Root client request from {current} to {state}"
                    )
                self._append_event(request_id, event_type, state, details)
                self._db.execute("COMMIT")
            except Exception:
                self._db.execute("ROLLBACK")
                raise
        return self.get_request(request_id)

    def mark_outcome_unknown(self, request_id: str, *, reason: str) -> RootClientJournalRequest:
        if not isinstance(reason, str) or not reason.strip():
            raise RootClientJournalError("reason must be non-empty")
        current = self.get_request(request_id)
        if current.state == "OUTCOME_UNKNOWN":
            return current
        try:
            return self._transition(
                request_id, event_type="OUTCOME_UNKNOWN", state="OUTCOME_UNKNOWN",
                allowed={"PENDING"}, details={"reason": reason},
            )
        except RootClientJournalConflict:
            latest = self.get_request(request_id)
            if latest.state == "OUTCOME_UNKNOWN":
                return latest
            raise

    def authorize_exact_retry(
        self, request_id: str, *, root_proved_not_committed: bool
    ) -> RootClientJournalRequest:
        if root_proved_not_committed is not True:
            raise RootClientJournalError(
                "exact retry requires same-generation Root GetRequest absence proof"
            )
        try:
            return self._transition(
                request_id, event_type="EXACT_RETRY_AUTHORIZED", state="PENDING",
                allowed={"OUTCOME_UNKNOWN"},
                details={"evidence": "SAME_GENERATION_ROOT_GET_REQUEST_NOT_FOUND"},
            )
        except RootClientJournalConflict:
            latest = self.get_request(request_id)
            if latest.state == "PENDING":
                return latest
            raise

    def mark_committed(
        self, request_id: str, *, root_position: int, commit_digest: str
    ) -> RootClientJournalRequest:
        if isinstance(root_position, bool) or not isinstance(root_position, int) or root_position < 1:
            raise RootClientJournalError("root_position must be a positive integer")
        if not isinstance(commit_digest, str) or not DIGEST.fullmatch(commit_digest):
            raise RootClientJournalError("commit_digest must be a lowercase SHA-256 hex digest")
        current = self.get_request(request_id)
        if current.state == "COMMITTED":
            events = self._last_details(request_id)
            if events.get("commit_digest") != commit_digest or events.get("root_position") != root_position:
                raise RootClientJournalConflict("committed Root evidence cannot be replaced")
            return current
        try:
            return self._transition(
                request_id, event_type="ROOT_COMMITTED", state="COMMITTED",
                allowed=UNRESOLVED,
                details={"root_position": root_position, "commit_digest": commit_digest},
            )
        except RootClientJournalConflict:
            latest = self.get_request(request_id)
            if latest.state == "COMMITTED":
                details = self._last_details(request_id)
                if details.get("commit_digest") == commit_digest and details.get("root_position") == root_position:
                    return latest
            raise

    def mark_rejected(self, request_id: str, *, reason: str) -> RootClientJournalRequest:
        if not isinstance(reason, str) or not reason.strip():
            raise RootClientJournalError("reason must be non-empty")
        current = self.get_request(request_id)
        if current.state == "REJECTED":
            return current
        try:
            return self._transition(
                request_id, event_type="ROOT_REJECTED", state="REJECTED",
                allowed=UNRESOLVED, details={"reason": reason},
            )
        except RootClientJournalConflict:
            latest = self.get_request(request_id)
            if latest.state == "REJECTED":
                return latest
            raise

    def _last_details(self, request_id: str) -> dict[str, Any]:
        row = self._db.execute(
            """SELECT details_json FROM root_client_events WHERE request_id=?
               ORDER BY sequence DESC LIMIT 1""",
            (request_id,),
        ).fetchone()
        if row is None:
            raise RootClientJournalCorruption("Root client event chain is empty")
        return _decode(bytes(row["details_json"]))

    def list_unresolved(self) -> tuple[RootClientJournalRequest, ...]:
        with self._lock:
            rows = self._db.execute(
                """SELECT r.request_id FROM root_client_requests r
                   JOIN root_client_events e ON e.request_id=r.request_id
                   WHERE e.sequence=(SELECT MAX(x.sequence) FROM root_client_events x
                                     WHERE x.request_id=r.request_id)
                     AND e.state IN ('PENDING','OUTCOME_UNKNOWN')
                   ORDER BY r.created_at_ms,r.request_id"""
            ).fetchall()
            return tuple(self.get_request(row["request_id"]) for row in rows)

    def verify_integrity(self, request_id: str | None = None) -> bool:
        with self._lock:
            if self._db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise RootClientJournalCorruption("SQLite quick_check failed")
            if request_id is None:
                ids = [
                    row["request_id"] for row in self._db.execute(
                        "SELECT request_id FROM root_client_requests ORDER BY request_id"
                    ).fetchall()
                ]
            else:
                ids = [request_id]
            for rid in ids:
                row = self._db.execute(
                    "SELECT canonical_request,request_digest FROM root_client_requests WHERE request_id=?",
                    (rid,),
                ).fetchone()
                if row is None:
                    raise RootClientJournalError("request_id is not present in the Root client journal")
                raw = bytes(row["canonical_request"])
                request = _decode(raw)
                if _canonical(request) != raw or root_request_digest(request) != row["request_digest"]:
                    raise RootClientJournalCorruption("Root request bytes or digest changed")
                events = self._db.execute(
                    """SELECT sequence,event_type,state,details_json,previous_event_digest,
                              event_digest,created_at_ms
                       FROM root_client_events WHERE request_id=? ORDER BY sequence""",
                    (rid,),
                ).fetchall()
                if not events:
                    raise RootClientJournalCorruption("Root client request has no events")
                previous = ZERO
                for expected_sequence, event in enumerate(events, start=1):
                    details = _decode(bytes(event["details_json"]))
                    fields = {
                        "request_id": rid,
                        "sequence": expected_sequence,
                        "event_type": event["event_type"],
                        "state": event["state"],
                        "details": details,
                        "previous_event_digest": previous,
                        "created_at_ms": int(event["created_at_ms"]),
                    }
                    if int(event["sequence"]) != expected_sequence:
                        raise RootClientJournalCorruption("Root client event sequence has a gap")
                    if event["previous_event_digest"] != previous:
                        raise RootClientJournalCorruption("Root client event predecessor mismatch")
                    digest = _event_digest(fields)
                    if digest != event["event_digest"]:
                        raise RootClientJournalCorruption("Root client event digest mismatch")
                    previous = digest
            return True


class DurableRootCommitClient:
    """Round111 Root adapter with Round110's durable recovery lifecycle."""

    def __init__(
        self,
        journal: SQLiteRootCommitClientJournal,
        coordinator: RootCommitCoordinator,
        *,
        context: RootClientContext,
    ) -> None:
        self.journal = journal
        self.coordinator = coordinator
        self.context = context

    def _mark_unknown(self, request_id: str, reason: str) -> None:
        current = self.journal.get_request(request_id)
        if current.state == "PENDING":
            self.journal.mark_outcome_unknown(request_id, reason=reason)

    def _assert_exact_root_request(
        self, item: RootClientJournalRequest, result: Mapping[str, Any]
    ) -> None:
        request = result.get("request")
        if not isinstance(request, Mapping):
            raise RootCommitIntegrityError("Root GetRequest result lacks its immutable canonical request")
        if (
            _canonical(dict(request)) != item.canonical_request
            or result.get("request_digest") != item.request_digest
            or result.get("request_id") != item.request_id
        ):
            raise RootCommitIntegrityError("Root GetRequest identity/digest differs from the durable client intent")
        pinned = item.request
        for name in (
            "service_id", "service_epoch", "cluster_id", "key_id",
            "trust_revision", "policy_revision",
        ):
            if result.get(name) != pinned[name]:
                raise RootGenerationMismatch("Root request trust context differs from the pinned client context")

    def _finalize(
        self, item: RootClientJournalRequest, result: Mapping[str, Any]
    ) -> RootClientJournalRequest:
        self._assert_exact_root_request(item, result)
        status = result.get("status")
        if status == "COMMITTED":
            self.coordinator.root.verify_against_continuity(self.coordinator.continuity)
            proof = self.coordinator.root.get_commit_proof(item.request_id)
            entry = self.coordinator.continuity.get_entry(int(proof["root_position"]))
            if (
                entry["commit_id"] != item.request_id
                or entry["commit_digest"] != proof["commit_digest"]
                or entry["root_previous_digest"] != proof["previous_root_digest"]
            ):
                raise RootCommitIntegrityError("Root commit is not bound to the exact continuity evidence")
            return self.journal.mark_committed(
                item.request_id,
                root_position=int(proof["root_position"]),
                commit_digest=str(proof["commit_digest"]),
            )
        if status in {"REJECTED", "ABORTED"}:
            reason = str(result.get("rejection_code") or status)
            return self.journal.mark_rejected(item.request_id, reason=reason)
        raise RootCommitError("Root request is not yet committed or terminally rejected")

    def submit(
        self,
        *,
        request_id: str,
        witness_id: str,
        namespace_id: str,
        namespace_generation: str,
        operation: str,
        expected_sequence: int,
        expected_record_digest: str,
        payload: Mapping[str, Any],
        crash_at: str | None = None,
    ) -> RootClientJournalRequest:
        self.journal.prepare_request(
            request_id=request_id, context=self.context, witness_id=witness_id,
            namespace_id=namespace_id, namespace_generation=namespace_generation,
            operation=operation, expected_sequence=expected_sequence,
            expected_record_digest=expected_record_digest, payload=payload,
        )
        return self.recover_request(request_id, crash_at=crash_at)

    def recover_request(
        self, request_id: str, *, crash_at: str | None = None
    ) -> RootClientJournalRequest:
        self.journal.verify_integrity(request_id)
        item = self.journal.get_request(request_id)
        if item.state in TERMINAL:
            return item
        request = item.request
        root = self.coordinator.root
        if (
            root.service_id != self.context.service_id
            or root.service_epoch != self.context.service_epoch
            or root.cluster_id != self.context.cluster_id
            or root.key_id != self.context.key_id
            or root.trust_revision != self.context.trust_revision
            or root.policy_revision != self.context.policy_revision
        ):
            self._mark_unknown(request_id, "local Root endpoint configuration differs from pinned client context")
            raise RootGenerationMismatch("Root endpoint identity/key/trust/policy differs from pinned client context")
        try:
            # GetRequest is always the first Root operation during recovery. A
            # None result is authoritative only because this call also checks
            # the exact active service ID, epoch and cluster ID.
            result = self.coordinator.root.get_request_status(
                request_id,
                expected_service_id=self.context.service_id,
                expected_service_epoch=self.context.service_epoch,
                expected_cluster_id=self.context.cluster_id,
                continuity=self.coordinator.continuity,
            )
        except Exception:
            self._mark_unknown(request_id, "Root GetRequest unavailable or generation not provable")
            raise

        if result is not None:
            try:
                self._assert_exact_root_request(item, result)
                status = result["status"]
                if status in {"REJECTED", "ABORTED"}:
                    return self._finalize(item, result)
                # PREPARED, ENVELOPE_BOUND, and ROOT_COMMITTED_PENDING_CONTINUITY
                # resume the same Root request; COMMITTED only replays projection.
                recovered = self.coordinator.recover(request_id)
                return self._finalize(item, recovered)
            except Exception:
                self._mark_unknown(request_id, "Root request exists but exact recovery/verification is incomplete")
                raise

        # Root has proved request absence within the pinned generation. Only
        # now may an OUTCOME_UNKNOWN request authorize an exact same-ID retry.
        current = self.journal.get_request(request_id)
        if current.state == "OUTCOME_UNKNOWN":
            self.journal.authorize_exact_retry(
                request_id, root_proved_not_committed=True
            )
        try:
            submitted = self.coordinator.submit(
                request_id=request_id,
                witness_id=request["witness_id"],
                namespace_id=request["namespace_id"],
                namespace_generation=request["namespace_generation"],
                operation=request["operation"],
                expected_sequence=request["expected_sequence"],
                expected_record_digest=request["expected_record_digest"],
                payload=request["payload"],
                crash_at=crash_at,
            )
            return self._finalize(self.journal.get_request(request_id), submitted)
        except SimulatedCrash:
            self._mark_unknown(request_id, "simulated client crash during Root commit protocol")
            raise
        except Exception:
            self._mark_unknown(request_id, "Root submit outcome is unavailable or not verified")
            raise

    def recover_all(self) -> tuple[RootClientJournalRequest, ...]:
        return tuple(
            self.recover_request(item.request_id)
            for item in self.journal.list_unresolved()
        )


__all__ = [
    "DurableRootCommitClient", "RootClientContext", "RootClientJournalConflict",
    "RootClientJournalCorruption", "RootClientJournalError",
    "RootClientJournalRequest", "SQLiteRootCommitClientJournal",
]
