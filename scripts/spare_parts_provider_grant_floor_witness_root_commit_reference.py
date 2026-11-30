#!/usr/bin/env python3
"""Round111 local reference model for the independent Root commit protocol.

This is a crash-injectable, file-backed contract model using separate local
SQLite files and a content-addressed directory. It is NOT a distributed
consensus system, a separately administered trust domain, WORM storage, an
HSM/KMS integration, or a production anti-rollback authority.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Mapping

import rfc8785

FORMAT = "cnc-witness-root-commit-reference-v1"
ZERO = "0" * 64
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
NAMESPACE = re.compile(r"/cnc/migration/isolated/[A-Za-z0-9][A-Za-z0-9._-]{0,63}/\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
REQUEST_DOMAIN = b"cnc-witness-root-request-v1\x00"
RECORD_DOMAIN = b"cnc-witness-root-record-v1\x00"
ENVELOPE_DOMAIN = b"cnc-witness-root-envelope-v1\x00"
ROOT_COMMIT_DOMAIN = b"cnc-witness-root-commit-v1\x00"
CONTINUITY_DOMAIN = b"cnc-witness-root-continuity-v1\x00"


class RootCommitError(RuntimeError):
    """Base validation or protocol error."""


class RootCommitConflict(RootCommitError):
    """Idempotency, CAS or state-transition conflict."""


class RootCommitIntegrityError(RootCommitError):
    """An immutable object or hash chain failed verification."""


class RootGenerationMismatch(RootCommitError):
    """The caller's pinned service generation is not the request generation."""


class RootContinuityGap(RootCommitError):
    """A Root position cannot be appended without its predecessor."""


class SimulatedCrash(RuntimeError):
    """Deterministic crash point used only by contract tests."""


class RootLogIntegrityError(RootCommitIntegrityError):
    """The Root append log or its declared high-water is invalid."""


class RootContinuityAnchorIntegrityError(RootCommitIntegrityError):
    """The Continuity Anchor append chain or its declared head is invalid."""


class RootBehindAnchorError(RootCommitIntegrityError):
    """The Root high-water is behind an already acknowledged Anchor position."""


class RootAnchorDivergenceError(RootCommitIntegrityError):
    """Root and Anchor contain different evidence for an acknowledged position."""


class RootContinuityEvidenceConflict(RootCommitIntegrityError):
    """An occupied Anchor position or commit ID is bound to different evidence."""


class RootContinuityFailureCode(str, Enum):
    CONTINUITY_GAP = "CONTINUITY_GAP"
    ANCHOR_CHAIN_INVALID = "ANCHOR_CHAIN_INVALID"
    ANCHOR_EVIDENCE_CONFLICT = "ANCHOR_EVIDENCE_CONFLICT"
    ROOT_LOG_INVALID = "ROOT_LOG_INVALID"
    ROOT_BEHIND_ANCHOR = "ROOT_BEHIND_ANCHOR"
    ROOT_ANCHOR_DIVERGENCE = "ROOT_ANCHOR_DIVERGENCE"
    ROOT_GENERATION_MISMATCH = "ROOT_GENERATION_MISMATCH"
    ROOT_REQUEST_CONFLICT = "ROOT_REQUEST_CONFLICT"
    STORAGE_FAILURE = "STORAGE_FAILURE"
    REQUEST_REJECTED = "REQUEST_REJECTED"
    UNCLASSIFIED_FAILURE = "UNCLASSIFIED_FAILURE"


@dataclass(frozen=True)
class RootContinuityFailureClassification:
    """Stable operational classification; it never authorizes automatic retry."""

    code: RootContinuityFailureCode
    automatic_retry_allowed: bool
    operator_action: str


def classify_root_continuity_failure(
    error: BaseException,
) -> RootContinuityFailureClassification:
    """Classify one observed failure without performing retries or state changes."""
    if isinstance(error, RootContinuityGap):
        code, action = RootContinuityFailureCode.CONTINUITY_GAP, (
            "STOP_AND_VERIFY_THE_MISSING_PREDECESSOR; NEVER_SKIP_A_POSITION"
        )
    elif isinstance(error, RootContinuityAnchorIntegrityError):
        code, action = RootContinuityFailureCode.ANCHOR_CHAIN_INVALID, (
            "STOP_AND_PRESERVE_BOTH_STORES_FOR_INDEPENDENT_INTEGRITY_REVIEW"
        )
    elif isinstance(error, RootContinuityEvidenceConflict):
        code, action = RootContinuityFailureCode.ANCHOR_EVIDENCE_CONFLICT, (
            "STOP_AND_PRESERVE_EVIDENCE; DO_NOT_OVERWRITE_OR_FORCE_ADVANCE"
        )
    elif isinstance(error, RootBehindAnchorError):
        code, action = RootContinuityFailureCode.ROOT_BEHIND_ANCHOR, (
            "STOP_ROOT_RECOVERY; RESTORE_OR_ESCALATE_FROM_AN_INDEPENDENT_TRUSTED_COPY"
        )
    elif isinstance(error, RootAnchorDivergenceError):
        code, action = RootContinuityFailureCode.ROOT_ANCHOR_DIVERGENCE, (
            "STOP_AND_PRESERVE_BOTH_CHAINS_FOR_INDEPENDENT_RECONCILIATION"
        )
    elif isinstance(error, RootLogIntegrityError):
        code, action = RootContinuityFailureCode.ROOT_LOG_INVALID, (
            "STOP_AND_PRESERVE_ROOT_STORAGE; DO_NOT_REBUILD_OR_TRUNCATE_THE_LOG"
        )
    elif isinstance(error, RootGenerationMismatch):
        code, action = RootContinuityFailureCode.ROOT_GENERATION_MISMATCH, (
            "VERIFY_THE_PINNED_SERVICE_ID_EPOCH_AND_CLUSTER_BEFORE_ANY_RESUME"
        )
    elif isinstance(error, sqlite3.Error):
        code, action = RootContinuityFailureCode.STORAGE_FAILURE, (
            "STOP_WRITES; CHECK_STORAGE_HEALTH_THEN_RUN_READ_ONLY_INSPECTION"
        )
    elif isinstance(error, RootCommitConflict):
        code, action = RootContinuityFailureCode.ROOT_REQUEST_CONFLICT, (
            "RETAIN_THE_ORIGINAL_REQUEST_AND_ESCALATE_THE_CONFLICT"
        )
    elif isinstance(error, RootCommitIntegrityError):
        code, action = RootContinuityFailureCode.UNCLASSIFIED_FAILURE, (
            "STOP_AND_PRESERVE_EVIDENCE_FOR_MANUAL_REVIEW"
        )
    elif isinstance(error, RootCommitError):
        code, action = RootContinuityFailureCode.REQUEST_REJECTED, (
            "CORRECT_THE_CALLER_OR_POLICY_INPUT; DO_NOT_MUTATE_EXISTING_REQUESTS"
        )
    else:
        code, action = RootContinuityFailureCode.UNCLASSIFIED_FAILURE, (
            "STOP_AND_REVIEW_THE_UNCLASSIFIED_FAILURE"
        )
    return RootContinuityFailureClassification(
        code=code, automatic_retry_allowed=False, operator_action=action
    )


