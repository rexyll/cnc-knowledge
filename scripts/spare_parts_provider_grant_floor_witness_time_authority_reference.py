#!/usr/bin/env python3
"""Offline Round111 Time Authority reference model.

This module models the local request ledger and synthetic provider capability
contracts only. It does not generate or verify RFC 3161 tokens, provide a real
signature, prove remote TSA behavior, or establish an independent failure
domain. Synthetic token bytes are deliberately not DER/CMS timestamp tokens.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import tempfile
import threading
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Iterator, Mapping, Protocol, runtime_checkable

import rfc8785

FORMAT = "cnc-time-authority-reference-v1"
ZERO = "0" * 64
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
OID = re.compile(r"[0-2](?:\.[0-9]+)+\Z")
NONCE = re.compile(r"[A-Za-z0-9._:-]{16,256}\Z")
REQUEST_DOMAIN = b"cnc-time-authority-request-v1\x00"
EVENT_DOMAIN = b"cnc-time-authority-event-v1\x00"
TOKEN_FORMAT = "SYNTHETIC-ONLY-NOT-RFC3161-NOT-SIGNED"


class TimeAuthorityError(RuntimeError):
    """Base Time Authority reference-model error."""


class TimeAuthorityConflict(TimeAuthorityError):
    """Request ID reuse or an illegal state transition."""


class TimeAuthorityIntegrityError(TimeAuthorityError):
    """Canonical request, event chain, or archived token failed verification."""


class TimeAuthorityGenerationMismatch(TimeAuthorityError):
    """Authority/provider identity or epoch differs from the pinned context."""


class TimeAuthorityUnknown(TimeAuthorityError):
    """The provider outcome cannot be authoritatively recovered."""


class ProviderResponseLost(RuntimeError):
    """Synthetic provider committed issuance but its response was lost."""


class ProviderOperationExists(RuntimeError):
    """C2 synthetic provider found the already-created stable operation."""


class SimulatedTimeAuthorityCrash(RuntimeError):
    """Deterministic crash point for offline contract tests."""


class ProviderCapability(str, Enum):
    C1_NATIVE_IDEMPOTENCY = "C1_NATIVE_IDEMPOTENCY"
    C2_DURABLE_LOOKUP = "C2_DURABLE_LOOKUP"
    C3_RAW_RFC3161 = "C3_RAW_RFC3161"


@dataclass(frozen=True)
class TimeRequestContext:
    authority_id: str
    authority_epoch: int
    authority_cluster_id: str
    time_request_id: str
    phase: str
    root_service_id: str
    root_service_epoch: int
    root_cluster_id: str
    root_request_id: str
    policy_revision: int
    provider_profile_id: str
    provider_profile_revision: int
    provider_epoch: int
    provider_capability: str
    nonce: str
    imprint_algorithm_oid: str
    imprint_hex: str
    tsa_policy_oid: str

    def __post_init__(self) -> None:
        for name in (
            "authority_id", "authority_cluster_id", "time_request_id",
            "root_service_id", "root_cluster_id", "root_request_id",
            "provider_profile_id",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not IDENTITY.fullmatch(value):
                raise TimeAuthorityError(f"invalid identity field: {name}")
        for name in ("authority_epoch", "root_service_epoch", "provider_epoch"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise TimeAuthorityError(f"invalid positive integer: {name}")
        for name in ("policy_revision", "provider_profile_revision"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise TimeAuthorityError(f"invalid revision: {name}")
        if self.provider_capability not in {item.value for item in ProviderCapability}:
            raise TimeAuthorityError("provider_capability is not an approved local capability label")
        if self.phase not in {"INTENT", "POST_COMMIT"}:
            raise TimeAuthorityError("phase must be INTENT or POST_COMMIT")
        if not isinstance(self.nonce, str) or not NONCE.fullmatch(self.nonce):
            raise TimeAuthorityError("nonce must contain 16-256 safe characters")
        if not isinstance(self.imprint_algorithm_oid, str) or not OID.fullmatch(
            self.imprint_algorithm_oid
        ):
            raise TimeAuthorityError("invalid message-imprint algorithm OID")
        if not isinstance(self.tsa_policy_oid, str) or not OID.fullmatch(
            self.tsa_policy_oid
        ):
            raise TimeAuthorityError("invalid TSA policy OID")
        if not isinstance(self.imprint_hex, str) or not DIGEST.fullmatch(
            self.imprint_hex
        ):
            raise TimeAuthorityError("imprint_hex must be a lowercase SHA-256 digest")

    def to_dict(self) -> dict[str, Any]:
        return {
            "authority_id": self.authority_id,
            "authority_epoch": self.authority_epoch,
            "authority_cluster_id": self.authority_cluster_id,
            "time_request_id": self.time_request_id,
            "phase": self.phase,
            "root_service_id": self.root_service_id,
            "root_service_epoch": self.root_service_epoch,
            "root_cluster_id": self.root_cluster_id,
            "root_request_id": self.root_request_id,
            "policy_revision": self.policy_revision,
            "provider_profile_id": self.provider_profile_id,
            "provider_profile_revision": self.provider_profile_revision,
            "provider_epoch": self.provider_epoch,
            "provider_capability": self.provider_capability,
            "nonce": self.nonce,
            "imprint_algorithm_oid": self.imprint_algorithm_oid,
            "imprint_hex": self.imprint_hex,
            "tsa_policy_oid": self.tsa_policy_oid,
        }


@dataclass(frozen=True)
class TimeAuthorityRequestRecord:
    request_id: str
    context: TimeRequestContext
    request_der: bytes
    request_digest: str
    state: str
    event_count: int
    provider_operation_ref: str
    token_digest: str
    archive_ref: str


@runtime_checkable
class TimeEvidenceVerifier(Protocol):
    """Verifier contract for exact provider-returned evidence bytes."""

    local_only: bool

    def verify(
        self, record: TimeAuthorityRequestRecord, token_bytes: bytes
    ) -> bool:
        """Return True only when evidence is valid; False or exceptions fail closed."""
        ...


class SyntheticTimeEvidenceVerifier:
    """Local-only verifier for the synthetic JSON token used by offline tests."""

    local_only = True

    def verify(
        self, record: TimeAuthorityRequestRecord, token_bytes: bytes
    ) -> bool:
        _verify_synthetic_token(record, token_bytes)
        return True


def _canonical(value: Any) -> bytes:
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise TimeAuthorityError("value is not RFC 8785 canonicalizable JSON") from exc


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise TimeAuthorityIntegrityError("duplicate JSON key in persisted evidence")
        result[key] = value
    return result


def _decode_object(raw: bytes) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise TimeAuthorityIntegrityError("persisted JSON cannot be decoded") from exc
    if not isinstance(value, dict):
        raise TimeAuthorityIntegrityError("persisted JSON must be an object")
    return value


def _request_digest(context: TimeRequestContext, request_der: bytes) -> str:
    if not isinstance(request_der, bytes) or not request_der:
        raise TimeAuthorityError("original TimeStampReq bytes must be non-empty bytes")
    context_bytes = _canonical(context.to_dict())
    request_bytes_digest = hashlib.sha256(request_der).digest()
    return hashlib.sha256(
        REQUEST_DOMAIN + context_bytes + request_bytes_digest
    ).hexdigest()


class SQLiteTimeAuthorityJournal:
    """Local durable ledger with immutable request bytes and append-only events."""

    def __init__(
        self,
        path: str | Path,
        *,
        authority_id: str,
        authority_epoch: int,
        authority_cluster_id: str,
    ) -> None:
        if not IDENTITY.fullmatch(authority_id) or not IDENTITY.fullmatch(
            authority_cluster_id
        ):
            raise TimeAuthorityError("invalid Time Authority identity")
        if isinstance(authority_epoch, bool) or not isinstance(authority_epoch, int) or authority_epoch < 1:
            raise TimeAuthorityError("authority_epoch must be a positive integer")
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.authority_id = authority_id
        self.authority_epoch = authority_epoch
        self.authority_cluster_id = authority_cluster_id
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
        try:
            self._initialize()
        except Exception:
            self._db.close()
            raise

    def _initialize(self) -> None:
        with self._lock:
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS ta_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ta_requests (
                    request_id TEXT PRIMARY KEY,
                    context_json BLOB NOT NULL,
                    request_der BLOB NOT NULL,
                    request_digest TEXT NOT NULL,
                    state TEXT NOT NULL,
                    provider_operation_ref TEXT NOT NULL DEFAULT '',
                    token_digest TEXT NOT NULL DEFAULT '',
                    archive_ref TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS ta_events (
                    request_id TEXT NOT NULL REFERENCES ta_requests(request_id),
                    sequence INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    state TEXT NOT NULL,
                    details_json BLOB NOT NULL,
                    previous_event_digest TEXT NOT NULL,
                    event_digest TEXT NOT NULL,
                    PRIMARY KEY(request_id, sequence)
                );
                CREATE TRIGGER IF NOT EXISTS ta_requests_no_delete
                BEFORE DELETE ON ta_requests BEGIN
                    SELECT RAISE(ABORT, 'Time Authority requests are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS ta_requests_context_immutable
                BEFORE UPDATE OF request_id, context_json, request_der, request_digest
                ON ta_requests BEGIN
                    SELECT RAISE(ABORT, 'Time Authority request intent is immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS ta_events_no_update
                BEFORE UPDATE ON ta_events BEGIN
                    SELECT RAISE(ABORT, 'Time Authority events are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS ta_events_no_delete
                BEFORE DELETE ON ta_events BEGIN
                    SELECT RAISE(ABORT, 'Time Authority events are append-only');
                END;
            """)
            values = {
                "format": FORMAT,
                "authority_id": self.authority_id,
                "authority_epoch": str(self.authority_epoch),
                "authority_cluster_id": self.authority_cluster_id,
            }
            for key, value in values.items():
                row = self._db.execute(
                    "SELECT value FROM ta_meta WHERE key=?", (key,)
                ).fetchone()
                if row is None:
                    self._db.execute(
                        "INSERT INTO ta_meta(key,value) VALUES(?,?)", (key, value)
                    )
                elif row["value"] != value:
                    raise TimeAuthorityGenerationMismatch(
                        f"Time Authority metadata mismatch: {key}"
                    )

    def close(self) -> None:
        with self._lock:
            self._db.close()

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
            except Exception:
                self._db.rollback()
                raise
            else:
                self._db.commit()

    def _check_context(self, context: TimeRequestContext) -> None:
        if (
            context.authority_id != self.authority_id
            or context.authority_epoch != self.authority_epoch
            or context.authority_cluster_id != self.authority_cluster_id
        ):
            raise TimeAuthorityGenerationMismatch(
                "request does not match the journal's pinned Time Authority generation"
            )

    def _append_event(
        self,
        db: sqlite3.Connection,
        request_id: str,
        event_type: str,
        state: str,
        details: Mapping[str, Any],
    ) -> None:
        previous = db.execute(
            "SELECT sequence,event_digest FROM ta_events "
            "WHERE request_id=? ORDER BY sequence DESC LIMIT 1",
            (request_id,),
        ).fetchone()
        sequence = 1 if previous is None else int(previous["sequence"]) + 1
        previous_digest = ZERO if previous is None else str(previous["event_digest"])
        details_bytes = _canonical(dict(details))
        fields = {
            "request_id": request_id,
            "sequence": sequence,
            "event_type": event_type,
            "state": state,
            "details": _decode_object(details_bytes),
            "previous_event_digest": previous_digest,
        }
        event_digest = hashlib.sha256(
            EVENT_DOMAIN + _canonical(fields)
        ).hexdigest()
        db.execute(
            "INSERT INTO ta_events(request_id,sequence,event_type,state,details_json,"
            "previous_event_digest,event_digest) VALUES(?,?,?,?,?,?,?)",
            (
                request_id, sequence, event_type, state, details_bytes,
                previous_digest, event_digest,
            ),
        )

    def _row_to_record(self, row: sqlite3.Row) -> TimeAuthorityRequestRecord:
        context_value = _decode_object(bytes(row["context_json"]))
        try:
            context = TimeRequestContext(**context_value)
        except (TypeError, TimeAuthorityError) as exc:
            raise TimeAuthorityIntegrityError("stored Time Authority context is invalid") from exc
        count = self._db.execute(
            "SELECT COUNT(*) FROM ta_events WHERE request_id=?",
            (row["request_id"],),
        ).fetchone()[0]
        return TimeAuthorityRequestRecord(
            request_id=str(row["request_id"]),
            context=context,
            request_der=bytes(row["request_der"]),
            request_digest=str(row["request_digest"]),
            state=str(row["state"]),
            event_count=int(count),
            provider_operation_ref=str(row["provider_operation_ref"]),
            token_digest=str(row["token_digest"]),
            archive_ref=str(row["archive_ref"]),
        )

    def reserve(
        self, context: TimeRequestContext, request_der: bytes
    ) -> TimeAuthorityRequestRecord:
        self._check_context(context)
        request_digest = _request_digest(context, request_der)
        context_json = _canonical(context.to_dict())
        with self._transaction() as db:
            existing = db.execute(
                "SELECT * FROM ta_requests WHERE request_id=?",
                (context.time_request_id,),
            ).fetchone()
            if existing is not None:
                self._verify_integrity_locked(context.time_request_id)
                if existing["request_digest"] != request_digest:
                    raise TimeAuthorityConflict(
                        "IDEMPOTENCY_KEY_REUSE: time_request_id is bound to different bytes"
                    )
                return self._row_to_record(existing)
            db.execute(
                "INSERT INTO ta_requests(request_id,context_json,request_der,"
                "request_digest,state) VALUES(?,?,?,?,?)",
                (
                    context.time_request_id, context_json, request_der,
                    request_digest, "RESERVED",
                ),
            )
            self._append_event(
                db, context.time_request_id, "REQUEST_RESERVED", "RESERVED",
                {
                    "request_digest": request_digest,
                    "request_der_sha256": hashlib.sha256(request_der).hexdigest(),
                    "phase": context.phase,
                    "provider_profile_id": context.provider_profile_id,
                    "provider_profile_revision": context.provider_profile_revision,
                },
            )
            row = db.execute(
                "SELECT * FROM ta_requests WHERE request_id=?",
                (context.time_request_id,),
            ).fetchone()
            return self._row_to_record(row)

    def get_request(
        self,
        request_id: str,
        *,
        expected_authority_epoch: int | None = None,
    ) -> TimeAuthorityRequestRecord:
        if expected_authority_epoch is not None and expected_authority_epoch != self.authority_epoch:
            raise TimeAuthorityGenerationMismatch("unexpected Time Authority epoch")
        with self._lock:
            # A request row and its append-only event chain must be read from
            # one SQLite snapshot. Separate SELECT statements without a read
            # transaction can straddle a concurrent writer's commit and
            # compare a pre-commit row with a post-commit audit-chain head.
            owns_snapshot = not self._db.in_transaction
            if owns_snapshot:
                self._db.execute("BEGIN")
            try:
                row = self._db.execute(
                    "SELECT * FROM ta_requests WHERE request_id=?", (request_id,)
                ).fetchone()
                if row is None:
                    raise TimeAuthorityError("time request not found")
                self._verify_integrity_locked(request_id)
                record = self._row_to_record(row)
            except Exception:
                if owns_snapshot:
                    self._db.rollback()
                raise
            if owns_snapshot:
                self._db.commit()
            return record

    def begin_submission(
        self, request_id: str, expected_digest: str, *, expected_authority_epoch: int
    ) -> tuple[TimeAuthorityRequestRecord, bool]:
        if expected_authority_epoch != self.authority_epoch:
            raise TimeAuthorityGenerationMismatch("unexpected Time Authority epoch")
        with self._transaction() as db:
            row = db.execute(
                "SELECT * FROM ta_requests WHERE request_id=?", (request_id,)
            ).fetchone()
            if row is None:
                raise TimeAuthorityError("time request not found")
            self._verify_integrity_locked(request_id)
            if row["request_digest"] != expected_digest:
                raise TimeAuthorityConflict("request digest does not match the reservation")
            if row["state"] == "RESERVED":
                db.execute(
                    "UPDATE ta_requests SET state='SUBMISSION_UNKNOWN' WHERE request_id=?",
                    (request_id,),
                )
                self._append_event(
                    db, request_id, "SUBMISSION_WINDOW_OPENED",
                    "SUBMISSION_UNKNOWN",
                    {"request_digest": expected_digest},
                )
                row = db.execute(
                    "SELECT * FROM ta_requests WHERE request_id=?", (request_id,)
                ).fetchone()
                return self._row_to_record(row), True
            return self._row_to_record(row), False

    def record_event(
        self, request_id: str, event_type: str, details: Mapping[str, Any]
    ) -> TimeAuthorityRequestRecord:
        with self._transaction() as db:
            row = db.execute(
                "SELECT * FROM ta_requests WHERE request_id=?", (request_id,)
            ).fetchone()
            if row is None:
                raise TimeAuthorityError("time request not found")
            self._verify_integrity_locked(request_id)
            # Recovery workers may have performed a provider lookup while a
            # competing worker durably archived the same idempotent token.
            # Once the request reaches a terminal state, a stale worker's
            # observational event must not be appended after the terminal
            # TOKEN_ARCHIVED_AND_READ_BACK event (or after quarantine).
            if row["state"] in {"TOKEN_DURABLE", "QUARANTINED"}:
                return self._row_to_record(row)
            self._append_event(
                db, request_id, event_type, str(row["state"]), details
            )
            return self._row_to_record(row)

    def mark_token_durable(
        self,
        request_id: str,
        token_bytes: bytes,
        archive_ref: str,
    ) -> TimeAuthorityRequestRecord:
        token_digest = hashlib.sha256(token_bytes).hexdigest()
        if archive_ref != token_digest:
            raise TimeAuthorityIntegrityError("archive reference must equal token SHA-256")
        with self._transaction() as db:
            row = db.execute(
                "SELECT * FROM ta_requests WHERE request_id=?", (request_id,)
            ).fetchone()
            if row is None:
                raise TimeAuthorityError("time request not found")
            self._verify_integrity_locked(request_id)
            if row["state"] == "TOKEN_DURABLE":
                if row["token_digest"] == token_digest and row["archive_ref"] == archive_ref:
                    return self._row_to_record(row)
                raise TimeAuthorityConflict("a different token is already durable for this request")
            if row["state"] != "SUBMISSION_UNKNOWN":
                raise TimeAuthorityConflict(
                    "TOKEN_DURABLE transition requires SUBMISSION_UNKNOWN"
                )
            stored_context = TimeRequestContext(
                **_decode_object(bytes(row["context_json"]))
            )
            operation_ref = (
                _operation_id(stored_context)
                if stored_context.provider_capability in {
                    ProviderCapability.C1_NATIVE_IDEMPOTENCY.value,
                    ProviderCapability.C2_DURABLE_LOOKUP.value,
                }
                else ""
            )
            db.execute(
                "UPDATE ta_requests SET state='TOKEN_DURABLE',provider_operation_ref=?,"
                "token_digest=?,archive_ref=? WHERE request_id=?",
                (operation_ref, token_digest, archive_ref, request_id),
            )
            self._append_event(
                db, request_id, "TOKEN_ARCHIVED_AND_READ_BACK",
                "TOKEN_DURABLE",
                {
                    "token_digest": token_digest,
                    "archive_ref": archive_ref,
                    "provider_operation_ref": operation_ref,
                },
            )
            row = db.execute(
                "SELECT * FROM ta_requests WHERE request_id=?", (request_id,)
            ).fetchone()
            return self._row_to_record(row)

    def quarantine(self, request_id: str, reason: str) -> TimeAuthorityRequestRecord:
        with self._transaction() as db:
            row = db.execute(
                "SELECT * FROM ta_requests WHERE request_id=?", (request_id,)
            ).fetchone()
            if row is None:
                raise TimeAuthorityError("time request not found")
            self._verify_integrity_locked(request_id)
            if row["state"] == "QUARANTINED":
                return self._row_to_record(row)
            if row["state"] not in {"RESERVED", "SUBMISSION_UNKNOWN"}:
                raise TimeAuthorityConflict("cannot quarantine this terminal request state")
            db.execute(
                "UPDATE ta_requests SET state='QUARANTINED' WHERE request_id=?",
                (request_id,),
            )
            self._append_event(
                db, request_id, "REQUEST_QUARANTINED", "QUARANTINED",
                {"reason": reason},
            )
            row = db.execute(
                "SELECT * FROM ta_requests WHERE request_id=?", (request_id,)
            ).fetchone()
            return self._row_to_record(row)

    def _verify_integrity_locked(self, request_id: str | None = None) -> int:
        if request_id is None:
            rows = self._db.execute(
                "SELECT * FROM ta_requests ORDER BY request_id"
            ).fetchall()
        else:
            rows = self._db.execute(
                "SELECT * FROM ta_requests WHERE request_id=?", (request_id,)
            ).fetchall()
        verified = 0
        for row in rows:
            context_raw = bytes(row["context_json"])
            context_value = _decode_object(context_raw)
            if _canonical(context_value) != context_raw:
                raise TimeAuthorityIntegrityError("stored context is not canonical")
            try:
                context = TimeRequestContext(**context_value)
            except (TypeError, TimeAuthorityError) as exc:
                raise TimeAuthorityIntegrityError("stored context schema is invalid") from exc
            request_der = bytes(row["request_der"])
            if _request_digest(context, request_der) != row["request_digest"]:
                raise TimeAuthorityIntegrityError("immutable request digest mismatch")
            events = self._db.execute(
                "SELECT * FROM ta_events WHERE request_id=? ORDER BY sequence",
                (row["request_id"],),
            ).fetchall()
            if not events:
                raise TimeAuthorityIntegrityError("request has no audit event")
            previous = ZERO
            for expected_sequence, event in enumerate(events, start=1):
                if int(event["sequence"]) != expected_sequence:
                    raise TimeAuthorityIntegrityError("Time Authority event sequence gap")
                if event["previous_event_digest"] != previous:
                    raise TimeAuthorityIntegrityError("Time Authority event predecessor mismatch")
                details_raw = bytes(event["details_json"])
                details = _decode_object(details_raw)
                if _canonical(details) != details_raw:
                    raise TimeAuthorityIntegrityError("event details are not canonical")
                fields = {
                    "request_id": row["request_id"],
                    "sequence": expected_sequence,
                    "event_type": event["event_type"],
                    "state": event["state"],
                    "details": details,
                    "previous_event_digest": previous,
                }
                digest = hashlib.sha256(
                    EVENT_DOMAIN + _canonical(fields)
                ).hexdigest()
                if digest != event["event_digest"]:
                    raise TimeAuthorityIntegrityError("Time Authority event digest mismatch")
                previous = digest
            if events[-1]["state"] != row["state"]:
                raise TimeAuthorityIntegrityError("request state differs from audit-chain head")
            head_details = _decode_object(bytes(events[-1]["details_json"]))
            if row["state"] == "TOKEN_DURABLE":
                if (
                    events[-1]["event_type"] != "TOKEN_ARCHIVED_AND_READ_BACK"
                    or row["token_digest"] != head_details.get("token_digest")
                    or row["archive_ref"] != head_details.get("archive_ref")
                    or row["provider_operation_ref"] != head_details.get("provider_operation_ref")
                ):
                    raise TimeAuthorityIntegrityError(
                        "durable Token metadata differs from the audit-chain head"
                    )
            elif row["token_digest"] or row["archive_ref"] or row["provider_operation_ref"]:
                raise TimeAuthorityIntegrityError(
                    "non-durable request contains Token/archive metadata"
                )
            verified += 1
        return verified

    def verify_integrity(self, request_id: str | None = None) -> int:
        with self._lock:
            return self._verify_integrity_locked(request_id)


