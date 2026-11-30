from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.spare_parts_provider_grant_floor_witness_durable_client import (
    DurableWitnessClient,
    PinnedServiceTrust,
)
from scripts.spare_parts_provider_grant_floor_witness_request_journal import (
    SQLiteClientRequestJournal,
)
from scripts.spare_parts_provider_grant_floor_witness_service import (
    InMemoryMonotonicityWitnessService,
    WitnessIntegrityError,
    WitnessNotFound,
    WitnessUnavailable,
)

WITNESS = "witness-round110-client"
NAMESPACE = "/cnc/migration/isolated/round110-client/"
INITIAL_STATE = {
    "checkpoint_digest": "a" * 64,
    "pending_transition_id": None,
    "pending_attestation_digest": None,
    "pending_expected_checkpoint_digest": None,
}


class DurableWitnessClientTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "durable-client.sqlite3"
        self.service = InMemoryMonotonicityWitnessService(
            service_id="round110-service", service_epoch=11,
            key_id="round110-key", private_key=bytes.fromhex("44" * 32),
            trust_revision=3, policy_revision=5,
        )
        self.trust = PinnedServiceTrust(
            service_id="round110-service", service_epoch=11,
            key_id="round110-key", public_key=self.service.public_key,
            trust_revision=3, policy_revision=5,
        )
        self.journal = SQLiteClientRequestJournal(self.path)
        self.client = DurableWitnessClient(self.journal, self.service, trust=self.trust)

    def tearDown(self):
        self.journal.close()
        self.temp.cleanup()

    def _initialize(self, request_id="client-init-1"):
        return self.client.submit(
            request_id=request_id, operation="Initialize", witness_id=WITNESS,
            namespace_id=NAMESPACE, payload={"expected_absent": True, "state": INITIAL_STATE},
        )

    def test_persist_before_send_and_verify_receipt_end_to_end(self):
        item = self._initialize()
        self.assertEqual(item.state, "COMMITTED")
        self.assertIsNotNone(item.receipt_digest)
        self.assertEqual(self.service.get_head(WITNESS, NAMESPACE).sequence, 0)
        self.assertTrue(self.journal.verify_integrity(item.request_id))

    def test_commit_then_lost_response_recovers_after_journal_reopen(self):
        self.service.inject_failure_once("after_commit_response_lost")
        with self.assertRaises(WitnessUnavailable):
            self._initialize("lost-response-1")
        unknown = self.journal.get_request("lost-response-1")
        self.assertEqual(unknown.state, "OUTCOME_UNKNOWN")
        self.journal.close()
        self.journal = SQLiteClientRequestJournal(self.path)
        self.client = DurableWitnessClient(self.journal, self.service, trust=self.trust)
        recovered = self.client.recover_request("lost-response-1")
        self.assertEqual(recovered.state, "COMMITTED")
        self.assertEqual(self.service.get_head(WITNESS, NAMESPACE).sequence, 0)

    def test_precommit_failure_requires_get_request_proof_then_exact_same_id(self):
        self.service.inject_failure_once("before_commit")
        with self.assertRaises(WitnessUnavailable):
            self._initialize("precommit-1")
        self.assertEqual(self.journal.get_request("precommit-1").state, "OUTCOME_UNKNOWN")
        retried = self.client.recover_request("precommit-1")
        self.assertEqual(retried.state, "COMMITTED")
        self.assertEqual(self.service.get_request("precommit-1").request_id, "precommit-1")

    def test_service_outage_leaves_unknown_until_restart_recovery(self):
        self.service.set_unavailable(True)
        with self.assertRaises(WitnessUnavailable):
            self._initialize("offline-1")
        self.assertEqual(self.journal.get_request("offline-1").state, "OUTCOME_UNKNOWN")
        self.service.set_unavailable(False)
        self.journal.close()
        self.journal = SQLiteClientRequestJournal(self.path)
        self.client = DurableWitnessClient(self.journal, self.service, trust=self.trust)
        recovered = self.client.recover_all()
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0].state, "COMMITTED")

    def test_trust_epoch_mismatch_is_rejected_before_service_side_effect(self):
        item = self._initialize()
        self.assertEqual(item.state, "COMMITTED")
        wrong_trust = PinnedServiceTrust(
            service_id="round110-service", service_epoch=12,
            key_id="round110-key", public_key=self.service.public_key,
            trust_revision=3, policy_revision=5,
        )
        other_path = self.path.parent / "wrong-trust.sqlite3"
        other_journal = SQLiteClientRequestJournal(other_path)
        try:
            other_client = DurableWitnessClient(other_journal, self.service, trust=wrong_trust)
            payload = {
                "expected_sequence": 0,
                "expected_record_digest": self.service.get_head(WITNESS, NAMESPACE).record_digest,
                "next_state": {**INITIAL_STATE, "checkpoint_digest": "b" * 64},
            }
            with self.assertRaises(WitnessIntegrityError):
                other_client.submit(
                    request_id="wrong-trust-advance", operation="AdvanceCAS",
                    witness_id=WITNESS, namespace_id=NAMESPACE, payload=payload,
                )
            self.assertEqual(other_journal.get_request("wrong-trust-advance").state, "PENDING")
            self.assertEqual(self.service.get_head(WITNESS, NAMESPACE).sequence, 0)
        finally:
            other_journal.close()

    def test_epoch_rollover_does_not_treat_new_epoch_absence_as_old_noncommit(self):
        self.service.inject_failure_once("after_commit_response_lost")
        with self.assertRaises(WitnessUnavailable):
            self._initialize("epoch-rollover-lost-response")
        self.assertEqual(
            self.journal.get_request("epoch-rollover-lost-response").state,
            "OUTCOME_UNKNOWN",
        )
        # The old generation did commit. A newly instantiated volatile service
        # has no request cache; that absence cannot authorize replay in epoch 12.
        self.assertEqual(
            self.service.get_request("epoch-rollover-lost-response").request_id,
            "epoch-rollover-lost-response",
        )
        replacement = InMemoryMonotonicityWitnessService(
            service_id="round110-service", service_epoch=12,
            key_id="round110-key-v2", private_key=bytes.fromhex("77" * 32),
            trust_revision=4, policy_revision=5,
        )
        replacement_client = DurableWitnessClient(self.journal, replacement, trust=self.trust)
        with self.assertRaises(WitnessIntegrityError):
            replacement_client.recover_request("epoch-rollover-lost-response")
        self.assertEqual(
            self.journal.get_request("epoch-rollover-lost-response").state,
            "OUTCOME_UNKNOWN",
        )
        with self.assertRaises(WitnessNotFound):
            replacement.get_head(WITNESS, NAMESPACE)

    def test_advance_cas_uses_exact_persisted_payload(self):
        self._initialize()
        head = self.service.get_head(WITNESS, NAMESPACE)
        next_state = {**INITIAL_STATE, "checkpoint_digest": "c" * 64}
        advanced = self.client.submit(
            request_id="client-advance-1", operation="AdvanceCAS",
            witness_id=WITNESS, namespace_id=NAMESPACE,
            payload={
                "expected_sequence": head.sequence,
                "expected_record_digest": head.record_digest,
                "next_state": next_state,
            },
        )
        self.assertEqual(advanced.state, "COMMITTED")
        self.assertEqual(self.service.get_head(WITNESS, NAMESPACE).sequence, 1)


    def test_policy_revision_mismatch_keeps_committed_outcome_untrusted(self):
        payload = {
            "expected_absent": True,
            "state": {**INITIAL_STATE, "checkpoint_digest": "d" * 64},
        }
        wrong_trust = PinnedServiceTrust(
            service_id="round110-service", service_epoch=11,
            key_id="round110-key", public_key=self.service.public_key,
            trust_revision=3, policy_revision=6,
        )
        wrong_client = DurableWitnessClient(self.journal, self.service, trust=wrong_trust)
        with self.assertRaises(WitnessIntegrityError):
            wrong_client.submit(
                request_id="wrong-policy-1", operation="Initialize",
                witness_id=WITNESS, namespace_id=NAMESPACE, payload=payload,
            )
        self.assertEqual(self.journal.get_request("wrong-policy-1").state, "OUTCOME_UNKNOWN")
        recovered = self.client.recover_request("wrong-policy-1")
        self.assertEqual(recovered.state, "COMMITTED")

    def test_record_payload_tampering_after_commit_does_not_mark_journal_committed(self):
        class TamperingReadService(InMemoryMonotonicityWitnessService):
            def get_request(inner_self, request_id, **kwargs):
                result = super(TamperingReadService, inner_self).get_request(request_id, **kwargs)
                result.record.state["checkpoint_digest"] = "f" * 64
                return result

        service = TamperingReadService(
            service_id="round110-service", service_epoch=11,
            key_id="round110-key", private_key=bytes.fromhex("44" * 32),
            trust_revision=3, policy_revision=5,
        )
        journal = SQLiteClientRequestJournal(self.path.parent / "tamper-client.sqlite3")
        try:
            service.initialize(
                WITNESS, NAMESPACE, INITIAL_STATE,
                request_id="tampered-result-1", expected_absent=True,
            )
            journal.prepare_request(
                request_id="tampered-result-1", operation="Initialize",
                witness_id=WITNESS, namespace_id=NAMESPACE,
                payload={"expected_absent": True, "state": INITIAL_STATE},
            )
            journal.mark_outcome_unknown("tampered-result-1", reason="simulated lost response")
            client = DurableWitnessClient(journal, service, trust=self.trust)
            with self.assertRaises(WitnessIntegrityError):
                client.recover_request("tampered-result-1")
            self.assertEqual(journal.get_request("tampered-result-1").state, "OUTCOME_UNKNOWN")
        finally:
            journal.close()

    def test_two_clients_concurrently_recover_one_request_idempotently(self):
        import concurrent.futures
        self.journal.prepare_request(
            request_id="parallel-recovery-1", operation="Initialize",
            witness_id=WITNESS, namespace_id=NAMESPACE,
            payload={"expected_absent": True, "state": INITIAL_STATE},
        )
        second_journal = SQLiteClientRequestJournal(self.path)
        second_client = DurableWitnessClient(second_journal, self.service, trust=self.trust)
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(
                    lambda client: client.recover_request("parallel-recovery-1"),
                    (self.client, second_client),
                ))
            self.assertEqual([item.state for item in results], ["COMMITTED", "COMMITTED"])
            self.assertEqual(self.service.get_head(WITNESS, NAMESPACE).sequence, 0)
            self.assertTrue(self.journal.verify_integrity("parallel-recovery-1"))
        finally:
            second_journal.close()


    def test_trust_revision_mismatch_keeps_committed_service_result_unresolved(self):
        wrong_trust = PinnedServiceTrust(
            service_id="round110-service", service_epoch=11,
            key_id="round110-key", public_key=self.service.public_key,
            trust_revision=4, policy_revision=5,
        )
        other_path = self.path.parent / "wrong-revision.sqlite3"
        other_journal = SQLiteClientRequestJournal(other_path)
        try:
            client = DurableWitnessClient(other_journal, self.service, trust=wrong_trust)
            with self.assertRaises(WitnessIntegrityError):
                client.submit(
                    request_id="wrong-trust-revision", operation="Initialize",
                    witness_id=WITNESS, namespace_id=NAMESPACE,
                    payload={"expected_absent": True, "state": INITIAL_STATE},
                )
            self.assertEqual(other_journal.get_request("wrong-trust-revision").state, "OUTCOME_UNKNOWN")
            self.assertEqual(self.service.get_head(WITNESS, NAMESPACE).sequence, 0)
        finally:
            other_journal.close()

    def test_two_client_connections_recover_same_unknown_request_concurrently(self):
        import concurrent.futures
        item = self.journal.prepare_request(
            request_id="concurrent-recovery-1", operation="Initialize",
            witness_id=WITNESS, namespace_id=NAMESPACE,
            payload={"expected_absent": True, "state": INITIAL_STATE},
        )
        self.journal.mark_outcome_unknown(item.request_id, reason="client process stopped")
        second_journal = SQLiteClientRequestJournal(self.path)
        second_client = DurableWitnessClient(second_journal, self.service, trust=self.trust)
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(
                    lambda client: client.recover_request(item.request_id),
                    (self.client, second_client),
                ))
            self.assertTrue(all(result.state == "COMMITTED" for result in results))
            self.assertEqual(self.service.get_head(WITNESS, NAMESPACE).sequence, 0)
            self.assertEqual(self.journal.get_request(item.request_id).state, "COMMITTED")
            self.assertTrue(self.journal.verify_integrity(item.request_id))
        finally:
            second_journal.close()


    def test_signing_key_rotation_requires_new_pinned_key_id_and_public_key(self):
        rotated_service = InMemoryMonotonicityWitnessService(
            service_id="round110-service", service_epoch=11,
            key_id="round110-key-v2", private_key=bytes.fromhex("77" * 32),
            trust_revision=4, policy_revision=5,
        )
        rotated_path = self.path.parent / "rotated-key.sqlite3"
        rotated_journal = SQLiteClientRequestJournal(rotated_path)
        try:
            old_trust_client = DurableWitnessClient(rotated_journal, rotated_service, trust=self.trust)
            with self.assertRaises(WitnessIntegrityError):
                old_trust_client.submit(
                    request_id="rotated-key-request", operation="Initialize",
                    witness_id=WITNESS, namespace_id=NAMESPACE,
                    payload={"expected_absent": True, "state": INITIAL_STATE},
                )
            self.assertEqual(rotated_journal.get_request("rotated-key-request").state, "OUTCOME_UNKNOWN")
            new_trust = PinnedServiceTrust(
                service_id="round110-service", service_epoch=11,
                key_id="round110-key-v2", public_key=rotated_service.public_key,
                trust_revision=4, policy_revision=5,
            )
            new_trust_client = DurableWitnessClient(rotated_journal, rotated_service, trust=new_trust)
            recovered = new_trust_client.recover_request("rotated-key-request")
            self.assertEqual(recovered.state, "COMMITTED")
        finally:
            rotated_journal.close()


    def test_advance_commit_lost_response_recovers_after_client_restart(self):
        self._initialize("advance-recovery-init")
        head = self.service.get_head(WITNESS, NAMESPACE)
        payload = {
            "expected_sequence": head.sequence,
            "expected_record_digest": head.record_digest,
            "next_state": {**INITIAL_STATE, "checkpoint_digest": "e" * 64},
        }
        self.service.inject_failure_once("after_commit_response_lost")
        with self.assertRaises(WitnessUnavailable):
            self.client.submit(
                request_id="advance-lost-response", operation="AdvanceCAS",
                witness_id=WITNESS, namespace_id=NAMESPACE, payload=payload,
            )
        self.assertEqual(self.journal.get_request("advance-lost-response").state, "OUTCOME_UNKNOWN")
        self.journal.close()
        self.journal = SQLiteClientRequestJournal(self.path)
        self.client = DurableWitnessClient(self.journal, self.service, trust=self.trust)
        recovered = self.client.recover_request("advance-lost-response")
        self.assertEqual(recovered.state, "COMMITTED")
        self.assertEqual(self.service.get_head(WITNESS, NAMESPACE).sequence, 1)


if __name__ == "__main__":
    unittest.main()
