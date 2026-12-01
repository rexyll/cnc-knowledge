#!/usr/bin/env python3
"""Root-of-Roots external monotonic high-water service contract and local fake.

The in-memory implementation is only a protocol-conformance fake. It is NOT
a remote service, consensus cluster, WORM store, independently administered
failure domain or production anti-rollback authority.

The service stores Round127 quorum-certified Root/Continuity checkpoints.
Clients must additionally supply a RootOfRootsExternalFloor obtained through
an independently protected out-of-band channel. A service signature proves
which configured key signed a response; it does not prove freshness if the
service and its signing key are restored together.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import re
import threading
from dataclasses import dataclass
from typing import Any, Mapping, Protocol

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from scripts.spare_parts_provider_grant_floor_witness_root_continuity_quorum import (
    RootContinuityQuorumError,
    RootContinuityQuorumIntegrityError,
    RootContinuityQuorumRollback,
    RootContinuityQuorumMembership,
    verify_quorum_certificate,
)

_REQUEST_FORMAT = "cnc-root-of-roots-request-v1"
_RECORD_FORMAT = "cnc-root-of-roots-record-v1"
_RECEIPT_FORMAT = "cnc-root-of-roots-receipt-v1"
_REQUEST_DOMAIN = b"cnc-root-of-roots-request-v1\x00"
_RECORD_DOMAIN = b"cnc-root-of-roots-record-v1\x00"
_RECEIPT_DOMAIN = b"cnc-root-of-roots-receipt-v1\x00"
_ZERO = "0" * 64
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_NAMESPACE_RE = re.compile(r"/cnc/migration/isolated/[A-Za-z0-9][A-Za-z0-9._-]{0,63}/\Z")
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_NONCE_RE = re.compile(r"[0-9a-f]{64}\Z")
_REQUEST_FIELDS = frozenset({
    "format", "operation", "witness_id", "namespace_id", "namespace_generation", "request_id",
    "nonce", "expected_external_sequence", "expected_record_digest",
    "expected_checkpoint_position", "expected_checkpoint_digest",
    "expected_absent", "certificate",
})
_RECORD_FIELDS = frozenset({
    "format", "witness_id", "namespace_id", "namespace_generation", "service_id", "service_epoch",
    "cluster_id", "external_sequence", "checkpoint_position",
    "checkpoint_digest", "quorum_certificate_digest", "membership_epoch",
    "previous_checkpoint_digest", "previous_record_digest", "request_id",
    "request_digest",
})
_RECEIPT_FIELDS = frozenset({
    "format", "service_id", "service_epoch", "cluster_id", "key_id",
    "trust_revision", "operation", "witness_id", "namespace_id", "request_id",
    "request_digest", "nonce", "outcome", "record", "head",
    "signature_base64",
})


class RootOfRootsError(RuntimeError):
    """Base validation, service or protocol error."""


class RootOfRootsConflict(RootOfRootsError):
    """CAS conflict, identity conflict or idempotency-key reuse."""


class RootOfRootsIntegrityError(RootOfRootsError):
    """Signed evidence, service state or record chain is invalid."""


class RootOfRootsUnavailable(RootOfRootsError):
    """The external authority cannot establish an authoritative outcome."""


class RootOfRootsRollback(RootOfRootsIntegrityError):
    """A service response is below or forks an external high-water floor."""


@dataclass(frozen=True)
class RootOfRootsTrustPin:
    """Service identity and Ed25519 public key provisioned out-of-band."""

    service_id: str
    service_epoch: int
    cluster_id: str
    key_id: str
    trust_revision: int
    public_key: bytes

    def __post_init__(self) -> None:
        _identity(self.service_id, "service_id")
        _integer(self.service_epoch, "service_epoch", 1)
        _identity(self.cluster_id, "cluster_id")
        _identity(self.key_id, "key_id")
        _integer(self.trust_revision, "trust_revision", 1)
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise RootOfRootsError("trust pin public_key must be 32 raw Ed25519 bytes")


@dataclass(frozen=True)
class RootOfRootsExternalFloor:
    """Latest Root-of-Roots record held outside the service and ordinary backups."""

    external_sequence: int = 0
    record_digest: str = _ZERO
    checkpoint_position: int = 0
    checkpoint_digest: str = _ZERO

    def __post_init__(self) -> None:
        _integer(self.external_sequence, "external_sequence")
        _digest(self.record_digest, "record_digest")
        _integer(self.checkpoint_position, "checkpoint_position")
        _digest(self.checkpoint_digest, "checkpoint_digest")
        if self.external_sequence == 0:
            if (self.record_digest, self.checkpoint_position, self.checkpoint_digest) != (
                _ZERO, 0, _ZERO
            ):
                raise RootOfRootsError("zero external floor must use zero record/checkpoint heads")
        elif self.checkpoint_position < 1 or self.record_digest == _ZERO:
            raise RootOfRootsError("initialized external floor requires nonzero record and checkpoint heads")

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> "RootOfRootsExternalFloor":
        normalised = _normalise_record(record)
        return cls(
            external_sequence=normalised["external_sequence"],
            record_digest=normalised["record_digest"],
            checkpoint_position=normalised["checkpoint_position"],
            checkpoint_digest=normalised["checkpoint_digest"],
        )


@dataclass(frozen=True)
class VerifiedRootOfRootsReceipt:
    operation: str
    outcome: str
    witness_id: str
    namespace_id: str
    record_digest: str | None
    head_record_digest: str | None
    external_sequence: int
    checkpoint_position: int
    request_id: str | None
    request_digest: str | None


@dataclass(frozen=True)
class VerifiedRootOfRootsRecordReceipt:
    """Verified sequence-addressed historical record and the signed current service head."""

    witness_id: str
    namespace_id: str
    namespace_generation: str
    external_sequence: int
    record: Mapping[str, Any]
    head: Mapping[str, Any]


class RootOfRootsService(Protocol):
    """Transport-neutral API expected from an independent production service."""

    def initialize(self, request: Mapping[str, Any]) -> dict[str, Any]: ...
    def advance_cas(self, request: Mapping[str, Any]) -> dict[str, Any]: ...
    def get_head(self, witness_id: str, namespace_id: str, nonce: str) -> dict[str, Any]: ...
    def get_request(
        self, witness_id: str, namespace_id: str, request_id: str,
        request_digest: str, nonce: str,
    ) -> dict[str, Any]: ...
    def get_record(
        self, witness_id: str, namespace_id: str, external_sequence: int, nonce: str
    ) -> dict[str, Any]: ...
    def get_record(
        self, witness_id: str, namespace_id: str, external_sequence: int, nonce: str
    ) -> dict[str, Any]: ...


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise RootOfRootsError(f"{field} has invalid identity syntax")
    return value


def _namespace(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 192 or not _NAMESPACE_RE.fullmatch(value):
        raise RootOfRootsError("namespace_id must be an isolated migration namespace")
    return value


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum or value > (1 << 63) - 1:
        raise RootOfRootsError(f"{field} must be a bounded integer")
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _DIGEST_RE.fullmatch(value):
        raise RootOfRootsError(f"{field} must be lowercase SHA-256 hex")
    return value


def _nonce(value: Any) -> str:
    if not isinstance(value, str) or not _NONCE_RE.fullmatch(value):
        raise RootOfRootsError("nonce must be 256-bit lowercase hexadecimal")
    return value


def _canonical(value: Any) -> bytes:
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise RootOfRootsError("value is not RFC 8785 canonicalizable JSON") from exc


def _domain_digest(domain: bytes, value: Any) -> str:
    return hashlib.sha256(domain + _canonical(value)).hexdigest()


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _decode_object(raw: bytes | str, field: str) -> dict[str, Any]:
    try:
        encoded = raw.encode("utf-8") if isinstance(raw, str) else raw
        value = json.loads(encoded.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise RootOfRootsIntegrityError(f"{field} is not strict JSON") from exc
    if not isinstance(value, dict):
        raise RootOfRootsIntegrityError(f"{field} must be a JSON object")
    return value


def root_of_roots_request_digest(request: Mapping[str, Any]) -> str:
    return _domain_digest(_REQUEST_DOMAIN, dict(request))


def _normalise_record(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise RootOfRootsIntegrityError("Root-of-Roots record must be an object")
    record = dict(value)
    if set(record) != _RECORD_FIELDS | {"record_digest"}:
        raise RootOfRootsIntegrityError("Root-of-Roots record fields mismatch")
    if record["format"] != _RECORD_FORMAT:
        raise RootOfRootsIntegrityError("unsupported Root-of-Roots record format")
    _identity(record["witness_id"], "witness_id")
    _namespace(record["namespace_id"])
    _identity(record["namespace_generation"], "namespace_generation")
    _identity(record["service_id"], "service_id")
    _integer(record["service_epoch"], "service_epoch", 1)
    _identity(record["cluster_id"], "cluster_id")
    _integer(record["external_sequence"], "external_sequence", 1)
    position = _integer(record["checkpoint_position"], "checkpoint_position", 1)
    _digest(record["checkpoint_digest"], "checkpoint_digest")
    _digest(record["quorum_certificate_digest"], "quorum_certificate_digest")
    _integer(record["membership_epoch"], "membership_epoch", 1)
    previous_checkpoint = _digest(record["previous_checkpoint_digest"], "previous_checkpoint_digest")
    previous_record = _digest(record["previous_record_digest"], "previous_record_digest")
    _identity(record["request_id"], "request_id")
    _digest(record["request_digest"], "request_digest")
    if record["external_sequence"] != position:
        raise RootOfRootsIntegrityError("external sequence must advance one-for-one with Root checkpoint position")
    if position == 1 and (previous_checkpoint != _ZERO or previous_record != _ZERO):
        raise RootOfRootsIntegrityError("genesis record must extend zero record/checkpoint predecessors")
    _digest(record["record_digest"], "record_digest")
    body = {k: record[k] for k in _RECORD_FIELDS}
    expected = _domain_digest(_RECORD_DOMAIN, body)
    if record["record_digest"] != expected:
        raise RootOfRootsIntegrityError("Root-of-Roots record digest mismatch")
    return record


def _normalise_request(value: Any, operation: str) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != _REQUEST_FIELDS:
        raise RootOfRootsIntegrityError("Root-of-Roots request fields mismatch")
    request = dict(value)
    if request["format"] != _REQUEST_FORMAT or request["operation"] != operation:
        raise RootOfRootsIntegrityError("Root-of-Roots request format/operation mismatch")
    _identity(request["witness_id"], "witness_id")
    _namespace(request["namespace_id"])
    _identity(request["namespace_generation"], "namespace_generation")
    _identity(request["request_id"], "request_id")
    _nonce(request["nonce"])
    _integer(request["expected_external_sequence"], "expected_external_sequence")
    _digest(request["expected_record_digest"], "expected_record_digest")
    _integer(request["expected_checkpoint_position"], "expected_checkpoint_position")
    _digest(request["expected_checkpoint_digest"], "expected_checkpoint_digest")
    if not isinstance(request["expected_absent"], bool):
        raise RootOfRootsIntegrityError("expected_absent must be boolean")
    if not isinstance(request["certificate"], Mapping):
        raise RootOfRootsIntegrityError("certificate must be a JSON object")
    _canonical(dict(request))
    if operation == "INITIALIZE":
        if request["expected_absent"] is not True or (
            request["expected_external_sequence"], request["expected_record_digest"],
            request["expected_checkpoint_position"], request["expected_checkpoint_digest"],
        ) != (0, _ZERO, 0, _ZERO):
            raise RootOfRootsConflict("INITIALIZE requires explicit expected-absent zero floor")
    else:
        if request["expected_absent"] is not False or request["expected_external_sequence"] < 1:
            raise RootOfRootsConflict("ADVANCE_CAS requires an initialized external head")
    return request


def _build_record(
    *, witness_id: str, namespace_id: str, namespace_generation: str, service_id: str,
    service_epoch: int, cluster_id: str, external_sequence: int,
    checkpoint_position: int, checkpoint_digest: str,
    quorum_certificate_digest: str, membership_epoch: int,
    previous_checkpoint_digest: str, previous_record_digest: str,
    request_id: str, request_digest: str,
) -> dict[str, Any]:
    body = {
        "format": _RECORD_FORMAT,
        "witness_id": witness_id,
        "namespace_id": namespace_id,
        "namespace_generation": namespace_generation,
        "service_id": service_id,
        "service_epoch": service_epoch,
        "cluster_id": cluster_id,
        "external_sequence": external_sequence,
        "checkpoint_position": checkpoint_position,
        "checkpoint_digest": checkpoint_digest,
        "quorum_certificate_digest": quorum_certificate_digest,
        "membership_epoch": membership_epoch,
        "previous_checkpoint_digest": previous_checkpoint_digest,
        "previous_record_digest": previous_record_digest,
        "request_id": request_id,
        "request_digest": request_digest,
    }
    return {**body, "record_digest": _domain_digest(_RECORD_DOMAIN, body)}


def _normalise_receipt_body(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != _RECEIPT_FIELDS - {"signature_base64"}:
        raise RootOfRootsIntegrityError("receipt body fields mismatch")
    receipt = dict(value)
    if receipt["format"] != _RECEIPT_FORMAT:
        raise RootOfRootsIntegrityError("unsupported Root-of-Roots receipt format")
    _identity(receipt["service_id"], "service_id")
    _integer(receipt["service_epoch"], "service_epoch", 1)
    _identity(receipt["cluster_id"], "cluster_id")
    _identity(receipt["key_id"], "key_id")
    _integer(receipt["trust_revision"], "trust_revision", 1)
    if receipt["operation"] not in {"INITIALIZE", "ADVANCE_CAS", "GET_HEAD", "GET_REQUEST", "GET_RECORD"}:
        raise RootOfRootsIntegrityError("unsupported Root-of-Roots operation")
    _identity(receipt["witness_id"], "witness_id")
    _namespace(receipt["namespace_id"])
    if receipt["request_id"] is not None:
        _identity(receipt["request_id"], "request_id")
    if receipt["request_digest"] is not None:
        _digest(receipt["request_digest"], "request_digest")
    _nonce(receipt["nonce"])
    if receipt["outcome"] not in {"COMMITTED", "HEAD", "NOT_FOUND", "NOT_INITIALIZED", "RECORD"}:
        raise RootOfRootsIntegrityError("unsupported Root-of-Roots receipt outcome")
    for field in ("record", "head"):
        if receipt[field] is not None:
            _normalise_record(receipt[field])
    return receipt


def _receipt_signature_input(receipt_body: Mapping[str, Any]) -> bytes:
    return _RECEIPT_DOMAIN + _canonical(dict(receipt_body))


def _private_key(value: Ed25519PrivateKey | bytes) -> Ed25519PrivateKey:
    if isinstance(value, Ed25519PrivateKey):
        return value
    if isinstance(value, bytes) and len(value) == 32:
        return Ed25519PrivateKey.from_private_bytes(value)
    raise RootOfRootsError("service signing key must be an Ed25519 private key")


def _raw_public_key(key: Ed25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)


class InMemoryRootOfRootsService:
    """Deterministic process-local service fake; not a production monotonic root."""

    def __init__(
        self, *, service_id: str, service_epoch: int, cluster_id: str,
        key_id: str, trust_revision: int, signing_key: Ed25519PrivateKey | bytes,
        membership: RootContinuityQuorumMembership,
    ) -> None:
        self.service_id = _identity(service_id, "service_id")
        self.service_epoch = _integer(service_epoch, "service_epoch", 1)
        self.cluster_id = _identity(cluster_id, "cluster_id")
        self.key_id = _identity(key_id, "key_id")
        self.trust_revision = _integer(trust_revision, "trust_revision", 1)
        self.signing_key = _private_key(signing_key)
        self.membership = membership
        self._lock = threading.RLock()
        self._history: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self._requests: dict[tuple[str, str, str], tuple[str, dict[str, Any]]] = {}

    def trust_pin_for_test_only(self) -> RootOfRootsTrustPin:
        """Return fixture metadata; production clients must provision pins out-of-band."""
        return RootOfRootsTrustPin(
            self.service_id, self.service_epoch, self.cluster_id, self.key_id,
            self.trust_revision, _raw_public_key(self.signing_key),
        )

    def _issue_receipt(
        self, *, operation: str, witness_id: str, namespace_id: str,
        nonce: str, outcome: str, request_id: str | None = None,
        request_digest: str | None = None,
        record: dict[str, Any] | None = None,
        head: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        body = {
            "format": _RECEIPT_FORMAT,
            "service_id": self.service_id,
            "service_epoch": self.service_epoch,
            "cluster_id": self.cluster_id,
            "key_id": self.key_id,
            "trust_revision": self.trust_revision,
            "operation": operation,
            "witness_id": witness_id,
            "namespace_id": namespace_id,
            "request_id": request_id,
            "request_digest": request_digest,
            "nonce": nonce,
            "outcome": outcome,
            "record": copy.deepcopy(record),
            "head": copy.deepcopy(head),
        }
        signature = self.signing_key.sign(_receipt_signature_input(body))
        return {
            **body,
            "signature_base64": base64.b64encode(signature).decode("ascii"),
        }

    def _head(self, key: tuple[str, str]) -> dict[str, Any] | None:
        history = self._history.get(key)
        return copy.deepcopy(history[-1]) if history else None

    def _verify_request_certificate(
        self, request: Mapping[str, Any], current: dict[str, Any] | None,
    ):
        candidate_certificate = request["certificate"]
        candidate_checkpoint = (
            candidate_certificate.get("checkpoint")
            if isinstance(candidate_certificate, Mapping) else None
        )
        # Reject an identity/routing mismatch before applying freshness checks.
        # This is an early rejection only; the certificate is still fully
        # signature-verified below before any state mutation is possible.
        if isinstance(candidate_checkpoint, Mapping):
            if (
                candidate_checkpoint.get("witness_id"),
                candidate_checkpoint.get("namespace_id"),
                candidate_checkpoint.get("namespace_generation"),
            ) != (
                request["witness_id"],
                request["namespace_id"],
                request["namespace_generation"],
            ):
                raise RootOfRootsIntegrityError(
                    "quorum checkpoint namespace/generation does not match Root-of-Roots request"
                )
        floor_position = current["checkpoint_position"] if current else 0
        floor_digest = current["checkpoint_digest"] if current else _ZERO
        try:
            verified = verify_quorum_certificate(
                request["certificate"],
                self.membership,
                minimum_checkpoint_position=floor_position,
                minimum_checkpoint_digest=floor_digest,
            )
        except (RootContinuityQuorumError, RootContinuityQuorumIntegrityError) as exc:
            raise RootOfRootsIntegrityError("quorum certificate did not satisfy current Root-of-Roots floor") from exc
        if verified.position != floor_position + 1:
            raise RootOfRootsConflict("checkpoint must advance exactly one position")
        if verified.checkpoint["previous_checkpoint_digest"] != floor_digest:
            raise RootOfRootsConflict("checkpoint predecessor differs from external high-water")
        if (
            verified.checkpoint["witness_id"],
            verified.checkpoint["namespace_id"],
            verified.checkpoint["namespace_generation"],
        ) != (
            request["witness_id"],
            request["namespace_id"],
            request["namespace_generation"],
        ):
            raise RootOfRootsIntegrityError("quorum checkpoint namespace/generation does not match Root-of-Roots request")
        return verified

    def _commit(self, value: Mapping[str, Any], operation: str) -> dict[str, Any]:
        request = _normalise_request(value, operation)
        key = (request["witness_id"], request["namespace_id"])
        request_key = (*key, request["request_id"])
        req_digest = root_of_roots_request_digest(request)
        with self._lock:
            prior = self._requests.get(request_key)
            if prior is not None:
                if prior[0] != req_digest:
                    raise RootOfRootsConflict("IDEMPOTENCY_KEY_REUSE")
                return copy.deepcopy(prior[1])

            history = self._history.get(key, [])
            current = history[-1] if history else None
            if operation == "INITIALIZE":
                if current is not None:
                    raise RootOfRootsConflict("NAMESPACE_ALREADY_INITIALIZED")
            elif current is None:
                raise RootOfRootsConflict("NAMESPACE_NOT_INITIALIZED")
            actual_sequence = current["external_sequence"] if current else 0
            actual_record_digest = current["record_digest"] if current else _ZERO
            actual_checkpoint_position = current["checkpoint_position"] if current else 0
            actual_checkpoint_digest = current["checkpoint_digest"] if current else _ZERO
            expected = (
                request["expected_external_sequence"],
                request["expected_record_digest"],
                request["expected_checkpoint_position"],
                request["expected_checkpoint_digest"],
            )
            actual = (
                actual_sequence, actual_record_digest,
                actual_checkpoint_position, actual_checkpoint_digest,
            )
            if expected != actual:
                raise RootOfRootsConflict("EXTERNAL_HIGH_WATER_CAS_CONFLICT")

            verified = self._verify_request_certificate(request, current)
            record = _build_record(
                witness_id=key[0], namespace_id=key[1],
                namespace_generation=request["namespace_generation"],
                service_id=self.service_id, service_epoch=self.service_epoch,
                cluster_id=self.cluster_id,
                external_sequence=actual_sequence + 1,
                checkpoint_position=verified.position,
                checkpoint_digest=verified.checkpoint_digest,
                quorum_certificate_digest=verified.certificate_digest,
                membership_epoch=verified.checkpoint["membership_epoch"],
                previous_checkpoint_digest=verified.checkpoint["previous_checkpoint_digest"],
                previous_record_digest=actual_record_digest,
                request_id=request["request_id"], request_digest=req_digest,
            )
            receipt = self._issue_receipt(
                operation=operation, witness_id=key[0], namespace_id=key[1],
                nonce=request["nonce"], outcome="COMMITTED",
                request_id=request["request_id"], request_digest=req_digest,
                record=record, head=record,
            )
            # One lock/critical section is the fake's linearization point. A
            # production implementation must make history + idempotency outcome
            # one committed consensus transaction.
            history.append(record)
            self._history[key] = history
            self._requests[request_key] = (req_digest, copy.deepcopy(receipt))
            return receipt

    def initialize(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._commit(request, "INITIALIZE")

    def advance_cas(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._commit(request, "ADVANCE_CAS")

    def get_head(self, witness_id: str, namespace_id: str, nonce: str) -> dict[str, Any]:
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _namespace(namespace_id)
        nonce = _nonce(nonce)
        with self._lock:
            head = self._head((witness_id, namespace_id))
            return self._issue_receipt(
                operation="GET_HEAD", witness_id=witness_id, namespace_id=namespace_id,
                nonce=nonce, outcome="HEAD" if head else "NOT_INITIALIZED",
                record=head, head=head,
            )

    def get_request(
        self, witness_id: str, namespace_id: str, request_id: str,
        request_digest: str, nonce: str,
    ) -> dict[str, Any]:
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _namespace(namespace_id)
        request_id = _identity(request_id, "request_id")
        request_digest = _digest(request_digest, "request_digest")
        nonce = _nonce(nonce)
        key = (witness_id, namespace_id, request_id)
        with self._lock:
            prior = self._requests.get(key)
            if prior is not None and prior[0] != request_digest:
                raise RootOfRootsConflict("IDEMPOTENCY_KEY_REUSE")
            record = copy.deepcopy(prior[1]["record"]) if prior else None
            head = self._head((witness_id, namespace_id))
            return self._issue_receipt(
                operation="GET_REQUEST", witness_id=witness_id, namespace_id=namespace_id,
                nonce=nonce, outcome="COMMITTED" if record else "NOT_FOUND",
                request_id=request_id, request_digest=request_digest,
                record=record, head=head,
            )

    # The following two methods exist only to inject coordinated service-state
    # rollback in tests. They are not part of RootOfRootsService.

    def get_record(
        self, witness_id: str, namespace_id: str, external_sequence: int, nonce: str
    ) -> dict[str, Any]:
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _namespace(namespace_id)
        external_sequence = _integer(external_sequence, "external_sequence", 1)
        nonce = _nonce(nonce)
        key = (witness_id, namespace_id)
        with self._lock:
            history = self._history.get(key, [])
            if external_sequence > len(history):
                raise RootOfRootsConflict("ROOT_OF_ROOTS_RECORD_NOT_FOUND")
            record = copy.deepcopy(history[external_sequence - 1])
            head = copy.deepcopy(history[-1])
            return self._issue_receipt(
                operation="GET_RECORD",
                witness_id=witness_id,
                namespace_id=namespace_id,
                nonce=nonce,
                outcome="RECORD",
                record=record,
                head=head,
            )

    def snapshot_for_test_only(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy({"history": self._history, "requests": self._requests})

    def restore_snapshot_for_test_only(self, snapshot: Mapping[str, Any]) -> None:
        with self._lock:
            self._history = copy.deepcopy(snapshot["history"])
            self._requests = copy.deepcopy(snapshot["requests"])


def _validate_external_head(
    head: Mapping[str, Any] | None,
    floor: RootOfRootsExternalFloor,
    pin: RootOfRootsTrustPin,
    witness_id: str,
    namespace_id: str,
    namespace_generation: str,
) -> None:
    if head is None:
        if floor.external_sequence != 0:
            raise RootOfRootsRollback("ROOT_OF_ROOTS_HEAD_MISSING_BELOW_EXTERNAL_FLOOR")
        return
    record = _normalise_record(head)
    if (record["service_id"], record["service_epoch"], record["cluster_id"]) != (
        pin.service_id, pin.service_epoch, pin.cluster_id
    ):
        raise RootOfRootsIntegrityError("Root-of-Roots record service identity differs from trust pin")
    if (record["witness_id"], record["namespace_id"], record["namespace_generation"]) != (
        witness_id, namespace_id, namespace_generation
    ):
        raise RootOfRootsIntegrityError("Root-of-Roots record namespace/generation differs from query")
    sequence = record["external_sequence"]
    if sequence < floor.external_sequence:
        raise RootOfRootsRollback("ROOT_OF_ROOTS_RESPONSE_BELOW_EXTERNAL_FLOOR")
    if sequence == floor.external_sequence:
        if (
            record["record_digest"] != floor.record_digest
            or record["checkpoint_position"] != floor.checkpoint_position
            or record["checkpoint_digest"] != floor.checkpoint_digest
        ):
            raise RootOfRootsRollback("ROOT_OF_ROOTS_SAME_SEQUENCE_FORK")
    elif sequence == floor.external_sequence + 1:
        if (
            record["previous_record_digest"] != floor.record_digest
            or record["checkpoint_position"] != floor.checkpoint_position + 1
            or record["previous_checkpoint_digest"] != floor.checkpoint_digest
        ):
            raise RootOfRootsRollback("ROOT_OF_ROOTS_SUCCESSOR_DOES_NOT_EXTEND_EXTERNAL_FLOOR")
    else:
        raise RootOfRootsRollback("ROOT_OF_ROOTS_RESPONSE_SKIPS_EXTERNAL_FLOOR")


def _validate_external_head_not_below_floor(
    head: Mapping[str, Any] | None,
    floor: RootOfRootsExternalFloor,
    pin: RootOfRootsTrustPin,
    witness_id: str,
    namespace_id: str,
    namespace_generation: str,
) -> None:
    """Validate a current head while allowing it to be ahead of the local floor.

    This is used only by a signed GET_HEAD operation followed by sequence-addressed
    GetRecord calls. The client must verify and advance every intermediate record;
    this helper does not authorize a floor jump.
    """
    if head is None:
        if floor.external_sequence != 0:
            raise RootOfRootsRollback("ROOT_OF_ROOTS_HEAD_MISSING_BELOW_EXTERNAL_FLOOR")
        return
    record = _normalise_record(head)
    if (record["service_id"], record["service_epoch"], record["cluster_id"]) != (
        pin.service_id, pin.service_epoch, pin.cluster_id
    ):
        raise RootOfRootsIntegrityError("Root-of-Roots head service identity differs from trust pin")
    if (record["witness_id"], record["namespace_id"], record["namespace_generation"]) != (
        witness_id, namespace_id, namespace_generation
    ):
        raise RootOfRootsIntegrityError("Root-of-Roots head namespace/generation differs from query")
    if record["external_sequence"] < floor.external_sequence:
        raise RootOfRootsRollback("ROOT_OF_ROOTS_RESPONSE_BELOW_EXTERNAL_FLOOR")
    if record["external_sequence"] == floor.external_sequence and (
        record["record_digest"] != floor.record_digest
        or record["checkpoint_position"] != floor.checkpoint_position
        or record["checkpoint_digest"] != floor.checkpoint_digest
    ):
        raise RootOfRootsRollback("ROOT_OF_ROOTS_SAME_SEQUENCE_FORK")


def verify_root_of_roots_receipt(
    receipt_value: Mapping[str, Any] | bytes | str,
    pin: RootOfRootsTrustPin,
    floor: RootOfRootsExternalFloor,
    *,
    expected_nonce: str,
    expected_operation: str,
    expected_witness_id: str,
    expected_namespace_id: str,
    expected_namespace_generation: str,
    expected_request_id: str | None = None,
    expected_request_digest: str | None = None,
    allow_head_ahead: bool = False,
) -> VerifiedRootOfRootsReceipt:
    """Verify a signed service response against out-of-band identity and floor pins."""
    if isinstance(receipt_value, (bytes, str)):
        receipt = _decode_object(receipt_value, "Root-of-Roots receipt")
    elif isinstance(receipt_value, Mapping):
        receipt = dict(receipt_value)
    else:
        raise RootOfRootsIntegrityError("receipt must be an object")
    if set(receipt) != _RECEIPT_FIELDS:
        raise RootOfRootsIntegrityError("Root-of-Roots receipt fields mismatch")
    signature_text = receipt.pop("signature_base64")
    body = _normalise_receipt_body(receipt)
    if (
        body["service_id"], body["service_epoch"], body["cluster_id"],
        body["key_id"], body["trust_revision"],
    ) != (
        pin.service_id, pin.service_epoch, pin.cluster_id, pin.key_id, pin.trust_revision
    ):
        raise RootOfRootsIntegrityError("Root-of-Roots service identity/epoch/key/trust pin mismatch")
    if body["operation"] != expected_operation:
        raise RootOfRootsIntegrityError("Root-of-Roots operation mismatch")
    if (body["witness_id"], body["namespace_id"]) != (
        _identity(expected_witness_id, "expected_witness_id"),
        _namespace(expected_namespace_id),
    ):
        raise RootOfRootsIntegrityError("Root-of-Roots namespace response mismatch")
    if body["nonce"] != _nonce(expected_nonce):
        raise RootOfRootsIntegrityError("Root-of-Roots challenge nonce mismatch")
    if body["request_id"] != expected_request_id:
        raise RootOfRootsIntegrityError("Root-of-Roots request ID mismatch")
    if body["request_digest"] != expected_request_digest:
        raise RootOfRootsIntegrityError("Root-of-Roots request digest mismatch")
    if not isinstance(signature_text, str):
        raise RootOfRootsIntegrityError("Root-of-Roots receipt signature must be base64 text")
    try:
        signature = base64.b64decode(signature_text, validate=True)
        if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != signature_text:
            raise ValueError("noncanonical signature")
        Ed25519PublicKey.from_public_bytes(pin.public_key).verify(
            signature, _receipt_signature_input(body)
        )
    except (InvalidSignature, ValueError) as exc:
        raise RootOfRootsIntegrityError("Root-of-Roots receipt signature is invalid") from exc

    head = body["head"]
    generation = _identity(expected_namespace_generation, "expected_namespace_generation")
    if allow_head_ahead:
        if expected_operation != "GET_HEAD":
            raise RootOfRootsIntegrityError("allow_head_ahead is valid only for GET_HEAD")
        _validate_external_head_not_below_floor(
            head, floor, pin, body["witness_id"], body["namespace_id"], generation
        )
    else:
        _validate_external_head(
            head, floor, pin, body["witness_id"], body["namespace_id"], generation
        )
    record = body["record"]
    if body["operation"] in {"INITIALIZE", "ADVANCE_CAS"}:
        if body["outcome"] != "COMMITTED" or record is None or head is None:
            raise RootOfRootsIntegrityError("successful mutation receipt lacks committed record/head")
        if record["record_digest"] != head["record_digest"]:
            raise RootOfRootsIntegrityError("mutation result differs from signed current head")
        if record["request_id"] != body["request_id"] or record["request_digest"] != body["request_digest"]:
            raise RootOfRootsIntegrityError("mutation record request binding mismatch")
    elif body["operation"] == "GET_HEAD":
        if body["outcome"] == "HEAD" and (record is None or head is None or record["record_digest"] != head["record_digest"]):
            raise RootOfRootsIntegrityError("GET_HEAD response is inconsistent")
        if body["outcome"] == "NOT_INITIALIZED" and (record is not None or head is not None):
            raise RootOfRootsIntegrityError("empty GET_HEAD response contains a record")
    elif body["operation"] == "GET_REQUEST":
        if body["request_id"] is None or body["request_digest"] is None:
            raise RootOfRootsIntegrityError("GET_REQUEST receipt lacks request identity")
        if body["outcome"] == "COMMITTED":
            if record is None or record["request_id"] != body["request_id"] or record["request_digest"] != body["request_digest"]:
                raise RootOfRootsIntegrityError("GET_REQUEST record binding mismatch")
            if (record["witness_id"], record["namespace_id"], record["namespace_generation"]) != (
                body["witness_id"], body["namespace_id"], _identity(expected_namespace_generation, "expected_namespace_generation")
            ):
                raise RootOfRootsIntegrityError("GET_REQUEST record namespace/generation mismatch")
            if head is None or record["external_sequence"] > head["external_sequence"]:
                raise RootOfRootsIntegrityError("GET_REQUEST record is ahead of current service head")
        elif body["outcome"] == "NOT_FOUND" and record is not None:
            raise RootOfRootsIntegrityError("NOT_FOUND response unexpectedly contains a record")
    head_record = _normalise_record(head) if head is not None else None
    result_record = _normalise_record(record) if record is not None else None
    return VerifiedRootOfRootsReceipt(
        operation=body["operation"],
        outcome=body["outcome"],
        witness_id=body["witness_id"],
        namespace_id=body["namespace_id"],
        record_digest=result_record["record_digest"] if result_record else None,
        head_record_digest=head_record["record_digest"] if head_record else None,
        external_sequence=head_record["external_sequence"] if head_record else 0,
        checkpoint_position=head_record["checkpoint_position"] if head_record else 0,
        request_id=body["request_id"],
        request_digest=body["request_digest"],
    )


def verify_root_of_roots_record_receipt(
    receipt_value: Mapping[str, Any] | bytes | str,
    pin: RootOfRootsTrustPin,
    floor: RootOfRootsExternalFloor,
    *,
    expected_nonce: str,
    expected_witness_id: str,
    expected_namespace_id: str,
    expected_namespace_generation: str,
    expected_external_sequence: int,
) -> VerifiedRootOfRootsRecordReceipt:
    """Verify a signed GetRecord response for exactly the next historical record.

    The service head may be several records ahead. That does not authorize a
    sequence jump: the target record must be floor+1 and must extend all four
    floor fields. Callers must repeat this verification for every next sequence.
    """
    if isinstance(receipt_value, (bytes, str)):
        receipt = _decode_object(receipt_value, "Root-of-Roots GetRecord receipt")
    elif isinstance(receipt_value, Mapping):
        receipt = dict(receipt_value)
    else:
        raise RootOfRootsIntegrityError("Root-of-Roots GetRecord receipt must be an object")
    if set(receipt) != _RECEIPT_FIELDS:
        raise RootOfRootsIntegrityError("Root-of-Roots GetRecord receipt fields mismatch")
    signature_text = receipt.pop("signature_base64")
    body = _normalise_receipt_body(receipt)
    expected_sequence = _integer(expected_external_sequence, "expected_external_sequence", 1)
    witness_id = _identity(expected_witness_id, "expected_witness_id")
    namespace_id = _namespace(expected_namespace_id)
    generation = _identity(expected_namespace_generation, "expected_namespace_generation")
    if (
        body["service_id"], body["service_epoch"], body["cluster_id"],
        body["key_id"], body["trust_revision"],
    ) != (
        pin.service_id, pin.service_epoch, pin.cluster_id, pin.key_id, pin.trust_revision
    ):
        raise RootOfRootsIntegrityError("Root-of-Roots service identity/epoch/key/trust pin mismatch")
    if body["operation"] != "GET_RECORD" or body["outcome"] != "RECORD":
        raise RootOfRootsIntegrityError("Root-of-Roots receipt is not a successful GET_RECORD")
    if (body["witness_id"], body["namespace_id"]) != (witness_id, namespace_id):
        raise RootOfRootsIntegrityError("Root-of-Roots GetRecord namespace mismatch")
    if body["request_id"] is not None or body["request_digest"] is not None:
        raise RootOfRootsIntegrityError("GET_RECORD must not carry mutation request identity")
    if body["nonce"] != _nonce(expected_nonce):
        raise RootOfRootsIntegrityError("Root-of-Roots GetRecord nonce mismatch")
    if not isinstance(signature_text, str):
        raise RootOfRootsIntegrityError("Root-of-Roots GetRecord signature must be base64 text")
    try:
        signature = base64.b64decode(signature_text, validate=True)
        if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != signature_text:
            raise ValueError("noncanonical signature")
        Ed25519PublicKey.from_public_bytes(pin.public_key).verify(
            signature, _receipt_signature_input(body)
        )
    except (InvalidSignature, ValueError) as exc:
        raise RootOfRootsIntegrityError("Root-of-Roots GetRecord signature is invalid") from exc

    target_value = body["record"]
    head_value = body["head"]
    if not isinstance(target_value, Mapping) or not isinstance(head_value, Mapping):
        raise RootOfRootsIntegrityError("GET_RECORD response must include both target record and current head")
    target = _normalise_record(target_value)
    head = _normalise_record(head_value)
    if (
        target["service_id"], target["service_epoch"], target["cluster_id"],
        target["witness_id"], target["namespace_id"], target["namespace_generation"],
    ) != (
        pin.service_id, pin.service_epoch, pin.cluster_id,
        witness_id, namespace_id, generation,
    ):
        raise RootOfRootsIntegrityError("GET_RECORD target record identity/scope mismatch")
    if target["external_sequence"] != expected_sequence:
        raise RootOfRootsIntegrityError("GET_RECORD returned a different external sequence")
    if (
        target["external_sequence"] != floor.external_sequence + 1
        or target["checkpoint_position"] != floor.checkpoint_position + 1
        or target["previous_record_digest"] != floor.record_digest
        or target["previous_checkpoint_digest"] != floor.checkpoint_digest
    ):
        raise RootOfRootsRollback("GET_RECORD target does not extend the current external floor")
    if (
        head["service_id"], head["service_epoch"], head["cluster_id"],
        head["witness_id"], head["namespace_id"], head["namespace_generation"],
    ) != (
        pin.service_id, pin.service_epoch, pin.cluster_id,
        witness_id, namespace_id, generation,
    ):
        raise RootOfRootsIntegrityError("GET_RECORD current head identity/scope mismatch")
    if head["external_sequence"] < target["external_sequence"]:
        raise RootOfRootsIntegrityError("GET_RECORD target is ahead of the signed current head")
    if head["external_sequence"] == target["external_sequence"] and head["record_digest"] != target["record_digest"]:
        raise RootOfRootsIntegrityError("GET_RECORD target and current head fork at the same sequence")
    return VerifiedRootOfRootsRecordReceipt(
        witness_id=witness_id,
        namespace_id=namespace_id,
        namespace_generation=generation,
        external_sequence=target["external_sequence"],
        record=target,
        head=head,
    )




__all__ = [
    "InMemoryRootOfRootsService",
    "RootOfRootsConflict",
    "RootOfRootsError",
    "RootOfRootsExternalFloor",
    "RootOfRootsIntegrityError",
    "RootOfRootsRollback",
    "RootOfRootsService",
    "RootOfRootsTrustPin",
    "RootOfRootsUnavailable",
    "VerifiedRootOfRootsReceipt",
    "VerifiedRootOfRootsRecordReceipt",
    "root_of_roots_request_digest",
    "verify_root_of_roots_receipt",
    "verify_root_of_roots_record_receipt",
]
