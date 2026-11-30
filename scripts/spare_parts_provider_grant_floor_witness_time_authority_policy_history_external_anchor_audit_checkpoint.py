#!/usr/bin/env python3
"""Ed25519 signed audit checkpoints and a local-only monotonic store reference.

The in-memory store is a protocol fake. It is not an independently administered
trust domain, WORM service, remote consensus system, or production anti-rollback anchor.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Mapping

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_reference import AnchorError
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_sqlite import (
    SQLiteClientRequestJournal, SQLiteExternalMonotonicRoot, SQLiteRootContinuityAnchor,
)

_FORMAT = "cnc-time-authority-external-audit-checkpoint-envelope-v1"
_CLAIMS_FORMAT = "cnc-time-authority-external-audit-checkpoint-v1"
_DOMAIN = b"cnc-time-authority-external-audit-checkpoint-v1\x00"
_ZERO = "0" * 64
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
_FIELDS = {
    "format", "signer_id", "signer_epoch", "key_id", "trust_revision",
    "checkpoint_sequence", "previous_checkpoint_digest",
    "root_id", "root_generation", "root_position", "root_sequence", "root_record_digest",
    "continuity_id", "continuity_position", "continuity_commit_digest",
    "audit_position", "audit_head_digest",
}


class AuditCheckpointError(ValueError):
    """Invalid, stale, untrusted, or inconsistent signed audit checkpoint."""


def _id(value: str, field: str, pattern=_ID) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise AuditCheckpointError(f"{field} is invalid")
    return value


def _positive(value: int, field: str, allow_zero: bool = False) -> int:
    minimum = 0 if allow_zero else 1
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise AuditCheckpointError(f"{field} is invalid")
    return value


def _hex(value: str, field: str) -> str:
    if not isinstance(value, str) or not _HEX.fullmatch(value):
        raise AuditCheckpointError(f"{field} must be lowercase SHA-256 hex")
    return value


def _canonical(value: Mapping[str, Any]) -> bytes:
    try:
        return rfc8785.dumps(dict(value))
    except (TypeError, ValueError, UnicodeError) as exc:
        raise AuditCheckpointError("checkpoint is not RFC8785 canonicalizable") from exc


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _private(value: Ed25519PrivateKey | bytes) -> Ed25519PrivateKey:
    if isinstance(value, Ed25519PrivateKey):
        return value
    if isinstance(value, bytes) and len(value) == 32:
        return Ed25519PrivateKey.from_private_bytes(value)
    raise AuditCheckpointError("signing key must be Ed25519 or 32 raw private-key bytes")


@dataclass(frozen=True)
class AuditCheckpointTrust:
    signer_id: str
    signer_epoch: int
    key_id: str
    public_key: bytes
    trust_revision: int
    revoked_key_ids: tuple[str, ...] = ()

    def __post_init__(self):
        _id(self.signer_id, "signer_id")
        _positive(self.signer_epoch, "signer_epoch")
        _id(self.key_id, "key_id", _KEY)
        _positive(self.trust_revision, "trust_revision")
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise AuditCheckpointError("public_key must be 32 raw Ed25519 bytes")
        try:
            Ed25519PublicKey.from_public_bytes(self.public_key)
        except ValueError as exc:
            raise AuditCheckpointError("invalid Ed25519 public key") from exc
        if self.key_id in self.revoked_key_ids:
            raise AuditCheckpointError("SIGNING_KEY_REVOKED")


@dataclass(frozen=True)
class VerifiedAuditCheckpoint:
    claims: dict[str, Any]
    checkpoint_digest: str
    envelope: bytes


class Ed25519AuditCheckpointSigner:
    """Offline-capable signer; key custody and trust distribution are external."""

    def __init__(self, signer_id: str, signer_epoch: int, key_id: str,
                 signing_key: Ed25519PrivateKey | bytes, trust_revision: int = 1):
        self.signer_id = _id(signer_id, "signer_id")
        self.signer_epoch = _positive(signer_epoch, "signer_epoch")
        self.key_id = _id(key_id, "key_id", _KEY)
        self.trust_revision = _positive(trust_revision, "trust_revision")
        self._key = _private(signing_key)

    def trust(self, revoked_key_ids: tuple[str, ...] = ()) -> AuditCheckpointTrust:
        public = self._key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        return AuditCheckpointTrust(self.signer_id, self.signer_epoch, self.key_id,
                                    public, self.trust_revision, revoked_key_ids)

    def sign(self, snapshot: dict[str, Any], *, checkpoint_sequence: int,
             previous_checkpoint_digest: str = _ZERO) -> bytes:
        _positive(checkpoint_sequence, "checkpoint_sequence")
        _hex(previous_checkpoint_digest, "previous_checkpoint_digest")
        claims = {"format": _CLAIMS_FORMAT, "signer_id": self.signer_id,
                  "signer_epoch": self.signer_epoch, "key_id": self.key_id,
                  "trust_revision": self.trust_revision,
                  "checkpoint_sequence": checkpoint_sequence,
                  "previous_checkpoint_digest": previous_checkpoint_digest,
                  **snapshot}
        if set(claims) != _FIELDS:
            raise AuditCheckpointError("snapshot fields are incomplete or unexpected")
        _validate_claims(claims)
        signature = self._key.sign(_DOMAIN + self.key_id.encode("ascii") + b"." + _canonical(claims))
        return _canonical({"format": _FORMAT, "claims": claims,
                           "signature": {"algorithm": "Ed25519", "key_id": self.key_id,
                                         "value_base64": base64.b64encode(signature).decode("ascii")}})


def _validate_claims(c: dict[str, Any]) -> None:
    if set(c) != _FIELDS or c["format"] != _CLAIMS_FORMAT:
        raise AuditCheckpointError("checkpoint claims schema mismatch")
    _id(c["signer_id"], "signer_id")
    _positive(c["signer_epoch"], "signer_epoch")
    _id(c["key_id"], "key_id", _KEY)
    _positive(c["trust_revision"], "trust_revision")
    _positive(c["checkpoint_sequence"], "checkpoint_sequence")
    _hex(c["previous_checkpoint_digest"], "previous_checkpoint_digest")
    _id(c["root_id"], "root_id")
    _positive(c["root_generation"], "root_generation")
    _positive(c["root_position"], "root_position", True)
    _positive(c["root_sequence"], "root_sequence", True)
    _hex(c["root_record_digest"], "root_record_digest")
    _id(c["continuity_id"], "continuity_id")
    _positive(c["continuity_position"], "continuity_position", True)
    _hex(c["continuity_commit_digest"], "continuity_commit_digest")
    _positive(c["audit_position"], "audit_position", True)
    _hex(c["audit_head_digest"], "audit_head_digest")
    if c["continuity_position"] > c["root_position"]:
        raise AuditCheckpointError("CONTINUITY_AHEAD_OF_ROOT")


def verify_audit_checkpoint(envelope: bytes, trust: AuditCheckpointTrust) -> VerifiedAuditCheckpoint:
    if not isinstance(envelope, bytes) or not envelope or len(envelope) > 32768:
        raise AuditCheckpointError("checkpoint envelope size/type invalid")
    try:
        parsed = json.loads(envelope.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AuditCheckpointError("checkpoint envelope is invalid JSON") from exc
    if not isinstance(parsed, dict) or set(parsed) != {"format", "claims", "signature"}:
        raise AuditCheckpointError("checkpoint envelope schema mismatch")
    if parsed["format"] != _FORMAT or _canonical(parsed) != envelope:
        raise AuditCheckpointError("checkpoint envelope format/canonicalization invalid")
    c, sig = parsed["claims"], parsed["signature"]
    if not isinstance(c, dict) or not isinstance(sig, dict) or set(sig) != {"algorithm", "key_id", "value_base64"}:
        raise AuditCheckpointError("checkpoint signature schema mismatch")
    _validate_claims(c)
    if sig["algorithm"] != "Ed25519" or sig["key_id"] != c["key_id"]:
        raise AuditCheckpointError("SIGNATURE_ALGORITHM_OR_KEY_ID_MISMATCH")
    if (c["signer_id"], c["signer_epoch"], c["key_id"], c["trust_revision"]) != (
        trust.signer_id, trust.signer_epoch, trust.key_id, trust.trust_revision):
        raise AuditCheckpointError("SIGNER_TRUST_PIN_MISMATCH")
    if c["key_id"] in trust.revoked_key_ids:
        raise AuditCheckpointError("SIGNING_KEY_REVOKED")
    try:
        signature = base64.b64decode(sig["value_base64"], validate=True)
        if len(signature) != 64:
            raise ValueError("wrong signature size")
        Ed25519PublicKey.from_public_bytes(trust.public_key).verify(
            signature, _DOMAIN + c["key_id"].encode("ascii") + b"." + _canonical(c))
    except (ValueError, base64.binascii.Error, InvalidSignature) as exc:
        raise AuditCheckpointError("CHECKPOINT_SIGNATURE_INVALID") from exc
    return VerifiedAuditCheckpoint(c, _sha(envelope), envelope)


def capture_local_audit_snapshot(root: SQLiteExternalMonotonicRoot,
                                 continuity: SQLiteRootContinuityAnchor,
                                 journal: SQLiteClientRequestJournal) -> dict[str, Any]:
    commits = root.get_commits()
    proofs = continuity.get_proofs()
    audit = journal.verify_recovery_audit()
    last = commits[-1] if commits else None
    proof = proofs[-1] if proofs else None
    if len(proofs) > len(commits):
        raise AuditCheckpointError("CONTINUITY_AHEAD_OF_ROOT")
    for i, p in enumerate(proofs):
        from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_reference import digest, canonical_bytes
        expected = digest("TAI-ROOT-COMMIT-v1", canonical_bytes(commits[i].__dict__))
        if p.root_position != i + 1 or p.commit_digest != expected:
            raise AuditCheckpointError("CONTINUITY_PROOF_FORK")
    generation = last.generation if last else 1
    return {
        "root_id": root.root_id, "root_generation": generation,
        "root_position": last.root_position if last else 0,
        "root_sequence": last.sequence if last else 0,
        "root_record_digest": last.record_digest if last else _ZERO,
        "continuity_id": continuity.continuity_id,
        "continuity_position": proof.continuity_position if proof else 0,
        "continuity_commit_digest": proof.commit_digest if proof else _ZERO,
        "audit_position": audit["entries"], "audit_head_digest": audit["head_digest"],
    }


def compare_local_audit_snapshot(local: dict[str, Any], checkpoint: VerifiedAuditCheckpoint) -> dict[str, Any]:
    c = checkpoint.claims
    if local["root_id"] != c["root_id"] or local["continuity_id"] != c["continuity_id"]:
        raise AuditCheckpointError("TRUST_DOMAIN_IDENTITY_MISMATCH")
    if local["root_generation"] != c["root_generation"]:
        raise AuditCheckpointError("ROOT_GENERATION_ROLLBACK_OR_CONFLICT")
    for pos_key, digest_key, rollback_error, rewrite_error in (
        ("audit_position", "audit_head_digest", "AUDIT_CHECKPOINT_ROLLBACK", "AUDIT_HEAD_REWRITE"),
        ("root_position", "root_record_digest", "ROOT_CHECKPOINT_ROLLBACK", "ROOT_HEAD_REWRITE"),
        ("continuity_position", "continuity_commit_digest", "CONTINUITY_CHECKPOINT_ROLLBACK", "CONTINUITY_HEAD_REWRITE"),
    ):
        if local[pos_key] < c[pos_key]:
            raise AuditCheckpointError(rollback_error)
        if local[pos_key] == c[pos_key] and local[digest_key] != c[digest_key]:
            raise AuditCheckpointError(rewrite_error)
    if local["audit_position"] > c["audit_position"] or local["root_position"] > c["root_position"] or local["continuity_position"] > c["continuity_position"]:
        return {"status": "LOCAL_AHEAD_OF_CHECKPOINT", "checkpoint_digest": checkpoint.checkpoint_digest}
    return {"status": "MATCH", "checkpoint_digest": checkpoint.checkpoint_digest}


class InMemoryIndependentAuditCheckpointStore:
    """Synthetic monotonic store. Despite its name, this in-process fake is not independent."""

    local_only = True

    def __init__(self, trust: AuditCheckpointTrust):
        self.trust = trust
        self._head: VerifiedAuditCheckpoint | None = None

    def append(self, envelope: bytes, *, expected_sequence: int) -> VerifiedAuditCheckpoint:
        verified = verify_audit_checkpoint(envelope, self.trust)
        c = verified.claims
        current = self._head
        sequence = current.claims["checkpoint_sequence"] if current else 0
        digest = current.checkpoint_digest if current else _ZERO
        if expected_sequence != sequence:
            raise AuditCheckpointError("CHECKPOINT_CAS_CONFLICT")
        if c["checkpoint_sequence"] != sequence + 1 or c["previous_checkpoint_digest"] != digest:
            raise AuditCheckpointError("CHECKPOINT_SEQUENCE_OR_CHAIN_INVALID")
        self._head = verified
        return verified

    def head(self) -> VerifiedAuditCheckpoint | None:
        return self._head

    def verify_import_against_head(self, envelope: bytes) -> VerifiedAuditCheckpoint:
        imported = verify_audit_checkpoint(envelope, self.trust)
        if self._head is None:
            raise AuditCheckpointError("CHECKPOINT_STORE_UNINITIALIZED")
        current = self._head
        if imported.checkpoint_digest != current.checkpoint_digest:
            if imported.claims["checkpoint_sequence"] < current.claims["checkpoint_sequence"]:
                raise AuditCheckpointError("CHECKPOINT_STORE_ROLLBACK")
            raise AuditCheckpointError("CHECKPOINT_STORE_FORK_OR_REWRITE")
        return imported
