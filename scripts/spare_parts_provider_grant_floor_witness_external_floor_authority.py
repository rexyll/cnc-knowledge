#!/usr/bin/env python3
"""Independent-custody Root-of-Roots External Floor Authority reference protocol.

The SQLite implementation is LOCAL ONLY. It is deliberately separate from the
Root-of-Roots database and uses a distinct signing identity and separately
provisioned Root-of-Roots trust pin. Two local SQLite files, processes, or
software keys do not create an independent production failure domain.
"""
from __future__ import annotations

import base64
import hashlib
import sqlite3
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Protocol

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import (
    RootOfRootsConflict,
    RootOfRootsError,
    RootOfRootsExternalFloor,
    RootOfRootsIntegrityError,
    RootOfRootsRollback,
    RootOfRootsTrustPin,
    _canonical,
    _decode_object,
    _digest,
    _identity,
    _namespace,
    _nonce,
    _normalise_record,
    _private_key,
    _raw_public_key,
    _receipt_signature_input,
    verify_root_of_roots_receipt,
    verify_root_of_roots_record_receipt,
)


_REQUEST_FORMAT = "cnc-root-of-roots-external-floor-authority-request-v1"
_RECEIPT_FORMAT = "cnc-root-of-roots-external-floor-authority-receipt-v1"
_REQUEST_DOMAIN = b"cnc-root-of-roots-external-floor-authority-request-v1\x00"
_RECEIPT_DOMAIN = b"cnc-root-of-roots-external-floor-authority-receipt-v1\x00"
_ZERO = "0" * 64
_SCHEMA_VERSION = 1
_REQUEST_FIELDS = frozenset({
    "format", "operation", "witness_id", "namespace_id", "namespace_generation",
    "request_id", "nonce", "expected_absent", "expected_external_sequence",
    "expected_record_digest", "expected_checkpoint_position",
    "expected_checkpoint_digest", "root_receipt",
})
_RECEIPT_FIELDS = frozenset({
    "format", "authority_id", "authority_epoch", "cluster_id", "key_id",
    "trust_revision", "operation", "witness_id", "namespace_id",
    "namespace_generation", "request_id", "request_digest", "nonce", "outcome",
    "floor", "head_record", "head_root_receipt", "head_previous_floor",
    "record", "root_receipt", "previous_floor", "commit_receipt",
})
_MUTATIONS = {"INITIALIZE_FLOOR", "ADVANCE_FLOOR_CAS"}
_READS = {"GET_FLOOR", "GET_REQUEST"}


class ExternalFloorAuthorityError(RuntimeError):
    """Base External Floor Authority protocol/service error."""


class ExternalFloorAuthorityConflict(ExternalFloorAuthorityError):
    """CAS conflict or request identity/idempotency conflict."""


class ExternalFloorAuthorityIntegrityError(ExternalFloorAuthorityError):
    """Invalid persisted state, source evidence, or signed receipt."""


class ExternalFloorAuthorityRollback(ExternalFloorAuthorityIntegrityError):
    """The authority returned a floor below, forked from, or skipping a known floor."""


class ExternalFloorAuthorityUnavailable(ExternalFloorAuthorityError):
    """The authority cannot establish an authoritative outcome."""


@dataclass(frozen=True)
class RootOfRootsExternalFloorAuthorityTrustPin:
    """Authority identity and raw Ed25519 key provisioned out-of-band."""

    authority_id: str
    authority_epoch: int
    cluster_id: str
    key_id: str
    trust_revision: int
    public_key: bytes

    def __post_init__(self) -> None:
        _identity(self.authority_id, "authority_id")
        _integer(self.authority_epoch, "authority_epoch", 1)
        _identity(self.cluster_id, "cluster_id")
        _identity(self.key_id, "key_id")
        _integer(self.trust_revision, "trust_revision", 1)
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise ExternalFloorAuthorityError("authority trust pin requires 32 raw Ed25519 public-key bytes")


@dataclass(frozen=True)
class VerifiedExternalFloorAuthorityReceipt:
    operation: str
    outcome: str
    witness_id: str
    namespace_id: str
    namespace_generation: str
    request_id: str | None
    request_digest: str | None
    floor: RootOfRootsExternalFloor
    record_digest: str | None


class RootOfRootsExternalFloorAuthority(Protocol):
    """Transport-neutral interface for a separately provisioned floor authority."""

    def initialize_floor(self, request: Mapping[str, Any]) -> dict[str, Any]: ...
    def advance_floor_cas(self, request: Mapping[str, Any]) -> dict[str, Any]: ...
    def get_record(
        self, witness_id: str, namespace_id: str, external_sequence: int, nonce: str
    ) -> dict[str, Any]: ...
    def get_floor(
        self, witness_id: str, namespace_id: str, namespace_generation: str, nonce: str
    ) -> dict[str, Any]: ...
    def get_request(
        self, witness_id: str, namespace_id: str, namespace_generation: str,
        request_id: str, request_digest: str, nonce: str,
    ) -> dict[str, Any]: ...


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum or value > (1 << 63) - 1:
        raise ExternalFloorAuthorityError(f"{field} must be a bounded integer")
    return value


def _floor_dict(floor: RootOfRootsExternalFloor) -> dict[str, Any]:
    return {
        "external_sequence": floor.external_sequence,
        "record_digest": floor.record_digest,
        "checkpoint_position": floor.checkpoint_position,
        "checkpoint_digest": floor.checkpoint_digest,
    }


def _floor_from_value(value: Any) -> RootOfRootsExternalFloor:
    if not isinstance(value, Mapping) or set(value) != {
        "external_sequence", "record_digest", "checkpoint_position", "checkpoint_digest"
    }:
        raise ExternalFloorAuthorityIntegrityError("floor fields mismatch")
    try:
        return RootOfRootsExternalFloor(
            external_sequence=_integer(value["external_sequence"], "external_sequence"),
            record_digest=_digest(value["record_digest"], "record_digest"),
            checkpoint_position=_integer(value["checkpoint_position"], "checkpoint_position"),
            checkpoint_digest=_digest(value["checkpoint_digest"], "checkpoint_digest"),
        )
    except (ValueError, RootOfRootsError) as exc:
        raise ExternalFloorAuthorityIntegrityError("invalid External Floor value") from exc



def _canonical_object(raw: bytes, field: str) -> dict[str, Any]:
    """Decode a persisted JSON object and require its canonical RFC 8785 encoding."""
    try:
        value = _decode_object(raw, field)
        if _canonical(value) != raw:
            raise ExternalFloorAuthorityIntegrityError(f"{field} is not canonical JSON")
        return value
    except (RootOfRootsError, TypeError, ValueError) as exc:
        raise ExternalFloorAuthorityIntegrityError(f"{field} is not valid canonical JSON") from exc



def external_floor_authority_request_digest(request: Mapping[str, Any]) -> str:
    return hashlib.sha256(_REQUEST_DOMAIN + _canonical(dict(request))).hexdigest()


def _authority_signature_input(body: Mapping[str, Any]) -> bytes:
    return _RECEIPT_DOMAIN + _canonical(dict(body))


def _normalise_request(value: Any, operation: str) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != _REQUEST_FIELDS:
        raise ExternalFloorAuthorityIntegrityError("External Floor request fields mismatch")
    request = dict(value)
    if request["format"] != _REQUEST_FORMAT or request["operation"] != operation:
        raise ExternalFloorAuthorityIntegrityError("External Floor request format/operation mismatch")
    _identity(request["witness_id"], "witness_id")
    _namespace(request["namespace_id"])
    _identity(request["namespace_generation"], "namespace_generation")
    _identity(request["request_id"], "request_id")
    _nonce(request["nonce"])
    if not isinstance(request["expected_absent"], bool):
        raise ExternalFloorAuthorityIntegrityError("expected_absent must be boolean")
    _integer(request["expected_external_sequence"], "expected_external_sequence")
    _digest(request["expected_record_digest"], "expected_record_digest")
    _integer(request["expected_checkpoint_position"], "expected_checkpoint_position")
    _digest(request["expected_checkpoint_digest"], "expected_checkpoint_digest")
    if not isinstance(request["root_receipt"], Mapping):
        raise ExternalFloorAuthorityIntegrityError("root_receipt must be an object")
    request["root_receipt"] = dict(request["root_receipt"])
    _canonical(request)
    expected = (
        request["expected_external_sequence"],
        request["expected_record_digest"],
        request["expected_checkpoint_position"],
        request["expected_checkpoint_digest"],
    )
    if operation == "INITIALIZE_FLOOR":
        if request["expected_absent"] is not True or expected != (0, _ZERO, 0, _ZERO):
            raise ExternalFloorAuthorityConflict("INITIALIZE_FLOOR requires explicit expected-absent zero floor")
    elif request["expected_absent"] is not False or request["expected_external_sequence"] < 1:
        raise ExternalFloorAuthorityConflict("ADVANCE_FLOOR_CAS requires an initialized floor")
    return request


