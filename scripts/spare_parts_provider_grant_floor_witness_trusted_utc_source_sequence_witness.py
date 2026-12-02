#!/usr/bin/env python3
"""Checkpoint witness for TrustedUtcSource / Trusted Time Issuer progress.

The Protocol is designed for a separately operated, linearizable monotonic
witness. The included InMemory implementation is local-only synthetic test
support and is not an independent or durable security boundary.
"""
from __future__ import annotations

import hashlib
import re
import threading
from dataclasses import dataclass
from typing import Any, Mapping, Protocol

import rfc8785


_FORMAT = "cnc-trusted-utc-source-sequence-checkpoint-v1"
_RECORD_FORMAT = "cnc-trusted-utc-source-sequence-witness-record-v1"
_CHECKPOINT_DOMAIN = b"cnc-trusted-utc-source-sequence-checkpoint-v1\x00"
_RECORD_DOMAIN = b"cnc-trusted-utc-source-sequence-witness-record-v1\x00"
_ZERO = "0" * 64
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_HEX_RE = re.compile(r"[0-9a-f]{64}\Z")


class TrustedUtcSourceSequenceWitnessError(RuntimeError):
    """Base error for source-sequence checkpoint witnessing."""


class TrustedUtcSourceSequenceWitnessConflict(TrustedUtcSourceSequenceWitnessError):
    """A request-ID, CAS, namespace, or monotonicity conflict."""


class TrustedUtcSourceSequenceWitnessIntegrityError(TrustedUtcSourceSequenceWitnessError):
    """A malformed or internally inconsistent checkpoint/record."""


class TrustedUtcSourceSequenceWitnessUnavailable(TrustedUtcSourceSequenceWitnessError):
    """The configured witness cannot currently provide a trusted answer."""


class TrustedUtcSourceSequenceWitnessBootstrapRequired(TrustedUtcSourceSequenceWitnessError):
    """The witness namespace has not been explicitly bootstrapped."""


class TrustedUtcSourceSequenceWitnessRollbackDetected(TrustedUtcSourceSequenceWitnessError):
    """The local issuer history is behind its separately witnessed checkpoint."""


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise TrustedUtcSourceSequenceWitnessIntegrityError(f"{field.upper()}_INVALID")
    return value


def _positive(value: Any, field: str, *, allow_zero: bool = False) -> int:
    minimum = 0 if allow_zero else 1
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise TrustedUtcSourceSequenceWitnessIntegrityError(f"{field.upper()}_INVALID")
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _HEX_RE.fullmatch(value):
        raise TrustedUtcSourceSequenceWitnessIntegrityError(f"{field.upper()}_INVALID")
    return value


def _sha256(domain: bytes, value: Mapping[str, Any]) -> str:
    return hashlib.sha256(domain + rfc8785.dumps(dict(value))).hexdigest()


