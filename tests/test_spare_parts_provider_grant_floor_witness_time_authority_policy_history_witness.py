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
from cryptography.hazmat.primitives.asymmetric import padding, rsa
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
    InMemoryPolicyHistoryCheckpointWitness,
    PolicyHistoryWitnessConflict,
    PolicyHistoryWitnessError,
    PolicyHistoryWitnessMissing,
    initialize_policy_history_witness,
    publish_policy_history_checkpoint,
    verify_policy_history_with_witness,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_revocation import (
    TrustPolicySnapshot,
)

UTC = timezone.utc
NOW = datetime.now(UTC).replace(microsecond=0)
POLICY_ID = "tai07-policy-history"
WITNESS_ID = "tai07-monotonicity-witness"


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


class PolicyHistoryCheckpointWitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        root_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI07 Trust Policy Root")])
        cls.root_cert = (
            x509.CertificateBuilder()
            .subject_name(root_name)
            .issuer_name(root_name)
            .public_key(cls.root_key.public_key())
            .serial_number(32001)
            .not_valid_before((NOW - timedelta(days=365)).replace(tzinfo=None))
            .not_valid_after((NOW + timedelta(days=365)).replace(tzinfo=None))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(_usage(ca=True), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cls.root_key.public_key()), critical=False)
            .sign(cls.root_key, hashes.SHA256())
        )
        cls.root_der = cls.root_cert.public_bytes(serialization.Encoding.DER)

        cls.authority_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        authority_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI07 Policy History Authority")])
        cls.authority_cert = (
            x509.CertificateBuilder()
            .subject_name(authority_name)
            .issuer_name(authority_name)
            .public_key(cls.authority_key.public_key())
            .serial_number(32002)
            .not_valid_before((NOW - timedelta(days=30)).replace(tzinfo=None))
            .not_valid_after((NOW + timedelta(days=30)).replace(tzinfo=None))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(_usage(ca=True), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cls.authority_key.public_key()), critical=False)
            .sign(cls.authority_key, hashes.SHA256())
        )
        cls.authority_der = cls.authority_cert.public_bytes(serialization.Encoding.DER)
        cls.authority = PolicyHistoryAuthoritySnapshot(
            authority_id="tai07-policy-history-authority",
            revision=1,
            effective_from=NOW - timedelta(days=20),
            effective_until=NOW + timedelta(days=20),
            signing_certificate_der=cls.authority_der,
        )

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "policy-history.sqlite3"
        self.store = SQLiteTrustPolicySnapshotHistoryStore(self.database)
        self.witness = InMemoryPolicyHistoryCheckpointWitness(WITNESS_ID)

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

    def _record(
        self,
        revision: int,
        previous_digest: str | None = None,
    ) -> TrustPolicySnapshotHistoryRecord:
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
        return replace(placeholder, signature=signature)

    def _checkpoint(
        self,
        records: tuple[TrustPolicySnapshotHistoryRecord, ...],
        *,
        created_at: datetime | None = None,
        authority: PolicyHistoryAuthoritySnapshot | None = None,
        signing_key=None,
    ) -> TrustPolicyHistoryAnchorCheckpoint:
        selected_authority = authority or self.authority
        selected_key = signing_key or self.authority_key
        head = records[-1]
        placeholder = TrustPolicyHistoryAnchorCheckpoint(
            policy_id=POLICY_ID,
            first_revision=records[0].revision,
            head_revision=head.revision,
            head_record_digest=head.record_digest,
            head_snapshot_sha256=head.snapshot_sha256,
            created_at=created_at or NOW + timedelta(hours=1) + timedelta(seconds=head.revision),
            authority_id=selected_authority.authority_id,
            authority_revision=selected_authority.revision,
            authority_snapshot_digest=selected_authority.snapshot_digest,
            signature_algorithm="rsa-pkcs1v15-sha256",
            signature=b"placeholder",
        )
        signature = selected_key.sign(
            trust_policy_history_anchor_signing_bytes(placeholder),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return replace(placeholder, signature=signature)

    def _append_chain(self, count: int) -> tuple[TrustPolicySnapshotHistoryRecord, ...]:
        records = []
        previous = None
        for revision in range(7, 7 + count):
            record = self._record(revision, previous)
            self.store.append(record, authority_snapshot=self.authority)
            records.append(record)
            previous = record.record_digest
        return tuple(records)

    def _bootstrap(self):
        records = self._append_chain(1)
        checkpoint = self._checkpoint(records)
        record = initialize_policy_history_witness(
            self.store,
            self.witness,
            checkpoint,
            authority_snapshot=self.authority,
            request_id="tai07-bootstrap-001",
        )
        return records, checkpoint, record

    def test_explicit_bootstrap_and_read_use_signed_checkpoint(self):
        records, checkpoint, witness_record = self._bootstrap()
        self.assertEqual(witness_record.sequence, 0)
        self.assertEqual(witness_record.checkpoint_digest, checkpoint.checkpoint_digest)
        verified = verify_policy_history_with_witness(
            self.store,
            self.witness,
            POLICY_ID,
            authority_snapshot=self.authority,
        )
        self.assertEqual(verified.status.value, "VERIFIED")
        self.assertEqual(verified.verified_record_count, 1)

    def test_bootstrap_requires_local_history_to_match_checkpoint(self):
        records = self._append_chain(1)
        wrong = self._checkpoint(records, created_at=NOW + timedelta(hours=2))
        changed_claims = replace(wrong, head_record_digest="f" * 64, signature=b"placeholder")
        changed_signature = self.authority_key.sign(
            trust_policy_history_anchor_signing_bytes(changed_claims),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        changed = replace(changed_claims, signature=changed_signature)
        with self.assertRaises(PolicyHistoryWitnessError):
            initialize_policy_history_witness(
                self.store,
                self.witness,
                changed,
                authority_snapshot=self.authority,
                request_id="tai07-bootstrap-wrong",
            )

    def test_bootstrap_is_explicit_and_cannot_be_reinitialized(self):
        self._bootstrap()
        with self.assertRaises(PolicyHistoryWitnessConflict):
            self.witness.initialize(
                self.witness.read(POLICY_ID).checkpoint,
                authority_snapshot=self.authority,
                request_id="tai07-bootstrap-second",
                expected_absent=True,
            )

    def test_checkpoint_signature_is_verified_before_witness_write(self):
        records = self._append_chain(1)
        checkpoint = self._checkpoint(records)
        tampered = replace(checkpoint, signature=b"x" * len(checkpoint.signature))
        with self.assertRaises(PolicyHistoryWitnessError):
            self.witness.initialize(
                tampered,
                authority_snapshot=self.authority,
                request_id="tai07-bad-signature",
                expected_absent=True,
            )
        with self.assertRaises(PolicyHistoryWitnessMissing):
            self.witness.read(POLICY_ID)

    def test_wrong_authority_pin_is_rejected(self):
        self._append_chain(1)
        wrong = replace(self.authority, revision=2)
        records = self.store.load_history(POLICY_ID).records
        checkpoint = self._checkpoint(records)
        with self.assertRaises(PolicyHistoryWitnessError):
            self.witness.initialize(
                checkpoint,
                authority_snapshot=wrong,
                request_id="tai07-wrong-pin",
                expected_absent=True,
            )

    def test_checkpoint_advances_exactly_one_policy_revision(self):
        first = self._append_chain(1)
        initial = self._checkpoint(first)
        initialized = initialize_policy_history_witness(
            self.store, self.witness, initial, authority_snapshot=self.authority,
            request_id="tai07-init-adv",
        )
        second_record = self._record(8, first[-1].record_digest)
        self.store.append(second_record, authority_snapshot=self.authority)
        chain = first + (second_record,)
        next_checkpoint = self._checkpoint(chain)
        advanced = publish_policy_history_checkpoint(
            self.store, self.witness, next_checkpoint,
            authority_snapshot=self.authority, request_id="tai07-advance-001",
        )
        self.assertEqual(advanced.sequence, initialized.sequence + 1)
        self.assertEqual(advanced.previous_record_digest, initialized.record_digest)
        self.assertEqual(
            verify_policy_history_with_witness(
                self.store, self.witness, POLICY_ID, authority_snapshot=self.authority
            ).status.value,
            "VERIFIED",
        )

    def test_local_database_ahead_of_external_witness_fails_closed(self):
        first = self._append_chain(1)
        checkpoint = self._checkpoint(first)
        self.witness.initialize(
            checkpoint, authority_snapshot=self.authority,
            request_id="tai07-init-ahead", expected_absent=True
        )
        second = self._record(8, first[-1].record_digest)
        self.store.append(second, authority_snapshot=self.authority)
        result = verify_policy_history_with_witness(
            self.store, self.witness, POLICY_ID, authority_snapshot=self.authority
        )
        self.assertEqual(result.status.value, "ANCHOR_HEAD_MISMATCH")
        self.assertEqual(result.decision.value, "QUARANTINE_REQUIRED")

    def test_old_sqlite_backup_is_rejected_against_latest_witness_checkpoint(self):
        first = self._append_chain(1)
        checkpoint7 = self._checkpoint(first)
        self.witness.initialize(
            checkpoint7, authority_snapshot=self.authority,
            request_id="tai07-init-backup", expected_absent=True
        )
        backup = Path(self.temp.name) / "old-policy-history.sqlite3"
        with sqlite3.connect(self.database) as source, sqlite3.connect(backup) as target:
            source.backup(target)
        second = self._record(8, first[-1].record_digest)
        self.store.append(second, authority_snapshot=self.authority)
        checkpoint8 = self._checkpoint(first + (second,))
        publish_policy_history_checkpoint(
            self.store, self.witness, checkpoint8,
            authority_snapshot=self.authority, request_id="tai07-publish-8"
        )
        restored = SQLiteTrustPolicySnapshotHistoryStore(backup)
        result = verify_policy_history_with_witness(
            restored, self.witness, POLICY_ID, authority_snapshot=self.authority
        )
        self.assertEqual(result.status.value, "REVISION_ROLLBACK")
        self.assertEqual(result.decision.value, "QUARANTINE_REQUIRED")

    def test_stale_sequence_cas_is_rejected(self):
        _, _, current = self._bootstrap()
        second = self._record(8, self.store.load_history(POLICY_ID).records[-1].record_digest)
        self.store.append(second, authority_snapshot=self.authority)
        checkpoint = self._checkpoint(self.store.load_history(POLICY_ID).records)
        with self.assertRaises(PolicyHistoryWitnessConflict):
            self.witness.advance(
                current.sequence + 1, current.record_digest, checkpoint,
                authority_snapshot=self.authority, request_id="tai07-stale-seq"
            )

    def test_stale_record_digest_cas_is_rejected(self):
        _, _, current = self._bootstrap()
        second = self._record(8, self.store.load_history(POLICY_ID).records[-1].record_digest)
        self.store.append(second, authority_snapshot=self.authority)
        checkpoint = self._checkpoint(self.store.load_history(POLICY_ID).records)
        with self.assertRaises(PolicyHistoryWitnessConflict):
            self.witness.advance(
                current.sequence, "f" * 64, checkpoint,
                authority_snapshot=self.authority, request_id="tai07-stale-digest"
            )

    def test_request_id_exact_retry_returns_original_receipt(self):
        first, _, _ = self._bootstrap()
        second = self._record(8, first[-1].record_digest)
        self.store.append(second, authority_snapshot=self.authority)
        checkpoint = self._checkpoint(first + (second,))

        class LostResponseWitness:
            local_only = True
            witness_id = WITNESS_ID

            def __getattr__(self, name):
                return getattr(self.inner, name)

            def __init__(self, inner):
                self.inner = inner
                self.lost_once = False

            def advance(self, *args, **kwargs):
                result = self.inner.advance(*args, **kwargs)
                if not self.lost_once:
                    self.lost_once = True
                    raise RuntimeError("simulated response lost after committed CAS")
                return result

        lost = LostResponseWitness(self.witness)
        with self.assertRaises(RuntimeError):
            publish_policy_history_checkpoint(
                self.store, lost, checkpoint, authority_snapshot=self.authority,
                request_id="tai07-lost-response"
            )
        replay = publish_policy_history_checkpoint(
            self.store, lost, checkpoint, authority_snapshot=self.authority,
            request_id="tai07-lost-response"
        )
        self.assertEqual(replay, self.witness.get_request("tai07-lost-response"))
        self.assertEqual(self.witness.read(POLICY_ID).sequence, 1)

    def test_request_id_reuse_with_different_checkpoint_is_rejected(self):
        first, _, current = self._bootstrap()
        second = self._record(8, first[-1].record_digest)
        self.store.append(second, authority_snapshot=self.authority)
        checkpoint8 = self._checkpoint(first + (second,))
        self.witness.advance(
            current.sequence, current.record_digest, checkpoint8,
            authority_snapshot=self.authority, request_id="tai07-reused-request"
        )
        third = self._record(9, second.record_digest)
        self.store.append(third, authority_snapshot=self.authority)
        checkpoint9 = self._checkpoint(first + (second, third))
        with self.assertRaises(PolicyHistoryWitnessConflict):
            self.witness.advance(
                current.sequence, current.record_digest, checkpoint9,
                authority_snapshot=self.authority, request_id="tai07-reused-request"
            )

    def test_checkpoint_rollback_is_rejected(self):
        first, _, current = self._bootstrap()
        second = self._record(8, first[-1].record_digest)
        self.store.append(second, authority_snapshot=self.authority)
        checkpoint8 = self._checkpoint(first + (second,))
        self.witness.advance(
            current.sequence, current.record_digest, checkpoint8,
            authority_snapshot=self.authority, request_id="tai07-advance-for-rollback"
        )
        latest = self.witness.read(POLICY_ID)
        with self.assertRaises(PolicyHistoryWitnessConflict):
            self.witness.advance(
                latest.sequence, latest.record_digest, self._checkpoint(first),
                authority_snapshot=self.authority, request_id="tai07-rollback"
            )

    def test_first_revision_change_is_rejected(self):
        first, _, current = self._bootstrap()
        later = self._record(8, first[-1].record_digest)
        self.store.append(later, authority_snapshot=self.authority)
        checkpoint = self._checkpoint((self._record(8),))
        # The altered first_revision is signed by the configured Authority but cannot replace the pinned history origin.
        with self.assertRaises(PolicyHistoryWitnessConflict):
            self.witness.advance(
                current.sequence, current.record_digest, checkpoint,
                authority_snapshot=self.authority, request_id="tai07-first-change"
            )

    def test_authority_pin_rotation_is_rejected_without_transition_protocol(self):
        first, _, current = self._bootstrap()
        second = self._record(8, first[-1].record_digest)
        self.store.append(second, authority_snapshot=self.authority)
        checkpoint = self._checkpoint(first + (second,))
        rotated_authority = replace(self.authority, revision=self.authority.revision + 1)
        rotated = self._checkpoint(
            first + (second,), authority=rotated_authority, signing_key=self.authority_key
        )
        with self.assertRaises(PolicyHistoryWitnessConflict):
            self.witness.advance(
                current.sequence, current.record_digest, rotated,
                authority_snapshot=rotated_authority, request_id="tai07-authority-rotation"
            )

    def test_concurrent_cas_has_exactly_one_winner(self):
        first, _, current = self._bootstrap()
        second = self._record(8, first[-1].record_digest)
        self.store.append(second, authority_snapshot=self.authority)
        checkpoint = self._checkpoint(first + (second,))
        def attempt(index: int):
            try:
                return self.witness.advance(
                    current.sequence, current.record_digest, checkpoint,
                    authority_snapshot=self.authority, request_id=f"tai07-concurrent-{index}"
                )
            except PolicyHistoryWitnessConflict:
                return None
        with ThreadPoolExecutor(max_workers=8) as executor:
            outcomes = list(executor.map(attempt, range(8)))
        successes = [item for item in outcomes if item is not None]
        self.assertEqual(len(successes), 1)
        self.assertEqual(self.witness.read(POLICY_ID).sequence, current.sequence + 1)

    def test_witness_identity_is_pinned_by_record(self):
        self._bootstrap()
        record = self.witness.read(POLICY_ID)
        self.assertEqual(record.witness_id, WITNESS_ID)
        self.assertTrue(self.witness.local_only)


if __name__ == "__main__":
    unittest.main()
