#!/usr/bin/env python3
"""Challenge-bound signed evidence for an injected TrustedUtcSource.

This module verifies source authenticity and a strictly increasing source
sequence. It does not establish that the physical clock behind the source is
correct. The deterministic source fixture is local-only synthetic test support.
"""
from __future__ import annotations

import base64
import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

import rfc8785
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


_SOURCE_CHALLENGE_FORMAT = "cnc-trusted-utc-source-challenge-v1"
_SOURCE_ATTESTATION_FORMAT = "cnc-trusted-utc-source-attestation-v1"
_SOURCE_SIGNATURE_DOMAIN = b"cnc-trusted-utc-source-attestation-v1\x00"
_ZERO_DIGEST = "0" * 64
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_NONCE_RE = re.compile(r"[0-9a-f]{64}\Z")
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_UTC_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")

_CHALLENGE_FIELDS = {
    "format",
    "source_id",
    "issuer_id",
    "issuer_epoch",
    "issuer_cluster_id",
    "issuer_key_id",
    "issuer_trust_revision",
    "source_request_id",
    "source_nonce",
    "client_request_id",
    "client_nonce",
    "system_id",
    "environment",
    "audience",
    "maximum_validity_seconds",
}
_BODY_FIELDS = {
    "format",
    "source_id",
    "authority_id",
    "authority_epoch",
    "cluster_id",
    "key_id",
    "trust_revision",
    "issuer_id",
    "issuer_epoch",
    "issuer_cluster_id",
    "issuer_key_id",
    "issuer_trust_revision",
    "source_request_id",
    "source_nonce",
    "client_request_id",
    "client_nonce",
    "system_id",
    "environment",
    "audience",
    "maximum_validity_seconds",
    "source_sequence",
    "quality_level",
    "trusted_now_utc",
    "valid_until_utc",
}
_ATTESTATION_FIELDS = _BODY_FIELDS | {"signature_base64"}


class TrustedUtcSourceAttestationError(RuntimeError):
    """Base error for upstream signed time-source evidence."""


class TrustedUtcSourceAttestationReplayError(TrustedUtcSourceAttestationError):
    """A source sequence is duplicate or regressed."""


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise TrustedUtcSourceAttestationError(f"{field.upper()}_INVALID")
    return value


