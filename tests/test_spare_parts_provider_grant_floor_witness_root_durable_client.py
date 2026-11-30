from __future__ import annotations

import concurrent.futures
import tempfile
import unittest
from pathlib import Path

from scripts.spare_parts_provider_grant_floor_witness_root_commit_reference import (
    ImmutableEnvelopeArchive,
    RootCommitCoordinator,
    RootGenerationMismatch,
    SQLiteRootAuthority,
    SQLiteRootContinuityAnchor,
    SQLiteServingProjection,
    SimulatedCrash,
    ZERO,
)
from scripts.spare_parts_provider_grant_floor_witness_root_durable_client import (
    DurableRootCommitClient,
    RootClientContext,
    RootClientJournalConflict,
    RootClientJournalCorruption,
    SQLiteRootCommitClientJournal,
)

SERVICE_ID = "round112-root-service"
SERVICE_EPOCH = 12
CLUSTER_ID = "round112-root-cluster"
KEY_ID = "round112-candidate-key"
WITNESS = "witness-round112-root-client"
NAMESPACE = "/cnc/migration/isolated/round112-root-client/"
NAMESPACE_GENERATION = "generation-1"
CONTEXT = RootClientContext(
    service_id=SERVICE_ID,
    service_epoch=SERVICE_EPOCH,
    cluster_id=CLUSTER_ID,
    key_id=KEY_ID,
    trust_revision=4,
    policy_revision=7,
)


class DurableRootCommitClientTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self._open_environment()

    def _open_environment(self):
        self.root = SQLiteRootAuthority(
            self.directory / "root.sqlite3",
            service_id=SERVICE_ID,
            service_epoch=SERVICE_EPOCH,
            cluster_id=CLUSTER_ID,
            key_id=KEY_ID,
            trust_revision=4,
            policy_revision=7,
        )
        self.archive = ImmutableEnvelopeArchive(self.directory / "archive")
        self.continuity = SQLiteRootContinuityAnchor(self.directory / "continuity.sqlite3")
        self.projection = SQLiteServingProjection(self.directory / "projection.sqlite3")
        self.coordinator = RootCommitCoordinator(
            self.root, self.archive, self.continuity, self.projection
        )
        self.journal = SQLiteRootCommitClientJournal(
            self.directory / "root-client-journal.sqlite3"
        )
        self.client = DurableRootCommitClient(
            self.journal, self.coordinator, context=CONTEXT
        )

    def _reopen_environment(self):
        self.journal.close()
        self._open_environment()

    def tearDown(self):
        self.journal.close()
        self.temp.cleanup()

    def _submit(self, request_id="root-client-1", *, checkpoint="a" * 64, crash_at=None):
        return self.client.submit(
            request_id=request_id,
            witness_id=WITNESS,
            namespace_id=NAMESPACE,
            namespace_generation=NAMESPACE_GENERATION,
            operation="AdvanceCAS",
            expected_sequence=0,
            expected_record_digest=ZERO,
            payload={"checkpoint_digest": checkpoint, "reason": "synthetic-test"},
            crash_at=crash_at,
        )

    def test_persist_before_send_uses_exact_root_canonical_request_digest(self):
        item = self._submit()
        self.assertEqual(item.state, "COMMITTED")
        root_request = self.root._get_request(item.request_id)
        self.assertEqual(item.request_digest, root_request["request_digest"])
        self.assertEqual(item.canonical_request, __import__("rfc8785").dumps(root_request["request"]))
        self.assertEqual(root_request["status"], "ROOT_COMMITTED_PENDING_CONTINUITY")
        self.assertEqual(self.root.get_confirmed_head(
            WITNESS, NAMESPACE, NAMESPACE_GENERATION, self.continuity
        )[0], 1)
        self.assertTrue(self.journal.verify_integrity(item.request_id))

    def test_every_persisted_crash_window_recovers_after_client_restart(self):
        for index, point in enumerate((
            "after_prepare", "after_archive_write", "after_bind",
            "after_root_commit", "after_continuity_append", "after_projection",
        )):
            with self.subTest(crash_point=point):
                temporary = tempfile.TemporaryDirectory()
                original_directory = self.directory
                original_journal = self.journal
                self.directory = Path(temporary.name)
                self._open_environment()
                request_id = f"restart-{index}"
                with self.assertRaises(SimulatedCrash):
                    self._submit(request_id, checkpoint=hex(index + 10)[2:] * 64, crash_at=point)
                self.assertEqual(self.journal.get_request(request_id).state, "OUTCOME_UNKNOWN")
                self._reopen_environment()
                recovered = self.client.recover_request(request_id)
                self.assertEqual(recovered.state, "COMMITTED")
                self.assertEqual(self.root.get_head(
                    WITNESS, NAMESPACE, NAMESPACE_GENERATION
                )[0], 1)
                self.assertEqual(self.continuity.head()[0], 1)
                self.assertTrue(self.journal.verify_integrity(request_id))
                self.journal.close()
                self.directory = original_directory
                self._open_environment()
                original_journal.close()
                temporary.cleanup()

    def test_pending_root_commit_is_recovered_without_resubmitting_prepare(self):
        with self.assertRaises(SimulatedCrash):
            self._submit("pending-root-commit", crash_at="after_root_commit")
        self.assertEqual(
            self.root._get_request("pending-root-commit")["status"],
            "ROOT_COMMITTED_PENDING_CONTINUITY",
        )
        self._reopen_environment()

        def forbidden_submit(*args, **kwargs):
            raise AssertionError("a known Root request must not be submitted again")

        self.coordinator.submit = forbidden_submit
        recovered = self.client.recover_request("pending-root-commit")
        self.assertEqual(recovered.state, "COMMITTED")
        self.assertEqual(self.root.get_head(
            WITNESS, NAMESPACE, NAMESPACE_GENERATION
        )[0], 1)

    def test_root_get_request_is_first_and_unavailable_read_stays_unknown(self):
        item = self.journal.prepare_request(
            request_id="get-first-unavailable", context=CONTEXT,
            witness_id=WITNESS, namespace_id=NAMESPACE,
            namespace_generation=NAMESPACE_GENERATION, operation="AdvanceCAS",
            expected_sequence=0, expected_record_digest=ZERO,
            payload={"checkpoint_digest": "b" * 64},
        )
        original = self.root.get_request_status
        calls = []

        def unavailable(*args, **kwargs):
            calls.append("GetRequest")
            raise RuntimeError("synthetic Root transport outage")

        self.root.get_request_status = unavailable
        with self.assertRaisesRegex(RuntimeError, "transport outage"):
            self.client.recover_request(item.request_id)
        self.assertEqual(calls, ["GetRequest"])
        self.assertEqual(self.journal.get_request(item.request_id).state, "OUTCOME_UNKNOWN")
        self.assertEqual(self.root.get_head(
            WITNESS, NAMESPACE, NAMESPACE_GENERATION
        )[0], 0)
        self.root.get_request_status = original

    def test_old_generation_absence_cannot_authorize_retry(self):
        with self.assertRaises(SimulatedCrash):
            self._submit("old-generation-pending", crash_at="after_prepare")
        self.root.rotate_generation(
            new_service_epoch=SERVICE_EPOCH + 1,
            new_cluster_id="round112-root-cluster-v2",
        )
        with self.assertRaises(RootGenerationMismatch):
            self.client.recover_request("old-generation-pending")
        self.assertEqual(
            self.journal.get_request("old-generation-pending").state,
            "OUTCOME_UNKNOWN",
        )
        self.assertEqual(self.root.get_head(
            WITNESS, NAMESPACE, NAMESPACE_GENERATION
        )[0], 0)

    def test_same_request_replay_is_idempotent_and_changed_intent_is_rejected(self):
        first = self._submit("same-root-request")
        replay = self._submit("same-root-request")
        self.assertEqual(first.state, "COMMITTED")
        self.assertEqual(replay.request_digest, first.request_digest)
        with self.assertRaisesRegex(RootClientJournalConflict, "IDEMPOTENCY_KEY_REUSE"):
            self._submit("same-root-request", checkpoint="c" * 64)
        self.assertEqual(self.root.get_head(
            WITNESS, NAMESPACE, NAMESPACE_GENERATION
        )[0], 1)

    def test_root_cas_conflict_is_terminal_and_does_not_advance_twice(self):
        first = self._submit("cas-winner")
        second = self._submit("cas-loser", checkpoint="d" * 64)
        self.assertEqual(first.state, "COMMITTED")
        self.assertEqual(second.state, "REJECTED")
        self.assertEqual(self.root.get_head(
            WITNESS, NAMESPACE, NAMESPACE_GENERATION
        )[0], 1)
        self.assertEqual(self.continuity.head()[0], 1)

    def test_concurrent_duplicate_client_submission_is_idempotent(self):
        second_journal = SQLiteRootCommitClientJournal(
            self.directory / "root-client-journal.sqlite3"
        )
        second_client = DurableRootCommitClient(
            second_journal, self.coordinator, context=CONTEXT
        )
        args = {
            "request_id": "parallel-root-submit",
            "witness_id": WITNESS,
            "namespace_id": NAMESPACE,
            "namespace_generation": NAMESPACE_GENERATION,
            "operation": "AdvanceCAS",
            "expected_sequence": 0,
            "expected_record_digest": ZERO,
            "payload": {"checkpoint_digest": "e" * 64},
        }
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(
                    lambda client: client.submit(**args), (self.client, second_client)
                ))
            self.assertEqual([result.state for result in results], ["COMMITTED", "COMMITTED"])
            self.assertEqual(self.root.get_head(
                WITNESS, NAMESPACE, NAMESPACE_GENERATION
            )[0], 1)
            self.assertEqual(self.continuity.head()[0], 1)
        finally:
            second_journal.close()

    def test_client_journal_event_tampering_is_detected(self):
        item = self.journal.prepare_request(
            request_id="tamper-root-journal", context=CONTEXT,
            witness_id=WITNESS, namespace_id=NAMESPACE,
            namespace_generation=NAMESPACE_GENERATION, operation="AdvanceCAS",
            expected_sequence=0, expected_record_digest=ZERO,
            payload={"checkpoint_digest": "f" * 64},
        )
        self.journal._db.execute("DROP TRIGGER root_client_events_no_update")
        self.journal._db.execute(
            "UPDATE root_client_events SET details_json=? WHERE request_id=? AND sequence=1",
            (b'{"request_digest":"' + b"0" * 64 + b'"}', item.request_id),
        )
        with self.assertRaises(RootClientJournalCorruption):
            self.journal.verify_integrity(item.request_id)


if __name__ == "__main__":
    unittest.main()