@dataclass(frozen=True)
class EnvelopeReference:
    uri: str
    digest: str
    version: str


def _canonical(value: Any) -> bytes:
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise RootCommitError("value is not RFC 8785 canonicalizable JSON") from exc


def _digest(domain: bytes, value: Any) -> str:
    return hashlib.sha256(domain + _canonical(value)).hexdigest()


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not IDENTITY.fullmatch(value):
        raise RootCommitError(f"{field} has invalid identity syntax")
    return value


def _namespace(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 192 or not NAMESPACE.fullmatch(value):
        raise RootCommitError("namespace_id must be one isolated migration namespace")
    return value


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum or value > (1 << 63) - 1:
        raise RootCommitError(f"{field} must be a bounded integer")
    return value


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise RootCommitIntegrityError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _decode_json(raw: bytes) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise RootCommitIntegrityError("stored object is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise RootCommitIntegrityError("stored object must be a JSON object")
    return value



def build_root_request(
    *,
    service_id: str, service_epoch: int, cluster_id: str, key_id: str,
    trust_revision: int, policy_revision: int, witness_id: str,
    namespace_id: str, namespace_generation: str, operation: str,
    expected_sequence: int, expected_record_digest: str,
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Build the one canonical request envelope shared by Root and its durable client."""
    if not isinstance(expected_record_digest, str) or not DIGEST.fullmatch(expected_record_digest):
        raise RootCommitError("expected_record_digest must be lowercase SHA-256 hex")
    if not isinstance(payload, Mapping):
        raise RootCommitError("payload must be a JSON object")
    return {
        "format": FORMAT,
        "service_id": _identity(service_id, "service_id"),
        "service_epoch": _integer(service_epoch, "service_epoch", 1),
        "cluster_id": _identity(cluster_id, "cluster_id"),
        "witness_id": _identity(witness_id, "witness_id"),
        "namespace_id": _namespace(namespace_id),
        "namespace_generation": _identity(namespace_generation, "namespace_generation"),
        "operation": _identity(operation, "operation"),
        "expected_sequence": _integer(expected_sequence, "expected_sequence"),
        "expected_record_digest": expected_record_digest,
        "key_id": _identity(key_id, "key_id"),
        "trust_revision": _integer(trust_revision, "trust_revision", 1),
        "policy_revision": _integer(policy_revision, "policy_revision", 1),
        "payload": dict(payload),
    }


def root_request_digest(request: Mapping[str, Any]) -> str:
    """Digest the exact immutable Root request bytes, including pinned service context."""
    return hashlib.sha256(REQUEST_DOMAIN + _canonical(dict(request))).hexdigest()

class ImmutableEnvelopeArchive:
    """Local write-once content-addressed archive used by disposable tests."""

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def _path(self, digest: str) -> Path:
        if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
            raise RootCommitIntegrityError("archive digest is not canonical SHA-256")
        return self.directory / (digest + ".json")

    def put_if_absent(self, envelope: Mapping[str, Any]) -> EnvelopeReference:
        raw = _canonical(dict(envelope))
        digest = hashlib.sha256(ENVELOPE_DOMAIN + raw).hexdigest()
        path = self._path(digest)
        with tempfile.NamedTemporaryFile(dir=self.directory, prefix=".envelope-", delete=False) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(raw)
            temporary.flush()
            os.fsync(temporary.fileno())
        try:
            try:
                # Hard-link publication is atomic and never replaces an existing digest path.
                os.link(temporary_path, path)
            except FileExistsError:
                existing = path.read_bytes()
                if hashlib.sha256(ENVELOPE_DOMAIN + existing).hexdigest() != digest or existing != raw:
                    raise RootCommitIntegrityError("existing content-addressed object differs from exact envelope")
            try:
                directory_fd = os.open(self.directory, os.O_RDONLY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            except OSError:
                # Directory fsync is best effort on platforms that do not support it.
                pass
        finally:
            temporary_path.unlink(missing_ok=True)
        return EnvelopeReference("sha256:" + digest, digest, digest)

    def read(self, reference: EnvelopeReference | str) -> dict[str, Any]:
        uri = reference.uri if isinstance(reference, EnvelopeReference) else reference
        if not isinstance(uri, str) or not uri.startswith("sha256:"):
            raise RootCommitIntegrityError("archive reference must use sha256 content addressing")
        digest = uri[7:]
        raw = self._path(digest).read_bytes()
        if hashlib.sha256(ENVELOPE_DOMAIN + raw).hexdigest() != digest:
            raise RootCommitIntegrityError("archive object digest mismatch")
        return _decode_json(raw)


class SQLiteRootContinuityAnchor:
    """Append-only local continuity ledger; not a real WORM or independent trust domain."""

    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS anchor_meta (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    head_position INTEGER NOT NULL,
                    head_digest TEXT NOT NULL,
                    head_root_digest TEXT NOT NULL DEFAULT '0000000000000000000000000000000000000000000000000000000000000000'
                );
                INSERT OR IGNORE INTO anchor_meta(singleton, head_position, head_digest, head_root_digest)
                VALUES(1, 0, '0000000000000000000000000000000000000000000000000000000000000000',
                          '0000000000000000000000000000000000000000000000000000000000000000');
                CREATE TABLE IF NOT EXISTS anchor_entries (
                    position INTEGER PRIMARY KEY,
                    commit_id TEXT NOT NULL UNIQUE,
                    commit_digest TEXT NOT NULL,
                    root_previous_digest TEXT NOT NULL,
                    anchor_previous_digest TEXT NOT NULL,
                    entry_digest TEXT NOT NULL
                );
                """
            )

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.database, timeout=15, isolation_level=None)
        try:
            connection.execute("PRAGMA busy_timeout=15000")
            connection.execute("PRAGMA synchronous=FULL")
            yield connection
        finally:
            connection.close()

    def head(self) -> tuple[int, str]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT head_position, head_digest FROM anchor_meta WHERE singleton=1"
            ).fetchone()
        return int(row[0]), str(row[1])

    def append(self, proof: Mapping[str, Any]) -> dict[str, Any]:
        position = _integer(proof.get("root_position"), "root_position", 1)
        commit_id = _identity(proof.get("commit_id"), "commit_id")
        commit_digest = proof.get("commit_digest")
        previous_root_digest = proof.get("previous_root_digest")
        if not isinstance(commit_digest, str) or not DIGEST.fullmatch(commit_digest):
            raise RootCommitIntegrityError("commit_digest is invalid")
        if not isinstance(previous_root_digest, str) or not DIGEST.fullmatch(previous_root_digest):
            raise RootCommitIntegrityError("previous_root_digest is invalid")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                """SELECT position, commit_digest, root_previous_digest
                   FROM anchor_entries WHERE commit_id=?""",
                (commit_id,),
            ).fetchone()
            occupied = connection.execute(
                """SELECT commit_id, commit_digest, root_previous_digest
                   FROM anchor_entries WHERE position=?""",
                (position,),
            ).fetchone()
            exact = (
                int(existing[0]) == position
                and existing[1] == commit_digest
                and existing[2] == previous_root_digest
            ) if existing else False
            if existing or occupied:
                if not exact or occupied is None or occupied != (
                    commit_id, commit_digest, previous_root_digest
                ):
                    connection.rollback()
                    raise RootContinuityEvidenceConflict(
                        "continuity position or Root commit ID is already occupied by different evidence"
                    )
                connection.commit()
                return self.get_entry(position)
            head_position, anchor_head_digest, root_head_digest = connection.execute(
                "SELECT head_position, head_digest, head_root_digest FROM anchor_meta WHERE singleton=1"
            ).fetchone()
            if position != int(head_position) + 1 or previous_root_digest != root_head_digest:
                connection.rollback()
                raise RootContinuityGap("continuity append must be the next contiguous Root position")
            fields = {
                "position": position,
                "commit_id": commit_id,
                "commit_digest": commit_digest,
                "root_previous_digest": previous_root_digest,
                "anchor_previous_digest": anchor_head_digest,
            }
            entry_digest = _digest(CONTINUITY_DOMAIN, fields)
            connection.execute(
                """INSERT INTO anchor_entries
                   (position, commit_id, commit_digest, root_previous_digest,
                    anchor_previous_digest, entry_digest)
                   VALUES(?,?,?,?,?,?)""",
                (position, commit_id, commit_digest, previous_root_digest, anchor_head_digest, entry_digest),
            )
            connection.execute(
                "UPDATE anchor_meta SET head_position=?, head_digest=?, head_root_digest=? WHERE singleton=1",
                (position, entry_digest, commit_digest),
            )
            connection.commit()
        return self.get_entry(position)

    def get_entry(self, position: int) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                """SELECT position, commit_id, commit_digest, root_previous_digest,
                          anchor_previous_digest, entry_digest
                   FROM anchor_entries WHERE position=?""",
                (position,),
            ).fetchone()
        if row is None:
            raise RootCommitIntegrityError("continuity entry is missing")
        return {
            "position": int(row[0]), "commit_id": row[1], "commit_digest": row[2],
            "root_previous_digest": row[3], "anchor_previous_digest": row[4],
            "entry_digest": row[5],
        }

    def contains(self, proof: Mapping[str, Any]) -> bool:
        # An entry lookup is not sufficient: validate the complete anchor chain first.
        self.verify_chain()
        try:
            entry = self.get_entry(int(proof["root_position"]))
        except (KeyError, ValueError, RootCommitIntegrityError):
            return False
        return (
            entry["commit_id"] == proof.get("commit_id")
            and entry["commit_digest"] == proof.get("commit_digest")
            and entry["root_previous_digest"] == proof.get("previous_root_digest")
        )

    def verify_chain(self) -> tuple[int, str]:
        position, previous_entry_digest = 0, ZERO
        previous_root_digest = ZERO
        with self._connect() as connection:
            entries = connection.execute(
                """SELECT position, commit_id, commit_digest, root_previous_digest,
                          anchor_previous_digest, entry_digest
                   FROM anchor_entries ORDER BY position"""
            ).fetchall()
        for row in entries:
            fields = {
                "position": int(row[0]), "commit_id": row[1], "commit_digest": row[2],
                "root_previous_digest": row[3], "anchor_previous_digest": row[4],
            }
            position += 1
            if fields["position"] != position:
                raise RootContinuityAnchorIntegrityError("continuity sequence contains a gap")
            if fields["anchor_previous_digest"] != previous_entry_digest:
                raise RootContinuityAnchorIntegrityError("continuity hash chain predecessor mismatch")
            if fields["root_previous_digest"] != previous_root_digest:
                raise RootContinuityAnchorIntegrityError("Root log predecessor mismatch")
            expected = _digest(CONTINUITY_DOMAIN, fields)
            if expected != row[5]:
                raise RootContinuityAnchorIntegrityError("continuity entry digest mismatch")
            previous_entry_digest = expected
            previous_root_digest = fields["commit_digest"]
        with self._connect() as connection:
            declared = connection.execute(
                "SELECT head_position, head_digest, head_root_digest FROM anchor_meta WHERE singleton=1"
            ).fetchone()
        if declared != (position, previous_entry_digest, previous_root_digest):
            raise RootContinuityAnchorIntegrityError("continuity head does not match append-only entries")
        return int(position), str(previous_entry_digest)


