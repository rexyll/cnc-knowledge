#!/usr/bin/env python3
"""Durable external Witness reference protocol for Etcd Provider Grant Floor.

The SQLite implementation is a separate-file local durability reference. It is
not a production independent failure domain, hardware-backed monotonic anchor,
or protection against rollback of the host/filesystem that stores the witness.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from dataclasses import dataclass

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_attestation import (
    WitnessAttestationError,
    canonical_witness_attestation_json,
    parse_witness_attestation_envelope,
    sign_witness_attestation,
    verify_witness_attestation,
)

from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from scripts.spare_parts_provider_authority_store import (
    AuthorityStoreCompare,
    AuthorityStoreEntry,
    AuthorityStoreGet,
    AuthorityStoreOutcomeUnknownError,
    AuthorityStorePut,
    CoordinatorAuthorityStore,
)

_ZERO_ROOT = "0" * 64
_ROOT_RE = re.compile(r"[0-9a-f]{64}\Z")
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_NAMESPACE_RE = re.compile(
    r"/cnc/migration/isolated/[A-Za-z0-9][A-Za-z0-9._-]{0,63}/\Z"
)
_EVENT_DOMAIN = b"cnc-provider-grant-floor-event-v1\x00"
_PROTOCOL_VERSION = 1


class ProviderGrantFloorWitnessError(RuntimeError):
    """Base class for the durable Witness reference protocol."""


class ProviderGrantFloorWitnessConflict(ProviderGrantFloorWitnessError):
    """A namespace head, intent or lifecycle CAS did not match."""


class ProviderGrantFloorWitnessCorruption(ProviderGrantFloorWitnessError):
    """Persisted Witness rows or reconciliation evidence are inconsistent."""


class ProviderGrantFloorWitnessOutcomeUnknown(ProviderGrantFloorWitnessError):
    """A durable Witness mutation committed but its caller did not receive a response."""


def _canonical(value: Mapping[str, Any]) -> bytes:
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ProviderGrantFloorWitnessError("Witness values must be canonical JSON objects") from exc


def _digest(value: str, field: str) -> str:
    if not isinstance(value, str) or not _ROOT_RE.fullmatch(value):
        raise ProviderGrantFloorWitnessError(f"{field} must be a lowercase SHA-256 digest")
    return value


def _namespace(value: str) -> str:
    if not isinstance(value, str) or not _NAMESPACE_RE.fullmatch(value):
        raise ProviderGrantFloorWitnessError(
            "Witness namespace must be /cnc/migration/isolated/{single-id}/"
        )
    return value


def _identity(value: str | None, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise ProviderGrantFloorWitnessError(f"{field} identity is invalid")
    return value


def _event_root(previous_root: str, event_json: str) -> str:
    return hashlib.sha256(
        _EVENT_DOMAIN + bytes.fromhex(previous_root) + event_json.encode("utf-8")
    ).hexdigest()


@dataclass(frozen=True)
class ProviderGrantFloorWitnessIntent:
    namespace_id: str
    intent_id: str
    previous_sequence: int
    previous_root_sha256: str
    next_sequence: int
    next_root_sha256: str
    operation_id: str | None
    command_digest_sha256: str | None
    event_json: str
    protocol_version: int = _PROTOCOL_VERSION

    def __post_init__(self) -> None:
        _namespace(self.namespace_id)
        _identity(self.intent_id, "intent_id")
        _identity(self.operation_id, "operation_id")
        if not isinstance(self.previous_sequence, int) or isinstance(self.previous_sequence, bool) or self.previous_sequence < 0:
            raise ProviderGrantFloorWitnessError("previous_sequence must be a non-negative integer")
        if self.next_sequence != self.previous_sequence + 1:
            raise ProviderGrantFloorWitnessError("Witness intent must advance exactly one event sequence")
        _digest(self.previous_root_sha256, "previous_root_sha256")
        _digest(self.next_root_sha256, "next_root_sha256")
        if self.command_digest_sha256 is not None:
            _digest(self.command_digest_sha256, "command_digest_sha256")
        if self.protocol_version != _PROTOCOL_VERSION:
            raise ProviderGrantFloorWitnessError("unsupported Witness protocol version")
        if not isinstance(self.event_json, str):
            raise ProviderGrantFloorWitnessError("event_json must be canonical UTF-8 JSON text")
        try:
            event = json.loads(self.event_json)
        except (json.JSONDecodeError, TypeError) as exc:
            raise ProviderGrantFloorWitnessError("Witness event JSON is invalid") from exc
        if not isinstance(event, dict) or _canonical(event).decode("utf-8") != self.event_json:
            raise ProviderGrantFloorWitnessError("Witness event JSON is not canonical")
        if event.get("sequence") != self.next_sequence:
            raise ProviderGrantFloorWitnessError("Witness event sequence does not match intent")
        if event.get("previous_root_sha256") != self.previous_root_sha256:
            raise ProviderGrantFloorWitnessError("Witness event previous root does not match intent")
        if _event_root(self.previous_root_sha256, self.event_json) != self.next_root_sha256:
            raise ProviderGrantFloorWitnessError("Witness next root does not match canonical event")

    @property
    def event_sha256(self) -> str:
        return hashlib.sha256(self.event_json.encode("utf-8")).hexdigest()

    @property
    def intent_sha256(self) -> str:
        return hashlib.sha256(_canonical(self.to_dict())).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "namespace_id": self.namespace_id,
            "intent_id": self.intent_id,
            "previous_sequence": self.previous_sequence,
            "previous_root_sha256": self.previous_root_sha256,
            "next_sequence": self.next_sequence,
            "next_root_sha256": self.next_root_sha256,
            "operation_id": self.operation_id,
            "command_digest_sha256": self.command_digest_sha256,
            "event_sha256": self.event_sha256,
            "protocol_version": self.protocol_version,
        }

    def immutable_dict(self) -> dict[str, Any]:
        value = self.to_dict()
        value["event_json"] = self.event_json
        return value


@dataclass(frozen=True)
class ProviderGrantFloorWitnessHead:
    namespace_id: str
    head_sequence: int
    head_root_sha256: str
    pending_intent_id: str | None
    revision: int


@dataclass(frozen=True)
class ProviderGrantFloorWitnessIntentRecord:
    intent: ProviderGrantFloorWitnessIntent
    status: str
    abort_proof_kind: str | None
    abort_proof_sha256: str | None
    finalize_proof_sha256: str | None
    created_at_unix: float
    updated_at_unix: float
    revision: int


@dataclass(frozen=True)
class EtcdWitnessAbortProof:
    namespace_id: str
    intent_id: str
    kind: str
    previous_sequence: int
    previous_root_sha256: str
    etcd_revision: int
    evidence_sha256: str

    def __post_init__(self) -> None:
        _namespace(self.namespace_id)
        _identity(self.intent_id, "intent_id")
        if self.kind not in {"ETCD_PREPARE_COMPARE_FAILED", "ETCD_ABORT_TXN_CONFIRMED"}:
            raise ProviderGrantFloorWitnessError("unsupported Etcd abort proof kind")
        if not isinstance(self.previous_sequence, int) or self.previous_sequence < 0:
            raise ProviderGrantFloorWitnessError("abort proof previous_sequence is invalid")
        _digest(self.previous_root_sha256, "abort proof previous root")
        if not isinstance(self.etcd_revision, int) or self.etcd_revision < 0:
            raise ProviderGrantFloorWitnessError("abort proof Etcd revision is invalid")
        _digest(self.evidence_sha256, "abort proof evidence")


@dataclass(frozen=True)
class EtcdWitnessFinalizeProof:
    namespace_id: str
    intent_id: str
    next_sequence: int
    next_root_sha256: str
    etcd_revision: int
    evidence_sha256: str

    def __post_init__(self) -> None:
        _namespace(self.namespace_id)
        _identity(self.intent_id, "intent_id")
        if not isinstance(self.next_sequence, int) or self.next_sequence < 1:
            raise ProviderGrantFloorWitnessError("finalize proof sequence is invalid")
        _digest(self.next_root_sha256, "finalize proof root")
        if not isinstance(self.etcd_revision, int) or self.etcd_revision < 0:
            raise ProviderGrantFloorWitnessError("finalize proof Etcd revision is invalid")
        _digest(self.evidence_sha256, "finalize proof evidence")


class SQLiteProviderGrantFloorWitnessAuthority:
    """Single-file durable Witness authority with one pending intent per namespace.

    Use a separate file from the Etcd host's data directory. The implementation
    uses SQLite WAL + synchronous=FULL, but same-host/file rollback remains out
    of scope and must not be described as production external anti-rollback.
    """

    def __init__(
        self,
        database_path: str | Path,
        *,
        busy_timeout_seconds: float = 5.0,
        after_commit_hook: Callable[[str], None] | None = None,
        witness_id: str | None = None,
        attestation_key_id: str | None = None,
        attestation_signing_key: Ed25519PrivateKey | bytes | None = None,
    ) -> None:
        if not isinstance(database_path, (str, Path)) or not str(database_path).strip():
            raise ProviderGrantFloorWitnessError("Witness database path is required")
        if str(database_path) == ":memory:":
            raise ProviderGrantFloorWitnessError("Witness database must be a separate persistent file")
        if (
            not isinstance(busy_timeout_seconds, (int, float))
            or isinstance(busy_timeout_seconds, bool)
            or busy_timeout_seconds <= 0
        ):
            raise ProviderGrantFloorWitnessError("busy_timeout_seconds must be positive")
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.busy_timeout_seconds = float(busy_timeout_seconds)
        self.after_commit_hook = after_commit_hook
        provided = (witness_id is not None, attestation_key_id is not None, attestation_signing_key is not None)
        if any(provided) and not all(provided):
            raise ProviderGrantFloorWitnessError(
                "witness_id, attestation_key_id and attestation_signing_key must be supplied together"
            )
        self.witness_id = None
        self.attestation_key_id = None
        self._attestation_signer = None
        self.attestation_public_key_sha256 = None
        if all(provided):
            self.witness_id = _identity(witness_id, "witness_id")
            self.attestation_key_id = attestation_key_id
            if isinstance(attestation_signing_key, bytes):
                if len(attestation_signing_key) != 32:
                    raise ProviderGrantFloorWitnessError("Witness Ed25519 private key must be 32 raw bytes")
                self._attestation_signer = Ed25519PrivateKey.from_private_bytes(attestation_signing_key)
            elif isinstance(attestation_signing_key, Ed25519PrivateKey):
                self._attestation_signer = attestation_signing_key
            else:
                raise ProviderGrantFloorWitnessError("attestation_signing_key must be an Ed25519 private key")
            public_key = self._attestation_signer.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw
            )
            self.attestation_public_key_sha256 = hashlib.sha256(public_key).hexdigest()
            if not isinstance(self.attestation_key_id, str) or not self.attestation_key_id:
                raise ProviderGrantFloorWitnessError("attestation_key_id is required")
        self._initialize()
        if self._attestation_signer is not None:
            self._bind_attestation_signer_identity()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            str(self.path), timeout=self.busy_timeout_seconds, isolation_level=None
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute(f"PRAGMA busy_timeout={int(self.busy_timeout_seconds * 1000)}")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS witness_namespaces (
                    namespace_id TEXT PRIMARY KEY,
                    head_sequence INTEGER NOT NULL CHECK(head_sequence >= 0),
                    head_root_sha256 TEXT NOT NULL,
                    pending_intent_id TEXT,
                    revision INTEGER NOT NULL CHECK(revision >= 0),
                    created_at_unix REAL NOT NULL,
                    updated_at_unix REAL NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS witness_intents (
                    namespace_id TEXT NOT NULL,
                    intent_id TEXT NOT NULL,
                    intent_json TEXT NOT NULL,
                    event_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('PREPARED','COMMITTED','ABORTED','FINALIZED')),
                    abort_proof_kind TEXT,
                    abort_proof_sha256 TEXT,
                    finalize_proof_sha256 TEXT,
                    created_at_unix REAL NOT NULL,
                    updated_at_unix REAL NOT NULL,
                    revision INTEGER NOT NULL CHECK(revision >= 1),
                    PRIMARY KEY(namespace_id, intent_id),
                    FOREIGN KEY(namespace_id) REFERENCES witness_namespaces(namespace_id)
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_witness_intents_status ON witness_intents(namespace_id, status)"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS witness_signer_identity (
                    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                    witness_id TEXT NOT NULL,
                    key_id TEXT NOT NULL,
                    public_key_sha256 TEXT NOT NULL,
                    trust_revision INTEGER NOT NULL CHECK(trust_revision >= 1)
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS witness_attestations (
                    namespace_id TEXT NOT NULL,
                    intent_id TEXT NOT NULL,
                    phase TEXT NOT NULL CHECK(phase IN ('PREPARED','COMMITTED','ABORTED','FINALIZED')),
                    witness_revision INTEGER NOT NULL CHECK(witness_revision >= 1),
                    envelope_json TEXT NOT NULL,
                    envelope_sha256 TEXT NOT NULL,
                    created_at_unix REAL NOT NULL,
                    PRIMARY KEY(namespace_id, intent_id, phase),
                    UNIQUE(namespace_id, witness_revision),
                    FOREIGN KEY(namespace_id, intent_id)
                        REFERENCES witness_intents(namespace_id, intent_id)
                )
                """
            )
            connection.execute(
                """
                CREATE TRIGGER IF NOT EXISTS witness_attestations_no_update
                BEFORE UPDATE ON witness_attestations
                BEGIN
                    SELECT RAISE(ABORT, 'Witness attestation records are append-only');
                END
                """
            )
            connection.execute(
                """
                CREATE TRIGGER IF NOT EXISTS witness_attestations_no_delete
                BEFORE DELETE ON witness_attestations
                BEGIN
                    SELECT RAISE(ABORT, 'Witness attestation records are append-only');
                END
                """
            )
            connection.execute(
                """
                CREATE TRIGGER IF NOT EXISTS witness_signer_identity_no_update
                BEFORE UPDATE ON witness_signer_identity
                BEGIN
                    SELECT RAISE(ABORT, 'Witness signer identity is pinned');
                END
                """
            )
            connection.execute(
                """
                CREATE TRIGGER IF NOT EXISTS witness_signer_identity_no_delete
                BEFORE DELETE ON witness_signer_identity
                BEGIN
                    SELECT RAISE(ABORT, 'Witness signer identity is pinned');
                END
                """
            )

    def _after_commit(self, operation: str) -> None:
        if self.after_commit_hook is None:
            return
        try:
            self.after_commit_hook(operation)
        except Exception as exc:
            raise ProviderGrantFloorWitnessOutcomeUnknown(
                f"Witness {operation} committed but response was lost; reconcile by exact intent read-back"
            ) from exc

    def bootstrap_namespace(self, namespace_id: str) -> ProviderGrantFloorWitnessHead:
        namespace_id = _namespace(namespace_id)
        now = time.time()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT 1 FROM witness_namespaces WHERE namespace_id=?", (namespace_id,)
            ).fetchone()
            if existing is not None:
                raise ProviderGrantFloorWitnessConflict(
                    "Witness namespace already exists; automatic rebootstrap/adoption is forbidden"
                )
            connection.execute(
                """
                INSERT INTO witness_namespaces
                (namespace_id, head_sequence, head_root_sha256, pending_intent_id,
                 revision, created_at_unix, updated_at_unix)
                VALUES (?, 0, ?, NULL, 0, ?, ?)
                """,
                (namespace_id, _ZERO_ROOT, now, now),
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        self._after_commit("BOOTSTRAP")
        return self.get_head(namespace_id)

    def get_head(self, namespace_id: str) -> ProviderGrantFloorWitnessHead:
        namespace_id = _namespace(namespace_id)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM witness_namespaces WHERE namespace_id=?", (namespace_id,)
            ).fetchone()
        if row is None:
            raise ProviderGrantFloorWitnessConflict("Witness namespace is not bootstrapped")
        _digest(row["head_root_sha256"], "persisted Witness head root")
        return ProviderGrantFloorWitnessHead(
            namespace_id=row["namespace_id"],
            head_sequence=int(row["head_sequence"]),
            head_root_sha256=row["head_root_sha256"],
            pending_intent_id=row["pending_intent_id"],
            revision=int(row["revision"]),
        )

    @property
    def attestation_signer_enabled(self) -> bool:
        return self._attestation_signer is not None

    @property
    def attestation_signer_identity(self) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT witness_id, key_id, public_key_sha256, trust_revision "
                "FROM witness_signer_identity WHERE singleton=1"
            ).fetchone()
        if row is None:
            return None
        return {
            "witness_id": row["witness_id"],
            "key_id": row["key_id"],
            "public_key_sha256": row["public_key_sha256"],
            "trust_revision": int(row["trust_revision"]),
        }

    def _bind_attestation_signer_identity(self) -> None:
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT witness_id, key_id, public_key_sha256, trust_revision "
                "FROM witness_signer_identity WHERE singleton=1"
            ).fetchone()
            expected = (
                self.witness_id, self.attestation_key_id,
                self.attestation_public_key_sha256, 1,
            )
            if row is None:
                existing = int(connection.execute(
                    "SELECT COUNT(*) FROM witness_attestations"
                ).fetchone()[0])
                if existing:
                    raise ProviderGrantFloorWitnessCorruption(
                        "signed Witness history has no pinned signer identity; automatic adoption is forbidden"
                    )
                connection.execute(
                    "INSERT INTO witness_signer_identity "
                    "(singleton, witness_id, key_id, public_key_sha256, trust_revision) "
                    "VALUES (1, ?, ?, ?, 1)",
                    expected[:3],
                )
            else:
                actual = (
                    row["witness_id"], row["key_id"], row["public_key_sha256"],
                    int(row["trust_revision"]),
                )
                if actual != expected:
                    raise ProviderGrantFloorWitnessConflict(
                        "Witness signer identity is already pinned and cannot be silently replaced"
                    )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _persist_attestation(
        self, connection: sqlite3.Connection,
        intent: ProviderGrantFloorWitnessIntent, phase: str,
    ) -> None:
        if self._attestation_signer is None:
            return
        head = connection.execute(
            "SELECT head_sequence, head_root_sha256, pending_intent_id, revision "
            "FROM witness_namespaces WHERE namespace_id=?",
            (intent.namespace_id,),
        ).fetchone()
        if head is None:
            raise ProviderGrantFloorWitnessCorruption(
                "cannot attest a transition whose Witness namespace disappeared"
            )
        claims = {
            "witness_id": self.witness_id,
            "namespace_id": intent.namespace_id,
            "intent_id": intent.intent_id,
            "intent_sha256": intent.intent_sha256,
            "phase": phase,
            "previous_sequence": intent.previous_sequence,
            "previous_root_sha256": intent.previous_root_sha256,
            "next_sequence": intent.next_sequence,
            "next_root_sha256": intent.next_root_sha256,
            "operation_id": intent.operation_id,
            "command_digest_sha256": intent.command_digest_sha256,
            "event_sha256": intent.event_sha256,
            "witness_revision": int(head["revision"]),
            "head_sequence": int(head["head_sequence"]),
            "head_root_sha256": head["head_root_sha256"],
            "pending_intent_id": head["pending_intent_id"],
        }
        try:
            envelope = sign_witness_attestation(
                claims, key_id=self.attestation_key_id,
                private_key=self._attestation_signer,
            )
            canonical = canonical_witness_attestation_json(envelope)
        except WitnessAttestationError as exc:
            raise ProviderGrantFloorWitnessError(
                "Witness state transition could not be signed; transaction must roll back"
            ) from exc
        connection.execute(
            """
            INSERT INTO witness_attestations
            (namespace_id, intent_id, phase, witness_revision, envelope_json,
             envelope_sha256, created_at_unix)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                intent.namespace_id, intent.intent_id, phase, int(head["revision"]),
                canonical.decode("utf-8"), hashlib.sha256(canonical).hexdigest(), time.time(),
            ),
        )

    def get_attestation(
        self, namespace_id: str, intent_id: str, phase: str,
    ) -> dict[str, Any] | None:
        namespace_id = _namespace(namespace_id)
        _identity(intent_id, "intent_id")
        if phase not in {"PREPARED", "COMMITTED", "ABORTED", "FINALIZED"}:
            raise ProviderGrantFloorWitnessError("unsupported Witness attestation phase")
        with self._connect() as connection:
            row = connection.execute(
                "SELECT envelope_json, envelope_sha256 FROM witness_attestations "
                "WHERE namespace_id=? AND intent_id=? AND phase=?",
                (namespace_id, intent_id, phase),
            ).fetchone()
        if row is None:
            return None
        try:
            encoded = row["envelope_json"].encode("utf-8")
            if hashlib.sha256(encoded).hexdigest() != row["envelope_sha256"]:
                raise ProviderGrantFloorWitnessCorruption(
                    "persisted Witness attestation digest does not match its envelope"
                )
            envelope = json.loads(encoded.decode("utf-8"))
            if canonical_witness_attestation_json(envelope) != encoded:
                raise ProviderGrantFloorWitnessCorruption(
                    "persisted Witness attestation envelope is not canonical"
                )
            return parse_witness_attestation_envelope(envelope)
        except ProviderGrantFloorWitnessCorruption:
            raise
        except Exception as exc:
            raise ProviderGrantFloorWitnessCorruption(
                "persisted Witness attestation envelope is invalid"
            ) from exc

    def list_attestations(
        self, namespace_id: str, intent_id: str | None = None,
    ) -> list[dict[str, Any]]:
        namespace_id = _namespace(namespace_id)
        if intent_id is not None:
            _identity(intent_id, "intent_id")
        with self._connect() as connection:
            if intent_id is None:
                rows = connection.execute(
                    "SELECT intent_id, phase, witness_revision FROM witness_attestations "
                    "WHERE namespace_id=? ORDER BY witness_revision",
                    (namespace_id,),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT intent_id, phase, witness_revision FROM witness_attestations "
                    "WHERE namespace_id=? AND intent_id=? ORDER BY witness_revision",
                    (namespace_id, intent_id),
                ).fetchall()
        result = []
        for row in rows:
            envelope = self.get_attestation(namespace_id, row["intent_id"], row["phase"])
            result.append({
                "intent_id": row["intent_id"], "phase": row["phase"],
                "witness_revision": int(row["witness_revision"]), "envelope": envelope,
            })
        return result

    @staticmethod
    def _decode_intent_record(row: sqlite3.Row) -> ProviderGrantFloorWitnessIntentRecord:
        try:
            stored = json.loads(row["intent_json"])
            immutable = dict(stored)
            event_json = row["event_json"]
            immutable["event_json"] = event_json
            intent = ProviderGrantFloorWitnessIntent(
                namespace_id=immutable["namespace_id"],
                intent_id=immutable["intent_id"],
                previous_sequence=immutable["previous_sequence"],
                previous_root_sha256=immutable["previous_root_sha256"],
                next_sequence=immutable["next_sequence"],
                next_root_sha256=immutable["next_root_sha256"],
                operation_id=immutable["operation_id"],
                command_digest_sha256=immutable["command_digest_sha256"],
                event_json=immutable["event_json"],
                protocol_version=immutable["protocol_version"],
            )
        except Exception as exc:
            raise ProviderGrantFloorWitnessCorruption("persisted Witness intent is invalid") from exc
        if _canonical(intent.to_dict()).decode("utf-8") != row["intent_json"]:
            raise ProviderGrantFloorWitnessCorruption("persisted Witness intent is not canonical")
        return ProviderGrantFloorWitnessIntentRecord(
            intent=intent,
            status=row["status"],
            abort_proof_kind=row["abort_proof_kind"],
            abort_proof_sha256=row["abort_proof_sha256"],
            finalize_proof_sha256=row["finalize_proof_sha256"],
            created_at_unix=float(row["created_at_unix"]),
            updated_at_unix=float(row["updated_at_unix"]),
            revision=int(row["revision"]),
        )

    def get_intent(
        self, namespace_id: str, intent_id: str
    ) -> ProviderGrantFloorWitnessIntentRecord | None:
        namespace_id = _namespace(namespace_id)
        _identity(intent_id, "intent_id")
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM witness_intents WHERE namespace_id=? AND intent_id=?",
                (namespace_id, intent_id),
            ).fetchone()
        return None if row is None else self._decode_intent_record(row)

    @staticmethod
    def _same_intent(left: ProviderGrantFloorWitnessIntent, right: ProviderGrantFloorWitnessIntent) -> bool:
        return left.immutable_dict() == right.immutable_dict()

    def prepare(
        self, intent: ProviderGrantFloorWitnessIntent
    ) -> ProviderGrantFloorWitnessIntentRecord:
        if not isinstance(intent, ProviderGrantFloorWitnessIntent):
            raise ProviderGrantFloorWitnessError("prepare requires a validated immutable Witness intent")
        now = time.time()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            head = connection.execute(
                "SELECT * FROM witness_namespaces WHERE namespace_id=?",
                (intent.namespace_id,),
            ).fetchone()
            if head is None:
                raise ProviderGrantFloorWitnessConflict("Witness namespace is not bootstrapped")
            existing = connection.execute(
                "SELECT * FROM witness_intents WHERE namespace_id=? AND intent_id=?",
                (intent.namespace_id, intent.intent_id),
            ).fetchone()
            if existing is not None:
                record = self._decode_intent_record(existing)
                if not self._same_intent(record.intent, intent):
                    raise ProviderGrantFloorWitnessConflict(
                        "intent ID is already bound to different immutable contents"
                    )
                if record.status == "ABORTED":
                    raise ProviderGrantFloorWitnessConflict(
                        "ABORTED intent ID cannot be reused"
                    )
                connection.commit()
                return record
            if head["pending_intent_id"] is not None:
                raise ProviderGrantFloorWitnessConflict(
                    "namespace already has a pending Witness intent"
                )
            if (
                int(head["head_sequence"]) != intent.previous_sequence
                or head["head_root_sha256"] != intent.previous_root_sha256
            ):
                raise ProviderGrantFloorWitnessConflict(
                    "Witness PREPARE previous head does not match the durable Witness head"
                )
            connection.execute(
                """
                INSERT INTO witness_intents
                (namespace_id, intent_id, intent_json, event_json, status,
                 abort_proof_kind, abort_proof_sha256, finalize_proof_sha256,
                 created_at_unix, updated_at_unix, revision)
                VALUES (?, ?, ?, ?, 'PREPARED', NULL, NULL, NULL, ?, ?, 1)
                """,
                (
                    intent.namespace_id, intent.intent_id,
                    _canonical(intent.to_dict()).decode("utf-8"),
                    intent.event_json, now, now,
                ),
            )
            connection.execute(
                """
                UPDATE witness_namespaces
                SET pending_intent_id=?, revision=revision+1, updated_at_unix=?
                WHERE namespace_id=? AND pending_intent_id IS NULL
                  AND head_sequence=? AND head_root_sha256=?
                """,
                (
                    intent.intent_id, now, intent.namespace_id,
                    intent.previous_sequence, intent.previous_root_sha256,
                ),
            )
            if connection.execute("SELECT changes()").fetchone()[0] != 1:
                raise ProviderGrantFloorWitnessConflict(
                    "Witness head CAS lost during PREPARE"
                )
            self._persist_attestation(connection, intent, "PREPARED")
            row = connection.execute(
                "SELECT * FROM witness_intents WHERE namespace_id=? AND intent_id=?",
                (intent.namespace_id, intent.intent_id),
            ).fetchone()
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        self._after_commit("PREPARE")
        return self._decode_intent_record(row)

    def commit(self, namespace_id: str, intent_id: str) -> ProviderGrantFloorWitnessIntentRecord:
        namespace_id = _namespace(namespace_id)
        _identity(intent_id, "intent_id")
        now = time.time()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM witness_intents WHERE namespace_id=? AND intent_id=?",
                (namespace_id, intent_id),
            ).fetchone()
            if row is None:
                raise ProviderGrantFloorWitnessConflict("unknown Witness intent")
            record = self._decode_intent_record(row)
            if record.status in {"COMMITTED", "FINALIZED"}:
                connection.commit()
                return record
            if record.status != "PREPARED":
                raise ProviderGrantFloorWitnessConflict("only PREPARED intent can COMMIT")
            head = connection.execute(
                "SELECT * FROM witness_namespaces WHERE namespace_id=?", (namespace_id,)
            ).fetchone()
            if (
                head["pending_intent_id"] != intent_id
                or int(head["head_sequence"]) != record.intent.previous_sequence
                or head["head_root_sha256"] != record.intent.previous_root_sha256
            ):
                raise ProviderGrantFloorWitnessCorruption(
                    "Witness PREPARED intent no longer owns the previous namespace head"
                )
            connection.execute(
                """
                UPDATE witness_namespaces
                SET head_sequence=?, head_root_sha256=?, revision=revision+1, updated_at_unix=?
                WHERE namespace_id=? AND pending_intent_id=?
                  AND head_sequence=? AND head_root_sha256=?
                """,
                (
                    record.intent.next_sequence, record.intent.next_root_sha256,
                    now, namespace_id, intent_id, record.intent.previous_sequence,
                    record.intent.previous_root_sha256,
                ),
            )
            if connection.execute("SELECT changes()").fetchone()[0] != 1:
                raise ProviderGrantFloorWitnessConflict("Witness COMMIT head CAS lost")
            connection.execute(
                """
                UPDATE witness_intents SET status='COMMITTED', revision=revision+1,
                    updated_at_unix=?
                WHERE namespace_id=? AND intent_id=? AND status='PREPARED'
                """,
                (now, namespace_id, intent_id),
            )
            self._persist_attestation(connection, record.intent, "COMMITTED")
            row = connection.execute(
                "SELECT * FROM witness_intents WHERE namespace_id=? AND intent_id=?",
                (namespace_id, intent_id),
            ).fetchone()
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        self._after_commit("COMMIT")
        return self._decode_intent_record(row)

    def abort(
        self,
        namespace_id: str,
        intent_id: str,
        proof: EtcdWitnessAbortProof,
    ) -> ProviderGrantFloorWitnessIntentRecord:
        namespace_id = _namespace(namespace_id)
        _identity(intent_id, "intent_id")
        if not isinstance(proof, EtcdWitnessAbortProof):
            raise ProviderGrantFloorWitnessError("ABORT requires explicit Etcd abort proof")
        if proof.namespace_id != namespace_id or proof.intent_id != intent_id:
            raise ProviderGrantFloorWitnessConflict("Etcd abort proof identity mismatch")
        now = time.time()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM witness_intents WHERE namespace_id=? AND intent_id=?",
                (namespace_id, intent_id),
            ).fetchone()
            if row is None:
                raise ProviderGrantFloorWitnessConflict("unknown Witness intent")
            record = self._decode_intent_record(row)
            if record.status == "ABORTED":
                if (
                    record.abort_proof_kind == proof.kind
                    and record.abort_proof_sha256 == proof.evidence_sha256
                ):
                    connection.commit()
                    return record
                raise ProviderGrantFloorWitnessConflict("ABORTED intent proof cannot be replaced")
            if record.status != "PREPARED":
                raise ProviderGrantFloorWitnessConflict(
                    "COMMITTED/FINALIZED Witness intent can never be ABORTED"
                )
            if (
                proof.previous_sequence != record.intent.previous_sequence
                or proof.previous_root_sha256 != record.intent.previous_root_sha256
            ):
                raise ProviderGrantFloorWitnessConflict("Etcd abort proof previous head mismatch")
            head = connection.execute(
                "SELECT * FROM witness_namespaces WHERE namespace_id=?", (namespace_id,)
            ).fetchone()
            if (
                head["pending_intent_id"] != intent_id
                or int(head["head_sequence"]) != record.intent.previous_sequence
                or head["head_root_sha256"] != record.intent.previous_root_sha256
            ):
                raise ProviderGrantFloorWitnessCorruption(
                    "Witness ABORT cannot roll back an already advanced namespace head"
                )
            connection.execute(
                """
                UPDATE witness_namespaces SET pending_intent_id=NULL,
                    revision=revision+1, updated_at_unix=?
                WHERE namespace_id=? AND pending_intent_id=?
                  AND head_sequence=? AND head_root_sha256=?
                """,
                (
                    now, namespace_id, intent_id, record.intent.previous_sequence,
                    record.intent.previous_root_sha256,
                ),
            )
            if connection.execute("SELECT changes()").fetchone()[0] != 1:
                raise ProviderGrantFloorWitnessConflict("Witness ABORT head CAS lost")
            connection.execute(
                """
                UPDATE witness_intents SET status='ABORTED',
                    abort_proof_kind=?, abort_proof_sha256=?, revision=revision+1,
                    updated_at_unix=?
                WHERE namespace_id=? AND intent_id=? AND status='PREPARED'
                """,
                (
                    proof.kind, proof.evidence_sha256, now, namespace_id, intent_id,
                ),
            )
            self._persist_attestation(connection, record.intent, "ABORTED")
            row = connection.execute(
                "SELECT * FROM witness_intents WHERE namespace_id=? AND intent_id=?",
                (namespace_id, intent_id),
            ).fetchone()
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        self._after_commit("ABORT")
        return self._decode_intent_record(row)

    def finalize(
        self,
        namespace_id: str,
        intent_id: str,
        proof: EtcdWitnessFinalizeProof,
    ) -> ProviderGrantFloorWitnessIntentRecord:
        namespace_id = _namespace(namespace_id)
        _identity(intent_id, "intent_id")
        if not isinstance(proof, EtcdWitnessFinalizeProof):
            raise ProviderGrantFloorWitnessError("FINALIZE requires exact Etcd finalization proof")
        if proof.namespace_id != namespace_id or proof.intent_id != intent_id:
            raise ProviderGrantFloorWitnessConflict("Etcd finalize proof identity mismatch")
        now = time.time()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM witness_intents WHERE namespace_id=? AND intent_id=?",
                (namespace_id, intent_id),
            ).fetchone()
            if row is None:
                raise ProviderGrantFloorWitnessConflict("unknown Witness intent")
            record = self._decode_intent_record(row)
            if record.status == "FINALIZED":
                if record.finalize_proof_sha256 == proof.evidence_sha256:
                    connection.commit()
                    return record
                raise ProviderGrantFloorWitnessConflict("FINALIZED proof cannot be replaced")
            if record.status != "COMMITTED":
                raise ProviderGrantFloorWitnessConflict("only COMMITTED Witness intent can finalize")
            if (
                proof.next_sequence != record.intent.next_sequence
                or proof.next_root_sha256 != record.intent.next_root_sha256
            ):
                raise ProviderGrantFloorWitnessConflict("Etcd finalize proof head mismatch")
            head = connection.execute(
                "SELECT * FROM witness_namespaces WHERE namespace_id=?", (namespace_id,)
            ).fetchone()
            if (
                head["pending_intent_id"] != intent_id
                or int(head["head_sequence"]) != record.intent.next_sequence
                or head["head_root_sha256"] != record.intent.next_root_sha256
            ):
                raise ProviderGrantFloorWitnessCorruption(
                    "Witness FINALIZE requires committed head and matching pending intent"
                )
            connection.execute(
                """
                UPDATE witness_namespaces SET pending_intent_id=NULL,
                    revision=revision+1, updated_at_unix=?
                WHERE namespace_id=? AND pending_intent_id=?
                  AND head_sequence=? AND head_root_sha256=?
                """,
                (
                    now, namespace_id, intent_id, record.intent.next_sequence,
                    record.intent.next_root_sha256,
                ),
            )
            if connection.execute("SELECT changes()").fetchone()[0] != 1:
                raise ProviderGrantFloorWitnessConflict("Witness FINALIZE head CAS lost")
            connection.execute(
                """
                UPDATE witness_intents SET status='FINALIZED',
                    finalize_proof_sha256=?, revision=revision+1, updated_at_unix=?
                WHERE namespace_id=? AND intent_id=? AND status='COMMITTED'
                """,
                (proof.evidence_sha256, now, namespace_id, intent_id),
            )
            self._persist_attestation(connection, record.intent, "FINALIZED")
            row = connection.execute(
                "SELECT * FROM witness_intents WHERE namespace_id=? AND intent_id=?",
                (namespace_id, intent_id),
            ).fetchone()
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        self._after_commit("FINALIZE")
        return self._decode_intent_record(row)

    def list_intents(
        self, namespace_id: str, *, status: str | None = None
    ) -> tuple[ProviderGrantFloorWitnessIntentRecord, ...]:
        namespace_id = _namespace(namespace_id)
        if status is not None and status not in {"PREPARED", "COMMITTED", "ABORTED", "FINALIZED"}:
            raise ProviderGrantFloorWitnessError("Witness intent status filter is invalid")
        query = "SELECT * FROM witness_intents WHERE namespace_id=?"
        parameters: tuple[Any, ...] = (namespace_id,)
        if status is not None:
            query += " AND status=?"
            parameters += (status,)
        query += " ORDER BY created_at_unix, intent_id"
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return tuple(self._decode_intent_record(row) for row in rows)


class EtcdProviderGrantFloorWitnessProtocol:
    """Coordinates the strict Witness PREPARE/Etcd PREPARE+COMMIT/Witness
    COMMIT/Etcd FINALIZE protocol for a single Etcd-native Floor namespace.
    """

    def __init__(
        self,
        store: CoordinatorAuthorityStore,
        witness: SQLiteProviderGrantFloorWitnessAuthority,
        *,
        namespace_id: str,
        prefix: bytes,
        meta_key: bytes,
        max_transaction_operations: int = 24,
        max_transaction_bytes: int = 192 * 1024,
        attestation_trust_key: Any | None = None,
        require_signed_attestations: bool = False,
    ) -> None:
        self.store = store
        self.witness = witness
        self.namespace_id = _namespace(namespace_id)
        self.prefix = prefix
        self.meta_key = meta_key
        self.max_transaction_operations = max_transaction_operations
        self.max_transaction_bytes = max_transaction_bytes
        self.attestation_trust_key = attestation_trust_key
        self.require_signed_attestations = bool(require_signed_attestations)
        if self.require_signed_attestations and self.attestation_trust_key is None:
            raise ProviderGrantFloorWitnessError(
                "signed Witness mode requires an out-of-band attestation trust key"
            )

    def _decode_meta(self, entry: AuthorityStoreEntry | None) -> tuple[dict[str, Any], AuthorityStoreEntry]:
        if entry is None:
            raise ProviderGrantFloorWitnessCorruption("Etcd Floor meta key is missing")
        try:
            value = json.loads(entry.value.decode("utf-8"))
        except Exception as exc:
            raise ProviderGrantFloorWitnessCorruption("Etcd Floor meta is invalid JSON") from exc
        if not isinstance(value, dict) or _canonical(value) != entry.value:
            raise ProviderGrantFloorWitnessCorruption("Etcd Floor meta is not canonical")
        if value.get("namespace_id") != self.namespace_id:
            raise ProviderGrantFloorWitnessCorruption("Etcd Floor meta namespace identity mismatch")
        return value, entry

    def _read_meta(self) -> tuple[dict[str, Any], AuthorityStoreEntry]:
        entry, _ = self.store.linearizable_get(self.meta_key)
        return self._decode_meta(entry)

    @staticmethod
    def _descriptor(intent: ProviderGrantFloorWitnessIntent) -> dict[str, Any]:
        return {
            "intent_id": intent.intent_id,
            "intent_sha256": intent.intent_sha256,
            "previous_sequence": intent.previous_sequence,
            "previous_root_sha256": intent.previous_root_sha256,
            "next_sequence": intent.next_sequence,
            "next_root_sha256": intent.next_root_sha256,
            "operation_id": intent.operation_id,
            "command_digest_sha256": intent.command_digest_sha256,
            "event_sha256": intent.event_sha256,
            "protocol_version": intent.protocol_version,
        }

    @staticmethod
    def _proof_digest(record: Mapping[str, Any]) -> str:
        return hashlib.sha256(_canonical(record)).hexdigest()

    @staticmethod
    def _intent_equal(left: ProviderGrantFloorWitnessIntent, right: ProviderGrantFloorWitnessIntent) -> bool:
        return left.immutable_dict() == right.immutable_dict()

    def _verify_witness_attestation(
        self, intent: ProviderGrantFloorWitnessIntent, phase: str,
    ):
        if not self.require_signed_attestations:
            return None
        envelope = self.witness.get_attestation(self.namespace_id, intent.intent_id, phase)
        if envelope is None:
            raise ProviderGrantFloorWitnessCorruption(
                f"required signed Witness {phase} attestation is missing"
            )
        try:
            verified = verify_witness_attestation(
                envelope, trust_key=self.attestation_trust_key,
                expected_witness_id=self.attestation_trust_key.witness_id,
                expected_namespace=self.namespace_id,
                expected_intent_id=intent.intent_id, expected_phase=phase,
            )
        except Exception as exc:
            raise ProviderGrantFloorWitnessCorruption(
                f"Witness {phase} attestation failed external trust verification"
            ) from exc
        expected = (
            intent.intent_sha256, intent.operation_id, intent.command_digest_sha256,
            intent.event_sha256, intent.previous_sequence, intent.previous_root_sha256,
            intent.next_sequence, intent.next_root_sha256,
        )
        actual = (
            verified.intent_sha256, verified.operation_id, verified.command_digest_sha256,
            verified.event_sha256, verified.previous_sequence, verified.previous_root_sha256,
            verified.next_sequence, verified.next_root_sha256,
        )
        if actual != expected:
            raise ProviderGrantFloorWitnessCorruption(
                f"Witness {phase} attestation claims do not match the immutable Etcd intent"
            )
        return verified

    def verify_attestation_history(self) -> dict[str, Any]:
        if not self.require_signed_attestations:
            return {"verified": 0, "required": False}
        records = self.witness.list_intents(self.namespace_id)
        expected_phases = {
            "PREPARED": ("PREPARED",),
            "COMMITTED": ("PREPARED", "COMMITTED"),
            "ABORTED": ("PREPARED", "ABORTED"),
            "FINALIZED": ("PREPARED", "COMMITTED", "FINALIZED"),
        }
        expected_count = 0
        for record in records:
            phases = expected_phases.get(record.status)
            if phases is None:
                raise ProviderGrantFloorWitnessCorruption(
                    "Witness history contains an unsupported lifecycle status"
                )
            stored = self.witness.list_attestations(self.namespace_id, record.intent.intent_id)
            if tuple(item["phase"] for item in stored) != phases:
                raise ProviderGrantFloorWitnessCorruption(
                    "Witness history has missing, reordered or unexpected signed phases"
                )
            for phase in phases:
                self._verify_witness_attestation(record.intent, phase)
            expected_count += len(phases)
        all_attestations = self.witness.list_attestations(self.namespace_id)
        revisions = [item["witness_revision"] for item in all_attestations]
        if len(all_attestations) != expected_count or any(
            right <= left for left, right in zip(revisions, revisions[1:])
        ):
            raise ProviderGrantFloorWitnessCorruption(
                "Witness attestation history is incomplete or non-monotonic"
            )
        head = self.witness.get_head(self.namespace_id)
        if (revisions and revisions[-1] != head.revision) or (
            not revisions and head.revision != 0
        ):
            raise ProviderGrantFloorWitnessCorruption(
                "Witness head revision does not match the final signed attestation"
            )
        return {"verified": expected_count, "required": True}

    def _witness_prepare(self, intent: ProviderGrantFloorWitnessIntent):
        try:
            record = self.witness.prepare(intent)
        except ProviderGrantFloorWitnessOutcomeUnknown as unknown:
            try:
                record = self.witness.get_intent(intent.namespace_id, intent.intent_id)
            except Exception as readback_error:
                raise unknown from readback_error
            if record is None or not self._intent_equal(record.intent, intent) or record.status not in {"PREPARED", "COMMITTED", "FINALIZED"}:
                raise unknown
        self._verify_witness_attestation(intent, "PREPARED")
        return record

    def _witness_commit(self, intent: ProviderGrantFloorWitnessIntent):
        try:
            record = self.witness.commit(intent.namespace_id, intent.intent_id)
        except ProviderGrantFloorWitnessOutcomeUnknown as unknown:
            try:
                record = self.witness.get_intent(intent.namespace_id, intent.intent_id)
            except Exception as readback_error:
                raise unknown from readback_error
            if record is None or not self._intent_equal(record.intent, intent) or record.status not in {"COMMITTED", "FINALIZED"}:
                raise unknown
        self._verify_witness_attestation(intent, "COMMITTED")
        return record

    def _witness_abort(self, intent: ProviderGrantFloorWitnessIntent, proof: EtcdWitnessAbortProof):
        try:
            record = self.witness.abort(intent.namespace_id, intent.intent_id, proof)
        except ProviderGrantFloorWitnessOutcomeUnknown as unknown:
            try:
                record = self.witness.get_intent(intent.namespace_id, intent.intent_id)
            except Exception as readback_error:
                raise unknown from readback_error
            if record is None or record.status != "ABORTED" or record.abort_proof_sha256 != proof.evidence_sha256:
                raise unknown
        self._verify_witness_attestation(intent, "ABORTED")
        return record

    def _witness_finalize(self, intent: ProviderGrantFloorWitnessIntent, proof: EtcdWitnessFinalizeProof):
        try:
            record = self.witness.finalize(intent.namespace_id, intent.intent_id, proof)
        except ProviderGrantFloorWitnessOutcomeUnknown as unknown:
            try:
                record = self.witness.get_intent(intent.namespace_id, intent.intent_id)
            except Exception as readback_error:
                raise unknown from readback_error
            if record is None or not self._intent_equal(record.intent, intent) or record.status != "FINALIZED" or record.finalize_proof_sha256 != proof.evidence_sha256:
                raise unknown
        self._verify_witness_attestation(intent, "FINALIZED")
        return record

    def _prepare_etcd(
        self,
        intent: ProviderGrantFloorWitnessIntent,
        previous_meta: Mapping[str, Any],
        previous_entry: AuthorityStoreEntry,
    ) -> tuple[dict[str, Any], AuthorityStoreEntry]:
        descriptor = self._descriptor(intent)
        prepare_meta = dict(previous_meta)
        prepare_meta["pending_witness_intent"] = descriptor
        prepare_value = _canonical(prepare_meta)
        compare = [
            AuthorityStoreCompare(self.meta_key, "VALUE", "EQUAL", previous_entry.value),
            AuthorityStoreCompare(self._abort_marker_key(intent), "VERSION", "EQUAL", 0),
        ]
        success = [AuthorityStorePut(self.meta_key, prepare_value)]
        failure = [AuthorityStoreGet(self.meta_key)]
        try:
            result = self.store.transact(compare, success, failure)
        except AuthorityStoreOutcomeUnknownError as unknown:
            try:
                current, entry = self._read_meta()
                if entry.value == prepare_value:
                    return current, entry
                if (
                    current.get("pending_witness_intent") is None
                    and current.get("event_sequence") == intent.previous_sequence
                    and current.get("state_root_sha256") == intent.previous_root_sha256
                    and entry.value == previous_entry.value
                ):
                    # Replaying the exact same compare-and-put is safe: one copy can
                    # win and every other identical copy then loses the same CAS.
                    try:
                        retry = self.store.transact(compare, success, failure)
                    except AuthorityStoreOutcomeUnknownError as retry_unknown:
                        try:
                            current2, entry2 = self._read_meta()
                            if entry2.value == prepare_value:
                                return current2, entry2
                        except Exception as readback_error:
                            raise retry_unknown from readback_error
                        raise retry_unknown
                    if retry.succeeded:
                        current2, entry2 = self._read_meta()
                        if entry2.value == prepare_value:
                            return current2, entry2
                    raise unknown
            except Exception as readback_error:
                raise unknown from readback_error
            raise unknown
        if result.succeeded:
            current, entry = self._read_meta()
            if entry.value != prepare_value:
                raise ProviderGrantFloorWitnessCorruption("Etcd PREPARE exact read-back mismatch")
            return current, entry
        if not result.succeeded:
            failed_entry = result.reads[0] if result.reads else None
            failed_meta, failed_entry = self._decode_meta(failed_entry)
            if failed_entry.value == prepare_value:
                return failed_meta, failed_entry
            if (
                failed_meta.get("pending_witness_intent") is None
                and failed_meta.get("event_sequence") == intent.previous_sequence
                and failed_meta.get("state_root_sha256") == intent.previous_root_sha256
            ):
                proof = self._persist_prepare_abort_marker(intent, failed_entry)
                self._witness_abort(intent, proof)
            raise ProviderGrantFloorWitnessConflict(
                "Etcd PREPARE compare failed; Witness intent was ABORTED only after same-Txn failure evidence"
            )

    def _abort_marker_key(self, intent: ProviderGrantFloorWitnessIntent) -> bytes:
        return (
            self.prefix + b"witness/aborted/"
            + hashlib.sha256(intent.intent_id.encode("utf-8")).hexdigest().encode("ascii")
        )

    def _proof_from_abort_marker(
        self,
        intent: ProviderGrantFloorWitnessIntent,
        meta_entry: AuthorityStoreEntry,
        marker_entry: AuthorityStoreEntry,
    ) -> EtcdWitnessAbortProof:
        try:
            marker = json.loads(marker_entry.value.decode("utf-8"))
        except Exception as exc:
            raise ProviderGrantFloorWitnessCorruption("Etcd abort marker is invalid JSON") from exc
        if (
            not isinstance(marker, dict)
            or _canonical(marker) != marker_entry.value
            or marker.get("namespace_id") != intent.namespace_id
            or marker.get("intent_id") != intent.intent_id
            or marker.get("intent_sha256") != intent.intent_sha256
            or marker.get("previous_sequence") != intent.previous_sequence
            or marker.get("previous_root_sha256") != intent.previous_root_sha256
            or marker.get("kind") not in {"ETCD_PREPARE_COMPARE_FAILED", "ETCD_ABORT_TXN_CONFIRMED"}
        ):
            raise ProviderGrantFloorWitnessCorruption("Etcd abort marker identity/content mismatch")
        meta_sha256 = hashlib.sha256(meta_entry.value).hexdigest()
        if marker.get("meta_sha256") != meta_sha256:
            raise ProviderGrantFloorWitnessCorruption("Etcd abort marker does not bind current meta")
        evidence = {
            "kind": marker["kind"],
            "namespace_id": intent.namespace_id,
            "intent_id": intent.intent_id,
            "etcd_revision": marker_entry.mod_revision,
            "meta_sha256": meta_sha256,
            "marker_sha256": hashlib.sha256(marker_entry.value).hexdigest(),
        }
        return EtcdWitnessAbortProof(
            namespace_id=intent.namespace_id,
            intent_id=intent.intent_id,
            kind=marker["kind"],
            previous_sequence=intent.previous_sequence,
            previous_root_sha256=intent.previous_root_sha256,
            etcd_revision=marker_entry.mod_revision,
            evidence_sha256=self._proof_digest(evidence),
        )

    def _persist_prepare_abort_marker(
        self,
        intent: ProviderGrantFloorWitnessIntent,
        unchanged_meta_entry: AuthorityStoreEntry,
    ) -> EtcdWitnessAbortProof:
        marker_key = self._abort_marker_key(intent)
        marker = {
            "namespace_id": intent.namespace_id,
            "intent_id": intent.intent_id,
            "intent_sha256": intent.intent_sha256,
            "kind": "ETCD_PREPARE_COMPARE_FAILED",
            "previous_sequence": intent.previous_sequence,
            "previous_root_sha256": intent.previous_root_sha256,
            "meta_sha256": hashlib.sha256(unchanged_meta_entry.value).hexdigest(),
        }
        marker_value = _canonical(marker)
        compares = [
            AuthorityStoreCompare(self.meta_key, "VALUE", "EQUAL", unchanged_meta_entry.value),
            AuthorityStoreCompare(marker_key, "VERSION", "EQUAL", 0),
        ]
        puts = [AuthorityStorePut(marker_key, marker_value)]
        try:
            result = self.store.transact(compares, puts, [AuthorityStoreGet(self.meta_key)])
        except AuthorityStoreOutcomeUnknownError as unknown:
            try:
                current_meta, current_entry = self._read_meta()
                marker_entry, _ = self.store.linearizable_get(marker_key)
                if (
                    current_entry.value == unchanged_meta_entry.value
                    and marker_entry is not None
                    and marker_entry.value == marker_value
                ):
                    return self._proof_from_abort_marker(intent, current_entry, marker_entry)
                if current_entry.value == unchanged_meta_entry.value and marker_entry is None:
                    retry = self.store.transact(compares, puts, [AuthorityStoreGet(self.meta_key)])
                    if retry.succeeded:
                        current_meta, current_entry = self._read_meta()
                        marker_entry, _ = self.store.linearizable_get(marker_key)
                        if marker_entry is not None and marker_entry.value == marker_value:
                            return self._proof_from_abort_marker(intent, current_entry, marker_entry)
                raise unknown
            except AuthorityStoreOutcomeUnknownError:
                raise
            except Exception as readback_error:
                raise unknown from readback_error
        if not result.succeeded:
            current_meta, current_entry = self._read_meta()
            marker_entry, _ = self.store.linearizable_get(marker_key)
            if marker_entry is None or marker_entry.value != marker_value:
                raise ProviderGrantFloorWitnessConflict(
                    "Etcd PREPARE abort marker lost its exact meta Compare"
                )
            if (
                current_meta.get("event_sequence") != intent.previous_sequence
                or current_meta.get("state_root_sha256") != intent.previous_root_sha256
                or current_meta.get("pending_witness_intent") is not None
            ):
                raise ProviderGrantFloorWitnessCorruption(
                    "Etcd PREPARE abort marker no longer references the unchanged previous head"
                )
        current_meta, current_entry = self._read_meta()
        marker_entry, _ = self.store.linearizable_get(marker_key)
        if marker_entry is None or marker_entry.value != marker_value:
            raise ProviderGrantFloorWitnessCorruption("Etcd PREPARE abort marker read-back mismatch")
        return self._proof_from_abort_marker(intent, current_entry, marker_entry)

    def _write_etcd_abort(
        self,
        intent: ProviderGrantFloorWitnessIntent,
        prepared_meta: Mapping[str, Any],
        prepared_entry: AuthorityStoreEntry,
        original_compares: Sequence[AuthorityStoreCompare],
        event_key: bytes,
    ) -> EtcdWitnessAbortProof:
        abort_meta = dict(prepared_meta)
        abort_meta["pending_witness_intent"] = None
        marker_key = self._abort_marker_key(intent)
        marker = {
            "namespace_id": intent.namespace_id,
            "intent_id": intent.intent_id,
            "intent_sha256": intent.intent_sha256,
            "kind": "ETCD_ABORT_TXN_CONFIRMED",
            "previous_sequence": intent.previous_sequence,
            "previous_root_sha256": intent.previous_root_sha256,
            "meta_sha256": hashlib.sha256(_canonical(abort_meta)).hexdigest(),
        }
        compares = [
            AuthorityStoreCompare(self.meta_key, "VALUE", "EQUAL", prepared_entry.value),
            *original_compares,
            AuthorityStoreCompare(event_key, "VERSION", "EQUAL", 0),
            AuthorityStoreCompare(marker_key, "VERSION", "EQUAL", 0),
        ]
        puts = [
            AuthorityStorePut(self.meta_key, _canonical(abort_meta)),
            AuthorityStorePut(marker_key, _canonical(marker)),
        ]
        try:
            result = self.store.transact(compares, puts, [AuthorityStoreGet(self.meta_key)])
        except AuthorityStoreOutcomeUnknownError as unknown:
            try:
                current, current_entry = self._read_meta()
                marker_entry, _ = self.store.linearizable_get(marker_key)
                if current_entry.value == _canonical(abort_meta) and marker_entry is not None and marker_entry.value == _canonical(marker):
                    revision = current_entry.mod_revision
                else:
                    raise unknown
            except AuthorityStoreOutcomeUnknownError:
                raise
            except Exception as readback_error:
                raise unknown from readback_error
        else:
            if not result.succeeded:
                raise ProviderGrantFloorWitnessConflict(
                    "Etcd ABORT lost its same-intent Compare race; Witness remains PREPARED"
                )
            current, current_entry = self._read_meta()
            marker_entry, _ = self.store.linearizable_get(marker_key)
            if current_entry.value != _canonical(abort_meta) or marker_entry is None or marker_entry.value != _canonical(marker):
                raise ProviderGrantFloorWitnessCorruption("Etcd ABORT exact read-back mismatch")
            revision = result.revision
        current_meta, current_entry = self._read_meta()
        marker_entry, _ = self.store.linearizable_get(marker_key)
        if marker_entry is None:
            raise ProviderGrantFloorWitnessOutcomeUnknown(
                "Etcd ABORT has no exact durable marker read-back"
            )
        return self._proof_from_abort_marker(intent, current_entry, marker_entry)

    def _commit_etcd(
        self,
        intent: ProviderGrantFloorWitnessIntent,
        prepared_meta: Mapping[str, Any],
        prepared_entry: AuthorityStoreEntry,
        business_compares: Sequence[AuthorityStoreCompare],
        business_puts: Sequence[AuthorityStorePut],
        event_key: bytes,
        event_value: Mapping[str, Any],
        next_meta: Mapping[str, Any],
    ) -> tuple[dict[str, Any], AuthorityStoreEntry]:
        event_without_root = dict(event_value)
        stored_root = event_without_root.pop("root_sha256", None)
        if (
            hashlib.sha256(_canonical(event_without_root)).hexdigest() != intent.event_sha256
            or stored_root != intent.next_root_sha256
            or event_without_root.get("previous_root_sha256") != intent.previous_root_sha256
            or event_without_root.get("sequence") != intent.next_sequence
        ):
            raise ProviderGrantFloorWitnessCorruption("Etcd commit event does not match Witness intent")
        committed_meta = dict(next_meta)
        committed_meta["pending_witness_intent"] = self._descriptor(intent)
        committed_meta["last_witnessed_sequence"] = intent.previous_sequence
        committed_meta["last_witnessed_root_sha256"] = intent.previous_root_sha256
        committed_value = _canonical(committed_meta)
        event_put = AuthorityStorePut(event_key, _canonical(event_value))
        success_puts = [
            *business_puts,
            event_put,
            AuthorityStorePut(self.meta_key, committed_value),
        ]
        compare_list = [
            AuthorityStoreCompare(self.meta_key, "VALUE", "EQUAL", prepared_entry.value),
            *business_compares,
            AuthorityStoreCompare(event_key, "VERSION", "EQUAL", 0),
            AuthorityStoreCompare(self._abort_marker_key(intent), "VERSION", "EQUAL", 0),
        ]
        operation_count = len(compare_list) + len(success_puts)
        request_bytes = sum(
            len(item.key) + (len(item.expected) if isinstance(item.expected, bytes) else 16)
            for item in compare_list
        ) + sum(len(item.key) + len(item.value) for item in success_puts)
        if operation_count > self.max_transaction_operations or request_bytes > self.max_transaction_bytes:
            raise ProviderGrantFloorWitnessError(
                "strict-witness Etcd COMMIT exceeds atomic transaction budget; refusing to split"
            )
        failure = [AuthorityStoreGet(self.meta_key)]
        try:
            result = self.store.transact(compare_list, success_puts, failure)
        except AuthorityStoreOutcomeUnknownError as unknown:
            try:
                if self._exact_values([(put.key, put.value) for put in success_puts]):
                    current, entry = self._read_meta()
                    if entry.value == committed_value:
                        return current, entry
                # If full read-back proves the PREPARED state and every old business
                # value is still exact, reissue the same Txn (same intent and writes).
                current, current_entry = self._read_meta()
                if current_entry.value == prepared_entry.value and self._old_compares_match(business_compares):
                    retry = self.store.transact(compare_list, success_puts, failure)
                    if retry.succeeded and self._exact_values([(put.key, put.value) for put in success_puts]):
                        return self._read_meta()
            except Exception as readback_error:
                raise unknown from readback_error
            raise unknown
        if result.succeeded:
            if not self._exact_values([(put.key, put.value) for put in success_puts]):
                raise ProviderGrantFloorWitnessCorruption("Etcd COMMIT exact write-set read-back failed")
            return self._read_meta()
        # The failed branch is an Etcd Txn snapshot, not a set of independent
        # Range calls. Attempt ABORT only if the same pending intent still owns
        # the unchanged previous head and all original business compares still hold.
        proof = self._write_etcd_abort(
            intent, prepared_meta, prepared_entry, business_compares, event_key
        )
        self._witness_abort(intent, proof)
        raise ProviderGrantFloorWitnessConflict(
            "Etcd business COMMIT compare failed; exact Etcd ABORT and Witness ABORT completed"
        )

    def _old_compares_match(self, compares: Sequence[AuthorityStoreCompare]) -> bool:
        if not compares:
            return True
        reads = self.store.transact((), [AuthorityStoreGet(c.key) for c in compares])
        if not reads.succeeded or len(reads.reads) != len(compares):
            return False
        for compare, entry in zip(compares, reads.reads):
            if compare.target == "VERSION":
                actual = 0 if entry is None else entry.version
                if compare.result != "EQUAL" or actual != compare.expected:
                    return False
            elif compare.target == "VALUE":
                actual = b"" if entry is None else entry.value
                if compare.result != "EQUAL" or actual != compare.expected:
                    return False
            else:
                return False
        return True

    def _exact_values(self, expected: Sequence[tuple[bytes, bytes]]) -> bool:
        if not expected:
            return True
        result = self.store.transact((), [AuthorityStoreGet(key) for key, _ in expected])
        if not result.succeeded or len(result.reads) != len(expected):
            return False
        return all(entry is not None and entry.value == value for entry, (_, value) in zip(result.reads, expected))

    def _finalize_etcd(
        self,
        intent: ProviderGrantFloorWitnessIntent,
        committed_meta: Mapping[str, Any],
        committed_entry: AuthorityStoreEntry,
    ) -> EtcdWitnessFinalizeProof:
        final_meta = dict(committed_meta)
        final_meta["pending_witness_intent"] = None
        final_meta["last_witnessed_sequence"] = intent.next_sequence
        final_meta["last_witnessed_root_sha256"] = intent.next_root_sha256
        final_value = _canonical(final_meta)
        compare = [AuthorityStoreCompare(self.meta_key, "VALUE", "EQUAL", committed_entry.value)]
        put = [AuthorityStorePut(self.meta_key, final_value)]
        try:
            result = self.store.transact(compare, put, [AuthorityStoreGet(self.meta_key)])
        except AuthorityStoreOutcomeUnknownError as unknown:
            try:
                current, current_entry = self._read_meta()
                if current_entry.value == final_value:
                    revision = current_entry.mod_revision
                elif current_entry.value == committed_entry.value:
                    try:
                        retry = self.store.transact(compare, put, [AuthorityStoreGet(self.meta_key)])
                    except AuthorityStoreOutcomeUnknownError as retry_unknown:
                        try:
                            retry_meta, retry_entry = self._read_meta()
                            if retry_entry.value == final_value:
                                current, current_entry, revision = retry_meta, retry_entry, retry_entry.mod_revision
                            else:
                                raise retry_unknown
                        except Exception as readback_error:
                            raise retry_unknown from readback_error
                    else:
                        if not retry.succeeded:
                            raise unknown
                        current, current_entry = self._read_meta()
                        if current_entry.value != final_value:
                            raise ProviderGrantFloorWitnessCorruption("Etcd FINALIZE retry read-back mismatch")
                        revision = retry.revision
                else:
                    raise unknown
            except AuthorityStoreOutcomeUnknownError:
                raise
            except Exception as readback_error:
                raise unknown from readback_error
        else:
            if not result.succeeded:
                current, current_entry = self._read_meta()
                if current_entry.value != final_value:
                    raise ProviderGrantFloorWitnessConflict(
                        "Etcd FINALIZE compare failed; Witness COMMITTED intent remains pending"
                    )
                revision = current_entry.mod_revision
            else:
                current, current_entry = self._read_meta()
                if current_entry.value != final_value:
                    raise ProviderGrantFloorWitnessCorruption("Etcd FINALIZE exact read-back mismatch")
                revision = result.revision
        evidence = {
            "kind": "ETCD_FINALIZE_CONFIRMED",
            "namespace_id": intent.namespace_id,
            "intent_id": intent.intent_id,
            "next_sequence": intent.next_sequence,
            "next_root_sha256": intent.next_root_sha256,
            "etcd_revision": revision,
            "meta_sha256": hashlib.sha256(final_value).hexdigest(),
        }
        return EtcdWitnessFinalizeProof(
            namespace_id=intent.namespace_id,
            intent_id=intent.intent_id,
            next_sequence=intent.next_sequence,
            next_root_sha256=intent.next_root_sha256,
            etcd_revision=revision,
            evidence_sha256=self._proof_digest(evidence),
        )

    def reconcile_committed_head(self) -> dict[str, Any] | None:
        """Finish a durable COMMITTED intent after Etcd FINALIZE/process restart.

        PREPARED + Etcd PREPARE only is intentionally not auto-aborted: the
        caller must replay the original signed command and exact transaction plan.
        """
        meta, entry = self._read_meta()
        if meta.get("pending_witness_intent") is not None:
            descriptor = meta["pending_witness_intent"]
            if not isinstance(descriptor, dict) or not isinstance(descriptor.get("intent_id"), str):
                raise ProviderGrantFloorWitnessCorruption("Etcd pending Witness descriptor is malformed")
            record = self.witness.get_intent(self.namespace_id, descriptor["intent_id"])
            if record is None:
                raise ProviderGrantFloorWitnessCorruption("Etcd has a pending intent missing from Witness")
            intent = record.intent
            if descriptor != self._descriptor(intent):
                raise ProviderGrantFloorWitnessCorruption("Etcd pending intent does not match durable Witness record")
            if (
                meta.get("event_sequence") == intent.previous_sequence
                and meta.get("state_root_sha256") == intent.previous_root_sha256
            ):
                raise ProviderGrantFloorWitnessOutcomeUnknown(
                    "Etcd PREPARE is durable but business COMMIT is not visible; replay the original signed command"
                )
            if (
                meta.get("event_sequence") != intent.next_sequence
                or meta.get("state_root_sha256") != intent.next_root_sha256
            ):
                raise ProviderGrantFloorWitnessCorruption("Etcd committed head does not match pending intent")
            if record.status == "PREPARED":
                self._witness_commit(intent)
            elif record.status != "COMMITTED":
                raise ProviderGrantFloorWitnessCorruption(
                    "Etcd COMMIT head is inconsistent with Witness lifecycle"
                )
            proof = self._finalize_etcd(intent, meta, entry)
            self._witness_finalize(intent, proof)
            final_meta, _ = self._read_meta()
            return final_meta

        head = self.witness.get_head(self.namespace_id)
        if head.pending_intent_id is None:
            if (
                head.head_sequence != meta.get("last_witnessed_sequence")
                or head.head_root_sha256 != meta.get("last_witnessed_root_sha256")
            ):
                raise ProviderGrantFloorWitnessCorruption("Etcd final witness head differs from durable Witness head")
            return meta
        record = self.witness.get_intent(self.namespace_id, head.pending_intent_id)
        if record is None:
            raise ProviderGrantFloorWitnessCorruption(
                "Witness has a pending intent record missing from persistent storage"
            )
        intent = record.intent
        if record.status == "PREPARED":
            # A missing Etcd pending descriptor is NOT by itself proof of abort.
            # Only an immutable marker, written under an exact Etcd Compare to
            # the unchanged previous meta, can authorize Witness ABORT.
            marker_key = self._abort_marker_key(intent)
            marker_entry, _ = self.store.linearizable_get(marker_key)
            if marker_entry is None:
                raise ProviderGrantFloorWitnessOutcomeUnknown(
                    "Witness PREPARED intent has no Etcd PREPARE/ABORT descriptor or durable abort marker"
                )
            if (
                meta.get("pending_witness_intent") is not None
                or meta.get("event_sequence") != intent.previous_sequence
                or meta.get("state_root_sha256") != intent.previous_root_sha256
            ):
                raise ProviderGrantFloorWitnessCorruption(
                    "Etcd abort marker cannot be reconciled against the unchanged previous head"
                )
            proof = self._proof_from_abort_marker(intent, entry, marker_entry)
            self._witness_abort(intent, proof)
            return meta
        if record.status != "COMMITTED":
            raise ProviderGrantFloorWitnessCorruption(
                "Witness pending intent is neither PREPARED nor COMMITTED"
            )
        if (
            meta.get("event_sequence") != intent.next_sequence
            or meta.get("state_root_sha256") != intent.next_root_sha256
            or meta.get("last_witnessed_sequence") != intent.next_sequence
            or meta.get("last_witnessed_root_sha256") != intent.next_root_sha256
        ):
            raise ProviderGrantFloorWitnessCorruption(
                "Etcd FINALIZE is not reflected in the namespace meta head"
            )
        evidence = {
            "kind": "ETCD_FINALIZE_CONFIRMED",
            "namespace_id": intent.namespace_id,
            "intent_id": intent.intent_id,
            "next_sequence": intent.next_sequence,
            "next_root_sha256": intent.next_root_sha256,
            "etcd_revision": entry.mod_revision,
            "meta_sha256": hashlib.sha256(entry.value).hexdigest(),
        }
        proof = EtcdWitnessFinalizeProof(
            namespace_id=intent.namespace_id,
            intent_id=intent.intent_id,
            next_sequence=intent.next_sequence,
            next_root_sha256=intent.next_root_sha256,
            etcd_revision=entry.mod_revision,
            evidence_sha256=self._proof_digest(evidence),
        )
        self._witness_finalize(intent, proof)
        return meta

    def commit_floor_transition(
        self,
        intent: ProviderGrantFloorWitnessIntent,
        *,
        previous_meta_entry: AuthorityStoreEntry,
        next_meta: Mapping[str, Any],
        business_compares: Sequence[AuthorityStoreCompare],
        business_puts: Sequence[AuthorityStorePut],
        event_key: bytes,
        event_value: Mapping[str, Any],
    ) -> dict[str, Any]:
        if intent.namespace_id != self.namespace_id:
            raise ProviderGrantFloorWitnessConflict("Witness intent namespace mismatch")
        stored_record = self.witness.get_intent(self.namespace_id, intent.intent_id)
        if stored_record is not None and not self._intent_equal(stored_record.intent, intent):
            raise ProviderGrantFloorWitnessConflict("intent ID is bound to different contents")
        if stored_record is not None and stored_record.status == "ABORTED":
            raise ProviderGrantFloorWitnessConflict("ABORTED intent cannot be replayed")
        if stored_record is not None and stored_record.status == "COMMITTED":
            current, current_entry = self._read_meta()
            if (
                current.get("event_sequence") == intent.next_sequence
                and current.get("state_root_sha256") == intent.next_root_sha256
                and current.get("pending_witness_intent") is None
                and current.get("last_witnessed_sequence") == intent.next_sequence
                and current.get("last_witnessed_root_sha256") == intent.next_root_sha256
            ):
                evidence = {
                    "kind": "ETCD_FINALIZE_CONFIRMED",
                    "namespace_id": intent.namespace_id,
                    "intent_id": intent.intent_id,
                    "next_sequence": intent.next_sequence,
                    "next_root_sha256": intent.next_root_sha256,
                    "etcd_revision": current_entry.mod_revision,
                    "meta_sha256": hashlib.sha256(current_entry.value).hexdigest(),
                }
                proof = EtcdWitnessFinalizeProof(
                    namespace_id=intent.namespace_id,
                    intent_id=intent.intent_id,
                    next_sequence=intent.next_sequence,
                    next_root_sha256=intent.next_root_sha256,
                    etcd_revision=current_entry.mod_revision,
                    evidence_sha256=self._proof_digest(evidence),
                )
                self._witness_finalize(intent, proof)
                return current
        if stored_record is not None and stored_record.status == "FINALIZED":
            current, _ = self._read_meta()
            if (
                current.get("event_sequence") == intent.next_sequence
                and current.get("state_root_sha256") == intent.next_root_sha256
                and current.get("pending_witness_intent") is None
            ):
                return current
            raise ProviderGrantFloorWitnessCorruption(
                "FINALIZED Witness intent does not match current Etcd meta head"
            )
        record = self._witness_prepare(intent)
        current_meta, current_entry = self._read_meta()
        descriptor = self._descriptor(intent)
        prepared_expected = dict(current_meta)
        prepared_expected["pending_witness_intent"] = descriptor
        if current_entry.value == _canonical(prepared_expected):
            prepared_meta, prepared_entry = current_meta, current_entry
        elif (
            current_meta.get("pending_witness_intent") is None
            and current_meta.get("event_sequence") == intent.previous_sequence
            and current_meta.get("state_root_sha256") == intent.previous_root_sha256
            and current_entry.value == previous_meta_entry.value
        ):
            prepared_meta, prepared_entry = self._prepare_etcd(intent, current_meta, current_entry)
        elif (
            current_meta.get("event_sequence") == intent.next_sequence
            and current_meta.get("state_root_sha256") == intent.next_root_sha256
            and current_meta.get("pending_witness_intent") == descriptor
        ):
            # Etcd COMMIT succeeded before a prior client was interrupted.
            prepared_meta, prepared_entry = current_meta, current_entry
        else:
            raise ProviderGrantFloorWitnessConflict(
                "Etcd meta is neither exact previous state nor this intent's prepared/committed state; keep Witness pending"
            )

        if record.status == "COMMITTED":
            # Reconcile the committed-Witness / pending-Etcd-FINALIZE window.
            if (
                current_meta.get("event_sequence") != intent.next_sequence
                or current_meta.get("state_root_sha256") != intent.next_root_sha256
            ):
                raise ProviderGrantFloorWitnessCorruption(
                    "Witness COMMITTED head does not match Etcd business commit"
                )
            finalize_proof = self._finalize_etcd(intent, current_meta, current_entry)
            self._witness_finalize(intent, finalize_proof)
            final_meta, _ = self._read_meta()
            return final_meta

        if (
            prepared_meta.get("event_sequence") == intent.previous_sequence
            and prepared_meta.get("pending_witness_intent") == descriptor
        ):
            committed_meta, committed_entry = self._commit_etcd(
                intent, prepared_meta, prepared_entry,
                business_compares, business_puts, event_key, event_value, next_meta,
            )
        else:
            # An Etcd COMMIT already advanced the head while the Witness row
            # still says PREPARED. Exact operation/event/meta read-back is required.
            committed_meta, committed_entry = self._read_meta()
            if (
                committed_meta.get("event_sequence") != intent.next_sequence
                or committed_meta.get("state_root_sha256") != intent.next_root_sha256
                or committed_meta.get("pending_witness_intent") != descriptor
                or not self._exact_values(
                    [(put.key, put.value) for put in business_puts]
                    + [(event_key, _canonical(event_value))]
                )
            ):
                raise ProviderGrantFloorWitnessOutcomeUnknown(
                    "Etcd COMMIT state cannot be fully reconciled; retain pending intent"
                )
        self._witness_commit(intent)
        finalize_proof = self._finalize_etcd(intent, committed_meta, committed_entry)
        self._witness_finalize(intent, finalize_proof)
        final_meta, _ = self._read_meta()
        if (
            final_meta.get("pending_witness_intent") is not None
            or final_meta.get("last_witnessed_sequence") != intent.next_sequence
            or final_meta.get("last_witnessed_root_sha256") != intent.next_root_sha256
        ):
            raise ProviderGrantFloorWitnessCorruption("final Witness/Etcd head reconciliation failed")
        return final_meta


__all__ = [
    "EtcdProviderGrantFloorWitnessProtocol",
    "EtcdWitnessAbortProof",
    "EtcdWitnessFinalizeProof",
    "ProviderGrantFloorWitnessConflict",
    "ProviderGrantFloorWitnessCorruption",
    "ProviderGrantFloorWitnessError",
    "ProviderGrantFloorWitnessHead",
    "ProviderGrantFloorWitnessIntent",
    "ProviderGrantFloorWitnessIntentRecord",
    "ProviderGrantFloorWitnessOutcomeUnknown",
    "SQLiteProviderGrantFloorWitnessAuthority",
]
