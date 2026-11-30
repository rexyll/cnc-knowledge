from __future__ import annotations

import threading
import unittest
from concurrent.futures import ThreadPoolExecutor

from scripts.spare_parts_provider_grant_floor_witness_service import (
    InMemoryMonotonicityWitnessService,
    WitnessConflict,
    WitnessIntegrityError,
    WitnessNotFound,
    WitnessServiceError,
    WitnessUnavailable,
    verify_service_receipt,
)

WITNESS = "witness-round109"
NS_A = "/cnc/migration/isolated/round109-a/"
NS_B = "/cnc/migration/isolated/round109-b/"


def anchor_state(checkpoint="a" * 64, pending=None):
    values = {"checkpoint_digest": checkpoint, "pending_transition_id": None,
              "pending_attestation_digest": None, "pending_expected_checkpoint_digest": None}
    if pending is not None:
        values.update({"pending_transition_id": pending[0], "pending_attestation_digest": pending[1],
                       "pending_expected_checkpoint_digest": pending[2]})
    return values


class MonotonicityWitnessServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = InMemoryMonotonicityWitnessService(
            service_id="test-service", service_epoch=7, key_id="test-key",
            private_key=bytes.fromhex("11" * 32), trust_revision=3, policy_revision=5,
        )

    def initialize(self, namespace: str = NS_A, request_id: str = "init-1"):
        return self.service.initialize(
            WITNESS, namespace, anchor_state(),
            request_id=request_id, expected_absent=True,
        )

    def advance(self, head, *, namespace: str = NS_A, request_id: str = "advance-1", state=None):
        return self.service.advance_cas(
            WITNESS, namespace, expected_sequence=head.sequence,
            expected_record_digest=head.record_digest,
            next_state=state or anchor_state("b" * 64, ("t-1", "c" * 64, "a" * 64)),
            request_id=request_id,
        )

    def test_initialize_requires_explicit_absence_and_is_idempotent(self):
        with self.assertRaises(WitnessServiceError):
            self.service.initialize(WITNESS, NS_A, anchor_state(), request_id="bad", expected_absent=False)
        first = self.initialize()
        replay = self.initialize()
        self.assertEqual(first, replay)
        self.assertEqual(first.record.sequence, 0)
        self.assertEqual(first.record.previous_record_digest, "0" * 64)
        with self.assertRaises(WitnessConflict):
            self.initialize(request_id="different-request")

    def test_same_request_id_with_different_payload_is_rejected_without_write(self):
        first = self.initialize()
        before = self.service.get_head(WITNESS, NS_A)
        with self.assertRaisesRegex(WitnessConflict, "IDEMPOTENCY_KEY_REUSE"):
            self.service.initialize(WITNESS, NS_A, anchor_state("f" * 64), request_id="init-1")
        self.assertEqual(self.service.get_head(WITNESS, NS_A), before)
        self.assertEqual(self.service.get_request("init-1"), first)

    def test_cas_requires_sequence_and_record_digest(self):
        first = self.initialize()
        with self.assertRaisesRegex(WitnessConflict, "expected head mismatch"):
            self.service.advance_cas(
                WITNESS, NS_A, expected_sequence=first.record.sequence,
                expected_record_digest="f" * 64, next_state=anchor_state("b" * 64), request_id="stale",
            )
        second = self.advance(first.record)
        self.assertEqual(second.record.sequence, 1)
        self.assertEqual(second.record.previous_record_digest, first.record.record_digest)
        with self.assertRaises(WitnessConflict):
            self.advance(first.record, request_id="stale-sequence")

    def test_lost_response_is_recovered_by_original_request_id(self):
        first = self.initialize()
        self.service.inject_failure_once("after_commit_response_lost")
        with self.assertRaisesRegex(WitnessUnavailable, "OUTCOME_UNKNOWN"):
            self.advance(first.record, request_id="uncertain")
        committed = self.service.get_request("uncertain")
        self.assertEqual(committed.record.sequence, 1)
        replay = self.advance(first.record, request_id="uncertain")
        self.assertEqual(replay, committed)
        self.assertEqual(self.service.get_head(WITNESS, NS_A), committed.record)

    def test_precommit_failure_does_not_advance_and_exact_retry_succeeds(self):
        first = self.initialize()
        self.service.inject_failure_once("before_commit")
        with self.assertRaisesRegex(WitnessUnavailable, "before commit"):
            self.advance(first.record, request_id="retry-exact")
        self.assertEqual(self.service.get_head(WITNESS, NS_A), first.record)
        with self.assertRaises(WitnessNotFound):
            self.service.get_request("retry-exact")
        retried = self.advance(first.record, request_id="retry-exact")
        self.assertEqual(retried.record.sequence, 1)

    def test_service_unavailable_never_serves_stale_head_or_request(self):
        first = self.initialize()
        self.service.set_unavailable(True)
        with self.assertRaises(WitnessUnavailable):
            self.service.get_head(WITNESS, NS_A)
        with self.assertRaises(WitnessUnavailable):
            self.service.get_request(first.request_id)
        self.service.set_unavailable(False)
        self.assertEqual(self.service.get_head(WITNESS, NS_A), first.record)

    def test_receipt_requires_pinned_key_and_exact_request_context(self):
        result = self.initialize()
        claims = verify_service_receipt(
            result.receipt, trusted_public_key=self.service.public_key,
            expected_service_id="test-service", expected_service_epoch=7, expected_key_id="test-key",
            expected_request_id=result.request_id, expected_request_digest=result.request_digest,
        )
        self.assertEqual(claims["sequence"], 0)
        with self.assertRaises(WitnessIntegrityError):
            verify_service_receipt(
                result.receipt, trusted_public_key=bytes.fromhex("22" * 32),
                expected_service_id="test-service", expected_service_epoch=7, expected_key_id="test-key",
                expected_request_id=result.request_id, expected_request_digest=result.request_digest,
            )
        with self.assertRaises(WitnessIntegrityError):
            verify_service_receipt(
                result.receipt, trusted_public_key=self.service.public_key,
                expected_service_id="other-service", expected_service_epoch=7, expected_key_id="test-key",
                expected_request_id=result.request_id, expected_request_digest=result.request_digest,
            )

    def test_receipt_claim_tampering_is_rejected(self):
        result = self.initialize()
        claims = dict(result.receipt.claims)
        claims["sequence"] = 99
        tampered = type(result.receipt)(claims, result.receipt.key_id, result.receipt.signature)
        with self.assertRaises(WitnessIntegrityError):
            verify_service_receipt(
                tampered, trusted_public_key=self.service.public_key,
                expected_service_id="test-service", expected_service_epoch=7, expected_key_id="test-key",
                expected_request_id=result.request_id, expected_request_digest=result.request_digest,
            )

    def test_namespace_isolation_and_request_scope(self):
        a = self.initialize(NS_A, "init-a")
        b = self.initialize(NS_B, "init-b")
        self.assertNotEqual(a.record.record_digest, b.record.record_digest)
        self.assertEqual(self.service.get_head(WITNESS, NS_A).sequence, 0)
        self.assertEqual(self.service.get_head(WITNESS, NS_B).sequence, 0)
        with self.assertRaises(WitnessConflict):
            self.service.advance_cas(
                WITNESS, NS_B, expected_sequence=0, expected_record_digest=b.record.record_digest,
                next_state=anchor_state("c" * 64), request_id="init-a",
            )

    def test_concurrent_cas_has_exactly_one_winner(self):
        first = self.initialize()
        barrier = threading.Barrier(12)

        def attempt(index):
            barrier.wait()
            try:
                return self.service.advance_cas(
                    WITNESS, NS_A, expected_sequence=first.record.sequence,
                    expected_record_digest=first.record.record_digest,
                    next_state=anchor_state(f"{index + 1:064x}"), request_id=f"race-{index}",
                )
            except WitnessConflict:
                return None

        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(attempt, range(12)))
        winners = [item for item in results if item is not None]
        self.assertEqual(len(winners), 1)
        self.assertEqual(self.service.get_head(WITNESS, NS_A).sequence, 1)
        self.assertTrue(self.service.verify_audit(WITNESS, NS_A))

    def test_audit_range_and_chain_verification(self):
        first = self.initialize()
        second = self.advance(first.record)
        entries = self.service.audit_range(WITNESS, NS_A, from_sequence=1, to_sequence=1)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["record_digest"], second.record.record_digest)
        self.assertTrue(self.service.verify_audit(WITNESS, NS_A))

    def test_audit_tampering_is_detected(self):
        self.initialize()
        self.service._audit[(WITNESS, NS_A)][0]["operation"] = "Forged"
        with self.assertRaises(WitnessIntegrityError):
            self.service.verify_audit(WITNESS, NS_A)

    def test_rejects_duplicate_json_keys_invalid_namespaces_and_bool_sequence(self):
        with self.assertRaisesRegex(WitnessServiceError, "duplicate JSON key"):
            self.service.initialize(WITNESS, NS_A, '{"x":1,"x":2}', request_id="dup")
        with self.assertRaises(WitnessServiceError):
            self.service.initialize(WITNESS, "/cnc/production/", anchor_state(), request_id="bad-ns")
        first = self.initialize()
        with self.assertRaises(WitnessServiceError):
            self.service.advance_cas(
                WITNESS, NS_A, expected_sequence=True,
                expected_record_digest=first.record.record_digest, next_state=anchor_state("b" * 64),
                request_id="bool-sequence",
            )


    def test_returned_state_cannot_mutate_committed_head(self):
        initial_state = anchor_state()
        result = self.service.initialize(WITNESS, NS_A, initial_state, request_id="isolated-state")
        initial_state["checkpoint_digest"] = "f" * 64
        result.record.state["checkpoint_digest"] = "e" * 64
        head = self.service.get_head(WITNESS, NS_A)
        self.assertEqual(head.state["checkpoint_digest"], "a" * 64)
        head.state["checkpoint_digest"] = "d" * 64
        self.assertEqual(self.service.get_head(WITNESS, NS_A).state["checkpoint_digest"], "a" * 64)


    def test_record_state_tampering_is_detected_even_if_audit_entry_is_unchanged(self):
        self.initialize()
        self.service._records[(WITNESS, NS_A)][0].state["checkpoint_digest"] = "f" * 64
        with self.assertRaises(WitnessIntegrityError):
            self.service.verify_audit(WITNESS, NS_A)


    def test_partial_pending_tuple_is_rejected(self):
        invalid = anchor_state()
        invalid["pending_transition_id"] = "transition-1"
        with self.assertRaisesRegex(WitnessServiceError, "entirely present"):
            self.service.initialize(WITNESS, NS_A, invalid, request_id="partial-pending")


if __name__ == "__main__":
    unittest.main()
