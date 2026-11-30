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
    SQLiteTrustPolicyHistoryError,
    SQLiteTrustPolicySnapshotHistoryStore,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    TimeAuthorityIntegrityError,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_revocation import (
    TrustPolicySnapshot,
)

UTC = timezone.utc
NOW = datetime.now(UTC).replace(microsecond=0)


def _usage(*, ca: bool, digital_signature: bool = True, crl_sign: bool = False) -> x509.KeyUsage:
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


class SQLiteTrustPolicySnapshotHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        root_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI06 Policy Root")])
        cls.root_cert = (
            x509.CertificateBuilder()
            .subject_name(root_name)
            .issuer_name(root_name)
            .public_key(cls.root_key.public_key())
            .serial_number(31001)
            .not_valid_before((NOW - timedelta(days=365)).replace(tzinfo=None))
            .not_valid_after((NOW + timedelta(days=365)).replace(tzinfo=None))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(_usage(ca=True, crl_sign=True), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cls.root_key.public_key()), critical=False)
            .sign(cls.root_key, hashes.SHA256())
        )
        cls.root_der = cls.root_cert.public_bytes(serialization.Encoding.DER)

        cls.authority_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        authority_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI06 Policy History Authority")])
        cls.authority_cert = (
            x509.CertificateBuilder()
            .subject_name(authority_name)
            .issuer_name(authority_name)
            .public_key(cls.authority_key.public_key())
            .serial_number(31002)
            .not_valid_before((NOW - timedelta(days=30)).replace(tzinfo=None))
            .not_valid_after((NOW + timedelta(days=30)).replace(tzinfo=None))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(_usage(ca=True), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cls.authority_key.public_key()), critical=False)
            .sign(cls.authority_key, hashes.SHA256())
        )
        cls.authority_der = cls.authority_cert.public_bytes(serialization.Encoding.DER)
        cls.authority = PolicyHistoryAuthoritySnapshot(
            authority_id="tai06-policy-history-authority",
            revision=1,
            effective_from=NOW - timedelta(days=20),
            effective_until=NOW + timedelta(days=20),
            signing_certificate_der=cls.authority_der,
        )

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "policy-history.sqlite3"
        self.store = SQLiteTrustPolicySnapshotHistoryStore(self.database)
        self.policy_id = "tai06-policy-history"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _policy(self, revision: int, *, policy_id: str | None = None) -> TrustPolicySnapshot:
        return TrustPolicySnapshot(
            policy_id=policy_id or self.policy_id,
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
        *,
        recorded_at: datetime | None = None,
        policy_id: str | None = None,
        signature: bytes | None = None,
    ) -> TrustPolicySnapshotHistoryRecord:
        policy = self._policy(revision, policy_id=policy_id)
        snapshot_bytes = _policy_snapshot_bytes(policy)
        placeholder = TrustPolicySnapshotHistoryRecord(
            policy_id=policy.policy_id,
            revision=revision,
            snapshot_bytes=snapshot_bytes,
            snapshot_sha256=hashlib.sha256(snapshot_bytes).hexdigest(),
            previous_record_digest=previous_digest,
            recorded_at=recorded_at or NOW + timedelta(seconds=revision),
            authority_id=self.authority.authority_id,
            authority_revision=self.authority.revision,
            authority_snapshot_digest=self.authority.snapshot_digest,
            signature_algorithm="rsa-pkcs1v15-sha256",
            signature=b"placeholder",
        )
        signed = self.authority_key.sign(
            trust_policy_snapshot_record_signing_bytes(placeholder),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return replace(placeholder, signature=signature if signature is not None else signed)

    def _checkpoint(
        self,
        records: tuple[TrustPolicySnapshotHistoryRecord, ...],
    ) -> TrustPolicyHistoryAnchorCheckpoint:
        head = records[-1]
        placeholder = TrustPolicyHistoryAnchorCheckpoint(
            policy_id=head.policy_id,
            first_revision=records[0].revision,
            head_revision=head.revision,
            head_record_digest=head.record_digest,
            head_snapshot_sha256=head.snapshot_sha256,
            created_at=NOW + timedelta(hours=1),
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

    def _append_chain(self, count: int = 2) -> tuple[TrustPolicySnapshotHistoryRecord, ...]:
        records = []
        previous = None
        for revision in range(7, 7 + count):
            record = self._record(revision, previous)
            self.store.append(record, authority_snapshot=self.authority)
            records.append(record)
            previous = record.record_digest
        return tuple(records)

    def test_append_survives_restart_and_verifies_external_checkpoint(self):
        records = self._append_chain(3)
        reopened = SQLiteTrustPolicySnapshotHistoryStore(self.database)
        result = reopened.verify_history(
            self.policy_id,
            trusted_checkpoint=self._checkpoint(records),
            authority_snapshot=self.authority,
        )
        self.assertEqual(result.status.value, "VERIFIED")
        self.assertEqual(result.verified_record_count, 3)
        self.assertTrue(reopened.local_only)

    def test_exact_duplicate_append_is_idempotent(self):
        record = self._record(7)
        self.assertTrue(self.store.append(record, authority_snapshot=self.authority))
        self.assertFalse(self.store.append(record, authority_snapshot=self.authority))
        self.assertEqual(len(self.store.load_history(self.policy_id).records), 1)

    def test_same_revision_with_different_content_is_rejected(self):
        record = self._record(7)
        self.store.append(record, authority_snapshot=self.authority)
        changed = self._record(7, recorded_at=record.recorded_at + timedelta(seconds=1))
        with self.assertRaises(SQLiteTrustPolicyHistoryError):
            self.store.append(changed, authority_snapshot=self.authority)

    def test_first_record_must_not_have_previous_digest(self):
        record = self._record(7, "a" * 64)
        with self.assertRaises(SQLiteTrustPolicyHistoryError):
            self.store.append(record, authority_snapshot=self.authority)
        self.assertEqual(len(self.store.load_history(self.policy_id).records), 0)

    def test_revision_gap_is_rejected(self):
        first = self._record(7)
        self.store.append(first, authority_snapshot=self.authority)
        gap = self._record(9, first.record_digest)
        with self.assertRaises(SQLiteTrustPolicyHistoryError):
            self.store.append(gap, authority_snapshot=self.authority)

    def test_revision_rollback_is_rejected(self):
        later = self._record(8)
        self.store.append(later, authority_snapshot=self.authority)
        older = self._record(7)
        with self.assertRaises(SQLiteTrustPolicyHistoryError):
            self.store.append(older, authority_snapshot=self.authority)

    def test_previous_record_digest_must_match_latest_record(self):
        first = self._record(7)
        self.store.append(first, authority_snapshot=self.authority)
        second = self._record(8, "b" * 64)
        with self.assertRaises(SQLiteTrustPolicyHistoryError):
            self.store.append(second, authority_snapshot=self.authority)

    def test_record_timestamp_must_not_move_backwards(self):
        first = self._record(7, recorded_at=NOW + timedelta(seconds=20))
        self.store.append(first, authority_snapshot=self.authority)
        second = self._record(8, first.record_digest, recorded_at=NOW + timedelta(seconds=10))
        with self.assertRaises(SQLiteTrustPolicyHistoryError):
            self.store.append(second, authority_snapshot=self.authority)

    def test_invalid_authority_signature_is_rejected_before_insert(self):
        record = self._record(7)
        changed = replace(record, signature=b"x" * len(record.signature))
        with self.assertRaises(TimeAuthorityIntegrityError):
            self.store.append(changed, authority_snapshot=self.authority)
        self.assertEqual(len(self.store.load_history(self.policy_id).records), 0)

    def test_snapshot_policy_identity_must_match_history_record(self):
        policy = self._policy(7, policy_id="different-policy")
        raw = _policy_snapshot_bytes(policy)
        placeholder = TrustPolicySnapshotHistoryRecord(
            policy_id=self.policy_id,
            revision=7,
            snapshot_bytes=raw,
            snapshot_sha256=hashlib.sha256(raw).hexdigest(),
            previous_record_digest=None,
            recorded_at=NOW + timedelta(seconds=7),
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
        malformed = replace(placeholder, signature=signature)
        with self.assertRaises(SQLiteTrustPolicyHistoryError):
            self.store.append(malformed, authority_snapshot=self.authority)

    def test_histories_are_isolated_by_policy_id(self):
        primary = self._record(7)
        secondary = self._record(7, policy_id="second-policy")
        self.store.append(primary, authority_snapshot=self.authority)
        self.store.append(secondary, authority_snapshot=self.authority)
        self.assertEqual(len(self.store.load_history(self.policy_id).records), 1)
        self.assertEqual(len(self.store.load_history("second-policy").records), 1)

    def test_concurrent_exact_appends_create_one_revision(self):
        record = self._record(7)
        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(
                executor.map(
                    lambda _index: self.store.append(record, authority_snapshot=self.authority),
                    range(8),
                )
            )
        self.assertEqual(sum(results), 1)
        self.assertEqual(len(self.store.load_history(self.policy_id).records), 1)

    def test_sql_update_is_blocked_by_append_only_trigger(self):
        record = self._record(7)
        self.store.append(record, authority_snapshot=self.authority)
        db = sqlite3.connect(self.database)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(
                    "UPDATE trust_policy_snapshot_history SET authority_id='changed' WHERE policy_id=?",
                    (self.policy_id,),
                )
        finally:
            db.close()

    def test_sql_delete_is_blocked_by_append_only_trigger(self):
        record = self._record(7)
        self.store.append(record, authority_snapshot=self.authority)
        db = sqlite3.connect(self.database)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(
                    "DELETE FROM trust_policy_snapshot_history WHERE policy_id=?",
                    (self.policy_id,),
                )
        finally:
            db.close()

    def test_persisted_snapshot_row_tampering_is_detected(self):
        record = self._record(7)
        self.store.append(record, authority_snapshot=self.authority)
        db = sqlite3.connect(self.database)
        try:
            db.execute("DROP TRIGGER policy_history_no_update")
            db.execute(
                "UPDATE trust_policy_snapshot_history SET snapshot_bytes=? WHERE policy_id=?",
                (sqlite3.Binary(b"tampered"), self.policy_id),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaises(SQLiteTrustPolicyHistoryError):
            self.store.load_history(self.policy_id)

    def test_old_database_backup_is_detected_against_external_head_checkpoint(self):
        first = self._record(7)
        self.store.append(first, authority_snapshot=self.authority)
        backup_path = Path(self.temp.name) / "old-backup.sqlite3"
        source = sqlite3.connect(self.database)
        backup = sqlite3.connect(backup_path)
        try:
            source.backup(backup)
        finally:
            backup.close()
            source.close()

        second = self._record(8, first.record_digest)
        self.store.append(second, authority_snapshot=self.authority)
        current_checkpoint = self._checkpoint((first, second))
        restored = SQLiteTrustPolicySnapshotHistoryStore(backup_path)
        result = restored.verify_history(
            self.policy_id,
            trusted_checkpoint=current_checkpoint,
            authority_snapshot=self.authority,
        )
        self.assertEqual(result.status.value, "REVISION_ROLLBACK")
        self.assertEqual(result.decision.value, "QUARANTINE_REQUIRED")

    def test_checkpoint_and_authority_are_not_persisted_in_sqlite(self):
        records = self._append_chain(1)
        checkpoint = self._checkpoint(records)
        result = self.store.verify_history(
            self.policy_id,
            trusted_checkpoint=checkpoint,
            authority_snapshot=self.authority,
        )
        self.assertEqual(result.status.value, "VERIFIED")
        db = sqlite3.connect(self.database)
        try:
            names = {
                row[0]
                for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
            }
        finally:
            db.close()
        self.assertEqual(names, {"trust_policy_snapshot_history"})

    def test_memory_database_is_rejected_for_restartable_store(self):
        with self.assertRaises(SQLiteTrustPolicyHistoryError):
            SQLiteTrustPolicySnapshotHistoryStore(":memory:")


if __name__ == "__main__":
    unittest.main()
