#!/usr/bin/env python3
"""Local-only bridge from the legacy SQLite synthetic Provider to ProviderAdapter.

Proofs and identities in this module are fixtures, not cryptographic provider
attestations or externally meaningful consistency proofs. No network or vendor
SDK is used.
"""
from __future__ import annotations

import hashlib
import json

from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    ProviderCapability,
    SyntheticTimeStampProvider,
    TimeAuthorityConflict,
    TimeAuthorityGenerationMismatch,
    TimeAuthorityIntegrityError,
    TimeAuthorityRequestRecord,
    SQLiteTimeAuthorityJournal,
    _operation_id,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_contract import (
    ProviderAdapterGenerationMismatch,
    ProviderConsistencyLevel,
    ProviderLookupResult,
    ProviderNotAcceptedProof,
    ProviderOperationKey,
    ProviderOperationStatus,
    ProviderSubmission,
)

_LOCAL_PROOF_SIGNATURE = b"LOCAL-SYNTHETIC-PROOF-NOT-CRYPTOGRAPHIC"


class SyntheticSQLiteProviderAdapter:
    """Adapt one local synthetic provider to the provider-neutral Protocol."""

    local_only = True

    def __init__(
        self, provider: SyntheticTimeStampProvider, journal: SQLiteTimeAuthorityJournal
    ) -> None:
        self.provider = provider
        self.journal = journal

    @property
    def capability(self) -> ProviderCapability:
        return self.provider.capability

    @staticmethod
    def _label(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]

    def operation_key_for(
        self, record: TimeAuthorityRequestRecord
    ) -> ProviderOperationKey:
        context = record.context
        self.provider._check_profile(context)
        return ProviderOperationKey(
            client_request_id=record.request_id,
            provider_service_id=f"local-{self._label(context.provider_profile_id)}",
            provider_namespace=(
                f"local-{self._label(context.authority_id + ':' + context.authority_cluster_id)}"
            ),
            tenant_id=f"local-{self._label(context.authority_id)}",
            provider_epoch=context.provider_epoch,
            operation_id=_operation_id(context),
            request_digest=record.request_digest,
            profile_id=context.provider_profile_id,
            profile_revision=context.provider_profile_revision,
        )

    def _record_for_key(self, key: ProviderOperationKey) -> TimeAuthorityRequestRecord:
        record = self.journal.get_request(key.client_request_id)
        expected = self.operation_key_for(record)
        if expected != key:
            if (
                expected.provider_epoch != key.provider_epoch
                or expected.provider_service_id != key.provider_service_id
                or expected.provider_namespace != key.provider_namespace
                or expected.tenant_id != key.tenant_id
            ):
                raise ProviderAdapterGenerationMismatch(
                    "local adapter key belongs to another service, tenant, namespace, or epoch"
                )
            raise TimeAuthorityConflict(
                "local adapter operation key does not match the reserved TA request"
            )
        return record

    def _validate_submission(
        self, submission: ProviderSubmission
    ) -> TimeAuthorityRequestRecord:
        record = self._record_for_key(submission.key)
        if submission.request_bytes != record.request_der:
            raise TimeAuthorityIntegrityError(
                "ProviderSubmission bytes differ from journal's exact reserved bytes"
            )
        if hashlib.sha256(record.request_der).hexdigest() != submission.request_bytes_sha256:
            raise TimeAuthorityIntegrityError(
                "ProviderSubmission byte digest differs from reserved request bytes"
            )
        return record

    def submit(self, submission: ProviderSubmission) -> bytes:
        return self.provider.submit(self._validate_submission(submission))

    def submit_with_fault(
        self,
        submission: ProviderSubmission,
        *,
        lose_response_after_issue: bool,
    ) -> bytes:
        """Local test-only fault hook; deliberately absent from production Protocol."""
        return self.provider.submit(
            self._validate_submission(submission),
            lose_response_after_issue=lose_response_after_issue,
        )

    @staticmethod
    def _proof_payload(key: ProviderOperationKey) -> bytes:
        fields = {
            "kind": "LOCAL_SYNTHETIC_NOT_ACCEPTED",
            "client_request_id": key.client_request_id,
            "provider_service_id": key.provider_service_id,
            "provider_namespace": key.provider_namespace,
            "tenant_id": key.tenant_id,
            "provider_epoch": key.provider_epoch,
            "operation_id": key.operation_id,
            "request_digest": key.request_digest,
            "profile_id": key.profile_id,
            "profile_revision": key.profile_revision,
        }
        return json.dumps(fields, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def lookup(self, key: ProviderOperationKey) -> ProviderLookupResult:
        record = self._record_for_key(key)
        status, token_bytes = self.provider.lookup(record)
        if status == "ISSUED" and token_bytes is not None:
            return ProviderLookupResult(
                key=key, status=ProviderOperationStatus.ISSUED, token_bytes=token_bytes
            )
        if status == "NOT_ACCEPTED" and token_bytes is None:
            payload = self._proof_payload(key)
            proof = ProviderNotAcceptedProof(
                key=key,
                consistency_level=ProviderConsistencyLevel.LINEARIZABLE,
                ledger_revision=f"sqlite-local-{hashlib.sha256(payload).hexdigest()[:16]}",
                evidence_payload=payload,
                signature=_LOCAL_PROOF_SIGNATURE,
            )
            return ProviderLookupResult(
                key=key,
                status=ProviderOperationStatus.NOT_ACCEPTED,
                not_accepted_proof=proof,
                provider_code="LOCAL_SQLITE_SYNTHETIC_NOT_ACCEPTED",
            )
        return ProviderLookupResult(
            key=key,
            status=ProviderOperationStatus.UNKNOWN,
            provider_code=f"LOCAL_SYNTHETIC_{status}",
        )

    def verify_not_accepted(self, proof: ProviderNotAcceptedProof) -> bool:
        """Verify a fixture marker only, never a production signature."""
        if proof.consistency_level != ProviderConsistencyLevel.LINEARIZABLE:
            return False
        if proof.signature != _LOCAL_PROOF_SIGNATURE:
            return False
        if proof.evidence_payload != self._proof_payload(proof.key):
            return False
        revision = f"sqlite-local-{hashlib.sha256(proof.evidence_payload).hexdigest()[:16]}"
        return proof.ledger_revision == revision


__all__ = ["SyntheticSQLiteProviderAdapter"]
