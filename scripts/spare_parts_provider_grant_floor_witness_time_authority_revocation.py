#!/usr/bin/env python3
"""Local-only, direct-issuer CRL validation and historical trust snapshots.

This bounded reference profile is not a general RFC 5280 path builder. It
accepts TSA certificates issued directly by an explicitly pinned trust anchor,
and direct complete CRLs signed by that same issuer. OCSP, indirect/delta CRLs,
network retrieval, and production trust are intentionally out of scope.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Iterable

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.x509.oid import ExtendedKeyUsageOID, ExtensionOID

from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    TimeAuthorityIntegrityError,
)

_MAX_CERTIFICATE_BYTES = 1024 * 1024
_MAX_CRL_BYTES = 4 * 1024 * 1024
_MAX_ANCHORS = 16
_ALLOWED_HASHES = frozenset({"sha256", "sha384", "sha512"})


def _reject(message: str) -> None:
    raise TimeAuthorityIntegrityError(message)


def _as_utc(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        _reject(f"{field} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


def _load_der_certificate(data: bytes, label: str) -> x509.Certificate:
    if not isinstance(data, bytes) or not data or len(data) > _MAX_CERTIFICATE_BYTES:
        _reject(f"{label} must be non-empty DER bytes within the size limit")
    try:
        certificate = x509.load_der_x509_certificate(data)
        if certificate.public_bytes(serialization.Encoding.DER) != data:
            _reject(f"{label} is not canonical DER")
        return certificate
    except TimeAuthorityIntegrityError:
        raise
    except Exception as exc:
        raise TimeAuthorityIntegrityError(f"{label} DER could not be parsed") from exc


def _get_extension(certificate_or_crl, extension_type, label: str):
    try:
        return certificate_or_crl.extensions.get_extension_for_class(extension_type)
    except x509.ExtensionNotFound as exc:
        _reject(f"{label} is missing required {extension_type.__name__}")
        raise AssertionError from exc
    except Exception as exc:
        raise TimeAuthorityIntegrityError(f"{label} extensions are malformed") from exc


def _check_unknown_critical_extensions(extensions, allowed_oids: set[str], label: str) -> None:
    for extension in extensions:
        if extension.critical and extension.oid.dotted_string not in allowed_oids:
            _reject(f"{label} contains an unsupported critical extension: {extension.oid.dotted_string}")


@dataclass(frozen=True)
class TimeInterval:
    """Closed uncertainty interval for the RFC 3161 genTime claim."""

    lower: datetime
    upper: datetime

    def __post_init__(self) -> None:
        lower = _as_utc(self.lower, "interval.lower")
        upper = _as_utc(self.upper, "interval.upper")
        if lower > upper:
            _reject("time interval lower bound must not exceed upper bound")
        object.__setattr__(self, "lower", lower)
        object.__setattr__(self, "upper", upper)


def time_interval_from_token(metadata) -> TimeInterval:
    """Derive a closed genTime ± Accuracy interval from TAI-04 metadata."""
    try:
        gen_time = _as_utc(metadata.gen_time, "RFC 3161 genTime")
        accuracy = Decimal(metadata.accuracy_upper_bound_seconds)
    except (AttributeError, InvalidOperation, TypeError, ValueError) as exc:
        raise TimeAuthorityIntegrityError("RFC 3161 time metadata is incomplete") from exc
    if not accuracy.is_finite() or accuracy < 0:
        _reject("RFC 3161 Accuracy bound must be finite and non-negative")
    micros = accuracy * Decimal(1_000_000)
    if micros != micros.to_integral_value():
        _reject("RFC 3161 Accuracy precision exceeds datetime microsecond resolution")
    delta = timedelta(microseconds=int(micros))
    return TimeInterval(gen_time - delta, gen_time + delta)


@dataclass(frozen=True)
class TrustPolicySnapshot:
    """Immutable snapshot of one directly trusted CA and its policy lifetime."""

    policy_id: str
    revision: int
    effective_from: datetime
    effective_until: datetime
    trust_anchor_certificates_der: tuple[bytes, ...]
    allowed_signature_hashes: tuple[str, ...] = ("sha256", "sha384", "sha512")
    max_crl_bytes: int = _MAX_CRL_BYTES

    def __post_init__(self) -> None:
        if not isinstance(self.policy_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", self.policy_id):
            _reject("trust policy id is invalid")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            _reject("trust policy revision must be a positive integer")
        start = _as_utc(self.effective_from, "trust policy effective_from")
        end = _as_utc(self.effective_until, "trust policy effective_until")
        if start >= end:
            _reject("trust policy effective interval must be non-empty")
        anchors = tuple(self.trust_anchor_certificates_der)
        if not anchors or len(anchors) > _MAX_ANCHORS or any(not isinstance(item, bytes) for item in anchors):
            _reject("trust policy must contain 1..16 DER trust anchors")
        fingerprints = []
        for item in anchors:
            cert = _load_der_certificate(item, "trust anchor certificate")
            fingerprints.append(cert.fingerprint(hashes.SHA256()).hex())
        if len(set(fingerprints)) != len(fingerprints):
            _reject("trust policy contains duplicate trust anchors")
        try:
            allowed = tuple(self.allowed_signature_hashes)
        except TypeError as exc:
            raise TimeAuthorityIntegrityError("trust policy allowed signature hashes are invalid") from exc
        if (
            not allowed
            or len(set(allowed)) != len(allowed)
            or any(not isinstance(name, str) or name not in _ALLOWED_HASHES for name in allowed)
        ):
            _reject("trust policy allowed signature hashes are invalid")
        if isinstance(self.max_crl_bytes, bool) or not isinstance(self.max_crl_bytes, int) or not 1 <= self.max_crl_bytes <= _MAX_CRL_BYTES:
            _reject("trust policy max_crl_bytes is outside the local profile limit")
        object.__setattr__(self, "effective_from", start)
        object.__setattr__(self, "effective_until", end)
        object.__setattr__(self, "trust_anchor_certificates_der", anchors)
        object.__setattr__(self, "allowed_signature_hashes", allowed)

    @property
    def trust_anchor_sha256(self) -> tuple[str, ...]:
        return tuple(
            _load_der_certificate(item, "trust anchor certificate").fingerprint(hashes.SHA256()).hex()
            for item in self.trust_anchor_certificates_der
        )

    @property
    def snapshot_digest(self) -> str:
        canonical = {
            "policy_id": self.policy_id,
            "revision": self.revision,
            "effective_from": self.effective_from.isoformat().replace("+00:00", "Z"),
            "effective_until": self.effective_until.isoformat().replace("+00:00", "Z"),
            "trust_anchor_sha256": list(self.trust_anchor_sha256),
            "allowed_signature_hashes": list(self.allowed_signature_hashes),
            "max_crl_bytes": self.max_crl_bytes,
        }
        encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def covers(self, interval: TimeInterval) -> bool:
        return self.effective_from <= interval.lower and interval.upper < self.effective_until


def select_trust_policy_snapshot(
    snapshots: Iterable[TrustPolicySnapshot], interval: TimeInterval
) -> TrustPolicySnapshot:
    """Select exactly one policy snapshot covering the entire closed interval."""
    matches = [snapshot for snapshot in snapshots if snapshot.covers(interval)]
    if len(matches) != 1:
        _reject("historical trust policy is missing or ambiguous for the full time interval")
    return matches[0]


class CertificateStatus(str, Enum):
    GOOD = "GOOD"
    REVOKED = "REVOKED"
    INDETERMINATE = "INDETERMINATE"


@dataclass(frozen=True)
class CRLVerificationResult:
    status: CertificateStatus
    interval: TimeInterval
    crl_sha256: str
    tsa_certificate_sha256: str
    issuer_certificate_sha256: str
    crl_number: int
    this_update: datetime
    next_update: datetime
    revocation_date: datetime | None
    invalidity_date: datetime | None
    effective_revocation_time: datetime | None
    revocation_reason: str | None
    trust_policy_id: str
    trust_policy_revision: int
    trust_policy_digest: str


_CRL_ALLOWED_EXTENSIONS = {
    ExtensionOID.AUTHORITY_KEY_IDENTIFIER.dotted_string,
    ExtensionOID.CRL_NUMBER.dotted_string,
    ExtensionOID.DELTA_CRL_INDICATOR.dotted_string,
    ExtensionOID.ISSUING_DISTRIBUTION_POINT.dotted_string,
    ExtensionOID.FRESHEST_CRL.dotted_string,
    ExtensionOID.AUTHORITY_INFORMATION_ACCESS.dotted_string,
    ExtensionOID.ISSUER_ALTERNATIVE_NAME.dotted_string,
}
_ENTRY_ALLOWED_EXTENSIONS = {
    x509.CRLEntryExtensionOID.CRL_REASON.dotted_string,
    x509.CRLEntryExtensionOID.INVALIDITY_DATE.dotted_string,
}
_CERT_ALLOWED_CRITICAL_EXTENSIONS = {
    ExtensionOID.BASIC_CONSTRAINTS.dotted_string,
    ExtensionOID.KEY_USAGE.dotted_string,
    ExtensionOID.EXTENDED_KEY_USAGE.dotted_string,
    ExtensionOID.SUBJECT_KEY_IDENTIFIER.dotted_string,
    ExtensionOID.AUTHORITY_KEY_IDENTIFIER.dotted_string,
    ExtensionOID.SUBJECT_ALTERNATIVE_NAME.dotted_string,
}


def verify_direct_complete_crl(
    token_metadata,
    *,
    tsa_certificate_der: bytes,
    issuer_certificate_der: bytes,
    crl_der: bytes,
    trust_policy: TrustPolicySnapshot,
) -> CRLVerificationResult:
    """Verify a direct complete CRL for the TAI-04 TSA signer certificate.

    A GOOD result is scoped to this explicitly pinned direct issuer and its
    full-reasons complete CRL. It is not a general path-validation conclusion.
    """
    interval = time_interval_from_token(token_metadata)
    if not isinstance(trust_policy, TrustPolicySnapshot):
        _reject("an immutable TrustPolicySnapshot is required")
    if not isinstance(crl_der, bytes) or not crl_der or len(crl_der) > min(trust_policy.max_crl_bytes, _MAX_CRL_BYTES):
        _reject("CRL must be non-empty DER bytes within the configured size limit")
    tsa = _load_der_certificate(tsa_certificate_der, "TSA signer certificate")
    issuer = _load_der_certificate(issuer_certificate_der, "CRL issuer certificate")
    if not trust_policy.covers(interval):
        _reject("historical trust policy does not cover the full RFC 3161 time interval")

    anchors = [_load_der_certificate(item, "trust anchor certificate") for item in trust_policy.trust_anchor_certificates_der]
    issuer_fingerprint = issuer.fingerprint(hashes.SHA256()).hex()
    matching_anchors = [anchor for anchor in anchors if anchor.fingerprint(hashes.SHA256()).hex() == issuer_fingerprint]
    if len(matching_anchors) != 1:
        _reject("CRL issuer is not exactly one explicitly pinned trust anchor")

    try:
        issuer_constraints = issuer.extensions.get_extension_for_class(x509.BasicConstraints).value
        issuer_usage = issuer.extensions.get_extension_for_class(x509.KeyUsage).value
        issuer_ski = issuer.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value.digest
    except Exception as exc:
        raise TimeAuthorityIntegrityError("pinned CRL issuer lacks required CA/keyUsage/SKI extensions") from exc
    if not issuer_constraints.ca or not issuer_usage.key_cert_sign or not issuer_usage.crl_sign:
        _reject("pinned issuer must be a CA with keyCertSign and cRLSign")
    if issuer.not_valid_before_utc > interval.lower or issuer.not_valid_after_utc < interval.upper:
        _reject("pinned issuer certificate validity does not cover the full time interval")

    if tsa.signature_hash_algorithm is None or tsa.signature_hash_algorithm.name not in trust_policy.allowed_signature_hashes:
        _reject("TSA certificate signature digest is not allowed by the historical trust policy")
    if tsa.issuer != issuer.subject:
        _reject("TSA signer certificate is not directly issued by the pinned CRL issuer")
    try:
        tsa.verify_directly_issued_by(issuer)
    except Exception as exc:
        raise TimeAuthorityIntegrityError("TSA signer certificate signature/issuer validation failed") from exc
    if tsa.not_valid_before_utc > interval.lower or tsa.not_valid_after_utc < interval.upper:
        _reject("TSA signer certificate validity does not cover the full time interval")
    try:
        tsa_bc = tsa.extensions.get_extension_for_class(x509.BasicConstraints).value
        tsa_eku_ext = tsa.extensions.get_extension_for_class(x509.ExtendedKeyUsage)
        tsa_ku = tsa.extensions.get_extension_for_class(x509.KeyUsage).value
        tsa_aki = tsa.extensions.get_extension_for_class(x509.AuthorityKeyIdentifier).value
    except Exception as exc:
        raise TimeAuthorityIntegrityError("TSA signer certificate lacks required constraints/EKU/KeyUsage/AKI") from exc
    if tsa_bc.ca:
        _reject("TSA signer certificate must not be a CA certificate")
    if not tsa_eku_ext.critical or list(tsa_eku_ext.value) != [ExtendedKeyUsageOID.TIME_STAMPING]:
        _reject("TSA signer EKU must be critical and contain only id-kp-timeStamping")
    if not (tsa_ku.digital_signature or tsa_ku.content_commitment):
        _reject("TSA signer KeyUsage does not allow signature/content commitment")
    if tsa_aki.key_identifier is None or tsa_aki.key_identifier != issuer_ski:
        _reject("TSA signer AKI does not match pinned issuer SKI")
    _check_unknown_critical_extensions(tsa.extensions, _CERT_ALLOWED_CRITICAL_EXTENSIONS, "TSA certificate")

    try:
        crl = x509.load_der_x509_crl(crl_der)
        if crl.public_bytes(serialization.Encoding.DER) != crl_der:
            _reject("CRL is not canonical DER")
    except TimeAuthorityIntegrityError:
        raise
    except Exception as exc:
        raise TimeAuthorityIntegrityError("CRL DER could not be parsed") from exc
    if crl.issuer != issuer.subject:
        _reject("CRL issuer name does not match the directly pinned CA")
    if crl.signature_hash_algorithm is None or crl.signature_hash_algorithm.name not in trust_policy.allowed_signature_hashes:
        _reject("CRL signature digest is not allowed by the historical trust policy")
    try:
        if not crl.is_signature_valid(issuer.public_key()):
            _reject("CRL signature does not verify with the pinned issuer")
    except TimeAuthorityIntegrityError:
        raise
    except Exception as exc:
        raise TimeAuthorityIntegrityError("CRL signature verification failed") from exc

    aki_ext = _get_extension(crl, x509.AuthorityKeyIdentifier, "CRL")
    crl_number_ext = _get_extension(crl, x509.CRLNumber, "CRL")
    if aki_ext.value.key_identifier is None or aki_ext.value.key_identifier != issuer_ski:
        _reject("CRL AuthorityKeyIdentifier does not match pinned issuer SKI")
    if crl_number_ext.value.crl_number < 0 or crl_number_ext.value.crl_number.bit_length() > 160:
        _reject("CRL number is invalid")
    _check_unknown_critical_extensions(crl.extensions, _CRL_ALLOWED_EXTENSIONS, "CRL")
    try:
        crl.extensions.get_extension_for_class(x509.DeltaCRLIndicator)
    except x509.ExtensionNotFound:
        pass
    else:
        _reject("delta CRLs are not supported by the strict local profile")
    try:
        issuing_point = crl.extensions.get_extension_for_class(x509.IssuingDistributionPoint).value
    except x509.ExtensionNotFound:
        issuing_point = None
    if issuing_point is not None and (
        issuing_point.indirect_crl
        or issuing_point.only_some_reasons is not None
        or issuing_point.distribution_point is not None
        or issuing_point.only_contains_ca_certs
        or issuing_point.only_contains_attribute_certs
    ):
        _reject("CRL scope is not a supported direct complete all-reasons scope")

    this_update = crl.last_update_utc
    next_update = crl.next_update_utc
    if next_update is None or this_update >= next_update:
        _reject("CRL must contain an ordered thisUpdate/nextUpdate interval")
    if this_update > interval.lower or next_update <= interval.upper:
        _reject("CRL validity window does not cover the full RFC 3161 time interval")

    seen_serials: set[int] = set()
    for entry in crl:
        if entry.serial_number in seen_serials:
            _reject("CRL contains duplicate revoked certificate serial numbers")
        seen_serials.add(entry.serial_number)
        _check_unknown_critical_extensions(entry.extensions, _ENTRY_ALLOWED_EXTENSIONS, "CRL entry")
        try:
            entry.extensions.get_extension_for_class(x509.CertificateIssuer)
        except x509.ExtensionNotFound:
            pass
        else:
            _reject("indirect CRL entry CertificateIssuer is not supported")

    entry = crl.get_revoked_certificate_by_serial_number(tsa.serial_number)
    revocation_date = None
    invalidity_date = None
    effective_time = None
    reason = None
    if entry is None:
        status = CertificateStatus.GOOD
    else:
        revocation_date = entry.revocation_date_utc
        try:
            reason = entry.extensions.get_extension_for_class(x509.CRLReason).value.reason.name
        except x509.ExtensionNotFound:
            reason = "unspecified"
        try:
            invalidity_date = entry.extensions.get_extension_for_class(x509.InvalidityDate).value.invalidity_date_utc
        except x509.ExtensionNotFound:
            invalidity_date = None
        if reason == "remove_from_crl":
            _reject("removeFromCRL entries are not supported by the complete-CRL profile")
        effective_time = min(revocation_date, invalidity_date) if invalidity_date is not None else revocation_date
        if effective_time <= interval.lower:
            status = CertificateStatus.REVOKED
        elif effective_time <= interval.upper:
            status = CertificateStatus.INDETERMINATE
        elif reason in {"key_compromise", "ca_compromise"} and invalidity_date is None:
            status = CertificateStatus.INDETERMINATE
        else:
            status = CertificateStatus.GOOD

    return CRLVerificationResult(
        status=status,
        interval=interval,
        crl_sha256=hashlib.sha256(crl_der).hexdigest(),
        tsa_certificate_sha256=hashlib.sha256(tsa_certificate_der).hexdigest(),
        issuer_certificate_sha256=hashlib.sha256(issuer_certificate_der).hexdigest(),
        crl_number=crl_number_ext.value.crl_number,
        this_update=this_update,
        next_update=next_update,
        revocation_date=revocation_date,
        invalidity_date=invalidity_date,
        effective_revocation_time=effective_time,
        revocation_reason=reason,
        trust_policy_id=trust_policy.policy_id,
        trust_policy_revision=trust_policy.revision,
        trust_policy_digest=trust_policy.snapshot_digest,
    )


__all__ = [
    "CRLVerificationResult",
    "CertificateStatus",
    "TimeInterval",
    "TrustPolicySnapshot",
    "select_trust_policy_snapshot",
    "time_interval_from_token",
    "verify_direct_complete_crl",
]
