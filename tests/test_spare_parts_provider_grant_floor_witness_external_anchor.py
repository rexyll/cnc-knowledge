from __future__ import annotations
import hashlib
import threading
import unittest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.spare_parts_provider_grant_floor_witness_attestation import CLAIMS_FORMAT, WitnessAttestationTrustKey, sign_witness_attestation
from scripts.spare_parts_provider_grant_floor_witness_external_anchor import (
    ExternalAnchorConflict, ExternalAnchorCorruption, ExternalAnchorError, ExternalTrustRegistryError,
    InMemoryExternalTrustRegistry, InMemoryExternalWitnessAnchor, sign_key_rotation,
    _rotation_claims,
)

_WITNESS = "witness-round105"
_NAMESPACE = "/cnc/migration/isolated/round105-anchor/"
_ZERO = "0" * 64


def _key(seed: bytes, key_id: str, revision: int):
    private = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(seed).digest())
    public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return private, WitnessAttestationTrustKey(_WITNESS, key_id, public, hashlib.sha256(public).hexdigest(), revision)


def _claims(phase: str, revision: int, *, previous_sequence=0, previous_root=_ZERO,
            next_sequence=1, next_root="1" * 64, intent="intent-105"):
    head = {
        "PREPARED": (previous_sequence, previous_root, intent),
        "COMMITTED": (next_sequence, next_root, intent),
        "ABORTED": (previous_sequence, previous_root, None),
        "FINALIZED": (next_sequence, next_root, None),
    }[phase]
    return {
        "format": CLAIMS_FORMAT, "witness_id": _WITNESS, "namespace_id": _NAMESPACE,
        "intent_id": intent, "intent_sha256": "a" * 64, "phase": phase,
        "previous_sequence": previous_sequence, "previous_root_sha256": previous_root,
        "next_sequence": next_sequence, "next_root_sha256": next_root,
        "operation_id": "operation-105", "command_digest_sha256": "b" * 64,
        "event_sha256": "c" * 64, "witness_revision": revision,
        "head_sequence": head[0], "head_root_sha256": head[1], "pending_intent_id": head[2],
    }