@dataclass(frozen=True)
class TrustedUtcSourceSequenceCheckpoint:
    """Immutable, identity-pinned view of one verified Issuer/source history head."""

    witness_id: str
    namespace_id: str
    issuer_id: str
    issuer_epoch: int
    issuer_cluster_id: str
    issuer_key_id: str
    issuer_trust_revision: int
    issuer_public_key_sha256: str
    source_id: str
    source_authority_id: str
    source_authority_epoch: int
    source_cluster_id: str
    source_key_id: str
    source_trust_revision: int
    source_public_key_sha256: str
    source_pin_sha256: str
    issuer_sequence: int
    issuer_event_digest: str
    issuer_previous_event_digest: str
    source_sequence: int
    source_attestation_digest: str
    source_previous_attestation_digest: str

    def __post_init__(self) -> None:
        for field in (
            "witness_id", "namespace_id", "issuer_id", "issuer_cluster_id",
            "issuer_key_id", "source_id", "source_authority_id",
            "source_cluster_id", "source_key_id",
        ):
            _identity(getattr(self, field), field)
        for field in (
            "issuer_epoch", "issuer_trust_revision", "source_authority_epoch",
            "source_trust_revision",
        ):
            _positive(getattr(self, field), field)
        for field in (
            "issuer_public_key_sha256", "source_public_key_sha256",
            "source_pin_sha256", "issuer_event_digest",
            "issuer_previous_event_digest", "source_attestation_digest",
            "source_previous_attestation_digest",
        ):
            _digest(getattr(self, field), field)
        _positive(self.issuer_sequence, "issuer_sequence", allow_zero=True)
        _positive(self.source_sequence, "source_sequence", allow_zero=True)
        if self.issuer_sequence == 0:
            if (
                self.source_sequence != 0
                or self.issuer_event_digest != _ZERO
                or self.issuer_previous_event_digest != _ZERO
                or self.source_attestation_digest != _ZERO
                or self.source_previous_attestation_digest != _ZERO
            ):
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "GENESIS_CHECKPOINT_FIELDS_INVALID"
                )
        elif (
            self.source_sequence < 1
            or self.issuer_event_digest == _ZERO
            or self.source_attestation_digest == _ZERO
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "NON_GENESIS_CHECKPOINT_FIELDS_INVALID"
            )

    @classmethod
    def from_issuer_checkpoint(
        cls,
        value: Mapping[str, Any],
        *,
        witness_id: str,
        namespace_id: str,
    ) -> "TrustedUtcSourceSequenceCheckpoint":
        if not isinstance(value, Mapping):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "ISSUER_CHECKPOINT_NOT_A_MAPPING"
            )
        expected = {
            "authority_id", "authority_epoch", "cluster_id", "key_id",
            "trust_revision", "issuer_public_key_sha256", "source_id",
            "source_authority_id", "source_authority_epoch",
            "source_cluster_id", "source_key_id", "source_trust_revision",
            "source_public_key_sha256", "source_pin_sha256", "issuer_sequence",
            "issuer_event_digest", "issuer_previous_event_digest",
            "source_sequence", "source_attestation_digest",
            "source_previous_attestation_digest",
        }
        if set(value) != expected:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "ISSUER_CHECKPOINT_FIELDS_MISMATCH"
            )
        return cls(
            witness_id=witness_id,
            namespace_id=namespace_id,
            issuer_id=value["authority_id"],
            issuer_epoch=value["authority_epoch"],
            issuer_cluster_id=value["cluster_id"],
            issuer_key_id=value["key_id"],
            issuer_trust_revision=value["trust_revision"],
            issuer_public_key_sha256=value["issuer_public_key_sha256"],
            source_id=value["source_id"],
            source_authority_id=value["source_authority_id"],
            source_authority_epoch=value["source_authority_epoch"],
            source_cluster_id=value["source_cluster_id"],
            source_key_id=value["source_key_id"],
            source_trust_revision=value["source_trust_revision"],
            source_public_key_sha256=value["source_public_key_sha256"],
            source_pin_sha256=value["source_pin_sha256"],
            issuer_sequence=value["issuer_sequence"],
            issuer_event_digest=value["issuer_event_digest"],
            issuer_previous_event_digest=value["issuer_previous_event_digest"],
            source_sequence=value["source_sequence"],
            source_attestation_digest=value["source_attestation_digest"],
            source_previous_attestation_digest=value[
                "source_previous_attestation_digest"
            ],
        )

    def to_wire(self) -> dict[str, Any]:
        return {
            "format": _FORMAT,
            "witness_id": self.witness_id,
            "namespace_id": self.namespace_id,
            "issuer_id": self.issuer_id,
            "issuer_epoch": self.issuer_epoch,
            "issuer_cluster_id": self.issuer_cluster_id,
            "issuer_key_id": self.issuer_key_id,
            "issuer_trust_revision": self.issuer_trust_revision,
            "issuer_public_key_sha256": self.issuer_public_key_sha256,
            "source_id": self.source_id,
            "source_authority_id": self.source_authority_id,
            "source_authority_epoch": self.source_authority_epoch,
            "source_cluster_id": self.source_cluster_id,
            "source_key_id": self.source_key_id,
            "source_trust_revision": self.source_trust_revision,
            "source_public_key_sha256": self.source_public_key_sha256,
            "source_pin_sha256": self.source_pin_sha256,
            "issuer_sequence": self.issuer_sequence,
            "issuer_event_digest": self.issuer_event_digest,
            "issuer_previous_event_digest": self.issuer_previous_event_digest,
            "source_sequence": self.source_sequence,
            "source_attestation_digest": self.source_attestation_digest,
            "source_previous_attestation_digest": self.source_previous_attestation_digest,
        }

    @property
    def checkpoint_digest(self) -> str:
        return _sha256(_CHECKPOINT_DOMAIN, self.to_wire())

    @property
    def identity_tuple(self) -> tuple[Any, ...]:
        return (
            self.witness_id, self.namespace_id, self.issuer_id, self.issuer_epoch,
            self.issuer_cluster_id, self.issuer_key_id, self.issuer_trust_revision,
            self.issuer_public_key_sha256, self.source_id, self.source_authority_id,
            self.source_authority_epoch, self.source_cluster_id, self.source_key_id,
            self.source_trust_revision, self.source_public_key_sha256,
            self.source_pin_sha256,
        )


