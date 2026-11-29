#!/usr/bin/env python3
"""Volatile reference model for the Round108 monotonicity service protocol.

This module is a deterministic in-process test fake. It is not durable,
distributed, independently administered, or suitable as a production anchor.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import threading
from dataclasses import dataclass
from typing import Any, Mapping

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

FORMAT = "cnc-monotonicity-witness-service-v1"
RECORD_DOMAIN = b"cnc-monotonicity-service-record-v1\x00"
STATE_DOMAIN = b"cnc-monotonicity-service-state-v1\x00"
REQUEST_DOMAIN = b"cnc-monotonicity-service-request-v1\x00"
RECEIPT_DOMAIN = b"cnc-monotonicity-service-receipt-v1\x00"
AUDIT_DOMAIN = b"cnc-monotonicity-service-audit-v1\x00"
ZERO = "0" * 64
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")

NAMESPACE = re.compile(r"/cnc/migration/isolated/[A-Za-z0-9][A-Za-z0-9._-]{0,63}/\Z")


class WitnessServiceError(ValueError):
    """Base protocol or validation error."""


class WitnessNotFound(WitnessServiceError):
    """The requested witness namespace is not initialized."""


class WitnessConflict(WitnessServiceError):
    """A bootstrap, CAS, or idempotency conflict."""


class WitnessUnavailable(WitnessServiceError):
    """The local fake is unavailable or an outcome is unknown."""


class WitnessIntegrityError(WitnessServiceError):
    """A record, receipt, or audit chain failed verification."""


@dataclass(frozen=True)
class WitnessRecord:
    format: str
    witness_id: str
    namespace_id: str
    service_epoch: int
    sequence: int
    state: dict[str, Any]
    state_digest: str
    previous_record_digest: str
    record_digest: str
    commit_index: int


@dataclass(frozen=True)
class ServiceReceipt:
    claims: dict[str, Any]
    key_id: str
    signature: bytes


@dataclass(frozen=True)
class RequestResult:
    request_id: str
    request_digest: str
    outcome: str
    record: WitnessRecord
    receipt: ServiceReceipt


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not IDENTITY.fullmatch(value):
        raise WitnessServiceError(f"{field} has invalid identity syntax")
    return value


def _namespace(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 192 or not NAMESPACE.fullmatch(value):
        raise WitnessServiceError("namespace_id must be one isolated migration namespace")
    return value


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum or value > (1 << 63) - 1:
        raise WitnessServiceError(f"{field} must be a bounded non-negative integer")
    return value


def _canonical(value: Any) -> bytes:
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise WitnessServiceError("value is not RFC 8785 canonicalizable JSON") from exc


def _digest(domain: bytes, value: Any) -> str:
    return hashlib.sha256(domain + _canonical(value)).hexdigest()


def _state(value: Any) -> dict[str, Any]:
    if isinstance(value, (bytes, str)):
        raw = value.encode("utf-8") if isinstance(value, str) else value
        try:
            value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise WitnessServiceError("state is not valid UTF-8 JSON") from exc
    if not isinstance(value, Mapping):
        raise WitnessServiceError("state must be a JSON object")
    result = copy.deepcopy(dict(value))
    required = {
        "checkpoint_digest", "pending_transition_id",
        "pending_attestation_digest", "pending_expected_checkpoint_digest",
    }
    if set(result) != required:
        raise WitnessServiceError("state fields must contain the complete checkpoint and pending tuple")
    if not isinstance(result["checkpoint_digest"], str) or not DIGEST.fullmatch(result["checkpoint_digest"]):
        raise WitnessServiceError("checkpoint_digest must be lowercase SHA-256 hex")
    pending = (
        result["pending_transition_id"], result["pending_attestation_digest"],
        result["pending_expected_checkpoint_digest"],
    )
    if all(item is None for item in pending):
        pass
    elif any(item is None for item in pending):
        raise WitnessServiceError("pending transition tuple must be entirely present or entirely absent")
    else:
        _identity(pending[0], "pending_transition_id")
        for field, item in zip(
            ("pending_attestation_digest", "pending_expected_checkpoint_digest"), pending[1:]
        ):
            if not isinstance(item, str) or not DIGEST.fullmatch(item):
                raise WitnessServiceError(f"{field} must be lowercase SHA-256 hex")
    _canonical(result)
    return result


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise WitnessServiceError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


class InMemoryMonotonicityWitnessService:
    """Linearizable-in-process protocol fake; all state is volatile."""

    def __init__(
        self,
        *,
        service_id: str = "local-witness-service",
        service_epoch: int = 1,
        key_id: str = "local-ed25519-test-key",
        private_key: Ed25519PrivateKey | bytes | None = None,
        trust_revision: int = 1,
        policy_revision: int = 1,
    ) -> None:
        self.service_id = _identity(service_id, "service_id")
        self.service_epoch = _integer(service_epoch, "service_epoch", 1)
        self.key_id = _identity(key_id, "key_id")
        self.trust_revision = _integer(trust_revision, "trust_revision", 1)
        self.policy_revision = _integer(policy_revision, "policy_revision", 1)
        if private_key is None:
            private_key = Ed25519PrivateKey.generate()
        elif isinstance(private_key, bytes) and len(private_key) == 32:
            private_key = Ed25519PrivateKey.from_private_bytes(private_key)
        if not isinstance(private_key, Ed25519PrivateKey):
            raise WitnessServiceError("private_key must be an Ed25519 key or 32 raw bytes")
        self._private_key = private_key
        self.public_key = private_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        self._lock = threading.RLock()
        self._heads: dict[tuple[str, str], WitnessRecord] = {}
        self._records: dict[tuple[str, str], list[WitnessRecord]] = {}
        self._requests: dict[str, RequestResult] = {}
        self._request_scope: dict[str, tuple[str, str]] = {}
        self._audit_heads: dict[tuple[str, str], str] = {}
        self._audit: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self._commit_index = 0
        self._fault_once: str | None = None
        self._unavailable = False

    def set_unavailable(self, unavailable: bool) -> None:
        with self._lock:
            self._unavailable = bool(unavailable)

    def inject_failure_once(self, mode: str) -> None:
        if mode not in {"before_commit", "after_commit_response_lost"}:
            raise WitnessServiceError("unsupported failure injection mode")
        with self._lock:
            self._fault_once = mode

    def _available(self) -> None:
        if self._unavailable:
            raise WitnessUnavailable("service unavailable; no stale head fallback")

    def _validate_expected_service(
        self, expected_service_id: str | None, expected_service_epoch: int | None,
    ) -> None:
        """Fence lookups and writes to the caller's pinned service generation."""
        if expected_service_id is None and expected_service_epoch is None:
            return
        if expected_service_id is None or expected_service_epoch is None:
            raise WitnessServiceError("expected service ID and epoch must be supplied together")
        if (
            _identity(expected_service_id, "expected_service_id") != self.service_id
            or _integer(expected_service_epoch, "expected_service_epoch", 1) != self.service_epoch
        ):
            raise WitnessIntegrityError("service identity or epoch precondition mismatch")

    def _request_digest(self, operation: str, witness_id: str, namespace_id: str, payload: Any) -> str:
        return _digest(REQUEST_DOMAIN, {
            "format": FORMAT, "operation": operation, "witness_id": witness_id,
            "namespace_id": namespace_id, "payload": payload,
        })

    def _make_record(
        self, witness_id: str, namespace_id: str, sequence: int,
        state: dict[str, Any], previous_digest: str,
    ) -> WitnessRecord:
        state_digest = _digest(STATE_DOMAIN, state)
        self._commit_index += 1
        fields = {
            "format": FORMAT, "witness_id": witness_id, "namespace_id": namespace_id,
            "service_epoch": self.service_epoch, "sequence": sequence, "state": state,
            "state_digest": state_digest, "previous_record_digest": previous_digest,
            "commit_index": self._commit_index,
        }
        return WitnessRecord(**fields, record_digest=_digest(RECORD_DOMAIN, fields))

    def _make_receipt(
        self, operation: str, request_id: str, request_digest: str,
        previous: WitnessRecord | None, record: WitnessRecord,
    ) -> ServiceReceipt:
        claims = {
            "format": FORMAT, "service_id": self.service_id, "service_epoch": self.service_epoch,
            "witness_id": record.witness_id, "namespace_id": record.namespace_id,
            "request_id": request_id, "request_digest": request_digest, "operation": operation,
            "previous_sequence": previous.sequence if previous else None,
            "previous_record_digest": previous.record_digest if previous else ZERO,
            "sequence": record.sequence, "record_digest": record.record_digest,
            "commit_index": record.commit_index, "trust_revision": self.trust_revision,
            "policy_revision": self.policy_revision, "key_id": self.key_id,
        }
        signature = self._private_key.sign(RECEIPT_DOMAIN + _canonical(claims))
        return ServiceReceipt(claims, self.key_id, signature)

    def _audit_append(self, record: WitnessRecord, request_id: str, request_digest: str, operation: str) -> None:
        key = (record.witness_id, record.namespace_id)
        previous = self._audit_heads.get(key, ZERO)
        fields = {
            "sequence": record.sequence, "record_digest": record.record_digest,
            "request_id": request_id, "request_digest": request_digest,
            "operation": operation, "previous_audit_digest": previous,
        }
        entry = dict(fields, audit_digest=_digest(AUDIT_DOMAIN, fields))
        self._audit.setdefault(key, []).append(entry)
        self._audit_heads[key] = entry["audit_digest"]

    @staticmethod
    def _clone_record(record: WitnessRecord) -> WitnessRecord:
        return WitnessRecord(**{**record.__dict__, "state": copy.deepcopy(record.state)})

    @classmethod
    def _clone_result(cls, result: RequestResult) -> RequestResult:
        receipt = ServiceReceipt(copy.deepcopy(result.receipt.claims), result.receipt.key_id, bytes(result.receipt.signature))
        return RequestResult(result.request_id, result.request_digest, result.outcome, cls._clone_record(result.record), receipt)

    def _replay(self, request_id: str, request_digest: str, scope: tuple[str, str]) -> RequestResult | None:
        prior = self._requests.get(request_id)
        if prior is None:
            if request_id in self._request_scope:
                raise WitnessConflict("request_id was previously used in another namespace")
            return None
        if prior.request_digest != request_digest or self._request_scope[request_id] != scope:
            raise WitnessConflict("IDEMPOTENCY_KEY_REUSE")
        return self._clone_result(prior)

    def _commit(
        self, operation: str, request_id: str, request_digest: str,
        scope: tuple[str, str], previous: WitnessRecord | None, state: dict[str, Any],
    ) -> RequestResult:
        replay = self._replay(request_id, request_digest, scope)
        if replay is not None:
            return replay
        if self._fault_once == "before_commit":
            self._fault_once = None
            raise WitnessUnavailable("injected failure before commit")
        sequence = 0 if previous is None else previous.sequence + 1
        previous_digest = ZERO if previous is None else previous.record_digest
        record = self._make_record(scope[0], scope[1], sequence, state, previous_digest)
        receipt = self._make_receipt(operation, request_id, request_digest, previous, record)
        result = RequestResult(request_id, request_digest, "COMMITTED", record, receipt)
        self._heads[scope] = record
        self._records.setdefault(scope, []).append(record)
        self._requests[request_id] = result
        self._request_scope[request_id] = scope
        self._audit_append(record, request_id, request_digest, operation)
        fault = self._fault_once
        self._fault_once = None
        if fault == "after_commit_response_lost":
            raise WitnessUnavailable("OUTCOME_UNKNOWN: committed response was lost; query original request_id")
        return self._clone_result(result)

    def initialize(
        self, witness_id: str, namespace_id: str, state: Mapping[str, Any] | bytes | str,
        *, request_id: str, expected_absent: bool = True,
        expected_service_id: str | None = None,
        expected_service_epoch: int | None = None,
    ) -> RequestResult:
        wid, ns, rid = _identity(witness_id, "witness_id"), _namespace(namespace_id), _identity(request_id, "request_id")
        if expected_absent is not True:
            raise WitnessServiceError("initialize requires expected_absent=true")
        normalized = _state(state)
        digest = self._request_digest("Initialize", wid, ns, {"expected_absent": True, "state": normalized})
        scope = (wid, ns)
        with self._lock:
            self._available()
            self._validate_expected_service(expected_service_id, expected_service_epoch)
            replay = self._replay(rid, digest, scope)
            if replay is not None:
                return replay
            if scope in self._heads:
                raise WitnessConflict("namespace already initialized")
            return self._commit("Initialize", rid, digest, scope, None, normalized)

    def get_head(
        self, witness_id: str, namespace_id: str, *,
        expected_service_id: str | None = None,
        expected_service_epoch: int | None = None,
    ) -> WitnessRecord:
        scope = (_identity(witness_id, "witness_id"), _namespace(namespace_id))
        with self._lock:
            self._available()
            self._validate_expected_service(expected_service_id, expected_service_epoch)
            try:
                return self._clone_record(self._heads[scope])
            except KeyError as exc:
                raise WitnessNotFound("witness namespace is not initialized") from exc

    def get_record(
        self, witness_id: str, namespace_id: str, sequence: int, *,
        expected_service_id: str | None = None,
        expected_service_epoch: int | None = None,
    ) -> WitnessRecord:
        """Read one immutable committed record by sequence from the local test fake."""
        scope = (_identity(witness_id, "witness_id"), _namespace(namespace_id))
        seq = _integer(sequence, "sequence")
        with self._lock:
            self._available()
            self._validate_expected_service(expected_service_id, expected_service_epoch)
            records = self._records.get(scope)
            if records is None:
                raise WitnessNotFound("witness namespace is not initialized")
            if seq >= len(records) or records[seq].sequence != seq:
                raise WitnessNotFound("witness sequence is not present")
            return self._clone_record(records[seq])

    def advance_cas(
        self, witness_id: str, namespace_id: str, *,
        expected_sequence: int, expected_record_digest: str,
        next_state: Mapping[str, Any] | bytes | str, request_id: str,
        expected_service_id: str | None = None,
        expected_service_epoch: int | None = None,
    ) -> RequestResult:
        wid, ns, rid = _identity(witness_id, "witness_id"), _namespace(namespace_id), _identity(request_id, "request_id")
        seq = _integer(expected_sequence, "expected_sequence")
        if not isinstance(expected_record_digest, str) or not DIGEST.fullmatch(expected_record_digest):
            raise WitnessServiceError("expected_record_digest must be lowercase SHA-256 hex")
        normalized = _state(next_state)
        payload = {"expected_sequence": seq, "expected_record_digest": expected_record_digest, "next_state": normalized}
        digest = self._request_digest("AdvanceCAS", wid, ns, payload)
        scope = (wid, ns)
        with self._lock:
            self._available()
            self._validate_expected_service(expected_service_id, expected_service_epoch)
            replay = self._replay(rid, digest, scope)
            if replay is not None:
                return replay
            try:
                current = self._heads[scope]
            except KeyError as exc:
                raise WitnessNotFound("witness namespace is not initialized") from exc
            if current.sequence != seq or current.record_digest != expected_record_digest:
                raise WitnessConflict("monotonicity CAS expected head mismatch")
            return self._commit("AdvanceCAS", rid, digest, scope, current, normalized)

    def get_request(
        self, request_id: str, *,
        expected_service_id: str | None = None,
        expected_service_epoch: int | None = None,
    ) -> RequestResult:
        rid = _identity(request_id, "request_id")
        with self._lock:
            self._available()
            self._validate_expected_service(expected_service_id, expected_service_epoch)
            try:
                return self._clone_result(self._requests[rid])
            except KeyError as exc:
                raise WitnessNotFound("request_id has no committed outcome") from exc

    def audit_range(self, witness_id: str, namespace_id: str, *, from_sequence: int = 0, to_sequence: int | None = None) -> tuple[dict[str, Any], ...]:
        scope = (_identity(witness_id, "witness_id"), _namespace(namespace_id))
        start = _integer(from_sequence, "from_sequence")
        end = None if to_sequence is None else _integer(to_sequence, "to_sequence")
        with self._lock:
            self._available()
            entries = self._audit.get(scope)
            if entries is None:
                raise WitnessNotFound("witness namespace is not initialized")
            selected = [dict(x) for x in entries if x["sequence"] >= start and (end is None or x["sequence"] <= end)]
            return tuple(selected)

    def verify_audit(self, witness_id: str, namespace_id: str) -> bool:
        scope = (_identity(witness_id, "witness_id"), _namespace(namespace_id))
        with self._lock:
            self._available()
            entries = self._audit.get(scope)
            if entries is None:
                raise WitnessNotFound("witness namespace is not initialized")
            previous = ZERO
            previous_record_digest = ZERO
            records = {r.sequence: r for r in self._records[scope]}
            for expected_sequence, record in enumerate(self._records[scope]):
                record_fields = {
                    "format": record.format, "witness_id": record.witness_id,
                    "namespace_id": record.namespace_id, "service_epoch": record.service_epoch,
                    "sequence": record.sequence, "state": record.state,
                    "state_digest": record.state_digest,
                    "previous_record_digest": record.previous_record_digest,
                    "commit_index": record.commit_index,
                }
                if (record.sequence != expected_sequence or
                        record.previous_record_digest != previous_record_digest or
                        record.state_digest != _digest(STATE_DOMAIN, record.state) or
                        record.record_digest != _digest(RECORD_DOMAIN, record_fields)):
                    raise WitnessIntegrityError("immutable record chain or state digest is invalid")
                previous_record_digest = record.record_digest
            for entry in entries:
                fields = {k: v for k, v in entry.items() if k != "audit_digest"}
                if fields["previous_audit_digest"] != previous or _digest(AUDIT_DOMAIN, fields) != entry["audit_digest"]:
                    raise WitnessIntegrityError("append-only audit digest chain is invalid")
                record = records.get(entry["sequence"])
                if record is None or record.record_digest != entry["record_digest"]:
                    raise WitnessIntegrityError("audit entry does not match committed record")
                previous = entry["audit_digest"]
            if len(entries) != len(records):
                raise WitnessIntegrityError("audit chain does not cover all records")
            if self._audit_heads.get(scope) != previous:
                raise WitnessIntegrityError("audit head pointer does not match the verified chain")
            head = self._heads.get(scope)
            if head is None or head.record_digest != previous_record_digest:
                raise WitnessIntegrityError("current head does not match the immutable record chain")
            return True


