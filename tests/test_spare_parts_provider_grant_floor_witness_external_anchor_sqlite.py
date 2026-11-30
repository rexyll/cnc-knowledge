from __future__ import annotations
import hashlib
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.spare_parts_provider_grant_floor_witness_attestation import CLAIMS_FORMAT, WitnessAttestationTrustKey, sign_witness_attestation
from scripts.spare_parts_provider_grant_floor_witness_external_anchor import InMemoryExternalTrustRegistry, ExternalAnchorError
from scripts.spare_parts_provider_grant_floor_witness_external_anchor_sqlite import SQLiteExternalWitnessAnchor

_WITNESS = "witness-round106"
_NAMESPACE = "/cnc/migration/isolated/round106-anchor/"
_ZERO = "0" * 64


class SQLiteExternalWitnessAnchorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "anchor.sqlite3"
        self.private = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(b"round106-key").digest())
        public = self.private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        key = WitnessAttestationTrustKey(_WITNESS, "key-106", public, hashlib.sha256(public).hexdigest(), 1)
        self.registry = InMemoryExternalTrustRegistry()
        self.registry.register_initial(key, approvers=("security-a", "security-b"))
        self.anchor = SQLiteExternalWitnessAnchor(self.path, self.registry)
        self.cp = self.anchor.bootstrap(_WITNESS, _NAMESPACE, approvers=("security-a", "security-b"))

    def tearDown(self):
        self.temp.cleanup()

    def envelope(self, phase="PREPARED", revision=1):
        intent = "intent-106"
        previous_sequence, previous_root = 0, _ZERO
        next_sequence, next_root = 1, "1" * 64
        if phase == "PREPARED":
            head_sequence, head_root, pending = previous_sequence, previous_root, intent
        elif phase == "COMMITTED":
            head_sequence, head_root, pending = next_sequence, next_root, intent
        elif phase == "FINALIZED":
            head_sequence, head_root, pending = next_sequence, next_root, None
        else:
            head_sequence, head_root, pending = previous_sequence, previous_root, None
        claims = {
            "format": CLAIMS_FORMAT, "witness_id": _WITNESS, "namespace_id": _NAMESPACE,
            "intent_id": intent, "intent_sha256": "a" * 64, "phase": phase,
            "previous_sequence": previous_sequence, "previous_root_sha256": previous_root,
            "next_sequence": next_sequence, "next_root_sha256": next_root,
            "operation_id": "operation-106", "command_digest_sha256": "b" * 64,
            "event_sha256": "c" * 64, "witness_revision": revision,
            "head_sequence": head_sequence, "head_root_sha256": head_root, "pending_intent_id": pending,
        }
        return sign_witness_attestation(claims, key_id="key-106", private_key=self.private)

    def test_checkpoint_survives_adapter_reopen(self):
        self.anchor = SQLiteExternalWitnessAnchor(self.path, self.registry)
        observed = self.anchor.get_checkpoint(_WITNESS, _NAMESPACE)
        self.assertEqual(observed, self.cp)

    def test_pending_transition_survives_reopen_and_can_commit(self):
        envelope = self.envelope()
        self.anchor.prepare(_WITNESS, _NAMESPACE, "transition-1", envelope,
                            expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest)
        reopened = SQLiteExternalWitnessAnchor(self.path, self.registry)
        pending = reopened.get_pending(_WITNESS, _NAMESPACE)
        self.assertIsNotNone(pending)
        self.assertEqual(pending.attestation_digest, self.anchor.get_pending(_WITNESS, _NAMESPACE).attestation_digest)
        committed = reopened.commit(_WITNESS, _NAMESPACE, "transition-1", envelope)
        reopened_again = SQLiteExternalWitnessAnchor(self.path, self.registry)
        self.assertEqual(reopened_again.get_checkpoint(_WITNESS, _NAMESPACE), committed)
        self.assertIsNone(reopened_again.get_pending(_WITNESS, _NAMESPACE))

    def test_exact_commit_replay_after_restart_is_idempotent(self):
        envelope = self.envelope()
        self.anchor.prepare(_WITNESS, _NAMESPACE, "transition-1", envelope,
                            expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest)
        committed = self.anchor.commit(_WITNESS, _NAMESPACE, "transition-1", envelope)
        reopened = SQLiteExternalWitnessAnchor(self.path, self.registry)
        self.assertEqual(reopened.commit(_WITNESS, _NAMESPACE, "transition-1", envelope), committed)

    def test_checkpoint_payload_tampering_fails_closed(self):
        import sqlite3
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE anchor_checkpoints SET payload = replace(payload, 'head_sequence', 'head_seqXnce')")
        reopened = SQLiteExternalWitnessAnchor(self.path, self.registry)
        with self.assertRaises((ExternalAnchorError, TypeError, ValueError)):
            reopened.get_checkpoint(_WITNESS, _NAMESPACE)


    def test_sqlite_backup_restore_preserves_pending_transition(self):
        import sqlite3
        envelope = self.envelope()
        self.anchor.prepare(_WITNESS, _NAMESPACE, "transition-backup", envelope,
                            expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest)
        backup_path = Path(self.temp.name) / "anchor-backup.sqlite3"
        with sqlite3.connect(self.path) as source, sqlite3.connect(backup_path) as target:
            source.backup(target)
        restored = SQLiteExternalWitnessAnchor(backup_path, self.registry)
        pending = restored.get_pending(_WITNESS, _NAMESPACE)
        self.assertIsNotNone(pending)
        committed = restored.commit(_WITNESS, _NAMESPACE, "transition-backup", envelope)
        self.assertEqual(committed.witness_revision, 1)

    def test_two_adapter_instances_serialize_exact_prepare_replay(self):
        import concurrent.futures
        envelope = self.envelope()
        second = SQLiteExternalWitnessAnchor(self.path, self.registry)
        def prepare(adapter):
            return adapter.prepare(_WITNESS, _NAMESPACE, "transition-race", envelope,
                                   expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(prepare, (self.anchor, second)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(self.anchor.get_pending(_WITNESS, _NAMESPACE).transition_id, "transition-race")

if __name__ == "__main__":
    unittest.main()
