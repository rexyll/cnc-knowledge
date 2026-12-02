#!/usr/bin/env python3
"""Atomic runtime consumer for OTR-signed dual-service TrustPinBundle snapshots.

The adapter consumes only a single transactional registry snapshot. It does
not trust live service responses or host configuration to learn service keys.
The underlying SQLite registry remains LOCAL ONLY, not a production trust
failure domain.
"""
from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping

import rfc8785

from scripts.spare_parts_provider_grant_floor_witness_external_floor_authority import (
    RootOfRootsExternalFloorAuthorityCoordinator,
    RootOfRootsExternalFloorAuthorityTrustPin,
)
from scripts.spare_parts_provider_grant_floor_witness_external_trust_pin_bundle import (
    TrustPinBundleError,
    TrustPinBundleIntegrityError,
    TrustPinBundleUnavailable,
)
from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import (
    RootOfRootsTrustPin,
)


_RUNTIME_SNAPSHOT_DOMAIN = b"cnc-trust-pin-bundle-runtime-snapshot-v1\x00"
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_UTC_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")
_ROOT_ROLE = "ROOT_OF_ROOTS"
_AUTHORITY_ROLE = "EXTERNAL_FLOOR_AUTHORITY"
_SERVICE_ROLES = frozenset({_ROOT_ROLE, _AUTHORITY_ROLE})
_SERVICE_PIN_FIELDS = frozenset({
    "service_role", "service_id", "cluster_id", "service_epoch",
    "key_id", "trust_revision", "public_key_base64", "public_key_sha256",
})


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise TrustPinBundleIntegrityError(f"{field} has invalid identity syntax")
    return value


def _integer(value: Any, field: str, minimum: int = 1) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise TrustPinBundleIntegrityError(f"{field} must be an integer >= {minimum}")
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _DIGEST_RE.fullmatch(value):
        raise TrustPinBundleIntegrityError(f"{field} must be lowercase SHA-256 hex")
    return value


def _parse_utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not _UTC_RE.fullmatch(value):
        raise TrustPinBundleIntegrityError(f"{field} must use canonical UTC seconds with Z suffix")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise TrustPinBundleIntegrityError(f"{field} is not a valid UTC timestamp") from exc


def _decode_service_key(pin: Mapping[str, Any], expected_role: str) -> tuple[bytes, str]:
    if not isinstance(pin, Mapping) or set(pin) != _SERVICE_PIN_FIELDS:
        raise TrustPinBundleIntegrityError("runtime service pin fields mismatch")
    if pin["service_role"] != expected_role:
        raise TrustPinBundleIntegrityError("runtime service pin role mismatch")
    encoded = pin["public_key_base64"]
    if not isinstance(encoded, str):
        raise TrustPinBundleIntegrityError("runtime service public key must be base64 text")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc:
        raise TrustPinBundleIntegrityError("runtime service public key base64 is invalid") from exc
    if len(raw) != 32 or base64.b64encode(raw).decode("ascii") != encoded:
        raise TrustPinBundleIntegrityError("runtime service public key is not canonical 32-byte Ed25519 data")
    fingerprint = hashlib.sha256(raw).hexdigest()
    if _digest(pin["public_key_sha256"], "service public key fingerprint") != fingerprint:
        raise TrustPinBundleIntegrityError("runtime service public key fingerprint mismatch")
    return raw, fingerprint


def _snapshot_payload(
    *,
    root_pin: RootOfRootsTrustPin,
    authority_pin: RootOfRootsExternalFloorAuthorityTrustPin,
    bundle_sequence: int,
    bundle_digest: str,
    root_set_revision: int,
    root_set_digest: str,
    system_id: str,
    environment: str,
    issued_at_utc: str,
    not_before_utc: str,
    expires_at_utc: str,
    trusted_now_utc: str,
) -> dict[str, Any]:
    return {
        "format": "cnc-trust-pin-bundle-runtime-snapshot-v1",
        "bundle_sequence": bundle_sequence,
        "bundle_digest": bundle_digest,
        "root_set_revision": root_set_revision,
        "root_set_digest": root_set_digest,
        "scope": {"system_id": system_id, "environment": environment},
        "issued_at_utc": issued_at_utc,
        "not_before_utc": not_before_utc,
        "expires_at_utc": expires_at_utc,
        "trusted_now_utc": trusted_now_utc,
        "root_of_roots_pin": {
            "service_id": root_pin.service_id,
            "service_epoch": root_pin.service_epoch,
            "cluster_id": root_pin.cluster_id,
            "key_id": root_pin.key_id,
            "trust_revision": root_pin.trust_revision,
            "public_key_sha256": hashlib.sha256(root_pin.public_key).hexdigest(),
        },
        "external_floor_authority_pin": {
            "authority_id": authority_pin.authority_id,
            "authority_epoch": authority_pin.authority_epoch,
            "cluster_id": authority_pin.cluster_id,
            "key_id": authority_pin.key_id,
            "trust_revision": authority_pin.trust_revision,
            "public_key_sha256": hashlib.sha256(authority_pin.public_key).hexdigest(),
        },
    }


