from __future__ import annotations

import hashlib
import unittest
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509 import ocsp
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import TimeAuthorityIntegrityError
from scripts.spare_parts_provider_grant_floor_witness_time_authority_revocation import (
    CertificateStatus,
    TrustPolicySnapshot,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_ocsp_verifier import (
    verify_ocsp_evidence,
)

UTC = timezone.utc
NOW = datetime.now(UTC).replace(microsecond=0)
GEN_TIME = NOW - timedelta(hours=1)
NONCE = bytes(range(32))
_MISSING = object()


@dataclass(frozen=True)
class TokenMetadata:
    gen_time: datetime = GEN_TIME
    accuracy_upper_bound_seconds: Decimal = Decimal("2")


def _naive(value):
    return value.astimezone(UTC).replace(tzinfo=None)


def _key_usage(*, ca=False, digital_signature=True):
    return x509.KeyUsage(
        digital_signature=digital_signature, content_commitment=False, key_encipherment=False,
        data_encipherment=False, key_agreement=False, key_cert_sign=ca,
        crl_sign=ca, encipher_only=False, decipher_only=False,
    )


class OCSPHistoricalTrustTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI05 OCSP CA")])
        cls.ca_cert = (
            x509.CertificateBuilder().subject_name(cls.ca_name).issuer_name(cls.ca_name)
            .public_key(cls.ca_key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(_naive(NOW-timedelta(days=365)))
            .not_valid_after(_naive(NOW+timedelta(days=365)))
            .add_extension(x509.BasicConstraints(ca=True, path_length=1), True)
            .add_extension(_key_usage(ca=True), True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cls.ca_key.public_key()), False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(cls.ca_key.public_key()), False)
            .sign(cls.ca_key, hashes.SHA256())
        )
        cls.tsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.tsa_cert = cls._build_leaf(
            cls.tsa_key, "TAI05 TSA signer", (ExtendedKeyUsageOID.TIME_STAMPING,), critical_eku=True
        )
        cls.responder_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.responder_cert = cls._build_leaf(
            cls.responder_key, "TAI05 OCSP responder",
            (ExtendedKeyUsageOID.OCSP_SIGNING,), critical_eku=False
        )
        cls.ca_der = cls.ca_cert.public_bytes(serialization.Encoding.DER)
        cls.tsa_der = cls.tsa_cert.public_bytes(serialization.Encoding.DER)
        cls.responder_der = cls.responder_cert.public_bytes(serialization.Encoding.DER)
        cls.snapshot = TrustPolicySnapshot(
            policy_id="tai05-ocsp-local", revision=1,
            effective_from=NOW-timedelta(days=180), effective_until=NOW+timedelta(days=180),
            trust_anchor_certificates_der=(cls.ca_der,),
        )

    @classmethod
    def _build_leaf(
        cls, key, common_name, eku, *, critical_eku, not_before=None, not_after=None,
        issuer_key=None, issuer_cert=None, include_ocsp_nocheck=True,
    ):
        issuer_key = issuer_key or cls.ca_key
        issuer_cert = issuer_cert or cls.ca_cert
        builder = (
            x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)]))
            .issuer_name(issuer_cert.subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(_naive(not_before or (NOW-timedelta(days=30))))
            .not_valid_after(_naive(not_after or (NOW+timedelta(days=30))))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
            .add_extension(_key_usage(), True)
            .add_extension(x509.ExtendedKeyUsage(list(eku)), critical_eku)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key()), False)
        )
        if ExtendedKeyUsageOID.OCSP_SIGNING in eku and include_ocsp_nocheck:
            builder = builder.add_extension(x509.OCSPNoCheck(), critical=False)
        return builder.sign(issuer_key, hashes.SHA256())

    @classmethod
    def _request(cls, *, nonce=NONCE, certificate=None, hash_algorithm=None):
        certificate = certificate or cls.tsa_cert
        builder = (
            ocsp.OCSPRequestBuilder()
            .add_certificate(certificate, cls.ca_cert, hash_algorithm or hashes.SHA256())
        )
        if nonce is not None:
            builder = builder.add_extension(x509.OCSPNonce(nonce), critical=False)
        return builder.build().public_bytes(serialization.Encoding.DER)

    @classmethod
    def _response(
        cls, *, status=ocsp.OCSPCertStatus.GOOD, nonce=NONCE, responder="delegate",
        certificate=None, this_update=None, next_update=_MISSING, revocation_time=None,
        revocation_reason=x509.ReasonFlags.cessation_of_operation, include_nonce=True,
        include_responder_cert=True, extra_extension=None, signature_key=None,
        responder_certificate=None, responder_signing_key=None,
    ):
        certificate = certificate or cls.tsa_cert
        this_update = this_update or (NOW-timedelta(hours=3))
        if next_update is _MISSING:
            next_update = NOW+timedelta(hours=3)
        signer_cert = (
            responder_certificate or cls.responder_cert
            if responder == "delegate" else cls.ca_cert
        )
        signer_key = (
            responder_signing_key or cls.responder_key
            if responder == "delegate" else cls.ca_key
        )
        builder = (
            ocsp.OCSPResponseBuilder()
            .add_response(
                cert=certificate, issuer=cls.ca_cert, algorithm=hashes.SHA256(),
                cert_status=status, this_update=this_update, next_update=next_update,
                revocation_time=revocation_time,
                revocation_reason=revocation_reason if status == ocsp.OCSPCertStatus.REVOKED else None,
            )
            .responder_id(ocsp.OCSPResponderEncoding.HASH, signer_cert)
        )
        if include_nonce and nonce is not None:
            builder = builder.add_extension(x509.OCSPNonce(nonce), critical=False)
        if extra_extension is not None:
            builder = builder.add_extension(extra_extension, critical=True)
        if responder == "delegate" and include_responder_cert:
            builder = builder.certificates([signer_cert])
        response = builder.sign(signature_key or signer_key, hashes.SHA256())
        return response.public_bytes(serialization.Encoding.DER)

    @classmethod
    def _verify(cls, request=None, response=None, *, metadata=None, tsa_der=None, issuer_der=None, snapshot=None):
        return verify_ocsp_evidence(
            metadata or TokenMetadata(),
            tsa_certificate_der=tsa_der or cls.tsa_der,
            issuer_certificate_der=issuer_der or cls.ca_der,
            request_der=request or cls._request(),
            response_der=response or cls._response(),
            trust_policy=snapshot or cls.snapshot,
        )

    def test_valid_delegated_responder_ocsp_good(self):
        request, response = self._request(), self._response()
        result = self._verify(request, response)
        self.assertEqual(result.status, CertificateStatus.GOOD)
        self.assertEqual(result.responder_kind, "delegated")
        self.assertEqual(result.responder_certificate_sha256, self.responder_cert.fingerprint(hashes.SHA256()).hex())
        self.assertEqual(result.request_sha256, hashlib.sha256(request).hexdigest())
        self.assertEqual(result.response_sha256, hashlib.sha256(response).hexdigest())

    def test_valid_issuer_signed_ocsp_good(self):
        result = self._verify(
            self._request(), self._response(responder="issuer", include_responder_cert=False)
        )
        self.assertEqual(result.status, CertificateStatus.GOOD)
        self.assertEqual(result.responder_kind, "issuer")

    def test_responder_id_name_encoding_is_supported(self):
        response = self._response(responder="issuer", include_responder_cert=False)
        parsed = ocsp.load_der_ocsp_response(response)
        builder = (
            ocsp.OCSPResponseBuilder()
            .add_response(
                cert=self.tsa_cert, issuer=self.ca_cert, algorithm=hashes.SHA256(),
                cert_status=ocsp.OCSPCertStatus.GOOD, this_update=NOW-timedelta(hours=3),
                next_update=NOW+timedelta(hours=3), revocation_time=None, revocation_reason=None,
            )
            .responder_id(ocsp.OCSPResponderEncoding.NAME, self.ca_cert)
            .add_extension(x509.OCSPNonce(NONCE), critical=False)
        )
        named = builder.sign(self.ca_key, hashes.SHA256()).public_bytes(serialization.Encoding.DER)
        self.assertEqual(self._verify(self._request(), named).responder_kind, "issuer")

    def test_wrong_request_certid_is_rejected(self):
        other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        other_tsa = self._build_leaf(
            other_key, "Other TSA", (ExtendedKeyUsageOID.TIME_STAMPING,), critical_eku=True
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "CertID"):
            self._verify(self._request(certificate=other_tsa), self._response())

    def test_request_nonce_is_required(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "request must contain"):
            self._verify(self._request(nonce=None), self._response())

    def test_response_nonce_is_required(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "response must contain"):
            self._verify(self._request(), self._response(include_nonce=False))

    def test_nonce_must_match_exactly(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "does not exactly match"):
            self._verify(self._request(), self._response(nonce=b"z"*32))

    def test_nonce_minimum_32_octets_is_enforced(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "32..128 octets"):
            self._verify(self._request(nonce=b"n"*31), self._response(nonce=b"n"*31))

    def test_nonce_maximum_128_octets_is_enforced(self):
        nonce = b"n"*129
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "32..128 octets"):
            self._verify(self._request(nonce=nonce), self._response(nonce=nonce))

    def test_sha1_certid_is_rejected(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "CertID"):
            self._verify(self._request(hash_algorithm=hashes.SHA1()), self._response())

    def test_non_successful_response_status_is_rejected(self):
        response = ocsp.OCSPResponseBuilder.build_unsuccessful(
            ocsp.OCSPResponseStatus.UNAUTHORIZED
        ).public_bytes(serialization.Encoding.DER)
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "not SUCCESSFUL"):
            self._verify(self._request(), response)

    def test_unknown_certificate_status_is_indeterminate(self):
        response = self._response(status=ocsp.OCSPCertStatus.UNKNOWN)
        self.assertEqual(self._verify(self._request(), response).status, CertificateStatus.INDETERMINATE)

    def test_revoked_before_interval_is_rejected_as_revoked(self):
        response = self._response(
            status=ocsp.OCSPCertStatus.REVOKED,
            revocation_time=GEN_TIME-timedelta(minutes=5),
            revocation_reason=x509.ReasonFlags.cessation_of_operation,
        )
        self.assertEqual(self._verify(self._request(), response).status, CertificateStatus.REVOKED)

    def test_revoked_inside_accuracy_interval_is_indeterminate(self):
        response = self._response(
            status=ocsp.OCSPCertStatus.REVOKED,
            revocation_time=GEN_TIME+timedelta(seconds=1),
            revocation_reason=x509.ReasonFlags.cessation_of_operation,
        )
        self.assertEqual(self._verify(self._request(), response).status, CertificateStatus.INDETERMINATE)

    def test_revoked_after_interval_is_historically_good_for_non_compromise_reason(self):
        response = self._response(
            status=ocsp.OCSPCertStatus.REVOKED,
            revocation_time=GEN_TIME+timedelta(minutes=10),
            revocation_reason=x509.ReasonFlags.cessation_of_operation,
        )
        self.assertEqual(self._verify(self._request(), response).status, CertificateStatus.GOOD)

    def test_key_compromise_after_interval_is_indeterminate_without_invalidity_date(self):
        response = self._response(
            status=ocsp.OCSPCertStatus.REVOKED,
            revocation_time=GEN_TIME+timedelta(minutes=10),
            revocation_reason=x509.ReasonFlags.key_compromise,
        )
        self.assertEqual(self._verify(self._request(), response).status, CertificateStatus.INDETERMINATE)

    def test_ocsp_this_update_must_cover_full_issue_interval(self):
        response = self._response(this_update=GEN_TIME-timedelta(seconds=1))
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "does not cover"):
            self._verify(self._request(), response)

    def test_ocsp_next_update_must_cover_full_issue_interval(self):
        response = self._response(next_update=GEN_TIME+timedelta(seconds=1))
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "does not cover"):
            self._verify(self._request(), response)

    def test_ocsp_next_update_is_required(self):
        response = self._response(next_update=None)
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "must contain nextUpdate"):
            self._verify(self._request(), response)

    def test_trust_snapshot_must_cover_token_interval_and_produced_at(self):
        short = TrustPolicySnapshot(
            policy_id="short-ocsp", revision=1,
            effective_from=GEN_TIME-timedelta(days=2),
            effective_until=GEN_TIME+timedelta(minutes=1),
            trust_anchor_certificates_der=(self.ca_der,),
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "does not cover the token interval and OCSP producedAt"):
            self._verify(self._request(), self._response(), snapshot=short)

    def test_unpinned_issuer_is_rejected(self):
        other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        other_ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Other CA")])
        other_ca = (
            x509.CertificateBuilder().subject_name(other_ca_name).issuer_name(other_ca_name)
            .public_key(other_key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(_naive(NOW-timedelta(days=365)))
            .not_valid_after(_naive(NOW+timedelta(days=365)))
            .add_extension(x509.BasicConstraints(ca=True, path_length=1), True)
            .add_extension(_key_usage(ca=True), True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(other_key.public_key()), False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(other_key.public_key()), False)
            .sign(other_key, hashes.SHA256())
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "not exactly one explicitly pinned"):
            self._verify(self._request(), self._response(), issuer_der=other_ca.public_bytes(serialization.Encoding.DER))

    def test_delegated_responder_requires_ocsp_signing_eku(self):
        wrong_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        no_eku = self._build_leaf(
            wrong_key, "Responder missing EKU", (ExtendedKeyUsageOID.SERVER_AUTH,), critical_eku=False
        )
        response = self._response(
            responder_certificate=no_eku,
            responder_signing_key=wrong_key,
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "lacks id-kp-OCSPSigning EKU"):
            self._verify(self._request(), response)

    def test_delegated_responder_certificate_must_cover_produced_at(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        expired = self._build_leaf(
            key, "Expired OCSP responder", (ExtendedKeyUsageOID.OCSP_SIGNING,),
            critical_eku=False, not_after=NOW-timedelta(seconds=1),
        )
        # Build a matching response with this explicit expired responder;
        # avoid changing shared class-level fixtures across test cases.
        response = self._response(
            responder_certificate=expired,
            responder_signing_key=key,
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "validity does not cover producedAt"):
            self._verify(self._request(), response)

    def test_delegated_responder_requires_ocsp_nocheck_without_separate_status_evidence(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        no_check = self._build_leaf(
            key, "Responder without no-check", (ExtendedKeyUsageOID.OCSP_SIGNING,),
            critical_eku=False, include_ocsp_nocheck=False,
        )
        response = self._response(
            responder_certificate=no_check,
            responder_signing_key=key,
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "must carry non-critical id-pkix-ocsp-nocheck"):
            self._verify(self._request(), response)

    def test_delegated_responder_certificate_must_be_embedded(self):
        response = self._response(include_responder_cert=False)
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "must be embedded exactly once"):
            self._verify(self._request(), response)

    def test_unknown_critical_response_extension_is_rejected(self):
        extra = x509.UnrecognizedExtension(x509.ObjectIdentifier("1.2.3.4.999"), b"\x05\x00")
        response = self._response(extra_extension=extra)
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "unsupported critical"):
            self._verify(self._request(), response)

    def test_ocsp_signature_tampering_is_rejected(self):
        response = bytearray(self._response(responder="issuer", include_responder_cert=False))
        response[-1] ^= 0x01
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "decoding failed|signature verification failed"):
            self._verify(self._request(), bytes(response))

    def test_response_certid_must_match_original_request(self):
        # A response for a second TSA certificate cannot be substituted, even
        # when the request is valid and nonce is copied exactly.
        other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        other_tsa = self._build_leaf(
            other_key, "Other TSA certificate", (ExtendedKeyUsageOID.TIME_STAMPING,), critical_eku=True
        )
        response = self._response(certificate=other_tsa)
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "SingleResponse CertID"):
            self._verify(self._request(), response)


if __name__ == "__main__":
    unittest.main()
