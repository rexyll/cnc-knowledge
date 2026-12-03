import copy
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_lifecycle import (
    SQLiteStatusProofNonceLedger,
    StatusAuthorityKeyLifecyclePin,
    StatusAuthorityPinSet,
    StatusAuthorityPinSetCheckpoint,
    StatusAuthorityPinSetJournal,
    StatusAuthorityPinSetTrustAnchor,
    StatusLifecycleError,
    _ZERO,
    build_pinset_update_envelope,
    verify_pinset_update,
    verify_status_authority_pinset_history_export,
)


def _raw_public(key):
    return key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )


class StatusAuthorityLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.update_key = Ed25519PrivateKey.generate()
        self.old_status_key = Ed25519PrivateKey.generate()
        self.new_status_key = Ed25519PrivateKey.generate()
        self.anchor = StatusAuthorityPinSetTrustAnchor(
            provider_id="provider-1",
            provider_account_id="account-1",
            authority_id="authority-1",
            update_signer_id="pinset-update-key",
            update_signer_public_key=_raw_public(self.update_key),
        )
        self.old_pin = StatusAuthorityKeyLifecyclePin(
            provider_id="provider-1",
            provider_account_id="account-1",
            authority_id="authority-1",
            key_id="status-key-v1",
            key_version="versions/1",
            key_epoch=1,
            algorithm="Ed25519",
            public_key=_raw_public(self.old_status_key),
            valid_from_utc="2026-01-01T00:00:00Z",
        )
        self.genesis = StatusAuthorityPinSet(
            provider_id="provider-1",
            provider_account_id="account-1",
            authority_id="authority-1",
            sequence=0,
            previous_digest=_ZERO,
            active_key_id="status-key-v1",
            keys=(self.old_pin,),
        )

    def tearDown(self):
        self.temporary.cleanup()

    def rotated(self):
        overlap = StatusAuthorityKeyLifecyclePin(
            provider_id="provider-1",
            provider_account_id="account-1",
            authority_id="authority-1",
            key_id="status-key-v1",
            key_version="versions/1",
            key_epoch=1,
            algorithm="Ed25519",
            public_key=_raw_public(self.old_status_key),
            state="OVERLAP",
            valid_from_utc="2026-01-01T00:00:00Z",
            signing_not_after_utc="2026-12-03T05:10:00Z",
            verification_not_after_utc="2026-12-03T06:00:00Z",
        )
        new = StatusAuthorityKeyLifecyclePin(
            provider_id="provider-1",
            provider_account_id="account-1",
            authority_id="authority-1",
            key_id="status-key-v2",
            key_version="versions/2",
            key_epoch=2,
            algorithm="Ed25519",
            public_key=_raw_public(self.new_status_key),
            valid_from_utc="2026-12-03T05:10:00Z",
        )
        return StatusAuthorityPinSet(
            provider_id="provider-1",
            provider_account_id="account-1",
            authority_id="authority-1",
            sequence=1,
            previous_digest=self.genesis.digest,
            active_key_id="status-key-v2",
            keys=(overlap, new),
        )

    def test_pinset_rotation_is_signed_chained_and_monotonic(self):
        proposed = self.rotated()
        envelope = build_pinset_update_envelope(proposed, self.update_key)
        verify_pinset_update(
            previous=self.genesis,
            proposed=proposed,
            envelope=envelope,
            trust_anchor=self.anchor,
        )
        old = proposed.authorize_key(
            key_id="status-key-v1",
            key_version="versions/1",
            key_epoch=1,
            proof_issued_at_utc="2026-12-03T05:09:00Z",
            trusted_now_utc="2026-12-03T05:30:00Z",
        )
        self.assertEqual(old.state, "OVERLAP")
        current = proposed.authorize_key(
            key_id="status-key-v2",
            key_version="versions/2",
            key_epoch=2,
            proof_issued_at_utc="2026-12-03T05:11:00Z",
            trusted_now_utc="2026-12-03T05:30:00Z",
        )
        self.assertEqual(current.state, "ACTIVE")

    def test_bad_update_signature_is_rejected(self):
        proposed = self.rotated()
        envelope = build_pinset_update_envelope(
            proposed, Ed25519PrivateKey.generate()
        )
        with self.assertRaisesRegex(
            StatusLifecycleError, "PINSET_UPDATE_SIGNATURE_INVALID"
        ):
            verify_pinset_update(
                previous=self.genesis,
                proposed=proposed,
                envelope=envelope,
                trust_anchor=self.anchor,
            )

    def test_wrong_predecessor_or_sequence_is_rejected(self):
        proposed = self.rotated()
        wrong = StatusAuthorityPinSet(
            provider_id="provider-1",
            provider_account_id="account-1",
            authority_id="authority-1",
            sequence=3,
            previous_digest=self.genesis.digest,
            active_key_id="status-key-v2",
            keys=proposed.keys,
        )
        envelope = build_pinset_update_envelope(wrong, self.update_key)
        with self.assertRaisesRegex(
            StatusLifecycleError, "PINSET_SEQUENCE_OR_PREDECESSOR_MISMATCH"
        ):
            verify_pinset_update(
                previous=self.genesis,
                proposed=wrong,
                envelope=envelope,
                trust_anchor=self.anchor,
            )

    def test_key_epoch_cannot_roll_back(self):
        proposed = self.rotated()
        with self.assertRaisesRegex(
            StatusLifecycleError, "PINSET_KEY_ID_EPOCH_OR_MATERIAL_REUSED"
        ):
            reused_epoch = StatusAuthorityKeyLifecyclePin(
                provider_id="provider-1",
                provider_account_id="account-1",
                authority_id="authority-1",
                key_id="status-key-v2",
                key_version="versions/2",
                key_epoch=1,
                algorithm="Ed25519",
                public_key=_raw_public(self.new_status_key),
            )
            StatusAuthorityPinSet(
                provider_id="provider-1",
                provider_account_id="account-1",
                authority_id="authority-1",
                sequence=1,
                previous_digest=self.genesis.digest,
                active_key_id="status-key-v2",
                keys=(proposed.keys[0], reused_epoch),
            )

    def test_suspended_and_revoked_keys_fail_closed(self):
        for state, revoked_at in (
            ("SUSPENDED", None),
            ("REVOKED", "2026-12-03T05:00:00Z"),
        ):
            pin = StatusAuthorityKeyLifecyclePin(
                provider_id="provider-1",
                provider_account_id="account-1",
                authority_id="authority-1",
                key_id="old-status-key",
                key_version="versions/1",
                key_epoch=1,
                algorithm="Ed25519",
                public_key=_raw_public(self.old_status_key),
                state=state,
                revoked_at_utc=revoked_at,
            )
            with self.assertRaisesRegex(
                StatusLifecycleError, f"STATUS_KEY_{state}_FAIL_CLOSED"
            ):
                pin.authorize_verification(
                    proof_issued_at_utc="2026-12-03T04:00:00Z",
                    trusted_now_utc="2026-12-03T05:01:00Z",
                )

    def test_overlap_proof_after_signing_deadline_is_rejected(self):
        old = self.rotated().keys[0]
        with self.assertRaisesRegex(
            StatusLifecycleError, "STATUS_KEY_PROOF_AFTER_SIGNING_WINDOW"
        ):
            old.authorize_verification(
                proof_issued_at_utc="2026-12-03T05:11:00Z",
                trusted_now_utc="2026-12-03T05:30:00Z",
            )

    def test_overlap_verification_window_covers_maximum_proof_validity(self):
        with self.assertRaisesRegex(
            StatusLifecycleError,
            "OVERLAP_VERIFICATION_WINDOW_SHORTER_THAN_MAX_PROOF_VALIDITY",
        ):
            StatusAuthorityKeyLifecyclePin(
                provider_id="provider-1",
                provider_account_id="account-1",
                authority_id="authority-1",
                key_id="short-overlap-key",
                key_version="versions/1",
                key_epoch=1,
                algorithm="Ed25519",
                public_key=_raw_public(self.old_status_key),
                state="OVERLAP",
                valid_from_utc="2026-01-01T00:00:00Z",
                signing_not_after_utc="2026-12-03T05:10:00Z",
                verification_not_after_utc="2026-12-03T05:12:00Z",
                max_validity_seconds=300,
            )

    def test_overlap_expiry_is_enforced(self):
        old = self.rotated().keys[0]
        with self.assertRaisesRegex(
            StatusLifecycleError, "STATUS_KEY_OVERLAP_EXPIRED"
        ):
            old.authorize_verification(
                proof_issued_at_utc="2026-12-03T05:09:00Z",
                trusted_now_utc="2026-12-03T06:00:00Z",
            )

    def test_reactivation_of_retired_key_is_rejected(self):
        proposed = self.rotated()
        new_overlap = StatusAuthorityKeyLifecyclePin(
            provider_id="provider-1",
            provider_account_id="account-1",
            authority_id="authority-1",
            key_id="status-key-v2",
            key_version="versions/2",
            key_epoch=2,
            algorithm="Ed25519",
            public_key=_raw_public(self.new_status_key),
            state="OVERLAP",
            valid_from_utc="2026-12-03T05:10:00Z",
            signing_not_after_utc="2026-12-03T05:20:00Z",
            verification_not_after_utc="2026-12-03T06:00:00Z",
        )
        candidate = StatusAuthorityPinSet(
            provider_id="provider-1",
            provider_account_id="account-1",
            authority_id="authority-1",
            sequence=2,
            previous_digest=proposed.digest,
            active_key_id="status-key-v1",
            keys=(self.old_pin, new_overlap),
        )
        with self.assertRaisesRegex(
            StatusLifecycleError, "PINSET_KEY_STATE_ROLLBACK_FORBIDDEN"
        ):
            candidate.validate_evolution_from(proposed)

    def test_pinset_journal_requires_and_checks_external_checkpoint(self):
        path = self.directory / "pinsets.sqlite3"
        genesis_checkpoint = StatusAuthorityPinSetCheckpoint(
            0, self.genesis.digest
        )
        journal = StatusAuthorityPinSetJournal(
            path,
            trust_anchor=self.anchor,
            genesis_pinset=self.genesis,
            checkpoint=genesis_checkpoint,
        )
        proposed = self.rotated()
        envelope = build_pinset_update_envelope(proposed, self.update_key)
        checkpoint = journal.append_update(proposed, envelope)
        reopened = StatusAuthorityPinSetJournal(
            path,
            trust_anchor=self.anchor,
            genesis_pinset=self.genesis,
            checkpoint=checkpoint,
        )
        self.assertEqual(reopened.current.digest, proposed.digest)
        exported = reopened.export_history(checkpoint)
        self.assertEqual(exported["head_sequence"], 1)
        self.assertEqual(exported["head_digest"], proposed.digest)
        self.assertEqual(len(exported["updates"]), 1)
        self.assertEqual(exported["updates"][0]["signature_base64"], envelope["signature_base64"])
        with self.assertRaisesRegex(
            StatusLifecycleError, "PINSET_EXTERNAL_CHECKPOINT_MISMATCH"
        ):
            StatusAuthorityPinSetJournal(
                path,
                trust_anchor=self.anchor,
                genesis_pinset=self.genesis,
                checkpoint=genesis_checkpoint,
            )

    def test_export_history_is_complete_and_reverifies_signed_update_chain(self):
        path = self.directory / "pinset-export-source.sqlite3"
        genesis_checkpoint = StatusAuthorityPinSetCheckpoint(0, self.genesis.digest)
        journal = StatusAuthorityPinSetJournal(
            path,
            trust_anchor=self.anchor,
            genesis_pinset=self.genesis,
            checkpoint=genesis_checkpoint,
        )
        proposed = self.rotated()
        envelope = build_pinset_update_envelope(proposed, self.update_key)
        final_checkpoint = journal.append_update(proposed, envelope)
        exported = journal.export_history(final_checkpoint)
        genesis, updates = verify_status_authority_pinset_history_export(
            exported, trust_anchor=self.anchor
        )
        self.assertEqual(genesis.digest, self.genesis.digest)
        self.assertEqual(len(updates), 1)
        self.assertEqual(updates[0][0].digest, final_checkpoint.digest)
        self.assertEqual(exported["head_sequence"], 1)
        self.assertEqual(exported["head_digest"], final_checkpoint.digest)

    def test_exported_pinset_history_tampering_is_rejected(self):
        path = self.directory / "pinset-export-tamper.sqlite3"
        genesis_checkpoint = StatusAuthorityPinSetCheckpoint(0, self.genesis.digest)
        journal = StatusAuthorityPinSetJournal(
            path,
            trust_anchor=self.anchor,
            genesis_pinset=self.genesis,
            checkpoint=genesis_checkpoint,
        )
        proposed = self.rotated()
        envelope = build_pinset_update_envelope(proposed, self.update_key)
        final_checkpoint = journal.append_update(proposed, envelope)
        exported = journal.export_history(final_checkpoint)
        tampered = copy.deepcopy(exported)
        tampered["updates"][0]["signature_base64"] = "A" * 88
        with self.assertRaises(StatusLifecycleError):
            verify_status_authority_pinset_history_export(
                tampered, trust_anchor=self.anchor
            )

    def test_restore_history_rebuilds_chain_and_checks_external_head(self):
        source = self.directory / "pinset-restore-source.sqlite3"
        genesis_checkpoint = StatusAuthorityPinSetCheckpoint(0, self.genesis.digest)
        journal = StatusAuthorityPinSetJournal(
            source,
            trust_anchor=self.anchor,
            genesis_pinset=self.genesis,
            checkpoint=genesis_checkpoint,
        )
        proposed = self.rotated()
        envelope = build_pinset_update_envelope(proposed, self.update_key)
        final_checkpoint = journal.append_update(proposed, envelope)
        exported = journal.export_history(final_checkpoint)
        restored = StatusAuthorityPinSetJournal.restore_history(
            self.directory / "pinset-restore-target.sqlite3",
            trust_anchor=self.anchor,
            exported=exported,
            external_checkpoint=final_checkpoint,
        )
        reopened = StatusAuthorityPinSetJournal(
            restored.path,
            trust_anchor=self.anchor,
            genesis_pinset=self.genesis,
            checkpoint=final_checkpoint,
        )
        self.assertEqual(reopened.current.digest, final_checkpoint.digest)
        self.assertEqual(reopened.current.sequence, final_checkpoint.sequence)

    def test_restore_history_rejects_checkpoint_mismatch_before_creating_target(self):
        source = self.directory / "pinset-restore-bad-checkpoint-source.sqlite3"
        genesis_checkpoint = StatusAuthorityPinSetCheckpoint(0, self.genesis.digest)
        journal = StatusAuthorityPinSetJournal(
            source,
            trust_anchor=self.anchor,
            genesis_pinset=self.genesis,
            checkpoint=genesis_checkpoint,
        )
        proposed = self.rotated()
        envelope = build_pinset_update_envelope(proposed, self.update_key)
        final_checkpoint = journal.append_update(proposed, envelope)
        exported = journal.export_history(final_checkpoint)
        target = self.directory / "pinset-restore-checkpoint-mismatch.sqlite3"
        with self.assertRaisesRegex(
            StatusLifecycleError, "PINSET_RESTORE_EXTERNAL_CHECKPOINT_MISMATCH"
        ):
            StatusAuthorityPinSetJournal.restore_history(
                target,
                trust_anchor=self.anchor,
                exported=exported,
                external_checkpoint=genesis_checkpoint,
            )
        self.assertFalse(target.exists())

    def test_restore_history_refuses_nonempty_target(self):
        source = self.directory / "pinset-restore-nonempty-source.sqlite3"
        genesis_checkpoint = StatusAuthorityPinSetCheckpoint(0, self.genesis.digest)
        journal = StatusAuthorityPinSetJournal(
            source,
            trust_anchor=self.anchor,
            genesis_pinset=self.genesis,
            checkpoint=genesis_checkpoint,
        )
        exported = journal.export_history(genesis_checkpoint)
        target = self.directory / "pinset-restore-nonempty-target.sqlite3"
        target.write_text("preserve existing recovery evidence", encoding="utf-8")
        with self.assertRaisesRegex(
            StatusLifecycleError, "PINSET_RESTORE_TARGET_NOT_EMPTY"
        ):
            StatusAuthorityPinSetJournal.restore_history(
                target,
                trust_anchor=self.anchor,
                exported=exported,
                external_checkpoint=genesis_checkpoint,
            )
        self.assertEqual(
            target.read_text(encoding="utf-8"),
            "preserve existing recovery evidence",
        )

    def test_missing_history_cannot_satisfy_advanced_checkpoint(self):
        checkpoint = StatusAuthorityPinSetCheckpoint(1, "a" * 64)
        with self.assertRaisesRegex(
            StatusLifecycleError,
            "PINSET_HISTORY_MISSING_BEHIND_EXTERNAL_CHECKPOINT",
        ):
            StatusAuthorityPinSetJournal(
                self.directory / "missing.sqlite3",
                trust_anchor=self.anchor,
                genesis_pinset=self.genesis,
                checkpoint=checkpoint,
            )

    def test_nonce_ledger_rejects_duplicate_nonce_across_instances(self):
        path = self.directory / "shared-nonce.sqlite3"
        one = SQLiteStatusProofNonceLedger(path)
        two = SQLiteStatusProofNonceLedger(path)
        nonce = "1" * 64
        one.reserve(
            nonce=nonce,
            request_id="request-1",
            operation_id="operation-1",
            node_id="node-a",
            occurred_at_utc="2026-12-03T05:00:00Z",
        )
        with self.assertRaisesRegex(
            StatusLifecycleError, "NONCE_OR_REQUEST_ID_REPLAY"
        ):
            two.reserve(
                nonce=nonce,
                request_id="request-2",
                operation_id="operation-2",
                node_id="node-b",
                occurred_at_utc="2026-12-03T05:00:01Z",
            )

    def test_nonce_ledger_state_machine_and_proof_digest(self):
        ledger = SQLiteStatusProofNonceLedger(
            self.directory / "nonce-state.sqlite3"
        )
        nonce = "2" * 64
        ledger.reserve(
            nonce=nonce,
            request_id="request-2",
            operation_id="operation-2",
            node_id="node-a",
            occurred_at_utc="2026-12-03T05:00:00Z",
        )
        self.assertEqual(ledger.state(nonce), "RESERVED")
        ledger.mark_dispatched(
            nonce, occurred_at_utc="2026-12-03T05:00:01Z"
        )
        ledger.record_verified(
            nonce,
            proof_digest="3" * 64,
            occurred_at_utc="2026-12-03T05:00:02Z",
        )
        self.assertEqual(ledger.state(nonce), "VERIFIED")
        self.assertEqual(len(ledger.events(nonce)), 3)
        with self.assertRaisesRegex(
            StatusLifecycleError, "NONCE_STATE_TRANSITION_FORBIDDEN"
        ):
            ledger.mark_dispatched(
                nonce, occurred_at_utc="2026-12-03T05:00:03Z"
            )

    def test_nonce_timeout_remains_dispatched_and_is_not_reclaimed(self):
        ledger = SQLiteStatusProofNonceLedger(
            self.directory / "nonce-timeout.sqlite3"
        )
        nonce = "4" * 64
        ledger.reserve(
            nonce=nonce,
            request_id="request-4",
            operation_id="operation-4",
            node_id="node-a",
            occurred_at_utc="2026-12-03T05:00:00Z",
        )
        ledger.mark_dispatched(
            nonce, occurred_at_utc="2026-12-03T05:00:01Z"
        )
        with self.assertRaisesRegex(
            StatusLifecycleError, "NONCE_OR_REQUEST_ID_REPLAY"
        ):
            ledger.reserve(
                nonce=nonce,
                request_id="request-5",
                operation_id="operation-4",
                node_id="node-b",
                occurred_at_utc="2026-12-03T05:10:00Z",
            )
        self.assertEqual(ledger.state(nonce), "DISPATCHED")

    def test_nonce_request_id_cannot_be_reused_for_another_nonce(self):
        ledger = SQLiteStatusProofNonceLedger(
            self.directory / "nonce-request-id.sqlite3"
        )
        ledger.reserve(
            nonce="5" * 64,
            request_id="same-request",
            operation_id="operation-5",
            node_id="node-a",
            occurred_at_utc="2026-12-03T05:00:00Z",
        )
        with self.assertRaisesRegex(
            StatusLifecycleError, "NONCE_OR_REQUEST_ID_REPLAY"
        ):
            ledger.reserve(
                nonce="6" * 64,
                request_id="same-request",
                operation_id="operation-6",
                node_id="node-b",
                occurred_at_utc="2026-12-03T05:00:01Z",
            )

    def test_nonce_ledger_refuses_noncanonical_values_and_memory_db(self):
        with self.assertRaisesRegex(
            StatusLifecycleError, "NONCE_LEDGER_FILE_DATABASE_REQUIRED"
        ):
            SQLiteStatusProofNonceLedger(":memory:")
        ledger = SQLiteStatusProofNonceLedger(
            self.directory / "nonce-invalid.sqlite3"
        )
        with self.assertRaisesRegex(
            StatusLifecycleError, "REQUEST_NONCE_INVALID"
        ):
            ledger.reserve(
                nonce="ABC",
                request_id="request-x",
                operation_id="operation-x",
                node_id="node-x",
                occurred_at_utc="2026-12-03T05:00:00Z",
            )

    def test_concurrent_nonce_reservation_has_one_winner(self):
        path = self.directory / "nonce-concurrent.sqlite3"
        ledgers = [
            SQLiteStatusProofNonceLedger(path),
            SQLiteStatusProofNonceLedger(path),
        ]
        nonce = "7" * 64

        def reserve(index):
            try:
                ledgers[index].reserve(
                    nonce=nonce,
                    request_id=f"request-{index}",
                    operation_id="operation-7",
                    node_id=f"node-{index}",
                    occurred_at_utc="2026-12-03T05:00:00Z",
                )
                return "OK"
            except StatusLifecycleError:
                return "REJECTED"

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(reserve, (0, 1)))
        self.assertEqual(outcomes.count("OK"), 1)
        self.assertEqual(outcomes.count("REJECTED"), 1)
        self.assertEqual(ledgers[0].state(nonce), "RESERVED")


if __name__ == "__main__":
    unittest.main()
