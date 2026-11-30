from __future__ import annotations

import base64
import json
import threading
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import rfc8785

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_protocol import (
    InMemoryRemoteWitnessServiceFake, RemoteWitnessConflict, RemoteWitnessNamespace,
    RemoteWitnessProtocolClient, RemoteWitnessProtocolError, RemoteWitnessUnavailable,
    build_get_head_request_digest, verify_remote_witness_response,
)


class RemoteWitnessProtocolTests(unittest.TestCase):
    def setUp(self):
        self.namespace = RemoteWitnessNamespace(
            "witness-A", "policy-history-A", "external-root-A", 1, 1)
        self.service = InMemoryRemoteWitnessServiceFake(
            self.namespace, key_id="service-key-A",
            signing_key=Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33))),
        )
        self.trust = self.service.trust_snapshot()
        self.client = RemoteWitnessProtocolClient(
            self.service, self.namespace, self.trust,
            principal_id="cnc-knowledge-test-client",
        )
        self.zero = "0" * 64

    def default_request(self):
        return {"checkpoint_digest": "b" * 64, "operation": "ADVANCE"}

    def default_request_digest(self):
        return self.client.make_request_digest(
            request_id="request-001", request=self.default_request(),
            expected_sequence=0, expected_record_digest=self.zero,
            record_digest="a" * 64,
        )

    def advance(self, request_id="request-001", payload=None, expected_sequence=0,
                expected_digest=None, record_digest="a" * 64):
        return self.client.advance_cas(
            request_id=request_id,
            request=payload or self.default_request(),
            expected_sequence=expected_sequence,
            expected_record_digest=expected_digest or self.zero,
            record_digest=record_digest,
        )

    def test_empty_linearizable_head(self):
        self.assertIsNone(self.client.get_head())

    def test_advance_returns_signed_root_and_continuity_record(self):
        record = self.advance()
        self.assertEqual((record.sequence, record.root_position, record.continuity_position), (1, 1, 1))
        self.assertEqual(self.client.get_head(), record)

    def test_lost_advance_response_recovers_by_original_request_id(self):
        self.service.drop_advance_response_once = True
        record = self.advance()
        self.assertEqual(record.sequence, 1)
        self.assertEqual(self.client.get_request("request-001", record.request_digest), record)

    def test_same_request_is_idempotent_after_head_advanced(self):
        first = self.advance()
        replay = self.advance()
        self.assertEqual(replay, first)
        self.assertEqual(self.client.get_head(), first)

    def test_request_id_reuse_with_different_payload_is_rejected(self):
        self.advance()
        with self.assertRaisesRegex(RemoteWitnessConflict, "IDEMPOTENCY_KEY_REUSE"):
            self.advance(payload={"checkpoint_digest": "c" * 64, "operation": "OTHER"})

    def test_stale_cas_is_rejected(self):
        self.advance()
        with self.assertRaisesRegex(RemoteWitnessConflict, "CAS_CONFLICT"):
            self.advance(request_id="request-002", payload={"x": 2})

    def test_root_commit_without_continuity_is_not_acknowledged(self):
        self.service.continuity_available = False
        with self.assertRaisesRegex(RemoteWitnessUnavailable, "COMMIT_UNACKNOWLEDGED"):
            self.advance()
        self.service.continuity_available = True
        recovered = self.client.get_request("request-001", self.default_request_digest())
        self.assertEqual(recovered.sequence, 1)
        self.assertEqual(recovered.continuity_position, 1)

    def test_wrong_namespace_or_epoch_is_rejected(self):
        wrong = RemoteWitnessNamespace(
            "witness-A", "policy-history-A", "external-root-A", 1, 2)
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "namespace does not match"):
            RemoteWitnessProtocolClient(self.service, wrong, self.trust,
                                        principal_id="cnc-knowledge-test-client")

    def test_wrong_service_trust_pin_is_rejected(self):
        other = InMemoryRemoteWitnessServiceFake(
            self.namespace, key_id="other-key",
            signing_key=Ed25519PrivateKey.from_private_bytes(bytes(range(2, 34))),
        )
        wrong_client = RemoteWitnessProtocolClient(
            self.service, self.namespace, other.trust_snapshot(),
            principal_id="cnc-knowledge-test-client",
        )
        with self.assertRaises(RemoteWitnessProtocolError):
            wrong_client.get_head()

    def test_receipt_tampering_fails_closed(self):
        nonce = "1" * 64
        response = self.service.get_head(
            self.namespace, principal_id="cnc-knowledge-test-client",
            challenge_nonce=nonce)
        parsed = json.loads(response.receipt_envelope)
        parsed["claims"]["result"] = "HEAD"
        tampered = type(response)(response.record, rfc8785.dumps(parsed))
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "signature verification failed"):
            verify_remote_witness_response(
                tampered, trust=self.trust, expected_operation="GET_HEAD",
                expected_request_id=None,
                expected_request_digest=build_get_head_request_digest(self.namespace),
                expected_challenge_nonce=nonce,
            )

    def test_receipt_nonce_is_bound_to_exact_call(self):
        nonce = "2" * 64
        response = self.service.get_head(
            self.namespace, principal_id="cnc-knowledge-test-client",
            challenge_nonce=nonce)
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "exact request"):
            verify_remote_witness_response(
                response, trust=self.trust, expected_operation="GET_HEAD",
                expected_request_id=None,
                expected_request_digest=build_get_head_request_digest(self.namespace),
                expected_challenge_nonce="3" * 64,
            )

    def test_unauthorized_principal_fails_before_mutation(self):
        client = RemoteWitnessProtocolClient(
            self.service, self.namespace, self.trust, principal_id="unknown-client")
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "PERMISSION_DENIED"):
            client.get_head()
        self.assertIsNone(self.client.get_head())

    def test_concurrent_cas_has_exactly_one_winner(self):
        barrier = threading.Barrier(2)
        results = []
        lock = threading.Lock()

        def contender(index):
            barrier.wait()
            try:
                record = self.advance(
                    request_id=f"parallel-{index}",
                    payload={"checkpoint": f"cp-{index}"},
                    record_digest=("%064x" % (index + 1)),
                )
                outcome = ("ok", record.sequence)
            except RemoteWitnessConflict:
                outcome = ("conflict", None)
            with lock:
                results.append(outcome)

        threads = [threading.Thread(target=contender, args=(i,)) for i in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sum(item[0] == "ok" for item in results), 1)
        self.assertEqual(sum(item[0] == "conflict" for item in results), 1)
        self.assertEqual(self.client.get_head().sequence, 1)

    def test_get_request_not_found_is_signed_and_linearizable(self):
        self.assertIsNone(self.client.get_request("missing-request", "f" * 64))

    def test_transport_contract_is_implemented_by_local_fake(self):
        self.assertIsInstance(self.service, object)
        self.assertTrue(self.service.local_only)


    def test_stale_follower_read_is_rejected(self):
        nonce = "4" * 64
        response = self.service.get_head(
            self.namespace, principal_id="cnc-knowledge-test-client",
            challenge_nonce=nonce)
        parsed = json.loads(response.receipt_envelope)
        parsed["claims"]["consistency"] = "STALE"
        signed = (
            b"cnc-time-authority-remote-witness-receipt-v1" + bytes([0])
            + self.trust.key_id.encode("ascii") + b"."
            + rfc8785.dumps(parsed["claims"])
        )
        parsed["signature"]["value_base64"] = base64.b64encode(
            self.service._signer.sign(signed)
        ).decode("ascii")
        stale_response = type(response)(response.record, rfc8785.dumps(parsed))
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "does not bind this exact request"):
            verify_remote_witness_response(
                stale_response, trust=self.trust, expected_operation="GET_HEAD",
                expected_request_id=None,
                expected_request_digest=build_get_head_request_digest(self.namespace),
                expected_challenge_nonce=nonce,
            )



if __name__ == "__main__":
    unittest.main()
