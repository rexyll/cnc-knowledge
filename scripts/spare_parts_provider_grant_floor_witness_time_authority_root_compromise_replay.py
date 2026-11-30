#!/usr/bin/env python3
"""Local-only Root CA key-compromise event verification and historical replay.

Compromise events are authenticated by a separately pinned incident authority,
not by the potentially compromised Root CA. Historical token intervals are
compared with the event's suspected-to-confirmed compromise window. This module
does not ingest external incident feeds, persist replay results, or quarantine
business records.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.x509.oid import ExtensionOID

from scripts.spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle import (
    EvidenceBundleVerificationResult,
    _policy_snapshot_bytes,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_conflict_adjudicator import (
    RevocationAdjudicationResult,
    RevocationDecision,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    TimeAuthorityIntegrityError,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_revocation import (
    TimeInterval,
    TrustPolicySnapshot,
)

_EVENT_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_ALLOWED_EVENT_SIGNATURES = frozenset({"rsa-pkcs1v15-sha256", "ecdsa-sha256"})


def _is_sha256(value: object) -> bool:
    return isinstance(value, str) and _SHA256_RE.fullmatch(value) is not None
_MAX_EVENT_EVIDENCE_BYTES = 16 * 1024 * 1024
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


class RootCompromiseImpactDecision(str, Enum):
    NO_CHANGE = "NO_CHANGE"
    QUARANTINE_REQUIRED = "QUARANTINE_REQUIRED"


class RootCompromiseImpact(str, Enum):
    NOT_AFFECTED = "NOT_AFFECTED"
    POSSIBLY_AFFECTED = "POSSIBLY_AFFECTED"
    DEFINITELY_AFFECTED = "DEFINITELY_AFFECTED"
    EVIDENCE_INCOMPLETE = "EVIDENCE_INCOMPLETE"


class RootCompromiseReason(str, Enum):
    EVENT_KEY_NOT_ISSUER_TRUST_ANCHOR = "EVENT_KEY_NOT_ISSUER_TRUST_ANCHOR"
    TOKEN_BEFORE_SUSPECTED_COMPROMISE = "TOKEN_BEFORE_SUSPECTED_COMPROMISE"
    TOKEN_OVERLAPS_COMPROMISE_WINDOW = "TOKEN_OVERLAPS_COMPROMISE_WINDOW"
    TOKEN_AFTER_CONFIRMED_COMPROMISE = "TOKEN_AFTER_CONFIRMED_COMPROMISE"
    PRIOR_DECISION_QUARANTINED = "PRIOR_DECISION_QUARANTINED"
    BUNDLE_NOT_READBACK_VERIFIED = "BUNDLE_NOT_READBACK_VERIFIED"
    BUNDLE_ARTIFACT_SET_INCOMPLETE = "BUNDLE_ARTIFACT_SET_INCOMPLETE"
    EVIDENCE_CONTEXT_MISMATCH = "EVIDENCE_CONTEXT_MISMATCH"


@dataclass(frozen=True)
class IncidentAuthoritySnapshot:
    """Separately governed pin for an incident-event signing authority."""

    authority_id: str
    revision: int
    effective_from: datetime
    effective_until: datetime
    signing_certificate_der: bytes
    allowed_signature_algorithms: tuple[str, ...] = ("rsa-pkcs1v15-sha256", "ecdsa-sha256")

    def __post_init__(self) -> None:
        if not isinstance(self.authority_id, str) or not _EVENT_ID_RE.fullmatch(self.authority_id):
            _reject("incident authority id is invalid")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            _reject("incident authority revision must be a positive integer")
        start = _as_utc(self.effective_from, "incident authority effective_from")
        end = _as_utc(self.effective_until, "incident authority effective_until")
        if start >= end:
            _reject("incident authority validity interval must be non-empty")
        if type(self.signing_certificate_der) is not bytes or not self.signing_certificate_der:
            _reject("incident authority signing certificate must be non-empty immutable DER bytes")
        certificate = _load_certificate(self.signing_certificate_der, "incident authority signing certificate")
        try:
            usage = certificate.extensions.get_extension_for_class(x509.KeyUsage).value
        except x509.ExtensionNotFound as exc:
            raise TimeAuthorityIntegrityError("incident authority signer certificate lacks KeyUsage") from exc
        if not usage.digital_signature:
            _reject("incident authority signer certificate must allow digitalSignature")
        algorithms = tuple(self.allowed_signature_algorithms)
        if (
            not algorithms
            or len(set(algorithms)) != len(algorithms)
            or any(item not in _ALLOWED_EVENT_SIGNATURES for item in algorithms)
        ):
            _reject("incident authority signature algorithm allowlist is invalid")
        object.__setattr__(self, "effective_from", start)
        object.__setattr__(self, "effective_until", end)
        object.__setattr__(self, "allowed_signature_algorithms", algorithms)

    @property
    def signing_certificate_sha256(self) -> str:
        return hashlib.sha256(self.signing_certificate_der).hexdigest()

    @property
    def signing_key_spki_sha256(self) -> str:
        certificate = _load_certificate(self.signing_certificate_der, "incident authority signing certificate")
        spki = certificate.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        return hashlib.sha256(spki).hexdigest()

    @property
    def snapshot_digest(self) -> str:
        payload = {
            "authority_id": self.authority_id,
            "revision": self.revision,
            "effective_from": _time_text(self.effective_from),
            "effective_until": _time_text(self.effective_until),
            "signing_certificate_sha256": self.signing_certificate_sha256,
            "signing_key_spki_sha256": self.signing_key_spki_sha256,
            "allowed_signature_algorithms": list(self.allowed_signature_algorithms),
        }
        return hashlib.sha256(_canonical_json(payload)).hexdigest()

    def covers(self, instant: datetime) -> bool:
        value = _as_utc(instant, "incident authority coverage instant")
        return self.effective_from <= value < self.effective_until


@dataclass(frozen=True)
class RootKeyCompromiseEvent:
    """Signed incident statement with a bounded suspected/confirmed time window."""

    event_id: str
    affected_key_spki_sha256: str
    suspected_compromise_from: datetime
    confirmed_compromise_by: datetime
    recorded_at: datetime
    authority_id: str
    authority_revision: int
    authority_snapshot_digest: str
    source_evidence_bytes: bytes
    reason: str
    signature_algorithm: str
    signature: bytes


@dataclass(frozen=True)
class VerifiedRootKeyCompromiseEvent:
    """Event only after independent authority pin and signature verification."""

    event_id: str
    affected_key_spki_sha256: str
    suspected_compromise_from: datetime
    confirmed_compromise_by: datetime
    recorded_at: datetime
    authority_id: str
    authority_revision: int
    authority_snapshot_digest: str
    source_evidence_sha256: str
    event_digest: str
    signature_algorithm: str


@dataclass(frozen=True)
class RootCompromiseImpactResult:
    """Historical replay recommendation, not a persistent quarantine record."""

    decision: RootCompromiseImpactDecision
    impact: RootCompromiseImpact
    reason: RootCompromiseReason
    event_id: str
    event_digest: str
    affected_key_spki_sha256: str
    token_interval: TimeInterval
    prior_revocation_decision: str
    trust_policy_id: str
    trust_policy_revision: int
    trust_policy_digest: str
    evidence_bundle_digest: str
    issuer_certificate_sha256: str
    source_evidence_sha256: str
    binding_mismatches: tuple[str, ...] = ()
    local_only: bool = True


def _reject(message: str) -> None:
    raise TimeAuthorityIntegrityError(message)


def _as_utc(value: object, label: str) -> datetime:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        _reject(f"{label} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


def _time_text(value: datetime) -> str:
    return _as_utc(value, "event timestamp").isoformat().replace("+00:00", "Z")


def _canonical_json(payload: object) -> bytes:
    try:
        return json.dumps(
            payload,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise TimeAuthorityIntegrityError("incident event canonicalization failed") from exc


def _load_certificate(raw: bytes, label: str) -> x509.Certificate:
    if type(raw) is not bytes or not raw:
        _reject(f"{label} must be non-empty immutable DER bytes")
    try:
        certificate = x509.load_der_x509_certificate(raw)
        if certificate.public_bytes(serialization.Encoding.DER) != raw:
            _reject(f"{label} is not canonical DER")
        return certificate
    except TimeAuthorityIntegrityError:
        raise
    except Exception as exc:
        raise TimeAuthorityIntegrityError(f"{label} DER could not be parsed") from exc


def public_key_spki_sha256(certificate_der: bytes) -> str:
    """Return the SHA-256 fingerprint of a certificate's SubjectPublicKeyInfo."""
    certificate = _load_certificate(certificate_der, "certificate")
    spki = certificate.public_key().public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return hashlib.sha256(spki).hexdigest()


