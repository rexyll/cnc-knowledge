#!/usr/bin/env python3
"""Typed independent monotonic-checkpoint contract for Time Authority policy history.

The included in-memory implementation is a deterministic test fake only. A
production witness must run in a separately administered, rollback-resistant
failure domain and provide authenticated linearizable CAS semantics.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from dataclasses import dataclass
from typing import Protocol

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history import (
    PolicyHistoryAuthoritySnapshot,
    TrustPolicyHistoryAnchorCheckpoint,
    TrustPolicyHistoryVerificationResult,
    _as_utc,
    _authority_certificate,
    _verify_signature,
    trust_policy_history_anchor_signing_bytes,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_sqlite import (
    SQLiteTrustPolicySnapshotHistoryStore,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    TimeAuthorityIntegrityError,
)

_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_ZERO = "0" * 64
_MAX_SEQUENCE = (1 << 63) - 1
_RECORD_DOMAIN = b"cnc-time-authority-policy-history-witness-record-v1\x00"
_REQUEST_DOMAIN = b"cnc-time-authority-policy-history-witness-request-v1\x00"


class PolicyHistoryWitnessError(TimeAuthorityIntegrityError):
    """Base error for the independent policy-history checkpoint witness contract."""


class PolicyHistoryWitnessConflict(PolicyHistoryWitnessError):
    """Stale CAS, invalid monotonic transition, or idempotency-key reuse."""


class PolicyHistoryWitnessMissing(PolicyHistoryWitnessError):
    """No independently initialized checkpoint exists for the policy."""


@dataclass(frozen=True)
class PolicyHistoryCheckpointWitnessRecord:
    """Immutable high-watermark record retained by an independent witness."""

    witness_id: str
    policy_id: str
    sequence: int
    request_id: str
    checkpoint: TrustPolicyHistoryAnchorCheckpoint
    checkpoint_digest: str
    previous_record_digest: str
    record_digest: str


class PolicyHistoryCheckpointWitness(Protocol):
    """Contract for a separately protected, linearizable monotonic CAS service."""

    def initialize(
        self,
        checkpoint: TrustPolicyHistoryAnchorCheckpoint,
        *,
        authority_snapshot: PolicyHistoryAuthoritySnapshot,
        request_id: str,
        expected_absent: bool,
    ) -> PolicyHistoryCheckpointWitnessRecord: ...

    def read(self, policy_id: str) -> PolicyHistoryCheckpointWitnessRecord: ...

    def advance(
        self,
        expected_sequence: int,
        expected_record_digest: str,
        checkpoint: TrustPolicyHistoryAnchorCheckpoint,
        *,
        authority_snapshot: PolicyHistoryAuthoritySnapshot,
        request_id: str,
    ) -> PolicyHistoryCheckpointWitnessRecord: ...

    def get_request(self, request_id: str) -> PolicyHistoryCheckpointWitnessRecord | None: ...


def _identity(value: str, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise PolicyHistoryWitnessError(f"{field} is invalid")
    return value


def _validate_checkpoint(
    checkpoint: TrustPolicyHistoryAnchorCheckpoint,
    authority_snapshot: PolicyHistoryAuthoritySnapshot,
) -> str:
    if not isinstance(checkpoint, TrustPolicyHistoryAnchorCheckpoint):
        raise PolicyHistoryWitnessError("a signed TrustPolicyHistoryAnchorCheckpoint is required")
    if not isinstance(authority_snapshot, PolicyHistoryAuthoritySnapshot):
        raise PolicyHistoryWitnessError("an out-of-band PolicyHistoryAuthoritySnapshot is required")
    if (
        checkpoint.authority_id != authority_snapshot.authority_id
        or checkpoint.authority_revision != authority_snapshot.revision
        or checkpoint.authority_snapshot_digest != authority_snapshot.snapshot_digest
        or checkpoint.signature_algorithm not in authority_snapshot.allowed_signature_algorithms
    ):
        raise PolicyHistoryWitnessError("checkpoint authority pin does not match the configured authority")
    try:
        payload = trust_policy_history_anchor_signing_bytes(checkpoint)
        certificate = _authority_certificate(authority_snapshot, checkpoint.created_at)
        _verify_signature(
            certificate,
            checkpoint.signature_algorithm,
            checkpoint.signature,
            payload,
        )
    except TimeAuthorityIntegrityError as exc:
        raise PolicyHistoryWitnessError("checkpoint signature or signed claims are invalid") from exc
    digest = hashlib.sha256(payload + checkpoint.signature).hexdigest()
    if digest != checkpoint.checkpoint_digest:
        raise PolicyHistoryWitnessError("checkpoint digest calculation is inconsistent")
    return digest


def _record_payload(
    witness_id: str,
    policy_id: str,
    sequence: int,
    request_id: str,
    checkpoint_digest: str,
    previous_record_digest: str,
) -> bytes:
    fields = {
        "schema_version": 1,
        "record_type": "TIME_AUTHORITY_POLICY_HISTORY_MONOTONIC_CHECKPOINT",
        "witness_id": witness_id,
        "policy_id": policy_id,
        "sequence": sequence,
        "request_id": request_id,
        "checkpoint_digest": checkpoint_digest,
        "previous_record_digest": previous_record_digest,
    }
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _make_record(
    witness_id: str,
    checkpoint: TrustPolicyHistoryAnchorCheckpoint,
    sequence: int,
    request_id: str,
    previous_record_digest: str,
    checkpoint_digest: str,
) -> PolicyHistoryCheckpointWitnessRecord:
    payload = _record_payload(
        witness_id,
        checkpoint.policy_id,
        sequence,
        request_id,
        checkpoint_digest,
        previous_record_digest,
    )
    digest = hashlib.sha256(_RECORD_DOMAIN + payload).hexdigest()
    return PolicyHistoryCheckpointWitnessRecord(
        witness_id=witness_id,
        policy_id=checkpoint.policy_id,
        sequence=sequence,
        request_id=request_id,
        checkpoint=checkpoint,
        checkpoint_digest=checkpoint_digest,
        previous_record_digest=previous_record_digest,
        record_digest=digest,
    )


def _validate_record(record: PolicyHistoryCheckpointWitnessRecord) -> None:
    if not isinstance(record, PolicyHistoryCheckpointWitnessRecord):
        raise PolicyHistoryWitnessError("PolicyHistoryCheckpointWitnessRecord is required")
    _identity(record.witness_id, "witness_id")
    _identity(record.policy_id, "policy_id")
    _identity(record.request_id, "request_id")
    if isinstance(record.sequence, bool) or not isinstance(record.sequence, int):
        raise PolicyHistoryWitnessError("witness sequence must be an integer")
    if record.sequence < 0 or record.sequence > _MAX_SEQUENCE:
        raise PolicyHistoryWitnessError("witness sequence is outside the supported range")
    if not isinstance(record.checkpoint, TrustPolicyHistoryAnchorCheckpoint):
        raise PolicyHistoryWitnessError("witness record checkpoint is malformed")
    if record.checkpoint.policy_id != record.policy_id:
        raise PolicyHistoryWitnessError("witness record policy identity differs from checkpoint")
    if not _SHA256_RE.fullmatch(record.checkpoint_digest):
        raise PolicyHistoryWitnessError("witness checkpoint digest is malformed")
    if record.checkpoint_digest != record.checkpoint.checkpoint_digest:
        raise PolicyHistoryWitnessError("witness record checkpoint digest mismatch")
    if not _SHA256_RE.fullmatch(record.previous_record_digest):
        raise PolicyHistoryWitnessError("witness previous record digest is malformed")
    if not _SHA256_RE.fullmatch(record.record_digest):
        raise PolicyHistoryWitnessError("witness record digest is malformed")
    expected = hashlib.sha256(
        _RECORD_DOMAIN
        + _record_payload(
            record.witness_id,
            record.policy_id,
            record.sequence,
            record.request_id,
            record.checkpoint_digest,
            record.previous_record_digest,
        )
    ).hexdigest()
    if expected != record.record_digest:
        raise PolicyHistoryWitnessError("witness record digest mismatch")


def _request_digest(
    operation: str,
    policy_id: str,
    request_id: str,
    checkpoint_digest: str,
    expected_sequence: int | None,
    expected_record_digest: str | None,
) -> str:
    payload = {
        "operation": operation,
        "policy_id": policy_id,
        "request_id": request_id,
        "checkpoint_digest": checkpoint_digest,
        "expected_sequence": expected_sequence,
        "expected_record_digest": expected_record_digest,
    }
    return hashlib.sha256(
        _REQUEST_DOMAIN
        + json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def _assert_checkpoint_progression(
    previous: TrustPolicyHistoryAnchorCheckpoint,
    current: TrustPolicyHistoryAnchorCheckpoint,
) -> None:
    if current.policy_id != previous.policy_id:
        raise PolicyHistoryWitnessConflict("checkpoint policy identity cannot change")
    if current.first_revision != previous.first_revision:
        raise PolicyHistoryWitnessConflict("history first_revision is immutable after witness bootstrap")
    if current.head_revision != previous.head_revision + 1:
        raise PolicyHistoryWitnessConflict("checkpoint head_revision must advance exactly by one")
    if current.head_record_digest == previous.head_record_digest:
        raise PolicyHistoryWitnessConflict("checkpoint head record digest did not advance")
    if current.head_snapshot_sha256 == previous.head_snapshot_sha256:
        raise PolicyHistoryWitnessConflict("checkpoint head snapshot digest did not advance")
    if (
        current.authority_id != previous.authority_id
        or current.authority_revision != previous.authority_revision
        or current.authority_snapshot_digest != previous.authority_snapshot_digest
        or current.signature_algorithm != previous.signature_algorithm
    ):
        raise PolicyHistoryWitnessConflict(
            "PolicyHistoryAuthority rotation requires a separately approved trust-transition protocol"
        )
    if _as_utc(current.created_at, "current checkpoint time") < _as_utc(
        previous.created_at, "previous checkpoint time"
    ):
        raise PolicyHistoryWitnessConflict("checkpoint creation time cannot move backwards")


class InMemoryPolicyHistoryCheckpointWitness:
    """Volatile test fake; not durable and not an independent production failure domain."""

    local_only = True

    def __init__(self, witness_id: str) -> None:
        self.witness_id = _identity(witness_id, "witness_id")
        self._lock = threading.RLock()
        self._records: dict[str, PolicyHistoryCheckpointWitnessRecord] = {}
        self._requests: dict[str, tuple[str, PolicyHistoryCheckpointWitnessRecord]] = {}

    def initialize(
        self,
        checkpoint: TrustPolicyHistoryAnchorCheckpoint,
        *,
        authority_snapshot: PolicyHistoryAuthoritySnapshot,
        request_id: str,
        expected_absent: bool,
    ) -> PolicyHistoryCheckpointWitnessRecord:
        _identity(request_id, "request_id")
        if expected_absent is not True:
            raise PolicyHistoryWitnessConflict("bootstrap requires explicit expected_absent=True")
        checkpoint_digest = _validate_checkpoint(checkpoint, authority_snapshot)
        payload_digest = _request_digest(
            "INITIALIZE", checkpoint.policy_id, request_id, checkpoint_digest, None, None
        )
        with self._lock:
            replay = self._requests.get(request_id)
            if replay is not None:
                if replay[0] == payload_digest:
                    return replay[1]
                raise PolicyHistoryWitnessConflict("request_id was reused for a different witness operation")
            if checkpoint.policy_id in self._records:
                raise PolicyHistoryWitnessConflict("policy history witness is already initialized")
            record = _make_record(
                self.witness_id, checkpoint, 0, request_id, _ZERO, checkpoint_digest
            )
            _validate_record(record)
            self._records[checkpoint.policy_id] = record
            self._requests[request_id] = (payload_digest, record)
            return record

    def read(self, policy_id: str) -> PolicyHistoryCheckpointWitnessRecord:
        _identity(policy_id, "policy_id")
        with self._lock:
            try:
                record = self._records[policy_id]
            except KeyError as exc:
                raise PolicyHistoryWitnessMissing("independent policy-history checkpoint is missing") from exc
            _validate_record(record)
            return record

    def advance(
        self,
        expected_sequence: int,
        expected_record_digest: str,
        checkpoint: TrustPolicyHistoryAnchorCheckpoint,
        *,
        authority_snapshot: PolicyHistoryAuthoritySnapshot,
        request_id: str,
    ) -> PolicyHistoryCheckpointWitnessRecord:
        _identity(request_id, "request_id")
        if isinstance(expected_sequence, bool) or not isinstance(expected_sequence, int):
            raise PolicyHistoryWitnessError("expected_sequence must be an integer")
        if expected_sequence < 0 or expected_sequence >= _MAX_SEQUENCE:
            raise PolicyHistoryWitnessError("expected_sequence is outside the supported range")
        if not isinstance(expected_record_digest, str) or not _SHA256_RE.fullmatch(expected_record_digest):
            raise PolicyHistoryWitnessError("expected_record_digest must be lowercase SHA-256 hex")
        checkpoint_digest = _validate_checkpoint(checkpoint, authority_snapshot)
        payload_digest = _request_digest(
            "ADVANCE",
            checkpoint.policy_id,
            request_id,
            checkpoint_digest,
            expected_sequence,
            expected_record_digest,
        )
        with self._lock:
            replay = self._requests.get(request_id)
            if replay is not None:
                if replay[0] == payload_digest:
                    return replay[1]
                raise PolicyHistoryWitnessConflict("request_id was reused for a different witness operation")
            current = self.read(checkpoint.policy_id)
            if current.sequence != expected_sequence or current.record_digest != expected_record_digest:
                raise PolicyHistoryWitnessConflict("monotonic checkpoint CAS mismatch")
            if current.sequence >= _MAX_SEQUENCE:
                raise PolicyHistoryWitnessConflict("monotonic checkpoint sequence is exhausted")
            _assert_checkpoint_progression(current.checkpoint, checkpoint)
            record = _make_record(
                self.witness_id,
                checkpoint,
                current.sequence + 1,
                request_id,
                current.record_digest,
                checkpoint_digest,
            )
            _validate_record(record)
            self._records[checkpoint.policy_id] = record
            self._requests[request_id] = (payload_digest, record)
            return record

    def get_request(self, request_id: str) -> PolicyHistoryCheckpointWitnessRecord | None:
        _identity(request_id, "request_id")
        with self._lock:
            found = self._requests.get(request_id)
            if found is None:
                return None
            _validate_record(found[1])
            return found[1]


def initialize_policy_history_witness(
    store: SQLiteTrustPolicySnapshotHistoryStore,
    witness: PolicyHistoryCheckpointWitness,
    checkpoint: TrustPolicyHistoryAnchorCheckpoint,
    *,
    authority_snapshot: PolicyHistoryAuthoritySnapshot,
    request_id: str,
) -> PolicyHistoryCheckpointWitnessRecord:
    """Explicitly bootstrap the witness only after the local history matches the signed checkpoint."""
    result = store.verify_history(
        checkpoint.policy_id,
        trusted_checkpoint=checkpoint,
        authority_snapshot=authority_snapshot,
    )
    if result.decision.value != "ACCEPT" or result.status.value != "VERIFIED":
        raise PolicyHistoryWitnessError(
            f"local SQLite history does not match bootstrap checkpoint: {result.status.value}"
        )
    return witness.initialize(
        checkpoint,
        authority_snapshot=authority_snapshot,
        request_id=request_id,
        expected_absent=True,
    )


def publish_policy_history_checkpoint(
    store: SQLiteTrustPolicySnapshotHistoryStore,
    witness: PolicyHistoryCheckpointWitness,
    checkpoint: TrustPolicyHistoryAnchorCheckpoint,
    *,
    authority_snapshot: PolicyHistoryAuthoritySnapshot,
    request_id: str,
) -> PolicyHistoryCheckpointWitnessRecord:
    """Publish a new signed head only after the SQLite history verifies against it."""
    result = store.verify_history(
        checkpoint.policy_id,
        trusted_checkpoint=checkpoint,
        authority_snapshot=authority_snapshot,
    )
    if result.decision.value != "ACCEPT" or result.status.value != "VERIFIED":
        raise PolicyHistoryWitnessError(
            f"local SQLite history does not match proposed checkpoint: {result.status.value}"
        )
    prior_request = witness.get_request(request_id)
    if prior_request is not None:
        _validate_record(prior_request)
        if (
            prior_request.policy_id != checkpoint.policy_id
            or prior_request.checkpoint_digest != checkpoint.checkpoint_digest
        ):
            raise PolicyHistoryWitnessConflict("request_id was already used for a different checkpoint")
        return prior_request

    current = witness.read(checkpoint.policy_id)
    if current.checkpoint_digest == checkpoint.checkpoint_digest:
        return current
    return witness.advance(
        current.sequence,
        current.record_digest,
        checkpoint,
        authority_snapshot=authority_snapshot,
        request_id=request_id,
    )


def verify_policy_history_with_witness(
    store: SQLiteTrustPolicySnapshotHistoryStore,
    witness: PolicyHistoryCheckpointWitness,
    policy_id: str,
    *,
    authority_snapshot: PolicyHistoryAuthoritySnapshot,
) -> TrustPolicyHistoryVerificationResult:
    """Verify local history against the latest checkpoint read from the witness."""
    record = witness.read(policy_id)
    _validate_record(record)
    if record.witness_id != getattr(witness, "witness_id", record.witness_id):
        raise PolicyHistoryWitnessError("witness record identity differs from configured witness")
    return store.verify_history(
        policy_id,
        trusted_checkpoint=record.checkpoint,
        authority_snapshot=authority_snapshot,
    )


__all__ = [
    "PolicyHistoryWitnessError",
    "PolicyHistoryWitnessConflict",
    "PolicyHistoryWitnessMissing",
    "PolicyHistoryCheckpointWitnessRecord",
    "PolicyHistoryCheckpointWitness",
    "InMemoryPolicyHistoryCheckpointWitness",
    "initialize_policy_history_witness",
    "publish_policy_history_checkpoint",
    "verify_policy_history_with_witness",
]