@dataclass(frozen=True)
class RuntimeTrustPinSnapshot:
    """Immutable typed pair tied to one verified TrustPinBundle and validity window."""

    root_of_roots_pin: RootOfRootsTrustPin
    external_floor_authority_pin: RootOfRootsExternalFloorAuthorityTrustPin
    bundle_sequence: int
    bundle_digest: str
    root_set_revision: int
    root_set_digest: str
    system_id: str
    environment: str
    issued_at_utc: str
    not_before_utc: str
    expires_at_utc: str
    trusted_now_utc: str
    snapshot_digest: str

    def __post_init__(self) -> None:
        if not isinstance(self.root_of_roots_pin, RootOfRootsTrustPin):
            raise TrustPinBundleIntegrityError("runtime snapshot Root-of-Roots pin has the wrong type")
        if not isinstance(
            self.external_floor_authority_pin, RootOfRootsExternalFloorAuthorityTrustPin
        ):
            raise TrustPinBundleIntegrityError("runtime snapshot External Floor Authority pin has the wrong type")
        _integer(self.bundle_sequence, "bundle_sequence")
        _digest(self.bundle_digest, "bundle_digest")
        _integer(self.root_set_revision, "root_set_revision")
        _digest(self.root_set_digest, "root_set_digest")
        _identity(self.system_id, "scope.system_id")
        _identity(self.environment, "scope.environment")
        issued = _parse_utc(self.issued_at_utc, "issued_at_utc")
        not_before = _parse_utc(self.not_before_utc, "not_before_utc")
        expires = _parse_utc(self.expires_at_utc, "expires_at_utc")
        trusted_now = _parse_utc(self.trusted_now_utc, "trusted_now_utc")
        if not (issued <= not_before < expires):
            raise TrustPinBundleIntegrityError("runtime snapshot validity interval is inconsistent")
        if not (not_before <= trusted_now < expires):
            raise TrustPinBundleIntegrityError("runtime snapshot was not loaded during its validity interval")
        if self.root_of_roots_pin.service_id == self.external_floor_authority_pin.authority_id:
            raise TrustPinBundleIntegrityError("runtime snapshot service IDs must be distinct")
        if self.root_of_roots_pin.public_key == self.external_floor_authority_pin.public_key:
            raise TrustPinBundleIntegrityError("runtime snapshot service public keys must be distinct")
        payload = _snapshot_payload(
            root_pin=self.root_of_roots_pin,
            authority_pin=self.external_floor_authority_pin,
            bundle_sequence=self.bundle_sequence,
            bundle_digest=self.bundle_digest,
            root_set_revision=self.root_set_revision,
            root_set_digest=self.root_set_digest,
            system_id=self.system_id,
            environment=self.environment,
            issued_at_utc=self.issued_at_utc,
            not_before_utc=self.not_before_utc,
            expires_at_utc=self.expires_at_utc,
            trusted_now_utc=self.trusted_now_utc,
        )
        expected = hashlib.sha256(_RUNTIME_SNAPSHOT_DOMAIN + rfc8785.dumps(payload)).hexdigest()
        if _digest(self.snapshot_digest, "snapshot_digest") != expected:
            raise TrustPinBundleIntegrityError("runtime snapshot digest mismatch")

    def assert_usable(self, *, trusted_now_utc: str) -> None:
        """Recheck the immutable snapshot validity before a new top-level operation."""
        now = _parse_utc(trusted_now_utc, "trusted_now_utc")
        not_before = _parse_utc(self.not_before_utc, "not_before_utc")
        expires = _parse_utc(self.expires_at_utc, "expires_at_utc")
        if now < not_before:
            raise TrustPinBundleIntegrityError("runtime trust snapshot is not yet valid")
        if now >= expires:
            raise TrustPinBundleIntegrityError("runtime trust snapshot has expired")


