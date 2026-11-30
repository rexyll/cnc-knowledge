from __future__ import annotations

import hashlib
import unittest

from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    ProviderCapability,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_contract import (
    LookupAssessment,
    ProviderAdapter,
    ProviderAdapterContractError,
    ProviderAdapterError,
    ProviderAdapterGenerationMismatch,
    ProviderConsistencyLevel,
    ProviderLookupResult,
    ProviderNotAcceptedProof,
    ProviderOperationKey,
    ProviderOperationStatus,
    ProviderSubmission,
    RecoveryAction,
    assess_lookup_result,
    normalize_provider_status,
    recovery_action,
    strict_profile_capability_allowed,
)


def make_key(**overrides) -> ProviderOperationKey:
    values = {
        "client_request_id": "local-request-0001",
        "provider_service_id": "synthetic-service",
        "provider_namespace": "synthetic-tenant-namespace",
        "tenant_id": "tenant-a",
        "provider_epoch": 4,
        "operation_id": "op-0001",
        "request_digest": hashlib.sha256(b"canonical-request-envelope").hexdigest(),
        "profile_id": "tsa-profile",
        "profile_revision": 2,
    }
    values.update(overrides)
    return ProviderOperationKey(**values)


def make_proof(
    key: ProviderOperationKey,
    *,
    consistency: ProviderConsistencyLevel = ProviderConsistencyLevel.LINEARIZABLE,
    ledger_revision: str = "ledger-rev-19",
    signature: bytes = b"synthetic-test-signature",
) -> ProviderNotAcceptedProof:
    return ProviderNotAcceptedProof(
        key=key,
        consistency_level=consistency,
        ledger_revision=ledger_revision,
        evidence_payload=b"synthetic-provider-ledger-proof",
        signature=signature,
    )


def verifier(proof: ProviderNotAcceptedProof) -> bool:
    return proof.signature == b"synthetic-test-signature"


class InMemoryC1Adapter:
    """Test-only structural adapter; no network and no durability claim."""

    capability = ProviderCapability.C1_NATIVE_IDEMPOTENCY
    local_only = True

    def __init__(self):
        self.operations = {}

    def operation_key_for(self, record):
        raise NotImplementedError("test adapter does not resolve TA journal records")

    def verify_not_accepted(self, proof):
        return False

    def submit(self, submission: ProviderSubmission) -> bytes:
        old = self.operations.get(submission.key.operation_id)
        if old is not None:
            if old[0] != submission.key or old[1] != submission.request_bytes:
                raise ProviderAdapterContractError("same ID with different request")
            return old[2]
        token = b"SYNTHETIC-NOT-DER-TOKEN:" + submission.request_bytes_sha256.encode()
        self.operations[submission.key.operation_id] = (
            submission.key, submission.request_bytes, token
        )
        return token

    def lookup(self, key: ProviderOperationKey) -> ProviderLookupResult:
        item = self.operations.get(key.operation_id)
        if item is None:
            return ProviderLookupResult(
                key=key,
                status=ProviderOperationStatus.UNKNOWN,
                provider_code="local-test-no-record",
            )
        if item[0] != key:
            return ProviderLookupResult(
                key=key,
                status=ProviderOperationStatus.UNKNOWN,
                provider_code="local-test-key-conflict",
            )
        return ProviderLookupResult(
            key=key, status=ProviderOperationStatus.ISSUED, token_bytes=item[2]
        )


