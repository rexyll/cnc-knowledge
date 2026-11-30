#!/usr/bin/env python3
"""Ed25519 receipts for Time Authority policy-history Witness responses.

This module is a transport-neutral protocol and an in-process synthetic facade.
It does not provide remote service durability, linearizable storage, or
protection against a legitimate signing service rolling back its own state.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
from dataclasses import dataclass
from typing import Any, Mapping

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history import (
    PolicyHistoryAuthoritySnapshot,
    TrustPolicyHistoryAnchorCheckpoint,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness import (
    PolicyHistoryCheckpointWitness,
    PolicyHistoryCheckpointWitnessRecord,
    PolicyHistoryWitnessError,
    PolicyHistoryWitnessMissing,
    _validate_checkpoint,
    _validate_record,
)

_ENVELOPE_FORMAT = "cnc-time-authority-policy-history-witness-service-receipt-envelope-v1"
_CLAIMS_FORMAT = "cnc-time-authority-policy-history-witness-service-receipt-v1"
_SIGNING_DOMAIN = b"cnc-time-authority-policy-history-witness-service-receipt-v1\x00"
_REQUEST_DOMAIN = b"cnc-time-authority-policy-history-witness-service-request-v1\x00"
_MAX_ENVELOPE_BYTES = 16 * 1024
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_KEY_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
_HEX_RE = re.compile(r"[0-9a-f]{64}\Z")
_OPERATIONS = {"INITIALIZE", "ADVANCE", "READ", "GET_REQUEST"}
_CLAIMS_FIELDS = {
    "format", "witness_id", "service_epoch", "key_id", "operation",
    "policy_id", "request_id", "request_digest", "challenge_nonce",
    "result", "record_witness_id", "record_policy_id", "record_sequence",
    "record_request_id", "checkpoint_digest", "previous_record_digest",
    "record_digest",
}


class PolicyHistoryWitnessReceiptError(ValueError):
    """Malformed, unauthenticated, replayed, or context-mismatched receipt."""


def _identity(value: str, field: str, *, key: bool = False) -> str:
    pattern = _KEY_RE if key else _ID_RE
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise PolicyHistoryWitnessReceiptError(f"{field} is invalid")
    return value


def _digest(value: str, field: str) -> str:
    if not isinstance(value, str) or not _HEX_RE.fullmatch(value):
        raise PolicyHistoryWitnessReceiptError(f"{field} must be lowercase SHA-256 hex")
    return value


def _positive_integer(value: int, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise PolicyHistoryWitnessReceiptError(f"{field} must be a positive integer")
    return value


def _nonce(value: str) -> str:
    return _digest(value, "challenge_nonce")


def _private_key(value: Ed25519PrivateKey | bytes) -> Ed25519PrivateKey:
    if isinstance(value, Ed25519PrivateKey):
        return value
    if isinstance(value, bytes) and len(value) == 32:
        return Ed25519PrivateKey.from_private_bytes(value)
    raise PolicyHistoryWitnessReceiptError("service signing key must be Ed25519 or 32 raw private-key bytes")


def _canonical(value: Mapping[str, Any]) -> bytes:
    try:
        return rfc8785.dumps(dict(value))
    except (TypeError, ValueError, UnicodeError) as exc:
        raise PolicyHistoryWitnessReceiptError("receipt claims are not RFC 8785 canonicalizable") from exc


def new_policy_history_witness_challenge_nonce() -> str:
    """Return a caller-generated 256-bit challenge nonce (64 lowercase hex chars)."""
    return secrets.token_hex(32)


@dataclass(frozen=True)
class PolicyHistoryWitnessServiceTrust:
    """Out-of-band client pin; never populated from an unverified receipt."""

    witness_id: str
    key_id: str
    public_key: bytes
    public_key_sha256: str
    service_epoch: int
    trust_revision: int

    def __post_init__(self) -> None:
        _identity(self.witness_id, "witness_id")
        _identity(self.key_id, "key_id", key=True)
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise PolicyHistoryWitnessReceiptError("service public_key must be 32 raw Ed25519 bytes")
        _digest(self.public_key_sha256, "public_key_sha256")
        if hashlib.sha256(self.public_key).hexdigest() != self.public_key_sha256:
            raise PolicyHistoryWitnessReceiptError("service public-key fingerprint mismatch")
        _positive_integer(self.service_epoch, "service_epoch")
        _positive_integer(self.trust_revision, "trust_revision")
        try:
            Ed25519PublicKey.from_public_bytes(self.public_key)
        except ValueError as exc:
            raise PolicyHistoryWitnessReceiptError("invalid Ed25519 service public key") from exc


@dataclass(frozen=True)
class PolicyHistoryWitnessServiceResponse:
    record: PolicyHistoryCheckpointWitnessRecord | None
    receipt_envelope: bytes


@dataclass(frozen=True)
class VerifiedPolicyHistoryWitnessServiceReceipt:
    witness_id: str
    service_epoch: int
    key_id: str
    operation: str
    policy_id: str | None
    request_id: str | None
    request_digest: str
    challenge_nonce: str
    result: str
    record: PolicyHistoryCheckpointWitnessRecord | None
    receipt_sha256: str
    trust_revision: int


def policy_history_witness_service_request_digest(
    operation: str,
    *,
    challenge_nonce: str,
    policy_id: str | None = None,
    request_id: str | None = None,
    checkpoint: TrustPolicyHistoryAnchorCheckpoint | None = None,
    expected_sequence: int | None = None,
    expected_record_digest: str | None = None,
    expected_absent: bool | None = None,
) -> str:
    """Commit to a request context; callers retain this digest for verification."""
    if operation not in _OPERATIONS:
        raise PolicyHistoryWitnessReceiptError("unsupported Witness operation")
    nonce = _nonce(challenge_nonce)
    if operation in {"INITIALIZE", "ADVANCE", "READ"}:
        _identity(policy_id, "policy_id")
    elif policy_id is not None:
        raise PolicyHistoryWitnessReceiptError("GET_REQUEST does not accept a policy_id scope")
    if operation in {"INITIALIZE", "ADVANCE", "GET_REQUEST"}:
        _identity(request_id, "request_id")
    elif request_id is not None:
        raise PolicyHistoryWitnessReceiptError("READ does not accept a request_id")
    checkpoint_digest = None
    if checkpoint is not None:
        if not isinstance(checkpoint, TrustPolicyHistoryAnchorCheckpoint):
            raise PolicyHistoryWitnessReceiptError("checkpoint type is invalid")
        checkpoint_digest = checkpoint.checkpoint_digest
    if operation == "INITIALIZE":
        if expected_absent is not True or expected_sequence is not None or expected_record_digest is not None:
            raise PolicyHistoryWitnessReceiptError("INITIALIZE requires expected_absent=True and no CAS tuple")
    elif expected_absent is not None:
        raise PolicyHistoryWitnessReceiptError("expected_absent is only valid for INITIALIZE")
    if operation == "ADVANCE":
        if isinstance(expected_sequence, bool) or not isinstance(expected_sequence, int) or expected_sequence < 0:
            raise PolicyHistoryWitnessReceiptError("ADVANCE requires a non-negative expected_sequence")
        _digest(expected_record_digest, "expected_record_digest")
    elif expected_sequence is not None or expected_record_digest is not None:
        raise PolicyHistoryWitnessReceiptError("CAS fields are only valid for ADVANCE")
    if operation in {"INITIALIZE", "ADVANCE"} and checkpoint_digest is None:
        raise PolicyHistoryWitnessReceiptError("mutation request requires a signed checkpoint")
    if operation in {"READ", "GET_REQUEST"} and checkpoint_digest is not None:
        raise PolicyHistoryWitnessReceiptError("read request cannot include a checkpoint")
    payload = {
        "format": "cnc-time-authority-policy-history-witness-service-request-v1",
        "operation": operation,
        "policy_id": policy_id,
        "request_id": request_id,
        "checkpoint_digest": checkpoint_digest,
        "expected_sequence": expected_sequence,
        "expected_record_digest": expected_record_digest,
        "expected_absent": expected_absent,
        "challenge_nonce": nonce,
    }
    return hashlib.sha256(_REQUEST_DOMAIN + _canonical(payload)).hexdigest()


def _record_claims(record: PolicyHistoryCheckpointWitnessRecord | None) -> dict[str, Any]:
    if record is None:
        return {
            "record_witness_id": None, "record_policy_id": None, "record_sequence": None,
            "record_request_id": None, "checkpoint_digest": None,
            "previous_record_digest": None, "record_digest": None,
        }
    _validate_record(record)
    return {
        "record_witness_id": record.witness_id,
        "record_policy_id": record.policy_id,
        "record_sequence": record.sequence,
        "record_request_id": record.request_id,
        "checkpoint_digest": record.checkpoint_digest,
        "previous_record_digest": record.previous_record_digest,
        "record_digest": record.record_digest,
    }


def _parse_object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PolicyHistoryWitnessReceiptError("duplicate JSON field")
        result[key] = value
    return result


def _parse_envelope(raw: bytes) -> tuple[dict[str, Any], dict[str, Any], bytes]:
    if not isinstance(raw, bytes) or not raw or len(raw) > _MAX_ENVELOPE_BYTES:
        raise PolicyHistoryWitnessReceiptError("receipt envelope size/type is invalid")
    try:
        parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=_parse_object_pairs)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PolicyHistoryWitnessReceiptError("receipt envelope is not valid UTF-8 JSON") from exc
    if not isinstance(parsed, dict) or set(parsed) != {"format", "claims", "signature"}:
        raise PolicyHistoryWitnessReceiptError("receipt envelope fields are invalid")
    if parsed["format"] != _ENVELOPE_FORMAT:
        raise PolicyHistoryWitnessReceiptError("unsupported receipt envelope format")
    if not isinstance(parsed["claims"], dict) or set(parsed["claims"]) != _CLAIMS_FIELDS:
        raise PolicyHistoryWitnessReceiptError("receipt claims fields are invalid")
    if not isinstance(parsed["signature"], dict) or set(parsed["signature"]) != {"algorithm", "key_id", "value_base64"}:
        raise PolicyHistoryWitnessReceiptError("receipt signature fields are invalid")
    canonical = _canonical(parsed)
    if canonical != raw:
        raise PolicyHistoryWitnessReceiptError("receipt envelope is not canonical JSON")
    signature = parsed["signature"]
    if signature["algorithm"] != "Ed25519":
        raise PolicyHistoryWitnessReceiptError("receipt signature algorithm must be Ed25519")
    _identity(signature["key_id"], "signature.key_id", key=True)
    if not isinstance(signature["value_base64"], str):
        raise PolicyHistoryWitnessReceiptError("signature value must be base64 text")
    try:
        signature_bytes = base64.b64decode(signature["value_base64"], validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise PolicyHistoryWitnessReceiptError("signature base64 is invalid") from exc
    if len(signature_bytes) != 64:
        raise PolicyHistoryWitnessReceiptError("Ed25519 signature must be 64 bytes")
    return parsed, parsed["claims"], signature_bytes


class InProcessSignedPolicyHistoryWitnessService:
    """Volatile signing facade for protocol tests; not a network or durable service."""

    local_only = True

    def __init__(
        self, witness: PolicyHistoryCheckpointWitness, *, service_epoch: int,
        key_id: str, signing_key: Ed25519PrivateKey | bytes,
    ) -> None:
        self.witness = witness
        self.witness_id = _identity(getattr(witness, "witness_id", None), "witness.witness_id")
        self.service_epoch = _positive_integer(service_epoch, "service_epoch")
        self.key_id = _identity(key_id, "key_id", key=True)
        self._signer = _private_key(signing_key)
        self.public_key = self._signer.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        self.public_key_sha256 = hashlib.sha256(self.public_key).hexdigest()

    def trust_snapshot(self, *, trust_revision: int) -> PolicyHistoryWitnessServiceTrust:
        """Build the test caller's out-of-band pin; production pins use a separate channel."""
        return PolicyHistoryWitnessServiceTrust(
            witness_id=self.witness_id, key_id=self.key_id, public_key=self.public_key,
            public_key_sha256=self.public_key_sha256, service_epoch=self.service_epoch,
            trust_revision=trust_revision,
        )

    def _respond(
        self, *, operation: str, policy_id: str | None, request_id: str | None,
        request_digest: str, challenge_nonce: str,
        record: PolicyHistoryCheckpointWitnessRecord | None,
    ) -> PolicyHistoryWitnessServiceResponse:
        nonce = _nonce(challenge_nonce)
        claims: dict[str, Any] = {
            "format": _CLAIMS_FORMAT,
            "witness_id": self.witness_id,
            "service_epoch": self.service_epoch,
            "key_id": self.key_id,
            "operation": operation,
            "policy_id": policy_id,
            "request_id": request_id,
            "request_digest": _digest(request_digest, "request_digest"),
            "challenge_nonce": nonce,
            "result": "RECORDED" if record is not None else "NOT_FOUND",
            **_record_claims(record),
        }
        signing_input = _SIGNING_DOMAIN + self.key_id.encode("ascii") + b"." + _canonical(claims)
        envelope = {
            "format": _ENVELOPE_FORMAT,
            "claims": claims,
            "signature": {
                "algorithm": "Ed25519", "key_id": self.key_id,
                "value_base64": base64.b64encode(self._signer.sign(signing_input)).decode("ascii"),
            },
        }
        return PolicyHistoryWitnessServiceResponse(record=record, receipt_envelope=_canonical(envelope))

    def initialize(
        self, checkpoint: TrustPolicyHistoryAnchorCheckpoint, *,
        authority_snapshot: PolicyHistoryAuthoritySnapshot, request_id: str,
        expected_absent: bool, challenge_nonce: str,
    ) -> PolicyHistoryWitnessServiceResponse:
        checkpoint_digest = _validate_checkpoint(checkpoint, authority_snapshot)
        request_digest = policy_history_witness_service_request_digest(
            "INITIALIZE", challenge_nonce=challenge_nonce, policy_id=checkpoint.policy_id,
            request_id=request_id, checkpoint=checkpoint, expected_absent=expected_absent,
        )
        record = self.witness.initialize(
            checkpoint, authority_snapshot=authority_snapshot, request_id=request_id,
            expected_absent=expected_absent,
        )
        if record.checkpoint_digest != checkpoint_digest:
            raise PolicyHistoryWitnessReceiptError("Witness returned a different bootstrap checkpoint")
        return self._respond(
            operation="INITIALIZE", policy_id=checkpoint.policy_id, request_id=request_id,
            request_digest=request_digest, challenge_nonce=challenge_nonce, record=record,
        )

    def advance(
        self, expected_sequence: int, expected_record_digest: str,
        checkpoint: TrustPolicyHistoryAnchorCheckpoint, *,
        authority_snapshot: PolicyHistoryAuthoritySnapshot, request_id: str,
        challenge_nonce: str,
    ) -> PolicyHistoryWitnessServiceResponse:
        checkpoint_digest = _validate_checkpoint(checkpoint, authority_snapshot)
        request_digest = policy_history_witness_service_request_digest(
            "ADVANCE", challenge_nonce=challenge_nonce, policy_id=checkpoint.policy_id,
            request_id=request_id, checkpoint=checkpoint, expected_sequence=expected_sequence,
            expected_record_digest=expected_record_digest,
        )
        record = self.witness.advance(
            expected_sequence, expected_record_digest, checkpoint,
            authority_snapshot=authority_snapshot, request_id=request_id,
        )
        if record.checkpoint_digest != checkpoint_digest:
            raise PolicyHistoryWitnessReceiptError("Witness returned a different advanced checkpoint")
        return self._respond(
            operation="ADVANCE", policy_id=checkpoint.policy_id, request_id=request_id,
            request_digest=request_digest, challenge_nonce=challenge_nonce, record=record,
        )

    def read(self, policy_id: str, *, challenge_nonce: str) -> PolicyHistoryWitnessServiceResponse:
        request_digest = policy_history_witness_service_request_digest(
            "READ", challenge_nonce=challenge_nonce, policy_id=policy_id,
        )
        try:
            record = self.witness.read(policy_id)
        except PolicyHistoryWitnessMissing:
            record = None
        return self._respond(
            operation="READ", policy_id=policy_id, request_id=None,
            request_digest=request_digest, challenge_nonce=challenge_nonce, record=record,
        )

    def get_request(self, request_id: str, *, challenge_nonce: str) -> PolicyHistoryWitnessServiceResponse:
        request_digest = policy_history_witness_service_request_digest(
            "GET_REQUEST", challenge_nonce=challenge_nonce, request_id=request_id,
        )
        record = self.witness.get_request(request_id)
        return self._respond(
            operation="GET_REQUEST", policy_id=None, request_id=request_id,
            request_digest=request_digest, challenge_nonce=challenge_nonce, record=record,
        )