@dataclass(frozen=True)
class TrustPinBundleRuntimeOperationContext:
    """Expiry-guarded facade for top-level Root/Authority coordination operations.

    The raw coordinator is intentionally private. Every public operation requires
    a fresh caller-supplied trusted UTC and checks this captured snapshot before
    dispatch. Once an operation starts, it retains this immutable pin pair for
    the duration of that one coordinator call.
    """

    snapshot: RuntimeTrustPinSnapshot
    _coordinator: RootOfRootsExternalFloorAuthorityCoordinator = field(
        repr=False, compare=False
    )

    def assert_usable(self, *, trusted_now_utc: str) -> None:
        self.snapshot.assert_usable(trusted_now_utc=trusted_now_utc)

    def advance_from_root_receipt(
        self,
        root_receipt: Mapping[str, Any],
        *,
        authority_request_id: str,
        authority_nonce: str,
        floor_read_nonce: str,
        authority_recovery_nonce: str,
        trusted_now_utc: str,
        minimum_floor=None,
    ):
        """Advance the external floor after an expiry check at operation start."""
        self.assert_usable(trusted_now_utc=trusted_now_utc)
        return self._coordinator.advance_from_root_receipt(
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
        trusted_now_utc: str,
        minimum_floor=None,
    ):
        """Recover a committed Root request only after the captured snapshot is usable."""
        self.assert_usable(trusted_now_utc=trusted_now_utc)
        return self._coordinator.recover_and_advance_from_root_request(
            witness_id=witness_id,
            namespace_id=namespace_id,
            namespace_generation=namespace_generation,
            root_request_id=root_request_id,
            root_request_digest=root_request_digest,
            root_recovery_nonce=root_recovery_nonce,
            authority_request_id=authority_request_id,
            authority_nonce=authority_nonce,
            floor_read_nonce=floor_read_nonce,
            authority_recovery_nonce=authority_recovery_nonce,
            minimum_floor=minimum_floor,
        )

    def catch_up_from_root_service(
        self,
        *,
        witness_id: str,
        namespace_id: str,
        namespace_generation: str,
        floor_read_nonce: str,
        trusted_now_utc: str,
        minimum_floor=None,
        authority_request_id_prefix: str = "root-floor-catchup",
        max_records: int = 256,
    ):
        """Catch up historical records only after the expiry guard succeeds."""
        self.assert_usable(trusted_now_utc=trusted_now_utc)
        return self._coordinator.catch_up_from_root_service(
            witness_id=witness_id,
            namespace_id=namespace_id,
            namespace_generation=namespace_generation,
            floor_read_nonce=floor_read_nonce,
            minimum_floor=minimum_floor,
            authority_request_id_prefix=authority_request_id_prefix,
            max_records=max_records,
        )


