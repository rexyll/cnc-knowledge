from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import RootOfRootsTrustPin
from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_typed import (
    RootOfRootsTypedError,
    verify_root_of_roots_typed_receipt,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_quorum import (
    StatusProofArchiveHeadQuorumMembership,
    normalize_archive_head_checkpoint,
)

_ZERO = "0" * 64
_FLOOR_FORMAT = "status-proof-archive-external-floor/v1"
_REQUEST_FORMAT = "status-proof-archive-external-floor-request/v1"
_RECEIPT_FORMAT = "status-proof-archive-external-floor-receipt/v1"
_FLOOR_DOMAIN = b"MCA/CH17/STATUS-PROOF-ARCHIVE-EXTERNAL-FLOOR/v1\0"
_REQUEST_DOMAIN = b"MCA/CH17/STATUS-PROOF-ARCHIVE-EXTERNAL-FLOOR-REQUEST/v1\0"
_RECEIPT_DOMAIN = b"MCA/CH17/STATUS-PROOF-ARCHIVE-EXTERNAL-FLOOR-RECEIPT/v1\0"
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,191}\Z")
_NAMESPACE_RE = re.compile(r"/cnc/migration/isolated/[A-Za-z0-9][A-Za-z0-9._-]{0,63}/\Z")
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_OPERATIONS = {"INITIALIZE_FLOOR", "ADVANCE_FLOOR_CAS"}


class StatusProofArchiveExternalFloorError(RuntimeError):
    pass


class StatusProofArchiveExternalFloorConflict(StatusProofArchiveExternalFloorError):
    pass


class StatusProofArchiveExternalFloorIntegrityError(StatusProofArchiveExternalFloorError):
    pass


@dataclass(frozen=True)
class StatusProofArchiveExternalFloor:
    external_sequence: int = 0
    archive_generation: int = 0
    manifest_digest: str = _ZERO
    object_sha256: str = _ZERO
    archive_checkpoint_digest: str = _ZERO
    root_record_digest: str = _ZERO

    def __post_init__(self) -> None:
        _integer(self.external_sequence, "external_sequence")
        _integer(self.archive_generation, "archive_generation")
        for field in ("manifest_digest", "object_sha256", "archive_checkpoint_digest", "root_record_digest"):
            _digest(getattr(self, field), field)
        if self.external_sequence == 0:
            if (self.archive_generation, self.manifest_digest, self.object_sha256,
                self.archive_checkpoint_digest, self.root_record_digest) != (0, _ZERO, _ZERO, _ZERO, _ZERO):
                raise StatusProofArchiveExternalFloorIntegrityError("GENESIS_FLOOR_MUST_BE_ALL_ZERO")
        elif self.archive_generation != self.external_sequence or any(
            getattr(self, field) == _ZERO for field in
            ("manifest_digest", "object_sha256", "archive_checkpoint_digest", "root_record_digest")
        ):
            raise StatusProofArchiveExternalFloorIntegrityError("INITIALIZED_FLOOR_FIELDS_INVALID")

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": _FLOOR_FORMAT,
            "external_sequence": self.external_sequence,
            "archive_generation": self.archive_generation,
            "manifest_digest": self.manifest_digest,
            "object_sha256": self.object_sha256,
            "archive_checkpoint_digest": self.archive_checkpoint_digest,
            "root_record_digest": self.root_record_digest,
        }


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise StatusProofArchiveExternalFloorIntegrityError(f"{field.upper()}_INVALID")
    return value


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum or value > (1 << 63) - 1:
        raise StatusProofArchiveExternalFloorIntegrityError(f"{field.upper()}_INVALID")
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _DIGEST_RE.fullmatch(value):
        raise StatusProofArchiveExternalFloorIntegrityError(f"{field.upper()}_INVALID")
    return value


def _canonical(value: Any) -> bytes:
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise StatusProofArchiveExternalFloorIntegrityError("JCS_CANONICALIZATION_FAILED") from exc


