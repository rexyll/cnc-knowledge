#!/usr/bin/env python3
"""Challenge-bound signed trusted-time evidence for runtime trust operations.

The time-authority public key is explicitly provisioned by the caller from an
independent bootstrap channel. This module never learns keys from Root,
External Floor Authority, or a time response. The built-in protocol has no
network/server implementation; deployments provide a TrustedTimeEvidenceProvider.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping, Protocol

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


_TIME_DOMAIN = b"cnc-trusted-time-evidence-v1\x00"
_CHALLENGE_FORMAT = "cnc-trusted-time-challenge-v1"
_EVIDENCE_FORMAT = "cnc-trusted-time-evidence-v1"
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_NONCE_RE = re.compile(r"[0-9a-f]{64}\Z")
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_UTC_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")

_EVIDENCE_FIELDS = frozenset({
    "format",
    "authority_id",
    "authority_epoch",
    "cluster_id",
    "key_id",
    "trust_revision",
    "request_id",
    "nonce",
    "system_id",
    "environment",
    "audience",
    "trusted_now_utc",
    "valid_until_utc",
    "sequence",
    "signature_base64",
})
_BODY_FIELDS = _EVIDENCE_FIELDS - {"signature_base64"}


class TrustedTimeEvidenceError(ValueError):
    """Base error for challenge and trusted-time evidence validation."""


class TrustedTimeEvidenceIntegrityError(TrustedTimeEvidenceError):
    """Evidence signature, identity, scope, encoding, or time fields are invalid."""


class TrustedTimeEvidenceReplayError(TrustedTimeEvidenceError):
    """Evidence sequence is duplicate or regressed for this verifier lifecycle."""


class TrustedTimeEvidenceUnavailable(TrustedTimeEvidenceError):
    """The configured time-evidence provider could not return a response."""


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise TrustedTimeEvidenceIntegrityError(f"{field} has invalid identity syntax")
    return value


def _integer(value: Any, field: str, minimum: int = 1, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise TrustedTimeEvidenceIntegrityError(f"{field} must be an integer >= {minimum}")
    if maximum is not None and value > maximum:
        raise TrustedTimeEvidenceIntegrityError(f"{field} must be <= {maximum}")
    return value


def _parse_utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not _UTC_RE.fullmatch(value):
        raise TrustedTimeEvidenceIntegrityError(
            f"{field} must use canonical UTC YYYY-MM-DDTHH:MM:SSZ"
        )
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise TrustedTimeEvidenceIntegrityError(f"{field} is not a valid UTC timestamp") from exc


@dataclass(frozen=True)
class TrustedTimeAuthorityTrustPin:
    """Out-of-band provisioned Ed25519 public pin for one time authority."""

    authority_id: str
    authority_epoch: int
    cluster_id: str
    key_id: str
    trust_revision: int
    public_key: bytes

    def __post_init__(self) -> None:
        _identity(self.authority_id, "authority_id")
        _integer(self.authority_epoch, "authority_epoch")
        _identity(self.cluster_id, "cluster_id")
        _identity(self.key_id, "key_id")
        _integer(self.trust_revision, "trust_revision")
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise TrustedTimeEvidenceIntegrityError(
                "time-authority Ed25519 public key must be exactly 32 raw bytes"
            )


@dataclass(frozen=True)
class TrustedTimeChallenge:
    """One-use client challenge bound to a top-level operation and scope."""

    request_id: str
    nonce: str
    system_id: str
    environment: str
    audience: str
    maximum_validity_seconds: int

    def __post_init__(self) -> None:
        _identity(self.request_id, "request_id")
        if not isinstance(self.nonce, str) or not _NONCE_RE.fullmatch(self.nonce):
            raise TrustedTimeEvidenceIntegrityError("challenge nonce must be 256-bit lowercase hex")
        _identity(self.system_id, "system_id")
        _identity(self.environment, "environment")
        _identity(self.audience, "audience")
        _integer(self.maximum_validity_seconds, "maximum_validity_seconds", 1, 300)

    def to_wire(self) -> dict[str, Any]:
        return {
            "format": _CHALLENGE_FORMAT,
            "request_id": self.request_id,
            "nonce": self.nonce,
            "scope": {
                "system_id": self.system_id,
                "environment": self.environment,
            },
            "audience": self.audience,
            "maximum_validity_seconds": self.maximum_validity_seconds,
        }


@dataclass(frozen=True)
class VerifiedTrustedTimeEvidence:
    """Immutable result of verifying one challenge-bound signed time response."""

    authority_id: str
    authority_epoch: int
    cluster_id: str
    key_id: str
    trust_revision: int
    request_id: str
    nonce: str
    system_id: str
    environment: str
    audience: str
    trusted_now_utc: str
    valid_until_utc: str
    sequence: int
    evidence_digest: str

    def __post_init__(self) -> None:
        _identity(self.authority_id, "authority_id")
        _integer(self.authority_epoch, "authority_epoch")
        _identity(self.cluster_id, "cluster_id")
        _identity(self.key_id, "key_id")
        _integer(self.trust_revision, "trust_revision")
        _identity(self.request_id, "request_id")
        if not isinstance(self.nonce, str) or not _NONCE_RE.fullmatch(self.nonce):
            raise TrustedTimeEvidenceIntegrityError("verified evidence nonce is invalid")
        _identity(self.system_id, "system_id")
        _identity(self.environment, "environment")
        _identity(self.audience, "audience")
        trusted = _parse_utc(self.trusted_now_utc, "trusted_now_utc")
        expires = _parse_utc(self.valid_until_utc, "valid_until_utc")
        if expires <= trusted:
            raise TrustedTimeEvidenceIntegrityError("verified evidence validity window is inverted")
        _integer(self.sequence, "sequence")
        if not isinstance(self.evidence_digest, str) or not _DIGEST_RE.fullmatch(self.evidence_digest):
            raise TrustedTimeEvidenceIntegrityError("evidence_digest must be lowercase SHA-256 hex")


class TrustedTimeEvidenceProvider(Protocol):
    """Synchronous challenge-response provider; production implementations are external."""

    def get_time_evidence(self, challenge: Mapping[str, Any]) -> Mapping[str, Any]: ...


def create_trusted_time_challenge(
    *,
    system_id: str,
    environment: str,
    audience: str,
    maximum_validity_seconds: int = 30,
) -> TrustedTimeChallenge:
    """Create a new unpredictable challenge without consulting the host wall clock."""
    return TrustedTimeChallenge(
        request_id="tte-" + secrets.token_hex(16),
        nonce=secrets.token_hex(32),
        system_id=system_id,
        environment=environment,
        audience=audience,
        maximum_validity_seconds=maximum_validity_seconds,
    )


def _signature_input(body: Mapping[str, Any]) -> bytes:
    return _TIME_DOMAIN + rfc8785.dumps(dict(body))


class TrustedTimeEvidenceVerifier:
    """Verify challenge-bound evidence and enforce sequence monotonicity in-process.

    Sequence high-water is intentionally scoped to this verifier instance. It is
    not advertised as durable anti-rollback: persisting that floor requires a
    separate independently protected service/failure domain.
    """

    def __init__(
        self,
        trust_pin: TrustedTimeAuthorityTrustPin,
        *,
        expected_scope: Mapping[str, str],
        maximum_validity_seconds: int = 30,
    ) -> None:
        if not isinstance(trust_pin, TrustedTimeAuthorityTrustPin):
            raise TrustedTimeEvidenceIntegrityError("trusted time authority pin has the wrong type")
        if not isinstance(expected_scope, Mapping) or set(expected_scope) != {"system_id", "environment"}:
            raise TrustedTimeEvidenceIntegrityError("expected time scope fields mismatch")
        self.trust_pin = trust_pin
        self.expected_scope = {
            "system_id": _identity(expected_scope["system_id"], "expected_scope.system_id"),
            "environment": _identity(expected_scope["environment"], "expected_scope.environment"),
        }
        self.maximum_validity_seconds = _integer(
            maximum_validity_seconds, "maximum_validity_seconds", 1, 300
        )
        self._last_sequence = 0
        self._lock = threading.Lock()

    @property
    def last_sequence(self) -> int:
        with self._lock:
            return self._last_sequence

    def verify(
        self,
        response: Mapping[str, Any],
        challenge: TrustedTimeChallenge,
    ) -> VerifiedTrustedTimeEvidence:
        if not isinstance(challenge, TrustedTimeChallenge):
            raise TrustedTimeEvidenceIntegrityError("trusted time challenge has the wrong type")
        if not isinstance(response, Mapping) or set(response) != _EVIDENCE_FIELDS:
            raise TrustedTimeEvidenceIntegrityError("trusted time evidence fields mismatch")
        body = {key: response[key] for key in _BODY_FIELDS}
        if body["format"] != _EVIDENCE_FORMAT:
            raise TrustedTimeEvidenceIntegrityError("unsupported trusted time evidence format")

        pin = self.trust_pin
        if (
            body["authority_id"],
            body["authority_epoch"],
            body["cluster_id"],
            body["key_id"],
            body["trust_revision"],
        ) != (
            pin.authority_id,
            pin.authority_epoch,
            pin.cluster_id,
            pin.key_id,
            pin.trust_revision,
        ):
            raise TrustedTimeEvidenceIntegrityError("trusted time authority trust pin mismatch")

        expected = challenge.to_wire()
        expected_scope = expected["scope"]
        if (
            body["request_id"] != challenge.request_id
            or body["nonce"] != challenge.nonce
            or body["system_id"] != expected_scope["system_id"]
            or body["environment"] != expected_scope["environment"]
            or body["audience"] != challenge.audience
        ):
            raise TrustedTimeEvidenceIntegrityError(
                "trusted time evidence does not match the outstanding challenge"
            )
        if self.expected_scope != expected_scope:
            raise TrustedTimeEvidenceIntegrityError("trusted time challenge scope differs from verifier scope")

        trusted = _parse_utc(body["trusted_now_utc"], "trusted_now_utc")
        valid_until = _parse_utc(body["valid_until_utc"], "valid_until_utc")
        validity_seconds = (valid_until - trusted).total_seconds()
        maximum = min(self.maximum_validity_seconds, challenge.maximum_validity_seconds)
        if validity_seconds <= 0 or validity_seconds > maximum:
            raise TrustedTimeEvidenceIntegrityError(
                "trusted time evidence validity window exceeds the configured maximum"
            )
        sequence = _integer(body["sequence"], "sequence")

        signature_text = response["signature_base64"]
        if not isinstance(signature_text, str):
            raise TrustedTimeEvidenceIntegrityError("trusted time signature must be base64 text")
        try:
            import base64
            signature = base64.b64decode(signature_text, validate=True)
            if (
                len(signature) != 64
                or base64.b64encode(signature).decode("ascii") != signature_text
            ):
                raise ValueError("noncanonical Ed25519 signature")
            Ed25519PublicKey.from_public_bytes(pin.public_key).verify(
                signature, _signature_input(body)
            )
        except (InvalidSignature, ValueError) as exc:
            raise TrustedTimeEvidenceIntegrityError("trusted time evidence signature is invalid") from exc

        digest = hashlib.sha256(
            _TIME_DOMAIN + rfc8785.dumps({**body, "signature_base64": signature_text})
        ).hexdigest()
        with self._lock:
            if sequence <= self._last_sequence:
                raise TrustedTimeEvidenceReplayError(
                    "trusted time authority sequence is duplicate or regressed"
                )
            self._last_sequence = sequence

        return VerifiedTrustedTimeEvidence(
            authority_id=pin.authority_id,
            authority_epoch=pin.authority_epoch,
            cluster_id=pin.cluster_id,
            key_id=pin.key_id,
            trust_revision=pin.trust_revision,
            request_id=challenge.request_id,
            nonce=challenge.nonce,
            system_id=challenge.system_id,
            environment=challenge.environment,
            audience=challenge.audience,
            trusted_now_utc=body["trusted_now_utc"],
            valid_until_utc=body["valid_until_utc"],
            sequence=sequence,
            evidence_digest=digest,
        )


class TrustedTimeEvidenceClient:
    """Fetch and verify one fresh signed time evidence for each top-level operation."""

    def __init__(
        self,
        provider: TrustedTimeEvidenceProvider,
        trust_pin: TrustedTimeAuthorityTrustPin,
        *,
        expected_scope: Mapping[str, str],
        maximum_validity_seconds: int = 30,
    ) -> None:
        if not callable(getattr(provider, "get_time_evidence", None)):
            raise TrustedTimeEvidenceIntegrityError("time provider must implement get_time_evidence")
        self.provider = provider
        self.verifier = TrustedTimeEvidenceVerifier(
            trust_pin,
            expected_scope=expected_scope,
            maximum_validity_seconds=maximum_validity_seconds,
        )
        self.expected_scope = dict(expected_scope)
        self.maximum_validity_seconds = _integer(
            maximum_validity_seconds, "maximum_validity_seconds", 1, 300
        )

    def fetch_verified_time(self, *, audience: str) -> VerifiedTrustedTimeEvidence:
        challenge = create_trusted_time_challenge(
            system_id=self.expected_scope["system_id"],
            environment=self.expected_scope["environment"],
            audience=audience,
            maximum_validity_seconds=self.maximum_validity_seconds,
        )
        try:
            response = self.provider.get_time_evidence(challenge.to_wire())
        except Exception as exc:
            raise TrustedTimeEvidenceUnavailable("trusted time provider is unavailable") from exc
        return self.verifier.verify(response, challenge)


__all__ = [
    "TrustedTimeAuthorityTrustPin",
    "TrustedTimeChallenge",
    "TrustedTimeEvidenceClient",
    "TrustedTimeEvidenceError",
    "TrustedTimeEvidenceIntegrityError",
    "TrustedTimeEvidenceProvider",
    "TrustedTimeEvidenceReplayError",
    "TrustedTimeEvidenceUnavailable",
    "TrustedTimeEvidenceVerifier",
    "VerifiedTrustedTimeEvidence",
    "create_trusted_time_challenge",
]