@dataclass(frozen=True)
class VerifiedRootOfRootsRecordEvidence:
    record: dict[str, Any]
    head: dict[str, Any]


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
) -> VerifiedRootOfRootsRecordEvidence:
    """Verify a signed historical record independently of a possibly newer head.

    The target record must be exactly the next step above floor. The signed
    current head may be later, but it must be in the same service/scope and
    must not precede the requested target. Catch-up still advances one record
    at a time; a newer head is never copied directly into the floor.
    """
    if isinstance(receipt_value, (bytes, str)):
        receipt = _decode_object(receipt_value, "Root-of-Roots GetRecord receipt")
    elif isinstance(receipt_value, Mapping):
        receipt = dict(receipt_value)
    else:
        raise ExternalFloorAuthorityIntegrityError("GetRecord receipt must be an object")
    from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import (
        _RECEIPT_FIELDS,
        _RECEIPT_FORMAT,
    )
    if set(receipt) != _RECEIPT_FIELDS:
        raise ExternalFloorAuthorityIntegrityError("GetRecord receipt fields mismatch")
    signature_text = receipt.pop("signature_base64")
    if not isinstance(signature_text, str):
        raise ExternalFloorAuthorityIntegrityError("GetRecord signature must be base64 text")
    body = _normalise_root_receipt_body(receipt)
    if body["format"] != _RECEIPT_FORMAT or body["operation"] != "GET_RECORD":
        raise ExternalFloorAuthorityIntegrityError("Root-of-Roots receipt is not GET_RECORD")
    if (
        body["service_id"], body["service_epoch"], body["cluster_id"],
        body["key_id"], body["trust_revision"],
    ) != (
        pin.service_id, pin.service_epoch, pin.cluster_id, pin.key_id, pin.trust_revision
    ):
        raise ExternalFloorAuthorityIntegrityError("Root-of-Roots GetRecord service trust pin mismatch")
    witness_id = _identity(expected_witness_id, "expected_witness_id")
    namespace_id = _namespace(expected_namespace_id)
    generation = _identity(expected_namespace_generation, "expected_namespace_generation")
    if (body["witness_id"], body["namespace_id"]) != (witness_id, namespace_id):
        raise ExternalFloorAuthorityIntegrityError("Root-of-Roots GetRecord scope mismatch")
    if body["request_id"] is not None or body["request_digest"] is not None:
        raise ExternalFloorAuthorityIntegrityError("GetRecord must not be bound to a mutation request identity")
    if body["nonce"] != _nonce(expected_nonce):
        raise ExternalFloorAuthorityIntegrityError("Root-of-Roots GetRecord nonce mismatch")
    try:
        signature = base64.b64decode(signature_text, validate=True)
        if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != signature_text:
            raise ValueError("noncanonical signature")
        Ed25519PublicKey.from_public_bytes(pin.public_key).verify(
            signature, _receipt_signature_input(body)
        )
    except (InvalidSignature, ValueError) as exc:
        raise ExternalFloorAuthorityIntegrityError("Root-of-Roots GetRecord signature is invalid") from exc

    if body["outcome"] != "RECORD" or not isinstance(body["record"], Mapping) or not isinstance(body["head"], Mapping):
        raise ExternalFloorAuthorityIntegrityError("GetRecord receipt must contain RECORD and signed head")
    record = _normalise_record(body["record"])
    head = _normalise_record(body["head"])
    target_sequence = _integer(expected_external_sequence, "expected_external_sequence", 1)
    if (
        record["external_sequence"] != target_sequence
        or target_sequence != floor.external_sequence + 1
        or record["checkpoint_position"] != floor.checkpoint_position + 1
        or record["previous_record_digest"] != floor.record_digest
        or record["previous_checkpoint_digest"] != floor.checkpoint_digest
    ):
        raise RootOfRootsRollback("ROOT_RECORD_DOES_NOT_EXTEND_CURRENT_EXTERNAL_FLOOR")
    for candidate in (record, head):
        if (
            candidate["service_id"], candidate["service_epoch"], candidate["cluster_id"]
        ) != (pin.service_id, pin.service_epoch, pin.cluster_id):
            raise ExternalFloorAuthorityIntegrityError("Root-of-Roots record/head identity differs from pin")
        if (
            candidate["witness_id"], candidate["namespace_id"], candidate["namespace_generation"]
        ) != (witness_id, namespace_id, generation):
            raise ExternalFloorAuthorityIntegrityError("Root-of-Roots record/head namespace generation mismatch")
    if (
        head["external_sequence"] < record["external_sequence"]
        or head["checkpoint_position"] < record["checkpoint_position"]
        or (
            head["external_sequence"] == record["external_sequence"]
            and head["record_digest"] != record["record_digest"]
        )
    ):
        raise ExternalFloorAuthorityIntegrityError("Root-of-Roots current head precedes or forks requested record")
    return VerifiedRootOfRootsRecordEvidence(record=record, head=head)


def _normalise_root_receipt_body(value: Any) -> dict[str, Any]:
    from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import (
        _normalise_receipt_body,
    )
    return _normalise_receipt_body(value)


def _root_receipt_source(
    root_receipt: Mapping[str, Any],
    root_pin: RootOfRootsTrustPin,
    previous_floor: RootOfRootsExternalFloor,
    *,
    witness_id: str,
    namespace_id: str,
    namespace_generation: str,
) -> dict[str, Any]:
    receipt = dict(root_receipt)
    operation = receipt.get("operation")
    if operation == "GET_RECORD":
        nonce = receipt.get("nonce")
        sequence = receipt.get("record", {}).get("external_sequence") if isinstance(receipt.get("record"), Mapping) else None
        try:
            verified_record = verify_root_of_roots_record_receipt(
                receipt,
                root_pin,
                previous_floor,
                expected_nonce=nonce,
                expected_witness_id=witness_id,
                expected_namespace_id=namespace_id,
                expected_namespace_generation=namespace_generation,
                expected_external_sequence=sequence,
            )
        except (RootOfRootsError, ExternalFloorAuthorityError) as exc:
            raise ExternalFloorAuthorityIntegrityError("Root-of-Roots GetRecord evidence verification failed") from exc
        return verified_record.record

    if operation not in {"INITIALIZE", "ADVANCE_CAS", "GET_REQUEST"}:
        raise ExternalFloorAuthorityIntegrityError("source Root-of-Roots receipt is not a committed mutation, GetRequest recovery, or GetRecord evidence")
    request_id = receipt.get("request_id")
    request_digest = receipt.get("request_digest")
    nonce = receipt.get("nonce")
    try:
        verified = verify_root_of_roots_receipt(
            receipt,
            root_pin,
            previous_floor,
            expected_nonce=nonce,
            expected_operation=operation,
            expected_witness_id=witness_id,
            expected_namespace_id=namespace_id,
            expected_namespace_generation=namespace_generation,
            expected_request_id=request_id,
            expected_request_digest=request_digest,
            allow_head_ahead=(operation == "GET_REQUEST"),
        )
    except (RootOfRootsError, RootOfRootsRollback) as exc:
        raise ExternalFloorAuthorityIntegrityError("Root-of-Roots source receipt verification failed") from exc
    if verified.outcome != "COMMITTED" or verified.record_digest is None:
        raise ExternalFloorAuthorityIntegrityError("Root-of-Roots source receipt is not COMMITTED")
    if not isinstance(receipt.get("record"), Mapping):
        raise ExternalFloorAuthorityIntegrityError("Root-of-Roots source receipt lacks the committed record")
    record = _normalise_record(receipt["record"])
    if (
        record["record_digest"] != verified.record_digest
        or record["witness_id"] != witness_id
        or record["namespace_id"] != namespace_id
        or record["namespace_generation"] != namespace_generation
    ):
        raise ExternalFloorAuthorityIntegrityError("Root-of-Roots record scope/result differs from verified receipt")
    _assert_successor(record, previous_floor)
    return record