@dataclass(frozen=True)
class TrustedUtcSourceSequenceWitnessRecord:
    """One immutable record in the independent witness's own monotonic chain."""

    witness_id: str
    namespace_id: str
    sequence: int
    previous_record_digest: str
    request_id: str
    operation: str
    checkpoint: TrustedUtcSourceSequenceCheckpoint
    record_digest: str

    def __post_init__(self) -> None:
        _identity(self.witness_id, "witness_id")
        _identity(self.namespace_id, "namespace_id")
        _positive(self.sequence, "witness_sequence")
        _digest(self.previous_record_digest, "previous_record_digest")
        _identity(self.request_id, "request_id")
        if self.operation not in {"BOOTSTRAP", "ADVANCE"}:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_OPERATION_INVALID"
            )
        if (
            self.checkpoint.witness_id != self.witness_id
            or self.checkpoint.namespace_id != self.namespace_id
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_RECORD_CHECKPOINT_SCOPE_MISMATCH"
            )
        _digest(self.record_digest, "record_digest")
        if self.record_digest != self.expected_record_digest:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_RECORD_DIGEST_MISMATCH"
            )
        if self.sequence == 1 and self.previous_record_digest != _ZERO:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_GENESIS_PREDECESSOR_INVALID"
            )
        if self.sequence > 1 and self.previous_record_digest == _ZERO:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_PREDECESSOR_MISSING"
            )

    def body(self) -> dict[str, Any]:
        return {
            "format": _RECORD_FORMAT,
            "witness_id": self.witness_id,
            "namespace_id": self.namespace_id,
            "sequence": self.sequence,
            "previous_record_digest": self.previous_record_digest,
            "request_id": self.request_id,
            "operation": self.operation,
            "checkpoint": self.checkpoint.to_wire(),
            "checkpoint_digest": self.checkpoint.checkpoint_digest,
        }

    @property
    def expected_record_digest(self) -> str:
        return _sha256(_RECORD_DOMAIN, self.body())

    def to_wire(self) -> dict[str, Any]:
        return {**self.body(), "record_digest": self.record_digest}


class TrustedUtcSourceSequenceCheckpointWitness(Protocol):
    """Contract for a separately protected, linearizable monotonic CAS witness."""

    def read(
        self, witness_id: str, namespace_id: str
    ) -> TrustedUtcSourceSequenceWitnessRecord | None: ...

    def initialize(
        self,
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
        *,
        request_id: str,
    ) -> TrustedUtcSourceSequenceWitnessRecord: ...

    def advance(
        self,
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
        *,
        expected_sequence: int,
        expected_record_digest: str,
        request_id: str,
    ) -> TrustedUtcSourceSequenceWitnessRecord: ...


