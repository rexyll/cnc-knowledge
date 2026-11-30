from __future__ import annotations

import hashlib
import unittest
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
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
    adjudicate_crl_ocsp_evidence,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_root_compromise_replay import (
    IncidentAuthoritySnapshot,
    RootKeyCompromiseEvent,
    RootCompromiseImpact,
    RootCompromiseImpactDecision,
    RootCompromiseReason,
    evaluate_root_key_compromise_impact,
    public_key_spki_sha256,
    root_key_compromise_event_signing_bytes,
    verify_root_key_compromise_event,
)

UTC = timezone.utc
NOW = datetime.now(UTC).replace(microsecond=0)
GEN_TIME = NOW - timedelta(minutes=10)
ACCURACY = Decimal("2")
NONCE = bytes(range(32))


@dataclass(frozen=True)
class TokenMetadata:
    gen_time: datetime = GEN_TIME
    accuracy_upper_bound_seconds: Decimal = ACCURACY


def _naive(value):
    return value.astimezone(UTC).replace(tzinfo=None)


def _key_usage(*, ca=False, digital_signature=True, crl_sign=False):
    return x509.KeyUsage(
        digital_signature=digital_signature,
        content_commitment=False,
        key_encipherment=False,
        data_encipherment=False,
        key_agreement=False,
        key_cert_sign=ca,
        crl_sign=crl_sign,
        encipher_only=False,
        decipher_only=False,
    )


class RootKeyCompromiseReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.root_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI05 Replay Root")])
        cls.root_cert = (
            x509.CertificateBuilder()
            .subject_name(cls.root_name)
            .issuer_name(cls.root_name)
            .public_key(cls.root_key.public_key())
            .serial_number(10001)
            .not_valid_before(_naive(NOW - timedelta(days=365)))
            .not_valid_after(_naive(NOW + timedelta(days=365)))
            .add_extension(x509.BasicConstraints(ca=True, path_length=1), critical=True)
            .add_extension(_key_usage(ca=True, crl_sign=True), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cls.root_key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(cls.root_key.public_key()), critical=False)
            .sign(cls.root_key, hashes.SHA256())
        )
        cls.tsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.tsa_cert = (
            x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI05 Replay TSA")]))
            .issuer_name(cls.root_cert.subject)
            .public_key(cls.tsa_key.public_key())
            .serial_number(10002)
            .not_valid_before(_naive(NOW - timedelta(days=30)))
            .not_valid_after(_naive(NOW + timedelta(days=30)))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(_key_usage(), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.TIME_STAMPING]), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cls.tsa_key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(cls.root_key.public_key()), critical=False)
            .sign(cls.root_key, hashes.SHA256())
        )
        cls.root_der = cls.root_cert.public_bytes(serialization.Encoding.DER)
        cls.tsa_der = cls.tsa_cert.public_bytes(serialization.Encoding.DER)
        cls.policy = TrustPolicySnapshot(
            policy_id="tai05-root-replay-policy",
            revision=11,
            effective_from=NOW - timedelta(days=90),
            effective_until=NOW + timedelta(days=90),
            trust_anchor_certificates_der=(cls.root_der,),
            allowed_signature_hashes=("sha256", "sha384", "sha512"),
            max_crl_bytes=4 * 1024 * 1024,
        )

        cls.authority_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.authority_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Independent Incident Authority")])
        cls.authority_cert = (
            x509.CertificateBuilder()
            .subject_name(cls.authority_name)
            .issuer_name(cls.authority_name)
            .public_key(cls.authority_key.public_key())
            .serial_number(20001)
            .not_valid_before(_naive(NOW - timedelta(days=30)))
            .not_valid_after(_naive(NOW + timedelta(days=30)))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(_key_usage(ca=True, digital_signature=True), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cls.authority_key.public_key()), critical=False)
            .sign(cls.authority_key, hashes.SHA256())
        )
        cls.authority_der = cls.authority_cert.public_bytes(serialization.Encoding.DER)
        cls.authority_snapshot = IncidentAuthoritySnapshot(
            authority_id="independent-incident-authority",
            revision=4,
            effective_from=NOW - timedelta(days=2),
            effective_until=NOW + timedelta(days=2),
            signing_certificate_der=cls.authority_der,
        )

    def setUp(self):
        self.token = TokenMetadata()

    def _crl_der(self):
        builder = (
            x509.CertificateRevocationListBuilder()
            .issuer_name(self.root_cert.subject)
            .last_update(_naive(GEN_TIME - timedelta(hours=1)))
            .next_update(_naive(GEN_TIME + timedelta(hours=1)))
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(self.root_key.public_key()), critical=False)
            .add_extension(x509.CRLNumber(51), critical=False)
        )
        return builder.sign(self.root_key, hashes.SHA256()).public_bytes(serialization.Encoding.DER)

    def _ocsp_request(self):
        return (
            ocsp.OCSPRequestBuilder()
            .add_certificate(self.tsa_cert, self.root_cert, hashes.SHA256())
            .add_extension(x509.OCSPNonce(NONCE), critical=False)
            .build()
            .public_bytes(serialization.Encoding.DER)
        )

    def _ocsp_response(self):
        response = (
            ocsp.OCSPResponseBuilder()
            .add_response(
                cert=self.tsa_cert,
                issuer=self.root_cert,
                algorithm=hashes.SHA256(),
                cert_status=ocsp.OCSPCertStatus.GOOD,
                this_update=GEN_TIME - timedelta(hours=1),
                next_update=GEN_TIME + timedelta(hours=1),
                revocation_time=None,
                revocation_reason=None,
            )
            .responder_id(ocsp.OCSPResponderEncoding.HASH, self.root_cert)
            .add_extension(x509.OCSPNonce(NONCE), critical=False)
            .sign(self.root_key, hashes.SHA256())
        )
        return response.public_bytes(serialization.Encoding.DER)

    def _evidence(self, *, token=None):
        token = token or self.token
        crl_der = self._crl_der()
        request_der = self._ocsp_request()
        response_der = self._ocsp_response()
        crl_result = verify_direct_complete_crl(
            token,
            tsa_certificate_der=self.tsa_der,
            issuer_certificate_der=self.root_der,
            crl_der=crl_der,
            trust_policy=self.policy,
        )
        ocsp_result = verify_ocsp_evidence(
            token,
            tsa_certificate_der=self.tsa_der,
            issuer_certificate_der=self.root_der,
            request_der=request_der,
            response_der=response_der,
            trust_policy=self.policy,
        )
        bundle = build_revocation_evidence_bundle(
            bundle_id="tai05-root-compromise-replay-bundle",
            timestamp_request_der=b"original-rfc3161-request",
            timestamp_token_der=b"original-rfc3161-cms-token",
            tsa_certificate_der=self.tsa_der,
            issuer_certificate_der=self.root_der,
            trust_policy=self.policy,
            crl_der=crl_der,
            ocsp_request_der=request_der,
            ocsp_response_der=response_der,
        )
        readback = {item.name: item.raw_bytes for item in bundle.artifacts}
        bundle_result = verify_revocation_evidence_bundle(
            bundle, readback_artifacts=readback, trust_policy=self.policy
        )
        adjudication = adjudicate_crl_ocsp_evidence(
            crl_result, ocsp_result, bundle_verification=bundle_result
        )
        return adjudication, bundle_result

    def _event(self, *, suspected=None, confirmed=None, affected_key=None,
               authority_snapshot=None, signing_key=None, recorded_at=None,
               source=b"synthetic independently attested incident evidence"):
        authority_snapshot = authority_snapshot or self.authority_snapshot
        signing_key = signing_key or self.authority_key
        suspected = suspected or (GEN_TIME + timedelta(minutes=1))
        confirmed = confirmed or (GEN_TIME + timedelta(minutes=2))
        recorded_at = recorded_at or NOW
        placeholder = RootKeyCompromiseEvent(
            event_id="root-compromise-incident-2026-001",
            affected_key_spki_sha256=affected_key or public_key_spki_sha256(self.root_der),
            suspected_compromise_from=suspected,
            confirmed_compromise_by=confirmed,
            recorded_at=recorded_at,
            authority_id=authority_snapshot.authority_id,
            authority_revision=authority_snapshot.revision,
            authority_snapshot_digest=authority_snapshot.snapshot_digest,
            source_evidence_bytes=source,
            reason="Independent incident authority confirms the Root private key compromise window",
            signature_algorithm="rsa-pkcs1v15-sha256",
            signature=b"placeholder-signature",
        )
        signature = signing_key.sign(
            root_key_compromise_event_signing_bytes(placeholder),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return replace(placeholder, signature=signature)

    def _verify_event(self, **kwargs):
        return verify_root_key_compromise_event(
            self._event(**kwargs),
            authority_snapshot=kwargs.get("authority_snapshot") or self.authority_snapshot,
        )

    def _replay(self, *, event=None, token=None, adjudication=None, bundle=None):
        adjudication, bundle = (
            self._evidence(token=token) if adjudication is None or bundle is None
            else (adjudication, bundle)
        )
        event = event or self._event()
        return evaluate_root_key_compromise_impact(
            event,
            authority_snapshot=self.authority_snapshot,
            trust_policy=self.policy,
            adjudication=adjudication,
            bundle_verification=bundle,
        )

    def test_independent_authority_signature_verifies(self):
        verified = verify_root_key_compromise_event(self._event(), authority_snapshot=self.authority_snapshot)
        self.assertEqual(verified.event_id, "root-compromise-incident-2026-001")
        self.assertEqual(verified.affected_key_spki_sha256, public_key_spki_sha256(self.root_der))
        self.assertEqual(verified.source_evidence_sha256, hashlib.sha256(
            b"synthetic independently attested incident evidence"
        ).hexdigest())

    def test_event_signature_tampering_is_rejected(self):
        event = self._event()
        bad = replace(event, signature=event.signature[:-1] + bytes([event.signature[-1] ^ 1]))
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "signature verification failed"):
            verify_root_key_compromise_event(bad, authority_snapshot=self.authority_snapshot)

    def test_original_incident_evidence_tampering_is_rejected(self):
        event = self._event()
        bad = replace(event, source_evidence_bytes=event.source_evidence_bytes + b"changed")
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "signature verification failed"):
            verify_root_key_compromise_event(bad, authority_snapshot=self.authority_snapshot)

    def test_wrong_incident_authority_revision_is_rejected(self):
        event = self._event()
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "id/revision/snapshot digest mismatch"):
            verify_root_key_compromise_event(
                replace(event, authority_revision=event.authority_revision + 1),
                authority_snapshot=self.authority_snapshot,
            )

    def test_reversed_compromise_window_is_rejected(self):
        event = self._event(
            suspected=GEN_TIME + timedelta(minutes=3),
            confirmed=GEN_TIME + timedelta(minutes=2),
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "lower bound must not exceed"):
            verify_root_key_compromise_event(event, authority_snapshot=self.authority_snapshot)

    def test_recorded_at_must_not_precede_confirmed_bound(self):
        event = self._event(
            suspected=NOW - timedelta(minutes=5),
            confirmed=NOW - timedelta(minutes=4),
            recorded_at=NOW - timedelta(minutes=6),
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "must not precede"):
            verify_root_key_compromise_event(event, authority_snapshot=self.authority_snapshot)

    def test_authority_snapshot_must_cover_recorded_at(self):
        narrow = IncidentAuthoritySnapshot(
            authority_id="independent-incident-authority",
            revision=4,
            effective_from=NOW - timedelta(days=2),
            effective_until=NOW - timedelta(minutes=1),
            signing_certificate_der=self.authority_der,
        )
        event = self._event(authority_snapshot=narrow)
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "does not cover"):
            verify_root_key_compromise_event(event, authority_snapshot=narrow)

    def test_incident_authority_must_not_reuse_affected_root_key(self):
        snapshot = IncidentAuthoritySnapshot(
            authority_id="root-as-own-incident-authority",
            revision=1,
            effective_from=NOW - timedelta(days=2),
            effective_until=NOW + timedelta(days=2),
            signing_certificate_der=self.root_der,
        )
        event = self._event(
            authority_snapshot=snapshot,
            signing_key=self.root_key,
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "must be independent"):
            verify_root_key_compromise_event(event, authority_snapshot=snapshot)

    def test_historical_token_strictly_before_suspected_time_is_not_affected(self):
        result = self._replay()
        self.assertEqual(result.decision, RootCompromiseImpactDecision.NO_CHANGE)
        self.assertEqual(result.impact, RootCompromiseImpact.NOT_AFFECTED)
        self.assertEqual(result.reason, RootCompromiseReason.TOKEN_BEFORE_SUSPECTED_COMPROMISE)

    def test_token_interval_overlapping_compromise_window_requires_quarantine(self):
        event = self._event(
            suspected=GEN_TIME - timedelta(seconds=1),
            confirmed=GEN_TIME + timedelta(minutes=1),
        )
        result = self._replay(event=event)
        self.assertEqual(result.decision, RootCompromiseImpactDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.impact, RootCompromiseImpact.POSSIBLY_AFFECTED)
        self.assertEqual(result.reason, RootCompromiseReason.TOKEN_OVERLAPS_COMPROMISE_WINDOW)

    def test_token_after_confirmed_compromise_requires_quarantine(self):
        event = self._event(
            suspected=GEN_TIME - timedelta(minutes=3),
            confirmed=GEN_TIME - timedelta(minutes=2),
        )
        result = self._replay(event=event)
        self.assertEqual(result.decision, RootCompromiseImpactDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.impact, RootCompromiseImpact.DEFINITELY_AFFECTED)
        self.assertEqual(result.reason, RootCompromiseReason.TOKEN_AFTER_CONFIRMED_COMPROMISE)

    def test_unrelated_root_key_event_does_not_change_prior_result(self):
        other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        other_spki = hashlib.sha256(
            other_key.public_key().public_bytes(
                serialization.Encoding.DER,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        ).hexdigest()
        event = self._event(affected_key=other_spki)
        result = self._replay(event=event)
        self.assertEqual(result.decision, RootCompromiseImpactDecision.NO_CHANGE)
        self.assertEqual(result.reason, RootCompromiseReason.EVENT_KEY_NOT_ISSUER_TRUST_ANCHOR)

    def test_unreadback_bundle_requires_quarantine(self):
        adjudication, bundle = self._evidence()
        event = self._event(suspected=GEN_TIME - timedelta(seconds=1))
        result = self._replay(
            event=event,
            adjudication=adjudication,
            bundle=replace(bundle, readback_verified=False),
        )
        self.assertEqual(result.decision, RootCompromiseImpactDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.impact, RootCompromiseImpact.EVIDENCE_INCOMPLETE)
        self.assertEqual(result.reason, RootCompromiseReason.BUNDLE_NOT_READBACK_VERIFIED)

    def test_bundle_with_wrong_issuer_digest_requires_quarantine(self):
        adjudication, bundle = self._evidence()
        changed = tuple(
            (name, "0" * 64) if name == "issuer_certificate.der" else (name, digest)
            for name, digest in bundle.artifact_sha256
        )
        result = self._replay(
            event=self._event(),
            adjudication=adjudication,
            bundle=replace(bundle, artifact_sha256=changed),
        )
        self.assertEqual(result.decision, RootCompromiseImpactDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.reason, RootCompromiseReason.EVIDENCE_CONTEXT_MISMATCH)

    def test_policy_snapshot_mismatch_requires_quarantine(self):
        adjudication, bundle = self._evidence()
        result = self._replay(
            event=self._event(),
            adjudication=replace(adjudication, trust_policy_revision=adjudication.trust_policy_revision + 1),
            bundle=bundle,
        )
        self.assertEqual(result.decision, RootCompromiseImpactDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.reason, RootCompromiseReason.EVIDENCE_CONTEXT_MISMATCH)

    def test_prior_quarantined_decision_remains_quarantined(self):
        adjudication, bundle = self._evidence()
        result = self._replay(
            event=self._event(),
            adjudication=replace(adjudication, decision=RevocationDecision.QUARANTINE_REQUIRED),
            bundle=bundle,
        )
        self.assertEqual(result.decision, RootCompromiseImpactDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.reason, RootCompromiseReason.PRIOR_DECISION_QUARANTINED)

    def test_result_retains_event_and_bundle_digests(self):
        adjudication, bundle = self._evidence()
        event = self._event()
        verified = verify_root_key_compromise_event(event, authority_snapshot=self.authority_snapshot)
        result = self._replay(event=event, adjudication=adjudication, bundle=bundle)
        self.assertEqual(result.event_digest, verified.event_digest)
        self.assertEqual(result.evidence_bundle_digest, bundle.bundle_digest)
        self.assertEqual(result.source_evidence_sha256, verified.source_evidence_sha256)
        self.assertTrue(result.local_only)


if __name__ == "__main__":
    unittest.main()