def _integer(value: Any, field: str, minimum: int = 1, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise TrustedUtcSourceAttestationError(f"{field.upper()}_INVALID")
    if maximum is not None and value > maximum:
        raise TrustedUtcSourceAttestationError(f"{field.upper()}_OUT_OF_RANGE")
    return value


def _nonce(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _NONCE_RE.fullmatch(value):
        raise TrustedUtcSourceAttestationError(f"{field.upper()}_INVALID")
    return value


def _parse_utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not _UTC_RE.fullmatch(value):
        raise TrustedUtcSourceAttestationError(f"{field.upper()}_NOT_CANONICAL_UTC")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise TrustedUtcSourceAttestationError(f"{field.upper()}_NOT_CANONICAL_UTC") from exc
    if parsed.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise TrustedUtcSourceAttestationError(f"{field.upper()}_NOT_CANONICAL_UTC")
    return parsed


def canonical_source_attestation_body(value: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != _ATTESTATION_FIELDS:
        raise TrustedUtcSourceAttestationError("SOURCE_ATTESTATION_FIELDS_MISMATCH")
    return {field: value[field] for field in _BODY_FIELDS}


def source_attestation_signature_input(body: Mapping[str, Any]) -> bytes:
    return _SOURCE_SIGNATURE_DOMAIN + rfc8785.dumps(dict(body))


@dataclass(frozen=True)
class TrustedUtcSourceTrustPin:
    """Out-of-band pinned identity and Ed25519 public key for one time source."""

    source_id: str
    authority_id: str
    authority_epoch: int
    cluster_id: str
    key_id: str
    trust_revision: int
    public_key: bytes

    def __post_init__(self) -> None:
        _identity(self.source_id, "source_id")
        _identity(self.authority_id, "authority_id")
        _integer(self.authority_epoch, "authority_epoch")
        _identity(self.cluster_id, "cluster_id")
        _identity(self.key_id, "key_id")
        _integer(self.trust_revision, "trust_revision")
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise TrustedUtcSourceAttestationError("SOURCE_PUBLIC_KEY_INVALID")

    @property
    def public_key_sha256(self) -> str:
        return hashlib.sha256(self.public_key).hexdigest()

    @property
    def pin_digest(self) -> str:
        value = {
            "source_id": self.source_id,
            "authority_id": self.authority_id,
            "authority_epoch": self.authority_epoch,
            "cluster_id": self.cluster_id,
            "key_id": self.key_id,
            "trust_revision": self.trust_revision,
            "public_key_sha256": self.public_key_sha256,
        }
        return hashlib.sha256(
            b"cnc-trusted-utc-source-trust-pin-v1\x00" + rfc8785.dumps(value)
        ).hexdigest()


@dataclass(frozen=True)
class TrustedUtcSourceChallenge:
    """Fresh issuer-to-source challenge bound to the original client request."""

    source_id: str
    issuer_id: str
    issuer_epoch: int
    issuer_cluster_id: str
    issuer_key_id: str
    issuer_trust_revision: int
    source_request_id: str
    source_nonce: str
    client_request_id: str
    client_nonce: str
    system_id: str
    environment: str
    audience: str
    maximum_validity_seconds: int

    def __post_init__(self) -> None:
        for field, value in (
            ("source_id", self.source_id),
            ("issuer_id", self.issuer_id),
            ("issuer_cluster_id", self.issuer_cluster_id),
            ("issuer_key_id", self.issuer_key_id),
            ("source_request_id", self.source_request_id),
            ("client_request_id", self.client_request_id),
            ("system_id", self.system_id),
            ("environment", self.environment),
            ("audience", self.audience),
        ):
            _identity(value, field)
        _integer(self.issuer_epoch, "issuer_epoch")
        _integer(self.issuer_trust_revision, "issuer_trust_revision")
        _nonce(self.source_nonce, "source_nonce")
        _nonce(self.client_nonce, "client_nonce")
        _integer(self.maximum_validity_seconds, "maximum_validity_seconds", 1, 300)

    def to_wire(self) -> dict[str, Any]:
        return {
            "format": _SOURCE_CHALLENGE_FORMAT,
            "source_id": self.source_id,
            "issuer_id": self.issuer_id,
            "issuer_epoch": self.issuer_epoch,
            "issuer_cluster_id": self.issuer_cluster_id,
            "issuer_key_id": self.issuer_key_id,
            "issuer_trust_revision": self.issuer_trust_revision,
            "source_request_id": self.source_request_id,
            "source_nonce": self.source_nonce,
            "client_request_id": self.client_request_id,
            "client_nonce": self.client_nonce,
            "system_id": self.system_id,
            "environment": self.environment,
            "audience": self.audience,
            "maximum_validity_seconds": self.maximum_validity_seconds,
        }

    @classmethod
    def from_wire(cls, value: Mapping[str, Any]) -> "TrustedUtcSourceChallenge":
        if not isinstance(value, Mapping) or set(value) != _CHALLENGE_FIELDS:
            raise TrustedUtcSourceAttestationError("SOURCE_CHALLENGE_FIELDS_MISMATCH")
        if value["format"] != _SOURCE_CHALLENGE_FORMAT:
            raise TrustedUtcSourceAttestationError("SOURCE_CHALLENGE_FORMAT_UNSUPPORTED")
        return cls(
            source_id=value["source_id"],
            issuer_id=value["issuer_id"],
            issuer_epoch=value["issuer_epoch"],
            issuer_cluster_id=value["issuer_cluster_id"],
            issuer_key_id=value["issuer_key_id"],
            issuer_trust_revision=value["issuer_trust_revision"],
            source_request_id=value["source_request_id"],
            source_nonce=value["source_nonce"],
            client_request_id=value["client_request_id"],
            client_nonce=value["client_nonce"],
            system_id=value["system_id"],
            environment=value["environment"],
            audience=value["audience"],
            maximum_validity_seconds=value["maximum_validity_seconds"],
        )


def create_trusted_utc_source_challenge(
    *,
    trust_pin: TrustedUtcSourceTrustPin,
    issuer_id: str,
    issuer_epoch: int,
    issuer_cluster_id: str,
    issuer_key_id: str,
    issuer_trust_revision: int,
    client_request_id: str,
    client_nonce: str,
    system_id: str,
    environment: str,
    audience: str,
    maximum_validity_seconds: int,
) -> TrustedUtcSourceChallenge:
    """Create a fresh source challenge without consulting any system clock."""
    return TrustedUtcSourceChallenge(
        source_id=trust_pin.source_id,
        issuer_id=issuer_id,
        issuer_epoch=issuer_epoch,
        issuer_cluster_id=issuer_cluster_id,
        issuer_key_id=issuer_key_id,
        issuer_trust_revision=issuer_trust_revision,
        source_request_id="src-" + secrets.token_hex(16),
        source_nonce=secrets.token_hex(32),
        client_request_id=client_request_id,
        client_nonce=client_nonce,
        system_id=system_id,
        environment=environment,
        audience=audience,
        maximum_validity_seconds=maximum_validity_seconds,
    )


@dataclass(frozen=True)
class VerifiedTrustedUtcSourceEvidence:
    """Immutable verified data extracted from a source-signed attestation."""

    source_id: str
    authority_id: str
    authority_epoch: int
    cluster_id: str
    key_id: str
    trust_revision: int
    source_request_id: str
    source_nonce: str
    client_request_id: str
    client_nonce: str
    system_id: str
    environment: str
    audience: str
    source_sequence: int
    quality_level: str
    trusted_now_utc: str
    valid_until_utc: str
    evidence_digest: str


def verify_trusted_utc_source_attestation(
    value: Mapping[str, Any],
    trust_pin: TrustedUtcSourceTrustPin,
    challenge: TrustedUtcSourceChallenge,
    *,
    allowed_quality_levels: set[str] | frozenset[str],
) -> VerifiedTrustedUtcSourceEvidence:
    """Verify the source signature, independent pin, challenge binding and UTC window."""
    if not isinstance(trust_pin, TrustedUtcSourceTrustPin):
        raise TrustedUtcSourceAttestationError("SOURCE_TRUST_PIN_REQUIRED")
    if not isinstance(challenge, TrustedUtcSourceChallenge):
        raise TrustedUtcSourceAttestationError("SOURCE_CHALLENGE_REQUIRED")
    body = canonical_source_attestation_body(value)
    if body["format"] != _SOURCE_ATTESTATION_FORMAT:
        raise TrustedUtcSourceAttestationError("SOURCE_ATTESTATION_FORMAT_UNSUPPORTED")

    identity_tuple = (
        body["source_id"], body["authority_id"], body["authority_epoch"],
        body["cluster_id"], body["key_id"], body["trust_revision"],
    )
    pin_tuple = (
        trust_pin.source_id, trust_pin.authority_id, trust_pin.authority_epoch,
        trust_pin.cluster_id, trust_pin.key_id, trust_pin.trust_revision,
    )
    if identity_tuple != pin_tuple or challenge.source_id != trust_pin.source_id:
        raise TrustedUtcSourceAttestationError("SOURCE_TRUST_PIN_MISMATCH")

    expected_challenge_tuple = (
        challenge.issuer_id, challenge.issuer_epoch, challenge.issuer_cluster_id,
        challenge.issuer_key_id, challenge.issuer_trust_revision,
        challenge.source_request_id, challenge.source_nonce,
        challenge.client_request_id, challenge.client_nonce,
        challenge.system_id, challenge.environment, challenge.audience,
        challenge.maximum_validity_seconds,
    )
    response_challenge_tuple = (
        body["issuer_id"], body["issuer_epoch"], body["issuer_cluster_id"],
        body["issuer_key_id"], body["issuer_trust_revision"],
        body["source_request_id"], body["source_nonce"],
        body["client_request_id"], body["client_nonce"],
        body["system_id"], body["environment"], body["audience"],
        body["maximum_validity_seconds"],
    )
    if response_challenge_tuple != expected_challenge_tuple:
        raise TrustedUtcSourceAttestationError("SOURCE_ATTESTATION_CHALLENGE_MISMATCH")

    quality = _identity(body["quality_level"], "quality_level")
    if not isinstance(allowed_quality_levels, (set, frozenset)) or quality not in allowed_quality_levels:
        raise TrustedUtcSourceAttestationError("SOURCE_QUALITY_NOT_ALLOWED")
    trusted = _parse_utc(body["trusted_now_utc"], "trusted_now_utc")
    expires = _parse_utc(body["valid_until_utc"], "valid_until_utc")
    validity = (expires - trusted).total_seconds()
    maximum = min(300, challenge.maximum_validity_seconds)
    if validity <= 0 or validity > maximum:
        raise TrustedUtcSourceAttestationError("SOURCE_VALIDITY_WINDOW_INVALID")
    sequence = _integer(body["source_sequence"], "source_sequence")

    signature_text = value["signature_base64"]
    if not isinstance(signature_text, str):
        raise TrustedUtcSourceAttestationError("SOURCE_SIGNATURE_BASE64_INVALID")
    try:
        signature = base64.b64decode(signature_text, validate=True)
        if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != signature_text:
            raise ValueError("noncanonical signature")
        Ed25519PublicKey.from_public_bytes(trust_pin.public_key).verify(
            signature, source_attestation_signature_input(body)
        )
    except (InvalidSignature, ValueError) as exc:
        raise TrustedUtcSourceAttestationError("SOURCE_SIGNATURE_INVALID") from exc

    evidence_digest = hashlib.sha256(
        _SOURCE_SIGNATURE_DOMAIN + rfc8785.dumps(dict(value))
    ).hexdigest()
    return VerifiedTrustedUtcSourceEvidence(
        source_id=trust_pin.source_id,
        authority_id=trust_pin.authority_id,
        authority_epoch=trust_pin.authority_epoch,
        cluster_id=trust_pin.cluster_id,
        key_id=trust_pin.key_id,
        trust_revision=trust_pin.trust_revision,
        source_request_id=challenge.source_request_id,
        source_nonce=challenge.source_nonce,
        client_request_id=challenge.client_request_id,
        client_nonce=challenge.client_nonce,
        system_id=challenge.system_id,
        environment=challenge.environment,
        audience=challenge.audience,
        source_sequence=sequence,
        quality_level=quality,
        trusted_now_utc=body["trusted_now_utc"],
        valid_until_utc=body["valid_until_utc"],
        evidence_digest=evidence_digest,
    )


def sign_trusted_utc_source_attestation(
    challenge: TrustedUtcSourceChallenge,
    *,
    trust_pin: TrustedUtcSourceTrustPin,
    signing_key: Ed25519PrivateKey,
    source_sequence: int,
    quality_level: str,
    trusted_now_utc: str,
    valid_until_utc: str,
) -> dict[str, Any]:
    """Sign one source attestation; used by source implementations and local fixtures."""
    if not isinstance(signing_key, Ed25519PrivateKey):
        raise TrustedUtcSourceAttestationError("SOURCE_ED25519_PRIVATE_KEY_REQUIRED")
    if _public_key_bytes(signing_key) != trust_pin.public_key:
        raise TrustedUtcSourceAttestationError("SOURCE_SIGNING_KEY_DOES_NOT_MATCH_PIN")
    _parse_utc(trusted_now_utc, "trusted_now_utc")
    _parse_utc(valid_until_utc, "valid_until_utc")
    body = {
        "format": _SOURCE_ATTESTATION_FORMAT,
        "source_id": trust_pin.source_id,
        "authority_id": trust_pin.authority_id,
        "authority_epoch": trust_pin.authority_epoch,
        "cluster_id": trust_pin.cluster_id,
        "key_id": trust_pin.key_id,
        "trust_revision": trust_pin.trust_revision,
        "issuer_id": challenge.issuer_id,
        "issuer_epoch": challenge.issuer_epoch,
        "issuer_cluster_id": challenge.issuer_cluster_id,
        "issuer_key_id": challenge.issuer_key_id,
        "issuer_trust_revision": challenge.issuer_trust_revision,
        "source_request_id": challenge.source_request_id,
        "source_nonce": challenge.source_nonce,
        "client_request_id": challenge.client_request_id,
        "client_nonce": challenge.client_nonce,
        "system_id": challenge.system_id,
        "environment": challenge.environment,
        "audience": challenge.audience,
        "maximum_validity_seconds": challenge.maximum_validity_seconds,
        "source_sequence": _integer(source_sequence, "source_sequence"),
        "quality_level": _identity(quality_level, "quality_level"),
        "trusted_now_utc": trusted_now_utc,
        "valid_until_utc": valid_until_utc,
    }
    signature = signing_key.sign(source_attestation_signature_input(body))
    return {**body, "signature_base64": base64.b64encode(signature).decode("ascii")}


def _public_key_bytes(key: Ed25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )


class DeterministicSignedTrustedUtcSource:
    """Local-only deterministic source fixture for protocol conformance tests."""

    local_only = True

    def __init__(
        self,
        trust_pin: TrustedUtcSourceTrustPin,
        signing_key: Ed25519PrivateKey,
        *,
        trusted_now_utc: str,
        valid_until_utc: str,
        quality_level: str = "SYNCHRONIZED",
        initial_sequence: int = 0,
    ) -> None:
        if not isinstance(trust_pin, TrustedUtcSourceTrustPin):
            raise TrustedUtcSourceAttestationError("SOURCE_TRUST_PIN_REQUIRED")
        if not isinstance(signing_key, Ed25519PrivateKey) or _public_key_bytes(signing_key) != trust_pin.public_key:
            raise TrustedUtcSourceAttestationError("SOURCE_SIGNING_KEY_DOES_NOT_MATCH_PIN")
        _parse_utc(trusted_now_utc, "trusted_now_utc")
        _parse_utc(valid_until_utc, "valid_until_utc")
        self.trust_pin = trust_pin
        self.signing_key = signing_key
        self.trusted_now_utc = trusted_now_utc
        self.valid_until_utc = valid_until_utc
        self.quality_level = _identity(quality_level, "quality_level")
        self._sequence = _integer(initial_sequence, "initial_sequence", minimum=0)
        self.unavailable = False
        self.calls = 0
        self.sequence_override: int | None = None
        self.sequence_delta = 1
        self._lock = __import__("threading").Lock()

    def get_trusted_time(self, challenge_value: Mapping[str, Any]) -> dict[str, Any]:
        challenge = TrustedUtcSourceChallenge.from_wire(challenge_value)
        if challenge.source_id != self.trust_pin.source_id:
            raise TrustedUtcSourceAttestationError("SOURCE_CHALLENGE_SOURCE_ID_MISMATCH")
        with self._lock:
            self.calls += 1
            if self.unavailable:
                raise RuntimeError("deterministic trusted UTC source unavailable")
            if self.sequence_override is None:
                self._sequence += self.sequence_delta
                sequence = self._sequence
            else:
                sequence = self.sequence_override
        return sign_trusted_utc_source_attestation(
            challenge,
            trust_pin=self.trust_pin,
            signing_key=self.signing_key,
            source_sequence=sequence,
            quality_level=self.quality_level,
            trusted_now_utc=self.trusted_now_utc,
            valid_until_utc=self.valid_until_utc,
        )


__all__ = [
    "DeterministicSignedTrustedUtcSource",
    "TrustedUtcSourceAttestationError",
    "TrustedUtcSourceAttestationReplayError",
    "TrustedUtcSourceChallenge",
    "TrustedUtcSourceTrustPin",
    "VerifiedTrustedUtcSourceEvidence",
    "create_trusted_utc_source_challenge",
    "sign_trusted_utc_source_attestation",
    "source_attestation_signature_input",
    "verify_trusted_utc_source_attestation",
]