def _event_payload(event: RootKeyCompromiseEvent) -> dict[str, object]:
    return {
        "schema_version": 1,
        "event_type": "ROOT_CA_PRIVATE_KEY_COMPROMISE",
        "event_id": event.event_id,
        "affected_key_spki_sha256": event.affected_key_spki_sha256,
        "suspected_compromise_from": _time_text(event.suspected_compromise_from),
        "confirmed_compromise_by": _time_text(event.confirmed_compromise_by),
        "recorded_at": _time_text(event.recorded_at),
        "authority_id": event.authority_id,
        "authority_revision": event.authority_revision,
        "authority_snapshot_digest": event.authority_snapshot_digest,
        "source_evidence_sha256": hashlib.sha256(event.source_evidence_bytes).hexdigest(),
        "reason": event.reason,
        "signature_algorithm": event.signature_algorithm,
    }


def root_key_compromise_event_signing_bytes(event: RootKeyCompromiseEvent) -> bytes:
    """Canonical payload bytes for a separately governed authority to sign."""
    return _canonical_json(_event_payload(event))


def _verify_event_signature(
    certificate: x509.Certificate,
    signature_algorithm: str,
    signature: bytes,
    payload: bytes,
) -> None:
    key = certificate.public_key()
    try:
        if signature_algorithm == "rsa-pkcs1v15-sha256":
            if not isinstance(key, rsa.RSAPublicKey) or key.key_size < 2048:
                _reject("incident authority RSA signer must be at least 2048 bits")
            key.verify(signature, payload, padding.PKCS1v15(), hashes.SHA256())
        elif signature_algorithm == "ecdsa-sha256":
            if not isinstance(key, ec.EllipticCurvePublicKey):
                _reject("incident authority ECDSA algorithm does not match signer key")
            key.verify(signature, payload, ec.ECDSA(hashes.SHA256()))
        else:
            _reject("incident event signature algorithm is unsupported")
    except TimeAuthorityIntegrityError:
        raise
    except Exception as exc:
        raise TimeAuthorityIntegrityError("incident event signature verification failed") from exc


