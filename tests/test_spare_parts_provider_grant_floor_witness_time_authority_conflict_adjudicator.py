from __future__ import annotations

import unittest
from dataclasses import dataclass, replace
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
    TimeInterval,
    TrustPolicySnapshot,
    verify_direct_complete_crl,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_ocsp_verifier import verify_ocsp_evidence
from scripts.spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle import (
    build_revocation_evidence_bundle,
    verify_revocation_evidence_bundle,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_conflict_adjudicator import (
    RevocationDecision,
    RevocationDecisionReason,
    adjudicate_crl_ocsp_evidence,
)

UTC = timezone.utc
NOW = datetime.now(UTC).replace(microsecond=0)
GEN_TIME = NOW - timedelta(minutes=5)
ACCURACY = Decimal("2")
NONCE = bytes(range(32))


@dataclass(frozen=True)
class TokenMetadata:
    gen_time: datetime = GEN_TIME
    accuracy_upper_bound_seconds: Decimal = ACCURACY


class CRLOCSPConflictAdjudicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI05 Conflict Fixture CA")])
        cls.ca_cert = (
            x509.CertificateBuilder()
            .subject_name(cls.ca_name)
            .issuer_name(cls.ca_name)
            .public_key(cls.ca_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before((NOW - timedelta(days=365)).replace(tzinfo=None))
            .not_valid_after((NOW + timedelta(days=365)).replace(tzinfo=None))
            .add_extension(x509.BasicConstraints(ca=True, path_length=1), critical=True)
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=False,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=True,
                    crl_sign=True,
                    encipher_only=False,
                    decipher_only=False,
                ),
                critical=True,
            )
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cls.ca_key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(cls.ca_key.public_key()), critical=False)
            .sign(cls.ca_key, hashes.SHA256())
        )
        cls.tsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.tsa_cert = (
            x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI05 Conflict Fixture TSA")]))
            .issuer_name(cls.ca_cert.subject)
            .public_key(cls.tsa_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before((NOW - timedelta(days=30)).replace(tzinfo=None))
            .not_valid_after((NOW + timedelta(days=30)).replace(tzinfo=None))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=False,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=False,
                    crl_sign=False,
                    encipher_only=False,
                    decipher_only=False,
                ),
                critical=True,
            )
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.TIME_STAMPING]), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cls.tsa_key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(cls.ca_key.public_key()), critical=False)
            .sign(cls.ca_key, hashes.SHA256())
        )
        cls.ca_der = cls.ca_cert.public_bytes(serialization.Encoding.DER)
        cls.tsa_der = cls.tsa_cert.public_bytes(serialization.Encoding.DER)
        cls.policy = TrustPolicySnapshot(
            policy_id="tai05-conflict-fixture",
            revision=3,
            effective_from=NOW - timedelta(days=2),
            effective_until=NOW + timedelta(days=2),
            trust_anchor_certificates_der=(cls.ca_der,),
            allowed_signature_hashes=("sha256", "sha384", "sha512"),
            max_crl_bytes=4 * 1024 * 1024,
        )
        cls.token_metadata = TokenMetadata()

    def _crl_der(self, revoked_at=None, reason=x509.ReasonFlags.cessation_of_operation):
        builder = (
            x509.CertificateRevocationListBuilder()
            .issuer_name(self.ca_cert.subject)
            .last_update((GEN_TIME - timedelta(hours=1)).replace(tzinfo=None))
            .next_update((GEN_TIME + timedelta(hours=1)).replace(tzinfo=None))
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(self.ca_key.public_key()),
                critical=False,
            )
            .add_extension(x509.CRLNumber(31), critical=False)
        )
        if revoked_at is not None:
            entry = (
                x509.RevokedCertificateBuilder()
                .serial_number(self.tsa_cert.serial_number)
                .revocation_date(revoked_at.astimezone(UTC).replace(tzinfo=None))
                .add_extension(x509.CRLReason(reason), critical=False)
                .build()
            )
            builder = builder.add_revoked_certificate(entry)
        return builder.sign(self.ca_key, hashes.SHA256()).public_bytes(serialization.Encoding.DER)

    def _ocsp_request_der(self):
        request = (
            ocsp.OCSPRequestBuilder()
            .add_certificate(self.tsa_cert, self.ca_cert, hashes.SHA256())
            .add_extension(x509.OCSPNonce(NONCE), critical=False)
            .build()
        )
        return request.public_bytes(serialization.Encoding.DER)

    def _ocsp_response_der(
        self,
        status=ocsp.OCSPCertStatus.GOOD,
        *,
        revoked_at=None,
        reason=x509.ReasonFlags.cessation_of_operation,
    ):
        this_update = GEN_TIME - timedelta(hours=1)
        next_update = GEN_TIME + timedelta(hours=1)
        response = (
            ocsp.OCSPResponseBuilder()
            .add_response(
                cert=self.tsa_cert,
                issuer=self.ca_cert,
                algorithm=hashes.SHA256(),
                cert_status=status,
                this_update=this_update,
                next_update=next_update,
                revocation_time=revoked_at.astimezone(UTC).replace(tzinfo=None) if revoked_at else None,
                revocation_reason=reason if status == ocsp.OCSPCertStatus.REVOKED else None,
            )
            .responder_id(ocsp.OCSPResponderEncoding.HASH, self.ca_cert)
            .add_extension(x509.OCSPNonce(NONCE), critical=False)
            .sign(self.ca_key, hashes.SHA256())
        )
        return response.public_bytes(serialization.Encoding.DER)

    def _verified_inputs(
        self,
        *,
        crl_revoked_at=None,
        ocsp_status=ocsp.OCSPCertStatus.GOOD,
        ocsp_revoked_at=None,
        crl_reason=x509.ReasonFlags.cessation_of_operation,
        ocsp_reason=x509.ReasonFlags.cessation_of_operation,
        include_ocsp_bundle=True,
    ):
        crl_der = self._crl_der(crl_revoked_at, crl_reason)
        request_der = self._ocsp_request_der()
        response_der = self._ocsp_response_der(
            ocsp_status, revoked_at=ocsp_revoked_at, reason=ocsp_reason
        )
        crl_result = verify_direct_complete_crl(
            self.token_metadata,
            tsa_certificate_der=self.tsa_der,
            issuer_certificate_der=self.ca_der,
            crl_der=crl_der,
            trust_policy=self.policy,
        )
        ocsp_result = verify_ocsp_evidence(
            self.token_metadata,
            tsa_certificate_der=self.tsa_der,
            issuer_certificate_der=self.ca_der,
            request_der=request_der,
            response_der=response_der,
            trust_policy=self.policy,
        )
        bundle = build_revocation_evidence_bundle(
            bundle_id="tai05-rev028-local-fixture",
            timestamp_request_der=b"original-rfc3161-request-der",
            timestamp_token_der=b"original-rfc3161-token-cms",
            tsa_certificate_der=self.tsa_der,
            issuer_certificate_der=self.ca_der,
            trust_policy=self.policy,
            crl_der=crl_der,
            ocsp_request_der=request_der if include_ocsp_bundle else None,
            ocsp_response_der=response_der if include_ocsp_bundle else None,
        )
        readback = {artifact.name: artifact.raw_bytes for artifact in bundle.artifacts}
        bundle_result = verify_revocation_evidence_bundle(
            bundle, readback_artifacts=readback, trust_policy=self.policy
        )
        return crl_result, ocsp_result, bundle_result, crl_der, request_der, response_der

    def _adjudicate(self, **kwargs):
        crl_result, ocsp_result, bundle_result, *_ = self._verified_inputs(**kwargs)
        return adjudicate_crl_ocsp_evidence(
            crl_result, ocsp_result, bundle_verification=bundle_result
        )

    def test_both_good_returns_good(self):
        result = self._adjudicate()
        self.assertEqual(result.decision, RevocationDecision.GOOD)
        self.assertEqual(result.reason, RevocationDecisionReason.BOTH_SOURCES_GOOD)
        self.assertFalse(result.binding_mismatches)

    def test_crl_revoked_ocsp_good_requires_quarantine(self):
        result = self._adjudicate(crl_revoked_at=GEN_TIME - timedelta(minutes=1))
        self.assertEqual(result.decision, RevocationDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.reason, RevocationDecisionReason.CRL_OCSP_STATUS_CONFLICT)

    def test_crl_good_ocsp_revoked_requires_quarantine(self):
        result = self._adjudicate(ocsp_status=ocsp.OCSPCertStatus.REVOKED,
                                  ocsp_revoked_at=GEN_TIME - timedelta(minutes=1))
        self.assertEqual(result.decision, RevocationDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.reason, RevocationDecisionReason.CRL_OCSP_STATUS_CONFLICT)

    def test_both_revoked_with_matching_metadata_returns_revoked(self):
        when = GEN_TIME - timedelta(minutes=1)
        result = self._adjudicate(crl_revoked_at=when,
                                  ocsp_status=ocsp.OCSPCertStatus.REVOKED,
                                  ocsp_revoked_at=when)
        self.assertEqual(result.decision, RevocationDecision.REVOKED)
        self.assertEqual(result.reason, RevocationDecisionReason.BOTH_SOURCES_REVOKED)

    def test_both_revoked_with_different_times_requires_quarantine(self):
        result = self._adjudicate(
            crl_revoked_at=GEN_TIME - timedelta(minutes=1),
            ocsp_status=ocsp.OCSPCertStatus.REVOKED,
            ocsp_revoked_at=GEN_TIME - timedelta(minutes=2),
        )
        self.assertEqual(result.decision, RevocationDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.reason, RevocationDecisionReason.REVOKED_METADATA_CONFLICT)

    def test_both_revoked_with_different_reasons_requires_quarantine(self):
        when = GEN_TIME - timedelta(minutes=1)
        result = self._adjudicate(
            crl_revoked_at=when,
            ocsp_status=ocsp.OCSPCertStatus.REVOKED,
            ocsp_revoked_at=when,
            crl_reason=x509.ReasonFlags.cessation_of_operation,
            ocsp_reason=x509.ReasonFlags.key_compromise,
        )
        self.assertEqual(result.decision, RevocationDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.reason, RevocationDecisionReason.REVOKED_METADATA_CONFLICT)

    def test_crl_indeterminate_requires_quarantine_even_when_ocsp_good(self):
        result = self._adjudicate(crl_revoked_at=GEN_TIME + timedelta(seconds=1))
        self.assertEqual(result.crl_status, CertificateStatus.INDETERMINATE)
        self.assertEqual(result.decision, RevocationDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.reason, RevocationDecisionReason.CRL_INDETERMINATE)

    def test_ocsp_unknown_requires_quarantine_even_when_crl_good(self):
        result = self._adjudicate(ocsp_status=ocsp.OCSPCertStatus.UNKNOWN)
        self.assertEqual(result.ocsp_status, CertificateStatus.INDETERMINATE)
        self.assertEqual(result.decision, RevocationDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.reason, RevocationDecisionReason.OCSP_INDETERMINATE)

    def test_interval_mismatch_requires_quarantine(self):
        crl_result, ocsp_result, bundle_result, *_ = self._verified_inputs()
        shifted = TimeInterval(
            ocsp_result.interval.lower + timedelta(seconds=1),
            ocsp_result.interval.upper + timedelta(seconds=1),
        )
        result = adjudicate_crl_ocsp_evidence(
            crl_result, replace(ocsp_result, interval=shifted),
            bundle_verification=bundle_result,
        )
        self.assertEqual(result.decision, RevocationDecision.QUARANTINE_REQUIRED)
        self.assertIn("token_issue_interval", result.binding_mismatches)

    def test_trust_policy_mismatch_requires_quarantine(self):
        crl_result, ocsp_result, bundle_result, *_ = self._verified_inputs()
        result = adjudicate_crl_ocsp_evidence(
            crl_result,
            replace(ocsp_result, trust_policy_revision=ocsp_result.trust_policy_revision + 1),
            bundle_verification=bundle_result,
        )
        self.assertEqual(result.decision, RevocationDecision.QUARANTINE_REQUIRED)
        self.assertIn("trust_policy_snapshot", result.binding_mismatches)

    def test_unverified_readback_requires_quarantine(self):
        crl_result, ocsp_result, bundle_result, *_ = self._verified_inputs()
        result = adjudicate_crl_ocsp_evidence(
            crl_result, ocsp_result,
            bundle_verification=replace(bundle_result, readback_verified=False),
        )
        self.assertEqual(result.decision, RevocationDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.reason, RevocationDecisionReason.BUNDLE_NOT_READBACK_VERIFIED)

    def test_bundle_missing_ocsp_original_bytes_requires_quarantine(self):
        crl_result, ocsp_result, bundle_result, *_ = self._verified_inputs(include_ocsp_bundle=False)
        result = adjudicate_crl_ocsp_evidence(
            crl_result, ocsp_result, bundle_verification=bundle_result
        )
        self.assertEqual(result.decision, RevocationDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.reason, RevocationDecisionReason.BUNDLE_ARTIFACT_SET_INCOMPLETE)

    def test_bundle_with_wrong_ocsp_digest_requires_quarantine(self):
        crl_result, ocsp_result, bundle_result, *_ = self._verified_inputs()
        changed_artifacts = tuple(
            (name, "0" * 64) if name == "ocsp_response.der" else (name, digest)
            for name, digest in bundle_result.artifact_sha256
        )
        changed_bundle = replace(bundle_result, artifact_sha256=changed_artifacts)
        result = adjudicate_crl_ocsp_evidence(
            crl_result, ocsp_result, bundle_verification=changed_bundle
        )
        self.assertEqual(result.decision, RevocationDecision.QUARANTINE_REQUIRED)
        self.assertIn("bundle_artifact:ocsp_response.der", result.binding_mismatches)

    def test_wrong_input_types_are_rejected(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "CRLVerificationResult"):
            adjudicate_crl_ocsp_evidence(
                object(), object(), bundle_verification=object()
            )

    def test_decision_includes_bundle_and_source_digests(self):
        crl_result, ocsp_result, bundle_result, *_ = self._verified_inputs()
        result = adjudicate_crl_ocsp_evidence(
            crl_result, ocsp_result, bundle_verification=bundle_result
        )
        self.assertEqual(result.bundle_digest, bundle_result.bundle_digest)
        self.assertEqual(result.crl_sha256, crl_result.crl_sha256)
        self.assertEqual(result.ocsp_request_sha256, ocsp_result.request_sha256)
        self.assertEqual(result.ocsp_response_sha256, ocsp_result.response_sha256)
        self.assertTrue(result.local_only)


if __name__ == "__main__":
    unittest.main()
