from __future__ import annotations

from scripts.spare_parts_provider_grant_floor_witness_external_anchor import ExternalAnchorCorruption
from scripts.spare_parts_provider_grant_floor_witness_monotonicity import MonotonicityGuardedAnchor
from scripts.spare_parts_provider_grant_floor_witness_service import (
    InMemoryMonotonicityWitnessService,
    WitnessNotFound,
    WitnessUnavailable,
)
from scripts.spare_parts_provider_grant_floor_witness_service_adapter import MonotonicityWitnessServiceAdapter
from tests.test_spare_parts_provider_grant_floor_witness_external_anchor_sqlite import (
    SQLiteExternalWitnessAnchorTests,
    _NAMESPACE,
    _WITNESS,
)


class MonotonicityWitnessServiceAdapterTests(SQLiteExternalWitnessAnchorTests):
    def _service_adapter(self):
        service = InMemoryMonotonicityWitnessService(
            service_id="round109-test-service", service_epoch=9,
            key_id="round109-test-key", private_key=bytes.fromhex("33" * 32),
            trust_revision=2, policy_revision=4,
        )
        adapter = MonotonicityWitnessServiceAdapter(
            service, trusted_public_key=service.public_key,
            expected_service_id="round109-test-service", expected_service_epoch=9,
            expected_key_id="round109-test-key",
        )
        adapter.initialize(self.cp, None)
        return service, adapter

    def test_adapter_implements_round107_initialize_read_advance_shape(self):
        service, adapter = self._service_adapter()
        initial = adapter.read(_WITNESS, _NAMESPACE)
        self.assertEqual(initial.sequence, 0)
        envelope = self.envelope()
        pending = self.anchor.prepare(
            _WITNESS, _NAMESPACE, "adapter-transition", envelope,
            expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest,
        )
        checkpoint = self.anchor.get_checkpoint(_WITNESS, _NAMESPACE)
        advanced = adapter.advance(initial.sequence, initial.record_digest, checkpoint, pending)
        self.assertEqual(advanced.sequence, 1)
        self.assertEqual(advanced.pending_transition_id, "adapter-transition")
        self.assertEqual(service.get_head(_WITNESS, _NAMESPACE).sequence, 1)

    def test_guarded_anchor_completes_prepare_and_commit_through_service_adapter(self):
        service, adapter = self._service_adapter()
        guarded = MonotonicityGuardedAnchor(self.anchor, adapter)
        envelope = self.envelope()
        guarded.prepare(
            _WITNESS, _NAMESPACE, "guarded-service-transition", envelope,
            expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest,
        )
        self.assertEqual(guarded.get_pending(_WITNESS, _NAMESPACE).transition_id, "guarded-service-transition")
        guarded.commit(_WITNESS, _NAMESPACE, "guarded-service-transition", envelope)
        self.assertIsNone(guarded.get_pending(_WITNESS, _NAMESPACE))
        self.assertEqual(service.get_head(_WITNESS, _NAMESPACE).sequence, 2)

    def test_adapter_recovers_committed_unknown_outcome_using_original_request_id(self):
        service, adapter = self._service_adapter()
        guarded = MonotonicityGuardedAnchor(self.anchor, adapter)
        service.inject_failure_once("after_commit_response_lost")
        envelope = self.envelope()
        pending = guarded.prepare(
            _WITNESS, _NAMESPACE, "lost-response-transition", envelope,
            expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest,
        )
        self.assertEqual(pending.transition_id, "lost-response-transition")
        self.assertEqual(guarded.get_pending(_WITNESS, _NAMESPACE), pending)
        self.assertEqual(service.get_head(_WITNESS, _NAMESPACE).sequence, 1)

    def test_precommit_service_failure_leaves_guarded_anchor_fail_closed(self):
        service, adapter = self._service_adapter()
        guarded = MonotonicityGuardedAnchor(self.anchor, adapter)
        service.inject_failure_once("before_commit")
        envelope = self.envelope()
        with self.assertRaises(WitnessNotFound):
            guarded.prepare(
                _WITNESS, _NAMESPACE, "precommit-failure-transition", envelope,
                expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest,
            )
        with self.assertRaises(ExternalAnchorCorruption):
            guarded.get_checkpoint(_WITNESS, _NAMESPACE)
        self.assertEqual(service.get_head(_WITNESS, _NAMESPACE).sequence, 0)

    def test_service_unavailable_during_unknown_result_recovery_fails_closed(self):
        service, adapter = self._service_adapter()
        guarded = MonotonicityGuardedAnchor(self.anchor, adapter)
        service.inject_failure_once("after_commit_response_lost")
        service.set_unavailable(True)
        envelope = self.envelope()
        with self.assertRaises(WitnessUnavailable):
            guarded.prepare(
                _WITNESS, _NAMESPACE, "unknown-unavailable-transition", envelope,
                expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest,
            )


if __name__ == "__main__":
    import unittest
    unittest.main()
