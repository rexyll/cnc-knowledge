from __future__ import annotations

import base64
import json
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import rfc8785

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_reference import Commit, digest
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_sqlite import SQLiteClientRequestJournal, SQLiteExternalMonotonicRoot, SQLiteRootContinuityAnchor
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_audit_checkpoint import (
    AuditCheckpointError, Ed25519AuditCheckpointSigner, InMemoryIndependentAuditCheckpointStore,
    capture_local_audit_snapshot, compare_local_audit_snapshot, verify_audit_checkpoint,
)


class AuditCheckpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = SQLiteExternalMonotonicRoot(base/"root.db", "root-A")
        self.cont = SQLiteRootContinuityAnchor(base/"continuity.db", "continuity-A")
        self.journal = SQLiteClientRequestJournal(base/"journal.db")
        self.signer = Ed25519AuditCheckpointSigner("audit-signer-A", 1, "key-A", Ed25519PrivateKey.from_private_bytes(bytes(range(1,33))))
        self.trust = self.signer.trust()
        self.store = InMemoryIndependentAuditCheckpointStore(self.trust)

    def tearDown(self):
        self.tmp.cleanup()

    def snapshot(self):
        return capture_local_audit_snapshot(self.root, self.cont, self.journal)

    def checkpoint(self, sequence=1, previous="0"*64):
        return self.signer.sign(self.snapshot(), checkpoint_sequence=sequence, previous_checkpoint_digest=previous)

    def test_sign_and_offline_verify(self):
        verified = verify_audit_checkpoint(self.checkpoint(), self.trust)
        self.assertEqual(verified.claims["checkpoint_sequence"], 1)

    def test_export_import_preserves_exact_envelope(self):
        raw = self.checkpoint()
        self.assertEqual(verify_audit_checkpoint(bytes(raw), self.trust).envelope, raw)

    def test_signature_tamper_fails_closed(self):
        parsed = json.loads(self.checkpoint())
        parsed["claims"]["audit_position"] = 4
        with self.assertRaisesRegex(AuditCheckpointError, "CHECKPOINT_SIGNATURE_INVALID"):
            verify_audit_checkpoint(rfc8785.dumps(parsed), self.trust)

    def test_wrong_signer_pin_rejected(self):
        wrong = Ed25519AuditCheckpointSigner("other", 1, "key-A", Ed25519PrivateKey.from_private_bytes(bytes(range(2,34)))).trust()
        with self.assertRaisesRegex(AuditCheckpointError, "SIGNER_TRUST_PIN_MISMATCH"):
            verify_audit_checkpoint(self.checkpoint(), wrong)

    def test_revoked_key_rejected(self):
        revoked = Ed25519AuditCheckpointSigner("audit-signer-A", 1, "key-A", Ed25519PrivateKey.from_private_bytes(bytes(range(1,33)))).trust(("key-A",))
        with self.assertRaisesRegex(AuditCheckpointError, "SIGNING_KEY_REVOKED"):
            verify_audit_checkpoint(self.checkpoint(), revoked)

    def test_monotonic_store_cas_and_chain(self):
        first = self.store.append(self.checkpoint(), expected_sequence=0)
        second = self.signer.sign(self.snapshot(), checkpoint_sequence=2, previous_checkpoint_digest=first.checkpoint_digest)
        self.store.append(second, expected_sequence=1)
        with self.assertRaisesRegex(AuditCheckpointError, "CHECKPOINT_CAS_CONFLICT"):
            self.store.append(second, expected_sequence=0)

    def test_store_detects_imported_old_checkpoint(self):
        first = self.store.append(self.checkpoint(), expected_sequence=0)
        second = self.signer.sign(self.snapshot(), checkpoint_sequence=2, previous_checkpoint_digest=first.checkpoint_digest)
        self.store.append(second, expected_sequence=1)
        with self.assertRaisesRegex(AuditCheckpointError, "CHECKPOINT_STORE_ROLLBACK"):
            self.store.verify_import_against_head(first.envelope)

    def test_audit_rollback_detected(self):
        self.journal.append_recovery_audit("req-1", "RECOVERY", {})
        raw = self.checkpoint()
        cp = verify_audit_checkpoint(raw, self.trust)
        local = self.snapshot()
        local["audit_position"] = 0
        local["audit_head_digest"] = "0"*64
        with self.assertRaisesRegex(AuditCheckpointError, "AUDIT_CHECKPOINT_ROLLBACK"):
            compare_local_audit_snapshot(local, cp)

    def test_audit_head_rewrite_detected(self):
        raw = self.checkpoint()
        cp = verify_audit_checkpoint(raw, self.trust)
        local = self.snapshot()
        local["audit_head_digest"] = "f"*64
        with self.assertRaisesRegex(AuditCheckpointError, "AUDIT_HEAD_REWRITE"):
            compare_local_audit_snapshot(local, cp)

    def test_root_rollback_detected(self):
        rd = self.journal.prepare("root-req", {"root": 1})
        c = Commit(1, 1, "root-req", rd, "a"*64, "b"*64, "0"*64, 1)
        self.root.append_cas(c, expected_sequence=0, expected_record_digest="0"*64, expected_epoch=1)
        self.cont.append(c)
        raw = self.checkpoint()
        cp = verify_audit_checkpoint(raw, self.trust)
        local = self.snapshot()
        local["root_position"] = 0
        local["root_record_digest"] = "0"*64
        with self.assertRaisesRegex(AuditCheckpointError, "ROOT_CHECKPOINT_ROLLBACK"):
            compare_local_audit_snapshot(local, cp)

    def test_local_ahead_is_not_misclassified_as_rollback(self):
        raw = self.checkpoint()
        cp = verify_audit_checkpoint(raw, self.trust)
        self.journal.append_recovery_audit("req-1", "RECOVERY", {})
        self.assertEqual(compare_local_audit_snapshot(self.snapshot(), cp)["status"], "LOCAL_AHEAD_OF_CHECKPOINT")

    def test_root_continuity_snapshot_is_consistent(self):
        snap = self.snapshot()
        self.assertEqual(snap["root_position"], 0)
        self.assertEqual(snap["continuity_position"], 0)

    def test_checkpoint_epoch_pin(self):
        raw = self.checkpoint()
        next_epoch = Ed25519AuditCheckpointSigner("audit-signer-A", 2, "key-A", Ed25519PrivateKey.from_private_bytes(bytes(range(1,33)))).trust()
        with self.assertRaisesRegex(AuditCheckpointError, "SIGNER_TRUST_PIN_MISMATCH"):
            verify_audit_checkpoint(raw, next_epoch)


if __name__ == "__main__":
    unittest.main()
