from __future__ import annotations

import base64
import hashlib
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_root_commit_reference import (
    ImmutableEnvelopeArchive,
    RootCommitCoordinator,
    RootContinuityReconciler,
    SQLiteRootAuthority,
    SQLiteRootContinuityAnchor,
    SQLiteServingProjection,
    SimulatedCrash,
    ZERO,
)
from scripts.spare_parts_provider_grant_floor_witness_root_continuity_quorum import (
    RootContinuityQuorumConflict,
    RootContinuityQuorumError,
    RootContinuityQuorumIntegrityError,
    RootContinuityQuorumMembership,
    RootContinuityQuorumRollback,
    RootContinuityQuorumUnavailable,
    SQLiteRootContinuityQuorumReplica,
    build_quorum_certificate,
    build_root_continuity_checkpoint,
    root_continuity_checkpoint_digest,
    verify_quorum_certificate,
)

SERVICE_ID = "round127-root-service"
SERVICE_EPOCH = 27
CLUSTER_ID = "round127-root-cluster"
WITNESS = "witness-round127-quorum"
NAMESPACE = "/cnc/migration/isolated/round127-quorum/"
GENERATION = "namespace-generation-127"


def _member_key(member_id: str):
    private = Ed25519PrivateKey.from_private_bytes(
        hashlib.sha256(("round127-member:" + member_id).encode("ascii")).digest()
    )
    public = private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return private, public


class RootContinuityQuorumTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self._open_authorities()
        private_keys = {}
        public_keys = {}
        for index in range(1, 6):
            member_id = f"root-member-{index}"
            private_keys[member_id], public_keys[member_id] = _member_key(member_id)
        self.private_keys = private_keys
        self.membership = RootContinuityQuorumMembership(
            membership_epoch=7, member_public_keys=public_keys)
        self.replicas = self._make_replicas("members", self.root, self.anchor)

    def tearDown(self):
        self.temp.cleanup()

    def _open_authorities(self, prefix="primary"):
        base = self.directory / prefix
        self.root_path = base / "root.sqlite3"
        self.anchor_path = base / "continuity.sqlite3"
        self.archive_path = base / "archive"
        self.projection_path = base / "projection.sqlite3"
        self.root = SQLiteRootAuthority(
            self.root_path,
            service_id=SERVICE_ID,
            service_epoch=SERVICE_EPOCH,
            cluster_id=CLUSTER_ID,
        )
        self.anchor = SQLiteRootContinuityAnchor(self.anchor_path)
        self.archive = ImmutableEnvelopeArchive(self.archive_path)
        self.projection = SQLiteServingProjection(self.projection_path)
        self.coordinator = RootCommitCoordinator(
            self.root, self.archive, self.anchor, self.projection)
        self.reconciler = RootContinuityReconciler(self.root, self.anchor)

    def _make_replicas(self, directory_name, root, continuity):
        target = self.directory / directory_name
        result = {}
        for member_id, private_key in self.private_keys.items():
            result[member_id] = SQLiteRootContinuityQuorumReplica(
                target / f"{member_id}.sqlite3",
                member_id=member_id,
                membership=self.membership,
                signing_key=private_key,
                root=root,
                continuity=continuity,
            )
        return result

    def _commit_root_only(self, request_id: str, marker: str):
        sequence, digest = self.root.get_head(WITNESS, NAMESPACE, GENERATION)
        with self.assertRaises(SimulatedCrash):
            self.coordinator.submit(
                request_id=request_id,
                witness_id=WITNESS,
                namespace_id=NAMESPACE,
                namespace_generation=GENERATION,
                expected_sequence=sequence,
                expected_record_digest=digest,
                payload={"checkpoint_digest": marker * 64, "source": "round127-synthetic"},
                crash_at="after_root_commit",
            )
        result = self.root._get_request(request_id)
        self.assertEqual(result["status"], "ROOT_COMMITTED_PENDING_CONTINUITY")
        return result

    def _append_commit_and_reconcile(self, request_id: str, marker: str):
        result = self._commit_root_only(request_id, marker)
        batch = self.reconciler.run_once(batch_size=1)
        self.assertEqual(batch.remaining_commits, 0)
        self.assertEqual(batch.end_position, result["root_position"])
        return result

    def _checkpoint(self, previous_digest=ZERO, root=None, anchor=None):
        return build_root_continuity_checkpoint(
            root or self.root,
            anchor or self.anchor,
            membership_epoch=self.membership.membership_epoch,
            previous_checkpoint_digest=previous_digest,
        )

    def _vote(self, checkpoint, member_ids=None, replicas=None):
        replicas = replicas or self.replicas
        member_ids = member_ids or list(replicas)[:3]
        return [replicas[member_id].vote(checkpoint) for member_id in member_ids]

    def _certify(self, checkpoint, member_ids=None, replicas=None):
        votes = self._vote(checkpoint, member_ids, replicas)
        return build_quorum_certificate(checkpoint, votes, self.membership)

    def _verify(self, certificate, floor_position=0, floor_digest=ZERO):
        return verify_quorum_certificate(
            certificate,
            self.membership,
            minimum_checkpoint_position=floor_position,
            minimum_checkpoint_digest=floor_digest,
        )

    def _build_branch(self, name: str, second_marker: str | None = None):
        base = self.directory / name
        root_path = base / "root.sqlite3"
        anchor_path = base / "continuity.sqlite3"
        archive = ImmutableEnvelopeArchive(base / "archive")
        root = SQLiteRootAuthority(
            root_path, service_id=SERVICE_ID,
            service_epoch=SERVICE_EPOCH, cluster_id=CLUSTER_ID)
        anchor = SQLiteRootContinuityAnchor(anchor_path)
        projection = SQLiteServingProjection(base / "projection.sqlite3")
        coordinator = RootCommitCoordinator(root, archive, anchor, projection)
        reconciler = RootContinuityReconciler(root, anchor)

        def append(request_id, marker):
            sequence, digest = root.get_head(WITNESS, NAMESPACE, GENERATION)
            with self.assertRaises(SimulatedCrash):
                coordinator.submit(
                    request_id=request_id, witness_id=WITNESS,
                    namespace_id=NAMESPACE, namespace_generation=GENERATION,
                    expected_sequence=sequence, expected_record_digest=digest,
                    payload={"checkpoint_digest": marker * 64, "source": "round127-branch"},
                    crash_at="after_root_commit",
                )
            reconciler.run_once(batch_size=1)

        append("shared-root-position-1", "a")
        cp1 = build_root_continuity_checkpoint(
            root, anchor, membership_epoch=7, previous_checkpoint_digest=ZERO)
        if second_marker is not None:
            append("branch-root-position-2", second_marker)
        return root, anchor, cp1

    def test_checkpoint_factory_uses_exact_aligned_root_and_continuity_heads(self):
        self._commit_root_only("root-pending-1", "a")
        with self.assertRaises(RootContinuityQuorumConflict):
            self._checkpoint()
        self.reconciler.run_once(batch_size=1)
        checkpoint = self._checkpoint()
        self.assertEqual(checkpoint["position"], 1)
        self.assertEqual(checkpoint["root_position"], checkpoint["continuity_position"])
        self.assertEqual(checkpoint["root_commit_id"], "root-pending-1")
        entry = self.anchor.get_entry(1)
        self.assertEqual(checkpoint["continuity_entry_digest"], entry["entry_digest"])
        self.assertEqual(checkpoint["root_commit_digest"], entry["commit_digest"])
        self.assertEqual(checkpoint["previous_checkpoint_digest"], ZERO)

    def test_three_of_five_distinct_signatures_build_and_verify_certificate(self):
        self._append_commit_and_reconcile("quorum-root-1", "b")
        checkpoint = self._checkpoint()
        certificate = self._certify(
            checkpoint,
            ["root-member-1", "root-member-2", "root-member-3"])
        verified = self._verify(certificate)
        self.assertEqual(verified.position, 1)
        self.assertEqual(verified.checkpoint_digest, root_continuity_checkpoint_digest(checkpoint))
        self.assertEqual(verified.voter_ids, (
            "root-member-1", "root-member-2", "root-member-3"))

    def test_two_of_five_votes_never_form_a_quorum(self):
        self._append_commit_and_reconcile("quorum-root-2", "c")
        checkpoint = self._checkpoint()
        votes = self._vote(checkpoint, ["root-member-1", "root-member-2"])
        with self.assertRaises(RootContinuityQuorumUnavailable):
            build_quorum_certificate(checkpoint, votes, self.membership)

    def test_duplicate_unknown_or_invalid_voters_are_rejected(self):
        self._append_commit_and_reconcile("quorum-root-3", "d")
        checkpoint = self._checkpoint()
        vote = self.replicas["root-member-1"].vote(checkpoint)
        with self.assertRaises(RootContinuityQuorumIntegrityError):
            build_quorum_certificate(checkpoint, [vote, vote, self.replicas["root-member-2"].vote(checkpoint)], self.membership)
        other = dict(vote)
        other["member_id"] = "not-a-member"
        with self.assertRaises(RootContinuityQuorumIntegrityError):
            build_quorum_certificate(checkpoint, [other, self.replicas["root-member-2"].vote(checkpoint),
                                                   self.replicas["root-member-3"].vote(checkpoint)], self.membership)
        invalid = dict(vote)
        invalid["signature_base64"] = base64.b64encode(b"x" * 64).decode("ascii")
        with self.assertRaises(RootContinuityQuorumIntegrityError):
            build_quorum_certificate(checkpoint, [invalid, self.replicas["root-member-2"].vote(checkpoint),
                                                   self.replicas["root-member-3"].vote(checkpoint)], self.membership)

    def test_member_vote_survives_reopen_and_exact_replay_is_idempotent(self):
        self._append_commit_and_reconcile("quorum-root-4", "e")
        checkpoint = self._checkpoint()
        first = self.replicas["root-member-1"].vote(checkpoint)
        reopened = SQLiteRootContinuityQuorumReplica(
            self.directory / "members" / "root-member-1.sqlite3",
            member_id="root-member-1",
            membership=self.membership,
            signing_key=self.private_keys["root-member-1"],
            root=self.root,
            continuity=self.anchor,
        )
        replay = reopened.vote(checkpoint)
        self.assertEqual(first, replay)
        self.assertEqual(reopened.verify_integrity(), (
            1, root_continuity_checkpoint_digest(checkpoint)))

    def test_member_refuses_a_second_checkpoint_for_an_already_voted_position(self):
        self._append_commit_and_reconcile("quorum-root-5", "f")
        checkpoint_a = self._checkpoint()
        member = self.replicas["root-member-1"]
        member.vote(checkpoint_a)

        branch_root, branch_anchor, checkpoint_b = self._build_branch(
            "forked-branch", second_marker=None)
        # The alternate Root is independently self-consistent but carries another
        # commit ID at the same position. It must not replace this member's vote.
        self.assertEqual(checkpoint_b["position"], checkpoint_a["position"])
        self.assertNotEqual(
            root_continuity_checkpoint_digest(checkpoint_b),
            root_continuity_checkpoint_digest(checkpoint_a),
        )
        member.root = branch_root
        member.continuity = branch_anchor
        with self.assertRaises(RootContinuityQuorumConflict):
            member.vote(checkpoint_b)

    def test_quorum_intersection_blocks_two_conflicting_successors(self):
        # Create one committed position, certify it, then clone that exact
        # SQLite prefix with SQLite's online backup API for branch B.
        self._append_commit_and_reconcile("shared-root-position-1", "a")
        checkpoint_1 = self._checkpoint()
        votes_1 = self._vote(checkpoint_1, list(self.replicas), self.replicas)
        certificate_1 = build_quorum_certificate(checkpoint_1, votes_1, self.membership)
        digest_1 = certificate_1["checkpoint_digest"]

        branch_base = self.directory / "quorum-fork-B"
        branch_base.mkdir(parents=True, exist_ok=True)
        for source, target in [
            (self.root_path, branch_base / "root.sqlite3"),
            (self.anchor_path, branch_base / "continuity.sqlite3"),
        ]:
            with sqlite3.connect(source) as source_db, sqlite3.connect(target) as target_db:
                source_db.backup(target_db)
        branch_root = SQLiteRootAuthority(
            branch_base / "root.sqlite3", service_id=SERVICE_ID,
            service_epoch=SERVICE_EPOCH, cluster_id=CLUSTER_ID)
        branch_anchor = SQLiteRootContinuityAnchor(branch_base / "continuity.sqlite3")
        branch_archive = ImmutableEnvelopeArchive(branch_base / "archive")
        branch_projection = SQLiteServingProjection(branch_base / "projection.sqlite3")
        branch_coordinator = RootCommitCoordinator(
            branch_root, branch_archive, branch_anchor, branch_projection)
        branch_reconciler = RootContinuityReconciler(branch_root, branch_anchor)

        # Branch A and B start from the byte-for-byte same Root/Anchor prefix.
        # They then commit different position-2 successors.
        self._append_commit_and_reconcile("branch-A-position-2", "b")
        sequence, record_digest = branch_root.get_head(WITNESS, NAMESPACE, GENERATION)
        with self.assertRaises(SimulatedCrash):
            branch_coordinator.submit(
                request_id="branch-B-position-2",
                witness_id=WITNESS,
                namespace_id=NAMESPACE,
                namespace_generation=GENERATION,
                expected_sequence=sequence,
                expected_record_digest=record_digest,
                payload={"checkpoint_digest": "c" * 64, "source": "round127-fork-B"},
                crash_at="after_root_commit",
            )
        branch_reconciler.run_once(batch_size=1)

        checkpoint_a = self._checkpoint(digest_1)
        checkpoint_b = build_root_continuity_checkpoint(
            branch_root, branch_anchor,
            membership_epoch=7, previous_checkpoint_digest=digest_1)
        self.assertEqual(checkpoint_a["position"], checkpoint_b["position"])
        self.assertEqual(
            checkpoint_a["previous_checkpoint_digest"],
            checkpoint_b["previous_checkpoint_digest"])
        self.assertNotEqual(
            root_continuity_checkpoint_digest(checkpoint_a),
            root_continuity_checkpoint_digest(checkpoint_b))

        # Three members sign branch A. Only the remaining two have not yet
        # voted at position 2 and can sign branch B.
        votes_a = self._vote(
            checkpoint_a, ["root-member-1", "root-member-2", "root-member-3"])
        for member_id in ["root-member-4", "root-member-5"]:
            self.replicas[member_id].root = branch_root
            self.replicas[member_id].continuity = branch_anchor
        votes_b = self._vote(checkpoint_b, ["root-member-4", "root-member-5"])

        # A member that already signed A cannot sign B at the same position,
        # even when B is backed by another internally consistent local Root.
        for member_id in ["root-member-1", "root-member-2", "root-member-3"]:
            self.replicas[member_id].root = branch_root
            self.replicas[member_id].continuity = branch_anchor
            with self.assertRaises(RootContinuityQuorumConflict):
                self.replicas[member_id].vote(checkpoint_b)
        with self.assertRaises(RootContinuityQuorumUnavailable):
            build_quorum_certificate(checkpoint_b, votes_b, self.membership)
        certificate_a = build_quorum_certificate(
            checkpoint_a, votes_a, self.membership)
        self.assertEqual(self._verify(
            certificate_a, floor_position=1, floor_digest=digest_1).position, 2)

    def test_external_floor_rejects_rollback_fork_and_skipped_position(self):
        self._append_commit_and_reconcile("floor-root-1", "a")
        checkpoint_1 = self._checkpoint()
        certificate_1 = self._certify(checkpoint_1)
        digest_1 = certificate_1["checkpoint_digest"]
        self.assertEqual(self._verify(certificate_1).position, 1)

        self._append_commit_and_reconcile("floor-root-2", "b")
        checkpoint_2 = self._checkpoint(digest_1)
        certificate_2 = self._certify(checkpoint_2)
        digest_2 = certificate_2["checkpoint_digest"]
        self.assertEqual(self._verify(
            certificate_2, floor_position=1, floor_digest=digest_1).position, 2)
        with self.assertRaises(RootContinuityQuorumRollback):
            self._verify(certificate_1, floor_position=2, floor_digest=digest_2)
        with self.assertRaises(RootContinuityQuorumRollback):
            self._verify(certificate_2, floor_position=0, floor_digest=ZERO)

    def test_same_position_fork_and_wrong_predecessor_are_rejected_by_external_floor(self):
        self._append_commit_and_reconcile("fork-floor-1", "a")
        checkpoint = self._checkpoint()
        certificate = self._certify(checkpoint)
        digest = certificate["checkpoint_digest"]

        # A separate, internally consistent Root/Continuity history at the same
        # position cannot replace the externally pinned checkpoint.
        branch_root, branch_anchor, fork_checkpoint = self._build_branch(
            "floor-fork-branch", second_marker=None)
        self.assertEqual(fork_checkpoint["position"], checkpoint["position"])
        fork_replicas = self._make_replicas(
            "floor-fork-members", branch_root, branch_anchor)
        fork_certificate = self._certify(
            fork_checkpoint,
            ["root-member-1", "root-member-2", "root-member-3"],
            fork_replicas,
        )
        with self.assertRaisesRegex(RootContinuityQuorumRollback, "SAME_POSITION_FORK"):
            self._verify(
                fork_certificate,
                floor_position=1,
                floor_digest=digest,
            )

        # Even a correctly signed next-position checkpoint cannot use an
        # arbitrary predecessor: each member compares it to its durable vote head.
        self._append_commit_and_reconcile("fork-floor-2", "b")
        wrong_predecessor = self._checkpoint("f" * 64)
        with self.assertRaises(RootContinuityQuorumConflict):
            self.replicas["root-member-1"].vote(wrong_predecessor)

    def test_certificate_digest_or_vote_tampering_is_rejected(self):
        self._append_commit_and_reconcile("tamper-root-1", "a")
        checkpoint = self._checkpoint()
        certificate = self._certify(checkpoint)
        tampered = dict(certificate)
        tampered["certificate_digest"] = "e" * 64
        with self.assertRaises(RootContinuityQuorumIntegrityError):
            self._verify(tampered)
        tampered_vote = dict(certificate)
        tampered_vote["votes"] = [dict(v) for v in certificate["votes"]]
        tampered_vote["votes"][0]["signature_base64"] = base64.b64encode(b"y" * 64).decode("ascii")
        body = {k: tampered_vote[k] for k in ("format", "checkpoint", "checkpoint_digest", "votes")}
        # A correctly recomputed outer digest cannot repair an invalid member signature.
        from scripts.spare_parts_provider_grant_floor_witness_root_continuity_quorum import _domain_digest, _CERTIFICATE_DOMAIN
        tampered_vote["certificate_digest"] = _domain_digest(_CERTIFICATE_DOMAIN, body)
        with self.assertRaises(RootContinuityQuorumIntegrityError):
            self._verify(tampered_vote)

    def test_wrong_membership_epoch_is_rejected(self):
        self._append_commit_and_reconcile("epoch-root-1", "a")
        checkpoint = self._checkpoint()
        wrong_membership = RootContinuityQuorumMembership(
            membership_epoch=8,
            member_public_keys=dict(self.membership.member_public_keys),
        )
        with self.assertRaises(RootContinuityQuorumIntegrityError):
            build_quorum_certificate(
                checkpoint, self._vote(checkpoint), wrong_membership)

    def test_replica_vote_chain_tampering_fails_closed(self):
        self._append_commit_and_reconcile("tamper-replica-1", "a")
        checkpoint = self._checkpoint()
        self.replicas["root-member-1"].vote(checkpoint)
        path = self.directory / "members" / "root-member-1.sqlite3"
        with sqlite3.connect(path) as db:
            db.execute(
                "UPDATE replica_votes SET checkpoint_digest=? WHERE position=1",
                ("f" * 64,),
            )
        with self.assertRaises(RootContinuityQuorumIntegrityError):
            SQLiteRootContinuityQuorumReplica(
                path,
                member_id="root-member-1",
                membership=self.membership,
                signing_key=self.private_keys["root-member-1"],
                root=self.root,
                continuity=self.anchor,
            )

    def test_two_concurrent_exact_votes_converge_to_one_signature(self):
        self._append_commit_and_reconcile("concurrent-root-1", "a")
        checkpoint = self._checkpoint()
        path = self.directory / "members" / "root-member-1.sqlite3"
        replica_a = self.replicas["root-member-1"]
        replica_b = SQLiteRootContinuityQuorumReplica(
            path,
            member_id="root-member-1",
            membership=self.membership,
            signing_key=self.private_keys["root-member-1"],
            root=self.root,
            continuity=self.anchor,
        )
        barrier = threading.Barrier(3)
        outcomes = []
        lock = threading.Lock()

        def run(replica):
            barrier.wait()
            try:
                value = replica.vote(checkpoint)
                outcome = ("ok", value)
            except Exception as exc:
                outcome = ("error", type(exc).__name__, str(exc))
            with lock:
                outcomes.append(outcome)

        threads = [
            threading.Thread(target=run, args=(replica_a,)),
            threading.Thread(target=run, args=(replica_b,)),
        ]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join(timeout=5)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertEqual(len(outcomes), 2)
        self.assertTrue(all(item[0] == "ok" for item in outcomes), outcomes)
        self.assertEqual(outcomes[0][1], outcomes[1][1])

    def test_membership_requires_odd_set_and_strict_majority(self):
        _, p1 = _member_key("a")
        _, p2 = _member_key("b")
        _, p3 = _member_key("c")
        _, p4 = _member_key("d")
        with self.assertRaises(RootContinuityQuorumError):
            RootContinuityQuorumMembership(1, {"a": p1, "b": p2})
        with self.assertRaises(RootContinuityQuorumError):
            RootContinuityQuorumMembership(1, {"a": p1, "b": p2, "c": p3}, threshold=1)
        with self.assertRaises(RootContinuityQuorumError):
            RootContinuityQuorumMembership(1, {"a": p1, "b": p2, "c": p3, "d": p4})

    def test_vote_rejects_noncurrent_root_or_continuity_checkpoint(self):
        self._append_commit_and_reconcile("current-root-1", "a")
        checkpoint_1 = self._checkpoint()
        self._append_commit_and_reconcile("current-root-2", "b")
        with self.assertRaises((RootContinuityQuorumConflict, RootContinuityQuorumIntegrityError)):
            self.replicas["root-member-1"].vote(checkpoint_1)

    def test_replica_refuses_wrong_private_key_and_memory_database(self):
        _, wrong_key = _member_key("different-member")
        with self.assertRaises(RootContinuityQuorumError):
            SQLiteRootContinuityQuorumReplica(
                self.directory / "wrong-key.sqlite3",
                member_id="root-member-1", membership=self.membership,
                signing_key=wrong_key, root=self.root, continuity=self.anchor)
        with self.assertRaises(RootContinuityQuorumError):
            SQLiteRootContinuityQuorumReplica(
                ":memory:", member_id="root-member-1", membership=self.membership,
                signing_key=self.private_keys["root-member-1"],
                root=self.root, continuity=self.anchor)


if __name__ == "__main__":
    unittest.main()