class ProviderAdapterContractTests(unittest.TestCase):
    def test_operation_key_requires_complete_service_namespace_and_epoch(self):
        with self.assertRaisesRegex(ProviderAdapterError, "provider_epoch"):
            make_key(provider_epoch=0)
        with self.assertRaisesRegex(ProviderAdapterError, "request_digest"):
            make_key(request_digest="not-a-digest")
        with self.assertRaisesRegex(ProviderAdapterError, "tenant_id"):
            make_key(tenant_id="../other-tenant")

    def test_submission_binds_the_exact_request_bytes(self):
        key = make_key()
        submission = ProviderSubmission.build(key, b"original-tsq-bytes")
        self.assertEqual(
            submission.request_bytes_sha256,
            hashlib.sha256(b"original-tsq-bytes").hexdigest(),
        )

    def test_submission_rejects_a_false_byte_digest(self):
        with self.assertRaisesRegex(ProviderAdapterContractError, "does not match"):
            ProviderSubmission(
                key=make_key(),
                request_bytes=b"original-tsq-bytes",
                request_bytes_sha256="0" * 64,
            )

    def test_protocol_is_structural_and_test_adapter_conforms(self):
        adapter = InMemoryC1Adapter()
        self.assertIsInstance(adapter, ProviderAdapter)
        self.assertIs(adapter.local_only, True)

    def test_c1_exact_replay_returns_the_same_synthetic_result(self):
        adapter = InMemoryC1Adapter()
        submission = ProviderSubmission.build(make_key(), b"same-tsq")
        first = adapter.submit(submission)
        replay = adapter.submit(submission)
        self.assertEqual(first, replay)
        self.assertEqual(adapter.lookup(submission.key).token_bytes, first)

    def test_c1_same_operation_id_with_different_bytes_is_rejected(self):
        adapter = InMemoryC1Adapter()
        first = ProviderSubmission.build(make_key(), b"first-tsq")
        second_key = make_key(
            request_digest=hashlib.sha256(b"other-envelope").hexdigest()
        )
        second = ProviderSubmission.build(second_key, b"second-tsq")
        adapter.submit(first)
        with self.assertRaisesRegex(ProviderAdapterContractError, "different request"):
            adapter.submit(second)

    def test_http_404_and_generic_not_found_are_unknown_not_not_accepted(self):
        self.assertEqual(normalize_provider_status("404"), ProviderOperationStatus.UNKNOWN)
        self.assertEqual(normalize_provider_status("NOT_FOUND"), ProviderOperationStatus.UNKNOWN)
        self.assertEqual(normalize_provider_status("CACHE_MISS"), ProviderOperationStatus.UNKNOWN)

    def test_lookup_response_from_another_provider_epoch_is_rejected(self):
        key = make_key()
        result = ProviderLookupResult(
            key=make_key(provider_epoch=5),
            status=ProviderOperationStatus.NOT_ACCEPTED,
            not_accepted_proof=make_proof(make_key(provider_epoch=5)),
        )
        with self.assertRaises(ProviderAdapterGenerationMismatch):
            assess_lookup_result(key, result, verify_not_accepted=verifier)

    def test_lookup_response_from_another_service_is_rejected(self):
        key = make_key()
        other = make_key(provider_service_id="other-service")
        result = ProviderLookupResult(key=other, status=ProviderOperationStatus.UNKNOWN)
        with self.assertRaises(ProviderAdapterGenerationMismatch):
            assess_lookup_result(key, result)

    def test_lookup_response_from_another_tenant_is_rejected(self):
        key = make_key()
        result = ProviderLookupResult(
            key=make_key(tenant_id="tenant-b"),
            status=ProviderOperationStatus.UNKNOWN,
        )
        with self.assertRaises(ProviderAdapterGenerationMismatch):
            assess_lookup_result(key, result)

    def test_c2_linearizable_same_key_not_accepted_requires_verifiable_proof(self):
        key = make_key()
        proof = make_proof(key)
        result = ProviderLookupResult(
            key=key,
            status=ProviderOperationStatus.NOT_ACCEPTED,
            not_accepted_proof=proof,
        )
        assessment = assess_lookup_result(key, result, verify_not_accepted=verifier)
        self.assertEqual(assessment.status, ProviderOperationStatus.NOT_ACCEPTED)
        self.assertTrue(assessment.authoritative_not_accepted)

    def test_eventual_consistency_not_accepted_is_downgraded_to_unknown(self):
        key = make_key()
        result = ProviderLookupResult(
            key=key,
            status=ProviderOperationStatus.NOT_ACCEPTED,
            not_accepted_proof=make_proof(
                key, consistency=ProviderConsistencyLevel.EVENTUAL
            ),
        )
        assessment = assess_lookup_result(key, result, verify_not_accepted=verifier)
        self.assertEqual(assessment.status, ProviderOperationStatus.UNKNOWN)
        self.assertFalse(assessment.authoritative_not_accepted)

    def test_invalid_signature_not_accepted_is_downgraded_to_unknown(self):
        key = make_key()
        result = ProviderLookupResult(
            key=key,
            status=ProviderOperationStatus.NOT_ACCEPTED,
            not_accepted_proof=make_proof(key, signature=b"invalid"),
        )
        assessment = assess_lookup_result(key, result, verify_not_accepted=verifier)
        self.assertEqual(assessment.status, ProviderOperationStatus.UNKNOWN)

    def test_missing_proof_verifier_never_trusts_not_accepted(self):
        key = make_key()
        result = ProviderLookupResult(
            key=key,
            status=ProviderOperationStatus.NOT_ACCEPTED,
            not_accepted_proof=make_proof(key),
        )
        assessment = assess_lookup_result(key, result)
        self.assertEqual(assessment.status, ProviderOperationStatus.UNKNOWN)

    def test_proof_for_different_request_digest_is_downgraded_to_unknown(self):
        key = make_key()
        wrong_key = make_key(request_digest=hashlib.sha256(b"other").hexdigest())
        result = ProviderLookupResult(
            key=key,
            status=ProviderOperationStatus.NOT_ACCEPTED,
            not_accepted_proof=make_proof(wrong_key),
        )
        assessment = assess_lookup_result(key, result, verify_not_accepted=verifier)
        self.assertEqual(assessment.status, ProviderOperationStatus.UNKNOWN)

    def test_issued_requires_nonempty_exact_token_bytes(self):
        key = make_key()
        empty = assess_lookup_result(
            key, ProviderLookupResult(key=key, status="ISSUED", token_bytes=b"")
        )
        self.assertEqual(empty.status, ProviderOperationStatus.UNKNOWN)
        token = b"SYNTHETIC-NOT-DER"
        valid = assess_lookup_result(
            key, ProviderLookupResult(key=key, status="ISSUED", token_bytes=token)
        )
        self.assertEqual(valid.status, ProviderOperationStatus.ISSUED)

    def test_nonterminal_status_with_token_bytes_is_unknown(self):
        key = make_key()
        assessment = assess_lookup_result(
            key,
            ProviderLookupResult(
                key=key, status="PROCESSING", token_bytes=b"unexpected-token"
            ),
        )
        self.assertEqual(assessment.status, ProviderOperationStatus.UNKNOWN)

    def test_c1_unknown_outcome_can_only_replay_same_id_and_exact_bytes(self):
        assessment = LookupAssessment(
            status=ProviderOperationStatus.UNKNOWN,
            authoritative_not_accepted=False,
            reason="test-only unknown",
        )
        self.assertEqual(
            recovery_action(ProviderCapability.C1_NATIVE_IDEMPOTENCY, assessment),
            RecoveryAction.RETRY_SAME_ID_EXACT_BYTES,
        )

    def test_c2_not_accepted_requires_authoritative_proof_before_retry(self):
        unproven = LookupAssessment(
            status=ProviderOperationStatus.UNKNOWN,
            authoritative_not_accepted=False,
            reason="404 is not proof",
        )
        proven = LookupAssessment(
            status=ProviderOperationStatus.NOT_ACCEPTED,
            authoritative_not_accepted=True,
            reason="verified",
        )
        self.assertEqual(
            recovery_action(ProviderCapability.C2_DURABLE_LOOKUP, unproven),
            RecoveryAction.KEEP_OUTCOME_UNKNOWN,
        )
        self.assertEqual(
            recovery_action(ProviderCapability.C2_DURABLE_LOOKUP, proven),
            RecoveryAction.RETRY_SAME_ID_EXACT_BYTES,
        )

    def test_processing_polls_and_issued_retrieves_without_resubmission(self):
        processing = LookupAssessment(
            status=ProviderOperationStatus.PROCESSING,
            authoritative_not_accepted=False,
            reason="pending",
        )
        issued = LookupAssessment(
            status=ProviderOperationStatus.ISSUED,
            authoritative_not_accepted=False,
            reason="issued",
        )
        self.assertEqual(
            recovery_action(ProviderCapability.C2_DURABLE_LOOKUP, processing),
            RecoveryAction.POLL_SAME_OPERATION,
        )
        self.assertEqual(
            recovery_action(ProviderCapability.C2_DURABLE_LOOKUP, issued),
            RecoveryAction.RETRIEVE_TOKEN,
        )

    def test_c3_never_enters_automatic_recovery(self):
        for status in ProviderOperationStatus:
            assessment = LookupAssessment(
                status=status,
                authoritative_not_accepted=(status == ProviderOperationStatus.NOT_ACCEPTED),
                reason="test",
            )
            self.assertEqual(
                recovery_action(ProviderCapability.C3_RAW_RFC3161, assessment),
                RecoveryAction.KEEP_OUTCOME_UNKNOWN,
            )

    def test_strict_profile_accepts_only_c1_and_c2(self):
        self.assertTrue(strict_profile_capability_allowed(ProviderCapability.C1_NATIVE_IDEMPOTENCY))
        self.assertTrue(strict_profile_capability_allowed(ProviderCapability.C2_DURABLE_LOOKUP))
        self.assertFalse(strict_profile_capability_allowed(ProviderCapability.C3_RAW_RFC3161))
        self.assertFalse(strict_profile_capability_allowed("UNKNOWN"))


if __name__ == "__main__":
    unittest.main()