def verify_root_key_compromise_event(
    event: RootKeyCompromiseEvent,
    *,
    authority_snapshot: IncidentAuthoritySnapshot,
) -> VerifiedRootKeyCompromiseEvent:
    """Verify an incident attestation under an independent pinned authority."""
    if not isinstance(event, RootKeyCompromiseEvent):
        _reject("RootKeyCompromiseEvent is required")
    if not isinstance(authority_snapshot, IncidentAuthoritySnapshot):
        _reject("an immutable IncidentAuthoritySnapshot is required")
    if not isinstance(event.event_id, str) or not _EVENT_ID_RE.fullmatch(event.event_id):
        _reject("root compromise event id is invalid")
    if not _is_sha256(event.affected_key_spki_sha256):
        _reject("affected Root key SPKI SHA-256 is invalid")
    if not _is_sha256(event.authority_snapshot_digest):
        _reject("incident authority snapshot digest is invalid")
    if (
        isinstance(event.authority_revision, bool)
        or not isinstance(event.authority_revision, int)
        or event.authority_revision < 1
    ):
        _reject("incident authority revision is invalid")
    if (
        not isinstance(event.reason, str)
        or not event.reason.strip()
        or len(event.reason) > 1024
    ):
        _reject("root compromise event reason is invalid")
    if (
        type(event.source_evidence_bytes) is not bytes
        or not event.source_evidence_bytes
        or len(event.source_evidence_bytes) > _MAX_EVENT_EVIDENCE_BYTES
    ):
        _reject("original incident source evidence must be non-empty immutable bytes within the size limit")
    if type(event.signature) is not bytes or not event.signature:
        _reject("incident event signature must be non-empty immutable bytes")

    suspected_from = _as_utc(event.suspected_compromise_from, "suspected compromise lower bound")
    confirmed_by = _as_utc(event.confirmed_compromise_by, "confirmed compromise upper bound")
    recorded_at = _as_utc(event.recorded_at, "incident recorded_at")
    if suspected_from > confirmed_by:
        _reject("suspected compromise lower bound must not exceed confirmed upper bound")
    if confirmed_by > recorded_at:
        _reject("incident recorded_at must not precede confirmed compromise upper bound")
    if (
        event.authority_id != authority_snapshot.authority_id
        or event.authority_revision != authority_snapshot.revision
        or event.authority_snapshot_digest != authority_snapshot.snapshot_digest
    ):
        _reject("incident authority id/revision/snapshot digest mismatch")
    if not authority_snapshot.covers(recorded_at):
        _reject("incident authority snapshot does not cover the event recorded_at")
    if event.signature_algorithm not in authority_snapshot.allowed_signature_algorithms:
        _reject("incident event signature algorithm is not allowed by authority snapshot")

    signer = _load_certificate(
        authority_snapshot.signing_certificate_der,
        "incident authority signing certificate",
    )
    if (
        signer.not_valid_before_utc > recorded_at
        or signer.not_valid_after_utc < recorded_at
    ):
        _reject("incident authority signer certificate is not valid at recorded_at")
    if authority_snapshot.signing_key_spki_sha256 == event.affected_key_spki_sha256:
        _reject("incident authority must be independent of the potentially compromised Root key")

    payload = root_key_compromise_event_signing_bytes(event)
    _verify_event_signature(signer, event.signature_algorithm, event.signature, payload)
    evidence_digest = hashlib.sha256(event.source_evidence_bytes).hexdigest()
    event_digest = hashlib.sha256(payload + event.signature).hexdigest()
    return VerifiedRootKeyCompromiseEvent(
        event_id=event.event_id,
        affected_key_spki_sha256=event.affected_key_spki_sha256,
        suspected_compromise_from=suspected_from,
        confirmed_compromise_by=confirmed_by,
        recorded_at=recorded_at,
        authority_id=event.authority_id,
        authority_revision=event.authority_revision,
        authority_snapshot_digest=event.authority_snapshot_digest,
        source_evidence_sha256=evidence_digest,
        event_digest=event_digest,
        signature_algorithm=event.signature_algorithm,
    )