def _domain_digest(domain: bytes, value: Mapping[str, Any]) -> str:
    return hashlib.sha256(domain + _canonical(dict(value))).hexdigest()


def _private_key(value: Ed25519PrivateKey | bytes) -> Ed25519PrivateKey:
    if isinstance(value, Ed25519PrivateKey):
        return value
    if isinstance(value, bytes) and len(value) == 32:
        return Ed25519PrivateKey.from_private_bytes(value)
    raise StatusProofArchiveExternalFloorIntegrityError("SIGNING_KEY_INVALID")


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
        import json
        parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs)
    except (AttributeError, UnicodeError, TypeError, ValueError) as exc:
        raise StatusProofArchiveExternalFloorIntegrityError(f"{field.upper()}_JSON_INVALID") from exc
    if not isinstance(parsed, dict) or not isinstance(raw, bytes) or _canonical(parsed) != raw:
        raise StatusProofArchiveExternalFloorIntegrityError(f"{field.upper()}_NONCANONICAL_OBJECT")
    return parsed


def archive_membership_digest(membership: StatusProofArchiveHeadQuorumMembership) -> str:
    if not isinstance(membership, StatusProofArchiveHeadQuorumMembership):
        raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_QUORUM_MEMBERSHIP_REQUIRED")
    body = {
        "membership_id": membership.membership_id,
        "membership_epoch": membership.membership_epoch,
        "threshold": membership.threshold,
        "members": [
            {"member_id": member_id, "public_key_sha256": hashlib.sha256(key).hexdigest()}
            for member_id, key in membership.member_public_keys.items()
        ],
    }
    return _domain_digest(b"MCA/CH17/ARCHIVE-QUORUM-MEMBERSHIP/v1\0", body)


@dataclass(frozen=True)
class StatusProofArchiveExternalFloorAuthorityTrustPin:
    authority_id: str
    authority_epoch: int
    cluster_id: str
    key_id: str
    trust_revision: int
    public_key: bytes
    root_of_roots_pin: RootOfRootsTrustPin
    archive_membership_id: str
    archive_membership_epoch: int
    archive_membership_digest: str
    provider_id: str
    provider_account_id: str
    provider_authority_id: str
    lookup_contract_id: str
    archive_id: str
    witness_id: str
    namespace_id: str
    namespace_generation: str

    def __post_init__(self) -> None:
        for field in ("authority_id", "cluster_id", "key_id", "archive_membership_id",
                      "provider_id", "provider_account_id", "provider_authority_id",
                      "lookup_contract_id", "archive_id", "witness_id", "namespace_generation"):
            _identity(getattr(self, field), field)
        _integer(self.authority_epoch, "authority_epoch", 1)
        _integer(self.trust_revision, "trust_revision", 1)
        _integer(self.archive_membership_epoch, "archive_membership_epoch", 1)
        _digest(self.archive_membership_digest, "archive_membership_digest")
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise StatusProofArchiveExternalFloorIntegrityError("AUTHORITY_PUBLIC_KEY_INVALID")
        if not isinstance(self.root_of_roots_pin, RootOfRootsTrustPin):
            raise StatusProofArchiveExternalFloorIntegrityError("ROOT_OF_ROOTS_TRUST_PIN_REQUIRED")
        if not isinstance(self.namespace_id, str) or not _NAMESPACE_RE.fullmatch(self.namespace_id):
            raise StatusProofArchiveExternalFloorIntegrityError("NAMESPACE_ID_INVALID")


@dataclass(frozen=True)
class VerifiedArchiveFloorSource:
    operation: str
    source_receipt_digest: str
    source_record_digest: str
    previous_floor: StatusProofArchiveExternalFloor
    floor: StatusProofArchiveExternalFloor
    record: Mapping[str, Any]


