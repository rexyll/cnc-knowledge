from __future__ import annotations

import base64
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

from scripts.spare_parts_provider_grant_floor_witness_root_continuity_quorum import (
    RootContinuityQuorumError,
    RootContinuityQuorumMembership,
    root_continuity_checkpoint_digest,
    verify_quorum_certificate,
)
from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import (
    RootOfRootsTrustPin,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_quorum import (
    StatusProofArchiveHeadQuorumError,
    StatusProofArchiveHeadQuorumMembership,
    archive_head_checkpoint_digest,
    normalize_archive_head_checkpoint,
    verify_archive_head_quorum_certificate,
)

_ZERO = "0" * 64
_ROOT_CONTINUITY = "ROOT_CONTINUITY"
_ARCHIVE_HEAD = "STATUS_PROOF_ARCHIVE_HEAD"
_REQUEST_FORMAT = "cnc-root-of-roots-typed-request-v2"
_RECORD_FORMAT = "cnc-root-of-roots-record-v2"
_RECEIPT_FORMAT = "cnc-root-of-roots-typed-receipt-v2"
_REQUEST_DOMAIN = b"cnc-root-of-roots-typed-request-v2\0"
_RECORD_DOMAIN = b"cnc-root-of-roots-record-v2\0"
_RECEIPT_DOMAIN = b"cnc-root-of-roots-typed-receipt-v2\0"
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_NAMESPACE_RE = re.compile(r"/cnc/migration/isolated/[A-Za-z0-9][A-Za-z0-9._-]{0,63}/\Z")
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_NONCE_RE = re.compile(r"[0-9a-f]{64}\Z")


class RootOfRootsTypedError(RuntimeError):
    pass


class RootOfRootsTypedConflict(RootOfRootsTypedError):
    pass


class RootOfRootsTypedIntegrityError(RootOfRootsTypedError):
    pass


class RootOfRootsTypedUnavailable(RootOfRootsTypedError):
    pass


@dataclass(frozen=True)
class VerifiedRootOfRootsTypedReceipt:
    operation: str
    outcome: str
    checkpoint_kind: str
    archive_id: str | None
    witness_id: str
    namespace_id: str
    namespace_generation: str
    request_id: str | None
    request_digest: str | None
    record: Mapping[str, Any] | None
    head: Mapping[str, Any] | None


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise RootOfRootsTypedIntegrityError(f"{field.upper()}_INVALID")
    return value


def _namespace(value: Any) -> str:
    if not isinstance(value, str) or not _NAMESPACE_RE.fullmatch(value):
        raise RootOfRootsTypedIntegrityError("NAMESPACE_ID_INVALID")
    return value


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum or value > (1 << 63) - 1:
        raise RootOfRootsTypedIntegrityError(f"{field.upper()}_INVALID")
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _DIGEST_RE.fullmatch(value):
        raise RootOfRootsTypedIntegrityError(f"{field.upper()}_INVALID")
    return value


def _nonce(value: Any) -> str:
    if not isinstance(value, str) or not _NONCE_RE.fullmatch(value):
        raise RootOfRootsTypedIntegrityError("NONCE_INVALID")
    return value


def _canonical(value: Any) -> bytes:
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise RootOfRootsTypedIntegrityError("JCS_CANONICALIZATION_FAILED") from exc


def _domain_digest(domain: bytes, value: Mapping[str, Any]) -> str:
    return hashlib.sha256(domain + _canonical(dict(value))).hexdigest()


def _private_key(value: Ed25519PrivateKey | bytes) -> Ed25519PrivateKey:
    if isinstance(value, Ed25519PrivateKey):
        return value
    if isinstance(value, bytes) and len(value) == 32:
        return Ed25519PrivateKey.from_private_bytes(value)
    raise RootOfRootsTypedIntegrityError("SERVICE_SIGNING_KEY_INVALID")


def _raw_public_key(key: Ed25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def _decode_object(value: Mapping[str, Any] | bytes | str, field: str) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    def unique_pairs(pairs):
        result = {}
        for key, item in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = item
        return result
    try:
        raw = value.encode("utf-8") if isinstance(value, str) else value
        parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs)
    except (AttributeError, UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise RootOfRootsTypedIntegrityError(f"{field.upper()}_INVALID_JSON") from exc
    if not isinstance(parsed, dict):
        raise RootOfRootsTypedIntegrityError(f"{field.upper()}_MUST_BE_OBJECT")
    if not isinstance(raw, bytes) or _canonical(parsed) != raw:
        raise RootOfRootsTypedIntegrityError(f"{field.upper()}_NONCANONICAL_JSON")
    return parsed


def root_continuity_membership_id(membership: RootContinuityQuorumMembership) -> str:
    if not isinstance(membership, RootContinuityQuorumMembership):
        raise RootOfRootsTypedIntegrityError("ROOT_CONTINUITY_MEMBERSHIP_REQUIRED")
    body = {
        "membership_epoch": membership.membership_epoch,
        "threshold": membership.threshold,
        "members": [
            {"member_id": member_id, "public_key_sha256": hashlib.sha256(key).hexdigest()}
            for member_id, key in membership.member_public_keys.items()
        ],
    }
    return "root-continuity-" + hashlib.sha256(_canonical(body)).hexdigest()[:24]


def _normalise_typed_request(value: Any, operation: str) -> dict[str, Any]:
    fields = {
        "format", "operation", "checkpoint_kind", "archive_id",
        "witness_id", "namespace_id", "namespace_generation",
        "request_id", "nonce", "expected_external_sequence", "expected_record_digest",
        "expected_checkpoint_position", "expected_checkpoint_digest", "expected_absent",
        "certificate",
    }
    if not isinstance(value, Mapping) or set(value) != fields:
        raise RootOfRootsTypedIntegrityError("REQUEST_FIELDS_INVALID")
    request = dict(value)
    if request["format"] != _REQUEST_FORMAT or request["operation"] != operation:
        raise RootOfRootsTypedIntegrityError("REQUEST_FORMAT_OR_OPERATION_INVALID")
    if request["checkpoint_kind"] not in {_ROOT_CONTINUITY, _ARCHIVE_HEAD}:
        raise RootOfRootsTypedIntegrityError("UNKNOWN_CHECKPOINT_KIND")
    _identity(request["witness_id"], "witness_id")
    _namespace(request["namespace_id"])
    _identity(request["namespace_generation"], "namespace_generation")
    _identity(request["request_id"], "request_id")
    _nonce(request["nonce"])
    _integer(request["expected_external_sequence"], "expected_external_sequence")
    _digest(request["expected_record_digest"], "expected_record_digest")
    _integer(request["expected_checkpoint_position"], "expected_checkpoint_position")
    _digest(request["expected_checkpoint_digest"], "expected_checkpoint_digest")
    if not isinstance(request["expected_absent"], bool) or not isinstance(request["certificate"], Mapping):
        raise RootOfRootsTypedIntegrityError("REQUEST_ABSENT_OR_CERTIFICATE_INVALID")
    if request["checkpoint_kind"] == _ARCHIVE_HEAD:
        _identity(request["archive_id"], "archive_id")
    elif request["archive_id"] is not None:
        raise RootOfRootsTypedIntegrityError("ROOT_CONTINUITY_ARCHIVE_ID_MUST_BE_NULL")
    if operation == "INITIALIZE":
        if request["expected_absent"] is not True or (
            request["expected_external_sequence"], request["expected_record_digest"],
            request["expected_checkpoint_position"], request["expected_checkpoint_digest"],
        ) != (0, _ZERO, 0, _ZERO):
            raise RootOfRootsTypedConflict("INITIALIZE_REQUIRES_ZERO_ABSENT_FLOOR")
    elif request["expected_absent"] is not False or request["expected_external_sequence"] < 1:
        raise RootOfRootsTypedConflict("ADVANCE_CAS_REQUIRES_INITIALIZED_FLOOR")
    _canonical(request)
    return request


def root_of_roots_typed_request_digest(request: Mapping[str, Any]) -> str:
    return _domain_digest(_REQUEST_DOMAIN, request)


_RECORD_FIELDS = {
    "format", "checkpoint_kind", "witness_id", "namespace_id", "namespace_generation",
    "service_id", "service_epoch", "cluster_id", "external_sequence", "checkpoint_position",
    "checkpoint_digest", "membership_id", "membership_epoch", "archive_id", "checkpoint",
    "quorum_certificate_digest", "previous_checkpoint_digest", "previous_record_digest",
    "request_id", "request_digest",
}


def _normalise_typed_record(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise RootOfRootsTypedIntegrityError("RECORD_MUST_BE_OBJECT")
    record = dict(value)
    if set(record) != _RECORD_FIELDS | {"record_digest"} or record["format"] != _RECORD_FORMAT:
        raise RootOfRootsTypedIntegrityError("RECORD_FIELDS_OR_FORMAT_INVALID")
    if record["checkpoint_kind"] not in {_ROOT_CONTINUITY, _ARCHIVE_HEAD}:
        raise RootOfRootsTypedIntegrityError("RECORD_CHECKPOINT_KIND_INVALID")
    _identity(record["witness_id"], "witness_id")
    _namespace(record["namespace_id"])
    _identity(record["namespace_generation"], "namespace_generation")
    _identity(record["service_id"], "service_id")
    _integer(record["service_epoch"], "service_epoch", 1)
    _identity(record["cluster_id"], "cluster_id")
    _integer(record["external_sequence"], "external_sequence", 1)
    position = _integer(record["checkpoint_position"], "checkpoint_position", 1)
    _digest(record["checkpoint_digest"], "checkpoint_digest")
    _identity(record["membership_id"], "membership_id")
    _integer(record["membership_epoch"], "membership_epoch", 1)
    if record["checkpoint_kind"] == _ARCHIVE_HEAD:
        _identity(record["archive_id"], "archive_id")
        checkpoint = normalize_archive_head_checkpoint(record["checkpoint"])
        calculated = archive_head_checkpoint_digest(checkpoint)
        if checkpoint["archive_id"] != record["archive_id"]:
            raise RootOfRootsTypedIntegrityError("RECORD_ARCHIVE_ID_MISMATCH")
        if checkpoint["membership_id"] != record["membership_id"] or checkpoint["membership_epoch"] != record["membership_epoch"]:
            raise RootOfRootsTypedIntegrityError("RECORD_MEMBERSHIP_MISMATCH")
        if checkpoint["generation"] != position:
            raise RootOfRootsTypedIntegrityError("RECORD_CHECKPOINT_POSITION_MISMATCH")
    else:
        if record["archive_id"] is not None:
            raise RootOfRootsTypedIntegrityError("ROOT_CONTINUITY_RECORD_ARCHIVE_ID_INVALID")
        checkpoint = dict(record["checkpoint"])
        calculated = root_continuity_checkpoint_digest(checkpoint)
        if checkpoint.get("membership_epoch") != record["membership_epoch"]:
            raise RootOfRootsTypedIntegrityError("ROOT_CONTINUITY_MEMBERSHIP_EPOCH_MISMATCH")
        if checkpoint.get("position") != position:
            raise RootOfRootsTypedIntegrityError("ROOT_CONTINUITY_POSITION_MISMATCH")
        if (
            checkpoint.get("witness_id") != record["witness_id"]
            or checkpoint.get("namespace_id") != record["namespace_id"]
            or checkpoint.get("namespace_generation") != record["namespace_generation"]
        ):
            raise RootOfRootsTypedIntegrityError("ROOT_CONTINUITY_RECORD_SCOPE_MISMATCH")
    if calculated != record["checkpoint_digest"]:
        raise RootOfRootsTypedIntegrityError("RECORD_CHECKPOINT_DIGEST_MISMATCH")
    _digest(record["quorum_certificate_digest"], "quorum_certificate_digest")
    previous_checkpoint = _digest(record["previous_checkpoint_digest"], "previous_checkpoint_digest")
    previous_record = _digest(record["previous_record_digest"], "previous_record_digest")
    _identity(record["request_id"], "request_id")
    _digest(record["request_digest"], "request_digest")
    if record["external_sequence"] != position:
        raise RootOfRootsTypedIntegrityError("RECORD_SEQUENCE_POSITION_MISMATCH")
    if position == 1:
        if previous_checkpoint != _ZERO or previous_record != _ZERO:
            raise RootOfRootsTypedIntegrityError("RECORD_GENESIS_PREDECESSOR_INVALID")
    else:
        if previous_checkpoint == _ZERO or previous_record == _ZERO:
            raise RootOfRootsTypedIntegrityError("RECORD_NON_GENESIS_PREDECESSOR_REQUIRED")
        expected_previous = (
            checkpoint.get("previous_archive_checkpoint_digest")
            if record["checkpoint_kind"] == _ARCHIVE_HEAD
            else checkpoint.get("previous_checkpoint_digest")
        )
        if expected_previous != previous_checkpoint:
            raise RootOfRootsTypedIntegrityError("RECORD_CHECKPOINT_PREDECESSOR_MISMATCH")
    body = {key: record[key] for key in _RECORD_FIELDS}
    expected = _domain_digest(_RECORD_DOMAIN, body)
    if record["record_digest"] != expected:
        raise RootOfRootsTypedIntegrityError("RECORD_DIGEST_MISMATCH")
    return record


def _receipt_signature_input(body: Mapping[str, Any]) -> bytes:
    return _RECEIPT_DOMAIN + _canonical(dict(body))


def verify_root_of_roots_typed_receipt(
    receipt_value: Mapping[str, Any] | bytes | str,
    pin: RootOfRootsTrustPin,
    *,
    expected_nonce: str,
    expected_operation: str,
    expected_checkpoint_kind: str,
    expected_witness_id: str,
    expected_namespace_id: str,
    expected_namespace_generation: str,
    expected_archive_id: str | None = None,
    expected_request_id: str | None = None,
    expected_request_digest: str | None = None,
) -> VerifiedRootOfRootsTypedReceipt:
    receipt = _decode_object(receipt_value, "typed_receipt")
    fields = {
        "format", "service_id", "service_epoch", "cluster_id", "key_id", "trust_revision",
        "operation", "checkpoint_kind", "archive_id", "witness_id", "namespace_id",
        "namespace_generation", "request_id", "request_digest", "nonce", "outcome",
        "record", "head", "signature_base64",
    }
    if set(receipt) != fields or receipt["format"] != _RECEIPT_FORMAT:
        raise RootOfRootsTypedIntegrityError("RECEIPT_FIELDS_OR_FORMAT_INVALID")
    signature_text = receipt.pop("signature_base64")
    if (
        receipt["service_id"], receipt["service_epoch"], receipt["cluster_id"],
        receipt["key_id"], receipt["trust_revision"],
    ) != (pin.service_id, pin.service_epoch, pin.cluster_id, pin.key_id, pin.trust_revision):
        raise RootOfRootsTypedIntegrityError("SERVICE_TRUST_PIN_MISMATCH")
    if receipt["operation"] != expected_operation or receipt["checkpoint_kind"] != expected_checkpoint_kind:
        raise RootOfRootsTypedIntegrityError("RECEIPT_OPERATION_OR_KIND_MISMATCH")
    if (receipt["witness_id"], receipt["namespace_id"], receipt["namespace_generation"]) != (
        expected_witness_id, expected_namespace_id, expected_namespace_generation
    ):
        raise RootOfRootsTypedIntegrityError("RECEIPT_NAMESPACE_SCOPE_MISMATCH")
    if receipt["archive_id"] != expected_archive_id:
        raise RootOfRootsTypedIntegrityError("RECEIPT_ARCHIVE_SCOPE_MISMATCH")
    if receipt["nonce"] != _nonce(expected_nonce):
        raise RootOfRootsTypedIntegrityError("RECEIPT_NONCE_MISMATCH")
    if receipt["request_id"] != expected_request_id or receipt["request_digest"] != expected_request_digest:
        raise RootOfRootsTypedIntegrityError("RECEIPT_REQUEST_BINDING_MISMATCH")
    allowed_outcomes = {
        "INITIALIZE": {"COMMITTED"},
        "ADVANCE_CAS": {"COMMITTED"},
        "GET_HEAD": {"HEAD", "NOT_INITIALIZED"},
        "GET_REQUEST": {"COMMITTED", "NOT_FOUND"},
        "GET_RECORD": {"RECORD"},
    }
    if receipt["outcome"] not in allowed_outcomes.get(expected_operation, set()):
        raise RootOfRootsTypedIntegrityError("RECEIPT_OUTCOME_INVALID")
    for field in ("record", "head"):
        if receipt[field] is not None:
            record = _normalise_typed_record(receipt[field])
            if (
                record["checkpoint_kind"] != receipt["checkpoint_kind"]
                or record["archive_id"] != receipt["archive_id"]
                or record["witness_id"] != receipt["witness_id"]
                or record["namespace_id"] != receipt["namespace_id"]
                or record["namespace_generation"] != receipt["namespace_generation"]
            ):
                raise RootOfRootsTypedIntegrityError("RECEIPT_RECORD_SCOPE_MISMATCH")
    try:
        signature = base64.b64decode(signature_text, validate=True)
        Ed25519PublicKey.from_public_bytes(pin.public_key).verify(signature, _receipt_signature_input(receipt))
    except (ValueError, InvalidSignature, TypeError) as exc:
        raise RootOfRootsTypedIntegrityError("RECEIPT_SIGNATURE_INVALID") from exc
    record = _normalise_typed_record(receipt["record"]) if receipt["record"] is not None else None
    head = _normalise_typed_record(receipt["head"]) if receipt["head"] is not None else None
    if record is not None and head is not None:
        if (
            record["witness_id"] != head["witness_id"]
            or record["namespace_id"] != head["namespace_id"]
            or record["namespace_generation"] != head["namespace_generation"]
            or record["checkpoint_kind"] != head["checkpoint_kind"]
            or record["archive_id"] != head["archive_id"]
            or record["external_sequence"] > head["external_sequence"]
            or (
                record["external_sequence"] == head["external_sequence"]
                and record["record_digest"] != head["record_digest"]
            )
        ):
            raise RootOfRootsTypedIntegrityError("RECEIPT_RECORD_HEAD_CHAIN_MISMATCH")
    return VerifiedRootOfRootsTypedReceipt(
        operation=receipt["operation"], outcome=receipt["outcome"],
        checkpoint_kind=receipt["checkpoint_kind"], archive_id=receipt["archive_id"],
        witness_id=receipt["witness_id"], namespace_id=receipt["namespace_id"],
        namespace_generation=receipt["namespace_generation"],
        request_id=receipt["request_id"], request_digest=receipt["request_digest"],
        record=record, head=head,
    )


class InMemoryRootOfRootsTypedService:
    """Local reference for typed v2 records; not a production quorum service."""

    local_reference_only = True
    cross_node_supported = False
    rollback_resistant = False

    def __init__(
        self,
        *,
        service_id: str,
        service_epoch: int,
        cluster_id: str,
        key_id: str,
        trust_revision: int,
        signing_key: Ed25519PrivateKey | bytes,
        root_continuity_membership: RootContinuityQuorumMembership,
        archive_memberships: Mapping[str, StatusProofArchiveHeadQuorumMembership],
    ) -> None:
        self.service_id = _identity(service_id, "service_id")
        self.service_epoch = _integer(service_epoch, "service_epoch", 1)
        self.cluster_id = _identity(cluster_id, "cluster_id")
        self.key_id = _identity(key_id, "key_id")
        self.trust_revision = _integer(trust_revision, "trust_revision", 1)
        self.signing_key = _private_key(signing_key)
        if not isinstance(root_continuity_membership, RootContinuityQuorumMembership):
            raise RootOfRootsTypedIntegrityError("ROOT_CONTINUITY_MEMBERSHIP_REQUIRED")
        self.root_membership = root_continuity_membership
        self.root_membership_id = root_continuity_membership_id(root_continuity_membership)
        if not isinstance(archive_memberships, Mapping) or not archive_memberships:
            raise RootOfRootsTypedIntegrityError("ARCHIVE_MEMBERSHIP_REGISTRY_REQUIRED")
        members = {}
        for key, membership in archive_memberships.items():
            if not isinstance(membership, StatusProofArchiveHeadQuorumMembership):
                raise RootOfRootsTypedIntegrityError("ARCHIVE_MEMBERSHIP_TYPE_INVALID")
            if key != membership.membership_id:
                raise RootOfRootsTypedIntegrityError("ARCHIVE_MEMBERSHIP_REGISTRY_KEY_MISMATCH")
            members[key] = membership
        self.archive_memberships = dict(members)
        self._history: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self._requests: dict[tuple[str, str, str], tuple[str, dict[str, Any]]] = {}
        self._lock = threading.RLock()

    def trust_pin_for_test_only(self) -> RootOfRootsTrustPin:
        return RootOfRootsTrustPin(
            self.service_id, self.service_epoch, self.cluster_id,
            self.key_id, self.trust_revision, _raw_public_key(self.signing_key),
        )

    def _issue_receipt(
        self, *, operation: str, checkpoint_kind: str, archive_id: str | None,
        witness_id: str, namespace_id: str, namespace_generation: str,
        nonce: str, outcome: str, request_id: str | None = None,
        request_digest: str | None = None, record: Mapping[str, Any] | None = None,
        head: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        body = {
            "format": _RECEIPT_FORMAT,
            "service_id": self.service_id, "service_epoch": self.service_epoch,
            "cluster_id": self.cluster_id, "key_id": self.key_id,
            "trust_revision": self.trust_revision, "operation": operation,
            "checkpoint_kind": checkpoint_kind, "archive_id": archive_id,
            "witness_id": witness_id, "namespace_id": namespace_id,
            "namespace_generation": namespace_generation, "request_id": request_id,
            "request_digest": request_digest, "nonce": nonce, "outcome": outcome,
            "record": copy.deepcopy(dict(record)) if record is not None else None,
            "head": copy.deepcopy(dict(head)) if head is not None else None,
        }
        signature = self.signing_key.sign(_receipt_signature_input(body))
        return {**body, "signature_base64": base64.b64encode(signature).decode("ascii")}

    def _verify_certificate(
        self, request: Mapping[str, Any], current: Mapping[str, Any] | None
    ) -> tuple[dict[str, Any], str, int, str | None, int]:
        kind = request["checkpoint_kind"]
        floor_position = current["checkpoint_position"] if current else 0
        floor_digest = current["checkpoint_digest"] if current else _ZERO
        certificate = request["certificate"]
        if kind == _ROOT_CONTINUITY:
            try:
                verified = verify_quorum_certificate(
                    certificate,
                    self.root_membership,
                    minimum_checkpoint_position=floor_position,
                    minimum_checkpoint_digest=floor_digest,
                )
            except RootContinuityQuorumError as exc:
                raise RootOfRootsTypedIntegrityError("ROOT_CONTINUITY_CERTIFICATE_INVALID") from exc
            checkpoint = dict(verified.checkpoint)
            if (
                checkpoint["position"] != floor_position + 1
                or checkpoint["previous_checkpoint_digest"] != floor_digest
                or (checkpoint["witness_id"], checkpoint["namespace_id"], checkpoint["namespace_generation"])
                != (request["witness_id"], request["namespace_id"], request["namespace_generation"])
            ):
                raise RootOfRootsTypedConflict("ROOT_CONTINUITY_CHECKPOINT_SCOPE_OR_PREDECESSOR_MISMATCH")
            return checkpoint, verified.certificate_digest, self.root_membership_id, None, checkpoint["membership_epoch"]
        membership_id = certificate.get("membership_id") if isinstance(certificate, Mapping) else None
        membership = self.archive_memberships.get(membership_id)
        if membership is None:
            raise RootOfRootsTypedIntegrityError("ARCHIVE_QUORUM_MEMBERSHIP_NOT_REGISTERED")
        minimum_checkpoint = current["checkpoint"] if current else None
        try:
            verified = verify_archive_head_quorum_certificate(
                certificate,
                membership,
                minimum_generation=floor_position,
                minimum_checkpoint_digest=floor_digest,
                expected_archive_id=request["archive_id"],
                minimum_checkpoint=minimum_checkpoint,
            )
        except StatusProofArchiveHeadQuorumError as exc:
            raise RootOfRootsTypedIntegrityError("ARCHIVE_HEAD_QUORUM_CERTIFICATE_INVALID") from exc
        checkpoint = dict(verified["checkpoint"])
        if checkpoint["archive_id"] != request["archive_id"]:
            raise RootOfRootsTypedIntegrityError("ARCHIVE_CERTIFICATE_ID_SCOPE_MISMATCH")
        return checkpoint, verified["certificate_digest"], membership.membership_id, request["archive_id"], membership.membership_epoch

    def _commit(self, value: Mapping[str, Any], operation: str) -> dict[str, Any]:
        request = _normalise_typed_request(value, operation)
        key = (request["witness_id"], request["namespace_id"])
        request_key = (*key, request["request_id"])
        digest = root_of_roots_typed_request_digest(request)
        with self._lock:
            prior = self._requests.get(request_key)
            if prior is not None:
                if prior[0] != digest:
                    raise RootOfRootsTypedConflict("IDEMPOTENCY_KEY_REUSE")
                return copy.deepcopy(prior[1])
            history = self._history.get(key, [])
            current = history[-1] if history else None
            if operation == "INITIALIZE":
                if current is not None:
                    raise RootOfRootsTypedConflict("NAMESPACE_ALREADY_INITIALIZED")
            elif current is None:
                raise RootOfRootsTypedConflict("NAMESPACE_NOT_INITIALIZED")
            actual = (
                current["external_sequence"] if current else 0,
                current["record_digest"] if current else _ZERO,
                current["checkpoint_position"] if current else 0,
                current["checkpoint_digest"] if current else _ZERO,
            )
            expected = (
                request["expected_external_sequence"], request["expected_record_digest"],
                request["expected_checkpoint_position"], request["expected_checkpoint_digest"],
            )
            if actual != expected:
                raise RootOfRootsTypedConflict("TYPED_ROOT_OF_ROOTS_CAS_CONFLICT")
            if current is not None and (
                current["checkpoint_kind"] != request["checkpoint_kind"]
                or current["archive_id"] != request["archive_id"]
                or current["namespace_generation"] != request["namespace_generation"]
            ):
                raise RootOfRootsTypedConflict("NAMESPACE_CHECKPOINT_KIND_OR_SCOPE_PIN_MISMATCH")
            checkpoint, certificate_digest, membership_id, archive_id, membership_epoch = self._verify_certificate(request, current)
            checkpoint_digest = (
                archive_head_checkpoint_digest(checkpoint)
                if request["checkpoint_kind"] == _ARCHIVE_HEAD
                else root_continuity_checkpoint_digest(checkpoint)
            )
            position = current["checkpoint_position"] + 1 if current else 1
            if checkpoint_digest == _ZERO or position != checkpoint.get("generation", checkpoint.get("position")):
                raise RootOfRootsTypedIntegrityError("TYPED_CHECKPOINT_POSITION_OR_DIGEST_INVALID")
            body = {
                "format": _RECORD_FORMAT,
                "checkpoint_kind": request["checkpoint_kind"],
                "witness_id": request["witness_id"],
                "namespace_id": request["namespace_id"],
                "namespace_generation": request["namespace_generation"],
                "service_id": self.service_id,
                "service_epoch": self.service_epoch,
                "cluster_id": self.cluster_id,
                "external_sequence": position,
                "checkpoint_position": position,
                "checkpoint_digest": checkpoint_digest,
                "membership_id": membership_id,
                "membership_epoch": membership_epoch,
                "archive_id": archive_id,
                "checkpoint": checkpoint,
                "quorum_certificate_digest": certificate_digest,
                "previous_checkpoint_digest": actual[3],
                "previous_record_digest": actual[1],
                "request_id": request["request_id"],
                "request_digest": digest,
            }
            record = {**body, "record_digest": _domain_digest(_RECORD_DOMAIN, body)}
            receipt = self._issue_receipt(
                operation=operation, checkpoint_kind=request["checkpoint_kind"],
                archive_id=archive_id, witness_id=request["witness_id"],
                namespace_id=request["namespace_id"], namespace_generation=request["namespace_generation"],
                nonce=request["nonce"], outcome="COMMITTED", request_id=request["request_id"],
                request_digest=digest, record=record, head=record,
            )
            history.append(record)
            self._history[key] = history
            self._requests[request_key] = (digest, copy.deepcopy(receipt))
            return receipt

    def initialize_typed(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._commit(request, "INITIALIZE")

    def advance_typed_cas(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._commit(request, "ADVANCE_CAS")

    def get_typed_head(
        self, witness_id: str, namespace_id: str, namespace_generation: str,
        checkpoint_kind: str, archive_id: str | None, nonce: str,
    ) -> dict[str, Any]:
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _namespace(namespace_id)
        generation = _identity(namespace_generation, "namespace_generation")
        _nonce(nonce)
        if checkpoint_kind not in {_ROOT_CONTINUITY, _ARCHIVE_HEAD}:
            raise RootOfRootsTypedIntegrityError("UNKNOWN_CHECKPOINT_KIND")
        if checkpoint_kind == _ARCHIVE_HEAD:
            archive_id = _identity(archive_id, "archive_id")
        elif archive_id is not None:
            raise RootOfRootsTypedIntegrityError("ROOT_CONTINUITY_ARCHIVE_ID_MUST_BE_NULL")
        with self._lock:
            history = self._history.get((witness_id, namespace_id), [])
            head = history[-1] if history else None
            if head is not None and (
                head["checkpoint_kind"] != checkpoint_kind
                or head["archive_id"] != archive_id
                or head["namespace_generation"] != generation
            ):
                raise RootOfRootsTypedIntegrityError("NAMESPACE_CHECKPOINT_KIND_OR_SCOPE_PIN_MISMATCH")
            return self._issue_receipt(
                operation="GET_HEAD", checkpoint_kind=checkpoint_kind, archive_id=archive_id,
                witness_id=witness_id, namespace_id=namespace_id, namespace_generation=generation,
                nonce=nonce, outcome="HEAD" if head else "NOT_INITIALIZED",
                record=head, head=head,
            )

    def get_typed_request(
        self, witness_id: str, namespace_id: str, namespace_generation: str,
        checkpoint_kind: str, archive_id: str | None, request_id: str,
        request_digest: str, nonce: str,
    ) -> dict[str, Any]:
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _namespace(namespace_id)
        generation = _identity(namespace_generation, "namespace_generation")
        request_id = _identity(request_id, "request_id")
        request_digest = _digest(request_digest, "request_digest")
        _nonce(nonce)
        if checkpoint_kind not in {_ROOT_CONTINUITY, _ARCHIVE_HEAD}:
            raise RootOfRootsTypedIntegrityError("UNKNOWN_CHECKPOINT_KIND")
        if checkpoint_kind == _ARCHIVE_HEAD:
            archive_id = _identity(archive_id, "archive_id")
        elif archive_id is not None:
            raise RootOfRootsTypedIntegrityError("ROOT_CONTINUITY_ARCHIVE_ID_MUST_BE_NULL")
        with self._lock:
            key = (witness_id, namespace_id, request_id)
            prior = self._requests.get(key)
            if prior is None:
                return self._issue_receipt(
                    operation="GET_REQUEST", checkpoint_kind=checkpoint_kind, archive_id=archive_id,
                    witness_id=witness_id, namespace_id=namespace_id, namespace_generation=generation,
                    nonce=nonce, outcome="NOT_FOUND", request_id=request_id, request_digest=request_digest,
                )
            if prior[0] != request_digest:
                raise RootOfRootsTypedConflict("REQUEST_DIGEST_MISMATCH")
            receipt = copy.deepcopy(prior[1])
            if receipt["checkpoint_kind"] != checkpoint_kind or receipt["archive_id"] != archive_id:
                raise RootOfRootsTypedIntegrityError("REQUEST_CHECKPOINT_KIND_OR_SCOPE_MISMATCH")
            record = receipt["record"]
            if record["namespace_generation"] != generation:
                raise RootOfRootsTypedIntegrityError("REQUEST_NAMESPACE_GENERATION_MISMATCH")
            return self._issue_receipt(
                operation="GET_REQUEST", checkpoint_kind=checkpoint_kind, archive_id=archive_id,
                witness_id=witness_id, namespace_id=namespace_id, namespace_generation=generation,
                nonce=nonce, outcome="COMMITTED", request_id=request_id, request_digest=request_digest,
                record=record, head=self._history[(witness_id, namespace_id)][-1],
            )

    def get_typed_record(
        self, witness_id: str, namespace_id: str, namespace_generation: str,
        checkpoint_kind: str, archive_id: str | None, position: int, nonce: str,
    ) -> dict[str, Any]:
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _namespace(namespace_id)
        generation = _identity(namespace_generation, "namespace_generation")
        position = _integer(position, "position", 1)
        _nonce(nonce)
        with self._lock:
            history = self._history.get((witness_id, namespace_id), [])
            record = history[position - 1] if position <= len(history) else None
            if record is None:
                raise RootOfRootsTypedConflict("TYPED_RECORD_NOT_FOUND")
            if (
                record["checkpoint_kind"] != checkpoint_kind
                or record["archive_id"] != archive_id
                or record["namespace_generation"] != generation
            ):
                raise RootOfRootsTypedIntegrityError("TYPED_RECORD_SCOPE_MISMATCH")
            return self._issue_receipt(
                operation="GET_RECORD", checkpoint_kind=checkpoint_kind, archive_id=archive_id,
                witness_id=witness_id, namespace_id=namespace_id, namespace_generation=generation,
                nonce=nonce, outcome="RECORD", record=record,
                head=history[-1],
            )


__all__ = [
    "InMemoryRootOfRootsTypedService",
    "RootOfRootsTypedConflict",
    "RootOfRootsTypedError",
    "RootOfRootsTypedIntegrityError",
    "RootOfRootsTypedUnavailable",
    "VerifiedRootOfRootsTypedReceipt",
    "root_continuity_membership_id",
    "root_of_roots_typed_request_digest",
    "verify_root_of_roots_typed_receipt",
]