def _assert_successor(
    record_value: Mapping[str, Any],
    previous_floor: RootOfRootsExternalFloor,
) -> RootOfRootsExternalFloor:
    record = _normalise_record(record_value)
    expected_sequence = previous_floor.external_sequence + 1
    if (
        record["external_sequence"] != expected_sequence
        or record["checkpoint_position"] != previous_floor.checkpoint_position + 1
        or record["previous_record_digest"] != previous_floor.record_digest
        or record["previous_checkpoint_digest"] != previous_floor.checkpoint_digest
    ):
        raise ExternalFloorAuthorityConflict("floor record must advance exactly one step from the current four-field floor")
    return RootOfRootsExternalFloor.from_record(record)


def verify_external_floor_authority_receipt(
    receipt_value: Mapping[str, Any] | bytes | str,
    pin: RootOfRootsExternalFloorAuthorityTrustPin,
    root_pin: RootOfRootsTrustPin,
    *,
    expected_nonce: str,
    expected_operation: str,
    expected_witness_id: str,
    expected_namespace_id: str,
    expected_namespace_generation: str,
    expected_request_id: str | None = None,
    expected_request_digest: str | None = None,
    minimum_floor: RootOfRootsExternalFloor | None = None,
) -> VerifiedExternalFloorAuthorityReceipt:
    """Verify the Authority signature and its Root-of-Roots source proof.

    minimum_floor must come from the caller's independently retained state when
    the caller needs to detect rollback of the Authority itself.
    """
    if isinstance(receipt_value, (bytes, str)):
        body_value = _decode_object(receipt_value, "External Floor Authority receipt")
    elif isinstance(receipt_value, Mapping):
        body_value = dict(receipt_value)
    else:
        raise ExternalFloorAuthorityIntegrityError("receipt must be an object")
    if set(body_value) != _RECEIPT_FIELDS | {"signature_base64"}:
        raise ExternalFloorAuthorityIntegrityError("External Floor Authority receipt fields mismatch")
    signature_text = body_value.pop("signature_base64")
    if body_value["format"] != _RECEIPT_FORMAT:
        raise ExternalFloorAuthorityIntegrityError("unsupported External Floor Authority receipt format")
    identity = (
        _identity(body_value["authority_id"], "authority_id"),
        _integer(body_value["authority_epoch"], "authority_epoch", 1),
        _identity(body_value["cluster_id"], "cluster_id"),
        _identity(body_value["key_id"], "key_id"),
        _integer(body_value["trust_revision"], "trust_revision", 1),
    )
    if identity != (
        pin.authority_id, pin.authority_epoch, pin.cluster_id, pin.key_id, pin.trust_revision
    ):
        raise ExternalFloorAuthorityIntegrityError("External Floor Authority identity/trust pin mismatch")
    operation = body_value["operation"]
    if operation != expected_operation or operation not in _MUTATIONS | _READS:
        raise ExternalFloorAuthorityIntegrityError("External Floor Authority operation mismatch")
    witness_id = _identity(expected_witness_id, "expected_witness_id")
    namespace_id = _namespace(expected_namespace_id)
    generation = _identity(expected_namespace_generation, "expected_namespace_generation")
    if (body_value["witness_id"], body_value["namespace_id"], body_value["namespace_generation"]) != (
        witness_id, namespace_id, generation
    ):
        raise ExternalFloorAuthorityIntegrityError("External Floor Authority namespace/generation mismatch")
    if body_value["nonce"] != _nonce(expected_nonce):
        raise ExternalFloorAuthorityIntegrityError("External Floor Authority nonce mismatch")
    if body_value["request_id"] != expected_request_id or body_value["request_digest"] != expected_request_digest:
        raise ExternalFloorAuthorityIntegrityError("External Floor Authority request identity mismatch")
    if not isinstance(signature_text, str):
        raise ExternalFloorAuthorityIntegrityError("Authority signature must be base64 text")
    try:
        signature = base64.b64decode(signature_text, validate=True)
        if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != signature_text:
            raise ValueError("noncanonical signature")
        Ed25519PublicKey.from_public_bytes(pin.public_key).verify(
            signature, _authority_signature_input(body_value)
        )
    except (InvalidSignature, ValueError) as exc:
        raise ExternalFloorAuthorityIntegrityError("External Floor Authority signature is invalid") from exc

    floor = _floor_from_value(body_value["floor"])
    head_record = body_value["head_record"]
    head_root_receipt = body_value["head_root_receipt"]
    head_previous_value = body_value["head_previous_floor"]
    if floor.external_sequence == 0:
        if head_record is not None or head_root_receipt is not None or head_previous_value is not None:
            raise ExternalFloorAuthorityIntegrityError("zero floor must not contain a head record/proof")
    else:
        if not isinstance(head_record, Mapping) or not isinstance(head_root_receipt, Mapping) or not isinstance(head_previous_value, Mapping):
            raise ExternalFloorAuthorityIntegrityError("nonzero floor lacks its Root-of-Roots chain proof")
        head = _normalise_record(head_record)
        previous_head_floor = _floor_from_value(head_previous_value)
        if RootOfRootsExternalFloor.from_record(head) != floor:
            raise ExternalFloorAuthorityIntegrityError("Authority floor differs from signed head record")
        try:
            _root_receipt_source(
                head_root_receipt, root_pin, previous_head_floor,
                witness_id=witness_id, namespace_id=namespace_id,
                namespace_generation=generation,
            )
        except (ExternalFloorAuthorityIntegrityError, ExternalFloorAuthorityConflict) as exc:
            raise ExternalFloorAuthorityIntegrityError("Authority head Root-of-Roots proof is invalid") from exc
        if head["record_digest"] != floor.record_digest:
            raise ExternalFloorAuthorityIntegrityError("Authority head digest mismatch")

    if minimum_floor is not None:
        _assert_floor_not_rolled_back(floor, minimum_floor, head_record)

    record_value = body_value["record"]
    root_receipt_value = body_value["root_receipt"]
    previous_value = body_value["previous_floor"]
    commit_receipt_value = body_value["commit_receipt"]
    record: dict[str, Any] | None = None
    if operation in _MUTATIONS:
        if body_value["outcome"] != "COMMITTED":
            raise ExternalFloorAuthorityIntegrityError("floor mutation receipt is not COMMITTED")
        if not isinstance(record_value, Mapping) or not isinstance(root_receipt_value, Mapping) or not isinstance(previous_value, Mapping):
            raise ExternalFloorAuthorityIntegrityError("committed floor receipt lacks source evidence")
        previous_floor = _floor_from_value(previous_value)
        record = _normalise_record(record_value)
        if _assert_successor(record, previous_floor) != floor:
            raise ExternalFloorAuthorityIntegrityError("committed record and authority floor differ")
        _root_receipt_source(
            root_receipt_value, root_pin, previous_floor,
            witness_id=witness_id, namespace_id=namespace_id,
            namespace_generation=generation,
        )
        if record != _normalise_record(root_receipt_value["record"]):
            raise ExternalFloorAuthorityIntegrityError("Authority record differs from Root-of-Roots signed record")
        if commit_receipt_value is not None:
            raise ExternalFloorAuthorityIntegrityError("mutation response must not nest a commit receipt")
    elif operation == "GET_FLOOR":
        if body_value["outcome"] not in {"FLOOR", "NOT_INITIALIZED"}:
            raise ExternalFloorAuthorityIntegrityError("unsupported GET_FLOOR outcome")
        if floor.external_sequence == 0:
            if body_value["outcome"] != "NOT_INITIALIZED" or any(
                v is not None for v in (record_value, root_receipt_value, previous_value, commit_receipt_value)
            ):
                raise ExternalFloorAuthorityIntegrityError("uninitialized floor response is inconsistent")
        else:
            if (
                body_value["outcome"] != "FLOOR"
                or not isinstance(record_value, Mapping)
                or not isinstance(root_receipt_value, Mapping)
                or not isinstance(previous_value, Mapping)
                or commit_receipt_value is not None
            ):
                raise ExternalFloorAuthorityIntegrityError("GET_FLOOR evidence is incomplete")
            previous_floor = _floor_from_value(previous_value)
            record = _normalise_record(record_value)
            if record != _normalise_record(head_record) or _assert_successor(record, previous_floor) != floor:
                raise ExternalFloorAuthorityIntegrityError("GET_FLOOR record does not match head")
            _root_receipt_source(
                root_receipt_value, root_pin, previous_floor,
                witness_id=witness_id, namespace_id=namespace_id,
                namespace_generation=generation,
            )
    else:
        if body_value["outcome"] == "NOT_FOUND":
            if any(v is not None for v in (record_value, root_receipt_value, previous_value, commit_receipt_value)):
                raise ExternalFloorAuthorityIntegrityError("NOT_FOUND response contains a committed result")
        elif body_value["outcome"] == "COMMITTED":
            if (
                not isinstance(record_value, Mapping)
                or not isinstance(root_receipt_value, Mapping)
                or not isinstance(previous_value, Mapping)
                or not isinstance(commit_receipt_value, Mapping)
            ):
                raise ExternalFloorAuthorityIntegrityError("GET_REQUEST committed result lacks original evidence")
            record = _normalise_record(record_value)
            previous_floor = _floor_from_value(previous_value)
            if _assert_successor(record, previous_floor) != RootOfRootsExternalFloor.from_record(record):
                raise ExternalFloorAuthorityIntegrityError("GET_REQUEST result record is not a valid successor")
            _root_receipt_source(
                root_receipt_value, root_pin, previous_floor,
                witness_id=witness_id, namespace_id=namespace_id,
                namespace_generation=generation,
            )
            commit_operation = commit_receipt_value.get("operation")
            commit_nonce = commit_receipt_value.get("nonce")
            commit_id = commit_receipt_value.get("request_id")
            commit_digest = commit_receipt_value.get("request_digest")
            verified_commit = verify_external_floor_authority_receipt(
                commit_receipt_value, pin, root_pin,
                expected_nonce=commit_nonce,
                expected_operation=commit_operation,
                expected_witness_id=witness_id,
                expected_namespace_id=namespace_id,
                expected_namespace_generation=generation,
                expected_request_id=commit_id,
                expected_request_digest=commit_digest,
            )
            if verified_commit.outcome != "COMMITTED" or verified_commit.record_digest != record["record_digest"]:
                raise ExternalFloorAuthorityIntegrityError("GET_REQUEST does not bind its original committed result")
            if body_value["request_id"] != commit_id or body_value["request_digest"] != commit_digest:
                raise ExternalFloorAuthorityIntegrityError("GET_REQUEST identity differs from original commit")
        else:
            raise ExternalFloorAuthorityIntegrityError("unsupported GET_REQUEST outcome")

    return VerifiedExternalFloorAuthorityReceipt(
        operation=operation,
        outcome=body_value["outcome"],
        witness_id=witness_id,
        namespace_id=namespace_id,
        namespace_generation=generation,
        request_id=body_value["request_id"],
        request_digest=body_value["request_digest"],
        floor=floor,
        record_digest=record["record_digest"] if record is not None else None,
    )