class InMemoryTrustedUtcSourceSequenceCheckpointWitness:
    """Local-only synthetic witness; it is deliberately neither durable nor independent."""

    local_only = True

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._records: dict[tuple[str, str], TrustedUtcSourceSequenceWitnessRecord] = {}
        self._requests: dict[
            tuple[str, str, str], tuple[str, TrustedUtcSourceSequenceWitnessRecord]
        ] = {}
        self.unavailable = False
        self.fail_next_initialize = False
        self.lose_next_initialize_response = False
        self.fail_next_advance = False
        self.lose_next_advance_response = False

    @staticmethod
    def _request_digest(
        operation: str,
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
        *,
        expected_sequence: int | None = None,
        expected_record_digest: str | None = None,
    ) -> str:
        return _sha256(
            _RECORD_DOMAIN,
            {
                "operation": operation,
                "checkpoint_digest": checkpoint.checkpoint_digest,
                "expected_sequence": expected_sequence,
                "expected_record_digest": expected_record_digest,
            },
        )

    @staticmethod
    def _make_record(
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
        *,
        sequence: int,
        previous_record_digest: str,
        request_id: str,
        operation: str,
    ) -> TrustedUtcSourceSequenceWitnessRecord:
        body = {
            "format": _RECORD_FORMAT,
            "witness_id": checkpoint.witness_id,
            "namespace_id": checkpoint.namespace_id,
            "sequence": sequence,
            "previous_record_digest": previous_record_digest,
            "request_id": request_id,
            "operation": operation,
            "checkpoint": checkpoint.to_wire(),
            "checkpoint_digest": checkpoint.checkpoint_digest,
        }
        return TrustedUtcSourceSequenceWitnessRecord(
            witness_id=checkpoint.witness_id,
            namespace_id=checkpoint.namespace_id,
            sequence=sequence,
            previous_record_digest=previous_record_digest,
            request_id=request_id,
            operation=operation,
            checkpoint=checkpoint,
            record_digest=_sha256(_RECORD_DOMAIN, body),
        )

    @staticmethod
    def _validate_genesis(checkpoint: TrustedUtcSourceSequenceCheckpoint) -> None:
        if checkpoint.issuer_sequence != 0 or checkpoint.source_sequence != 0:
            raise TrustedUtcSourceSequenceWitnessConflict(
                "WITNESS_BOOTSTRAP_REQUIRES_ZERO_STATE"
            )

    def _check_available(self) -> None:
        if self.unavailable:
            raise TrustedUtcSourceSequenceWitnessUnavailable(
                "SEQUENCE_CHECKPOINT_WITNESS_UNAVAILABLE"
            )

    def read(
        self, witness_id: str, namespace_id: str
    ) -> TrustedUtcSourceSequenceWitnessRecord | None:
        _identity(witness_id, "witness_id")
        _identity(namespace_id, "namespace_id")
        with self._lock:
            self._check_available()
            record = self._records.get((witness_id, namespace_id))
            if record is not None:
                # Reconstructing the frozen object re-runs all shape and digest checks.
                TrustedUtcSourceSequenceWitnessRecord(**record.__dict__)
            return record

    def initialize(
        self,
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
        *,
        request_id: str,
    ) -> TrustedUtcSourceSequenceWitnessRecord:
        _identity(request_id, "request_id")
        self._validate_genesis(checkpoint)
        key = (checkpoint.witness_id, checkpoint.namespace_id)
        request_key = (*key, request_id)
        request_digest = self._request_digest("BOOTSTRAP", checkpoint)
        with self._lock:
            self._check_available()
            existing_request = self._requests.get(request_key)
            if existing_request is not None:
                if existing_request[0] != request_digest:
                    raise TrustedUtcSourceSequenceWitnessConflict(
                        "WITNESS_REQUEST_ID_REUSE"
                    )
                return existing_request[1]
            if self.fail_next_initialize:
                self.fail_next_initialize = False
                raise TrustedUtcSourceSequenceWitnessUnavailable(
                    "WITNESS_BOOTSTRAP_OUTCOME_UNKNOWN"
                )
            if key in self._records:
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "WITNESS_ALREADY_BOOTSTRAPPED"
                )
            record = self._make_record(
                checkpoint,
                sequence=1,
                previous_record_digest=_ZERO,
                request_id=request_id,
                operation="BOOTSTRAP",
            )
            self._records[key] = record
            self._requests[request_key] = (request_digest, record)
            if self.lose_next_initialize_response:
                self.lose_next_initialize_response = False
                raise TrustedUtcSourceSequenceWitnessUnavailable(
                    "WITNESS_BOOTSTRAP_RESPONSE_LOST"
                )
            return record

    def advance(
        self,
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
        *,
        expected_sequence: int,
        expected_record_digest: str,
        request_id: str,
    ) -> TrustedUtcSourceSequenceWitnessRecord:
        _positive(expected_sequence, "expected_sequence")
        _digest(expected_record_digest, "expected_record_digest")
        _identity(request_id, "request_id")
        key = (checkpoint.witness_id, checkpoint.namespace_id)
        request_key = (*key, request_id)
        request_digest = self._request_digest(
            "ADVANCE",
            checkpoint,
            expected_sequence=expected_sequence,
            expected_record_digest=expected_record_digest,
        )
        with self._lock:
            self._check_available()
            existing_request = self._requests.get(request_key)
            if existing_request is not None:
                if existing_request[0] != request_digest:
                    raise TrustedUtcSourceSequenceWitnessConflict(
                        "WITNESS_REQUEST_ID_REUSE"
                    )
                return existing_request[1]
            current = self._records.get(key)
            if current is None:
                raise TrustedUtcSourceSequenceWitnessBootstrapRequired(
                    "WITNESS_BOOTSTRAP_REQUIRED"
                )
            if (
                current.sequence != expected_sequence
                or current.record_digest != expected_record_digest
            ):
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "WITNESS_EXPECTED_HEAD_MISMATCH"
                )
            if checkpoint.identity_tuple != current.checkpoint.identity_tuple:
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "WITNESS_PINNED_IDENTITY_CHANGED"
                )
            previous = current.checkpoint
            if (
                checkpoint.issuer_sequence != previous.issuer_sequence + 1
                or checkpoint.issuer_previous_event_digest
                    != previous.issuer_event_digest
                or checkpoint.source_sequence <= previous.source_sequence
                or checkpoint.source_previous_attestation_digest
                    != previous.source_attestation_digest
            ):
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "WITNESS_CHECKPOINT_NOT_A_MONOTONIC_SUCCESSOR"
                )
            if self.fail_next_advance:
                self.fail_next_advance = False
                raise TrustedUtcSourceSequenceWitnessUnavailable(
                    "WITNESS_ADVANCE_OUTCOME_UNKNOWN"
                )
            record = self._make_record(
                checkpoint,
                sequence=current.sequence + 1,
                previous_record_digest=current.record_digest,
                request_id=request_id,
                operation="ADVANCE",
            )
            self._records[key] = record
            self._requests[request_key] = (request_digest, record)
            if self.lose_next_advance_response:
                self.lose_next_advance_response = False
                raise TrustedUtcSourceSequenceWitnessUnavailable(
                    "WITNESS_ADVANCE_RESPONSE_LOST"
                )
            return record


