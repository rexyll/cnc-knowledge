from __future__ import annotations

import hashlib
import threading
import time
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_authority_store import (
    AuthorityStoreConflictError,
    AuthorityStoreOutcomeUnknownError,
    AuthorityStorePut,
    EtcdV3CoordinatorAuthorityStore,
    InMemoryEtcdV3Client,
)
from scripts.spare_parts_provider_grant_receipt import (
    CLAIMS_FORMAT as RECEIPT_CLAIMS_FORMAT,
    sign_provider_grant_receipt,
)
from scripts.spare_parts_provider_revocable_grant import (
    CLAIMS_FORMAT as COMMAND_CLAIMS_FORMAT,
    sign_provider_grant_command,
)
from scripts.spare_parts_provider_grant_floor import (
    ProviderGrantFloorConflict,
    ProviderGrantScopeKey,
)
from scripts.spare_parts_provider_grant_floor_etcd import (
    EtcdProviderGrantFloorAuthority,
    EtcdProviderGrantFloorCorruption,
    EtcdProviderGrantFloorError,
)


class EtcdProviderGrantFloorAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.client = InMemoryEtcdV3Client()
        self.store = EtcdV3CoordinatorAuthorityStore(self.client)
        self.namespace = "/cnc/migration/isolated/round100-fixture/"
        self.authority = EtcdProviderGrantFloorAuthority(
            self.store, coordinator_namespace=self.namespace, bootstrap=True
        )
        self.coordinator_signer = Ed25519PrivateKey.generate()
        self.coordinator_public_key = self.coordinator_signer.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        self.coordinator_issuer = "coordinator-a"
        self.coordinator_key_id = "coordinator-command-a"
        self.authority.admin_register_coordinator_command_key(
            issuer_id=self.coordinator_issuer,
            key_id=self.coordinator_key_id,
            public_key=self.coordinator_public_key,
            not_before=time.time() - 60.0,
        )
        self.receipt_signer = Ed25519PrivateKey.generate()
        self.receipt_public_key = self.receipt_signer.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        self.authority.admin_register_provider_receipt_key(
            provider_id="provider-a",
            key_id="provider-receipt-a",
            public_key=self.receipt_public_key,
            not_before=time.time() - 60.0,
        )
        self.key = ProviderGrantScopeKey(
            provider_id="provider-a",
            tenant_id="tenant-a",
            scope="cnc/ch17/backup-reference-001",
        )
        self.leader_id = "leader-a"
        self.lease_id = 1001
        self.lease_expiry = 2_000_000_000.0
        self._receipt_counter = 0

    @staticmethod
    def _public_key(private_key):
        return private_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )

    def command(
        self,
        action,
        generation,
        *,
        fence_digest=None,
        issued_at=None,
        operation_signer=None,
        key_id=None,
    ):
        issued = time.time() - 0.25 if issued_at is None else issued_at
        claims = {
            "format": COMMAND_CLAIMS_FORMAT,
            "issuer_id": self.coordinator_issuer,
            "provider_id": self.key.provider_id,
            "tenant_id": self.key.tenant_id,
            "scope": self.key.scope,
            "action": action,
            "grant_id": "grant-a",
            "generation": generation,
            "issued_at_unix": issued,
            "expires_at_unix": issued + 45.0,
            "coordinator_namespace": self.namespace,
            "leader_id": self.leader_id,
            "leader_epoch": 1,
            "leader_lease_id": self.lease_id,
            "leader_lease_expires_at_unix": self.lease_expiry,
            "fence_command_sha256": fence_digest,
        }
        return sign_provider_grant_command(
            claims,
            key_id=key_id or self.coordinator_key_id,
            private_key=operation_signer or self.coordinator_signer,
        )

    @staticmethod
    def command_digest(envelope):
        import json
        return hashlib.sha256(
            json.dumps(envelope, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
        ).hexdigest()

    def reserve_fence(self, operation_id="fence-op-1", *, expected_revision=0, generation=1):
        envelope = self.command("FENCE", generation)
        reservation = self.authority.reserve_fence_from_command(
            operation_id=operation_id,
            key=self.key,
            command_envelope=envelope,
            expected_revision=expected_revision,
        )
        return reservation, envelope

    def reserve_activate(self, fence, *, operation_id="activate-op-1", expected_revision=2):
        issued = max(time.time() - 0.25, fence.command_issued_at_unix + 1.0)
        envelope = self.command(
            "ACTIVATE", fence.generation + 1,
            fence_digest=fence.command_digest, issued_at=issued,
        )
        reservation = self.authority.reserve_activate_from_command(
            operation_id=operation_id,
            key=self.key,
            command_envelope=envelope,
            expected_revision=expected_revision,
        )
        return reservation, envelope

    def receipt(self, reservation, **overrides):
        self._receipt_counter += 1
        claims = {
            "format": RECEIPT_CLAIMS_FORMAT,
            "provider_id": reservation.key.provider_id,
            "tenant_id": reservation.key.tenant_id,
            "scope": reservation.key.scope,
            "action": reservation.action,
            "grant_id": reservation.grant_id,
            "generation": reservation.generation,
            "command_sha256": reservation.command_digest,
            "fence_command_sha256": reservation.fence_command_digest,
            "result_state": "FENCED" if reservation.action == "FENCE" else "ACTIVE",
            "coordinator_namespace": reservation.coordinator_namespace,
            "leader_id": reservation.leader_id,
            "leader_epoch": reservation.leader_epoch,
            "native_lease_id": reservation.native_lease_id,
            "native_lease_expires_at_unix": reservation.lease_expires_at_unix,
            "command_issued_at_unix": reservation.command_issued_at_unix,
            "command_expires_at_unix": reservation.command_expires_at_unix,
            "applied_at_unix": reservation.command_issued_at_unix + 0.1 + self._receipt_counter * 0.001,
        }
        claims.update(overrides)
        return sign_provider_grant_receipt(
            claims, key_id="provider-receipt-a", private_key=self.receipt_signer
        )

    def confirm(self, reservation, envelope=None, expected_revision=None):
        return self.authority.confirm_provider_receipt(
            operation_id=reservation.operation_id,
            receipt_envelope=envelope or self.receipt(reservation),
            expected_revision=(
                reservation.reserved_scope_revision
                if expected_revision is None else expected_revision
            ),
        )

    def test_bootstrap_is_explicit_and_only_accepts_an_empty_isolated_prefix(self):
        empty_store = EtcdV3CoordinatorAuthorityStore(InMemoryEtcdV3Client())
        with self.assertRaises(ProviderGrantFloorConflict):
            EtcdProviderGrantFloorAuthority(
                empty_store, coordinator_namespace=self.namespace, bootstrap=False
            )
        with self.assertRaises(ProviderGrantFloorConflict):
            EtcdProviderGrantFloorAuthority(
                self.store, coordinator_namespace=self.namespace, bootstrap=True
            )
        with self.assertRaises(EtcdProviderGrantFloorError):
            EtcdProviderGrantFloorAuthority(
                self.store,
                coordinator_namespace="/cnc/production/authority/",
                bootstrap=True,
            )

    def test_fence_activate_and_signed_receipts_share_one_monotonic_event_chain(self):
        fence, _ = self.reserve_fence()
        self.assertEqual((fence.generation, fence.reserved_scope_revision), (1, 1))
        fenced = self.confirm(fence)
        self.assertEqual(fenced.state, "FENCED")
        self.assertEqual(fenced.revision, 2)
        activate, _ = self.reserve_activate(fence)
        self.assertEqual((activate.generation, activate.reserved_scope_revision), (2, 3))
        active = self.confirm(activate)
        self.assertEqual(active.state, "ACTIVE")
        self.assertEqual(active.revision, 4)
        self.assertEqual(active.provider_generation_floor, 2)
        chain = self.authority.verify_event_chain()
        self.assertEqual(chain["events_verified"], 6)
        self.assertEqual(chain["event_sequence"], chain["authority_revision"])
        self.assertEqual(chain["trust_revision"], 2)
        self.assertEqual(chain["state_root_sha256"], self.authority._read_meta()[0]["state_root_sha256"])

    def test_exact_operation_and_receipt_replay_are_idempotent(self):
        reservation, envelope = self.reserve_fence()
        before = self.authority._read_meta()[0]
        replay = self.authority.reserve_fence_from_command(
            operation_id=reservation.operation_id,
            key=self.key,
            command_envelope=envelope,
            expected_revision=0,
        )
        self.assertEqual(replay, reservation)
        self.assertEqual(self.authority._read_meta()[0], before)
        receipt = self.receipt(reservation)
        first = self.confirm(reservation, receipt)
        meta_after_confirm = self.authority._read_meta()[0]
        second = self.confirm(reservation, receipt)
        self.assertEqual(first, second)
        self.assertEqual(self.authority._read_meta()[0], meta_after_confirm)
        different = self.receipt(reservation, applied_at_unix=reservation.command_issued_at_unix + 0.2)
        with self.assertRaises(ProviderGrantFloorConflict):
            self.confirm(reservation, different)

    def test_operation_id_cannot_be_reused_with_a_different_signed_command(self):
        reservation, _ = self.reserve_fence()
        other = self.command("FENCE", 1, issued_at=reservation.command_issued_at_unix + 0.5)
        with self.assertRaises(ProviderGrantFloorConflict):
            self.authority.reserve_fence_from_command(
                operation_id=reservation.operation_id,
                key=self.key,
                command_envelope=other,
                expected_revision=0,
            )

    def test_two_same_scope_reservations_with_same_revision_have_one_winner(self):
        barrier = threading.Barrier(2)
        results = []
        failures = []
        envelopes = [self.command("FENCE", 1), self.command("FENCE", 1)]

        def worker(index):
            try:
                barrier.wait()
                result = self.authority.reserve_fence_from_command(
                    operation_id=f"parallel-fence-{index}",
                    key=self.key,
                    command_envelope=envelopes[index],
                    expected_revision=0,
                )
                results.append(result)
            except Exception as exc:
                failures.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(results), 1)
        self.assertEqual(len(failures), 1)
        self.assertIsInstance(failures[0], ProviderGrantFloorConflict)
        self.assertEqual(self.authority.snapshot(self.key).state, "FENCE_PENDING")
        self.assertEqual(self.authority.verify_event_chain()["events_verified"], 3)

    def test_coordinator_key_revocation_racing_reservation_fails_transaction_compare(self):
        envelope = self.command("FENCE", 1)

        def revoke_before_commit():
            self.client.before_txn = None
            self.authority.admin_set_coordinator_command_key_status(
                issuer_id=self.coordinator_issuer,
                key_id=self.coordinator_key_id,
                status="REVOKED",
                revocation_effective_at=time.time() + 10.0,
                revocation_reason="concurrent revoke test",
            )

        self.client.before_txn = revoke_before_commit
        with self.assertRaises(ProviderGrantFloorConflict):
            self.authority.reserve_fence_from_command(
                operation_id="fence-revoke-race",
                key=self.key,
                command_envelope=envelope,
                expected_revision=0,
            )
        self.assertIsNone(self.authority.operation_status("fence-revoke-race"))
        self.assertEqual(self.authority.snapshot(self.key).state, "IDLE")
        self.assertEqual(self.authority.verify_event_chain()["events_verified"], 3)

    def test_provider_key_revocation_racing_receipt_confirm_fails_transaction_compare(self):
        reservation, _ = self.reserve_fence()
        receipt = self.receipt(reservation)

        def revoke_before_commit():
            self.client.before_txn = None
            self.authority.admin_set_provider_receipt_key_status(
                provider_id="provider-a",
                key_id="provider-receipt-a",
                status="REVOKED",
                revocation_effective_at=time.time() + 10.0,
                revocation_reason="concurrent receipt key revoke",
            )

        self.client.before_txn = revoke_before_commit
        with self.assertRaises(ProviderGrantFloorConflict):
            self.confirm(reservation, receipt)
        self.assertEqual(self.authority.snapshot(self.key).state, "FENCE_PENDING")
        self.assertEqual(self.authority.operation_status(reservation.operation_id).state, "PENDING")
        self.assertEqual(self.authority.verify_event_chain()["events_verified"], 4)

    def test_lost_txn_response_is_confirmed_only_after_exact_full_write_set_readback(self):
        envelope = self.command("FENCE", 1)
        self.client.fail_next_txn_after_commit = True
        reservation = self.authority.reserve_fence_from_command(
            operation_id="unknown-fence",
            key=self.key,
            command_envelope=envelope,
            expected_revision=0,
        )
        self.assertEqual(self.authority.operation_status("unknown-fence").state, "PENDING")
        receipt = self.receipt(reservation)
        self.client.fail_next_txn_after_commit = True
        snapshot = self.confirm(reservation, receipt)
        self.assertEqual(snapshot.state, "FENCED")
        self.assertEqual(self.authority.verify_event_chain()["events_verified"], 4)

    def test_unknown_outcome_without_exact_readback_is_not_reported_as_success(self):
        envelope = self.command("FENCE", 1)
        original_get = self.authority._get
        def unavailable_after_commit(path):
            entry, revision = original_get(path)
            if path == self.authority._scope_key(self.key) and entry is not None:
                raise ConnectionError("synthetic read-back unavailable")
            return entry, revision
        self.client.fail_next_txn_after_commit = True
        self.authority._get = unavailable_after_commit
        try:
            with self.assertRaises(AuthorityStoreOutcomeUnknownError):
                self.authority.reserve_fence_from_command(
                    operation_id="unknown-no-readback",
                    key=self.key,
                    command_envelope=envelope,
                    expected_revision=0,
                )
        finally:
            self.authority._get = original_get
        self.assertEqual(self.authority.operation_status("unknown-no-readback").state, "PENDING")

    def test_invalid_provider_receipt_does_not_advance_scope_or_meta(self):
        reservation, _ = self.reserve_fence()
        before = self.authority._read_meta()[0]
        bad = self.receipt(reservation)
        bad["signature"]["value"] = "AAAA"
        with self.assertRaises(Exception):
            self.confirm(reservation, bad)
        self.assertEqual(self.authority.snapshot(self.key).state, "FENCE_PENDING")
        self.assertEqual(self.authority._read_meta()[0], before)

    def test_event_chain_detects_modified_event_and_scope_identity_tamper(self):
        reservation, _ = self.reserve_fence()
        event_path = self.authority._event_key(3)
        event_entry, _ = self.authority._get(event_path)
        event = self.authority._decode(event_entry.value)
        event["event_type"] = "TAMPERED"
        self.store.transact(
            [], [AuthorityStorePut(event_path, self.authority._canonical(event))]
        )
        with self.assertRaises(EtcdProviderGrantFloorCorruption):
            self.authority.verify_event_chain()
        with self.assertRaises(EtcdProviderGrantFloorCorruption):
            self.authority.admin_register_provider_receipt_key(
                provider_id="provider-a",
                key_id="new-key-after-tamper",
                public_key=self._public_key(Ed25519PrivateKey.generate()),
                not_before=time.time() - 1.0,
            )

        fresh_client = InMemoryEtcdV3Client()
        fresh_store = EtcdV3CoordinatorAuthorityStore(fresh_client)
        fresh = EtcdProviderGrantFloorAuthority(
            fresh_store, coordinator_namespace="/cnc/migration/isolated/identity-test/",
            bootstrap=True,
        )
        fresh_key = ProviderGrantScopeKey("provider-x", "tenant-x", "cnc/scope/x")
        path = fresh._scope_key(fresh_key)
        row = fresh._empty_scope(fresh_key)
        row["provider_id"] = "provider-spoofed"
        fresh_store.transact([], [AuthorityStorePut(path, fresh._canonical(row))])
        with self.assertRaises(EtcdProviderGrantFloorCorruption):
            fresh.snapshot(fresh_key)

    def test_namespace_mismatch_and_budget_overflow_fail_before_partial_business_write(self):
        wrong_namespace = self.command("FENCE", 1)
        wrong_namespace["command"]["coordinator_namespace"] = "/cnc/migration/isolated/other/"
        wrong_namespace = sign_provider_grant_command(
            wrong_namespace["command"],
            key_id=self.coordinator_key_id,
            private_key=self.coordinator_signer,
        )
        with self.assertRaises(ProviderGrantFloorConflict):
            self.authority.reserve_fence_from_command(
                operation_id="wrong-namespace",
                key=self.key,
                command_envelope=wrong_namespace,
                expected_revision=0,
            )
        constrained = EtcdProviderGrantFloorAuthority(
            self.store,
            coordinator_namespace=self.namespace,
            max_transaction_operations=8,
        )
        with self.assertRaises(EtcdProviderGrantFloorError):
            constrained.reserve_fence_from_command(
                operation_id="over-budget-fence",
                key=self.key,
                command_envelope=self.command("FENCE", 1),
                expected_revision=0,
            )
        self.assertEqual(self.authority.snapshot(self.key).state, "IDLE")
        self.assertIsNone(self.authority.operation_status("over-budget-fence"))

    def test_coordinator_key_retirement_replay_is_idempotent(self):
        first = self.authority.admin_set_coordinator_command_key_status(
            issuer_id=self.coordinator_issuer,
            key_id=self.coordinator_key_id,
            status="RETIRING",
        )
        before = self.authority._read_meta()[0]
        second = self.authority.admin_set_coordinator_command_key_status(
            issuer_id=self.coordinator_issuer,
            key_id=self.coordinator_key_id,
            status="RETIRING",
        )
        self.assertEqual(first, second)
        self.assertEqual(self.authority._read_meta()[0], before)
        with self.assertRaises(ProviderGrantFloorConflict):
            self.authority.admin_set_coordinator_command_key_status(
                issuer_id=self.coordinator_issuer,
                key_id=self.coordinator_key_id,
                status="RETIRING",
                retiring_effective_at=time.time() + 5.0,
            )

    def test_trust_key_lifecycle_is_forward_only_and_idempotent(self):
        first = self.authority.admin_set_provider_receipt_key_status(
            provider_id="provider-a",
            key_id="provider-receipt-a",
            status="RETIRING",
        )
        second = self.authority.admin_set_provider_receipt_key_status(
            provider_id="provider-a",
            key_id="provider-receipt-a",
            status="RETIRING",
        )
        self.assertEqual(first, second)
        with self.assertRaises(ProviderGrantFloorConflict):
            self.authority.admin_register_provider_receipt_key(
                provider_id="provider-a",
                key_id="provider-receipt-a",
                public_key=Ed25519PrivateKey.generate().public_key().public_bytes(
                    serialization.Encoding.Raw, serialization.PublicFormat.Raw
                ),
                not_before=time.time() - 1,
            )
        self.assertEqual(self.authority.verify_event_chain()["trust_revision"], 3)


if __name__ == "__main__":
    unittest.main()
