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

from scripts.spare_parts_provider_grant_floor_witness_attestation import (
    CLAIMS_FORMAT,
    WitnessAttestationTrustKey,
    sign_witness_attestation,
)
from scripts.spare_parts_provider_grant_floor_witness_external_anchor import (
    ExternalAnchorConflict,
    ExternalAnchorCorruption,
    ExternalTrustRegistryError,
    _rotation_claims,
    sign_key_rotation,
)
from scripts.spare_parts_provider_grant_floor_witness_external_anchor_sqlite import (
    SQLiteExternalWitnessAnchor,
)
from scripts.spare_parts_provider_grant_floor_witness_external_trust_registry_sqlite import (
    SQLiteExternalTrustRegistry,
    SQLiteExternalTrustRegistryError,
    TrustRegistrySnapshotRejected,
)

_WITNESS = "witness-round126"
_NAMESPACE = "/cnc/migration/isolated/round126-trust/"
_ZERO = "0" * 64


def _key(seed: bytes, key_id: str, revision: int):
    private = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(seed).digest())
    public = private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return private, WitnessAttestationTrustKey(
        _WITNESS, key_id, public, hashlib.sha256(public).hexdigest(), revision)


def _publisher(seed: bytes = b"round126-snapshot-publisher"):
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(seed).digest())


def _prepared_envelope(private, key, *, witness_revision=1, intent="round126-intent"):
    claims = {
        "format": CLAIMS_FORMAT,
        "witness_id": _WITNESS,
        "namespace_id": _NAMESPACE,
        "intent_id": intent,
        "intent_sha256": "a" * 64,
        "phase": "PREPARED",
        "previous_sequence": 0,
        "previous_root_sha256": _ZERO,
        "next_sequence": 1,
        "next_root_sha256": "1" * 64,
        "operation_id": "round126-operation",
        "command_digest_sha256": "b" * 64,
        "event_sha256": "c" * 64,
        "witness_revision": witness_revision,
        "head_sequence": 0,
        "head_root_sha256": _ZERO,
        "pending_intent_id": intent,
    }
    return sign_witness_attestation(
        claims, key_id=key.key_id, private_key=private)


class SQLiteExternalTrustRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.database = self.root / "trust-registry.sqlite"
        self.registry = SQLiteExternalTrustRegistry(self.database)
        self.old_private, self.old_key = _key(b"round126-old", "key-126a", 1)
        self.publisher = _publisher()
        self.publisher_public = self.publisher.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)

    def tearDown(self):
        self.temp.cleanup()

    def _register(self, registry=None, *, key=None, request_approvers=("security-a", "security-b")):
        registry = registry or self.registry
        key = key or self.old_key
        return registry.register_initial(key, approvers=request_approvers, expected_revision=0)

    def _rotate(self, registry, old_private, old_key, *, seed=b"round126-next",
                key_id="key-126b", effective_anchor_revision=1, expected_revision=1):
        new_private, new_key = _key(seed, key_id, expected_revision + 1)
        claims = _rotation_claims(old_key, new_key, effective_anchor_revision)
        revision = registry.rotate(
            new_key,
            old_signature=sign_key_rotation(claims, private_key=old_private),
            new_signature=sign_key_rotation(claims, private_key=new_private),
            effective_anchor_revision=effective_anchor_revision,
            expected_revision=expected_revision,
            approvers=("security-a", "security-b"),
        )
        return revision, new_private, new_key

    def _snapshot(self, registry=None):
        registry = registry or self.registry
        return registry.export_snapshot(
            _WITNESS,
            publisher_key_id="registry-publisher-v1",
            signing_key=self.publisher,
        )

    def test_initial_registration_persists_public_key_and_audit_after_reopen(self):
        self.assertEqual(self._register(), 1)
        reopened = SQLiteExternalTrustRegistry(self.database)
        self.assertEqual(reopened.revision(_WITNESS), 1)
        self.assertEqual(reopened.get_active(_WITNESS), self.old_key)
        record = reopened.get_record(_WITNESS, self.old_key.key_id)
        self.assertEqual((record.status, record.registered_revision, record.status_revision),
                         ("ACTIVE", 1, 1))
        self.assertEqual(len(reopened.audit_events(_WITNESS)), 1)
        with sqlite3.connect(self.database) as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(trust_keys)")}
        self.assertNotIn("private_key", columns)
        self.assertIn("public_key", columns)

    def test_rotation_requires_old_and_new_signatures_and_persists_lifecycle(self):
        self._register()
        revision, new_private, new_key = self._rotate(
            self.registry, self.old_private, self.old_key)
        self.assertEqual(revision, 2)
        reopened = SQLiteExternalTrustRegistry(self.database)
        self.assertEqual(reopened.get_active(_WITNESS), new_key)
        self.assertEqual(reopened.get_record(_WITNESS, self.old_key.key_id).status, "RETIRING")
        self.assertEqual(reopened.get_record(_WITNESS, new_key.key_id).status, "ACTIVE")
        self.assertEqual(reopened.revision(_WITNESS), 2)
        self.assertIsNotNone(new_private)

    def test_invalid_rotation_signature_does_not_advance_revision(self):
        self._register()
        new_private, new_key = _key(b"round126-invalid", "key-126-invalid", 2)
        claims = _rotation_claims(self.old_key, new_key, 1)
        with self.assertRaises(ExternalTrustRegistryError):
            self.registry.rotate(
                new_key,
                old_signature=sign_key_rotation(claims, private_key=self.old_private),
                new_signature=b"invalid",
                effective_anchor_revision=1,
                expected_revision=1,
                approvers=("security-a", "security-b"),
            )
        self.assertEqual(self.registry.revision(_WITNESS), 1)
        self.assertEqual(self.registry.get_active(_WITNESS), self.old_key)
        self.assertEqual(len(self.registry.audit_events(_WITNESS)), 1)
        self.assertIsNotNone(new_private)

    def test_key_id_cannot_be_reused_after_registry_restart(self):
        self._register()
        _, new_private, new_key = self._rotate(
            self.registry, self.old_private, self.old_key)
        reopened = SQLiteExternalTrustRegistry(self.database)
        reused_private, reused_key = _key(b"round126-reuse", self.old_key.key_id, 3)
        claims = _rotation_claims(new_key, reused_key, 2)
        with self.assertRaises(ExternalAnchorConflict):
            reopened.rotate(
                reused_key,
                old_signature=sign_key_rotation(claims, private_key=new_private),
                new_signature=sign_key_rotation(claims, private_key=reused_private),
                effective_anchor_revision=2,
                expected_revision=2,
                approvers=("security-a", "security-b"),
            )
        self.assertEqual(reopened.revision(_WITNESS), 2)

    def test_revocation_persists_and_revoked_active_key_cannot_verify(self):
        self._register()
        self.assertEqual(self.registry.revoke(
            _WITNESS, self.old_key.key_id, expected_revision=1,
            approvers=("security-a", "security-b")), 2)
        reopened = SQLiteExternalTrustRegistry(self.database)
        self.assertEqual(reopened.get_record(_WITNESS, self.old_key.key_id).status, "REVOKED")
        with self.assertRaises(ExternalTrustRegistryError):
            reopened.get_active(_WITNESS)
        with self.assertRaises(ExternalTrustRegistryError):
            reopened.verify_new_attestation(
                _prepared_envelope(self.old_private, self.old_key),
                expected_witness_id=_WITNESS,
                expected_namespace=_NAMESPACE,
            )

    def test_two_instances_cas_has_one_initial_registration_winner(self):
        other = SQLiteExternalTrustRegistry(self.root / "other.sqlite")
        _, key_b = _key(b"round126-racer-b", "key-126-racer-b", 1)
        barrier = threading.Barrier(3)
        outcomes = []
        lock = threading.Lock()

        def run(registry, key):
            barrier.wait()
            try:
                value = registry.register_initial(
                    key, approvers=("admin-a", "admin-b"), expected_revision=0)
                outcome = ("ok", value)
            except Exception as exc:
                outcome = ("error", type(exc).__name__, str(exc))
            with lock:
                outcomes.append(outcome)

        threads = [
            threading.Thread(target=run, args=(self.registry, self.old_key)),
            threading.Thread(target=run, args=(other, key_b)),
        ]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join(timeout=5)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertEqual(sum(item[0] == "ok" for item in outcomes), 1)
        self.assertEqual(self.registry.revision(_WITNESS), 1)
        self.assertEqual(other.revision(_WITNESS), 1)
        self.assertEqual(self.registry.get_active(_WITNESS), other.get_active(_WITNESS))

    def test_key_row_tampering_fails_closed(self):
        self._register()
        with sqlite3.connect(self.database) as db:
            db.execute(
                "UPDATE trust_keys SET status='REVOKED' WHERE witness_id=? AND key_id=?",
                (_WITNESS, self.old_key.key_id),
            )
        with self.assertRaises(ExternalAnchorCorruption):
            self.registry.get_active(_WITNESS)

    def test_audit_event_tampering_fails_closed(self):
        self._register()
        with sqlite3.connect(self.database) as db:
            db.execute(
                "UPDATE trust_audit SET event_json=? WHERE witness_id=? AND sequence=1",
                ('{"tampered":true}', _WITNESS),
            )
        with self.assertRaises(ExternalAnchorCorruption):
            self.registry.revision(_WITNESS)

    def test_signed_snapshot_installs_to_replica_and_exact_replay_is_idempotent(self):
        self._register()
        snapshot = self._snapshot()
        replica = SQLiteExternalTrustRegistry(self.root / "replica.sqlite")
        installed = replica.install_snapshot(
            snapshot,
            publisher_key_id="registry-publisher-v1",
            publisher_public_key=self.publisher_public,
            minimum_trust_revision=1,
        )
        self.assertTrue(installed.installed)
        self.assertEqual(replica.get_active(_WITNESS), self.old_key)
        replay = replica.install_snapshot(
            snapshot,
            publisher_key_id="registry-publisher-v1",
            publisher_public_key=self.publisher_public,
            minimum_trust_revision=1,
        )
        self.assertFalse(replay.installed)
        self.assertEqual(replay.snapshot_digest, installed.snapshot_digest)

    def test_snapshot_rejects_wrong_publisher_pin(self):
        self._register()
        snapshot = self._snapshot()
        wrong = _publisher(b"wrong-publisher-key").public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        replica = SQLiteExternalTrustRegistry(self.root / "replica.sqlite")
        with self.assertRaises(TrustRegistrySnapshotRejected):
            replica.install_snapshot(
                snapshot,
                publisher_key_id="registry-publisher-v1",
                publisher_public_key=wrong,
                minimum_trust_revision=1,
            )
        self.assertEqual(replica.revision(_WITNESS), 0)

    def test_snapshot_minimum_revision_is_an_external_fail_closed_pin(self):
        self._register()
        replica = SQLiteExternalTrustRegistry(self.root / "replica.sqlite")
        with self.assertRaisesRegex(TrustRegistrySnapshotRejected, "BELOW_EXTERNALLY_PINNED_MINIMUM"):
            replica.install_snapshot(
                self._snapshot(),
                publisher_key_id="registry-publisher-v1",
                publisher_public_key=self.publisher_public,
                minimum_trust_revision=2,
            )
        self.assertEqual(replica.revision(_WITNESS), 0)

    def test_snapshot_below_replica_high_water_is_rejected(self):
        self._register()
        old_snapshot = self._snapshot()
        _, _, _ = self._rotate(self.registry, self.old_private, self.old_key)
        new_snapshot = self._snapshot()
        replica = SQLiteExternalTrustRegistry(self.root / "replica.sqlite")
        replica.install_snapshot(
            old_snapshot, publisher_key_id="registry-publisher-v1",
            publisher_public_key=self.publisher_public, minimum_trust_revision=1)
        replica.install_snapshot(
            new_snapshot, publisher_key_id="registry-publisher-v1",
            publisher_public_key=self.publisher_public, minimum_trust_revision=2)
        with self.assertRaisesRegex(TrustRegistrySnapshotRejected, "SNAPSHOT_ROLLBACK_DETECTED"):
            replica.install_snapshot(
                old_snapshot, publisher_key_id="registry-publisher-v1",
                publisher_public_key=self.publisher_public, minimum_trust_revision=1)
        self.assertEqual(replica.revision(_WITNESS), 2)

    def test_same_revision_different_snapshot_is_a_fork(self):
        self._register()
        branch = SQLiteExternalTrustRegistry(self.root / "branch.sqlite")
        _, branch_key = _key(b"round126-branch", "key-126-branch", 1)
        branch.register_initial(branch_key, approvers=("security-a", "security-b"))
        replica = SQLiteExternalTrustRegistry(self.root / "replica.sqlite")
        replica.install_snapshot(
            self._snapshot(), publisher_key_id="registry-publisher-v1",
            publisher_public_key=self.publisher_public, minimum_trust_revision=1)
        branch_snapshot = branch.export_snapshot(
            _WITNESS, publisher_key_id="registry-publisher-v1", signing_key=self.publisher)
        with self.assertRaisesRegex(TrustRegistrySnapshotRejected, "SAME_REVISION_FORK"):
            replica.install_snapshot(
                branch_snapshot, publisher_key_id="registry-publisher-v1",
                publisher_public_key=self.publisher_public, minimum_trust_revision=1)

    def test_non_prefix_snapshot_history_is_rejected(self):
        self._register()
        branch = SQLiteExternalTrustRegistry(self.root / "branch.sqlite")
        _, branch_old = _key(b"round126-branch-old", "key-126-branch-old", 1)
        branch.register_initial(branch_old, approvers=("security-a", "security-b"))
        branch_new_private, branch_new = _key(b"round126-branch-next", "key-126-branch-next", 2)
        claims = _rotation_claims(branch_old, branch_new, 1)
        branch.rotate(
            branch_new,
            old_signature=sign_key_rotation(claims, private_key=_key(b"round126-branch-old", "key-126-branch-old", 1)[0]),
            new_signature=sign_key_rotation(claims, private_key=branch_new_private),
            effective_anchor_revision=1,
            expected_revision=1,
            approvers=("security-a", "security-b"),
        )
        replica = SQLiteExternalTrustRegistry(self.root / "replica.sqlite")
        replica.install_snapshot(
            self._snapshot(), publisher_key_id="registry-publisher-v1",
            publisher_public_key=self.publisher_public, minimum_trust_revision=1)
        branch_snapshot = branch.export_snapshot(
            _WITNESS, publisher_key_id="registry-publisher-v1", signing_key=self.publisher)
        with self.assertRaisesRegex(TrustRegistrySnapshotRejected, "NON_PREFIX_HISTORY_FORK"):
            replica.install_snapshot(
                branch_snapshot, publisher_key_id="registry-publisher-v1",
                publisher_public_key=self.publisher_public, minimum_trust_revision=2)
        self.assertEqual(replica.revision(_WITNESS), 1)

    def test_snapshot_tampering_fails_signature_verification(self):
        self._register()
        snapshot = bytearray(self._snapshot())
        snapshot[-4] = ord("x") if snapshot[-4] != ord("x") else ord("y")
        replica = SQLiteExternalTrustRegistry(self.root / "replica.sqlite")
        with self.assertRaises(TrustRegistrySnapshotRejected):
            replica.install_snapshot(
                bytes(snapshot), publisher_key_id="registry-publisher-v1",
                publisher_public_key=self.publisher_public, minimum_trust_revision=1)
        self.assertEqual(replica.revision(_WITNESS), 0)

    def test_snapshot_import_preserves_rotation_state_and_key_history(self):
        self._register()
        _, _, new_key = self._rotate(self.registry, self.old_private, self.old_key)
        snapshot = self._snapshot()
        replica = SQLiteExternalTrustRegistry(self.root / "replica.sqlite")
        replica.install_snapshot(
            snapshot, publisher_key_id="registry-publisher-v1",
            publisher_public_key=self.publisher_public, minimum_trust_revision=2)
        self.assertEqual(replica.get_active(_WITNESS), new_key)
        self.assertEqual(replica.get_record(_WITNESS, self.old_key.key_id).status, "RETIRING")
        self.assertEqual(replica.audit_events(_WITNESS), self.registry.audit_events(_WITNESS))

    def test_replica_snapshot_must_be_anchor_synchronized_before_new_key_is_accepted(self):
        self._register()
        publisher_snapshot_1 = self._snapshot()
        replica = SQLiteExternalTrustRegistry(self.root / "replica.sqlite")
        replica.install_snapshot(
            publisher_snapshot_1, publisher_key_id="registry-publisher-v1",
            publisher_public_key=self.publisher_public, minimum_trust_revision=1)

        anchor_path = self.root / "anchor.sqlite"
        anchor = SQLiteExternalWitnessAnchor(anchor_path, replica)
        checkpoint = anchor.bootstrap(
            _WITNESS, _NAMESPACE, approvers=("security-a", "security-b"))
        _, new_private, new_key = self._rotate(
            self.registry, self.old_private, self.old_key)
        publisher_snapshot_2 = self._snapshot()
        replica.install_snapshot(
            publisher_snapshot_2, publisher_key_id="registry-publisher-v1",
            publisher_public_key=self.publisher_public, minimum_trust_revision=2)

        new_envelope = _prepared_envelope(new_private, new_key)
        with self.assertRaisesRegex(ExternalAnchorConflict, "synchronize first"):
            anchor.prepare(
                _WITNESS, _NAMESPACE, "transition-new-key", new_envelope,
                expected_anchor_revision=checkpoint.anchor_revision,
                expected_checkpoint_digest=checkpoint.checkpoint_digest,
            )
        synchronized = anchor.synchronize_trust(
            _WITNESS, _NAMESPACE,
            expected_anchor_revision=checkpoint.anchor_revision,
            expected_checkpoint_digest=checkpoint.checkpoint_digest,
            approvers=("security-a", "security-b"),
        )
        reopened_anchor = SQLiteExternalWitnessAnchor(anchor_path, replica)
        self.assertEqual(reopened_anchor.get_checkpoint(_WITNESS, _NAMESPACE), synchronized)
        pending = reopened_anchor.prepare(
            _WITNESS, _NAMESPACE, "transition-new-key", new_envelope,
            expected_anchor_revision=synchronized.anchor_revision,
            expected_checkpoint_digest=synchronized.checkpoint_digest,
        )
        self.assertEqual(pending.verified.signer_key_id, new_key.key_id)

    def test_retiring_key_revocation_advances_global_revision_without_expiring_active_signer(self):
        self._register()
        _, new_private, new_key = self._rotate(self.registry, self.old_private, self.old_key)
        checkpoint = None
        anchor = SQLiteExternalWitnessAnchor(self.root / "anchor.sqlite", self.registry)
        checkpoint = anchor.bootstrap(
            _WITNESS, _NAMESPACE, approvers=("security-a", "security-b"))
        # The rotation is effective at the next namespace anchor revision.
        checkpoint = anchor.synchronize_trust(
            _WITNESS, _NAMESPACE,
            expected_anchor_revision=checkpoint.anchor_revision,
            expected_checkpoint_digest=checkpoint.checkpoint_digest,
            approvers=("security-a", "security-b"),
        )
        self.assertEqual((checkpoint.trust_revision, checkpoint.key_id), (2, new_key.key_id))

        self.registry.revoke(
            _WITNESS, self.old_key.key_id, expected_revision=2,
            approvers=("security-a", "security-b"))
        active_record = self.registry.get_record(_WITNESS, new_key.key_id)
        self.assertEqual(active_record.status, "ACTIVE")
        envelope = _prepared_envelope(new_private, new_key)
        # An unsynchronized global trust-state change blocks new Anchor phases.
        with self.assertRaisesRegex(ExternalAnchorConflict, "synchronize first"):
            anchor.prepare(
                _WITNESS, _NAMESPACE, "after-retiring-revoke", envelope,
                expected_anchor_revision=checkpoint.anchor_revision,
                expected_checkpoint_digest=checkpoint.checkpoint_digest,
            )
        checkpoint = anchor.synchronize_trust(
            _WITNESS, _NAMESPACE,
            expected_anchor_revision=checkpoint.anchor_revision,
            expected_checkpoint_digest=checkpoint.checkpoint_digest,
            approvers=("security-a", "security-b"),
        )
        self.assertEqual((checkpoint.trust_revision, checkpoint.key_id), (3, new_key.key_id))
        pending = anchor.prepare(
            _WITNESS, _NAMESPACE, "after-retiring-revoke", envelope,
            expected_anchor_revision=checkpoint.anchor_revision,
            expected_checkpoint_digest=checkpoint.checkpoint_digest,
        )
        self.assertEqual(pending.verified.trust_revision, new_key.trust_revision)
        self.assertEqual(self.registry.revision(_WITNESS), checkpoint.trust_revision)


if __name__ == "__main__":
    unittest.main()
