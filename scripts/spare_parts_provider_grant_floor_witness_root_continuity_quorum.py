#!/usr/bin/env python3
"""Local reference model for quorum-signed Root/Continuity high-water checkpoints.

This module is NOT Raft/Paxos, a remote quorum service, WORM, or an independently
administered failure domain. Each member vote is stored in a separate local SQLite
file and signed with a caller-supplied Ed25519 key. Verifiers must pin the latest
checkpoint position/digest outside the rollbackable databases.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Iterable, Mapping

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

_CHECKPOINT_FORMAT = "cnc-root-continuity-quorum-checkpoint-v1"
_VOTE_FORMAT = "cnc-root-continuity-quorum-vote-v1"
_CERTIFICATE_FORMAT = "cnc-root-continuity-quorum-certificate-v1"
_CHECKPOINT_DOMAIN = b"cnc-root-continuity-quorum-checkpoint-v1\x00"
_VOTE_DOMAIN = b"cnc-root-continuity-quorum-vote-v1\x00"
_CERTIFICATE_DOMAIN = b"cnc-root-continuity-quorum-certificate-v1\x00"
_ZERO = "0" * 64
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_HEX_RE = re.compile(r"[0-9a-f]{64}\Z")
_NAMESPACE = re.compile(r"/cnc/migration/isolated/[A-Za-z0-9][A-Za-z0-9._-]{0,63}/\Z")
_CHECKPOINT_FIELDS = frozenset({
    "format", "membership_epoch", "position", "witness_id", "namespace_id",
    "namespace_generation", "service_id", "service_epoch", "cluster_id",
    "root_position", "root_commit_id", "root_commit_digest",
    "root_previous_digest", "continuity_position", "continuity_entry_digest",
    "continuity_previous_digest", "previous_checkpoint_digest",
})
_VOTE_FIELDS = frozenset({
    "format", "member_id", "membership_epoch", "checkpoint_digest", "signature_base64",
})
_CERTIFICATE_FIELDS = frozenset({
    "format", "checkpoint", "checkpoint_digest", "votes", "certificate_digest",
})


class RootContinuityQuorumError(ValueError):
    """Base checkpoint, vote or certificate error."""


class RootContinuityQuorumConflict(RootContinuityQuorumError):
    """Stale CAS, duplicate vote, fork or incompatible checkpoint."""


class RootContinuityQuorumIntegrityError(RootContinuityQuorumError):
    """Persisted member history or signed evidence failed validation."""


class RootContinuityQuorumUnavailable(RootContinuityQuorumError):
    """Not enough distinct valid member votes are available."""


class RootContinuityQuorumRollback(RootContinuityQuorumIntegrityError):
    """A certificate is below or does not extend the externally pinned floor."""


@dataclass(frozen=True)
class RootContinuityQuorumMembership:
    membership_epoch: int
    member_public_keys: Mapping[str, bytes]
    threshold: int | None = None

    def __post_init__(self) -> None:
        epoch = _integer(self.membership_epoch, "membership_epoch", 1)
        if not isinstance(self.member_public_keys, Mapping):
            raise RootContinuityQuorumError("member_public_keys must be a mapping")
        members: dict[str, bytes] = {}
        for raw_id, raw_key in self.member_public_keys.items():
            member_id = _identity(raw_id, "member_id")
            if not isinstance(raw_key, bytes) or len(raw_key) != 32:
                raise RootContinuityQuorumError("member public keys must be 32 raw Ed25519 bytes")
            if member_id in members:
                raise RootContinuityQuorumError("duplicate quorum member identity")
            members[member_id] = raw_key
        if len(members) < 3 or len(members) % 2 == 0:
            raise RootContinuityQuorumError("membership must contain an odd number of at least three members")
        threshold = len(members) // 2 + 1 if self.threshold is None else _integer(
            self.threshold, "threshold", 1)
        if threshold > len(members) or 2 * threshold <= len(members):
            raise RootContinuityQuorumError("threshold must be a strict majority of configured members")
        object.__setattr__(self, "membership_epoch", epoch)
        object.__setattr__(self, "member_public_keys", MappingProxyType(dict(sorted(members.items()))))
        object.__setattr__(self, "threshold", threshold)

    @property
    def member_ids(self) -> tuple[str, ...]:
        return tuple(self.member_public_keys.keys())

    def public_key(self, member_id: str) -> bytes:
        try:
            return self.member_public_keys[_identity(member_id, "member_id")]
        except KeyError as exc:
            raise RootContinuityQuorumIntegrityError("vote signer is not in the pinned membership") from exc


@dataclass(frozen=True)
class VerifiedRootContinuityQuorumCertificate:
    position: int
    checkpoint_digest: str
    certificate_digest: str
    voter_ids: tuple[str, ...]
    checkpoint: Mapping[str, Any]


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise RootContinuityQuorumError(f"{field} has invalid identity syntax")
    return value


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum or value > (1 << 63) - 1:
        raise RootContinuityQuorumError(f"{field} must be a bounded integer")
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _HEX_RE.fullmatch(value):
        raise RootContinuityQuorumError(f"{field} must be lowercase SHA-256 hex")
    return value


def _canonical(value: Any) -> bytes:
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise RootContinuityQuorumError("value is not RFC 8785 canonicalizable") from exc


def _domain_digest(domain: bytes, value: Any) -> str:
    return hashlib.sha256(domain + _canonical(value)).hexdigest()


def _decode_object(raw: bytes | str, field: str) -> dict[str, Any]:
    try:
        encoded = raw.encode("utf-8") if isinstance(raw, str) else raw
        value = json.loads(encoded.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise RootContinuityQuorumIntegrityError(f"{field} is not strict JSON") from exc
    if not isinstance(value, dict):
        raise RootContinuityQuorumIntegrityError(f"{field} must be a JSON object")
    return value


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _private_key(value: Ed25519PrivateKey | bytes) -> Ed25519PrivateKey:
    if isinstance(value, Ed25519PrivateKey):
        return value
    if isinstance(value, bytes) and len(value) == 32:
        return Ed25519PrivateKey.from_private_bytes(value)
    raise RootContinuityQuorumError("member signing key must be an Ed25519 private key")


def _raw_public_key(private_key: Ed25519PrivateKey) -> bytes:
    return private_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def _normalise_checkpoint(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != _CHECKPOINT_FIELDS:
        raise RootContinuityQuorumIntegrityError("checkpoint fields mismatch")
    checkpoint = dict(value)
    if checkpoint["format"] != _CHECKPOINT_FORMAT:
        raise RootContinuityQuorumIntegrityError("unsupported checkpoint format")
    _integer(checkpoint["membership_epoch"], "membership_epoch", 1)
    position = _integer(checkpoint["position"], "position", 1)
    _identity(checkpoint["witness_id"], "witness_id")
    if not isinstance(checkpoint["namespace_id"], str) or not _NAMESPACE.fullmatch(checkpoint["namespace_id"]):
        raise RootContinuityQuorumIntegrityError("checkpoint namespace_id has invalid isolated namespace syntax")
    _identity(checkpoint["namespace_generation"], "namespace_generation")
    _identity(checkpoint["service_id"], "service_id")
    _integer(checkpoint["service_epoch"], "service_epoch", 1)
    _identity(checkpoint["cluster_id"], "cluster_id")
    if _integer(checkpoint["root_position"], "root_position", 1) != position:
        raise RootContinuityQuorumIntegrityError("checkpoint Root position differs from checkpoint position")
    _identity(checkpoint["root_commit_id"], "root_commit_id")
    _digest(checkpoint["root_commit_digest"], "root_commit_digest")
    _digest(checkpoint["root_previous_digest"], "root_previous_digest")
    if _integer(checkpoint["continuity_position"], "continuity_position", 1) != position:
        raise RootContinuityQuorumIntegrityError("checkpoint Continuity position differs from checkpoint position")
    _digest(checkpoint["continuity_entry_digest"], "continuity_entry_digest")
    _digest(checkpoint["continuity_previous_digest"], "continuity_previous_digest")
    _digest(checkpoint["previous_checkpoint_digest"], "previous_checkpoint_digest")
    if position == 1 and checkpoint["previous_checkpoint_digest"] != _ZERO:
        raise RootContinuityQuorumIntegrityError("first checkpoint must extend the zero predecessor")
    return checkpoint


def root_continuity_checkpoint_digest(checkpoint: Mapping[str, Any]) -> str:
    normalised = _normalise_checkpoint(checkpoint)
    return _domain_digest(_CHECKPOINT_DOMAIN, normalised)


def build_root_continuity_checkpoint(
    root: Any,
    continuity: Any,
    *,
    membership_epoch: int,
    previous_checkpoint_digest: str,
) -> dict[str, Any]:
    """Build a checkpoint only from the current, fully aligned Root/Continuity heads.

    The factory verifies the complete Root and Continuity chains and refuses to
    certify a Root backlog, a missing predecessor, or a stale/non-head position.
    Each successful checkpoint therefore represents exactly one newly confirmed
    Root/Continuity position after the prior quorum checkpoint.
    """
    epoch = _integer(membership_epoch, "membership_epoch", 1)
    previous = _digest(previous_checkpoint_digest, "previous_checkpoint_digest")
    root_position, _root_digest = root.verify_against_continuity(continuity)
    continuity_position, _continuity_digest = continuity.verify_chain()
    if root_position < 1:
        raise RootContinuityQuorumError("an empty Root has no commit to certify")
    if root_position != continuity_position:
        raise RootContinuityQuorumConflict("Root and Continuity are not fully aligned")
    if previous == _ZERO and root_position != 1:
        raise RootContinuityQuorumConflict("initial quorum checkpoint must be Root position 1")
    if previous != _ZERO and root_position == 1:
        raise RootContinuityQuorumConflict("non-initial quorum checkpoint cannot reuse the zero predecessor")

    high_water, proofs = root.list_commit_proofs(after_position=root_position - 1, limit=1)
    if high_water != root_position or len(proofs) != 1:
        raise RootContinuityQuorumIntegrityError("current Root high-water proof is unavailable")
    proof = dict(proofs[0])
    entry = continuity.get_entry(root_position)
    if (
        entry.get("position") != root_position
        or entry.get("commit_id") != proof["commit_id"]
        or entry.get("commit_digest") != proof["commit_digest"]
        or entry.get("root_previous_digest") != proof["previous_root_digest"]
    ):
        raise RootContinuityQuorumIntegrityError("Root commit and Continuity entry do not match")
    # The namespace and generation are part of the signed checkpoint itself.
    # A Root-of-Roots service must never infer them from caller routing metadata.
    commit_request = root._get_request(proof["commit_id"])
    if (
        commit_request.get("root_position") != root_position
        or commit_request.get("commit_digest") != proof["commit_digest"]
        or commit_request.get("witness_id") is None
        or commit_request.get("namespace_id") is None
        or commit_request.get("namespace_generation") is None
    ):
        raise RootContinuityQuorumIntegrityError("Root commit request context is incomplete or inconsistent")

    return _normalise_checkpoint({
        "format": _CHECKPOINT_FORMAT,
        "membership_epoch": epoch,
        "position": root_position,
        "witness_id": commit_request["witness_id"],
        "namespace_id": commit_request["namespace_id"],
        "namespace_generation": commit_request["namespace_generation"],
        "service_id": root.service_id,
        "service_epoch": root.service_epoch,
        "cluster_id": root.cluster_id,
        "root_position": root_position,
        "root_commit_id": proof["commit_id"],
        "root_commit_digest": proof["commit_digest"],
        "root_previous_digest": proof["previous_root_digest"],
        "continuity_position": root_position,
        "continuity_entry_digest": entry["entry_digest"],
        "continuity_previous_digest": entry["anchor_previous_digest"],
        "previous_checkpoint_digest": previous,
    })


def _vote_input(member_id: str, membership_epoch: int, checkpoint_digest: str) -> bytes:
    payload = {
        "format": _VOTE_FORMAT,
        "member_id": _identity(member_id, "member_id"),
        "membership_epoch": _integer(membership_epoch, "membership_epoch", 1),
        "checkpoint_digest": _digest(checkpoint_digest, "checkpoint_digest"),
    }
    return _VOTE_DOMAIN + _canonical(payload)


def _normalise_vote(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != _VOTE_FIELDS:
        raise RootContinuityQuorumIntegrityError("quorum vote fields mismatch")
    vote = dict(value)
    if vote["format"] != _VOTE_FORMAT:
        raise RootContinuityQuorumIntegrityError("unsupported quorum vote format")
    _identity(vote["member_id"], "member_id")
    _integer(vote["membership_epoch"], "membership_epoch", 1)
    _digest(vote["checkpoint_digest"], "checkpoint_digest")
    encoded = vote["signature_base64"]
    if not isinstance(encoded, str):
        raise RootContinuityQuorumIntegrityError("vote signature must be base64 text")
    try:
        signature = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc:
        raise RootContinuityQuorumIntegrityError("vote signature encoding is invalid") from exc
    if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != encoded:
        raise RootContinuityQuorumIntegrityError("vote signature is not canonical Ed25519")
    return vote


def _verify_vote(vote_value: Any, membership: RootContinuityQuorumMembership, checkpoint_digest: str) -> dict[str, Any]:
    vote = _normalise_vote(vote_value)
    if vote["membership_epoch"] != membership.membership_epoch:
        raise RootContinuityQuorumIntegrityError("vote membership epoch does not match pinned membership")
    if vote["checkpoint_digest"] != checkpoint_digest:
        raise RootContinuityQuorumIntegrityError("vote signs another checkpoint digest")
    public_key = membership.public_key(vote["member_id"])
    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(
            base64.b64decode(vote["signature_base64"], validate=True),
            _vote_input(vote["member_id"], vote["membership_epoch"], vote["checkpoint_digest"]),
        )
    except (InvalidSignature, ValueError) as exc:
        raise RootContinuityQuorumIntegrityError("quorum vote signature verification failed") from exc
    return vote


def build_quorum_certificate(
    checkpoint: Mapping[str, Any],
    votes: Iterable[Mapping[str, Any]],
    membership: RootContinuityQuorumMembership,
) -> dict[str, Any]:
    normalised = _normalise_checkpoint(checkpoint)
    if normalised["membership_epoch"] != membership.membership_epoch:
        raise RootContinuityQuorumIntegrityError("checkpoint membership epoch does not match pinned membership")
    checkpoint_digest = root_continuity_checkpoint_digest(normalised)
    verified: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_vote in votes:
        vote = _verify_vote(raw_vote, membership, checkpoint_digest)
        member_id = vote["member_id"]
        if member_id in seen:
            raise RootContinuityQuorumIntegrityError("duplicate quorum voter")
        seen.add(member_id)
        verified.append(vote)
    if len(verified) < membership.threshold:
        raise RootContinuityQuorumUnavailable(
            f"quorum unavailable: {len(verified)} valid votes, {membership.threshold} required"
        )
    verified.sort(key=lambda vote: vote["member_id"])
    body = {
        "format": _CERTIFICATE_FORMAT,
        "checkpoint": normalised,
        "checkpoint_digest": checkpoint_digest,
        "votes": verified,
    }
    return {**body, "certificate_digest": _domain_digest(_CERTIFICATE_DOMAIN, body)}


def verify_quorum_certificate(
    certificate: Mapping[str, Any] | bytes | str,
    membership: RootContinuityQuorumMembership,
    *,
    minimum_checkpoint_position: int,
    minimum_checkpoint_digest: str,
) -> VerifiedRootContinuityQuorumCertificate:
    """Verify a quorum certificate and extend an independently pinned high-water by <=1.

    The minimum position/digest is an out-of-band input. It must not be loaded from
    the certificate, member SQLite files, Root/Continuity databases or their backups.
    """
    value = _decode_object(certificate, "quorum certificate") if isinstance(certificate, (bytes, str)) else dict(certificate)
    if not isinstance(value, dict) or set(value) != _CERTIFICATE_FIELDS:
        raise RootContinuityQuorumIntegrityError("quorum certificate fields mismatch")
    if value["format"] != _CERTIFICATE_FORMAT:
        raise RootContinuityQuorumIntegrityError("unsupported quorum certificate format")
    checkpoint = _normalise_checkpoint(value["checkpoint"])
    if checkpoint["membership_epoch"] != membership.membership_epoch:
        raise RootContinuityQuorumIntegrityError("checkpoint membership epoch does not match verifier")
    checkpoint_digest = root_continuity_checkpoint_digest(checkpoint)
    if _digest(value["checkpoint_digest"], "checkpoint_digest") != checkpoint_digest:
        raise RootContinuityQuorumIntegrityError("certificate checkpoint digest mismatch")
    if not isinstance(value["votes"], list):
        raise RootContinuityQuorumIntegrityError("certificate votes must be an array")
    verified: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_vote in value["votes"]:
        vote = _verify_vote(raw_vote, membership, checkpoint_digest)
        if vote["member_id"] in seen:
            raise RootContinuityQuorumIntegrityError("duplicate quorum voter")
        seen.add(vote["member_id"])
        verified.append(vote)
    if len(verified) < membership.threshold:
        raise RootContinuityQuorumUnavailable(
            f"certificate has {len(verified)} valid votes, {membership.threshold} required"
        )
    if [v["member_id"] for v in verified] != sorted(seen):
        raise RootContinuityQuorumIntegrityError("certificate votes are not canonically ordered")
    body = {
        "format": _CERTIFICATE_FORMAT,
        "checkpoint": checkpoint,
        "checkpoint_digest": checkpoint_digest,
        "votes": verified,
    }
    certificate_digest = _domain_digest(_CERTIFICATE_DOMAIN, body)
    if _digest(value["certificate_digest"], "certificate_digest") != certificate_digest:
        raise RootContinuityQuorumIntegrityError("quorum certificate digest mismatch")

    floor_position = _integer(minimum_checkpoint_position, "minimum_checkpoint_position")
    floor_digest = _digest(minimum_checkpoint_digest, "minimum_checkpoint_digest")
    if floor_position == 0 and floor_digest != _ZERO:
        raise RootContinuityQuorumRollback("zero external floor must use the zero checkpoint digest")
    position = checkpoint["position"]
    if position < floor_position:
        raise RootContinuityQuorumRollback("QUORUM_CERTIFICATE_BELOW_EXTERNAL_FLOOR")
    if position == floor_position:
        if checkpoint_digest != floor_digest:
            raise RootContinuityQuorumRollback("QUORUM_CERTIFICATE_SAME_POSITION_FORK")
    elif position == floor_position + 1:
        if checkpoint["previous_checkpoint_digest"] != floor_digest:
            raise RootContinuityQuorumRollback("QUORUM_CERTIFICATE_PREDECESSOR_DOES_NOT_MATCH_EXTERNAL_FLOOR")
    else:
        raise RootContinuityQuorumRollback("QUORUM_CERTIFICATE_SKIPS_EXTERNAL_FLOOR_POSITION")

    return VerifiedRootContinuityQuorumCertificate(
        position=position,
        checkpoint_digest=checkpoint_digest,
        certificate_digest=certificate_digest,
        voter_ids=tuple(sorted(seen)),
        checkpoint=MappingProxyType(dict(checkpoint)),
    )


class SQLiteRootContinuityQuorumReplica:
    """One local member's durable single-vote-per-position reference log.

    A production member must use an independently governed store and a non-exportable
    signing key. Here, both database path and key are injected for deterministic tests.
    """

    SCHEMA_VERSION = 1

    def __init__(
        self,
        database_path: str | Path,
        *,
        member_id: str,
        membership: RootContinuityQuorumMembership,
        signing_key: Ed25519PrivateKey | bytes,
        root: Any,
        continuity: Any,
        busy_timeout_ms: int = 5000,
    ) -> None:
        self.member_id = _identity(member_id, "member_id")
        self.membership = membership
        self.signing_key = _private_key(signing_key)
        self.root = root
        self.continuity = continuity
        if self.member_id not in membership.member_public_keys:
            raise RootContinuityQuorumError("replica member is not in the pinned membership")
        if _raw_public_key(self.signing_key) != membership.public_key(self.member_id):
            raise RootContinuityQuorumError("private key does not match the pinned member public key")
        raw_path = str(database_path)
        if not raw_path or raw_path == ":memory:":
            raise RootContinuityQuorumError("quorum member requires file-backed SQLite storage")
        if isinstance(busy_timeout_ms, bool) or not isinstance(busy_timeout_ms, int) or busy_timeout_ms < 1:
            raise RootContinuityQuorumError("busy_timeout_ms must be a positive integer")
        requested = Path(raw_path).expanduser()
        if requested.is_symlink():
            raise RootContinuityQuorumError("quorum member database path must not be a symbolic link")
        requested.parent.mkdir(parents=True, exist_ok=True)
        self.database_path = requested.absolute()
        self.busy_timeout_ms = busy_timeout_ms
        self._initialize()
        self.verify_integrity()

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
                    raise RootContinuityQuorumError("SQLite WAL mode is required")
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version not in (0, self.SCHEMA_VERSION):
                    raise RootContinuityQuorumError("unsupported quorum replica schema version")
                db.executescript("""
                    CREATE TABLE IF NOT EXISTS replica_meta (
                        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                        member_id TEXT NOT NULL,
                        membership_epoch INTEGER NOT NULL,
                        last_position INTEGER NOT NULL CHECK(last_position >= 0),
                        last_checkpoint_digest TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS replica_votes (
                        position INTEGER PRIMARY KEY,
                        member_id TEXT NOT NULL,
                        membership_epoch INTEGER NOT NULL,
                        checkpoint_json BLOB NOT NULL,
                        checkpoint_digest TEXT NOT NULL,
                        signature BLOB NOT NULL
                    );
                    PRAGMA user_version=1;
                """)
                row = db.execute("SELECT * FROM replica_meta WHERE singleton=1").fetchone()
                if row is None:
                    db.execute(
                        "INSERT INTO replica_meta VALUES(1,?,?,0,?)",
                        (self.member_id, self.membership.membership_epoch, _ZERO),
                    )
                elif (row["member_id"], row["membership_epoch"]) != (
                    self.member_id, self.membership.membership_epoch
                ):
                    raise RootContinuityQuorumIntegrityError("replica database belongs to another member or membership epoch")
            os.chmod(self.database_path, 0o600)
        except (sqlite3.Error, OSError) as exc:
            if isinstance(exc, RootContinuityQuorumError):
                raise
            raise RootContinuityQuorumError("unable to initialize quorum replica SQLite store") from exc

    def _verify_state(self, db: sqlite3.Connection) -> tuple[int, str]:
        integrity = db.execute("PRAGMA integrity_check").fetchone()
        if integrity is None or integrity[0] != "ok":
            raise RootContinuityQuorumIntegrityError("quorum replica SQLite integrity_check failed")
        meta = db.execute("SELECT * FROM replica_meta WHERE singleton=1").fetchone()
        if meta is None or (meta["member_id"], meta["membership_epoch"]) != (
            self.member_id, self.membership.membership_epoch
        ):
            raise RootContinuityQuorumIntegrityError("quorum replica metadata identity mismatch")
        last_position = 0
        previous_digest = _ZERO
        rows = db.execute("SELECT * FROM replica_votes ORDER BY position").fetchall()
        for row in rows:
            position = last_position + 1
            if row["position"] != position or row["member_id"] != self.member_id:
                raise RootContinuityQuorumIntegrityError("quorum replica vote sequence/member mismatch")
            if row["membership_epoch"] != self.membership.membership_epoch:
                raise RootContinuityQuorumIntegrityError("quorum replica vote membership epoch mismatch")
            checkpoint = _decode_object(bytes(row["checkpoint_json"]), "persisted checkpoint")
            checkpoint = _normalise_checkpoint(checkpoint)
            canonical = _canonical(checkpoint)
            if canonical != bytes(row["checkpoint_json"]):
                raise RootContinuityQuorumIntegrityError("persisted checkpoint is not canonical JSON")
            if checkpoint["position"] != position or checkpoint["previous_checkpoint_digest"] != previous_digest:
                raise RootContinuityQuorumIntegrityError("quorum replica checkpoint chain has a gap or fork")
            checkpoint_digest = root_continuity_checkpoint_digest(checkpoint)
            if checkpoint_digest != row["checkpoint_digest"]:
                raise RootContinuityQuorumIntegrityError("quorum replica checkpoint digest mismatch")
            signature = bytes(row["signature"])
            try:
                Ed25519PublicKey.from_public_bytes(
                    self.membership.public_key(self.member_id)
                ).verify(
                    signature,
                    _vote_input(self.member_id, self.membership.membership_epoch, checkpoint_digest),
                )
            except (InvalidSignature, ValueError) as exc:
                raise RootContinuityQuorumIntegrityError("persisted quorum vote signature is invalid") from exc
            previous_digest = checkpoint_digest
            last_position = position
        if (meta["last_position"], meta["last_checkpoint_digest"]) != (
            last_position, previous_digest
        ):
            raise RootContinuityQuorumIntegrityError("quorum replica high-water differs from vote history")
        return last_position, previous_digest

    def verify_integrity(self) -> tuple[int, str]:
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            try:
                result = self._verify_state(db)
                db.execute("COMMIT")
                return result
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def vote(self, checkpoint: Mapping[str, Any]) -> dict[str, Any]:
        normalised = _normalise_checkpoint(checkpoint)
        if normalised["membership_epoch"] != self.membership.membership_epoch:
            raise RootContinuityQuorumConflict("checkpoint membership epoch mismatch")
        # Every member independently revalidates the current Root and Continuity
        # stores; callers cannot make a member sign an arbitrary digest-only claim.
        observed = build_root_continuity_checkpoint(
            self.root,
            self.continuity,
            membership_epoch=self.membership.membership_epoch,
            previous_checkpoint_digest=normalised["previous_checkpoint_digest"],
        )
        if _canonical(observed) != _canonical(normalised):
            raise RootContinuityQuorumIntegrityError("proposed checkpoint differs from independently verified Root/Continuity head")
        checkpoint_json = _canonical(normalised)
        checkpoint_digest = root_continuity_checkpoint_digest(normalised)
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                last_position, last_digest = self._verify_state(db)
                position = normalised["position"]
                if position == last_position:
                    row = db.execute(
                        "SELECT checkpoint_digest, signature FROM replica_votes WHERE position=?",
                        (position,),
                    ).fetchone()
                    if row is not None and row["checkpoint_digest"] == checkpoint_digest:
                        vote = {
                            "format": _VOTE_FORMAT,
                            "member_id": self.member_id,
                            "membership_epoch": self.membership.membership_epoch,
                            "checkpoint_digest": checkpoint_digest,
                            "signature_base64": base64.b64encode(bytes(row["signature"])).decode("ascii"),
                        }
                        db.execute("COMMIT")
                        return vote
                    raise RootContinuityQuorumConflict("member already voted for a different checkpoint at this position")
                if position != last_position + 1:
                    raise RootContinuityQuorumConflict("member vote must advance exactly one position")
                if normalised["previous_checkpoint_digest"] != last_digest:
                    raise RootContinuityQuorumConflict("checkpoint predecessor does not match member high-water")
                signature = self.signing_key.sign(
                    _vote_input(self.member_id, self.membership.membership_epoch, checkpoint_digest)
                )
                db.execute(
                    """INSERT INTO replica_votes(
                        position, member_id, membership_epoch, checkpoint_json,
                        checkpoint_digest, signature
                    ) VALUES(?,?,?,?,?,?)""",
                    (
                        position, self.member_id, self.membership.membership_epoch,
                        checkpoint_json, checkpoint_digest, signature,
                    ),
                )
                db.execute(
                    "UPDATE replica_meta SET last_position=?, last_checkpoint_digest=? WHERE singleton=1",
                    (position, checkpoint_digest),
                )
                db.execute("COMMIT")
                return {
                    "format": _VOTE_FORMAT,
                    "member_id": self.member_id,
                    "membership_epoch": self.membership.membership_epoch,
                    "checkpoint_digest": checkpoint_digest,
                    "signature_base64": base64.b64encode(signature).decode("ascii"),
                }
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def get_vote(self, position: int) -> dict[str, Any]:
        position = _integer(position, "position", 1)
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            try:
                self._verify_state(db)
                row = db.execute(
                    "SELECT checkpoint_digest, signature FROM replica_votes WHERE position=?",
                    (position,),
                ).fetchone()
                if row is None:
                    raise RootContinuityQuorumError("member has no vote at requested position")
                result = {
                    "format": _VOTE_FORMAT,
                    "member_id": self.member_id,
                    "membership_epoch": self.membership.membership_epoch,
                    "checkpoint_digest": row["checkpoint_digest"],
                    "signature_base64": base64.b64encode(bytes(row["signature"])).decode("ascii"),
                }
                db.execute("COMMIT")
                return result
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise


__all__ = [
    "RootContinuityQuorumConflict",
    "RootContinuityQuorumError",
    "RootContinuityQuorumIntegrityError",
    "RootContinuityQuorumMembership",
    "RootContinuityQuorumRollback",
    "RootContinuityQuorumUnavailable",
    "SQLiteRootContinuityQuorumReplica",
    "VerifiedRootContinuityQuorumCertificate",
    "build_quorum_certificate",
    "build_root_continuity_checkpoint",
    "root_continuity_checkpoint_digest",
    "verify_quorum_certificate",
]
