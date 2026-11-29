#!/usr/bin/env python3
"""Signed Witness state attestations for CH17 local reference protocols."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ENVELOPE_FORMAT = "cnc-provider-grant-floor-witness-attestation-envelope-v1"
CLAIMS_FORMAT = "cnc-provider-grant-floor-witness-attestation-v1"
SIGNING_DOMAIN = b"cnc-provider-grant-floor-witness-attestation-v1\x00"
MAX_SQLITE_INTEGER = (1 << 63) - 1
MAX_ENVELOPE_BYTES = 64 * 1024
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_KEY_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_NAMESPACE_RE = re.compile(r"/cnc/migration/isolated/[A-Za-z0-9][A-Za-z0-9._-]{0,63}/\Z")
_CLAIM_FIELDS = {
    "format", "witness_id", "namespace_id", "intent_id", "intent_sha256", "phase",
    "previous_sequence", "previous_root_sha256", "next_sequence", "next_root_sha256",
    "operation_id", "command_digest_sha256", "event_sha256", "witness_revision",
    "head_sequence", "head_root_sha256", "pending_intent_id",
}
_ENVELOPE_FIELDS = {"format", "attestation", "signature"}
_SIGNATURE_FIELDS = {"algorithm", "key_id", "value_base64"}
_PHASES = {"PREPARED", "COMMITTED", "ABORTED", "FINALIZED"}


class WitnessAttestationError(ValueError):
    """A Witness attestation is malformed, unauthenticated or inconsistent."""


def _text(value: Any, field: str, *, max_length: int = 256) -> str:
    if not isinstance(value, str) or not value or len(value) > max_length:
        raise WitnessAttestationError(f"{field} must be a non-empty string")
    if value.strip() != value or any(ord(char) < 0x20 for char in value):
        raise WitnessAttestationError(f"{field} contains whitespace or control characters")
    return value


def _key_id(value: Any) -> str:
    result = _text(value, "key_id", max_length=64)
    if not _KEY_ID_RE.fullmatch(result):
        raise WitnessAttestationError("key_id has invalid syntax")
    return result


def _identity(value: Any, field: str) -> str:
    result = _text(value, field, max_length=128)
    if not _ID_RE.fullmatch(result):
        raise WitnessAttestationError(f"{field} has invalid syntax")
    return result


def _namespace(value: Any) -> str:
    result = _text(value, "namespace_id", max_length=192)
    if not _NAMESPACE_RE.fullmatch(result):
        raise WitnessAttestationError("namespace_id must be one isolated migration namespace")
    return result


def _integer(value: Any, field: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise WitnessAttestationError(f"{field} must be an integer")
    if value < minimum or value > MAX_SQLITE_INTEGER:
        raise WitnessAttestationError(f"{field} is outside the supported integer range")
    return value


def _digest(value: Any, field: str) -> str:
    result = _text(value, field, max_length=64)
    if not _DIGEST_RE.fullmatch(result):
        raise WitnessAttestationError(f"{field} must be a lowercase SHA-256 hex digest")
    return result


@dataclass(frozen=True)
class WitnessAttestationTrustKey:
    """Public key record supplied by an out-of-band trust configuration."""

    witness_id: str
    key_id: str
    public_key: bytes
    public_key_sha256: str
    trust_revision: int

    def __post_init__(self) -> None:
        _identity(self.witness_id, "witness_id")
        _key_id(self.key_id)
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise WitnessAttestationError("public_key must be 32 raw Ed25519 bytes")
        if _digest(self.public_key_sha256, "public_key_sha256") != hashlib.sha256(self.public_key).hexdigest():
            raise WitnessAttestationError("public-key fingerprint does not match key material")
        _integer(self.trust_revision, "trust_revision", minimum=1)


@dataclass(frozen=True)
class VerifiedWitnessAttestation:
    witness_id: str
    namespace_id: str
    intent_id: str
    intent_sha256: str
    phase: str
    previous_sequence: int
    previous_root_sha256: str
    next_sequence: int
    next_root_sha256: str
    operation_id: str
    command_digest_sha256: str
    event_sha256: str
    witness_revision: int
    head_sequence: int
    head_root_sha256: str
    pending_intent_id: str | None
    signer_key_id: str
    signer_public_key_sha256: str
    trust_revision: int
    attestation_digest: str
    canonical_envelope: bytes
    claims: Mapping[str, Any]


def canonical_witness_attestation_json(value: Mapping[str, Any]) -> bytes:
    if not isinstance(value, Mapping):
        raise WitnessAttestationError("canonical value must be a mapping")
    try:
        return rfc8785.dumps(dict(value))
    except (TypeError, ValueError, UnicodeError) as exc:
        raise WitnessAttestationError("value is not RFC 8785 canonicalizable") from exc


def _validate_claims(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise WitnessAttestationError("attestation claims must be an object")
    claims = dict(value)
    if set(claims) != _CLAIM_FIELDS:
        missing = sorted(_CLAIM_FIELDS - set(claims))
        extra = sorted(set(claims) - _CLAIM_FIELDS)
        raise WitnessAttestationError(
            f"attestation claim fields mismatch; missing={missing}, extra={extra}"
        )
    if claims["format"] != CLAIMS_FORMAT:
        raise WitnessAttestationError("unsupported attestation claims format")

    _identity(claims["witness_id"], "witness_id")
    _namespace(claims["namespace_id"])
    _identity(claims["intent_id"], "intent_id")
    _digest(claims["intent_sha256"], "intent_sha256")
    _identity(claims["operation_id"], "operation_id")
    for field in (
        "command_digest_sha256", "event_sha256", "previous_root_sha256",
        "next_root_sha256", "head_root_sha256",
    ):
        _digest(claims[field], field)

    phase = _text(claims["phase"], "phase", max_length=16)
    if phase not in _PHASES:
        raise WitnessAttestationError("unsupported Witness phase")
    previous_sequence = _integer(claims["previous_sequence"], "previous_sequence")
    next_sequence = _integer(claims["next_sequence"], "next_sequence", minimum=1)
    if previous_sequence >= MAX_SQLITE_INTEGER or next_sequence != previous_sequence + 1:
        raise WitnessAttestationError("next_sequence must be exactly previous_sequence + 1")
    _integer(claims["witness_revision"], "witness_revision", minimum=1)
    head_sequence = _integer(claims["head_sequence"], "head_sequence")
    pending = claims["pending_intent_id"]
    if pending is not None:
        _identity(pending, "pending_intent_id")

    if phase == "PREPARED":
        expected = (previous_sequence, claims["previous_root_sha256"], claims["intent_id"])
    elif phase == "COMMITTED":
        expected = (next_sequence, claims["next_root_sha256"], claims["intent_id"])
    elif phase == "ABORTED":
        expected = (previous_sequence, claims["previous_root_sha256"], None)
    else:
        expected = (next_sequence, claims["next_root_sha256"], None)
    if (head_sequence, claims["head_root_sha256"], pending) != expected:
        raise WitnessAttestationError("phase does not match the attested Witness head")
    return {field: claims[field] for field in _CLAIM_FIELDS}


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise WitnessAttestationError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def parse_witness_attestation_envelope(envelope: Mapping[str, Any] | bytes | str) -> dict[str, Any]:
    if isinstance(envelope, Mapping):
        value = dict(envelope)
    elif isinstance(envelope, (bytes, str)):
        encoded = envelope.encode("utf-8") if isinstance(envelope, str) else envelope
        if len(encoded) > MAX_ENVELOPE_BYTES:
            raise WitnessAttestationError("attestation envelope exceeds size limit")
        try:
            value = json.loads(encoded.decode("utf-8"), object_pairs_hook=_reject_duplicate_pairs)
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise WitnessAttestationError("attestation envelope is not valid JSON") from exc
    else:
        raise WitnessAttestationError("attestation envelope must be an object, bytes or string")

    if not isinstance(value, dict) or set(value) != _ENVELOPE_FIELDS:
        raise WitnessAttestationError("attestation envelope fields mismatch")
    if value["format"] != ENVELOPE_FORMAT:
        raise WitnessAttestationError("unsupported attestation envelope format")
    claims = _validate_claims(value["attestation"])
    signature = value["signature"]
    if not isinstance(signature, Mapping) or set(signature) != _SIGNATURE_FIELDS:
        raise WitnessAttestationError("attestation signature fields mismatch")
    if signature["algorithm"] != "Ed25519":
        raise WitnessAttestationError("unsupported attestation signature algorithm")
    key_id = _key_id(signature["key_id"])
    encoded_signature = _text(signature["value_base64"], "signature.value_base64", max_length=128)
    try:
        signature_bytes = base64.b64decode(encoded_signature, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise WitnessAttestationError("signature is not valid base64") from exc
    if len(signature_bytes) != 64 or base64.b64encode(signature_bytes).decode("ascii") != encoded_signature:
        raise WitnessAttestationError("signature must be canonical 64-byte Ed25519 base64")
    return {
        "format": ENVELOPE_FORMAT,
        "attestation": claims,
        "signature": {
            "algorithm": "Ed25519",
            "key_id": key_id,
            "value_base64": encoded_signature,
        },
    }


def _private_key(value: Ed25519PrivateKey | bytes) -> Ed25519PrivateKey:
    if isinstance(value, Ed25519PrivateKey):
        return value
    if isinstance(value, bytes) and len(value) == 32:
        return Ed25519PrivateKey.from_private_bytes(value)
    raise WitnessAttestationError("private_key must be an Ed25519 key or 32 raw private-key bytes")


def sign_witness_attestation(
    claims: Mapping[str, Any], *, key_id: str, private_key: Ed25519PrivateKey | bytes
) -> dict[str, Any]:
    normalized = dict(claims)
    normalized.setdefault("format", CLAIMS_FORMAT)
    validated = _validate_claims(normalized)
    identity = _key_id(key_id)
    signature = _private_key(private_key).sign(
        SIGNING_DOMAIN + canonical_witness_attestation_json(validated)
    )
    return {
        "format": ENVELOPE_FORMAT,
        "attestation": validated,
        "signature": {
            "algorithm": "Ed25519",
            "key_id": identity,
            "value_base64": base64.b64encode(signature).decode("ascii"),
        },
    }


def verify_witness_attestation(
    envelope: Mapping[str, Any] | bytes | str,
    *,
    trust_key: WitnessAttestationTrustKey,
    expected_witness_id: str | None = None,
    expected_namespace: str | None = None,
    expected_intent_id: str | None = None,
    expected_phase: str | None = None,
    minimum_witness_revision: int | None = None,
) -> VerifiedWitnessAttestation:
    parsed = parse_witness_attestation_envelope(envelope)
    claims = parsed["attestation"]
    signature_record = parsed["signature"]
    if claims["witness_id"] != trust_key.witness_id or signature_record["key_id"] != trust_key.key_id:
        raise WitnessAttestationError("attestation signer identity is not the configured trust key")
    actual_fingerprint = hashlib.sha256(trust_key.public_key).hexdigest()
    if actual_fingerprint != trust_key.public_key_sha256:
        raise WitnessAttestationError("configured Witness public-key fingerprint mismatch")
    try:
        Ed25519PublicKey.from_public_bytes(trust_key.public_key).verify(
            base64.b64decode(signature_record["value_base64"], validate=True),
            SIGNING_DOMAIN + canonical_witness_attestation_json(claims),
        )
    except (InvalidSignature, ValueError) as exc:
        raise WitnessAttestationError("Witness attestation signature verification failed") from exc

    if expected_witness_id is not None and claims["witness_id"] != _identity(expected_witness_id, "expected_witness_id"):
        raise WitnessAttestationError("attestation Witness identity does not match expected context")
    if expected_namespace is not None and claims["namespace_id"] != _namespace(expected_namespace):
        raise WitnessAttestationError("attestation namespace does not match expected context")
    if expected_intent_id is not None and claims["intent_id"] != _identity(expected_intent_id, "expected_intent_id"):
        raise WitnessAttestationError("attestation intent does not match expected context")
    if expected_phase is not None:
        phase = _text(expected_phase, "expected_phase", max_length=16)
        if phase not in _PHASES or claims["phase"] != phase:
            raise WitnessAttestationError("attestation phase does not match expected context")
    if minimum_witness_revision is not None:
        minimum = _integer(minimum_witness_revision, "minimum_witness_revision")
        if claims["witness_revision"] < minimum:
            raise WitnessAttestationError("attestation Witness revision is below the trusted minimum")

    canonical_envelope = canonical_witness_attestation_json(parsed)
    return VerifiedWitnessAttestation(
        witness_id=claims["witness_id"], namespace_id=claims["namespace_id"],
        intent_id=claims["intent_id"], intent_sha256=claims["intent_sha256"],
        phase=claims["phase"], previous_sequence=claims["previous_sequence"],
        previous_root_sha256=claims["previous_root_sha256"], next_sequence=claims["next_sequence"],
        next_root_sha256=claims["next_root_sha256"], operation_id=claims["operation_id"],
        command_digest_sha256=claims["command_digest_sha256"], event_sha256=claims["event_sha256"],
        witness_revision=claims["witness_revision"], head_sequence=claims["head_sequence"],
        head_root_sha256=claims["head_root_sha256"], pending_intent_id=claims["pending_intent_id"],
        signer_key_id=signature_record["key_id"], signer_public_key_sha256=actual_fingerprint,
        trust_revision=trust_key.trust_revision,
        attestation_digest=hashlib.sha256(canonical_envelope).hexdigest(),
        canonical_envelope=canonical_envelope, claims=MappingProxyType(dict(claims)),
    )
