from __future__ import annotations

import hashlib
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, padding, rsa
from cryptography.x509.oid import NameOID

from scripts.spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle import (
    _policy_snapshot_bytes,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history import (
    PolicyHistoryAuthoritySnapshot,
    TrustPolicyHistoryAnchorCheckpoint,
    TrustPolicySnapshotHistoryRecord,
    trust_policy_history_anchor_signing_bytes,
    trust_policy_snapshot_record_signing_bytes,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_sqlite import (
    SQLiteTrustPolicySnapshotHistoryStore,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness import (
    PolicyHistoryWitnessConflict,
    PolicyHistoryWitnessMissing,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness_receipt import (
    InProcessSignedPolicyHistoryWitnessService,
    new_policy_history_witness_challenge_nonce,
    policy_history_witness_service_request_digest,
    verify_policy_history_witness_service_response,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness_sqlite import (
    SQLitePolicyHistoryCheckpointWitness,
    SQLitePolicyHistoryWitnessError,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_revocation import (
    TrustPolicySnapshot,
)

UTC = timezone.utc
NOW = datetime.now(UTC).replace(microsecond=0)
POLICY_ID = "tai09-policy-history"
WITNESS_ID = "tai09-persistent-witness"


def _usage(*, ca: bool) -> x509.KeyUsage:
    return x509.KeyUsage(
        digital_signature=True,
        content_commitment=False,
        key_encipherment=False,
        data_encipherment=False,
        key_agreement=False,
        key_cert_sign=ca,
        crl_sign=ca,
        encipher_only=False,
        decipher_only=False,
    )


class SQLitePolicyHistoryCheckpointWitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        root_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI09 Trust Policy Root")])
        cls.root_cert = (
            x509.CertificateBuilder()
            .subject_name(root_name)
            .issuer_name(root_name)
            .public_key(cls.root_key.public_key())
            .serial_number(52001)
            .not_valid_before((NOW - timedelta(days=365)).replace(tzinfo=None))
            .not_valid_after((NOW + timedelta(days=365)).replace(tzinfo=None))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(_usage(ca=True), critical=True)
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(cls.root_key.public_key()),
                critical=False,
            )
            .sign(cls.root_key, hashes.SHA256())
        )
        cls.root_der = cls.root_cert.public_bytes(serialization.Encoding.DER)

        cls.authority_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        authority_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI09 Policy History Authority")])
        cls.authority_cert = (
            x509.CertificateBuilder()
            .subject_name(authority_name)
            .issuer_name(authority_name)
            .public_key(cls.authority_key.public_key())
            .serial_number(52002)
            .not_valid_before((NOW - timedelta(days=30)).replace(tzinfo=None))
            .not_valid_after((NOW + timedelta(days=30)).replace(tzinfo=None))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(_usage(ca=True), critical=True)
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(cls.authority_key.public_key()),
                critical=False,
            )
            .sign(cls.authority_key, hashes.SHA256())
        )
        cls.authority_der = cls.authority_cert.public_bytes(serialization.Encoding.DER)
        cls.authority = PolicyHistoryAuthoritySnapshot(
            authority_id="tai09-policy-history-authority",
            revision=1,
            effective_from=NOW - timedelta(days=20),
            effective_until=NOW + timedelta(days=20),
            signing_certificate_der=cls.authority_der,
        )

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.database = root / "witness.sqlite3"
        self.history_database = root / "policy-history.sqlite3"
        self.history_store = SQLiteTrustPolicySnapshotHistoryStore(self.history_database)
        self.witness = SQLitePolicyHistoryCheckpointWitness(self.database, WITNESS_ID)
        self.history_records: list[TrustPolicySnapshotHistoryRecord] = []

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _policy(self, revision: int) -> TrustPolicySnapshot:
        return TrustPolicySnapshot(
            policy_id=POLICY_ID,
            revision=revision,
            effective_from=NOW - timedelta(days=60),
            effective_until=NOW + timedelta(days=60),
            trust_anchor_certificates_der=(self.root_der,),
            allowed_signature_hashes=("sha256", "sha384", "sha512"),
            max_crl_bytes=4 * 1024 * 1024,
        )

    def _append_revision(self, revision: int) -> TrustPolicySnapshotHistoryRecord:
        previous_digest = self.history_records[-1].record_digest if self.history_records else None
        raw = _policy_snapshot_bytes(self._policy(revision))
        placeholder = TrustPolicySnapshotHistoryRecord(
            policy_id=POLICY_ID,
            revision=revision,
            snapshot_bytes=raw,
            snapshot_sha256=hashlib.sha256(raw).hexdigest(),
            previous_record_digest=previous_digest,
            recorded_at=NOW + timedelta(seconds=revision),
            authority_id=self.authority.authority_id,
            authority_revision=self.authority.revision,
            authority_snapshot_digest=self.authority.snapshot_digest,
            signature_algorithm="rsa-pkcs1v15-sha256",
            signature=b"placeholder",
        )
        signature = self.authority_key.sign(
            trust_policy_snapshot_record_signing_bytes(placeholder),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        record = replace(placeholder, signature=signature)
        self.history_store.append(record, authority_snapshot=self.authority)
        self.history_records.append(record)
        return record

    def _checkpoint(self) -> TrustPolicyHistoryAnchorCheckpoint:
        if not self.history_records:
            raise AssertionError("a policy-history record is required")
        first = self.history_records[0]
        head = self.history_records[-1]
        placeholder = TrustPolicyHistoryAnchorCheckpoint(
            policy_id=POLICY_ID,
            first_revision=first.revision,
            head_revision=head.revision,
            head_record_digest=head.record_digest,
            head_snapshot_sha256=head.snapshot_sha256,
            created_at=NOW + timedelta(hours=1) + timedelta(seconds=head.revision),
            authority_id=self.authority.authority_id,
            authority_revision=self.authority.revision,
            authority_snapshot_digest=self.authority.snapshot_digest,
            signature_algorithm="rsa-pkcs1v15-sha256",
            signature=b"placeholder",
        )
        signature = self.authority_key.sign(
            trust_policy_history_anchor_signing_bytes(placeholder),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return replace(placeholder, signature=signature)

    def _bootstrap(self, request_id: str = "tai09-bootstrap-001"):
        self._append_revision(7)
        checkpoint = self._checkpoint()
        record = self.witness.initialize(
            checkpoint,
            authority_snapshot=self.authority,
            request_id=request_id,
            expected_absent=True,
        )
        return checkpoint, record

    def _advance(self, current, request_id: str = "tai09-advance-001"):
        self._append_revision(8)
        checkpoint = self._checkpoint()
        record = self.witness.advance(
            current.sequence,
            current.record_digest,
            checkpoint,
            authority_snapshot=self.authority,
            request_id=request_id,
        )
        return checkpoint, record

    def test_persistent_bootstrap_survives_reopen(self):
        checkpoint, original = self._bootstrap()
        reopened = SQLitePolicyHistoryCheckpointWitness(self.database, WITNESS_ID)
        recovered = reopened.read(POLICY_ID)
        self.assertEqual(recovered, original)
        self.assertEqual(recovered.checkpoint, checkpoint)
        self.assertEqual(recovered.sequence, 0)

    def test_persistent_advance_survives_reopen(self):
        _, first = self._bootstrap()
        _, advanced = self._advance(first)
        reopened = SQLitePolicyHistoryCheckpointWitness(self.database, WITNESS_ID)
        self.assertEqual(reopened.read(POLICY_ID), advanced)
        self.assertEqual(advanced.sequence, 1)
        self.assertEqual(advanced.previous_record_digest, first.record_digest)

    def test_initialize_exact_retry_is_idempotent_after_restart(self):
        checkpoint, original = self._bootstrap()
        reopened = SQLitePolicyHistoryCheckpointWitness(self.database, WITNESS_ID)
        replay = reopened.initialize(
            checkpoint,
            authority_snapshot=self.authority,
            request_id="tai09-bootstrap-001",
            expected_absent=True,
        )
        self.assertEqual(replay, original)
        self.assertEqual(reopened.read(POLICY_ID).sequence, 0)

    def test_advance_lost_response_recovers_exact_record_after_restart(self):
        _, first = self._bootstrap()
        checkpoint, original = self._advance(first, "tai09-advance-lost-001")
        reopened = SQLitePolicyHistoryCheckpointWitness(self.database, WITNESS_ID)
        recovered = reopened.get_request("tai09-advance-lost-001")
        self.assertEqual(recovered, original)
        replay = reopened.advance(
            first.sequence,
            first.record_digest,
            checkpoint,
            authority_snapshot=self.authority,
            request_id="tai09-advance-lost-001",
        )
        self.assertEqual(replay, original)
        self.assertEqual(reopened.read(POLICY_ID).sequence, 1)

    def test_request_id_reuse_with_different_payload_is_rejected(self):
        _, first = self._bootstrap()
        self._append_revision(8)
        checkpoint = self._checkpoint()
        with self.assertRaises(PolicyHistoryWitnessConflict):
            self.witness.advance(
                first.sequence,
                first.record_digest,
                checkpoint,
                authority_snapshot=self.authority,
                request_id="tai09-bootstrap-001",
            )

    def test_second_bootstrap_for_existing_policy_is_rejected(self):
        checkpoint, _ = self._bootstrap()
        with self.assertRaises(PolicyHistoryWitnessConflict):
            self.witness.initialize(
                checkpoint,
                authority_snapshot=self.authority,
                request_id="tai09-bootstrap-second",
                expected_absent=True,
            )

    def test_stale_sequence_cas_is_rejected(self):
        _, first = self._bootstrap()
        self._append_revision(8)
        with self.assertRaises(PolicyHistoryWitnessConflict):
            self.witness.advance(
                first.sequence + 1,
                first.record_digest,
                self._checkpoint(),
                authority_snapshot=self.authority,
                request_id="tai09-stale-sequence",
            )

    def test_stale_record_digest_cas_is_rejected(self):
        _, first = self._bootstrap()
        self._append_revision(8)
        with self.assertRaises(PolicyHistoryWitnessConflict):
            self.witness.advance(
                first.sequence,
                "f" * 64,
                self._checkpoint(),
                authority_snapshot=self.authority,
                request_id="tai09-stale-digest",
            )

    def test_two_instances_have_exactly_one_concurrent_cas_winner(self):
        _, first = self._bootstrap()
        self._append_revision(8)
        checkpoint = self._checkpoint()
        second_instance = SQLitePolicyHistoryCheckpointWitness(self.database, WITNESS_ID)

        def advance(store, request_id):
            try:
                record = store.advance(
                    first.sequence,
                    first.record_digest,
                    checkpoint,
                    authority_snapshot=self.authority,
                    request_id=request_id,
                )
                return ("committed", record)
            except PolicyHistoryWitnessConflict:
                return ("conflict", None)

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(
                lambda args: advance(*args),
                [
                    (self.witness, "tai09-race-a"),
                    (second_instance, "tai09-race-b"),
                ],
            ))
        self.assertEqual([item[0] for item in results].count("committed"), 1)
        self.assertEqual([item[0] for item in results].count("conflict"), 1)
        self.assertEqual(self.witness.read(POLICY_ID).sequence, 1)

    def test_wrong_witness_identity_cannot_open_database(self):
        self._bootstrap()
        with self.assertRaises(SQLitePolicyHistoryWitnessError):
            SQLitePolicyHistoryCheckpointWitness(self.database, "different-witness")

    def test_in_memory_database_is_rejected(self):
        with self.assertRaises(SQLitePolicyHistoryWitnessError):
            SQLitePolicyHistoryCheckpointWitness(":memory:", WITNESS_ID)

    def test_update_and_delete_are_blocked_by_append_only_triggers(self):
        self._bootstrap()
        db = sqlite3.connect(self.database)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(
                    "UPDATE policy_history_witness_records SET record_digest=? WHERE policy_id=?",
                    ("0" * 64, POLICY_ID),
                )
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(
                    "DELETE FROM policy_history_witness_requests WHERE request_id=?",
                    ("tai09-bootstrap-001",),
                )
        finally:
            db.close()

    def test_read_detects_record_digest_tampering(self):
        self._bootstrap()
        db = sqlite3.connect(self.database)
        try:
            db.execute("DROP TRIGGER records_no_update")
            db.execute(
                "UPDATE policy_history_witness_records SET record_digest=? WHERE policy_id=?",
                ("f" * 64, POLICY_ID),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaises(SQLitePolicyHistoryWitnessError):
            self.witness.read(POLICY_ID)

    def test_read_detects_request_journal_payload_tampering(self):
        self._bootstrap()
        db = sqlite3.connect(self.database)
        try:
            db.execute("DROP TRIGGER requests_no_update")
            db.execute(
                "UPDATE policy_history_witness_requests SET payload_digest=? WHERE request_id=?",
                ("e" * 64, "tai09-bootstrap-001"),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaises(SQLitePolicyHistoryWitnessError):
            self.witness.get_request("tai09-bootstrap-001")

    def test_read_detects_sequence_gap(self):
        _, first = self._bootstrap()
        self._advance(first)
        db = sqlite3.connect(self.database)
        try:
            db.execute("DROP TRIGGER records_no_delete")
            db.execute(
                "DELETE FROM policy_history_witness_records WHERE policy_id=? AND sequence=0",
                (POLICY_ID,),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaises(SQLitePolicyHistoryWitnessError):
            self.witness.read(POLICY_ID)

    def test_read_detects_malformed_checkpoint_bytes(self):
        self._bootstrap()
        db = sqlite3.connect(self.database)
        try:
            db.execute("DROP TRIGGER records_no_update")
            db.execute(
                "UPDATE policy_history_witness_records SET checkpoint_bytes=? WHERE policy_id=?",
                (sqlite3.Binary(b"{invalid-json"), POLICY_ID),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaises(SQLitePolicyHistoryWitnessError):
            self.witness.read(POLICY_ID)

    def test_signed_get_request_recovers_after_service_restart(self):
        service_key = ed25519.Ed25519PrivateKey.generate()
        service = InProcessSignedPolicyHistoryWitnessService(
            self.witness,
            service_epoch=9,
            key_id="tai09-witness-service-key",
            signing_key=service_key,
        )
        checkpoint = self._policy_history_for_signed_bootstrap()
        nonce = new_policy_history_witness_challenge_nonce()
        response = service.initialize(
            checkpoint,
            authority_snapshot=self.authority,
            request_id="tai09-signed-bootstrap",
            expected_absent=True,
            challenge_nonce=nonce,
        )
        init_digest = policy_history_witness_service_request_digest(
            "INITIALIZE",
            challenge_nonce=nonce,
            policy_id=POLICY_ID,
            request_id="tai09-signed-bootstrap",
            checkpoint=checkpoint,
            expected_absent=True,
        )
        trust = service.trust_snapshot(trust_revision=1)
        verified = verify_policy_history_witness_service_response(
            response,
            trust=trust,
            expected_operation="INITIALIZE",
            expected_request_digest=init_digest,
            expected_challenge_nonce=nonce,
            expected_policy_id=POLICY_ID,
            expected_request_id="tai09-signed-bootstrap",
        )
        self.assertEqual(verified.result, "RECORDED")

        reopened = SQLitePolicyHistoryCheckpointWitness(self.database, WITNESS_ID)
        restarted_service = InProcessSignedPolicyHistoryWitnessService(
            reopened,
            service_epoch=9,
            key_id="tai09-witness-service-key",
            signing_key=service_key,
        )
        recovery_nonce = new_policy_history_witness_challenge_nonce()
        recovered_response = restarted_service.get_request(
            "tai09-signed-bootstrap",
            challenge_nonce=recovery_nonce,
        )
        get_digest = policy_history_witness_service_request_digest(
            "GET_REQUEST",
            challenge_nonce=recovery_nonce,
            request_id="tai09-signed-bootstrap",
        )
        recovered = verify_policy_history_witness_service_response(
            recovered_response,
            trust=trust,
            expected_operation="GET_REQUEST",
            expected_request_digest=get_digest,
            expected_challenge_nonce=recovery_nonce,
            expected_request_id="tai09-signed-bootstrap",
        )
        self.assertEqual(recovered.result, "RECORDED")
        self.assertEqual(recovered.record, verified.record)

    def test_missing_request_journal_entry_fails_closed(self):
        self._bootstrap()
        db = sqlite3.connect(self.database)
        try:
            db.execute("DROP TRIGGER requests_no_delete")
            db.execute(
                "DELETE FROM policy_history_witness_requests WHERE request_id=?",
                ("tai09-bootstrap-001",),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaises(SQLitePolicyHistoryWitnessError):
            self.witness.read(POLICY_ID)

    def _policy_history_for_signed_bootstrap(self):
        self._append_revision(7)
        return self._checkpoint()


if __name__ == "__main__":
    unittest.main()
