from __future__ import annotations

import concurrent.futures
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import rfc8785

from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    FileTimeEvidenceArchive,
    ProviderCapability,
    ProviderOperationExists,
    ProviderResponseLost,
    SimulatedTimeAuthorityCrash,
    SQLiteTimeAuthorityJournal,
    SyntheticTimeStampProvider,
    TimeAuthorityConflict,
    TimeAuthorityGenerationMismatch,
    TimeAuthorityIntegrityError,
    TimeAuthorityReferenceService,
    TimeAuthorityUnknown,
    SyntheticTimeEvidenceVerifier,
    TimeRequestContext,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_contract import (
    ProviderAdapter,
    ProviderAdapterGenerationMismatch,
    ProviderLookupResult,
    ProviderOperationStatus,
    ProviderSubmission,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_local import (
    SyntheticSQLiteProviderAdapter,
)


AUTHORITY_ID = "round111-ta-authority"
AUTHORITY_EPOCH = 7
AUTHORITY_CLUSTER_ID = "round111-ta-cluster"
ROOT_SERVICE_ID = "round111-root"
ROOT_SERVICE_EPOCH = 12
ROOT_CLUSTER_ID = "round111-root-cluster"
PROVIDER_PROFILE_ID = "synthetic-tsa-profile"
PROVIDER_PROFILE_REVISION = 3
SHA256_OID = "2.16.840.1.101.3.4.2.1"
TSA_POLICY_OID = "1.3.6.1.4.1.55555.1.1"


def make_context(
    request_id: str = "intent-request-1",
    *,
    nonce: str = "nonce-round111-00000001",
    phase: str = "INTENT",
    policy_revision: int = 4,
    provider_profile_id: str = PROVIDER_PROFILE_ID,
    provider_profile_revision: int = PROVIDER_PROFILE_REVISION,
    provider_epoch: int = 1,
    provider_capability: str = ProviderCapability.C1_NATIVE_IDEMPOTENCY.value,
) -> TimeRequestContext:
    return TimeRequestContext(
        authority_id=AUTHORITY_ID,
        authority_epoch=AUTHORITY_EPOCH,
        authority_cluster_id=AUTHORITY_CLUSTER_ID,
        time_request_id=request_id,
        phase=phase,
        root_service_id=ROOT_SERVICE_ID,
        root_service_epoch=ROOT_SERVICE_EPOCH,
        root_cluster_id=ROOT_CLUSTER_ID,
        root_request_id=f"root-{request_id}",
        policy_revision=policy_revision,
        provider_profile_id=provider_profile_id,
        provider_profile_revision=provider_profile_revision,
        provider_epoch=provider_epoch,
        provider_capability=provider_capability,
        nonce=nonce,
        imprint_algorithm_oid=SHA256_OID,
        imprint_hex="a" * 64,
        tsa_policy_oid=TSA_POLICY_OID,
    )


class FlakyArchive(FileTimeEvidenceArchive):
    def __init__(self, directory: Path):
        super().__init__(directory)
        self.fail_once = True

    def put(self, token_bytes: bytes) -> str:
        if self.fail_once:
            self.fail_once = False
            raise OSError("synthetic archive write failure")
        return super().put(token_bytes)


class InvalidNonceProvider(SyntheticTimeStampProvider):
    def submit(self, record, *, lose_response_after_issue=False):
        token = super().submit(
            record, lose_response_after_issue=lose_response_after_issue
        )
        value = json.loads(token.decode("utf-8"))
        value["nonce"] = "nonce-deliberately-wrong"
        return rfc8785.dumps(value)


class RecordingTimeEvidenceVerifier(SyntheticTimeEvidenceVerifier):
    def __init__(self):
        self.seen: list[tuple[str, bytes]] = []

    def verify(self, record, token_bytes: bytes) -> bool:
        self.seen.append((record.request_id, token_bytes))
        return super().verify(record, token_bytes)


class FailingTimeEvidenceVerifier:
    local_only = True

    def verify(self, record, token_bytes: bytes) -> bool:
        raise RuntimeError("synthetic verifier unavailable")


class RejectingTimeEvidenceVerifier:
    local_only = True

    def verify(self, record, token_bytes: bytes) -> bool:
        return False


class NonLocalAdapter:
    local_only = False

    def __init__(self, adapter):
        self.adapter = adapter
        self.submit_calls = 0
        self.lookup_calls = 0

    @property
    def capability(self):
        return self.adapter.capability

    def operation_key_for(self, record):
        return self.adapter.operation_key_for(record)

    def submit(self, submission):
        self.submit_calls += 1
        return self.adapter.submit(submission)

    def lookup(self, key):
        self.lookup_calls += 1
        return self.adapter.lookup(key)

    def verify_not_accepted(self, proof):
        return self.adapter.verify_not_accepted(proof)


class TimeAuthorityReferenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self._open_journal()
        self.archive = FileTimeEvidenceArchive(self.directory / "evidence")
        self.service = TimeAuthorityReferenceService(self.journal, self.archive)

    def tearDown(self):
        self.journal.close()
        self.temp.cleanup()

    def _open_journal(self):
        self.journal = SQLiteTimeAuthorityJournal(
            self.directory / "ta-journal.sqlite3",
            authority_id=AUTHORITY_ID,
            authority_epoch=AUTHORITY_EPOCH,
            authority_cluster_id=AUTHORITY_CLUSTER_ID,
        )

    def _provider(
        self,
        capability: ProviderCapability,
        *,
        profile_id: str = PROVIDER_PROFILE_ID,
        revision: int = PROVIDER_PROFILE_REVISION,
        provider_epoch: int = 1,
    ) -> SyntheticTimeStampProvider:
        return SyntheticTimeStampProvider(
            self.directory / f"provider-{capability.value}.sqlite3",
            capability=capability,
            provider_profile_id=profile_id,
            provider_profile_revision=revision,
            provider_epoch=provider_epoch,
        )

    def _reserve(
        self,
        request_id: str = "intent-request-1",
        request_der: bytes = b"synthetic-tsq-der-1",
        *,
        capability: ProviderCapability = ProviderCapability.C1_NATIVE_IDEMPOTENCY,
        provider_epoch: int = 1,
    ):
        context = make_context(
            request_id,
            provider_epoch=provider_epoch,
            provider_capability=capability.value,
        )
        return self.service.reserve(context, request_der)

    def test_reference_service_uses_local_provider_adapter_protocol(self):
        record = self._reserve("adapter-protocol-integration")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        adapter = SyntheticSQLiteProviderAdapter(provider, self.journal)
        self.assertIsInstance(adapter, ProviderAdapter)
        pending = self.service.advance(
            record.request_id, adapter, lose_response_after_issue=True
        )
        self.assertEqual(pending.state, "SUBMISSION_UNKNOWN")
        durable = self.service.recover(record.request_id, adapter)
        self.assertEqual(durable.state, "TOKEN_DURABLE")
        self.assertEqual(provider.issue_count, 1)
        self.assertEqual(
            self.service.get_time_evidence(record.request_id),
            provider.lookup(durable)[1],
        )

    def test_c2_adapter_without_not_accepted_proof_does_not_submit(self):
        record = self._reserve(
            "adapter-c2-unproven-not-accepted",
            capability=ProviderCapability.C2_DURABLE_LOOKUP,
        )
        provider = self._provider(ProviderCapability.C2_DURABLE_LOOKUP)
        adapter = SyntheticSQLiteProviderAdapter(provider, self.journal)
        with self.assertRaises(SimulatedTimeAuthorityCrash):
            self.service.advance(
                record.request_id, adapter, crash_at="after_begin_before_send"
            )
        adapter.lookup = lambda key: ProviderLookupResult(
            key=key, status=ProviderOperationStatus.NOT_ACCEPTED,
            provider_code="UNPROVEN_NOT_ACCEPTED",
        )
        pending = self.service.recover(record.request_id, adapter)
        self.assertEqual(pending.state, "SUBMISSION_UNKNOWN")
        self.assertEqual(provider.issue_count, 0)

    def test_c1_adapter_unknown_lookup_replays_only_same_stable_operation(self):
        record = self._reserve("adapter-c1-unknown-lookup")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        adapter = SyntheticSQLiteProviderAdapter(provider, self.journal)
        with self.assertRaises(SimulatedTimeAuthorityCrash):
            self.service.advance(
                record.request_id, adapter, crash_at="after_begin_before_send"
            )
        original_key = adapter.operation_key_for(record)
        adapter.lookup = lambda key: ProviderLookupResult(
            key=key, status=ProviderOperationStatus.UNKNOWN
        )
        durable = self.service.recover(record.request_id, adapter)
        self.assertEqual(durable.state, "TOKEN_DURABLE")
        self.assertEqual(adapter.operation_key_for(record), original_key)
        self.assertEqual(provider.issue_count, 1)

    def test_local_adapter_rejects_changed_request_bytes_and_tenant_key(self):
        record = self._reserve("adapter-local-binding")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        adapter = SyntheticSQLiteProviderAdapter(provider, self.journal)
        key = adapter.operation_key_for(record)

        tampered_submission = ProviderSubmission.build(key, b"different-tsq-bytes")
        with self.assertRaises(TimeAuthorityIntegrityError):
            adapter.submit(tampered_submission)
        self.assertEqual(provider.issue_count, 0)

        wrong_tenant_key = replace(key, tenant_id="local-other-tenant")
        with self.assertRaises(ProviderAdapterGenerationMismatch):
            adapter.lookup(wrong_tenant_key)
        self.assertEqual(provider.issue_count, 0)

    def test_injected_verifier_receives_exact_token_bytes_before_archive(self):
        record = self._reserve("injected-verifier-exact-bytes")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        adapter = SyntheticSQLiteProviderAdapter(provider, self.journal)
        verifier = RecordingTimeEvidenceVerifier()
        service = TimeAuthorityReferenceService(
            self.journal, self.archive, token_verifier=verifier
        )

        durable = service.advance(record.request_id, adapter)
        archived = service.get_time_evidence(record.request_id)

        self.assertEqual(durable.state, "TOKEN_DURABLE")
        self.assertEqual(len(verifier.seen), 2)
        self.assertEqual(verifier.seen[0][0], record.request_id)
        self.assertEqual(verifier.seen[0][1], archived)
        self.assertEqual(verifier.seen[1][0], record.request_id)
        self.assertEqual(verifier.seen[1][1], archived)
        self.assertEqual(self.archive.read(durable.archive_ref), archived)

    def test_local_only_verifier_rejects_nonlocal_adapter_before_submission(self):
        record = self._reserve("nonlocal-adapter-submit-gate")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        local_adapter = SyntheticSQLiteProviderAdapter(provider, self.journal)
        adapter = NonLocalAdapter(local_adapter)

        with self.assertRaisesRegex(
            TimeAuthorityGenerationMismatch, "local-only TimeEvidenceVerifier"
        ):
            self.service.advance(record.request_id, adapter)

        self.assertEqual(self.journal.get_request(record.request_id).state, "RESERVED")
        self.assertEqual(adapter.submit_calls, 0)
        self.assertEqual(adapter.lookup_calls, 0)
        self.assertEqual(provider.issue_count, 0)

    def test_local_only_verifier_rejects_nonlocal_adapter_before_recovery_lookup(self):
        record = self._reserve("nonlocal-adapter-recovery-gate")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        local_adapter = SyntheticSQLiteProviderAdapter(provider, self.journal)
        with self.assertRaises(SimulatedTimeAuthorityCrash):
            self.service.advance(
                record.request_id, local_adapter, crash_at="after_begin_before_send"
            )
        adapter = NonLocalAdapter(local_adapter)

        with self.assertRaisesRegex(
            TimeAuthorityGenerationMismatch, "local-only TimeEvidenceVerifier"
        ):
            self.service.recover(record.request_id, adapter)

        self.assertEqual(
            self.journal.get_request(record.request_id).state, "SUBMISSION_UNKNOWN"
        )
        self.assertEqual(adapter.lookup_calls, 0)
        self.assertEqual(adapter.submit_calls, 0)
        self.assertEqual(provider.issue_count, 0)

    def test_verifier_exception_quarantines_without_archiving_or_marking_durable(self):
        record = self._reserve("verifier-exception-quarantine")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        adapter = SyntheticSQLiteProviderAdapter(provider, self.journal)
        service = TimeAuthorityReferenceService(
            self.journal, self.archive, token_verifier=FailingTimeEvidenceVerifier()
        )

        with self.assertRaisesRegex(
            TimeAuthorityIntegrityError, "time evidence verifier failed"
        ):
            service.advance(record.request_id, adapter)

        self.assertEqual(
            self.journal.get_request(record.request_id).state, "QUARANTINED"
        )
        self.assertEqual(list(self.archive.directory.glob("*.token")), [])
        self.assertEqual(self.journal.get_request(record.request_id).token_digest, "")
        self.assertEqual(provider.issue_count, 1)


    def test_verifier_false_result_quarantines_without_archiving(self):
        record = self._reserve("verifier-false-result-quarantine")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        adapter = SyntheticSQLiteProviderAdapter(provider, self.journal)
        service = TimeAuthorityReferenceService(
            self.journal, self.archive, token_verifier=RejectingTimeEvidenceVerifier()
        )

        with self.assertRaisesRegex(
            TimeAuthorityIntegrityError, "did not explicitly affirm"
        ):
            service.advance(record.request_id, adapter)

        self.assertEqual(
            self.journal.get_request(record.request_id).state, "QUARANTINED"
        )
        self.assertEqual(list(self.archive.directory.glob("*.token")), [])
        self.assertEqual(provider.issue_count, 1)

    def test_reserve_same_id_and_exact_bytes_is_idempotent(self):
        first = self._reserve()
        replay = self._reserve()
        self.assertEqual(first.request_digest, replay.request_digest)
        self.assertEqual(first.state, "RESERVED")
        self.assertEqual(replay.event_count, 1)
        self.assertEqual(self.journal.verify_integrity(first.request_id), 1)

    def test_same_id_with_different_original_request_bytes_is_rejected(self):
        self._reserve()
        with self.assertRaisesRegex(TimeAuthorityConflict, "IDEMPOTENCY_KEY_REUSE"):
            self._reserve(request_der=b"different-tsq-der")

    def test_same_id_with_changed_nonce_or_policy_is_rejected(self):
        self._reserve()
        changed = make_context(
            nonce="nonce-round111-00000002", policy_revision=5
        )
        with self.assertRaisesRegex(TimeAuthorityConflict, "IDEMPOTENCY_KEY_REUSE"):
            self.service.reserve(changed, b"synthetic-tsq-der-1")

    def test_c1_lost_response_recovers_the_exact_original_token(self):
        record = self._reserve()
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        pending = self.service.advance(
            record.request_id, provider, lose_response_after_issue=True
        )
        self.assertEqual(pending.state, "SUBMISSION_UNKNOWN")
        self.assertEqual(provider.issue_count, 1)

        durable = self.service.recover(record.request_id, provider)
        self.assertEqual(durable.state, "TOKEN_DURABLE")
        token = self.service.get_time_evidence(record.request_id)
        lookup_status, provider_bytes = provider.lookup(durable)
        self.assertEqual(lookup_status, "ISSUED")
        self.assertEqual(token, provider_bytes)
        self.assertEqual(durable.token_digest, durable.archive_ref)
        self.assertEqual(provider.issue_count, 1)

    def test_c1_recovery_survives_time_authority_and_provider_reopen(self):
        record = self._reserve("restart-c1")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        self.service.advance(
            record.request_id, provider, lose_response_after_issue=True
        )
        self.journal.close()
        self._open_journal()
        reopened_provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        reopened_service = TimeAuthorityReferenceService(self.journal, self.archive)
        recovered = reopened_service.recover(record.request_id, reopened_provider)
        self.assertEqual(recovered.state, "TOKEN_DURABLE")
        self.assertEqual(reopened_provider.issue_count, 1)
        self.assertEqual(
            reopened_service.get_time_evidence(record.request_id),
            reopened_provider.lookup(recovered)[1],
        )

    def test_c2_stable_client_id_recovers_response_without_poll_handle(self):
        record = self._reserve("lost-c2-handle", capability=ProviderCapability.C2_DURABLE_LOOKUP)
        provider = self._provider(ProviderCapability.C2_DURABLE_LOOKUP)
        pending = self.service.advance(
            record.request_id, provider, lose_response_after_issue=True
        )
        self.assertEqual(pending.state, "SUBMISSION_UNKNOWN")
        self.assertEqual(provider.issue_count, 1)
        recovered = self.service.recover(record.request_id, provider)
        self.assertEqual(recovered.state, "TOKEN_DURABLE")
        self.assertEqual(provider.issue_count, 1)
        self.assertEqual(
            self.service.get_time_evidence(record.request_id),
            provider.lookup(recovered)[1],
        )

    def test_c2_restart_recovers_by_the_client_preselected_stable_id(self):
        record = self._reserve("restart-c2", capability=ProviderCapability.C2_DURABLE_LOOKUP)
        provider = self._provider(ProviderCapability.C2_DURABLE_LOOKUP)
        self.service.advance(
            record.request_id, provider, lose_response_after_issue=True
        )
        restarted = self._provider(ProviderCapability.C2_DURABLE_LOOKUP)
        recovered = self.service.recover(record.request_id, restarted)
        self.assertEqual(recovered.state, "TOKEN_DURABLE")
        self.assertEqual(restarted.issue_count, 1)

    def test_c1_authoritative_not_accepted_allows_same_id_exact_request_retry(self):
        record = self._reserve("crash-before-c1-send")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        with self.assertRaises(SimulatedTimeAuthorityCrash):
            self.service.advance(
                record.request_id, provider, crash_at="after_begin_before_send"
            )
        self.assertEqual(
            self.journal.get_request(record.request_id).state,
            "SUBMISSION_UNKNOWN",
        )
        recovered = self.service.recover(record.request_id, provider)
        self.assertEqual(recovered.state, "TOKEN_DURABLE")
        self.assertEqual(provider.issue_count, 1)

    def test_c2_authoritative_not_accepted_allows_same_id_exact_request_retry(self):
        record = self._reserve("crash-before-c2-send", capability=ProviderCapability.C2_DURABLE_LOOKUP)
        provider = self._provider(ProviderCapability.C2_DURABLE_LOOKUP)
        with self.assertRaises(SimulatedTimeAuthorityCrash):
            self.service.advance(
                record.request_id, provider, crash_at="after_begin_before_send"
            )
        recovered = self.service.recover(record.request_id, provider)
        self.assertEqual(recovered.state, "TOKEN_DURABLE")
        self.assertEqual(provider.issue_count, 1)

    def test_c3_lost_response_remains_unknown_and_is_never_resubmitted(self):
        record = self._reserve("lost-c3-response", capability=ProviderCapability.C3_RAW_RFC3161)
        provider = self._provider(ProviderCapability.C3_RAW_RFC3161)
        pending = self.service.advance(
            record.request_id, provider, lose_response_after_issue=True
        )
        self.assertEqual(pending.state, "SUBMISSION_UNKNOWN")
        self.assertEqual(provider.issue_count, 1)
        for _ in range(3):
            pending = self.service.recover(record.request_id, provider)
            self.assertEqual(pending.state, "SUBMISSION_UNKNOWN")
        self.assertEqual(provider.issue_count, 1)

    def test_c3_crash_before_send_stays_unknown_without_false_not_accepted(self):
        record = self._reserve("crash-before-c3-send", capability=ProviderCapability.C3_RAW_RFC3161)
        provider = self._provider(ProviderCapability.C3_RAW_RFC3161)
        with self.assertRaises(SimulatedTimeAuthorityCrash):
            self.service.advance(
                record.request_id, provider, crash_at="after_begin_before_send"
            )
        pending = self.service.recover(record.request_id, provider)
        self.assertEqual(pending.state, "SUBMISSION_UNKNOWN")
        self.assertEqual(provider.issue_count, 0)

    def test_c3_response_received_but_archive_failure_does_not_trigger_retry(self):
        record = self._reserve("archive-failure-c3", capability=ProviderCapability.C3_RAW_RFC3161)
        provider = self._provider(ProviderCapability.C3_RAW_RFC3161)
        flaky = FlakyArchive(self.directory / "flaky-c3-archive")
        service = TimeAuthorityReferenceService(self.journal, flaky)
        with self.assertRaisesRegex(OSError, "archive write failure"):
            service.advance(record.request_id, provider)
        self.assertEqual(
            self.journal.get_request(record.request_id).state,
            "SUBMISSION_UNKNOWN",
        )
        pending = service.recover(record.request_id, provider)
        self.assertEqual(pending.state, "SUBMISSION_UNKNOWN")
        self.assertEqual(provider.issue_count, 1)

    def test_archive_failure_for_c1_recovers_original_provider_token(self):
        record = self._reserve("archive-failure-c1")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        flaky = FlakyArchive(self.directory / "flaky-c1-archive")
        service = TimeAuthorityReferenceService(self.journal, flaky)
        with self.assertRaisesRegex(OSError, "archive write failure"):
            service.advance(record.request_id, provider)
        self.assertEqual(provider.issue_count, 1)
        recovered = service.recover(record.request_id, provider)
        self.assertEqual(recovered.state, "TOKEN_DURABLE")
        self.assertEqual(provider.issue_count, 1)

    def test_two_concurrent_c1_workers_issue_one_token_and_converge(self):
        record = self._reserve("parallel-c1")
        second_journal = SQLiteTimeAuthorityJournal(
            self.directory / "ta-journal.sqlite3",
            authority_id=AUTHORITY_ID,
            authority_epoch=AUTHORITY_EPOCH,
            authority_cluster_id=AUTHORITY_CLUSTER_ID,
        )
        second_service = TimeAuthorityReferenceService(
            second_journal, self.archive
        )
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(
                    lambda service: service.advance(record.request_id, provider),
                    (self.service, second_service),
                ))
            self.assertEqual({item.state for item in results}, {"TOKEN_DURABLE"})
            self.assertEqual(provider.issue_count, 1)
            self.assertEqual(
                self.service.get_time_evidence(record.request_id),
                second_service.get_time_evidence(record.request_id),
            )
        finally:
            second_journal.close()

    def test_late_recovery_event_cannot_extend_durable_token_terminal_head(self):
        record = self._reserve("late-recovery-event-c1")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        durable = self.service.advance(record.request_id, provider)
        before = self.journal.get_request(record.request_id)
        self.assertEqual(durable.state, "TOKEN_DURABLE")

        observed = self.journal.record_event(
            record.request_id,
            "PROVIDER_LOOKUP_UNKNOWN",
            {"exception_type": "StaleConcurrentWorker"},
        )

        self.assertEqual(observed.state, "TOKEN_DURABLE")
        self.assertEqual(observed.event_count, before.event_count)
        self.assertEqual(
            self.journal.get_request(record.request_id).event_count,
            before.event_count,
        )
        self.assertEqual(self.journal.verify_integrity(record.request_id), 1)

    def test_get_request_verifies_row_and_audit_chain_in_one_snapshot(self):
        record = self._reserve("read-snapshot")
        original = self.journal._verify_integrity_locked
        observed = []

        def inspect_snapshot(request_id=None):
            observed.append(self.journal._db.in_transaction)
            return original(request_id)

        self.journal._verify_integrity_locked = inspect_snapshot
        try:
            loaded = self.journal.get_request(record.request_id)
        finally:
            self.journal._verify_integrity_locked = original

        self.assertEqual(loaded.request_id, record.request_id)
        self.assertTrue(observed)
        self.assertTrue(all(observed))

    def test_two_concurrent_c2_workers_converge_through_stable_lookup(self):
        record = self._reserve("parallel-c2", capability=ProviderCapability.C2_DURABLE_LOOKUP)
        second_journal = SQLiteTimeAuthorityJournal(
            self.directory / "ta-journal.sqlite3",
            authority_id=AUTHORITY_ID,
            authority_epoch=AUTHORITY_EPOCH,
            authority_cluster_id=AUTHORITY_CLUSTER_ID,
        )
        second_service = TimeAuthorityReferenceService(second_journal, self.archive)
        provider = self._provider(ProviderCapability.C2_DURABLE_LOOKUP)
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(
                    lambda service: service.advance(record.request_id, provider),
                    (self.service, second_service),
                ))
            self.assertEqual({item.state for item in results}, {"TOKEN_DURABLE"})
            self.assertEqual(provider.issue_count, 1)
        finally:
            second_journal.close()

    def test_c3_provider_exposes_no_durable_lookup(self):
        record = self._reserve("c3-no-lookup", capability=ProviderCapability.C3_RAW_RFC3161)
        provider = self._provider(ProviderCapability.C3_RAW_RFC3161)
        self.assertEqual(provider.lookup(record), ("UNSUPPORTED", None))

    def test_profile_revision_mismatch_fails_closed_before_provider_issue(self):
        record = self._reserve("profile-mismatch")
        wrong_provider = self._provider(
            ProviderCapability.C1_NATIVE_IDEMPOTENCY,
            profile_id="different-profile",
            revision=99,
        )
        with self.assertRaises(TimeAuthorityGenerationMismatch):
            self.service.advance(record.request_id, wrong_provider)
        self.assertEqual(wrong_provider.issue_count, 0)
        self.assertEqual(
            self.journal.get_request(record.request_id).state,
            "SUBMISSION_UNKNOWN",
        )

    def test_authority_epoch_mismatch_cannot_read_or_recover_request(self):
        record = self._reserve("epoch-mismatch")
        with self.assertRaises(TimeAuthorityGenerationMismatch):
            self.journal.get_request(
                record.request_id, expected_authority_epoch=AUTHORITY_EPOCH + 1
            )

    def test_opening_journal_under_a_different_epoch_is_rejected(self):
        self._reserve("epoch-reopen")
        self.journal.close()
        with self.assertRaises(TimeAuthorityGenerationMismatch):
            SQLiteTimeAuthorityJournal(
                self.directory / "ta-journal.sqlite3",
                authority_id=AUTHORITY_ID,
                authority_epoch=AUTHORITY_EPOCH + 1,
                authority_cluster_id=AUTHORITY_CLUSTER_ID,
            )

    def test_invalid_token_nonce_quarantines_request_before_archive(self):
        record = self._reserve("invalid-token-nonce")
        provider = InvalidNonceProvider(
            self.directory / "invalid-token-provider.sqlite3",
            capability=ProviderCapability.C1_NATIVE_IDEMPOTENCY,
            provider_profile_id=PROVIDER_PROFILE_ID,
            provider_profile_revision=PROVIDER_PROFILE_REVISION,
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "nonce"):
            self.service.advance(record.request_id, provider)
        self.assertEqual(
            self.journal.get_request(record.request_id).state,
            "QUARANTINED",
        )
        self.assertEqual(list((self.directory / "evidence").glob("*.token")), [])

    def test_journal_event_tampering_is_detected(self):
        record = self._reserve("journal-tamper")
        self.journal._db.execute("DROP TRIGGER ta_events_no_update")
        self.journal._db.execute(
            "UPDATE ta_events SET details_json=? WHERE request_id=? AND sequence=1",
            (b'{"request_digest":"' + b"0" * 64 + b'"}', record.request_id),
        )
        with self.assertRaises(TimeAuthorityIntegrityError):
            self.journal.verify_integrity(record.request_id)

    def test_journal_event_deletion_is_detected(self):
        record = self._reserve("journal-delete-event")
        self.journal._db.execute("DROP TRIGGER ta_events_no_delete")
        self.journal._db.execute(
            "DELETE FROM ta_events WHERE request_id=? AND sequence=1",
            (record.request_id,),
        )
        with self.assertRaises(TimeAuthorityIntegrityError):
            self.journal.verify_integrity(record.request_id)

    def test_get_evidence_requires_token_durable(self):
        record = self._reserve("evidence-not-ready")
        with self.assertRaises(TimeAuthorityUnknown):
            self.service.get_time_evidence(record.request_id)

    def test_durable_evidence_is_exact_original_byte_sequence(self):
        record = self._reserve("exact-byte-sequence")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        durable = self.service.advance(record.request_id, provider)
        token = self.service.get_time_evidence(record.request_id)
        self.assertEqual(token, provider.lookup(durable)[1])
        self.assertEqual(len(token), len(self.service.archive.read(durable.archive_ref)))
        self.assertEqual(durable.token_digest, durable.archive_ref)

    def test_repeated_advance_after_token_durable_does_not_issue_again(self):
        record = self._reserve("durable-repeat")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        first = self.service.advance(record.request_id, provider)
        second = self.service.advance(record.request_id, provider)
        self.assertEqual(first.state, "TOKEN_DURABLE")
        self.assertEqual(second.state, "TOKEN_DURABLE")
        self.assertEqual(provider.issue_count, 1)

    def test_provider_stable_operation_id_cannot_bind_different_digest(self):
        context = make_context("provider-key-conflict")
        first = self.journal.reserve(context, b"original-tsq")
        second_journal = SQLiteTimeAuthorityJournal(
            self.directory / "alternate-journal.sqlite3",
            authority_id=AUTHORITY_ID,
            authority_epoch=AUTHORITY_EPOCH,
            authority_cluster_id=AUTHORITY_CLUSTER_ID,
        )
        try:
            second = second_journal.reserve(context, b"different-tsq")
            provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
            provider.submit(first)
            with self.assertRaises(TimeAuthorityConflict):
                provider.submit(second)
        finally:
            second_journal.close()

    def test_content_addressed_archive_detects_post_write_corruption(self):
        record = self._reserve("archive-tamper")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        durable = self.service.advance(record.request_id, provider)
        path = self.directory / "evidence" / f"{durable.archive_ref}.token"
        path.write_bytes(b"tampered-token")
        with self.assertRaises(TimeAuthorityIntegrityError):
            self.service.get_time_evidence(record.request_id)

    def test_event_chain_survives_multiple_state_and_recovery_events(self):
        record = self._reserve("event-chain")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        self.service.advance(
            record.request_id, provider, lose_response_after_issue=True
        )
        self.service.recover(record.request_id, provider)
        final = self.journal.get_request(record.request_id)
        self.assertEqual(final.state, "TOKEN_DURABLE")
        self.assertGreaterEqual(final.event_count, 4)
        self.assertEqual(self.journal.verify_integrity(record.request_id), 1)


    def test_pending_request_cannot_downgrade_from_c1_to_c3(self):
        record = self._reserve("no-capability-downgrade")
        c1 = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        with self.assertRaises(SimulatedTimeAuthorityCrash):
            self.service.advance(
                record.request_id, c1, crash_at="after_begin_before_send"
            )
        c3 = self._provider(ProviderCapability.C3_RAW_RFC3161)
        with self.assertRaises(TimeAuthorityGenerationMismatch):
            self.service.recover(record.request_id, c3)
        self.assertEqual(c3.issue_count, 0)
        recovered = self.service.recover(record.request_id, c1)
        self.assertEqual(recovered.state, "TOKEN_DURABLE")
        self.assertEqual(c1.issue_count, 1)

    def test_provider_epoch_mismatch_fails_closed_before_provider_issue(self):
        record = self._reserve("provider-epoch-mismatch", provider_epoch=1)
        wrong_epoch_provider = self._provider(
            ProviderCapability.C1_NATIVE_IDEMPOTENCY, provider_epoch=2
        )
        with self.assertRaises(TimeAuthorityGenerationMismatch):
            self.service.advance(record.request_id, wrong_epoch_provider)
        self.assertEqual(wrong_epoch_provider.issue_count, 0)
        self.assertEqual(
            self.journal.get_request(record.request_id).state,
            "SUBMISSION_UNKNOWN",
        )

    def test_c3_durable_token_does_not_claim_a_provider_operation_handle(self):
        record = self._reserve(
            "c3-no-provider-handle",
            capability=ProviderCapability.C3_RAW_RFC3161,
        )
        c3 = self._provider(ProviderCapability.C3_RAW_RFC3161)
        durable = self.service.advance(record.request_id, c3)
        self.assertEqual(durable.state, "TOKEN_DURABLE")
        self.assertEqual(durable.provider_operation_ref, "")

    def test_journal_durable_token_metadata_tampering_is_detected(self):
        record = self._reserve("durable-row-tamper")
        provider = self._provider(ProviderCapability.C1_NATIVE_IDEMPOTENCY)
        durable = self.service.advance(record.request_id, provider)
        self.journal._db.execute(
            "UPDATE ta_requests SET token_digest=? WHERE request_id=?",
            ("0" * 64, durable.request_id),
        )
        with self.assertRaises(TimeAuthorityIntegrityError):
            self.journal.verify_integrity(durable.request_id)


if __name__ == "__main__":
    unittest.main()
