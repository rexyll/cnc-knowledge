#!/usr/bin/env python3
"""Typed, scope-isolated bridge from signed archive-head audit to Root commitments.

This module does NOT manufacture a Root/Continuity checkpoint or quorum
certificate. It verifies the archive witness audit and emits a typed commitment
payload for a real Root + Continuity append and quorum-certification workflow.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any, Mapping

import rfc8785

from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_head import (
    StatusProofArchiveHead,
    StatusProofArchiveHeadFloor,
    StatusProofArchiveHeadWitnessIntegrityError,
    StatusProofArchiveHeadWitnessTrustPin,
    verify_status_proof_archive_head_witness_receipt,
)

_ZERO = "0" * 64
_SCOPE_DOMAIN = b"cnc-status-archive-root-scope-v1\x00"
_COMMITMENT_DOMAIN = b"cnc-status-archive-root-commitment-v1\x00"
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")


class StatusArchiveRootBindingError(RuntimeError):
    """Archive audit cannot be safely mapped to an isolated Root namespace."""


@dataclass(frozen=True)
class StatusArchiveRootCommitment:
    """Immutable typed mapping from one verified archive head to one Root scope."""

    archive_scope_digest: str
    root_witness_id: str
    root_namespace_id: str
    root_namespace_generation: str
    archive_head: StatusProofArchiveHead
    previous_archive_head: StatusProofArchiveHead | None
    audit_sequence: int
    audit_event_digest: str
    publication_request_id: str
    publication_request_digest: str
    publication_operation: str
    commitment_digest: str

    def to_root_commitment_payload(self) -> dict[str, Any]:
        """Return the canonical business payload to append to Root/Continuity.

        A caller must append this payload to the actual Root and Continuity
        journals, obtain a quorum certificate, and only then submit that
        certificate to Root-of-Roots. This method does not do those operations.
        """
        return {
            "format": "cnc-status-archive-root-commitment-v1",
            "archive_scope_digest": self.archive_scope_digest,
            "root_witness_id": self.root_witness_id,
            "root_namespace_id": self.root_namespace_id,
            "root_namespace_generation": self.root_namespace_generation,
            "archive_head": self.archive_head.to_dict(),
            "previous_archive_head": (
                self.previous_archive_head.to_dict()
                if self.previous_archive_head is not None else None
            ),
            "audit_sequence": self.audit_sequence,
            "audit_event_digest": self.audit_event_digest,
            "publication_request_id": self.publication_request_id,
            "publication_request_digest": self.publication_request_digest,
            "publication_operation": self.publication_operation,
            "commitment_digest": self.commitment_digest,
        }


def _head(value: Any, field: str) -> StatusProofArchiveHead | None:
    if value is None:
        return None
    if not isinstance(value, Mapping) or set(value) != {
        "generation", "manifest_digest", "object_sha256"
    }:
        raise StatusArchiveRootBindingError(f"{field} fields are invalid")
    try:
        return StatusProofArchiveHead(
            generation=value["generation"],
            manifest_digest=value["manifest_digest"],
            object_sha256=value["object_sha256"],
        )
    except (TypeError, ValueError, StatusProofArchiveHeadWitnessIntegrityError) as exc:
        raise StatusArchiveRootBindingError(f"{field} is invalid") from exc


def _scope(pin: StatusProofArchiveHeadWitnessTrustPin) -> dict[str, Any]:
    return {
        "service_id": pin.service_id,
        "service_epoch": pin.service_epoch,
        "cluster_id": pin.cluster_id,
        "key_id": pin.key_id,
        "trust_revision": pin.trust_revision,
        "provider_id": pin.provider_id,
        "provider_account_id": pin.provider_account_id,
        "authority_id": pin.authority_id,
        "lookup_contract_id": pin.lookup_contract_id,
        "archive_id": pin.archive_id,
    }


def build_status_archive_root_commitment(
    audit_receipt: Mapping[str, Any] | bytes | str,
    pin: StatusProofArchiveHeadWitnessTrustPin,
    *,
    expected_nonce: str,
    minimum_head: StatusProofArchiveHeadFloor | None = None,
) -> StatusArchiveRootCommitment:
    """Verify signed GET_AUDIT and derive a deterministic, isolated Root binding.

    The complete signed audit chain is checked by the archive-head verifier.
    The latest event must be a valid INITIALIZE/ADVANCE_CAS with a contiguous
    generation and a previous-head value matching its operation semantics.
    """
    try:
        verified = verify_status_proof_archive_head_witness_receipt(
            audit_receipt,
            pin,
            expected_nonce=expected_nonce,
            expected_operation="GET_AUDIT",
            minimum_head=minimum_head,
        )
    except StatusProofArchiveHeadWitnessIntegrityError as exc:
        raise StatusArchiveRootBindingError("signed archive audit verification failed") from exc

    if verified.head is None or verified.event_sequence < 1:
        raise StatusArchiveRootBindingError("archive head audit is empty")
    receipt = dict(audit_receipt) if isinstance(audit_receipt, Mapping) else None
    if receipt is None:
        import json
        try:
            receipt = json.loads(
                audit_receipt.decode("utf-8") if isinstance(audit_receipt, bytes) else audit_receipt
            )
        except (UnicodeError, ValueError, TypeError) as exc:
            raise StatusArchiveRootBindingError("audit receipt JSON is invalid") from exc
    events = receipt.get("audit_events")
    if not isinstance(events, list) or not events:
        raise StatusArchiveRootBindingError("signed audit event list is empty")
    last = events[-1]
    if not isinstance(last, Mapping) or not isinstance(last.get("event"), Mapping):
        raise StatusArchiveRootBindingError("last audit event is invalid")
    event = last["event"]
    if set(event) != {
        "operation", "request_id", "request_digest", "previous_head", "new_head"
    }:
        raise StatusArchiveRootBindingError("last audit event fields mismatch")
    operation = event["operation"]
    if operation not in {"INITIALIZE", "ADVANCE_CAS"}:
        raise StatusArchiveRootBindingError("last audit event is not a publication")
    previous = _head(event["previous_head"], "previous_head")
    new = _head(event["new_head"], "new_head")
    if new != verified.head:
        raise StatusArchiveRootBindingError("last audit event does not produce the verified head")
    if operation == "INITIALIZE":
        if previous is not None or new.generation != 1:
            raise StatusArchiveRootBindingError("archive genesis must start at generation one")
    else:
        if previous is None or new.generation != previous.generation + 1:
            raise StatusArchiveRootBindingError("archive head must advance exactly one generation")
    request_id = event["request_id"]
    request_digest = event["request_digest"]
    if not isinstance(request_id, str) or not _ID_RE.fullmatch(request_id):
        raise StatusArchiveRootBindingError("publication request id is invalid")
    if not isinstance(request_digest, str) or not _DIGEST_RE.fullmatch(request_digest):
        raise StatusArchiveRootBindingError("publication request digest is invalid")

    scope = _scope(pin)
    scope_digest = hashlib.sha256(_SCOPE_DOMAIN + rfc8785.dumps(scope)).hexdigest()
    root_witness_id = "status-archive-" + scope_digest[:48]
    root_namespace_id = f"/cnc/migration/isolated/status-archive-{scope_digest[:32]}/"
    root_namespace_generation = "archive-scope-" + scope_digest[:32]
    body = {
        "format": "cnc-status-archive-root-commitment-v1",
        "archive_scope_digest": scope_digest,
        "root_witness_id": root_witness_id,
        "root_namespace_id": root_namespace_id,
        "root_namespace_generation": root_namespace_generation,
        "archive_head": new.to_dict(),
        "previous_archive_head": previous.to_dict() if previous is not None else None,
        "audit_sequence": verified.event_sequence,
        "audit_event_digest": verified.event_digest,
        "publication_request_id": request_id,
        "publication_request_digest": request_digest,
        "publication_operation": operation,
    }
    commitment_digest = hashlib.sha256(
        _COMMITMENT_DOMAIN + rfc8785.dumps(body)
    ).hexdigest()
    return StatusArchiveRootCommitment(
        archive_scope_digest=scope_digest,
        root_witness_id=root_witness_id,
        root_namespace_id=root_namespace_id,
        root_namespace_generation=root_namespace_generation,
        archive_head=new,
        previous_archive_head=previous,
        audit_sequence=verified.event_sequence,
        audit_event_digest=verified.event_digest,
        publication_request_id=request_id,
        publication_request_digest=request_digest,
        publication_operation=operation,
        commitment_digest=commitment_digest,
    )
