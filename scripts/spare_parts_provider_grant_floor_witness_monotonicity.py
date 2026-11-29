#!/usr/bin/env python3
"""Fail-closed monotonicity guard for an External Witness Anchor.

The witness implementation is an injected authority and MUST live outside the
Anchor database's rollback/failure domain. The in-memory implementation below
is a deterministic test fake only; it is not durable or production independent.
"""
from __future__ import annotations
import hashlib
import json
import threading
from dataclasses import dataclass
from typing import Any, Protocol
from scripts.spare_parts_provider_grant_floor_witness_external_anchor import (
    AnchorCheckpoint, ExternalAnchorCorruption, ExternalAnchorError,
    PendingAnchorTransition,
)


@dataclass(frozen=True)
class MonotonicityRecord:
    witness_id: str
    namespace_id: str
    sequence: int
    checkpoint_digest: str
    pending_transition_id: str | None
    pending_attestation_digest: str | None
    state_digest: str
    previous_record_digest: str
    record_digest: str


class MonotonicityWitness(Protocol):
    """Contract for an independently protected monotonic CAS service."""
    def initialize(self, checkpoint: AnchorCheckpoint, pending: PendingAnchorTransition | None) -> MonotonicityRecord: ...
    def read(self, witness_id: str, namespace_id: str) -> MonotonicityRecord: ...
    def advance(self, expected_sequence: int, expected_record_digest: str,
                checkpoint: AnchorCheckpoint, pending: PendingAnchorTransition | None) -> MonotonicityRecord: ...


def _state_digest(checkpoint: AnchorCheckpoint, pending: PendingAnchorTransition | None) -> str:
    fields = {
        "checkpoint_digest": checkpoint.checkpoint_digest,
        "pending_transition_id": pending.transition_id if pending else None,
        "pending_attestation_digest": pending.attestation_digest if pending else None,
        "pending_expected_checkpoint_digest": pending.expected_checkpoint_digest if pending else None,
    }
    payload = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(b"cnc-anchor-monotonicity-state-v1\x00" + payload).hexdigest()


def _record(checkpoint: AnchorCheckpoint, pending: PendingAnchorTransition | None,
            sequence: int, previous_digest: str) -> MonotonicityRecord:
    state = _state_digest(checkpoint, pending)
    fields = {
        "witness_id": checkpoint.witness_id, "namespace_id": checkpoint.namespace_id,
        "sequence": sequence, "checkpoint_digest": checkpoint.checkpoint_digest,
        "pending_transition_id": pending.transition_id if pending else None,
        "pending_attestation_digest": pending.attestation_digest if pending else None,
        "state_digest": state, "previous_record_digest": previous_digest,
    }
    payload = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    digest = hashlib.sha256(b"cnc-anchor-monotonicity-record-v1\x00" + payload).hexdigest()
    return MonotonicityRecord(**fields, record_digest=digest)


class InMemoryMonotonicityWitness:
    """Volatile linearizable test fake; never use as a production rollback anchor."""
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._records: dict[tuple[str, str], MonotonicityRecord] = {}

    def initialize(self, checkpoint: AnchorCheckpoint, pending: PendingAnchorTransition | None) -> MonotonicityRecord:
        key = (checkpoint.witness_id, checkpoint.namespace_id)
        with self._lock:
            if key in self._records:
                raise ExternalAnchorError("monotonicity witness is already initialized")
            record = _record(checkpoint, pending, 0, "0" * 64)
            self._records[key] = record
            return record

    def read(self, witness_id: str, namespace_id: str) -> MonotonicityRecord:
        with self._lock:
            try:
                return self._records[(witness_id, namespace_id)]
            except KeyError as exc:
                raise ExternalAnchorCorruption("independent monotonicity record is missing") from exc

    def advance(self, expected_sequence: int, expected_record_digest: str,
                checkpoint: AnchorCheckpoint, pending: PendingAnchorTransition | None) -> MonotonicityRecord:
        key = (checkpoint.witness_id, checkpoint.namespace_id)
        with self._lock:
            current = self.read(*key)
            if current.sequence != expected_sequence or current.record_digest != expected_record_digest:
                raise ExternalAnchorCorruption("monotonicity witness CAS mismatch")
            candidate = _record(checkpoint, pending, current.sequence + 1, current.record_digest)
            self._records[key] = candidate
            return candidate