class SQLiteRootAuthority:
    """Durable local Root contract model with atomic per-file SQLite transactions."""

    def __init__(
        self, database: str | Path, *, service_id: str, service_epoch: int, cluster_id: str,
        key_id: str = "local-candidate-key", trust_revision: int = 1, policy_revision: int = 1,
    ) -> None:
        self.database = str(database)
        self.service_id = _identity(service_id, "service_id")
        self.service_epoch = _integer(service_epoch, "service_epoch", 1)
        self.cluster_id = _identity(cluster_id, "cluster_id")
        self.key_id = _identity(key_id, "key_id")
        self.trust_revision = _integer(trust_revision, "trust_revision", 1)
        self.policy_revision = _integer(policy_revision, "policy_revision", 1)
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS root_meta (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    service_id TEXT NOT NULL,
                    service_epoch INTEGER NOT NULL,
                    cluster_id TEXT NOT NULL,
                    root_position INTEGER NOT NULL,
                    root_digest TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS namespace_heads (
                    witness_id TEXT NOT NULL,
                    namespace_id TEXT NOT NULL,
                    namespace_generation TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    record_digest TEXT NOT NULL,
                    PRIMARY KEY(witness_id, namespace_id, namespace_generation)
                );
                CREATE TABLE IF NOT EXISTS root_requests (
                    request_id TEXT PRIMARY KEY,
                    service_id TEXT NOT NULL,
                    service_epoch INTEGER NOT NULL,
                    cluster_id TEXT NOT NULL,
                    witness_id TEXT NOT NULL,
                    namespace_id TEXT NOT NULL,
                    namespace_generation TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    request_digest TEXT NOT NULL,
                    request_json BLOB NOT NULL,
                    status TEXT NOT NULL,
                    envelope_ref TEXT,
                    envelope_digest TEXT,
                    namespace_sequence INTEGER,
                    record_digest TEXT,
                    root_position INTEGER,
                    previous_root_digest TEXT,
                    commit_digest TEXT,
                    rejection_code TEXT
                );
                CREATE TABLE IF NOT EXISTS root_log (
                    position INTEGER PRIMARY KEY,
                    commit_id TEXT NOT NULL UNIQUE,
                    previous_root_digest TEXT NOT NULL,
                    commit_digest TEXT NOT NULL,
                    commit_json BLOB NOT NULL
                );
                """
            )
            row = connection.execute(
                "SELECT service_id, service_epoch, cluster_id FROM root_meta WHERE singleton=1"
            ).fetchone()
            if row is None:
                connection.execute(
                    """INSERT INTO root_meta
                       (singleton, service_id, service_epoch, cluster_id, root_position, root_digest)
                       VALUES(1,?,?,?,?,?)""",
                    (self.service_id, self.service_epoch, self.cluster_id, 0, ZERO),
                )
            elif row != (self.service_id, self.service_epoch, self.cluster_id):
                raise RootGenerationMismatch("constructor identity differs from persisted active Root generation")

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.database, timeout=15, isolation_level=None)
        try:
            connection.execute("PRAGMA busy_timeout=15000")
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA synchronous=FULL")
            yield connection
        finally:
            connection.close()

    def _assert_active(self, connection: sqlite3.Connection) -> None:
        row = connection.execute(
            "SELECT service_id, service_epoch, cluster_id FROM root_meta WHERE singleton=1"
        ).fetchone()
        if row != (self.service_id, self.service_epoch, self.cluster_id):
            raise RootGenerationMismatch("caller is not pinned to the active Root service generation")

    @staticmethod
    def _request_from_row(row: tuple[Any, ...]) -> dict[str, Any]:
        names = (
            "request_id", "service_id", "service_epoch", "cluster_id", "witness_id",
            "namespace_id", "namespace_generation", "operation", "request_digest",
            "request_json", "status", "envelope_ref", "envelope_digest",
            "namespace_sequence", "record_digest", "root_position",
            "previous_root_digest", "commit_digest", "rejection_code",
        )
        result = dict(zip(names, row))
        result["service_epoch"] = int(result["service_epoch"])
        canonical_request = _decode_json(bytes(result.pop("request_json")))
        result["request"] = canonical_request
        # Flatten the immutable request envelope for the state-machine helpers.
        for key, value in canonical_request.items():
            result.setdefault(key, value)
        return result

    def _select_request(self, connection: sqlite3.Connection, request_id: str) -> dict[str, Any]:
        row = connection.execute(
            """SELECT request_id, service_id, service_epoch, cluster_id, witness_id,
                      namespace_id, namespace_generation, operation, request_digest,
                      request_json, status, envelope_ref, envelope_digest,
                      namespace_sequence, record_digest, root_position,
                      previous_root_digest, commit_digest, rejection_code
               FROM root_requests WHERE request_id=?""",
            (request_id,),
        ).fetchone()
        if row is None:
            raise RootCommitError("request ID is unknown to the Root")
        return self._request_from_row(row)

    def prepare_request(
        self, *, request_id: str, witness_id: str, namespace_id: str,
        namespace_generation: str, operation: str, expected_sequence: int,
        expected_record_digest: str, payload: Mapping[str, Any],
    ) -> dict[str, Any]:
        rid = _identity(request_id, "request_id")
        request = build_root_request(
            service_id=self.service_id, service_epoch=self.service_epoch, cluster_id=self.cluster_id,
            key_id=self.key_id, trust_revision=self.trust_revision, policy_revision=self.policy_revision,
            witness_id=witness_id, namespace_id=namespace_id,
            namespace_generation=namespace_generation, operation=operation,
            expected_sequence=expected_sequence, expected_record_digest=expected_record_digest,
            payload=payload,
        )
        wid, ns, generation, op = (
            request["witness_id"], request["namespace_id"],
            request["namespace_generation"], request["operation"],
        )
        raw = _canonical(request)
        request_digest = root_request_digest(request)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._assert_active(connection)
            existing = connection.execute(
                "SELECT request_digest, service_id, service_epoch, cluster_id FROM root_requests WHERE request_id=?",
                (rid,),
            ).fetchone()
            if existing:
                if existing[0] != request_digest:
                    connection.rollback()
                    raise RootCommitConflict("IDEMPOTENCY_KEY_REUSE")
                if existing[1:] != (self.service_id, self.service_epoch, self.cluster_id):
                    connection.rollback()
                    raise RootGenerationMismatch("request ID belongs to a different service generation")
                connection.commit()
                return self._get_request(rid)
            connection.execute(
                """INSERT INTO root_requests
                   (request_id, service_id, service_epoch, cluster_id, witness_id, namespace_id,
                    namespace_generation, operation, request_digest, request_json, status)
                   VALUES(?,?,?,?,?,?,?,?,?,?,'PREPARED')""",
                (rid, self.service_id, self.service_epoch, self.cluster_id, wid, ns,
                 generation, op, request_digest, raw),
            )
            connection.commit()
        return self._get_request(rid)

    def _get_request(self, request_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            return self._select_request(connection, request_id)

    def _envelope_from_request(self, request: Mapping[str, Any]) -> dict[str, Any]:
        body = {
            "format": FORMAT, "service_id": request["service_id"],
            "service_epoch": request["service_epoch"], "cluster_id": request["cluster_id"],
            "witness_id": request["witness_id"], "namespace_id": request["namespace_id"],
            "namespace_generation": request["namespace_generation"],
            "sequence": request["expected_sequence"] + 1,
            "previous_record_digest": request["expected_record_digest"],
            "operation": request["operation"], "request_id": request["request_id"],
            "request_digest": request["request_digest"], "payload": request["payload"],
            "key_id": request["key_id"], "trust_revision": request["trust_revision"],
            "policy_revision": request["policy_revision"],
        }
        record_digest = _digest(RECORD_DOMAIN, body)
        record = dict(body, record_digest=record_digest)
        candidate_claim = {
            "service_id": request["service_id"], "service_epoch": request["service_epoch"],
            "cluster_id": request["cluster_id"], "namespace_id": request["namespace_id"],
            "namespace_generation": request["namespace_generation"],
            "request_id": request["request_id"], "request_digest": request["request_digest"],
            "operation": request["operation"], "sequence": record["sequence"],
            "previous_record_digest": record["previous_record_digest"],
            "record_digest": record_digest, "key_id": request["key_id"],
            "trust_revision": request["trust_revision"], "policy_revision": request["policy_revision"],
        }
        # Persist only the immutable canonical request, never mutable Root row metadata.
        return {
            "envelope_version": 1, "request": dict(request["request"]), "record": record,
            "candidate_receipt_claim": candidate_claim,
        }

    def build_envelope(self, request_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            connection.execute("BEGIN")
            self._assert_active(connection)
            request = self._select_request(connection, request_id)
            connection.commit()
        status = request["status"]
        can_rebuild = (
            status in {"PREPARED", "ENVELOPE_BOUND", "ROOT_COMMITTED_PENDING_CONTINUITY"}
            or (
                status in {"REJECTED", "ABORTED"}
                and request["envelope_ref"] is not None
                and request["envelope_digest"] is not None
            )
        )
        if not can_rebuild:
            raise RootCommitConflict("an envelope cannot be built for this request state")
        # The envelope is a pure function of the immutable canonical request.
        # A delayed concurrent recovery can safely reconstruct it after another
        # coordinator has already bound or committed that exact request.
        return self._envelope_from_request(request)

    def bind_envelope(self, request_id: str, reference: EnvelopeReference) -> dict[str, Any]:
        if not isinstance(reference, EnvelopeReference) or reference.uri != "sha256:" + reference.digest:
            raise RootCommitError("invalid immutable envelope reference")
        if reference.version != reference.digest:
            raise RootCommitError("archive version must be the immutable content digest")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._assert_active(connection)
            request = self._select_request(connection, request_id)
            bound_reference = (request["envelope_ref"], request["envelope_digest"])
            exact_reference = (reference.uri, reference.digest)
            if request["status"] in {
                "ENVELOPE_BOUND", "ROOT_COMMITTED_PENDING_CONTINUITY", "REJECTED", "ABORTED"
            } and bound_reference == exact_reference:
                # Concurrent recovery may reach BindEnvelope after another
                # coordinator has already advanced the same immutable request.
                # Exact replay is a no-op; it never changes a later state.
                connection.commit()
                return self._get_request(request_id)
            if request["envelope_ref"] is not None or request["envelope_digest"] is not None:
                connection.rollback()
                raise RootCommitIntegrityError("reservation is already bound to another envelope")
            if request["status"] != "PREPARED":
                connection.rollback()
                raise RootCommitConflict("request is not in PREPARED state")
            connection.execute(
                """UPDATE root_requests SET status='ENVELOPE_BOUND',
                   envelope_ref=?, envelope_digest=? WHERE request_id=?""",
                (reference.uri, reference.digest, request_id),
            )
            connection.commit()
        return self._get_request(request_id)

    def abort_request(self, request_id: str) -> dict[str, Any]:
        """Retain an ABORTED tombstone; cancellation is allowed only before Root commit."""
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._assert_active(connection)
            request = self._select_request(connection, request_id)
            if request["status"] == "ABORTED":
                connection.commit()
                return request
            if request["status"] not in {"PREPARED", "ENVELOPE_BOUND"}:
                connection.rollback()
                raise RootCommitConflict("a request cannot be aborted after Root commit or terminal rejection")
            connection.execute(
                "UPDATE root_requests SET status='ABORTED', rejection_code='GOVERNANCE_ABORT' WHERE request_id=?",
                (request_id,),
            )
            connection.commit()
        return self._get_request(request_id)

    def commit_cas(self, request_id: str, archive: ImmutableEnvelopeArchive) -> dict[str, Any]:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._assert_active(connection)
            request = self._select_request(connection, request_id)
            if request["status"] == "ROOT_COMMITTED_PENDING_CONTINUITY":
                connection.commit()
                return request
            if request["status"] == "REJECTED":
                connection.commit()
                return request
            if request["status"] != "ENVELOPE_BOUND":
                connection.rollback()
                raise RootCommitConflict("CommitCAS requires ENVELOPE_BOUND")
            envelope = archive.read(request["envelope_ref"])
            expected_envelope = self._envelope_from_request(request)
            if _canonical(envelope) != _canonical(expected_envelope):
                connection.rollback()
                raise RootCommitIntegrityError("archive envelope does not match the immutable Root request")
            head = connection.execute(
                """SELECT sequence, record_digest FROM namespace_heads
                   WHERE witness_id=? AND namespace_id=? AND namespace_generation=?""",
                (request["witness_id"], request["namespace_id"], request["namespace_generation"]),
            ).fetchone()
            current_sequence, current_digest = (0, ZERO) if head is None else (int(head[0]), str(head[1]))
            if (
                current_sequence != request["request"]["expected_sequence"]
                or current_digest != request["request"]["expected_record_digest"]
            ):
                connection.execute(
                    "UPDATE root_requests SET status='REJECTED', rejection_code='CAS_CONFLICT' WHERE request_id=?",
                    (request_id,),
                )
                connection.commit()
                return self._get_request(request_id)
            meta = connection.execute(
                "SELECT root_position, root_digest FROM root_meta WHERE singleton=1"
            ).fetchone()
            root_position, previous_root_digest = int(meta[0]) + 1, str(meta[1])
            record = envelope["record"]
            commit_body = {
                "format": FORMAT, "root_position": root_position,
                "previous_root_digest": previous_root_digest, "commit_id": request_id,
                "service_id": request["service_id"], "service_epoch": request["service_epoch"],
                "cluster_id": request["cluster_id"], "witness_id": request["witness_id"],
                "namespace_id": request["namespace_id"],
                "namespace_generation": request["namespace_generation"],
                "request_digest": request["request_digest"],
                "envelope_ref": request["envelope_ref"],
                "envelope_digest": request["envelope_digest"],
                "namespace_sequence": record["sequence"], "record_digest": record["record_digest"],
            }
            commit_digest = _digest(ROOT_COMMIT_DOMAIN, commit_body)
            commit_json = _canonical(dict(commit_body, commit_digest=commit_digest))
            connection.execute(
                """INSERT INTO root_log
                   (position, commit_id, previous_root_digest, commit_digest, commit_json)
                   VALUES(?,?,?,?,?)""",
                (root_position, request_id, previous_root_digest, commit_digest, commit_json),
            )
            connection.execute(
                """INSERT INTO namespace_heads
                   (witness_id, namespace_id, namespace_generation, sequence, record_digest)
                   VALUES(?,?,?,?,?)
                   ON CONFLICT(witness_id, namespace_id, namespace_generation)
                   DO UPDATE SET sequence=excluded.sequence, record_digest=excluded.record_digest""",
                (request["witness_id"], request["namespace_id"], request["namespace_generation"],
                 record["sequence"], record["record_digest"]),
            )
            connection.execute(
                """UPDATE root_meta SET root_position=?, root_digest=? WHERE singleton=1""",
                (root_position, commit_digest),
            )
            connection.execute(
                """UPDATE root_requests SET status='ROOT_COMMITTED_PENDING_CONTINUITY',
                   namespace_sequence=?, record_digest=?, root_position=?,
                   previous_root_digest=?, commit_digest=? WHERE request_id=?""",
                (record["sequence"], record["record_digest"], root_position,
                 previous_root_digest, commit_digest, request_id),
            )
            connection.commit()
        return self._get_request(request_id)

    def get_commit_proof(self, request_id: str) -> dict[str, Any]:
        request = self._get_request(request_id)
        if request["status"] not in {"ROOT_COMMITTED_PENDING_CONTINUITY", "COMMITTED"}:
            raise RootCommitConflict("request has no Root commit to anchor")
        return {
            "root_position": request["root_position"], "commit_id": request_id,
            "commit_digest": request["commit_digest"],
            "previous_root_digest": request["previous_root_digest"],
        }

    def list_commit_proofs(
        self, *, after_position: int, limit: int,
    ) -> tuple[int, tuple[dict[str, Any], ...]]:
        """Return a bounded, contiguous Root-log slice after a durable cursor."""
        cursor = _integer(after_position, "after_position")
        count = _integer(limit, "limit", 1)
        if count > 1024:
            raise RootCommitError("limit must not exceed 1024")
        with self._connect() as connection:
            connection.execute("BEGIN")
            meta = connection.execute(
                "SELECT root_position, root_digest FROM root_meta WHERE singleton=1"
            ).fetchone()
            root_position, root_digest = int(meta[0]), str(meta[1])
            if cursor > root_position:
                connection.rollback()
                raise RootCommitError("after_position is ahead of the Root high-water")
            rows = connection.execute(
                """SELECT position, commit_id, previous_root_digest, commit_digest, commit_json
                   FROM root_log WHERE position>? ORDER BY position LIMIT ?""",
                (cursor, count),
            ).fetchall()
            connection.commit()
        proofs: list[dict[str, Any]] = []
        expected_position = cursor + 1
        for row in rows:
            position = int(row[0])
            if position != expected_position:
                raise RootLogIntegrityError("Root proof slice contains a position gap")
            commit = _decode_json(bytes(row[4]))
            commit_digest = commit.pop("commit_digest", None)
            if (
                commit.get("root_position") != position
                or commit.get("commit_id") != row[1]
                or commit.get("previous_root_digest") != row[2]
                or commit_digest != row[3]
                or _digest(ROOT_COMMIT_DOMAIN, commit) != row[3]
            ):
                raise RootLogIntegrityError("Root proof slice contains invalid commit evidence")
            proofs.append({
                "root_position": position,
                "commit_id": str(row[1]),
                "commit_digest": str(row[3]),
                "previous_root_digest": str(row[2]),
            })
            expected_position += 1
        if rows and int(rows[-1][0]) > root_position:
            raise RootLogIntegrityError("Root proof slice exceeds declared Root high-water")
        if root_position < cursor:
            raise RootCommitIntegrityError("Root high-water is behind the requested continuity cursor")
        return root_position, tuple(proofs)

    def get_request_status(
        self, request_id: str, *, expected_service_id: str, expected_service_epoch: int,
        expected_cluster_id: str, continuity: SQLiteRootContinuityAnchor,
    ) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """SELECT request_id, service_id, service_epoch, cluster_id, witness_id,
                          namespace_id, namespace_generation, operation, request_digest,
                          request_json, status, envelope_ref, envelope_digest,
                          namespace_sequence, record_digest, root_position,
                          previous_root_digest, commit_digest, rejection_code
                   FROM root_requests WHERE request_id=?""",
                (request_id,),
            ).fetchone()
            active = connection.execute(
                "SELECT service_id, service_epoch, cluster_id FROM root_meta WHERE singleton=1"
            ).fetchone()
        if row is None:
            if active != (expected_service_id, expected_service_epoch, expected_cluster_id):
                raise RootGenerationMismatch("NotFound is not authoritative for a retired or unknown generation")
            return None
        request = self._request_from_row(row)
        if (request["service_id"], request["service_epoch"], request["cluster_id"]) != (
            expected_service_id, expected_service_epoch, expected_cluster_id
        ):
            raise RootGenerationMismatch("request belongs to a different service generation")
        if request["status"] == "ROOT_COMMITTED_PENDING_CONTINUITY":
            proof = self.get_commit_proof(request_id)
            if continuity.contains(proof):
                request["status"] = "COMMITTED"
        return request

    def get_head(self, witness_id: str, namespace_id: str, namespace_generation: str) -> tuple[int, str]:
        with self._connect() as connection:
            row = connection.execute(
                """SELECT sequence, record_digest FROM namespace_heads
                   WHERE witness_id=? AND namespace_id=? AND namespace_generation=?""",
                (witness_id, namespace_id, namespace_generation),
            ).fetchone()
        return (0, ZERO) if row is None else (int(row[0]), str(row[1]))

    def get_confirmed_head(
        self, witness_id: str, namespace_id: str, namespace_generation: str,
        continuity: SQLiteRootContinuityAnchor,
    ) -> tuple[int, str]:
        """Return a client-usable head only when its latest Root commit is anchored."""
        self.verify_against_continuity(continuity)
        head = self.get_head(witness_id, namespace_id, namespace_generation)
        with self._connect() as connection:
            row = connection.execute(
                """SELECT request_id, root_position, commit_digest, previous_root_digest
                   FROM root_requests
                   WHERE witness_id=? AND namespace_id=? AND namespace_generation=?
                     AND root_position IS NOT NULL
                   ORDER BY root_position DESC LIMIT 1""",
                (witness_id, namespace_id, namespace_generation),
            ).fetchone()
        if row is None:
            return head
        proof = {
            "commit_id": row[0], "root_position": int(row[1]),
            "commit_digest": row[2], "previous_root_digest": row[3],
        }
        if not continuity.contains(proof):
            raise RootCommitConflict("OUTCOME_UNKNOWN: namespace head includes an unanchored Root commit")
        return head

    def rotate_generation(self, *, new_service_epoch: int, new_cluster_id: str) -> None:
        epoch = _integer(new_service_epoch, "new_service_epoch", self.service_epoch + 1)
        cluster = _identity(new_cluster_id, "new_cluster_id")
        if cluster == self.cluster_id:
            raise RootCommitError("a new epoch requires a new cluster identity")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._assert_active(connection)
            connection.execute(
                "UPDATE root_meta SET service_epoch=?, cluster_id=? WHERE singleton=1",
                (epoch, cluster),
            )
            connection.commit()

    def verify_against_continuity(self, continuity: SQLiteRootContinuityAnchor) -> tuple[int, str]:
        continuity_position, _ = continuity.verify_chain()
        with self._connect() as connection:
            meta = connection.execute(
                "SELECT root_position, root_digest FROM root_meta WHERE singleton=1"
            ).fetchone()
            entries = connection.execute(
                """SELECT position, commit_id, previous_root_digest, commit_digest, commit_json
                   FROM root_log ORDER BY position"""
            ).fetchall()
        root_position, root_digest = int(meta[0]), str(meta[1])
        previous_digest = ZERO
        position = 0
        by_position: dict[int, tuple[str, str, str]] = {}
        for row in entries:
            position += 1
            if int(row[0]) != position or row[2] != previous_digest:
                raise RootLogIntegrityError("Root log sequence or predecessor is invalid")
            commit = _decode_json(bytes(row[4]))
            commit_digest = commit.pop("commit_digest", None)
            if commit_digest != row[3] or _digest(ROOT_COMMIT_DOMAIN, commit) != row[3]:
                raise RootLogIntegrityError("Root log commit digest is invalid")
            by_position[position] = (row[1], row[3], row[2])
            previous_digest = row[3]
        if root_position != position or root_digest != previous_digest:
            raise RootLogIntegrityError("Root high-water does not match its immutable commit log")
        if root_position < continuity_position:
            raise RootBehindAnchorError("Root was restored behind an acknowledged continuity position")
        for anchored_position in range(1, continuity_position + 1):
            anchor_entry = continuity.get_entry(anchored_position)
            if by_position.get(anchored_position) != (
                anchor_entry["commit_id"], anchor_entry["commit_digest"],
                anchor_entry["root_previous_digest"],
            ):
                raise RootAnchorDivergenceError("Root log differs from its independent continuity anchor")
        return root_position, root_digest


class SQLiteServingProjection:
    """Rebuildable local projection; never an authority for commit success."""

    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS projection_heads (
                    witness_id TEXT NOT NULL, namespace_id TEXT NOT NULL,
                    namespace_generation TEXT NOT NULL, sequence INTEGER NOT NULL,
                    record_digest TEXT NOT NULL, root_position INTEGER NOT NULL,
                    record_json BLOB NOT NULL,
                    PRIMARY KEY(witness_id, namespace_id, namespace_generation)
                )"""
            )

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.database, timeout=15, isolation_level=None)
        try:
            connection.execute("PRAGMA busy_timeout=15000")
            connection.execute("PRAGMA synchronous=FULL")
            yield connection
        finally:
            connection.close()

    def apply(self, envelope: Mapping[str, Any], root_position: int) -> None:
        record = dict(envelope["record"])
        witness_id, namespace_id = record["witness_id"], record["namespace_id"]
        namespace_generation = record["namespace_generation"]
        sequence, digest = int(record["sequence"]), record["record_digest"]
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute(
                """SELECT sequence, record_digest, root_position FROM projection_heads
                   WHERE witness_id=? AND namespace_id=? AND namespace_generation=?""",
                (witness_id, namespace_id, namespace_generation),
            ).fetchone()
            if current and int(current[0]) == sequence and current[1] == digest:
                connection.commit()
                return
            current_sequence, current_digest, current_position = (
                (0, ZERO, 0) if current is None else (int(current[0]), current[1], int(current[2]))
            )
            if (
                sequence != current_sequence + 1
                or record["previous_record_digest"] != current_digest
                or root_position <= current_position
            ):
                connection.rollback()
                raise RootCommitConflict("projection replay is not the exact next record")
            connection.execute(
                """INSERT INTO projection_heads
                   (witness_id, namespace_id, namespace_generation, sequence,
                    record_digest, root_position, record_json)
                   VALUES(?,?,?,?,?,?,?)
                   ON CONFLICT(witness_id, namespace_id, namespace_generation)
                   DO UPDATE SET sequence=excluded.sequence, record_digest=excluded.record_digest,
                                 root_position=excluded.root_position, record_json=excluded.record_json""",
                (witness_id, namespace_id, namespace_generation, sequence, digest,
                 root_position, _canonical(record)),
            )
            connection.commit()

    def get_head(self, witness_id: str, namespace_id: str, namespace_generation: str) -> tuple[int, str, int]:
        with self._connect() as connection:
            row = connection.execute(
                """SELECT sequence, record_digest, root_position FROM projection_heads
                   WHERE witness_id=? AND namespace_id=? AND namespace_generation=?""",
                (witness_id, namespace_id, namespace_generation),
            ).fetchone()
        return (0, ZERO, 0) if row is None else (int(row[0]), str(row[1]), int(row[2]))


