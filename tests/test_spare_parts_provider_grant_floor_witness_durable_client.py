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

    def test_trust_epoch_mismatch_fails_closed_without_committing_journal(self):
        item = self._initialize()
        self.assertEqual(item.state, "COMMITTED")
        # A later request is signed under the service's current identity, but the
        # client is intentionally pinned to the wrong epoch.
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
            self.assertEqual(other_journal.get_request("wrong-trust-advance").state, "OUTCOME_UNKNOWN")
            self.assertEqual(self.service.get_head(WITNESS, NAMESPACE).sequence, 1)
        finally:
            other_journal.close()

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


if __name__ == "__main__":
    unittest.main()
