from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_authority_store import (
    AuthorityStoreCompare,
    AuthorityStorePut,
    EtcdV3CoordinatorAuthorityStore,
    InMemoryEtcdV3Client,
)
from scripts.spare_parts_provider_grant_floor import (
    ProviderGrantFloorConflict,
    ProviderGrantScopeKey,
)
from scripts.spare_parts_provider_grant_floor_etcd import (
    EtcdProviderGrantFloorAuthority,
    EtcdProviderGrantFloorConflict,
    EtcdProviderGrantFloorError,
)
from scripts.spare_parts_provider_grant_floor_witness_attestation import (
    WitnessAttestationTrustKey,
)
from scripts.spare_parts_provider_grant_floor_witness import (
    EtcdProviderGrantFloorWitnessProtocol,
    EtcdWitnessAbortProof,
    EtcdWitnessFinalizeProof,
    ProviderGrantFloorWitnessConflict,
    ProviderGrantFloorWitnessCorruption,
    ProviderGrantFloorWitnessError,
    ProviderGrantFloorWitnessIntent,
    ProviderGrantFloorWitnessOutcomeUnknown,
    SQLiteProviderGrantFloorWitnessAuthority,
)
from scripts.spare_parts_provider_grant_receipt import (
    CLAIMS_FORMAT as RECEIPT_CLAIMS_FORMAT,
    sign_provider_grant_receipt,
)
from scripts.spare_parts_provider_revocable_grant import (
    CLAIMS_FORMAT as COMMAND_CLAIMS_FORMAT,
    sign_provider_grant_command,
)


_NAMESPACE = "/cnc/migration/isolated/round101-witness-test/"
_ZERO_ROOT = "0" * 64
_EVENT_DOMAIN = b"cnc-provider-grant-floor-event-v1\x00"


def _canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    )


def _make_intent(namespace=_NAMESPACE, *, intent_id="intent-a", previous_sequence=0,
                 previous_root=_ZERO_ROOT, operation_id="operation-a"):
    event = {
        "schema_version": 1,
        "sequence": previous_sequence + 1,
        "event_type": "WITNESS_TEST_EVENT",
        "authority_revision": previous_sequence + 1,
        "trust_revision": 0,
        "operation_id": operation_id,
        "scope_key_sha256": None,
        "subject_key_sha256": None,
        "previous_root_sha256": previous_root,
        "payload_sha256": hashlib.sha256(b"witness-test").hexdigest(),
    }
    event_json = _canonical(event)
    root = hashlib.sha256(
        _EVENT_DOMAIN + bytes.fromhex(previous_root) + event_json.encode("utf-8")
    ).hexdigest()
    return ProviderGrantFloorWitnessIntent(
        namespace_id=namespace,
        intent_id=intent_id,
        previous_sequence=previous_sequence,
        previous_root_sha256=previous_root,
        next_sequence=previous_sequence + 1,
        next_root_sha256=root,
        operation_id=operation_id,
        command_digest_sha256=hashlib.sha256(b"command").hexdigest(),
        event_json=event_json,
    )


def _finalize_proof(intent):
    raw = {
        "kind": "ETCD_FINALIZE_CONFIRMED",
        "namespace_id": intent.namespace_id,
        "intent_id": intent.intent_id,
        "next_sequence": intent.next_sequence,
        "next_root_sha256": intent.next_root_sha256,
    }
    return EtcdWitnessFinalizeProof(
        namespace_id=intent.namespace_id,
        intent_id=intent.intent_id,
        next_sequence=intent.next_sequence,
        next_root_sha256=intent.next_root_sha256,
        etcd_revision=10,
        evidence_sha256=hashlib.sha256(_canonical(raw).encode()).hexdigest(),
    )


def _abort_proof(intent, kind="ETCD_ABORT_TXN_CONFIRMED"):
    raw = {
        "kind": kind,
        "namespace_id": intent.namespace_id,
        "intent_id": intent.intent_id,
        "previous_sequence": intent.previous_sequence,
        "previous_root_sha256": intent.previous_root_sha256,
    }
    return EtcdWitnessAbortProof(
        namespace_id=intent.namespace_id,
        intent_id=intent.intent_id,
        kind=kind,
        previous_sequence=intent.previous_sequence,
        previous_root_sha256=intent.previous_root_sha256,
        etcd_revision=9,
        evidence_sha256=hashlib.sha256(_canonical(raw).encode()).hexdigest(),
    )


class SQLiteWitnessAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ch17-witness-store-")
        self.db = Path(self.temp.name) / "witness.sqlite"
        self.witness = SQLiteProviderGrantFloorWitnessAuthority(self.db)
        self.witness.bootstrap_namespace(_NAMESPACE)

    def tearDown(self):
        self.temp.cleanup()

    def test_bootstrap_persists_empty_monotonic_head_and_cannot_be_repeated(self):
        head = self.witness.get_head(_NAMESPACE)
        self.assertEqual(head.head_sequence, 0)
        self.assertEqual(head.head_root_sha256, _ZERO_ROOT)
        self.assertIsNone(head.pending_intent_id)
        with self.assertRaises(ProviderGrantFloorWitnessConflict):
            self.witness.bootstrap_namespace(_NAMESPACE)

    def test_prepare_is_exactly_idempotent_and_exclusive_per_namespace(self):
        first = _make_intent(intent_id="intent-first")
        record = self.witness.prepare(first)
        self.assertEqual(record.status, "PREPARED")
        replay = self.witness.prepare(first)
        self.assertEqual(replay, record)
        other = _make_intent(intent_id="intent-second")
        with self.assertRaises(ProviderGrantFloorWitnessConflict):
            self.witness.prepare(other)
        head = self.witness.get_head(_NAMESPACE)
        self.assertEqual(head.pending_intent_id, first.intent_id)
        self.assertEqual(head.head_sequence, 0)

    def test_persisted_prepared_intent_survives_authority_reconstruction(self):
        intent = _make_intent()
        self.witness.prepare(intent)
        reopened = SQLiteProviderGrantFloorWitnessAuthority(self.db)
        record = reopened.get_intent(_NAMESPACE, intent.intent_id)
        self.assertIsNotNone(record)
        self.assertEqual(record.status, "PREPARED")
        self.assertEqual(record.intent, intent)
        self.assertEqual(reopened.get_head(_NAMESPACE).pending_intent_id, intent.intent_id)

    def test_commit_advances_head_but_keeps_pending_lock_until_finalize(self):
        intent = _make_intent()
        self.witness.prepare(intent)
        committed = self.witness.commit(_NAMESPACE, intent.intent_id)
        self.assertEqual(committed.status, "COMMITTED")
        head = self.witness.get_head(_NAMESPACE)
        self.assertEqual(head.head_sequence, intent.next_sequence)
        self.assertEqual(head.head_root_sha256, intent.next_root_sha256)
        self.assertEqual(head.pending_intent_id, intent.intent_id)
        with self.assertRaises(ProviderGrantFloorWitnessConflict):
            self.witness.prepare(_make_intent(intent_id="next-intent"))
        finalized = self.witness.finalize(_NAMESPACE, intent.intent_id, _finalize_proof(intent))
        self.assertEqual(finalized.status, "FINALIZED")
        self.assertIsNone(self.witness.get_head(_NAMESPACE).pending_intent_id)
        replay = self.witness.finalize(_NAMESPACE, intent.intent_id, _finalize_proof(intent))
        self.assertEqual(replay.status, "FINALIZED")

    def test_abort_requires_exact_etcd_proof_and_does_not_advance_head(self):
        intent = _make_intent()
        self.witness.prepare(intent)
        with self.assertRaises(ProviderGrantFloorWitnessError):
            self.witness.abort(_NAMESPACE, intent.intent_id, None)
        bad = _abort_proof(intent)
        bad = EtcdWitnessAbortProof(
            namespace_id=_NAMESPACE,
            intent_id=intent.intent_id,
            kind=bad.kind,
            previous_sequence=9,
            previous_root_sha256=bad.previous_root_sha256,
            etcd_revision=bad.etcd_revision,
            evidence_sha256=bad.evidence_sha256,
        )
        with self.assertRaises(ProviderGrantFloorWitnessConflict):
            self.witness.abort(_NAMESPACE, intent.intent_id, bad)
        aborted = self.witness.abort(_NAMESPACE, intent.intent_id, _abort_proof(intent))
        self.assertEqual(aborted.status, "ABORTED")
        head = self.witness.get_head(_NAMESPACE)
        self.assertEqual(head.head_sequence, 0)
        self.assertIsNone(head.pending_intent_id)
        with self.assertRaises(ProviderGrantFloorWitnessConflict):
            self.witness.prepare(intent)

    def test_committed_intent_can_never_be_aborted(self):
        intent = _make_intent()
        self.witness.prepare(intent)
        self.witness.commit(_NAMESPACE, intent.intent_id)
        with self.assertRaises(ProviderGrantFloorWitnessConflict):
            self.witness.abort(_NAMESPACE, intent.intent_id, _abort_proof(intent))

    def test_witness_commit_response_loss_is_recovered_by_exact_readback(self):
        intent = _make_intent()
        self.witness.prepare(intent)
        def lose_commit_response(operation):
            if operation == "COMMIT":
                raise TimeoutError("synthetic witness response loss")
        self.witness.after_commit_hook = lose_commit_response
        with self.assertRaises(ProviderGrantFloorWitnessOutcomeUnknown):
            self.witness.commit(_NAMESPACE, intent.intent_id)
        record = self.witness.get_intent(_NAMESPACE, intent.intent_id)
        self.assertEqual(record.status, "COMMITTED")
        self.witness.after_commit_hook = None
        reopened = SQLiteProviderGrantFloorWitnessAuthority(self.db)
        self.assertEqual(reopened.get_head(_NAMESPACE).head_sequence, 1)
        self.assertEqual(reopened.get_intent(_NAMESPACE, intent.intent_id).status, "COMMITTED")

    def test_finalize_response_loss_is_recovered_without_reusing_intent(self):
        intent = _make_intent()
        self.witness.prepare(intent)
        self.witness.commit(_NAMESPACE, intent.intent_id)
        self.witness.after_commit_hook = lambda op: (_ for _ in ()).throw(TimeoutError()) if op == "FINALIZE" else None
        with self.assertRaises(ProviderGrantFloorWitnessOutcomeUnknown):
            self.witness.finalize(_NAMESPACE, intent.intent_id, _finalize_proof(intent))
        self.witness.after_commit_hook = None
        self.assertEqual(self.witness.get_intent(_NAMESPACE, intent.intent_id).status, "FINALIZED")
        self.assertIsNone(self.witness.get_head(_NAMESPACE).pending_intent_id)

    def test_intent_rejects_wrong_sequence_root_and_noncanonical_event(self):
        with self.assertRaises(Exception):
            ProviderGrantFloorWitnessIntent(
                namespace_id=_NAMESPACE, intent_id="bad-sequence",
                previous_sequence=1, previous_root_sha256=_ZERO_ROOT,
                next_sequence=3, next_root_sha256=_ZERO_ROOT,
                operation_id=None, command_digest_sha256=None,
                event_json="{}",
            )
        intent = _make_intent()
        with self.assertRaises(Exception):
            ProviderGrantFloorWitnessIntent(
                namespace_id=_NAMESPACE, intent_id="bad-root",
                previous_sequence=0, previous_root_sha256=_ZERO_ROOT,
                next_sequence=1, next_root_sha256=_ZERO_ROOT,
                operation_id="operation-a",
                command_digest_sha256=hashlib.sha256(b"command").hexdigest(),
                event_json=intent.event_json,
            )
        with self.assertRaises(Exception):
            ProviderGrantFloorWitnessIntent(
                namespace_id=_NAMESPACE, intent_id="noncanonical",
                previous_sequence=0, previous_root_sha256=_ZERO_ROOT,
                next_sequence=1, next_root_sha256=intent.next_root_sha256,
                operation_id="operation-a",
                command_digest_sha256=hashlib.sha256(b"command").hexdigest(),
                event_json=json.dumps(json.loads(intent.event_json), indent=2),
            )

    def test_different_namespaces_have_independent_pending_intents(self):
        other_ns = "/cnc/migration/isolated/round101-witness-other/"
        self.witness.bootstrap_namespace(other_ns)
        left = _make_intent(_NAMESPACE, intent_id="left-intent")
        right = _make_intent(other_ns, intent_id="right-intent")
        self.witness.prepare(left)
        self.witness.prepare(right)
        self.assertEqual(self.witness.get_head(_NAMESPACE).pending_intent_id, left.intent_id)
        self.assertEqual(self.witness.get_head(other_ns).pending_intent_id, right.intent_id)


class EtcdWitnessFloorIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ch17-witness-floor-")
        self.base = Path(self.temp.name)
        self.client = InMemoryEtcdV3Client()
        self.store = EtcdV3CoordinatorAuthorityStore(self.client)
        self.namespace = "/cnc/migration/isolated/round103-floor/"
        self.witness_signer = Ed25519PrivateKey.generate()
        self.witness_id = "witness-round103-local"
        self.witness_key_id = "witness-round103-key"
        self.witness_public_key = self._public(self.witness_signer)
        self.witness_trust_key = WitnessAttestationTrustKey(
            witness_id=self.witness_id,
            key_id=self.witness_key_id,
            public_key=self.witness_public_key,
            public_key_sha256=hashlib.sha256(self.witness_public_key).hexdigest(),
            trust_revision=1,
        )
        self.witness = self.open_witness()
        self.authority = EtcdProviderGrantFloorAuthority(
            self.store,
            coordinator_namespace=self.namespace,
            bootstrap=True,
            witness_store=self.witness,
            require_witness=True,
            bootstrap_witness=True,
            require_signed_witness_attestations=True,
            witness_attestation_trust_key=self.witness_trust_key,
        )
        self.coordinator_signer = Ed25519PrivateKey.generate()
        self.coordinator_public_key = self._public(self.coordinator_signer)
        self.coordinator_issuer = "coordinator-a"
        self.coordinator_key_id = "coordinator-command-a"
        self.authority.admin_register_coordinator_command_key(
            issuer_id=self.coordinator_issuer,
            key_id=self.coordinator_key_id,
            public_key=self.coordinator_public_key,
            not_before=time.time() - 60.0,
        )
        self.receipt_signer = Ed25519PrivateKey.generate()
        self.receipt_public_key = self._public(self.receipt_signer)
        self.authority.admin_register_provider_receipt_key(
            provider_id="provider-a",
            key_id="provider-receipt-a",
            public_key=self.receipt_public_key,
            not_before=time.time() - 60.0,
        )
        self.key = ProviderGrantScopeKey("provider-a", "tenant-a", "cnc/ch17/witness-test")
        self.leader_id = "leader-a"
        self.lease_id = 1001
        self.lease_expiry = 2_000_000_000.0
        self.receipt_tick = 0.0

    def tearDown(self):
        self.temp.cleanup()

    def open_witness(self):
        return SQLiteProviderGrantFloorWitnessAuthority(
            self.base / "witness.sqlite",
            witness_id=self.witness_id,
            attestation_key_id=self.witness_key_id,
            attestation_signing_key=self.witness_signer,
        )

    @staticmethod
    def _public(signer):
        return signer.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )

    def command(self, action, generation, *, fence_digest=None, issued_at=None):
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
            claims, key_id=self.coordinator_key_id, private_key=self.coordinator_signer
        )

    @staticmethod
    def _command_digest(envelope):
        return hashlib.sha256(_canonical(envelope).encode()).hexdigest()

    def receipt(self, reservation):
        self.receipt_tick += 0.25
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
            "applied_at_unix": reservation.command_issued_at_unix + 0.1 + self.receipt_tick,
        }
        return sign_provider_grant_receipt(
            claims, key_id="provider-receipt-a", private_key=self.receipt_signer
        )

    def intent_at_current_head(self, intent_id, operation_id="witness-operation"):
        meta, _ = self.authority._read_meta()
        return _make_intent(
            self.namespace,
            intent_id=intent_id,
            previous_sequence=meta["event_sequence"],
            previous_root=meta["state_root_sha256"],
            operation_id=operation_id,
        )

    def reserve_fence(self, *, envelope=None, operation_id="fence-witness-1"):
        envelope = envelope or self.command("FENCE", 1)
        result = self.authority.reserve_fence_from_command(
            operation_id=operation_id, key=self.key, command_envelope=envelope,
            expected_revision=0,
        )
        return result, envelope

    def confirm(self, reservation, receipt=None):
        return self.authority.confirm_provider_receipt(
            operation_id=reservation.operation_id,
            receipt_envelope=receipt or self.receipt(reservation),
            expected_revision=reservation.reserved_scope_revision,
        )

    def test_strict_signed_witness_persists_every_phase_and_audits_history(self):
        fence, _ = self.reserve_fence(operation_id="signed-attestation-fence")
        self.assertEqual(self.confirm(fence).state, "FENCED")
        records = self.witness.list_intents(self.namespace)
        self.assertTrue(records)
        total = 0
        for record in records:
            entries = self.witness.list_attestations(self.namespace, record.intent.intent_id)
            expected = {
                "PREPARED": ("PREPARED",),
                "COMMITTED": ("PREPARED", "COMMITTED"),
                "ABORTED": ("PREPARED", "ABORTED"),
                "FINALIZED": ("PREPARED", "COMMITTED", "FINALIZED"),
            }[record.status]
            self.assertEqual(tuple(item["phase"] for item in entries), expected)
            for item in entries:
                self.assertEqual(item["envelope"]["signature"]["key_id"], self.witness_key_id)
                total += 1
        self.assertEqual(total, len(self.witness.list_attestations(self.namespace)))
        self.assertGreater(total, 0)
        self.assertTrue(self.authority.witness_protocol.verify_attestation_history()["required"])

    def test_signed_witness_requires_external_trust_and_a_pinned_signer(self):
        with self.assertRaisesRegex(EtcdProviderGrantFloorError, "out-of-band"):
            EtcdProviderGrantFloorAuthority(
                self.store,
                coordinator_namespace=self.namespace,
                witness_store=self.witness,
                require_witness=True,
                require_signed_witness_attestations=True,
            )
        wrong_signer = Ed25519PrivateKey.generate()
        wrong_public = self._public(wrong_signer)
        wrong_trust = WitnessAttestationTrustKey(
            witness_id=self.witness_id,
            key_id=self.witness_key_id,
            public_key=wrong_public,
            public_key_sha256=hashlib.sha256(wrong_public).hexdigest(),
            trust_revision=1,
        )
        with self.assertRaisesRegex(EtcdProviderGrantFloorError, "does not match"):
            EtcdProviderGrantFloorAuthority(
                self.store,
                coordinator_namespace=self.namespace,
                witness_store=self.witness,
                require_witness=True,
                require_signed_witness_attestations=True,
                witness_attestation_trust_key=wrong_trust,
            )
        unsigned = SQLiteProviderGrantFloorWitnessAuthority(self.base / "unsigned.sqlite")
        with self.assertRaisesRegex(EtcdProviderGrantFloorError, "unsigned local Witness"):
            EtcdProviderGrantFloorAuthority(
                self.store,
                coordinator_namespace=self.namespace,
                witness_store=unsigned,
                require_witness=True,
                require_signed_witness_attestations=True,
                witness_attestation_trust_key=self.witness_trust_key,
            )

    def test_witness_signer_identity_is_pinned_and_cannot_be_replaced(self):
        connection = self.witness._connect()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "UPDATE witness_signer_identity SET key_id='replacement-key' WHERE singleton=1"
                )
            connection.rollback()
        finally:
            connection.close()
        replacement = Ed25519PrivateKey.generate()
        with self.assertRaisesRegex(ProviderGrantFloorWitnessConflict, "cannot be silently replaced"):
            SQLiteProviderGrantFloorWitnessAuthority(
                self.base / "witness.sqlite",
                witness_id=self.witness_id,
                attestation_key_id="replacement-key",
                attestation_signing_key=replacement,
            )

    def test_attestation_envelope_tamper_is_detected_on_read(self):
        fence, _ = self.reserve_fence(operation_id="tamper-attestation-fence")
        self.confirm(fence)
        record = next(
            r for r in self.witness.list_intents(self.namespace)
            if r.intent.operation_id == fence.operation_id
        )
        connection = self.witness._connect()
        try:
            connection.execute("DROP TRIGGER witness_attestations_no_update")
            connection.execute(
                "UPDATE witness_attestations SET envelope_json=? "
                "WHERE namespace_id=? AND intent_id=? AND phase='PREPARED'",
                ('{"tampered":true}', self.namespace, record.intent.intent_id),
            )
            connection.commit()
        finally:
            connection.close()
        with self.assertRaisesRegex(ProviderGrantFloorWitnessCorruption, "digest"):
            self.witness.get_attestation(self.namespace, record.intent.intent_id, "PREPARED")

    def test_strict_witness_covers_trust_fence_receipt_activate_and_receipt(self):
        fence, _ = self.reserve_fence()
        self.assertEqual(self.confirm(fence).state, "FENCED")
        activate_issued = max(time.time() - 0.2, fence.command_issued_at_unix + 1.0)
        activate_envelope = self.command(
            "ACTIVATE", 2, fence_digest=fence.command_digest, issued_at=activate_issued
        )
        activate = self.authority.reserve_activate_from_command(
            operation_id="activate-witness-1", key=self.key,
            command_envelope=activate_envelope, expected_revision=2,
        )
        active = self.confirm(activate)
        self.assertEqual(active.state, "ACTIVE")
        floor_meta, _ = self.authority._read_meta()
        witness_head = self.witness.get_head(self.namespace)
        self.assertEqual(witness_head.head_sequence, floor_meta["event_sequence"])
        self.assertEqual(witness_head.head_root_sha256, floor_meta["state_root_sha256"])
        self.assertEqual(floor_meta["last_witnessed_sequence"], floor_meta["event_sequence"])
        self.assertEqual(floor_meta["last_witnessed_root_sha256"], floor_meta["state_root_sha256"])
        self.assertIsNone(floor_meta["pending_witness_intent"])
        self.assertIsNone(witness_head.pending_intent_id)
        self.assertEqual(len(self.witness.list_intents(self.namespace, status="FINALIZED")), 6)

    def test_etcd_prepare_unknown_after_commit_is_reconciled_with_same_intent(self):
        self.client.fail_next_txn_after_commit = True
        reservation, _ = self.reserve_fence(operation_id="prepare-timeout-fence")
        self.assertEqual(self.authority.operation_status(reservation.operation_id).state, "PENDING")
        meta, _ = self.authority._read_meta()
        self.assertIsNone(meta["pending_witness_intent"])
        self.assertEqual(self.witness.get_head(self.namespace).head_sequence, meta["event_sequence"])

    def test_etcd_business_commit_unknown_after_commit_is_exactly_read_back(self):
        count = {"value": 0}
        def fail_second_txn():
            count["value"] += 1
            if count["value"] == 2:
                self.client.fail_next_txn_after_commit = True
        self.client.before_txn = fail_second_txn
        reservation, _ = self.reserve_fence(operation_id="commit-timeout-fence")
        self.client.before_txn = None
        self.assertEqual(self.authority.snapshot(self.key).state, "FENCE_PENDING")
        meta, _ = self.authority._read_meta()
        self.assertIsNone(meta["pending_witness_intent"])
        self.assertEqual(meta["last_witnessed_sequence"], meta["event_sequence"])
        self.assertEqual(self.witness.get_head(self.namespace).head_sequence, meta["event_sequence"])

    def test_etcd_finalize_unknown_after_commit_is_exactly_read_back(self):
        count = {"value": 0}
        def fail_fourth_txn():
            count["value"] += 1
            if count["value"] == 4:
                self.client.fail_next_txn_after_commit = True
        self.client.before_txn = fail_fourth_txn
        reservation, _ = self.reserve_fence(operation_id="finalize-timeout-fence")
        self.client.before_txn = None
        meta, _ = self.authority._read_meta()
        self.assertIsNone(meta["pending_witness_intent"])
        self.assertEqual(self.witness.get_head(self.namespace).head_sequence, meta["event_sequence"])
        self.assertEqual(self.witness.get_intent(
            self.namespace,
            "unused",
        ), None)

    def test_witness_prepare_commit_and_finalize_response_loss_are_reconciled(self):
        flags = {"prepare": True, "commit": True, "finalize": True}
        def hook(operation):
            if flags.get(operation.lower(), False):
                flags[operation.lower()] = False
                raise TimeoutError("synthetic witness response loss")
        self.witness.after_commit_hook = hook
        reservation, _ = self.reserve_fence(operation_id="witness-response-loss")
        self.witness.after_commit_hook = None
        self.assertEqual(self.witness.get_intent(
            self.namespace,
            self.witness.list_intents(self.namespace)[-1].intent.intent_id,
        ).status, "FINALIZED")
        self.assertEqual(self.authority.snapshot(self.key).state, "FENCE_PENDING")

    def test_process_restart_reconciles_etcd_commit_before_witness_commit_response(self):
        original_commit = self.witness.commit
        def commit_then_crash(namespace, intent_id):
            original_commit(namespace, intent_id)
            raise SystemExit("simulated process stop after durable Witness COMMIT")
        self.witness.commit = commit_then_crash
        with self.assertRaises(SystemExit):
            self.reserve_fence(operation_id="restart-after-commit")
        self.witness.commit = original_commit
        restarted = EtcdProviderGrantFloorAuthority(
            self.store, coordinator_namespace=self.namespace,
            witness_store=self.open_witness(),
            require_witness=True,
            require_signed_witness_attestations=True,
            witness_attestation_trust_key=self.witness_trust_key,
        )
        recovered = restarted.reconcile_witness_pending()
        self.assertIsNone(recovered["pending_witness_intent"])
        self.assertEqual(recovered["last_witnessed_sequence"], recovered["event_sequence"])
        self.assertIsNone(self.witness.get_head(self.namespace).pending_intent_id)

    def test_snapshot_recovers_etcd_finalized_before_witness_cleanup(self):
        original_finalize = self.witness.finalize
        def stop_before_witness_finalize(*args, **kwargs):
            raise SystemExit("simulated stop after Etcd FINALIZE, before Witness cleanup")
        self.witness.finalize = stop_before_witness_finalize
        with self.assertRaises(SystemExit):
            self.reserve_fence(operation_id="restart-after-etcd-finalize")
        self.witness.finalize = original_finalize
        meta, _ = self.authority._read_meta()
        self.assertIsNone(meta["pending_witness_intent"])
        head = self.witness.get_head(self.namespace)
        self.assertIsNotNone(head.pending_intent_id)
        self.assertEqual(
            self.witness.get_intent(self.namespace, head.pending_intent_id).status,
            "COMMITTED",
        )
        snapshot = self.authority.snapshot(self.key)
        self.assertEqual(snapshot.state, "FENCE_PENDING")
        self.assertIsNone(self.witness.get_head(self.namespace).pending_intent_id)
        self.assertEqual(
            self.witness.get_head(self.namespace).head_sequence,
            self.authority._read_meta()[0]["event_sequence"],
        )

    def test_restart_with_only_etcd_prepare_does_not_auto_abort_and_exact_replay_finishes(self):
        original_protocol = self.authority.witness_protocol
        original_commit = original_protocol._commit_etcd
        original_protocol._commit_etcd = lambda *args, **kwargs: (_ for _ in ()).throw(
            SystemExit("simulated stop after Etcd PREPARE")
        )
        envelope = self.command("FENCE", 1)
        with self.assertRaises(SystemExit):
            self.authority.reserve_fence_from_command(
                operation_id="restart-after-etcd-prepare", key=self.key,
                command_envelope=envelope, expected_revision=0,
            )
        original_protocol._commit_etcd = original_commit
        new_authority = EtcdProviderGrantFloorAuthority(
            self.store, coordinator_namespace=self.namespace,
            witness_store=self.open_witness(),
            require_witness=True,
            require_signed_witness_attestations=True,
            witness_attestation_trust_key=self.witness_trust_key,        )
        with self.assertRaises(ProviderGrantFloorWitnessOutcomeUnknown):
            new_authority.reconcile_witness_pending()
        self.assertEqual(self.witness.get_intent(
            self.namespace,
            self.witness.get_head(self.namespace).pending_intent_id,
        ).status, "PREPARED")
        reservation = new_authority.reserve_fence_from_command(
            operation_id="restart-after-etcd-prepare", key=self.key,
            command_envelope=envelope, expected_revision=0,
        )
        self.assertEqual(reservation.generation, 1)
        self.assertIsNone(new_authority._read_meta()[0]["pending_witness_intent"])
        self.assertEqual(self.witness.get_head(self.namespace).head_sequence,
                         new_authority._read_meta()[0]["event_sequence"])

    def test_unwitnessed_existing_history_cannot_be_adopted(self):
        raw_client = InMemoryEtcdV3Client()
        raw_store = EtcdV3CoordinatorAuthorityStore(raw_client)
        raw_namespace = "/cnc/migration/isolated/unwitnessed-history/"
        raw_floor = EtcdProviderGrantFloorAuthority(
            raw_store, coordinator_namespace=raw_namespace, bootstrap=True
        )
        signer = Ed25519PrivateKey.generate()
        raw_floor.admin_register_coordinator_command_key(
            issuer_id="coordinator-old", key_id="old-key",
            public_key=self._public(signer), not_before=time.time() - 1,
        )
        witness = SQLiteProviderGrantFloorWitnessAuthority(self.base / "late-witness.sqlite")
        with self.assertRaises(EtcdProviderGrantFloorConflict):
            EtcdProviderGrantFloorAuthority(
                raw_store, coordinator_namespace=raw_namespace,
                witness_store=witness, require_witness=True, bootstrap_witness=True,
            )

    def test_prepare_compare_failure_aborts_witness_only_with_same_txn_failure_evidence(self):
        intent = self.intent_at_current_head("definite-prepare-conflict")
        protocol = self.authority.witness_protocol
        witness_record = protocol._witness_prepare(intent)
        old_meta, old_entry = self.authority._read_meta()
        changed = dict(old_meta)
        changed["authority_revision"] += 100
        self.store.transact(
            [AuthorityStoreCompare(self.authority.meta_key, "VALUE", "EQUAL", old_entry.value)],
            [AuthorityStorePut(self.authority.meta_key, self.authority._canonical(changed))],
        )
        original_abort = protocol._witness_abort
        protocol._witness_abort = lambda *args, **kwargs: (_ for _ in ()).throw(
            SystemExit("simulated process stop after Etcd PREPARE abort marker")
        )
        with self.assertRaises(SystemExit):
            protocol._prepare_etcd(intent, old_meta, old_entry)
        protocol._witness_abort = original_abort
        record = self.witness.get_intent(self.namespace, intent.intent_id)
        self.assertEqual(record.status, "PREPARED")
        restarted = EtcdProviderGrantFloorAuthority(
            self.store,
            coordinator_namespace=self.namespace,
            witness_store=self.open_witness(),
            require_witness=True,
            require_signed_witness_attestations=True,
            witness_attestation_trust_key=self.witness_trust_key,        )
        reconciled = restarted.reconcile_witness_pending()
        self.assertIsNone(reconciled["pending_witness_intent"])
        record = self.witness.get_intent(self.namespace, intent.intent_id)
        self.assertEqual(record.status, "ABORTED")
        self.assertEqual(self.witness.get_head(self.namespace).head_sequence, old_meta["event_sequence"])
        self.assertIsNone(self.witness.get_head(self.namespace).pending_intent_id)
        with self.assertRaises(ProviderGrantFloorWitnessConflict):
            restarted.witness_protocol._prepare_etcd(intent, changed, self.authority._read_meta()[1])
        self.assertIsNone(restarted._read_meta()[0]["pending_witness_intent"])

    def test_pending_etcd_intent_blocks_unwitnessed_snapshot_and_business_write(self):
        original_protocol = self.authority.witness_protocol
        original_commit = original_protocol._commit_etcd
        original_protocol._commit_etcd = lambda *args, **kwargs: (_ for _ in ()).throw(
            SystemExit("stop with pending Etcd PREPARE")
        )
        envelope = self.command("FENCE", 1)
        with self.assertRaises(SystemExit):
            self.authority.reserve_fence_from_command(
                operation_id="pending-blocks-normal-write", key=self.key,
                command_envelope=envelope, expected_revision=0,
            )
        original_protocol._commit_etcd = original_commit
        plain = EtcdProviderGrantFloorAuthority(
            self.store, coordinator_namespace=self.namespace
        )
        with self.assertRaises(ProviderGrantFloorConflict):
            plain.snapshot(self.key)
        with self.assertRaises(ProviderGrantFloorConflict):
            plain.reserve_fence_from_command(
                operation_id="bypass-witness", key=self.key,
                command_envelope=self.command("FENCE", 1), expected_revision=0,
            )

    def test_witness_head_mismatch_and_abort_after_commit_are_fail_closed(self):
        intent = self.intent_at_current_head("witness-commit-no-abort")
        self.witness.prepare(intent)
        self.witness.commit(self.namespace, intent.intent_id)
        with self.assertRaises(ProviderGrantFloorWitnessConflict):
            self.witness.abort(self.namespace, intent.intent_id, _abort_proof(intent))
        with self.assertRaises(ProviderGrantFloorWitnessConflict):
            self.witness.prepare(self.intent_at_current_head("new-intent"))

    def test_etcd_commit_and_abort_compete_on_same_prepared_meta_compare(self):
        intent = self.intent_at_current_head("etcd-abort-first")
        protocol = self.authority.witness_protocol
        protocol._witness_prepare(intent)
        meta, entry = self.authority._read_meta()
        prepared, prepared_entry = protocol._prepare_etcd(intent, meta, entry)
        proof = protocol._write_etcd_abort(
            intent, prepared, prepared_entry, (), self.authority._event_key(intent.next_sequence)
        )
        original_abort = protocol._witness_abort
        protocol._witness_abort = lambda *args, **kwargs: (_ for _ in ()).throw(
            SystemExit("simulated process stop after Etcd ABORT")
        )
        with self.assertRaises(SystemExit):
            protocol._witness_abort(intent, proof)
        protocol._witness_abort = original_abort
        self.assertIsNone(self.authority._read_meta()[0]["pending_witness_intent"])
        self.assertEqual(self.witness.get_intent(self.namespace, intent.intent_id).status, "PREPARED")
        restarted = EtcdProviderGrantFloorAuthority(
            self.store,
            coordinator_namespace=self.namespace,
            witness_store=self.open_witness(),
            require_witness=True,
            require_signed_witness_attestations=True,
            witness_attestation_trust_key=self.witness_trust_key,        )
        restarted.reconcile_witness_pending()
        self.assertEqual(self.witness.get_intent(self.namespace, intent.intent_id).status, "ABORTED")
        self.assertIsNone(self.witness.get_head(self.namespace).pending_intent_id)


if __name__ == "__main__":
    unittest.main()