class TrustPinBundleRuntimeConsumer:
    """Convert a single atomic registry snapshot into a typed two-service runtime context."""

    def __init__(
        self,
        registry,
        *,
        expected_scope: Mapping[str, str],
    ) -> None:
        if not isinstance(expected_scope, Mapping) or set(expected_scope) != {"system_id", "environment"}:
            raise TrustPinBundleIntegrityError("runtime consumer expected_scope fields mismatch")
        self.registry = registry
        self.expected_scope = {
            "system_id": _identity(expected_scope["system_id"], "expected_scope.system_id"),
            "environment": _identity(expected_scope["environment"], "expected_scope.environment"),
        }

    def load_snapshot(self, *, trusted_now_utc: str) -> RuntimeTrustPinSnapshot:
        raw = self.registry.get_active_service_pin_snapshot(trusted_now_utc=trusted_now_utc)
        required = {
            "format", "event_sequence", "event_digest", "bundle_sequence", "bundle_digest",
            "root_set_revision", "root_set_digest", "scope", "issued_at_utc",
            "not_before_utc", "expires_at_utc", "trusted_now_utc", "service_pins",
        }
        if not isinstance(raw, Mapping) or set(raw) != required:
            raise TrustPinBundleIntegrityError("atomic runtime registry snapshot fields mismatch")
        if raw["format"] != "cnc-trust-pin-bundle-runtime-source-snapshot-v1":
            raise TrustPinBundleIntegrityError("unsupported atomic runtime registry snapshot format")
        _integer(raw["event_sequence"], "event_sequence")
        _digest(raw["event_digest"], "event_digest")
        scope = raw["scope"]
        if not isinstance(scope, Mapping) or dict(scope) != self.expected_scope:
            raise TrustPinBundleIntegrityError("runtime registry scope does not match consumer scope")
        if raw["trusted_now_utc"] != trusted_now_utc:
            raise TrustPinBundleIntegrityError("runtime registry snapshot trusted UTC differs from request")
        pins = raw["service_pins"]
        if not isinstance(pins, Mapping) or set(pins) != _SERVICE_ROLES:
            raise TrustPinBundleIntegrityError("runtime snapshot must contain both distinct service roles")

        root_raw = pins[_ROOT_ROLE]
        authority_raw = pins[_AUTHORITY_ROLE]
        root_key, root_fingerprint = _decode_service_key(root_raw, _ROOT_ROLE)
        authority_key, authority_fingerprint = _decode_service_key(authority_raw, _AUTHORITY_ROLE)
        root_id = _identity(root_raw["service_id"], "Root-of-Roots service_id")
        authority_id = _identity(authority_raw["service_id"], "External Floor Authority service_id")
        if root_id == authority_id:
            raise TrustPinBundleIntegrityError("runtime service IDs must be distinct")
        if root_fingerprint == authority_fingerprint:
            raise TrustPinBundleIntegrityError("runtime service public-key fingerprints must be distinct")

        root_pin = RootOfRootsTrustPin(
            service_id=root_id,
            service_epoch=_integer(root_raw["service_epoch"], "Root-of-Roots service_epoch"),
            cluster_id=_identity(root_raw["cluster_id"], "Root-of-Roots cluster_id"),
            key_id=_identity(root_raw["key_id"], "Root-of-Roots key_id"),
            trust_revision=_integer(root_raw["trust_revision"], "Root-of-Roots trust_revision"),
            public_key=root_key,
        )
        authority_pin = RootOfRootsExternalFloorAuthorityTrustPin(
            authority_id=authority_id,
            authority_epoch=_integer(authority_raw["service_epoch"], "External Floor Authority service_epoch"),
            cluster_id=_identity(authority_raw["cluster_id"], "External Floor Authority cluster_id"),
            key_id=_identity(authority_raw["key_id"], "External Floor Authority key_id"),
            trust_revision=_integer(authority_raw["trust_revision"], "External Floor Authority trust_revision"),
            public_key=authority_key,
        )
        payload = _snapshot_payload(
            root_pin=root_pin,
            authority_pin=authority_pin,
            bundle_sequence=_integer(raw["bundle_sequence"], "bundle_sequence"),
            bundle_digest=_digest(raw["bundle_digest"], "bundle_digest"),
            root_set_revision=_integer(raw["root_set_revision"], "root_set_revision"),
            root_set_digest=_digest(raw["root_set_digest"], "root_set_digest"),
            system_id=self.expected_scope["system_id"],
            environment=self.expected_scope["environment"],
            issued_at_utc=raw["issued_at_utc"],
            not_before_utc=raw["not_before_utc"],
            expires_at_utc=raw["expires_at_utc"],
            trusted_now_utc=trusted_now_utc,
        )
        snapshot_digest = hashlib.sha256(
            _RUNTIME_SNAPSHOT_DOMAIN + rfc8785.dumps(payload)
        ).hexdigest()
        return RuntimeTrustPinSnapshot(
            root_of_roots_pin=root_pin,
            external_floor_authority_pin=authority_pin,
            bundle_sequence=raw["bundle_sequence"],
            bundle_digest=raw["bundle_digest"],
            root_set_revision=raw["root_set_revision"],
            root_set_digest=raw["root_set_digest"],
            system_id=self.expected_scope["system_id"],
            environment=self.expected_scope["environment"],
            issued_at_utc=raw["issued_at_utc"],
            not_before_utc=raw["not_before_utc"],
            expires_at_utc=raw["expires_at_utc"],
            trusted_now_utc=trusted_now_utc,
            snapshot_digest=snapshot_digest,
        )

    def build_operation_context(
        self,
        root_service,
        authority,
        *,
        trusted_now_utc: str,
    ) -> TrustPinBundleRuntimeOperationContext:
        """Load exactly one snapshot and build a coordinator with that immutable typed pair.

        Call once for each new top-level operation. Do not cache the returned
        context across bundle rotation or expiry.
        """
        snapshot = self.load_snapshot(trusted_now_utc=trusted_now_utc)
        coordinator = RootOfRootsExternalFloorAuthorityCoordinator(
            root_service,
            authority,
            root_of_roots_pin=snapshot.root_of_roots_pin,
            authority_pin=snapshot.external_floor_authority_pin,
        )
        return TrustPinBundleRuntimeOperationContext(snapshot=snapshot, _coordinator=coordinator)


__all__ = [
    "RuntimeTrustPinSnapshot",
    "TrustPinBundleRuntimeConsumer",
    "TrustPinBundleRuntimeOperationContext",
]
