#!/usr/bin/env python3
"""Backend-neutral HSM/KMS non-exportable Ed25519 signing adapter.

The adapter accepts a provider key reference, public-key pins and a separately
pinned attestation authority. It never accepts private-key bytes and never
falls back to software signing. Provider and attestation objects in unit tests
are synthetic fakes; a passing test is not evidence of a real HSM/KMS boundary.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Protocol, runtime_checkable

from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_lifecycle import (
    StatusAuthorityPinSetCheckpoint,
    StatusAuthorityPinSetJournal,
    StatusLifecycleError,
)

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,255}\Z")
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_B64_RE = re.compile(r"[A-Za-z0-9+/]+={0,2}\Z")
_UTC_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")

_ATTESTATION_FORMAT = "cnc-hsm-kms-ed25519-key-attestation-v1"
_OPERATION_STATUS_PROOF_FORMAT = "cnc-hsm-kms-provider-operation-status-proof-v1"
_OPERATION_STATUS_PROOF_DOMAIN = (
    b"cnc-hsm-kms-provider-operation-status-proof-signature-v1\x00"
)
_OPERATION_STATUS_PROOF_DIGEST_DOMAIN = (
    b"cnc-hsm-kms-provider-operation-status-proof-digest-v1\x00"
)
_OPERATION_STATUS_PROOF_BODY_FIELDS = frozenset({
    "format",
    "proof_id",
    "authority_id",
    "status_key_id",
    "status_key_version",
    "status_key_epoch",
    "provider_id",
    "provider_account_id",
    "lookup_contract_id",
    "operation_id",
    "key_id",
    "key_version",
    "key_epoch",
    "message_sha256",
    "status",
    "failure_code",
    "not_found_is_final",
    "result_signature_sha256",
    "request_nonce",
    "issued_at_utc",
    "expires_at_utc",
})
_ATTESTATION_SIGNATURE_DOMAIN = b"cnc-hsm-kms-ed25519-key-attestation-signature-v1\x00"
_ATTESTATION_DIGEST_DOMAIN = b"cnc-hsm-kms-ed25519-key-attestation-digest-v1\x00"
_ATTESTATION_BODY_FIELDS = frozenset({
    "format",
    "attestation_id",
    "authority_id",
    "provider_id",
    "provider_account_id",
    "key_id",
    "key_version",
    "algorithm",
    "public_key_sha256",
    "key_epoch",
    "protection_class",
    "private_key_exportable",
    "key_usage",
    "issued_at_utc",
    "not_before_utc",
    "expires_at_utc",
})
_ATTESTATION_ENVELOPE_FIELDS = frozenset({"body", "signature_base64"})
_ALLOWED_PROTECTION_CLASSES = frozenset({"HSM", "KMS"})


class HsmKmsSigningError(RuntimeError):
    """Base fail-closed HSM/KMS adapter error."""


class HsmKmsKeyPinError(HsmKmsSigningError):
    """Provider metadata did not match the out-of-band key pin."""


class HsmKmsAttestationError(HsmKmsSigningError):
    """Signing key attestation could not be verified."""


class HsmKmsProviderSignatureError(HsmKmsSigningError):
    """Provider signature or its identifying metadata did not verify."""


class HsmKmsProviderUnavailable(HsmKmsSigningError):
    """Provider is unavailable; the adapter will not use a software fallback."""


class HsmKmsProviderOutcomeUnknown(HsmKmsSigningError):
    """Provider result is unknown; the adapter will not retry automatically."""


@dataclass(frozen=True)
class AttestationAuthorityPin:
    """Out-of-band Ed25519 public-key pin for the normalized attestation issuer."""

    authority_id: str
    public_key: bytes

    def __post_init__(self) -> None:
        _identity(self.authority_id, "authority_id")
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise HsmKmsAttestationError("ATTESTATION_AUTHORITY_PUBLIC_KEY_INVALID")
        try:
            Ed25519PublicKey.from_public_bytes(self.public_key)
        except ValueError as exc:
            raise HsmKmsAttestationError("ATTESTATION_AUTHORITY_PUBLIC_KEY_INVALID") from exc

    @property
    def public_key_sha256(self) -> str:
        return hashlib.sha256(self.public_key).hexdigest()


@dataclass(frozen=True)
class SigningKeyPin:
    """Out-of-band pin for one provider key version and one monotonically increasing epoch."""

    provider_id: str
    provider_account_id: str
    key_id: str
    key_version: str
    algorithm: str
    public_key: bytes
    key_epoch: int
    protection_class: str
    attestation_authority_id: str

    def __post_init__(self) -> None:
        _identity(self.provider_id, "provider_id")
        _identity(self.provider_account_id, "provider_account_id")
        _identity(self.key_id, "key_id")
        _identity(self.key_version, "key_version")
        _identity(self.attestation_authority_id, "attestation_authority_id")
        if self.algorithm != "Ed25519":
            raise HsmKmsKeyPinError("SIGNING_KEY_ALGORITHM_UNSUPPORTED")
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise HsmKmsKeyPinError("SIGNING_KEY_PUBLIC_KEY_INVALID")
        try:
            Ed25519PublicKey.from_public_bytes(self.public_key)
        except ValueError as exc:
            raise HsmKmsKeyPinError("SIGNING_KEY_PUBLIC_KEY_INVALID") from exc
        _integer(self.key_epoch, "key_epoch", 1)
        if self.protection_class not in _ALLOWED_PROTECTION_CLASSES:
            raise HsmKmsKeyPinError("SIGNING_KEY_PROTECTION_CLASS_UNSUPPORTED")

    @property
    def public_key_sha256(self) -> str:
        return hashlib.sha256(self.public_key).hexdigest()


@dataclass(frozen=True)
class ProviderKeyMetadata:
    """Non-secret metadata returned by an HSM/KMS provider for a pinned key reference."""

    provider_id: str
    provider_account_id: str
    key_id: str
    key_version: str
    algorithm: str
    public_key: bytes
    key_epoch: int
    protection_class: str
    attestation_envelope: Mapping[str, Any] | bytes | str


@dataclass(frozen=True)
class ProviderSignature:
    """Provider response. The adapter verifies every identity field and the signature."""

    provider_id: str
    provider_account_id: str
    key_id: str
    key_version: str
    algorithm: str
    key_epoch: int
    operation_id: str
    signature: bytes


@dataclass(frozen=True)
class VerifiedSigningKeyAttestation:
    attestation_id: str
    attestation_digest: str
    authority_id: str
    authority_public_key_sha256: str
    provider_id: str
    provider_account_id: str
    key_id: str
    key_version: str
    algorithm: str
    public_key_sha256: str
    key_epoch: int
    protection_class: str
    private_key_exportable: bool
    key_usage: tuple[str, ...]
    issued_at_utc: str
    expires_at_utc: str
    verified: bool = True


@dataclass(frozen=True)
class VerifiedHsmKmsSignature:
    provider_id: str
    provider_account_id: str
    key_id: str
    key_version: str
    algorithm: str
    key_epoch: int
    public_key_sha256: str
    operation_id: str
    message_sha256: str
    signature_sha256: str
    signature: bytes
    attestation_id: str
    attestation_digest: str
    attestation_authority_id: str
    attestation_verified: bool = True
    cryptographic_signature_verified: bool = True


@dataclass(frozen=True)
class ProviderOperationStatusAuthorityPin:
    """Out-of-band Ed25519 public-key pin for signed operation-status proofs."""

    provider_id: str
    provider_account_id: str
    authority_id: str
    key_id: str
    key_version: str
    key_epoch: int
    algorithm: str
    public_key: bytes
    max_validity_seconds: int = 300

    def __post_init__(self) -> None:
        _identity(self.provider_id, "status_provider_id")
        _identity(self.provider_account_id, "status_provider_account_id")
        _identity(self.authority_id, "status_authority_id")
        _identity(self.key_id, "status_key_id")
        _identity(self.key_version, "status_key_version")
        _integer(self.key_epoch, "status_key_epoch", 1)
        if self.algorithm != "Ed25519":
            raise HsmKmsProviderSignatureError("STATUS_PROOF_ALGORITHM_UNSUPPORTED")
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise HsmKmsProviderSignatureError("STATUS_PROOF_PUBLIC_KEY_INVALID")
        try:
            Ed25519PublicKey.from_public_bytes(self.public_key)
        except ValueError as exc:
            raise HsmKmsProviderSignatureError("STATUS_PROOF_PUBLIC_KEY_INVALID") from exc
        max_validity = _integer(
            self.max_validity_seconds, "status_proof_max_validity_seconds", 1
        )
        if max_validity > 3_600:
            raise HsmKmsProviderSignatureError("STATUS_PROOF_MAX_VALIDITY_EXCEEDS_POLICY")


@dataclass(frozen=True)
class ProviderOperationLookupContractPin:
    """Out-of-band qualification pin for one provider/account operation API."""

    provider_id: str
    provider_account_id: str
    contract_id: str
    idempotency_model: str
    consistency_model: str
    terminal_not_found: bool
    idempotency_retention_seconds: int
    operation_status_retention_seconds: int
    status_authority_pin: ProviderOperationStatusAuthorityPin

    def __post_init__(self) -> None:
        _identity(self.provider_id, "provider_id")
        _identity(self.provider_account_id, "provider_account_id")
        _identity(self.contract_id, "contract_id")
        if not isinstance(self.status_authority_pin, ProviderOperationStatusAuthorityPin):
            raise HsmKmsProviderSignatureError("STATUS_PROOF_AUTHORITY_PIN_REQUIRED")
        if (
            self.status_authority_pin.provider_id != self.provider_id
            or self.status_authority_pin.provider_account_id != self.provider_account_id
        ):
            raise HsmKmsProviderSignatureError("STATUS_PROOF_AUTHORITY_PROVIDER_PIN_MISMATCH")
        if self.idempotency_model != "PERSISTENT_BY_OPERATION_ID":
            raise HsmKmsProviderSignatureError("OPERATION_ID_IDEMPOTENCY_NOT_QUALIFIED")
        if self.consistency_model not in {"LINEARIZABLE", "EVENTUAL"}:
            raise HsmKmsProviderSignatureError("OPERATION_LOOKUP_CONSISTENCY_MODEL_INVALID")
        if not isinstance(self.terminal_not_found, bool):
            raise HsmKmsProviderSignatureError("OPERATION_LOOKUP_NOT_FOUND_POLICY_INVALID")
        status_retention = _integer(
            self.operation_status_retention_seconds,
            "operation_status_retention_seconds",
            1,
        )
        idempotency_retention = _integer(
            self.idempotency_retention_seconds,
            "idempotency_retention_seconds",
            1,
        )
        if idempotency_retention < status_retention:
            raise HsmKmsProviderSignatureError(
                "IDEMPOTENCY_RETENTION_SHORTER_THAN_STATUS_RETENTION"
            )
        if self.terminal_not_found and self.consistency_model != "LINEARIZABLE":
            raise HsmKmsProviderSignatureError(
                "TERMINAL_NOT_FOUND_REQUIRES_LINEARIZABLE_LOOKUP"
            )


@dataclass(frozen=True)
class ProviderOperationStatus:
    """Provider status response bound to one pinned account, key and exact message."""

    operation_id: str
    status: str
    provider_id: str
    provider_account_id: str
    lookup_contract_id: str
    key_id: str
    key_version: str
    key_epoch: int
    message_sha256: str
    result: ProviderSignature | None = None
    failure_code: str | None = None
    not_found_is_final: bool = False
    proof_envelope: Mapping[str, Any] | bytes | str | None = None


@dataclass(frozen=True)
class VerifiedProviderOperationStatus:
    operation_id: str
    status: str
    provider_id: str
    provider_account_id: str
    lookup_contract_id: str
    key_id: str
    key_version: str
    key_epoch: int
    message_sha256: str
    signature: VerifiedHsmKmsSignature | None = None
    failure_code: str | None = None
    not_found_is_final: bool = False
    proof_id: str = ""
    proof_digest: str = ""
    proof_body: bytes = b""
    proof_signature: bytes = b""
    request_nonce: str = ""
    proof_issued_at_utc: str = ""
    proof_expires_at_utc: str = ""
    status_authority_id: str = ""
    status_key_id: str = ""
    status_key_version: str = ""
    status_key_epoch: int = 0
    status_pinset_sequence: int = 0
    status_pinset_digest: str = ""
    verified_at_utc: str = ""


@runtime_checkable
class HsmKmsSigningProvider(Protocol):
    """Provider contract. Implementations must not expose private-key material."""

    def get_key_metadata(self, key_ref: str) -> ProviderKeyMetadata:
        """Read the public metadata and provider-signed key attestation for a key reference."""

    def sign(self, key_ref: str, message: bytes, *, operation_id: str) -> ProviderSignature:
        """Sign the exact bytes once; do not substitute another key or software fallback."""

    def get_operation_status(
        self,
        key_ref: str,
        *,
        operation_id: str,
        message_sha256: str,
        request_nonce: str,
    ) -> ProviderOperationStatus:
        """Return a signed status proof bound to the lookup request nonce and payload."""


@runtime_checkable
class SigningKeyAttestationVerifier(Protocol):
    def verify(
        self,
        envelope: Mapping[str, Any] | bytes | str,
        *,
        authority_pin: AttestationAuthorityPin,
        key_pin: SigningKeyPin,
        trusted_now_utc: str,
    ) -> VerifiedSigningKeyAttestation:
        """Verify provider attestation against independently provisioned authority/key pins."""


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise HsmKmsSigningError(f"{field.upper()}_INVALID")
    return value


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise HsmKmsSigningError(f"{field.upper()}_INVALID")
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _DIGEST_RE.fullmatch(value):
        raise HsmKmsSigningError(f"{field.upper()}_INVALID")
    return value


def _canonical(value: Any) -> bytes:
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError) as exc:
        raise HsmKmsAttestationError("ATTESTATION_CANONICALIZATION_FAILED") from exc


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise HsmKmsAttestationError("ATTESTATION_DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def _decode_attestation_envelope(
    value: Mapping[str, Any] | bytes | str,
) -> dict[str, Any]:
    if isinstance(value, Mapping):
        envelope = dict(value)
    elif isinstance(value, bytes):
        try:
            envelope = json.loads(value.decode("utf-8"), object_pairs_hook=_unique_pairs)
        except HsmKmsAttestationError:
            raise
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise HsmKmsAttestationError("ATTESTATION_JSON_INVALID") from exc
        if not isinstance(envelope, dict) or _canonical(envelope) != value:
            raise HsmKmsAttestationError("ATTESTATION_NOT_CANONICAL")
    elif isinstance(value, str):
        raw = value.encode("utf-8")
        try:
            envelope = json.loads(value, object_pairs_hook=_unique_pairs)
        except HsmKmsAttestationError:
            raise
        except json.JSONDecodeError as exc:
            raise HsmKmsAttestationError("ATTESTATION_JSON_INVALID") from exc
        if not isinstance(envelope, dict) or _canonical(envelope) != raw:
            raise HsmKmsAttestationError("ATTESTATION_NOT_CANONICAL")
    else:
        raise HsmKmsAttestationError("ATTESTATION_ENVELOPE_TYPE_INVALID")
    if not isinstance(envelope, dict) or set(envelope) != _ATTESTATION_ENVELOPE_FIELDS:
        raise HsmKmsAttestationError("ATTESTATION_ENVELOPE_FIELDS_INVALID")
    return envelope


def _parse_utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not _UTC_RE.fullmatch(value):
        raise HsmKmsAttestationError(f"{field.upper()}_INVALID")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise HsmKmsAttestationError(f"{field.upper()}_INVALID") from exc


def signing_key_attestation_signing_bytes(body: Mapping[str, Any]) -> bytes:
    """Exact domain-separated bytes for an external attestation authority to sign."""
    if not isinstance(body, Mapping) or set(body) != _ATTESTATION_BODY_FIELDS:
        raise HsmKmsAttestationError("ATTESTATION_BODY_FIELDS_INVALID")
    if body.get("format") != _ATTESTATION_FORMAT:
        raise HsmKmsAttestationError("ATTESTATION_FORMAT_INVALID")
    return _ATTESTATION_SIGNATURE_DOMAIN + _canonical(dict(body))


def signing_key_attestation_digest(body: Mapping[str, Any]) -> str:
    if not isinstance(body, Mapping) or set(body) != _ATTESTATION_BODY_FIELDS:
        raise HsmKmsAttestationError("ATTESTATION_BODY_FIELDS_INVALID")
    if body.get("format") != _ATTESTATION_FORMAT:
        raise HsmKmsAttestationError("ATTESTATION_FORMAT_INVALID")
    return hashlib.sha256(_ATTESTATION_DIGEST_DOMAIN + _canonical(dict(body))).hexdigest()


def provider_operation_status_proof_signing_bytes(body: Mapping[str, Any]) -> bytes:
    """Canonical domain-separated bytes signed by the independent status key."""
    if not isinstance(body, Mapping) or set(body) != _OPERATION_STATUS_PROOF_BODY_FIELDS:
        raise HsmKmsProviderSignatureError("STATUS_PROOF_BODY_FIELDS_INVALID")
    if body.get("format") != _OPERATION_STATUS_PROOF_FORMAT:
        raise HsmKmsProviderSignatureError("STATUS_PROOF_FORMAT_INVALID")
    return _OPERATION_STATUS_PROOF_DOMAIN + _canonical(dict(body))


def provider_operation_status_proof_digest(body: Mapping[str, Any]) -> str:
    """Digest the canonical status proof body under its independent digest domain."""
    return hashlib.sha256(
        _OPERATION_STATUS_PROOF_DIGEST_DOMAIN
        + provider_operation_status_proof_signing_bytes(body)
    ).hexdigest()


class Ed25519SigningKeyAttestationVerifier:
    """Verifier for a normalized provider-attestation envelope.

    Real HSM/KMS vendors may require vendor-specific evidence verifiers that
    produce this normalized signed statement. This class is not itself a
    vendor attestation source or a hardware trust anchor.
    """

    def __init__(self, *, max_validity_seconds: int = 86_400) -> None:
        self._max_validity_seconds = _integer(
            max_validity_seconds, "max_validity_seconds", 1
        )

    def verify(
        self,
        envelope: Mapping[str, Any] | bytes | str,
        *,
        authority_pin: AttestationAuthorityPin,
        key_pin: SigningKeyPin,
        trusted_now_utc: str,
    ) -> VerifiedSigningKeyAttestation:
        if not isinstance(authority_pin, AttestationAuthorityPin):
            raise HsmKmsAttestationError("OUT_OF_BAND_ATTESTATION_AUTHORITY_PIN_REQUIRED")
        if not isinstance(key_pin, SigningKeyPin):
            raise HsmKmsAttestationError("OUT_OF_BAND_SIGNING_KEY_PIN_REQUIRED")
        if authority_pin.authority_id != key_pin.attestation_authority_id:
            raise HsmKmsAttestationError("ATTESTATION_AUTHORITY_PIN_MISMATCH")
        now = _parse_utc(trusted_now_utc, "trusted_now_utc")
        decoded = _decode_attestation_envelope(envelope)
        body = decoded["body"]
        if not isinstance(body, dict) or set(body) != _ATTESTATION_BODY_FIELDS:
            raise HsmKmsAttestationError("ATTESTATION_BODY_FIELDS_INVALID")
        if body["format"] != _ATTESTATION_FORMAT:
            raise HsmKmsAttestationError("ATTESTATION_FORMAT_INVALID")

        _identity(body["attestation_id"], "attestation_id")
        if body["authority_id"] != authority_pin.authority_id:
            raise HsmKmsAttestationError("ATTESTATION_AUTHORITY_MISMATCH")

        expected = {
            "provider_id": key_pin.provider_id,
            "provider_account_id": key_pin.provider_account_id,
            "key_id": key_pin.key_id,
            "key_version": key_pin.key_version,
            "algorithm": key_pin.algorithm,
            "public_key_sha256": key_pin.public_key_sha256,
            "key_epoch": key_pin.key_epoch,
            "protection_class": key_pin.protection_class,
        }
        for field, expected_value in expected.items():
            if body[field] != expected_value:
                raise HsmKmsAttestationError(f"ATTESTATION_KEY_BINDING_MISMATCH:{field}")

        if body["private_key_exportable"] is not False:
            raise HsmKmsAttestationError("ATTESTATION_KEY_IS_EXPORTABLE")
        if body["key_usage"] != ["SIGN"]:
            raise HsmKmsAttestationError("ATTESTATION_KEY_USAGE_INVALID")

        issued = _parse_utc(body["issued_at_utc"], "issued_at_utc")
        not_before = _parse_utc(body["not_before_utc"], "not_before_utc")
        expires = _parse_utc(body["expires_at_utc"], "expires_at_utc")
        if not issued <= not_before < expires:
            raise HsmKmsAttestationError("ATTESTATION_TIME_WINDOW_INVALID")
        if (expires - not_before).total_seconds() > self._max_validity_seconds:
            raise HsmKmsAttestationError("ATTESTATION_VALIDITY_EXCEEDS_POLICY")
        if now < issued or now < not_before:
            raise HsmKmsAttestationError("ATTESTATION_NOT_YET_VALID")
        if now >= expires:
            raise HsmKmsAttestationError("ATTESTATION_EXPIRED")

        signature_text = decoded["signature_base64"]
        if not isinstance(signature_text, str) or not _B64_RE.fullmatch(signature_text):
            raise HsmKmsAttestationError("ATTESTATION_SIGNATURE_ENCODING_INVALID")
        try:
            signature = base64.b64decode(signature_text, validate=True)
            if (
                len(signature) != 64
                or base64.b64encode(signature).decode("ascii") != signature_text
            ):
                raise ValueError("noncanonical signature")
            Ed25519PublicKey.from_public_bytes(authority_pin.public_key).verify(
                signature, signing_key_attestation_signing_bytes(body)
            )
        except (InvalidSignature, ValueError) as exc:
            raise HsmKmsAttestationError("ATTESTATION_SIGNATURE_INVALID") from exc

        return VerifiedSigningKeyAttestation(
            attestation_id=body["attestation_id"],
            attestation_digest=signing_key_attestation_digest(body),
            authority_id=authority_pin.authority_id,
            authority_public_key_sha256=authority_pin.public_key_sha256,
            provider_id=key_pin.provider_id,
            provider_account_id=key_pin.provider_account_id,
            key_id=key_pin.key_id,
            key_version=key_pin.key_version,
            algorithm=key_pin.algorithm,
            public_key_sha256=key_pin.public_key_sha256,
            key_epoch=key_pin.key_epoch,
            protection_class=key_pin.protection_class,
            private_key_exportable=False,
            key_usage=("SIGN",),
            issued_at_utc=body["issued_at_utc"],
            expires_at_utc=body["expires_at_utc"],
        )


class NonExportableEd25519HsmKmsSigningAdapter:
    """Signs bytes through an external provider and verifies the returned signature."""

    def __init__(
        self,
        *,
        provider: HsmKmsSigningProvider,
        key_ref: str,
        key_pin: SigningKeyPin,
        attestation_authority_pin: AttestationAuthorityPin,
        attestation_verifier: SigningKeyAttestationVerifier,
        operation_lookup_contract_pin: ProviderOperationLookupContractPin | None = None,
        status_authority_pinset_journal: StatusAuthorityPinSetJournal | None = None,
        status_authority_pinset_checkpoint_provider: Callable[
            [], StatusAuthorityPinSetCheckpoint
        ] | None = None,
        max_message_bytes: int = 1_048_576,
    ) -> None:
        self._provider = provider
        self._key_ref = _identity(key_ref, "key_ref")
        if not isinstance(key_pin, SigningKeyPin):
            raise HsmKmsKeyPinError("OUT_OF_BAND_SIGNING_KEY_PIN_REQUIRED")
        if not isinstance(attestation_authority_pin, AttestationAuthorityPin):
            raise HsmKmsAttestationError("OUT_OF_BAND_ATTESTATION_AUTHORITY_PIN_REQUIRED")
        if attestation_authority_pin.authority_id != key_pin.attestation_authority_id:
            raise HsmKmsAttestationError("ATTESTATION_AUTHORITY_PIN_MISMATCH")
        if attestation_authority_pin.public_key == key_pin.public_key:
            raise HsmKmsAttestationError("SIGNING_AND_ATTESTATION_KEYS_MUST_BE_DISTINCT")
        if not isinstance(attestation_verifier, SigningKeyAttestationVerifier):
            raise HsmKmsAttestationError("ATTESTATION_VERIFIER_REQUIRED")
        if operation_lookup_contract_pin is not None:
            if not isinstance(operation_lookup_contract_pin, ProviderOperationLookupContractPin):
                raise HsmKmsProviderSignatureError("OUT_OF_BAND_OPERATION_LOOKUP_CONTRACT_PIN_REQUIRED")
            if (
                operation_lookup_contract_pin.provider_id != key_pin.provider_id
                or operation_lookup_contract_pin.provider_account_id != key_pin.provider_account_id
            ):
                raise HsmKmsProviderSignatureError("OPERATION_LOOKUP_CONTRACT_PROVIDER_PIN_MISMATCH")
            status_pin = operation_lookup_contract_pin.status_authority_pin
            if (
                status_pin.public_key in {key_pin.public_key, attestation_authority_pin.public_key}
                or status_pin.key_id == key_pin.key_id
                or status_pin.authority_id in {
                    key_pin.attestation_authority_id,
                    attestation_authority_pin.authority_id,
                }
            ):
                raise HsmKmsProviderSignatureError("STATUS_PROOF_AUTHORITY_MUST_BE_INDEPENDENT")
        if status_authority_pinset_journal is None:
            if status_authority_pinset_checkpoint_provider is not None:
                raise HsmKmsProviderSignatureError(
                    "STATUS_PINSET_CHECKPOINT_PROVIDER_WITHOUT_JOURNAL"
                )
        else:
            if not isinstance(status_authority_pinset_journal, StatusAuthorityPinSetJournal):
                raise HsmKmsProviderSignatureError("STATUS_AUTHORITY_PINSET_JOURNAL_REQUIRED")
            if not callable(status_authority_pinset_checkpoint_provider):
                raise HsmKmsProviderSignatureError(
                    "STATUS_AUTHORITY_PINSET_EXTERNAL_CHECKPOINT_PROVIDER_REQUIRED"
                )
            try:
                pinset = status_authority_pinset_journal.refresh(
                    status_authority_pinset_checkpoint_provider()
                )
            except Exception as exc:
                raise HsmKmsProviderSignatureError(
                    "STATUS_AUTHORITY_PINSET_CHECKPOINT_VALIDATION_FAILED"
                ) from exc
            if (
                operation_lookup_contract_pin is None
                or pinset.provider_id != key_pin.provider_id
                or pinset.provider_account_id != key_pin.provider_account_id
                or pinset.authority_id
                != operation_lookup_contract_pin.status_authority_pin.authority_id
            ):
                raise HsmKmsProviderSignatureError("STATUS_AUTHORITY_PINSET_CONTEXT_MISMATCH")
            update_signer_public_key = (
                status_authority_pinset_journal.trust_anchor.update_signer_public_key
            )
            if update_signer_public_key in {
                key_pin.public_key,
                attestation_authority_pin.public_key,
            }:
                raise HsmKmsProviderSignatureError(
                    "STATUS_PINSET_UPDATE_SIGNER_MUST_BE_INDEPENDENT"
                )
            independent_public_keys = {
                key_pin.public_key,
                attestation_authority_pin.public_key,
                update_signer_public_key,
            }
            if any(item.public_key in independent_public_keys for item in pinset.keys):
                raise HsmKmsProviderSignatureError(
                    "STATUS_AUTHORITY_PINSET_KEY_DOMAIN_COLLISION"
                )
        self._key_pin = key_pin
        self._authority_pin = attestation_authority_pin
        self._attestation_verifier = attestation_verifier
        self._operation_lookup_contract_pin = operation_lookup_contract_pin
        self._status_authority_pinset_journal = status_authority_pinset_journal
        self._status_authority_pinset_checkpoint_provider = (
            status_authority_pinset_checkpoint_provider
        )
        self._max_message_bytes = _integer(max_message_bytes, "max_message_bytes", 1)

    @property
    def operation_lookup_contract_pin(self) -> ProviderOperationLookupContractPin | None:
        return self._operation_lookup_contract_pin

    @property
    def status_authority_pinset_journal(self) -> StatusAuthorityPinSetJournal | None:
        return self._status_authority_pinset_journal

    @property
    def status_authority_pinset_checkpoint_provider(
        self,
    ) -> Callable[[], StatusAuthorityPinSetCheckpoint] | None:
        return self._status_authority_pinset_checkpoint_provider

    @property
    def provider_id(self) -> str:
        return self._key_pin.provider_id

    @property
    def provider_account_id(self) -> str:
        return self._key_pin.provider_account_id

    @property
    def key_version(self) -> str:
        """Immutable provider key version from the out-of-band pin."""
        return self._key_pin.key_version

    @property
    def key_id(self) -> str:
        """Public identifier for the immutable signing-key pin."""
        return self._key_pin.key_id

    @property
    def public_key(self) -> bytes:
        """Pinned Ed25519 public key; no private-key material is exposed."""
        return self._key_pin.public_key

    @property
    def key_epoch(self) -> int:
        """Monotonic key epoch from the out-of-band pin."""
        return self._key_pin.key_epoch

    def _validate_provider_metadata(self, metadata: ProviderKeyMetadata) -> None:
        if not isinstance(metadata, ProviderKeyMetadata):
            raise HsmKmsKeyPinError("PROVIDER_KEY_METADATA_INVALID")
        expected = {
            "provider_id": self._key_pin.provider_id,
            "provider_account_id": self._key_pin.provider_account_id,
            "key_id": self._key_pin.key_id,
            "key_version": self._key_pin.key_version,
            "algorithm": self._key_pin.algorithm,
            "key_epoch": self._key_pin.key_epoch,
            "protection_class": self._key_pin.protection_class,
        }
        for field, value in expected.items():
            if getattr(metadata, field) != value:
                raise HsmKmsKeyPinError(f"PROVIDER_KEY_METADATA_MISMATCH:{field}")
        if not isinstance(metadata.public_key, bytes):
            raise HsmKmsKeyPinError("PROVIDER_PUBLIC_KEY_INVALID")
        if metadata.public_key != self._key_pin.public_key:
            raise HsmKmsKeyPinError("PROVIDER_PUBLIC_KEY_PIN_MISMATCH")
        if hashlib.sha256(metadata.public_key).hexdigest() != self._key_pin.public_key_sha256:
            raise HsmKmsKeyPinError("PROVIDER_PUBLIC_KEY_FINGERPRINT_MISMATCH")

    def get_operation_status(
        self,
        message: bytes,
        *,
        operation_id: str,
        trusted_now_utc: str,
        request_nonce: str,
    ) -> VerifiedProviderOperationStatus:
        """Verify a nonce-bound status proof signed by an independent pinned status key.

        The normalized status object is untrusted input. No status transition is
        accepted until the canonical proof verifies, its request nonce matches,
        its validity window contains trusted_now_utc, and all fields bind to the
        pinned provider/account/key/contract and exact message bytes.
        """
        if not isinstance(message, bytes) or not message:
            raise HsmKmsSigningError("SIGNING_MESSAGE_MUST_BE_NONEMPTY_BYTES")
        if len(message) > self._max_message_bytes:
            raise HsmKmsSigningError("SIGNING_MESSAGE_EXCEEDS_LIMIT")
        op_id = _identity(operation_id, "operation_id")
        nonce = _digest(request_nonce, "request_nonce")
        now = _parse_utc(trusted_now_utc, "trusted_now_utc")
        contract = self._operation_lookup_contract_pin
        if contract is None:
            raise HsmKmsProviderOutcomeUnknown(
                "OUT_OF_BAND_OPERATION_LOOKUP_CONTRACT_PIN_REQUIRED"
            )
        status_pin = contract.status_authority_pin
        pinset_sequence = 0
        pinset_digest = ""
        lookup = getattr(self._provider, "get_operation_status", None)
        if not callable(lookup):
            raise HsmKmsProviderOutcomeUnknown("PROVIDER_OPERATION_LOOKUP_UNSUPPORTED")

        metadata = self._provider.get_key_metadata(self._key_ref)
        self._validate_provider_metadata(metadata)
        attestation = self._attestation_verifier.verify(
            metadata.attestation_envelope,
            authority_pin=self._authority_pin,
            key_pin=self._key_pin,
            trusted_now_utc=trusted_now_utc,
        )
        expected_attestation = {
            "authority_id": self._authority_pin.authority_id,
            "authority_public_key_sha256": self._authority_pin.public_key_sha256,
            "provider_id": self._key_pin.provider_id,
            "provider_account_id": self._key_pin.provider_account_id,
            "key_id": self._key_pin.key_id,
            "key_version": self._key_pin.key_version,
            "algorithm": self._key_pin.algorithm,
            "public_key_sha256": self._key_pin.public_key_sha256,
            "key_epoch": self._key_pin.key_epoch,
            "protection_class": self._key_pin.protection_class,
            "private_key_exportable": False,
            "key_usage": ("SIGN",),
            "verified": True,
        }
        for field, expected_value in expected_attestation.items():
            if getattr(attestation, field, None) != expected_value:
                raise HsmKmsAttestationError(
                    f"VERIFIED_ATTESTATION_RESULT_MISMATCH:{field}"
                )

        message_sha256 = hashlib.sha256(message).hexdigest()
        status = lookup(
            self._key_ref,
            operation_id=op_id,
            message_sha256=message_sha256,
            request_nonce=nonce,
        )
        if not isinstance(status, ProviderOperationStatus):
            raise HsmKmsProviderSignatureError("PROVIDER_OPERATION_STATUS_INVALID")
        if status.proof_envelope is None:
            raise HsmKmsProviderSignatureError("PROVIDER_STATUS_PROOF_REQUIRED")
        try:
            decoded = _decode_attestation_envelope(status.proof_envelope)
        except HsmKmsAttestationError as exc:
            raise HsmKmsProviderSignatureError(
                f"PROVIDER_STATUS_PROOF_ENVELOPE_INVALID:{exc}"
            ) from exc
        body = decoded["body"]
        if not isinstance(body, dict) or set(body) != _OPERATION_STATUS_PROOF_BODY_FIELDS:
            raise HsmKmsProviderSignatureError("STATUS_PROOF_BODY_FIELDS_INVALID")
        if body.get("format") != _OPERATION_STATUS_PROOF_FORMAT:
            raise HsmKmsProviderSignatureError("STATUS_PROOF_FORMAT_INVALID")
        _identity(body.get("proof_id"), "proof_id")
        if body.get("request_nonce") != nonce:
            raise HsmKmsProviderSignatureError("STATUS_PROOF_REQUEST_NONCE_MISMATCH")
        if body.get("status") not in {"SUCCEEDED", "PENDING", "FAILED", "NOT_FOUND"}:
            raise HsmKmsProviderSignatureError("STATUS_PROOF_STATUS_INVALID")
        if not isinstance(body.get("not_found_is_final"), bool):
            raise HsmKmsProviderSignatureError("STATUS_PROOF_NOT_FOUND_FINALITY_INVALID")
        if body.get("failure_code") is not None and (
            not isinstance(body.get("failure_code"), str)
            or not body.get("failure_code")
        ):
            raise HsmKmsProviderSignatureError("STATUS_PROOF_FAILURE_CODE_INVALID")
        body_message_digest = _digest(body.get("message_sha256"), "status_proof_message_sha256")
        if body_message_digest != message_sha256:
            raise HsmKmsProviderSignatureError("STATUS_PROOF_MESSAGE_BINDING_MISMATCH")

        if self._status_authority_pinset_journal is not None:
            try:
                pinset = self._status_authority_pinset_journal.refresh(
                    self._status_authority_pinset_checkpoint_provider()
                )
                lifecycle_key = pinset.authorize_key(
                    key_id=body.get("status_key_id"),
                    key_version=body.get("status_key_version"),
                    key_epoch=body.get("status_key_epoch"),
                    proof_issued_at_utc=body.get("issued_at_utc"),
                    trusted_now_utc=trusted_now_utc,
                )
            except (StatusLifecycleError, Exception) as exc:
                raise HsmKmsProviderSignatureError(
                    "STATUS_AUTHORITY_PINSET_KEY_OR_CHECKPOINT_REJECTED"
                ) from exc
            if lifecycle_key.public_key in {
                self._key_pin.public_key,
                self._authority_pin.public_key,
                self._status_authority_pinset_journal.trust_anchor.update_signer_public_key,
            }:
                raise HsmKmsProviderSignatureError(
                    "STATUS_AUTHORITY_PINSET_KEY_DOMAIN_COLLISION"
                )
            status_pin = ProviderOperationStatusAuthorityPin(
                provider_id=lifecycle_key.provider_id,
                provider_account_id=lifecycle_key.provider_account_id,
                authority_id=lifecycle_key.authority_id,
                key_id=lifecycle_key.key_id,
                key_version=lifecycle_key.key_version,
                key_epoch=lifecycle_key.key_epoch,
                algorithm=lifecycle_key.algorithm,
                public_key=lifecycle_key.public_key,
                max_validity_seconds=lifecycle_key.max_validity_seconds,
            )
            pinset_sequence = pinset.sequence
            pinset_digest = pinset.digest

        expected_body = {
            "authority_id": status_pin.authority_id,
            "status_key_id": status_pin.key_id,
            "status_key_version": status_pin.key_version,
            "status_key_epoch": status_pin.key_epoch,
            "provider_id": self._key_pin.provider_id,
            "provider_account_id": self._key_pin.provider_account_id,
            "lookup_contract_id": contract.contract_id,
            "operation_id": op_id,
            "key_id": self._key_pin.key_id,
            "key_version": self._key_pin.key_version,
            "key_epoch": self._key_pin.key_epoch,
            "message_sha256": message_sha256,
            "request_nonce": nonce,
        }
        for field, expected_value in expected_body.items():
            if body.get(field) != expected_value:
                raise HsmKmsProviderSignatureError(
                    f"STATUS_PROOF_BINDING_MISMATCH:{field}"
                )

        issued = _parse_utc(body.get("issued_at_utc"), "status_proof_issued_at_utc")
        expires = _parse_utc(body.get("expires_at_utc"), "status_proof_expires_at_utc")
        if not issued < expires:
            raise HsmKmsProviderSignatureError("STATUS_PROOF_TIME_WINDOW_INVALID")
        if (expires - issued).total_seconds() > status_pin.max_validity_seconds:
            raise HsmKmsProviderSignatureError("STATUS_PROOF_VALIDITY_EXCEEDS_POLICY")
        if now < issued or now >= expires:
            raise HsmKmsProviderSignatureError("STATUS_PROOF_NOT_CURRENT")

        signature_text = decoded["signature_base64"]
        if not isinstance(signature_text, str) or not _B64_RE.fullmatch(signature_text):
            raise HsmKmsProviderSignatureError("STATUS_PROOF_SIGNATURE_ENCODING_INVALID")
        try:
            proof_signature = base64.b64decode(signature_text, validate=True)
            if (
                len(proof_signature) != 64
                or base64.b64encode(proof_signature).decode("ascii") != signature_text
            ):
                raise ValueError("noncanonical status proof signature")
            Ed25519PublicKey.from_public_bytes(status_pin.public_key).verify(
                proof_signature,
                provider_operation_status_proof_signing_bytes(body),
            )
        except (InvalidSignature, ValueError) as exc:
            raise HsmKmsProviderSignatureError("STATUS_PROOF_SIGNATURE_INVALID") from exc

        result = status.result
        result_signature_digest = (
            hashlib.sha256(result.signature).hexdigest()
            if isinstance(result, ProviderSignature) and isinstance(result.signature, bytes)
            else None
        )
        if (
            status.operation_id != op_id
            or status.provider_id != self._key_pin.provider_id
            or status.provider_account_id != self._key_pin.provider_account_id
            or status.lookup_contract_id != contract.contract_id
            or status.key_id != self._key_pin.key_id
            or status.key_version != self._key_pin.key_version
            or status.key_epoch != self._key_pin.key_epoch
            or status.message_sha256 != message_sha256
            or status.status != body["status"]
            or status.failure_code != body["failure_code"]
            or status.not_found_is_final is not body["not_found_is_final"]
            or result_signature_digest != body["result_signature_sha256"]
        ):
            raise HsmKmsProviderSignatureError("PROVIDER_STATUS_OBJECT_PROOF_MISMATCH")

        if body["status"] == "NOT_FOUND":
            if result is not None or body["failure_code"] is not None:
                raise HsmKmsProviderSignatureError("PROVIDER_NOT_FOUND_STATUS_INVALID")
            if body["not_found_is_final"] and not contract.terminal_not_found:
                raise HsmKmsProviderSignatureError(
                    "PROVIDER_NOT_FOUND_FINALITY_NOT_AUTHORIZED_BY_PIN"
                )
        elif body["not_found_is_final"]:
            raise HsmKmsProviderSignatureError("PROVIDER_NOT_FOUND_FLAG_ON_NON_NOT_FOUND_STATUS")

        base = {
            "operation_id": op_id,
            "provider_id": self._key_pin.provider_id,
            "provider_account_id": self._key_pin.provider_account_id,
            "lookup_contract_id": contract.contract_id,
            "key_id": self._key_pin.key_id,
            "key_version": self._key_pin.key_version,
            "key_epoch": self._key_pin.key_epoch,
            "message_sha256": message_sha256,
            "proof_id": body["proof_id"],
            "proof_digest": provider_operation_status_proof_digest(body),
            "proof_body": _canonical(body),
            "proof_signature": proof_signature,
            "request_nonce": nonce,
            "proof_issued_at_utc": body["issued_at_utc"],
            "proof_expires_at_utc": body["expires_at_utc"],
            "status_authority_id": status_pin.authority_id,
            "status_key_id": status_pin.key_id,
            "status_key_version": status_pin.key_version,
            "status_key_epoch": status_pin.key_epoch,
            "status_pinset_sequence": pinset_sequence,
            "status_pinset_digest": pinset_digest,
            "verified_at_utc": trusted_now_utc,
        }
        if body["status"] == "PENDING":
            if result is not None or body["failure_code"] is not None:
                raise HsmKmsProviderSignatureError("PROVIDER_PENDING_STATUS_INVALID")
            return VerifiedProviderOperationStatus(**base, status="PENDING")
        if body["status"] == "FAILED":
            if result is not None or not isinstance(body["failure_code"], str) or not body["failure_code"]:
                raise HsmKmsProviderSignatureError("PROVIDER_FAILED_STATUS_INVALID")
            return VerifiedProviderOperationStatus(
                **base, status="FAILED", failure_code=body["failure_code"]
            )
        if body["status"] == "NOT_FOUND":
            return VerifiedProviderOperationStatus(
                **base, status="NOT_FOUND", not_found_is_final=body["not_found_is_final"]
            )
        if body["status"] != "SUCCEEDED" or body["failure_code"] is not None:
            raise HsmKmsProviderSignatureError("PROVIDER_OPERATION_STATUS_INVALID")
        if not isinstance(result, ProviderSignature):
            raise HsmKmsProviderSignatureError("PROVIDER_OPERATION_STATUS_RESULT_INVALID")

        expected_response = {
            "provider_id": self._key_pin.provider_id,
            "provider_account_id": self._key_pin.provider_account_id,
            "key_id": self._key_pin.key_id,
            "key_version": self._key_pin.key_version,
            "algorithm": self._key_pin.algorithm,
            "key_epoch": self._key_pin.key_epoch,
            "operation_id": op_id,
        }
        for field, expected_value in expected_response.items():
            if getattr(result, field) != expected_value:
                raise HsmKmsProviderSignatureError(
                    f"PROVIDER_SIGNATURE_RESPONSE_MISMATCH:{field}"
                )
        if not isinstance(result.signature, bytes) or len(result.signature) != 64:
            raise HsmKmsProviderSignatureError("PROVIDER_SIGNATURE_BYTES_INVALID")
        if result_signature_digest != body["result_signature_sha256"]:
            raise HsmKmsProviderSignatureError("STATUS_PROOF_RESULT_DIGEST_MISMATCH")
        try:
            Ed25519PublicKey.from_public_bytes(self._key_pin.public_key).verify(
                result.signature, message
            )
        except (InvalidSignature, ValueError) as exc:
            raise HsmKmsProviderSignatureError("PROVIDER_SIGNATURE_INVALID") from exc
        return VerifiedProviderOperationStatus(
            **base,
            status="SUCCEEDED",
            signature=VerifiedHsmKmsSignature(
                provider_id=self._key_pin.provider_id,
                provider_account_id=self._key_pin.provider_account_id,
                key_id=self._key_pin.key_id,
                key_version=self._key_pin.key_version,
                algorithm=self._key_pin.algorithm,
                key_epoch=self._key_pin.key_epoch,
                public_key_sha256=self._key_pin.public_key_sha256,
                operation_id=op_id,
                message_sha256=message_sha256,
                signature_sha256=result_signature_digest,
                signature=result.signature,
                attestation_id=attestation.attestation_id,
                attestation_digest=attestation.attestation_digest,
                attestation_authority_id=attestation.authority_id,
            ),
        )

    def sign(
        self,
        message: bytes,
        *,
        operation_id: str,
        trusted_now_utc: str,
    ) -> VerifiedHsmKmsSignature:
        """Sign exact bytes once. Unknown provider outcomes propagate without retry/fallback."""
        if not isinstance(message, bytes) or not message:
            raise HsmKmsSigningError("SIGNING_MESSAGE_MUST_BE_NONEMPTY_BYTES")
        if len(message) > self._max_message_bytes:
            raise HsmKmsSigningError("SIGNING_MESSAGE_EXCEEDS_LIMIT")
        op_id = _identity(operation_id, "operation_id")
        _parse_utc(trusted_now_utc, "trusted_now_utc")

        metadata = self._provider.get_key_metadata(self._key_ref)
        self._validate_provider_metadata(metadata)
        attestation = self._attestation_verifier.verify(
            metadata.attestation_envelope,
            authority_pin=self._authority_pin,
            key_pin=self._key_pin,
            trusted_now_utc=trusted_now_utc,
        )
        expected_attestation = {
            "authority_id": self._authority_pin.authority_id,
            "authority_public_key_sha256": self._authority_pin.public_key_sha256,
            "provider_id": self._key_pin.provider_id,
            "provider_account_id": self._key_pin.provider_account_id,
            "key_id": self._key_pin.key_id,
            "key_version": self._key_pin.key_version,
            "algorithm": self._key_pin.algorithm,
            "public_key_sha256": self._key_pin.public_key_sha256,
            "key_epoch": self._key_pin.key_epoch,
            "protection_class": self._key_pin.protection_class,
            "private_key_exportable": False,
            "key_usage": ("SIGN",),
            "verified": True,
        }
        for field, expected_value in expected_attestation.items():
            if getattr(attestation, field, None) != expected_value:
                raise HsmKmsAttestationError(
                    f"VERIFIED_ATTESTATION_RESULT_MISMATCH:{field}"
                )

        provider_result = self._provider.sign(
            self._key_ref, message, operation_id=op_id
        )
        if not isinstance(provider_result, ProviderSignature):
            raise HsmKmsProviderSignatureError("PROVIDER_SIGNATURE_RESPONSE_INVALID")
        expected_response = {
            "provider_id": self._key_pin.provider_id,
            "provider_account_id": self._key_pin.provider_account_id,
            "key_id": self._key_pin.key_id,
            "key_version": self._key_pin.key_version,
            "algorithm": self._key_pin.algorithm,
            "key_epoch": self._key_pin.key_epoch,
            "operation_id": op_id,
        }
        for field, expected_value in expected_response.items():
            if getattr(provider_result, field) != expected_value:
                raise HsmKmsProviderSignatureError(
                    f"PROVIDER_SIGNATURE_RESPONSE_MISMATCH:{field}"
                )
        if not isinstance(provider_result.signature, bytes) or len(provider_result.signature) != 64:
            raise HsmKmsProviderSignatureError("PROVIDER_SIGNATURE_BYTES_INVALID")
        try:
            Ed25519PublicKey.from_public_bytes(self._key_pin.public_key).verify(
                provider_result.signature, message
            )
        except (InvalidSignature, ValueError) as exc:
            raise HsmKmsProviderSignatureError("PROVIDER_SIGNATURE_INVALID") from exc

        return VerifiedHsmKmsSignature(
            provider_id=self._key_pin.provider_id,
            provider_account_id=self._key_pin.provider_account_id,
            key_id=self._key_pin.key_id,
            key_version=self._key_pin.key_version,
            algorithm=self._key_pin.algorithm,
            key_epoch=self._key_pin.key_epoch,
            public_key_sha256=self._key_pin.public_key_sha256,
            operation_id=op_id,
            message_sha256=hashlib.sha256(message).hexdigest(),
            signature_sha256=hashlib.sha256(provider_result.signature).hexdigest(),
            signature=provider_result.signature,
            attestation_id=attestation.attestation_id,
            attestation_digest=attestation.attestation_digest,
            attestation_authority_id=attestation.authority_id,
        )
