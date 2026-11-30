#!/usr/bin/env python3
"""Transport-neutral remote Witness protocol and deterministic local conformance fake.

The fake is single-process and volatile. It validates client/protocol behavior
only; it does NOT implement remote linearizability, mTLS, RBAC, WORM, a quorum,
or independent Root/Continuity failure domains.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import threading
from dataclasses import dataclass
from typing import Any, Mapping, Protocol, runtime_checkable

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_reference import (
    Commit, ContinuityProof, digest as anchor_digest,
)

_FORMAT = "cnc-time-authority-remote-witness-receipt-envelope-v1"
_CLAIMS_FORMAT = "cnc-time-authority-remote-witness-receipt-v1"
_DOMAIN = b"cnc-time-authority-remote-witness-receipt-v1\x00"
_REQUEST_DOMAIN = b"cnc-time-authority-remote-witness-request-v1\x00"
_ENVELOPE_DOMAIN = "TAI-REMOTE-WITNESS-ENVELOPE-v1"
_ZERO = "0" * 64
_HEX = re.compile(r"[0-9a-f]{64}\\Z")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\\Z")
_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\\Z")
_CLAIM_FIELDS = {
    "format", "witness_id", "namespace_id", "service_id", "generation",
    "service_epoch", "trust_revision", "key_id", "operation", "consistency",
    "request_id", "request_digest", "challenge_nonce", "result", "sequence",
    "previous_record_digest", "record_digest", "envelope_digest", "root_position",
    "continuity_position", "continuity_commit_digest",
}


class RemoteWitnessProtocolError(ValueError):
    """Malformed request, invalid receipt or violated remote-Witness contract."""


class RemoteWitnessConflict(RemoteWitnessProtocolError):
    """CAS conflict, idempotency-key reuse or incompatible namespace state."""


class RemoteWitnessUnavailable(RemoteWitnessProtocolError):
    """Remote Root/Continuity service cannot prove a safe outcome."""


class RemoteOutcomeUnknown(RemoteWitnessUnavailable):
    """Mutation may have committed; resolve only by the original request ID."""


@dataclass(frozen=True)
class RemoteWitnessNamespace:
    witness_id: str
    namespace_id: str
    service_id: str
    generation: int
    service_epoch: int

    def __post_init__(self) -> None:
        _identity(self.witness_id, "witness_id")
        _identity(self.namespace_id, "namespace_id")
        _identity(self.service_id, "service_id")
        _positive(self.generation, "generation")
        _positive(self.service_epoch, "service_epoch")


@dataclass(frozen=True)
class RemoteWitnessServiceTrust:
    """Out-of-band pin provisioned independently of the remote response."""

    witness_id: str
    namespace_id: str
    service_id: str
    generation: int
    service_epoch: int
    key_id: str
    public_key: bytes
    public_key_sha256: str
    trust_revision: int

    def __post_init__(self) -> None:
        _identity(self.witness_id, "witness_id")
        _identity(self.namespace_id, "namespace_id")
        _identity(self.service_id, "service_id")
        _positive(self.generation, "generation")
        _positive(self.service_epoch, "service_epoch")
        _identity(self.key_id, "key_id", key=True)
        _positive(self.trust_revision, "trust_revision")
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise RemoteWitnessProtocolError("public_key must be 32 raw Ed25519 bytes")
        _hex(self.public_key_sha256, "public_key_sha256")
        if hashlib.sha256(self.public_key).hexdigest() != self.public_key_sha256:
            raise RemoteWitnessProtocolError("service public-key fingerprint mismatch")
        try:
            Ed25519PublicKey.from_public_bytes(self.public_key)
        except ValueError as exc:
            raise RemoteWitnessProtocolError("invalid Ed25519 public key") from exc


@dataclass(frozen=True)
class RemoteWitnessRecord:
    generation: int
    sequence: int
    request_id: str
    request_digest: str
    record_digest: str
    envelope_digest: str
    previous_record_digest: str
    root_position: int
    continuity_position: int
    continuity_commit_digest: str


@dataclass(frozen=True)
class RemoteWitnessServiceResponse:
    record: RemoteWitnessRecord | None
    receipt_envelope: bytes


@dataclass(frozen=True)
class VerifiedRemoteWitnessReceipt:
    operation: str
    result: str
    namespace_id: str
    request_id: str | None
    request_digest: str
    challenge_nonce: str
    record: RemoteWitnessRecord | None
    receipt_sha256: str


@runtime_checkable
class RemoteWitnessTransport(Protocol):
    """Network transport interface. Production implementations must be mTLS-bound."""

    def get_head(self, namespace: RemoteWitnessNamespace, *, principal_id: str,
                 challenge_nonce: str) -> RemoteWitnessServiceResponse: ...

    def advance_cas(self, namespace: RemoteWitnessNamespace, *, principal_id: str,
                    request_id: str, request_digest: str, request_payload: Mapping[str, Any],
                    expected_sequence: int, expected_record_digest: str, record_digest: str,
                    envelope: bytes, challenge_nonce: str) -> RemoteWitnessServiceResponse: ...

    def get_request(self, namespace: RemoteWitnessNamespace, *, principal_id: str,
                    request_id: str, request_digest: str,
                    challenge_nonce: str) -> RemoteWitnessServiceResponse: ...


def _identity(value: str, field: str, *, key: bool = False) -> str:
    pattern = _KEY if key else _ID
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise RemoteWitnessProtocolError(f"{field} is invalid")
    return value


def _positive(value: int, field: str, *, allow_zero: bool = False) -> int:
    minimum = 0 if allow_zero else 1
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise RemoteWitnessProtocolError(f"{field} is invalid")
    return value


def _hex(value: str, field: str) -> str:
    if not isinstance(value, str) or not _HEX.fullmatch(value):
        raise RemoteWitnessProtocolError(f"{field} must be lowercase SHA-256 hex")
    return value


def _canonical(value: Mapping[str, Any]) -> bytes:
    try:
        return rfc8785.dumps(dict(value))
    except (TypeError, ValueError, UnicodeError) as exc:
        raise RemoteWitnessProtocolError("value is not RFC 8785 canonicalizable") from exc


def _nonce(value: str) -> str:
    return _hex(value, "challenge_nonce")


def _request_digest(operation: str, payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(_REQUEST_DOMAIN + _canonical({
        "format": "cnc-time-authority-remote-witness-request-v1",
        "operation": operation,
        "payload": dict(payload),
    })).hexdigest()


def build_get_head_request_digest(namespace: RemoteWitnessNamespace) -> str:
    return _request_digest("GET_HEAD", {
        "witness_id": namespace.witness_id, "namespace_id": namespace.namespace_id,
        "generation": namespace.generation, "service_epoch": namespace.service_epoch,
    })


def build_get_request_lookup_digest(namespace: RemoteWitnessNamespace, request_id: str,
                                    original_request_digest: str) -> str:
    _identity(request_id, "request_id")
    _hex(original_request_digest, "original_request_digest")
    return _request_digest("GET_REQUEST", {
        "witness_id": namespace.witness_id, "namespace_id": namespace.namespace_id,
        "generation": namespace.generation, "request_id": request_id,
        "original_request_digest": original_request_digest,
    })


def build_advance_request_digest(namespace: RemoteWitnessNamespace, *, request_id: str,
                                 request: Mapping[str, Any], expected_sequence: int,
                                 expected_record_digest: str, record_digest: str) -> str:
    _identity(request_id, "request_id")
    _positive(expected_sequence, "expected_sequence", allow_zero=True)
    _hex(expected_record_digest, "expected_record_digest")
    _hex(record_digest, "record_digest")
    return _request_digest("ADVANCE_CAS", {
        "witness_id": namespace.witness_id,
        "namespace_id": namespace.namespace_id,
        "service_id": namespace.service_id,
        "generation": namespace.generation,
        "service_epoch": namespace.service_epoch,
        "request_id": request_id,
        "request": dict(request),
        "expected_sequence": expected_sequence,
        "expected_record_digest": expected_record_digest,
        "record_digest": record_digest,
    })


def build_advance_envelope(namespace: RemoteWitnessNamespace, *, request_id: str,
                           request_digest: str, expected_sequence: int,
                           expected_record_digest: str, record_digest: str) -> bytes:
    return _canonical({
        "format": "cnc-time-authority-remote-witness-commit-envelope-v1",
        "witness_id": namespace.witness_id,
        "namespace_id": namespace.namespace_id,
        "service_id": namespace.service_id,
        "generation": namespace.generation,
        "service_epoch": namespace.service_epoch,
        "sequence": expected_sequence + 1,
        "request_id": request_id,
        "request_digest": _hex(request_digest, "request_digest"),
        "previous_record_digest": _hex(expected_record_digest, "expected_record_digest"),
        "record_digest": _hex(record_digest, "record_digest"),
    })


def _continuity_digest(commit: Commit) -> str:
    return anchor_digest("TAI-ROOT-COMMIT-v1", _canonical(commit.__dict__))


def _record_from_commit(commit: Commit, proof: ContinuityProof) -> RemoteWitnessRecord:
    return RemoteWitnessRecord(
        generation=commit.generation, sequence=commit.sequence,
        request_id=commit.request_id, request_digest=commit.request_digest,
        record_digest=commit.record_digest, envelope_digest=commit.envelope_digest,
        previous_record_digest=commit.previous_record_digest,
        root_position=commit.root_position, continuity_position=proof.continuity_position,
        continuity_commit_digest=proof.commit_digest,
    )


def _claims_for_record(record: RemoteWitnessRecord | None) -> dict[str, Any]:
    if record is None:
        return {key: None for key in (
            "sequence", "previous_record_digest", "record_digest", "envelope_digest",
            "root_position", "continuity_position", "continuity_commit_digest",
        )}
    return {
        "sequence": record.sequence,
        "previous_record_digest": record.previous_record_digest,
        "record_digest": record.record_digest,
        "envelope_digest": record.envelope_digest,
        "root_position": record.root_position,
        "continuity_position": record.continuity_position,
        "continuity_commit_digest": record.continuity_commit_digest,
    }


def verify_remote_witness_response(
    response: RemoteWitnessServiceResponse, *, trust: RemoteWitnessServiceTrust,
    expected_operation: str, expected_request_id: str | None,
    expected_request_digest: str, expected_challenge_nonce: str,
    expected_previous_sequence: int | None = None,
    expected_previous_digest: str | None = None,
) -> VerifiedRemoteWitnessReceipt:
    if not isinstance(response, RemoteWitnessServiceResponse):
        raise RemoteWitnessProtocolError("typed remote Witness response is required")
    if not isinstance(trust, RemoteWitnessServiceTrust):
        raise RemoteWitnessProtocolError("out-of-band service trust pin is required")
    if expected_operation not in {"GET_HEAD", "ADVANCE_CAS", "GET_REQUEST"}:
        raise RemoteWitnessProtocolError("unsupported operation")
    _hex(expected_request_digest, "expected_request_digest")
    nonce = _nonce(expected_challenge_nonce)
    raw = response.receipt_envelope
    if type(raw) is not bytes or not raw or len(raw) > 32768:
        raise RemoteWitnessProtocolError("receipt envelope size/type is invalid")
    try:
        envelope = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise RemoteWitnessProtocolError("receipt envelope is invalid JSON") from exc
    if (not isinstance(envelope, dict) or set(envelope) != {"format", "claims", "signature"}
            or envelope["format"] != _FORMAT or _canonical(envelope) != raw):
        raise RemoteWitnessProtocolError("receipt envelope schema/canonicalization invalid")
    claims, signature = envelope["claims"], envelope["signature"]
    if not isinstance(claims, dict) or set(claims) != _CLAIM_FIELDS:
        raise RemoteWitnessProtocolError("receipt claims fields invalid")
    if (not isinstance(signature, dict)
            or set(signature) != {"algorithm", "key_id", "value_base64"}
            or signature["algorithm"] != "Ed25519"):
        raise RemoteWitnessProtocolError("receipt signature schema invalid")
    if (claims["format"] != _CLAIMS_FORMAT
            or claims["witness_id"] != trust.witness_id
            or claims["namespace_id"] != trust.namespace_id
            or claims["service_id"] != trust.service_id
            or claims["generation"] != trust.generation
            or claims["service_epoch"] != trust.service_epoch
            or claims["trust_revision"] != trust.trust_revision
            or claims["key_id"] != trust.key_id
            or signature["key_id"] != trust.key_id):
        raise RemoteWitnessProtocolError("receipt service identity/trust pin mismatch")
    try:
        sig = base64.b64decode(signature["value_base64"], validate=True)
        if len(sig) != 64:
            raise ValueError("wrong signature length")
        Ed25519PublicKey.from_public_bytes(trust.public_key).verify(
            sig, _DOMAIN + trust.key_id.encode("ascii") + b"." + _canonical(claims))
    except (ValueError, base64.binascii.Error, InvalidSignature) as exc:
        raise RemoteWitnessProtocolError("receipt signature verification failed") from exc

    if (claims["operation"] != expected_operation
            or claims["consistency"] != "LINEARIZABLE"
            or claims["request_id"] != expected_request_id
            or claims["request_digest"] != expected_request_digest
            or claims["challenge_nonce"] != nonce):
        raise RemoteWitnessProtocolError("receipt does not bind this exact request")
    allowed = {"HEAD", "EMPTY"} if expected_operation == "GET_HEAD" else {"COMMITTED", "NOT_FOUND"}
    if claims["result"] not in allowed:
        raise RemoteWitnessProtocolError("receipt result is invalid")

    record = response.record
    for field, value in _claims_for_record(record).items():
        if claims[field] != value:
            raise RemoteWitnessProtocolError(f"receipt record field mismatch: {field}")
    if claims["result"] in {"EMPTY", "NOT_FOUND"}:
        if record is not None:
            raise RemoteWitnessProtocolError("empty/not-found receipt must not carry a record")
    else:
        if record is None:
            raise RemoteWitnessProtocolError("recorded receipt must carry a record")
        if record.generation != trust.generation:
            raise RemoteWitnessProtocolError("record generation does not match namespace trust")
        if record.continuity_position != record.root_position:
            raise RemoteWitnessProtocolError("continuity proof position does not cover Root position")
        reconstructed = Commit(
            generation=record.generation, sequence=record.sequence,
            request_id=record.request_id, request_digest=record.request_digest,
            record_digest=record.record_digest, envelope_digest=record.envelope_digest,
            previous_record_digest=record.previous_record_digest,
            root_position=record.root_position,
        )
        if record.continuity_commit_digest != _continuity_digest(reconstructed):
            raise RemoteWitnessProtocolError("continuity commit digest mismatch")
        if expected_operation != "GET_HEAD" and record.request_id != expected_request_id:
            raise RemoteWitnessProtocolError("record request ID differs from request")
        if expected_operation == "ADVANCE_CAS":
            if (expected_previous_sequence is None or expected_previous_digest is None
                    or record.sequence != expected_previous_sequence + 1
                    or record.previous_record_digest != expected_previous_digest
                    or record.request_id != expected_request_id):
                raise RemoteWitnessProtocolError("advance receipt does not prove the expected successor")
    return VerifiedRemoteWitnessReceipt(
        operation=expected_operation, result=claims["result"], namespace_id=trust.namespace_id,
        request_id=expected_request_id, request_digest=expected_request_digest,
        challenge_nonce=nonce, record=record, receipt_sha256=hashlib.sha256(raw).hexdigest(),
    )


class InMemoryRemoteWitnessServiceFake:
    """Single-process API conformance fake; not a remote or durable service."""

    local_only = True

    def __init__(self, namespace: RemoteWitnessNamespace, *, key_id: str,
                 signing_key: Ed25519PrivateKey | bytes, trust_revision: int = 1,
                 allowed_principals: tuple[str, ...] = ("cnc-knowledge-test-client",)) -> None:
        self.namespace = namespace
        self.key_id = _identity(key_id, "key_id", key=True)
        if isinstance(signing_key, Ed25519PrivateKey):
            self._signer = signing_key
        elif isinstance(signing_key, bytes) and len(signing_key) == 32:
            self._signer = Ed25519PrivateKey.from_private_bytes(signing_key)
        else:
            raise RemoteWitnessProtocolError("signing key must be Ed25519")
        self.trust_revision = _positive(trust_revision, "trust_revision")
        self.allowed_principals = frozenset(_identity(x, "principal_id") for x in allowed_principals)
        self._lock = threading.RLock()
        self._commits: list[Commit] = []
        self._requests: dict[str, tuple[str, str, Commit]] = {}
        self._proofs: dict[int, ContinuityProof] = {}
        self._archive: dict[str, bytes] = {}
        self.continuity_available = True
        self.drop_advance_response_once = False

    @property
    def public_key(self) -> bytes:
        return self._signer.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)

    def trust_snapshot(self) -> RemoteWitnessServiceTrust:
        public = self.public_key
        return RemoteWitnessServiceTrust(
            witness_id=self.namespace.witness_id, namespace_id=self.namespace.namespace_id,
            service_id=self.namespace.service_id, generation=self.namespace.generation,
            service_epoch=self.namespace.service_epoch, key_id=self.key_id, public_key=public,
            public_key_sha256=hashlib.sha256(public).hexdigest(), trust_revision=self.trust_revision,
        )

    def _authorize(self, principal_id: str) -> None:
        _identity(principal_id, "principal_id")
        if principal_id not in self.allowed_principals:
            raise RemoteWitnessProtocolError("PERMISSION_DENIED")

    def _check_namespace(self, namespace: RemoteWitnessNamespace) -> None:
        if namespace != self.namespace:
            raise RemoteWitnessProtocolError("NAMESPACE_OR_EPOCH_MISMATCH")

    def _sign_response(self, operation: str, result: str, request_id: str | None,
                       request_digest: str, nonce: str,
                       record: RemoteWitnessRecord | None) -> RemoteWitnessServiceResponse:
        claims = {
            "format": _CLAIMS_FORMAT,
            "witness_id": self.namespace.witness_id,
            "namespace_id": self.namespace.namespace_id,
            "service_id": self.namespace.service_id,
            "generation": self.namespace.generation,
            "service_epoch": self.namespace.service_epoch,
            "trust_revision": self.trust_revision,
            "key_id": self.key_id,
            "operation": operation,
            "consistency": "LINEARIZABLE",
            "request_id": request_id,
            "request_digest": request_digest,
            "challenge_nonce": nonce,
            "result": result,
            **_claims_for_record(record),
        }
        signature = self._signer.sign(_DOMAIN + self.key_id.encode("ascii") + b"." + _canonical(claims))
        raw = _canonical({
            "format": _FORMAT, "claims": claims,
            "signature": {"algorithm": "Ed25519", "key_id": self.key_id,
                          "value_base64": base64.b64encode(signature).decode("ascii")},
        })
        return RemoteWitnessServiceResponse(record, raw)

    def _proof(self, commit: Commit) -> ContinuityProof:
        proof = self._proofs.get(commit.root_position)
        if proof is not None:
            return proof
        if not self.continuity_available:
            raise RemoteWitnessUnavailable("COMMIT_UNACKNOWLEDGED")
        proof = ContinuityProof(
            root_position=commit.root_position,
            commit_digest=_continuity_digest(commit),
            continuity_position=len(self._proofs) + 1,
        )
        if proof.root_position != proof.continuity_position:
            raise RemoteWitnessProtocolError("CONTINUITY_PROOF_GAP")
        self._proofs[commit.root_position] = proof
        return proof

    def _record(self, commit: Commit) -> RemoteWitnessRecord:
        return _record_from_commit(commit, self._proof(commit))

    def get_head(self, namespace: RemoteWitnessNamespace, *, principal_id: str,
                 challenge_nonce: str) -> RemoteWitnessServiceResponse:
        self._authorize(principal_id)
        self._check_namespace(namespace)
        nonce = _nonce(challenge_nonce)
        request_digest = build_get_head_request_digest(namespace)
        with self._lock:
            if not self._commits:
                return self._sign_response("GET_HEAD", "EMPTY", None, request_digest, nonce, None)
            return self._sign_response("GET_HEAD", "HEAD", None, request_digest, nonce,
                                       self._record(self._commits[-1]))

    def advance_cas(self, namespace: RemoteWitnessNamespace, *, principal_id: str,
                    request_id: str, request_digest: str, request_payload: Mapping[str, Any],
                    expected_sequence: int, expected_record_digest: str, record_digest: str,
                    envelope: bytes, challenge_nonce: str) -> RemoteWitnessServiceResponse:
        self._authorize(principal_id)
        self._check_namespace(namespace)
        _identity(request_id, "request_id")
        _hex(request_digest, "request_digest")
        _positive(expected_sequence, "expected_sequence", allow_zero=True)
        _hex(expected_record_digest, "expected_record_digest")
        _hex(record_digest, "record_digest")
        nonce = _nonce(challenge_nonce)
        expected_digest = build_advance_request_digest(
            namespace, request_id=request_id, request=request_payload,
            expected_sequence=expected_sequence,
            expected_record_digest=expected_record_digest, record_digest=record_digest,
        )
        if request_digest != expected_digest:
            raise RemoteWitnessProtocolError("REQUEST_DIGEST_MISMATCH")
        if type(envelope) is not bytes or not envelope or len(envelope) > 65536:
            raise RemoteWitnessProtocolError("commit envelope size/type invalid")
        try:
            parsed = json.loads(envelope.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise RemoteWitnessProtocolError("commit envelope is invalid JSON") from exc
        expected_fields = {
            "format", "witness_id", "namespace_id", "service_id", "generation",
            "service_epoch", "sequence", "request_id", "request_digest",
            "previous_record_digest", "record_digest",
        }
        if not isinstance(parsed, dict) or set(parsed) != expected_fields or _canonical(parsed) != envelope:
            raise RemoteWitnessProtocolError("commit envelope schema/canonicalization invalid")
        if (
            parsed["format"] != "cnc-time-authority-remote-witness-commit-envelope-v1"
            or parsed["witness_id"] != namespace.witness_id
            or parsed["namespace_id"] != namespace.namespace_id
            or parsed["service_id"] != namespace.service_id
            or parsed["generation"] != namespace.generation
            or parsed["service_epoch"] != namespace.service_epoch
            or parsed["sequence"] != expected_sequence + 1
            or parsed["request_id"] != request_id
            or parsed["request_digest"] != request_digest
            or parsed["previous_record_digest"] != expected_record_digest
            or parsed["record_digest"] != record_digest
        ):
            raise RemoteWitnessProtocolError("commit envelope/request binding mismatch")
        envelope_digest = anchor_digest(_ENVELOPE_DOMAIN, envelope)
        with self._lock:
            existing = self._requests.get(request_id)
            if existing is not None:
                old_request_digest, old_envelope_digest, old_commit = existing
                if old_request_digest != request_digest or old_envelope_digest != envelope_digest:
                    raise RemoteWitnessConflict("IDEMPOTENCY_KEY_REUSE")
                return self._sign_response(
                    "ADVANCE_CAS", "COMMITTED", request_id, request_digest, nonce,
                    self._record(old_commit))
            current = self._commits[-1] if self._commits else None
            current_sequence = current.sequence if current else 0
            current_digest = current.record_digest if current else _ZERO
            if expected_sequence != current_sequence or expected_record_digest != current_digest:
                raise RemoteWitnessConflict("CAS_CONFLICT")
            self._archive.setdefault(envelope_digest, envelope)
            if self._archive.get(envelope_digest) != envelope:
                raise RemoteWitnessProtocolError("ARCHIVE_READBACK_MISMATCH")
            commit = Commit(
                generation=namespace.generation, sequence=current_sequence + 1,
                request_id=request_id, request_digest=request_digest,
                record_digest=record_digest, envelope_digest=envelope_digest,
                previous_record_digest=current_digest, root_position=len(self._commits) + 1,
            )
            self._commits.append(commit)
            self._requests[request_id] = (request_digest, envelope_digest, commit)
            record = self._record(commit)
            response = self._sign_response(
                "ADVANCE_CAS", "COMMITTED", request_id, request_digest, nonce, record)
            if self.drop_advance_response_once:
                self.drop_advance_response_once = False
                raise RemoteOutcomeUnknown("ADVANCE_RESPONSE_LOST_AFTER_COMMIT")
            return response

    def get_request(self, namespace: RemoteWitnessNamespace, *, principal_id: str,
                    request_id: str, request_digest: str,
                    challenge_nonce: str) -> RemoteWitnessServiceResponse:
        self._authorize(principal_id)
        self._check_namespace(namespace)
        _identity(request_id, "request_id")
        _hex(request_digest, "request_digest")
        nonce = _nonce(challenge_nonce)
        lookup_digest = build_get_request_lookup_digest(namespace, request_id, request_digest)
        with self._lock:
            item = self._requests.get(request_id)
            if item is None:
                return self._sign_response("GET_REQUEST", "NOT_FOUND", request_id,
                                           lookup_digest, nonce, None)
            old_request_digest, _envelope_digest, commit = item
            if old_request_digest != request_digest:
                raise RemoteWitnessConflict("IDEMPOTENCY_KEY_REUSE")
            return self._sign_response("GET_REQUEST", "COMMITTED", request_id,
                                       lookup_digest, nonce, self._record(commit))


class RemoteWitnessProtocolClient:
    """Client that verifies exact request context and resolves lost responses safely."""

    def __init__(self, transport: RemoteWitnessTransport, namespace: RemoteWitnessNamespace,
                 trust: RemoteWitnessServiceTrust, *, principal_id: str) -> None:
        if not isinstance(transport, RemoteWitnessTransport):
            raise RemoteWitnessProtocolError("transport does not implement RemoteWitnessTransport")
        if (trust.witness_id, trust.namespace_id, trust.service_id, trust.generation, trust.service_epoch) != (
            namespace.witness_id, namespace.namespace_id, namespace.service_id,
            namespace.generation, namespace.service_epoch):
            raise RemoteWitnessProtocolError("namespace does not match external service trust pin")
        self.transport, self.namespace, self.trust = transport, namespace, trust
        self.principal_id = _identity(principal_id, "principal_id")

    @staticmethod
    def _nonce() -> str:
        return secrets.token_hex(32)

    def get_head(self) -> RemoteWitnessRecord | None:
        nonce = self._nonce()
        request_digest = build_get_head_request_digest(self.namespace)
        response = self.transport.get_head(
            self.namespace, principal_id=self.principal_id, challenge_nonce=nonce)
        verified = verify_remote_witness_response(
            response, trust=self.trust, expected_operation="GET_HEAD",
            expected_request_id=None, expected_request_digest=request_digest,
            expected_challenge_nonce=nonce,
        )
        return verified.record

    def get_request(self, request_id: str, request_digest: str) -> RemoteWitnessRecord | None:
        nonce = self._nonce()
        lookup_digest = build_get_request_lookup_digest(self.namespace, request_id, request_digest)
        response = self.transport.get_request(
            self.namespace, principal_id=self.principal_id, request_id=request_id,
            request_digest=request_digest, challenge_nonce=nonce)
        verified = verify_remote_witness_response(
            response, trust=self.trust, expected_operation="GET_REQUEST",
            expected_request_id=request_id, expected_request_digest=lookup_digest,
            expected_challenge_nonce=nonce,
        )
        return verified.record

    def make_request_digest(self, *, request_id: str, request: Mapping[str, Any],
                            expected_sequence: int, expected_record_digest: str,
                            record_digest: str) -> str:
        return build_advance_request_digest(
            self.namespace, request_id=request_id, request=request,
            expected_sequence=expected_sequence,
            expected_record_digest=expected_record_digest, record_digest=record_digest,
        )

    def advance_cas(self, *, request_id: str, request: Mapping[str, Any],
                    expected_sequence: int, expected_record_digest: str,
                    record_digest: str) -> RemoteWitnessRecord:
        _identity(request_id, "request_id")
        payload = dict(request)
        request_digest = self.make_request_digest(
            request_id=request_id, request=payload, expected_sequence=expected_sequence,
            expected_record_digest=expected_record_digest, record_digest=record_digest,
        )
        envelope = build_advance_envelope(
            self.namespace, request_id=request_id, request_digest=request_digest,
            expected_sequence=expected_sequence,
            expected_record_digest=expected_record_digest, record_digest=record_digest,
        )
        nonce = self._nonce()
        try:
            response = self.transport.advance_cas(
                self.namespace, principal_id=self.principal_id, request_id=request_id,
                request_digest=request_digest, request_payload=payload,
                expected_sequence=expected_sequence,
                expected_record_digest=expected_record_digest, record_digest=record_digest,
                envelope=envelope, challenge_nonce=nonce,
            )
            verified = verify_remote_witness_response(
                response, trust=self.trust, expected_operation="ADVANCE_CAS",
                expected_request_id=request_id, expected_request_digest=request_digest,
                expected_challenge_nonce=nonce, expected_previous_sequence=expected_sequence,
                expected_previous_digest=expected_record_digest,
            )
            if verified.record is None:
                raise RemoteWitnessProtocolError("successful AdvanceCAS omitted committed record")
            return verified.record
        except RemoteOutcomeUnknown:
            recovered = self.get_request(request_id, request_digest)
            if recovered is None:
                raise RemoteOutcomeUnknown("REQUEST_OUTCOME_NOT_FOUND; retry only the original request ID")
            if (recovered.sequence != expected_sequence + 1
                    or recovered.previous_record_digest != expected_record_digest
                    or recovered.record_digest != record_digest):
                raise RemoteWitnessConflict("RECOVERED_REQUEST_DOES_NOT_MATCH_ORIGINAL_CAS")
            return recovered


__all__ = [
    "RemoteWitnessProtocolError", "RemoteWitnessConflict", "RemoteWitnessUnavailable",
    "RemoteOutcomeUnknown", "RemoteWitnessNamespace", "RemoteWitnessServiceTrust",
    "RemoteWitnessRecord", "RemoteWitnessServiceResponse", "VerifiedRemoteWitnessReceipt",
    "RemoteWitnessTransport", "InMemoryRemoteWitnessServiceFake",
    "RemoteWitnessProtocolClient", "build_get_head_request_digest",
    "build_get_request_lookup_digest", "build_advance_request_digest",
    "build_advance_envelope", "verify_remote_witness_response",
]