def _bundle_map(bundle: EvidenceBundleVerificationResult) -> dict[str, str] | None:
    if not isinstance(bundle.artifact_sha256, tuple):
        _reject("Evidence Bundle artifact digest manifest must be immutable")
    items: dict[str, str] = {}
    for entry in bundle.artifact_sha256:
        if not isinstance(entry, tuple) or len(entry) != 2:
            _reject("Evidence Bundle artifact digest entry is malformed")
        name, digest = entry
        if not isinstance(name, str) or not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
            _reject("Evidence Bundle artifact name or digest is malformed")
        if name in items:
            _reject("Evidence Bundle contains duplicate artifact names")
        items[name] = digest
    return items


def _result(
    *,
    decision: RootCompromiseImpactDecision,
    impact: RootCompromiseImpact,
    reason: RootCompromiseReason,
    event: VerifiedRootKeyCompromiseEvent,
    adjudication: RevocationAdjudicationResult,
    bundle: EvidenceBundleVerificationResult,
    mismatches: tuple[str, ...] = (),
) -> RootCompromiseImpactResult:
    return RootCompromiseImpactResult(
        decision=decision,
        impact=impact,
        reason=reason,
        event_id=event.event_id,
        event_digest=event.event_digest,
        affected_key_spki_sha256=event.affected_key_spki_sha256,
        token_interval=adjudication.interval,
        prior_revocation_decision=adjudication.decision.value,
        trust_policy_id=adjudication.trust_policy_id,
        trust_policy_revision=adjudication.trust_policy_revision,
        trust_policy_digest=adjudication.trust_policy_digest,
        evidence_bundle_digest=bundle.bundle_digest,
        issuer_certificate_sha256=adjudication.issuer_certificate_sha256,
        source_evidence_sha256=event.source_evidence_sha256,
        binding_mismatches=mismatches,
        local_only=True,
    )


