#!/usr/bin/env python3
"""Process-local reference model for an external Witness anti-rollback anchor.

NOT a production persistence or trust service. State is lost on process restart.
"""
from __future__ import annotations
import hashlib
import threading
from dataclasses import dataclass
from typing import Any, Mapping
import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from scripts.spare_parts_provider_grant_floor_witness_attestation import (
    WitnessAttestationError, WitnessAttestationTrustKey, VerifiedWitnessAttestation,
    parse_witness_attestation_envelope, verify_witness_attestation,
)

_ZERO = "0" * 64
_ROTATION_DOMAIN = b"cnc-witness-trust-key-rotation-v1\x00"
_ID_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._:-")


class ExternalAnchorError(ValueError):
    """Base reference-model error."""


class ExternalAnchorConflict(ExternalAnchorError):
    """CAS, lifecycle or transition conflict."""


class ExternalAnchorCorruption(ExternalAnchorError):
    """Inconsistent or unauthenticated durable-state evidence."""


class ExternalTrustRegistryError(ExternalAnchorError):
    """Trust lifecycle or signature validation failure."""


def _identity(value: str, field: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 128 or value.strip() != value or any(c not in _ID_CHARS for c in value):
        raise ExternalAnchorError(f"{field} is invalid")
    return value


def _approvers(values: tuple[str, str]) -> tuple[str, str]:
    if not isinstance(values, tuple) or len(values) != 2:
        raise ExternalAnchorError("exactly two distinct approvers are required")
    a, b = _identity(values[0], "approver"), _identity(values[1], "approver")
    if a == b:
        raise ExternalAnchorError("approvers must be distinct")
    return a, b


def _canonical(value: Mapping[str, Any]) -> bytes:
    try:
        return rfc8785.dumps(dict(value))
    except (TypeError, ValueError, UnicodeError) as exc:
        raise ExternalAnchorError("value is not RFC 8785 canonicalizable") from exc


def _fingerprint(key: WitnessAttestationTrustKey) -> str:
    return hashlib.sha256(key.public_key).hexdigest()


def _rotation_claims(old: WitnessAttestationTrustKey, new: WitnessAttestationTrustKey,
                     effective_anchor_revision: int) -> dict[str, Any]:
    if old.witness_id != new.witness_id or old.key_id == new.key_id:
        raise ExternalTrustRegistryError("rotation must retain Witness identity and change key_id")
    if isinstance(effective_anchor_revision, bool) or not isinstance(effective_anchor_revision, int) or effective_anchor_revision < 1:
        raise ExternalTrustRegistryError("effective_anchor_revision must be a positive integer")
    return {
        "format": "cnc-witness-trust-key-rotation-v1", "witness_id": old.witness_id,
        "old_key_id": old.key_id, "old_fingerprint": _fingerprint(old),
        "new_key_id": new.key_id, "new_fingerprint": _fingerprint(new),
        "new_trust_revision": old.trust_revision + 1,
        "effective_anchor_revision": effective_anchor_revision,
    }


def sign_key_rotation(claims: Mapping[str, Any], *, private_key: Ed25519PrivateKey) -> bytes:
    if not isinstance(private_key, Ed25519PrivateKey):
        raise ExternalTrustRegistryError("rotation signer must be an Ed25519 private key")
    return private_key.sign(_ROTATION_DOMAIN + _canonical(claims))


@dataclass(frozen=True)
class TrustKeyRecord:
    key: WitnessAttestationTrustKey
    status: str
    registered_revision: int
    status_revision: int
    activation_anchor_revision: int | None = None


class InMemoryExternalTrustRegistry:
    """In-memory registry; approver strings are test evidence, not authentication."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._revision: dict[str, int] = {}
        self._records: dict[tuple[str, str], TrustKeyRecord] = {}
        self._active: dict[str, str] = {}

    def revision(self, witness_id: str) -> int:
        with self._lock:
            return self._revision.get(_identity(witness_id, "witness_id"), 0)

    def get_active(self, witness_id: str) -> WitnessAttestationTrustKey:
        with self._lock:
            wid = _identity(witness_id, "witness_id")
            kid = self._active.get(wid)
            record = self._records.get((wid, kid)) if kid else None
            if record is None or record.status != "ACTIVE":
                raise ExternalTrustRegistryError("Witness has no active trust key")
            return record.key

    def get_record(self, witness_id: str, key_id: str) -> TrustKeyRecord:
        with self._lock:
            record = self._records.get((_identity(witness_id, "witness_id"), _identity(key_id, "key_id")))
            if record is None:
                raise ExternalTrustRegistryError("unknown Witness trust key")
            return record

    def register_initial(self, key: WitnessAttestationTrustKey, *, approvers: tuple[str, str],
                         expected_revision: int = 0) -> int:
        _approvers(approvers)
        with self._lock:
            wid = _identity(key.witness_id, "witness_id")
            if expected_revision != 0 or self._revision.get(wid, 0) != 0 or any(w == wid for w, _ in self._records):
                raise ExternalAnchorConflict("initial trust registration revision mismatch")
            if key.trust_revision != 1 or _fingerprint(key) != key.public_key_sha256:
                raise ExternalTrustRegistryError("initial key fingerprint or trust revision is invalid")
            self._revision[wid] = 1
            self._records[(wid, key.key_id)] = TrustKeyRecord(key, "ACTIVE", 1, 1)
            self._active[wid] = key.key_id
            return 1

    def verify_new_attestation(self, envelope: Mapping[str, Any] | bytes | str, *,
                               expected_witness_id: str, expected_namespace: str) -> VerifiedWitnessAttestation:
        wid = _identity(expected_witness_id, "witness_id")
        with self._lock:
            try:
                parsed = parse_witness_attestation_envelope(envelope)
                kid = parsed["signature"]["key_id"]
                record = self._records.get((wid, kid))
                if record is None or record.status != "ACTIVE":
                    raise ExternalTrustRegistryError("attestation key is not ACTIVE")
                return verify_witness_attestation(
                    envelope, trust_key=record.key, expected_witness_id=wid,
                    expected_namespace=expected_namespace)
            except WitnessAttestationError as exc:
                raise ExternalTrustRegistryError(str(exc)) from exc

    def rotate(self, new_key: WitnessAttestationTrustKey, *, old_signature: bytes,
               new_signature: bytes, effective_anchor_revision: int,
               expected_revision: int, approvers: tuple[str, str]) -> int:
        _approvers(approvers)
        with self._lock:
            wid = _identity(new_key.witness_id, "witness_id")
            old = self.get_active(wid)
            current = self._revision[wid]
            if current != expected_revision:
                raise ExternalAnchorConflict("trust registry CAS revision mismatch")
            if new_key.trust_revision != current + 1 or _fingerprint(new_key) != new_key.public_key_sha256:
                raise ExternalTrustRegistryError("new key fingerprint or trust revision is invalid")
            if (wid, new_key.key_id) in self._records:
                raise ExternalAnchorConflict("key_id cannot be reused")
            payload = _ROTATION_DOMAIN + _canonical(_rotation_claims(old, new_key, effective_anchor_revision))
            try:
                Ed25519PublicKey.from_public_bytes(old.public_key).verify(old_signature, payload)
                Ed25519PublicKey.from_public_bytes(new_key.public_key).verify(new_signature, payload)
            except (InvalidSignature, ValueError) as exc:
                raise ExternalTrustRegistryError("rotation requires valid old-key and new-key signatures") from exc
            revision = current + 1
            old_record = self._records[(wid, old.key_id)]
            self._records[(wid, old.key_id)] = TrustKeyRecord(
                old, "RETIRING", old_record.registered_revision, revision,
                old_record.activation_anchor_revision)
            self._records[(wid, new_key.key_id)] = TrustKeyRecord(
                new_key, "ACTIVE", revision, revision, effective_anchor_revision)
            self._active[wid] = new_key.key_id
            self._revision[wid] = revision
            return revision

    def revoke(self, witness_id: str, key_id: str, *, expected_revision: int,
               approvers: tuple[str, str]) -> int:
        _approvers(approvers)
        with self._lock:
            wid, kid = _identity(witness_id, "witness_id"), _identity(key_id, "key_id")
            current = self._revision.get(wid, 0)
            if current != expected_revision:
                raise ExternalAnchorConflict("trust registry CAS revision mismatch")
            record = self._records.get((wid, kid))
            if record is None or record.status == "REVOKED":
                raise ExternalAnchorConflict("unknown or already revoked key")
            revision = current + 1
            self._records[(wid, kid)] = TrustKeyRecord(record.key, "REVOKED", record.registered_revision, revision)
            if self._active.get(wid) == kid:
                del self._active[wid]
            self._revision[wid] = revision
            return revision


@dataclass(frozen=True)
class AnchorCheckpoint:
    witness_id: str
    namespace_id: str
    anchor_revision: int
    witness_revision: int
    head_sequence: int
    head_root_sha256: str
    pending_intent_id: str | None
    last_attestation_digest: str
    last_phase: str | None
    last_intent_id: str | None
    trust_revision: int
    key_id: str
    public_key_sha256: str
    previous_checkpoint_digest: str
    checkpoint_digest: str
    last_transition_id: str | None


@dataclass(frozen=True)
class PendingAnchorTransition:
    transition_id: str
    expected_checkpoint_digest: str
    attestation_digest: str
    verified: VerifiedWitnessAttestation


class InMemoryExternalWitnessAnchor:
    """Linearizable-in-process CAS model; volatile and explicitly non-production."""

    def __init__(self, trust_registry: InMemoryExternalTrustRegistry) -> None:
        self._registry = trust_registry
        self._lock = threading.RLock()
        self._checkpoints: dict[tuple[str, str], AnchorCheckpoint] = {}
        self._pending: dict[tuple[str, str], PendingAnchorTransition] = {}
        self._history: dict[tuple[str, str, str], str] = {}

    @staticmethod
    def _digest(fields: Mapping[str, Any]) -> str:
        return hashlib.sha256(b"cnc-witness-external-anchor-checkpoint-v1\x00" + _canonical(fields)).hexdigest()

    def bootstrap(self, witness_id: str, namespace_id: str, *, approvers: tuple[str, str]) -> AnchorCheckpoint:
        _approvers(approvers)
        wid = _identity(witness_id, "witness_id")
        key = self._registry.get_active(wid)
        identity = (wid, namespace_id)
        with self._lock:
            if identity in self._checkpoints:
                raise ExternalAnchorConflict("anchor namespace is already bootstrapped")
            fields = {
                "witness_id": wid, "namespace_id": namespace_id, "anchor_revision": 0,
                "witness_revision": 0, "head_sequence": 0, "head_root_sha256": _ZERO,
                "pending_intent_id": None, "last_attestation_digest": _ZERO,
                "last_phase": None, "last_intent_id": None, "trust_revision": key.trust_revision,
                "key_id": key.key_id, "public_key_sha256": key.public_key_sha256,
                "previous_checkpoint_digest": _ZERO, "last_transition_id": None,
            }
            cp = AnchorCheckpoint(**fields, checkpoint_digest=self._digest(fields))
            self._checkpoints[identity] = cp
            return cp

    def get_checkpoint(self, witness_id: str, namespace_id: str) -> AnchorCheckpoint:
        with self._lock:
            try:
                return self._checkpoints[(_identity(witness_id, "witness_id"), namespace_id)]
            except KeyError as exc:
                raise ExternalAnchorError("anchor namespace is not bootstrapped") from exc

    def get_pending(self, witness_id: str, namespace_id: str) -> PendingAnchorTransition | None:
        with self._lock:
            return self._pending.get((_identity(witness_id, "witness_id"), namespace_id))

    def synchronize_trust(self, witness_id: str, namespace_id: str, *, expected_anchor_revision: int,
                          expected_checkpoint_digest: str, approvers: tuple[str, str]) -> AnchorCheckpoint:
        _approvers(approvers)
        wid, identity = _identity(witness_id, "witness_id"), (_identity(witness_id, "witness_id"), namespace_id)
        with self._lock:
            cp = self.get_checkpoint(wid, namespace_id)
            if cp.anchor_revision != expected_anchor_revision or cp.checkpoint_digest != expected_checkpoint_digest:
                raise ExternalAnchorConflict("anchor checkpoint CAS mismatch")
            if identity in self._pending:
                raise ExternalAnchorConflict("cannot synchronize trust while a transition is pending")
            key = self._registry.get_active(wid)
            key_record = self._registry.get_record(wid, key.key_id)
            registry_revision = self._registry.revision(wid)
            if registry_revision <= cp.trust_revision:
                raise ExternalAnchorConflict("trust registry has no newer revision")
            key_changed = (
                key.key_id != cp.key_id
                or key.public_key_sha256 != cp.public_key_sha256
            )
            if key_changed and key_record.activation_anchor_revision != cp.anchor_revision + 1:
                raise ExternalAnchorConflict("key rotation is not effective at the next anchor revision")
            # A revision may also record revocation of a RETIRING key while the
            # currently ACTIVE signer remains unchanged. In that case the
            # current key's enrollment revision does not change; the Anchor
            # still advances its global trust-state high-water.
            fields = {name: getattr(cp, name) for name in cp.__dataclass_fields__ if name != "checkpoint_digest"}
            fields.update({"anchor_revision": cp.anchor_revision + 1, "trust_revision": registry_revision,
                           "key_id": key.key_id, "public_key_sha256": key.public_key_sha256,
                           "previous_checkpoint_digest": cp.checkpoint_digest})
            updated = AnchorCheckpoint(**fields, checkpoint_digest=self._digest(fields))
            self._checkpoints[identity] = updated
            return updated

    def prepare(self, witness_id: str, namespace_id: str, transition_id: str,
                envelope: Mapping[str, Any] | bytes | str, *, expected_anchor_revision: int,
                expected_checkpoint_digest: str) -> PendingAnchorTransition:
        wid, tid = _identity(witness_id, "witness_id"), _identity(transition_id, "transition_id")
        identity = (wid, namespace_id)
        with self._lock:
            cp = self.get_checkpoint(wid, namespace_id)
            if cp.anchor_revision != expected_anchor_revision or cp.checkpoint_digest != expected_checkpoint_digest:
                raise ExternalAnchorConflict("anchor checkpoint CAS mismatch")
            registry_revision = self._registry.revision(wid)
            if registry_revision != cp.trust_revision:
                raise ExternalAnchorConflict("Anchor trust revision is behind the External Trust Registry; synchronize first")
            verified = self._registry.verify_new_attestation(
                envelope, expected_witness_id=wid, expected_namespace=namespace_id)
            signer_record = self._registry.get_record(wid, verified.signer_key_id)
            if (verified.trust_revision != signer_record.key.trust_revision
                    or signer_record.status != "ACTIVE"
                    or verified.signer_key_id != cp.key_id
                    or verified.signer_public_key_sha256 != cp.public_key_sha256):
                raise ExternalAnchorConflict("attestation signer identity/revision is not anchored")
            if verified.witness_revision != cp.witness_revision + 1:
                raise ExternalAnchorConflict("Witness revision is not exactly the next anchored revision")
            if cp.pending_intent_id is None:
                if verified.phase != "PREPARED" or verified.previous_sequence != cp.head_sequence or verified.previous_root_sha256 != cp.head_root_sha256:
                    raise ExternalAnchorConflict("new intent must PREPARE from the exact anchored head")
            else:
                if verified.intent_id != cp.pending_intent_id:
                    raise ExternalAnchorConflict("phase does not continue the anchored pending intent")
                if cp.last_phase == "PREPARED" and verified.phase not in {"COMMITTED", "ABORTED"}:
                    raise ExternalAnchorConflict("PREPARED may only advance to COMMITTED or ABORTED")
                if cp.last_phase == "COMMITTED" and verified.phase != "FINALIZED":
                    raise ExternalAnchorConflict("COMMITTED may only advance to FINALIZED")
                if cp.last_phase not in {"PREPARED", "COMMITTED"}:
                    raise ExternalAnchorConflict("anchored pending intent has an invalid prior phase")
                if verified.phase == "FINALIZED":
                    if verified.next_sequence != cp.head_sequence or verified.next_root_sha256 != cp.head_root_sha256:
                        raise ExternalAnchorCorruption("FINALIZED phase does not match committed anchored head")
                elif verified.previous_sequence != cp.head_sequence or verified.previous_root_sha256 != cp.head_root_sha256:
                    raise ExternalAnchorCorruption("attestation previous head does not match anchor checkpoint")
            digest = verified.attestation_digest
            history_key = (wid, namespace_id, tid)
            prior = self._history.get(history_key)
            if prior is not None:
                if prior != digest:
                    raise ExternalAnchorConflict("transition_id was already used for another attestation")
                raise ExternalAnchorConflict("transition_id is already committed; read checkpoint instead")
            existing = self._pending.get(identity)
            if existing is not None:
                if existing.transition_id == tid and existing.attestation_digest == digest:
                    return existing
                raise ExternalAnchorConflict("namespace already has a pending anchor transition")
            pending = PendingAnchorTransition(tid, cp.checkpoint_digest, digest, verified)
            self._pending[identity] = pending
            return pending

    def commit(self, witness_id: str, namespace_id: str, transition_id: str,
               envelope: Mapping[str, Any] | bytes | str) -> AnchorCheckpoint:
        wid, tid = _identity(witness_id, "witness_id"), _identity(transition_id, "transition_id")
        identity = (wid, namespace_id)
        with self._lock:
            pending = self._pending.get(identity)
            if pending is None:
                cp = self.get_checkpoint(wid, namespace_id)
                if cp.last_transition_id == tid:
                    verified = self._registry.verify_new_attestation(envelope, expected_witness_id=wid, expected_namespace=namespace_id)
                    if verified.attestation_digest == cp.last_attestation_digest:
                        return cp
                raise ExternalAnchorConflict("no matching pending anchor transition")
            if pending.transition_id != tid:
                raise ExternalAnchorConflict("transition_id does not match pending anchor")
            verified = self._registry.verify_new_attestation(
                envelope, expected_witness_id=wid, expected_namespace=namespace_id)
            if verified.attestation_digest != pending.attestation_digest:
                raise ExternalAnchorCorruption("Witness attestation differs from prepared anchor digest")
            cp = self.get_checkpoint(wid, namespace_id)
            if cp.checkpoint_digest != pending.expected_checkpoint_digest:
                raise ExternalAnchorCorruption("checkpoint changed while transition was pending")
            signer_record = self._registry.get_record(wid, verified.signer_key_id)
            if (signer_record.status != "ACTIVE"
                    or verified.signer_key_id != cp.key_id
                    or verified.signer_public_key_sha256 != cp.public_key_sha256
                    or verified.trust_revision != signer_record.key.trust_revision):
                raise ExternalAnchorConflict("prepared signer is no longer the anchored ACTIVE key")
            fields = {
                "witness_id": wid, "namespace_id": namespace_id, "anchor_revision": cp.anchor_revision + 1,
                "witness_revision": verified.witness_revision, "head_sequence": verified.head_sequence,
                "head_root_sha256": verified.head_root_sha256, "pending_intent_id": verified.pending_intent_id,
                "last_attestation_digest": verified.attestation_digest, "last_phase": verified.phase,
                "last_intent_id": verified.intent_id, "trust_revision": cp.trust_revision,
                "key_id": verified.signer_key_id, "public_key_sha256": verified.signer_public_key_sha256,
                "previous_checkpoint_digest": cp.checkpoint_digest, "last_transition_id": tid,
            }
            updated = AnchorCheckpoint(**fields, checkpoint_digest=self._digest(fields))
            self._checkpoints[identity] = updated
            self._history[(wid, namespace_id, tid)] = verified.attestation_digest
            del self._pending[identity]
            return updated

    def assert_witness_matches(self, witness_id: str, namespace_id: str, *, witness_revision: int,
                               head_sequence: int, head_root_sha256: str, last_attestation_digest: str,
                               pending_intent_id: str | None) -> AnchorCheckpoint:
        cp = self.get_checkpoint(witness_id, namespace_id)
        observed = (witness_revision, head_sequence, head_root_sha256, last_attestation_digest, pending_intent_id)
        anchored = (cp.witness_revision, cp.head_sequence, cp.head_root_sha256,
                    cp.last_attestation_digest, cp.pending_intent_id)
        if observed != anchored:
            raise ExternalAnchorCorruption("Witness state is behind, ahead of, or forked from external anchor")
        if self._registry.revision(witness_id) != cp.trust_revision:
            raise ExternalAnchorConflict("Anchor trust revision is behind the External Trust Registry; synchronize first")
        if self.get_pending(witness_id, namespace_id) is not None:
            raise ExternalAnchorConflict("anchor has an unresolved pending transition")
        return cp


__all__ = [
    "AnchorCheckpoint", "ExternalAnchorConflict", "ExternalAnchorCorruption", "ExternalAnchorError",
    "ExternalTrustRegistryError", "InMemoryExternalTrustRegistry", "InMemoryExternalWitnessAnchor",
    "PendingAnchorTransition", "TrustKeyRecord", "sign_key_rotation",
]
