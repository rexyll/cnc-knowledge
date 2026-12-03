#!/usr/bin/env python3
"""Offline OTR threshold approval for a verified Recovery Root backup.

This module verifies an approval declaration; it does not hold or use OTR
private keys, persist the OTR approval journal, encrypt snapshots, provide WORM,
or execute a restore. The caller must supply the independently pinned OTR
root set, immutable approval policy digest, trusted UTC value, and exact
approval sequence/predecessor/digest from an external OTR control plane.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from scripts.spare_parts_provider_grant_floor_witness_external_trust_pin_bundle import (
    TrustRootPinSet,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_backup import (
    RecoveryRootBackupVerificationReport,
)

_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_B64_RE = re.compile(r"[A-Za-z0-9+/]+={0,2}\Z")
_UTC_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")
_ZERO = "0" * 64

_APPROVAL_FORMAT = "cnc-recovery-root-backup-otr-approval-v1"
_APPROVAL_DIGEST_DOMAIN = b"cnc-recovery-root-backup-otr-approval-digest-v1\x00"
_APPROVAL_SIGNATURE_DOMAIN = b"cnc-recovery-root-backup-otr-approval-signature-v1\x00"
_POLICY_DOMAIN = b"cnc-recovery-root-backup-otr-approval-policy-v1\x00"
_NAMESPACE_HEADS_DOMAIN = b"cnc-recovery-root-backup-namespace-heads-v1\x00"
_APPROVAL_BODY_FIELDS = frozenset({
    "format",
    "approval_id",
    "approval_sequence",
    "previous_approval_digest",
    "purpose",
    "approval_policy_id",
    "approval_policy_revision",
    "approval_policy_digest",
    "otr_authority_id",
    "otr_cluster_id",
    "otr_root_set_revision",
    "otr_root_set_digest",
    "requested_by",
    "change_ticket_id",
    "issued_at_utc",
    "not_before_utc",
    "expires_at_utc",
    "backup_id",
    "manifest_digest",
    "previous_manifest_digest",
    "root_id",
    "root_signing_key_id",
    "root_public_key_sha256",
    "snapshot_sha256",
    "namespace_heads_digest",
})
_ENVELOPE_FIELDS = frozenset({"body", "approval_digest", "signatures"})


class RecoveryRootBackupOtrApprovalError(ValueError):
    """OTR approval declaration failed closed."""


@dataclass(frozen=True)
class RecoveryRootBackupApprovalPolicy:
    """Out-of-band immutable policy for the backup-archive approval purpose."""

    policy_id: str
    revision: int
    minimum_signatures: int
    max_validity_seconds: int
    purpose: str = "BACKUP_ARCHIVE"
    require_requester_exclusion: bool = True

    def __post_init__(self) -> None:
        _identity(self.policy_id, "policy_id")
        _integer(self.revision, "policy_revision", 1)
        _integer(self.minimum_signatures, "minimum_signatures", 1)
        _integer(self.max_validity_seconds, "max_validity_seconds", 1)
        if self.purpose != "BACKUP_ARCHIVE":
            raise RecoveryRootBackupOtrApprovalError("APPROVAL_POLICY_PURPOSE_UNSUPPORTED")
        if not isinstance(self.require_requester_exclusion, bool):
            raise RecoveryRootBackupOtrApprovalError("REQUESTER_EXCLUSION_POLICY_INVALID")

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": "cnc-recovery-root-backup-otr-approval-policy-v1",
            "policy_id": self.policy_id,
            "revision": self.revision,
            "minimum_signatures": self.minimum_signatures,
            "max_validity_seconds": self.max_validity_seconds,
            "purpose": self.purpose,
            "require_requester_exclusion": self.require_requester_exclusion,
        }

    @property
    def digest(self) -> str:
        return hashlib.sha256(
            _POLICY_DOMAIN + _canonical(self.to_dict())
        ).hexdigest()


@dataclass(frozen=True)
class RecoveryRootBackupOtrApprovalReport:
    approval_id: str
    approval_sequence: int
    approval_digest: str
    previous_approval_digest: str
    purpose: str
    policy_id: str
    policy_revision: int
    policy_digest: str
    otr_authority_id: str
    otr_root_set_revision: int
    otr_root_set_digest: str
    backup_id: str
    manifest_digest: str
    snapshot_sha256: str
    namespace_heads_digest: str
    requested_by: str
    change_ticket_id: str
    approver_member_ids: tuple[str, ...]
    required_signatures: int
    issued_at_utc: str
    expires_at_utc: str
    trusted_now_utc: str
    verified: bool = True
    restore_authorized: bool = False


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise RecoveryRootBackupOtrApprovalError(f"{field.upper()}_INVALID")
    return value


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise RecoveryRootBackupOtrApprovalError(f"{field.upper()}_INVALID")
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _DIGEST_RE.fullmatch(value):
        raise RecoveryRootBackupOtrApprovalError(f"{field.upper()}_INVALID")
    return value


def _canonical(value: Any) -> bytes:
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError) as exc:
        raise RecoveryRootBackupOtrApprovalError("CANONICAL_JSON_ENCODING_FAILED") from exc


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise RecoveryRootBackupOtrApprovalError("DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def _decode_envelope(value: Mapping[str, Any] | bytes | str) -> dict[str, Any]:
    if isinstance(value, Mapping):
        envelope = dict(value)
    elif isinstance(value, bytes):
        try:
            envelope = json.loads(value.decode("utf-8"), object_pairs_hook=_unique_pairs)
        except RecoveryRootBackupOtrApprovalError:
            raise
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise RecoveryRootBackupOtrApprovalError("APPROVAL_JSON_INVALID") from exc
        if not isinstance(envelope, dict) or _canonical(envelope) != value:
            raise RecoveryRootBackupOtrApprovalError("APPROVAL_NOT_CANONICAL")
    elif isinstance(value, str):
        raw = value.encode("utf-8")
        try:
            envelope = json.loads(value, object_pairs_hook=_unique_pairs)
        except RecoveryRootBackupOtrApprovalError:
            raise
        except json.JSONDecodeError as exc:
            raise RecoveryRootBackupOtrApprovalError("APPROVAL_JSON_INVALID") from exc
        if not isinstance(envelope, dict) or _canonical(envelope) != raw:
            raise RecoveryRootBackupOtrApprovalError("APPROVAL_NOT_CANONICAL")
    else:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_ENVELOPE_TYPE_INVALID")
    if not isinstance(envelope, dict) or set(envelope) != _ENVELOPE_FIELDS:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_ENVELOPE_FIELDS_INVALID")
    return envelope


def _parse_utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not _UTC_RE.fullmatch(value):
        raise RecoveryRootBackupOtrApprovalError(f"{field.upper()}_INVALID")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError as exc:
        raise RecoveryRootBackupOtrApprovalError(f"{field.upper()}_INVALID") from exc
    return parsed.replace(tzinfo=timezone.utc)


def _verified_backup(report: RecoveryRootBackupVerificationReport) -> None:
    if not isinstance(report, RecoveryRootBackupVerificationReport):
        raise RecoveryRootBackupOtrApprovalError("VERIFIED_BACKUP_REPORT_REQUIRED")
    if report.read_only is not True or report.restore_performed is not False:
        raise RecoveryRootBackupOtrApprovalError("BACKUP_REPORT_NOT_READ_ONLY_VERIFIED")
    for field in (
        "backup_id", "root_id", "root_signing_key_id",
    ):
        _identity(getattr(report, field), field)
    for field in (
        "manifest_digest", "previous_manifest_digest",
        "root_public_key_sha256", "snapshot_sha256",
    ):
        _digest(getattr(report, field), field)
    if not report.namespace_heads:
        raise RecoveryRootBackupOtrApprovalError("VERIFIED_BACKUP_HAS_NO_NAMESPACE_HEADS")


def _namespace_heads_digest(report: RecoveryRootBackupVerificationReport) -> str:
    heads: list[dict[str, Any]] = []
    for item in report.namespace_heads:
        if not hasattr(item, "to_dict"):
            raise RecoveryRootBackupOtrApprovalError("BACKUP_NAMESPACE_HEAD_INVALID")
        value = item.to_dict()
        if not isinstance(value, dict):
            raise RecoveryRootBackupOtrApprovalError("BACKUP_NAMESPACE_HEAD_INVALID")
        heads.append(value)
    heads.sort(key=lambda item: (item["witness_id"], item["namespace_id"]))
    return hashlib.sha256(
        _NAMESPACE_HEADS_DOMAIN + _canonical({"namespace_heads": heads})
    ).hexdigest()


def _validate_policy_and_root_set(
    root_set: TrustRootPinSet,
    policy: RecoveryRootBackupApprovalPolicy,
    *,
    expected_otr_root_set_digest: str,
    expected_policy_digest: str,
) -> tuple[str, str]:
    if not isinstance(root_set, TrustRootPinSet):
        raise RecoveryRootBackupOtrApprovalError("OUT_OF_BAND_OTR_ROOT_SET_REQUIRED")
    if not isinstance(policy, RecoveryRootBackupApprovalPolicy):
        raise RecoveryRootBackupOtrApprovalError("OUT_OF_BAND_APPROVAL_POLICY_REQUIRED")
    root_digest = _digest(root_set.digest, "otr_root_set_digest")
    policy_digest = _digest(policy.digest, "approval_policy_digest")
    if root_digest != _digest(expected_otr_root_set_digest, "expected_otr_root_set_digest"):
        raise RecoveryRootBackupOtrApprovalError("OUT_OF_BAND_OTR_ROOT_SET_DIGEST_MISMATCH")
    if policy_digest != _digest(expected_policy_digest, "expected_policy_digest"):
        raise RecoveryRootBackupOtrApprovalError("OUT_OF_BAND_APPROVAL_POLICY_DIGEST_MISMATCH")
    if policy.minimum_signatures < root_set.threshold:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_THRESHOLD_BELOW_OTR_ROOT_THRESHOLD")
    if policy.minimum_signatures > len(root_set.members):
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_THRESHOLD_EXCEEDS_OTR_MEMBER_SET")
    return root_digest, policy_digest


def recovery_root_backup_otr_approval_signing_bytes(body: Mapping[str, Any]) -> bytes:
    """Return the exact domain-separated bytes each offline OTR member signs."""
    if not isinstance(body, Mapping) or set(body) != _APPROVAL_BODY_FIELDS:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_BODY_FIELDS_INVALID")
    if body.get("format") != _APPROVAL_FORMAT:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_FORMAT_INVALID")
    return _APPROVAL_SIGNATURE_DOMAIN + _canonical(dict(body))


def recovery_root_backup_otr_approval_digest(body: Mapping[str, Any]) -> str:
    """Compute the digest that the independent OTR approval journal must pin."""
    if not isinstance(body, Mapping) or set(body) != _APPROVAL_BODY_FIELDS:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_BODY_FIELDS_INVALID")
    if body.get("format") != _APPROVAL_FORMAT:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_FORMAT_INVALID")
    return hashlib.sha256(
        _APPROVAL_DIGEST_DOMAIN + _canonical(dict(body))
    ).hexdigest()


def build_recovery_root_backup_otr_approval_body(
    backup_report: RecoveryRootBackupVerificationReport,
    *,
    otr_root_set: TrustRootPinSet,
    approval_policy: RecoveryRootBackupApprovalPolicy,
    approval_id: str,
    approval_sequence: int,
    previous_approval_digest: str,
    requested_by: str,
    change_ticket_id: str,
    issued_at_utc: str,
    not_before_utc: str,
    expires_at_utc: str,
) -> dict[str, Any]:
    """Build the canonical approval body; actual signatures stay with OTR members."""
    _verified_backup(backup_report)
    if not isinstance(otr_root_set, TrustRootPinSet):
        raise RecoveryRootBackupOtrApprovalError("OUT_OF_BAND_OTR_ROOT_SET_REQUIRED")
    if not isinstance(approval_policy, RecoveryRootBackupApprovalPolicy):
        raise RecoveryRootBackupOtrApprovalError("OUT_OF_BAND_APPROVAL_POLICY_REQUIRED")
    if (
        approval_policy.minimum_signatures < otr_root_set.threshold
        or approval_policy.minimum_signatures > len(otr_root_set.members)
    ):
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_THRESHOLD_INVALID")
    issued = _parse_utc(issued_at_utc, "issued_at_utc")
    not_before = _parse_utc(not_before_utc, "not_before_utc")
    expires = _parse_utc(expires_at_utc, "expires_at_utc")
    if not issued <= not_before < expires:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_TIME_WINDOW_INVALID")
    if (expires - not_before).total_seconds() > approval_policy.max_validity_seconds:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_VALIDITY_EXCEEDS_POLICY")
    body = {
        "format": _APPROVAL_FORMAT,
        "approval_id": _identity(approval_id, "approval_id"),
        "approval_sequence": _integer(approval_sequence, "approval_sequence", 1),
        "previous_approval_digest": _digest(previous_approval_digest, "previous_approval_digest"),
        "purpose": approval_policy.purpose,
        "approval_policy_id": approval_policy.policy_id,
        "approval_policy_revision": approval_policy.revision,
        "approval_policy_digest": approval_policy.digest,
        "otr_authority_id": otr_root_set.authority_id,
        "otr_cluster_id": otr_root_set.cluster_id,
        "otr_root_set_revision": otr_root_set.root_set_revision,
        "otr_root_set_digest": otr_root_set.digest,
        "requested_by": _identity(requested_by, "requested_by"),
        "change_ticket_id": _identity(change_ticket_id, "change_ticket_id"),
        "issued_at_utc": issued_at_utc,
        "not_before_utc": not_before_utc,
        "expires_at_utc": expires_at_utc,
        "backup_id": backup_report.backup_id,
        "manifest_digest": backup_report.manifest_digest,
        "previous_manifest_digest": backup_report.previous_manifest_digest,
        "root_id": backup_report.root_id,
        "root_signing_key_id": backup_report.root_signing_key_id,
        "root_public_key_sha256": backup_report.root_public_key_sha256,
        "snapshot_sha256": backup_report.snapshot_sha256,
        "namespace_heads_digest": _namespace_heads_digest(backup_report),
    }
    recovery_root_backup_otr_approval_signing_bytes(body)
    return body


def verify_recovery_root_backup_otr_approval(
    value: Mapping[str, Any] | bytes | str,
    backup_report: RecoveryRootBackupVerificationReport,
    *,
    otr_root_set: TrustRootPinSet,
    approval_policy: RecoveryRootBackupApprovalPolicy,
    expected_otr_root_set_digest: str,
    expected_policy_digest: str,
    expected_approval_digest: str,
    expected_approval_sequence: int,
    expected_previous_approval_digest: str,
    trusted_now_utc: str,
) -> RecoveryRootBackupOtrApprovalReport:
    """Verify a threshold-signed approval against independently pinned state.

    This must be called only after verify_recovery_root_backup() has validated
    the snapshot and its single-manifest signature. Approval sequence,
    predecessor, final digest, root set, policy digest and trusted UTC must be
    obtained independently of the backup directory and approval envelope.
    """
    _verified_backup(backup_report)
    root_set_digest, policy_digest = _validate_policy_and_root_set(
        otr_root_set,
        approval_policy,
        expected_otr_root_set_digest=expected_otr_root_set_digest,
        expected_policy_digest=expected_policy_digest,
    )
    expected_sequence = _integer(expected_approval_sequence, "expected_approval_sequence", 1)
    expected_previous = _digest(expected_previous_approval_digest, "expected_previous_approval_digest")
    expected_digest = _digest(expected_approval_digest, "expected_approval_digest")
    now = _parse_utc(trusted_now_utc, "trusted_now_utc")

    envelope = _decode_envelope(value)
    body = envelope["body"]
    if not isinstance(body, dict) or set(body) != _APPROVAL_BODY_FIELDS:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_BODY_FIELDS_INVALID")
    if body["format"] != _APPROVAL_FORMAT:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_FORMAT_INVALID")

    approval_id = _identity(body["approval_id"], "approval_id")
    sequence = _integer(body["approval_sequence"], "approval_sequence", 1)
    previous = _digest(body["previous_approval_digest"], "previous_approval_digest")
    if sequence != expected_sequence:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_SEQUENCE_MISMATCH")
    if previous != expected_previous:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_PREDECESSOR_MISMATCH")

    if body["purpose"] != approval_policy.purpose:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_PURPOSE_MISMATCH")
    if (
        body["approval_policy_id"] != approval_policy.policy_id
        or body["approval_policy_revision"] != approval_policy.revision
        or body["approval_policy_digest"] != policy_digest
    ):
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_POLICY_MISMATCH")
    if (
        body["otr_authority_id"] != otr_root_set.authority_id
        or body["otr_cluster_id"] != otr_root_set.cluster_id
        or body["otr_root_set_revision"] != otr_root_set.root_set_revision
        or body["otr_root_set_digest"] != root_set_digest
    ):
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_OTR_ROOT_SET_MISMATCH")

    comparisons = {
        "backup_id": backup_report.backup_id,
        "manifest_digest": backup_report.manifest_digest,
        "previous_manifest_digest": backup_report.previous_manifest_digest,
        "root_id": backup_report.root_id,
        "root_signing_key_id": backup_report.root_signing_key_id,
        "root_public_key_sha256": backup_report.root_public_key_sha256,
        "snapshot_sha256": backup_report.snapshot_sha256,
        "namespace_heads_digest": _namespace_heads_digest(backup_report),
    }
    for field, expected in comparisons.items():
        actual = body[field]
        if field.endswith("_digest") or field.endswith("_sha256"):
            _digest(actual, field)
        elif field in {"backup_id", "root_id", "root_signing_key_id"}:
            _identity(actual, field)
        if actual != expected:
            raise RecoveryRootBackupOtrApprovalError(f"APPROVAL_BACKUP_BINDING_MISMATCH:{field}")

    issued = _parse_utc(body["issued_at_utc"], "issued_at_utc")
    not_before = _parse_utc(body["not_before_utc"], "not_before_utc")
    expires = _parse_utc(body["expires_at_utc"], "expires_at_utc")
    if not issued <= not_before < expires:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_TIME_WINDOW_INVALID")
    if (expires - not_before).total_seconds() > approval_policy.max_validity_seconds:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_VALIDITY_EXCEEDS_POLICY")
    if now < issued or now < not_before:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_NOT_YET_VALID")
    if now >= expires:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_EXPIRED")

    calculated_digest = recovery_root_backup_otr_approval_digest(body)
    envelope_digest = _digest(envelope["approval_digest"], "approval_digest")
    if envelope_digest != calculated_digest:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_DIGEST_MISMATCH")
    if calculated_digest != expected_digest:
        raise RecoveryRootBackupOtrApprovalError("OUT_OF_BAND_APPROVAL_DIGEST_MISMATCH")

    signatures = envelope["signatures"]
    if not isinstance(signatures, list) or not signatures:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_SIGNATURES_REQUIRED")
    members = {member.member_id: member for member in otr_root_set.members}
    seen: set[str] = set()
    accepted: list[str] = []
    sign_bytes = recovery_root_backup_otr_approval_signing_bytes(body)
    for entry in signatures:
        if not isinstance(entry, Mapping) or set(entry) != {"member_id", "signature_base64"}:
            raise RecoveryRootBackupOtrApprovalError("APPROVAL_SIGNATURE_ENTRY_FIELDS_INVALID")
        member_id = _identity(entry["member_id"], "member_id")
        if member_id in seen:
            raise RecoveryRootBackupOtrApprovalError("APPROVAL_DUPLICATE_SIGNER")
        seen.add(member_id)
        member = members.get(member_id)
        if member is None:
            raise RecoveryRootBackupOtrApprovalError("APPROVAL_UNKNOWN_SIGNER")
        signature_text = entry["signature_base64"]
        if not isinstance(signature_text, str) or not _B64_RE.fullmatch(signature_text):
            raise RecoveryRootBackupOtrApprovalError("APPROVAL_SIGNATURE_ENCODING_INVALID")
        try:
            signature = base64.b64decode(signature_text, validate=True)
            if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != signature_text:
                raise ValueError("noncanonical signature")
            Ed25519PublicKey.from_public_bytes(member.public_key).verify(signature, sign_bytes)
        except (ValueError, InvalidSignature) as exc:
            raise RecoveryRootBackupOtrApprovalError("APPROVAL_SIGNATURE_INVALID") from exc
        accepted.append(member_id)

    if approval_policy.require_requester_exclusion:
        requester = _identity(body["requested_by"], "requested_by")
        if requester in seen:
            raise RecoveryRootBackupOtrApprovalError("APPROVAL_REQUESTER_CANNOT_APPROVE")
    if len(accepted) < approval_policy.minimum_signatures:
        raise RecoveryRootBackupOtrApprovalError("APPROVAL_SIGNATURE_THRESHOLD_NOT_MET")
    if len(accepted) < otr_root_set.threshold:
        raise RecoveryRootBackupOtrApprovalError("OTR_ROOT_THRESHOLD_NOT_MET")

    return RecoveryRootBackupOtrApprovalReport(
        approval_id=approval_id,
        approval_sequence=sequence,
        approval_digest=calculated_digest,
        previous_approval_digest=previous,
        purpose=approval_policy.purpose,
        policy_id=approval_policy.policy_id,
        policy_revision=approval_policy.revision,
        policy_digest=policy_digest,
        otr_authority_id=otr_root_set.authority_id,
        otr_root_set_revision=otr_root_set.root_set_revision,
        otr_root_set_digest=root_set_digest,
        backup_id=backup_report.backup_id,
        manifest_digest=backup_report.manifest_digest,
        snapshot_sha256=backup_report.snapshot_sha256,
        namespace_heads_digest=comparisons["namespace_heads_digest"],
        requested_by=body["requested_by"],
        change_ticket_id=_identity(body["change_ticket_id"], "change_ticket_id"),
        approver_member_ids=tuple(sorted(accepted)),
        required_signatures=approval_policy.minimum_signatures,
        issued_at_utc=body["issued_at_utc"],
        expires_at_utc=body["expires_at_utc"],
        trusted_now_utc=trusted_now_utc,
    )
