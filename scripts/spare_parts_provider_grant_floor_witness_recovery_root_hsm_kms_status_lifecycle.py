#!/usr/bin/env python3
"""Provider status-authority key lifecycle and shared nonce-ledger reference primitives.

This module is deliberately provider-neutral. Its SQLite stores are local/reference
implementations; multi-node deployments must supply a strongly consistent shared
transactional store and an independently protected monotonic checkpoint.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


_ZERO = "0" * 64
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,255}\Z")
_UTC_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")
_PINSET_FORMAT = "cnc-provider-status-authority-pinset-v1"
_PINSET_UPDATE_DOMAIN = b"cnc-provider-status-authority-pinset-update-signature-v1\x00"
_PINSET_DIGEST_DOMAIN = b"cnc-provider-status-authority-pinset-digest-v1\x00"


class StatusLifecycleError(RuntimeError):
    """Fail-closed status-authority lifecycle or nonce-ledger error."""


def _identity(value: str, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise StatusLifecycleError(f"{field.upper()}_INVALID")
    return value


def _utc(value: str, field: str) -> datetime:
    if not isinstance(value, str) or not _UTC_RE.fullmatch(value):
        raise StatusLifecycleError(f"{field.upper()}_INVALID")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise StatusLifecycleError(f"{field.upper()}_INVALID") from exc
    return parsed


def _digest(value: str, field: str) -> str:
    if not isinstance(value, str) or not _DIGEST_RE.fullmatch(value):
        raise StatusLifecycleError(f"{field.upper()}_INVALID")
    return value


def _canonical(value: Any) -> bytes:
    try:
        encoded = rfc8785.dumps(value)
    except Exception as exc:  # pragma: no cover - dependency-specific detail
        raise StatusLifecycleError("CANONICAL_JSON_ENCODING_FAILED") from exc
    return bytes(encoded)


def _public_key(value: bytes, field: str = "public_key") -> None:
    if not isinstance(value, bytes) or len(value) != 32:
        raise StatusLifecycleError(f"{field.upper()}_INVALID")
    try:
        Ed25519PublicKey.from_public_bytes(value)
    except ValueError as exc:
        raise StatusLifecycleError(f"{field.upper()}_INVALID") from exc


@dataclass(frozen=True)
class StatusAuthorityKeyLifecyclePin:
    """Immutable public-key identity plus signed lifecycle state and overlap bounds."""

    provider_id: str
    provider_account_id: str
    authority_id: str
    key_id: str
    key_version: str
    key_epoch: int
    algorithm: str
    public_key: bytes
    max_validity_seconds: int = 300
    state: str = "ACTIVE"
    valid_from_utc: str = "2026-01-01T00:00:00Z"
    signing_not_after_utc: str | None = None
    verification_not_after_utc: str | None = None
    revoked_at_utc: str | None = None

    def __post_init__(self) -> None:
        for field in ("provider_id", "provider_account_id", "authority_id", "key_id", "key_version"):
            _identity(getattr(self, field), field)
        if isinstance(self.key_epoch, bool) or not isinstance(self.key_epoch, int) or self.key_epoch < 1:
            raise StatusLifecycleError("STATUS_KEY_EPOCH_INVALID")
        if self.algorithm != "Ed25519":
            raise StatusLifecycleError("STATUS_KEY_ALGORITHM_UNSUPPORTED")
        _public_key(self.public_key)
        if isinstance(self.max_validity_seconds, bool) or not isinstance(self.max_validity_seconds, int) or not 1 <= self.max_validity_seconds <= 3600:
            raise StatusLifecycleError("STATUS_KEY_MAX_VALIDITY_INVALID")
        _utc(self.valid_from_utc, "valid_from_utc")
        if self.state not in {"ACTIVE", "OVERLAP", "SUSPENDED", "REVOKED"}:
            raise StatusLifecycleError("STATUS_KEY_STATE_INVALID")
        if self.state == "ACTIVE":
            if any(v is not None for v in (self.signing_not_after_utc, self.verification_not_after_utc, self.revoked_at_utc)):
                raise StatusLifecycleError("ACTIVE_STATUS_KEY_HAS_TERMINAL_WINDOW")
        elif self.state == "OVERLAP":
            if self.signing_not_after_utc is None or self.verification_not_after_utc is None or self.revoked_at_utc is not None:
                raise StatusLifecycleError("OVERLAP_STATUS_KEY_WINDOW_REQUIRED")
            valid_from = _utc(self.valid_from_utc, "valid_from_utc")
            sign_until = _utc(self.signing_not_after_utc, "signing_not_after_utc")
            verify_until = _utc(self.verification_not_after_utc, "verification_not_after_utc")
            if not valid_from <= sign_until < verify_until:
                raise StatusLifecycleError("OVERLAP_STATUS_KEY_WINDOW_INVALID")
            minimum_verification_until = sign_until + timedelta(
                seconds=self.max_validity_seconds
            )
            if verify_until < minimum_verification_until:
                raise StatusLifecycleError(
                    "OVERLAP_VERIFICATION_WINDOW_SHORTER_THAN_MAX_PROOF_VALIDITY"
                )
        elif self.state == "SUSPENDED":
            if self.signing_not_after_utc is not None or self.verification_not_after_utc is not None or self.revoked_at_utc is not None:
                raise StatusLifecycleError("SUSPENDED_STATUS_KEY_HAS_WINDOW")
        else:
            if self.revoked_at_utc is None:
                raise StatusLifecycleError("REVOKED_STATUS_KEY_TIMESTAMP_REQUIRED")
            _utc(self.revoked_at_utc, "revoked_at_utc")
            if self.signing_not_after_utc is not None or self.verification_not_after_utc is not None:
                raise StatusLifecycleError("REVOKED_STATUS_KEY_HAS_OVERLAP_WINDOW")

    @property
    def public_key_sha256(self) -> str:
        return hashlib.sha256(self.public_key).hexdigest()

    def body(self) -> dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "provider_account_id": self.provider_account_id,
            "authority_id": self.authority_id,
            "key_id": self.key_id,
            "key_version": self.key_version,
            "key_epoch": self.key_epoch,
            "algorithm": self.algorithm,
            "public_key_base64": base64.b64encode(self.public_key).decode("ascii"),
            "public_key_sha256": self.public_key_sha256,
            "max_validity_seconds": self.max_validity_seconds,
            "state": self.state,
            "valid_from_utc": self.valid_from_utc,
            "signing_not_after_utc": self.signing_not_after_utc,
            "verification_not_after_utc": self.verification_not_after_utc,
            "revoked_at_utc": self.revoked_at_utc,
        }

    @classmethod
    def from_body(cls, value: Mapping[str, Any]) -> "StatusAuthorityKeyLifecyclePin":
        fields = {
            "provider_id", "provider_account_id", "authority_id", "key_id", "key_version",
            "key_epoch", "algorithm", "public_key_base64", "public_key_sha256",
            "max_validity_seconds", "state", "valid_from_utc", "signing_not_after_utc",
            "verification_not_after_utc", "revoked_at_utc",
        }
        if not isinstance(value, Mapping) or set(value) != fields:
            raise StatusLifecycleError("STATUS_KEY_BODY_FIELDS_INVALID")
        encoded = value["public_key_base64"]
        if not isinstance(encoded, str):
            raise StatusLifecycleError("STATUS_KEY_PUBLIC_KEY_ENCODING_INVALID")
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError) as exc:
            raise StatusLifecycleError("STATUS_KEY_PUBLIC_KEY_ENCODING_INVALID") from exc
        if base64.b64encode(raw).decode("ascii") != encoded:
            raise StatusLifecycleError("STATUS_KEY_PUBLIC_KEY_ENCODING_NONCANONICAL")
        result = cls(
            provider_id=value["provider_id"], provider_account_id=value["provider_account_id"],
            authority_id=value["authority_id"], key_id=value["key_id"], key_version=value["key_version"],
            key_epoch=value["key_epoch"], algorithm=value["algorithm"], public_key=raw,
            max_validity_seconds=value["max_validity_seconds"], state=value["state"],
            valid_from_utc=value["valid_from_utc"], signing_not_after_utc=value["signing_not_after_utc"],
            verification_not_after_utc=value["verification_not_after_utc"], revoked_at_utc=value["revoked_at_utc"],
        )
        if result.public_key_sha256 != value["public_key_sha256"]:
            raise StatusLifecycleError("STATUS_KEY_PUBLIC_KEY_DIGEST_MISMATCH")
        return result

    def authorize_verification(self, *, proof_issued_at_utc: str, trusted_now_utc: str) -> None:
        issued = _utc(proof_issued_at_utc, "proof_issued_at_utc")
        now = _utc(trusted_now_utc, "trusted_now_utc")
        if self.state in {"SUSPENDED", "REVOKED"}:
            raise StatusLifecycleError(f"STATUS_KEY_{self.state}_FAIL_CLOSED")
        if issued < _utc(self.valid_from_utc, "valid_from_utc"):
            raise StatusLifecycleError("STATUS_KEY_PROOF_PRECEDES_VALIDITY")
        if self.state == "OVERLAP":
            if issued > _utc(self.signing_not_after_utc, "signing_not_after_utc"):
                raise StatusLifecycleError("STATUS_KEY_PROOF_AFTER_SIGNING_WINDOW")
            if now >= _utc(self.verification_not_after_utc, "verification_not_after_utc"):
                raise StatusLifecycleError("STATUS_KEY_OVERLAP_EXPIRED")


@dataclass(frozen=True)
class StatusAuthorityPinSet:
    """Versioned, signed-update-chain payload for one Provider status authority."""

    provider_id: str
    provider_account_id: str
    authority_id: str
    sequence: int
    previous_digest: str
    active_key_id: str
    keys: tuple[StatusAuthorityKeyLifecyclePin, ...]

    def __post_init__(self) -> None:
        for field in ("provider_id", "provider_account_id", "authority_id", "active_key_id"):
            _identity(getattr(self, field), field)
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 0:
            raise StatusLifecycleError("PINSET_SEQUENCE_INVALID")
        _digest(self.previous_digest, "previous_digest")
        if not isinstance(self.keys, tuple) or not self.keys:
            raise StatusLifecycleError("PINSET_KEYS_REQUIRED")
        if any(not isinstance(k, StatusAuthorityKeyLifecyclePin) for k in self.keys):
            raise StatusLifecycleError("PINSET_KEY_RECORD_INVALID")
        if tuple(sorted(self.keys, key=lambda k: k.key_epoch)) != self.keys:
            raise StatusLifecycleError("PINSET_KEYS_MUST_BE_EPOCH_ORDERED")
        ids, epochs, fingerprints = set(), set(), set()
        active = []
        for key in self.keys:
            if (key.provider_id, key.provider_account_id, key.authority_id) != (self.provider_id, self.provider_account_id, self.authority_id):
                raise StatusLifecycleError("PINSET_KEY_AUTHORITY_BINDING_MISMATCH")
            if key.key_id in ids or key.key_epoch in epochs or key.public_key_sha256 in fingerprints:
                raise StatusLifecycleError("PINSET_KEY_ID_EPOCH_OR_MATERIAL_REUSED")
            ids.add(key.key_id); epochs.add(key.key_epoch); fingerprints.add(key.public_key_sha256)
            if key.state == "ACTIVE":
                active.append(key)
        if len(active) != 1 or active[0].key_id != self.active_key_id:
            raise StatusLifecycleError("PINSET_EXACTLY_ONE_ACTIVE_KEY_REQUIRED")

    def body(self) -> dict[str, Any]:
        return {
            "format": _PINSET_FORMAT,
            "provider_id": self.provider_id,
            "provider_account_id": self.provider_account_id,
            "authority_id": self.authority_id,
            "sequence": self.sequence,
            "previous_digest": self.previous_digest,
            "active_key_id": self.active_key_id,
            "keys": [key.body() for key in self.keys],
        }

    @property
    def digest(self) -> str:
        return hashlib.sha256(_PINSET_DIGEST_DOMAIN + _canonical(self.body())).hexdigest()

    @classmethod
    def from_body(cls, value: Mapping[str, Any]) -> "StatusAuthorityPinSet":
        fields = {"format", "provider_id", "provider_account_id", "authority_id", "sequence", "previous_digest", "active_key_id", "keys"}
        if not isinstance(value, Mapping) or set(value) != fields or value.get("format") != _PINSET_FORMAT:
            raise StatusLifecycleError("PINSET_BODY_FIELDS_OR_FORMAT_INVALID")
        if not isinstance(value["keys"], list):
            raise StatusLifecycleError("PINSET_KEYS_INVALID")
        return cls(
            provider_id=value["provider_id"], provider_account_id=value["provider_account_id"],
            authority_id=value["authority_id"], sequence=value["sequence"],
            previous_digest=value["previous_digest"], active_key_id=value["active_key_id"],
            keys=tuple(StatusAuthorityKeyLifecyclePin.from_body(k) for k in value["keys"]),
        )

    def validate_evolution_from(self, previous: "StatusAuthorityPinSet") -> None:
        if (self.provider_id, self.provider_account_id, self.authority_id) != (previous.provider_id, previous.provider_account_id, previous.authority_id):
            raise StatusLifecycleError("PINSET_AUTHORITY_IDENTITY_CHANGED")
        if self.sequence != previous.sequence + 1 or self.previous_digest != previous.digest:
            raise StatusLifecycleError("PINSET_SEQUENCE_OR_PREDECESSOR_MISMATCH")
        old = {key.key_id: key for key in previous.keys}
        new = {key.key_id: key for key in self.keys}
        if not set(old).issubset(new):
            raise StatusLifecycleError("PINSET_KEY_HISTORY_REMOVAL_FORBIDDEN")
        max_old_epoch = max(key.key_epoch for key in previous.keys)
        for key_id, before in old.items():
            after = new[key_id]
            immutable_before = (before.provider_id, before.provider_account_id, before.authority_id, before.key_version, before.key_epoch, before.algorithm, before.public_key, before.max_validity_seconds, before.valid_from_utc)
            immutable_after = (after.provider_id, after.provider_account_id, after.authority_id, after.key_version, after.key_epoch, after.algorithm, after.public_key, after.max_validity_seconds, after.valid_from_utc)
            if immutable_before != immutable_after:
                raise StatusLifecycleError("PINSET_EXISTING_KEY_MATERIAL_MUTATION")
            allowed = {
                "ACTIVE": {"ACTIVE", "OVERLAP", "SUSPENDED", "REVOKED"},
                "OVERLAP": {"OVERLAP", "SUSPENDED", "REVOKED"},
                "SUSPENDED": {"SUSPENDED", "REVOKED"},
                "REVOKED": {"REVOKED"},
            }
            if after.state not in allowed[before.state]:
                raise StatusLifecycleError("PINSET_KEY_STATE_ROLLBACK_FORBIDDEN")
            if after.state == before.state and after.body() != before.body():
                raise StatusLifecycleError("PINSET_UNCHANGED_KEY_STATE_MUTATION")
            if before.state != "REVOKED" and after.state == "REVOKED" and after.revoked_at_utc is None:
                raise StatusLifecycleError("PINSET_REVOCATION_TIMESTAMP_REQUIRED")
        for key_id, key in new.items():
            if key_id not in old and key.key_epoch <= max_old_epoch:
                raise StatusLifecycleError("PINSET_NEW_KEY_EPOCH_NOT_MONOTONIC")
        old_active = next(key for key in previous.keys if key.state == "ACTIVE")
        if self.active_key_id != old_active.key_id:
            active = next(key for key in self.keys if key.key_id == self.active_key_id)
            if active.key_epoch <= max_old_epoch or new[old_active.key_id].state not in {"OVERLAP", "SUSPENDED", "REVOKED"}:
                raise StatusLifecycleError("PINSET_ROTATION_MUST_ADVANCE_EPOCH_AND_RETIRE_OLD_KEY")

    def authorize_key(
        self, *, key_id: str, key_version: str, key_epoch: int,
        proof_issued_at_utc: str, trusted_now_utc: str,
    ) -> StatusAuthorityKeyLifecyclePin:
        matches = [key for key in self.keys if (
            key.key_id == key_id and key.key_version == key_version and key.key_epoch == key_epoch
        )]
        if len(matches) != 1:
            raise StatusLifecycleError("STATUS_KEY_NOT_IN_PINSET")
        matches[0].authorize_verification(
            proof_issued_at_utc=proof_issued_at_utc, trusted_now_utc=trusted_now_utc
        )
        return matches[0]


@dataclass(frozen=True)
class StatusAuthorityPinSetTrustAnchor:
    provider_id: str
    provider_account_id: str
    authority_id: str
    update_signer_id: str
    update_signer_public_key: bytes

    def __post_init__(self) -> None:
        for field in ("provider_id", "provider_account_id", "authority_id", "update_signer_id"):
            _identity(getattr(self, field), field)
        _public_key(self.update_signer_public_key, "update_signer_public_key")


@dataclass(frozen=True)
class StatusAuthorityPinSetCheckpoint:
    sequence: int
    digest: str

    def __post_init__(self) -> None:
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 0:
            raise StatusLifecycleError("PINSET_CHECKPOINT_SEQUENCE_INVALID")
        _digest(self.digest, "checkpoint_digest")


def pinset_update_signing_bytes(body: Mapping[str, Any]) -> bytes:
    return _PINSET_UPDATE_DOMAIN + _canonical(body)


def build_pinset_update_envelope(pinset: StatusAuthorityPinSet, signer: Ed25519PrivateKey) -> dict[str, Any]:
    body = pinset.body()
    signature = signer.sign(pinset_update_signing_bytes(body))
    return {"body": body, "signature_base64": base64.b64encode(signature).decode("ascii")}


def verify_pinset_update(
    *, previous: StatusAuthorityPinSet, proposed: StatusAuthorityPinSet,
    envelope: Mapping[str, Any], trust_anchor: StatusAuthorityPinSetTrustAnchor,
) -> None:
    if (proposed.provider_id, proposed.provider_account_id, proposed.authority_id) != (
        trust_anchor.provider_id, trust_anchor.provider_account_id, trust_anchor.authority_id
    ):
        raise StatusLifecycleError("PINSET_TRUST_ANCHOR_IDENTITY_MISMATCH")
    if any(key.public_key == trust_anchor.update_signer_public_key for key in proposed.keys):
        raise StatusLifecycleError("PINSET_UPDATE_SIGNER_MUST_BE_INDEPENDENT")
    proposed.validate_evolution_from(previous)
    if not isinstance(envelope, Mapping) or set(envelope) != {"body", "signature_base64"}:
        raise StatusLifecycleError("PINSET_UPDATE_ENVELOPE_INVALID")
    if envelope["body"] != proposed.body():
        raise StatusLifecycleError("PINSET_UPDATE_BODY_MISMATCH")
    encoded = envelope["signature_base64"]
    if not isinstance(encoded, str):
        raise StatusLifecycleError("PINSET_UPDATE_SIGNATURE_ENCODING_INVALID")
    try:
        signature = base64.b64decode(encoded, validate=True)
        if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != encoded:
            raise ValueError("noncanonical signature")
        Ed25519PublicKey.from_public_bytes(trust_anchor.update_signer_public_key).verify(
            signature, pinset_update_signing_bytes(proposed.body())
        )
    except (InvalidSignature, ValueError) as exc:
        raise StatusLifecycleError("PINSET_UPDATE_SIGNATURE_INVALID") from exc


def verify_status_authority_pinset_history_export(
    exported: Mapping[str, Any],
    *,
    trust_anchor: StatusAuthorityPinSetTrustAnchor,
) -> tuple[StatusAuthorityPinSet, tuple[tuple[StatusAuthorityPinSet, dict[str, Any]], ...]]:
    """Verify a portable PinSet history export against an out-of-band update signer pin."""
    fields = {
        "format", "provider_id", "provider_account_id", "authority_id",
        "update_signer_id", "update_signer_public_key_base64",
        "update_signer_public_key_sha256", "genesis_pinset", "updates",
        "head_sequence", "head_digest",
    }
    if not isinstance(exported, Mapping) or set(exported) != fields:
        raise StatusLifecycleError("PINSET_HISTORY_EXPORT_FIELDS_INVALID")
    if exported.get("format") != "cnc-provider-status-authority-pinset-history-v1":
        raise StatusLifecycleError("PINSET_HISTORY_EXPORT_FORMAT_INVALID")
    identity = (
        exported.get("provider_id"),
        exported.get("provider_account_id"),
        exported.get("authority_id"),
        exported.get("update_signer_id"),
    )
    trusted_identity = (
        trust_anchor.provider_id,
        trust_anchor.provider_account_id,
        trust_anchor.authority_id,
        trust_anchor.update_signer_id,
    )
    if identity != trusted_identity:
        raise StatusLifecycleError("PINSET_HISTORY_EXPORT_TRUST_IDENTITY_MISMATCH")
    encoded_public_key = exported.get("update_signer_public_key_base64")
    if not isinstance(encoded_public_key, str):
        raise StatusLifecycleError("PINSET_HISTORY_EXPORT_SIGNER_ENCODING_INVALID")
    try:
        exported_public_key = base64.b64decode(encoded_public_key, validate=True)
    except (ValueError, TypeError) as exc:
        raise StatusLifecycleError("PINSET_HISTORY_EXPORT_SIGNER_ENCODING_INVALID") from exc
    if (
        base64.b64encode(exported_public_key).decode("ascii") != encoded_public_key
        or exported_public_key != trust_anchor.update_signer_public_key
        or hashlib.sha256(exported_public_key).hexdigest()
        != exported.get("update_signer_public_key_sha256")
    ):
        raise StatusLifecycleError("PINSET_HISTORY_EXPORT_SIGNER_PIN_MISMATCH")
    genesis_body = exported.get("genesis_pinset")
    if not isinstance(genesis_body, Mapping):
        raise StatusLifecycleError("PINSET_HISTORY_EXPORT_GENESIS_INVALID")
    genesis = StatusAuthorityPinSet.from_body(genesis_body)
    if genesis.sequence != 0 or genesis.previous_digest != _ZERO:
        raise StatusLifecycleError("PINSET_HISTORY_EXPORT_GENESIS_INVALID")
    if (
        genesis.provider_id != trust_anchor.provider_id
        or genesis.provider_account_id != trust_anchor.provider_account_id
        or genesis.authority_id != trust_anchor.authority_id
        or any(key.public_key == trust_anchor.update_signer_public_key for key in genesis.keys)
    ):
        raise StatusLifecycleError("PINSET_HISTORY_EXPORT_GENESIS_TRUST_MISMATCH")
    updates = exported.get("updates")
    if not isinstance(updates, list):
        raise StatusLifecycleError("PINSET_HISTORY_EXPORT_UPDATES_INVALID")
    current = genesis
    verified_updates: list[tuple[StatusAuthorityPinSet, dict[str, Any]]] = []
    for record in updates:
        if not isinstance(record, Mapping) or set(record) != {
            "body", "signature_base64", "digest", "previous_digest"
        }:
            raise StatusLifecycleError("PINSET_HISTORY_EXPORT_UPDATE_FIELDS_INVALID")
        body = record.get("body")
        if not isinstance(body, Mapping):
            raise StatusLifecycleError("PINSET_HISTORY_EXPORT_UPDATE_BODY_INVALID")
        proposed = StatusAuthorityPinSet.from_body(body)
        envelope = {"body": dict(body), "signature_base64": record.get("signature_base64")}
        if (
            record.get("previous_digest") != current.digest
            or record.get("digest") != proposed.digest
        ):
            raise StatusLifecycleError("PINSET_HISTORY_EXPORT_DIGEST_CHAIN_INVALID")
        verify_pinset_update(
            previous=current,
            proposed=proposed,
            envelope=envelope,
            trust_anchor=trust_anchor,
        )
        verified_updates.append((proposed, envelope))
        current = proposed
    sequence = exported.get("head_sequence")
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence != current.sequence:
        raise StatusLifecycleError("PINSET_HISTORY_EXPORT_HEAD_SEQUENCE_MISMATCH")
    if exported.get("head_digest") != current.digest:
        raise StatusLifecycleError("PINSET_HISTORY_EXPORT_HEAD_DIGEST_MISMATCH")
    return genesis, tuple(verified_updates)


class StatusAuthorityPinSetJournal:
    """Append-only signed pin-set history checked against an external high-water mark."""

    reference_only = True
    rollback_resistant = False

    def __init__(
        self, database: str | Path, *, trust_anchor: StatusAuthorityPinSetTrustAnchor,
        genesis_pinset: StatusAuthorityPinSet, checkpoint: StatusAuthorityPinSetCheckpoint,
        timeout: float = 5.0,
    ) -> None:
        self.path = Path(database).expanduser().resolve()
        if str(database) == ":memory:" or not self.path.name:
            raise StatusLifecycleError("PINSET_JOURNAL_FILE_DATABASE_REQUIRED")
        self.trust_anchor = trust_anchor
        self.genesis = genesis_pinset
        self.checkpoint = checkpoint
        self.timeout = timeout
        if genesis_pinset.sequence != 0 or genesis_pinset.previous_digest != _ZERO:
            raise StatusLifecycleError("PINSET_GENESIS_MUST_START_AT_ZERO")
        if (genesis_pinset.provider_id, genesis_pinset.provider_account_id, genesis_pinset.authority_id) != (
            trust_anchor.provider_id, trust_anchor.provider_account_id, trust_anchor.authority_id
        ):
            raise StatusLifecycleError("PINSET_GENESIS_TRUST_ANCHOR_MISMATCH")
        if any(
            key.public_key == trust_anchor.update_signer_public_key
            for key in genesis_pinset.keys
        ):
            raise StatusLifecycleError("PINSET_UPDATE_SIGNER_MUST_BE_INDEPENDENT")
        if checkpoint != StatusAuthorityPinSetCheckpoint(genesis_pinset.sequence, genesis_pinset.digest) and checkpoint.sequence == 0:
            raise StatusLifecycleError("PINSET_GENESIS_CHECKPOINT_MISMATCH")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()
        self.current = self._load_and_check_checkpoint()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=self.timeout, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=5000")
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def _initialize(self) -> None:
        connection = self._connect()
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS pinset_records(
                    sequence INTEGER PRIMARY KEY,
                    digest TEXT NOT NULL UNIQUE,
                    previous_digest TEXT NOT NULL,
                    body_json BLOB NOT NULL,
                    signature_base64 TEXT NOT NULL,
                    record_kind TEXT NOT NULL CHECK(record_kind IN ('GENESIS','UPDATE'))
                );
                CREATE TRIGGER IF NOT EXISTS pinset_records_no_update
                BEFORE UPDATE ON pinset_records BEGIN SELECT RAISE(ABORT,'PINSET_HISTORY_APPEND_ONLY'); END;
                CREATE TRIGGER IF NOT EXISTS pinset_records_no_delete
                BEFORE DELETE ON pinset_records BEGIN SELECT RAISE(ABORT,'PINSET_HISTORY_APPEND_ONLY'); END;
            """)
            count = connection.execute("SELECT COUNT(*) FROM pinset_records").fetchone()[0]
            if count == 0:
                if self.checkpoint != StatusAuthorityPinSetCheckpoint(self.genesis.sequence, self.genesis.digest):
                    raise StatusLifecycleError("PINSET_HISTORY_MISSING_BEHIND_EXTERNAL_CHECKPOINT")
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "INSERT INTO pinset_records VALUES(?,?,?,?,?,?)",
                    (0, self.genesis.digest, self.genesis.previous_digest, _canonical(self.genesis.body()), "", "GENESIS"),
                )
                connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def _load_and_check_checkpoint(self) -> StatusAuthorityPinSet:
        connection = self._connect()
        try:
            rows = connection.execute("SELECT * FROM pinset_records ORDER BY sequence").fetchall()
        finally:
            connection.close()
        if not rows:
            raise StatusLifecycleError("PINSET_HISTORY_EMPTY")
        first = rows[0]
        if first["record_kind"] != "GENESIS" or int(first["sequence"]) != 0:
            raise StatusLifecycleError("PINSET_GENESIS_RECORD_INVALID")
        if bytes(first["body_json"]) != _canonical(self.genesis.body()) or first["digest"] != self.genesis.digest:
            raise StatusLifecycleError("PINSET_GENESIS_DIGEST_MISMATCH")
        current = self.genesis
        for row in rows[1:]:
            if row["record_kind"] != "UPDATE" or int(row["sequence"]) != current.sequence + 1:
                raise StatusLifecycleError("PINSET_HISTORY_SEQUENCE_GAP")
            body = json.loads(bytes(row["body_json"]).decode("utf-8"))
            proposed = StatusAuthorityPinSet.from_body(body)
            envelope = {"body": body, "signature_base64": row["signature_base64"]}
            verify_pinset_update(previous=current, proposed=proposed, envelope=envelope, trust_anchor=self.trust_anchor)
            if proposed.digest != row["digest"] or row["previous_digest"] != current.digest:
                raise StatusLifecycleError("PINSET_HISTORY_DIGEST_CHAIN_INVALID")
            current = proposed
        if self.checkpoint != StatusAuthorityPinSetCheckpoint(current.sequence, current.digest):
            raise StatusLifecycleError("PINSET_EXTERNAL_CHECKPOINT_MISMATCH")
        return current

    def refresh(self, checkpoint: StatusAuthorityPinSetCheckpoint) -> StatusAuthorityPinSet:
        """Reload and re-verify the complete chain against a newly fetched external floor."""
        if not isinstance(checkpoint, StatusAuthorityPinSetCheckpoint):
            raise StatusLifecycleError("PINSET_EXTERNAL_CHECKPOINT_REQUIRED")
        self.checkpoint = checkpoint
        current = self._load_and_check_checkpoint()
        self.current = current
        return current

    def export_history(
        self, checkpoint: StatusAuthorityPinSetCheckpoint
    ) -> dict[str, Any]:
        """Export a fully re-verified immutable history snapshot for backup/archive."""
        self.refresh(checkpoint)
        connection = self._connect()
        try:
            rows = connection.execute(
                "SELECT sequence,digest,previous_digest,body_json,signature_base64,record_kind "
                "FROM pinset_records ORDER BY sequence"
            ).fetchall()
        finally:
            connection.close()
        if not rows or int(rows[-1]["sequence"]) != self.current.sequence:
            raise StatusLifecycleError("PINSET_EXPORT_HEAD_CHANGED")
        updates = []
        for row in rows[1:]:
            if row["record_kind"] != "UPDATE":
                raise StatusLifecycleError("PINSET_EXPORT_RECORD_KIND_INVALID")
            body = json.loads(bytes(row["body_json"]).decode("utf-8"))
            updates.append({
                "body": body,
                "signature_base64": row["signature_base64"],
                "digest": row["digest"],
                "previous_digest": row["previous_digest"],
            })
        exported = {
            "format": "cnc-provider-status-authority-pinset-history-v1",
            "provider_id": self.current.provider_id,
            "provider_account_id": self.current.provider_account_id,
            "authority_id": self.current.authority_id,
            "update_signer_id": self.trust_anchor.update_signer_id,
            "update_signer_public_key_base64": base64.b64encode(
                self.trust_anchor.update_signer_public_key
            ).decode("ascii"),
            "update_signer_public_key_sha256": hashlib.sha256(
                self.trust_anchor.update_signer_public_key
            ).hexdigest(),
            "genesis_pinset": self.genesis.body(),
            "updates": updates,
            "head_sequence": self.current.sequence,
            "head_digest": self.current.digest,
        }
        _genesis, verified_updates = verify_status_authority_pinset_history_export(
            exported, trust_anchor=self.trust_anchor
        )
        if not verified_updates and self.current.sequence != 0:
            raise StatusLifecycleError("PINSET_EXPORT_VERIFICATION_FAILED")
        if verified_updates and verified_updates[-1][0].digest != self.current.digest:
            raise StatusLifecycleError("PINSET_EXPORT_HEAD_CHANGED")
        return exported

    @classmethod
    def restore_history(
        cls,
        database: str | Path,
        *,
        trust_anchor: StatusAuthorityPinSetTrustAnchor,
        exported: Mapping[str, Any],
        external_checkpoint: StatusAuthorityPinSetCheckpoint,
        timeout: float = 5.0,
    ) -> "StatusAuthorityPinSetJournal":
        """Restore a verified export into a new empty journal, then compare the external head."""
        genesis, updates = verify_status_authority_pinset_history_export(
            exported, trust_anchor=trust_anchor
        )
        expected_head = StatusAuthorityPinSetCheckpoint(
            exported["head_sequence"], exported["head_digest"]
        )
        if external_checkpoint != expected_head:
            raise StatusLifecycleError("PINSET_RESTORE_EXTERNAL_CHECKPOINT_MISMATCH")
        path = Path(database).expanduser().resolve()
        if path.exists():
            raise StatusLifecycleError("PINSET_RESTORE_TARGET_NOT_EMPTY")
        path.parent.mkdir(parents=True, exist_ok=True)
        genesis_checkpoint = StatusAuthorityPinSetCheckpoint(
            genesis.sequence, genesis.digest
        )
        journal = cls(
            path,
            trust_anchor=trust_anchor,
            genesis_pinset=genesis,
            checkpoint=genesis_checkpoint,
            timeout=timeout,
        )
        for proposed, envelope in updates:
            journal.append_update(proposed, envelope)
        restored_head = journal.refresh(external_checkpoint)
        if restored_head.sequence != expected_head.sequence or restored_head.digest != expected_head.digest:
            raise StatusLifecycleError("PINSET_RESTORE_HEAD_VERIFICATION_FAILED")
        return journal

    def append_update(self, proposed: StatusAuthorityPinSet, envelope: Mapping[str, Any]) -> StatusAuthorityPinSetCheckpoint:
        verify_pinset_update(previous=self.current, proposed=proposed, envelope=envelope, trust_anchor=self.trust_anchor)
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute("SELECT sequence,digest FROM pinset_records ORDER BY sequence DESC LIMIT 1").fetchone()
            if rows is None or int(rows["sequence"]) != self.current.sequence or rows["digest"] != self.current.digest:
                raise StatusLifecycleError("PINSET_JOURNAL_HEAD_CHANGED")
            connection.execute(
                "INSERT INTO pinset_records VALUES(?,?,?,?,?,?)",
                (proposed.sequence, proposed.digest, proposed.previous_digest,
                 _canonical(proposed.body()), envelope["signature_base64"], "UPDATE"),
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()
        self.current = proposed
        self.checkpoint = StatusAuthorityPinSetCheckpoint(proposed.sequence, proposed.digest)
        return self.checkpoint


class SQLiteStatusProofNonceLedger:
    """Transactional nonce reservation ledger; rows/events are never silently pruned."""

    reference_only = True
    cross_process_transactional = True
    cross_node_requires_shared_strong_store = True

    def __init__(self, database: str | Path, *, timeout: float = 5.0) -> None:
        self.path = Path(database).expanduser().resolve()
        if str(database) == ":memory:" or not self.path.name:
            raise StatusLifecycleError("NONCE_LEDGER_FILE_DATABASE_REQUIRED")
        self.timeout = timeout
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = self._connect()
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS nonce_requests(
                    nonce TEXT PRIMARY KEY,
                    request_id TEXT NOT NULL UNIQUE,
                    operation_id TEXT NOT NULL,
                    node_id TEXT NOT NULL,
                    reserved_at_utc TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS nonce_events(
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nonce TEXT NOT NULL REFERENCES nonce_requests(nonce),
                    from_state TEXT,
                    to_state TEXT NOT NULL,
                    occurred_at_utc TEXT NOT NULL,
                    proof_digest TEXT
                );
                CREATE INDEX IF NOT EXISTS nonce_events_by_nonce ON nonce_events(nonce,event_id);
                CREATE TRIGGER IF NOT EXISTS nonce_requests_no_update
                BEFORE UPDATE ON nonce_requests BEGIN SELECT RAISE(ABORT,'NONCE_REQUESTS_APPEND_ONLY'); END;
                CREATE TRIGGER IF NOT EXISTS nonce_requests_no_delete
                BEFORE DELETE ON nonce_requests BEGIN SELECT RAISE(ABORT,'NONCE_REQUESTS_APPEND_ONLY'); END;
                CREATE TRIGGER IF NOT EXISTS nonce_events_no_update
                BEFORE UPDATE ON nonce_events BEGIN SELECT RAISE(ABORT,'NONCE_EVENTS_APPEND_ONLY'); END;
                CREATE TRIGGER IF NOT EXISTS nonce_events_no_delete
                BEFORE DELETE ON nonce_events BEGIN SELECT RAISE(ABORT,'NONCE_EVENTS_APPEND_ONLY'); END;
            """)
        finally:
            connection.close()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=self.timeout, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=5000")
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def reserve(self, *, nonce: str, request_id: str, operation_id: str, node_id: str, occurred_at_utc: str) -> None:
        _digest(nonce, "request_nonce")
        for value, field in ((request_id, "request_id"), (operation_id, "operation_id"), (node_id, "node_id")):
            _identity(value, field)
        _utc(occurred_at_utc, "occurred_at_utc")
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "INSERT INTO nonce_requests(nonce,request_id,operation_id,node_id,reserved_at_utc) VALUES(?,?,?,?,?)",
                (nonce, request_id, operation_id, node_id, occurred_at_utc),
            )
            connection.execute(
                "INSERT INTO nonce_events(nonce,from_state,to_state,occurred_at_utc) VALUES(?,NULL,'RESERVED',?)",
                (nonce, occurred_at_utc),
            )
            connection.commit()
        except sqlite3.IntegrityError as exc:
            if connection.in_transaction:
                connection.rollback()
            raise StatusLifecycleError("NONCE_OR_REQUEST_ID_REPLAY") from exc
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def _transition(self, nonce: str, target: str, occurred_at_utc: str, proof_digest: str | None = None) -> None:
        _digest(nonce, "request_nonce")
        _utc(occurred_at_utc, "occurred_at_utc")
        if proof_digest is not None:
            _digest(proof_digest, "proof_digest")
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT to_state FROM nonce_events WHERE nonce=? ORDER BY event_id DESC LIMIT 1", (nonce,)
            ).fetchone()
            if row is None:
                raise StatusLifecycleError("NONCE_RESERVATION_NOT_FOUND")
            current = row["to_state"]
            allowed = {
                "DISPATCHED": {"RESERVED"},
                "VERIFIED": {"DISPATCHED"},
                "REJECTED": {"RESERVED", "DISPATCHED"},
            }
            if current not in allowed.get(target, set()):
                raise StatusLifecycleError(f"NONCE_STATE_TRANSITION_FORBIDDEN:{current}->{target}")
            connection.execute(
                "INSERT INTO nonce_events(nonce,from_state,to_state,occurred_at_utc,proof_digest) VALUES(?,?,?,?,?)",
                (nonce, current, target, occurred_at_utc, proof_digest),
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def mark_dispatched(self, nonce: str, *, occurred_at_utc: str) -> None:
        self._transition(nonce, "DISPATCHED", occurred_at_utc)

    def record_verified(self, nonce: str, *, proof_digest: str, occurred_at_utc: str) -> None:
        self._transition(nonce, "VERIFIED", occurred_at_utc, proof_digest)

    def mark_rejected(self, nonce: str, *, occurred_at_utc: str) -> None:
        self._transition(nonce, "REJECTED", occurred_at_utc)

    def state(self, nonce: str) -> str | None:
        _digest(nonce, "request_nonce")
        connection = self._connect()
        try:
            row = connection.execute(
                "SELECT to_state FROM nonce_events WHERE nonce=? ORDER BY event_id DESC LIMIT 1", (nonce,)
            ).fetchone()
            return None if row is None else str(row["to_state"])
        finally:
            connection.close()

    def nonces(self) -> tuple[str, ...]:
        """Return all reserved nonce identifiers; expired rows are intentionally retained."""
        connection = self._connect()
        try:
            rows = connection.execute("SELECT nonce FROM nonce_requests ORDER BY reserved_at_utc,nonce").fetchall()
            return tuple(str(row["nonce"]) for row in rows)
        finally:
            connection.close()

    def events(self, nonce: str) -> tuple[dict[str, Any], ...]:
        _digest(nonce, "request_nonce")
        connection = self._connect()
        try:
            rows = connection.execute(
                "SELECT from_state,to_state,occurred_at_utc,proof_digest FROM nonce_events WHERE nonce=? ORDER BY event_id",
                (nonce,),
            ).fetchall()
            return tuple(dict(row) for row in rows)
        finally:
            connection.close()