def _operation_id(context: TimeRequestContext) -> str:
    value = {
        "authority_id": context.authority_id,
        "authority_epoch": context.authority_epoch,
        "authority_cluster_id": context.authority_cluster_id,
        "time_request_id": context.time_request_id,
    }
    return hashlib.sha256(_canonical(value)).hexdigest()


class FileTimeEvidenceArchive:
    """Local content-addressed byte archive; not WORM or an independent trust domain."""

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def put(self, token_bytes: bytes) -> str:
        if not isinstance(token_bytes, bytes) or not token_bytes:
            raise TimeAuthorityError("token bytes must be non-empty")
        digest = hashlib.sha256(token_bytes).hexdigest()
        target = self.directory / f"{digest}.token"
        fd, temporary_name = tempfile.mkstemp(
            prefix=".time-token-", dir=self.directory
        )
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(token_bytes)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary_name, target)
            except FileExistsError:
                existing = target.read_bytes()
                if existing != token_bytes:
                    raise TimeAuthorityIntegrityError(
                        "existing content-addressed token differs from exact bytes"
                    )
        finally:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass
        if target.read_bytes() != token_bytes:
            raise TimeAuthorityIntegrityError("token archive exact read-back mismatch")
        return digest

    def read(self, archive_ref: str) -> bytes:
        if not DIGEST.fullmatch(archive_ref):
            raise TimeAuthorityError("invalid token archive reference")
        path = self.directory / f"{archive_ref}.token"
        try:
            token_bytes = path.read_bytes()
        except OSError as exc:
            raise TimeAuthorityIntegrityError("token archive object is unavailable") from exc
        if hashlib.sha256(token_bytes).hexdigest() != archive_ref:
            raise TimeAuthorityIntegrityError("token archive digest mismatch")
        return token_bytes


