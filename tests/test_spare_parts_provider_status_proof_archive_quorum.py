from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_root_continuity_quorum import (
    RootContinuityQuorumMembership,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive import (
    StatusProofArchiveHead,
    StatusProofArchiveVerificationReport,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_quorum import (
    ArchiveHeadCheckpoint,
    SQLiteStatusProofArchiveHeadQuorumReplica,
    StatusProofArchiveHeadQuorumConflict,
    StatusProofArchiveHeadQuorumIntegrityError,
    StatusProofArchiveHeadQuorumMembership,
    StatusProofArchiveHeadQuorumUnavailable,
    archive_head_checkpoint_digest,
    build_archive_head_checkpoint_from_verified_manifest,
    build_archive_head_quorum_certificate,
    normalize_archive_head_checkpoint,
    verify_archive_head_quorum_certificate,
)

ZERO = "0" * 64


def _private(member_id: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(
        hashlib.sha256(("d3d-b1-member:" + member_id).encode("ascii")).digest()
    )


def _raw_public(key: Ed25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )


class _FakeStore:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def read(self, object_sha256: str) -> bytes:
        if hashlib.sha256(self.payload).hexdigest() != object_sha256:
            raise AssertionError("unexpected object address")
        return self.payload


class _FakeVerifier:
    def __init__(self, head: StatusProofArchiveHead, payload: bytes) -> None:
        self.head = head
        self.store = _FakeStore(payload)

    def verify_chain(self, head, **kwargs):
        if head != self.head:
            raise AssertionError("head mismatch")
        return (
            StatusProofArchiveVerificationReport(
                generation=head.generation,
                manifest_count=1,
                proof_count=1,
                head=head,
                proof_ids=("proof-1",),
                proof_digests=("a" * 64,),
                previous_head=None,
            ),
            ({"proof_id": "proof-1"},),
        )


class ArchiveHeadQuorumTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.private_keys = {
            f"archive-member-{index}": _private(f"archive-member-{index}")
            for index in range(1, 6)
        }
        self.membership = StatusProofArchiveHeadQuorumMembership(
            membership_id="archive-membership-1",
            membership_epoch=1,
            member_public_keys={
                member_id: _raw_public(key)
                for member_id, key in self.private_keys.items()
            },
        )
        self.checkpoint = self._checkpoint()

    def tearDown(self):
        self.temp.cleanup()

    def _checkpoint(self, *, generation=1, manifest="1", previous_checkpoint=ZERO):
        digest = manifest * 64
        return ArchiveHeadCheckpoint(
            provider_id="provider-1",
            provider_account_id="account-1",
            authority_id="status-authority-1",
            lookup_contract_id="lookup-contract-1",
            archive_id="archive-1",
            generation=generation,
            manifest_digest=digest,
            object_sha256=("a" if manifest == "1" else "b") * 64,
            previous_manifest_digest=ZERO if generation == 1 else "2" * 64,
            previous_object_sha256=ZERO if generation == 1 else "3" * 64,
            pinset_checkpoint_sequence=4,
            pinset_checkpoint_digest="4" * 64,
            archive_signer_id="archive-signer-1",
            archive_signer_public_key_sha256="5" * 64,
            retention_policy_digest="6" * 64,
            membership_id=self.membership.membership_id,
            membership_epoch=self.membership.membership_epoch,
            previous_archive_checkpoint_digest=previous_checkpoint,
        )

    def _replica(self, member_id, namespace=""):
        return SQLiteStatusProofArchiveHeadQuorumReplica(
            self.directory / f"{namespace}{member_id}.sqlite3",
            member_id=member_id,
            membership=self.membership,
            signing_key=self.private_keys[member_id],
        )

    def _votes(self, checkpoint, count=3, namespace=""):
        return [
            self._replica(member_id, namespace=namespace).vote(checkpoint)
            for member_id in self.membership.member_ids[:count]
        ]

    def test_archive_quorum_is_fixed_to_five_members_and_three_votes(self):
        with self.assertRaises(StatusProofArchiveHeadQuorumIntegrityError):
            StatusProofArchiveHeadQuorumMembership(
                membership_id="too-small",
                membership_epoch=1,
                member_public_keys={"one": _raw_public(_private("one"))},
            )
        with self.assertRaises(StatusProofArchiveHeadQuorumIntegrityError):
            StatusProofArchiveHeadQuorumMembership(
                membership_id="wrong-threshold",
                membership_epoch=1,
                member_public_keys=self.membership.member_public_keys,
                threshold=4,
            )

    def test_duplicate_public_key_fingerprint_is_rejected(self):
        key = _private("same")
        with self.assertRaises(StatusProofArchiveHeadQuorumIntegrityError):
            StatusProofArchiveHeadQuorumMembership(
                membership_id="duplicate-key",
                membership_epoch=1,
                member_public_keys={f"member-{i}": _raw_public(key) for i in range(5)},
            )

    def test_pinset_genesis_sequence_zero_is_supported(self):
        checkpoint = replace(self.checkpoint, pinset_checkpoint_sequence=0)
        normalized = normalize_archive_head_checkpoint(checkpoint)
        self.assertEqual(normalized["pinset_checkpoint"]["sequence"], 0)

    def test_checkpoint_has_independent_kind_and_digest_domain(self):
        normalized = normalize_archive_head_checkpoint(self.checkpoint)
        self.assertEqual(normalized["checkpoint_kind"], "STATUS_PROOF_ARCHIVE_HEAD")
        self.assertEqual(len(archive_head_checkpoint_digest(self.checkpoint)), 64)
        malformed = dict(normalized)
        malformed["checkpoint_kind"] = "ROOT_CONTINUITY"
        with self.assertRaises(StatusProofArchiveHeadQuorumIntegrityError):
            normalize_archive_head_checkpoint(malformed)

    def test_three_of_five_quorum_certificate_verifies(self):
        votes = self._votes(self.checkpoint)
        certificate = build_archive_head_quorum_certificate(
            self.checkpoint, votes, self.membership
        )
        verified = verify_archive_head_quorum_certificate(
            certificate,
            self.membership,
            minimum_generation=0,
            minimum_checkpoint_digest=ZERO,
            expected_archive_id="archive-1",
        )
        self.assertEqual(verified["checkpoint"]["generation"], 1)
        self.assertEqual(len(verified["voter_ids"]), 3)

    def test_two_votes_do_not_reach_threshold(self):
        votes = self._votes(self.checkpoint, count=2)
        with self.assertRaises(StatusProofArchiveHeadQuorumUnavailable):
            build_archive_head_quorum_certificate(self.checkpoint, votes, self.membership)

    def test_duplicate_voter_is_rejected(self):
        vote = self._votes(self.checkpoint, count=1)[0]
        with self.assertRaises(StatusProofArchiveHeadQuorumIntegrityError):
            build_archive_head_quorum_certificate(
                self.checkpoint, [vote, vote, vote], self.membership
            )

    def test_non_member_voter_is_rejected(self):
        vote = self._votes(self.checkpoint, count=1)[0]
        malformed = dict(vote)
        malformed["member_id"] = "not-a-member"
        with self.assertRaises(StatusProofArchiveHeadQuorumIntegrityError):
            build_archive_head_quorum_certificate(
                self.checkpoint, [malformed], self.membership
            )

    def test_bad_vote_signature_is_rejected(self):
        vote = self._votes(self.checkpoint, count=1)[0]
        malformed = dict(vote)
        malformed["signature_base64"] = "A" * 88
        with self.assertRaises(StatusProofArchiveHeadQuorumIntegrityError):
            build_archive_head_quorum_certificate(
                self.checkpoint, [malformed], self.membership
            )

    def test_checkpoint_must_extend_exact_previous_generation(self):
        certificate = build_archive_head_quorum_certificate(
            self.checkpoint, self._votes(self.checkpoint), self.membership
        )
        with self.assertRaises(StatusProofArchiveHeadQuorumConflict):
            verify_archive_head_quorum_certificate(
                certificate,
                self.membership,
                minimum_generation=1,
                minimum_checkpoint_digest=archive_head_checkpoint_digest(self.checkpoint),
                minimum_checkpoint=self.checkpoint,
            )

    def test_typed_minimum_checkpoint_requires_both_manifest_and_object_predecessors(self):
        previous_digest = archive_head_checkpoint_digest(self.checkpoint)
        candidate = replace(
            self.checkpoint,
            generation=2,
            manifest_digest="8" * 64,
            object_sha256="9" * 64,
            previous_manifest_digest=self.checkpoint.manifest_digest,
            previous_object_sha256=self.checkpoint.object_sha256,
            previous_archive_checkpoint_digest=previous_digest,
        )
        certificate = build_archive_head_quorum_certificate(
            candidate, self._votes(candidate), self.membership
        )
        verified = verify_archive_head_quorum_certificate(
            certificate,
            self.membership,
            minimum_generation=1,
            minimum_checkpoint_digest=previous_digest,
            minimum_checkpoint=self.checkpoint,
        )
        self.assertEqual(verified["checkpoint"]["generation"], 2)

        fork = replace(candidate, previous_manifest_digest="7" * 64)
        fork_certificate = build_archive_head_quorum_certificate(
            fork, self._votes(fork, namespace="fork"), self.membership
        )
        with self.assertRaises(StatusProofArchiveHeadQuorumConflict):
            verify_archive_head_quorum_certificate(
                fork_certificate,
                self.membership,
                minimum_generation=1,
                minimum_checkpoint_digest=previous_digest,
                minimum_checkpoint=self.checkpoint,
            )

    def test_archive_id_scope_is_pinned(self):
        certificate = build_archive_head_quorum_certificate(
            self.checkpoint, self._votes(self.checkpoint), self.membership
        )
        with self.assertRaises(StatusProofArchiveHeadQuorumIntegrityError):
            verify_archive_head_quorum_certificate(
                certificate,
                self.membership,
                minimum_generation=0,
                minimum_checkpoint_digest=ZERO,
                expected_archive_id="other-archive",
            )

    def test_replica_vote_is_durable_and_idempotent_after_reopen(self):
        path = self.directory / "durable.sqlite3"
        first = SQLiteStatusProofArchiveHeadQuorumReplica(
            path,
            member_id=self.membership.member_ids[0],
            membership=self.membership,
            signing_key=self.private_keys[self.membership.member_ids[0]],
        )
        vote = first.vote(self.checkpoint)
        reopened = SQLiteStatusProofArchiveHeadQuorumReplica(
            path,
            member_id=self.membership.member_ids[0],
            membership=self.membership,
            signing_key=self.private_keys[self.membership.member_ids[0]],
        )
        self.assertEqual(reopened.vote(self.checkpoint), vote)

    def test_replica_refuses_equivocation_at_same_generation(self):
        member_id = self.membership.member_ids[0]
        replica = self._replica(member_id)
        replica.vote(self.checkpoint)
        conflicting = self._checkpoint(manifest="7")
        with self.assertRaises(StatusProofArchiveHeadQuorumConflict):
            replica.vote(conflicting)

    def test_concurrent_conflicting_votes_have_one_winner(self):
        member_id = self.membership.member_ids[0]
        replica = self._replica(member_id)
        candidates = [self.checkpoint, self._checkpoint(manifest="7")]
        def submit(candidate):
            try:
                return ("ok", replica.vote(candidate))
            except StatusProofArchiveHeadQuorumConflict:
                return ("conflict", None)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, candidates))
        self.assertEqual(sorted(result[0] for result in results), ["conflict", "ok"])

    def test_root_continuity_membership_cannot_be_used_as_archive_membership(self):
        root_membership = RootContinuityQuorumMembership(
            membership_epoch=1,
            member_public_keys=self.membership.member_public_keys,
        )
        with self.assertRaises(StatusProofArchiveHeadQuorumIntegrityError):
            build_archive_head_quorum_certificate(
                self.checkpoint, [], root_membership
            )

    def test_checkpoint_factory_derives_scope_from_verified_manifest(self):
        body = {
            "format": "status-proof-archive-manifest/v1",
            "generation": 1,
            "provider_id": "provider-1",
            "provider_account_id": "account-1",
            "authority_id": "status-authority-1",
            "lookup_contract_id": "lookup-contract-1",
            "archive_signer_id": "archive-signer-1",
            "archive_signer_public_key_sha256": "5" * 64,
            "pinset_checkpoint": {"sequence": 4, "digest": "4" * 64},
            "retention_policy": {"mode": "retain", "minimum_days": 365},
            "previous_manifest_digest": None,
            "previous_object_sha256": None,
        }
        raw = json.dumps({"body": body, "manifest_digest": "7" * 64, "signature_base64": "unused"}).encode()
        object_sha = hashlib.sha256(raw).hexdigest()
        head = StatusProofArchiveHead(1, "7" * 64, object_sha)
        verifier = _FakeVerifier(head, raw)
        checkpoint, report = build_archive_head_checkpoint_from_verified_manifest(
            verifier,
            head,
            expected_provider_id="provider-1",
            expected_provider_account_id="account-1",
            expected_authority_id="status-authority-1",
            expected_lookup_contract_id="lookup-contract-1",
            expected_pinset_checkpoint=SimpleNamespace(sequence=4, digest="4" * 64),
            archive_id="archive-1",
            membership=self.membership,
            previous_archive_checkpoint=None,
        )
        self.assertEqual(report.head, head)
        self.assertEqual(checkpoint.archive_id, "archive-1")
        self.assertEqual(checkpoint.generation, 1)
        self.assertEqual(checkpoint.previous_manifest_digest, ZERO)

    def test_checkpoint_factory_rejects_manifest_scope_mismatch(self):
        body = {
            "format": "status-proof-archive-manifest/v1",
            "generation": 1,
            "provider_id": "other-provider",
            "provider_account_id": "account-1",
            "authority_id": "status-authority-1",
            "lookup_contract_id": "lookup-contract-1",
            "archive_signer_id": "archive-signer-1",
            "archive_signer_public_key_sha256": "5" * 64,
            "pinset_checkpoint": {"sequence": 4, "digest": "4" * 64},
            "retention_policy": {"mode": "retain", "minimum_days": 365},
            "previous_manifest_digest": None,
            "previous_object_sha256": None,
        }
        raw = json.dumps({"body": body, "manifest_digest": "7" * 64, "signature_base64": "unused"}).encode()
        object_sha = hashlib.sha256(raw).hexdigest()
        head = StatusProofArchiveHead(1, "7" * 64, object_sha)
        verifier = _FakeVerifier(head, raw)
        with self.assertRaises(StatusProofArchiveHeadQuorumIntegrityError):
            build_archive_head_checkpoint_from_verified_manifest(
                verifier,
                head,
                expected_provider_id="provider-1",
                expected_provider_account_id="account-1",
                expected_authority_id="status-authority-1",
                expected_lookup_contract_id="lookup-contract-1",
                expected_pinset_checkpoint=SimpleNamespace(sequence=4, digest="4" * 64),
                archive_id="archive-1",
                membership=self.membership,
                previous_archive_checkpoint=None,
            )


if __name__ == "__main__":
    unittest.main()