def _assert_floor_not_rolled_back(
    actual: RootOfRootsExternalFloor,
    minimum: RootOfRootsExternalFloor,
    actual_record: Mapping[str, Any] | None,
) -> None:
    if actual.external_sequence < minimum.external_sequence:
        raise ExternalFloorAuthorityRollback("EXTERNAL_FLOOR_AUTHORITY_BELOW_CLIENT_FLOOR")
    if actual.external_sequence == minimum.external_sequence:
        if actual != minimum:
            raise ExternalFloorAuthorityRollback("EXTERNAL_FLOOR_AUTHORITY_SAME_SEQUENCE_FORK")
    elif actual.external_sequence == minimum.external_sequence + 1:
        if not isinstance(actual_record, Mapping):
            raise ExternalFloorAuthorityRollback("EXTERNAL_FLOOR_AUTHORITY_SUCCESSOR_RECORD_MISSING")
        record = _normalise_record(actual_record)
        if (
            record["previous_record_digest"] != minimum.record_digest
            or record["previous_checkpoint_digest"] != minimum.checkpoint_digest
            or record["checkpoint_position"] != minimum.checkpoint_position + 1
        ):
            raise ExternalFloorAuthorityRollback("EXTERNAL_FLOOR_AUTHORITY_SUCCESSOR_DOES_NOT_EXTEND_CLIENT_FLOOR")
    else:
        raise ExternalFloorAuthorityRollback("EXTERNAL_FLOOR_AUTHORITY_SKIPS_CLIENT_FLOOR")


def _pin_digest(pin: RootOfRootsTrustPin) -> str:
    value = {
        "service_id": pin.service_id,
        "service_epoch": pin.service_epoch,
        "cluster_id": pin.cluster_id,
        "key_id": pin.key_id,
        "trust_revision": pin.trust_revision,
        "public_key_base64": base64.b64encode(pin.public_key).decode("ascii"),
    }
    return hashlib.sha256(_canonical(value)).hexdigest()


