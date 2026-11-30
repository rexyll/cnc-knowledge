#!/usr/bin/env python3
"""Crash-recoverable client coordinator for the local Round110 request journal.

This is an integration-test helper over the volatile Round109 service fake. It
is not a production network client or independently trusted authority.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Mapping

import rfc8785

from scripts.spare_parts_provider_grant_floor_witness_request_journal import (
    JournalRequest,
    RequestJournalConflict,
    RequestJournalError,
    SQLiteClientRequestJournal,
)
from scripts.spare_parts_provider_grant_floor_witness_service import (
    InMemoryMonotonicityWitnessService,
    RequestResult,
    WitnessConflict,
    WitnessIntegrityError,
    WitnessNotFound,
    WitnessServiceError,
    WitnessUnavailable,
    RECORD_DOMAIN,
    STATE_DOMAIN,
    verify_service_receipt,
)


@dataclass(frozen=True)
class PinnedServiceTrust:
    service_id: str
    service_epoch: int
    key_id: str
    public_key: bytes
    trust_revision: int
    policy_revision: int


class DurableWitnessClient:
    """Persist-before-send client with GetRequest-first unknown-outcome recovery."""

    def __init__(
        self,
        journal: SQLiteClientRequestJournal,
        service: InMemoryMonotonicityWitnessService,
        *,
        trust: PinnedServiceTrust,
    ) -> None:
        self.journal = journal
        self.service = service
        self.trust = trust

    @staticmethod
    def _decode(item: JournalRequest) -> dict[str, Any]:
        try:
            value = json.loads(item.canonical_request.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise RequestJournalError("stored canonical request cannot be decoded") from exc
        if not isinstance(value, dict) or set(value) != {
            "format", "operation", "witness_id", "namespace_id", "payload"
        }:
            raise RequestJournalError("stored canonical request fields are invalid")
        if (value["operation"] != item.operation or value["witness_id"] != item.witness_id
                or value["namespace_id"] != item.namespace_id):
            raise RequestJournalError("stored request columns do not match canonical bytes")
        return value

    def _send_exact(self, item: JournalRequest) -> RequestResult:
        request = self._decode(item)
        payload = request["payload"]
        calculated = self.service._request_digest(
            item.operation, item.witness_id, item.namespace_id, payload
        )
        if calculated != item.request_digest:
            raise RequestJournalError("stored request digest does not match service canonical digest")
        if item.operation == "Initialize":
            if payload.get("expected_absent") is not True or set(payload) != {"expected_absent", "state"}:
                raise RequestJournalError("stored Initialize payload is invalid")
            return self.service.initialize(
                item.witness_id, item.namespace_id, payload["state"],
                request_id=item.request_id, expected_absent=True,
                expected_service_id=self.trust.service_id,
                expected_service_epoch=self.trust.service_epoch,
            )
        if item.operation == "AdvanceCAS":
            if set(payload) != {"expected_sequence", "expected_record_digest", "next_state"}:
                raise RequestJournalError("stored AdvanceCAS payload is invalid")
            return self.service.advance_cas(
                item.witness_id, item.namespace_id,
                expected_sequence=payload["expected_sequence"],
                expected_record_digest=payload["expected_record_digest"],
                next_state=payload["next_state"], request_id=item.request_id,
                expected_service_id=self.trust.service_id,
                expected_service_epoch=self.trust.service_epoch,
            )
        raise RequestJournalError("unsupported stored operation")

    def _verify_and_commit(self, item: JournalRequest, result: RequestResult) -> JournalRequest:
        try:
            claims = verify_service_receipt(
                result.receipt,
                trusted_public_key=self.trust.public_key,
                expected_service_id=self.trust.service_id,
                expected_service_epoch=self.trust.service_epoch,
                expected_key_id=self.trust.key_id,
                expected_request_id=item.request_id,
                expected_request_digest=item.request_digest,
            )
            record = result.record
            state_digest = hashlib.sha256(
                STATE_DOMAIN + rfc8785.dumps(record.state)
            ).hexdigest()
            record_fields = {
                "format": record.format, "witness_id": record.witness_id,
                "namespace_id": record.namespace_id, "service_epoch": record.service_epoch,
                "sequence": record.sequence, "state": record.state,
                "state_digest": record.state_digest,
                "previous_record_digest": record.previous_record_digest,
                "commit_index": record.commit_index,
            }
            record_digest = hashlib.sha256(
                RECORD_DOMAIN + rfc8785.dumps(record_fields)
            ).hexdigest()
            if (
                result.request_id != item.request_id
                or result.request_digest != item.request_digest
                or claims["operation"] != item.operation
                or claims["witness_id"] != item.witness_id
                or claims["namespace_id"] != item.namespace_id
                or claims["trust_revision"] != self.trust.trust_revision
                or claims["policy_revision"] != self.trust.policy_revision
                or record.record_digest != claims["record_digest"]
                or record.witness_id != item.witness_id
                or record.namespace_id != item.namespace_id
                or record.service_epoch != self.trust.service_epoch
                or record.sequence != claims["sequence"]
                or record.previous_record_digest != claims["previous_record_digest"]
                or record.commit_index != claims["commit_index"]
                or record.state_digest != state_digest
                or record.record_digest != record_digest
            ):
                raise WitnessIntegrityError("service record, receipt or pinned trust context does not match journal request")
        except WitnessIntegrityError:
            self._mark_unknown_if_pending(item, "service outcome exists but receipt/trust verification failed")
            raise
        receipt_digest = hashlib.sha256(result.receipt.signature).hexdigest()
        return self.journal.mark_committed(item.request_id, receipt_digest=receipt_digest)

    def _mark_unknown_if_pending(self, item: JournalRequest, reason: str) -> JournalRequest:
        current = self.journal.get_request(item.request_id)
        if current.state == "PENDING":
            return self.journal.mark_outcome_unknown(item.request_id, reason=reason)
        return current

    def recover_request(self, request_id: str) -> JournalRequest:
        """Recover one PENDING/OUTCOME_UNKNOWN request; retry only after GetRequest proves absence."""
        self.journal.verify_integrity(request_id)
        item = self.journal.get_request(request_id)
        if item.state in {"COMMITTED", "REJECTED"}:
            return item
        try:
            result = self.service.get_request(
                item.request_id,
                expected_service_id=self.trust.service_id,
                expected_service_epoch=self.trust.service_epoch,
            )
        except WitnessNotFound:
            pass
        except WitnessUnavailable:
            self._mark_unknown_if_pending(item, "service unavailable during GetRequest")
            raise
        else:
            return self._verify_and_commit(item, result)

        current = self.journal.get_request(item.request_id)
        if current.state == "OUTCOME_UNKNOWN":
            try:
                current = self.journal.authorize_exact_retry(
                    item.request_id, service_proved_not_committed=True
                )
            except RequestJournalConflict:
                # Another client process may have advanced the same immutable
                # request while this process was handling GetRequest.
                current = self.journal.get_request(item.request_id)
                if current.state in {"COMMITTED", "REJECTED"}:
                    return current
                if current.state != "PENDING":
                    raise
        try:
            result = self._send_exact(current)
        except WitnessConflict as exc:
            return self.journal.mark_rejected(item.request_id, reason=str(exc))
        except WitnessUnavailable:
            self._mark_unknown_if_pending(current, "service unavailable during exact retry")
            raise
        except WitnessServiceError:
            raise
        return self._verify_and_commit(current, result)

    def submit(
        self,
        *,
        request_id: str,
        operation: str,
        witness_id: str,
        namespace_id: str,
        payload: Mapping[str, Any],
    ) -> JournalRequest:
        item = self.journal.prepare_request(
            request_id=request_id, operation=operation, witness_id=witness_id,
            namespace_id=namespace_id, payload=payload,
        )
        return self.recover_request(item.request_id)

    def recover_all(self) -> tuple[JournalRequest, ...]:
        recovered = []
        for item in self.journal.list_unresolved():
            recovered.append(self.recover_request(item.request_id))
        return tuple(recovered)


__all__ = ["DurableWitnessClient", "PinnedServiceTrust"]
