from __future__ import annotations

import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.spare_parts_provider_grant_floor_witness_root_commit_reference import (
    ImmutableEnvelopeArchive,
    RootCommitError,
    RootCommitIntegrityError,
    RootContinuityGap,
    RootContinuityAnchorIntegrityError,
    RootContinuityEvidenceConflict,
    RootBehindAnchorError,
    RootAnchorDivergenceError,
    RootLogIntegrityError,
    RootGenerationMismatch,
    RootContinuityFailureCode,
    RootContinuityBacklogState,
    RootContinuityReconciler,
    classify_root_continuity_failure,
    SQLiteRootAuthority,
    SQLiteRootContinuityAnchor,
    SQLiteServingProjection,
    SimulatedCrash,
    RootCommitCoordinator,
    ZERO,
)

SERVICE_ID = "round112-continuity-service"
SERVICE_EPOCH = 12
CLUSTER_ID = "round112-continuity-cluster"
WITNESS = "witness-round112-reconcile"
NAMESPACE = "/cnc/migration/isolated/round112-reconcile/"
GENERATION = "namespace-generation-1"


class RootContinuityReconcilerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.root_path = self.directory / "root.sqlite3"
        self.anchor_path = self.directory / "continuity.sqlite3"
        self.archive_path = self.directory / "archive"
        self.projection_path = self.directory / "projection.sqlite3"
        self._open_components()

    def tearDown(self):
        self.temp.cleanup()

    def _open_components(self):
        self.root = SQLiteRootAuthority(
            self.root_path, service_id=SERVICE_ID,
            service_epoch=SERVICE_EPOCH, cluster_id=CLUSTER_ID,
        )
        self.anchor = SQLiteRootContinuityAnchor(self.anchor_path)
        self.archive = ImmutableEnvelopeArchive(self.archive_path)
        self.projection = SQLiteServingProjection(self.projection_path)
        self.coordinator = RootCommitCoordinator(
            self.root, self.archive, self.anchor, self.projection
        )
        self.reconciler = RootContinuityReconciler(self.root, self.anchor)

    def _commit_root_only(self, request_id: str, marker: str) -> dict:
        sequence, digest = self.root.get_head(WITNESS, NAMESPACE, GENERATION)
        with self.assertRaises(SimulatedCrash):
            self.coordinator.submit(
                request_id=request_id,
                witness_id=WITNESS,
                namespace_id=NAMESPACE,
                namespace_generation=GENERATION,
                expected_sequence=sequence,
                expected_record_digest=digest,
                payload={"checkpoint_digest": marker * 64, "source": "synthetic"},
                crash_at="after_root_commit",
            )
        result = self.root._get_request(request_id)
        self.assertEqual(result["status"], "ROOT_COMMITTED_PENDING_CONTINUITY")
        return result

    def _create_backlog(self, count: int = 5) -> list[dict]:
        return [
            self._commit_root_only(f"pending-{index:02d}", chr(ord("a") + index))
            for index in range(count)
        ]

    def test_reconciles_only_one_bounded_batch_and_resumes_from_anchor_head(self):
        self._create_backlog(5)
        first = self.reconciler.run_once(batch_size=2)
        self.assertEqual(first.start_position, 0)
        self.assertEqual(first.end_position, 2)
        self.assertEqual(first.root_head_position, 5)
        self.assertEqual(first.reconciled_positions, (1, 2))
        self.assertEqual(first.remaining_commits, 3)
        self.assertTrue(first.more_pending)

        second = self.reconciler.run_once(batch_size=2)
        self.assertEqual(second.start_position, 2)
        self.assertEqual(second.end_position, 4)
        self.assertEqual(second.reconciled_positions, (3, 4))
        self.assertEqual(second.remaining_commits, 1)

        final = self.reconciler.run_once(batch_size=2)
        self.assertEqual(final.start_position, 4)
        self.assertEqual(final.end_position, 5)
        self.assertEqual(final.reconciled_positions, (5,))
        self.assertEqual(final.remaining_commits, 0)
        self.assertTrue(final.complete)
        self.assertEqual(self.anchor.verify_chain()[0], 5)
        self.assertEqual(self.root.verify_against_continuity(self.anchor)[0], 5)
        self.assertEqual(
            self.root.get_request_status(
                "pending-04", expected_service_id=SERVICE_ID,
                expected_service_epoch=SERVICE_EPOCH,
                expected_cluster_id=CLUSTER_ID, continuity=self.anchor,
            )["status"],
            "COMMITTED",
        )

    def test_empty_backlog_returns_complete_without_advancing(self):
        result = self.reconciler.run_once(batch_size=4)
        self.assertEqual(result.start_position, 0)
        self.assertEqual(result.end_position, 0)
        self.assertEqual(result.root_head_position, 0)
        self.assertEqual(result.reconciled_positions, ())
        self.assertTrue(result.complete)

    def test_restart_after_mid_batch_crash_resumes_at_first_unanchored_position(self):
        self._create_backlog(4)
        with self.assertRaisesRegex(SimulatedCrash, "position 2"):
            self.reconciler.run_once(batch_size=4, crash_after=2)
        self.assertEqual(self.anchor.head()[0], 2)

        # Reopen every SQLite-backed authority and resume from the durable anchor cursor.
        self._open_components()
        resumed = self.reconciler.run_once(batch_size=4)
        self.assertEqual(resumed.start_position, 2)
        self.assertEqual(resumed.end_position, 4)
        self.assertEqual(resumed.reconciled_positions, (3, 4))
        self.assertTrue(resumed.complete)
        self.assertEqual(self.anchor.verify_chain()[0], 4)

    def test_batch_size_and_crash_injection_bounds_are_enforced(self):
        with self.assertRaises(RootCommitError):
            self.reconciler.run_once(batch_size=0)
        with self.assertRaises(RootCommitError):
            self.reconciler.run_once(batch_size=1025)
        with self.assertRaises(RootCommitError):
            self.reconciler.run_once(batch_size=2, crash_after=3)
        with self.assertRaises(RootCommitError):
            self.reconciler.run_once(batch_size=2, crash_after=0)

    def test_direct_out_of_order_anchor_append_is_rejected_then_reconciler_repairs_in_order(self):
        first = self._commit_root_only("ordered-1", "a")
        second = self._commit_root_only("ordered-2", "b")
        second_proof = self.root.get_commit_proof("ordered-2")
        with self.assertRaises(RootContinuityGap):
            self.anchor.append(second_proof)
        self.assertEqual(self.anchor.head()[0], 0)

        result = self.reconciler.run_once(batch_size=2)
        self.assertEqual(result.reconciled_positions, (1, 2))
        self.assertEqual(self.anchor.get_entry(1)["commit_id"], first["request_id"])
        self.assertEqual(self.anchor.get_entry(2)["commit_id"], second["request_id"])

    def test_anchor_idempotency_requires_exact_commit_and_predecessor_evidence(self):
        self._commit_root_only("anchor-exact-replay", "a")
        proof = self.root.get_commit_proof("anchor-exact-replay")
        first = self.anchor.append(proof)
        replay = self.anchor.append(proof)
        self.assertEqual(first, replay)

        wrong_previous = dict(proof, previous_root_digest="f" * 64)
        with self.assertRaises(RootContinuityEvidenceConflict):
            self.anchor.append(wrong_previous)
        wrong_position = dict(proof, root_position=2)
        with self.assertRaises(RootCommitIntegrityError):
            self.anchor.append(wrong_position)
        self.assertEqual(self.anchor.head()[0], 1)

    def test_two_independent_reconcilers_converge_idempotently(self):
        self._create_backlog(8)
        second_root = SQLiteRootAuthority(
            self.root_path, service_id=SERVICE_ID,
            service_epoch=SERVICE_EPOCH, cluster_id=CLUSTER_ID,
        )
        second_anchor = SQLiteRootContinuityAnchor(self.anchor_path)
        second = RootContinuityReconciler(second_root, second_anchor)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(
                lambda reconciler: reconciler.run_once(batch_size=8),
                (self.reconciler, second),
            ))
        self.assertEqual(self.anchor.head()[0], 8)
        self.assertEqual(self.anchor.verify_chain()[0], 8)
        self.assertEqual(self.root.verify_against_continuity(self.anchor)[0], 8)
        self.assertTrue(all(result.end_position == 8 for result in results))

    def test_root_log_tampering_fails_before_any_anchor_write(self):
        self._commit_root_only("root-log-tamper", "a")
        with sqlite3.connect(self.root_path) as connection:
            connection.execute(
                "UPDATE root_log SET commit_digest=? WHERE position=1",
                ("f" * 64,),
            )
        with self.assertRaises(RootLogIntegrityError):
            self.reconciler.run_once(batch_size=4)
        self.assertEqual(self.anchor.head()[0], 0)

    def test_anchor_chain_tampering_fails_before_any_additional_write(self):
        self._commit_root_only("anchor-tamper-1", "a")
        self._commit_root_only("anchor-tamper-2", "b")
        self.anchor.append(self.root.get_commit_proof("anchor-tamper-1"))
        with sqlite3.connect(self.anchor_path) as connection:
            connection.execute(
                "UPDATE anchor_entries SET root_previous_digest=? WHERE position=1",
                ("f" * 64,),
            )
        with self.assertRaises(RootContinuityAnchorIntegrityError):
            self.reconciler.run_once(batch_size=4)
        self.assertEqual(self.anchor.head()[0], 1)

    def test_root_restore_behind_anchor_or_anchor_ahead_is_fail_closed(self):
        self._commit_root_only("restore-check", "a")
        self.reconciler.run_once(batch_size=1)
        # Rebuild a Root snapshot at position zero to model restoring a stale backup.
        empty_path = self.directory / "empty-root.sqlite3"
        empty = SQLiteRootAuthority(
            empty_path, service_id=SERVICE_ID,
            service_epoch=SERVICE_EPOCH, cluster_id=CLUSTER_ID,
        )
        with self.assertRaises(RootBehindAnchorError):
            empty.verify_against_continuity(self.anchor)

    def test_read_only_backlog_inspection_reports_pending_suffix_and_drained_state(self):
        self._create_backlog(3)
        pending = self.reconciler.inspect_backlog()
        self.assertEqual(pending.state, RootContinuityBacklogState.VERIFIED_BACKLOG)
        self.assertEqual(pending.root_head_position, 3)
        self.assertEqual(pending.anchor_head_position, 0)
        self.assertEqual(pending.pending_commits, 3)
        self.assertEqual(pending.first_unanchored_position, 1)
        self.assertEqual(pending.maximum_batch_size, 1024)
        self.assertFalse(pending.drained)
        with sqlite3.connect(self.anchor_path) as connection:
            self.assertEqual(connection.execute(
                "SELECT COUNT(*) FROM anchor_entries"
            ).fetchone()[0], 0)

        first_batch = self.reconciler.run_once(batch_size=2)
        self.assertEqual(first_batch.state, RootContinuityBacklogState.VERIFIED_BACKLOG)
        self.assertEqual(first_batch.first_unanchored_position, 3)
        drained = self.reconciler.run_once(batch_size=2)
        self.assertEqual(drained.state, RootContinuityBacklogState.VERIFIED_DRAINED)
        self.assertIsNone(drained.first_unanchored_position)
        final = self.reconciler.inspect_backlog()
        self.assertEqual(final.state, RootContinuityBacklogState.VERIFIED_DRAINED)
        self.assertEqual(final.pending_commits, 0)
        self.assertTrue(final.drained)

    def test_failure_classification_is_stable_and_never_authorizes_automatic_retry(self):
        failures = (
            (RootContinuityGap("gap"), RootContinuityFailureCode.CONTINUITY_GAP),
            (RootContinuityAnchorIntegrityError("anchor"), RootContinuityFailureCode.ANCHOR_CHAIN_INVALID),
            (RootContinuityEvidenceConflict("conflict"), RootContinuityFailureCode.ANCHOR_EVIDENCE_CONFLICT),
            (RootLogIntegrityError("root"), RootContinuityFailureCode.ROOT_LOG_INVALID),
            (RootBehindAnchorError("behind"), RootContinuityFailureCode.ROOT_BEHIND_ANCHOR),
            (RootAnchorDivergenceError("diverged"), RootContinuityFailureCode.ROOT_ANCHOR_DIVERGENCE),
            (RootGenerationMismatch("generation"), RootContinuityFailureCode.ROOT_GENERATION_MISMATCH),
            (sqlite3.OperationalError("locked"), RootContinuityFailureCode.STORAGE_FAILURE),
        )
        for failure, expected_code in failures:
            with self.subTest(expected_code=expected_code):
                classification = classify_root_continuity_failure(failure)
                self.assertEqual(classification.code, expected_code)
                self.assertFalse(classification.automatic_retry_allowed)
                self.assertTrue(classification.operator_action)

    def test_tamper_failures_keep_specific_operational_types(self):
        self._commit_root_only("typed-root-log", "a")
        with sqlite3.connect(self.root_path) as connection:
            connection.execute(
                "UPDATE root_log SET commit_digest=? WHERE position=1",
                ("f" * 64,),
            )
        with self.assertRaises(RootLogIntegrityError):
            self.reconciler.inspect_backlog()

    def test_proof_listing_is_contiguous_and_rejects_future_cursor(self):
        self._create_backlog(3)
        head, proofs = self.root.list_commit_proofs(after_position=0, limit=2)
        self.assertEqual(head, 3)
        self.assertEqual([proof["root_position"] for proof in proofs], [1, 2])
        head2, next_proofs = self.root.list_commit_proofs(after_position=2, limit=2)
        self.assertEqual(head2, 3)
        self.assertEqual([proof["root_position"] for proof in next_proofs], [3])
        with self.assertRaises(RootCommitError):
            self.root.list_commit_proofs(after_position=4, limit=1)
        with self.assertRaises(RootCommitError):
            self.root.list_commit_proofs(after_position=0, limit=1025)


if __name__ == "__main__":
    unittest.main()
