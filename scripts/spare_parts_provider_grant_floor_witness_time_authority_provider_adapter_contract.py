#!/usr/bin/env python3
"""Provider-neutral adapter contract for the offline Round111 Time Authority model.

This module defines typed envelopes and fail-closed normalization rules. It
contains no network client, RFC 3161 parser, signature verifier, or production
provider implementation. A production adapter must supply an independently
reviewed proof verifier and preserve exact provider-returned token bytes.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Protocol, runtime_checkable

from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    ProviderCapability,
)

_IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,255}\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")


class ProviderAdapterError(RuntimeError):
    """Base adapter-boundary error."""


class ProviderAdapterContractError(ProviderAdapterError):
    """A response is bound to a different operation or violates its envelope."""


class ProviderAdapterGenerationMismatch(ProviderAdapterContractError):
    """A response belongs to a different service, tenant, or provider epoch."""


class ProviderOperationStatus(str, Enum):
    NOT_ACCEPTED = "NOT_ACCEPTED"
    ACCEPTED = "ACCEPTED"
    PROCESSING = "PROCESSING"
    ISSUED = "ISSUED"
    REJECTED_FINAL = "REJECTED_FINAL"
    UNKNOWN = "UNKNOWN"


class ProviderConsistencyLevel(str, Enum):
    LINEARIZABLE = "LINEARIZABLE"
    SERIALIZABLE = "SERIALIZABLE"
    EVENTUAL = "EVENTUAL"
    UNKNOWN = "UNKNOWN"


class RecoveryAction(str, Enum):
    RETRIEVE_TOKEN = "RETRIEVE_TOKEN"
    POLL_SAME_OPERATION = "POLL_SAME_OPERATION"
    RETRY_SAME_ID_EXACT_BYTES = "RETRY_SAME_ID_EXACT_BYTES"
    KEEP_OUTCOME_UNKNOWN = "KEEP_OUTCOME_UNKNOWN"
    DO_NOT_RETRY_FINAL = "DO_NOT_RETRY_FINAL"


@dataclass(frozen=True)
class ProviderOperationKey:
    """Immutable identity of one provider operation in its full namespace."""

    client_request_id: str
    provider_service_id: str
    provider_namespace: str
    tenant_id: str
    provider_epoch: int
    operation_id: str
    request_digest: str
    profile_id: str
    profile_revision: int

    def __post_init__(self) -> None:
        for name in (
            "client_request_id", "provider_service_id", "provider_namespace", "tenant_id",
            "operation_id", "profile_id",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not _IDENTITY.fullmatch(value):
                raise ProviderAdapterError(f"invalid provider operation identity: {name}")
        if isinstance(self.provider_epoch, bool) or not isinstance(
            self.provider_epoch, int
        ) or self.provider_epoch < 1:
            raise ProviderAdapterError("provider_epoch must be a positive integer")
        if isinstance(self.profile_revision, bool) or not isinstance(
            self.profile_revision, int
        ) or self.profile_revision < 0:
            raise ProviderAdapterError("profile_revision must be a non-negative integer")
        if not isinstance(self.request_digest, str) or not _DIGEST.fullmatch(
            self.request_digest
        ):
            raise ProviderAdapterError("request_digest must be a lowercase SHA-256 digest")


@dataclass(frozen=True)
class ProviderSubmission:
    """Exact request bytes plus their immutable operation binding."""

    key: ProviderOperationKey
    request_bytes: bytes
    request_bytes_sha256: str

    @classmethod
    def build(
        cls, key: ProviderOperationKey, request_bytes: bytes
    ) -> "ProviderSubmission":
        if not isinstance(request_bytes, bytes) or not request_bytes:
            raise ProviderAdapterError("request_bytes must be non-empty bytes")
        return cls(
            key=key,
            request_bytes=request_bytes,
            request_bytes_sha256=hashlib.sha256(request_bytes).hexdigest(),
        )

    def __post_init__(self) -> None:
        if not isinstance(self.request_bytes, bytes) or not self.request_bytes:
            raise ProviderAdapterError("request_bytes must be non-empty bytes")
        actual = hashlib.sha256(self.request_bytes).hexdigest()
        if self.request_bytes_sha256 != actual:
            raise ProviderAdapterContractError(
                "request_bytes_sha256 does not match the exact request bytes"
            )


@dataclass(frozen=True)
class ProviderNotAcceptedProof:
    """Opaque provider evidence; only a supplied verifier can validate it."""

    key: ProviderOperationKey
    consistency_level: ProviderConsistencyLevel
    ledger_revision: str
    evidence_payload: bytes
    signature: bytes


@dataclass(frozen=True)
class ProviderLookupResult:
    """Raw normalized adapter result for one preselected operation key."""

    key: ProviderOperationKey
    status: ProviderOperationStatus | str
    token_bytes: bytes | None = None
    not_accepted_proof: ProviderNotAcceptedProof | None = None
    provider_code: str = ""


@dataclass(frozen=True)
class LookupAssessment:
    """Fail-closed interpretation of a provider lookup response."""

    status: ProviderOperationStatus
    authoritative_not_accepted: bool
    reason: str


ProofVerifier = Callable[[ProviderNotAcceptedProof], bool]


@runtime_checkable
class ProviderAdapter(Protocol):
    """Structural interface required of a future provider-specific adapter."""

    local_only: bool

    @property
    def capability(self) -> ProviderCapability:
        ...

    def operation_key_for(self, record: Any) -> ProviderOperationKey:
        """Derive the exact immutable key for one previously reserved TA request."""
        ...

    def submit(self, submission: ProviderSubmission) -> bytes:
        """Submit exact bytes under the preselected stable operation identity."""
        ...

    def lookup(self, key: ProviderOperationKey) -> ProviderLookupResult:
        """Query the exact operation; never infer absence from a generic 404."""
        ...

    def verify_not_accepted(self, proof: ProviderNotAcceptedProof) -> bool:
        """Verify provider-issued proof; production implementations must be cryptographic."""
        ...


def normalize_provider_status(raw_status: ProviderOperationStatus | str) -> ProviderOperationStatus:
    """Map only the explicit operation-state vocabulary; all other values are UNKNOWN."""
    try:
        return ProviderOperationStatus(raw_status)
    except (TypeError, ValueError):
        return ProviderOperationStatus.UNKNOWN


def _check_response_key(
    expected: ProviderOperationKey, actual: ProviderOperationKey
) -> None:
    if actual.provider_epoch != expected.provider_epoch:
        raise ProviderAdapterGenerationMismatch(
            "provider lookup response belongs to a different provider epoch"
        )
    if actual.provider_service_id != expected.provider_service_id:
        raise ProviderAdapterGenerationMismatch(
            "provider lookup response belongs to a different service"
        )
    if (
        actual.provider_namespace != expected.provider_namespace
        or actual.tenant_id != expected.tenant_id
    ):
        raise ProviderAdapterGenerationMismatch(
            "provider lookup response belongs to a different namespace or tenant"
        )
    if actual != expected:
        raise ProviderAdapterContractError(
            "provider lookup response is not bound to the exact operation key"
        )


def assess_lookup_result(
    expected_key: ProviderOperationKey,
    result: ProviderLookupResult,
    *,
    verify_not_accepted: ProofVerifier | None = None,
) -> LookupAssessment:
    """Validate the exact lookup envelope; unproven absence becomes UNKNOWN."""
    _check_response_key(expected_key, result.key)
    status = normalize_provider_status(result.status)

    if status == ProviderOperationStatus.ISSUED:
        if (
            not isinstance(result.token_bytes, bytes)
            or not result.token_bytes
            or result.not_accepted_proof is not None
        ):
            return LookupAssessment(
                ProviderOperationStatus.UNKNOWN, False,
                "ISSUED response lacks exact token bytes or carries contradictory proof",
            )
        return LookupAssessment(status, False, "provider reports an issued operation")

    if status == ProviderOperationStatus.NOT_ACCEPTED:
        proof = result.not_accepted_proof
        if (
            result.token_bytes is not None
            or proof is None
            or proof.key != expected_key
            or proof.consistency_level != ProviderConsistencyLevel.LINEARIZABLE
            or not isinstance(proof.ledger_revision, str)
            or not proof.ledger_revision
            or not isinstance(proof.evidence_payload, bytes)
            or not proof.evidence_payload
            or not isinstance(proof.signature, bytes)
            or not proof.signature
            or verify_not_accepted is None
        ):
            return LookupAssessment(
                ProviderOperationStatus.UNKNOWN, False,
                "NOT_ACCEPTED lacks a complete same-key linearizable proof",
            )
        try:
            valid = bool(verify_not_accepted(proof))
        except Exception:
            valid = False
        if not valid:
            return LookupAssessment(
                ProviderOperationStatus.UNKNOWN, False,
                "NOT_ACCEPTED proof verification failed",
            )
        return LookupAssessment(
            ProviderOperationStatus.NOT_ACCEPTED, True,
            "same-key linearizable NOT_ACCEPTED proof verified",
        )

    if result.token_bytes is not None or result.not_accepted_proof is not None:
        return LookupAssessment(
            ProviderOperationStatus.UNKNOWN, False,
            "non-terminal lookup status carries contradictory token/proof data",
        )
    return LookupAssessment(status, False, "provider status is not an authoritative issuance result")


def strict_profile_capability_allowed(
    capability: ProviderCapability | str,
) -> bool:
    """Only C1 and C2 can enter a strict automated recovery profile."""
    try:
        value = ProviderCapability(capability)
    except (TypeError, ValueError):
        return False
    return value in {
        ProviderCapability.C1_NATIVE_IDEMPOTENCY,
        ProviderCapability.C2_DURABLE_LOOKUP,
    }


def recovery_action(
    capability: ProviderCapability | str,
    assessment: LookupAssessment,
) -> RecoveryAction:
    """Derive a safe next action without changing IDs, bytes, namespace, or epoch."""
    try:
        value = ProviderCapability(capability)
    except (TypeError, ValueError):
        return RecoveryAction.KEEP_OUTCOME_UNKNOWN

    if value == ProviderCapability.C3_RAW_RFC3161:
        return RecoveryAction.KEEP_OUTCOME_UNKNOWN
    if assessment.status == ProviderOperationStatus.ISSUED:
        return RecoveryAction.RETRIEVE_TOKEN
    if assessment.status in {
        ProviderOperationStatus.ACCEPTED,
        ProviderOperationStatus.PROCESSING,
    }:
        return RecoveryAction.POLL_SAME_OPERATION
    if value == ProviderCapability.C1_NATIVE_IDEMPOTENCY:
        if assessment.status in {
            ProviderOperationStatus.NOT_ACCEPTED,
            ProviderOperationStatus.UNKNOWN,
        }:
            return RecoveryAction.RETRY_SAME_ID_EXACT_BYTES
    if (
        value == ProviderCapability.C2_DURABLE_LOOKUP
        and assessment.status == ProviderOperationStatus.NOT_ACCEPTED
        and assessment.authoritative_not_accepted
    ):
        return RecoveryAction.RETRY_SAME_ID_EXACT_BYTES
    if assessment.status == ProviderOperationStatus.REJECTED_FINAL:
        return RecoveryAction.DO_NOT_RETRY_FINAL
    return RecoveryAction.KEEP_OUTCOME_UNKNOWN


__all__ = [
    "LookupAssessment", "ProviderAdapter", "ProviderAdapterContractError",
    "ProviderAdapterError", "ProviderAdapterGenerationMismatch",
    "ProviderConsistencyLevel", "ProviderLookupResult", "ProviderNotAcceptedProof",
    "ProviderOperationKey", "ProviderOperationStatus", "ProviderSubmission",
    "RecoveryAction", "assess_lookup_result", "normalize_provider_status",
    "recovery_action", "strict_profile_capability_allowed",
]
