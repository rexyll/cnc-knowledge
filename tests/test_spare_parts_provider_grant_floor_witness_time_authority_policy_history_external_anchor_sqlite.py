from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_reference import (
    AnchorError, Commit, digest,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_sqlite import (
    SQLiteClientRequestJournal, SQLiteExternalMonotonicRoot, SQLiteRootContinuityAnchor,
)


class DurableExternalAnchorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root_path = Path(self.tmp.name) / "root.sqlite"
        self.cont_path = Path(self.tmp.name) / "continuity.sqlite"
        self.journal_path = Path(self.tmp.name) / "client.sqlite"
        self.root = SQLiteExternalMonotonicRoot(self.root_path, "root-A")
        self.continuity = SQLiteRootContinuityAnchor(self.cont_path, "continuity-A")
        self.journal = SQLiteClientRequestJournal(self.journal_path)
        self.zero = "0" * 64
        self.request = {"operation": "ADVANCE", "checkpoint": "cp-001"}
        self.request_digest = self.journal.prepare("req-001", self.request)
        self.commit = Commit(1, 1, "req-001", self.request_digest, "a" * 64,
            digest("TAI-EXTERNAL-ENVELOPE-v1", b"envelope-001"), self.zero, 1)

    def tearDown(self):
        self.tmp.cleanup()

    def test_root_cas_and_request_outcome_survive_reopen(self):
        self.root.append_cas(self.commit, expected_sequence=0,
            expected_record_digest=self.zero, expected_epoch=1)
        reopened = SQLiteExternalMonotonicRoot(self.root_path, "root-A")
        self.assertEqual(reopened.head().sequence, 1)
        self.assertEqual(reopened.get_request("req-001", self.request_digest), self.commit)

    def test_root_rejects_identity_or_epoch_reconfiguration(self):
        with self.assertRaisesRegex(AnchorError, "ROOT_IDENTITY_OR_EPOCH_MISMATCH"):
            SQLiteExternalMonotonicRoot(self.root_path, "root-B")
        with self.assertRaisesRegex(AnchorError, "ROOT_IDENTITY_OR_EPOCH_MISMATCH"):
            SQLiteExternalMonotonicRoot(self.root_path, "root-A", epoch=2)

    def test_root_idempotent_replay_returns_original(self):
        self.root.append_cas(self.commit, expected_sequence=0,
            expected_record_digest=self.zero, expected_epoch=1)
        self.assertEqual(self.root.append_cas(self.commit, expected_sequence=0,
            expected_record_digest=self.zero, expected_epoch=1), self.commit)

    def test_root_rejects_reused_request_id_with_new_payload(self):
        self.root.append_cas(self.commit, expected_sequence=0,
            expected_record_digest=self.zero, expected_epoch=1)
        altered = Commit(1, 1, "req-001", "b" * 64, "a" * 64,
            self.commit.envelope_digest, self.zero, 1)
        with self.assertRaisesRegex(AnchorError, "IDEMPOTENCY_KEY_REUSE"):
            self.root.append_cas(altered, expected_sequence=0,
                expected_record_digest=self.zero, expected_epoch=1)

    def test_root_rejects_stale_cas(self):
        self.root.append_cas(self.commit, expected_sequence=0,
            expected_record_digest=self.zero, expected_epoch=1)
        next_commit = Commit(1, 2, "req-002", "c" * 64, "b" * 64,
            "d" * 64, "a" * 64, 2)
        with self.assertRaisesRegex(AnchorError, "CAS_CONFLICT"):
            self.root.append_cas(next_commit, expected_sequence=0,
                expected_record_digest=self.zero, expected_epoch=1)

    def test_continuity_proof_survives_reopen_and_is_idempotent(self):
        self.root.append_cas(self.commit, expected_sequence=0,
            expected_record_digest=self.zero, expected_epoch=1)
        proof = self.continuity.append(self.commit)
        reopened = SQLiteRootContinuityAnchor(self.cont_path, "continuity-A")
        self.assertEqual(reopened.verify(self.commit), proof)
        self.assertEqual(reopened.append(self.commit), proof)

    def test_continuity_rejects_gap_and_conflicting_commit(self):
        gap = Commit(1, 2, "req-002", "b" * 64, "b" * 64, "c" * 64, "a" * 64, 2)
        with self.assertRaisesRegex(AnchorError, "CONTINUITY_PROOF_INCOMPLETE"):
            self.continuity.append(gap)
        self.continuity.append(self.commit)
        fork = Commit(1, 1, "req-001", self.request_digest, "f" * 64,
            self.commit.envelope_digest, self.zero, 1)
        with self.assertRaisesRegex(AnchorError, "TRUST_DOMAIN_CONFLICT"):
            self.continuity.append(fork)

    def test_client_journal_persists_exact_request_bytes_and_state(self):
        self.journal.mark_root_committed("req-001", 1)
        reopened = SQLiteClientRequestJournal(self.journal_path)
        row = reopened.get("req-001")
        self.assertEqual(row["state"], "ROOT_COMMITTED")
        self.assertEqual(row["request_bytes"], b'{"checkpoint":"cp-001","operation":"ADVANCE"}')

    def test_client_journal_rejects_request_id_reuse(self):
        with self.assertRaisesRegex(AnchorError, "IDEMPOTENCY_KEY_REUSE"):
            self.journal.prepare("req-001", {"operation": "DIFFERENT"})

    def test_client_journal_requires_ordered_acknowledgement(self):
        self.journal.mark_root_committed("req-001", 1)
        self.journal.mark_acknowledged("req-001", 1, 1)
        self.assertEqual(self.journal.get("req-001")["state"], "ACKNOWLEDGED")
        with self.assertRaisesRegex(AnchorError, "JOURNAL_TRANSITION_CONFLICT"):
            self.journal.mark_acknowledged("req-001", 2, 2)

    def test_persistent_file_paths_are_required(self):
        with self.assertRaisesRegex(AnchorError, "PERSISTENT_DATABASE_REQUIRED"):
            SQLiteClientRequestJournal(":memory:")


if __name__ == "__main__":
    unittest.main()
