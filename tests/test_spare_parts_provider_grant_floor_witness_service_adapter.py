from __future__ import annotations

import tempfile

from scripts.spare_parts_provider_grant_floor_witness_external_anchor import ExternalAnchorCorruption
from scripts.spare_parts_provider_grant_floor_witness_monotonicity import MonotonicityGuardedAnchor
from scripts.spare_parts_provider_grant_floor_witness_service import (
    InMemoryMonotonicityWitnessService,
    WitnessUnavailable,
)
from scripts.spare_parts_provider_grant_floor_witness_request_journal import SQLiteClientRequestJournal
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

    def test_precommit_failure_retries_exact_original_request_and_completes(self):
        service, adapter = self._service_adapter()
        guarded = MonotonicityGuardedAnchor(self.anchor, adapter)
        service.inject_failure_once("before_commit")
        envelope = self.envelope()
        pending = guarded.prepare(
            _WITNESS, _NAMESPACE, "precommit-retry-transition", envelope,
            expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest,
        )
        self.assertEqual(pending.transition_id, "precommit-retry-transition")
        self.assertEqual(guarded.get_pending(_WITNESS, _NAMESPACE), pending)
        self.assertEqual(service.get_head(_WITNESS, _NAMESPACE).sequence, 1)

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


    def test_fresh_adapter_reconstructs_digest_mapping_from_service_head(self):
        service, adapter1 = self._service_adapter()
        adapter2 = MonotonicityWitnessServiceAdapter(
            service, trusted_public_key=service.public_key,
            expected_service_id="round109-test-service", expected_service_epoch=9,
            expected_key_id="round109-test-key",
        )
        initial = adapter1.read(_WITNESS, _NAMESPACE)
        envelope = self.envelope()
        pending = self.anchor.prepare(
            _WITNESS, _NAMESPACE, "fresh-adapter-transition", envelope,
            expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest,
        )
        checkpoint = self.anchor.get_checkpoint(_WITNESS, _NAMESPACE)
        advanced = adapter2.advance(initial.sequence, initial.record_digest, checkpoint, pending)
        self.assertEqual(advanced.sequence, 1)
        self.assertEqual(adapter1.read(_WITNESS, _NAMESPACE), advanced)

    def test_two_adapters_competing_on_same_head_have_one_cas_winner(self):
        from concurrent.futures import ThreadPoolExecutor
        import threading
        from scripts.spare_parts_provider_grant_floor_witness_service import WitnessConflict

        service, adapter1 = self._service_adapter()
        adapter2 = MonotonicityWitnessServiceAdapter(
            service, trusted_public_key=service.public_key,
            expected_service_id="round109-test-service", expected_service_epoch=9,
            expected_key_id="round109-test-key",
        )
        first = adapter1.read(_WITNESS, _NAMESPACE)
        envelope = self.envelope()
        pending = self.anchor.prepare(
            _WITNESS, _NAMESPACE, "multi-adapter-race", envelope,
            expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest,
        )
        checkpoint = self.anchor.get_checkpoint(_WITNESS, _NAMESPACE)
        barrier = threading.Barrier(2)

        def attempt(adapter):
            barrier.wait()
            try:
                return adapter.advance(first.sequence, first.record_digest, checkpoint, pending)
            except WitnessConflict:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, (adapter1, adapter2)))
        winners = [result for result in results if result is not None]
        self.assertEqual(len(winners), 1)
        self.assertEqual(service.get_head(_WITNESS, _NAMESPACE).sequence, 1)
        self.assertEqual(adapter1.read(_WITNESS, _NAMESPACE).sequence, 1)


    def test_adapter_reuses_unresolved_request_id_after_temporary_service_outage(self):
        service = InMemoryMonotonicityWitnessService(
            service_id="round109-test-service", service_epoch=9,
            key_id="round109-test-key", private_key=bytes.fromhex("33" * 32),
            trust_revision=2, policy_revision=4,
        )
        request_ids = iter(("adapter-init-stable", "adapter-advance-stable", "should-not-be-used"))
        adapter = MonotonicityWitnessServiceAdapter(
            service, trusted_public_key=service.public_key,
            expected_service_id="round109-test-service", expected_service_epoch=9,
            expected_key_id="round109-test-key", request_id_factory=lambda: next(request_ids),
        )
        adapter.initialize(self.cp, None)
        initial = adapter.read(_WITNESS, _NAMESPACE)
        envelope = self.envelope()
        pending = self.anchor.prepare(
            _WITNESS, _NAMESPACE, "retry-after-outage", envelope,
            expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest,
        )
        checkpoint = self.anchor.get_checkpoint(_WITNESS, _NAMESPACE)
        service.set_unavailable(True)
        with self.assertRaises(WitnessUnavailable):
            adapter.advance(initial.sequence, initial.record_digest, checkpoint, pending)
        service.set_unavailable(False)
        advanced = adapter.advance(initial.sequence, initial.record_digest, checkpoint, pending)
        self.assertEqual(advanced.sequence, 1)
        self.assertEqual(service.get_request("adapter-advance-stable").record.record_digest,
                         service.get_head(_WITNESS, _NAMESPACE).record_digest)
        self.assertEqual(next(request_ids), "should-not-be-used")


    def test_adapter_journal_reopens_and_getrequest_recovers_same_request_id(self):
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/adapter-journal.sqlite3"
            service = InMemoryMonotonicityWitnessService(
                service_id="round110-adapter-service", service_epoch=10,
                key_id="round110-adapter-key", private_key=bytes.fromhex("55" * 32),
                trust_revision=3, policy_revision=6,
            )
            journal = SQLiteClientRequestJournal(path)
            ids = iter(("durable-adapter-init", "must-not-be-consumed"))
            adapter = MonotonicityWitnessServiceAdapter(
                service, trusted_public_key=service.public_key,
                expected_service_id="round110-adapter-service", expected_service_epoch=10,
                expected_key_id="round110-adapter-key",
                request_id_factory=lambda: next(ids), request_journal=journal,
            )
            service.inject_failure_once("after_commit_response_lost")
            initial = adapter.initialize(self.cp, None)
            self.assertEqual(initial.sequence, 0)
            self.assertEqual(journal.get_request("durable-adapter-init").state, "COMMITTED")
            journal.close()

            journal = SQLiteClientRequestJournal(path)
            adapter_after_restart = MonotonicityWitnessServiceAdapter(
                service, trusted_public_key=service.public_key,
                expected_service_id="round110-adapter-service", expected_service_epoch=10,
                expected_key_id="round110-adapter-key",
                request_id_factory=lambda: (_ for _ in ()).throw(AssertionError("new ID must not be allocated")),
                request_journal=journal,
            )
            recovered = adapter_after_restart.initialize(self.cp, None)
            self.assertEqual(recovered, initial)
            self.assertEqual(service.get_request("durable-adapter-init").record.sequence, 0)
            self.assertEqual(journal.get_request("durable-adapter-init").state, "COMMITTED")
            journal.close()


    def test_adapter_journal_reopens_and_recovers_advance_after_commit_response_loss(self):
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/adapter-advance-journal.sqlite3"
            service = InMemoryMonotonicityWitnessService(
                service_id="round110-adapter-advance-service", service_epoch=10,
                key_id="round110-adapter-advance-key", private_key=bytes.fromhex("66" * 32),
                trust_revision=3, policy_revision=6,
            )
            journal = SQLiteClientRequestJournal(path)
            ids = iter(("advance-journal-init", "advance-journal-request", "must-not-be-consumed"))
            adapter = MonotonicityWitnessServiceAdapter(
                service, trusted_public_key=service.public_key,
                expected_service_id="round110-adapter-advance-service", expected_service_epoch=10,
                expected_key_id="round110-adapter-advance-key",
                request_id_factory=lambda: next(ids), request_journal=journal,
            )
            initial = adapter.initialize(self.cp, None)
            envelope = self.envelope()
            pending = self.anchor.prepare(
                _WITNESS, _NAMESPACE, "journal-advance-transition", envelope,
                expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest,
            )
            checkpoint = self.anchor.get_checkpoint(_WITNESS, _NAMESPACE)
            service.inject_failure_once("after_commit_response_lost")
            advanced = adapter.advance(initial.sequence, initial.record_digest, checkpoint, pending)
            self.assertEqual(advanced.sequence, 1)
            self.assertEqual(journal.get_request("advance-journal-request").state, "COMMITTED")
            journal.close()

            journal = SQLiteClientRequestJournal(path)
            adapter_after_restart = MonotonicityWitnessServiceAdapter(
                service, trusted_public_key=service.public_key,
                expected_service_id="round110-adapter-advance-service", expected_service_epoch=10,
                expected_key_id="round110-adapter-advance-key",
                request_id_factory=lambda: (_ for _ in ()).throw(AssertionError("new ID must not be allocated")),
                request_journal=journal,
            )
            recovered = adapter_after_restart.advance(
                initial.sequence, initial.record_digest, checkpoint, pending,
            )
            self.assertEqual(recovered, advanced)
            self.assertEqual(service.get_request("advance-journal-request").record.sequence, 1)
            self.assertEqual(journal.get_request("advance-journal-request").state, "COMMITTED")
            journal.close()


if __name__ == "__main__":
    import unittest
    unittest.main()