class AnchoredTrustedTimeEvidenceIssuer:
    """Gate Trusted Time Evidence issuance on an independently witnessed source head.

    The wrapper does not bootstrap automatically. A successful call is returned
    only after the issuer's source/issuer checkpoint has been acknowledged by the
    injected witness. The included witness fake is local-only synthetic support.
    """

    local_only = True

    def __init__(
        self,
        issuer: Any,
        witness: TrustedUtcSourceSequenceCheckpointWitness,
        *,
        witness_id: str,
        namespace_id: str,
    ) -> None:
        if not callable(getattr(issuer, "get_time_evidence", None)) or not callable(
            getattr(issuer, "get_authenticated_checkpoint", None)
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "AUTHENTICATED_CHECKPOINT_ISSUER_REQUIRED"
            )
        if not callable(getattr(witness, "read", None)) or not callable(
            getattr(witness, "initialize", None)
        ) or not callable(getattr(witness, "advance", None)):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "SEQUENCE_CHECKPOINT_WITNESS_PROTOCOL_REQUIRED"
            )
        self.issuer = issuer
        self.witness = witness
        self.witness_id = _identity(witness_id, "witness_id")
        self.namespace_id = _identity(namespace_id, "namespace_id")
        self._lock = threading.RLock()

    @property
    def trust_pin(self) -> Any:
        return self.issuer.trust_pin

    def _local_checkpoint(self) -> TrustedUtcSourceSequenceCheckpoint:
        try:
            value = self.issuer.get_authenticated_checkpoint()
            return TrustedUtcSourceSequenceCheckpoint.from_issuer_checkpoint(
                value,
                witness_id=self.witness_id,
                namespace_id=self.namespace_id,
            )
        except TrustedUtcSourceSequenceWitnessError:
            raise
        except Exception as exc:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "LOCAL_ISSUER_CHECKPOINT_INVALID"
            ) from exc

    def _read_record(self) -> TrustedUtcSourceSequenceWitnessRecord:
        try:
            record = self.witness.read(self.witness_id, self.namespace_id)
        except TrustedUtcSourceSequenceWitnessError:
            raise
        except Exception as exc:
            raise TrustedUtcSourceSequenceWitnessUnavailable(
                "SEQUENCE_CHECKPOINT_WITNESS_READ_FAILED"
            ) from exc
        if record is None:
            raise TrustedUtcSourceSequenceWitnessBootstrapRequired(
                "SEQUENCE_CHECKPOINT_WITNESS_BOOTSTRAP_REQUIRED"
            )
        if not isinstance(record, TrustedUtcSourceSequenceWitnessRecord):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_RECORD_TYPE_INVALID"
            )
        TrustedUtcSourceSequenceWitnessRecord(**record.__dict__)
        return record

    @staticmethod
    def _catch_up_request_id(
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
    ) -> str:
        suffix = checkpoint.checkpoint_digest[:40]
        sequence = checkpoint.issuer_sequence
        return f"witness-advance-{sequence}-{suffix}"

    def _advance(
        self,
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
        previous: TrustedUtcSourceSequenceWitnessRecord,
    ) -> TrustedUtcSourceSequenceWitnessRecord:
        try:
            record = self.witness.advance(
                checkpoint,
                expected_sequence=previous.sequence,
                expected_record_digest=previous.record_digest,
                request_id=self._catch_up_request_id(checkpoint),
            )
        except TrustedUtcSourceSequenceWitnessError:
            raise
        except Exception as exc:
            raise TrustedUtcSourceSequenceWitnessUnavailable(
                "WITNESS_ADVANCE_OUTCOME_UNKNOWN"
            ) from exc
        if (
            not isinstance(record, TrustedUtcSourceSequenceWitnessRecord)
            or record.checkpoint.checkpoint_digest != checkpoint.checkpoint_digest
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_ADVANCE_RECEIPT_MISMATCH"
            )
        TrustedUtcSourceSequenceWitnessRecord(**record.__dict__)
        return record

    def bootstrap_witness(
        self, *, request_id: str
    ) -> TrustedUtcSourceSequenceWitnessRecord:
        """Explicitly anchor only a pristine issuer/source genesis checkpoint."""
        _identity(request_id, "request_id")
        with self._lock:
            checkpoint = self._local_checkpoint()
            self._validate_local_genesis(checkpoint)
            try:
                record = self.witness.initialize(
                    checkpoint, request_id=request_id
                )
            except TrustedUtcSourceSequenceWitnessError:
                raise
            except Exception as exc:
                raise TrustedUtcSourceSequenceWitnessUnavailable(
                    "WITNESS_BOOTSTRAP_OUTCOME_UNKNOWN"
                ) from exc
            if (
                not isinstance(record, TrustedUtcSourceSequenceWitnessRecord)
                or record.checkpoint.checkpoint_digest != checkpoint.checkpoint_digest
            ):
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "WITNESS_BOOTSTRAP_RECEIPT_MISMATCH"
                )
            TrustedUtcSourceSequenceWitnessRecord(**record.__dict__)
            return record

    @staticmethod
    def _validate_local_genesis(
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
    ) -> None:
        if checkpoint.issuer_sequence != 0 or checkpoint.source_sequence != 0:
            raise TrustedUtcSourceSequenceWitnessConflict(
                "WITNESS_BOOTSTRAP_REQUIRES_PRISTINE_ISSUER"
            )

    @staticmethod
    def _check_alignment(
        local: TrustedUtcSourceSequenceCheckpoint,
        witnessed: TrustedUtcSourceSequenceWitnessRecord,
    ) -> bool:
        """Return True only when local is exactly one committed event ahead."""
        remote = witnessed.checkpoint
        if local.identity_tuple != remote.identity_tuple:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_LOCAL_PINNED_IDENTITY_MISMATCH"
            )
        if local.issuer_sequence < remote.issuer_sequence:
            raise TrustedUtcSourceSequenceWitnessRollbackDetected(
                "ISSUER_HISTORY_BEHIND_WITNESS_CHECKPOINT"
            )
        if local.issuer_sequence == remote.issuer_sequence:
            if local.checkpoint_digest != remote.checkpoint_digest:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "ISSUER_WITNESS_CHECKPOINT_FORK"
                )
            return False
        if local.issuer_sequence != remote.issuer_sequence + 1:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "ISSUER_HISTORY_AHEAD_BY_MORE_THAN_ONE_REQUIRES_RECONCILIATION"
            )
        if (
            local.issuer_previous_event_digest != remote.issuer_event_digest
            or local.source_previous_attestation_digest
                != remote.source_attestation_digest
            or local.source_sequence <= remote.source_sequence
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "ISSUER_PENDING_CHECKPOINT_PREDECESSOR_MISMATCH"
            )
        return True

    def _preflight(self) -> TrustedUtcSourceSequenceWitnessRecord:
        local = self._local_checkpoint()
        witnessed = self._read_record()
        is_pending = self._check_alignment(local, witnessed)
        if is_pending:
            witnessed = self._advance(local, witnessed)
        return witnessed

    def get_time_evidence(self, challenge_value: Mapping[str, Any]) -> dict[str, Any]:
        """Issue or replay evidence only after the corresponding checkpoint is anchored."""
        with self._lock:
            witnessed = self._preflight()
            response = self.issuer.get_time_evidence(challenge_value)
            local_after = self._local_checkpoint()
            is_pending = self._check_alignment(local_after, witnessed)
            if is_pending:
                witnessed = self._advance(local_after, witnessed)
            elif (
                local_after.checkpoint_digest
                != witnessed.checkpoint.checkpoint_digest
            ):
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "ISSUER_WITNESS_POST_OPERATION_DIVERGENCE"
                )
            return response


__all__ = [
    "AnchoredTrustedTimeEvidenceIssuer",
    "InMemoryTrustedUtcSourceSequenceCheckpointWitness",
    "TrustedUtcSourceSequenceCheckpoint",
    "TrustedUtcSourceSequenceCheckpointWitness",
    "TrustedUtcSourceSequenceWitnessBootstrapRequired",
    "TrustedUtcSourceSequenceWitnessConflict",
    "TrustedUtcSourceSequenceWitnessError",
    "TrustedUtcSourceSequenceWitnessIntegrityError",
    "TrustedUtcSourceSequenceWitnessRecord",
    "TrustedUtcSourceSequenceWitnessRollbackDetected",
    "TrustedUtcSourceSequenceWitnessUnavailable",
]
