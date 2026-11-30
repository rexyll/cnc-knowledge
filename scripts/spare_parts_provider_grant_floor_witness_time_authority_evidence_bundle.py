#!/usr/bin/env python3
"""Local-only raw evidence bundle integrity checks for Round111-TAI-05.

This module packages original evidence bytes in immutable in-memory records,
computes a deterministic manifest digest, and verifies an independently
supplied read-back mapping byte-for-byte. It performs no filesystem, network,
PKI, TSA, provider, or durable-storage operations.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import timezone
from typing import Final

from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    TimeAuthorityIntegrityError,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_revocation import (
    TrustPolicySnapshot,
)

_SCHEMA_VERSION: Final[int] = 1
_MAX_REQUEST_BYTES: Final[int] = 64 * 1024
_MAX_CERTIFICATE_BYTES: Final[int] = 1024 * 1024
_MAX_TOKEN_BYTES: Final[int] = 4 * 1024 * 1024
_MAX_CRL_BYTES: Final[int] = 4 * 1024 * 1024
_MAX_OCSP_RESPONSE_BYTES: Final[int] = 4 * 1024 * 1024
_MAX_POLICY_SNAPSHOT_BYTES: Final[int] = 24 * 1024 * 1024
_MAX_BUNDLE_BYTES: Final[int] = 40 * 1024 * 1024
_BUNDLE_ID_RE: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256_RE: Final[re.Pattern[str]] = re.compile(r"[0-9a-f]{64}\Z")

_MEDIA_TYPES: Final[dict[str, str]] = {
    "timestamp_request.der": "application/timestamp-query",
    "timestamp_token.der": "application/timestamp-reply",
    "tsa_signer_certificate.der": "application/pkix-cert",
    "issuer_certificate.der": "application/pkix-cert",
    "trust_policy_snapshot.json": "application/json",
    "crl.der": "application/pkix-crl",
    "ocsp_request.der": "application/ocsp-request",
    "ocsp_response.der": "application/ocsp-response",
}
_ARTIFACT_LIMITS: Final[dict[str, int]] = {
    "timestamp_request.der": _MAX_REQUEST_BYTES,
    "timestamp_token.der": _MAX_TOKEN_BYTES,
    "tsa_signer_certificate.der": _MAX_CERTIFICATE_BYTES,
    "issuer_certificate.der": _MAX_CERTIFICATE_BYTES,
    "trust_policy_snapshot.json": _MAX_POLICY_SNAPSHOT_BYTES,
    "crl.der": _MAX_CRL_BYTES,
    "ocsp_request.der": _MAX_REQUEST_BYTES,
    "ocsp_response.der": _MAX_OCSP_RESPONSE_BYTES,
}
_REQUIRED_ARTIFACTS: Final[frozenset[str]] = frozenset(
    {
        "timestamp_request.der",
        "timestamp_token.der",
        "tsa_signer_certificate.der",
        "issuer_certificate.der",
        "trust_policy_snapshot.json",
    }
)


def _reject(message: str) -> None:
    raise TimeAuthorityIntegrityError(message)


def _canonical_json_bytes(value: object) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise TimeAuthorityIntegrityError("evidence bundle manifest is not canonical JSON") from exc


def _utc_text(value) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        _reject("trust policy snapshot contains a naive timestamp")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _policy_snapshot_bytes(trust_policy: TrustPolicySnapshot) -> bytes:
    if not isinstance(trust_policy, TrustPolicySnapshot):
        _reject("an immutable TrustPolicySnapshot is required")
    try:
        anchors = [
            {
                "der_base64": base64.b64encode(raw).decode("ascii"),
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
            for raw in trust_policy.trust_anchor_certificates_der
        ]
        payload = {
            "schema_version": _SCHEMA_VERSION,
            "policy_id": trust_policy.policy_id,
            "revision": trust_policy.revision,
            "effective_from": _utc_text(trust_policy.effective_from),
            "effective_until": _utc_text(trust_policy.effective_until),
            "trust_anchors": anchors,
            "trust_anchor_sha256": list(trust_policy.trust_anchor_sha256),
            "allowed_signature_hashes": list(trust_policy.allowed_signature_hashes),
            "max_crl_bytes": trust_policy.max_crl_bytes,
            "snapshot_digest": trust_policy.snapshot_digest,
        }
    except TimeAuthorityIntegrityError:
        raise
    except Exception as exc:
        raise TimeAuthorityIntegrityError("TrustPolicySnapshot could not be serialized") from exc
    encoded = _canonical_json_bytes(payload)
    if not encoded or len(encoded) > _MAX_POLICY_SNAPSHOT_BYTES:
        _reject("serialized TrustPolicySnapshot exceeds the local size limit")
    return encoded


def _validate_bundle_id(bundle_id: object) -> str:
    if not isinstance(bundle_id, str) or not _BUNDLE_ID_RE.fullmatch(bundle_id):
        _reject("bundle_id must be 1..128 safe ASCII identifier characters")
    return bundle_id


def _make_artifact(name: str, raw_bytes: object) -> "EvidenceArtifact":
    if name not in _MEDIA_TYPES:
        _reject(f"unsupported evidence artifact name: {name!r}")
    if type(raw_bytes) is not bytes or not raw_bytes:
        _reject(f"{name} must be non-empty immutable bytes")
    if len(raw_bytes) > _ARTIFACT_LIMITS[name]:
        _reject(f"{name} exceeds the local artifact size limit")
    return EvidenceArtifact(
        name=name,
        media_type=_MEDIA_TYPES[name],
        sha256=hashlib.sha256(raw_bytes).hexdigest(),
        size_bytes=len(raw_bytes),
        raw_bytes=raw_bytes,
    )


def _manifest_payload(
    *,
    bundle_id: str,
    schema_version: int,
    policy_id: str,
    policy_revision: int,
    policy_digest: str,
    artifacts: tuple["EvidenceArtifact", ...],
) -> dict[str, object]:
    return {
        "bundle_id": bundle_id,
        "schema_version": schema_version,
        "trust_policy": {
            "policy_id": policy_id,
            "revision": policy_revision,
            "snapshot_digest": policy_digest,
        },
        "artifacts": [
            {
                "name": artifact.name,
                "media_type": artifact.media_type,
                "size_bytes": artifact.size_bytes,
                "sha256": artifact.sha256,
            }
            for artifact in artifacts
        ],
    }


def _calculate_bundle_digest(
    *,
    bundle_id: str,
    schema_version: int,
    policy_id: str,
    policy_revision: int,
    policy_digest: str,
    artifacts: tuple["EvidenceArtifact", ...],
) -> str:
    canonical = _canonical_json_bytes(
        _manifest_payload(
            bundle_id=bundle_id,
            schema_version=schema_version,
            policy_id=policy_id,
            policy_revision=policy_revision,
            policy_digest=policy_digest,
            artifacts=artifacts,
        )
    )
    return hashlib.sha256(canonical).hexdigest()


@dataclass(frozen=True)
class EvidenceArtifact:
    """One original artifact and its immutable content metadata."""

    name: str
    media_type: str
    sha256: str
    size_bytes: int
    raw_bytes: bytes = field(repr=False)


@dataclass(frozen=True)
class RevocationEvidenceBundle:
    """An immutable, deterministic in-memory evidence bundle."""

    bundle_id: str
    schema_version: int
    policy_id: str
    policy_revision: int
    policy_digest: str
    artifacts: tuple[EvidenceArtifact, ...]
    bundle_digest: str


@dataclass(frozen=True)
class EvidenceBundleVerificationResult:
    """Integrity result; not a timestamp, PKI, or storage durability verdict."""

    bundle_id: str
    bundle_digest: str
    policy_id: str
    policy_revision: int
    policy_digest: str
    artifact_sha256: tuple[tuple[str, str], ...]
    readback_verified: bool
    local_only: bool = True


def build_revocation_evidence_bundle(
    *,
    bundle_id: str,
    timestamp_request_der: bytes,
    timestamp_token_der: bytes,
    tsa_certificate_der: bytes,
    issuer_certificate_der: bytes,
    trust_policy: TrustPolicySnapshot,
    crl_der: bytes | None = None,
    ocsp_request_der: bytes | None = None,
    ocsp_response_der: bytes | None = None,
) -> RevocationEvidenceBundle:
    """Build a bounded bundle while retaining each original byte string.

    At least one revocation source (CRL or an OCSP request/response pair) is
    required. This function packages bytes; it does not parse or validate DER.
    """
    identifier = _validate_bundle_id(bundle_id)
    if not isinstance(trust_policy, TrustPolicySnapshot):
        _reject("an immutable TrustPolicySnapshot is required")
    if (ocsp_request_der is None) != (ocsp_response_der is None):
        _reject("OCSP request and response DER must be supplied together")
    if crl_der is None and ocsp_request_der is None:
        _reject("at least one CRL or complete OCSP evidence pair is required")

    values: list[tuple[str, object]] = [
        ("timestamp_request.der", timestamp_request_der),
        ("timestamp_token.der", timestamp_token_der),
        ("tsa_signer_certificate.der", tsa_certificate_der),
        ("issuer_certificate.der", issuer_certificate_der),
        ("trust_policy_snapshot.json", _policy_snapshot_bytes(trust_policy)),
    ]
    if crl_der is not None:
        values.append(("crl.der", crl_der))
    if ocsp_request_der is not None and ocsp_response_der is not None:
        values.extend(
            [
                ("ocsp_request.der", ocsp_request_der),
                ("ocsp_response.der", ocsp_response_der),
            ]
        )

    artifacts = tuple(sorted((_make_artifact(name, raw) for name, raw in values), key=lambda item: item.name))
    total_bytes = sum(item.size_bytes for item in artifacts)
    if total_bytes > _MAX_BUNDLE_BYTES:
        _reject("evidence bundle exceeds the total local size limit")
    digest = _calculate_bundle_digest(
        bundle_id=identifier,
        schema_version=_SCHEMA_VERSION,
        policy_id=trust_policy.policy_id,
        policy_revision=trust_policy.revision,
        policy_digest=trust_policy.snapshot_digest,
        artifacts=artifacts,
    )
    return RevocationEvidenceBundle(
        bundle_id=identifier,
        schema_version=_SCHEMA_VERSION,
        policy_id=trust_policy.policy_id,
        policy_revision=trust_policy.revision,
        policy_digest=trust_policy.snapshot_digest,
        artifacts=artifacts,
        bundle_digest=digest,
    )


def verify_revocation_evidence_bundle(
    bundle: RevocationEvidenceBundle,
    *,
    readback_artifacts: Mapping[str, bytes],
    trust_policy: TrustPolicySnapshot,
) -> EvidenceBundleVerificationResult:
    """Verify manifest, embedded bytes, policy snapshot, and external read-back.

    Any mismatch raises TimeAuthorityIntegrityError. Callers must treat that as
    QUARANTINE_REQUIRED; this pure function does not persist quarantine state.
    """
    if not isinstance(bundle, RevocationEvidenceBundle):
        _reject("RevocationEvidenceBundle is required")
    if not isinstance(trust_policy, TrustPolicySnapshot):
        _reject("an immutable TrustPolicySnapshot is required")
    if not isinstance(readback_artifacts, Mapping):
        _reject("readback_artifacts must be a mapping of artifact names to bytes")
    if isinstance(bundle.schema_version, bool) or bundle.schema_version != _SCHEMA_VERSION:
        _reject("unsupported evidence bundle schema version")
    identifier = _validate_bundle_id(bundle.bundle_id)
    if not isinstance(bundle.policy_id, str) or not bundle.policy_id:
        _reject("bundle TrustPolicySnapshot policy_id is invalid")
    if isinstance(bundle.policy_revision, bool) or not isinstance(bundle.policy_revision, int) or bundle.policy_revision < 1:
        _reject("bundle TrustPolicySnapshot revision is invalid")
    if (
        bundle.policy_id != trust_policy.policy_id
        or bundle.policy_revision != trust_policy.revision
        or bundle.policy_digest != trust_policy.snapshot_digest
    ):
        _reject("bundle TrustPolicySnapshot identity or digest mismatch")
    if not isinstance(bundle.policy_digest, str) or not _SHA256_RE.fullmatch(bundle.policy_digest):
        _reject("bundle TrustPolicySnapshot digest is malformed")
    if not isinstance(bundle.artifacts, tuple) or not bundle.artifacts:
        _reject("bundle artifacts must be a non-empty immutable tuple")

    names: list[str] = []
    total_bytes = 0
    for artifact in bundle.artifacts:
        if not isinstance(artifact, EvidenceArtifact):
            _reject("bundle contains an unsupported artifact record")
        if not isinstance(artifact.name, str) or artifact.name not in _MEDIA_TYPES:
            _reject(f"unsupported evidence artifact name: {artifact.name!r}")
        if artifact.media_type != _MEDIA_TYPES[artifact.name]:
            _reject(f"{artifact.name} media type mismatch")
        if type(artifact.raw_bytes) is not bytes or not artifact.raw_bytes:
            _reject(f"{artifact.name} embedded bytes are missing or mutable")
        if isinstance(artifact.size_bytes, bool) or not isinstance(artifact.size_bytes, int):
            _reject(f"{artifact.name} size metadata is invalid")
        if artifact.size_bytes != len(artifact.raw_bytes):
            _reject(f"{artifact.name} embedded size mismatch")
        if len(artifact.raw_bytes) > _ARTIFACT_LIMITS[artifact.name]:
            _reject(f"{artifact.name} exceeds the local artifact size limit")
        if not isinstance(artifact.sha256, str) or not _SHA256_RE.fullmatch(artifact.sha256):
            _reject(f"{artifact.name} SHA-256 metadata is malformed")
        actual_digest = hashlib.sha256(artifact.raw_bytes).hexdigest()
        if actual_digest != artifact.sha256:
            _reject(f"{artifact.name} embedded SHA-256 mismatch")
        names.append(artifact.name)
        total_bytes += artifact.size_bytes

    if len(set(names)) != len(names):
        _reject("bundle contains duplicate artifact names")
    if tuple(names) != tuple(sorted(names)):
        _reject("bundle artifacts are not in canonical name order")
    name_set = set(names)
    if not _REQUIRED_ARTIFACTS.issubset(name_set):
        _reject("bundle is missing one or more required artifacts")
    has_ocsp_request = "ocsp_request.der" in name_set
    has_ocsp_response = "ocsp_response.der" in name_set
    if has_ocsp_request != has_ocsp_response:
        _reject("bundle contains an incomplete OCSP request/response pair")
    if "crl.der" not in name_set and not has_ocsp_request:
        _reject("bundle contains no CRL or complete OCSP evidence pair")
    if total_bytes > _MAX_BUNDLE_BYTES:
        _reject("evidence bundle exceeds the total local size limit")

    artifacts = tuple(bundle.artifacts)
    policy_artifact = next(item for item in artifacts if item.name == "trust_policy_snapshot.json")
    expected_policy_bytes = _policy_snapshot_bytes(trust_policy)
    if policy_artifact.raw_bytes != expected_policy_bytes:
        _reject("serialized TrustPolicySnapshot artifact differs from supplied policy")

    expected_names = name_set
    actual_readback_names = set(readback_artifacts.keys())
    if actual_readback_names != expected_names:
        _reject("read-back artifact set does not exactly match the bundle manifest")
    for artifact in artifacts:
        readback = readback_artifacts[artifact.name]
        if type(readback) is not bytes:
            _reject(f"{artifact.name} read-back value must be immutable bytes")
        if len(readback) != artifact.size_bytes:
            _reject(f"{artifact.name} read-back size mismatch")
        if hashlib.sha256(readback).hexdigest() != artifact.sha256:
            _reject(f"{artifact.name} read-back SHA-256 mismatch")
        if readback != artifact.raw_bytes:
            _reject(f"{artifact.name} read-back bytes differ from original evidence")

    expected_bundle_digest = _calculate_bundle_digest(
        bundle_id=identifier,
        schema_version=bundle.schema_version,
        policy_id=bundle.policy_id,
        policy_revision=bundle.policy_revision,
        policy_digest=bundle.policy_digest,
        artifacts=artifacts,
    )
    if not isinstance(bundle.bundle_digest, str) or not _SHA256_RE.fullmatch(bundle.bundle_digest):
        _reject("bundle digest is malformed")
    if bundle.bundle_digest != expected_bundle_digest:
        _reject("bundle manifest digest mismatch")

    return EvidenceBundleVerificationResult(
        bundle_id=identifier,
        bundle_digest=expected_bundle_digest,
        policy_id=trust_policy.policy_id,
        policy_revision=trust_policy.revision,
        policy_digest=trust_policy.snapshot_digest,
        artifact_sha256=tuple((item.name, item.sha256) for item in artifacts),
        readback_verified=True,
        local_only=True,
    )


__all__ = [
    "EvidenceArtifact",
    "EvidenceBundleVerificationResult",
    "RevocationEvidenceBundle",
    "build_revocation_evidence_bundle",
    "verify_revocation_evidence_bundle",
]
