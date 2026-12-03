from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive import (
    StatusProofArchiveHead,
    StatusProofArchiveIntegrityError,
    StatusProofArchiveVerificationReport,
)

_ZERO = "0" * 64
_CHECKPOINT_FORMAT = "status-proof-archive-head-checkpoint/v1"
_CHECKPOINT_KIND = "STATUS_PROOF_ARCHIVE_HEAD"
_VOTE_FORMAT = "status-proof-archive-head-vote/v1"
_CERTIFICATE_FORMAT = "status-proof-archive-head-quorum-certificate/v1"
_CHECKPOINT_DOMAIN = b"MCA/CH17/STATUS-PROOF-ARCHIVE-HEAD/CHECKPOINT/v1\0"
_VOTE_DOMAIN = b"MCA/CH17/STATUS-PROOF-ARCHIVE-HEAD/VOTE/v1\0"
_CERTIFICATE_DOMAIN = b"MCA/CH17/STATUS-PROOF-ARCHIVE-HEAD/CERTIFICATE/v1\0"
_RETENTION_DOMAIN = b"MCA/CH17/STATUS-PROOF-ARCHIVE-HEAD/RETENTION/v1\0"


class StatusProofArchiveHeadQuorumError(RuntimeError):
    pass


class StatusProofArchiveHeadQuorumConflict(StatusProofArchiveHeadQuorumError):
    pass


class StatusProofArchiveHeadQuorumIntegrityError(StatusProofArchiveHeadQuorumError):
    pass


class StatusProofArchiveHeadQuorumUnavailable(StatusProofArchiveHeadQuorumError):
    pass


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 192:
        raise StatusProofArchiveHeadQuorumIntegrityError(f"{field.upper()}_INVALID")
    if any(ord(ch) < 0x21 or ord(ch) > 0x7E for ch in value):
        raise StatusProofArchiveHeadQuorumIntegrityError(f"{field.upper()}_INVALID")
    return value


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum or value > (1 << 63) - 1:
        raise StatusProofArchiveHeadQuorumIntegrityError(f"{field.upper()}_INVALID")
    return value


def _digest(value: Any, field: str, *, allow_zero: bool = True) -> str:
    if not isinstance(value, str) or len(value) != 64:
        raise StatusProofArchiveHeadQuorumIntegrityError(f"{field.upper()}_INVALID")
    try:
        decoded = bytes.fromhex(value)
    except ValueError as exc:
        raise StatusProofArchiveHeadQuorumIntegrityError(f"{field.upper()}_INVALID") from exc
    if len(decoded) != 32 or value != value.lower():
        raise StatusProofArchiveHeadQuorumIntegrityError(f"{field.upper()}_INVALID")
    if not allow_zero and value == _ZERO:
        raise StatusProofArchiveHeadQuorumIntegrityError(f"{field.upper()}_ZERO_FORBIDDEN")
    return value


def _canonical(value: Any) -> bytes:
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise StatusProofArchiveHeadQuorumIntegrityError("JCS_CANONICALIZATION_FAILED") from exc


def _domain_digest(domain: bytes, value: Mapping[str, Any]) -> str:
    return hashlib.sha256(domain + _canonical(dict(value))).hexdigest()


def _private_key(value: Ed25519PrivateKey | bytes) -> Ed25519PrivateKey:
    if isinstance(value, Ed25519PrivateKey):
        return value
    if isinstance(value, bytes) and len(value) == 32:
        return Ed25519PrivateKey.from_private_bytes(value)
    raise StatusProofArchiveHeadQuorumIntegrityError("ED25519_PRIVATE_KEY_INVALID")


