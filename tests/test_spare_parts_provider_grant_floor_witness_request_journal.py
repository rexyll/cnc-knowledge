from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from scripts.spare_parts_provider_grant_floor_witness_request_journal import (
    RequestJournalConflict,
    RequestJournalCorruption,
    RequestJournalError,
    SQLiteClientRequestJournal,
)

WITNESS = "witness-round110"
NAMESPACE = "/cnc/migration/isolated/round110-journal/"
PAYLOAD = {
    "expected_absent": True,
    "state": {
        "checkpoint_digest": "a" * 64,
        "pending_transition_id": None,
        "pending_attestation_digest": None,
        "pending_expected_checkpoint_digest": None,
    },
}


class SQLiteClientRequestJournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "client-request-journal.sqlite3"
        self.journal = SQLiteClientRequestJournal(self.path)

    def tearDown(self):
        self.journal.close()
        self.temp.cleanup()

    def prepare(self, request_id="request-110-1", payload=None):
        return self.journal.prepare_request(
            request_id=request_id, operation="Initialize", witness_id=WITNESS,
            namespace_id=NAMESPACE, payload=payload or PAYLOAD,
        )

    def test_prepare_persists_exact_canonical_request_before_send(self):
        item = self.prepare()
        self.assertEqual(item.state, "PENDING")
        self.assertEqual(item.event_count, 1)
        self.assertNotIn(b'"request_id"', item.canonical_request)
        self.assertEqual(self.journal.list_unresolved(), (item,))
        self.assertTrue(self.journal.verify_integrity(item.request_id))

    def test_same_request_id_same_payload_is_idempotent_but_changed_payload_is_rejected(self):
        first = self.prepare()
        replay = self.prepare()
        self.assertEqual(first, replay)
        changed = dict(PAYLOAD)
        changed["expected_absent"] = False
        with self.assertRaisesRegex(RequestJournalConflict, "IDEMPOTENCY_KEY_REUSE"):
            self.prepare(payload=changed)
        self.assertEqual(self.journal.get_request(first.request_id), first)

    def test_unknown_outcome_survives_reopen_and_exact_retry_requires_proof(self):
        item = self.prepare()
        unknown = self.journal.mark_outcome_unknown(item.request_id, reason="response timeout")
        self.assertEqual(unknown.state, "OUTCOME_UNKNOWN")
        self.journal.close()
        self.journal = SQLiteClientRequestJournal(self.path)
        recovered = self.journal.get_request(item.request_id)
        self.assertEqual(recovered.canonical_request, item.canonical_request)
        self.assertEqual(recovered.request_digest, item.request_digest)
        with self.assertRaises(RequestJournalError):
            self.journal.authorize_exact_retry(item.request_id, service_proved_not_committed=False)
        pending = self.journal.authorize_exact_retry(item.request_id, service_proved_not_committed=True)
        self.assertEqual(pending.state, "PENDING")
        self.assertEqual(pending.canonical_request, item.canonical_request)
        self.assertEqual(pending.request_digest, item.request_digest)
        self.assertTrue(self.journal.verify_integrity(item.request_id))

    def test_committed_receipt_is_terminal_and_idempotent(self):
        item = self.prepare()
        committed = self.journal.mark_committed(item.request_id, receipt_digest="b" * 64)
        self.assertEqual(committed.state, "COMMITTED")
        self.assertEqual(committed.receipt_digest, "b" * 64)
        self.assertEqual(self.journal.mark_committed(item.request_id, receipt_digest="b" * 64), committed)
        with self.assertRaises(RequestJournalConflict):
            self.journal.mark_committed(item.request_id, receipt_digest="c" * 64)
        with self.assertRaises(RequestJournalConflict):
            self.journal.mark_outcome_unknown(item.request_id, reason="late timeout")
        self.assertEqual(self.journal.list_unresolved(), ())

    def test_rejected_request_is_terminal(self):
        item = self.prepare()
        rejected = self.journal.mark_rejected(item.request_id, reason="authorization denied")
        self.assertEqual(rejected.state, "REJECTED")
        self.assertEqual(rejected.rejection_reason, "authorization denied")
        with self.assertRaises(RequestJournalConflict):
            self.journal.authorize_exact_retry(item.request_id, service_proved_not_committed=True)

    def test_update_and_delete_triggers_protect_request_and_event_rows(self):
        item = self.prepare()
        with self.assertRaises(sqlite3.IntegrityError):
            self.journal._db.execute(
                "UPDATE journal_requests SET request_digest=? WHERE request_id=?",
                ("f" * 64, item.request_id),
            )
        with self.assertRaises(sqlite3.IntegrityError):
            self.journal._db.execute(
                "DELETE FROM journal_events WHERE request_id=?", (item.request_id,)
            )

    def test_request_row_tampering_is_detected(self):
        item = self.prepare()
        self.journal._db.execute("DROP TRIGGER journal_requests_no_update")
        self.journal._db.execute(
            "UPDATE journal_requests SET canonical_request=? WHERE request_id=?",
            (b'{"forged":true}', item.request_id),
        )
        with self.assertRaises(RequestJournalCorruption):
            self.journal.verify_integrity(item.request_id)

    def test_event_chain_tampering_is_detected(self):
        item = self.prepare()
        self.journal._db.execute("DROP TRIGGER journal_events_no_update")
        self.journal._db.execute(
            "UPDATE journal_events SET state='COMMITTED' WHERE request_id=? AND sequence=1",
            (item.request_id,),
        )
        with self.assertRaises(RequestJournalCorruption):
            self.journal.verify_integrity(item.request_id)

    def test_rejects_invalid_namespace_operation_and_receipt_digest(self):
        with self.assertRaises(RequestJournalError):
            self.journal.prepare_request(
                request_id="bad-ns", operation="Initialize", witness_id=WITNESS,
                namespace_id="/cnc/production/", payload=PAYLOAD,
            )
        with self.assertRaises(RequestJournalError):
            self.journal.prepare_request(
                request_id="bad-op", operation="Delete", witness_id=WITNESS,
                namespace_id=NAMESPACE, payload=PAYLOAD,
            )
        item = self.prepare()
        with self.assertRaises(RequestJournalError):
            self.journal.mark_committed(item.request_id, receipt_digest="NOT-A-DIGEST")

    def test_concurrent_duplicate_prepare_has_one_immutable_request(self):
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: self.prepare("shared-request"), range(8)))
        self.assertTrue(all(result == results[0] for result in results))
        self.assertEqual(results[0].event_count, 1)
        self.assertTrue(self.journal.verify_integrity())


    def test_journal_digest_matches_service_request_digest_contract(self):
        from scripts.spare_parts_provider_grant_floor_witness_service import InMemoryMonotonicityWitnessService
        item = self.prepare()
        service = InMemoryMonotonicityWitnessService()
        expected = service._request_digest("Initialize", WITNESS, NAMESPACE, PAYLOAD)
        self.assertEqual(item.request_digest, expected)


    def test_middle_event_deletion_is_detected(self):
        item = self.prepare()
        self.journal.mark_outcome_unknown(item.request_id, reason="response timeout")
        self.journal.authorize_exact_retry(item.request_id, service_proved_not_committed=True)
        self.journal._db.execute("DROP TRIGGER journal_events_no_delete")
        self.journal._db.execute(
            "DELETE FROM journal_events WHERE request_id=? AND sequence=2",
            (item.request_id,),
        )
        with self.assertRaises(RequestJournalCorruption):
            self.journal.verify_integrity(item.request_id)


    def test_event_deletion_after_trigger_bypass_is_detected(self):
        item = self.prepare()
        self.journal._db.execute("DROP TRIGGER journal_events_no_delete")
        self.journal._db.execute(
            "DELETE FROM journal_events WHERE request_id=? AND sequence=1", (item.request_id,)
        )
        with self.assertRaises(RequestJournalCorruption):
            self.journal.verify_integrity(item.request_id)


    def test_find_request_refuses_to_reuse_a_tampered_journal(self):
        item = self.prepare()
        self.journal._db.execute("DROP TRIGGER journal_events_no_update")
        self.journal._db.execute(
            "UPDATE journal_events SET details_json=? WHERE request_id=? AND sequence=1",
            (b'{"request_digest":"' + b"f" * 64 + b'"}', item.request_id),
        )
        with self.assertRaises(RequestJournalCorruption):
            self.journal.find_request(
                operation="Initialize", witness_id=WITNESS,
                namespace_id=NAMESPACE, payload=PAYLOAD,
            )


if __name__ == "__main__":
    unittest.main()
