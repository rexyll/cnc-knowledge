#!/usr/bin/env python3
"""Local-only signed TrustPolicySnapshot history and anti-rollback verifier."""
from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Mapping, Sequence

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

from scripts.spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle import (
    _policy_snapshot_bytes,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    TimeAuthorityIntegrityError,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_revocation import (
    TrustPolicySnapshot,
)

_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_ALLOWED_SIGNATURES = frozenset({"rsa-pkcs1v15-sha256", "ecdsa-sha256"})
_MAX_RECORD_BYTES = 2 * 1024 * 1024
_MAX_HISTORY_RECORDS = 512


class TrustPolicyHistoryStatus(str, Enum):
    VERIFIED = "VERIFIED"
    EMPTY_HISTORY = "EMPTY_HISTORY"
    SNAPSHOT_MISSING = "SNAPSHOT_MISSING"
    SNAPSHOT_MUTATED = "SNAPSHOT_MUTATED"
    SNAPSHOT_INVALID = "SNAPSHOT_INVALID"
    SNAPSHOT_SET_MISMATCH = "SNAPSHOT_SET_MISMATCH"
    HISTORY_PREFIX_MISSING = "HISTORY_PREFIX_MISSING"
    REVISION_ROLLBACK = "REVISION_ROLLBACK"
    REVISION_GAP = "REVISION_GAP"
    REVISION_DUPLICATE = "REVISION_DUPLICATE"
    CHAIN_BROKEN = "CHAIN_BROKEN"
    RECORD_SIGNATURE_INVALID = "RECORD_SIGNATURE_INVALID"
    ANCHOR_SIGNATURE_INVALID = "ANCHOR_SIGNATURE_INVALID"
    ANCHOR_HEAD_MISMATCH = "ANCHOR_HEAD_MISMATCH"
    AUTHORITY_MISMATCH = "AUTHORITY_MISMATCH"
    AUTHORITY_KEY_REUSED = "AUTHORITY_KEY_REUSED"
    TIME_ORDER_INVALID = "TIME_ORDER_INVALID"
    INVALID_INPUT = "INVALID_INPUT"


class TrustPolicyHistoryDecision(str, Enum):
    ACCEPT = "ACCEPT"
    QUARANTINE_REQUIRED = "QUARANTINE_REQUIRED"


@dataclass(frozen=True)
class PolicyHistoryAuthoritySnapshot:
    """Out-of-band pin for the independent policy-history signing authority."""

    authority_id: str
    revision: int
    effective_from: datetime
    effective_until: datetime
    signing_certificate_der: bytes
    allowed_signature_algorithms: tuple[str, ...] = ("rsa-pkcs1v15-sha256", "ecdsa-sha256")

    def __post_init__(self) -> None:
        if not isinstance(self.authority_id, str) or not _ID_RE.fullmatch(self.authority_id):
            _reject("policy history authority id is invalid")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            _reject("policy history authority revision must be positive")
        start = _as_utc(self.effective_from, "authority effective_from")
        end = _as_utc(self.effective_until, "authority effective_until")
        if start >= end:
            _reject("policy history authority validity interval must be non-empty")
        certificate = _load_certificate(self.signing_certificate_der, "policy history signing certificate")
        try:
            usage = certificate.extensions.get_extension_for_class(x509.KeyUsage).value
        except x509.ExtensionNotFound as exc:
            raise TimeAuthorityIntegrityError("policy history signer certificate lacks KeyUsage") from exc
        if not usage.digital_signature:
            _reject("policy history signer certificate must allow digitalSignature")
        algorithms = tuple(self.allowed_signature_algorithms)
        if (
            not algorithms
            or len(set(algorithms)) != len(algorithms)
            or any(not isinstance(item, str) or item not in _ALLOWED_SIGNATURES for item in algorithms)
        ):
            _reject("policy history authority algorithm allowlist is invalid")
        object.__setattr__(self, "effective_from", start)
        object.__setattr__(self, "effective_until", end)
        object.__setattr__(self, "allowed_signature_algorithms", algorithms)

    @property
    def certificate_sha256(self) -> str:
        return hashlib.sha256(self.signing_certificate_der).hexdigest()

    @property
    def signing_key_spki_sha256(self) -> str:
        certificate = _load_certificate(self.signing_certificate_der, "policy history signing certificate")
        raw = certificate.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        return hashlib.sha256(raw).hexdigest()

    @property
    def snapshot_digest(self) -> str:
        payload = {
            "authority_id": self.authority_id,
            "revision": self.revision,
            "effective_from": _time_text(self.effective_from),
            "effective_until": _time_text(self.effective_until),
            "certificate_sha256": self.certificate_sha256,
            "signing_key_spki_sha256": self.signing_key_spki_sha256,
            "allowed_signature_algorithms": list(self.allowed_signature_algorithms),
        }
        return hashlib.sha256(_canonical_json(payload)).hexdigest()

    def covers(self, instant: datetime) -> bool:
        value = _as_utc(instant, "authority coverage instant")
        return self.effective_from <= value < self.effective_until


@dataclass(frozen=True)
class TrustPolicySnapshotHistoryRecord:
    """One signed revision; raw canonical snapshot bytes are retained verbatim."""

    policy_id: str
    revision: int
    snapshot_bytes: bytes
    snapshot_sha256: str
    previous_record_digest: str | None
    recorded_at: datetime
    authority_id: str
    authority_revision: int
    authority_snapshot_digest: str
    signature_algorithm: str
    signature: bytes

    @property
    def record_digest(self) -> str:
        payload = trust_policy_snapshot_record_signing_bytes(self)
        return hashlib.sha256(payload + self.signature).hexdigest()


@dataclass(frozen=True)
class TrustPolicyHistoryAnchorCheckpoint:
    """Independently signed history bounds; caller must pin it out of band."""

    policy_id: str
    first_revision: int
    head_revision: int
    head_record_digest: str
    head_snapshot_sha256: str
    created_at: datetime
    authority_id: str
    authority_revision: int
    authority_snapshot_digest: str
    signature_algorithm: str
    signature: bytes

    @property
    def checkpoint_digest(self) -> str:
        payload = trust_policy_history_anchor_signing_bytes(self)
        return hashlib.sha256(payload + self.signature).hexdigest()


@dataclass(frozen=True)
class TrustPolicyHistoryVerificationResult:
    decision: TrustPolicyHistoryDecision
    status: TrustPolicyHistoryStatus
    policy_id: str
    observed_first_revision: int | None
    anchored_first_revision: int
    observed_head_revision: int | None
    anchored_head_revision: int
    observed_head_record_digest: str | None
    anchored_head_record_digest: str
    observed_snapshot_sha256: str | None
    anchored_snapshot_sha256: str
    verified_record_count: int
    authority_snapshot_digest: str
    mismatches: tuple[str, ...] = ()
    local_only: bool = True


def _reject(message: str) -> None:
    raise TimeAuthorityIntegrityError(message)


def _is_sha256(value: object) -> bool:
    return isinstance(value, str) and _SHA256_RE.fullmatch(value) is not None


def _as_utc(value: object, label: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        _reject(f"{label} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _time_text(value: datetime) -> str:
    return _as_utc(value, "timestamp").isoformat().replace("+00:00", "Z")


def _canonical_json(value: object) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise TimeAuthorityIntegrityError("canonical JSON serialization failed") from exc


def _load_certificate(raw: bytes, label: str) -> x509.Certificate:
    if type(raw) is not bytes or not raw:
        _reject(f"{label} must be immutable non-empty DER bytes")
    try:
        certificate = x509.load_der_x509_certificate(raw)
        if certificate.public_bytes(serialization.Encoding.DER) != raw:
            _reject(f"{label} is not canonical DER")
        return certificate
    except TimeAuthorityIntegrityError:
        raise
    except Exception as exc:
        raise TimeAuthorityIntegrityError(f"{label} could not be parsed") from exc


def _certificate_spki_sha256(certificate: x509.Certificate) -> str:
    raw = certificate.public_key().public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return hashlib.sha256(raw).hexdigest()


def _verify_signature(certificate: x509.Certificate, algorithm: str, signature: bytes, payload: bytes) -> None:
    key = certificate.public_key()
    try:
        if algorithm == "rsa-pkcs1v15-sha256":
            if not isinstance(key, rsa.RSAPublicKey) or key.key_size < 2048:
                _reject("policy history RSA signer must be at least 2048 bits")
            key.verify(signature, payload, padding.PKCS1v15(), hashes.SHA256())
        elif algorithm == "ecdsa-sha256":
            if not isinstance(key, ec.EllipticCurvePublicKey):
                _reject("policy history ECDSA algorithm does not match signer key")
            key.verify(signature, payload, ec.ECDSA(hashes.SHA256()))
        else:
            _reject("policy history signature algorithm is unsupported")
    except TimeAuthorityIntegrityError:
        raise
    except Exception as exc:
        raise TimeAuthorityIntegrityError("policy history signature verification failed") from exc


def _authority_certificate(authority: PolicyHistoryAuthoritySnapshot, at: datetime) -> x509.Certificate:
    instant = _as_utc(at, "signed record timestamp")
    if not authority.covers(instant):
        _reject("policy history authority snapshot does not cover signed timestamp")
    cert = _load_certificate(authority.signing_certificate_der, "policy history signing certificate")
    if cert.not_valid_before_utc > instant or cert.not_valid_after_utc < instant:
        _reject("policy history signer certificate is not valid at signed timestamp")
    return cert


def _snapshot_from_canonical_bytes(raw: bytes) -> TrustPolicySnapshot:
    if type(raw) is not bytes or not raw or len(raw) > _MAX_RECORD_BYTES:
        _reject("serialized TrustPolicySnapshot is missing or exceeds size limit")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TimeAuthorityIntegrityError("serialized TrustPolicySnapshot is not valid UTF-8 JSON") from exc
    if not isinstance(payload, dict):
        _reject("serialized TrustPolicySnapshot must be a JSON object")
    expected_keys = {
        "schema_version", "policy_id", "revision", "effective_from", "effective_until",
        "trust_anchors", "trust_anchor_sha256", "allowed_signature_hashes",
        "max_crl_bytes", "snapshot_digest",
    }
    if set(payload) != expected_keys or isinstance(payload["schema_version"], bool) or payload["schema_version"] != 1:
        _reject("serialized TrustPolicySnapshot schema or fields are invalid")
    anchors = payload["trust_anchors"]
    if not isinstance(anchors, list) or not anchors:
        _reject("serialized TrustPolicySnapshot trust_anchors are missing")
    der_values = []
    for item in anchors:
        if not isinstance(item, dict) or set(item) != {"der_base64", "sha256"}:
            _reject("serialized trust anchor entry is malformed")
        encoded, digest = item["der_base64"], item["sha256"]
        if not isinstance(encoded, str) or not _is_sha256(digest):
            _reject("serialized trust anchor base64 or SHA-256 is malformed")
        try:
            der = base64.b64decode(encoded, validate=True)
        except Exception as exc:
            raise TimeAuthorityIntegrityError("serialized trust anchor base64 is invalid") from exc
        if not der or hashlib.sha256(der).hexdigest() != digest:
            _reject("serialized trust anchor DER digest mismatch")
        der_values.append(der)

    def parse_time(value: object, label: str) -> datetime:
        if not isinstance(value, str) or not value.endswith("Z"):
            _reject(f"serialized {label} must be canonical UTC text")
        try:
            return datetime.fromisoformat(value[:-1] + "+00:00")
        except ValueError as exc:
            raise TimeAuthorityIntegrityError(f"serialized {label} is invalid") from exc

    if not isinstance(payload["trust_anchor_sha256"], list):
        _reject("serialized trust_anchor_sha256 must be a list")
    if not isinstance(payload["allowed_signature_hashes"], list) or any(
        not isinstance(item, str) for item in payload["allowed_signature_hashes"]
    ):
        _reject("serialized allowed_signature_hashes must be a string list")
    if isinstance(payload["max_crl_bytes"], bool) or not isinstance(payload["max_crl_bytes"], int):
        _reject("serialized max_crl_bytes must be an integer")
    if not _is_sha256(payload["snapshot_digest"]):
        _reject("serialized snapshot_digest is malformed")
    snapshot = TrustPolicySnapshot(
        policy_id=payload["policy_id"],
        revision=payload["revision"],
        effective_from=parse_time(payload["effective_from"], "effective_from"),
        effective_until=parse_time(payload["effective_until"], "effective_until"),
        trust_anchor_certificates_der=tuple(der_values),
        allowed_signature_hashes=tuple(payload["allowed_signature_hashes"]),
        max_crl_bytes=payload["max_crl_bytes"],
    )
    if list(snapshot.trust_anchor_sha256) != payload["trust_anchor_sha256"]:
        _reject("serialized trust anchor fingerprint set mismatch")
    if snapshot.snapshot_digest != payload["snapshot_digest"]:
        _reject("serialized TrustPolicySnapshot digest mismatch")
    if _policy_snapshot_bytes(snapshot) != raw:
        _reject("serialized TrustPolicySnapshot bytes are not canonical")
    return snapshot


def trust_policy_snapshot_record_signing_bytes(record: TrustPolicySnapshotHistoryRecord) -> bytes:
    if not isinstance(record, TrustPolicySnapshotHistoryRecord):
        _reject("TrustPolicySnapshotHistoryRecord is required")
    if not isinstance(record.policy_id, str) or not _ID_RE.fullmatch(record.policy_id):
        _reject("history record policy id is invalid")
    if isinstance(record.revision, bool) or not isinstance(record.revision, int) or record.revision < 1:
        _reject("history record revision must be positive")
    if type(record.snapshot_bytes) is not bytes or not record.snapshot_bytes:
        _reject("history record snapshot bytes are missing")
    if not _is_sha256(record.snapshot_sha256) or hashlib.sha256(record.snapshot_bytes).hexdigest() != record.snapshot_sha256:
        _reject("history record snapshot SHA-256 mismatch")
    if record.previous_record_digest is not None and not _is_sha256(record.previous_record_digest):
        _reject("previous history record digest is invalid")
    if not isinstance(record.authority_id, str) or not _ID_RE.fullmatch(record.authority_id):
        _reject("history record authority id is invalid")
    if isinstance(record.authority_revision, bool) or not isinstance(record.authority_revision, int) or record.authority_revision < 1:
        _reject("history record authority revision must be positive")
    if not _is_sha256(record.authority_snapshot_digest):
        _reject("history record authority snapshot digest is invalid")
    if not isinstance(record.signature_algorithm, str) or record.signature_algorithm not in _ALLOWED_SIGNATURES or type(record.signature) is not bytes or not record.signature:
        _reject("history record signature is missing or unsupported")
    payload = {
        "schema_version": 1,
        "record_type": "TRUST_POLICY_SNAPSHOT",
        "policy_id": record.policy_id,
        "revision": record.revision,
        "snapshot_sha256": record.snapshot_sha256,
        "previous_record_digest": record.previous_record_digest,
        "recorded_at": _time_text(record.recorded_at),
        "authority_id": record.authority_id,
        "authority_revision": record.authority_revision,
        "authority_snapshot_digest": record.authority_snapshot_digest,
        "signature_algorithm": record.signature_algorithm,
    }
    return _canonical_json(payload)


def trust_policy_history_anchor_signing_bytes(checkpoint: TrustPolicyHistoryAnchorCheckpoint) -> bytes:
    if not isinstance(checkpoint, TrustPolicyHistoryAnchorCheckpoint):
        _reject("TrustPolicyHistoryAnchorCheckpoint is required")
    if not isinstance(checkpoint.policy_id, str) or not _ID_RE.fullmatch(checkpoint.policy_id):
        _reject("checkpoint policy id is invalid")
    if (
        isinstance(checkpoint.first_revision, bool) or not isinstance(checkpoint.first_revision, int)
        or checkpoint.first_revision < 1
    ):
        _reject("checkpoint first revision must be positive")
    if (
        isinstance(checkpoint.head_revision, bool) or not isinstance(checkpoint.head_revision, int)
        or checkpoint.head_revision < checkpoint.first_revision
    ):
        _reject("checkpoint head revision is invalid")
    if not _is_sha256(checkpoint.head_record_digest) or not _is_sha256(checkpoint.head_snapshot_sha256):
        _reject("checkpoint head digest is invalid")
    if not isinstance(checkpoint.authority_id, str) or not _ID_RE.fullmatch(checkpoint.authority_id):
        _reject("checkpoint authority id is invalid")
    if isinstance(checkpoint.authority_revision, bool) or not isinstance(checkpoint.authority_revision, int) or checkpoint.authority_revision < 1:
        _reject("checkpoint authority revision must be positive")
    if not _is_sha256(checkpoint.authority_snapshot_digest):
        _reject("checkpoint authority snapshot digest is invalid")
    if not isinstance(checkpoint.signature_algorithm, str) or checkpoint.signature_algorithm not in _ALLOWED_SIGNATURES or type(checkpoint.signature) is not bytes or not checkpoint.signature:
        _reject("checkpoint signature is missing or unsupported")
    return _canonical_json({
        "schema_version": 1,
        "checkpoint_type": "TRUST_POLICY_HISTORY_HEAD",
        "policy_id": checkpoint.policy_id,
        "first_revision": checkpoint.first_revision,
        "head_revision": checkpoint.head_revision,
        "head_record_digest": checkpoint.head_record_digest,
        "head_snapshot_sha256": checkpoint.head_snapshot_sha256,
        "created_at": _time_text(checkpoint.created_at),
        "authority_id": checkpoint.authority_id,
        "authority_revision": checkpoint.authority_revision,
        "authority_snapshot_digest": checkpoint.authority_snapshot_digest,
        "signature_algorithm": checkpoint.signature_algorithm,
    })


def verify_trust_policy_snapshot_history(
    records: Sequence[TrustPolicySnapshotHistoryRecord],
    *,
    readback_snapshots: Mapping[int, bytes],
    trusted_checkpoint: TrustPolicyHistoryAnchorCheckpoint,
    authority_snapshot: PolicyHistoryAuthoritySnapshot,
) -> TrustPolicyHistoryVerificationResult:
    """Verify signed records, exact snapshot read-back, monotonic revisions and pinned chain bounds.

    The trusted checkpoint is expected to be supplied from an independent,
    rollback-resistant location. If the attacker can replace both records and
    this checkpoint with an older signed checkpoint, this local verifier alone
    cannot detect that coordinated rollback.
    """
    if not isinstance(trusted_checkpoint, TrustPolicyHistoryAnchorCheckpoint):
        _reject("a separately pinned TrustPolicyHistoryAnchorCheckpoint is required")
    if not isinstance(authority_snapshot, PolicyHistoryAuthoritySnapshot):
        _reject("a pinned PolicyHistoryAuthoritySnapshot is required")
    if not isinstance(records, (tuple, list)):
        _reject("history records must be an ordered tuple or list")
    if not isinstance(readback_snapshots, Mapping):
        _reject("readback_snapshots must be a revision-to-bytes mapping")
    if len(records) > _MAX_HISTORY_RECORDS:
        _reject("policy history exceeds the bounded local record count")
    if any(isinstance(key, bool) or not isinstance(key, int) or key < 1 for key in readback_snapshots):
        _reject("read-back revision keys must be positive integers")

    authority_digest = authority_snapshot.snapshot_digest
    checkpoint_payload = trust_policy_history_anchor_signing_bytes(trusted_checkpoint)
    if (
        trusted_checkpoint.authority_id != authority_snapshot.authority_id
        or trusted_checkpoint.authority_revision != authority_snapshot.revision
        or trusted_checkpoint.authority_snapshot_digest != authority_digest
        or trusted_checkpoint.signature_algorithm not in authority_snapshot.allowed_signature_algorithms
    ):
        return _failure(TrustPolicyHistoryStatus.AUTHORITY_MISMATCH, trusted_checkpoint, authority_snapshot)
    try:
        checkpoint_certificate = _authority_certificate(authority_snapshot, trusted_checkpoint.created_at)
        _verify_signature(checkpoint_certificate, trusted_checkpoint.signature_algorithm,
                          trusted_checkpoint.signature, checkpoint_payload)
    except TimeAuthorityIntegrityError:
        return _failure(TrustPolicyHistoryStatus.ANCHOR_SIGNATURE_INVALID, trusted_checkpoint, authority_snapshot)

    if not records:
        status = TrustPolicyHistoryStatus.REVISION_ROLLBACK if trusted_checkpoint.head_revision > 0 else TrustPolicyHistoryStatus.EMPTY_HISTORY
        return _failure(status, trusted_checkpoint, authority_snapshot)

    policy_id = trusted_checkpoint.policy_id
    verified_digests: list[str] = []
    seen_revisions: set[int] = set()
    previous_recorded_at: datetime | None = None
    observed_first: int | None = None
    observed_revision: int | None = None
    observed_record_digest: str | None = None
    observed_snapshot_sha256: str | None = None

    for index, record in enumerate(records):
        if not isinstance(record, TrustPolicySnapshotHistoryRecord):
            return _failure(TrustPolicyHistoryStatus.INVALID_INPUT, trusted_checkpoint, authority_snapshot,
                            observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
        if isinstance(record.revision, bool) or not isinstance(record.revision, int) or record.revision < 1:
            return _failure(TrustPolicyHistoryStatus.INVALID_INPUT, trusted_checkpoint, authority_snapshot,
                            observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
        if record.policy_id != policy_id:
            return _failure(TrustPolicyHistoryStatus.CHAIN_BROKEN, trusted_checkpoint, authority_snapshot,
                            observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
        if record.revision in seen_revisions:
            return _failure(TrustPolicyHistoryStatus.REVISION_DUPLICATE, trusted_checkpoint, authority_snapshot,
                            observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
        seen_revisions.add(record.revision)

        if index == 0:
            observed_first = record.revision
            if record.revision != trusted_checkpoint.first_revision:
                return _failure(TrustPolicyHistoryStatus.HISTORY_PREFIX_MISSING, trusted_checkpoint, authority_snapshot,
                                observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
            if record.previous_record_digest is not None:
                return _failure(TrustPolicyHistoryStatus.CHAIN_BROKEN, trusted_checkpoint, authority_snapshot,
                                observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
        else:
            previous = records[index - 1]
            if record.revision <= previous.revision:
                return _failure(TrustPolicyHistoryStatus.REVISION_ROLLBACK, trusted_checkpoint, authority_snapshot,
                                observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
            if record.revision != previous.revision + 1:
                return _failure(TrustPolicyHistoryStatus.REVISION_GAP, trusted_checkpoint, authority_snapshot,
                                observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
            if record.previous_record_digest != verified_digests[-1]:
                return _failure(TrustPolicyHistoryStatus.CHAIN_BROKEN, trusted_checkpoint, authority_snapshot,
                                observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))

        try:
            record_time = _as_utc(record.recorded_at, "history record recorded_at")
        except TimeAuthorityIntegrityError:
            return _failure(TrustPolicyHistoryStatus.TIME_ORDER_INVALID, trusted_checkpoint, authority_snapshot,
                            observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
        if previous_recorded_at is not None and record_time < previous_recorded_at:
            return _failure(TrustPolicyHistoryStatus.TIME_ORDER_INVALID, trusted_checkpoint, authority_snapshot,
                            observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
        previous_recorded_at = record_time

        if (
            record.authority_id != authority_snapshot.authority_id
            or record.authority_revision != authority_snapshot.revision
            or record.authority_snapshot_digest != authority_digest
            or record.signature_algorithm not in authority_snapshot.allowed_signature_algorithms
        ):
            return _failure(TrustPolicyHistoryStatus.AUTHORITY_MISMATCH, trusted_checkpoint, authority_snapshot,
                            observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))

        try:
            payload = trust_policy_snapshot_record_signing_bytes(record)
            signer = _authority_certificate(authority_snapshot, record.recorded_at)
            _verify_signature(signer, record.signature_algorithm, record.signature, payload)
        except TimeAuthorityIntegrityError:
            return _failure(TrustPolicyHistoryStatus.RECORD_SIGNATURE_INVALID, trusted_checkpoint, authority_snapshot,
                            observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))

        try:
            snapshot = _snapshot_from_canonical_bytes(record.snapshot_bytes)
        except TimeAuthorityIntegrityError:
            return _failure(TrustPolicyHistoryStatus.SNAPSHOT_INVALID, trusted_checkpoint, authority_snapshot,
                            observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
        if snapshot.policy_id != record.policy_id or snapshot.revision != record.revision:
            return _failure(TrustPolicyHistoryStatus.SNAPSHOT_INVALID, trusted_checkpoint, authority_snapshot,
                            observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))

        authority_spki = authority_snapshot.signing_key_spki_sha256
        anchor_spkis = set()
        for raw_anchor in snapshot.trust_anchor_certificates_der:
            anchor_spkis.add(_certificate_spki_sha256(_load_certificate(raw_anchor, "policy trust anchor")))
        if authority_spki in anchor_spkis:
            return _failure(TrustPolicyHistoryStatus.AUTHORITY_KEY_REUSED, trusted_checkpoint, authority_snapshot,
                            observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))

        if record.revision not in readback_snapshots:
            return _failure(TrustPolicyHistoryStatus.SNAPSHOT_MISSING, trusted_checkpoint, authority_snapshot,
                            observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
        readback = readback_snapshots[record.revision]
        if type(readback) is not bytes or readback != record.snapshot_bytes:
            return _failure(TrustPolicyHistoryStatus.SNAPSHOT_MUTATED, trusted_checkpoint, authority_snapshot,
                            observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
        if hashlib.sha256(readback).hexdigest() != record.snapshot_sha256:
            return _failure(TrustPolicyHistoryStatus.SNAPSHOT_MUTATED, trusted_checkpoint, authority_snapshot,
                            observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))

        record_digest = record.record_digest
        verified_digests.append(record_digest)
        observed_revision = record.revision
        observed_record_digest = record_digest
        observed_snapshot_sha256 = record.snapshot_sha256

    if previous_recorded_at is None or _as_utc(trusted_checkpoint.created_at, "checkpoint created_at") < previous_recorded_at:
        return _failure(TrustPolicyHistoryStatus.TIME_ORDER_INVALID, trusted_checkpoint, authority_snapshot,
                        observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
    if set(readback_snapshots) != seen_revisions:
        return _failure(TrustPolicyHistoryStatus.SNAPSHOT_SET_MISMATCH, trusted_checkpoint, authority_snapshot,
                        observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
    if observed_revision is None or observed_revision < trusted_checkpoint.head_revision:
        return _failure(TrustPolicyHistoryStatus.REVISION_ROLLBACK, trusted_checkpoint, authority_snapshot,
                        observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))
    if (
        observed_revision != trusted_checkpoint.head_revision
        or observed_record_digest != trusted_checkpoint.head_record_digest
        or observed_snapshot_sha256 != trusted_checkpoint.head_snapshot_sha256
    ):
        return _failure(TrustPolicyHistoryStatus.ANCHOR_HEAD_MISMATCH, trusted_checkpoint, authority_snapshot,
                        observed_first, observed_revision, observed_record_digest, observed_snapshot_sha256, len(verified_digests))

    return TrustPolicyHistoryVerificationResult(
        decision=TrustPolicyHistoryDecision.ACCEPT,
        status=TrustPolicyHistoryStatus.VERIFIED,
        policy_id=policy_id,
        observed_first_revision=observed_first,
        anchored_first_revision=trusted_checkpoint.first_revision,
        observed_head_revision=observed_revision,
        anchored_head_revision=trusted_checkpoint.head_revision,
        observed_head_record_digest=observed_record_digest,
        anchored_head_record_digest=trusted_checkpoint.head_record_digest,
        observed_snapshot_sha256=observed_snapshot_sha256,
        anchored_snapshot_sha256=trusted_checkpoint.head_snapshot_sha256,
        verified_record_count=len(verified_digests),
        authority_snapshot_digest=authority_digest,
        mismatches=(),
        local_only=True,
    )


def _failure(
    status: TrustPolicyHistoryStatus,
    checkpoint: TrustPolicyHistoryAnchorCheckpoint,
    authority: PolicyHistoryAuthoritySnapshot,
    observed_first: int | None = None,
    observed_revision: int | None = None,
    observed_record_digest: str | None = None,
    observed_snapshot_sha256: str | None = None,
    verified_count: int = 0,
) -> TrustPolicyHistoryVerificationResult:
    return TrustPolicyHistoryVerificationResult(
        decision=TrustPolicyHistoryDecision.QUARANTINE_REQUIRED,
        status=status,
        policy_id=checkpoint.policy_id,
        observed_first_revision=observed_first,
        anchored_first_revision=checkpoint.first_revision,
        observed_head_revision=observed_revision,
        anchored_head_revision=checkpoint.head_revision,
        observed_head_record_digest=observed_record_digest,
        anchored_head_record_digest=checkpoint.head_record_digest,
        observed_snapshot_sha256=observed_snapshot_sha256,
        anchored_snapshot_sha256=checkpoint.head_snapshot_sha256,
        verified_record_count=verified_count,
        authority_snapshot_digest=authority.snapshot_digest,
        mismatches=(status.value,),
        local_only=True,
    )


__all__ = [
    "PolicyHistoryAuthoritySnapshot",
    "TrustPolicySnapshotHistoryRecord",
    "TrustPolicyHistoryAnchorCheckpoint",
    "TrustPolicyHistoryStatus",
    "TrustPolicyHistoryDecision",
    "TrustPolicyHistoryVerificationResult",
    "trust_policy_snapshot_record_signing_bytes",
    "trust_policy_history_anchor_signing_bytes",
    "verify_trust_policy_snapshot_history",
]