def normalize_archive_external_floor(value: StatusProofArchiveExternalFloor | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(value, StatusProofArchiveExternalFloor):
        floor = value
    elif isinstance(value, Mapping):
        if set(value) != {"format", "external_sequence", "archive_generation", "manifest_digest",
                          "object_sha256", "archive_checkpoint_digest", "root_record_digest"}:
            raise StatusProofArchiveExternalFloorIntegrityError("FLOOR_FIELDS_INVALID")
        if value["format"] != _FLOOR_FORMAT:
            raise StatusProofArchiveExternalFloorIntegrityError("FLOOR_FORMAT_INVALID")
        floor = StatusProofArchiveExternalFloor(**{k: value[k] for k in (
            "external_sequence", "archive_generation", "manifest_digest", "object_sha256",
            "archive_checkpoint_digest", "root_record_digest")})
    else:
        raise StatusProofArchiveExternalFloorIntegrityError("TYPED_ARCHIVE_FLOOR_REQUIRED")
    return floor.to_dict()


def archive_external_floor_digest(value: StatusProofArchiveExternalFloor | Mapping[str, Any]) -> str:
    return _domain_digest(_FLOOR_DOMAIN, normalize_archive_external_floor(value))


def verify_archive_floor_source_receipt(
    receipt_value: Mapping[str, Any] | bytes | str,
    pin: StatusProofArchiveExternalFloorAuthorityTrustPin,
    membership: StatusProofArchiveHeadQuorumMembership,
    *,
    operation: str,
    expected_nonce: str,
    previous_floor: StatusProofArchiveExternalFloor,
) -> VerifiedArchiveFloorSource:
    if operation not in _OPERATIONS:
        raise StatusProofArchiveExternalFloorIntegrityError("SOURCE_OPERATION_INVALID")
    if archive_membership_digest(membership) != pin.archive_membership_digest or (
        membership.membership_id, membership.membership_epoch
    ) != (pin.archive_membership_id, pin.archive_membership_epoch):
        raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_MEMBERSHIP_TRUST_PIN_MISMATCH")
    expected_root_operation = "INITIALIZE" if operation == "INITIALIZE_FLOOR" else "ADVANCE_CAS"
    try:
        verified = verify_root_of_roots_typed_receipt(
            receipt_value, pin.root_of_roots_pin,
            expected_nonce=expected_nonce,
            expected_operation=expected_root_operation,
            expected_checkpoint_kind="STATUS_PROOF_ARCHIVE_HEAD",
            expected_witness_id=pin.witness_id,
            expected_namespace_id=pin.namespace_id,
            expected_namespace_generation=pin.namespace_generation,
            expected_archive_id=pin.archive_id,
        )
    except RootOfRootsTypedError as exc:
        raise StatusProofArchiveExternalFloorIntegrityError("ROOT_TYPED_RECEIPT_REJECTED") from exc
    if verified.outcome != "COMMITTED" or verified.record is None or verified.head is None:
        raise StatusProofArchiveExternalFloorIntegrityError("ROOT_TYPED_COMMITTED_RECORD_REQUIRED")
    if verified.record["record_digest"] != verified.head["record_digest"]:
        raise StatusProofArchiveExternalFloorIntegrityError("ROOT_TYPED_COMMIT_MUST_BE_CURRENT_HEAD")
    record = dict(verified.record)
    checkpoint = normalize_archive_head_checkpoint(record["checkpoint"])
    if (
        checkpoint["provider_id"], checkpoint["provider_account_id"], checkpoint["authority_id"],
        checkpoint["lookup_contract_id"], checkpoint["archive_id"], checkpoint["membership_id"],
        checkpoint["membership_epoch"],
    ) != (
        pin.provider_id, pin.provider_account_id, pin.provider_authority_id,
        pin.lookup_contract_id, pin.archive_id, pin.archive_membership_id, pin.archive_membership_epoch,
    ):
        raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_CHECKPOINT_TRUST_SCOPE_MISMATCH")
    if record["quorum_certificate_digest"] == _ZERO:
        raise StatusProofArchiveExternalFloorIntegrityError("ARCHIVE_QUORUM_CERTIFICATE_DIGEST_REQUIRED")
    if operation == "INITIALIZE_FLOOR":
        if previous_floor != StatusProofArchiveExternalFloor():
            raise StatusProofArchiveExternalFloorConflict("INITIALIZE_REQUIRES_GENESIS_FLOOR")
        if checkpoint["generation"] != 1 or record["external_sequence"] != 1:
            raise StatusProofArchiveExternalFloorConflict("INITIALIZE_REQUIRES_ARCHIVE_GENESIS")
    else:
        if previous_floor.external_sequence < 1:
            raise StatusProofArchiveExternalFloorConflict("ADVANCE_REQUIRES_INITIALIZED_FLOOR")
        if checkpoint["generation"] != previous_floor.archive_generation + 1:
            raise StatusProofArchiveExternalFloorConflict("ARCHIVE_GENERATION_MUST_ADVANCE_BY_ONE")
        if (
            checkpoint["previous_manifest_digest"] != previous_floor.manifest_digest
            or checkpoint["previous_object_sha256"] != previous_floor.object_sha256
            or checkpoint["previous_archive_checkpoint_digest"] != previous_floor.archive_checkpoint_digest
            or record["previous_checkpoint_digest"] != previous_floor.archive_checkpoint_digest
            or record["previous_record_digest"] != previous_floor.root_record_digest
        ):
            raise StatusProofArchiveExternalFloorConflict("ARCHIVE_EXTERNAL_FLOOR_PREDECESSOR_MISMATCH")
    floor = StatusProofArchiveExternalFloor(
        external_sequence=record["external_sequence"],
        archive_generation=checkpoint["generation"],
        manifest_digest=checkpoint["manifest_digest"],
        object_sha256=checkpoint["object_sha256"],
        archive_checkpoint_digest=record["checkpoint_digest"],
        root_record_digest=record["record_digest"],
    )
    if floor.external_sequence != previous_floor.external_sequence + 1:
        raise StatusProofArchiveExternalFloorConflict("EXTERNAL_SEQUENCE_MUST_ADVANCE_BY_ONE")
    return VerifiedArchiveFloorSource(
        operation=operation,
        source_receipt_digest=_domain_digest(_RECEIPT_DOMAIN, _decode_object(receipt_value, "root_receipt")),
        source_record_digest=record["record_digest"],
        previous_floor=previous_floor,
        floor=floor,
        record=MappingProxyType(record),
    )


def archive_external_floor_request_digest(request: Mapping[str, Any]) -> str:
    return _domain_digest(_REQUEST_DOMAIN, request)


def normalize_archive_external_floor_request(value: Any) -> dict[str, Any]:
    fields = {"format", "operation", "authority_id", "authority_epoch", "archive_id",
              "provider_id", "provider_account_id", "provider_authority_id", "lookup_contract_id",
              "witness_id", "namespace_id", "namespace_generation", "request_id", "nonce",
              "expected_floor", "root_typed_receipt"}
    if not isinstance(value, Mapping) or set(value) != fields:
        raise StatusProofArchiveExternalFloorIntegrityError("REQUEST_FIELDS_INVALID")
    request = dict(value)
    if request["format"] != _REQUEST_FORMAT or request["operation"] not in _OPERATIONS:
        raise StatusProofArchiveExternalFloorIntegrityError("REQUEST_FORMAT_OR_OPERATION_INVALID")
    for field in ("authority_id", "archive_id", "provider_id", "provider_account_id",
                  "provider_authority_id", "lookup_contract_id", "witness_id",
                  "namespace_generation", "request_id"):
        _identity(request[field], field)
    _integer(request["authority_epoch"], "authority_epoch", 1)
    if not isinstance(request["namespace_id"], str) or not _NAMESPACE_RE.fullmatch(request["namespace_id"]):
        raise StatusProofArchiveExternalFloorIntegrityError("NAMESPACE_ID_INVALID")
    if not isinstance(request["nonce"], str) or not _DIGEST_RE.fullmatch(request["nonce"]):
        raise StatusProofArchiveExternalFloorIntegrityError("NONCE_INVALID")
    request["expected_floor"] = normalize_archive_external_floor(request["expected_floor"])
    if not isinstance(request["root_typed_receipt"], Mapping):
        raise StatusProofArchiveExternalFloorIntegrityError("ROOT_TYPED_RECEIPT_REQUIRED")
    _canonical(request)
    return request


def _receipt_body(value: Mapping[str, Any]) -> dict[str, Any]:
    fields = {"format", "authority_id", "authority_epoch", "cluster_id", "key_id", "trust_revision",
              "operation", "outcome", "archive_id", "provider_id", "provider_account_id",
              "provider_authority_id", "lookup_contract_id", "witness_id", "namespace_id",
              "namespace_generation", "request_id", "request_digest", "nonce", "floor",
              "previous_floor", "source_receipt_digest", "source_record_digest"}
    if set(value) != fields or value["format"] != _RECEIPT_FORMAT:
        raise StatusProofArchiveExternalFloorIntegrityError("RECEIPT_FIELDS_OR_FORMAT_INVALID")
    body = dict(value)
    if body["operation"] not in _OPERATIONS or body["outcome"] != "COMMITTED":
        raise StatusProofArchiveExternalFloorIntegrityError("RECEIPT_OPERATION_OUTCOME_INVALID")
    body["floor"] = normalize_archive_external_floor(body["floor"])
    body["previous_floor"] = normalize_archive_external_floor(body["previous_floor"])
    for field in ("request_digest", "source_receipt_digest", "source_record_digest", "nonce"):
        _digest(body[field], field)
    return body


def sign_archive_external_floor_receipt(
    body: Mapping[str, Any], signing_key: Ed25519PrivateKey | bytes
) -> dict[str, Any]:
    normalized = _receipt_body(body)
    signature = _private_key(signing_key).sign(_RECEIPT_DOMAIN + _canonical(normalized))
    return {**normalized, "signature_base64": base64.b64encode(signature).decode("ascii")}


def verify_archive_external_floor_receipt(
    value: Mapping[str, Any] | bytes | str,
    pin: StatusProofArchiveExternalFloorAuthorityTrustPin,
    *,
    expected_nonce: str,
    expected_operation: str,
    expected_request_id: str,
    expected_request_digest: str,
) -> Mapping[str, Any]:
    receipt = _decode_object(value, "floor_receipt")
    signature_text = receipt.pop("signature_base64", None)
    body = _receipt_body(receipt)
    if (
        body["authority_id"], body["authority_epoch"], body["cluster_id"],
        body["key_id"], body["trust_revision"], body["archive_id"],
        body["provider_id"], body["provider_account_id"], body["provider_authority_id"],
        body["lookup_contract_id"], body["witness_id"], body["namespace_id"],
        body["namespace_generation"],
    ) != (
        pin.authority_id, pin.authority_epoch, pin.cluster_id, pin.key_id,
        pin.trust_revision, pin.archive_id, pin.provider_id, pin.provider_account_id,
        pin.provider_authority_id, pin.lookup_contract_id, pin.witness_id,
        pin.namespace_id, pin.namespace_generation,
    ):
        raise StatusProofArchiveExternalFloorIntegrityError("FLOOR_AUTHORITY_TRUST_SCOPE_MISMATCH")
    if (body["nonce"], body["operation"], body["request_id"], body["request_digest"]) != (
        expected_nonce, expected_operation, expected_request_id, expected_request_digest,
    ):
        raise StatusProofArchiveExternalFloorIntegrityError("FLOOR_RECEIPT_REQUEST_BINDING_MISMATCH")
    try:
        signature = base64.b64decode(signature_text, validate=True)
        Ed25519PublicKey.from_public_bytes(pin.public_key).verify(signature, _RECEIPT_DOMAIN + _canonical(body))
    except (ValueError, TypeError, InvalidSignature) as exc:
        raise StatusProofArchiveExternalFloorIntegrityError("FLOOR_RECEIPT_SIGNATURE_INVALID") from exc
    return MappingProxyType(body)