class ExternalAnchorReferenceTests(unittest.TestCase):
    def setUp(self):
        self.old_private, self.old_key = _key(b"round105-old", "key-105a", 1)
        self.registry = InMemoryExternalTrustRegistry()
        self.registry.register_initial(self.old_key, approvers=("security-a", "security-b"))
        self.anchor = InMemoryExternalWitnessAnchor(self.registry)
        self.cp = self.anchor.bootstrap(_WITNESS, _NAMESPACE, approvers=("security-a", "security-b"))

    def envelope(self, phase="PREPARED", revision=1, *, private=None, key=None, **kwargs):
        return sign_witness_attestation(_claims(phase, revision, **kwargs),
                                        key_id=(key or self.old_key).key_id,
                                        private_key=private or self.old_private)

    def anchor_one(self, envelope, transition_id="t1", cp=None):
        cp = cp or self.anchor.get_checkpoint(_WITNESS, _NAMESPACE)
        self.anchor.prepare(_WITNESS, _NAMESPACE, transition_id, envelope,
                            expected_anchor_revision=cp.anchor_revision,
                            expected_checkpoint_digest=cp.checkpoint_digest)
        return self.anchor.commit(_WITNESS, _NAMESPACE, transition_id, envelope)

    def test_bootstrap_is_explicit_and_anchor_starts_at_empty_head(self):
        self.assertEqual((self.cp.anchor_revision, self.cp.witness_revision, self.cp.head_sequence), (0, 0, 0))
        self.assertEqual(self.cp.head_root_sha256, _ZERO)
        with self.assertRaises(ExternalAnchorConflict):
            self.anchor.bootstrap(_WITNESS, _NAMESPACE, approvers=("a", "b"))

    def test_prepare_commit_advances_checkpoint_and_exact_commit_replay_is_idempotent(self):
        envelope = self.envelope()
        pending = self.anchor.prepare(_WITNESS, _NAMESPACE, "t1", envelope,
            expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest)
        self.assertEqual(pending, self.anchor.get_pending(_WITNESS, _NAMESPACE))
        cp = self.anchor.commit(_WITNESS, _NAMESPACE, "t1", envelope)
        self.assertEqual((cp.anchor_revision, cp.witness_revision, cp.pending_intent_id), (1, 1, "intent-105"))
        self.assertEqual(cp.previous_checkpoint_digest, self.cp.checkpoint_digest)
        self.assertEqual(self.anchor.commit(_WITNESS, _NAMESPACE, "t1", envelope), cp)

    def test_exact_pending_replay_is_idempotent_but_competing_transition_is_blocked(self):
        e = self.envelope()
        args = (_WITNESS, _NAMESPACE, "t1", e)
        kwargs = {"expected_anchor_revision": 0, "expected_checkpoint_digest": self.cp.checkpoint_digest}
        self.assertEqual(self.anchor.prepare(*args, **kwargs), self.anchor.prepare(*args, **kwargs))
        with self.assertRaises(ExternalAnchorConflict):
            self.anchor.prepare(_WITNESS, _NAMESPACE, "t2", e, **kwargs)

    def test_stale_checkpoint_cas_is_rejected(self):
        with self.assertRaises(ExternalAnchorConflict):
            self.anchor.prepare(_WITNESS, _NAMESPACE, "t1", self.envelope(),
                expected_anchor_revision=1, expected_checkpoint_digest=self.cp.checkpoint_digest)

    def test_commit_requires_exact_envelope_and_transition_id(self):
        e = self.envelope()
        self.anchor.prepare(_WITNESS, _NAMESPACE, "t1", e, expected_anchor_revision=0,
                            expected_checkpoint_digest=self.cp.checkpoint_digest)
        with self.assertRaises(ExternalAnchorCorruption):
            self.anchor.commit(_WITNESS, _NAMESPACE, "t1", self.envelope(intent="different"))
        with self.assertRaises(ExternalAnchorConflict):
            self.anchor.commit(_WITNESS, _NAMESPACE, "wrong-id", e)

    def test_old_whole_database_snapshot_is_detected(self):
        cp = self.anchor_one(self.envelope())
        with self.assertRaises(ExternalAnchorCorruption):
            self.anchor.assert_witness_matches(_WITNESS, _NAMESPACE, witness_revision=0,
                head_sequence=0, head_root_sha256=_ZERO, last_attestation_digest=_ZERO, pending_intent_id=None)
        self.assertEqual(cp.witness_revision, 1)

    def test_ahead_or_forked_witness_state_is_rejected(self):
        self.anchor_one(self.envelope())
        with self.assertRaises(ExternalAnchorCorruption):
            self.anchor.assert_witness_matches(_WITNESS, _NAMESPACE, witness_revision=2,
                head_sequence=0, head_root_sha256=_ZERO, last_attestation_digest="d"*64, pending_intent_id="intent-105")
        with self.assertRaises(ExternalAnchorCorruption):
            self.anchor.assert_witness_matches(_WITNESS, _NAMESPACE, witness_revision=1,
                head_sequence=0, head_root_sha256="e"*64, last_attestation_digest="f"*64, pending_intent_id="intent-105")

    def test_pending_transition_recovers_after_lost_commit_response(self):
        e = self.envelope()
        self.anchor.prepare(_WITNESS, _NAMESPACE, "t1", e, expected_anchor_revision=0,
                            expected_checkpoint_digest=self.cp.checkpoint_digest)
        committed = self.anchor.commit(_WITNESS, _NAMESPACE, "t1", e)
        self.assertEqual(self.anchor.commit(_WITNESS, _NAMESPACE, "t1", e), committed)
        self.assertIsNone(self.anchor.get_pending(_WITNESS, _NAMESPACE))

    def test_transition_id_cannot_be_reused_with_different_attestation(self):
        self.anchor_one(self.envelope(), "reused")
        cp = self.anchor.get_checkpoint(_WITNESS, _NAMESPACE)
        with self.assertRaises(ExternalAnchorConflict):
            self.anchor.prepare(_WITNESS, _NAMESPACE, "reused", self.envelope(intent="other"),
                expected_anchor_revision=cp.anchor_revision, expected_checkpoint_digest=cp.checkpoint_digest)

    def test_concurrent_cas_has_exactly_one_winner(self):
        e, barrier, outcomes, lock = self.envelope(), threading.Barrier(2), [], threading.Lock()
        def contender(tid):
            barrier.wait()
            try:
                result = self.anchor.prepare(_WITNESS, _NAMESPACE, tid, e,
                    expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest)
                item = ("ok", result.transition_id)
            except ExternalAnchorConflict:
                item = ("conflict", tid)
            with lock: outcomes.append(item)
        threads = [threading.Thread(target=contender, args=(f"t{i}",)) for i in range(2)]
        for t in threads: t.start()
        for t in threads: t.join()
        self.assertEqual(sum(x[0] == "ok" for x in outcomes), 1)
        self.assertEqual(sum(x[0] == "conflict" for x in outcomes), 1)


    def test_phase_lifecycle_requires_prepared_then_commit_then_finalize(self):
        prepared = self.envelope("PREPARED", 1)
        cp1 = self.anchor_one(prepared, "prep")
        finalized_too_early = self.envelope("FINALIZED", 2)
        with self.assertRaises(ExternalAnchorConflict):
            self.anchor.prepare(_WITNESS, _NAMESPACE, "finalize-early", finalized_too_early,
                expected_anchor_revision=cp1.anchor_revision,
                expected_checkpoint_digest=cp1.checkpoint_digest)
        committed = self.envelope("COMMITTED", 2)
        cp2 = self.anchor_one(committed, "commit")
        self.assertEqual((cp2.head_sequence, cp2.pending_intent_id), (1, "intent-105"))
        finalized = self.envelope("FINALIZED", 3)
        cp3 = self.anchor_one(finalized, "finalize")
        self.assertEqual((cp3.witness_revision, cp3.head_sequence, cp3.pending_intent_id), (3, 1, None))
        self.assertEqual(cp3.last_phase, "FINALIZED")

    def test_abort_is_terminal_and_preserves_previous_head(self):
        cp1 = self.anchor_one(self.envelope("PREPARED", 1), "prep")
        aborted = self.envelope("ABORTED", 2)
        cp2 = self.anchor_one(aborted, "abort", cp1)
        self.assertEqual((cp2.head_sequence, cp2.head_root_sha256), (0, _ZERO))
        self.assertIsNone(cp2.pending_intent_id)
        self.assertEqual(cp2.last_phase, "ABORTED")
        with self.assertRaises(ExternalAnchorConflict):
            self.anchor.prepare(_WITNESS, _NAMESPACE, "late-finalize", self.envelope("FINALIZED", 3),
                expected_anchor_revision=cp2.anchor_revision,
                expected_checkpoint_digest=cp2.checkpoint_digest)

    def test_initial_registration_requires_distinct_approvers_and_expected_revision(self):
        registry = InMemoryExternalTrustRegistry()
        with self.assertRaises(ExternalAnchorError):
            registry.register_initial(self.old_key, approvers=("same", "same"))
        with self.assertRaises(ExternalAnchorConflict):
            registry.register_initial(self.old_key, approvers=("a", "b"), expected_revision=1)

    def test_rotation_requires_dual_signatures_and_distinct_approvers(self):
        new_private, new_key = _key(b"round105-new", "key-105b", 2)
        claims = _rotation_claims(self.old_key, new_key, 1)
        old_sig, new_sig = sign_key_rotation(claims, private_key=self.old_private), sign_key_rotation(claims, private_key=new_private)
        with self.assertRaises(ExternalTrustRegistryError):
            self.registry.rotate(new_key, old_signature=old_sig, new_signature=b"bad",
                effective_anchor_revision=1, expected_revision=1, approvers=("a", "b"))
        with self.assertRaises(ExternalAnchorError):
            self.registry.rotate(new_key, old_signature=old_sig, new_signature=new_sig,
                effective_anchor_revision=1, expected_revision=1, approvers=("a", "a"))
        self.assertEqual(self.registry.rotate(new_key, old_signature=old_sig, new_signature=new_sig,
            effective_anchor_revision=1, expected_revision=1, approvers=("a", "b")), 2)
        self.assertEqual(self.registry.get_record(_WITNESS, self.old_key.key_id).status, "RETIRING")
        self.assertEqual(self.registry.get_active(_WITNESS), new_key)
        with self.assertRaises(ExternalTrustRegistryError):
            self.registry.verify_new_attestation(self.envelope(), expected_witness_id=_WITNESS,
                                                 expected_namespace=_NAMESPACE)

    def test_anchor_requires_trust_revision_sync_after_rotation(self):
        new_private, new_key = _key(b"round105-next", "key-105c", 2)
        claims = _rotation_claims(self.old_key, new_key, 1)
        self.registry.rotate(new_key, old_signature=sign_key_rotation(claims, private_key=self.old_private),
            new_signature=sign_key_rotation(claims, private_key=new_private), effective_anchor_revision=1,
            expected_revision=1, approvers=("a", "b"))
        new_envelope = self.envelope(private=new_private, key=new_key)
        with self.assertRaises(ExternalAnchorConflict):
            self.anchor.prepare(_WITNESS, _NAMESPACE, "t1", new_envelope,
                expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest)
        updated = self.anchor.synchronize_trust(_WITNESS, _NAMESPACE, expected_anchor_revision=0,
            expected_checkpoint_digest=self.cp.checkpoint_digest, approvers=("a", "b"))
        self.assertEqual((updated.anchor_revision, updated.trust_revision), (1, 2))
        pending = self.anchor.prepare(_WITNESS, _NAMESPACE, "t1", new_envelope,
            expected_anchor_revision=1, expected_checkpoint_digest=updated.checkpoint_digest)
        self.assertEqual(pending.verified.signer_key_id, new_key.key_id)

    def test_revoked_key_cannot_sign_new_attestations_and_revision_is_monotonic(self):
        self.assertEqual(self.registry.revoke(_WITNESS, self.old_key.key_id,
            expected_revision=1, approvers=("a", "b")), 2)
        with self.assertRaises(ExternalTrustRegistryError):
            self.registry.verify_new_attestation(self.envelope(), expected_witness_id=_WITNESS,
                                                 expected_namespace=_NAMESPACE)
        with self.assertRaises(ExternalAnchorConflict):
            self.registry.revoke(_WITNESS, self.old_key.key_id, expected_revision=1, approvers=("a", "b"))
        self.assertEqual(self.registry.revision(_WITNESS), 2)


if __name__ == "__main__":
    unittest.main()
