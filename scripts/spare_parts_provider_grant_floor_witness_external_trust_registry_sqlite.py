#!/usr/bin/env python3
"""Durable local adapter and signed snapshot synchronization for Witness signer trust.

This module persists the public-key Trust Registry used by the External Witness
Anchor. It is distinct from the mTLS client-certificate registry. Snapshot
transport and publisher-key governance remain caller responsibilities.

The SQLite adapter, signed snapshots and local Anchor synchronization are
reference models only. Separate local files do not establish independent
administrative/backup failure domains or quorum-linearizable replication.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from scripts.spare_parts_provider_grant_floor_witness_attestation import (
    WitnessAttestationTrustKey,
)
from scripts.spare_parts_provider_grant_floor_witness_external_anchor import (
    ExternalAnchorConflict,
    ExternalAnchorError,
    ExternalAnchorCorruption,
    ExternalTrustRegistryError,
    InMemoryExternalTrustRegistry,
    TrustKeyRecord,
    _approvers,
    _identity,
)

_ZERO = "0" * 64
_HEX = frozenset("0123456789abcdef")
_SNAPSHOT_FORMAT = "cnc-witness-trust-registry-snapshot-v1"
_SNAPSHOT_DOMAIN = b"cnc-witness-trust-registry-snapshot-v1\x00"
_AUDIT_DOMAIN = b"cnc-witness-trust-registry-audit-v1\x00"
_STATE_DOMAIN = b"cnc-witness-trust-registry-state-v1\x00"
_ALLOWED_STATUSES = frozenset({"ACTIVE", "RETIRING", "REVOKED"})
_SNAPSHOT_FIELDS = frozenset({
    "format", "witness_id", "trust_revision", "active_key_id",
    "records", "audit_events", "audit_head_digest", "state_digest",
})
_RECORD_FIELDS = frozenset({
    "key_id", "public_key_base64", "public_key_sha256", "key_trust_revision",
    "status", "registered_revision", "status_revision",
    "activation_anchor_revision",
})
_AUDIT_FIELDS = frozenset({
    "sequence", "trust_revision", "event_json", "previous_digest", "event_digest",
})
_ENVELOPE_FIELDS = frozenset({"format", "payload", "signature"})
_SIGNATURE_FIELDS = frozenset({
    "algorithm", "publisher_key_id", "publisher_public_key_sha256", "value_base64",
})


class SQLiteExternalTrustRegistryError(ExternalTrustRegistryError):
    """Persistence, snapshot or monotonic synchronization failure."""


class TrustRegistrySnapshotRejected(SQLiteExternalTrustRegistryError):
    """A signed snapshot is invalid, stale, forked or outside the pinned policy."""


@dataclass(frozen=True)
class TrustRegistrySnapshotInstallResult:
    witness_id: str
    trust_revision: int
    snapshot_digest: str
    audit_head_digest: str
    installed: bool


def _canonical(value: Mapping[str, Any]) -> bytes:
    try:
        return rfc8785.dumps(dict(value))
    except (TypeError, ValueError, UnicodeError) as exc:
        raise SQLiteExternalTrustRegistryError("value is not RFC 8785 canonicalizable") from exc


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _domain_digest(domain: bytes, payload: bytes) -> str:
    return _sha256(domain + payload)


def _strict_object_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _parse_json_object(raw: bytes | str, field: str) -> dict[str, Any]:
    try:
        encoded = raw.encode("utf-8") if isinstance(raw, str) else raw
        value = json.loads(encoded.decode("utf-8"), object_pairs_hook=_strict_object_pairs)
    except (UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise TrustRegistrySnapshotRejected(f"{field} is not valid strict JSON") from exc
    if not isinstance(value, dict):
        raise TrustRegistrySnapshotRejected(f"{field} must be a JSON object")
    return value


def _positive_integer(value: Any, field: str, *, allow_zero: bool = False) -> int:
    minimum = 0 if allow_zero else 1
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise TrustRegistrySnapshotRejected(f"{field} must be an integer >= {minimum}")
    if value > 2**63 - 1:
        raise TrustRegistrySnapshotRejected(f"{field} exceeds SQLite integer range")
    return value


def _digest(value: Any, field: str) -> str:
    if (not isinstance(value, str) or len(value) != 64
            or any(ch not in _HEX for ch in value)):
        raise TrustRegistrySnapshotRejected(f"{field} must be lowercase SHA-256 hex")
    return value


def _private_key(value: Ed25519PrivateKey | bytes) -> Ed25519PrivateKey:
    if isinstance(value, Ed25519PrivateKey):
        return value
    if isinstance(value, bytes) and len(value) == 32:
        return Ed25519PrivateKey.from_private_bytes(value)
    raise SQLiteExternalTrustRegistryError("snapshot signing key must be Ed25519")


def _public_key_bytes(value: Ed25519PublicKey | bytes) -> bytes:
    if isinstance(value, Ed25519PublicKey):
        return value.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if isinstance(value, bytes) and len(value) == 32:
        return value
    raise TrustRegistrySnapshotRejected("pinned snapshot publisher key must be 32 raw Ed25519 bytes")


def _snapshot_signing_input(publisher_key_id: str, payload: Mapping[str, Any]) -> bytes:
    key_id = _identity(publisher_key_id, "publisher_key_id")
    return _SNAPSHOT_DOMAIN + key_id.encode("ascii") + b"." + _canonical(payload)


def _record_dict(key: WitnessAttestationTrustKey, record: TrustKeyRecord) -> dict[str, Any]:
    return {
        "key_id": key.key_id,
        "public_key_base64": base64.b64encode(key.public_key).decode("ascii"),
        "public_key_sha256": key.public_key_sha256,
        "key_trust_revision": key.trust_revision,
        "status": record.status,
        "registered_revision": record.registered_revision,
        "status_revision": record.status_revision,
        "activation_anchor_revision": record.activation_anchor_revision,
    }


def _state_digest(
    witness_id: str,
    trust_revision: int,
    active_key_id: str | None,
    records: list[dict[str, Any]],
) -> str:
    body = {
        "witness_id": witness_id,
        "trust_revision": trust_revision,
        "active_key_id": active_key_id,
        "records": records,
    }
    return _domain_digest(_STATE_DOMAIN, _canonical(body))


def _normalise_record(witness_id: str, value: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != _RECORD_FIELDS:
        raise TrustRegistrySnapshotRejected("snapshot trust-key record fields mismatch")
    key_id = _identity(value["key_id"], "key_id")
    try:
        public_key = base64.b64decode(value["public_key_base64"], validate=True)
    except (ValueError, TypeError) as exc:
        raise TrustRegistrySnapshotRejected("public_key_base64 is invalid") from exc
    if len(public_key) != 32 or base64.b64encode(public_key).decode("ascii") != value["public_key_base64"]:
        raise TrustRegistrySnapshotRejected("public key encoding is not canonical Ed25519")
    fingerprint = _digest(value["public_key_sha256"], "public_key_sha256")
    key_revision = _positive_integer(value["key_trust_revision"], "key_trust_revision")
    if _sha256(public_key) != fingerprint:
        raise TrustRegistrySnapshotRejected("public key fingerprint mismatch")
    WitnessAttestationTrustKey(
        witness_id=witness_id,
        key_id=key_id,
        public_key=public_key,
        public_key_sha256=fingerprint,
        trust_revision=key_revision,
    )
    status = value["status"]
    if status not in _ALLOWED_STATUSES:
        raise TrustRegistrySnapshotRejected("trust key lifecycle status is invalid")
    registered = _positive_integer(value["registered_revision"], "registered_revision")
    status_revision = _positive_integer(value["status_revision"], "status_revision")
    if registered != key_revision or status_revision < registered:
        raise TrustRegistrySnapshotRejected("trust key revision metadata is inconsistent")
    activation = value["activation_anchor_revision"]
    if activation is not None:
        activation = _positive_integer(activation, "activation_anchor_revision")
    return {
        "key_id": key_id,
        "public_key_base64": value["public_key_base64"],
        "public_key_sha256": fingerprint,
        "key_trust_revision": key_revision,
        "status": status,
        "registered_revision": registered,
        "status_revision": status_revision,
        "activation_anchor_revision": activation,
    }


def _validate_snapshot_payload(payload: Any) -> tuple[
    str, int, str | None, list[dict[str, Any]], list[dict[str, Any]], str, str
]:
    if not isinstance(payload, dict) or set(payload) != _SNAPSHOT_FIELDS:
        raise TrustRegistrySnapshotRejected("snapshot payload fields mismatch")
    if payload["format"] != _SNAPSHOT_FORMAT:
        raise TrustRegistrySnapshotRejected("unsupported snapshot format")
    wid = _identity(payload["witness_id"], "witness_id")
    revision = _positive_integer(payload["trust_revision"], "trust_revision")
    active = payload["active_key_id"]
    if active is not None:
        active = _identity(active, "active_key_id")

    if not isinstance(payload["records"], list) or not payload["records"]:
        raise TrustRegistrySnapshotRejected("snapshot must contain at least one trust key")
    records = [_normalise_record(wid, item) for item in payload["records"]]
    records.sort(key=lambda item: item["key_id"])
    if len({item["key_id"] for item in records}) != len(records):
        raise TrustRegistrySnapshotRejected("snapshot contains duplicate key_id")
    if records != payload["records"]:
        raise TrustRegistrySnapshotRejected("snapshot trust-key records are not sorted canonically")
    active_records = [item["key_id"] for item in records if item["status"] == "ACTIVE"]
    if active is None:
        if active_records:
            raise TrustRegistrySnapshotRejected("snapshot active key pointer is missing")
    elif active_records != [active]:
        raise TrustRegistrySnapshotRejected("snapshot active key pointer does not match ACTIVE record")

    if not isinstance(payload["audit_events"], list) or len(payload["audit_events"]) != revision:
        raise TrustRegistrySnapshotRejected("snapshot audit history is not complete")
    audit_events: list[dict[str, Any]] = []
    previous = _ZERO
    for expected in range(1, revision + 1):
        item = payload["audit_events"][expected - 1]
        if not isinstance(item, dict) or set(item) != _AUDIT_FIELDS:
            raise TrustRegistrySnapshotRejected("snapshot audit event fields mismatch")
        sequence = _positive_integer(item["sequence"], "audit sequence")
        event_revision = _positive_integer(item["trust_revision"], "audit trust revision")
        if sequence != expected or event_revision != expected:
            raise TrustRegistrySnapshotRejected("snapshot audit sequence/revision has a gap")
        prior = _digest(item["previous_digest"], "previous_digest")
        event_digest = _digest(item["event_digest"], "event_digest")
        if prior != previous:
            raise TrustRegistrySnapshotRejected("snapshot audit previous digest mismatch")
        body = _parse_json_object(item["event_json"], "audit event")
        if body.get("sequence") != expected or body.get("trust_revision") != expected:
            raise TrustRegistrySnapshotRejected("snapshot audit event identity mismatch")
        if body.get("witness_id") != wid:
            raise TrustRegistrySnapshotRejected("snapshot audit Witness identity mismatch")
        canonical_event = _canonical(body).decode("utf-8")
        if canonical_event != item["event_json"]:
            raise TrustRegistrySnapshotRejected("snapshot audit event is not canonical JSON")
        computed = _domain_digest(_AUDIT_DOMAIN, _canonical(body))
        if computed != event_digest:
            raise TrustRegistrySnapshotRejected("snapshot audit event digest mismatch")
        audit_events.append({
            "sequence": sequence,
            "trust_revision": event_revision,
            "event_json": canonical_event,
            "previous_digest": prior,
            "event_digest": event_digest,
        })
        previous = event_digest

    audit_head = _digest(payload["audit_head_digest"], "audit_head_digest")
    if audit_head != previous:
        raise TrustRegistrySnapshotRejected("snapshot audit head mismatch")
    state = _digest(payload["state_digest"], "state_digest")
    if state != _state_digest(wid, revision, active, records):
        raise TrustRegistrySnapshotRejected("snapshot state digest mismatch")
    last_event = _parse_json_object(audit_events[-1]["event_json"], "last audit event")
    if last_event.get("binding_state_digest") != state:
        raise TrustRegistrySnapshotRejected("snapshot latest audit event does not bind current trust state")
    return wid, revision, active, records, audit_events, audit_head, state


class SQLiteExternalTrustRegistry:
    """File-backed durable adapter for the Round105 Witness signer Trust Registry.

    This registry is separate from Round124's mTLS client-certificate registry.
    It persists only public signer keys and lifecycle metadata; private keys and
    snapshot-publisher keys are always supplied by external callers.
    """

    SCHEMA_VERSION = 1

    def __init__(
        self,
        database_path: str | Path,
        *,
        busy_timeout_ms: int = 5000,
    ) -> None:
        raw_path = str(database_path)
        if not raw_path or raw_path == ":memory:":
            raise SQLiteExternalTrustRegistryError("a file-backed SQLite path is required")
        if isinstance(busy_timeout_ms, bool) or not isinstance(busy_timeout_ms, int) or busy_timeout_ms < 1:
            raise SQLiteExternalTrustRegistryError("busy_timeout_ms must be a positive integer")
        requested = Path(raw_path).expanduser()
        if requested.is_symlink():
            raise SQLiteExternalTrustRegistryError("Trust Registry path must not be a symbolic link")
        requested.parent.mkdir(parents=True, exist_ok=True)
        self.database_path = requested.absolute()
        self.busy_timeout_ms = busy_timeout_ms
        self._initialize()
        self.verify_all()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            str(self.database_path),
            timeout=self.busy_timeout_ms / 1000,
            isolation_level=None,
        )
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute(f"PRAGMA busy_timeout={self.busy_timeout_ms}")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _initialize(self) -> None:
        try:
            with closing(self._connect()) as db:
                mode = db.execute("PRAGMA journal_mode=WAL").fetchone()[0]
                if str(mode).lower() != "wal":
                    raise SQLiteExternalTrustRegistryError("SQLite WAL mode is required")
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version not in (0, self.SCHEMA_VERSION):
                    raise SQLiteExternalTrustRegistryError("unsupported SQLite Trust Registry schema")
                db.executescript("""
                    CREATE TABLE IF NOT EXISTS trust_meta (
                        witness_id TEXT PRIMARY KEY,
                        trust_revision INTEGER NOT NULL CHECK(trust_revision >= 1),
                        active_key_id TEXT,
                        audit_sequence INTEGER NOT NULL CHECK(audit_sequence >= 1),
                        audit_digest TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS trust_keys (
                        witness_id TEXT NOT NULL,
                        key_id TEXT NOT NULL,
                        public_key BLOB NOT NULL,
                        public_key_sha256 TEXT NOT NULL,
                        key_trust_revision INTEGER NOT NULL,
                        status TEXT NOT NULL CHECK(status IN ('ACTIVE','RETIRING','REVOKED')),
                        registered_revision INTEGER NOT NULL,
                        status_revision INTEGER NOT NULL,
                        activation_anchor_revision INTEGER,
                        PRIMARY KEY (witness_id, key_id),
                        FOREIGN KEY (witness_id) REFERENCES trust_meta(witness_id)
                            DEFERRABLE INITIALLY DEFERRED
                    );
                    CREATE TABLE IF NOT EXISTS trust_audit (
                        witness_id TEXT NOT NULL,
                        sequence INTEGER NOT NULL,
                        trust_revision INTEGER NOT NULL,
                        event_json TEXT NOT NULL,
                        previous_digest TEXT NOT NULL,
                        event_digest TEXT NOT NULL,
                        PRIMARY KEY (witness_id, sequence),
                        UNIQUE (witness_id, trust_revision),
                        FOREIGN KEY (witness_id) REFERENCES trust_meta(witness_id)
                            DEFERRABLE INITIALLY DEFERRED
                    );
                    PRAGMA user_version=1;
                """)
                if version == 0:
                    db.execute("PRAGMA user_version=1")
            os.chmod(self.database_path, 0o600)
        except (sqlite3.Error, OSError) as exc:
            raise SQLiteExternalTrustRegistryError("unable to initialize SQLite External Trust Registry") from exc

    def _integrity_check(self, db: sqlite3.Connection) -> None:
        row = db.execute("PRAGMA integrity_check").fetchone()
        if row is None or row[0] != "ok":
            raise ExternalAnchorCorruption("SQLite External Trust Registry integrity_check failed")

    def _records_from_db(self, db: sqlite3.Connection, witness_id: str) -> list[dict[str, Any]]:
        result = []
        for row in db.execute(
            """SELECT key_id, public_key, public_key_sha256, key_trust_revision,
                      status, registered_revision, status_revision, activation_anchor_revision
               FROM trust_keys WHERE witness_id=? ORDER BY key_id""",
            (witness_id,),
        ):
            public_key = bytes(row["public_key"])
            key = WitnessAttestationTrustKey(
                witness_id=witness_id,
                key_id=row["key_id"],
                public_key=public_key,
                public_key_sha256=row["public_key_sha256"],
                trust_revision=row["key_trust_revision"],
            )
            record = TrustKeyRecord(
                key,
                row["status"],
                row["registered_revision"],
                row["status_revision"],
                row["activation_anchor_revision"],
            )
            result.append(_record_dict(key, record))
        return result

    def _state_digest_db(self, db: sqlite3.Connection, witness_id: str, revision: int, active_key_id: str | None) -> str:
        records = self._records_from_db(db, witness_id)
        return _state_digest(witness_id, revision, active_key_id, records)

    def _verify_witness(self, db: sqlite3.Connection, witness_id: str) -> int:
        self._integrity_check(db)
        meta = db.execute("SELECT * FROM trust_meta WHERE witness_id=?", (witness_id,)).fetchone()
        key_count = db.execute("SELECT COUNT(*) FROM trust_keys WHERE witness_id=?", (witness_id,)).fetchone()[0]
        audit_count = db.execute("SELECT COUNT(*) FROM trust_audit WHERE witness_id=?", (witness_id,)).fetchone()[0]
        if meta is None:
            if key_count or audit_count:
                raise ExternalAnchorCorruption("Trust Registry data exists without metadata")
            return 0

        revision = meta["trust_revision"]
        if (isinstance(revision, bool) or not isinstance(revision, int) or revision < 1
                or meta["audit_sequence"] != revision):
            raise ExternalAnchorCorruption("Trust Registry revision/audit sequence mismatch")
        if key_count < 1 or audit_count != revision:
            raise ExternalAnchorCorruption("Trust Registry key or audit history is incomplete")

        previous = _ZERO
        expected = 1
        last_body = None
        for row in db.execute(
            "SELECT * FROM trust_audit WHERE witness_id=? ORDER BY sequence",
            (witness_id,),
        ):
            if row["sequence"] != expected or row["trust_revision"] != expected:
                raise ExternalAnchorCorruption("Trust Registry audit sequence/revision has a gap")
            if row["previous_digest"] != previous:
                raise ExternalAnchorCorruption("Trust Registry audit chain predecessor mismatch")
            body = _parse_json_object(row["event_json"], "stored Trust Registry audit event")
            if body.get("witness_id") != witness_id or body.get("sequence") != expected or body.get("trust_revision") != expected:
                raise ExternalAnchorCorruption("Trust Registry audit event identity mismatch")
            canonical = _canonical(body).decode("utf-8")
            if canonical != row["event_json"]:
                raise ExternalAnchorCorruption("Trust Registry audit event is not canonical")
            digest = _domain_digest(_AUDIT_DOMAIN, _canonical(body))
            if digest != row["event_digest"]:
                raise ExternalAnchorCorruption("Trust Registry audit event digest mismatch")
            previous, last_body = digest, body
            expected += 1
        if previous != meta["audit_digest"] or last_body is None:
            raise ExternalAnchorCorruption("Trust Registry audit head does not match metadata")

        records = self._records_from_db(db, witness_id)
        if len(records) != key_count:
            raise ExternalAnchorCorruption("Trust Registry key row count mismatch")
        active_keys = [record["key_id"] for record in records if record["status"] == "ACTIVE"]
        active = meta["active_key_id"]
        if active is None:
            if active_keys:
                raise ExternalAnchorCorruption("Trust Registry ACTIVE row has no active pointer")
        elif active_keys != [active]:
            raise ExternalAnchorCorruption("Trust Registry active pointer/status mismatch")
        for record in records:
            if record["status"] not in _ALLOWED_STATUSES:
                raise ExternalAnchorCorruption("Trust Registry key lifecycle status is invalid")
            if record["registered_revision"] > revision or record["status_revision"] > revision:
                raise ExternalAnchorCorruption("Trust Registry key revision exceeds registry head")
            if (record["registered_revision"] < 1
                    or record["status_revision"] < record["registered_revision"]):
                raise ExternalAnchorCorruption("Trust Registry key status revision predates registration")
            if record["key_trust_revision"] != record["registered_revision"]:
                raise ExternalAnchorCorruption("Trust Registry key registration revision mismatch")
            if (record["activation_anchor_revision"] is not None
                    and record["activation_anchor_revision"] < 1):
                raise ExternalAnchorCorruption("Trust Registry key activation anchor revision is invalid")

        state = _state_digest(witness_id, revision, active, records)
        if last_body.get("binding_state_digest") != state:
            raise ExternalAnchorCorruption("Trust Registry latest audit event does not bind current state")
        return revision

    def _load_engine(self, db: sqlite3.Connection, witness_id: str) -> InMemoryExternalTrustRegistry:
        engine = InMemoryExternalTrustRegistry()
        meta = db.execute("SELECT * FROM trust_meta WHERE witness_id=?", (witness_id,)).fetchone()
        if meta is None:
            return engine
        engine._revision[witness_id] = meta["trust_revision"]
        if meta["active_key_id"] is not None:
            engine._active[witness_id] = meta["active_key_id"]
        for row in db.execute("SELECT * FROM trust_keys WHERE witness_id=?", (witness_id,)):
            key = WitnessAttestationTrustKey(
                witness_id=witness_id,
                key_id=row["key_id"],
                public_key=bytes(row["public_key"]),
                public_key_sha256=row["public_key_sha256"],
                trust_revision=row["key_trust_revision"],
            )
            engine._records[(witness_id, row["key_id"])] = TrustKeyRecord(
                key, row["status"], row["registered_revision"], row["status_revision"],
                row["activation_anchor_revision"],
            )
        return engine

    def _persist_engine(
        self,
        db: sqlite3.Connection,
        witness_id: str,
        engine: InMemoryExternalTrustRegistry,
        *,
        event_type: str,
        approvers: tuple[str, str],
        payload: dict[str, Any],
    ) -> int:
        revision = engine.revision(witness_id)
        active = engine._active.get(witness_id)
        db.execute("DELETE FROM trust_keys WHERE witness_id=?", (witness_id,))
        for (wid, key_id), record in sorted(engine._records.items()):
            if wid != witness_id:
                continue
            db.execute(
                """INSERT INTO trust_keys(
                    witness_id, key_id, public_key, public_key_sha256, key_trust_revision,
                    status, registered_revision, status_revision, activation_anchor_revision
                ) VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    witness_id, key_id, record.key.public_key, record.key.public_key_sha256,
                    record.key.trust_revision, record.status, record.registered_revision,
                    record.status_revision, record.activation_anchor_revision,
                ),
            )
        records = self._records_from_db(db, witness_id)
        state = _state_digest(witness_id, revision, active, records)
        prior = db.execute(
            "SELECT audit_digest FROM trust_meta WHERE witness_id=?", (witness_id,)
        ).fetchone()
        previous = prior["audit_digest"] if prior is not None else _ZERO
        event = {
            "witness_id": witness_id,
            "sequence": revision,
            "trust_revision": revision,
            "event_type": event_type,
            "approvers": list(_approvers(approvers)),
            "payload": payload,
            "binding_state_digest": state,
        }
        event_json = _canonical(event).decode("utf-8")
        event_digest = _domain_digest(_AUDIT_DOMAIN, _canonical(event))
        db.execute(
            """INSERT INTO trust_audit(
                witness_id, sequence, trust_revision, event_json, previous_digest, event_digest
            ) VALUES(?,?,?,?,?,?)""",
            (witness_id, revision, revision, event_json, previous, event_digest),
        )
        db.execute(
            """INSERT INTO trust_meta(
                witness_id, trust_revision, active_key_id, audit_sequence, audit_digest
            ) VALUES(?,?,?,?,?)
            ON CONFLICT(witness_id) DO UPDATE SET
                trust_revision=excluded.trust_revision,
                active_key_id=excluded.active_key_id,
                audit_sequence=excluded.audit_sequence,
                audit_digest=excluded.audit_digest""",
            (witness_id, revision, active, revision, event_digest),
        )
        return revision

    def _write(self, witness_id: str, operation, *, event_type: str, approvers: tuple[str, str], payload_factory) -> Any:
        wid = _identity(witness_id, "witness_id")
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                self._verify_witness(db, wid)
                engine = self._load_engine(db, wid)
                payload = payload_factory(engine)
                result = operation(engine)
                self._persist_engine(
                    db, wid, engine, event_type=event_type, approvers=approvers, payload=payload,
                )
                db.execute("COMMIT")
                return result
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def _read(self, witness_id: str, operation):
        wid = _identity(witness_id, "witness_id")
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN")
                self._verify_witness(db, wid)
                engine = self._load_engine(db, wid)
                result = operation(engine)
                db.execute("COMMIT")
                return result
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def register_initial(
        self,
        key: WitnessAttestationTrustKey,
        *,
        approvers: tuple[str, str],
        expected_revision: int = 0,
    ) -> int:
        if not isinstance(key, WitnessAttestationTrustKey):
            raise SQLiteExternalTrustRegistryError("a WitnessAttestationTrustKey is required")
        payload = {
            "key_id": key.key_id,
            "public_key_sha256": key.public_key_sha256,
            "key_trust_revision": key.trust_revision,
            "expected_revision": expected_revision,
        }
        return self._write(
            key.witness_id,
            lambda engine: engine.register_initial(key, approvers=approvers, expected_revision=expected_revision),
            event_type="INITIAL_REGISTER",
            approvers=approvers,
            payload_factory=lambda engine: payload,
        )

    def rotate(
        self,
        new_key: WitnessAttestationTrustKey,
        *,
        old_signature: bytes,
        new_signature: bytes,
        effective_anchor_revision: int,
        expected_revision: int,
        approvers: tuple[str, str],
    ) -> int:
        if not isinstance(new_key, WitnessAttestationTrustKey):
            raise SQLiteExternalTrustRegistryError("a WitnessAttestationTrustKey is required")
        def payload_factory(engine):
            old = engine.get_active(new_key.witness_id)
            return {
                "old_key_id": old.key_id,
                "old_public_key_sha256": old.public_key_sha256,
                "new_key_id": new_key.key_id,
                "new_public_key_sha256": new_key.public_key_sha256,
                "new_key_trust_revision": new_key.trust_revision,
                "effective_anchor_revision": effective_anchor_revision,
                "old_signature_sha256": _sha256(old_signature),
                "new_signature_sha256": _sha256(new_signature),
                "expected_revision": expected_revision,
            }
        return self._write(
            new_key.witness_id,
            lambda engine: engine.rotate(
                new_key,
                old_signature=old_signature,
                new_signature=new_signature,
                effective_anchor_revision=effective_anchor_revision,
                expected_revision=expected_revision,
                approvers=approvers,
            ),
            event_type="KEY_ROTATED",
            approvers=approvers,
            payload_factory=payload_factory,
        )

    def revoke(
        self,
        witness_id: str,
        key_id: str,
        *,
        expected_revision: int,
        approvers: tuple[str, str],
    ) -> int:
        wid, kid = _identity(witness_id, "witness_id"), _identity(key_id, "key_id")
        def payload_factory(engine):
            record = engine.get_record(wid, kid)
            return {
                "key_id": kid,
                "public_key_sha256": record.key.public_key_sha256,
                "prior_status": record.status,
                "expected_revision": expected_revision,
            }
        return self._write(
            wid,
            lambda engine: engine.revoke(
                wid, kid, expected_revision=expected_revision, approvers=approvers),
            event_type="KEY_REVOKED",
            approvers=approvers,
            payload_factory=payload_factory,
        )

    def revision(self, witness_id: str) -> int:
        return self._read(witness_id, lambda engine: engine.revision(witness_id))

    def get_active(self, witness_id: str) -> WitnessAttestationTrustKey:
        return self._read(witness_id, lambda engine: engine.get_active(witness_id))

    def get_record(self, witness_id: str, key_id: str) -> TrustKeyRecord:
        return self._read(witness_id, lambda engine: engine.get_record(witness_id, key_id))

    def verify_new_attestation(self, envelope, *, expected_witness_id: str, expected_namespace: str):
        return self._read(
            expected_witness_id,
            lambda engine: engine.verify_new_attestation(
                envelope, expected_witness_id=expected_witness_id,
                expected_namespace=expected_namespace,
            ),
        )

    def verify_integrity(self, witness_id: str) -> int:
        return self._read(witness_id, lambda engine: engine.revision(witness_id))

    def verify_all(self) -> dict[str, int]:
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN")
                self._integrity_check(db)
                witnesses = {
                    row[0] for row in db.execute("SELECT witness_id FROM trust_meta")
                } | {
                    row[0] for row in db.execute("SELECT DISTINCT witness_id FROM trust_keys")
                } | {
                    row[0] for row in db.execute("SELECT DISTINCT witness_id FROM trust_audit")
                }
                result = {wid: self._verify_witness(db, wid) for wid in sorted(witnesses)}
                db.execute("COMMIT")
                return result
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def audit_events(self, witness_id: str) -> tuple[dict[str, Any], ...]:
        wid = _identity(witness_id, "witness_id")
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN")
                self._verify_witness(db, wid)
                rows = db.execute(
                    "SELECT sequence, trust_revision, event_json, previous_digest, event_digest "
                    "FROM trust_audit WHERE witness_id=? ORDER BY sequence",
                    (wid,),
                ).fetchall()
                result = tuple(dict(row) for row in rows)
                db.execute("COMMIT")
                return result
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def _snapshot_payload(self, witness_id: str) -> dict[str, Any]:
        wid = _identity(witness_id, "witness_id")
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN")
                revision = self._verify_witness(db, wid)
                if revision < 1:
                    raise ExternalTrustRegistryError("Witness trust registry is not initialized")
                meta = db.execute("SELECT active_key_id, audit_digest FROM trust_meta WHERE witness_id=?", (wid,)).fetchone()
                records = self._records_from_db(db, wid)
                events = [
                    dict(row)
                    for row in db.execute(
                        "SELECT sequence, trust_revision, event_json, previous_digest, event_digest "
                        "FROM trust_audit WHERE witness_id=? ORDER BY sequence",
                        (wid,),
                    )
                ]
                payload = {
                    "format": _SNAPSHOT_FORMAT,
                    "witness_id": wid,
                    "trust_revision": revision,
                    "active_key_id": meta["active_key_id"],
                    "records": records,
                    "audit_events": events,
                    "audit_head_digest": meta["audit_digest"],
                    "state_digest": _state_digest(wid, revision, meta["active_key_id"], records),
                }
                db.execute("COMMIT")
                return payload
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def export_snapshot(
        self,
        witness_id: str,
        *,
        publisher_key_id: str,
        signing_key: Ed25519PrivateKey | bytes,
    ) -> bytes:
        key_id = _identity(publisher_key_id, "publisher_key_id")
        private = _private_key(signing_key)
        public = private.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        payload = self._snapshot_payload(witness_id)
        signature = private.sign(_snapshot_signing_input(key_id, payload))
        envelope = {
            "format": _SNAPSHOT_FORMAT,
            "payload": payload,
            "signature": {
                "algorithm": "Ed25519",
                "publisher_key_id": key_id,
                "publisher_public_key_sha256": _sha256(public),
                "value_base64": base64.b64encode(signature).decode("ascii"),
            },
        }
        return rfc8785.dumps(envelope)

    def install_snapshot(
        self,
        snapshot: bytes | str,
        *,
        publisher_key_id: str,
        publisher_public_key: Ed25519PublicKey | bytes,
        minimum_trust_revision: int,
    ) -> TrustRegistrySnapshotInstallResult:
        expected_publisher_id = _identity(publisher_key_id, "publisher_key_id")
        pinned_public = _public_key_bytes(publisher_public_key)
        minimum = _positive_integer(minimum_trust_revision, "minimum_trust_revision")
        envelope = _parse_json_object(snapshot, "snapshot envelope")
        if set(envelope) != _ENVELOPE_FIELDS or envelope.get("format") != _SNAPSHOT_FORMAT:
            raise TrustRegistrySnapshotRejected("snapshot envelope format/fields mismatch")
        signature = envelope["signature"]
        if not isinstance(signature, dict) or set(signature) != _SIGNATURE_FIELDS:
            raise TrustRegistrySnapshotRejected("snapshot signature fields mismatch")
        if signature["algorithm"] != "Ed25519" or signature["publisher_key_id"] != expected_publisher_id:
            raise TrustRegistrySnapshotRejected("snapshot publisher identity does not match external pin")
        if _digest(signature["publisher_public_key_sha256"], "publisher_public_key_sha256") != _sha256(pinned_public):
            raise TrustRegistrySnapshotRejected("snapshot publisher public-key fingerprint mismatch")
        try:
            raw_signature = base64.b64decode(signature["value_base64"], validate=True)
        except (ValueError, TypeError) as exc:
            raise TrustRegistrySnapshotRejected("snapshot signature encoding is invalid") from exc
        if len(raw_signature) != 64 or base64.b64encode(raw_signature).decode("ascii") != signature["value_base64"]:
            raise TrustRegistrySnapshotRejected("snapshot signature is not canonical Ed25519")
        try:
            Ed25519PublicKey.from_public_bytes(pinned_public).verify(
                raw_signature, _snapshot_signing_input(expected_publisher_id, envelope["payload"]))
        except (InvalidSignature, ValueError, TypeError) as exc:
            raise TrustRegistrySnapshotRejected("snapshot publisher signature verification failed") from exc

        wid, revision, active, records, events, audit_head, state = _validate_snapshot_payload(envelope["payload"])
        if revision < minimum:
            raise TrustRegistrySnapshotRejected("SNAPSHOT_BELOW_EXTERNALLY_PINNED_MINIMUM")
        snapshot_digest = _domain_digest(_SNAPSHOT_DOMAIN, _canonical(envelope["payload"]))

        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                current = self._verify_witness(db, wid)
                if revision < current:
                    raise TrustRegistrySnapshotRejected("SNAPSHOT_ROLLBACK_DETECTED")
                if revision == current:
                    meta = db.execute("SELECT active_key_id, audit_digest FROM trust_meta WHERE witness_id=?", (wid,)).fetchone()
                    current_records = self._records_from_db(db, wid)
                    current_state = _state_digest(wid, current, meta["active_key_id"], current_records)
                    if current_state != state or meta["audit_digest"] != audit_head:
                        raise TrustRegistrySnapshotRejected("SNAPSHOT_SAME_REVISION_FORK")
                    db.execute("COMMIT")
                    return TrustRegistrySnapshotInstallResult(
                        wid, revision, snapshot_digest, audit_head, False)

                # A higher snapshot may extend this replica only if the current
                # audit chain is an exact prefix; no divergent history is merged.
                for local in db.execute(
                    "SELECT sequence, trust_revision, event_json, previous_digest, event_digest "
                    "FROM trust_audit WHERE witness_id=? ORDER BY sequence",
                    (wid,),
                ):
                    remote = events[local["sequence"] - 1]
                    if any(local[field] != remote[field] for field in _AUDIT_FIELDS):
                        raise TrustRegistrySnapshotRejected("SNAPSHOT_NON_PREFIX_HISTORY_FORK")

                db.execute("DELETE FROM trust_keys WHERE witness_id=?", (wid,))
                db.execute("DELETE FROM trust_audit WHERE witness_id=?", (wid,))
                for record in records:
                    public_key = base64.b64decode(record["public_key_base64"], validate=True)
                    db.execute(
                        """INSERT INTO trust_keys(
                            witness_id, key_id, public_key, public_key_sha256, key_trust_revision,
                            status, registered_revision, status_revision, activation_anchor_revision
                        ) VALUES(?,?,?,?,?,?,?,?,?)""",
                        (
                            wid, record["key_id"], public_key, record["public_key_sha256"],
                            record["key_trust_revision"], record["status"],
                            record["registered_revision"], record["status_revision"],
                            record["activation_anchor_revision"],
                        ),
                    )
                for event in events:
                    db.execute(
                        """INSERT INTO trust_audit(
                            witness_id, sequence, trust_revision, event_json, previous_digest, event_digest
                        ) VALUES(?,?,?,?,?,?)""",
                        (
                            wid, event["sequence"], event["trust_revision"], event["event_json"],
                            event["previous_digest"], event["event_digest"],
                        ),
                    )
                db.execute(
                    """INSERT INTO trust_meta(
                        witness_id, trust_revision, active_key_id, audit_sequence, audit_digest
                    ) VALUES(?,?,?,?,?)
                    ON CONFLICT(witness_id) DO UPDATE SET
                        trust_revision=excluded.trust_revision,
                        active_key_id=excluded.active_key_id,
                        audit_sequence=excluded.audit_sequence,
                        audit_digest=excluded.audit_digest""",
                    (wid, revision, active, revision, audit_head),
                )
                self._verify_witness(db, wid)
                db.execute("COMMIT")
                return TrustRegistrySnapshotInstallResult(
                    wid, revision, snapshot_digest, audit_head, True)
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise


__all__ = [
    "SQLiteExternalTrustRegistry",
    "SQLiteExternalTrustRegistryError",
    "TrustRegistrySnapshotInstallResult",
    "TrustRegistrySnapshotRejected",
]