class RootContinuityBacklogState(str, Enum):
    VERIFIED_DRAINED = "VERIFIED_DRAINED"
    VERIFIED_BACKLOG = "VERIFIED_BACKLOG"


@dataclass(frozen=True)
class RootContinuityBacklogSnapshot:
    """Read-only Root/Anchor high-water observation after full-chain verification."""

    state: RootContinuityBacklogState
    root_head_position: int
    anchor_head_position: int
    pending_commits: int
    first_unanchored_position: int | None
    maximum_batch_size: int

    @property
    def drained(self) -> bool:
        return self.pending_commits == 0


@dataclass(frozen=True)
class RootContinuityBatchResult:
    """Durable progress observed by one bounded Root-to-Continuity reconciliation pass."""

    start_position: int
    end_position: int
    root_head_position: int
    reconciled_positions: tuple[int, ...]
    remaining_commits: int
    batch_limit: int

    @property
    def complete(self) -> bool:
        return self.remaining_commits == 0

    @property
    def more_pending(self) -> bool:
        return self.remaining_commits > 0

    @property
    def first_unanchored_position(self) -> int | None:
        return self.end_position + 1 if self.remaining_commits else None

    @property
    def state(self) -> RootContinuityBacklogState:
        return (
            RootContinuityBacklogState.VERIFIED_DRAINED
            if self.complete else RootContinuityBacklogState.VERIFIED_BACKLOG
        )