class MonotonicityGuardedAnchor:
    """Wrap an Anchor adapter; any unrecorded or rolled-back state fails closed."""
    def __init__(self, anchor: Any, witness: MonotonicityWitness) -> None:
        self.anchor = anchor
        self.witness = witness

    def _snapshot(self, witness_id: str, namespace_id: str):
        checkpoint = self.anchor.get_checkpoint(witness_id, namespace_id)
        pending = self.anchor.get_pending(witness_id, namespace_id)
        return checkpoint, pending

    def _assert_current(self, witness_id: str, namespace_id: str) -> MonotonicityRecord:
        checkpoint, pending = self._snapshot(witness_id, namespace_id)
        record = self.witness.read(witness_id, namespace_id)
        observed = _record(checkpoint, pending, record.sequence, record.previous_record_digest)
        if (observed.state_digest != record.state_digest or
                observed.checkpoint_digest != record.checkpoint_digest or
                observed.pending_transition_id != record.pending_transition_id or
                observed.pending_attestation_digest != record.pending_attestation_digest or
                observed.record_digest != record.record_digest):
            raise ExternalAnchorCorruption("Anchor state does not match independent monotonicity witness; fail closed")
        return record

    def bootstrap(self, *args: Any, **kwargs: Any) -> AnchorCheckpoint:
        checkpoint = self.anchor.bootstrap(*args, **kwargs)
        pending = self.anchor.get_pending(checkpoint.witness_id, checkpoint.namespace_id)
        self.witness.initialize(checkpoint, pending)
        return checkpoint

    def _invoke(self, method: str, witness_id: str, namespace_id: str, *args: Any, **kwargs: Any):
        prior = self._assert_current(witness_id, namespace_id)
        result = getattr(self.anchor, method)(witness_id, namespace_id, *args, **kwargs)
        checkpoint, pending = self._snapshot(witness_id, namespace_id)
        if _state_digest(checkpoint, pending) != prior.state_digest:
            self.witness.advance(prior.sequence, prior.record_digest, checkpoint, pending)
        return result

    def get_checkpoint(self, witness_id: str, namespace_id: str) -> AnchorCheckpoint:
        self._assert_current(witness_id, namespace_id)
        return self.anchor.get_checkpoint(witness_id, namespace_id)

    def get_pending(self, witness_id: str, namespace_id: str) -> PendingAnchorTransition | None:
        self._assert_current(witness_id, namespace_id)
        return self.anchor.get_pending(witness_id, namespace_id)

    def synchronize_trust(self, witness_id: str, namespace_id: str, **kwargs: Any) -> AnchorCheckpoint:
        return self._invoke("synchronize_trust", witness_id, namespace_id, **kwargs)

    def prepare(self, witness_id: str, namespace_id: str, transition_id: str, envelope: Any, **kwargs: Any) -> PendingAnchorTransition:
        return self._invoke("prepare", witness_id, namespace_id, transition_id, envelope, **kwargs)

    def commit(self, witness_id: str, namespace_id: str, transition_id: str, envelope: Any) -> AnchorCheckpoint:
        return self._invoke("commit", witness_id, namespace_id, transition_id, envelope)

    def assert_witness_matches(self, witness_id: str, namespace_id: str, **kwargs: Any) -> AnchorCheckpoint:
        self._assert_current(witness_id, namespace_id)
        return self.anchor.assert_witness_matches(witness_id, namespace_id, **kwargs)


__all__ = ["InMemoryMonotonicityWitness", "MonotonicityGuardedAnchor", "MonotonicityRecord", "MonotonicityWitness"]
