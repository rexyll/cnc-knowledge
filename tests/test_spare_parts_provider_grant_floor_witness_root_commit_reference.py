from __future__ import annotations

import shutil
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.spare_parts_provider_grant_floor_witness_root_commit_reference import (
    EnvelopeReference,
    ImmutableEnvelopeArchive,
    RootCommitConflict,
    RootCommitCoordinator,
    RootCommitIntegrityError,
    RootContinuityGap,
    RootGenerationMismatch,
    SQLiteRootAuthority,
    SQLiteRootContinuityAnchor,
    SQLiteServingProjection,
    SimulatedCrash,
    ZERO,
)

WITNESS = "round111-witness"
NAMESPACE = "/cnc/migration/isolated/round111-root/"
NAMESPACE_GENERATION = "namespace-generation-1"
SERVICE_ID = "round111-root-service"
SERVICE_EPOCH = 3
CLUSTER_ID = "round111-cluster-a"


class RootCommitReferenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.root_path = self.directory / "root.sqlite3"
        self.anchor_path = self.directory / "continuity.sqlite3"
        self.projection_path = self.directory / "projection.sqlite3"
        self.archive_path = self.directory / "archive"
        self._open_components()

    def tearDown(self):
        self.temp.cleanup()

    def _open_components(self, *, root_path=None, epoch=SERVICE_EPOCH, cluster=CLUSTER_ID):
        self.root = SQLiteRootAuthority(
            root_path or self.root_path, service_id=SERVICE_ID,
            service_epoch=epoch, cluster_id=cluster,
        )
        self.archive = ImmutableEnvelopeArchive(self.archive_path)
        self.anchor = SQLiteRootContinuityAnchor(self.anchor_path)
        self.projection = SQLiteServingProjection(self.projection_path)
        self.coordinator = RootCommitCoordinator(
            self.root, self.archive, self.anchor, self.projection
        )

    @staticmethod
    def payload(marker="a"):
        return {
            "checkpoint_digest": marker * 64,
            "pending_transition_id": None,
            "pending_attestation_digest": None,
            "pending_expected_checkpoint_digest": None,
        }

    def submit(self, request_id="request-1", *, sequence=0, digest=ZERO, marker="a", crash_at=None):
        return self.coordinator.submit(
            request_id=request_id, witness_id=WITNESS, namespace_id=NAMESPACE,
            namespace_generation=NAMESPACE_GENERATION, expected_sequence=sequence,
            expected_record_digest=digest, payload=self.payload(marker), crash_at=crash_at,
        )

    def test_normal_commit_requires_root_and_continuity_and_projects_exact_envelope(self):
        result = self.submit()
        self.assertEqual(result["status"], "COMMITTED")
        self.assertEqual(result["root_position"], 1)
        self.assertEqual(self.root.get_head(WITNESS, NAMESPACE, NAMESPACE_GENERATION)[0], 1)
        self.assertEqual(self.anchor.head()[0], 1)
        self.assertEqual(self.projection.get_head(WITNESS, NAMESPACE, NAMESPACE_GENERATION)[0], 1)
        self.assertEqual(self.root.verify_against_continuity(self.anchor)[0], 1)

    def test_all_persisted_crash_windows_recover_after_reopen_without_duplicate_commit(self):
        stages = (
            "after_prepare", "after_archive_write", "after_bind",
            "after_root_commit", "after_continuity_append", "after_projection",
        )
        sequence, digest = 0, ZERO
        for index, stage in enumerate(stages):
            request_id = f"crash-window-{index}"
            with self.subTest(stage=stage):
                with self.assertRaises(SimulatedCrash):
                    self.submit(
                        request_id, sequence=sequence, digest=digest,
                        marker="abcdef"[index], crash_at=stage,
                    )
                persisted = self.root._get_request(request_id)
                self.assertNotEqual(persisted["status"], "COMMITTED")
                # Close/reopen every SQLite-backed component to exercise recovery from durable files.
                self._open_components()
                result = self.coordinator.recover(request_id)
                self.assertEqual(result["status"], "COMMITTED")
                self.assertEqual(result["request_id"], request_id)
                self.assertEqual(result["root_position"], index + 1)
                head = self.root.get_head(WITNESS, NAMESPACE, NAMESPACE_GENERATION)
                self.assertEqual(head[0], index + 1)
                sequence, digest = head
                # Exact replay returns the original commit, not a new sequence.
                replay = self.submit(
                    request_id, sequence=sequence - 1,
                    digest=self.root._get_request(request_id)["request"]["expected_record_digest"],
                    marker="abcdef"[index],
                )
                self.assertEqual(replay["status"], "COMMITTED")
                self.assertEqual(replay["root_position"], index + 1)
        self.assertEqual(self.anchor.head()[0], len(stages))
        self.assertEqual(self.projection.get_head(WITNESS, NAMESPACE, NAMESPACE_GENERATION)[0], len(stages))

    def test_same_request_replay_is_idempotent_and_changed_payload_is_rejected(self):
        first = self.submit("idempotent-request")
        replay = self.submit("idempotent-request")
        self.assertEqual(first["commit_digest"], replay["commit_digest"])
        self.assertEqual(first["root_position"], replay["root_position"])
        self.assertEqual(self.root.get_head(WITNESS, NAMESPACE, NAMESPACE_GENERATION)[0], 1)
        with self.assertRaisesRegex(RootCommitConflict, "IDEMPOTENCY_KEY_REUSE"):
            self.coordinator.submit(
                request_id="idempotent-request", witness_id=WITNESS,
                namespace_id=NAMESPACE, namespace_generation=NAMESPACE_GENERATION,
                expected_sequence=0, expected_record_digest=ZERO,
                payload=self.payload("b"),
            )

    def test_exact_envelope_binding_is_idempotent_after_root_commit_and_terminal_abort(self):
        self.root.prepare_request(
            request_id="binding-forward-replay", witness_id=WITNESS,
            namespace_id=NAMESPACE, namespace_generation=NAMESPACE_GENERATION,
            operation="AdvanceCAS", expected_sequence=0,
            expected_record_digest=ZERO, payload=self.payload("a"),
        )
        envelope = self.root.build_envelope("binding-forward-replay")
        reference = self.archive.put_if_absent(envelope)
        self.root.bind_envelope("binding-forward-replay", reference)
        committed = self.root.commit_cas("binding-forward-replay", self.archive)
        self.assertEqual(committed["status"], "ROOT_COMMITTED_PENDING_CONTINUITY")
        rebuilt_after_commit = self.root.build_envelope("binding-forward-replay")
        self.assertEqual(
            __import__("rfc8785").dumps(rebuilt_after_commit),
            __import__("rfc8785").dumps(envelope),
        )

        # A delayed/restarted coordinator may re-enter BindEnvelope only after
        # the first coordinator advanced this exact request to Root commit.
        replay = self.root.bind_envelope("binding-forward-replay", reference)
        self.assertEqual(replay["status"], "ROOT_COMMITTED_PENDING_CONTINUITY")
        self.assertEqual(replay["envelope_ref"], reference.uri)
        self.assertEqual(replay["envelope_digest"], reference.digest)

        wrong_digest = "f" * 64 if reference.digest != "f" * 64 else "e" * 64
        wrong_reference = EnvelopeReference(
            uri="sha256:" + wrong_digest, digest=wrong_digest, version=wrong_digest
        )
        with self.assertRaises(RootCommitIntegrityError):
            self.root.bind_envelope("binding-forward-replay", wrong_reference)
        self.assertEqual(
            self.root._get_request("binding-forward-replay")["status"],
            "ROOT_COMMITTED_PENDING_CONTINUITY",
        )

        # A governance abort after a prior bind keeps the tombstone; an exact
        # retry of that bind cannot reverse the abort.
        self.root.prepare_request(
            request_id="binding-aborted", witness_id=WITNESS,
            namespace_id=NAMESPACE, namespace_generation=NAMESPACE_GENERATION,
            operation="AdvanceCAS", expected_sequence=0,
            expected_record_digest=ZERO, payload=self.payload("b"),
        )
        aborted_envelope = self.root.build_envelope("binding-aborted")
        aborted_reference = self.archive.put_if_absent(aborted_envelope)
        self.root.bind_envelope("binding-aborted", aborted_reference)
        self.root.abort_request("binding-aborted")
        replay_aborted = self.root.bind_envelope("binding-aborted", aborted_reference)
        self.assertEqual(replay_aborted["status"], "ABORTED")

    def test_unreferenced_archive_object_is_not_a_commit(self):
        with self.assertRaises(SimulatedCrash):
            self.submit("orphan-envelope", crash_at="after_archive_write")
        request = self.root._get_request("orphan-envelope")
        self.assertEqual(request["status"], "PREPARED")
        self.assertEqual(self.root.get_head(WITNESS, NAMESPACE, NAMESPACE_GENERATION), (0, ZERO))
        self.assertEqual(self.anchor.head()[0], 0)
        self.assertEqual(len(list(self.archive_path.glob("*.json"))), 1)

    def test_archive_tampering_blocks_bind_or_commit_and_keeps_root_head_unchanged(self):
        with self.assertRaises(SimulatedCrash):
            self.submit("tampered-envelope", crash_at="after_archive_write")
        object_path = next(self.archive_path.glob("*.json"))
        object_path.write_bytes(b'{"attacker":"replacement"}')
        with self.assertRaises(RootCommitIntegrityError):
            self.coordinator.recover("tampered-envelope")
        self.assertEqual(self.root._get_request("tampered-envelope")["status"], "PREPARED")
        self.assertEqual(self.root.get_head(WITNESS, NAMESPACE, NAMESPACE_GENERATION), (0, ZERO))

    def test_root_commit_is_not_acknowledged_until_continuity_append_is_verified(self):
        with self.assertRaises(SimulatedCrash):
            self.submit("pending-continuity", crash_at="after_root_commit")
        pending = self.root._get_request("pending-continuity")
        self.assertEqual(pending["status"], "ROOT_COMMITTED_PENDING_CONTINUITY")
        result = self.root.get_request_status(
            "pending-continuity", expected_service_id=SERVICE_ID,
            expected_service_epoch=SERVICE_EPOCH, expected_cluster_id=CLUSTER_ID,
            continuity=self.anchor,
        )
        self.assertEqual(result["status"], "ROOT_COMMITTED_PENDING_CONTINUITY")
        self.assertEqual(self.root.get_head(WITNESS, NAMESPACE, NAMESPACE_GENERATION)[0], 1)
        with self.assertRaisesRegex(RootCommitConflict, "unanchored Root commit"):
            self.coordinator.get_confirmed_head(WITNESS, NAMESPACE, NAMESPACE_GENERATION)
        committed = self.coordinator.recover("pending-continuity")
        self.assertEqual(committed["status"], "COMMITTED")
        self.assertEqual(self.anchor.head()[0], 1)
        self.assertEqual(self.coordinator.get_confirmed_head(
            WITNESS, NAMESPACE, NAMESPACE_GENERATION
        )[0], 1)

    def test_continuity_anchor_rejects_gap_and_recovery_appends_in_root_order(self):
        with self.assertRaises(SimulatedCrash):
            self.submit("root-commit-1", crash_at="after_root_commit")
        first = self.root._get_request("root-commit-1")
        with self.assertRaises(SimulatedCrash):
            self.submit(
                "root-commit-2", sequence=1, digest=first["record_digest"],
                marker="b", crash_at="after_root_commit",
            )
        second_proof = self.root.get_commit_proof("root-commit-2")
        with self.assertRaises(RootContinuityGap):
            self.anchor.append(second_proof)
        self.assertEqual(self.coordinator.recover("root-commit-1")["status"], "COMMITTED")
        self.assertEqual(self.coordinator.recover("root-commit-2")["status"], "COMMITTED")
        self.assertEqual(self.anchor.head()[0], 2)

    def test_two_prepared_requests_for_same_head_have_exactly_one_root_cas_winner(self):
        self.root.prepare_request(
            request_id="race-a", witness_id=WITNESS, namespace_id=NAMESPACE,
            namespace_generation=NAMESPACE_GENERATION, operation="AdvanceCAS",
            expected_sequence=0, expected_record_digest=ZERO, payload=self.payload("a"),
        )
        self.root.prepare_request(
            request_id="race-b", witness_id=WITNESS, namespace_id=NAMESPACE,
            namespace_generation=NAMESPACE_GENERATION, operation="AdvanceCAS",
            expected_sequence=0, expected_record_digest=ZERO, payload=self.payload("b"),
        )
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(self.coordinator.recover, ("race-a", "race-b")))
        self.assertEqual(sorted(result["status"] for result in results), ["COMMITTED", "REJECTED"])
        self.assertEqual(self.root.get_head(WITNESS, NAMESPACE, NAMESPACE_GENERATION)[0], 1)
        self.assertEqual(self.anchor.head()[0], 1)

    def test_projection_can_lag_after_a_committed_root_and_be_replayed(self):
        with self.assertRaises(SimulatedCrash):
            self.submit("projection-lag", crash_at="after_continuity_append")
        confirmed = self.root.get_request_status(
            "projection-lag", expected_service_id=SERVICE_ID,
            expected_service_epoch=SERVICE_EPOCH, expected_cluster_id=CLUSTER_ID,
            continuity=self.anchor,
        )
        self.assertEqual(confirmed["status"], "COMMITTED")
        self.assertEqual(self.projection.get_head(WITNESS, NAMESPACE, NAMESPACE_GENERATION)[0], 0)
        repaired = self.coordinator.recover("projection-lag")
        self.assertEqual(repaired["status"], "COMMITTED")
        self.assertEqual(self.projection.get_head(WITNESS, NAMESPACE, NAMESPACE_GENERATION)[0], 1)

    def test_old_epoch_prepared_request_is_not_replayed_in_new_generation(self):
        with self.assertRaises(SimulatedCrash):
            self.submit("old-epoch-prepared", crash_at="after_prepare")
        self.root.rotate_generation(new_service_epoch=SERVICE_EPOCH + 1, new_cluster_id="round111-cluster-b")
        new_root = SQLiteRootAuthority(
            self.root_path, service_id=SERVICE_ID, service_epoch=SERVICE_EPOCH + 1,
            cluster_id="round111-cluster-b",
        )
        with self.assertRaises(RootGenerationMismatch):
            self.coordinator.recover("old-epoch-prepared")
        with self.assertRaises(RootGenerationMismatch):
            new_root.get_request_status(
                "old-epoch-prepared", expected_service_id=SERVICE_ID,
                expected_service_epoch=SERVICE_EPOCH + 1,
                expected_cluster_id="round111-cluster-b", continuity=self.anchor,
            )
        self.assertEqual(new_root.get_head(WITNESS, NAMESPACE, NAMESPACE_GENERATION), (0, ZERO))

    def test_root_restore_behind_acknowledged_continuity_suffix_is_rejected(self):
        stale_path = self.directory / "stale-root.sqlite3"
        shutil.copy2(self.root_path, stale_path)
        self.submit("anchored-before-restore")
        stale_root = SQLiteRootAuthority(
            stale_path, service_id=SERVICE_ID, service_epoch=SERVICE_EPOCH, cluster_id=CLUSTER_ID,
        )
        with self.assertRaisesRegex(RootCommitIntegrityError, "restored behind"):
            stale_root.verify_against_continuity(self.anchor)

    def test_continuity_entry_rewrite_is_detected(self):
        self.submit("continuity-integrity")
        with sqlite3.connect(self.anchor_path) as connection:
            connection.execute(
                "UPDATE anchor_entries SET commit_digest=? WHERE position=1",
                ("f" * 64,),
            )
        with self.assertRaises(RootCommitIntegrityError):
            self.anchor.verify_chain()

    def test_abort_before_root_commit_keeps_permanent_request_id_tombstone(self):
        self.root.prepare_request(
            request_id="governance-abort", witness_id=WITNESS, namespace_id=NAMESPACE,
            namespace_generation=NAMESPACE_GENERATION, operation="AdvanceCAS",
            expected_sequence=0, expected_record_digest=ZERO, payload=self.payload("a"),
        )
        aborted = self.root.abort_request("governance-abort")
        self.assertEqual(aborted["status"], "ABORTED")
        replay = self.submit("governance-abort")
        self.assertEqual(replay["status"], "ABORTED")
        self.assertEqual(self.root.get_head(WITNESS, NAMESPACE, NAMESPACE_GENERATION), (0, ZERO))
        self.assertEqual(self.root.abort_request("governance-abort")["status"], "ABORTED")

    def test_candidate_receipt_claim_is_not_a_committed_receipt(self):
        with self.assertRaises(SimulatedCrash):
            self.submit("candidate-only", crash_at="after_archive_write")
        request = self.root._get_request("candidate-only")
        envelope = self.archive.read(next(self.archive_path.glob("*.json")).stem and "sha256:" + next(self.archive_path.glob("*.json")).stem)
        self.assertIn("candidate_receipt_claim", envelope)
        self.assertNotIn("signature", envelope["candidate_receipt_claim"])
        self.assertEqual(request["status"], "PREPARED")
        self.assertEqual(self.anchor.head()[0], 0)


if __name__ == "__main__":
    unittest.main()