class RootContinuityReconciler:
    """Ordered, bounded and restartable Root-log-to-Continuity backlog worker."""

    MAX_BATCH_SIZE = 1024

    def __init__(
        self, root: SQLiteRootAuthority, continuity: SQLiteRootContinuityAnchor,
    ) -> None:
        self.root = root
        self.continuity = continuity

    @staticmethod
    def _same_proof(entry: Mapping[str, Any], proof: Mapping[str, Any]) -> bool:
        return (
            entry.get("position") == proof.get("root_position")
            and entry.get("commit_id") == proof.get("commit_id")
            and entry.get("commit_digest") == proof.get("commit_digest")
            and entry.get("root_previous_digest") == proof.get("previous_root_digest")
        )

    def inspect_backlog(self) -> RootContinuityBacklogSnapshot:
        """Read-only preflight: verify both complete chains and report the ordered suffix.

        Anchor head is sampled before Root verification. If another worker advances
        the Anchor during this call, the snapshot may conservatively over-report the
        remaining suffix; callers can inspect again. It never writes to either authority.
        """
        anchor_position, _ = self.continuity.head()
        root_position, _ = self.root.verify_against_continuity(self.continuity)
        if root_position < anchor_position:
            raise RootBehindAnchorError(
                "Root high-water is behind the sampled acknowledged Anchor position"
            )
        pending = root_position - anchor_position
        return RootContinuityBacklogSnapshot(
            state=(
                RootContinuityBacklogState.VERIFIED_DRAINED
                if pending == 0 else RootContinuityBacklogState.VERIFIED_BACKLOG
            ),
            root_head_position=root_position,
            anchor_head_position=anchor_position,
            pending_commits=pending,
            first_unanchored_position=anchor_position + 1 if pending else None,
            maximum_batch_size=self.MAX_BATCH_SIZE,
        )

    def _append_or_confirm(self, proof: Mapping[str, Any]) -> None:
        try:
            self.continuity.append(proof)
            return
        except RootContinuityGap:
            # A concurrent worker may have advanced the same durable prefix
            # after this worker read its cursor. Accept only the exact entry.
            head_position, _ = self.continuity.head()
            position = int(proof["root_position"])
            if head_position < position:
                raise
            entry = self.continuity.get_entry(position)
            if not self._same_proof(entry, proof):
                raise RootContinuityEvidenceConflict(
                    "concurrent continuity progress contains different Root evidence"
                )

    def run_once(
        self, *, batch_size: int = 32, crash_after: int | None = None,
    ) -> RootContinuityBatchResult:
        """Reconcile at most batch_size Root positions; cursor is the durable anchor head.

        crash_after is a test-only deterministic interruption after the Nth proof
        in this batch has been confirmed in the continuity ledger.
        """
        size = _integer(batch_size, "batch_size", 1)
        if size > self.MAX_BATCH_SIZE:
            raise RootCommitError(
                f"batch_size must not exceed {self.MAX_BATCH_SIZE}"
            )
        if crash_after is not None:
            crash_after = _integer(crash_after, "crash_after", 1)
            if crash_after > size:
                raise RootCommitError("crash_after must not exceed batch_size")

        # Read-only preflight validates both chains before deriving the cursor.
        before = self.inspect_backlog()
        start_position = before.anchor_head_position
        _, proofs = self.root.list_commit_proofs(
            after_position=start_position, limit=size
        )
        reconciled: list[int] = []
        for proof in proofs:
            self._append_or_confirm(proof)
            reconciled.append(int(proof["root_position"]))
            if crash_after is not None and len(reconciled) == crash_after:
                raise SimulatedCrash(
                    "simulated continuity reconciliation interruption after "
                    f"Root position {proof['root_position']}"
                )

        # Reinspect both full chains; progress by another local worker is included.
        after = self.inspect_backlog()
        return RootContinuityBatchResult(
            start_position=start_position,
            end_position=after.anchor_head_position,
            root_head_position=after.root_head_position,
            reconciled_positions=tuple(reconciled),
            remaining_commits=after.pending_commits,
            batch_limit=size,
        )


