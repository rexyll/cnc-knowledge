from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_reference import AnchorError, Commit, digest
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_sqlite import SQLiteClientRequestJournal, SQLiteExternalMonotonicRoot, SQLiteRootContinuityAnchor
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_recovery import ExternalAnchorRecoveryCoordinator


class ExternalAnchorRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root_path, self.cont_path, self.journal_path = base/"root.db", base/"cont.db", base/"journal.db"
        self.root = SQLiteExternalMonotonicRoot(self.root_path, "root-A")
        self.cont = SQLiteRootContinuityAnchor(self.cont_path, "continuity-A")
        self.journal = SQLiteClientRequestJournal(self.journal_path)
        self.coordinator = ExternalAnchorRecoveryCoordinator(self.root, self.cont, self.journal)
        self.zero = "0"*64

    def tearDown(self):
        self.tmp.cleanup()

    def prepare_commit(self, request_id="req-1", request=None, mark=True):
        request = request or {"action":"advance","id":request_id}
        rd = self.journal.prepare(request_id, request)
        raw = b"envelope"
        c = Commit(1, 1, request_id, rd, "a"*64,
                   digest("TAI-EXTERNAL-ENVELOPE-v1", raw), self.zero, 1)
        self.root.append_cas(c, expected_sequence=0, expected_record_digest=self.zero, expected_epoch=1)
        if mark:
            return c
        return c

    def test_prepared_without_root_commit_remains_retryable(self):
        self.journal.prepare("req-1", {"x":1})
        result = self.coordinator.recover("req-1")
        self.assertEqual(result["status"], "RETRYABLE_NOT_COMMITTED")
        self.assertEqual(self.journal.get("req-1")["state"], "PREPARED")

    def test_root_commit_with_prepared_journal_is_recovered(self):
        c = self.prepare_commit()
        result = self.coordinator.recover("req-1")
        self.assertEqual(result["status"], "RECOVERED_ACKNOWLEDGED")
        self.assertEqual(self.journal.get("req-1")["state"], "ACKNOWLEDGED")
        self.assertEqual(self.cont.verify(c).root_position, 1)

    def test_root_commit_without_continuity_is_completed(self):
        c = self.prepare_commit()
        self.journal.mark_root_committed("req-1", c.root_position)
        self.assertEqual(self.coordinator.recover("req-1")["status"], "RECOVERED_ACKNOWLEDGED")

    def test_existing_continuity_with_stale_journal_is_acknowledged(self):
        c = self.prepare_commit()
        self.cont.append(c)
        self.assertEqual(self.coordinator.recover("req-1")["status"], "RECOVERED_ACKNOWLEDGED")

    def test_recovery_is_idempotent(self):
        self.prepare_commit()
        self.coordinator.recover("req-1")
        self.assertEqual(self.coordinator.recover("req-1")["status"], "ALREADY_ACKNOWLEDGED")

    def test_request_digest_conflict_fails_closed(self):
        self.prepare_commit()
        with self.assertRaisesRegex(AnchorError, "IDEMPOTENCY_KEY_REUSE"):
            self.root.get_request("req-1", "f"*64)

    def test_continuity_ahead_of_root_fails_closed(self):
        self.journal.prepare("req-1", {"x":1})
        fake = Commit(1,1,"other","b"*64,"a"*64,"c"*64,self.zero,1)
        self.cont.append(fake)
        with self.assertRaisesRegex(AnchorError, "CONTINUITY_AHEAD_OF_ROOT"):
            self.coordinator.recover("req-1")

    def test_root_ahead_continuity_backfills_complete_range(self):
        c1=self.prepare_commit("req-1", {"x":1})
        rd=self.journal.prepare("req-2", {"x":2})
        c2=Commit(1,2,"req-2",rd,"b"*64,"d"*64,"a"*64,2)
        self.root.append_cas(c2, expected_sequence=1, expected_record_digest="a"*64, expected_epoch=1)
        result=self.coordinator.recover("req-2")
        self.assertEqual(result["continuity_position"],2)
        self.assertEqual(len(self.cont.get_proofs()),2)

    def test_root_chain_fork_fails_closed(self):
        c=self.prepare_commit()
        db=self.root_path
        import sqlite3
        con=sqlite3.connect(db)
        con.execute("UPDATE anchor_root_commits SET previous_record_digest=? WHERE root_position=1",("f"*64,))
        con.commit(); con.close()
        with self.assertRaisesRegex(AnchorError, "ROOT_LOG_CHAIN_INVALID"):
            self.coordinator.recover("req-1")

    def test_acknowledged_journal_with_missing_root_is_rollback(self):
        c=self.prepare_commit()
        self.cont.append(c)
        self.journal.mark_root_committed("req-1",1)
        self.journal.mark_acknowledged("req-1",1,1)
        import sqlite3
        con=sqlite3.connect(self.root_path); con.execute("DELETE FROM anchor_root_requests"); con.execute("DELETE FROM anchor_root_commits"); con.commit(); con.close()
        with self.assertRaisesRegex(AnchorError, "ROOT_COMMIT_MISSING"):
            self.coordinator.recover("req-1")

    def test_acknowledged_journal_with_missing_continuity_detects_rollback(self):
        c=self.prepare_commit()
        self.cont.append(c)
        self.journal.mark_root_committed("req-1",1)
        self.journal.mark_acknowledged("req-1",1,1)
        import sqlite3
        con=sqlite3.connect(self.cont_path); con.execute("DELETE FROM anchor_continuity_proofs"); con.commit(); con.close()
        with self.assertRaisesRegex(AnchorError, "ACKNOWLEDGEMENT_ROLLBACK_DETECTED"):
            self.coordinator.recover("req-1")

    def test_root_identity_epoch_mismatch_is_rejected(self):
        with self.assertRaisesRegex(AnchorError, "ROOT_IDENTITY_OR_EPOCH_MISMATCH"):
            SQLiteExternalMonotonicRoot(self.root_path, "root-A", epoch=2)

    def test_partial_recovery_can_restart(self):
        c=self.prepare_commit()
        self.journal.mark_root_committed("req-1",1)
        self.cont.append(c)
        self.root=SQLiteExternalMonotonicRoot(self.root_path,"root-A")
        self.cont=SQLiteRootContinuityAnchor(self.cont_path,"continuity-A")
        self.journal=SQLiteClientRequestJournal(self.journal_path)
        self.coordinator=ExternalAnchorRecoveryCoordinator(self.root,self.cont,self.journal)
        self.assertEqual(self.coordinator.recover("req-1")["status"],"RECOVERED_ACKNOWLEDGED")


if __name__ == "__main__":
    unittest.main()
