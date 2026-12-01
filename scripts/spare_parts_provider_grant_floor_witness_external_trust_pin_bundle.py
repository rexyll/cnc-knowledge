#!/usr/bin/env python3
"""Offline Trust Root and dual-service TrustPinBundle reference verifier.

The SQLite registry is LOCAL ONLY. OTR private keys are never accepted or
stored here; callers provision only public TrustRootPinSet material through an
independent bootstrap channel. This module is not a production PKI or a
physically independent anti-rollback trust service.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


_ZERO = "0" * 64
_SCHEMA_VERSION = 1
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_B64_RE = re.compile(r"[A-Za-z0-9+/]+={0,2}\Z")
_UTC_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")

_ROOT_SET_FORMAT = "cnc-offline-trust-root-pin-set-v1"
_BUNDLE_FORMAT = "cnc-dual-service-trust-pin-bundle-v1"
_TRANSITION_FORMAT = "cnc-offline-trust-root-set-transition-v1"

_ROOT_SET_DOMAIN = b"cnc-offline-trust-root-pin-set-v1\x00"
_BUNDLE_DOMAIN = b"cnc-dual-service-trust-pin-bundle-v1\x00"
_BUNDLE_EVENT_DOMAIN = b"cnc-trust-pin-bundle-registry-event-v1\x00"
_TRANSITION_DOMAIN = b"cnc-offline-trust-root-set-transition-v1\x00"
_TRANSITION_OLD_DOMAIN = b"cnc-offline-trust-root-transition-old-approval-v1\x00"
_TRANSITION_NEW_DOMAIN = b"cnc-offline-trust-root-transition-new-acceptance-v1\x00"

_SERVICE_ROLES = frozenset({"ROOT_OF_ROOTS", "EXTERNAL_FLOOR_AUTHORITY"})
_ROTATION_KINDS = frozenset({"BOOTSTRAP", "NORMAL_ROTATION", "EMERGENCY_REVOCATION"})
_SCOPE_FIELDS = frozenset({"system_id", "environment"})
_MEMBER_FIELDS = frozenset({"member_id", "public_key_base64"})
_SERVICE_PIN_FIELDS = frozenset({
    "service_role", "service_id", "cluster_id", "service_epoch",
    "key_id", "trust_revision", "public_key_base64", "public_key_sha256",
})
_REVOCATION_FIELDS = frozenset({
    "service_role", "service_id", "cluster_id", "service_epoch",
    "key_id", "public_key_sha256", "revoked_at_utc", "reason",
})
_BUNDLE_BODY_FIELDS = frozenset({
    "format", "bundle_sequence", "previous_bundle_digest", "root_set_revision",
    "scope", "issued_at_utc", "not_before_utc", "expires_at_utc",
    "rotation_kind", "change_reason", "audit_reference", "service_pins",
    "revocations",
})
_BUNDLE_FIELDS = _BUNDLE_BODY_FIELDS | {"signatures"}
_TRANSITION_BODY_FIELDS = frozenset({
    "format", "transition_sequence", "previous_transition_digest",
    "old_root_set_digest", "new_root_set", "reason", "issued_at_utc",
})
_TRANSITION_FIELDS = _TRANSITION_BODY_FIELDS | {"signatures_old", "signatures_new"}


class TrustPinBundleError(RuntimeError):
    """Base validation or registry error."""


class TrustPinBundleIntegrityError(TrustPinBundleError):
    """Malformed, unsigned, forked or tampered trust material."""


class TrustPinBundleConflict(TrustPinBundleError):
    """Sequence, digest or compare-and-swap conflict."""


class TrustPinBundleRollback(TrustPinBundleIntegrityError):
    """A stale, skipped or forked trust root/bundle was presented."""


class TrustPinBundleUnavailable(TrustPinBundleError):
    """The local reference registry could not establish an authoritative result."""


@dataclass(frozen=True)
class OTRMemberPin:
    member_id: str
    public_key: bytes

    def __post_init__(self) -> None:
        _identity(self.member_id, "member_id")
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise TrustPinBundleIntegrityError("OTR member requires 32 raw Ed25519 public-key bytes")

    def to_dict(self) -> dict[str, str]:
        return {
            "member_id": self.member_id,
            "public_key_base64": base64.b64encode(self.public_key).decode("ascii"),
        }


@dataclass(frozen=True)
class TrustRootPinSet:
    """Public OTR quorum material provisioned outside service databases."""

    authority_id: str
    root_set_revision: int
    cluster_id: str
    members: tuple[OTRMemberPin, ...]
    threshold: int

    def __post_init__(self) -> None:
        _identity(self.authority_id, "authority_id")
        _integer(self.root_set_revision, "root_set_revision", 1)
        _identity(self.cluster_id, "cluster_id")
        if not isinstance(self.members, tuple) or not self.members:
            raise TrustPinBundleIntegrityError("OTR member set must be a non-empty tuple")
        ids = [m.member_id for m in self.members]
        keys = [m.public_key for m in self.members]
        if len(ids) != len(set(ids)) or len(keys) != len(set(keys)):
            raise TrustPinBundleIntegrityError("OTR member IDs and public keys must be unique")
        if len(self.members) % 2 != 1:
            raise TrustPinBundleIntegrityError("OTR member set must contain an odd number of members")
        _integer(self.threshold, "threshold", 1)
        if self.threshold > len(self.members) or self.threshold <= len(self.members) // 2:
            raise TrustPinBundleIntegrityError("OTR threshold must be a strict majority")

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": _ROOT_SET_FORMAT,
            "authority_id": self.authority_id,
            "root_set_revision": self.root_set_revision,
            "cluster_id": self.cluster_id,
            "members": [m.to_dict() for m in sorted(self.members, key=lambda x: x.member_id)],
            "threshold": self.threshold,
        }

    @property
    def digest(self) -> str:
        return _domain_digest(_ROOT_SET_DOMAIN, self.to_dict())


@dataclass(frozen=True)
class VerifiedTrustPinBundle:
    bundle_sequence: int
    bundle_digest: str
    root_set_revision: int
    scope: Mapping[str, str]
    service_pins: Mapping[str, Mapping[str, Any]]
    rotation_kind: str
    revoked_service_keys: tuple[Mapping[str, Any], ...]
    bundle: Mapping[str, Any]


@dataclass(frozen=True)
class VerifiedRootSetTransition:
    transition_sequence: int
    transition_digest: str
    old_root_set: TrustRootPinSet
    new_root_set: TrustRootPinSet
    transition: Mapping[str, Any]


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise TrustPinBundleIntegrityError(f"{field} has invalid identity syntax")
    return value


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum or value > (1 << 63) - 1:
        raise TrustPinBundleIntegrityError(f"{field} must be a bounded integer")
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _DIGEST_RE.fullmatch(value):
        raise TrustPinBundleIntegrityError(f"{field} must be lowercase SHA-256 hex")
    return value


def _canonical(value: Any) -> bytes:
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise TrustPinBundleIntegrityError("value is not RFC 8785 canonicalizable JSON") from exc


def _domain_digest(domain: bytes, value: Any) -> str:
    return hashlib.sha256(domain + _canonical(value)).hexdigest()


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _decode_object(value: Mapping[str, Any] | bytes | str, field: str) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    try:
        raw = value.encode("utf-8") if isinstance(value, str) else value
        parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise TrustPinBundleIntegrityError(f"{field} is not strict JSON") from exc
    if not isinstance(parsed, dict):
        raise TrustPinBundleIntegrityError(f"{field} must be a JSON object")
    return parsed


def _decode_public_key(value: Any, field: str) -> bytes:
    if not isinstance(value, str) or not _B64_RE.fullmatch(value):
        raise TrustPinBundleIntegrityError(f"{field} must be base64 text")
    try:
        raw = base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as exc:
        raise TrustPinBundleIntegrityError(f"{field} is invalid base64") from exc
    if len(raw) != 32 or base64.b64encode(raw).decode("ascii") != value:
        raise TrustPinBundleIntegrityError(f"{field} must be canonical 32-byte Ed25519 public key")
    return raw


def _parse_utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not _UTC_RE.fullmatch(value):
        raise TrustPinBundleIntegrityError(f"{field} must use canonical RFC3339 UTC seconds with Z suffix")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise TrustPinBundleIntegrityError(f"{field} is not a valid UTC timestamp") from exc
    return parsed


def _trusted_now(value: Any) -> datetime:
    if not isinstance(value, str):
        raise TrustPinBundleIntegrityError("trusted_now_utc must be explicitly supplied as canonical UTC text")
    return _parse_utc(value, "trusted_now_utc")


def _normalize_root_set(value: TrustRootPinSet | Mapping[str, Any]) -> TrustRootPinSet:
    if isinstance(value, TrustRootPinSet):
        return value
    if not isinstance(value, Mapping) or set(value) != {
        "format", "authority_id", "root_set_revision", "cluster_id", "members", "threshold"
    }:
        raise TrustPinBundleIntegrityError("TrustRootPinSet fields mismatch")
    if value["format"] != _ROOT_SET_FORMAT or not isinstance(value["members"], list):
        raise TrustPinBundleIntegrityError("unsupported TrustRootPinSet format or members")
    members: list[OTRMemberPin] = []
    for entry in value["members"]:
        if not isinstance(entry, Mapping) or set(entry) != _MEMBER_FIELDS:
            raise TrustPinBundleIntegrityError("OTR member fields mismatch")
        members.append(OTRMemberPin(
            member_id=_identity(entry["member_id"], "member_id"),
            public_key=_decode_public_key(entry["public_key_base64"], "OTR member public key"),
        ))
    return TrustRootPinSet(
        authority_id=_identity(value["authority_id"], "authority_id"),
        root_set_revision=_integer(value["root_set_revision"], "root_set_revision", 1),
        cluster_id=_identity(value["cluster_id"], "cluster_id"),
        members=tuple(members),
        threshold=_integer(value["threshold"], "threshold", 1),
    )


def _normalize_scope(value: Any) -> dict[str, str]:
    if not isinstance(value, Mapping) or set(value) != _SCOPE_FIELDS:
        raise TrustPinBundleIntegrityError("TrustPinBundle scope fields mismatch")
    return {
        "system_id": _identity(value["system_id"], "scope.system_id"),
        "environment": _identity(value["environment"], "scope.environment"),
    }


def _normalize_service_pin(value: Any, expected_role: str) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != _SERVICE_PIN_FIELDS:
        raise TrustPinBundleIntegrityError("service pin fields mismatch")
    role = value["service_role"]
    if role != expected_role or role not in _SERVICE_ROLES:
        raise TrustPinBundleIntegrityError("service pin role mismatch")
    key = _decode_public_key(value["public_key_base64"], "service public key")
    fingerprint = hashlib.sha256(key).hexdigest()
    if _digest(value["public_key_sha256"], "public_key_sha256") != fingerprint:
        raise TrustPinBundleIntegrityError("service public key fingerprint mismatch")
    return {
        "service_role": role,
        "service_id": _identity(value["service_id"], "service_id"),
        "cluster_id": _identity(value["cluster_id"], "cluster_id"),
        "service_epoch": _integer(value["service_epoch"], "service_epoch", 1),
        "key_id": _identity(value["key_id"], "key_id"),
        "trust_revision": _integer(value["trust_revision"], "trust_revision", 1),
        "public_key_base64": base64.b64encode(key).decode("ascii"),
        "public_key_sha256": fingerprint,
    }


def _service_pin_identity(pin: Mapping[str, Any]) -> tuple[str, str, str, int, str, str]:
    return (
        str(pin["service_role"]), str(pin["service_id"]), str(pin["cluster_id"]),
        int(pin["service_epoch"]), str(pin["key_id"]), str(pin["public_key_sha256"]),
    )


def _normalize_revocation(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != _REVOCATION_FIELDS:
        raise TrustPinBundleIntegrityError("revocation fields mismatch")
    role = value["service_role"]
    if role not in _SERVICE_ROLES:
        raise TrustPinBundleIntegrityError("revocation service role is invalid")
    revoked_at = _parse_utc(value["revoked_at_utc"], "revoked_at_utc")
    reason = value["reason"]
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 512:
        raise TrustPinBundleIntegrityError("revocation reason must be non-empty and bounded")
    return {
        "service_role": role,
        "service_id": _identity(value["service_id"], "service_id"),
        "cluster_id": _identity(value["cluster_id"], "cluster_id"),
        "service_epoch": _integer(value["service_epoch"], "service_epoch", 1),
        "key_id": _identity(value["key_id"], "key_id"),
        "public_key_sha256": _digest(value["public_key_sha256"], "public_key_sha256"),
        "revoked_at_utc": revoked_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "reason": reason.strip(),
    }


def _normalize_bundle(value: Mapping[str, Any] | bytes | str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    bundle = _decode_object(value, "TrustPinBundle")
    if set(bundle) != _BUNDLE_FIELDS:
        raise TrustPinBundleIntegrityError("TrustPinBundle fields mismatch")
    if bundle["format"] != _BUNDLE_FORMAT:
        raise TrustPinBundleIntegrityError("unsupported TrustPinBundle format")
    body = {key: bundle[key] for key in _BUNDLE_BODY_FIELDS}
    _integer(body["bundle_sequence"], "bundle_sequence", 1)
    _digest(body["previous_bundle_digest"], "previous_bundle_digest")
    _integer(body["root_set_revision"], "root_set_revision", 1)
    body["scope"] = _normalize_scope(body["scope"])
    issued = _parse_utc(body["issued_at_utc"], "issued_at_utc")
    not_before = _parse_utc(body["not_before_utc"], "not_before_utc")
    expires = _parse_utc(body["expires_at_utc"], "expires_at_utc")
    if not (issued <= not_before < expires):
        raise TrustPinBundleIntegrityError("TrustPinBundle time interval is inconsistent")
    kind = body["rotation_kind"]
    if kind not in _ROTATION_KINDS:
        raise TrustPinBundleIntegrityError("unsupported TrustPinBundle rotation_kind")
    for field in ("change_reason", "audit_reference"):
        if not isinstance(body[field], str) or not body[field].strip() or len(body[field]) > 512:
            raise TrustPinBundleIntegrityError(f"{field} must be non-empty and bounded")
        body[field] = body[field].strip()
    service_pins = body["service_pins"]
    if not isinstance(service_pins, list) or len(service_pins) != 2:
        raise TrustPinBundleIntegrityError("TrustPinBundle must contain exactly two service pins")
    if any(not isinstance(pin, Mapping) for pin in service_pins):
        raise TrustPinBundleIntegrityError("each service pin must be an object")
    normalized_pins = []
    for expected_role in sorted(_SERVICE_ROLES):
        matches = [pin for pin in service_pins if pin.get("service_role") == expected_role]
        if len(matches) != 1:
            raise TrustPinBundleIntegrityError("TrustPinBundle must contain each service role exactly once")
        normalized_pins.append(_normalize_service_pin(matches[0], expected_role))
    if {pin["service_role"] for pin in normalized_pins} != _SERVICE_ROLES:
        raise TrustPinBundleIntegrityError("TrustPinBundle must contain both distinct service roles")
    service_ids = [pin["service_id"] for pin in normalized_pins]
    public_key_fingerprints = [pin["public_key_sha256"] for pin in normalized_pins]
    if len(service_ids) != len(set(service_ids)):
        raise TrustPinBundleIntegrityError("Root-of-Roots and External Floor Authority service IDs must be distinct")
    if len(public_key_fingerprints) != len(set(public_key_fingerprints)):
        raise TrustPinBundleIntegrityError("Root-of-Roots and External Floor Authority signing keys must be distinct")
    body["service_pins"] = normalized_pins
    if not isinstance(body["revocations"], list):
        raise TrustPinBundleIntegrityError("revocations must be an array")
    revocations = [_normalize_revocation(v) for v in body["revocations"]]
    if any(_parse_utc(item["revoked_at_utc"], "revoked_at_utc") > issued for item in revocations):
        raise TrustPinBundleIntegrityError("revocation effective time cannot be later than bundle issue time")
    revocation_keys = [
        (r["service_role"], r["service_id"], r["cluster_id"], r["service_epoch"], r["key_id"], r["public_key_sha256"])
        for r in revocations
    ]
    if len(revocation_keys) != len(set(revocation_keys)):
        raise TrustPinBundleIntegrityError("duplicate service revocation")
    if kind == "BOOTSTRAP" and (
        body["bundle_sequence"] != 1
        or body["previous_bundle_digest"] != _ZERO
        or body["revocations"]
    ):
        raise TrustPinBundleIntegrityError(
            "BOOTSTRAP must be sequence 1 with zero previous digest and no revocations"
        )
    if kind == "NORMAL_ROTATION" and revocations:
        raise TrustPinBundleIntegrityError("NORMAL_ROTATION cannot carry emergency revocations")
    if kind == "EMERGENCY_REVOCATION" and not revocations:
        raise TrustPinBundleIntegrityError("EMERGENCY_REVOCATION requires at least one revocation")
    body["revocations"] = revocations
    signatures = bundle["signatures"]
    if not isinstance(signatures, list):
        raise TrustPinBundleIntegrityError("OTR signatures must be an array")
    return body, [dict(s) if isinstance(s, Mapping) else s for s in signatures]


def _signature_input(domain: bytes, body: Mapping[str, Any]) -> bytes:
    return domain + _canonical(dict(body))


def _verify_threshold_signatures(
    signatures: Any,
    root_set: TrustRootPinSet,
    message: bytes,
    *,
    field: str,
) -> tuple[str, ...]:
    if not isinstance(signatures, list) or not signatures:
        raise TrustPinBundleIntegrityError(f"{field} must be a non-empty signature array")
    members = {member.member_id: member for member in root_set.members}
    seen: set[str] = set()
    accepted: list[str] = []
    for entry in signatures:
        if not isinstance(entry, Mapping) or set(entry) != {"member_id", "signature_base64"}:
            raise TrustPinBundleIntegrityError(f"{field} entry fields mismatch")
        member_id = _identity(entry["member_id"], f"{field}.member_id")
        if member_id in seen:
            raise TrustPinBundleIntegrityError(f"{field} contains duplicate signer")
        seen.add(member_id)
        member = members.get(member_id)
        if member is None:
            raise TrustPinBundleIntegrityError(f"{field} contains unknown OTR member")
        encoded = entry["signature_base64"]
        if not isinstance(encoded, str) or not _B64_RE.fullmatch(encoded):
            raise TrustPinBundleIntegrityError(f"{field} signature must be base64 text")
        try:
            signature = base64.b64decode(encoded, validate=True)
            if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != encoded:
                raise ValueError("noncanonical signature")
            Ed25519PublicKey.from_public_bytes(member.public_key).verify(signature, message)
        except (InvalidSignature, ValueError) as exc:
            raise TrustPinBundleIntegrityError(f"{field} contains an invalid signature") from exc
        accepted.append(member_id)
    if len(accepted) < root_set.threshold:
        raise TrustPinBundleIntegrityError(f"{field} does not meet OTR signature threshold")
    return tuple(sorted(accepted))


def trust_pin_bundle_digest(value: Mapping[str, Any] | bytes | str) -> str:
    body, _ = _normalize_bundle(value)
    return _domain_digest(_BUNDLE_DOMAIN, body)


def verify_trust_pin_bundle(
    value: Mapping[str, Any] | bytes | str,
    root_set: TrustRootPinSet | Mapping[str, Any],
    *,
    trusted_now_utc: str | None,
    expected_scope: Mapping[str, Any],
    max_validity_seconds: int = 7_776_000,
    enforce_time: bool = True,
) -> VerifiedTrustPinBundle:
    """Verify an OTR-threshold-approved bundle against an independently pinned root set."""
    pin_set = _normalize_root_set(root_set)
    body, signatures = _normalize_bundle(value)
    if body["root_set_revision"] != pin_set.root_set_revision:
        raise TrustPinBundleIntegrityError("TrustPinBundle root-set revision mismatch")
    expected = _normalize_scope(expected_scope)
    if body["scope"] != expected:
        raise TrustPinBundleIntegrityError("TrustPinBundle scope mismatch")
    validity = _integer(max_validity_seconds, "max_validity_seconds", 1)
    issued = _parse_utc(body["issued_at_utc"], "issued_at_utc")
    not_before = _parse_utc(body["not_before_utc"], "not_before_utc")
    expires = _parse_utc(body["expires_at_utc"], "expires_at_utc")
    if (expires - not_before).total_seconds() > validity:
        raise TrustPinBundleIntegrityError("TrustPinBundle validity exceeds configured maximum")
    if enforce_time:
        now = _trusted_now(trusted_now_utc)
        if now < not_before:
            raise TrustPinBundleIntegrityError("TrustPinBundle is not yet valid")
        if now >= expires:
            raise TrustPinBundleIntegrityError("TrustPinBundle has expired for new installation")
    elif trusted_now_utc is not None:
        _trusted_now(trusted_now_utc)
    digest = _domain_digest(_BUNDLE_DOMAIN, body)
    _verify_threshold_signatures(
        signatures, pin_set, _signature_input(_BUNDLE_DOMAIN, body), field="TrustPinBundle signatures"
    )
    return VerifiedTrustPinBundle(
        bundle_sequence=body["bundle_sequence"],
        bundle_digest=digest,
        root_set_revision=body["root_set_revision"],
        scope=body["scope"],
        service_pins={p["service_role"]: p for p in body["service_pins"]},
        rotation_kind=body["rotation_kind"],
        revoked_service_keys=tuple(body["revocations"]),
        bundle={**body, "signatures": signatures},
    )


def _normalize_root_set_transition(value: Mapping[str, Any] | bytes | str) -> tuple[dict[str, Any], Any, Any]:
    transition = _decode_object(value, "RootSetTransition")
    if set(transition) != _TRANSITION_FIELDS:
        raise TrustPinBundleIntegrityError("RootSetTransition fields mismatch")
    if transition["format"] != _TRANSITION_FORMAT:
        raise TrustPinBundleIntegrityError("unsupported RootSetTransition format")
    body = {key: transition[key] for key in _TRANSITION_BODY_FIELDS}
    _integer(body["transition_sequence"], "transition_sequence", 1)
    _digest(body["previous_transition_digest"], "previous_transition_digest")
    _digest(body["old_root_set_digest"], "old_root_set_digest")
    if not isinstance(body["reason"], str) or not body["reason"].strip() or len(body["reason"]) > 512:
        raise TrustPinBundleIntegrityError("RootSetTransition reason must be non-empty and bounded")
    body["reason"] = body["reason"].strip()
    _parse_utc(body["issued_at_utc"], "issued_at_utc")
    new_root = _normalize_root_set(body["new_root_set"])
    body["new_root_set"] = new_root.to_dict()
    return body, transition["signatures_old"], transition["signatures_new"]


def root_set_transition_digest(value: Mapping[str, Any] | bytes | str) -> str:
    body, _, _ = _normalize_root_set_transition(value)
    return _domain_digest(_TRANSITION_DOMAIN, body)


def verify_root_set_transition(
    value: Mapping[str, Any] | bytes | str,
    old_root_set: TrustRootPinSet | Mapping[str, Any],
    *,
    trusted_now_utc: str | None,
    enforce_time: bool = True,
) -> VerifiedRootSetTransition:
    old_root = _normalize_root_set(old_root_set)
    body, signatures_old, signatures_new = _normalize_root_set_transition(value)
    new_root = _normalize_root_set(body["new_root_set"])
    if enforce_time:
        now = _trusted_now(trusted_now_utc)
        if _parse_utc(body["issued_at_utc"], "issued_at_utc") > now:
            raise TrustPinBundleIntegrityError("RootSetTransition is issued in the future")
    elif trusted_now_utc is not None:
        _trusted_now(trusted_now_utc)
    if body["old_root_set_digest"] != old_root.digest:
        raise TrustPinBundleRollback("RootSetTransition old root-set digest mismatch")
    if new_root.authority_id != old_root.authority_id or new_root.cluster_id != old_root.cluster_id:
        raise TrustPinBundleIntegrityError("RootSetTransition cannot silently change OTR authority identity")
    if new_root.root_set_revision != old_root.root_set_revision + 1:
        raise TrustPinBundleRollback("RootSetTransition revision must advance exactly one")
    if new_root.threshold < old_root.threshold:
        raise TrustPinBundleRollback("RootSetTransition cannot lower the OTR signature threshold")
    if new_root.digest == old_root.digest:
        raise TrustPinBundleIntegrityError("RootSetTransition must change the OTR root set")
    message_old = _signature_input(_TRANSITION_OLD_DOMAIN, body)
    message_new = _signature_input(_TRANSITION_NEW_DOMAIN, body)
    _verify_threshold_signatures(signatures_old, old_root, message_old, field="old root signatures")
    _verify_threshold_signatures(signatures_new, new_root, message_new, field="new root signatures")
    return VerifiedRootSetTransition(
        transition_sequence=body["transition_sequence"],
        transition_digest=_domain_digest(_TRANSITION_DOMAIN, body),
        old_root_set=old_root,
        new_root_set=new_root,
        transition={**body, "signatures_old": signatures_old, "signatures_new": signatures_new},
    )


def _event_digest(event_type: str, value: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        _BUNDLE_EVENT_DOMAIN + _canonical({"event_type": event_type, "value": dict(value)})
    ).hexdigest()


def _revocation_tuple(value: Mapping[str, Any]) -> tuple[str, str, str, int, str, str]:
    return (
        str(value["service_role"]), str(value["service_id"]), str(value["cluster_id"]),
        int(value["service_epoch"]), str(value["key_id"]), str(value["public_key_sha256"]),
    )


class SQLiteTrustPinBundleRegistry:
    """Append-only local SQLite registry; it stores public pins and signed bundles only."""

    local_only = True

    def __init__(
        self,
        database: str | Path,
        *,
        bootstrap_root_set: TrustRootPinSet | Mapping[str, Any],
        expected_scope: Mapping[str, Any],
        timeout: float = 15.0,
        max_bundle_validity_seconds: int = 7_776_000,
    ) -> None:
        import math
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or not 0 < timeout <= 300:
            raise TrustPinBundleError("SQLITE_TIMEOUT_INVALID")
        raw = str(database)
        if not raw or raw == ":memory:" or raw.startswith("file:"):
            raise TrustPinBundleError("PERSISTENT_DATABASE_REQUIRED")
        self.bootstrap_root_set = _normalize_root_set(bootstrap_root_set)
        self.expected_scope = _normalize_scope(expected_scope)
        self.timeout = float(timeout)
        self.max_bundle_validity_seconds = _integer(max_bundle_validity_seconds, "max_bundle_validity_seconds", 1)
        try:
            self.database = str(Path(raw).expanduser().resolve())
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise TrustPinBundleUnavailable("TRUST_PIN_DATABASE_PATH_UNAVAILABLE") from exc
        self._initialize_database()

    def _bootstrap_config(self) -> tuple[str, str]:
        return (
            _canonical(self.bootstrap_root_set.to_dict()).decode("utf-8"),
            _canonical(self.expected_scope).decode("utf-8"),
        )

    def _assert_configuration(self, db: sqlite3.Connection) -> None:
        row = db.execute("SELECT * FROM otr_registry_config WHERE singleton=1").fetchone()
        root_json, scope_json = self._bootstrap_config()
        if (
            row is None
            or bytes(row["bootstrap_root_set_json"]).decode("utf-8") != root_json
            or bytes(row["expected_scope_json"]).decode("utf-8") != scope_json
            or int(row["schema_version"]) != _SCHEMA_VERSION
        ):
            raise TrustPinBundleIntegrityError("TRUST_PIN_BOOTSTRAP_ROOT_OR_SCOPE_MISMATCH")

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
            raise TrustPinBundleUnavailable("TRUST_PIN_SQLITE_UNAVAILABLE") from exc

    def _initialize_database(self) -> None:
        schema = """
        CREATE TABLE IF NOT EXISTS otr_registry_config(
            singleton INTEGER PRIMARY KEY CHECK(singleton=1),
            bootstrap_root_set_json BLOB NOT NULL,
            expected_scope_json BLOB NOT NULL,
            schema_version INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS otr_registry_events(
            event_sequence INTEGER PRIMARY KEY CHECK(event_sequence>=1),
            event_type TEXT NOT NULL CHECK(event_type IN ('BUNDLE','ROOT_SET_TRANSITION')),
            event_digest TEXT NOT NULL UNIQUE,
            event_json BLOB NOT NULL
        );
        """
        db = self._connect()
        try:
            mode = str(db.execute("PRAGMA journal_mode=WAL").fetchone()[0]).lower()
            if mode != "wal":
                raise TrustPinBundleUnavailable("TRUST_PIN_SQLITE_WAL_REQUIRED")
            db.execute("BEGIN IMMEDIATE")
            for statement in schema.split(";"):
                if statement.strip():
                    db.execute(statement)
            db.execute("""CREATE TRIGGER IF NOT EXISTS otr_config_no_update
                BEFORE UPDATE ON otr_registry_config BEGIN
                    SELECT RAISE(ABORT, 'OTR_CONFIG_IMMUTABLE');
                END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS otr_config_no_delete
                BEFORE DELETE ON otr_registry_config BEGIN
                    SELECT RAISE(ABORT, 'OTR_CONFIG_IMMUTABLE');
                END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS otr_events_no_update
                BEFORE UPDATE ON otr_registry_events BEGIN
                    SELECT RAISE(ABORT, 'OTR_EVENTS_APPEND_ONLY');
                END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS otr_events_no_delete
                BEFORE DELETE ON otr_registry_events BEGIN
                    SELECT RAISE(ABORT, 'OTR_EVENTS_APPEND_ONLY');
                END""")
            row = db.execute("SELECT * FROM otr_registry_config WHERE singleton=1").fetchone()
            root_json, scope_json = self._bootstrap_config()
            if row is None:
                existing_events = db.execute(
                    "SELECT 1 FROM otr_registry_events LIMIT 1"
                ).fetchone()
                if existing_events is not None:
                    raise TrustPinBundleIntegrityError("TRUST_PIN_BOOTSTRAP_CONFIG_MISSING_WITH_HISTORY")
                db.execute(
                    """INSERT INTO otr_registry_config
                    (singleton,bootstrap_root_set_json,expected_scope_json,schema_version)
                    VALUES(1,?,?,?)""",
                    (root_json.encode("utf-8"), scope_json.encode("utf-8"), _SCHEMA_VERSION),
                )
            elif (
                bytes(row["bootstrap_root_set_json"]).decode("utf-8") != root_json
                or bytes(row["expected_scope_json"]).decode("utf-8") != scope_json
                or int(row["schema_version"]) != _SCHEMA_VERSION
            ):
                raise TrustPinBundleIntegrityError("TRUST_PIN_BOOTSTRAP_ROOT_OR_SCOPE_MISMATCH")
            db.execute("COMMIT")
            try:
                os.chmod(self.database, 0o600)
            except OSError as exc:
                raise TrustPinBundleUnavailable("TRUST_PIN_DATABASE_PERMISSION_HARDENING_FAILED") from exc
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise TrustPinBundleUnavailable("TRUST_PIN_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def _replay(self, db: sqlite3.Connection) -> dict[str, Any]:
        rows = db.execute(
            "SELECT * FROM otr_registry_events ORDER BY event_sequence"
        ).fetchall()
        root_set = self.bootstrap_root_set
        bundle: VerifiedTrustPinBundle | None = None
        bundle_sequence = 0
        bundle_digest = _ZERO
        transition_sequence = 0
        transition_digest = _ZERO
        event_sequence = 0
        event_digest = _ZERO
        revoked: set[tuple[str, str, str, int, str, str]] = set()
        retired: set[tuple[str, str, str, int, str, str]] = set()

        for row in rows:
            event_sequence += 1
            if int(row["event_sequence"]) != event_sequence:
                raise TrustPinBundleIntegrityError("TRUST_PIN_EVENT_SEQUENCE_GAP")
            event_type = str(row["event_type"])
            value = _decode_object(bytes(row["event_json"]), "persisted OTR event")
            digest = _event_digest(event_type, value)
            if str(row["event_digest"]) != digest:
                raise TrustPinBundleIntegrityError("TRUST_PIN_EVENT_DIGEST_MISMATCH")

            if event_type == "ROOT_SET_TRANSITION":
                verified_transition = verify_root_set_transition(value, root_set, trusted_now_utc=None, enforce_time=False)
                transition = verified_transition.transition
                if (
                    verified_transition.transition_sequence != transition_sequence + 1
                    or transition["previous_transition_digest"] != transition_digest
                ):
                    raise TrustPinBundleRollback("ROOT_SET_TRANSITION_SEQUENCE_OR_PREDECESSOR_MISMATCH")
                root_set = verified_transition.new_root_set
                transition_sequence = verified_transition.transition_sequence
                transition_digest = verified_transition.transition_digest
            elif event_type == "BUNDLE":
                verified_bundle = verify_trust_pin_bundle(
                    value,
                    root_set,
                    trusted_now_utc=None,
                    expected_scope=self.expected_scope,
                    max_validity_seconds=self.max_bundle_validity_seconds,
                    enforce_time=False,
                )
                if (
                    verified_bundle.bundle_sequence != bundle_sequence + 1
                    or value["previous_bundle_digest"] != bundle_digest
                ):
                    raise TrustPinBundleRollback("TRUST_PIN_BUNDLE_SEQUENCE_OR_PREDECESSOR_MISMATCH")
                new_pins = verified_bundle.service_pins
                if bundle is None:
                    if verified_bundle.rotation_kind != "BOOTSTRAP":
                        raise TrustPinBundleIntegrityError("first TrustPinBundle must be BOOTSTRAP")
                else:
                    if verified_bundle.rotation_kind == "BOOTSTRAP":
                        raise TrustPinBundleIntegrityError("BOOTSTRAP cannot follow an installed bundle")
                    old_pins = bundle.service_pins
                    revocations_this = {_revocation_tuple(v) for v in verified_bundle.revoked_service_keys}
                    for key in revocations_this:
                        if key not in {_service_pin_identity(v) for v in old_pins.values()}:
                            raise TrustPinBundleIntegrityError("revocation must identify a currently active service pin")
                    if verified_bundle.rotation_kind == "EMERGENCY_REVOCATION" and not revocations_this:
                        raise TrustPinBundleIntegrityError("emergency rotation has no active key revocation")
                    if verified_bundle.rotation_kind == "NORMAL_ROTATION" and revocations_this:
                        raise TrustPinBundleIntegrityError("normal rotation cannot revoke service keys")
                    for role in _SERVICE_ROLES:
                        old_pin = old_pins[role]
                        new_pin = new_pins[role]
                        old_identity = _service_pin_identity(old_pin)
                        new_identity = _service_pin_identity(new_pin)
                        changed = old_identity != new_identity
                        if changed and new_pin["trust_revision"] <= old_pin["trust_revision"]:
                            raise TrustPinBundleRollback("service trust revision must increase on pin change")
                        if not changed and new_pin["trust_revision"] < old_pin["trust_revision"]:
                            raise TrustPinBundleRollback("service trust revision cannot decrease")
                        if changed:
                            retired.add(old_identity)
                    if any(_service_pin_identity(pin) in retired or _service_pin_identity(pin) in revoked
                           for pin in new_pins.values()):
                        raise TrustPinBundleRollback("a retired or revoked service key was reactivated")
                    revoked.update(revocations_this)
                    if any(_service_pin_identity(pin) in revoked for pin in new_pins.values()):
                        raise TrustPinBundleRollback("revoked service key remains active")
                bundle = verified_bundle
                bundle_sequence = verified_bundle.bundle_sequence
                bundle_digest = verified_bundle.bundle_digest
            else:
                raise TrustPinBundleIntegrityError("unknown OTR registry event type")
            event_digest = digest

        return {
            "event_sequence": event_sequence,
            "event_digest": event_digest,
            "bundle_sequence": bundle_sequence,
            "bundle_digest": bundle_digest,
            "root_set_revision": root_set.root_set_revision,
            "root_set_digest": root_set.digest,
            "root_set": root_set,
            "bundle": bundle,
            "revoked_service_keys": tuple(sorted(revoked)),
            "retired_service_keys": tuple(sorted(retired)),
            "transition_sequence": transition_sequence,
            "transition_digest": transition_digest,
        }

    def get_active_service_pin_snapshot(
        self, *, trusted_now_utc: str
    ) -> dict[str, Any]:
        """Read both service pins and bundle metadata in one SQLite read transaction.

        Do not implement this through separate get_active_service_pins/get_state
        calls: an intervening bundle rotation could otherwise create a
        mixed-version Root-of-Roots/External Floor Authority pair.
        """
        now = _trusted_now(trusted_now_utc)
        db = self._connect()
        try:
            db.execute("BEGIN")
            self._assert_configuration(db)
            state = self._replay(db)
            verified_bundle = state["bundle"]
            if verified_bundle is None:
                raise TrustPinBundleUnavailable("TRUST_PIN_BUNDLE_NOT_INSTALLED")
            bundle = dict(verified_bundle.bundle)
            not_before = _parse_utc(bundle["not_before_utc"], "not_before_utc")
            expires = _parse_utc(bundle["expires_at_utc"], "expires_at_utc")
            if now < not_before:
                raise TrustPinBundleIntegrityError("TrustPinBundle is not yet valid for active service trust")
            if now >= expires:
                raise TrustPinBundleIntegrityError("TrustPinBundle has expired for active service trust")
            pins = verified_bundle.service_pins
            if set(pins) != _SERVICE_ROLES:
                raise TrustPinBundleIntegrityError("active TrustPinBundle does not contain both service roles")
            snapshot = {
                "format": "cnc-trust-pin-bundle-runtime-source-snapshot-v1",
                "event_sequence": state["event_sequence"],
                "event_digest": state["event_digest"],
                "bundle_sequence": verified_bundle.bundle_sequence,
                "bundle_digest": verified_bundle.bundle_digest,
                "root_set_revision": verified_bundle.root_set_revision,
                "root_set_digest": state["root_set_digest"],
                "scope": dict(verified_bundle.scope),
                "issued_at_utc": bundle["issued_at_utc"],
                "not_before_utc": bundle["not_before_utc"],
                "expires_at_utc": bundle["expires_at_utc"],
                "trusted_now_utc": trusted_now_utc,
                "service_pins": {
                    role: dict(pins[role]) for role in sorted(_SERVICE_ROLES)
                },
            }
            db.execute("COMMIT")
            return snapshot
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise TrustPinBundleUnavailable("TRUST_PIN_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def get_active_service_pins(
        self, *, trusted_now_utc: str
    ) -> dict[str, dict[str, Any]]:
        """Return currently usable service pins only when an injected UTC time validates the bundle.

        get_state() remains an audit/state-replay API and intentionally works for
        expired historical bundles. Runtime callers must use this method so an
        expired or not-yet-valid bundle can never be mistaken for active trust.
        """
        now = _trusted_now(trusted_now_utc)
        state = self.get_state()
        bundle = state["bundle"]
        if bundle is None:
            raise TrustPinBundleUnavailable("TRUST_PIN_BUNDLE_NOT_INSTALLED")
        not_before = _parse_utc(bundle["not_before_utc"], "not_before_utc")
        expires = _parse_utc(bundle["expires_at_utc"], "expires_at_utc")
        if now < not_before:
            raise TrustPinBundleIntegrityError("TrustPinBundle is not yet valid for active service trust")
        if now >= expires:
            raise TrustPinBundleIntegrityError("TrustPinBundle has expired for active service trust")
        pins = state["active_service_pins"]
        if set(pins) != _SERVICE_ROLES:
            raise TrustPinBundleIntegrityError("active TrustPinBundle does not contain both service roles")
        return {role: dict(pin) for role, pin in pins.items()}

    def get_state(self) -> dict[str, Any]:
        db = self._connect()
        try:
            db.execute("BEGIN")
            self._assert_configuration(db)
            state = self._replay(db)
            db.execute("COMMIT")
            return {
                "event_sequence": state["event_sequence"],
                "event_digest": state["event_digest"],
                "bundle_sequence": state["bundle_sequence"],
                "bundle_digest": state["bundle_digest"],
                "root_set_revision": state["root_set_revision"],
                "root_set_digest": state["root_set_digest"],
                "root_set": state["root_set"].to_dict(),
                "bundle": dict(state["bundle"].bundle) if state["bundle"] is not None else None,
                "active_service_pins": {
                    role: dict(pin) for role, pin in (state["bundle"].service_pins.items() if state["bundle"] else [])
                },
                "revoked_service_keys": list(state["revoked_service_keys"]),
                "retired_service_keys": list(state["retired_service_keys"]),
                "transition_sequence": state["transition_sequence"],
                "transition_digest": state["transition_digest"],
            }
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise TrustPinBundleUnavailable("TRUST_PIN_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def _find_existing_event(
        self,
        event_type: str,
        value: Mapping[str, Any],
    ) -> dict[str, Any] | None:
        digest = _event_digest(event_type, value)
        db = self._connect()
        try:
            db.execute("BEGIN")
            self._assert_configuration(db)
            state = self._replay(db)
            row = db.execute(
                "SELECT event_sequence,event_type,event_digest FROM otr_registry_events WHERE event_digest=?",
                (digest,),
            ).fetchone()
            if row is None:
                db.execute("COMMIT")
                return None
            if str(row["event_type"]) != event_type:
                raise TrustPinBundleIntegrityError("TRUST_PIN_EVENT_TYPE_COLLISION")
            db.execute("COMMIT")
            return {
                "outcome": "REPLAYED",
                "event_sequence": int(row["event_sequence"]),
                "event_digest": digest,
                "bundle_sequence": state["bundle_sequence"],
                "bundle_digest": state["bundle_digest"],
                "root_set_revision": state["root_set_revision"],
            }
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise TrustPinBundleUnavailable("TRUST_PIN_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def _append_event(
        self,
        event_type: str,
        value: Mapping[str, Any],
        *,
        expected_event_sequence: int,
        expected_event_digest: str,
    ) -> dict[str, Any]:
        expected_sequence = _integer(expected_event_sequence, "expected_event_sequence")
        expected_digest = _digest(expected_event_digest, "expected_event_digest")
        body = dict(value)
        digest = _event_digest(event_type, body)
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self._assert_configuration(db)
            state = self._replay(db)
            existing = db.execute(
                "SELECT event_sequence,event_type,event_digest FROM otr_registry_events WHERE event_digest=?",
                (digest,),
            ).fetchone()
            if existing is not None:
                if str(existing["event_type"]) != event_type:
                    raise TrustPinBundleIntegrityError("TRUST_PIN_EVENT_TYPE_COLLISION")
                db.execute("COMMIT")
                return {
                    "outcome": "REPLAYED",
                    "event_sequence": int(existing["event_sequence"]),
                    "event_digest": digest,
                    "bundle_sequence": state["bundle_sequence"],
                    "bundle_digest": state["bundle_digest"],
                    "root_set_revision": state["root_set_revision"],
                }
            if (
                expected_sequence != state["event_sequence"]
                or expected_digest != state["event_digest"]
            ):
                raise TrustPinBundleConflict("TRUST_PIN_REGISTRY_HEAD_CAS_CONFLICT")
            sequence = state["event_sequence"] + 1
            db.execute(
                """INSERT INTO otr_registry_events
                (event_sequence,event_type,event_digest,event_json) VALUES(?,?,?,?)""",
                (sequence, event_type, digest, _canonical(body)),
            )
            # Read the just-inserted event through the same replay validator before commit.
            next_state = self._replay(db)
            db.execute("COMMIT")
            return {
                "outcome": "INSTALLED",
                "event_sequence": sequence,
                "event_digest": digest,
                "bundle_sequence": next_state["bundle_sequence"],
                "bundle_digest": next_state["bundle_digest"],
                "root_set_revision": next_state["root_set_revision"],
            }
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise TrustPinBundleUnavailable("TRUST_PIN_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def install_bundle(
        self,
        value: Mapping[str, Any] | bytes | str,
        *,
        trusted_now_utc: str,
        expected_event_sequence: int,
        expected_event_digest: str,
    ) -> dict[str, Any]:
        body, signatures = _normalize_bundle(value)
        normalized_value = {**body, "signatures": signatures}
        replay = self._find_existing_event("BUNDLE", normalized_value)
        if replay is not None:
            return replay

        state = self.get_state()
        verified = verify_trust_pin_bundle(
            normalized_value,
            state["root_set"],
            trusted_now_utc=trusted_now_utc,
            expected_scope=self.expected_scope,
            max_validity_seconds=self.max_bundle_validity_seconds,
            enforce_time=True,
        )
        if verified.bundle_sequence != state["bundle_sequence"] + 1:
            if verified.bundle_sequence <= state["bundle_sequence"]:
                raise TrustPinBundleRollback("TrustPinBundle sequence is not newer than installed state")
            raise TrustPinBundleRollback("TrustPinBundle sequence skips installed state")
        if verified.bundle["previous_bundle_digest"] != state["bundle_digest"]:
            raise TrustPinBundleRollback("TrustPinBundle previous digest mismatch")
        return self._append_event(
            "BUNDLE",
            verified.bundle,
            expected_event_sequence=expected_event_sequence,
            expected_event_digest=expected_event_digest,
        )

    def install_root_set_transition(
        self,
        value: Mapping[str, Any] | bytes | str,
        *,
        trusted_now_utc: str,
        expected_event_sequence: int,
        expected_event_digest: str,
    ) -> dict[str, Any]:
        body, signatures_old, signatures_new = _normalize_root_set_transition(value)
        normalized_value = {
            **body,
            "signatures_old": signatures_old,
            "signatures_new": signatures_new,
        }
        replay = self._find_existing_event("ROOT_SET_TRANSITION", normalized_value)
        if replay is not None:
            return replay

        state = self.get_state()
        verified = verify_root_set_transition(
            normalized_value, state["root_set"], trusted_now_utc=trusted_now_utc, enforce_time=True
        )
        if verified.transition_sequence != state["transition_sequence"] + 1:
            raise TrustPinBundleRollback("RootSetTransition sequence must advance exactly one")
        if verified.transition["previous_transition_digest"] != state["transition_digest"]:
            raise TrustPinBundleRollback("RootSetTransition previous digest mismatch")
        return self._append_event(
            "ROOT_SET_TRANSITION",
            verified.transition,
            expected_event_sequence=expected_event_sequence,
            expected_event_digest=expected_event_digest,
        )


__all__ = [
    "OTRMemberPin",
    "SQLiteTrustPinBundleRegistry",
    "TrustPinBundleConflict",
    "TrustPinBundleError",
    "TrustPinBundleIntegrityError",
    "TrustPinBundleRollback",
    "TrustPinBundleUnavailable",
    "TrustRootPinSet",
    "VerifiedRootSetTransition",
    "VerifiedTrustPinBundle",
    "root_set_transition_digest",
    "trust_pin_bundle_digest",
    "verify_root_set_transition",
    "verify_trust_pin_bundle",
]
