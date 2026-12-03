#!/usr/bin/env python3
"""Monotonic publication contract for Provider Status Proof archive heads.

The SQLite implementation is a local conformance/reference adapter only. It is
not a remote quorum, independent failure domain, WORM store, or production
anti-rollback authority. A deployment must pin the witness identity and compare
its head with a separately administered out-of-band minimum floor.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Protocol, runtime_checkable

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive import (
    StatusProofArchiveHead,
)

_ZERO = "0" * 64
_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
_REQUEST_FORMAT = "cnc-provider-status-proof-archive-head-request-v1"
_RECEIPT_FORMAT = "cnc-provider-status-proof-archive-head-receipt-v1"
_REQUEST_DOMAIN = b"cnc-provider-status-proof-archive-head-request-v1\x00"
_RECEIPT_DOMAIN = b"cnc-provider-status-proof-archive-head-receipt-v1\x00"
_EVENT_DOMAIN = b"cnc-provider-status-proof-archive-head-event-v1\x00"


class StatusProofArchiveHeadWitnessError(RuntimeError):
    """Base error for archive-head witness operations."""


class StatusProofArchiveHeadWitnessConflict(StatusProofArchiveHeadWitnessError):
    """The expected archive head or request identity conflicts with durable state."""


class StatusProofArchiveHeadWitnessIntegrityError(StatusProofArchiveHeadWitnessError):
    """A persisted record, audit chain, or signed receipt is invalid."""


class StatusProofArchiveHeadWitnessUnavailable(StatusProofArchiveHeadWitnessError):
    """The witness outcome is unknown and must be recovered by request ID."""


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 256 or value.strip() != value:
        raise StatusProofArchiveHeadWitnessIntegrityError(f"{field.upper()}_INVALID")
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _DIGEST_RE.fullmatch(value):
        raise StatusProofArchiveHeadWitnessIntegrityError(f"{field.upper()}_INVALID")
    return value


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise StatusProofArchiveHeadWitnessIntegrityError(f"{field.upper()}_INVALID")
    return value


def _nonce(value: Any) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise StatusProofArchiveHeadWitnessIntegrityError("NONCE_INVALID")
    return value


def _canonical(value: Mapping[str, Any]) -> bytes:
    return rfc8785.dumps(dict(value))


def _raw_public_key(key: Ed25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )


def _head_dict(value: Any, field: str) -> dict[str, Any] | None:
    if value is None:
        return None
    if isinstance(value, StatusProofArchiveHead):
        raw = value.to_dict()
    elif isinstance(value, Mapping):
        raw = dict(value)
    else:
        raise StatusProofArchiveHeadWitnessIntegrityError(f"{field.upper()}_INVALID")
    if set(raw) != {"generation", "manifest_digest", "object_sha256"}:
        raise StatusProofArchiveHeadWitnessIntegrityError(f"{field.upper()}_FIELDS_INVALID")
    _integer(raw["generation"], f"{field}.generation", 1)
    _digest(raw["manifest_digest"], f"{field}.manifest_digest")
    _digest(raw["object_sha256"], f"{field}.object_sha256")
    return raw


def _head_equal(left: Mapping[str, Any] | None, right: Mapping[str, Any] | None) -> bool:
    return left == right


@dataclass(frozen=True)
class StatusProofArchiveHeadFloor:
    """Out-of-band minimum head remembered outside the witness failure domain."""

    generation: int
    manifest_digest: str
    object_sha256: str

    def __post_init__(self) -> None:
        _integer(self.generation, "floor_generation", 1)
        _digest(self.manifest_digest, "floor_manifest_digest")
        _digest(self.object_sha256, "floor_object_sha256")

    def to_dict(self) -> dict[str, Any]:
        return {
            "generation": self.generation,
            "manifest_digest": self.manifest_digest,
            "object_sha256": self.object_sha256,
        }


@dataclass(frozen=True)
class StatusProofArchiveHeadWitnessTrustPin:
    service_id: str
    service_epoch: int
    cluster_id: str
    key_id: str
    trust_revision: int
    public_key: bytes
    provider_id: str
    provider_account_id: str
    authority_id: str
    lookup_contract_id: str
    archive_id: str

    def __post_init__(self) -> None:
        for field in (
            "service_id", "cluster_id", "key_id", "provider_id",
            "provider_account_id", "authority_id", "lookup_contract_id", "archive_id",
        ):
            _identity(getattr(self, field), field)
        _integer(self.service_epoch, "service_epoch", 1)
        _integer(self.trust_revision, "trust_revision", 1)
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise StatusProofArchiveHeadWitnessIntegrityError("TRUST_PIN_PUBLIC_KEY_INVALID")
        try:
            Ed25519PublicKey.from_public_bytes(self.public_key)
        except ValueError as exc:
            raise StatusProofArchiveHeadWitnessIntegrityError(
                "TRUST_PIN_PUBLIC_KEY_INVALID"
            ) from exc


@dataclass(frozen=True)
class VerifiedStatusProofArchiveHeadWitnessReceipt:
    operation: str
    outcome: str
    request_id: str | None
    request_digest: str | None
    head: StatusProofArchiveHead | None
    observed_head: StatusProofArchiveHead | None
    event_sequence: int
    event_digest: str
    read_only: bool = True


@runtime_checkable
class StatusProofArchiveHeadWitness(Protocol):
    """Transport-neutral monotonic archive-head witness API."""

    def initialize(self, request: Mapping[str, Any]) -> dict[str, Any]: ...
    def advance_cas(self, request: Mapping[str, Any]) -> dict[str, Any]: ...
    def publish_head_cas(self, request: Mapping[str, Any]) -> dict[str, Any]: ...
    def get_head(self, nonce: str) -> dict[str, Any]: ...
    def get_request(
        self, request_id: str, request_digest: str, nonce: str
    ) -> dict[str, Any]: ...
    def get_audit(self, nonce: str) -> dict[str, Any]: ...
    def get_trust_status(self, nonce: str) -> dict[str, Any]: ...


def archive_head_witness_request_digest(request: Mapping[str, Any]) -> str:
    return hashlib.sha256(_REQUEST_DOMAIN + _canonical(request)).hexdigest()


def _normalise_request(value: Any, operation: str) -> dict[str, Any]:
    fields = {
        "format", "operation", "service_id", "service_epoch", "cluster_id",
        "key_id", "trust_revision", "provider_id", "provider_account_id",
        "authority_id", "lookup_contract_id", "archive_id", "request_id", "nonce",
        "expected_generation", "expected_manifest_digest",
        "expected_object_sha256", "new_head",
    }
    if not isinstance(value, Mapping) or set(value) != fields:
        raise StatusProofArchiveHeadWitnessIntegrityError("REQUEST_FIELDS_INVALID")
    request = dict(value)
    if request["format"] != _REQUEST_FORMAT or request["operation"] != operation:
        raise StatusProofArchiveHeadWitnessIntegrityError("REQUEST_FORMAT_OR_OPERATION_INVALID")
    for field in (
        "service_id", "cluster_id", "key_id", "provider_id",
        "provider_account_id", "authority_id", "lookup_contract_id", "archive_id", "request_id",
    ):
        _identity(request[field], field)
    _integer(request["service_epoch"], "service_epoch", 1)
    _integer(request["trust_revision"], "trust_revision", 1)
    _nonce(request["nonce"])
    expected_generation = _integer(request["expected_generation"], "expected_generation")
    _digest(request["expected_manifest_digest"], "expected_manifest_digest")
    _digest(request["expected_object_sha256"], "expected_object_sha256")
    new_head = _head_dict(request["new_head"], "new_head")
    assert new_head is not None
    if operation == "INITIALIZE":
        if (
            expected_generation != 0
            or request["expected_manifest_digest"] != _ZERO
            or request["expected_object_sha256"] != _ZERO
            or new_head["generation"] != 1
        ):
            raise StatusProofArchiveHeadWitnessConflict("INITIALIZE_REQUIRES_EMPTY_FLOOR")
    elif operation != "ADVANCE_CAS" or expected_generation < 1 or new_head["generation"] != expected_generation + 1:
        raise StatusProofArchiveHeadWitnessConflict("ARCHIVE_HEAD_GENERATION_MUST_ADVANCE_ONE")
    _canonical(request)
    return request


def verify_status_proof_archive_head_witness_receipt(
    receipt_value: Mapping[str, Any] | bytes | str,
    pin: StatusProofArchiveHeadWitnessTrustPin,
    *,
    expected_nonce: str,
    expected_operation: str,
    expected_request_id: str | None = None,
    expected_request_digest: str | None = None,
    minimum_head: StatusProofArchiveHeadFloor | None = None,
) -> VerifiedStatusProofArchiveHeadWitnessReceipt:
    if isinstance(receipt_value, (bytes, str)):
        try:
            receipt = json.loads(
                receipt_value.decode("utf-8") if isinstance(receipt_value, bytes) else receipt_value
            )
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_JSON_INVALID") from exc
    elif isinstance(receipt_value, Mapping):
        receipt = dict(receipt_value)
    else:
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_INVALID")
    fields = {
        "format", "service_id", "service_epoch", "cluster_id", "key_id",
        "trust_revision", "operation", "provider_id", "provider_account_id",
        "authority_id", "lookup_contract_id", "archive_id", "request_id",
        "request_digest", "nonce", "outcome", "head", "observed_head",
        "event_sequence", "event_digest", "audit_events", "trust_status",
        "signature_base64",
    }
    if not isinstance(receipt, dict) or set(receipt) != fields:
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_FIELDS_INVALID")
    signature_text = receipt.pop("signature_base64")
    if receipt["format"] != _RECEIPT_FORMAT:
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_FORMAT_INVALID")
    expected_identity = (
        pin.service_id, pin.service_epoch, pin.cluster_id, pin.key_id, pin.trust_revision,
        pin.provider_id, pin.provider_account_id, pin.authority_id, pin.lookup_contract_id, pin.archive_id,
    )
    actual_identity = tuple(receipt[k] for k in (
        "service_id", "service_epoch", "cluster_id", "key_id", "trust_revision",
        "provider_id", "provider_account_id", "authority_id", "lookup_contract_id", "archive_id",
    ))
    if actual_identity != expected_identity:
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_TRUST_SCOPE_MISMATCH")
    if receipt["operation"] != expected_operation:
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_OPERATION_MISMATCH")
    if receipt["nonce"] != _nonce(expected_nonce):
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_NONCE_MISMATCH")
    if receipt["request_id"] != expected_request_id or receipt["request_digest"] != expected_request_digest:
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_REQUEST_BINDING_MISMATCH")
    if receipt["outcome"] not in {"COMMITTED", "HEAD", "NOT_INITIALIZED", "NOT_FOUND"}:
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_OUTCOME_INVALID")
    if receipt["operation"] == "GET_AUDIT":
        events = receipt["audit_events"]
        if not isinstance(events, list):
            raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_AUDIT_EVENTS_INVALID")
        previous = _ZERO
        for index, item in enumerate(events, start=1):
            if not isinstance(item, Mapping) or set(item) != {
                "sequence", "previous_digest", "event", "event_digest"
            }:
                raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_AUDIT_EVENT_INVALID")
            event = item["event"]
            if (
                item["sequence"] != index
                or item["previous_digest"] != previous
                or not isinstance(event, Mapping)
            ):
                raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_AUDIT_CHAIN_INVALID")
            calculated = hashlib.sha256(
                _EVENT_DOMAIN + bytes.fromhex(previous) + _canonical(event)
            ).hexdigest()
            if item["event_digest"] != calculated:
                raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_AUDIT_DIGEST_INVALID")
            previous = calculated
        if len(events) != receipt["event_sequence"] or previous != receipt["event_digest"]:
            raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_AUDIT_HEAD_MISMATCH")
        if events:
            last_new_head = _head_dict(events[-1]["event"].get("new_head"), "audit_last_new_head")
            if last_new_head != observed:
                raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_AUDIT_HEAD_MISMATCH")
        if receipt["trust_status"] is not None:
            raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_UNEXPECTED_TRUST_STATUS")
    elif receipt["audit_events"] is not None:
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_UNEXPECTED_AUDIT_EVENTS")
    if receipt["operation"] == "GET_TRUST_STATUS":
        status = receipt["trust_status"]
        if not isinstance(status, Mapping) or status.get("state") != "ACTIVE":
            raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_TRUST_STATUS_INVALID")
        pinned_status_identity = (
            pin.service_id, pin.service_epoch, pin.cluster_id, pin.key_id, pin.trust_revision,
            pin.provider_id, pin.provider_account_id, pin.authority_id,
            pin.lookup_contract_id, pin.archive_id,
        )
        reported_status_identity = tuple(status.get(key) for key in (
            "service_id", "service_epoch", "cluster_id", "key_id", "trust_revision",
            "provider_id", "provider_account_id", "authority_id", "lookup_contract_id",
            "archive_id",
        ))
        if reported_status_identity != pinned_status_identity:
            raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_TRUST_STATUS_SCOPE_MISMATCH")
        if (
            status.get("reference_only") is not True
            or status.get("rollback_resistant") is not False
            or status.get("cross_node_supported") is not False
        ):
            raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_TRUST_STATUS_CAPABILITY_MISMATCH")
        if receipt["audit_events"] is not None:
            raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_UNEXPECTED_AUDIT_EVENTS")
    elif receipt["trust_status"] is not None:
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_UNEXPECTED_TRUST_STATUS")
    _integer(receipt["event_sequence"], "event_sequence")
    _digest(receipt["event_digest"], "event_digest")
    if not isinstance(signature_text, str):
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_SIGNATURE_INVALID")
    try:
        signature = base64.b64decode(signature_text, validate=True)
        if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != signature_text:
            raise ValueError("noncanonical signature")
        Ed25519PublicKey.from_public_bytes(pin.public_key).verify(
            signature, _RECEIPT_DOMAIN + _canonical(receipt)
        )
    except (InvalidSignature, ValueError) as exc:
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_SIGNATURE_INVALID") from exc

    head = _head_dict(receipt["head"], "receipt_head")
    observed = _head_dict(receipt["observed_head"], "receipt_observed_head")
    if receipt["outcome"] in {"COMMITTED", "HEAD"} and head is None:
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_HEAD_REQUIRED")
    if receipt["outcome"] == "NOT_INITIALIZED" and (head is not None or observed is not None):
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_EMPTY_HEAD_MISMATCH")
    if observed is not None and head is not None and observed["generation"] < head["generation"]:
        raise StatusProofArchiveHeadWitnessIntegrityError("RECEIPT_OBSERVED_HEAD_BEHIND_RESULT")
    if minimum_head is not None:
        if observed is None or observed["generation"] < minimum_head.generation:
            raise StatusProofArchiveHeadWitnessIntegrityError("ARCHIVE_HEAD_BELOW_OUT_OF_BAND_FLOOR")
        if observed["generation"] == minimum_head.generation and observed != minimum_head.to_dict():
            raise StatusProofArchiveHeadWitnessIntegrityError("ARCHIVE_HEAD_FORK_AT_OUT_OF_BAND_FLOOR")
    verified_head = StatusProofArchiveHead(**head) if head is not None else None
    verified_observed = StatusProofArchiveHead(**observed) if observed is not None else None
    return VerifiedStatusProofArchiveHeadWitnessReceipt(
        operation=receipt["operation"],
        outcome=receipt["outcome"],
        request_id=receipt["request_id"],
        request_digest=receipt["request_digest"],
        head=verified_head,
        observed_head=verified_observed,
        event_sequence=receipt["event_sequence"],
        event_digest=receipt["event_digest"],
    )


class SQLiteStatusProofArchiveHeadWitness:
    """Durable single-host reference witness; not a production monotonic authority."""

    reference_only = True
    rollback_resistant = False
    cross_node_supported = False

    def __init__(
        self,
        database_path: str | Path,
        *,
        service_id: str,
        service_epoch: int,
        cluster_id: str,
        key_id: str,
        trust_revision: int,
        signing_key: Ed25519PrivateKey,
        provider_id: str,
        provider_account_id: str,
        authority_id: str,
        lookup_contract_id: str,
        archive_id: str,
    ) -> None:
        if not isinstance(signing_key, Ed25519PrivateKey):
            raise StatusProofArchiveHeadWitnessIntegrityError("WITNESS_SIGNING_KEY_REQUIRED")
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.service_id = _identity(service_id, "service_id")
        self.service_epoch = _integer(service_epoch, "service_epoch", 1)
        self.cluster_id = _identity(cluster_id, "cluster_id")
        self.key_id = _identity(key_id, "key_id")
        self.trust_revision = _integer(trust_revision, "trust_revision", 1)
        self.signing_key = signing_key
        self.public_key = _raw_public_key(signing_key)
        self.provider_id = _identity(provider_id, "provider_id")
        self.provider_account_id = _identity(provider_account_id, "provider_account_id")
        self.authority_id = _identity(authority_id, "authority_id")
        self.lookup_contract_id = _identity(lookup_contract_id, "lookup_contract_id")
        self.archive_id = _identity(archive_id, "archive_id")
        self._config = {
            "service_id": self.service_id,
            "service_epoch": self.service_epoch,
            "cluster_id": self.cluster_id,
            "key_id": self.key_id,
            "trust_revision": self.trust_revision,
            "public_key_sha256": hashlib.sha256(self.public_key).hexdigest(),
            "provider_id": self.provider_id,
            "provider_account_id": self.provider_account_id,
            "authority_id": self.authority_id,
            "lookup_contract_id": self.lookup_contract_id,
            "archive_id": self.archive_id,
        }
        self._initialize_database()

    def trust_pin_for_test_only(self) -> StatusProofArchiveHeadWitnessTrustPin:
        return StatusProofArchiveHeadWitnessTrustPin(
            service_id=self.service_id,
            service_epoch=self.service_epoch,
            cluster_id=self.cluster_id,
            key_id=self.key_id,
            trust_revision=self.trust_revision,
            public_key=self.public_key,
            provider_id=self.provider_id,
            provider_account_id=self.provider_account_id,
            authority_id=self.authority_id,
            lookup_contract_id=self.lookup_contract_id,
            archive_id=self.archive_id,
        )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10.0, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _initialize_database(self) -> None:
        with closing(self._connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS witness_config (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    config_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS archive_head (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    head_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS operations (
                    request_id TEXT PRIMARY KEY,
                    request_digest TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    result_head_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_events (
                    sequence INTEGER PRIMARY KEY,
                    previous_digest TEXT NOT NULL,
                    event_json TEXT NOT NULL,
                    event_digest TEXT NOT NULL UNIQUE
                );
                """
            )
            stored = db.execute(
                "SELECT config_json FROM witness_config WHERE singleton=1"
            ).fetchone()
            expected = _canonical(self._config).decode("utf-8")
            if stored is None:
                db.execute(
                    "INSERT INTO witness_config(singleton, config_json) VALUES(1, ?)",
                    (expected,),
                )
            elif stored["config_json"] != expected:
                raise StatusProofArchiveHeadWitnessIntegrityError(
                    "WITNESS_CONFIGURATION_PIN_MISMATCH"
                )

    def _assert_config(self, db: sqlite3.Connection) -> None:
        row = db.execute(
            "SELECT config_json FROM witness_config WHERE singleton=1"
        ).fetchone()
        if row is None or row["config_json"] != _canonical(self._config).decode("utf-8"):
            raise StatusProofArchiveHeadWitnessIntegrityError("WITNESS_CONFIGURATION_CHANGED")

    def _verify_audit(self, db: sqlite3.Connection) -> tuple[int, str]:
        previous = _ZERO
        expected_sequence = 1
        rows = db.execute(
            "SELECT sequence, previous_digest, event_json, event_digest "
            "FROM audit_events ORDER BY sequence"
        ).fetchall()
        for row in rows:
            try:
                event = json.loads(row["event_json"])
            except json.JSONDecodeError as exc:
                raise StatusProofArchiveHeadWitnessIntegrityError("AUDIT_EVENT_JSON_INVALID") from exc
            if (
                row["sequence"] != expected_sequence
                or row["previous_digest"] != previous
                or _canonical(event).decode("utf-8") != row["event_json"]
            ):
                raise StatusProofArchiveHeadWitnessIntegrityError("AUDIT_CHAIN_LINK_INVALID")
            expected_digest = hashlib.sha256(
                _EVENT_DOMAIN + bytes.fromhex(previous) + _canonical(event)
            ).hexdigest()
            if row["event_digest"] != expected_digest:
                raise StatusProofArchiveHeadWitnessIntegrityError("AUDIT_EVENT_DIGEST_INVALID")
            previous = expected_digest
            expected_sequence += 1
        head_row = db.execute(
            "SELECT head_json FROM archive_head WHERE singleton=1"
        ).fetchone()
        if not rows and head_row is not None:
            raise StatusProofArchiveHeadWitnessIntegrityError("ARCHIVE_HEAD_EXISTS_WITHOUT_AUDIT")
        if rows:
            last_event = json.loads(rows[-1]["event_json"])
            observed_head = json.loads(head_row["head_json"]) if head_row else None
            if observed_head != last_event.get("new_head"):
                raise StatusProofArchiveHeadWitnessIntegrityError("AUDIT_ARCHIVE_HEAD_MISMATCH")
        return expected_sequence - 1, previous

    def _append_event(self, db: sqlite3.Connection, event: Mapping[str, Any]) -> tuple[int, str]:
        sequence, previous = self._verify_audit(db)
        body = dict(event)
        digest = hashlib.sha256(
            _EVENT_DOMAIN + bytes.fromhex(previous) + _canonical(body)
        ).hexdigest()
        db.execute(
            "INSERT INTO audit_events(sequence, previous_digest, event_json, event_digest) "
            "VALUES(?, ?, ?, ?)",
            (sequence + 1, previous, _canonical(body).decode("utf-8"), digest),
        )
        return sequence + 1, digest

    def _receipt(
        self,
        *,
        operation: str,
        outcome: str,
        nonce: str,
        request_id: str | None,
        request_digest: str | None,
        result_head: Mapping[str, Any] | None,
        observed_head: Mapping[str, Any] | None,
        event_sequence: int,
        event_digest: str,
        audit_events: list[dict[str, Any]] | None = None,
        trust_status: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        body = {
            "format": _RECEIPT_FORMAT,
            "service_id": self.service_id,
            "service_epoch": self.service_epoch,
            "cluster_id": self.cluster_id,
            "key_id": self.key_id,
            "trust_revision": self.trust_revision,
            "operation": operation,
            "provider_id": self.provider_id,
            "provider_account_id": self.provider_account_id,
            "authority_id": self.authority_id,
            "lookup_contract_id": self.lookup_contract_id,
            "archive_id": self.archive_id,
            "request_id": request_id,
            "request_digest": request_digest,
            "nonce": _nonce(nonce),
            "outcome": outcome,
            "head": dict(result_head) if result_head is not None else None,
            "observed_head": dict(observed_head) if observed_head is not None else None,
            "event_sequence": event_sequence,
            "event_digest": event_digest,
            "audit_events": audit_events,
            "trust_status": trust_status,
        }
        signature = self.signing_key.sign(_RECEIPT_DOMAIN + _canonical(body))
        return {
            **body,
            "signature_base64": base64.b64encode(signature).decode("ascii"),
        }

    def _validate_scope(self, request: Mapping[str, Any]) -> None:
        expected = (
            self.service_id, self.service_epoch, self.cluster_id, self.key_id, self.trust_revision,
            self.provider_id, self.provider_account_id, self.authority_id, self.lookup_contract_id, self.archive_id,
        )
        actual = tuple(request[k] for k in (
            "service_id", "service_epoch", "cluster_id", "key_id", "trust_revision",
            "provider_id", "provider_account_id", "authority_id", "lookup_contract_id", "archive_id",
        ))
        if actual != expected:
            raise StatusProofArchiveHeadWitnessIntegrityError("REQUEST_SCOPE_OR_SERVICE_PIN_MISMATCH")

    def _mutate(self, value: Mapping[str, Any], operation: str) -> dict[str, Any]:
        request = _normalise_request(value, operation)
        self._validate_scope(request)
        request_digest = archive_head_witness_request_digest(request)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                self._assert_config(db)
                event_sequence, event_digest = self._verify_audit(db)
                existing = db.execute(
                    "SELECT request_digest, operation, result_head_json "
                    "FROM operations WHERE request_id=?",
                    (request["request_id"],),
                ).fetchone()
                observed_row = db.execute(
                    "SELECT head_json FROM archive_head WHERE singleton=1"
                ).fetchone()
                observed = json.loads(observed_row["head_json"]) if observed_row else None
                if existing is not None:
                    if existing["request_digest"] != request_digest or existing["operation"] != operation:
                        raise StatusProofArchiveHeadWitnessConflict("REQUEST_ID_REUSED_WITH_DIFFERENT_PAYLOAD")
                    result_head = json.loads(existing["result_head_json"])
                    db.execute("COMMIT")
                    return self._receipt(
                        operation=operation, outcome="COMMITTED", nonce=request["nonce"],
                        request_id=request["request_id"], request_digest=request_digest,
                        result_head=result_head, observed_head=observed,
                        event_sequence=event_sequence, event_digest=event_digest,
                    )
                expected = {
                    "generation": request["expected_generation"],
                    "manifest_digest": request["expected_manifest_digest"],
                    "object_sha256": request["expected_object_sha256"],
                }
                if operation == "INITIALIZE":
                    if observed is not None:
                        raise StatusProofArchiveHeadWitnessConflict("ARCHIVE_HEAD_ALREADY_INITIALIZED")
                elif observed is None or observed != expected:
                    raise StatusProofArchiveHeadWitnessConflict("ARCHIVE_HEAD_CAS_MISMATCH")
                new_head = _head_dict(request["new_head"], "new_head")
                assert new_head is not None
                db.execute(
                    "INSERT INTO operations(request_id, request_digest, operation, result_head_json) "
                    "VALUES(?, ?, ?, ?)",
                    (
                        request["request_id"], request_digest, operation,
                        _canonical(new_head).decode("utf-8"),
                    ),
                )
                event = {
                    "operation": operation,
                    "request_id": request["request_id"],
                    "request_digest": request_digest,
                    "previous_head": observed,
                    "new_head": new_head,
                }
                event_sequence, event_digest = self._append_event(db, event)
                db.execute(
                    "INSERT INTO archive_head(singleton, head_json) VALUES(1, ?) "
                    "ON CONFLICT(singleton) DO UPDATE SET head_json=excluded.head_json",
                    (_canonical(new_head).decode("utf-8"),),
                )
                db.execute("COMMIT")
                return self._receipt(
                    operation=operation, outcome="COMMITTED", nonce=request["nonce"],
                    request_id=request["request_id"], request_digest=request_digest,
                    result_head=new_head, observed_head=new_head,
                    event_sequence=event_sequence, event_digest=event_digest,
                )
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def initialize(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._mutate(request, "INITIALIZE")

    def advance_cas(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._mutate(request, "ADVANCE_CAS")

    def publish_head_cas(self, request: Mapping[str, Any]) -> dict[str, Any]:
        operation = request.get("operation") if isinstance(request, Mapping) else None
        if operation not in {"INITIALIZE", "ADVANCE_CAS"}:
            raise StatusProofArchiveHeadWitnessIntegrityError("PUBLISH_OPERATION_INVALID")
        return self._mutate(request, operation)

    def get_head(self, nonce: str) -> dict[str, Any]:
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            try:
                self._assert_config(db)
                event_sequence, event_digest = self._verify_audit(db)
                row = db.execute(
                    "SELECT head_json FROM archive_head WHERE singleton=1"
                ).fetchone()
                head = json.loads(row["head_json"]) if row else None
                db.execute("COMMIT")
                return self._receipt(
                    operation="GET_HEAD",
                    outcome="HEAD" if head is not None else "NOT_INITIALIZED",
                    nonce=nonce, request_id=None, request_digest=None,
                    result_head=head, observed_head=head,
                    event_sequence=event_sequence, event_digest=event_digest,
                )
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def get_audit(self, nonce: str) -> dict[str, Any]:
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            try:
                self._assert_config(db)
                sequence, digest = self._verify_audit(db)
                rows = db.execute(
                    "SELECT sequence, previous_digest, event_json, event_digest "
                    "FROM audit_events ORDER BY sequence"
                ).fetchall()
                events = [
                    {
                        "sequence": row["sequence"],
                        "previous_digest": row["previous_digest"],
                        "event": json.loads(row["event_json"]),
                        "event_digest": row["event_digest"],
                    }
                    for row in rows
                ]
                head_row = db.execute(
                    "SELECT head_json FROM archive_head WHERE singleton=1"
                ).fetchone()
                head = json.loads(head_row["head_json"]) if head_row else None
                db.execute("COMMIT")
                return self._receipt(
                    operation="GET_AUDIT", outcome="HEAD" if head else "NOT_INITIALIZED",
                    nonce=nonce, request_id=None, request_digest=None,
                    result_head=head, observed_head=head,
                    event_sequence=sequence, event_digest=digest, audit_events=events,
                )
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def get_trust_status(self, nonce: str) -> dict[str, Any]:
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            try:
                self._assert_config(db)
                sequence, digest = self._verify_audit(db)
                row = db.execute(
                    "SELECT head_json FROM archive_head WHERE singleton=1"
                ).fetchone()
                head = json.loads(row["head_json"]) if row else None
                trust_status = {
                    **self._config,
                    "state": "ACTIVE",
                    "reference_only": True,
                    "rollback_resistant": False,
                    "cross_node_supported": False,
                }
                db.execute("COMMIT")
                return self._receipt(
                    operation="GET_TRUST_STATUS",
                    outcome="HEAD" if head else "NOT_INITIALIZED",
                    nonce=nonce, request_id=None, request_digest=None,
                    result_head=head, observed_head=head,
                    event_sequence=sequence, event_digest=digest,
                    trust_status=trust_status,
                )
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def get_request(
        self, request_id: str, request_digest: str, nonce: str
    ) -> dict[str, Any]:
        request_id = _identity(request_id, "request_id")
        request_digest = _digest(request_digest, "request_digest")
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            try:
                self._assert_config(db)
                event_sequence, event_digest = self._verify_audit(db)
                row = db.execute(
                    "SELECT request_digest, result_head_json FROM operations WHERE request_id=?",
                    (request_id,),
                ).fetchone()
                observed_row = db.execute(
                    "SELECT head_json FROM archive_head WHERE singleton=1"
                ).fetchone()
                observed = json.loads(observed_row["head_json"]) if observed_row else None
                if row is not None and row["request_digest"] != request_digest:
                    raise StatusProofArchiveHeadWitnessConflict("REQUEST_ID_DIGEST_MISMATCH")
                result = json.loads(row["result_head_json"]) if row else None
                db.execute("COMMIT")
                return self._receipt(
                    operation="GET_REQUEST",
                    outcome="COMMITTED" if row is not None else "NOT_FOUND",
                    nonce=nonce, request_id=request_id, request_digest=request_digest,
                    result_head=result, observed_head=observed,
                    event_sequence=event_sequence, event_digest=event_digest,
                )
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise


class StatusProofArchiveHeadWitnessCoordinator:
    """Verifies an archive chain before publishing its head with durable CAS."""

    reference_only = True

    def __init__(
        self,
        witness: StatusProofArchiveHeadWitness,
        trust_pin: StatusProofArchiveHeadWitnessTrustPin,
    ) -> None:
        if not isinstance(witness, StatusProofArchiveHeadWitness):
            raise StatusProofArchiveHeadWitnessIntegrityError("ARCHIVE_HEAD_WITNESS_REQUIRED")
        self.witness = witness
        self.trust_pin = trust_pin

    def read_head(
        self,
        *,
        nonce: str,
        minimum_head: StatusProofArchiveHeadFloor | None = None,
    ) -> VerifiedStatusProofArchiveHeadWitnessReceipt:
        return verify_status_proof_archive_head_witness_receipt(
            self.witness.get_head(nonce), self.trust_pin,
            expected_nonce=nonce, expected_operation="GET_HEAD",
            minimum_head=minimum_head,
        )

    def publish_verified_head(
        self,
        verifier: Any,
        head: StatusProofArchiveHead,
        *,
        expected_provider_id: str,
        expected_provider_account_id: str,
        expected_authority_id: str,
        expected_lookup_contract_id: str,
        expected_pinset_checkpoint: Any,
        read_nonce: str,
        request_id: str,
        request_nonce: str,
        recovery_nonce: str,
        minimum_head: StatusProofArchiveHeadFloor | None = None,
    ) -> VerifiedStatusProofArchiveHeadWitnessReceipt:
        if not isinstance(head, StatusProofArchiveHead):
            raise StatusProofArchiveHeadWitnessIntegrityError("ARCHIVE_HEAD_REQUIRED")
        expected_scope = (
            _identity(expected_provider_id, "expected_provider_id"),
            _identity(expected_provider_account_id, "expected_provider_account_id"),
            _identity(expected_authority_id, "expected_authority_id"),
            _identity(expected_lookup_contract_id, "expected_lookup_contract_id"),
        )
        pinned_scope = (
            self.trust_pin.provider_id,
            self.trust_pin.provider_account_id,
            self.trust_pin.authority_id,
            self.trust_pin.lookup_contract_id,
        )
        if expected_scope != pinned_scope:
            raise StatusProofArchiveHeadWitnessIntegrityError(
                "ARCHIVE_VERIFIER_SCOPE_DOES_NOT_MATCH_WITNESS"
            )
        report, _ = verifier.verify_chain(
            head,
            expected_provider_id=expected_provider_id,
            expected_provider_account_id=expected_provider_account_id,
            expected_authority_id=expected_authority_id,
            expected_lookup_contract_id=expected_lookup_contract_id,
            expected_pinset_checkpoint=expected_pinset_checkpoint,
        )
        if getattr(report, "head", None) != head or getattr(report, "read_only", False) is not True:
            raise StatusProofArchiveHeadWitnessIntegrityError("ARCHIVE_CHAIN_VERIFICATION_REPORT_MISMATCH")
        verified_predecessor = getattr(report, "previous_head", None)
        current = self.read_head(nonce=read_nonce, minimum_head=minimum_head)
        current_head = current.head
        if current_head == head:
            return current
        if verified_predecessor != current_head:
            raise StatusProofArchiveHeadWitnessIntegrityError("ARCHIVE_HEAD_PREDECESSOR_MISMATCH")
        if current_head is None:
            if minimum_head is not None or head.generation != 1:
                raise StatusProofArchiveHeadWitnessIntegrityError("ARCHIVE_HEAD_GENESIS_FLOOR_MISMATCH")
            operation = "INITIALIZE"
            expected_generation, expected_digest, expected_object = 0, _ZERO, _ZERO
        else:
            if head.generation != current_head.generation + 1:
                raise StatusProofArchiveHeadWitnessConflict("ARCHIVE_HEAD_NOT_DIRECT_SUCCESSOR")
            operation = "ADVANCE_CAS"
            expected_generation = current_head.generation
            expected_digest = current_head.manifest_digest
            expected_object = current_head.object_sha256
        request = {
            "format": _REQUEST_FORMAT,
            "operation": operation,
            "service_id": self.trust_pin.service_id,
            "service_epoch": self.trust_pin.service_epoch,
            "cluster_id": self.trust_pin.cluster_id,
            "key_id": self.trust_pin.key_id,
            "trust_revision": self.trust_pin.trust_revision,
            "provider_id": self.trust_pin.provider_id,
            "provider_account_id": self.trust_pin.provider_account_id,
            "authority_id": self.trust_pin.authority_id,
            "lookup_contract_id": self.trust_pin.lookup_contract_id,
            "archive_id": self.trust_pin.archive_id,
            "request_id": _identity(request_id, "request_id"),
            "nonce": _nonce(request_nonce),
            "expected_generation": expected_generation,
            "expected_manifest_digest": expected_digest,
            "expected_object_sha256": expected_object,
            "new_head": head.to_dict(),
        }
        digest = archive_head_witness_request_digest(request)
        try:
            response = self.witness.publish_head_cas(request)
            verified = verify_status_proof_archive_head_witness_receipt(
                response, self.trust_pin,
                expected_nonce=request_nonce, expected_operation=operation,
                expected_request_id=request_id, expected_request_digest=digest,
                minimum_head=minimum_head,
            )
        except StatusProofArchiveHeadWitnessUnavailable:
            response = self.witness.get_request(request_id, digest, recovery_nonce)
            verified = verify_status_proof_archive_head_witness_receipt(
                response, self.trust_pin,
                expected_nonce=recovery_nonce, expected_operation="GET_REQUEST",
                expected_request_id=request_id, expected_request_digest=digest,
                minimum_head=minimum_head,
            )
            if verified.outcome != "COMMITTED" or verified.head != head:
                raise StatusProofArchiveHeadWitnessUnavailable(
                    "ARCHIVE_HEAD_UNKNOWN_OUTCOME_NOT_RECOVERED"
                )
        if verified.outcome != "COMMITTED" or verified.head != head:
            raise StatusProofArchiveHeadWitnessIntegrityError("ARCHIVE_HEAD_COMMIT_RECEIPT_MISMATCH")
        return verified


def random_archive_head_nonce() -> str:
    """Return a 256-bit single-use challenge nonce."""
    return secrets.token_hex(32)


__all__ = [
    "SQLiteStatusProofArchiveHeadWitness",
    "StatusProofArchiveHeadFloor",
    "StatusProofArchiveHeadWitness",
    "StatusProofArchiveHeadWitnessConflict",
    "StatusProofArchiveHeadWitnessCoordinator",
    "StatusProofArchiveHeadWitnessError",
    "StatusProofArchiveHeadWitnessIntegrityError",
    "StatusProofArchiveHeadWitnessTrustPin",
    "StatusProofArchiveHeadWitnessUnavailable",
    "VerifiedStatusProofArchiveHeadWitnessReceipt",
    "archive_head_witness_request_digest",
    "random_archive_head_nonce",
    "verify_status_proof_archive_head_witness_receipt",
]