def verify_service_receipt(
    receipt: ServiceReceipt, *, trusted_public_key: bytes,
    expected_service_id: str, expected_service_epoch: int, expected_key_id: str,
    expected_request_id: str, expected_request_digest: str,
) -> Mapping[str, Any]:
    """Verify against an out-of-band pinned public key; never trust receipt key material."""
    if not isinstance(receipt, ServiceReceipt):
        raise WitnessIntegrityError("receipt has an invalid type")
    claims = receipt.claims
    required = {
        "format", "service_id", "service_epoch", "witness_id", "namespace_id",
        "request_id", "request_digest", "operation", "previous_sequence",
        "previous_record_digest", "sequence", "record_digest", "commit_index",
        "trust_revision", "policy_revision", "key_id",
    }
    if not isinstance(claims, Mapping) or set(claims) != required:
        raise WitnessIntegrityError("receipt claims fields mismatch")
    if claims["format"] != FORMAT or claims["service_id"] != expected_service_id:
        raise WitnessIntegrityError("receipt service identity mismatch")
    try:
        _identity(claims["service_id"], "service_id")
        _identity(claims["witness_id"], "witness_id")
        _namespace(claims["namespace_id"])
        _identity(claims["request_id"], "request_id")
        _identity(claims["key_id"], "key_id")
        for field in ("service_epoch", "commit_index", "trust_revision", "policy_revision"):
            _integer(claims[field], field, 1)
        sequence = _integer(claims["sequence"], "sequence")
        for field in ("request_digest", "record_digest", "previous_record_digest"):
            if not isinstance(claims[field], str) or not DIGEST.fullmatch(claims[field]):
                raise WitnessIntegrityError(f"receipt {field} is not canonical SHA-256")
        operation = claims["operation"]
        if operation == "Initialize":
            if claims["previous_sequence"] is not None or sequence != 0 or claims["previous_record_digest"] != ZERO:
                raise WitnessIntegrityError("Initialize receipt has invalid sequence binding")
        elif operation == "AdvanceCAS":
            previous_sequence = _integer(claims["previous_sequence"], "previous_sequence")
            if previous_sequence >= (1 << 63) - 1 or sequence != previous_sequence + 1:
                raise WitnessIntegrityError("AdvanceCAS receipt sequence is not exactly previous + 1")
        else:
            raise WitnessIntegrityError("receipt operation is unsupported")
    except WitnessServiceError as exc:
        raise WitnessIntegrityError(str(exc)) from exc
    if claims["service_epoch"] != expected_service_epoch:
        raise WitnessIntegrityError("receipt service epoch mismatch")
    if claims["key_id"] != expected_key_id:
        raise WitnessIntegrityError("receipt signing key ID mismatch")
    if claims["request_id"] != expected_request_id or claims["request_digest"] != expected_request_digest:
        raise WitnessIntegrityError("receipt request binding mismatch")
    if not isinstance(receipt.signature, bytes) or len(receipt.signature) != 64:
        raise WitnessIntegrityError("receipt signature must be 64 Ed25519 bytes")
    if receipt.key_id != claims["key_id"]:
        raise WitnessIntegrityError("receipt key_id mismatch")
    if not isinstance(trusted_public_key, bytes) or len(trusted_public_key) != 32:
        raise WitnessIntegrityError("trusted_public_key must be 32 pinned Ed25519 bytes")
    try:
        Ed25519PublicKey.from_public_bytes(trusted_public_key).verify(
            receipt.signature, RECEIPT_DOMAIN + _canonical(dict(claims))
        )
    except (InvalidSignature, ValueError) as exc:
        raise WitnessIntegrityError("service receipt signature verification failed") from exc
    return dict(claims)


__all__ = [
    "InMemoryMonotonicityWitnessService", "RequestResult", "ServiceReceipt",
    "WitnessConflict", "WitnessIntegrityError", "WitnessNotFound",
    "WitnessRecord", "WitnessServiceError", "WitnessUnavailable",
    "verify_service_receipt",
]