def _build_synthetic_token(
    context: TimeRequestContext, request_digest: str, request_der: bytes
) -> bytes:
    """Build opaque test evidence; this is not RFC 3161 DER/CMS or a signature."""
    return _canonical({
        "format": TOKEN_FORMAT,
        "request_digest": request_digest,
        "request_der_sha256": hashlib.sha256(request_der).hexdigest(),
        "nonce": context.nonce,
        "imprint_algorithm_oid": context.imprint_algorithm_oid,
        "imprint_hex": context.imprint_hex,
        "tsa_policy_oid": context.tsa_policy_oid,
        "provider_profile_id": context.provider_profile_id,
        "provider_profile_revision": context.provider_profile_revision,
        "provider_epoch": context.provider_epoch,
        "provider_capability": context.provider_capability,
        "synthetic_serial": uuid.uuid4().hex,
        "synthetic_gen_time": "2035-01-01T00:00:00Z",
        "synthetic_accuracy_us": 1000,
    })


class SyntheticTimeStampProvider:
    """Local C1/C2/C3 provider simulator with explicit capability boundaries."""

    def __init__(
        self,
        path: str | Path,
        *,
        capability: ProviderCapability,
        provider_profile_id: str,
        provider_profile_revision: int,
        provider_epoch: int = 1,
    ) -> None:
        self.capability = ProviderCapability(capability)
        self.provider_profile_id = provider_profile_id
        self.provider_profile_revision = provider_profile_revision
        self.provider_epoch = provider_epoch
        if (
            isinstance(provider_epoch, bool)
            or not isinstance(provider_epoch, int)
            or provider_epoch < 1
        ):
            raise TimeAuthorityError("provider_epoch must be a positive integer")
        self.path = str(path)
        self._lock = threading.RLock()
        self._c3_issue_count = 0
        if self.capability == ProviderCapability.C3_RAW_RFC3161:
            self._db_path: str | None = None
            return
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._db_path = self.path
        with self._connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS provider_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS provider_operations (
                    operation_id TEXT PRIMARY KEY,
                    request_digest TEXT NOT NULL,
                    request_der_sha256 TEXT NOT NULL,
                    token_bytes BLOB NOT NULL,
                    token_digest TEXT NOT NULL
                );
            """)
            values = {
                "capability": self.capability.value,
                "provider_profile_id": provider_profile_id,
                "provider_profile_revision": str(provider_profile_revision),
                "provider_epoch": str(provider_epoch),
            }
            for key, value in values.items():
                row = db.execute(
                    "SELECT value FROM provider_meta WHERE key=?", (key,)
                ).fetchone()
                if row is None:
                    db.execute(
                        "INSERT INTO provider_meta(key,value) VALUES(?,?)",
                        (key, value),
                    )
                elif row["value"] != value:
                    raise TimeAuthorityGenerationMismatch(
                        f"synthetic provider metadata mismatch: {key}"
                    )

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        if self._db_path is None:
            raise TimeAuthorityError("C3 has no durable provider operation ledger")
        db = sqlite3.connect(
            self._db_path, timeout=15, isolation_level=None
        )
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=15000")
        if self._db_path != ":memory:":
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
        try:
            yield db
        finally:
            db.close()

    def _check_profile(self, context: TimeRequestContext) -> None:
        if (
            context.provider_profile_id != self.provider_profile_id
            or context.provider_profile_revision != self.provider_profile_revision
            or context.provider_epoch != self.provider_epoch
            or context.provider_capability != self.capability.value
        ):
            raise TimeAuthorityGenerationMismatch(
                "provider profile/revision differs from the pinned request"
            )

    @property
    def issue_count(self) -> int:
        if self.capability == ProviderCapability.C3_RAW_RFC3161:
            return self._c3_issue_count
        with self._connection() as db:
            return int(db.execute(
                "SELECT COUNT(*) FROM provider_operations"
            ).fetchone()[0])

    def submit(
        self,
        record: TimeAuthorityRequestRecord,
        *,
        lose_response_after_issue: bool = False,
    ) -> bytes:
        self._check_profile(record.context)
        operation_id = _operation_id(record.context)
        if self.capability == ProviderCapability.C3_RAW_RFC3161:
            with self._lock:
                self._c3_issue_count += 1
            token_bytes = _build_synthetic_token(
                record.context, record.request_digest, record.request_der
            )
            if lose_response_after_issue:
                raise ProviderResponseLost(
                    "synthetic C3 provider issued a token but lost the response"
                )
            return token_bytes

        request_der_digest = hashlib.sha256(record.request_der).hexdigest()
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                existing = db.execute(
                    "SELECT * FROM provider_operations WHERE operation_id=?",
                    (operation_id,),
                ).fetchone()
                if existing is not None:
                    if existing["request_digest"] != record.request_digest:
                        raise TimeAuthorityConflict(
                            "provider stable operation ID is bound to another request digest"
                        )
                    if self.capability == ProviderCapability.C2_DURABLE_LOOKUP:
                        raise ProviderOperationExists(
                            "C2 stable operation already exists; recover it by lookup"
                        )
                    token_bytes = bytes(existing["token_bytes"])
                    created = False
                else:
                    token_bytes = _build_synthetic_token(
                        record.context, record.request_digest, record.request_der
                    )
                    token_digest = hashlib.sha256(token_bytes).hexdigest()
                    db.execute(
                        "INSERT INTO provider_operations(operation_id,request_digest,"
                        "request_der_sha256,token_bytes,token_digest) VALUES(?,?,?,?,?)",
                        (
                            operation_id, record.request_digest, request_der_digest,
                            token_bytes, token_digest,
                        ),
                    )
                    created = True
                db.commit()
            except Exception:
                db.rollback()
                raise
        if lose_response_after_issue and created:
            raise ProviderResponseLost(
                "synthetic provider committed issuance but lost the response"
            )
        return token_bytes

    def lookup(
        self, record: TimeAuthorityRequestRecord
    ) -> tuple[str, bytes | None]:
        self._check_profile(record.context)
        if self.capability == ProviderCapability.C3_RAW_RFC3161:
            return "UNSUPPORTED", None
        operation_id = _operation_id(record.context)
        with self._connection() as db:
            row = db.execute(
                "SELECT * FROM provider_operations WHERE operation_id=?",
                (operation_id,),
            ).fetchone()
        if row is None:
            return "NOT_ACCEPTED", None
        if row["request_digest"] != record.request_digest:
            raise TimeAuthorityConflict(
                "provider operation ID is associated with a different request digest"
            )
        token_bytes = bytes(row["token_bytes"])
        if hashlib.sha256(token_bytes).hexdigest() != row["token_digest"]:
            raise TimeAuthorityIntegrityError("synthetic provider token ledger is corrupt")
        return "ISSUED", token_bytes


class TimeAuthorityReferenceService:
    """Local state-machine coordinator using provider and evidence-verifier protocols."""

    def __init__(
        self,
        journal: SQLiteTimeAuthorityJournal,
        archive: FileTimeEvidenceArchive,
        *,
        token_verifier: TimeEvidenceVerifier | None = None,
    ) -> None:
        self.journal = journal
        self.archive = archive
        self.token_verifier = (
            token_verifier if token_verifier is not None
            else SyntheticTimeEvidenceVerifier()
        )
        verifier_local_only = getattr(self.token_verifier, "local_only", None)
        if not isinstance(verifier_local_only, bool) or not callable(
            getattr(self.token_verifier, "verify", None)
        ):
            raise TimeAuthorityError(
                "token_verifier must expose verify() and an explicit boolean local_only"
            )

    def _ensure_verifier_compatible(self, adapter: Any) -> None:
        adapter_local_only = getattr(adapter, "local_only", None)
        verifier_local_only = getattr(self.token_verifier, "local_only", None)
        if not isinstance(adapter_local_only, bool):
            raise TimeAuthorityError(
                "ProviderAdapter must explicitly declare boolean local_only"
            )
        if not isinstance(verifier_local_only, bool):
            raise TimeAuthorityError(
                "TimeEvidenceVerifier must explicitly declare boolean local_only"
            )
        if verifier_local_only and not adapter_local_only:
            raise TimeAuthorityGenerationMismatch(
                "non-local ProviderAdapter cannot run with a local-only TimeEvidenceVerifier"
            )

    def reserve(self, context: TimeRequestContext, request_der: bytes) -> TimeAuthorityRequestRecord:
        return self.journal.reserve(context, request_der)

    def _as_adapter(self, provider: Any) -> Any:
        from scripts.spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_contract import (
            ProviderAdapter,
        )
        from scripts.spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_local import (
            SyntheticSQLiteProviderAdapter,
        )
        if isinstance(provider, SyntheticSQLiteProviderAdapter):
            return provider
        if isinstance(provider, SyntheticTimeStampProvider):
            return SyntheticSQLiteProviderAdapter(provider, self.journal)
        if isinstance(provider, ProviderAdapter):
            return provider
        raise TimeAuthorityError("provider does not implement ProviderAdapter")

    def advance(
        self,
        request_id: str,
        provider: Any,
        *,
        crash_at: str | None = None,
        lose_response_after_issue: bool = False,
    ) -> TimeAuthorityRequestRecord:
        adapter = self._as_adapter(provider)
        self._ensure_verifier_compatible(adapter)
        record = self.journal.get_request(request_id)
        if record.state == "TOKEN_DURABLE":
            return record
        if record.state == "QUARANTINED":
            raise TimeAuthorityIntegrityError("request is quarantined")
        if record.state == "RESERVED":
            record, claimed = self.journal.begin_submission(
                request_id, record.request_digest,
                expected_authority_epoch=record.context.authority_epoch,
            )
            if not claimed:
                return self.recover(request_id, adapter)
            if crash_at == "after_begin_before_send":
                raise SimulatedTimeAuthorityCrash(
                    "crashed after durable SUBMISSION_UNKNOWN and before provider send"
                )
            return self._send(
                record, adapter, lose_response_after_issue=lose_response_after_issue
            )
        if record.state == "SUBMISSION_UNKNOWN":
            return self.recover(request_id, adapter)
        raise TimeAuthorityConflict(f"unsupported request state: {record.state}")

    def _send(
        self,
        record: TimeAuthorityRequestRecord,
        provider: Any,
        *,
        lose_response_after_issue: bool,
    ) -> TimeAuthorityRequestRecord:
        from scripts.spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_contract import (
            ProviderSubmission,
        )
        adapter = self._as_adapter(provider)
        self._ensure_verifier_compatible(adapter)
        key = adapter.operation_key_for(record)
        submission = ProviderSubmission.build(key, record.request_der)
        try:
            if lose_response_after_issue:
                fault_submit = getattr(adapter, "submit_with_fault", None)
                if not callable(fault_submit):
                    raise TimeAuthorityError(
                        "response-loss injection is only supported by the local synthetic adapter"
                    )
                token_bytes = fault_submit(submission, lose_response_after_issue=True)
            else:
                token_bytes = adapter.submit(submission)
        except ProviderResponseLost:
            self.journal.record_event(
                record.request_id, "PROVIDER_RESPONSE_LOST",
                {"provider_profile_id": record.context.provider_profile_id},
            )
            return self.journal.get_request(record.request_id)
        except ProviderOperationExists:
            return self.recover(record.request_id, adapter)
        except Exception as exc:
            self.journal.record_event(
                record.request_id, "PROVIDER_RESULT_UNKNOWN",
                {"exception_type": type(exc).__name__},
            )
            raise
        return self._persist_token(record, token_bytes)

    def recover(self, request_id: str, provider: Any) -> TimeAuthorityRequestRecord:
        from scripts.spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_contract import (
            ProviderOperationStatus,
            RecoveryAction,
            assess_lookup_result,
            recovery_action,
        )
        adapter = self._as_adapter(provider)
        self._ensure_verifier_compatible(adapter)
        record = self.journal.get_request(request_id)
        if record.state == "TOKEN_DURABLE":
            return record
        if record.state == "QUARANTINED":
            raise TimeAuthorityIntegrityError("request is quarantined")
        if record.state != "SUBMISSION_UNKNOWN":
            raise TimeAuthorityConflict(
                "recovery requires SUBMISSION_UNKNOWN; RESERVED must enter through advance"
            )
        key = adapter.operation_key_for(record)
        if adapter.capability == ProviderCapability.C3_RAW_RFC3161:
            self.journal.record_event(
                request_id, "RECOVERY_UNSUPPORTED_C3",
                {"outcome": "OUTCOME_UNKNOWN", "automatic_resubmit": False},
            )
            return self.journal.get_request(request_id)
        try:
            lookup_result = adapter.lookup(key)
            assessment = assess_lookup_result(
                key, lookup_result, verify_not_accepted=adapter.verify_not_accepted
            )
        except Exception as exc:
            self.journal.record_event(
                request_id, "PROVIDER_LOOKUP_UNKNOWN",
                {"exception_type": type(exc).__name__},
            )
            raise

        action = recovery_action(adapter.capability, assessment)
        if action == RecoveryAction.RETRIEVE_TOKEN:
            if (
                assessment.status != ProviderOperationStatus.ISSUED
                or lookup_result.token_bytes is None
            ):
                self.journal.record_event(
                    request_id, "PROVIDER_LOOKUP_INDETERMINATE",
                    {"lookup_status": assessment.status.value},
                )
                return self.journal.get_request(request_id)
            return self._persist_token(record, lookup_result.token_bytes)

        if action == RecoveryAction.RETRY_SAME_ID_EXACT_BYTES:
            event_type = (
                "AUTHORITATIVE_NOT_ACCEPTED"
                if assessment.authoritative_not_accepted
                else "C1_IDEMPOTENT_REPLAY_AUTHORIZED"
            )
            self.journal.record_event(
                request_id, event_type,
                {
                    "provider_capability": adapter.capability.value,
                    "assessment": assessment.status.value,
                    "reason": assessment.reason,
                    "same_operation_key": True,
                    "same_request_bytes": True,
                },
            )
            return self._send(
                self.journal.get_request(request_id), adapter,
                lose_response_after_issue=False,
            )

        if action == RecoveryAction.POLL_SAME_OPERATION:
            self.journal.record_event(
                request_id, "PROVIDER_OPERATION_STILL_PROCESSING",
                {"lookup_status": assessment.status.value},
            )
            return self.journal.get_request(request_id)

        if action == RecoveryAction.DO_NOT_RETRY_FINAL:
            self.journal.record_event(
                request_id, "PROVIDER_FINAL_REJECTION",
                {"lookup_status": assessment.status.value},
            )
            return self.journal.get_request(request_id)

        self.journal.record_event(
            request_id, "PROVIDER_LOOKUP_INDETERMINATE",
            {"lookup_status": assessment.status.value, "reason": assessment.reason},
        )
        return self.journal.get_request(request_id)

    def _persist_token(
        self, record: TimeAuthorityRequestRecord, token_bytes: bytes
    ) -> TimeAuthorityRequestRecord:
        try:
            if not isinstance(token_bytes, bytes) or not token_bytes:
                raise TimeAuthorityIntegrityError(
                    "provider returned empty or non-byte time evidence"
                )
            verified = self.token_verifier.verify(record, token_bytes)
            if verified is not True:
                raise TimeAuthorityIntegrityError(
                    "TimeEvidenceVerifier did not explicitly affirm token validity"
                )
        except Exception as exc:
            reason = (
                str(exc) if isinstance(exc, TimeAuthorityIntegrityError)
                else f"time evidence verifier failed: {type(exc).__name__}"
            )
            self.journal.quarantine(record.request_id, reason)
            if isinstance(exc, TimeAuthorityIntegrityError):
                raise
            raise TimeAuthorityIntegrityError(reason) from exc
        try:
            archive_ref = self.archive.put(token_bytes)
            read_back = self.archive.read(archive_ref)
            if read_back != token_bytes:
                raise TimeAuthorityIntegrityError(
                    "exact original token bytes changed during archive read-back"
                )
        except Exception:
            self.journal.record_event(
                record.request_id, "TOKEN_ARCHIVE_WRITE_UNKNOWN",
                {"token_digest": hashlib.sha256(token_bytes).hexdigest()},
            )
            raise
        return self.journal.mark_token_durable(record.request_id, token_bytes, archive_ref)

    def get_time_evidence(self, request_id: str) -> bytes:
        record = self.journal.get_request(request_id)
        if record.state != "TOKEN_DURABLE":
            raise TimeAuthorityUnknown("time evidence is not yet durably available")
        token_bytes = self.archive.read(record.archive_ref)
        if hashlib.sha256(token_bytes).hexdigest() != record.token_digest:
            raise TimeAuthorityIntegrityError("archived token digest differs from journal")
        try:
            verified = self.token_verifier.verify(record, token_bytes)
            if verified is not True:
                raise TimeAuthorityIntegrityError(
                    "TimeEvidenceVerifier did not explicitly affirm archived token validity"
                )
        except Exception as exc:
            if isinstance(exc, TimeAuthorityIntegrityError):
                raise
            raise TimeAuthorityIntegrityError(
                f"archived time evidence verifier failed: {type(exc).__name__}"
            ) from exc
        return token_bytes


def _verify_synthetic_token(
    record: TimeAuthorityRequestRecord, token_bytes: bytes
) -> None:
    token = _decode_object(token_bytes)
    expected = {
        "format": TOKEN_FORMAT,
        "request_digest": record.request_digest,
        "request_der_sha256": hashlib.sha256(record.request_der).hexdigest(),
        "nonce": record.context.nonce,
        "imprint_algorithm_oid": record.context.imprint_algorithm_oid,
        "imprint_hex": record.context.imprint_hex,
        "tsa_policy_oid": record.context.tsa_policy_oid,
        "provider_profile_id": record.context.provider_profile_id,
        "provider_profile_revision": record.context.provider_profile_revision,
        "provider_epoch": record.context.provider_epoch,
        "provider_capability": record.context.provider_capability,
    }
    for key, value in expected.items():
        if token.get(key) != value:
            raise TimeAuthorityIntegrityError(
                f"synthetic token binding mismatch: {key}"
            )


__all__ = [
    "FileTimeEvidenceArchive", "ProviderCapability", "ProviderOperationExists",
    "ProviderResponseLost", "SimulatedTimeAuthorityCrash",
    "SQLiteTimeAuthorityJournal", "SyntheticTimeStampProvider",
    "TimeAuthorityConflict", "TimeAuthorityError",
    "TimeAuthorityGenerationMismatch", "TimeAuthorityIntegrityError",
    "TimeAuthorityReferenceService", "TimeAuthorityRequestRecord",
    "TimeAuthorityUnknown", "TimeEvidenceVerifier", "SyntheticTimeEvidenceVerifier",
    "TimeRequestContext",
]
