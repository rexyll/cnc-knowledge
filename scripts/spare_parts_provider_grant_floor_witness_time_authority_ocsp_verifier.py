#!/usr/bin/env python3
"""Local-only RFC 6960 OCSP request/response verification for TAI-05.

This bounded profile accepts exactly one SHA-256 CertID and one SingleResponse,
requires a matching nonce, and trusts only the explicitly pinned direct CA.
It has no HTTP/AIA client and is not a general X.509 path builder.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone

from asn1crypto import ocsp as asn1_ocsp
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.x509 import ocsp
from cryptography.x509.oid import ExtendedKeyUsageOID, ExtensionOID

from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    TimeAuthorityIntegrityError,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_revocation import (
    CertificateStatus,
    TimeInterval,
    TrustPolicySnapshot,
    _CERT_ALLOWED_CRITICAL_EXTENSIONS,
    _as_utc,
    _check_unknown_critical_extensions,
    _get_extension,
    _load_der_certificate,
    _reject,
    time_interval_from_token,
)

_MAX_OCSP_REQUEST_BYTES = 64 * 1024
_MAX_OCSP_RESPONSE_BYTES = 4 * 1024 * 1024
_OCSP_NONCE_OID = "1.3.6.1.5.5.7.48.1.2"
_RSA_SIGNATURES = {
    "1.2.840.113549.1.1.11": "sha256",
    "1.2.840.113549.1.1.12": "sha384",
    "1.2.840.113549.1.1.13": "sha512",
}
_ECDSA_SIGNATURES = {
    "1.2.840.10045.4.3.2": "sha256",
    "1.2.840.10045.4.3.3": "sha384",
    "1.2.840.10045.4.3.4": "sha512",
}


@dataclass(frozen=True)
class OCSPVerificationResult:
    status: CertificateStatus
    interval: TimeInterval
    request_sha256: str
    response_sha256: str
    tsa_certificate_sha256: str
    issuer_certificate_sha256: str
    responder_certificate_sha256: str
    cert_id_hash_algorithm: str
    serial_number: int
    this_update: datetime
    next_update: datetime
    produced_at: datetime
    revocation_time: datetime | None
    revocation_reason: str | None
    responder_kind: str
    trust_policy_id: str
    trust_policy_revision: int
    trust_policy_digest: str


def _extension_nonce(extensions, label: str) -> bytes:
    found = [extension for extension in extensions if extension.oid.dotted_string == _OCSP_NONCE_OID]
    if len(found) != 1:
        _reject(f"{label} must contain exactly one OCSP nonce extension")
    extension = found[0]
    if extension.critical:
        _reject(f"{label} OCSP nonce extension must be non-critical")
    nonce = extension.value.nonce
    if not isinstance(nonce, bytes) or not 32 <= len(nonce) <= 128:
        _reject(f"{label} OCSP nonce must be 32..128 octets under the RFC 9654 local profile")
    return nonce


def _validate_ocsp_extensions(extensions, label: str) -> None:
    for extension in extensions:
        if extension.oid.dotted_string == _OCSP_NONCE_OID:
            continue
        if extension.critical:
            _reject(f"{label} contains unsupported critical OCSP extension: {extension.oid.dotted_string}")
        _reject(f"{label} contains unsupported OCSP extension: {extension.oid.dotted_string}")


def _verify_response_signature(response, signer: x509.Certificate, trust_policy: TrustPolicySnapshot) -> None:
    oid = response.signature_algorithm_oid.dotted_string
    algorithm = response.signature_hash_algorithm
    public_key = signer.public_key()
    try:
        if oid in _RSA_SIGNATURES:
            expected_hash = _RSA_SIGNATURES[oid]
            if not isinstance(public_key, rsa.RSAPublicKey):
                _reject("OCSP RSA signature OID does not match responder public key")
            if algorithm is None or algorithm.name != expected_hash:
                _reject("OCSP RSA signature hash does not match its OID")
            if algorithm.name not in trust_policy.allowed_signature_hashes:
                _reject("OCSP response signature hash is not allowed by historical policy")
            public_key.verify(
                response.signature,
                response.tbs_response_bytes,
                padding.PKCS1v15(),
                algorithm,
            )
        elif oid in _ECDSA_SIGNATURES:
            expected_hash = _ECDSA_SIGNATURES[oid]
            if not isinstance(public_key, ec.EllipticCurvePublicKey):
                _reject("OCSP ECDSA signature OID does not match responder public key")
            if algorithm is None or algorithm.name != expected_hash:
                _reject("OCSP ECDSA signature hash does not match its OID")
            if algorithm.name not in trust_policy.allowed_signature_hashes:
                _reject("OCSP response signature hash is not allowed by historical policy")
            public_key.verify(
                response.signature,
                response.tbs_response_bytes,
                ec.ECDSA(algorithm),
            )
        else:
            _reject("OCSP response signature algorithm is outside the strict local profile")
    except TimeAuthorityIntegrityError:
        raise
    except Exception as exc:
        raise TimeAuthorityIntegrityError("OCSP response signature verification failed") from exc


def _responder_matches(response, certificate: x509.Certificate) -> bool:
    if response.responder_name is not None:
        return response.responder_name == certificate.subject
    key_hash = response.responder_key_hash
    if key_hash is None:
        return False
    try:
        calculated = x509.SubjectKeyIdentifier.from_public_key(certificate.public_key()).digest
    except Exception as exc:
        raise TimeAuthorityIntegrityError("OCSP responder key identifier could not be calculated") from exc
    return calculated == key_hash


def _validate_issuer_and_tsa(
    tsa: x509.Certificate,
    issuer: x509.Certificate,
    interval: TimeInterval,
    trust_policy: TrustPolicySnapshot,
) -> None:
    issuer_fingerprint = issuer.fingerprint(hashes.SHA256()).hex()
    if trust_policy.trust_anchor_sha256.count(issuer_fingerprint) != 1:
        _reject("OCSP issuer is not exactly one explicitly pinned trust anchor")
    try:
        issuer_bc = issuer.extensions.get_extension_for_class(x509.BasicConstraints).value
        issuer_ku = issuer.extensions.get_extension_for_class(x509.KeyUsage).value
        issuer_ski = issuer.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value.digest
    except Exception as exc:
        raise TimeAuthorityIntegrityError("pinned OCSP issuer lacks CA/KeyUsage/SKI extensions") from exc
    if not issuer_bc.ca or not issuer_ku.key_cert_sign:
        _reject("pinned OCSP issuer must be a CA with keyCertSign")
    if issuer.not_valid_before_utc > interval.lower or issuer.not_valid_after_utc < interval.upper:
        _reject("pinned OCSP issuer certificate validity does not cover the full time interval")
    if tsa.issuer != issuer.subject:
        _reject("TSA signer certificate is not directly issued by the pinned OCSP issuer")
    try:
        tsa.verify_directly_issued_by(issuer)
    except Exception as exc:
        raise TimeAuthorityIntegrityError("TSA signer certificate signature/issuer validation failed") from exc
    if tsa.signature_hash_algorithm is None or tsa.signature_hash_algorithm.name not in trust_policy.allowed_signature_hashes:
        _reject("TSA certificate signature digest is not allowed by historical trust policy")
    if tsa.not_valid_before_utc > interval.lower or tsa.not_valid_after_utc < interval.upper:
        _reject("TSA signer certificate validity does not cover the full time interval")
    try:
        tsa_bc = tsa.extensions.get_extension_for_class(x509.BasicConstraints).value
        tsa_eku = tsa.extensions.get_extension_for_class(x509.ExtendedKeyUsage)
        tsa_ku = tsa.extensions.get_extension_for_class(x509.KeyUsage).value
        tsa_aki = tsa.extensions.get_extension_for_class(x509.AuthorityKeyIdentifier).value
    except Exception as exc:
        raise TimeAuthorityIntegrityError("TSA signer lacks required constraints/EKU/KeyUsage/AKI") from exc
    if tsa_bc.ca:
        _reject("TSA signer certificate must not be a CA certificate")
    if not tsa_eku.critical or list(tsa_eku.value) != [ExtendedKeyUsageOID.TIME_STAMPING]:
        _reject("TSA signer EKU must be critical and contain only id-kp-timeStamping")
    if not (tsa_ku.digital_signature or tsa_ku.content_commitment):
        _reject("TSA signer KeyUsage does not allow signature/content commitment")
    if tsa_aki.key_identifier is None or tsa_aki.key_identifier != issuer_ski:
        _reject("TSA signer AKI does not match pinned issuer SKI")
    _check_unknown_critical_extensions(tsa.extensions, _CERT_ALLOWED_CRITICAL_EXTENSIONS, "TSA certificate")


def _select_responder(response, issuer: x509.Certificate) -> tuple[x509.Certificate, str]:
    embedded = list(response.certificates)
    if len(embedded) > 1:
        _reject("OCSP response must contain at most one delegated responder certificate")
    candidates: dict[str, x509.Certificate] = {
        issuer.fingerprint(hashes.SHA256()).hex(): issuer
    }
    for certificate in embedded:
        fingerprint = certificate.fingerprint(hashes.SHA256()).hex()
        candidates[fingerprint] = certificate
    matches = [
        certificate for certificate in candidates.values()
        if _responder_matches(response, certificate)
    ]
    if len(matches) != 1:
        issuer_fp = issuer.fingerprint(hashes.SHA256()).hex()
        if not embedded and not _responder_matches(response, issuer):
            _reject("delegated OCSP responder certificate is missing and must be embedded exactly once")
        _reject("OCSP ResponderID does not resolve to exactly one trusted candidate")
    signer = matches[0]
    issuer_fp = issuer.fingerprint(hashes.SHA256()).hex()
    signer_fp = signer.fingerprint(hashes.SHA256()).hex()
    if signer_fp == issuer_fp:
        if embedded and any(
            item.fingerprint(hashes.SHA256()).hex() != issuer_fp for item in embedded
        ):
            _reject("OCSP issuer-signed response contains an unrelated embedded certificate")
        return signer, "issuer"
    if len(embedded) != 1 or embedded[0].fingerprint(hashes.SHA256()).hex() != signer_fp:
        _reject("delegated OCSP responder certificate must be embedded exactly once")
    return signer, "delegated"


def _validate_responder_certificate(
    signer: x509.Certificate,
    issuer: x509.Certificate,
    produced_at: datetime,
    trust_policy: TrustPolicySnapshot,
    responder_kind: str,
) -> None:
    if issuer.not_valid_before_utc > produced_at or issuer.not_valid_after_utc < produced_at:
        _reject("OCSP issuer certificate validity does not cover producedAt")
    if signer.not_valid_before_utc > produced_at or signer.not_valid_after_utc < produced_at:
        _reject("OCSP responder certificate validity does not cover producedAt")
    if responder_kind == "issuer":
        if signer.fingerprint(hashes.SHA256()) != issuer.fingerprint(hashes.SHA256()):
            _reject("OCSP issuer responder identity mismatch")
        try:
            issuer_key_usage = issuer.extensions.get_extension_for_class(x509.KeyUsage).value
        except x509.ExtensionNotFound as exc:
            raise TimeAuthorityIntegrityError("OCSP issuer responder certificate lacks KeyUsage") from exc
        if not issuer_key_usage.digital_signature:
            _reject("issuer-signed OCSP responder certificate KeyUsage lacks digitalSignature")
        return
    if signer.issuer != issuer.subject:
        _reject("delegated OCSP responder must be directly issued by the certificate issuer")
    try:
        signer.verify_directly_issued_by(issuer)
    except Exception as exc:
        raise TimeAuthorityIntegrityError("delegated OCSP responder certificate signature is invalid") from exc
    if signer.signature_hash_algorithm is None or signer.signature_hash_algorithm.name not in trust_policy.allowed_signature_hashes:
        _reject("delegated OCSP responder certificate signature hash is not allowed")
    try:
        constraints = signer.extensions.get_extension_for_class(x509.BasicConstraints).value
        key_usage = signer.extensions.get_extension_for_class(x509.KeyUsage).value
        eku = signer.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        aki = signer.extensions.get_extension_for_class(x509.AuthorityKeyIdentifier).value
        issuer_ski = issuer.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value.digest
    except Exception as exc:
        raise TimeAuthorityIntegrityError("delegated responder certificate is missing required extensions") from exc
    if constraints.ca:
        _reject("delegated OCSP responder certificate must not be a CA")
    if ExtendedKeyUsageOID.OCSP_SIGNING not in eku:
        _reject("delegated OCSP responder lacks id-kp-OCSPSigning EKU")
    if not key_usage.digital_signature:
        _reject("delegated OCSP responder KeyUsage lacks digitalSignature")
    try:
        no_check = signer.extensions.get_extension_for_class(x509.OCSPNoCheck)
    except x509.ExtensionNotFound as exc:
        raise TimeAuthorityIntegrityError(
            "delegated OCSP responder must carry non-critical id-pkix-ocsp-nocheck "
            "because no separate responder revocation evidence is supplied"
        ) from exc
    if no_check.critical:
        _reject("delegated OCSP responder id-pkix-ocsp-nocheck must be non-critical")
    if aki.key_identifier is None or aki.key_identifier != issuer_ski:
        _reject("delegated OCSP responder AKI does not match issuer SKI")
    _check_unknown_critical_extensions(signer.extensions, _CERT_ALLOWED_CRITICAL_EXTENSIONS, "OCSP responder")


def verify_ocsp_evidence(
    token_metadata,
    *,
    tsa_certificate_der: bytes,
    issuer_certificate_der: bytes,
    request_der: bytes,
    response_der: bytes,
    trust_policy: TrustPolicySnapshot,
) -> OCSPVerificationResult:
    """Verify one nonce-bound RFC 6960 OCSP response offline for a TAI-04 token."""
    interval = time_interval_from_token(token_metadata)
    if not isinstance(trust_policy, TrustPolicySnapshot):
        _reject("an immutable TrustPolicySnapshot is required")
    if not isinstance(request_der, bytes) or not request_der or len(request_der) > _MAX_OCSP_REQUEST_BYTES:
        _reject("OCSP request must be non-empty DER bytes within the size limit")
    if not isinstance(response_der, bytes) or not response_der or len(response_der) > _MAX_OCSP_RESPONSE_BYTES:
        _reject("OCSP response must be non-empty DER bytes within the size limit")
    tsa = _load_der_certificate(tsa_certificate_der, "TSA signer certificate")
    issuer = _load_der_certificate(issuer_certificate_der, "OCSP issuer certificate")
    if not trust_policy.covers(interval):
        _reject("historical trust policy does not cover the full RFC 3161 time interval")

    try:
        request = ocsp.load_der_ocsp_request(request_der)
        asn1_request = asn1_ocsp.OCSPRequest.load(request_der, strict=True)
        response = ocsp.load_der_ocsp_response(response_der)
    except Exception as exc:
        raise TimeAuthorityIntegrityError("OCSP DER request/response decoding failed") from exc
    if request.public_bytes(serialization.Encoding.DER) != request_der:
        _reject("OCSP request is not canonical DER")
    if response.public_bytes(serialization.Encoding.DER) != response_der:
        _reject("OCSP response is not canonical DER")
    tbs_request = asn1_request["tbs_request"]
    if len(tbs_request["request_list"]) != 1:
        _reject("OCSP request must contain exactly one Request")
    if tbs_request["requestor_name"].native is not None or asn1_request["optional_signature"].native is not None:
        _reject("signed OCSP requests or explicit requestorName are not supported")

    _validate_issuer_and_tsa(tsa, issuer, interval, trust_policy)
    expected_request = (
        ocsp.OCSPRequestBuilder()
        .add_certificate(tsa, issuer, hashes.SHA256())
        .build()
    )
    if (
        request.hash_algorithm.name != "sha256"
        or request.serial_number != expected_request.serial_number
        or request.issuer_name_hash != expected_request.issuer_name_hash
        or request.issuer_key_hash != expected_request.issuer_key_hash
    ):
        _reject("OCSP request CertID does not exactly identify the TSA signer certificate")

    request_nonce = _extension_nonce(request.extensions, "OCSP request")
    _validate_ocsp_extensions(request.extensions, "OCSP request")
    if response.response_status != ocsp.OCSPResponseStatus.SUCCESSFUL:
        _reject("OCSP responseStatus is not SUCCESSFUL")
    try:
        response_records = list(response.responses)
    except Exception as exc:
        raise TimeAuthorityIntegrityError("OCSP SingleResponse list could not be decoded") from exc
    if len(response_records) != 1:
        _reject("OCSP response must contain exactly one SingleResponse")
    single = response_records[0]
    if (
        single.hash_algorithm.name != "sha256"
        or single.serial_number != tsa.serial_number
        or single.issuer_name_hash != expected_request.issuer_name_hash
        or single.issuer_key_hash != expected_request.issuer_key_hash
    ):
        _reject("OCSP SingleResponse CertID does not exactly match the original request and TSA signer")
    if len(response.single_extensions) != 0:
        _reject("OCSP SingleResponse extensions are not supported by the strict local profile")

    response_nonce = _extension_nonce(response.extensions, "OCSP response")
    _validate_ocsp_extensions(response.extensions, "OCSP response")
    if response_nonce != request_nonce:
        _reject("OCSP response nonce does not exactly match the original request nonce")

    this_update = _as_utc(single.this_update_utc, "OCSP thisUpdate")
    next_update_value = single.next_update_utc
    if next_update_value is None:
        _reject("OCSP response must contain nextUpdate")
    next_update = _as_utc(next_update_value, "OCSP nextUpdate")
    produced_at = _as_utc(response.produced_at_utc, "OCSP producedAt")
    if not this_update < next_update:
        _reject("OCSP thisUpdate/nextUpdate interval is invalid")
    if this_update > interval.lower or next_update <= interval.upper:
        _reject("OCSP status validity window does not cover the full RFC 3161 time interval")
    if produced_at < this_update or produced_at >= next_update:
        _reject("OCSP producedAt is outside the declared status freshness interval")

    trust_hull = TimeInterval(min(interval.lower, produced_at), max(interval.upper, produced_at))
    if not trust_policy.covers(trust_hull):
        _reject("historical trust policy does not cover the token interval and OCSP producedAt")

    signer, responder_kind = _select_responder(response, issuer)
    _validate_responder_certificate(signer, issuer, produced_at, trust_policy, responder_kind)
    _verify_response_signature(response, signer, trust_policy)

    certificate_status = single.certificate_status
    revocation_time = None
    reason = None
    if certificate_status == ocsp.OCSPCertStatus.GOOD:
        status = CertificateStatus.GOOD
    elif certificate_status == ocsp.OCSPCertStatus.UNKNOWN:
        status = CertificateStatus.INDETERMINATE
    elif certificate_status == ocsp.OCSPCertStatus.REVOKED:
        revocation_time_value = single.revocation_time_utc
        if revocation_time_value is None:
            _reject("OCSP revoked status lacks revocationTime")
        revocation_time = _as_utc(revocation_time_value, "OCSP revocationTime")
        reason_value = single.revocation_reason
        reason = "unspecified" if reason_value is None else reason_value.name
        if revocation_time <= interval.lower:
            status = CertificateStatus.REVOKED
        elif revocation_time <= interval.upper:
            status = CertificateStatus.INDETERMINATE
        elif reason in {"key_compromise", "ca_compromise"}:
            status = CertificateStatus.INDETERMINATE
        else:
            status = CertificateStatus.GOOD
    else:
        _reject("OCSP certificate status is unsupported")

    return OCSPVerificationResult(
        status=status,
        interval=interval,
        request_sha256=hashlib.sha256(request_der).hexdigest(),
        response_sha256=hashlib.sha256(response_der).hexdigest(),
        tsa_certificate_sha256=hashlib.sha256(tsa_certificate_der).hexdigest(),
        issuer_certificate_sha256=hashlib.sha256(issuer_certificate_der).hexdigest(),
        responder_certificate_sha256=signer.fingerprint(hashes.SHA256()).hex(),
        cert_id_hash_algorithm=single.hash_algorithm.name,
        serial_number=single.serial_number,
        this_update=this_update,
        next_update=next_update,
        produced_at=produced_at,
        revocation_time=revocation_time,
        revocation_reason=reason,
        responder_kind=responder_kind,
        trust_policy_id=trust_policy.policy_id,
        trust_policy_revision=trust_policy.revision,
        trust_policy_digest=trust_policy.snapshot_digest,
    )


__all__ = ["OCSPVerificationResult", "verify_ocsp_evidence"]
