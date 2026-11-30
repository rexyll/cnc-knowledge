from __future__ import annotations

import base64
import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import rfc8785
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history import (
    PolicyHistoryAuthoritySnapshot,
    TrustPolicyHistoryAnchorCheckpoint,
    TrustPolicySnapshotHistoryRecord,
    trust_policy_history_anchor_signing_bytes,
    trust_policy_snapshot_record_signing_bytes,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness import (
    InMemoryPolicyHistoryCheckpointWitness,
    PolicyHistoryWitnessError,
    _make_record,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness_receipt import (
    InProcessSignedPolicyHistoryWitnessService,
    PolicyHistoryWitnessReceiptError,
    PolicyHistoryWitnessServiceResponse,
    PolicyHistoryWitnessServiceTrust,
    new_policy_history_witness_challenge_nonce,
    policy_history_witness_service_request_digest,
    verify_policy_history_witness_service_response,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_revocation import TrustPolicySnapshot
from scripts.spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle import _policy_snapshot_bytes

UTC = timezone.utc
NOW = datetime.now(UTC).replace(microsecond=0)
POLICY_ID = "tai08-policy-history"
WITNESS_ID = "tai08-monotonicity-witness"


def _usage(*, ca: bool) -> x509.KeyUsage:
    return x509.KeyUsage(
        digital_signature=True, content_commitment=False, key_encipherment=False,
        data_encipherment=False, key_agreement=False, key_cert_sign=ca, crl_sign=ca,
        encipher_only=False, decipher_only=False,
    )


class PolicyHistoryWitnessSignedReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        root_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI08 Trust Policy Root")])
        cls.root_cert = (
            x509.CertificateBuilder().subject_name(root_name).issuer_name(root_name)
            .public_key(cls.root_key.public_key()).serial_number(42001)
            .not_valid_before((NOW - timedelta(days=365)).replace(tzinfo=None))
            .not_valid_after((NOW + timedelta(days=365)).replace(tzinfo=None))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(_usage(ca=True), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cls.root_key.public_key()), critical=False)
            .sign(cls.root_key, hashes.SHA256())
        )
        cls.root_der = cls.root_cert.public_bytes(serialization.Encoding.DER)
        cls.authority_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        authority_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI08 Policy History Authority")])
        cls.authority_cert = (
            x509.CertificateBuilder().subject_name(authority_name).issuer_name(authority_name)
            .public_key(cls.authority_key.public_key()).serial_number(42002)
            .not_valid_before((NOW - timedelta(days=30)).replace(tzinfo=None))
            .not_valid_after((NOW + timedelta(days=30)).replace(tzinfo=None))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(_usage(ca=True), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cls.authority_key.public_key()), critical=False)
            .sign(cls.authority_key, hashes.SHA256())
        )
        cls.authority_der = cls.authority_cert.public_bytes(serialization.Encoding.DER)
        cls.authority = PolicyHistoryAuthoritySnapshot(
            authority_id="tai08-policy-history-authority", revision=1,
            effective_from=NOW - timedelta(days=20), effective_until=NOW + timedelta(days=20),
            signing_certificate_der=cls.authority_der,
        )

    def setUp(self) -> None:
        self.witness = InMemoryPolicyHistoryCheckpointWitness(WITNESS_ID)
        self.service_signing_key = Ed25519PrivateKey.generate()
        self.service = InProcessSignedPolicyHistoryWitnessService(
            self.witness, service_epoch=3, key_id="tai08-service-key-1",
            signing_key=self.service_signing_key,
        )
        self.trust = self.service.trust_snapshot(trust_revision=4)

    def _policy(self, revision: int) -> TrustPolicySnapshot:
        return TrustPolicySnapshot(
            policy_id=POLICY_ID, revision=revision,
            effective_from=NOW - timedelta(days=60), effective_until=NOW + timedelta(days=60),
            trust_anchor_certificates_der=(self.root_der,),
            allowed_signature_hashes=("sha256", "sha384", "sha512"),
            max_crl_bytes=4 * 1024 * 1024,
        )

    def _history_record(self, revision: int, previous_digest: str | None = None) -> TrustPolicySnapshotHistoryRecord:
        raw = _policy_snapshot_bytes(self._policy(revision))
        placeholder = TrustPolicySnapshotHistoryRecord(
            policy_id=POLICY_ID, revision=revision, snapshot_bytes=raw,
            snapshot_sha256=hashlib.sha256(raw).hexdigest(), previous_record_digest=previous_digest,
            recorded_at=NOW + timedelta(seconds=revision), authority_id=self.authority.authority_id,
            authority_revision=self.authority.revision,
            authority_snapshot_digest=self.authority.snapshot_digest,
            signature_algorithm="rsa-pkcs1v15-sha256", signature=b"placeholder",
        )
        signature = self.authority_key.sign(
            trust_policy_snapshot_record_signing_bytes(placeholder), padding.PKCS1v15(), hashes.SHA256(),
        )
        return replace(placeholder, signature=signature)

    def _checkpoint(self, records: tuple[TrustPolicySnapshotHistoryRecord, ...]) -> TrustPolicyHistoryAnchorCheckpoint:
        head = records[-1]
        placeholder = TrustPolicyHistoryAnchorCheckpoint(
            policy_id=POLICY_ID, first_revision=records[0].revision, head_revision=head.revision,
            head_record_digest=head.record_digest, head_snapshot_sha256=head.snapshot_sha256,
            created_at=NOW + timedelta(hours=1, seconds=head.revision),
            authority_id=self.authority.authority_id, authority_revision=self.authority.revision,
            authority_snapshot_digest=self.authority.snapshot_digest,
            signature_algorithm="rsa-pkcs1v15-sha256", signature=b"placeholder",
        )
        signature = self.authority_key.sign(
            trust_policy_history_anchor_signing_bytes(placeholder), padding.PKCS1v15(), hashes.SHA256(),
        )
        return replace(placeholder, signature=signature)

    def _chain(self, count: int) -> tuple[TrustPolicySnapshotHistoryRecord, ...]:
        records: list[TrustPolicySnapshotHistoryRecord] = []
        previous = None
        for revision in range(7, 7 + count):
            record = self._history_record(revision, previous)
            records.append(record)
            previous = record.record_digest
        return tuple(records)

    def _bootstrap(self, request_id: str = "tai08-bootstrap-001"):
        checkpoint = self._checkpoint(self._chain(1))
        nonce = "a" * 64
        response = self.service.initialize(
            checkpoint, authority_snapshot=self.authority, request_id=request_id,
            expected_absent=True, challenge_nonce=nonce,
        )
        digest = policy_history_witness_service_request_digest(
            "INITIALIZE", challenge_nonce=nonce, policy_id=POLICY_ID,
            request_id=request_id, checkpoint=checkpoint, expected_absent=True,
        )
        verified = verify_policy_history_witness_service_response(
            response, trust=self.trust, expected_operation="INITIALIZE",
            expected_request_digest=digest, expected_challenge_nonce=nonce,
            expected_policy_id=POLICY_ID, expected_request_id=request_id,
        )
        return checkpoint, response, verified

    def test_valid_initialize_receipt(self):
        _, response, verified = self._bootstrap()
        self.assertEqual(verified.result, "RECORDED")
        self.assertEqual(verified.record, response.record)
        self.assertEqual(response.record.sequence, 0)

    def test_valid_advance_receipt(self):
        _, _, bootstrapped = self._bootstrap()
        first = self._chain(1)
        second = self._history_record(8, first[-1].record_digest)
        checkpoint = self._checkpoint(first + (second,))
        nonce = "b" * 64
        request_id = "tai08-advance-001"
        response = self.service.advance(
            bootstrapped.record.sequence, bootstrapped.record.record_digest, checkpoint,
            authority_snapshot=self.authority, request_id=request_id, challenge_nonce=nonce,
        )
        digest = policy_history_witness_service_request_digest(
            "ADVANCE", challenge_nonce=nonce, policy_id=POLICY_ID, request_id=request_id,
            checkpoint=checkpoint, expected_sequence=bootstrapped.record.sequence,
            expected_record_digest=bootstrapped.record.record_digest,
        )
        verified = verify_policy_history_witness_service_response(
            response, trust=self.trust, expected_operation="ADVANCE",
            expected_request_digest=digest, expected_challenge_nonce=nonce,
            expected_policy_id=POLICY_ID, expected_request_id=request_id,
        )
        self.assertEqual(verified.record.sequence, 1)

    def test_valid_read_receipt(self):
        self._bootstrap()
        nonce = "c" * 64
        response = self.service.read(POLICY_ID, challenge_nonce=nonce)
        digest = policy_history_witness_service_request_digest("READ", challenge_nonce=nonce, policy_id=POLICY_ID)
        verified = verify_policy_history_witness_service_response(
            response, trust=self.trust, expected_operation="READ", expected_request_digest=digest,
            expected_challenge_nonce=nonce, expected_policy_id=POLICY_ID, expected_request_id=None,
        )
        self.assertEqual(verified.result, "RECORDED")

    def test_old_read_response_cannot_satisfy_new_nonce(self):
        self._bootstrap()
        old_nonce, new_nonce = "d" * 64, "e" * 64
        response = self.service.read(POLICY_ID, challenge_nonce=old_nonce)
        old_digest = policy_history_witness_service_request_digest("READ", challenge_nonce=old_nonce, policy_id=POLICY_ID)
        new_digest = policy_history_witness_service_request_digest("READ", challenge_nonce=new_nonce, policy_id=POLICY_ID)
        self.assertEqual(old_digest, new_digest, "logical request digest is independent from one-call challenge nonce")
        with self.assertRaises(PolicyHistoryWitnessReceiptError):
            verify_policy_history_witness_service_response(
                response, trust=self.trust, expected_operation="READ", expected_request_digest=new_digest,
                expected_challenge_nonce=new_nonce, expected_policy_id=POLICY_ID, expected_request_id=None,
            )

    def test_signature_tamper_is_rejected(self):
        self._bootstrap()
        nonce = "f" * 64
        response = self.service.read(POLICY_ID, challenge_nonce=nonce)
        envelope = json.loads(response.receipt_envelope)
        signature = base64.b64decode(envelope["signature"]["value_base64"])
        altered = bytes([signature[0] ^ 1]) + signature[1:]
        envelope["signature"]["value_base64"] = base64.b64encode(altered).decode("ascii")
        tampered = replace(response, receipt_envelope=rfc8785.dumps(envelope))
        digest = policy_history_witness_service_request_digest("READ", challenge_nonce=nonce, policy_id=POLICY_ID)
        with self.assertRaises(PolicyHistoryWitnessReceiptError):
            verify_policy_history_witness_service_response(
                tampered, trust=self.trust, expected_operation="READ", expected_request_digest=digest,
                expected_challenge_nonce=nonce, expected_policy_id=POLICY_ID, expected_request_id=None,
            )

    def test_wrong_witness_identity_pin_is_rejected(self):
        self._bootstrap()
        nonce = "1" * 64
        response = self.service.read(POLICY_ID, challenge_nonce=nonce)
        digest = policy_history_witness_service_request_digest("READ", challenge_nonce=nonce, policy_id=POLICY_ID)
        wrong = replace(self.trust, witness_id="other-witness")
        with self.assertRaises(PolicyHistoryWitnessReceiptError):
            verify_policy_history_witness_service_response(
                response, trust=wrong, expected_operation="READ", expected_request_digest=digest,
                expected_challenge_nonce=nonce, expected_policy_id=POLICY_ID, expected_request_id=None,
            )

    def test_wrong_key_id_and_public_key_are_rejected(self):
        self._bootstrap()
        nonce = "2" * 64
        response = self.service.read(POLICY_ID, challenge_nonce=nonce)
        digest = policy_history_witness_service_request_digest("READ", challenge_nonce=nonce, policy_id=POLICY_ID)
        wrong_key_id = replace(self.trust, key_id="wrong-key-id")
        with self.assertRaises(PolicyHistoryWitnessReceiptError):
            verify_policy_history_witness_service_response(
                response, trust=wrong_key_id, expected_operation="READ", expected_request_digest=digest,
                expected_challenge_nonce=nonce, expected_policy_id=POLICY_ID, expected_request_id=None,
            )
        other_public = Ed25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw,
        )
        wrong_public = replace(self.trust, public_key=other_public, public_key_sha256=hashlib.sha256(other_public).hexdigest())
        with self.assertRaises(PolicyHistoryWitnessReceiptError):
            verify_policy_history_witness_service_response(
                response, trust=wrong_public, expected_operation="READ", expected_request_digest=digest,
                expected_challenge_nonce=nonce, expected_policy_id=POLICY_ID, expected_request_id=None,
            )

    def test_service_epoch_mismatch_is_rejected(self):
        self._bootstrap()
        nonce = "3" * 64
        response = self.service.read(POLICY_ID, challenge_nonce=nonce)
        digest = policy_history_witness_service_request_digest("READ", challenge_nonce=nonce, policy_id=POLICY_ID)
        wrong = replace(self.trust, service_epoch=self.trust.service_epoch + 1)
        with self.assertRaises(PolicyHistoryWitnessReceiptError):
            verify_policy_history_witness_service_response(
                response, trust=wrong, expected_operation="READ", expected_request_digest=digest,
                expected_challenge_nonce=nonce, expected_policy_id=POLICY_ID, expected_request_id=None,
            )

    def test_operation_context_mismatch_is_rejected(self):
        self._bootstrap()
        nonce = "4" * 64
        response = self.service.read(POLICY_ID, challenge_nonce=nonce)
        digest = policy_history_witness_service_request_digest("READ", challenge_nonce=nonce, policy_id=POLICY_ID)
        with self.assertRaises(PolicyHistoryWitnessReceiptError):
            verify_policy_history_witness_service_response(
                response, trust=self.trust, expected_operation="GET_REQUEST", expected_request_digest=digest,
                expected_challenge_nonce=nonce, expected_policy_id=None, expected_request_id="tai08-bootstrap-001",
            )

    def test_policy_and_request_scope_mismatch_is_rejected(self):
        self._bootstrap()
        nonce = "5" * 64
        response = self.service.read(POLICY_ID, challenge_nonce=nonce)
        digest = policy_history_witness_service_request_digest("READ", challenge_nonce=nonce, policy_id=POLICY_ID)
        with self.assertRaises(PolicyHistoryWitnessReceiptError):
            verify_policy_history_witness_service_response(
                response, trust=self.trust, expected_operation="READ", expected_request_digest=digest,
                expected_challenge_nonce=nonce, expected_policy_id="other-policy", expected_request_id=None,
            )
        request_id = "tai08-bootstrap-001"
        get_nonce = "6" * 64
        get_response = self.service.get_request(request_id, challenge_nonce=get_nonce)
        get_digest = policy_history_witness_service_request_digest(
            "GET_REQUEST", challenge_nonce=get_nonce, request_id=request_id,
        )
        with self.assertRaises(PolicyHistoryWitnessReceiptError):
            verify_policy_history_witness_service_response(
                get_response, trust=self.trust, expected_operation="GET_REQUEST",
                expected_request_digest=get_digest, expected_challenge_nonce=get_nonce,
                expected_policy_id=None, expected_request_id="tai08-other-request",
            )

    def test_request_digest_mismatch_is_rejected(self):
        self._bootstrap()
        nonce = "6" * 64
        response = self.service.read(POLICY_ID, challenge_nonce=nonce)
        with self.assertRaises(PolicyHistoryWitnessReceiptError):
            verify_policy_history_witness_service_response(
                response, trust=self.trust, expected_operation="READ", expected_request_digest="0" * 64,
                expected_challenge_nonce=nonce, expected_policy_id=POLICY_ID, expected_request_id=None,
            )

    def test_challenge_nonce_mismatch_is_rejected(self):
        self._bootstrap()
        nonce = "7" * 64
        response = self.service.read(POLICY_ID, challenge_nonce=nonce)
        digest = policy_history_witness_service_request_digest("READ", challenge_nonce=nonce, policy_id=POLICY_ID)
        with self.assertRaises(PolicyHistoryWitnessReceiptError):
            verify_policy_history_witness_service_response(
                response, trust=self.trust, expected_operation="READ", expected_request_digest=digest,
                expected_challenge_nonce="8" * 64, expected_policy_id=POLICY_ID, expected_request_id=None,
            )

    def test_record_sequence_and_digest_tamper_is_rejected(self):
        self._bootstrap()
        nonce = "9" * 64
        response = self.service.read(POLICY_ID, challenge_nonce=nonce)
        digest = policy_history_witness_service_request_digest("READ", challenge_nonce=nonce, policy_id=POLICY_ID)
        tampered_record = replace(response.record, sequence=response.record.sequence + 1)
        tampered = replace(response, record=tampered_record)
        with self.assertRaises((PolicyHistoryWitnessReceiptError, PolicyHistoryWitnessError)):
            verify_policy_history_witness_service_response(
                tampered, trust=self.trust, expected_operation="READ", expected_request_digest=digest,
                expected_challenge_nonce=nonce, expected_policy_id=POLICY_ID, expected_request_id=None,
            )

    def test_noncanonical_envelope_is_rejected(self):
        self._bootstrap()
        nonce = "a" * 64
        response = self.service.read(POLICY_ID, challenge_nonce=nonce)
        digest = policy_history_witness_service_request_digest("READ", challenge_nonce=nonce, policy_id=POLICY_ID)
        env = json.loads(response.receipt_envelope)
        invalid_b64 = dict(env)
        invalid_b64["signature"] = dict(env["signature"])
        invalid_b64["signature"]["value_base64"] = "not-base64!"
        extra_field = dict(env)
        extra_field["unexpected"] = True
        malformed = [
            response.receipt_envelope + b" ",
            b'{"format":"one","format":"two","claims":{},"signature":{}}',
            rfc8785.dumps(invalid_b64),
            rfc8785.dumps(extra_field),
            b"{",
            b"x" * (16 * 1024 + 1),
        ]
        for raw in malformed:
            with self.subTest(raw_prefix=raw[:24]):
                tampered = replace(response, receipt_envelope=raw)
                with self.assertRaises(PolicyHistoryWitnessReceiptError):
                    verify_policy_history_witness_service_response(
                        tampered, trust=self.trust, expected_operation="READ", expected_request_digest=digest,
                        expected_challenge_nonce=nonce, expected_policy_id=POLICY_ID, expected_request_id=None,
                    )

    def test_get_request_recovers_lost_response_with_a_new_nonce(self):
        _, _, bootstrapped = self._bootstrap(request_id="tai08-original-mutation-001")
        del bootstrapped
        nonce = "b" * 64
        response = self.service.get_request("tai08-original-mutation-001", challenge_nonce=nonce)
        digest = policy_history_witness_service_request_digest(
            "GET_REQUEST", challenge_nonce=nonce, request_id="tai08-original-mutation-001",
        )
        verified = verify_policy_history_witness_service_response(
            response, trust=self.trust, expected_operation="GET_REQUEST", expected_request_digest=digest,
            expected_challenge_nonce=nonce, expected_policy_id=None, expected_request_id="tai08-original-mutation-001",
        )
        self.assertEqual(verified.result, "RECORDED")
        self.assertEqual(verified.record.request_id, "tai08-original-mutation-001")

    def test_signed_get_request_not_found_has_no_record_claims(self):
        nonce = "c" * 64
        response = self.service.get_request("tai08-absent-request", challenge_nonce=nonce)
        digest = policy_history_witness_service_request_digest(
            "GET_REQUEST", challenge_nonce=nonce, request_id="tai08-absent-request",
        )
        verified = verify_policy_history_witness_service_response(
            response, trust=self.trust, expected_operation="GET_REQUEST", expected_request_digest=digest,
            expected_challenge_nonce=nonce, expected_policy_id=None, expected_request_id="tai08-absent-request",
        )
        self.assertEqual(verified.result, "NOT_FOUND")
        self.assertIsNone(verified.record)

    def test_service_receipt_key_is_separate_from_policy_authority_key(self):
        self.assertEqual(len(self.service.public_key), 32)
        authority_public_key_der = self.authority_cert.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        self.assertNotEqual(self.service.public_key, authority_public_key_der)
        self.assertTrue(self.service.local_only)

    def test_nonce_factory_returns_256_bit_hex(self):
        nonce = new_policy_history_witness_challenge_nonce()
        self.assertRegex(nonce, r"^[0-9a-f]{64}$")