def verify_policy_history_witness_service_response(
    response: PolicyHistoryWitnessServiceResponse, *,
    trust: PolicyHistoryWitnessServiceTrust,
    expected_operation: str, expected_request_digest: str, expected_challenge_nonce: str,
    expected_policy_id: str | None = None, expected_request_id: str | None = None,
) -> VerifiedPolicyHistoryWitnessServiceReceipt:
    """Authenticate receipt and enforce exact call context plus record binding."""
    if not isinstance(response, PolicyHistoryWitnessServiceResponse):
        raise PolicyHistoryWitnessReceiptError("typed Witness service response is required")
    if not isinstance(trust, PolicyHistoryWitnessServiceTrust):
        raise PolicyHistoryWitnessReceiptError("out-of-band service trust pin is required")
    if expected_operation not in _OPERATIONS:
        raise PolicyHistoryWitnessReceiptError("expected operation is invalid")
    _digest(expected_request_digest, "expected_request_digest")
    expected_nonce = _nonce(expected_challenge_nonce)
    parsed, claims, signature_bytes = _parse_envelope(response.receipt_envelope)
    signature = parsed["signature"]
    if claims["format"] != _CLAIMS_FORMAT:
        raise PolicyHistoryWitnessReceiptError("unsupported receipt claims format")
    if (
        claims["witness_id"] != trust.witness_id
        or claims["key_id"] != trust.key_id
        or signature["key_id"] != trust.key_id
        or claims["service_epoch"] != trust.service_epoch
    ):
        raise PolicyHistoryWitnessReceiptError("receipt service identity/key/epoch does not match trust pin")
    if isinstance(claims["service_epoch"], bool) or not isinstance(claims["service_epoch"], int) or claims["service_epoch"] < 1:
        raise PolicyHistoryWitnessReceiptError("receipt service_epoch is invalid")
    signing_input = _SIGNING_DOMAIN + trust.key_id.encode("ascii") + b"." + _canonical(claims)
    try:
        Ed25519PublicKey.from_public_bytes(trust.public_key).verify(signature_bytes, signing_input)
    except (InvalidSignature, ValueError) as exc:
        raise PolicyHistoryWitnessReceiptError("Witness service receipt signature verification failed") from exc
    if claims["operation"] != expected_operation:
        raise PolicyHistoryWitnessReceiptError("receipt operation does not match this request")
    if claims["request_digest"] != expected_request_digest:
        raise PolicyHistoryWitnessReceiptError("receipt request digest does not match this request")
    if claims["challenge_nonce"] != expected_nonce:
        raise PolicyHistoryWitnessReceiptError("receipt challenge nonce does not match this request")
    if claims["policy_id"] != expected_policy_id or claims["request_id"] != expected_request_id:
        raise PolicyHistoryWitnessReceiptError("receipt policy/request scope does not match this request")
    if claims["result"] not in {"RECORDED", "NOT_FOUND"}:
        raise PolicyHistoryWitnessReceiptError("receipt result is invalid")
    if expected_operation == "READ" and (expected_policy_id is None or expected_request_id is not None):
        raise PolicyHistoryWitnessReceiptError("READ verification requires policy scope only")
    if expected_operation == "GET_REQUEST" and (expected_request_id is None or expected_policy_id is not None):
        raise PolicyHistoryWitnessReceiptError("GET_REQUEST verification requires request scope only")
    if expected_operation in {"INITIALIZE", "ADVANCE"} and (expected_policy_id is None or expected_request_id is None):
        raise PolicyHistoryWitnessReceiptError("mutation verification requires policy and request scope")
    record = response.record
    if claims["result"] == "NOT_FOUND":
        if record is not None:
            raise PolicyHistoryWitnessReceiptError("NOT_FOUND receipt cannot carry a record")
        if any(claims[field] is not None for field in (
            "record_witness_id", "record_policy_id", "record_sequence", "record_request_id",
            "checkpoint_digest", "previous_record_digest", "record_digest",
        )):
            raise PolicyHistoryWitnessReceiptError("NOT_FOUND receipt must not contain record claims")
        if expected_operation not in {"READ", "GET_REQUEST"}:
            raise PolicyHistoryWitnessReceiptError("mutation response cannot be NOT_FOUND")
    else:
        if record is None:
            raise PolicyHistoryWitnessReceiptError("RECORDED receipt must carry a record")
        _validate_record(record)
        expected_record_claims = _record_claims(record)
        for field, value in expected_record_claims.items():
            if claims[field] != value:
                raise PolicyHistoryWitnessReceiptError(f"receipt record field mismatch: {field}")
        if record.witness_id != trust.witness_id:
            raise PolicyHistoryWitnessReceiptError("record Witness identity differs from pinned service")
        if expected_operation == "GET_REQUEST" and record.request_id != expected_request_id:
            raise PolicyHistoryWitnessReceiptError("GetRequest returned a different request identity")
        if expected_operation in {"INITIALIZE", "ADVANCE"} and record.request_id != expected_request_id:
            raise PolicyHistoryWitnessReceiptError("mutation receipt is not bound to its committed request ID")
        if expected_operation != "GET_REQUEST" and record.policy_id != expected_policy_id:
            raise PolicyHistoryWitnessReceiptError("record policy identity differs from request scope")
    receipt_digest = hashlib.sha256(response.receipt_envelope).hexdigest()
    return VerifiedPolicyHistoryWitnessServiceReceipt(
        witness_id=trust.witness_id, service_epoch=trust.service_epoch, key_id=trust.key_id,
        operation=expected_operation, policy_id=expected_policy_id, request_id=expected_request_id,
        request_digest=expected_request_digest, challenge_nonce=expected_nonce,
        result=claims["result"], record=record, receipt_sha256=receipt_digest,
        trust_revision=trust.trust_revision,
    )


__all__ = [
    "PolicyHistoryWitnessReceiptError",
    "PolicyHistoryWitnessServiceTrust",
    "PolicyHistoryWitnessServiceResponse",
    "VerifiedPolicyHistoryWitnessServiceReceipt",
    "InProcessSignedPolicyHistoryWitnessService",
    "new_policy_history_witness_challenge_nonce",
    "policy_history_witness_service_request_digest",
    "verify_policy_history_witness_service_response",
]
