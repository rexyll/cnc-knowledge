#!/usr/bin/env python3
"""Adapter from the Round109 local service model to the Round107 witness protocol.

Optional Round110 journal integration persists exact client requests before send.
Both service and adapter remain local reference models, not production authorities.
"""
from __future__ import annotations

import base64
import hashlib
import json
import uuid
from typing import Callable, Mapping

import rfc8785

from scripts.spare_parts_provider_grant_floor_witness_external_anchor import (
    AnchorCheckpoint,
    ExternalAnchorError,
    PendingAnchorTransition,
)
from scripts.spare_parts_provider_grant_floor_witness_monotonicity import (
    MonotonicityRecord,
)
from scripts.spare_parts_provider_grant_floor_witness_request_journal import (
    RequestJournalConflict,
    SQLiteClientRequestJournal,
)
from scripts.spare_parts_provider_grant_floor_witness_service import (
    InMemoryMonotonicityWitnessService,
    RequestResult,
    WitnessConflict,
    WitnessNotFound,
    WitnessUnavailable,
    verify_service_receipt,
)


class MonotonicityWitnessServiceAdapter:
    """Implement Round107 MonotonicityWitness over the local Round109 service fake."""

    def __init__(
        self,
        service: InMemoryMonotonicityWitnessService,
        *,
        trusted_public_key: bytes,
        expected_service_id: str,
        expected_service_epoch: int,
        expected_key_id: str,
        request_id_factory: Callable[[], str] | None = None,
        request_journal: SQLiteClientRequestJournal | None = None,
    ) -> None:
        self.service = service
        self.trusted_public_key = trusted_public_key
        self.expected_service_id = expected_service_id
        self.expected_service_epoch = expected_service_epoch
        self.expected_key_id = expected_key_id
        self._request_id_factory = request_id_factory or (lambda: uuid.uuid4().hex)
        self.request_journal = request_journal
        self._service_digests: dict[tuple[str, str, int, str], str] = {}
        self._pending_request_ids: dict[tuple[str, str, str, str], str] = {}

    @staticmethod
    def _state(
        checkpoint: AnchorCheckpoint,
        pending: PendingAnchorTransition | None,
    ) -> dict[str, str | None]:
        if pending is not None and (
            pending.verified.witness_id != checkpoint.witness_id
            or pending.verified.namespace_id != checkpoint.namespace_id
        ):
            raise ExternalAnchorError("pending transition identity does not match checkpoint")
        return {
            "checkpoint_digest": checkpoint.checkpoint_digest,
            "pending_transition_id": pending.transition_id if pending else None,
            "pending_attestation_digest": pending.attestation_digest if pending else None,
            "pending_expected_checkpoint_digest": pending.expected_checkpoint_digest if pending else None,
        }

    @staticmethod
    def _record(record) -> MonotonicityRecord:
        state = record.state
        state_fields = {
            "checkpoint_digest": state["checkpoint_digest"],
            "pending_transition_id": state["pending_transition_id"],
            "pending_attestation_digest": state["pending_attestation_digest"],
            "pending_expected_checkpoint_digest": state["pending_expected_checkpoint_digest"],
        }
        state_payload = json.dumps(
            state_fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        state_digest = hashlib.sha256(
            b"cnc-anchor-monotonicity-state-v1\x00" + state_payload
        ).hexdigest()
        record_fields = {
            "witness_id": record.witness_id, "namespace_id": record.namespace_id,
            "sequence": record.sequence, "checkpoint_digest": state["checkpoint_digest"],
            "pending_transition_id": state["pending_transition_id"],
            "pending_attestation_digest": state["pending_attestation_digest"],
            "state_digest": state_digest,
            "previous_record_digest": record.previous_record_digest,
        }
        record_payload = json.dumps(
            record_fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        protocol_digest = hashlib.sha256(
            b"cnc-anchor-monotonicity-record-v1\x00" + record_payload
        ).hexdigest()
        return MonotonicityRecord(
            witness_id=record.witness_id,
            namespace_id=record.namespace_id,
            sequence=record.sequence,
            checkpoint_digest=state["checkpoint_digest"],
            pending_transition_id=state["pending_transition_id"],
            pending_attestation_digest=state["pending_attestation_digest"],
            state_digest=state_digest,
            previous_record_digest=record.previous_record_digest,
            record_digest=protocol_digest,
        )

    def _request_id(
        self, operation: str, witness_id: str, namespace_id: str,
        payload: Mapping[str, object], request_digest: str,
    ) -> str:
        if self.request_journal is not None:
            prior = self.request_journal.find_request(
                operation=operation, witness_id=witness_id,
                namespace_id=namespace_id, payload=payload,
            )
            if prior is not None:
                if prior.state == "REJECTED":
                    raise RequestJournalConflict("this exact request is terminally rejected in the journal")
                request_id = prior.request_id
            else:
                request_id = self._request_id_factory()
            saved = self.request_journal.prepare_request(
                request_id=request_id, operation=operation, witness_id=witness_id,
                namespace_id=namespace_id, payload=payload,
            )
            if saved.request_digest != request_digest:
                raise ExternalAnchorError("durable journal request digest differs from service request digest")
            return request_id

        key = (operation, witness_id, namespace_id, request_digest)
        request_id = self._pending_request_ids.get(key)
        if request_id is None:
            request_id = self._request_id_factory()
            self._pending_request_ids[key] = request_id
        return request_id

    @staticmethod
    def _receipt_digest(result: RequestResult) -> str:
        payload = {
            "claims": result.receipt.claims,
            "key_id": result.receipt.key_id,
            "signature_base64": base64.b64encode(result.receipt.signature).decode("ascii"),
        }
        return hashlib.sha256(
            b"cnc-client-request-journal-receipt-v1\x00" + rfc8785.dumps(payload)
        ).hexdigest()

    def _journal_mark_unknown(self, request_id: str, reason: str) -> None:
        if self.request_journal is None:
            return
        item = self.request_journal.get_request(request_id)
        if item.state == "PENDING":
            self.request_journal.mark_outcome_unknown(request_id, reason=reason)

    def _journal_authorize_retry(self, request_id: str) -> None:
        if self.request_journal is None:
            return
        item = self.request_journal.get_request(request_id)
        if item.state == "OUTCOME_UNKNOWN":
            self.request_journal.authorize_exact_retry(
                request_id, service_proved_not_committed=True,
            )

    def _journal_mark_committed(self, request_id: str, result: RequestResult) -> None:
        if self.request_journal is not None:
            self.request_journal.mark_committed(
                request_id, receipt_digest=self._receipt_digest(result),
            )

    def _journal_mark_rejected(self, request_id: str, reason: str) -> None:
        if self.request_journal is None:
            return
        item = self.request_journal.get_request(request_id)
        if item.state in {"PENDING", "OUTCOME_UNKNOWN"}:
            self.request_journal.mark_rejected(request_id, reason=reason)

    def _accept(self, result: RequestResult, *, request_id: str, request_digest: str,
                operation: str, witness_id: str, namespace_id: str,
                expected_sequence: int, expected_previous_digest: str,
                expected_state: dict[str, str | None]) -> MonotonicityRecord:
        claims = verify_service_receipt(
            result.receipt,
            trusted_public_key=self.trusted_public_key,
            expected_service_id=self.expected_service_id,
            expected_service_epoch=self.expected_service_epoch,
            expected_key_id=self.expected_key_id,
            expected_request_id=request_id,
            expected_request_digest=request_digest,
        )
        if (claims["operation"] != operation or claims["witness_id"] != witness_id
                or claims["namespace_id"] != namespace_id
                or claims["sequence"] != expected_sequence
                or claims["previous_record_digest"] != expected_previous_digest
                or result.record.state != expected_state
                or result.record.record_digest != claims["record_digest"]):
            raise ExternalAnchorError("service receipt/result does not match the requested Witness transition")
        protocol_record = self._record(result.record)
        self._service_digests[(
            protocol_record.witness_id, protocol_record.namespace_id,
            protocol_record.sequence, protocol_record.record_digest,
        )] = result.record.record_digest
        return protocol_record

    def _recover(self, request_id: str, request_digest: str, **expected):
        result = self.service.get_request(
            request_id,
            expected_service_id=self.expected_service_id,
            expected_service_epoch=self.expected_service_epoch,
        )
        record = self._accept(
            result, request_id=request_id, request_digest=request_digest, **expected
        )
        self._journal_mark_committed(request_id, result)
        return record

    def _invoke_with_recovery(
        self, invoke, *, request_id: str, request_digest: str, **expected,
    ) -> MonotonicityRecord:
        if self.request_journal is not None:
            try:
                prior = self.service.get_request(
                    request_id,
                    expected_service_id=self.expected_service_id,
                    expected_service_epoch=self.expected_service_epoch,
                )
            except WitnessNotFound:
                pass
            except WitnessUnavailable as exc:
                self._journal_mark_unknown(request_id, str(exc))
                raise
            else:
                try:
                    recovered = self._accept(
                        prior, request_id=request_id, request_digest=request_digest, **expected
                    )
                except Exception:
                    self._journal_mark_unknown(
                        request_id, "GetRequest returned a result that failed receipt/trust validation"
                    )
                    raise
                self._journal_mark_committed(request_id, prior)
                return recovered
        try:
            result = invoke()
        except WitnessConflict as exc:
            self._journal_mark_rejected(request_id, str(exc))
            raise
        except WitnessUnavailable as first_error:
            self._journal_mark_unknown(request_id, str(first_error))
            try:
                return self._recover(request_id, request_digest, **expected)
            except WitnessNotFound:
                # Linearizable GetRequest proved non-commit: authorize exact replay.
                self._journal_authorize_retry(request_id)
                try:
                    result = invoke()
                except WitnessConflict as exc:
                    self._journal_mark_rejected(request_id, str(exc))
                    raise
                except WitnessUnavailable as second_error:
                    self._journal_mark_unknown(request_id, str(second_error))
                    try:
                        return self._recover(request_id, request_digest, **expected)
                    except WitnessNotFound:
                        self._journal_authorize_retry(request_id)
                        raise second_error
        record = self._accept(
            result, request_id=request_id, request_digest=request_digest, **expected
        )
        self._journal_mark_committed(request_id, result)
        return record

    def initialize(
        self,
        checkpoint: AnchorCheckpoint,
        pending: PendingAnchorTransition | None,
    ) -> MonotonicityRecord:
        state = self._state(checkpoint, pending)
        payload = {"expected_absent": True, "state": state}
        request_digest = self.service._request_digest(
            "Initialize", checkpoint.witness_id, checkpoint.namespace_id, payload,
        )
        request_id = self._request_id(
            "Initialize", checkpoint.witness_id, checkpoint.namespace_id,
            payload, request_digest,
        )
        result = self._invoke_with_recovery(
            lambda: self.service.initialize(
                checkpoint.witness_id, checkpoint.namespace_id, state,
                request_id=request_id, expected_absent=True,
                expected_service_id=self.expected_service_id,
                expected_service_epoch=self.expected_service_epoch,
            ),
            request_id=request_id, request_digest=request_digest,
            operation="Initialize", witness_id=checkpoint.witness_id,
            namespace_id=checkpoint.namespace_id, expected_sequence=0,
            expected_previous_digest="0" * 64, expected_state=state,
        )
        self._pending_request_ids.pop(
            ("Initialize", checkpoint.witness_id, checkpoint.namespace_id, request_digest), None
        )
        return result

    def read(self, witness_id: str, namespace_id: str) -> MonotonicityRecord:
        service_record = self.service.get_head(
            witness_id, namespace_id,
            expected_service_id=self.expected_service_id,
            expected_service_epoch=self.expected_service_epoch,
        )
        protocol_record = self._record(service_record)
        self._service_digests[(
            protocol_record.witness_id, protocol_record.namespace_id,
            protocol_record.sequence, protocol_record.record_digest,
        )] = service_record.record_digest
        return protocol_record

    def advance(
        self,
        expected_sequence: int,
        expected_record_digest: str,
        checkpoint: AnchorCheckpoint,
        pending: PendingAnchorTransition | None,
    ) -> MonotonicityRecord:
        state = self._state(checkpoint, pending)
        mapping_key = (
            checkpoint.witness_id, checkpoint.namespace_id,
            expected_sequence, expected_record_digest,
        )
        service_expected_digest = self._service_digests.get(mapping_key)
        if service_expected_digest is None and self.request_journal is not None:
            prior = self.request_journal.find_advance_request(
                witness_id=checkpoint.witness_id, namespace_id=checkpoint.namespace_id,
                expected_sequence=expected_sequence, next_state=state,
            )
            if prior is not None:
                stored_request = json.loads(prior.canonical_request.decode("utf-8"))
                service_expected_digest = stored_request["payload"]["expected_record_digest"]
                historical = self.service.get_record(
                    checkpoint.witness_id, checkpoint.namespace_id, expected_sequence,
                    expected_service_id=self.expected_service_id,
                    expected_service_epoch=self.expected_service_epoch,
                )
                observed = self._record(historical)
                if observed.record_digest != expected_record_digest:
                    raise ExternalAnchorError("journaled AdvanceCAS does not match the Round107 expected record")
                self._service_digests[mapping_key] = service_expected_digest
        if service_expected_digest is None:
            current = self.service.get_head(
                checkpoint.witness_id, checkpoint.namespace_id,
                expected_service_id=self.expected_service_id,
                expected_service_epoch=self.expected_service_epoch,
            )
            observed = self._record(current)
            if observed.sequence != expected_sequence or observed.record_digest != expected_record_digest:
                raise ExternalAnchorError("Round107 expected head does not match the local service head")
            service_expected_digest = current.record_digest
            self._service_digests[mapping_key] = service_expected_digest
        payload = {
            "expected_sequence": expected_sequence,
            "expected_record_digest": service_expected_digest,
            "next_state": state,
        }
        request_digest = self.service._request_digest(
            "AdvanceCAS", checkpoint.witness_id, checkpoint.namespace_id, payload,
        )
        request_id = self._request_id(
            "AdvanceCAS", checkpoint.witness_id, checkpoint.namespace_id,
            payload, request_digest,
        )
        result = self._invoke_with_recovery(
            lambda: self.service.advance_cas(
                checkpoint.witness_id, checkpoint.namespace_id,
                expected_sequence=expected_sequence,
                expected_record_digest=service_expected_digest,
                next_state=state, request_id=request_id,
                expected_service_id=self.expected_service_id,
                expected_service_epoch=self.expected_service_epoch,
            ),
            request_id=request_id, request_digest=request_digest,
            operation="AdvanceCAS", witness_id=checkpoint.witness_id,
            namespace_id=checkpoint.namespace_id, expected_sequence=expected_sequence + 1,
            expected_previous_digest=service_expected_digest, expected_state=state,
        )
        self._pending_request_ids.pop(
            ("AdvanceCAS", checkpoint.witness_id, checkpoint.namespace_id, request_digest), None
        )
        return result


__all__ = ["MonotonicityWitnessServiceAdapter"]