class SQLiteRootOfRootsExternalFloorAuthority:
    """Restart-persistent local SQLite authority with transactional floor CAS."""

    local_only = True

    def __init__(
        self,
        database: str | Path,
        *,
        authority_id: str,
        authority_epoch: int,
        cluster_id: str,
        key_id: str,
        trust_revision: int,
        signing_key: Ed25519PrivateKey | bytes,
        root_of_roots_pin: RootOfRootsTrustPin,
        timeout: float = 15.0,
    ) -> None:
        if not isinstance(root_of_roots_pin, RootOfRootsTrustPin):
            raise ExternalFloorAuthorityError("Root-of-Roots trust pin must be provisioned explicitly")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= 300:
            raise ExternalFloorAuthorityError("SQLITE_TIMEOUT_INVALID")
        raw = str(database)
        if not raw or raw == ":memory:" or raw.startswith("file:"):
            raise ExternalFloorAuthorityError("PERSISTENT_DATABASE_REQUIRED")
        try:
            self.database = str(Path(raw).expanduser().resolve())
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ExternalFloorAuthorityUnavailable("EXTERNAL_FLOOR_DATABASE_PATH_UNAVAILABLE") from exc
        self.timeout = float(timeout)
        self.authority_id = _identity(authority_id, "authority_id")
        self.authority_epoch = _integer(authority_epoch, "authority_epoch", 1)
        self.cluster_id = _identity(cluster_id, "cluster_id")
        self.key_id = _identity(key_id, "key_id")
        self.trust_revision = _integer(trust_revision, "trust_revision", 1)
        self.signing_key = _private_key(signing_key)
        self.root_of_roots_pin = root_of_roots_pin
        self._initialize_database()
        self._initialize_configuration_and_validate()

    def trust_pin_for_test_only(self) -> RootOfRootsExternalFloorAuthorityTrustPin:
        return RootOfRootsExternalFloorAuthorityTrustPin(
            self.authority_id, self.authority_epoch, self.cluster_id,
            self.key_id, self.trust_revision, _raw_public_key(self.signing_key),
        )

    def _configuration(self) -> tuple[Any, ...]:
        public_digest = hashlib.sha256(_raw_public_key(self.signing_key)).hexdigest()
        return (
            self.authority_id, self.authority_epoch, self.cluster_id,
            self.key_id, self.trust_revision, public_digest,
            _pin_digest(self.root_of_roots_pin),
        )

    def _connect(self) -> sqlite3.Connection:
        db = None
        try:
            db = sqlite3.connect(self.database, timeout=self.timeout, isolation_level=None)
            db.row_factory = sqlite3.Row
            db.execute(f"PRAGMA busy_timeout={max(1, int(self.timeout * 1000))}")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            return db
        except sqlite3.Error as exc:
            if db is not None:
                db.close()
            raise ExternalFloorAuthorityUnavailable("EXTERNAL_FLOOR_SQLITE_UNAVAILABLE") from exc

    def _initialize_database(self) -> None:
        schema = """
        CREATE TABLE IF NOT EXISTS external_floor_authority_config(
            singleton INTEGER PRIMARY KEY CHECK(singleton=1),
            authority_id TEXT NOT NULL,
            authority_epoch INTEGER NOT NULL,
            cluster_id TEXT NOT NULL,
            key_id TEXT NOT NULL,
            trust_revision INTEGER NOT NULL,
            authority_public_key_sha256 TEXT NOT NULL,
            root_service_pin_sha256 TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS external_floor_authority_records(
            witness_id TEXT NOT NULL,
            namespace_id TEXT NOT NULL,
            namespace_generation TEXT NOT NULL,
            external_sequence INTEGER NOT NULL CHECK(external_sequence>=1),
            record_digest TEXT NOT NULL,
            record_json BLOB NOT NULL,
            root_receipt_json BLOB NOT NULL,
            previous_floor_json BLOB NOT NULL,
            PRIMARY KEY(witness_id,namespace_id,external_sequence),
            UNIQUE(witness_id,namespace_id,record_digest)
        );
        CREATE TABLE IF NOT EXISTS external_floor_authority_requests(
            witness_id TEXT NOT NULL,
            namespace_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            request_digest TEXT NOT NULL,
            request_json BLOB NOT NULL,
            receipt_json BLOB NOT NULL,
            external_sequence INTEGER NOT NULL CHECK(external_sequence>=1),
            PRIMARY KEY(witness_id,namespace_id,request_id),
            UNIQUE(witness_id,namespace_id,external_sequence),
            FOREIGN KEY(witness_id,namespace_id,external_sequence)
                REFERENCES external_floor_authority_records(witness_id,namespace_id,external_sequence)
        );
        CREATE TABLE IF NOT EXISTS external_floor_authority_heads(
            witness_id TEXT NOT NULL,
            namespace_id TEXT NOT NULL,
            namespace_generation TEXT NOT NULL,
            external_sequence INTEGER NOT NULL CHECK(external_sequence>=1),
            record_digest TEXT NOT NULL,
            checkpoint_position INTEGER NOT NULL CHECK(checkpoint_position>=1),
            checkpoint_digest TEXT NOT NULL,
            PRIMARY KEY(witness_id,namespace_id),
            FOREIGN KEY(witness_id,namespace_id,external_sequence)
                REFERENCES external_floor_authority_records(witness_id,namespace_id,external_sequence)
        );
        """
        db = self._connect()
        try:
            mode = str(db.execute("PRAGMA journal_mode=WAL").fetchone()[0]).lower()
            if mode != "wal":
                raise ExternalFloorAuthorityUnavailable("EXTERNAL_FLOOR_SQLITE_WAL_REQUIRED")
            db.execute("BEGIN IMMEDIATE")
            version = int(db.execute("PRAGMA user_version").fetchone()[0])
            if version not in (0, _SCHEMA_VERSION):
                raise ExternalFloorAuthorityIntegrityError("EXTERNAL_FLOOR_SCHEMA_VERSION_UNSUPPORTED")
            for statement in schema.split(";"):
                if statement.strip():
                    db.execute(statement)
            if version == 0:
                db.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")
            db.execute("COMMIT")
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise ExternalFloorAuthorityUnavailable("EXTERNAL_FLOOR_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def _assert_configuration(self, db: sqlite3.Connection) -> None:
        row = db.execute("SELECT * FROM external_floor_authority_config WHERE singleton=1").fetchone()
        if row is None:
            raise ExternalFloorAuthorityIntegrityError("EXTERNAL_FLOOR_CONFIG_MISSING")
        actual = (
            str(row["authority_id"]), int(row["authority_epoch"]), str(row["cluster_id"]),
            str(row["key_id"]), int(row["trust_revision"]),
            str(row["authority_public_key_sha256"]), str(row["root_service_pin_sha256"]),
        )
        if actual != self._configuration():
            raise ExternalFloorAuthorityIntegrityError("EXTERNAL_FLOOR_AUTHORITY_OR_ROOT_PIN_MISMATCH")

    def _initialize_configuration_and_validate(self) -> None:
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM external_floor_authority_config WHERE singleton=1").fetchone()
            if row is None:
                existing = any(
                    db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone() is not None
                    for table in (
                        "external_floor_authority_records",
                        "external_floor_authority_requests",
                        "external_floor_authority_heads",
                    )
                )
                if existing:
                    raise ExternalFloorAuthorityIntegrityError("EXTERNAL_FLOOR_CONFIG_MISSING")
                db.execute(
                    """INSERT INTO external_floor_authority_config
                    (singleton,authority_id,authority_epoch,cluster_id,key_id,trust_revision,
                     authority_public_key_sha256,root_service_pin_sha256)
                    VALUES(1,?,?,?,?,?,?,?)""",
                    self._configuration(),
                )
            else:
                self._assert_configuration(db)
            rows = db.execute(
                """SELECT witness_id,namespace_id FROM external_floor_authority_heads
                UNION SELECT witness_id,namespace_id FROM external_floor_authority_records
                UNION SELECT witness_id,namespace_id FROM external_floor_authority_requests"""
            ).fetchall()
            for row in rows:
                self._load_namespace(db, (str(row["witness_id"]), str(row["namespace_id"])))
            db.execute("COMMIT")
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise ExternalFloorAuthorityUnavailable("EXTERNAL_FLOOR_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def _load_namespace(
        self,
        db: sqlite3.Connection,
        key: tuple[str, str],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        records = db.execute(
            """SELECT * FROM external_floor_authority_records
            WHERE witness_id=? AND namespace_id=? ORDER BY external_sequence""", key
        ).fetchall()
        requests = db.execute(
            """SELECT * FROM external_floor_authority_requests
            WHERE witness_id=? AND namespace_id=? ORDER BY external_sequence""", key
        ).fetchall()
        head = db.execute(
            """SELECT * FROM external_floor_authority_heads
            WHERE witness_id=? AND namespace_id=?""", key
        ).fetchone()
        if not records:
            if requests or head is not None:
                raise ExternalFloorAuthorityIntegrityError("EXTERNAL_FLOOR_ORPHAN_HEAD_OR_REQUEST")
            return [], [], []
        if head is None or len(records) != len(requests):
            raise ExternalFloorAuthorityIntegrityError("EXTERNAL_FLOOR_CHAIN_OR_REQUEST_GAP")
        loaded_records: list[dict[str, Any]] = []
        loaded_receipts: list[dict[str, Any]] = []
        loaded_requests: list[dict[str, Any]] = []
        previous_floor = RootOfRootsExternalFloor()
        generation: str | None = None
        authority_pin = self.trust_pin_for_test_only()
        for sequence, (record_row, request_row) in enumerate(zip(records, requests), 1):
            record_raw = bytes(record_row["record_json"])
            root_raw = bytes(record_row["root_receipt_json"])
            previous_raw = bytes(record_row["previous_floor_json"])
            record = _normalise_record(_canonical_object(record_raw, "External Floor persisted record"))
            root_receipt = _canonical_object(root_raw, "External Floor persisted Root-of-Roots receipt")
            stored_previous = _floor_from_value(_canonical_object(previous_raw, "External Floor previous floor"))
            if (
                int(record_row["external_sequence"]) != sequence
                or record["external_sequence"] != sequence
                or str(record_row["record_digest"]) != record["record_digest"]
                or stored_previous != previous_floor
            ):
                raise ExternalFloorAuthorityIntegrityError("EXTERNAL_FLOOR_RECORD_ROW_OR_SEQUENCE_MISMATCH")
            if generation is None:
                generation = record["namespace_generation"]
            if (
                str(record_row["witness_id"]) != key[0]
                or str(record_row["namespace_id"]) != key[1]
                or str(record_row["namespace_generation"]) != generation
                or record["witness_id"] != key[0]
                or record["namespace_id"] != key[1]
                or record["namespace_generation"] != generation
            ):
                raise ExternalFloorAuthorityIntegrityError("EXTERNAL_FLOOR_NAMESPACE_GENERATION_MISMATCH")
            new_floor = _assert_successor(record, previous_floor)
            operation = "INITIALIZE_FLOOR" if sequence == 1 else "ADVANCE_FLOOR_CAS"
            request_raw = bytes(request_row["request_json"])
            request = _normalise_request(
                _canonical_object(request_raw, "External Floor persisted request"), operation
            )
            request_digest = external_floor_authority_request_digest(request)
            if (
                str(request_row["witness_id"]) != key[0]
                or str(request_row["namespace_id"]) != key[1]
                or str(request_row["request_id"]) != request["request_id"]
                or str(request_row["request_digest"]) != request_digest
                or int(request_row["external_sequence"]) != sequence
                or request["witness_id"] != key[0]
                or request["namespace_id"] != key[1]
                or request["namespace_generation"] != generation
                or request["root_receipt"] != root_receipt
                or request["expected_external_sequence"] != previous_floor.external_sequence
                or request["expected_record_digest"] != previous_floor.record_digest
                or request["expected_checkpoint_position"] != previous_floor.checkpoint_position
                or request["expected_checkpoint_digest"] != previous_floor.checkpoint_digest
                or request["expected_absent"] != (sequence == 1)
            ):
                raise ExternalFloorAuthorityIntegrityError("EXTERNAL_FLOOR_REQUEST_BINDING_INVALID")
            root_record = _root_receipt_source(
                root_receipt, self.root_of_roots_pin, previous_floor,
                witness_id=key[0], namespace_id=key[1], namespace_generation=generation,
            )
            if root_record != record:
                raise ExternalFloorAuthorityIntegrityError("EXTERNAL_FLOOR_ROOT_RECORD_MISMATCH")
            receipt_raw = bytes(request_row["receipt_json"])
            receipt = _canonical_object(receipt_raw, "External Floor persisted Authority receipt")
            verified = verify_external_floor_authority_receipt(
                receipt, authority_pin, self.root_of_roots_pin,
                expected_nonce=request["nonce"],
                expected_operation=operation,
                expected_witness_id=key[0],
                expected_namespace_id=key[1],
                expected_namespace_generation=generation,
                expected_request_id=request["request_id"],
                expected_request_digest=request_digest,
            )
            if verified.outcome != "COMMITTED" or verified.floor != new_floor or verified.record_digest != record["record_digest"]:
                raise ExternalFloorAuthorityIntegrityError("EXTERNAL_FLOOR_PERSISTED_RECEIPT_MISMATCH")
            loaded_records.append(record)
            loaded_receipts.append(receipt)
            loaded_requests.append(request)
            previous_floor = new_floor

        last = loaded_records[-1]
        if (
            int(head["external_sequence"]) != len(loaded_records)
            or str(head["namespace_generation"]) != generation
            or str(head["record_digest"]) != last["record_digest"]
            or int(head["checkpoint_position"]) != last["checkpoint_position"]
            or str(head["checkpoint_digest"]) != last["checkpoint_digest"]
        ):
            raise ExternalFloorAuthorityIntegrityError("EXTERNAL_FLOOR_HEAD_MISMATCH")
        return loaded_records, loaded_receipts, loaded_requests

    def _issue_receipt(
        self,
        *,
        operation: str,
        witness_id: str,
        namespace_id: str,
        namespace_generation: str,
        nonce: str,
        outcome: str,
        floor: RootOfRootsExternalFloor,
        head_record: dict[str, Any] | None,
        head_root_receipt: dict[str, Any] | None,
        head_previous_floor: RootOfRootsExternalFloor | None,
        request_id: str | None = None,
        request_digest: str | None = None,
        record: dict[str, Any] | None = None,
        root_receipt: dict[str, Any] | None = None,
        previous_floor: RootOfRootsExternalFloor | None = None,
        commit_receipt: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        body = {
            "format": _RECEIPT_FORMAT,
            "authority_id": self.authority_id,
            "authority_epoch": self.authority_epoch,
            "cluster_id": self.cluster_id,
            "key_id": self.key_id,
            "trust_revision": self.trust_revision,
            "operation": operation,
            "witness_id": witness_id,
            "namespace_id": namespace_id,
            "namespace_generation": namespace_generation,
            "request_id": request_id,
            "request_digest": request_digest,
            "nonce": nonce,
            "outcome": outcome,
            "floor": _floor_dict(floor),
            "head_record": dict(head_record) if head_record is not None else None,
            "head_root_receipt": dict(head_root_receipt) if head_root_receipt is not None else None,
            "head_previous_floor": _floor_dict(head_previous_floor) if head_previous_floor is not None else None,
            "record": dict(record) if record is not None else None,
            "root_receipt": dict(root_receipt) if root_receipt is not None else None,
            "previous_floor": _floor_dict(previous_floor) if previous_floor is not None else None,
            "commit_receipt": dict(commit_receipt) if commit_receipt is not None else None,
        }
        signature = self.signing_key.sign(_authority_signature_input(body))
        return {**body, "signature_base64": base64.b64encode(signature).decode("ascii")}

    def _read_current(
        self, db: sqlite3.Connection, key: tuple[str, str]
    ) -> tuple[RootOfRootsExternalFloor, dict[str, Any] | None, dict[str, Any] | None, RootOfRootsExternalFloor | None]:
        records, receipts, _ = self._load_namespace(db, key)
        if not records:
            return RootOfRootsExternalFloor(), None, None, None
        record = records[-1]
        root_receipt = receipts[-1]
        previous = RootOfRootsExternalFloor(
            record["external_sequence"] - 1,
            record["previous_record_digest"],
            record["checkpoint_position"] - 1,
            record["previous_checkpoint_digest"],
        )
        return RootOfRootsExternalFloor.from_record(record), record, root_receipt, previous

    def _mutate(self, value: Mapping[str, Any], operation: str) -> dict[str, Any]:
        request = _normalise_request(value, operation)
        request_digest = external_floor_authority_request_digest(request)
        key = (request["witness_id"], request["namespace_id"])
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self._assert_configuration(db)
            self._load_namespace(db, key)
            prior = db.execute(
                """SELECT request_digest,receipt_json FROM external_floor_authority_requests
                WHERE witness_id=? AND namespace_id=? AND request_id=?""",
                (*key, request["request_id"]),
            ).fetchone()
            if prior is not None:
                if str(prior["request_digest"]) != request_digest:
                    raise ExternalFloorAuthorityConflict("EXTERNAL_FLOOR_IDEMPOTENCY_KEY_REUSE")
                receipt = _canonical_object(bytes(prior["receipt_json"]), "stored External Floor receipt")
                db.execute("COMMIT")
                return receipt

            previous, _head, _head_root, _head_previous = self._read_current(db, key)
            if (
                request["expected_external_sequence"] != previous.external_sequence
                or request["expected_record_digest"] != previous.record_digest
                or request["expected_checkpoint_position"] != previous.checkpoint_position
                or request["expected_checkpoint_digest"] != previous.checkpoint_digest
                or request["expected_absent"] != (previous.external_sequence == 0)
            ):
                raise ExternalFloorAuthorityConflict("EXTERNAL_FLOOR_FOUR_FIELD_CAS_CONFLICT")
            record = _root_receipt_source(
                request["root_receipt"], self.root_of_roots_pin, previous,
                witness_id=request["witness_id"],
                namespace_id=request["namespace_id"],
                namespace_generation=request["namespace_generation"],
            )
            floor = _assert_successor(record, previous)
            new_receipt = self._issue_receipt(
                operation=operation,
                witness_id=request["witness_id"],
                namespace_id=request["namespace_id"],
                namespace_generation=request["namespace_generation"],
                nonce=request["nonce"],
                outcome="COMMITTED",
                floor=floor,
                head_record=record,
                head_root_receipt=request["root_receipt"],
                head_previous_floor=previous,
                request_id=request["request_id"],
                request_digest=request_digest,
                record=record,
                root_receipt=request["root_receipt"],
                previous_floor=previous,
            )
            record_raw = _canonical(record)
            root_raw = _canonical(request["root_receipt"])
            previous_raw = _canonical(_floor_dict(previous))
            request_raw = _canonical(request)
            receipt_raw = _canonical(new_receipt)
            db.execute(
                """INSERT INTO external_floor_authority_records
                (witness_id,namespace_id,namespace_generation,external_sequence,
                 record_digest,record_json,root_receipt_json,previous_floor_json)
                VALUES(?,?,?,?,?,?,?,?)""",
                (
                    key[0], key[1], request["namespace_generation"],
                    record["external_sequence"], record["record_digest"],
                    record_raw, root_raw, previous_raw,
                ),
            )
            db.execute(
                """INSERT INTO external_floor_authority_requests
                (witness_id,namespace_id,request_id,request_digest,request_json,receipt_json,external_sequence)
                VALUES(?,?,?,?,?,?,?)""",
                (
                    key[0], key[1], request["request_id"], request_digest,
                    request_raw, receipt_raw, record["external_sequence"],
                ),
            )
            db.execute(
                """INSERT INTO external_floor_authority_heads
                (witness_id,namespace_id,namespace_generation,external_sequence,
                 record_digest,checkpoint_position,checkpoint_digest)
                VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(witness_id,namespace_id) DO UPDATE SET
                    namespace_generation=excluded.namespace_generation,
                    external_sequence=excluded.external_sequence,
                    record_digest=excluded.record_digest,
                    checkpoint_position=excluded.checkpoint_position,
                    checkpoint_digest=excluded.checkpoint_digest""",
                (
                    key[0], key[1], request["namespace_generation"],
                    record["external_sequence"], record["record_digest"],
                    record["checkpoint_position"], record["checkpoint_digest"],
                ),
            )
            db.execute("COMMIT")
            return new_receipt
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise ExternalFloorAuthorityUnavailable("EXTERNAL_FLOOR_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def initialize_floor(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._mutate(request, "INITIALIZE_FLOOR")

    def advance_floor_cas(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._mutate(request, "ADVANCE_FLOOR_CAS")

    def get_floor(
        self, witness_id: str, namespace_id: str, namespace_generation: str, nonce: str
    ) -> dict[str, Any]:
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _namespace(namespace_id)
        generation = _identity(namespace_generation, "namespace_generation")
        nonce = _nonce(nonce)
        db = self._connect()
        try:
            db.execute("BEGIN")
            self._assert_configuration(db)
            floor, record, root_receipt, previous = self._read_current(db, (witness_id, namespace_id))
            if record is not None and record["namespace_generation"] != generation:
                raise ExternalFloorAuthorityIntegrityError("EXTERNAL_FLOOR_NAMESPACE_GENERATION_MISMATCH")
            receipt = self._issue_receipt(
                operation="GET_FLOOR",
                witness_id=witness_id,
                namespace_id=namespace_id,
                namespace_generation=generation,
                nonce=nonce,
                outcome="FLOOR" if record is not None else "NOT_INITIALIZED",
                floor=floor,
                head_record=record,
                head_root_receipt=root_receipt,
                head_previous_floor=previous,
                record=record,
                root_receipt=root_receipt,
                previous_floor=previous,
            )
            db.execute("COMMIT")
            return receipt
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise ExternalFloorAuthorityUnavailable("EXTERNAL_FLOOR_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def get_request(
        self, witness_id: str, namespace_id: str, namespace_generation: str,
        request_id: str, request_digest: str, nonce: str,
    ) -> dict[str, Any]:
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _namespace(namespace_id)
        generation = _identity(namespace_generation, "namespace_generation")
        request_id = _identity(request_id, "request_id")
        request_digest = _digest(request_digest, "request_digest")
        nonce = _nonce(nonce)
        key = (witness_id, namespace_id)
        db = self._connect()
        try:
            db.execute("BEGIN")
            self._assert_configuration(db)
            floor, head, head_root, head_previous = self._read_current(db, key)
            if head is not None and head["namespace_generation"] != generation:
                raise ExternalFloorAuthorityIntegrityError("EXTERNAL_FLOOR_NAMESPACE_GENERATION_MISMATCH")
            row = db.execute(
                """SELECT request_digest,external_sequence,receipt_json FROM external_floor_authority_requests
                WHERE witness_id=? AND namespace_id=? AND request_id=?""",
                (*key, request_id),
            ).fetchone()
            record = root_receipt = previous = commit_receipt = None
            outcome = "NOT_FOUND"
            if row is not None:
                if str(row["request_digest"]) != request_digest:
                    raise ExternalFloorAuthorityConflict("EXTERNAL_FLOOR_IDEMPOTENCY_KEY_REUSE")
                stored = _canonical_object(bytes(row["receipt_json"]), "stored External Floor commit receipt")
                record = stored["record"]
                root_receipt = stored["root_receipt"]
                previous = stored["previous_floor"]
                commit_receipt = stored
                outcome = "COMMITTED"
            receipt = self._issue_receipt(
                operation="GET_REQUEST",
                witness_id=witness_id,
                namespace_id=namespace_id,
                namespace_generation=generation,
                nonce=nonce,
                outcome=outcome,
                floor=floor,
                head_record=head,
                head_root_receipt=head_root,
                head_previous_floor=head_previous,
                request_id=request_id,
                request_digest=request_digest,
                record=record,
                root_receipt=root_receipt,
                previous_floor=RootOfRootsExternalFloor(**previous) if previous is not None else None,
                commit_receipt=commit_receipt,
            )
            db.execute("COMMIT")
            return receipt
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise ExternalFloorAuthorityUnavailable("EXTERNAL_FLOOR_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()


class RootOfRootsExternalFloorCoordinator:
    """Client-side dual-verification and unknown-outcome recovery coordinator."""

    def __init__(
        self,
        root_service,
        authority: RootOfRootsExternalFloorAuthority,
        *,
        root_of_roots_pin: RootOfRootsTrustPin,
        authority_pin: RootOfRootsExternalFloorAuthorityTrustPin,
    ) -> None:
        self.root_service = root_service
        self.authority = authority
        self.root_pin = root_of_roots_pin
        self.authority_pin = authority_pin

    def _authority_floor(
        self,
        witness_id: str,
        namespace_id: str,
        namespace_generation: str,
        nonce: str,
        minimum_floor: RootOfRootsExternalFloor | None,
    ) -> RootOfRootsExternalFloor:
        receipt = self.authority.get_floor(witness_id, namespace_id, namespace_generation, nonce)
        verified = verify_external_floor_authority_receipt(
            receipt, self.authority_pin, self.root_pin,
            expected_nonce=nonce,
            expected_operation="GET_FLOOR",
            expected_witness_id=witness_id,
            expected_namespace_id=namespace_id,
            expected_namespace_generation=namespace_generation,
            minimum_floor=minimum_floor,
        )
        return verified.floor

    def _apply_root_receipt(
        self,
        root_receipt: Mapping[str, Any],
        *,
        authority_request_id: str,
        authority_nonce: str,
        floor_read_nonce: str,
        authority_recovery_nonce: str,
        minimum_floor: RootOfRootsExternalFloor | None = None,
        known_floor: RootOfRootsExternalFloor | None = None,
    ) -> VerifiedExternalFloorAuthorityReceipt:
        source = dict(root_receipt)
        witness_id = _identity(source.get("witness_id"), "witness_id")
        namespace_id = _namespace(source.get("namespace_id"))
        generation = _identity(source.get("namespace_generation"), "namespace_generation")
        previous = known_floor if known_floor is not None else self._authority_floor(
            witness_id, namespace_id, generation, floor_read_nonce, minimum_floor
        )
        _root_receipt_source(
            source, self.root_pin, previous,
            witness_id=witness_id, namespace_id=namespace_id,
            namespace_generation=generation,
        )
        operation = "INITIALIZE_FLOOR" if previous.external_sequence == 0 else "ADVANCE_FLOOR_CAS"
        request = {
            "format": _REQUEST_FORMAT,
            "operation": operation,
            "witness_id": witness_id,
            "namespace_id": namespace_id,
            "namespace_generation": generation,
            "request_id": _identity(authority_request_id, "authority_request_id"),
            "nonce": _nonce(authority_nonce),
            "expected_absent": previous.external_sequence == 0,
            "expected_external_sequence": previous.external_sequence,
            "expected_record_digest": previous.record_digest,
            "expected_checkpoint_position": previous.checkpoint_position,
            "expected_checkpoint_digest": previous.checkpoint_digest,
            "root_receipt": source,
        }
        request = _normalise_request(request, operation)
        request_digest = external_floor_authority_request_digest(request)
        try:
            if operation == "INITIALIZE_FLOOR":
                response = self.authority.initialize_floor(request)
            else:
                response = self.authority.advance_floor_cas(request)
        except ExternalFloorAuthorityUnavailable:
            # Unknown outcome: query the same request identity; never re-issue the mutation.
            recovery = self.authority.get_request(
                witness_id, namespace_id, generation,
                request["request_id"], request_digest, _nonce(authority_recovery_nonce),
            )
            verified_recovery = verify_external_floor_authority_receipt(
                recovery, self.authority_pin, self.root_pin,
                expected_nonce=authority_recovery_nonce,
                expected_operation="GET_REQUEST",
                expected_witness_id=witness_id,
                expected_namespace_id=namespace_id,
                expected_namespace_generation=generation,
                expected_request_id=request["request_id"],
                expected_request_digest=request_digest,
                minimum_floor=previous,
            )
            if verified_recovery.outcome != "COMMITTED":
                raise ExternalFloorAuthorityUnavailable("EXTERNAL_FLOOR_UNKNOWN_OUTCOME_NOT_RECOVERED")
            return verified_recovery
        verified = verify_external_floor_authority_receipt(
            response, self.authority_pin, self.root_pin,
            expected_nonce=authority_nonce,
            expected_operation=operation,
            expected_witness_id=witness_id,
            expected_namespace_id=namespace_id,
            expected_namespace_generation=generation,
            expected_request_id=request["request_id"],
            expected_request_digest=request_digest,
            minimum_floor=previous,
        )
        if verified.outcome != "COMMITTED":
            raise ExternalFloorAuthorityIntegrityError("Authority mutation response is not COMMITTED")
        return verified

    def catch_up_from_root_service(
        self,
        *,
        witness_id: str,
        namespace_id: str,
        namespace_generation: str,
        floor_read_nonce: str,
        minimum_floor: RootOfRootsExternalFloor | None = None,
        authority_request_id_prefix: str = "root-floor-catchup",
        max_records: int = 256,
    ) -> list[VerifiedExternalFloorAuthorityReceipt]:
        """Advance a lagging floor one signed historical Root record at a time.

        Each GetRecord response carries the requested historical record plus the
        then-current service head. The latter determines the observed catch-up
        target only; it is never copied directly into the External Floor.
        """
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _namespace(namespace_id)
        generation = _identity(namespace_generation, "namespace_generation")
        prefix = _identity(authority_request_id_prefix, "authority_request_id_prefix")[:64]
        if (
            isinstance(max_records, bool)
            or not isinstance(max_records, int)
            or max_records < 1
            or max_records > 10000
        ):
            raise ExternalFloorAuthorityError("CATCH_UP_LIMIT_INVALID")

        floor = self._authority_floor(
            witness_id, namespace_id, generation, _nonce(floor_read_nonce), minimum_floor
        )
        results: list[VerifiedExternalFloorAuthorityReceipt] = []
        observed_head_sequence = floor.external_sequence
        observed_head_digest = floor.record_digest

        while len(results) < max_records:
            next_sequence = floor.external_sequence + 1
            try:
                root_receipt = self.root_service.get_record(
                    witness_id,
                    namespace_id,
                    next_sequence,
                    secrets.token_hex(32),
                )
            except RootOfRootsConflict as exc:
                # A missing next record is a successful catch-up only when the
                # signed current head is exactly the floor already retained here.
                head_nonce = secrets.token_hex(32)
                try:
                    head_receipt = self.root_service.get_head(
                        witness_id, namespace_id, head_nonce
                    )
                    verified_head = verify_root_of_roots_receipt(
                        head_receipt,
                        self.root_pin,
                        floor,
                        expected_nonce=head_nonce,
                        expected_operation="GET_HEAD",
                        expected_witness_id=witness_id,
                        expected_namespace_id=namespace_id,
                        expected_namespace_generation=generation,
                        allow_head_ahead=True,
                    )
                    if verified_head.external_sequence < floor.external_sequence:
                        raise ExternalFloorAuthorityRollback(
                            "ROOT_OF_ROOTS_SERVICE_BELOW_EXTERNAL_FLOOR"
                        )
                    if verified_head.external_sequence > floor.external_sequence:
                        raise ExternalFloorAuthorityIntegrityError(
                            "GetRecord is missing even though the signed head claims later records"
                        )
                    verified_head_digest = (
                        verified_head.head_record_digest
                        if verified_head.head_record_digest is not None else _ZERO
                    )
                    if (
                        verified_head.external_sequence < observed_head_sequence
                        or (
                            verified_head.external_sequence == observed_head_sequence
                            and verified_head_digest != observed_head_digest
                        )
                    ):
                        raise ExternalFloorAuthorityRollback(
                            "ROOT_OF_ROOTS_HEAD_REGRESSED_DURING_CATCH_UP"
                        )
                    return results
                except ExternalFloorAuthorityRollback:
                    raise
                except RootOfRootsRollback as rollback:
                    raise ExternalFloorAuthorityRollback(
                        "ROOT_OF_ROOTS_SERVICE_BELOW_EXTERNAL_FLOOR"
                    ) from rollback
                except RootOfRootsError as head_error:
                    raise ExternalFloorAuthorityIntegrityError(
                        "GetRecord missing while signed Root-of-Roots head is not a valid caught-up head"
                    ) from head_error
                except Exception as head_error:
                    raise ExternalFloorAuthorityUnavailable(
                        "ROOT_OF_ROOTS_GET_RECORD_AND_HEAD_UNAVAILABLE"
                    ) from head_error

            evidence = verify_root_of_roots_record_receipt(
                root_receipt,
                self.root_pin,
                floor,
                expected_nonce=root_receipt.get("nonce"),
                expected_witness_id=witness_id,
                expected_namespace_id=namespace_id,
                expected_namespace_generation=generation,
                expected_external_sequence=next_sequence,
            )
            evidence_head_sequence = evidence.head["external_sequence"]
            evidence_head_digest = evidence.head["record_digest"]
            if evidence_head_sequence < observed_head_sequence or (
                evidence_head_sequence == observed_head_sequence
                and evidence_head_digest != observed_head_digest
            ):
                raise ExternalFloorAuthorityRollback("ROOT_OF_ROOTS_HEAD_REGRESSED_OR_FORKED_DURING_CATCH_UP")
            observed_head_sequence = evidence_head_sequence
            observed_head_digest = evidence_head_digest
            record = evidence.record
            authority_request_id = (
                f"{prefix}-{next_sequence}-{record['record_digest'][:24]}"
            )
            verified = self._apply_root_receipt(
                root_receipt,
                authority_request_id=authority_request_id,
                authority_nonce=secrets.token_hex(32),
                floor_read_nonce=secrets.token_hex(32),
                authority_recovery_nonce=secrets.token_hex(32),
                minimum_floor=floor,
                known_floor=floor,
            )
            expected_floor = RootOfRootsExternalFloor.from_record(record)
            if verified.outcome != "COMMITTED" or verified.floor != expected_floor:
                raise ExternalFloorAuthorityIntegrityError(
                    "External Floor catch-up did not commit the exact next Root record"
                )
            floor = verified.floor
            results.append(verified)
            if floor.external_sequence >= observed_head_sequence:
                # The signed GetRecord head observed for this target is fully
                # covered. A later Root commit is picked up by the next catch-up.
                return results

        raise ExternalFloorAuthorityUnavailable("EXTERNAL_FLOOR_CATCH_UP_LIMIT_REACHED")

    def advance_from_root_receipt(
        self,
        root_receipt: Mapping[str, Any],
        *,
        authority_request_id: str,
        authority_nonce: str,
        floor_read_nonce: str,
        authority_recovery_nonce: str,
        minimum_floor: RootOfRootsExternalFloor | None = None,
    ) -> VerifiedExternalFloorAuthorityReceipt:
        return self._apply_root_receipt(
            root_receipt,
            authority_request_id=authority_request_id,
            authority_nonce=authority_nonce,
            floor_read_nonce=floor_read_nonce,
            authority_recovery_nonce=authority_recovery_nonce,
            minimum_floor=minimum_floor,
        )

    def recover_and_advance_from_root_request(
        self,
        *,
        witness_id: str,
        namespace_id: str,
        namespace_generation: str,
        root_request_id: str,
        root_request_digest: str,
        root_recovery_nonce: str,
        authority_request_id: str,
        authority_nonce: str,
        floor_read_nonce: str,
        authority_recovery_nonce: str,
        minimum_floor: RootOfRootsExternalFloor | None = None,
    ) -> VerifiedExternalFloorAuthorityReceipt:
        floor = self._authority_floor(
            witness_id, namespace_id, namespace_generation, floor_read_nonce, minimum_floor
        )
        root_receipt = self.root_service.get_request(
            witness_id, namespace_id, root_request_id, root_request_digest, root_recovery_nonce
        )
        _root_receipt_source(
            root_receipt, self.root_pin, floor,
            witness_id=witness_id, namespace_id=namespace_id,
            namespace_generation=namespace_generation,
        )
        # The normal apply path reads floor again; this is intentional because it
        # detects any Authority advancement between recovery and mutation.
        return self._apply_root_receipt(
            root_receipt,
            authority_request_id=authority_request_id,
            authority_nonce=authority_nonce,
            floor_read_nonce=floor_read_nonce,
            authority_recovery_nonce=authority_recovery_nonce,
            minimum_floor=floor,
            known_floor=floor,
        )


# Backward-compatible descriptive alias used by integration clients.
RootOfRootsExternalFloorAuthorityCoordinator = RootOfRootsExternalFloorCoordinator


__all__ = [
    "ExternalFloorAuthorityConflict",
    "ExternalFloorAuthorityError",
    "ExternalFloorAuthorityIntegrityError",
    "ExternalFloorAuthorityRollback",
    "ExternalFloorAuthorityUnavailable",
    "RootOfRootsExternalFloorAuthority",
    "RootOfRootsExternalFloorAuthorityCoordinator",
    "RootOfRootsExternalFloorAuthorityTrustPin",
    "SQLiteRootOfRootsExternalFloorAuthority",
    "VerifiedExternalFloorAuthorityReceipt",
    "external_floor_authority_request_digest",
    "verify_external_floor_authority_receipt",
    "verify_root_of_roots_record_receipt",
]
