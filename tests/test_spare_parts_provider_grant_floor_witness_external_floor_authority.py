from __future__ import annotations

import hashlib
import shutil
import sqlite3
import tempfile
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
)
from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import (
    RootOfRootsExternalFloor,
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


if __name__ == "__main__":
    unittest.main()
