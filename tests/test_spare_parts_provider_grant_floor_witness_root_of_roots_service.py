from __future__ import annotations

import base64
import copy
import hashlib
import sqlite3
import shutil
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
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
)
from scripts.spare_parts_provider_grant_floor_witness_root_continuity_quorum import (
    RootContinuityQuorumMembership,
    SQLiteRootContinuityQuorumReplica,
    _vote_input,
    build_quorum_certificate,
    build_root_continuity_checkpoint,
    root_continuity_checkpoint_digest,
)
from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import (
    InMemoryRootOfRootsService,
    RootOfRootsConflict,
    RootOfRootsExternalFloor,
    RootOfRootsError,
    RootOfRootsIntegrityError,
    RootOfRootsRollback,
    RootOfRootsTrustPin,
    RootOfRootsUnavailable,
    root_of_roots_request_digest,
    verify_root_of_roots_receipt,
)
from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service_sqlite import (
    SQLiteRootOfRootsService,
)

SERVICE_ID = "round128-root-of-roots"
SERVICE_EPOCH = 8
CLUSTER_ID = "round128-root-of-roots-cluster"
KEY_ID = "round128-root-of-roots-key"
TRUST_REVISION = 3
WITNESS = "witness-round128"
NAMESPACE = "/cnc/migration/isolated/round128/"
GENERATION = "namespace-generation-128"
ZERO = "0" * 64


def _member_private(member_id: str):
    return Ed25519PrivateKey.from_private_bytes(
        hashlib.sha256(("round128-quorum-member:" + member_id).encode("ascii")).digest())


def _raw_public(key):
    return key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def _service_key():
    return Ed25519PrivateKey.from_private_bytes(
        hashlib.sha256(b"round128-root-of-roots-service-key").digest())


class RootOfRootsServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.member_private_keys = {
            f"root-member-{i}": _member_private(f"root-member-{i}")
            for i in range(1, 6)
        }
        self.membership = RootContinuityQuorumMembership(
            membership_epoch=8,
            member_public_keys={
                member_id: _raw_public(key)
                for member_id, key in self.member_private_keys.items()
            },
        )
        self._open_root_fixture()
        self.replicas = self._create_replicas()
        self.certificate_1 = self._make_certificate(1, ZERO, "round128-root-1", "a")
        self.service_key = _service_key()
        self.service = self._make_service()
        self.pin = self.service.trust_pin_for_test_only()
        self.floor_zero = RootOfRootsExternalFloor()
        self.request_1 = self._request(
            "INITIALIZE", "root-of-roots-init-1", "1" * 64,
            self.certificate_1, 0, ZERO, 0, ZERO, True)
        self.init_receipt = self.service.initialize(self.request_1)
        self.init_request_digest = root_of_roots_request_digest(self.request_1)
        self.record_1 = copy.deepcopy(self.init_receipt["record"])
        self.floor_1 = RootOfRootsExternalFloor.from_record(self.record_1)

    def tearDown(self):
        self.temp.cleanup()

    def _open_root_fixture(self):
        base = self.directory / "business-root"
        self.root = SQLiteRootAuthority(
            base / "root.sqlite3",
            service_id="round128-witness-service",
            service_epoch=128,
            cluster_id="round128-witness-cluster",
        )
        self.anchor = SQLiteRootContinuityAnchor(base / "continuity.sqlite3")
        self.archive = ImmutableEnvelopeArchive(base / "archive")
        self.projection = SQLiteServingProjection(base / "projection.sqlite3")
        self.coordinator = RootCommitCoordinator(
            self.root, self.archive, self.anchor, self.projection)
        self.reconciler = RootContinuityReconciler(self.root, self.anchor)

    def _create_replicas(self):
        result = {}
        for member_id, private_key in self.member_private_keys.items():
            result[member_id] = SQLiteRootContinuityQuorumReplica(
                self.directory / "members" / f"{member_id}.sqlite3",
                member_id=member_id,
                membership=self.membership,
                signing_key=private_key,
                root=self.root,
                continuity=self.anchor,
            )
        return result

    def _commit_root_only(self, request_id: str, marker: str):
        sequence, record_digest = self.root.get_head(WITNESS, NAMESPACE, GENERATION)
        with self.assertRaises(SimulatedCrash):
            self.coordinator.submit(
                request_id=request_id,
                witness_id=WITNESS,
                namespace_id=NAMESPACE,
                namespace_generation=GENERATION,
                expected_sequence=sequence,
                expected_record_digest=record_digest,
                payload={"round128_marker": marker * 64},
                crash_at="after_root_commit",
            )
        self.reconciler.run_once(batch_size=1)

    def _make_certificate(self, position, previous_digest, request_id, marker):
        # Every checkpoint, including position 1, must follow a durable
        # Root commit and matching Continuity proof.
        self._commit_root_only(request_id, marker)
        checkpoint = build_root_continuity_checkpoint(
            self.root, self.anchor,
            membership_epoch=self.membership.membership_epoch,
            previous_checkpoint_digest=previous_digest,
        )
        self.assertEqual(checkpoint["position"], position)
        votes = [replica.vote(checkpoint) for replica in self.replicas.values()]
        certificate = build_quorum_certificate(checkpoint, votes, self.membership)
        return certificate

    def _make_service(self, snapshot=None):
        service = InMemoryRootOfRootsService(
            service_id=SERVICE_ID,
            service_epoch=SERVICE_EPOCH,
            cluster_id=CLUSTER_ID,
            key_id=KEY_ID,
            trust_revision=TRUST_REVISION,
            signing_key=self.service_key,
            membership=self.membership,
        )
        if snapshot is not None:
            service.restore_snapshot_for_test_only(snapshot)
        return service

    @staticmethod
    def _request(
        operation, request_id, nonce, certificate,
        expected_sequence, expected_record_digest,
        expected_checkpoint_position, expected_checkpoint_digest,
        expected_absent,
    ):
        return {
            "format": "cnc-root-of-roots-request-v1",
            "operation": operation,
            "witness_id": WITNESS,
            "namespace_id": NAMESPACE,
            "namespace_generation": GENERATION,
            "request_id": request_id,
            "nonce": nonce,
            "expected_external_sequence": expected_sequence,
            "expected_record_digest": expected_record_digest,
            "expected_checkpoint_position": expected_checkpoint_position,
            "expected_checkpoint_digest": expected_checkpoint_digest,
            "expected_absent": expected_absent,
            "certificate": certificate,
        }

    def _advance_request(self, request_id="root-of-roots-advance-2", nonce="2" * 64,
                         certificate=None):
        certificate = certificate or self.certificate_2
        return self._request(
            "ADVANCE_CAS", request_id, nonce, certificate,
            self.floor_1.external_sequence, self.floor_1.record_digest,
            self.floor_1.checkpoint_position, self.floor_1.checkpoint_digest,
            False,
        )

    def _ensure_certificate_2(self):
        if not hasattr(self, "certificate_2"):
            self.certificate_2 = self._make_certificate(
                2, self.certificate_1["checkpoint_digest"],
                "round128-root-2", "b")
        return self.certificate_2

    def _verify_mutation(self, receipt, request, floor):
        return verify_root_of_roots_receipt(
            receipt, self.pin, floor,
            expected_nonce=request["nonce"],
            expected_operation=request["operation"],
            expected_witness_id=WITNESS,
            expected_namespace_id=NAMESPACE,
            expected_namespace_generation=GENERATION,
            expected_request_id=request["request_id"],
            expected_request_digest=root_of_roots_request_digest(request),
        )

    def test_initialize_requires_explicit_expected_absent_and_records_checkpoint(self):
        verified = self._verify_mutation(self.init_receipt, self.request_1, self.floor_zero)
        self.assertEqual(verified.outcome, "COMMITTED")
        self.assertEqual(verified.external_sequence, 1)
        self.assertEqual(verified.checkpoint_position, 1)
        self.assertEqual(self.record_1["quorum_certificate_digest"], self.certificate_1["certificate_digest"])

    def test_initialize_rejects_missing_expected_absent_or_nonzero_floor(self):
        malformed = dict(self.request_1)
        malformed["expected_absent"] = False
        with self.assertRaises(RootOfRootsConflict):
            self.service.initialize(malformed)
        malformed = dict(self.request_1)
        malformed["expected_record_digest"] = "f" * 64
        with self.assertRaises(RootOfRootsConflict):
            self.service.initialize(malformed)

    def test_namespace_cannot_be_initialized_twice(self):
        duplicate = dict(self.request_1)
        duplicate["request_id"] = "root-of-roots-init-2"
        duplicate["nonce"] = "2" * 64
        with self.assertRaises(RootOfRootsConflict):
            self.service.initialize(duplicate)

    def test_invalid_or_missing_quorum_certificate_is_rejected(self):
        malformed = dict(self.request_1)
        malformed["request_id"] = "root-of-roots-bad-cert"
        malformed["nonce"] = "3" * 64
        malformed["certificate"] = {"format": "invalid"}
        empty_service = self._make_service()
        with self.assertRaises(RootOfRootsIntegrityError):
            empty_service.initialize(malformed)

    def test_valid_quorum_certificate_for_another_namespace_is_rejected(self):
        checkpoint = dict(self.certificate_1["checkpoint"])
        checkpoint["namespace_id"] = "/cnc/migration/isolated/round128-other/"
        checkpoint_digest = root_continuity_checkpoint_digest(checkpoint)
        votes = []
        for member_id, private_key in list(self.member_private_keys.items())[:3]:
            signature = private_key.sign(
                _vote_input(member_id, self.membership.membership_epoch, checkpoint_digest)
            )
            votes.append({
                "format": "cnc-root-continuity-quorum-vote-v1",
                "member_id": member_id,
                "membership_epoch": self.membership.membership_epoch,
                "checkpoint_digest": checkpoint_digest,
                "signature_base64": base64.b64encode(signature).decode("ascii"),
            })
        certificate = build_quorum_certificate(checkpoint, votes, self.membership)
        request = self._request(
            "ADVANCE_CAS",
            "namespace-mismatch-certificate",
            "9" * 64,
            certificate,
            self.floor_1.external_sequence,
            self.floor_1.record_digest,
            self.floor_1.checkpoint_position,
            self.floor_1.checkpoint_digest,
            False,
        )
        with self.assertRaisesRegex(RootOfRootsIntegrityError, "namespace/generation"):
            self.service.advance_cas(request)

    def test_two_of_five_certificate_is_not_accepted(self):
        from scripts.spare_parts_provider_grant_floor_witness_root_continuity_quorum import (
            RootContinuityQuorumUnavailable,
            build_quorum_certificate,
        )
        checkpoint = self.certificate_1["checkpoint"]
        votes = self.certificate_1["votes"][:2]
        with self.assertRaises(RootContinuityQuorumUnavailable):
            build_quorum_certificate(checkpoint, votes, self.membership)

    def test_advance_cas_binds_next_checkpoint_and_external_record_chain(self):
        self._ensure_certificate_2()
        request = self._advance_request()
        receipt = self.service.advance_cas(request)
        verified = self._verify_mutation(receipt, request, self.floor_1)
        self.assertEqual(verified.external_sequence, 2)
        self.assertEqual(verified.checkpoint_position, 2)
        self.assertEqual(receipt["record"]["previous_record_digest"], self.floor_1.record_digest)
        self.assertEqual(receipt["record"]["previous_checkpoint_digest"], self.floor_1.checkpoint_digest)

    def test_stale_external_sequence_or_record_digest_fails_compare_and_swap(self):
        self._ensure_certificate_2()
        first_advance = self._advance_request("advance-before-stale-cas", "5" * 64)
        committed = self.service.advance_cas(first_advance)
        record_2 = committed["record"]

        stale_sequence = self._request(
            "ADVANCE_CAS", "stale-external-sequence", "6" * 64,
            self.certificate_2,
            self.floor_1.external_sequence, self.floor_1.record_digest,
            self.floor_1.checkpoint_position, self.floor_1.checkpoint_digest,
            False,
        )
        with self.assertRaisesRegex(RootOfRootsConflict, "EXTERNAL_HIGH_WATER_CAS_CONFLICT"):
            self.service.advance_cas(stale_sequence)

        stale_checkpoint = self._request(
            "ADVANCE_CAS", "stale-checkpoint-cas", "7" * 64,
            self.certificate_2,
            record_2["external_sequence"], record_2["record_digest"],
            record_2["checkpoint_position"], "f" * 64,
            False,
        )
        with self.assertRaisesRegex(RootOfRootsConflict, "EXTERNAL_HIGH_WATER_CAS_CONFLICT"):
            self.service.advance_cas(stale_checkpoint)

    def test_two_concurrent_advance_cas_requests_have_one_winner(self):
        self._ensure_certificate_2()
        a = self._advance_request("advance-race-a", "6" * 64)
        b = self._advance_request("advance-race-b", "7" * 64)
        barrier = threading.Barrier(3)

        def apply(request):
            barrier.wait()
            try:
                return ("ok", self.service.advance_cas(request))
            except RootOfRootsConflict:
                return ("conflict", None)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(apply, a), pool.submit(apply, b)]
            barrier.wait()
            results = [f.result(timeout=5) for f in futures]
        self.assertEqual(sorted(result[0] for result in results), ["conflict", "ok"])
        head = self.service.get_head(WITNESS, NAMESPACE, "8" * 64)
        self.assertEqual(head["head"]["external_sequence"], 2)

    def test_exact_request_replay_returns_identical_signed_receipt(self):
        self._ensure_certificate_2()
        request = self._advance_request()
        first = self.service.advance_cas(request)
        second = self.service.advance_cas(request)
        self.assertEqual(first, second)

    def test_request_id_reuse_with_changed_nonce_or_payload_is_rejected(self):
        changed = dict(self.request_1)
        changed["nonce"] = "9" * 64
        with self.assertRaisesRegex(RootOfRootsConflict, "IDEMPOTENCY_KEY_REUSE"):
            self.service.initialize(changed)

    def test_receipt_binds_service_identity_epoch_cluster_key_and_trust_revision(self):
        wrong_pin = RootOfRootsTrustPin(
            service_id=SERVICE_ID, service_epoch=SERVICE_EPOCH + 1,
            cluster_id=CLUSTER_ID, key_id=KEY_ID, trust_revision=TRUST_REVISION,
            public_key=self.pin.public_key)
        with self.assertRaises(RootOfRootsIntegrityError):
            verify_root_of_roots_receipt(
                self.init_receipt, wrong_pin, self.floor_zero,
                expected_nonce=self.request_1["nonce"], expected_operation="INITIALIZE",
                expected_witness_id=WITNESS, expected_namespace_id=NAMESPACE,
                expected_namespace_generation=GENERATION,
                expected_request_id=self.request_1["request_id"],
                expected_request_digest=self.init_request_digest)

    def test_nonce_mismatch_or_receipt_tampering_is_rejected(self):
        with self.assertRaisesRegex(RootOfRootsIntegrityError, "nonce mismatch"):
            self._verify_mutation(self.init_receipt, dict(self.request_1, nonce="a" * 64), self.floor_zero)
        tampered = dict(self.init_receipt)
        tampered["cluster_id"] = "attacker-cluster"
        with self.assertRaises(RootOfRootsIntegrityError):
            verify_root_of_roots_receipt(
                tampered, self.pin, self.floor_zero,
                expected_nonce=self.request_1["nonce"], expected_operation="INITIALIZE",
                expected_witness_id=WITNESS, expected_namespace_id=NAMESPACE,
                expected_namespace_generation=GENERATION,
                expected_request_id=self.request_1["request_id"],
                expected_request_digest=self.init_request_digest)

    def test_get_head_is_nonce_bound_signed_and_floor_checked(self):
        receipt = self.service.get_head(WITNESS, NAMESPACE, "b" * 64)
        verified = verify_root_of_roots_receipt(
            receipt, self.pin, self.floor_1,
            expected_nonce="b" * 64, expected_operation="GET_HEAD",
            expected_witness_id=WITNESS, expected_namespace_id=NAMESPACE,
                expected_namespace_generation=GENERATION)
        self.assertEqual(verified.head_record_digest, self.floor_1.record_digest)

    def test_get_request_recovers_lost_mutation_response(self):
        self._ensure_certificate_2()
        request = self._advance_request("lost-response-2", "c" * 64)
        # The caller loses this successful AdvanceCAS response.
        self.service.advance_cas(request)
        req_digest = root_of_roots_request_digest(request)
        recovered = self.service.get_request(
            WITNESS, NAMESPACE, request["request_id"], req_digest, "d" * 64)
        floor = RootOfRootsExternalFloor.from_record(recovered["head"])
        verified = verify_root_of_roots_receipt(
            recovered, self.pin, floor,
            expected_nonce="d" * 64, expected_operation="GET_REQUEST",
            expected_witness_id=WITNESS, expected_namespace_id=NAMESPACE,
            expected_namespace_generation=GENERATION,
            expected_request_id=request["request_id"],
            expected_request_digest=req_digest)
        self.assertEqual(verified.record_digest, recovered["record"]["record_digest"])

    def test_get_request_rejects_reused_id_with_wrong_request_digest(self):
        with self.assertRaisesRegex(RootOfRootsConflict, "IDEMPOTENCY_KEY_REUSE"):
            self.service.get_request(WITNESS, NAMESPACE, self.request_1["request_id"], "f" * 64, "e" * 64)

    def test_service_state_rollback_with_same_signing_key_is_rejected_by_external_floor(self):
        snapshot_at_1 = self.service.snapshot_for_test_only()
        self._ensure_certificate_2()
        request_2 = self._advance_request("advance-2-for-rollback", "f" * 64)
        receipt_2 = self.service.advance_cas(request_2)
        floor_2 = RootOfRootsExternalFloor.from_record(receipt_2["record"])
        self._verify_mutation(receipt_2, request_2, self.floor_1)

        # Restore Root-of-Roots records and request outcomes to position 1 while
        # retaining the same configured service identity and signing private key.
        rolled_back_service = self._make_service(snapshot_at_1)
        stale_signed_head = rolled_back_service.get_head(WITNESS, NAMESPACE, "1" * 64)
        # The response is genuinely signed by the pinned service key. Its signature
        # alone is insufficient: the out-of-band floor at sequence 2 rejects it.
        verify_root_of_roots_receipt(
            stale_signed_head, self.pin, self.floor_1,
            expected_nonce="1" * 64, expected_operation="GET_HEAD",
            expected_witness_id=WITNESS, expected_namespace_id=NAMESPACE,
                expected_namespace_generation=GENERATION)
        with self.assertRaisesRegex(RootOfRootsRollback, "BELOW_EXTERNAL_FLOOR"):
            verify_root_of_roots_receipt(
                stale_signed_head, self.pin, floor_2,
                expected_nonce="1" * 64, expected_operation="GET_HEAD",
                expected_witness_id=WITNESS, expected_namespace_id=NAMESPACE,
                expected_namespace_generation=GENERATION)

    def test_old_checkpoint_certificate_cannot_advance_external_head(self):
        request = self._request(
            "ADVANCE_CAS", "replay-old-checkpoint", "2" * 64,
            self.certificate_1, 1, self.floor_1.record_digest,
            1, self.floor_1.checkpoint_digest, False)
        with self.assertRaises(RootOfRootsConflict):
            self.service.advance_cas(request)

    def test_uninitialized_namespace_read_is_signed_but_cannot_satisfy_nonzero_floor(self):
        service = self._make_service()
        receipt = service.get_head(WITNESS, NAMESPACE, "4" * 64)
        empty_floor = RootOfRootsExternalFloor()
        verified = verify_root_of_roots_receipt(
            receipt, self.pin, empty_floor,
            expected_nonce="4" * 64, expected_operation="GET_HEAD",
            expected_witness_id=WITNESS, expected_namespace_id=NAMESPACE,
                expected_namespace_generation=GENERATION)
        self.assertEqual(verified.outcome, "NOT_INITIALIZED")
        with self.assertRaises(RootOfRootsRollback):
            verify_root_of_roots_receipt(
                receipt, self.pin, self.floor_1,
                expected_nonce="4" * 64, expected_operation="GET_HEAD",
                expected_witness_id=WITNESS, expected_namespace_id=NAMESPACE,
                expected_namespace_generation=GENERATION)


    def test_get_record_returns_signed_historical_record_and_current_head(self):
        from scripts.spare_parts_provider_grant_floor_witness_external_floor_authority import (
            verify_root_of_roots_record_receipt,
        )
        self._ensure_certificate_2()
        request = self._advance_request("root-get-record-head-2", "9" * 64)
        second = self.service.advance_cas(request)
        receipt = self.service.get_record(WITNESS, NAMESPACE, 1, "a" * 64)
        self.assertEqual(receipt["operation"], "GET_RECORD")
        self.assertEqual(receipt["outcome"], "RECORD")
        self.assertEqual(receipt["record"]["external_sequence"], 1)
        self.assertEqual(receipt["head"]["external_sequence"], 2)
        evidence = verify_root_of_roots_record_receipt(
            receipt,
            self.pin,
            self.floor_zero,
            expected_nonce="a" * 64,
            expected_witness_id=WITNESS,
            expected_namespace_id=NAMESPACE,
            expected_namespace_generation=GENERATION,
            expected_external_sequence=1,
        )
        self.assertEqual(evidence.record["record_digest"], self.floor_1.record_digest)
        self.assertEqual(evidence.head["record_digest"], second["record"]["record_digest"])

    def test_get_record_requires_exact_successor_of_supplied_floor(self):
        from scripts.spare_parts_provider_grant_floor_witness_external_floor_authority import (
            verify_root_of_roots_record_receipt,
        )
        receipt = self.service.get_record(WITNESS, NAMESPACE, 1, "b" * 64)
        with self.assertRaisesRegex(RootOfRootsError, "DOES_NOT_EXTEND"):
            verify_root_of_roots_record_receipt(
                receipt,
                self.pin,
                self.floor_1,
                expected_nonce="b" * 64,
                expected_witness_id=WITNESS,
                expected_namespace_id=NAMESPACE,
                expected_namespace_generation=GENERATION,
                expected_external_sequence=1,
            )

    def test_get_record_rejects_missing_sequence(self):
        with self.assertRaisesRegex(RootOfRootsConflict, "RECORD_NOT_FOUND"):
            self.service.get_record(WITNESS, NAMESPACE, 2, "c" * 64)


