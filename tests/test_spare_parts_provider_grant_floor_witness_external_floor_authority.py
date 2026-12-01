from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import shutil
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_external_floor_authority import (
    ExternalFloorAuthorityConflict,
    ExternalFloorAuthorityError,
    ExternalFloorAuthorityIntegrityError,
    ExternalFloorAuthorityRollback,
    ExternalFloorAuthorityUnavailable,
    RootOfRootsExternalFloorAuthorityCoordinator,
    RootOfRootsExternalFloorAuthorityTrustPin,
    SQLiteRootOfRootsExternalFloorAuthority,
    external_floor_authority_request_digest,
    verify_external_floor_authority_receipt,
    verify_root_of_roots_record_receipt,
)
from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import (
    RootOfRootsExternalFloor,
    RootOfRootsError,
    root_of_roots_request_digest,
)
from test_spare_parts_provider_grant_floor_witness_root_of_roots_service import (
    RootOfRootsServiceTests,
    NAMESPACE,
    SERVICE_ID,
    WITNESS,
    ZERO,
)


AUTHORITY_ID = "round131-floor-authority"
AUTHORITY_EPOCH = 1
AUTHORITY_CLUSTER = "round131-floor-authority-cluster"
AUTHORITY_KEY_ID = "round131-floor-authority-key"
AUTHORITY_TRUST_REVISION = 1


def _authority_key():
    return Ed25519PrivateKey.from_private_bytes(
        hashlib.sha256(b"round131-external-floor-authority-signing-key").digest()
    )


class ExternalFloorAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.root_fixture = RootOfRootsServiceTests(
            "test_initialize_requires_explicit_expected_absent_and_records_checkpoint"
        )
        self.root_fixture.setUp()
        self.directory = self.root_fixture.directory
        self.root_pin = self.root_fixture.pin
        self.service = self.root_fixture.service
        self.authority_key = _authority_key()
        self.database = self.directory / "external-floor-authority.sqlite3"
        self.authority = self._new_authority(self.database)
        self.authority_pin = self.authority.trust_pin_for_test_only()
        self.zero_floor = RootOfRootsExternalFloor()

    def tearDown(self):
        self.root_fixture.tearDown()

    def _new_authority(self, database, *, root_pin=None, key=None, timeout=15.0, authority_id=AUTHORITY_ID):
        return SQLiteRootOfRootsExternalFloorAuthority(
            database,
            authority_id=authority_id,
            authority_epoch=AUTHORITY_EPOCH,
            cluster_id=AUTHORITY_CLUSTER,
            key_id=AUTHORITY_KEY_ID,
            trust_revision=AUTHORITY_TRUST_REVISION,
            signing_key=key or self.authority_key,
            root_of_roots_pin=root_pin or self.root_pin,
            timeout=timeout,
        )

    def _request(self, operation, request_id, nonce, root_receipt, floor=None):
        floor = floor or self.zero_floor
        return {
            "format": "cnc-root-of-roots-external-floor-authority-request-v1",
            "operation": operation,
            "witness_id": WITNESS,
            "namespace_id": NAMESPACE,
            "namespace_generation": "namespace-generation-128",
            "request_id": request_id,
            "nonce": nonce,
            "expected_absent": floor.external_sequence == 0,
            "expected_external_sequence": floor.external_sequence,
            "expected_record_digest": floor.record_digest,
            "expected_checkpoint_position": floor.checkpoint_position,
            "expected_checkpoint_digest": floor.checkpoint_digest,
            "root_receipt": root_receipt,
        }

    def _verify(self, receipt, operation, nonce, floor=None, request_id=None, request_digest=None):
        return verify_external_floor_authority_receipt(
            receipt,
            self.authority_pin,
            self.root_pin,
            expected_nonce=nonce,
            expected_operation=operation,
            expected_witness_id=WITNESS,
            expected_namespace_id=NAMESPACE,
            expected_namespace_generation="namespace-generation-128",
            expected_request_id=request_id,
            expected_request_digest=request_digest,
            minimum_floor=floor,
        )

    def _advance_root(self, request_id="round131-root-advance-2", nonce="2" * 64):
        self.root_fixture._ensure_certificate_2()
        request = self.root_fixture._advance_request(request_id, nonce)
        receipt = self.service.advance_cas(request)
        return request, receipt

    def test_initialize_floor_requires_signed_root_genesis_and_returns_signed_receipt(self):
        request = self._request(
            "INITIALIZE_FLOOR", "round131-floor-init-1", "a" * 64,
            self.root_fixture.init_receipt,
        )
        receipt = self.authority.initialize_floor(request)
        digest = external_floor_authority_request_digest(request)
        verified = self._verify(
            receipt, "INITIALIZE_FLOOR", "a" * 64,
            request_id=request["request_id"], request_digest=digest,
        )
        self.assertEqual(verified.outcome, "COMMITTED")
        self.assertEqual(verified.floor.external_sequence, 1)
        self.assertEqual(verified.record_digest, self.root_fixture.record_1["record_digest"])

    def test_get_floor_and_get_request_restore_committed_state_after_restart(self):
        request = self._request(
            "INITIALIZE_FLOOR", "round131-floor-restart-init", "b" * 64,
            self.root_fixture.init_receipt,
        )
        committed = self.authority.initialize_floor(request)
        request_digest = external_floor_authority_request_digest(request)
        reopened = self._new_authority(self.database)

        floor_receipt = reopened.get_floor(
            WITNESS, NAMESPACE, "namespace-generation-128", "c" * 64
        )
        verified_floor = self._verify(
            floor_receipt, "GET_FLOOR", "c" * 64, floor=self.zero_floor
        )
        self.assertEqual(verified_floor.floor.external_sequence, 1)

        request_receipt = reopened.get_request(
            WITNESS, NAMESPACE, "namespace-generation-128",
            request["request_id"], request_digest, "d" * 64,
        )
        verified_request = self._verify(
            request_receipt, "GET_REQUEST", "d" * 64,
            request_id=request["request_id"], request_digest=request_digest,
        )
        self.assertEqual(verified_request.outcome, "COMMITTED")
        self.assertEqual(verified_request.record_digest, committed["record"]["record_digest"])

    def test_exact_replay_returns_original_signed_receipt_and_changed_nonce_conflicts(self):
        request = self._request(
            "INITIALIZE_FLOOR", "round131-floor-idempotent", "e" * 64,
            self.root_fixture.init_receipt,
        )
        first = self.authority.initialize_floor(request)
        replay = self.authority.initialize_floor(request)
        self.assertEqual(first, replay)

        changed = dict(request)
        changed["nonce"] = "f" * 64
        with self.assertRaisesRegex(ExternalFloorAuthorityConflict, "IDEMPOTENCY_KEY_REUSE"):
            self.authority.initialize_floor(changed)

    def test_four_field_cas_conflict_does_not_advance_floor(self):
        init = self._request(
            "INITIALIZE_FLOOR", "round131-floor-cas-init", "1" * 64,
            self.root_fixture.init_receipt,
        )
        self.authority.initialize_floor(init)
        root_request, root_receipt = self._advance_root()
        stale = self._request(
            "ADVANCE_FLOOR_CAS", "round131-floor-cas-stale", "2" * 64,
            root_receipt,
            RootOfRootsExternalFloor(1, "f" * 64, 1, "e" * 64),
        )
        with self.assertRaises(ExternalFloorAuthorityConflict):
            self.authority.advance_floor_cas(stale)
        head = self.authority.get_floor(
            WITNESS, NAMESPACE, "namespace-generation-128", "3" * 64
        )
        self.assertEqual(head["floor"]["external_sequence"], 1)

    def test_tampered_root_receipt_is_rejected_before_floor_mutation(self):
        tampered = dict(self.root_fixture.init_receipt)
        tampered["record"] = dict(tampered["record"])
        tampered["record"]["record_digest"] = "f" * 64
        request = self._request(
            "INITIALIZE_FLOOR", "round131-floor-tampered-source", "4" * 64,
            tampered,
        )
        with self.assertRaises(ExternalFloorAuthorityIntegrityError):
            self.authority.initialize_floor(request)
        receipt = self.authority.get_floor(
            WITNESS, NAMESPACE, "namespace-generation-128", "5" * 64
        )
        self.assertEqual(receipt["floor"]["external_sequence"], 0)

    def test_authority_trust_pin_or_root_pin_drift_is_rejected(self):
        self.authority.initialize_floor(self._request(
            "INITIALIZE_FLOOR", "round131-floor-pin-init", "6" * 64,
            self.root_fixture.init_receipt,
        ))
        with self.assertRaisesRegex(ExternalFloorAuthorityIntegrityError, "MISMATCH"):
            self._new_authority(self.database, authority_id="different-authority")
        from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import RootOfRootsTrustPin
        changed_root_pin = RootOfRootsTrustPin(
            self.root_pin.service_id, self.root_pin.service_epoch,
            self.root_pin.cluster_id, self.root_pin.key_id,
            self.root_pin.trust_revision, b"z" * 32,
        )
        with self.assertRaisesRegex(ExternalFloorAuthorityIntegrityError, "MISMATCH"):
            self._new_authority(self.database, root_pin=changed_root_pin)

    def test_persisted_head_tampering_fails_closed_on_restart(self):
        self.authority.initialize_floor(self._request(
            "INITIALIZE_FLOOR", "round131-floor-tamper-head", "7" * 64,
            self.root_fixture.init_receipt,
        ))
        db = sqlite3.connect(self.database)
        try:
            db.execute(
                "UPDATE external_floor_authority_heads SET record_digest=? WHERE witness_id=? AND namespace_id=?",
                ("f" * 64, WITNESS, NAMESPACE),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaisesRegex(ExternalFloorAuthorityIntegrityError, "HEAD_MISMATCH"):
            self._new_authority(self.database)

    def test_authority_common_snapshot_rollback_requires_a_higher_out_of_band_floor(self):
        init = self._request(
            "INITIALIZE_FLOOR", "round131-floor-snapshot-init", "8" * 64,
            self.root_fixture.init_receipt,
        )
        first_receipt = self.authority.initialize_floor(init)
        floor_1 = RootOfRootsExternalFloor.from_record(first_receipt["record"])
        snapshot = self.directory / "external-floor-position-1.sqlite3"
        source = sqlite3.connect(self.database)
        target = sqlite3.connect(snapshot)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()

        _root_request, root_receipt_2 = self._advance_root("round131-root-advance-for-floor-2", "9" * 64)
        second = self._request(
            "ADVANCE_FLOOR_CAS", "round131-floor-advance-2", "a" * 64,
            root_receipt_2, floor_1,
        )
        receipt_2 = self.authority.advance_floor_cas(second)
        floor_2 = RootOfRootsExternalFloor.from_record(receipt_2["record"])

        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(self.database) + suffix)
            if sidecar.exists():
                sidecar.unlink()
        shutil.copyfile(snapshot, self.database)
        rolled_back = self._new_authority(self.database)
        stale = rolled_back.get_floor(
            WITNESS, NAMESPACE, "namespace-generation-128", "b" * 64
        )
        with self.assertRaisesRegex(ExternalFloorAuthorityRollback, "BELOW_CLIENT_FLOOR"):
            verify_external_floor_authority_receipt(
                stale, self.authority_pin, self.root_pin,
                expected_nonce="b" * 64,
                expected_operation="GET_FLOOR",
                expected_witness_id=WITNESS,
                expected_namespace_id=NAMESPACE,
                expected_namespace_generation="namespace-generation-128",
                minimum_floor=floor_2,
            )

    def test_sqlite_writer_lock_fails_closed_without_partial_floor_advance(self):
        authority = self._new_authority(self.database, timeout=0.05)
        lock = sqlite3.connect(self.database, isolation_level=None)
        try:
            lock.execute("BEGIN IMMEDIATE")
            request = self._request(
                "INITIALIZE_FLOOR", "round131-floor-lock-timeout", "c" * 64,
                self.root_fixture.init_receipt,
            )
            with self.assertRaisesRegex(ExternalFloorAuthorityUnavailable, "SQLITE_UNAVAILABLE"):
                authority.initialize_floor(request)
        finally:
            if lock.in_transaction:
                lock.execute("ROLLBACK")
            lock.close()
        current = authority.get_floor(
            WITNESS, NAMESPACE, "namespace-generation-128", "d" * 64
        )
        self.assertEqual(current["floor"]["external_sequence"], 0)

    def test_coordinator_advances_floor_only_after_dual_receipt_verification(self):
        coordinator = RootOfRootsExternalFloorAuthorityCoordinator(
            self.service,
            self.authority,
            root_of_roots_pin=self.root_pin,
            authority_pin=self.authority_pin,
        )
        verified = coordinator.advance_from_root_receipt(
            self.root_fixture.init_receipt,
            authority_request_id="round131-coordinator-init",
            authority_nonce="e" * 64,
            floor_read_nonce="f" * 64,
            authority_recovery_nonce="1" * 64,
        )
        self.assertEqual(verified.outcome, "COMMITTED")
        self.assertEqual(verified.floor.external_sequence, 1)

    def test_coordinator_unknown_authority_response_uses_get_request_without_retry(self):
        inner = self.authority

        class CommitThenUnavailable:
            def __init__(self):
                self.mutations = 0
                self.lookups = 0

            def initialize_floor(self, request):
                self.mutations += 1
                result = inner.initialize_floor(request)
                raise ExternalFloorAuthorityUnavailable("simulated lost response after commit")

            def advance_floor_cas(self, request):
                self.mutations += 1
                result = inner.advance_floor_cas(request)
                raise ExternalFloorAuthorityUnavailable("simulated lost response after commit")

            def get_floor(self, *args):
                return inner.get_floor(*args)

            def get_request(self, *args):
                self.lookups += 1
                return inner.get_request(*args)

        transport = CommitThenUnavailable()
        coordinator = RootOfRootsExternalFloorAuthorityCoordinator(
            self.service,
            transport,
            root_of_roots_pin=self.root_pin,
            authority_pin=self.authority_pin,
        )
        verified = coordinator.advance_from_root_receipt(
            self.root_fixture.init_receipt,
            authority_request_id="round131-coordinator-lost-response",
            authority_nonce="2" * 64,
            floor_read_nonce="3" * 64,
            authority_recovery_nonce="4" * 64,
        )
        self.assertEqual(verified.outcome, "COMMITTED")
        self.assertEqual(transport.mutations, 1)
        self.assertEqual(transport.lookups, 1)


    def _advance_root_chain_to_three(self):
        request_2, receipt_2 = self._advance_root(
            "round131-root-sequence-2", "8" * 64
        )
        floor_2 = RootOfRootsExternalFloor.from_record(receipt_2["record"])
        self.root_snapshot_at_two = self.service.snapshot_for_test_only()
        certificate_3 = self.root_fixture._make_certificate(
            3,
            self.root_fixture.certificate_2["checkpoint_digest"],
            "round131-root-sequence-3",
            "c",
        )
        request_3 = self.root_fixture._request(
            "ADVANCE_CAS",
            "round131-root-sequence-3",
            "9" * 64,
            certificate_3,
            floor_2.external_sequence,
            floor_2.record_digest,
            floor_2.checkpoint_position,
            floor_2.checkpoint_digest,
            False,
        )
        receipt_3 = self.service.advance_cas(request_3)
        return (request_2, receipt_2), (request_3, receipt_3)

    def _coordinator(self, service=None, authority=None):
        return RootOfRootsExternalFloorAuthorityCoordinator(
            service or self.service,
            authority or self.authority,
            root_of_roots_pin=self.root_pin,
            authority_pin=self.authority_pin,
        )

    def _initialize_authority_from_genesis(self, coordinator=None):
        return (coordinator or self._coordinator()).advance_from_root_receipt(
            self.root_fixture.init_receipt,
            authority_request_id="round131-catchup-floor-genesis",
            authority_nonce="a" * 64,
            floor_read_nonce="b" * 64,
            authority_recovery_nonce="c" * 64,
        )

    def test_catch_up_reads_and_advances_every_intermediate_record_when_root_head_is_ahead(self):
        # Root reaches sequence 3 before the separate Authority has been bootstrapped.
        self._advance_root_chain_to_three()
        coordinator = self._coordinator()
        self._initialize_authority_from_genesis(coordinator)

        advanced = coordinator.catch_up_from_root_service(
            witness_id=WITNESS,
            namespace_id=NAMESPACE,
            namespace_generation="namespace-generation-128",
            floor_read_nonce="d" * 64,
            minimum_floor=self.root_fixture.floor_1,
            authority_request_id_prefix="round131-catchup",
        )
        self.assertEqual(len(advanced), 2)
        self.assertEqual(
            [item.floor.external_sequence for item in advanced],
            [2, 3],
        )
        head = self.authority.get_floor(
            WITNESS, NAMESPACE, "namespace-generation-128", "e" * 64
        )
        self.assertEqual(head["floor"]["external_sequence"], 3)

    def test_catch_up_rejects_a_signed_but_skipped_historical_record(self):
        self._advance_root_chain_to_three()
        self._initialize_authority_from_genesis()
        skipped = self.service.get_record(
            WITNESS, NAMESPACE, 3, "f" * 64
        )
        request = self._request(
            "ADVANCE_FLOOR_CAS",
            "round131-floor-skip-attempt",
            "1" * 64,
            skipped,
            self.root_fixture.floor_1,
        )
        with self.assertRaises(ExternalFloorAuthorityIntegrityError):
            self.authority.advance_floor_cas(request)
        current = self.authority.get_floor(
            WITNESS, NAMESPACE, "namespace-generation-128", "2" * 64
        )
        self.assertEqual(current["floor"]["external_sequence"], 1)

    def test_request_recovery_accepts_original_signed_record_when_root_head_is_ahead(self):
        self._initialize_authority_from_genesis()
        (request_2, receipt_2), (_request_3, _receipt_3) = self._advance_root_chain_to_three()
        coordinator = self._coordinator()
        recovered = coordinator.recover_and_advance_from_root_request(
            witness_id=WITNESS,
            namespace_id=NAMESPACE,
            namespace_generation="namespace-generation-128",
            root_request_id=request_2["request_id"],
            root_request_digest=root_of_roots_request_digest(request_2),
            root_recovery_nonce="3" * 64,
            authority_request_id="round131-recover-sequence-2",
            authority_nonce="4" * 64,
            floor_read_nonce="5" * 64,
            authority_recovery_nonce="6" * 64,
            minimum_floor=self.root_fixture.floor_1,
        )
        self.assertEqual(recovered.floor.external_sequence, 2)
        caught_up = coordinator.catch_up_from_root_service(
            witness_id=WITNESS,
            namespace_id=NAMESPACE,
            namespace_generation="namespace-generation-128",
            floor_read_nonce="7" * 64,
            minimum_floor=RootOfRootsExternalFloor.from_record(receipt_2["record"]),
            authority_request_id_prefix="round131-recover-catchup",
        )
        self.assertEqual(caught_up[-1].floor.external_sequence, 3)

    def test_root_head_regression_during_catch_up_fails_closed(self):
        self._advance_root_chain_to_three()
        self._initialize_authority_from_genesis()
        original_service = self.service

        class RollbackAfterFirstRecord:
            def __init__(self, root_service, old_snapshot):
                self.root_service = root_service
                self.old_snapshot = old_snapshot
                self.calls = 0

            def get_record(self, witness_id, namespace_id, sequence, nonce):
                receipt = self.root_service.get_record(witness_id, namespace_id, sequence, nonce)
                self.calls += 1
                if self.calls == 1:
                    self.root_service.restore_snapshot_for_test_only(self.old_snapshot)
                return receipt

            def get_head(self, *args):
                return self.root_service.get_head(*args)

        wrapper = RollbackAfterFirstRecord(
            original_service, self.root_snapshot_at_two
        )
        coordinator = self._coordinator(service=wrapper)
        with self.assertRaisesRegex(ExternalFloorAuthorityRollback, "REGRESSED"):
            coordinator.catch_up_from_root_service(
                witness_id=WITNESS,
                namespace_id=NAMESPACE,
                namespace_generation="namespace-generation-128",
                floor_read_nonce="8" * 64,
                minimum_floor=self.root_fixture.floor_1,
                authority_request_id_prefix="round131-regression",
            )
        current = self.authority.get_floor(
            WITNESS, NAMESPACE, "namespace-generation-128", "9" * 64
        )
        # Sequence 2 was committed before the Root service rolled back; sequence 3
        # is never accepted from the restored sequence-2 service state.
        self.assertEqual(current["floor"]["external_sequence"], 2)



    def _advance_root_record_3(self):
        request_2, receipt_2 = self._advance_root("round131-root-record-2-for-catchup", "7" * 64)
        certificate_3 = self.root_fixture._make_certificate(
            3,
            self.root_fixture.certificate_2["checkpoint_digest"],
            "round131-root-certificate-3",
            "c",
        )
        record_2 = receipt_2["record"]
        request_3 = self.root_fixture._request(
            "ADVANCE_CAS",
            "round131-root-record-3-for-catchup",
            "8" * 64,
            certificate_3,
            record_2["external_sequence"],
            record_2["record_digest"],
            record_2["checkpoint_position"],
            record_2["checkpoint_digest"],
            False,
        )
        receipt_3 = self.service.advance_cas(request_3)
        return request_2, receipt_2, request_3, receipt_3

    def _backup_database(self, source, target):
        source_db = sqlite3.connect(source)
        target_db = sqlite3.connect(target)
        try:
            source_db.backup(target_db)
        finally:
            target_db.close()
            source_db.close()

    def test_root_commit_can_be_recovered_using_original_root_get_request(self):
        init = self._request(
            "INITIALIZE_FLOOR", "round131-recover-init", "9" * 64,
            self.root_fixture.init_receipt,
        )
        self.authority.initialize_floor(init)
        root_request, root_receipt = self._advance_root()
        floor_2 = RootOfRootsExternalFloor.from_record(root_receipt["record"])
        coordinator = RootOfRootsExternalFloorAuthorityCoordinator(
            self.service, self.authority,
            root_of_roots_pin=self.root_pin, authority_pin=self.authority_pin,
        )
        recovered = coordinator.recover_and_advance_from_root_request(
            witness_id=WITNESS,
            namespace_id=NAMESPACE,
            namespace_generation="namespace-generation-128",
            root_request_id=root_request["request_id"],
            root_request_digest=root_of_roots_request_digest(root_request),
            root_recovery_nonce="a" * 64,
            authority_request_id="round131-recover-authority-request",
            authority_nonce="b" * 64,
            floor_read_nonce="c" * 64,
            authority_recovery_nonce="d" * 64,
            minimum_floor=RootOfRootsExternalFloor.from_record(self.root_fixture.record_1),
        )
        self.assertEqual(recovered.floor, floor_2)

    def test_historical_get_record_target_can_be_older_than_signed_current_head(self):
        init = self._request(
            "INITIALIZE_FLOOR", "round131-historical-init", "e" * 64,
            self.root_fixture.init_receipt,
        )
        self.authority.initialize_floor(init)
        _, receipt_2, _, receipt_3 = self._advance_root_record_3()
        floor_2 = RootOfRootsExternalFloor.from_record(receipt_2["record"])
        floor_3 = RootOfRootsExternalFloor.from_record(receipt_3["record"])
        history_receipt = self.service.get_record(
            WITNESS, NAMESPACE, 2, "f" * 64
        )
        evidence = verify_root_of_roots_record_receipt(
            history_receipt,
            self.root_pin,
            RootOfRootsExternalFloor.from_record(self.root_fixture.record_1),
            expected_nonce="f" * 64,
            expected_witness_id=WITNESS,
            expected_namespace_id=NAMESPACE,
            expected_namespace_generation="namespace-generation-128",
            expected_external_sequence=2,
        )
        self.assertEqual(evidence.record["record_digest"], floor_2.record_digest)
        self.assertEqual(evidence.head["record_digest"], floor_3.record_digest)
        coordinator = RootOfRootsExternalFloorAuthorityCoordinator(
            self.service, self.authority,
            root_of_roots_pin=self.root_pin, authority_pin=self.authority_pin,
        )
        committed = coordinator.advance_from_root_receipt(
            history_receipt,
            authority_request_id="round131-historical-floor-2",
            authority_nonce="1" * 64,
            floor_read_nonce="2" * 64,
            authority_recovery_nonce="3" * 64,
        )
        self.assertEqual(committed.floor, floor_2)

    def test_sequential_get_record_catch_up_never_skips_intermediate_floors(self):
        _, _, _, receipt_3 = self._advance_root_record_3()
        floor_3 = RootOfRootsExternalFloor.from_record(receipt_3["record"])
        coordinator = RootOfRootsExternalFloorAuthorityCoordinator(
            self.service, self.authority,
            root_of_roots_pin=self.root_pin, authority_pin=self.authority_pin,
        )
        committed = coordinator.catch_up_from_root_service(
            witness_id=WITNESS,
            namespace_id=NAMESPACE,
            namespace_generation="namespace-generation-128",
            floor_read_nonce="4" * 64,
            authority_request_id_prefix="round131-catchup",
            max_records=8,
        )
        self.assertEqual(
            [item.floor.external_sequence for item in committed],
            [1, 2, 3],
        )
        self.assertEqual(committed[-1].floor, floor_3)

    def test_get_record_predecessor_digest_tampering_is_rejected(self):
        _, receipt_2 = self._advance_root()
        response = self.service.get_record(
            WITNESS, NAMESPACE, 2, "5" * 64
        )
        response["record"] = dict(response["record"])
        response["record"]["previous_record_digest"] = "f" * 64
        with self.assertRaises(ExternalFloorAuthorityIntegrityError):
            verify_root_of_roots_record_receipt(
                response,
                self.root_pin,
                RootOfRootsExternalFloor.from_record(self.root_fixture.record_1),
                expected_nonce="5" * 64,
                expected_witness_id=WITNESS,
                expected_namespace_id=NAMESPACE,
                expected_namespace_generation="namespace-generation-128",
                expected_external_sequence=2,
            )

    def test_two_authority_instances_have_one_transactional_floor_cas_winner(self):
        init = self._request(
            "INITIALIZE_FLOOR", "round131-concurrency-init", "6" * 64,
            self.root_fixture.init_receipt,
        )
        self.authority.initialize_floor(init)
        _, root_receipt_2 = self._advance_root()
        floor_1 = RootOfRootsExternalFloor.from_record(self.root_fixture.record_1)
        second = self._new_authority(self.database)
        request_a = self._request(
            "ADVANCE_FLOOR_CAS", "round131-floor-race-a", "7" * 64,
            root_receipt_2, floor_1,
        )
        request_b = self._request(
            "ADVANCE_FLOOR_CAS", "round131-floor-race-b", "8" * 64,
            root_receipt_2, floor_1,
        )
        barrier = threading.Barrier(3)

        def apply(authority, request):
            barrier.wait()
            try:
                authority.advance_floor_cas(request)
                return "ok"
            except ExternalFloorAuthorityConflict:
                return "conflict"

        with ThreadPoolExecutor(max_workers=2) as pool:
            left = pool.submit(apply, self.authority, request_a)
            right = pool.submit(apply, second, request_b)
            barrier.wait()
            outcomes = [left.result(timeout=10), right.result(timeout=10)]
        self.assertEqual(sorted(outcomes), ["conflict", "ok"])

    def test_authority_signing_key_drift_fails_closed(self):
        self.authority.initialize_floor(self._request(
            "INITIALIZE_FLOOR", "round131-authority-key-pin", "9" * 64,
            self.root_fixture.init_receipt,
        ))
        changed = Ed25519PrivateKey.from_private_bytes(
            hashlib.sha256(b"round131-other-authority-key").digest()
        )
        with self.assertRaises(ExternalFloorAuthorityIntegrityError):
            self._new_authority(self.database, key=changed)

    def test_persisted_record_request_and_receipt_tampering_fail_closed(self):
        self.authority.initialize_floor(self._request(
            "INITIALIZE_FLOOR", "round131-persisted-evidence", "a" * 64,
            self.root_fixture.init_receipt,
        ))
        mutations = (
            ("external_floor_authority_records", "record_json", b"{}"),
            ("external_floor_authority_records", "root_receipt_json", b"{}"),
            ("external_floor_authority_records", "previous_floor_json", b"{}"),
            ("external_floor_authority_requests", "request_json", b"{}"),
            ("external_floor_authority_requests", "receipt_json", b"{}"),
        )
        for index, (table, column, value) in enumerate(mutations):
            with self.subTest(table=table, column=column):
                target = self.directory / f"round131-tampered-{index}.sqlite3"
                self._backup_database(self.database, target)
                db = sqlite3.connect(target)
                try:
                    db.execute(f"UPDATE {table} SET {column}=?", (value,))
                    db.commit()
                finally:
                    db.close()
                with self.assertRaises((ExternalFloorAuthorityIntegrityError, RootOfRootsError)):
                    self._new_authority(target)

    def test_root_service_rollback_below_authority_floor_is_rejected(self):
        init = self._request(
            "INITIALIZE_FLOOR", "round131-root-rollback-init", "b" * 64,
            self.root_fixture.init_receipt,
        )
        self.authority.initialize_floor(init)
        old_root_snapshot = self.service.snapshot_for_test_only()
        _, receipt_2 = self._advance_root()
        request_2 = self._request(
            "ADVANCE_FLOOR_CAS",
            "round131-root-rollback-floor-2",
            "c" * 64,
            receipt_2,
            RootOfRootsExternalFloor.from_record(self.root_fixture.record_1),
        )
        self.authority.advance_floor_cas(request_2)
        rolled_back_root = self.root_fixture._make_service(snapshot=old_root_snapshot)
        coordinator = RootOfRootsExternalFloorAuthorityCoordinator(
            rolled_back_root, self.authority,
            root_of_roots_pin=self.root_pin, authority_pin=self.authority_pin,
        )
        with self.assertRaises(ExternalFloorAuthorityRollback):
            coordinator.catch_up_from_root_service(
                witness_id=WITNESS,
                namespace_id=NAMESPACE,
                namespace_generation="namespace-generation-128",
                floor_read_nonce="d" * 64,
                minimum_floor=RootOfRootsExternalFloor.from_record(receipt_2["record"]),
            )

    def test_common_root_and_authority_snapshot_rollback_needs_upper_external_pin(self):
        init = self._request(
            "INITIALIZE_FLOOR", "round131-common-rollback-init", "e" * 64,
            self.root_fixture.init_receipt,
        )
        self.authority.initialize_floor(init)
        root_snapshot = self.service.snapshot_for_test_only()
        authority_snapshot = self.directory / "authority-common-rollback.sqlite3"
        self._backup_database(self.database, authority_snapshot)

        _, receipt_2 = self._advance_root()
        floor_1 = RootOfRootsExternalFloor.from_record(self.root_fixture.record_1)
        request_2 = self._request(
            "ADVANCE_FLOOR_CAS", "round131-common-rollback-advance", "f" * 64,
            receipt_2, floor_1,
        )
        floor_2_receipt = self.authority.advance_floor_cas(request_2)
        floor_2 = RootOfRootsExternalFloor.from_record(floor_2_receipt["record"])

        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(self.database) + suffix)
            if sidecar.exists():
                sidecar.unlink()
        shutil.copyfile(authority_snapshot, self.database)
        old_root = self.root_fixture._make_service(snapshot=root_snapshot)
        old_authority = self._new_authority(self.database)
        old_pin = old_authority.trust_pin_for_test_only()
        old_floor = old_authority.get_floor(
            WITNESS, NAMESPACE, "namespace-generation-128", "1" * 64
        )
        accepted = verify_external_floor_authority_receipt(
            old_floor, old_pin, self.root_pin,
            expected_nonce="1" * 64,
            expected_operation="GET_FLOOR",
            expected_witness_id=WITNESS,
            expected_namespace_id=NAMESPACE,
            expected_namespace_generation="namespace-generation-128",
        )
        self.assertEqual(accepted.floor, floor_1)
        self.assertEqual(
            old_root.get_head(WITNESS, NAMESPACE, "2" * 64)["head"]["external_sequence"],
            1,
        )
        with self.assertRaises(ExternalFloorAuthorityRollback):
            verify_external_floor_authority_receipt(
                old_floor, old_pin, self.root_pin,
                expected_nonce="1" * 64,
                expected_operation="GET_FLOOR",
                expected_witness_id=WITNESS,
                expected_namespace_id=NAMESPACE,
                expected_namespace_generation="namespace-generation-128",
                minimum_floor=floor_2,
            )

    def test_coordinator_fails_closed_when_authority_unavailable(self):
        class Unavailable:
            def get_floor(self, *args):
                raise ExternalFloorAuthorityUnavailable("authority unavailable")

        coordinator = RootOfRootsExternalFloorAuthorityCoordinator(
            self.service, Unavailable(),
            root_of_roots_pin=self.root_pin, authority_pin=self.authority_pin,
        )
        with self.assertRaises(ExternalFloorAuthorityUnavailable):
            coordinator.advance_from_root_receipt(
                self.root_fixture.init_receipt,
                authority_request_id="round131-authority-unavailable",
                authority_nonce="3" * 64,
                floor_read_nonce="4" * 64,
                authority_recovery_nonce="5" * 64,
            )

    def test_sequence_addressed_get_record_catches_unknown_intermediate_request_ids(self):
        _, receipt_2, _, receipt_3 = self._advance_root_record_3()
        history = self.service.get_record(
            WITNESS, NAMESPACE, 2, "6" * 64
        )
        evidence = verify_root_of_roots_record_receipt(
            history,
            self.root_pin,
            RootOfRootsExternalFloor.from_record(self.root_fixture.record_1),
            expected_nonce="6" * 64,
            expected_witness_id=WITNESS,
            expected_namespace_id=NAMESPACE,
            expected_namespace_generation="namespace-generation-128",
            expected_external_sequence=2,
        )
        self.assertEqual(evidence.record["record_digest"], receipt_2["record"]["record_digest"])
        self.assertEqual(evidence.head["record_digest"], receipt_3["record"]["record_digest"])
        self.assertIsNone(history["request_id"])
        self.assertIsNone(history["request_digest"])



    def test_source_receipt_cannot_be_reused_for_another_namespace_or_generation(self):
        # Reusing a correctly signed Root receipt under another valid namespace
        # or generation must be rejected before any floor row is committed.
        for field, value in (
            ("namespace_id", "/cnc/migration/isolated/round131-other/"),
            ("namespace_generation", "different-namespace-generation"),
        ):
            with self.subTest(field=field):
                request = self._request(
                    "INITIALIZE_FLOOR",
                    f"round131-scope-mismatch-{field}",
                    "f" * 64,
                    self.root_fixture.init_receipt,
                )
                request[field] = value
                with self.assertRaises(ExternalFloorAuthorityIntegrityError):
                    self.authority.initialize_floor(request)

        unchanged = self.authority.get_floor(
            WITNESS, NAMESPACE, "namespace-generation-128", "e" * 64
        )
        self.assertEqual(unchanged["floor"]["external_sequence"], 0)


if __name__ == "__main__":
    unittest.main()
