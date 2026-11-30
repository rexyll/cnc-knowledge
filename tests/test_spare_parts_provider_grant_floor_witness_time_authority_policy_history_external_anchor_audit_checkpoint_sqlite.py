from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_audit_checkpoint import (
    AuditCheckpointError, Ed25519AuditCheckpointSigner,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_audit_checkpoint_sqlite import (
    SQLiteAuditCheckpointStore,
)


class PersistentAuditCheckpointStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.directory = Path(self.tmp.name)
        self.database = self.directory / "audit-checkpoints.sqlite"
        self.signer = Ed25519AuditCheckpointSigner(
            "audit-signer-A", 1, "key-A",
            Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33))),
        )
        self.trust = self.signer.trust()
        self.store = SQLiteAuditCheckpointStore(self.database, self.trust)
        self.snapshot = {
            "root_id": "root-A",
            "root_generation": 1,
            "root_position": 0,
            "root_sequence": 0,
            "root_record_digest": "0" * 64,
            "continuity_id": "continuity-A",
            "continuity_position": 0,
            "continuity_commit_digest": "0" * 64,
            "audit_position": 0,
            "audit_head_digest": "0" * 64,
        }

    def tearDown(self):
        self.tmp.cleanup()

    def checkpoint(self, sequence=1, previous="0" * 64):
        return self.signer.sign(
            self.snapshot, checkpoint_sequence=sequence,
            previous_checkpoint_digest=previous,
        )

    def test_exact_checkpoint_head_survives_reopen(self):
        raw = self.checkpoint()
        appended = self.store.append(raw, expected_sequence=0)
        reopened = SQLiteAuditCheckpointStore(self.database, self.trust)
        head = reopened.head()
        self.assertEqual(head.envelope, raw)
        self.assertEqual(head.checkpoint_digest, appended.checkpoint_digest)
        self.assertEqual(len(reopened.history()), 1)

    def test_sequence_chain_and_compare_and_swap(self):
        first = self.store.append(self.checkpoint(), expected_sequence=0)
        second_raw = self.checkpoint(2, first.checkpoint_digest)
        self.store.append(second_raw, expected_sequence=1)
        with self.assertRaisesRegex(AuditCheckpointError, "CHECKPOINT_CAS_CONFLICT"):
            self.store.append(second_raw, expected_sequence=0)
        wrong_chain = self.checkpoint(3, "f" * 64)
        with self.assertRaisesRegex(AuditCheckpointError, "CHECKPOINT_SEQUENCE_OR_CHAIN_INVALID"):
            self.store.append(wrong_chain, expected_sequence=2)
        self.assertEqual(self.store.head().claims["checkpoint_sequence"], 2)

    def test_two_store_instances_allow_only_current_cas(self):
        stale = SQLiteAuditCheckpointStore(self.database, self.trust)
        self.store.append(self.checkpoint(), expected_sequence=0)
        with self.assertRaisesRegex(AuditCheckpointError, "CHECKPOINT_CAS_CONFLICT"):
            stale.append(self.checkpoint(), expected_sequence=0)

    def test_import_of_older_checkpoint_is_rejected(self):
        first_raw = self.checkpoint()
        first = self.store.append(first_raw, expected_sequence=0)
        second = self.checkpoint(2, first.checkpoint_digest)
        self.store.append(second, expected_sequence=1)
        with self.assertRaisesRegex(AuditCheckpointError, "CHECKPOINT_STORE_ROLLBACK"):
            self.store.verify_import_against_head(first_raw)
        self.assertEqual(
            self.store.verify_import_against_head(second).checkpoint_digest,
            self.store.head().checkpoint_digest,
        )

    def test_store_is_pinned_to_original_trust_snapshot(self):
        self.store.append(self.checkpoint(), expected_sequence=0)
        other_signer = Ed25519AuditCheckpointSigner(
            "audit-signer-B", 1, "key-B",
            Ed25519PrivateKey.from_private_bytes(bytes(range(2, 34))),
        )
        with self.assertRaisesRegex(AuditCheckpointError, "CHECKPOINT_TRUST_PIN_MISMATCH"):
            SQLiteAuditCheckpointStore(self.database, other_signer.trust())

    def test_persisted_envelope_tamper_fails_closed(self):
        self.store.append(self.checkpoint(), expected_sequence=0)
        db = sqlite3.connect(self.database)
        try:
            db.execute(
                "UPDATE audit_checkpoint_store_records SET envelope=? WHERE checkpoint_sequence=1",
                (b"{}",),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaises(AuditCheckpointError):
            SQLiteAuditCheckpointStore(self.database, self.trust)

    def test_uninitialized_import_is_rejected(self):
        with self.assertRaisesRegex(AuditCheckpointError, "CHECKPOINT_STORE_UNINITIALIZED"):
            self.store.verify_import_against_head(self.checkpoint())

    def test_memory_database_is_rejected(self):
        with self.assertRaisesRegex(AuditCheckpointError, "PERSISTENT_DATABASE_REQUIRED"):
            SQLiteAuditCheckpointStore(":memory:", self.trust)

    def test_checkpoint_signature_is_verified_before_persistence(self):
        invalid = bytearray(self.checkpoint())
        invalid[-3] = ord("A") if invalid[-3] != ord("A") else ord("B")
        with self.assertRaises(AuditCheckpointError):
            self.store.append(bytes(invalid), expected_sequence=0)
        self.assertIsNone(self.store.head())

    def test_common_database_snapshot_rollback_is_not_detected(self):
        first = self.store.append(self.checkpoint(), expected_sequence=0)
        backup = self.directory / "old-snapshot.sqlite"
        source = sqlite3.connect(self.database)
        destination = sqlite3.connect(backup)
        try:
            source.backup(destination)
        finally:
            destination.close()
            source.close()

        self.store.append(self.checkpoint(2, first.checkpoint_digest), expected_sequence=1)
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(self.database) + suffix)
            if sidecar.exists():
                sidecar.unlink()
        os.replace(backup, self.database)

        restored = SQLiteAuditCheckpointStore(self.database, self.trust)
        self.assertEqual(restored.head().claims["checkpoint_sequence"], 1)
        # The test records a known limitation: a mutually consistent old snapshot
        # cannot prove that a later checkpoint once existed outside this database.

if __name__ == "__main__":
    unittest.main()