class SQLiteRootOfRootsServiceTests(RootOfRootsServiceTests):
    """Run the protocol suite against a restart-persistent SQLite adapter."""

    def setUp(self):
        self._sqlite_service_count = 0
        super().setUp()

    def _new_sqlite_service(
        self,
        database,
        *,
        service_id=SERVICE_ID,
        service_key=None,
        membership=None,
        timeout=15.0,
    ):
        return SQLiteRootOfRootsService(
            database,
            service_id=service_id,
            service_epoch=SERVICE_EPOCH,
            cluster_id=CLUSTER_ID,
            key_id=KEY_ID,
            trust_revision=TRUST_REVISION,
            signing_key=service_key or self.service_key,
            membership=membership or self.membership,
            timeout=timeout,
        )

    def _make_service(self, snapshot=None):
        if snapshot is not None:
            raise AssertionError("SQLite rollback is tested with a real database snapshot")
        self._sqlite_service_count += 1
        database = self.directory / f"root-of-roots-{self._sqlite_service_count}.sqlite3"
        service = self._new_sqlite_service(database)
        if self._sqlite_service_count == 1:
            self.main_database = database
        return service

    @unittest.skip("The parent test injects an in-memory-only snapshot; SQLite rollback is tested below.")
    def test_service_state_rollback_with_same_signing_key_is_rejected_by_external_floor(self):
        pass

    def test_reopen_restores_head_and_exact_signed_idempotency_receipt(self):
        reopened = self._new_sqlite_service(self.main_database)
        self.assertEqual(reopened.initialize(self.request_1), self.init_receipt)
        receipt = reopened.get_head(WITNESS, NAMESPACE, "a" * 64)
        verified = verify_root_of_roots_receipt(
            receipt,
            self.pin,
            self.floor_1,
            expected_nonce="a" * 64,
            expected_operation="GET_HEAD",
            expected_witness_id=WITNESS,
            expected_namespace_id=NAMESPACE,
            expected_namespace_generation=GENERATION,
        )
        self.assertEqual(verified.head_record_digest, self.floor_1.record_digest)

    def test_get_request_recovers_committed_result_after_service_restart(self):
        self._ensure_certificate_2()
        request = self._advance_request("sqlite-restart-recovery", "b" * 64)
        committed = self.service.advance_cas(request)
        request_digest = root_of_roots_request_digest(request)
        reopened = self._new_sqlite_service(self.main_database)
        recovered = reopened.get_request(
            WITNESS, NAMESPACE, request["request_id"], request_digest, "c" * 64
        )
        verified = verify_root_of_roots_receipt(
            recovered,
            self.pin,
            RootOfRootsExternalFloor.from_record(committed["record"]),
            expected_nonce="c" * 64,
            expected_operation="GET_REQUEST",
            expected_witness_id=WITNESS,
            expected_namespace_id=NAMESPACE,
            expected_namespace_generation=GENERATION,
            expected_request_id=request["request_id"],
            expected_request_digest=request_digest,
        )
        self.assertEqual(verified.record_digest, committed["record"]["record_digest"])

    def test_two_service_instances_have_one_transactional_cas_winner(self):
        self._ensure_certificate_2()
        second = self._new_sqlite_service(self.main_database)
        request_a = self._advance_request("sqlite-race-a", "d" * 64)
        request_b = self._advance_request("sqlite-race-b", "e" * 64)
        barrier = threading.Barrier(3)

        def apply(service, request):
            barrier.wait()
            try:
                return ("ok", service.advance_cas(request))
            except RootOfRootsConflict:
                return ("conflict", None)

        with ThreadPoolExecutor(max_workers=2) as pool:
            first_future = pool.submit(apply, self.service, request_a)
            second_future = pool.submit(apply, second, request_b)
            barrier.wait()
            outcomes = [first_future.result(timeout=10), second_future.result(timeout=10)]
        self.assertEqual(sorted(item[0] for item in outcomes), ["conflict", "ok"])
        head = second.get_head(WITNESS, NAMESPACE, "f" * 64)
        self.assertEqual(head["head"]["external_sequence"], 2)

    def test_sqlite_database_must_be_file_backed(self):
        with self.assertRaisesRegex(RootOfRootsError, "PERSISTENT_DATABASE_REQUIRED"):
            self._new_sqlite_service(":memory:")

    def test_service_identity_or_signing_key_drift_is_rejected(self):
        with self.assertRaisesRegex(RootOfRootsIntegrityError, "PIN_MISMATCH"):
            self._new_sqlite_service(self.main_database, service_id="different-service")
        changed_key = Ed25519PrivateKey.from_private_bytes(
            hashlib.sha256(b"changed-root-of-roots-service-key").digest()
        )
        with self.assertRaisesRegex(RootOfRootsIntegrityError, "PIN_MISMATCH"):
            self._new_sqlite_service(self.main_database, service_key=changed_key)

    def test_quorum_membership_drift_is_rejected(self):
        changed_members = dict(self.membership.member_public_keys)
        changed_members["root-member-1"] = _raw_public(_member_private("changed-member-1"))
        changed = RootContinuityQuorumMembership(
            membership_epoch=self.membership.membership_epoch,
            member_public_keys=changed_members,
            threshold=self.membership.threshold,
        )
        with self.assertRaisesRegex(RootOfRootsIntegrityError, "PIN_MISMATCH"):
            self._new_sqlite_service(self.main_database, membership=changed)

    def test_missing_configuration_row_cannot_be_reinitialized_over_existing_data(self):
        db = sqlite3.connect(self.main_database)
        try:
            db.execute("DELETE FROM root_of_roots_service_config WHERE singleton=1")
            db.commit()
        finally:
            db.close()
        with self.assertRaisesRegex(RootOfRootsIntegrityError, "CONFIG_MISSING"):
            self._new_sqlite_service(self.main_database)

    def test_persisted_record_tampering_fails_closed_on_read(self):
        db = sqlite3.connect(self.main_database)
        try:
            db.execute(
                """UPDATE root_of_roots_records SET record_json=?
                WHERE witness_id=? AND namespace_id=? AND external_sequence=1""",
                (b"{}", WITNESS, NAMESPACE),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaises(RootOfRootsIntegrityError):
            self._new_sqlite_service(self.main_database)

    def test_persisted_request_and_receipt_tampering_fail_closed(self):
        for column in ("request_json", "receipt_json"):
            with self.subTest(column=column):
                database = self.directory / f"tampered-{column}.sqlite3"
                shutil.copyfile(self.main_database, database)
                for suffix in ("-wal", "-shm"):
                    source_sidecar = Path(str(self.main_database) + suffix)
                    target_sidecar = Path(str(database) + suffix)
                    if source_sidecar.exists():
                        shutil.copyfile(source_sidecar, target_sidecar)
                db = sqlite3.connect(database)
                try:
                    db.execute(
                        f"""UPDATE root_of_roots_requests SET {column}=?
                        WHERE witness_id=? AND namespace_id=? AND external_sequence=1""",
                        (b"{}", WITNESS, NAMESPACE),
                    )
                    db.commit()
                finally:
                    db.close()
                with self.assertRaises(RootOfRootsIntegrityError):
                    self._new_sqlite_service(database)

    def test_head_metadata_tampering_fails_closed(self):
        db = sqlite3.connect(self.main_database)
        try:
            db.execute(
                """UPDATE root_of_roots_heads SET record_digest=?
                WHERE witness_id=? AND namespace_id=?""",
                ("f" * 64, WITNESS, NAMESPACE),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaisesRegex(RootOfRootsIntegrityError, "HEAD_MISMATCH"):
            self._new_sqlite_service(self.main_database)

    def test_database_common_snapshot_rollback_requires_out_of_band_floor(self):
        backup = self.directory / "root-of-roots-position-1.sqlite3"
        source = sqlite3.connect(self.main_database)
        destination = sqlite3.connect(backup)
        try:
            source.backup(destination)
        finally:
            destination.close()
            source.close()

        self._ensure_certificate_2()
        request_2 = self._advance_request("sqlite-advance-before-rollback", "7" * 64)
        receipt_2 = self.service.advance_cas(request_2)
        floor_2 = RootOfRootsExternalFloor.from_record(receipt_2["record"])

        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(self.main_database) + suffix)
            if sidecar.exists():
                sidecar.unlink()
        shutil.copyfile(backup, self.main_database)
        rolled_back = self._new_sqlite_service(self.main_database)
        stale_signed_head = rolled_back.get_head(WITNESS, NAMESPACE, "8" * 64)
        verify_root_of_roots_receipt(
            stale_signed_head,
            self.pin,
            self.floor_1,
            expected_nonce="8" * 64,
            expected_operation="GET_HEAD",
            expected_witness_id=WITNESS,
            expected_namespace_id=NAMESPACE,
            expected_namespace_generation=GENERATION,
        )
        with self.assertRaisesRegex(RootOfRootsRollback, "BELOW_EXTERNAL_FLOOR"):
            verify_root_of_roots_receipt(
                stale_signed_head,
                self.pin,
                floor_2,
                expected_nonce="8" * 64,
                expected_operation="GET_HEAD",
                expected_witness_id=WITNESS,
                expected_namespace_id=NAMESPACE,
                expected_namespace_generation=GENERATION,
            )


    def test_all_four_compare_and_swap_fields_are_enforced(self):
        self._ensure_certificate_2()
        invalid_values = {
            "expected_external_sequence": 0,
            "expected_record_digest": "f" * 64,
            "expected_checkpoint_position": 0,
            "expected_checkpoint_digest": "e" * 64,
        }
        for index, (field, value) in enumerate(invalid_values.items(), 1):
            with self.subTest(field=field):
                request = self._advance_request(
                    f"sqlite-cas-field-{field}",
                    f"{index:x}" * 64,
                )
                request[field] = value
                with self.assertRaises(RootOfRootsConflict):
                    self.service.advance_cas(request)

    def test_namespace_generation_is_bound_to_quorum_certificate(self):
        self._ensure_certificate_2()
        request = self._advance_request(
            "sqlite-generation-drift", "9" * 64
        )
        request["namespace_generation"] = "attacker-generation"
        with self.assertRaisesRegex(RootOfRootsIntegrityError, "namespace/generation"):
            self.service.advance_cas(request)

    def test_deleted_prefix_record_creates_a_rejected_chain_gap(self):
        self._ensure_certificate_2()
        request = self._advance_request(
            "sqlite-chain-gap-advance", "a" * 64
        )
        self.service.advance_cas(request)
        db = sqlite3.connect(self.main_database)
        try:
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute(
                """DELETE FROM root_of_roots_records
                WHERE witness_id=? AND namespace_id=? AND external_sequence=1""",
                (WITNESS, NAMESPACE),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaisesRegex(RootOfRootsIntegrityError, "CHAIN_OR_REQUEST_GAP"):
            self._new_sqlite_service(self.main_database)

    def test_sqlite_writer_lock_expires_as_unavailable_without_partial_commit(self):
        self._ensure_certificate_2()
        request = self._advance_request(
            "sqlite-writer-lock-timeout", "b" * 64
        )
        short_timeout = self._new_sqlite_service(
            self.main_database, timeout=0.05
        )
        lock = sqlite3.connect(self.main_database, isolation_level=None)
        try:
            lock.execute("BEGIN IMMEDIATE")
            with self.assertRaisesRegex(RootOfRootsUnavailable, "SQLITE_UNAVAILABLE"):
                short_timeout.advance_cas(request)
        finally:
            if lock.in_transaction:
                lock.execute("ROLLBACK")
            lock.close()
        head = short_timeout.get_head(WITNESS, NAMESPACE, "c" * 64)
        verified = verify_root_of_roots_receipt(
            head,
            self.pin,
            self.floor_1,
            expected_nonce="c" * 64,
            expected_operation="GET_HEAD",
            expected_witness_id=WITNESS,
            expected_namespace_id=NAMESPACE,
            expected_namespace_generation=GENERATION,
        )
        self.assertEqual(verified.external_sequence, 1)

    def test_sqlite_backend_is_injected_into_mtls_gateway_for_four_operations_and_restart(self):
        from test_spare_parts_provider_grant_floor_witness_root_of_roots_mtls_http import (
            _make_ca,
            _make_leaf,
            _write_pair,
        )
        from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_mtls_http import (
            HTTPSRootOfRootsTransport,
            RootOfRootsHTTPNamespace,
            create_root_of_roots_mtls_http_server,
        )
        from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_durable_trust_registry import (
            SQLiteRemoteWitnessTrustRegistry,
        )
        from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_mtls_identity import (
            create_remote_witness_mtls_server_context,
        )

        tls_dir = self.directory / "sqlite-gateway"
        tls_dir.mkdir(parents=True, exist_ok=True)
        ca_key, ca_cert = _make_ca()
        server_key, server_cert = _make_leaf(
            ca_key, ca_cert, "round130-localhost", server=True
        )
        client_key, client_cert = _make_leaf(
            ca_key, ca_cert, "round130-sqlite-client"
        )
        server_cert_path, server_key_path = _write_pair(
            tls_dir, "server", server_key, server_cert
        )
        client_cert_path, client_key_path = _write_pair(
            tls_dir, "client", client_key, client_cert
        )
        ca_path = tls_dir / "ca.pem"
        ca_path.write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))

        registry = SQLiteRemoteWitnessTrustRegistry(
            tls_dir / "trust-registry.sqlite3",
            admin_principal_ids={"round130-admin"},
        )
        registry.register_certificate(
            client_cert.public_bytes(serialization.Encoding.DER),
            principal_id="round130-client",
            witness_ids={WITNESS},
            namespace_ids={"root-of-roots-round130"},
            operations={"INITIALIZE", "ADVANCE_CAS", "GET_HEAD", "GET_REQUEST"},
            actor_principal_id="round130-admin",
            expected_trust_revision=registry.trust_revision,
            request_id="round130-register-sqlite-client",
        )
        namespace = RootOfRootsHTTPNamespace(
            WITNESS,
            NAMESPACE,
            GENERATION,
            "root-of-roots-round130",
        )
        database = tls_dir / "root-of-roots.sqlite3"
        service = self._new_sqlite_service(database)
        server_context = create_remote_witness_mtls_server_context(
            server_certfile=str(server_cert_path),
            server_keyfile=str(server_key_path),
            client_ca_file=str(ca_path),
        )
        server = create_root_of_roots_mtls_http_server(
            ("127.0.0.1", 0),
            namespace=namespace,
            service=service,
            trust_registry=registry,
            server_ssl_context=server_context,
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            transport = HTTPSRootOfRootsTransport(
                f"https://127.0.0.1:{server.server_port}",
                namespace=namespace,
                ca_file=str(ca_path),
                client_certfile=str(client_cert_path),
                client_keyfile=str(client_key_path),
                timeout=3,
            )

            initialized = transport.initialize(self.request_1)
            self.assertEqual(initialized, service.initialize(self.request_1))
            self._verify_mutation(initialized, self.request_1, self.floor_zero)

            self._ensure_certificate_2()
            request_2 = self._advance_request(
                "sqlite-mtls-gateway-advance", "d" * 64
            )
            committed = transport.advance_cas(request_2)
            verified_commit = self._verify_mutation(
                committed, request_2, self.floor_1
            )
            self.assertEqual(verified_commit.outcome, "COMMITTED")
            floor_2 = RootOfRootsExternalFloor.from_record(committed["record"])

            head_receipt = transport.get_head(
                WITNESS, NAMESPACE, "e" * 64
            )
            verified_head = verify_root_of_roots_receipt(
                head_receipt,
                self.pin,
                floor_2,
                expected_nonce="e" * 64,
                expected_operation="GET_HEAD",
                expected_witness_id=WITNESS,
                expected_namespace_id=NAMESPACE,
                expected_namespace_generation=GENERATION,
            )
            self.assertEqual(
                verified_head.head_record_digest, floor_2.record_digest
            )

            request_digest = root_of_roots_request_digest(request_2)
            request_receipt = transport.get_request(
                WITNESS,
                NAMESPACE,
                request_2["request_id"],
                request_digest,
                "f" * 64,
            )
            verified_request = verify_root_of_roots_receipt(
                request_receipt,
                self.pin,
                floor_2,
                expected_nonce="f" * 64,
                expected_operation="GET_REQUEST",
                expected_witness_id=WITNESS,
                expected_namespace_id=NAMESPACE,
                expected_namespace_generation=GENERATION,
                expected_request_id=request_2["request_id"],
                expected_request_digest=request_digest,
            )
            self.assertEqual(
                verified_request.record_digest, floor_2.record_digest
            )

            restarted_service = self._new_sqlite_service(database)
            server.service = restarted_service
            after_restart = transport.get_head(
                WITNESS, NAMESPACE, "1" * 64
            )
            verified_after_restart = verify_root_of_roots_receipt(
                after_restart,
                self.pin,
                floor_2,
                expected_nonce="1" * 64,
                expected_operation="GET_HEAD",
                expected_witness_id=WITNESS,
                expected_namespace_id=NAMESPACE,
                expected_namespace_generation=GENERATION,
            )
            self.assertEqual(
                verified_after_restart.head_record_digest,
                floor_2.record_digest,
            )

            recovered_after_restart = transport.get_request(
                WITNESS,
                NAMESPACE,
                request_2["request_id"],
                request_digest,
                "2" * 64,
            )
            verified_recovered_after_restart = verify_root_of_roots_receipt(
                recovered_after_restart,
                self.pin,
                floor_2,
                expected_nonce="2" * 64,
                expected_operation="GET_REQUEST",
                expected_witness_id=WITNESS,
                expected_namespace_id=NAMESPACE,
                expected_namespace_generation=GENERATION,
                expected_request_id=request_2["request_id"],
                expected_request_digest=request_digest,
            )
            self.assertEqual(
                verified_recovered_after_restart.record_digest,
                floor_2.record_digest,
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