def _raw_public_key(key: Ed25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _decode_object(value: Mapping[str, Any] | bytes | str, field: str) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    try:
        raw = value.encode("utf-8") if isinstance(value, str) else value
        parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (AttributeError, UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise StatusProofArchiveHeadQuorumIntegrityError(f"{field.upper()}_INVALID_JSON") from exc
    if not isinstance(parsed, dict):
        raise StatusProofArchiveHeadQuorumIntegrityError(f"{field.upper()}_MUST_BE_OBJECT")
    if not isinstance(raw, bytes) or _canonical(parsed) != raw:
        raise StatusProofArchiveHeadQuorumIntegrityError(f"{field.upper()}_NONCANONICAL_JSON")
    return parsed


@dataclass(frozen=True)
class StatusProofArchiveHeadQuorumMembership:
    membership_id: str
    membership_epoch: int
    member_public_keys: Mapping[str, bytes]
    threshold: int = 3

    def __post_init__(self) -> None:
        _identity(self.membership_id, "membership_id")
        _integer(self.membership_epoch, "membership_epoch", 1)
        if not isinstance(self.member_public_keys, Mapping) or len(self.member_public_keys) != 5:
            raise StatusProofArchiveHeadQuorumIntegrityError("ARCHIVE_QUORUM_REQUIRES_FIVE_MEMBERS")
        members: dict[str, bytes] = {}
        fingerprints: set[str] = set()
        for raw_id, raw_key in self.member_public_keys.items():
            member_id = _identity(raw_id, "member_id")
            if not isinstance(raw_key, bytes) or len(raw_key) != 32:
                raise StatusProofArchiveHeadQuorumIntegrityError("MEMBER_PUBLIC_KEY_INVALID")
            try:
                Ed25519PublicKey.from_public_bytes(raw_key)
            except ValueError as exc:
                raise StatusProofArchiveHeadQuorumIntegrityError("MEMBER_PUBLIC_KEY_INVALID") from exc
            fingerprint = hashlib.sha256(raw_key).hexdigest()
            if member_id in members or fingerprint in fingerprints:
                raise StatusProofArchiveHeadQuorumIntegrityError("DUPLICATE_QUORUM_MEMBER_OR_KEY")
            members[member_id] = raw_key
            fingerprints.add(fingerprint)
        if self.threshold != 3:
            raise StatusProofArchiveHeadQuorumIntegrityError("ARCHIVE_QUORUM_THRESHOLD_MUST_BE_3_OF_5")
        object.__setattr__(self, "member_public_keys", MappingProxyType(dict(sorted(members.items()))))

    @property
    def member_ids(self) -> tuple[str, ...]:
        return tuple(self.member_public_keys)

    def public_key(self, member_id: str) -> bytes:
        try:
            return self.member_public_keys[_identity(member_id, "member_id")]
        except KeyError as exc:
            raise StatusProofArchiveHeadQuorumIntegrityError("NON_MEMBER_VOTER") from exc


@dataclass(frozen=True)
class ArchiveHeadCheckpoint:
    provider_id: str
    provider_account_id: str
    authority_id: str
    lookup_contract_id: str
    archive_id: str
    generation: int
    manifest_digest: str
    object_sha256: str
    previous_manifest_digest: str
    previous_object_sha256: str
    pinset_checkpoint_sequence: int
    pinset_checkpoint_digest: str
    archive_signer_id: str
    archive_signer_public_key_sha256: str
    retention_policy_digest: str
    membership_id: str
    membership_epoch: int
    previous_archive_checkpoint_digest: str

    def __post_init__(self) -> None:
        for field in (
            "provider_id", "provider_account_id", "authority_id", "lookup_contract_id",
            "archive_id", "archive_signer_id", "membership_id",
        ):
            _identity(getattr(self, field), field)
        _integer(self.generation, "generation", 1)
        _digest(self.manifest_digest, "manifest_digest", allow_zero=False)
        _digest(self.object_sha256, "object_sha256", allow_zero=False)
        _digest(self.previous_manifest_digest, "previous_manifest_digest")
        _digest(self.previous_object_sha256, "previous_object_sha256")
        _integer(self.pinset_checkpoint_sequence, "pinset_checkpoint_sequence", 0)
        _digest(self.pinset_checkpoint_digest, "pinset_checkpoint_digest", allow_zero=False)
        _digest(self.archive_signer_public_key_sha256, "archive_signer_public_key_sha256", allow_zero=False)
        _digest(self.retention_policy_digest, "retention_policy_digest", allow_zero=False)
        _integer(self.membership_epoch, "membership_epoch", 1)
        _digest(self.previous_archive_checkpoint_digest, "previous_archive_checkpoint_digest")
        if self.generation == 1:
            if (
                self.previous_manifest_digest != _ZERO
                or self.previous_object_sha256 != _ZERO
                or self.previous_archive_checkpoint_digest != _ZERO
            ):
                raise StatusProofArchiveHeadQuorumIntegrityError("GENESIS_PREDECESSORS_MUST_BE_ZERO")
        elif (
            self.previous_manifest_digest == _ZERO
            or self.previous_object_sha256 == _ZERO
            or self.previous_archive_checkpoint_digest == _ZERO
        ):
            raise StatusProofArchiveHeadQuorumIntegrityError("NON_GENESIS_PREDECESSORS_REQUIRED")

    @property
    def checkpoint_kind(self) -> str:
        return _CHECKPOINT_KIND

    def to_dict(self) -> dict[str, Any]:
        return {
            "checkpoint_kind": _CHECKPOINT_KIND,
            "format": _CHECKPOINT_FORMAT,
            "provider_id": self.provider_id,
            "provider_account_id": self.provider_account_id,
            "authority_id": self.authority_id,
            "lookup_contract_id": self.lookup_contract_id,
            "archive_id": self.archive_id,
            "generation": self.generation,
            "manifest_digest": self.manifest_digest,
            "object_sha256": self.object_sha256,
            "previous_manifest_digest": self.previous_manifest_digest,
            "previous_object_sha256": self.previous_object_sha256,
            "pinset_checkpoint": {
                "sequence": self.pinset_checkpoint_sequence,
                "digest": self.pinset_checkpoint_digest,
            },
            "archive_signer_id": self.archive_signer_id,
            "archive_signer_public_key_sha256": self.archive_signer_public_key_sha256,
            "retention_policy_digest": self.retention_policy_digest,
            "membership_id": self.membership_id,
            "membership_epoch": self.membership_epoch,
            "previous_archive_checkpoint_digest": self.previous_archive_checkpoint_digest,
        }


_CHECKPOINT_FIELDS = {
    "checkpoint_kind", "format", "provider_id", "provider_account_id", "authority_id",
    "lookup_contract_id", "archive_id", "generation", "manifest_digest", "object_sha256",
    "previous_manifest_digest", "previous_object_sha256", "pinset_checkpoint",
    "archive_signer_id", "archive_signer_public_key_sha256", "retention_policy_digest",
    "membership_id", "membership_epoch", "previous_archive_checkpoint_digest",
}


def normalize_archive_head_checkpoint(value: ArchiveHeadCheckpoint | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(value, ArchiveHeadCheckpoint):
        raw = value.to_dict()
    elif isinstance(value, Mapping):
        raw = dict(value)
    else:
        raise StatusProofArchiveHeadQuorumIntegrityError("ARCHIVE_HEAD_CHECKPOINT_REQUIRED")
    if set(raw) != _CHECKPOINT_FIELDS:
        raise StatusProofArchiveHeadQuorumIntegrityError("ARCHIVE_HEAD_CHECKPOINT_FIELDS_INVALID")
    if raw["checkpoint_kind"] != _CHECKPOINT_KIND or raw["format"] != _CHECKPOINT_FORMAT:
        raise StatusProofArchiveHeadQuorumIntegrityError("ARCHIVE_HEAD_CHECKPOINT_KIND_OR_FORMAT_INVALID")
    pinset = raw["pinset_checkpoint"]
    if not isinstance(pinset, Mapping) or set(pinset) != {"sequence", "digest"}:
        raise StatusProofArchiveHeadQuorumIntegrityError("PINSET_CHECKPOINT_INVALID")
    checkpoint = ArchiveHeadCheckpoint(
        provider_id=raw["provider_id"],
        provider_account_id=raw["provider_account_id"],
        authority_id=raw["authority_id"],
        lookup_contract_id=raw["lookup_contract_id"],
        archive_id=raw["archive_id"],
        generation=raw["generation"],
        manifest_digest=raw["manifest_digest"],
        object_sha256=raw["object_sha256"],
        previous_manifest_digest=raw["previous_manifest_digest"],
        previous_object_sha256=raw["previous_object_sha256"],
        pinset_checkpoint_sequence=pinset["sequence"],
        pinset_checkpoint_digest=pinset["digest"],
        archive_signer_id=raw["archive_signer_id"],
        archive_signer_public_key_sha256=raw["archive_signer_public_key_sha256"],
        retention_policy_digest=raw["retention_policy_digest"],
        membership_id=raw["membership_id"],
        membership_epoch=raw["membership_epoch"],
        previous_archive_checkpoint_digest=raw["previous_archive_checkpoint_digest"],
    )
    return checkpoint.to_dict()


def archive_head_checkpoint_digest(value: ArchiveHeadCheckpoint | Mapping[str, Any]) -> str:
    return _domain_digest(_CHECKPOINT_DOMAIN, normalize_archive_head_checkpoint(value))


def build_archive_head_checkpoint_from_verified_manifest(
    verifier: Any,
    head: StatusProofArchiveHead,
    *,
    expected_provider_id: str,
    expected_provider_account_id: str,
    expected_authority_id: str,
    expected_lookup_contract_id: str,
    expected_pinset_checkpoint: Any,
    archive_id: str,
    membership: StatusProofArchiveHeadQuorumMembership,
    previous_archive_checkpoint: ArchiveHeadCheckpoint | Mapping[str, Any] | None = None,
) -> tuple[ArchiveHeadCheckpoint, StatusProofArchiveVerificationReport]:
    if not isinstance(head, StatusProofArchiveHead):
        raise StatusProofArchiveHeadQuorumIntegrityError("VERIFIED_ARCHIVE_HEAD_REQUIRED")
    if not isinstance(membership, StatusProofArchiveHeadQuorumMembership):
        raise StatusProofArchiveHeadQuorumIntegrityError("ARCHIVE_QUORUM_MEMBERSHIP_REQUIRED")
    report, _records = verifier.verify_chain(
        head,
        expected_provider_id=expected_provider_id,
        expected_provider_account_id=expected_provider_account_id,
        expected_authority_id=expected_authority_id,
        expected_lookup_contract_id=expected_lookup_contract_id,
        expected_pinset_checkpoint=expected_pinset_checkpoint,
    )
    if (
        not isinstance(report, StatusProofArchiveVerificationReport)
        or report.head != head
        or report.generation != head.generation
        or report.read_only is not True
    ):
        raise StatusProofArchiveHeadQuorumIntegrityError("ARCHIVE_VERIFICATION_REPORT_MISMATCH")
    raw = verifier.store.read(head.object_sha256)
    if not isinstance(raw, bytes) or hashlib.sha256(raw).hexdigest() != head.object_sha256:
        raise StatusProofArchiveHeadQuorumIntegrityError("VERIFIED_MANIFEST_OBJECT_DIGEST_MISMATCH")
    try:
        envelope = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise StatusProofArchiveHeadQuorumIntegrityError("VERIFIED_MANIFEST_ENVELOPE_INVALID") from exc
    if not isinstance(envelope, dict) or not isinstance(envelope.get("body"), dict):
        raise StatusProofArchiveHeadQuorumIntegrityError("VERIFIED_MANIFEST_ENVELOPE_INVALID")
    body = envelope["body"]
    if (
        envelope.get("manifest_digest") != head.manifest_digest
        or body.get("generation") != head.generation
        or body.get("provider_id") != expected_provider_id
        or body.get("provider_account_id") != expected_provider_account_id
        or body.get("authority_id") != expected_authority_id
        or body.get("lookup_contract_id") != expected_lookup_contract_id
    ):
        raise StatusProofArchiveHeadQuorumIntegrityError("VERIFIED_MANIFEST_SCOPE_OR_HEAD_MISMATCH")
    pinset = body.get("pinset_checkpoint")
    if not isinstance(pinset, Mapping) or set(pinset) != {"sequence", "digest"}:
        raise StatusProofArchiveHeadQuorumIntegrityError("VERIFIED_MANIFEST_PINSET_CHECKPOINT_INVALID")
    if (
        pinset["sequence"] != expected_pinset_checkpoint.sequence
        or pinset["digest"] != expected_pinset_checkpoint.digest
    ):
        raise StatusProofArchiveHeadQuorumIntegrityError("VERIFIED_MANIFEST_PINSET_CHECKPOINT_MISMATCH")
    retention = body.get("retention_policy")
    if not isinstance(retention, Mapping):
        raise StatusProofArchiveHeadQuorumIntegrityError("VERIFIED_MANIFEST_RETENTION_POLICY_INVALID")
    retention_digest = hashlib.sha256(_RETENTION_DOMAIN + _canonical(dict(retention))).hexdigest()
    previous_manifest = body.get("previous_manifest_digest") or _ZERO
    previous_object = body.get("previous_object_sha256") or _ZERO
    if report.previous_head is None:
        if head.generation != 1 or previous_archive_checkpoint is not None:
            raise StatusProofArchiveHeadQuorumIntegrityError("ARCHIVE_VERIFIER_PREVIOUS_HEAD_MISSING")
        previous_archive_checkpoint_digest = _ZERO
    else:
        if (
            report.previous_head.generation != head.generation - 1
            or report.previous_head.manifest_digest != previous_manifest
            or report.previous_head.object_sha256 != previous_object
            or previous_archive_checkpoint is None
        ):
            raise StatusProofArchiveHeadQuorumIntegrityError("ARCHIVE_VERIFIER_PREVIOUS_HEAD_MISMATCH")
        previous = normalize_archive_head_checkpoint(previous_archive_checkpoint)
        previous_digest = archive_head_checkpoint_digest(previous)
        if (
            previous["generation"] + 1 != head.generation
            or previous["manifest_digest"] != previous_manifest
            or previous["object_sha256"] != previous_object
            or previous["provider_id"] != expected_provider_id
            or previous["provider_account_id"] != expected_provider_account_id
            or previous["authority_id"] != expected_authority_id
            or previous["lookup_contract_id"] != expected_lookup_contract_id
            or previous["archive_id"] != archive_id
            or previous["membership_id"] != membership.membership_id
            or previous["membership_epoch"] != membership.membership_epoch
        ):
            raise StatusProofArchiveHeadQuorumConflict("PREVIOUS_ARCHIVE_CHECKPOINT_SCOPE_OR_HEAD_MISMATCH")
        previous_archive_checkpoint_digest = previous_digest
    checkpoint = ArchiveHeadCheckpoint(
        provider_id=expected_provider_id,
        provider_account_id=expected_provider_account_id,
        authority_id=expected_authority_id,
        lookup_contract_id=expected_lookup_contract_id,
        archive_id=_identity(archive_id, "archive_id"),
        generation=head.generation,
        manifest_digest=head.manifest_digest,
        object_sha256=head.object_sha256,
        previous_manifest_digest=previous_manifest,
        previous_object_sha256=previous_object,
        pinset_checkpoint_sequence=pinset["sequence"],
        pinset_checkpoint_digest=pinset["digest"],
        archive_signer_id=_identity(body.get("archive_signer_id"), "archive_signer_id"),
        archive_signer_public_key_sha256=_digest(body.get("archive_signer_public_key_sha256"), "archive_signer_public_key_sha256", allow_zero=False),
        retention_policy_digest=retention_digest,
        membership_id=membership.membership_id,
        membership_epoch=membership.membership_epoch,
        previous_archive_checkpoint_digest=previous_archive_checkpoint_digest,
    )
    return checkpoint, report


def _vote_body(member_id: str, membership: StatusProofArchiveHeadQuorumMembership, checkpoint_digest: str) -> dict[str, Any]:
    return {
        "format": _VOTE_FORMAT,
        "checkpoint_kind": _CHECKPOINT_KIND,
        "membership_id": membership.membership_id,
        "membership_epoch": membership.membership_epoch,
        "checkpoint_digest": checkpoint_digest,
        "member_id": _identity(member_id, "member_id"),
    }


def _vote_signature_input(body: Mapping[str, Any]) -> bytes:
    return _VOTE_DOMAIN + _canonical(dict(body))


def _normalise_vote(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != {
        "format", "checkpoint_kind", "membership_id", "membership_epoch",
        "checkpoint_digest", "member_id", "signature_base64",
    }:
        raise StatusProofArchiveHeadQuorumIntegrityError("QUORUM_VOTE_FIELDS_INVALID")
    vote = dict(value)
    if vote["format"] != _VOTE_FORMAT or vote["checkpoint_kind"] != _CHECKPOINT_KIND:
        raise StatusProofArchiveHeadQuorumIntegrityError("QUORUM_VOTE_KIND_OR_FORMAT_INVALID")
    _identity(vote["membership_id"], "membership_id")
    _integer(vote["membership_epoch"], "membership_epoch", 1)
    _digest(vote["checkpoint_digest"], "checkpoint_digest", allow_zero=False)
    _identity(vote["member_id"], "member_id")
    signature_text = vote["signature_base64"]
    if not isinstance(signature_text, str):
        raise StatusProofArchiveHeadQuorumIntegrityError("QUORUM_VOTE_SIGNATURE_INVALID")
    try:
        signature = base64.b64decode(signature_text, validate=True)
    except (ValueError, TypeError) as exc:
        raise StatusProofArchiveHeadQuorumIntegrityError("QUORUM_VOTE_SIGNATURE_INVALID") from exc
    if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != signature_text:
        raise StatusProofArchiveHeadQuorumIntegrityError("QUORUM_VOTE_SIGNATURE_INVALID")
    return vote


def _verify_vote(value: Any, membership: StatusProofArchiveHeadQuorumMembership, checkpoint_digest: str) -> dict[str, Any]:
    vote = _normalise_vote(value)
    if (
        vote["membership_id"] != membership.membership_id
        or vote["membership_epoch"] != membership.membership_epoch
        or vote["checkpoint_digest"] != checkpoint_digest
    ):
        raise StatusProofArchiveHeadQuorumIntegrityError("QUORUM_VOTE_MEMBERSHIP_OR_CHECKPOINT_MISMATCH")
    public_key = membership.public_key(vote["member_id"])
    body = {key: vote[key] for key in (
        "format", "checkpoint_kind", "membership_id", "membership_epoch",
        "checkpoint_digest", "member_id",
    )}
    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(
            base64.b64decode(vote["signature_base64"], validate=True),
            _vote_signature_input(body),
        )
    except (InvalidSignature, ValueError) as exc:
        raise StatusProofArchiveHeadQuorumIntegrityError("QUORUM_VOTE_SIGNATURE_VERIFICATION_FAILED") from exc
    return vote


class SQLiteStatusProofArchiveHeadQuorumReplica:
    """One local voter log; separate files simulate but do not prove failure-domain isolation."""

    reference_only = True
    cross_node_supported = False
    rollback_resistant = False

    def __init__(
        self,
        database_path: str | Path,
        *,
        member_id: str,
        membership: StatusProofArchiveHeadQuorumMembership,
        signing_key: Ed25519PrivateKey | bytes,
    ) -> None:
        if not isinstance(membership, StatusProofArchiveHeadQuorumMembership):
            raise StatusProofArchiveHeadQuorumIntegrityError("ARCHIVE_QUORUM_MEMBERSHIP_REQUIRED")
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.member_id = _identity(member_id, "member_id")
        self.membership = membership
        self.signing_key = _private_key(signing_key)
        self.public_key = _raw_public_key(self.signing_key)
        if membership.public_key(self.member_id) != self.public_key:
            raise StatusProofArchiveHeadQuorumIntegrityError("REPLICA_SIGNING_KEY_NOT_PINNED")
        self.fingerprint = hashlib.sha256(self.public_key).hexdigest()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=10000")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS votes (archive_id TEXT NOT NULL, generation INTEGER NOT NULL, "
                "membership_id TEXT NOT NULL, membership_epoch INTEGER NOT NULL, checkpoint_digest TEXT NOT NULL, "
                "vote_json TEXT NOT NULL, PRIMARY KEY (archive_id, generation, membership_id, membership_epoch))"
            )
            membership_digest = _domain_digest(
                b"MCA/CH17/STATUS-PROOF-ARCHIVE-HEAD/MEMBERSHIP/v1\x00",
                {
                    "membership_id": self.membership.membership_id,
                    "membership_epoch": self.membership.membership_epoch,
                    "threshold": self.membership.threshold,
                    "members": [
                        {
                            "member_id": member_id,
                            "public_key_sha256": hashlib.sha256(public_key).hexdigest(),
                        }
                        for member_id, public_key in self.membership.member_public_keys.items()
                    ],
                },
            )
            config = {
                "member_id": self.member_id,
                "membership_id": self.membership.membership_id,
                "membership_epoch": str(self.membership.membership_epoch),
                "membership_digest": membership_digest,
                "public_key_sha256": self.fingerprint,
            }
            for key, value in config.items():
                row = db.execute("SELECT value FROM config WHERE key=?", (key,)).fetchone()
                if row is None:
                    db.execute("INSERT INTO config(key,value) VALUES(?,?)", (key, value))
                elif row["value"] != value:
                    raise StatusProofArchiveHeadQuorumIntegrityError("REPLICA_CONFIGURATION_PIN_MISMATCH")

    def vote(self, checkpoint_value: ArchiveHeadCheckpoint | Mapping[str, Any]) -> dict[str, Any]:
        checkpoint = normalize_archive_head_checkpoint(checkpoint_value)
        if (
            checkpoint["membership_id"] != self.membership.membership_id
            or checkpoint["membership_epoch"] != self.membership.membership_epoch
        ):
            raise StatusProofArchiveHeadQuorumIntegrityError("CHECKPOINT_MEMBERSHIP_MISMATCH")
        digest = archive_head_checkpoint_digest(checkpoint)
        body = _vote_body(self.member_id, self.membership, digest)
        signature = self.signing_key.sign(_vote_signature_input(body))
        vote = {**body, "signature_base64": base64.b64encode(signature).decode("ascii")}
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT checkpoint_digest, vote_json FROM votes WHERE archive_id=? AND generation=? "
                "AND membership_id=? AND membership_epoch=?",
                (checkpoint["archive_id"], checkpoint["generation"], self.membership.membership_id,
                 self.membership.membership_epoch),
            ).fetchone()
            if row is not None:
                if row["checkpoint_digest"] != digest:
                    db.rollback()
                    raise StatusProofArchiveHeadQuorumConflict("REPLICA_EQUIVOCATION_REFUSED")
                existing = json.loads(row["vote_json"])
                db.commit()
                return existing
            db.execute(
                "INSERT INTO votes(archive_id,generation,membership_id,membership_epoch,checkpoint_digest,vote_json) "
                "VALUES(?,?,?,?,?,?)",
                (checkpoint["archive_id"], checkpoint["generation"], self.membership.membership_id,
                 self.membership.membership_epoch, digest, json.dumps(vote, sort_keys=True, separators=(",", ":"))),
            )
            db.commit()
        return vote


def build_archive_head_quorum_certificate(
    checkpoint_value: ArchiveHeadCheckpoint | Mapping[str, Any],
    votes: list[Mapping[str, Any]],
    membership: StatusProofArchiveHeadQuorumMembership,
) -> dict[str, Any]:
    if not isinstance(membership, StatusProofArchiveHeadQuorumMembership):
        raise StatusProofArchiveHeadQuorumIntegrityError("ARCHIVE_QUORUM_MEMBERSHIP_REQUIRED")
    checkpoint = normalize_archive_head_checkpoint(checkpoint_value)
    if (
        checkpoint["membership_id"] != membership.membership_id
        or checkpoint["membership_epoch"] != membership.membership_epoch
    ):
        raise StatusProofArchiveHeadQuorumIntegrityError("CHECKPOINT_MEMBERSHIP_MISMATCH")
    digest = archive_head_checkpoint_digest(checkpoint)
    verified: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in votes:
        vote = _verify_vote(raw, membership, digest)
        if vote["member_id"] in seen:
            raise StatusProofArchiveHeadQuorumIntegrityError("DUPLICATE_QUORUM_VOTER")
        seen.add(vote["member_id"])
        verified.append(vote)
    if len(verified) < membership.threshold:
        raise StatusProofArchiveHeadQuorumUnavailable("QUORUM_THRESHOLD_NOT_MET")
    verified.sort(key=lambda item: item["member_id"])
    body = {
        "format": _CERTIFICATE_FORMAT,
        "checkpoint_kind": _CHECKPOINT_KIND,
        "membership_id": membership.membership_id,
        "membership_epoch": membership.membership_epoch,
        "checkpoint": checkpoint,
        "checkpoint_digest": digest,
        "votes": verified,
    }
    return {**body, "certificate_digest": _domain_digest(_CERTIFICATE_DOMAIN, body)}


def verify_archive_head_quorum_certificate(
    certificate_value: Mapping[str, Any] | bytes | str,
    membership: StatusProofArchiveHeadQuorumMembership,
    *,
    minimum_generation: int,
    minimum_checkpoint_digest: str,
    expected_archive_id: str | None = None,
    minimum_checkpoint: ArchiveHeadCheckpoint | Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(membership, StatusProofArchiveHeadQuorumMembership):
        raise StatusProofArchiveHeadQuorumIntegrityError("ARCHIVE_QUORUM_MEMBERSHIP_REQUIRED")
    value = _decode_object(certificate_value, "quorum_certificate")
    required = {
        "format", "checkpoint_kind", "membership_id", "membership_epoch",
        "checkpoint", "checkpoint_digest", "votes", "certificate_digest",
    }
    if set(value) != required or value["format"] != _CERTIFICATE_FORMAT or value["checkpoint_kind"] != _CHECKPOINT_KIND:
        raise StatusProofArchiveHeadQuorumIntegrityError("QUORUM_CERTIFICATE_FIELDS_OR_KIND_INVALID")
    checkpoint = normalize_archive_head_checkpoint(value["checkpoint"])
    checkpoint_digest = archive_head_checkpoint_digest(checkpoint)
    if value["checkpoint_digest"] != checkpoint_digest:
        raise StatusProofArchiveHeadQuorumIntegrityError("QUORUM_CERTIFICATE_CHECKPOINT_DIGEST_MISMATCH")
    if (
        value["membership_id"] != membership.membership_id
        or value["membership_epoch"] != membership.membership_epoch
        or checkpoint["membership_id"] != membership.membership_id
        or checkpoint["membership_epoch"] != membership.membership_epoch
    ):
        raise StatusProofArchiveHeadQuorumIntegrityError("QUORUM_CERTIFICATE_MEMBERSHIP_MISMATCH")
    minimum = _integer(minimum_generation, "minimum_generation")
    previous = _digest(minimum_checkpoint_digest, "minimum_checkpoint_digest")
    if minimum == 0:
        if previous != _ZERO or minimum_checkpoint is not None:
            raise StatusProofArchiveHeadQuorumIntegrityError("GENESIS_MINIMUM_CHECKPOINT_INVALID")
    else:
        if minimum_checkpoint is None:
            raise StatusProofArchiveHeadQuorumIntegrityError("TYPED_MINIMUM_ARCHIVE_CHECKPOINT_REQUIRED")
        minimum_body = normalize_archive_head_checkpoint(minimum_checkpoint)
        calculated_minimum = archive_head_checkpoint_digest(minimum_body)
        if (
            calculated_minimum != previous
            or minimum_body["generation"] != minimum
        ):
            raise StatusProofArchiveHeadQuorumIntegrityError("TYPED_MINIMUM_ARCHIVE_CHECKPOINT_MISMATCH")
    if checkpoint["generation"] != minimum + 1:
        raise StatusProofArchiveHeadQuorumConflict("ARCHIVE_CHECKPOINT_MUST_ADVANCE_EXACTLY_ONE")
    if checkpoint["previous_archive_checkpoint_digest"] != previous:
        raise StatusProofArchiveHeadQuorumConflict("ARCHIVE_CHECKPOINT_PREDECESSOR_MISMATCH")
    if minimum_checkpoint is not None:
        if (
            checkpoint["previous_manifest_digest"] != minimum_body["manifest_digest"]
            or checkpoint["previous_object_sha256"] != minimum_body["object_sha256"]
            or any(checkpoint[field] != minimum_body[field] for field in (
                "provider_id", "provider_account_id", "authority_id",
                "lookup_contract_id", "archive_id", "membership_id", "membership_epoch",
            ))
        ):
            raise StatusProofArchiveHeadQuorumConflict("ARCHIVE_MANIFEST_OR_OBJECT_PREDECESSOR_MISMATCH")
    if expected_archive_id is not None and checkpoint["archive_id"] != _identity(expected_archive_id, "expected_archive_id"):
        raise StatusProofArchiveHeadQuorumIntegrityError("ARCHIVE_ID_SCOPE_MISMATCH")
    if not isinstance(value["votes"], list) or len(value["votes"]) > 5:
        raise StatusProofArchiveHeadQuorumIntegrityError("QUORUM_VOTES_MUST_BE_ARRAY_OR_EXCEED_MEMBERSHIP")
    verified: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_vote in value["votes"]:
        vote = _verify_vote(raw_vote, membership, checkpoint_digest)
        if vote["member_id"] in seen:
            raise StatusProofArchiveHeadQuorumIntegrityError("DUPLICATE_QUORUM_VOTER")
        seen.add(vote["member_id"])
        verified.append(vote)
    if len(verified) < membership.threshold:
        raise StatusProofArchiveHeadQuorumUnavailable("QUORUM_THRESHOLD_NOT_MET")
    if [vote["member_id"] for vote in verified] != sorted(seen):
        raise StatusProofArchiveHeadQuorumIntegrityError("QUORUM_VOTES_NOT_CANONICALLY_SORTED")
    body = {key: value[key] for key in (
        "format", "checkpoint_kind", "membership_id", "membership_epoch",
        "checkpoint", "checkpoint_digest", "votes",
    )}
    expected_cert_digest = _domain_digest(_CERTIFICATE_DOMAIN, body)
    if value["certificate_digest"] != expected_cert_digest:
        raise StatusProofArchiveHeadQuorumIntegrityError("QUORUM_CERTIFICATE_DIGEST_MISMATCH")
    return {
        "checkpoint": checkpoint,
        "checkpoint_digest": checkpoint_digest,
        "certificate_digest": expected_cert_digest,
        "voter_ids": tuple(sorted(seen)),
    }


__all__ = [
    "ArchiveHeadCheckpoint",
    "SQLiteStatusProofArchiveHeadQuorumReplica",
    "StatusProofArchiveHeadQuorumConflict",
    "StatusProofArchiveHeadQuorumError",
    "StatusProofArchiveHeadQuorumIntegrityError",
    "StatusProofArchiveHeadQuorumMembership",
    "StatusProofArchiveHeadQuorumUnavailable",
    "archive_head_checkpoint_digest",
    "build_archive_head_checkpoint_from_verified_manifest",
    "build_archive_head_quorum_certificate",
    "normalize_archive_head_checkpoint",
    "verify_archive_head_quorum_certificate",
]