def evaluate_root_key_compromise_impact(
    event: RootKeyCompromiseEvent,
    *,
    authority_snapshot: IncidentAuthoritySnapshot,
    trust_policy: TrustPolicySnapshot,
    adjudication: RevocationAdjudicationResult,
    bundle_verification: EvidenceBundleVerificationResult,
) -> RootCompromiseImpactResult:
    """Re-evaluate one prior token result against a signed Root compromise event.

    The raw event is signature-verified here on every replay. Only a token
    interval strictly earlier than the earliest suspected compromise is
    considered outside the incident window. Any overlap with the bounded
    suspected/confirmed window is possibly affected and quarantined. An
    interval strictly after the confirmed upper bound is definitely affected
    and quarantined. No conclusion is persisted by this pure function.
    """
    event = verify_root_key_compromise_event(event, authority_snapshot=authority_snapshot)
    if not isinstance(trust_policy, TrustPolicySnapshot):
        _reject("an immutable TrustPolicySnapshot is required")
    if not isinstance(adjudication, RevocationAdjudicationResult):
        _reject("a RevocationAdjudicationResult is required")
    if not isinstance(bundle_verification, EvidenceBundleVerificationResult):
        _reject("an EvidenceBundleVerificationResult is required")

    interval = adjudication.interval
    if (
        not isinstance(interval, TimeInterval)
        or interval.lower.tzinfo is None
        or interval.upper.tzinfo is None
        or interval.lower.utcoffset() is None
        or interval.upper.utcoffset() is None
        or interval.lower > interval.upper
    ):
        _reject("adjudicated token interval is invalid")
    lower, upper = interval.lower.astimezone(timezone.utc), interval.upper.astimezone(timezone.utc)

    if not _is_sha256(event.event_digest) or not _is_sha256(event.affected_key_spki_sha256):
        _reject("verified compromise event digest or key fingerprint is invalid")
    if (
        adjudication.trust_policy_id != trust_policy.policy_id
        or adjudication.trust_policy_revision != trust_policy.revision
        or adjudication.trust_policy_digest != trust_policy.snapshot_digest
        or bundle_verification.policy_id != trust_policy.policy_id
        or bundle_verification.policy_revision != trust_policy.revision
        or bundle_verification.policy_digest != trust_policy.snapshot_digest
        or adjudication.bundle_digest != bundle_verification.bundle_digest
    ):
        return _result(
            decision=RootCompromiseImpactDecision.QUARANTINE_REQUIRED,
            impact=RootCompromiseImpact.EVIDENCE_INCOMPLETE,
            reason=RootCompromiseReason.EVIDENCE_CONTEXT_MISMATCH,
            event=event,
            adjudication=adjudication,
            bundle=bundle_verification,
        )

    if bundle_verification.readback_verified is not True or bundle_verification.local_only is not True:
        return _result(
            decision=RootCompromiseImpactDecision.QUARANTINE_REQUIRED,
            impact=RootCompromiseImpact.EVIDENCE_INCOMPLETE,
            reason=RootCompromiseReason.BUNDLE_NOT_READBACK_VERIFIED,
            event=event,
            adjudication=adjudication,
            bundle=bundle_verification,
        )
    artifacts = _bundle_map(bundle_verification)
    if not _REQUIRED_BUNDLE_ARTIFACTS.issubset(artifacts):
        return _result(
            decision=RootCompromiseImpactDecision.QUARANTINE_REQUIRED,
            impact=RootCompromiseImpact.EVIDENCE_INCOMPLETE,
            reason=RootCompromiseReason.BUNDLE_ARTIFACT_SET_INCOMPLETE,
            event=event,
            adjudication=adjudication,
            bundle=bundle_verification,
        )

    expected = {
        "tsa_signer_certificate.der": adjudication.tsa_certificate_sha256,
        "issuer_certificate.der": adjudication.issuer_certificate_sha256,
        "crl.der": adjudication.crl_sha256,
        "ocsp_request.der": adjudication.ocsp_request_sha256,
        "ocsp_response.der": adjudication.ocsp_response_sha256,
        "trust_policy_snapshot.json": hashlib.sha256(_policy_snapshot_bytes(trust_policy)).hexdigest(),
    }
    mismatches = tuple(
        f"bundle_artifact:{name}"
        for name, digest in expected.items()
        if artifacts.get(name) != digest
    )
    if mismatches:
        return _result(
            decision=RootCompromiseImpactDecision.QUARANTINE_REQUIRED,
            impact=RootCompromiseImpact.EVIDENCE_INCOMPLETE,
            reason=RootCompromiseReason.EVIDENCE_CONTEXT_MISMATCH,
            event=event,
            adjudication=adjudication,
            bundle=bundle_verification,
            mismatches=mismatches,
        )

    if adjudication.decision == RevocationDecision.QUARANTINE_REQUIRED:
        return _result(
            decision=RootCompromiseImpactDecision.QUARANTINE_REQUIRED,
            impact=RootCompromiseImpact.EVIDENCE_INCOMPLETE,
            reason=RootCompromiseReason.PRIOR_DECISION_QUARANTINED,
            event=event,
            adjudication=adjudication,
            bundle=bundle_verification,
        )
    if adjudication.decision not in {RevocationDecision.GOOD, RevocationDecision.REVOKED}:
        _reject("prior adjudication decision is not supported")

    anchors = []
    for raw in trust_policy.trust_anchor_certificates_der:
        certificate = _load_certificate(raw, "historical Root trust anchor")
        certificate_der_digest = hashlib.sha256(raw).hexdigest()
        spki = certificate.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        anchors.append((certificate_der_digest, hashlib.sha256(spki).hexdigest()))
    issuer_anchor = [item for item in anchors if item[0] == adjudication.issuer_certificate_sha256]
    if len(issuer_anchor) != 1:
        return _result(
            decision=RootCompromiseImpactDecision.QUARANTINE_REQUIRED,
            impact=RootCompromiseImpact.EVIDENCE_INCOMPLETE,
            reason=RootCompromiseReason.EVIDENCE_CONTEXT_MISMATCH,
            event=event,
            adjudication=adjudication,
            bundle=bundle_verification,
        )

    if issuer_anchor[0][1] != event.affected_key_spki_sha256:
        return _result(
            decision=RootCompromiseImpactDecision.NO_CHANGE,
            impact=RootCompromiseImpact.NOT_AFFECTED,
            reason=RootCompromiseReason.EVENT_KEY_NOT_ISSUER_TRUST_ANCHOR,
            event=event,
            adjudication=adjudication,
            bundle=bundle_verification,
        )

    if upper < event.suspected_compromise_from:
        return _result(
            decision=RootCompromiseImpactDecision.NO_CHANGE,
            impact=RootCompromiseImpact.NOT_AFFECTED,
            reason=RootCompromiseReason.TOKEN_BEFORE_SUSPECTED_COMPROMISE,
            event=event,
            adjudication=adjudication,
            bundle=bundle_verification,
        )
    if lower > event.confirmed_compromise_by:
        return _result(
            decision=RootCompromiseImpactDecision.QUARANTINE_REQUIRED,
            impact=RootCompromiseImpact.DEFINITELY_AFFECTED,
            reason=RootCompromiseReason.TOKEN_AFTER_CONFIRMED_COMPROMISE,
            event=event,
            adjudication=adjudication,
            bundle=bundle_verification,
        )
    return _result(
        decision=RootCompromiseImpactDecision.QUARANTINE_REQUIRED,
        impact=RootCompromiseImpact.POSSIBLY_AFFECTED,
        reason=RootCompromiseReason.TOKEN_OVERLAPS_COMPROMISE_WINDOW,
        event=event,
        adjudication=adjudication,
        bundle=bundle_verification,
    )


__all__ = [
    "IncidentAuthoritySnapshot",
    "RootKeyCompromiseEvent",
    "VerifiedRootKeyCompromiseEvent",
    "RootCompromiseImpactDecision",
    "RootCompromiseImpact",
    "RootCompromiseReason",
    "RootCompromiseImpactResult",
    "public_key_spki_sha256",
    "root_key_compromise_event_signing_bytes",
    "verify_root_key_compromise_event",
    "evaluate_root_key_compromise_impact",
]
