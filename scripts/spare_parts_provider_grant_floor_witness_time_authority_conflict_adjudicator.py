#!/usr/bin/env python3
"""Local-only CRL/OCSP status adjudication for Round111-TAI-05 REV-028.

This module combines already-verified CRL and OCSP result objects and requires
a read-back-verified evidence bundle containing the exact original inputs.
It does not parse DER, validate signatures, contact a PKI service, or persist
quarantine state.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

from scripts.spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle import (
    EvidenceBundleVerificationResult,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_ocsp_verifier import (
    OCSPVerificationResult,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    TimeAuthorityIntegrityError,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_revocation import (
    CRLVerificationResult,
    CertificateStatus,
    TimeInterval,
)

_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_REQUIRED_BUNDLE_ARTIFACTS = frozenset(
    {
        "timestamp_request.der",
        "timestamp_token.der",
        "tsa_signer_certificate.der",
        "issuer_certificate.der",
        "trust_policy_snapshot.json",
        "crl.der",
        "ocsp_request.der",
        "ocsp_response.der",
    }
)


class RevocationDecision(str, Enum):
    GOOD = "GOOD"
    REVOKED = "REVOKED"
    QUARANTINE_REQUIRED = "QUARANTINE_REQUIRED"


class RevocationDecisionReason(str, Enum):
    BOTH_SOURCES_GOOD = "BOTH_SOURCES_GOOD"
    BOTH_SOURCES_REVOKED = "BOTH_SOURCES_REVOKED"
    CRL_OCSP_STATUS_CONFLICT = "CRL_OCSP_STATUS_CONFLICT"
    CRL_INDETERMINATE = "CRL_INDETERMINATE"
    OCSP_INDETERMINATE = "OCSP_INDETERMINATE"
    REVOKED_METADATA_CONFLICT = "REVOKED_METADATA_CONFLICT"
    EVIDENCE_CONTEXT_MISMATCH = "EVIDENCE_CONTEXT_MISMATCH"
    BUNDLE_NOT_READBACK_VERIFIED = "BUNDLE_NOT_READBACK_VERIFIED"
    BUNDLE_ARTIFACT_SET_INCOMPLETE = "BUNDLE_ARTIFACT_SET_INCOMPLETE"
    BUNDLE_ARTIFACT_DIGEST_MISMATCH = "BUNDLE_ARTIFACT_DIGEST_MISMATCH"


@dataclass(frozen=True)
class RevocationAdjudicationResult:
    """Combined status and traceability references; local-only, not a PKI proof."""

    decision: RevocationDecision
    reason: RevocationDecisionReason
    crl_status: CertificateStatus
    ocsp_status: CertificateStatus
    interval: TimeInterval
    tsa_certificate_sha256: str
    issuer_certificate_sha256: str
    trust_policy_id: str
    trust_policy_revision: int
    trust_policy_digest: str
    crl_sha256: str
    ocsp_request_sha256: str
    ocsp_response_sha256: str
    bundle_digest: str
    binding_mismatches: tuple[str, ...] = ()
    crl_effective_revocation_time: datetime | None = None
    crl_revocation_reason: str | None = None
    ocsp_revocation_time: datetime | None = None
    ocsp_revocation_reason: str | None = None
    local_only: bool = True


def _reject(message: str) -> None:
    raise TimeAuthorityIntegrityError(message)


def _valid_sha256(value: object) -> bool:
    return isinstance(value, str) and _SHA256_RE.fullmatch(value) is not None


def _aware_time(value: object, label: str) -> datetime:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        _reject(f"{label} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


def _aware_interval(interval: object, label: str) -> tuple[datetime, datetime]:
    if not isinstance(interval, TimeInterval):
        _reject(f"{label} interval must be a TimeInterval")
    lower, upper = interval.lower, interval.upper
    for name, value in (("lower", lower), ("upper", upper)):
        if (
            not isinstance(value, datetime)
            or value.tzinfo is None
            or value.utcoffset() is None
        ):
            _reject(f"{label} interval {name} must be timezone-aware")
    if lower > upper:
        _reject(f"{label} interval is reversed")
    return lower.astimezone(timezone.utc), upper.astimezone(timezone.utc)


def _validate_result_objects(
    crl_result: object,
    ocsp_result: object,
    bundle_verification: object,
) -> tuple[CRLVerificationResult, OCSPVerificationResult, EvidenceBundleVerificationResult]:
    if not isinstance(crl_result, CRLVerificationResult):
        _reject("a CRLVerificationResult from the offline CRL verifier is required")
    if not isinstance(ocsp_result, OCSPVerificationResult):
        _reject("an OCSPVerificationResult from the offline OCSP verifier is required")
    if not isinstance(bundle_verification, EvidenceBundleVerificationResult):
        _reject("an EvidenceBundleVerificationResult is required")
    for label, value in (
        ("CRL TSA certificate digest", crl_result.tsa_certificate_sha256),
        ("OCSP TSA certificate digest", ocsp_result.tsa_certificate_sha256),
        ("CRL issuer certificate digest", crl_result.issuer_certificate_sha256),
        ("OCSP issuer certificate digest", ocsp_result.issuer_certificate_sha256),
        ("CRL digest", crl_result.crl_sha256),
        ("OCSP request digest", ocsp_result.request_sha256),
        ("OCSP response digest", ocsp_result.response_sha256),
        ("CRL trust policy digest", crl_result.trust_policy_digest),
        ("OCSP trust policy digest", ocsp_result.trust_policy_digest),
        ("Bundle digest", bundle_verification.bundle_digest),
        ("Bundle policy digest", bundle_verification.policy_digest),
    ):
        if not _valid_sha256(value):
            _reject(f"{label} must be a lowercase SHA-256 digest")
    if not isinstance(crl_result.status, CertificateStatus):
        _reject("CRL verification status is invalid")
    if not isinstance(ocsp_result.status, CertificateStatus):
        _reject("OCSP verification status is invalid")
    if (
        isinstance(crl_result.trust_policy_revision, bool)
        or not isinstance(crl_result.trust_policy_revision, int)
        or crl_result.trust_policy_revision < 1
        or isinstance(ocsp_result.trust_policy_revision, bool)
        or not isinstance(ocsp_result.trust_policy_revision, int)
        or ocsp_result.trust_policy_revision < 1
    ):
        _reject("trust policy revision in verifier results is invalid")
    return crl_result, ocsp_result, bundle_verification


def _bundle_artifact_map(
    bundle_verification: EvidenceBundleVerificationResult,
) -> dict[str, str] | None:
    raw = bundle_verification.artifact_sha256
    if not isinstance(raw, tuple):
        _reject("bundle artifact SHA-256 manifest must be an immutable tuple")
    output: dict[str, str] = {}
    for item in raw:
        if not isinstance(item, tuple) or len(item) != 2:
            _reject("bundle artifact SHA-256 manifest entry is malformed")
        name, digest = item
        if not isinstance(name, str) or not _valid_sha256(digest):
            _reject("bundle artifact name or SHA-256 digest is malformed")
        if name in output:
            _reject("bundle artifact manifest contains duplicate names")
        output[name] = digest
    return output


def _adjudication(
    *,
    decision: RevocationDecision,
    reason: RevocationDecisionReason,
    crl: CRLVerificationResult,
    ocsp: OCSPVerificationResult,
    bundle: EvidenceBundleVerificationResult,
    mismatches: tuple[str, ...] = (),
) -> RevocationAdjudicationResult:
    return RevocationAdjudicationResult(
        decision=decision,
        reason=reason,
        crl_status=crl.status,
        ocsp_status=ocsp.status,
        interval=crl.interval,
        tsa_certificate_sha256=crl.tsa_certificate_sha256,
        issuer_certificate_sha256=crl.issuer_certificate_sha256,
        trust_policy_id=crl.trust_policy_id,
        trust_policy_revision=crl.trust_policy_revision,
        trust_policy_digest=crl.trust_policy_digest,
        crl_sha256=crl.crl_sha256,
        ocsp_request_sha256=ocsp.request_sha256,
        ocsp_response_sha256=ocsp.response_sha256,
        bundle_digest=bundle.bundle_digest,
        binding_mismatches=mismatches,
        crl_effective_revocation_time=crl.effective_revocation_time,
        crl_revocation_reason=crl.revocation_reason,
        ocsp_revocation_time=ocsp.revocation_time,
        ocsp_revocation_reason=ocsp.revocation_reason,
        local_only=True,
    )


def adjudicate_crl_ocsp_evidence(
    crl_result: CRLVerificationResult,
    ocsp_result: OCSPVerificationResult,
    *,
    bundle_verification: EvidenceBundleVerificationResult,
) -> RevocationAdjudicationResult:
    """Fail-closed adjudication of same-token CRL and OCSP verifier results.

    Call only after verify_direct_complete_crl(), verify_ocsp_evidence(), and
    verify_revocation_evidence_bundle() have each returned successfully.
    The bundle must contain the exact CRL, OCSP request/response, TSA/issuer
    certificates, timestamp request/token and the same TrustPolicySnapshot.

    GOOD is returned only when both sources say GOOD. REVOKED is returned only
    when both say REVOKED and their effective time/reason metadata agrees under
    this deliberately strict local profile. Any conflict, INDETERMINATE status,
    context drift, missing bundle member or unverified read-back requires
    quarantine. This function does not persist quarantine state.
    """
    crl, ocsp, bundle = _validate_result_objects(crl_result, ocsp_result, bundle_verification)
    mismatches: list[str] = []
    crl_interval = _aware_interval(crl.interval, "CRL")
    ocsp_interval = _aware_interval(ocsp.interval, "OCSP")
    if crl_interval != ocsp_interval:
        mismatches.append("token_issue_interval")
    if crl.tsa_certificate_sha256 != ocsp.tsa_certificate_sha256:
        mismatches.append("tsa_certificate_sha256")
    if crl.issuer_certificate_sha256 != ocsp.issuer_certificate_sha256:
        mismatches.append("issuer_certificate_sha256")
    if (
        crl.trust_policy_id != ocsp.trust_policy_id
        or crl.trust_policy_revision != ocsp.trust_policy_revision
        or crl.trust_policy_digest != ocsp.trust_policy_digest
    ):
        mismatches.append("trust_policy_snapshot")
    if (
        bundle.policy_id != crl.trust_policy_id
        or bundle.policy_revision != crl.trust_policy_revision
        or bundle.policy_digest != crl.trust_policy_digest
    ):
        mismatches.append("bundle_trust_policy_snapshot")

    if bundle.readback_verified is not True or bundle.local_only is not True:
        return _adjudication(
            decision=RevocationDecision.QUARANTINE_REQUIRED,
            reason=RevocationDecisionReason.BUNDLE_NOT_READBACK_VERIFIED,
            crl=crl,
            ocsp=ocsp,
            bundle=bundle,
        )

    artifact_map = _bundle_artifact_map(bundle)
    if not _REQUIRED_BUNDLE_ARTIFACTS.issubset(artifact_map):
        return _adjudication(
            decision=RevocationDecision.QUARANTINE_REQUIRED,
            reason=RevocationDecisionReason.BUNDLE_ARTIFACT_SET_INCOMPLETE,
            crl=crl,
            ocsp=ocsp,
            bundle=bundle,
        )

    expected_digests = {
        "tsa_signer_certificate.der": crl.tsa_certificate_sha256,
        "issuer_certificate.der": crl.issuer_certificate_sha256,
        "crl.der": crl.crl_sha256,
        "ocsp_request.der": ocsp.request_sha256,
        "ocsp_response.der": ocsp.response_sha256,
    }
    for name, expected_digest in expected_digests.items():
        if artifact_map.get(name) != expected_digest:
            mismatches.append(f"bundle_artifact:{name}")

    if mismatches:
        return _adjudication(
            decision=RevocationDecision.QUARANTINE_REQUIRED,
            reason=RevocationDecisionReason.EVIDENCE_CONTEXT_MISMATCH,
            crl=crl,
            ocsp=ocsp,
            bundle=bundle,
            mismatches=tuple(mismatches),
        )

    if crl.status == CertificateStatus.INDETERMINATE:
        return _adjudication(
            decision=RevocationDecision.QUARANTINE_REQUIRED,
            reason=RevocationDecisionReason.CRL_INDETERMINATE,
            crl=crl,
            ocsp=ocsp,
            bundle=bundle,
        )
    if ocsp.status == CertificateStatus.INDETERMINATE:
        return _adjudication(
            decision=RevocationDecision.QUARANTINE_REQUIRED,
            reason=RevocationDecisionReason.OCSP_INDETERMINATE,
            crl=crl,
            ocsp=ocsp,
            bundle=bundle,
        )
    if crl.status != ocsp.status:
        return _adjudication(
            decision=RevocationDecision.QUARANTINE_REQUIRED,
            reason=RevocationDecisionReason.CRL_OCSP_STATUS_CONFLICT,
            crl=crl,
            ocsp=ocsp,
            bundle=bundle,
        )

    if crl.status == CertificateStatus.GOOD:
        return _adjudication(
            decision=RevocationDecision.GOOD,
            reason=RevocationDecisionReason.BOTH_SOURCES_GOOD,
            crl=crl,
            ocsp=ocsp,
            bundle=bundle,
        )

    if crl.status == CertificateStatus.REVOKED:
        crl_time = crl.effective_revocation_time
        ocsp_time = ocsp.revocation_time
        if crl_time is None or ocsp_time is None:
            metadata_matches = False
        else:
            metadata_matches = (
                _aware_time(crl_time, "CRL effective revocation time")
                == _aware_time(ocsp_time, "OCSP revocation time")
                and (crl.revocation_reason or "unspecified")
                == (ocsp.revocation_reason or "unspecified")
            )
        if not metadata_matches:
            return _adjudication(
                decision=RevocationDecision.QUARANTINE_REQUIRED,
                reason=RevocationDecisionReason.REVOKED_METADATA_CONFLICT,
                crl=crl,
                ocsp=ocsp,
                bundle=bundle,
            )
        return _adjudication(
            decision=RevocationDecision.REVOKED,
            reason=RevocationDecisionReason.BOTH_SOURCES_REVOKED,
            crl=crl,
            ocsp=ocsp,
            bundle=bundle,
        )

    return _adjudication(
        decision=RevocationDecision.QUARANTINE_REQUIRED,
        reason=RevocationDecisionReason.EVIDENCE_CONTEXT_MISMATCH,
        crl=crl,
        ocsp=ocsp,
        bundle=bundle,
        mismatches=("unsupported_verifier_status",),
    )


__all__ = [
    "RevocationAdjudicationResult",
    "RevocationDecision",
    "RevocationDecisionReason",
    "adjudicate_crl_ocsp_evidence",
]