class RootCommitCoordinator:
    """Coordinates the local Root, immutable archive, continuity anchor and projection fakes."""

    CRASH_POINTS = {
        "after_prepare", "after_archive_write", "after_bind", "after_root_commit",
        "after_continuity_append", "after_projection",
    }

    def __init__(
        self, root: SQLiteRootAuthority, archive: ImmutableEnvelopeArchive,
        continuity: SQLiteRootContinuityAnchor, projection: SQLiteServingProjection,
    ) -> None:
        self.root, self.archive, self.continuity, self.projection = root, archive, continuity, projection

    @staticmethod
    def _crash(crash_at: str | None, point: str) -> None:
        if crash_at == point:
            raise SimulatedCrash("simulated process crash at " + point)

    def get_confirmed_head(
        self, witness_id: str, namespace_id: str, namespace_generation: str,
    ) -> tuple[int, str]:
        return self.root.get_confirmed_head(
            witness_id, namespace_id, namespace_generation, self.continuity
        )

    def submit(
        self, *, request_id: str, witness_id: str, namespace_id: str,
        namespace_generation: str, expected_sequence: int,
        expected_record_digest: str, payload: Mapping[str, Any],
        operation: str = "AdvanceCAS", crash_at: str | None = None,
    ) -> dict[str, Any]:
        if crash_at is not None and crash_at not in self.CRASH_POINTS:
            raise RootCommitError("unknown crash injection point")
        self.root.prepare_request(
            request_id=request_id, witness_id=witness_id, namespace_id=namespace_id,
            namespace_generation=namespace_generation, operation=operation,
            expected_sequence=expected_sequence, expected_record_digest=expected_record_digest,
            payload=payload,
        )
        self._crash(crash_at, "after_prepare")
        return self.recover(request_id, crash_at=crash_at)

    def recover(self, request_id: str, *, crash_at: str | None = None) -> dict[str, Any]:
        if crash_at is not None and crash_at not in self.CRASH_POINTS:
            raise RootCommitError("unknown crash injection point")
        request = self.root._get_request(request_id)
        if request["status"] == "PREPARED":
            envelope = self.root.build_envelope(request_id)
            reference = self.archive.put_if_absent(envelope)
            self._crash(crash_at, "after_archive_write")
            self.root.bind_envelope(request_id, reference)
            self._crash(crash_at, "after_bind")
            request = self.root._get_request(request_id)
        if request["status"] == "ENVELOPE_BOUND":
            request = self.root.commit_cas(request_id, self.archive)
            if request["status"] == "ROOT_COMMITTED_PENDING_CONTINUITY":
                self._crash(crash_at, "after_root_commit")
        if request["status"] == "ROOT_COMMITTED_PENDING_CONTINUITY":
            proof = self.root.get_commit_proof(request_id)
            self.continuity.append(proof)
            self._crash(crash_at, "after_continuity_append")
            request = self.root._get_request(request_id)
        if request["status"] == "ROOT_COMMITTED_PENDING_CONTINUITY":
            proof = self.root.get_commit_proof(request_id)
            if not self.continuity.contains(proof):
                raise RootCommitIntegrityError("Root commit lacks matching continuity evidence")
            request = self.root._get_request(request_id)
        if request["status"] in {"ROOT_COMMITTED_PENDING_CONTINUITY", "COMMITTED"}:
            proof = self.root.get_commit_proof(request_id)
            if not self.continuity.contains(proof):
                raise RootCommitIntegrityError("cannot project a Root commit before continuity confirmation")
            envelope = self.archive.read(request["envelope_ref"])
            self.projection.apply(envelope, int(request["root_position"]))
            self._crash(crash_at, "after_projection")
        return self.root.get_request_status(
            request_id, expected_service_id=request["service_id"],
            expected_service_epoch=request["service_epoch"],
            expected_cluster_id=request["cluster_id"], continuity=self.continuity,
        )


__all__ = [
    "EnvelopeReference", "ImmutableEnvelopeArchive", "RootCommitConflict",
    "RootCommitCoordinator", "RootCommitError", "RootCommitIntegrityError",
    "RootContinuityGap", "RootGenerationMismatch", "SQLiteRootAuthority",
    "SQLiteRootContinuityAnchor",
    "RootContinuityAnchorIntegrityError", "RootContinuityEvidenceConflict",
    "RootBehindAnchorError", "RootAnchorDivergenceError", "RootLogIntegrityError",
    "RootContinuityFailureCode", "RootContinuityFailureClassification",
    "RootContinuityBacklogState", "RootContinuityBacklogSnapshot",
    "RootContinuityBatchResult", "RootContinuityReconciler",
    "classify_root_continuity_failure",
    "build_root_request", "root_request_digest",
    "SQLiteServingProjection", "SimulatedCrash", "ZERO",
]
