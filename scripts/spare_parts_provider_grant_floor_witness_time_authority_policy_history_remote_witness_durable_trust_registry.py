#!/usr/bin/env python3
"""Durable local reference registry for Remote Witness mTLS identities.

SQLite persistence, revision CAS, idempotent lifecycle changes and a hash-linked
audit journal are implemented for conformance testing. This module is not a
production PKI, independently monotonic trust service, or live OCSP/CRL client.
"""
from __future__ import annotations

import hashlib
import json
from contextlib import closing
import os
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Protocol

from cryptography import x509
from cryptography.hazmat.primitives import hashes

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_mtls_identity import (
    AuthenticatedRemoteWitnessPrincipal,
    RemoteWitnessMtlsAuthenticationError,
    RemoteWitnessMtlsAuthenticator,
    RemoteWitnessMtlsError,
    RemoteWitnessMtlsPrincipalBinding,
    RemoteWitnessMtlsTrustSnapshot,
)


_ALLOWED_OPERATIONS = frozenset({
    "GET_HEAD", "INITIALIZE", "ADVANCE_CAS", "GET_REQUEST", "GET_RECORD",
    "GET_AUDIT", "GET_TRUST_STATUS",
})
_ALLOWED_STATUSES = frozenset({"ACTIVE", "ROTATING", "REVOKED", "DISABLED"})
_ALLOWED_CERT_STATUS = frozenset({"GOOD", "REVOKED", "UNKNOWN"})


class DurableTrustRegistryError(ValueError):
    """Base error for the durable local Trust Registry reference."""


class DurableTrustRegistryConflict(DurableTrustRegistryError):
    """A trust revision, fingerprint, or idempotency key conflicts."""


class DurableTrustRegistryIntegrityError(DurableTrustRegistryError):
    """Persistent schema, audit chain, or certificate state is inconsistent."""


class DurableTrustRegistryStaleRevision(DurableTrustRegistryConflict):
    """The caller's expected trust revision is stale."""


def _canonical(value: object) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=True, allow_nan=False,
    )


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _identity(value: str, field: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 128:
        raise DurableTrustRegistryError(f"{field} is invalid")
    if not value[0].isalnum() or any(
        char not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._:-"
        for char in value
    ):
        raise DurableTrustRegistryError(f"{field} is invalid")
    return value


def _fingerprint(value: str) -> str:
    if not isinstance(value, str) or len(value) != 64:
        raise DurableTrustRegistryError("certificate_sha256 must be lowercase SHA-256 hex")
    if any(char not in "0123456789abcdef" for char in value):
        raise DurableTrustRegistryError("certificate_sha256 must be lowercase SHA-256 hex")
    return value


def _utc_text(value: datetime | None = None) -> str:
    instant = value or datetime.now(timezone.utc)
    if instant.tzinfo is None:
        raise DurableTrustRegistryError("timestamp must be timezone-aware")
    return instant.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_utc(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError) as exc:
        raise DurableTrustRegistryIntegrityError("stored UTC timestamp is invalid") from exc
    if parsed.tzinfo is None:
        raise DurableTrustRegistryIntegrityError("stored UTC timestamp has no timezone")
    return parsed.astimezone(timezone.utc)



def _binding_state_digest(connection: sqlite3.Connection) -> str:
    state = []
    idempotency_state = []
    for row in connection.execute(
        """SELECT certificate_sha256, certificate_der, principal_id,
                  witness_ids_json, namespace_ids_json, operations_json, status,
                  created_revision, updated_revision, retire_after_utc
           FROM certificates ORDER BY certificate_sha256"""
    ):
        state.append({
            "certificate_sha256": row["certificate_sha256"],
            "certificate_der_sha256": _sha256(bytes(row["certificate_der"])),
            "principal_id": row["principal_id"],
            "witness_ids_json": row["witness_ids_json"],
            "namespace_ids_json": row["namespace_ids_json"],
            "operations_json": row["operations_json"],
            "status": row["status"],
            "created_revision": row["created_revision"],
            "updated_revision": row["updated_revision"],
            "retire_after_utc": row["retire_after_utc"],
        })
    for row in connection.execute(
        "SELECT request_id, request_digest, result_json FROM idempotency_requests ORDER BY request_id"
    ):
        idempotency_state.append({
            "request_id": row["request_id"],
            "request_digest": row["request_digest"],
            "result_json": row["result_json"],
        })
    return _sha256(_canonical({
        "certificates": state,
        "idempotency_requests": idempotency_state,
    }).encode("utf-8"))


def _certificate_from_der(certificate_der: bytes) -> x509.Certificate:
    if type(certificate_der) is not bytes or not certificate_der:
        raise RemoteWitnessMtlsAuthenticationError("CLIENT_CERTIFICATE_REQUIRED")
    try:
        certificate = x509.load_der_x509_certificate(certificate_der)
        constraints = certificate.extensions.get_extension_for_class(x509.BasicConstraints).value
        if constraints.ca:
            raise RemoteWitnessMtlsAuthenticationError("CLIENT_CERTIFICATE_MUST_BE_LEAF")
        eku = certificate.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        if x509.oid.ExtendedKeyUsageOID.CLIENT_AUTH not in eku:
            raise RemoteWitnessMtlsAuthenticationError("CLIENT_CERTIFICATE_USAGE_INVALID")
        return certificate
    except RemoteWitnessMtlsAuthenticationError:
        raise
    except (ValueError, TypeError, x509.ExtensionNotFound) as exc:
        raise RemoteWitnessMtlsAuthenticationError("CLIENT_CERTIFICATE_INVALID") from exc


def _certificate_valid_at(certificate: x509.Certificate, now: datetime) -> bool:
    not_before = getattr(certificate, "not_valid_before_utc", None)
    not_after = getattr(certificate, "not_valid_after_utc", None)
    if not_before is None:
        not_before = certificate.not_valid_before.replace(tzinfo=timezone.utc)
    if not_after is None:
        not_after = certificate.not_valid_after.replace(tzinfo=timezone.utc)
    return not_before <= now < not_after


def _scope(values, field: str, allowed: frozenset[str] | None = None) -> frozenset[str]:
    if isinstance(values, (str, bytes)):
        raise DurableTrustRegistryError(f"{field} must be a non-empty collection")
    try:
        result = frozenset(_identity(value, field) for value in values)
    except (TypeError, ValueError) as exc:
        raise DurableTrustRegistryError(f"{field} must be a non-empty collection") from exc
    if not result:
        raise DurableTrustRegistryError(f"{field} must be a non-empty collection")
    if allowed is not None and not result.issubset(allowed):
        raise DurableTrustRegistryError(f"{field} contains an unsupported operation")
    return result


@dataclass(frozen=True)
class DurableTrustMutationResult:
    trust_revision: int
    certificate_sha256: str
    status: str
    request_id: str
    event_type: str


@dataclass(frozen=True)
class CertificateStatusEvidence:
    """A provider-validated CRL/OCSP status response and its validity window."""

    certificate_sha256: str
    status: str
    this_update: datetime
    next_update: datetime
    source: str

    def __post_init__(self) -> None:
        _fingerprint(self.certificate_sha256)
        if self.status not in _ALLOWED_CERT_STATUS:
            raise DurableTrustRegistryError("certificate status must be GOOD, REVOKED, or UNKNOWN")
        if self.source not in {"CRL", "OCSP"}:
            raise DurableTrustRegistryError("certificate status source must be CRL or OCSP")
        if self.this_update.tzinfo is None or self.next_update.tzinfo is None:
            raise DurableTrustRegistryError("certificate status timestamps must be timezone-aware")
        if self.next_update <= self.this_update:
            raise DurableTrustRegistryError("certificate status validity interval is invalid")


class CertificateStatusProvider(Protocol):
    """Adapter contract; implementations must validate signed CRL/OCSP evidence."""

    def get_certificate_status(self, certificate_sha256: str) -> CertificateStatusEvidence:
        """Return validated evidence for the exact leaf certificate fingerprint."""


class CertificateStatusCache:
    """Cache only fresh GOOD evidence; never serve stale/unknown status."""

    def __init__(self, *, maximum_validity: timedelta = timedelta(hours=1)) -> None:
        if maximum_validity <= timedelta(0):
            raise DurableTrustRegistryError("maximum_validity must be positive")
        self.maximum_validity = maximum_validity
        self._entries: dict[str, CertificateStatusEvidence] = {}
        self._lock = threading.RLock()

    def check(
        self,
        certificate_sha256: str,
        provider: CertificateStatusProvider,
        *,
        now: datetime | None = None,
    ) -> CertificateStatusEvidence:
        fingerprint = _fingerprint(certificate_sha256)
        instant = now or datetime.now(timezone.utc)
        if instant.tzinfo is None:
            raise DurableTrustRegistryError("now must be timezone-aware")
        instant = instant.astimezone(timezone.utc)
        with self._lock:
            cached = self._entries.get(fingerprint)
            if cached is not None and cached.this_update <= instant < cached.next_update:
                evidence = cached
            else:
                try:
                    evidence = provider.get_certificate_status(fingerprint)
                except Exception as exc:
                    self._entries.pop(fingerprint, None)
                    raise RemoteWitnessMtlsAuthenticationError(
                        "CERTIFICATE_STATUS_UNAVAILABLE"
                    ) from exc
                if not isinstance(evidence, CertificateStatusEvidence):
                    self._entries.pop(fingerprint, None)
                    raise RemoteWitnessMtlsAuthenticationError("CERTIFICATE_STATUS_INVALID")
                if evidence.certificate_sha256 != fingerprint:
                    self._entries.pop(fingerprint, None)
                    raise RemoteWitnessMtlsAuthenticationError("CERTIFICATE_STATUS_FINGERPRINT_MISMATCH")
                this_update = evidence.this_update.astimezone(timezone.utc)
                next_update = evidence.next_update.astimezone(timezone.utc)
                if (
                    this_update > instant
                    or next_update <= instant
                    or next_update - this_update > self.maximum_validity
                ):
                    self._entries.pop(fingerprint, None)
                    raise RemoteWitnessMtlsAuthenticationError("CERTIFICATE_STATUS_STALE")
                self._entries[fingerprint] = evidence
            if evidence.status == "REVOKED":
                raise RemoteWitnessMtlsAuthenticationError("CERTIFICATE_STATUS_REVOKED")
            if evidence.status != "GOOD":
                raise RemoteWitnessMtlsAuthenticationError("CERTIFICATE_STATUS_UNKNOWN")
            return evidence

    def invalidate(self, certificate_sha256: str) -> None:
        with self._lock:
            self._entries.pop(_fingerprint(certificate_sha256), None)


class SQLiteRemoteWitnessTrustRegistry:
    """File-backed local registry with CAS, durable idempotency and audit chaining.

    The operator-supplied admin principal allowlist and minimum revision are
    configuration inputs, not self-authenticating values read from the database.
    A caller needing rollback resistance must source the minimum revision from
    an independently protected monotonic anchor.
    """

    SCHEMA_VERSION = 1

    def __init__(
        self,
        database_path: str | Path,
        *,
        admin_principal_ids,
        minimum_trust_revision: int = 1,
        busy_timeout_ms: int = 5000,
    ) -> None:
        raw_path = str(database_path)
        if raw_path == ":memory:" or not raw_path:
            raise DurableTrustRegistryError("a file-backed SQLite database path is required")
        if isinstance(minimum_trust_revision, bool) or not isinstance(minimum_trust_revision, int) or minimum_trust_revision < 1:
            raise DurableTrustRegistryError("minimum_trust_revision must be a positive integer")
        if isinstance(busy_timeout_ms, bool) or not isinstance(busy_timeout_ms, int) or busy_timeout_ms < 1:
            raise DurableTrustRegistryError("busy_timeout_ms must be a positive integer")
        self.admin_principal_ids = _scope(admin_principal_ids, "admin_principal_id")
        self.minimum_trust_revision = minimum_trust_revision
        self.busy_timeout_ms = busy_timeout_ms
        requested_path = Path(raw_path).expanduser()
        if requested_path.is_symlink():
            raise DurableTrustRegistryError("database path must not be a symbolic link")
        requested_path.parent.mkdir(parents=True, exist_ok=True)
        self.database_path = requested_path.absolute()
        self._lock = threading.RLock()
        self.status_cache = CertificateStatusCache()
        self._initialize()
        self.verify_integrity()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            str(self.database_path),
            timeout=self.busy_timeout_ms / 1000,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute(f"PRAGMA busy_timeout={self.busy_timeout_ms}")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def _initialize(self) -> None:
        try:
            with closing(self._connect()) as connection:
                mode = connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
                if str(mode).lower() != "wal":
                    raise DurableTrustRegistryError("SQLite WAL mode is required")
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS trust_meta (
                        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                        trust_revision INTEGER NOT NULL CHECK(trust_revision >= 1),
                        audit_sequence INTEGER NOT NULL CHECK(audit_sequence >= 1),
                        audit_digest TEXT NOT NULL
                    )"""
                )
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS certificates (
                        certificate_sha256 TEXT PRIMARY KEY,
                        certificate_der BLOB NOT NULL,
                        principal_id TEXT NOT NULL,
                        witness_ids_json TEXT NOT NULL,
                        namespace_ids_json TEXT NOT NULL,
                        operations_json TEXT NOT NULL,
                        status TEXT NOT NULL CHECK(status IN ('ACTIVE','ROTATING','REVOKED','DISABLED')),
                        created_revision INTEGER NOT NULL,
                        updated_revision INTEGER NOT NULL,
                        retire_after_utc TEXT
                    )"""
                )
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS audit_events (
                        sequence INTEGER PRIMARY KEY,
                        trust_revision INTEGER NOT NULL UNIQUE,
                        event_json TEXT NOT NULL,
                        previous_digest TEXT NOT NULL,
                        event_digest TEXT NOT NULL UNIQUE
                    )"""
                )
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS idempotency_requests (
                        request_id TEXT PRIMARY KEY,
                        request_digest TEXT NOT NULL,
                        result_json TEXT NOT NULL
                    )"""
                )
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                if version not in (0, self.SCHEMA_VERSION):
                    raise DurableTrustRegistryIntegrityError("SQLite Trust Registry schema version is unsupported")
                if version == 0:
                    connection.execute(f"PRAGMA user_version={self.SCHEMA_VERSION}")
                row = connection.execute(
                    "SELECT trust_revision FROM trust_meta WHERE singleton=1"
                ).fetchone()
                if row is None:
                    body = {
                        "sequence": 1,
                        "trust_revision": 1,
                        "event_type": "BOOTSTRAP",
                        "actor_principal_id": "system-bootstrap",
                        "certificate_sha256": None,
                        "payload": {"schema_version": self.SCHEMA_VERSION},
                        "binding_state_digest": _binding_state_digest(connection),
                        "created_at_utc": _utc_text(),
                    }
                    digest = _sha256(_canonical(body).encode("utf-8"))
                    connection.execute(
                        "INSERT INTO audit_events(sequence, trust_revision, event_json, previous_digest, event_digest) VALUES(1,1,?,?,?)",
                        (_canonical(body), "0" * 64, digest),
                    )
                    connection.execute(
                        "INSERT INTO trust_meta(singleton, trust_revision, audit_sequence, audit_digest) VALUES(1,1,1,?)",
                        (digest,),
                    )
                connection.execute("COMMIT")
            os.chmod(self.database_path, 0o600)
        except (sqlite3.Error, OSError) as exc:
            raise DurableTrustRegistryError("unable to initialize SQLite Trust Registry") from exc

    def _verify_integrity(self, connection: sqlite3.Connection) -> int:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()
        if integrity is None or integrity[0] != "ok":
            raise DurableTrustRegistryIntegrityError("SQLite integrity_check failed")
        meta = connection.execute(
            "SELECT trust_revision, audit_sequence, audit_digest FROM trust_meta WHERE singleton=1"
        ).fetchone()
        if meta is None:
            raise DurableTrustRegistryIntegrityError("Trust Registry metadata is missing")
        expected_sequence = 1
        previous_digest = "0" * 64
        expected_revision = 1
        last_body = None
        for row in connection.execute(
            "SELECT sequence, trust_revision, event_json, previous_digest, event_digest FROM audit_events ORDER BY sequence"
        ):
            if row["sequence"] != expected_sequence or row["trust_revision"] != expected_revision:
                raise DurableTrustRegistryIntegrityError("Trust Registry audit sequence/revision has a gap")
            if row["previous_digest"] != previous_digest:
                raise DurableTrustRegistryIntegrityError("Trust Registry audit previous digest mismatch")
            try:
                body = json.loads(row["event_json"])
            except (TypeError, ValueError) as exc:
                raise DurableTrustRegistryIntegrityError("Trust Registry audit event JSON is invalid") from exc
            digest = _sha256(_canonical(body).encode("utf-8"))
            if digest != row["event_digest"]:
                raise DurableTrustRegistryIntegrityError("Trust Registry audit event digest mismatch")
            if body.get("sequence") != expected_sequence or body.get("trust_revision") != expected_revision:
                raise DurableTrustRegistryIntegrityError("Trust Registry audit event identity mismatch")
            previous_digest = digest
            last_body = body
            expected_sequence += 1
            expected_revision += 1
        final_sequence = expected_sequence - 1
        final_revision = expected_revision - 1
        if (
            meta["audit_sequence"] != final_sequence
            or meta["trust_revision"] != final_revision
            or meta["audit_digest"] != previous_digest
        ):
            raise DurableTrustRegistryIntegrityError("Trust Registry metadata head does not match audit chain")
        if last_body is None or last_body.get("binding_state_digest") != _binding_state_digest(connection):
            raise DurableTrustRegistryIntegrityError("Trust Registry persisted state digest mismatch")
        if final_revision < self.minimum_trust_revision:
            raise DurableTrustRegistryIntegrityError("TRUST_REVISION_BELOW_PINNED_MINIMUM")
        return final_revision

    def verify_integrity(self) -> int:
        connection = self._connect()
        try:
            connection.execute("BEGIN")
            revision = self._verify_integrity(connection)
            connection.execute("COMMIT")
            return revision
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    @property
    def trust_revision(self) -> int:
        return self.verify_integrity()

    def _require_admin(self, actor_principal_id: str) -> str:
        actor = _identity(actor_principal_id, "actor_principal_id")
        if actor not in self.admin_principal_ids:
            raise DurableTrustRegistryError("TRUST_REGISTRY_ADMIN_REQUIRED")
        return actor

    def _mutate(
        self,
        *,
        event_type: str,
        actor_principal_id: str,
        expected_trust_revision: int,
        request_id: str,
        request_payload: dict,
        certificate_sha256: str | None,
        apply: Callable[[sqlite3.Connection, int], dict],
    ) -> DurableTrustMutationResult:
        actor = self._require_admin(actor_principal_id)
        request = _identity(request_id, "request_id")
        if isinstance(expected_trust_revision, bool) or not isinstance(expected_trust_revision, int) or expected_trust_revision < 1:
            raise DurableTrustRegistryError("expected_trust_revision must be a positive integer")
        if certificate_sha256 is not None:
            certificate_sha256 = _fingerprint(certificate_sha256)
        request_digest = _sha256(_canonical({
            "event_type": event_type,
            "actor_principal_id": actor,
            "request_payload": request_payload,
        }).encode("utf-8"))
        with self._lock:
            connection = self._connect()
            try:
                connection.execute("BEGIN IMMEDIATE")
                current = self._verify_integrity(connection)
                existing = connection.execute(
                    "SELECT request_digest, result_json FROM idempotency_requests WHERE request_id=?",
                    (request,),
                ).fetchone()
                if existing is not None:
                    if existing["request_digest"] != request_digest:
                        raise DurableTrustRegistryConflict("IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_REQUEST")
                    result = json.loads(existing["result_json"])
                    connection.execute("COMMIT")
                    return DurableTrustMutationResult(**result)
                if current != expected_trust_revision:
                    raise DurableTrustRegistryStaleRevision("TRUST_REVISION_CAS_MISMATCH")
                new_revision = current + 1
                result_data = apply(connection, new_revision)
                result = DurableTrustMutationResult(
                    trust_revision=new_revision,
                    certificate_sha256=result_data["certificate_sha256"],
                    status=result_data["status"],
                    request_id=request,
                    event_type=event_type,
                )
                connection.execute(
                    "INSERT INTO idempotency_requests(request_id, request_digest, result_json) VALUES(?,?,?)",
                    (request, request_digest, _canonical(result.__dict__)),
                )
                event = {
                    "sequence": current + 1,
                    "trust_revision": new_revision,
                    "event_type": event_type,
                    "actor_principal_id": actor,
                    "certificate_sha256": certificate_sha256,
                    "payload": result_data,
                    "binding_state_digest": _binding_state_digest(connection),
                    "created_at_utc": _utc_text(),
                }
                meta = connection.execute(
                    "SELECT audit_digest FROM trust_meta WHERE singleton=1"
                ).fetchone()
                previous_digest = meta["audit_digest"]
                event_digest = _sha256(_canonical(event).encode("utf-8"))
                connection.execute(
                    "INSERT INTO audit_events(sequence, trust_revision, event_json, previous_digest, event_digest) VALUES(?,?,?,?,?)",
                    (event["sequence"], new_revision, _canonical(event), previous_digest, event_digest),
                )
                update = connection.execute(
                    "UPDATE trust_meta SET trust_revision=?, audit_sequence=?, audit_digest=? WHERE singleton=1 AND trust_revision=?",
                    (new_revision, event["sequence"], event_digest, current),
                )
                if update.rowcount != 1:
                    raise DurableTrustRegistryStaleRevision("TRUST_REVISION_CAS_MISMATCH")
                connection.execute("COMMIT")
                return result
            except Exception:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                raise
            finally:
                connection.close()

    def register_certificate(
        self,
        certificate_der: bytes,
        *,
        principal_id: str,
        witness_ids,
        namespace_ids,
        operations,
        actor_principal_id: str,
        expected_trust_revision: int,
        request_id: str,
    ) -> DurableTrustMutationResult:
        certificate = _certificate_from_der(certificate_der)
        now = datetime.now(timezone.utc)
        if not _certificate_valid_at(certificate, now):
            raise RemoteWitnessMtlsAuthenticationError("CLIENT_CERTIFICATE_OUTSIDE_VALIDITY")
        fingerprint = certificate.fingerprint(hashes.SHA256()).hex()
        principal = _identity(principal_id, "principal_id")
        witnesses = _scope(witness_ids, "witness_id")
        namespaces = _scope(namespace_ids, "namespace_id")
        allowed_operations = _scope(operations, "operation", _ALLOWED_OPERATIONS)
        payload = {
            "certificate_sha256": fingerprint,
            "principal_id": principal,
            "witness_ids": sorted(witnesses),
            "namespace_ids": sorted(namespaces),
            "operations": sorted(allowed_operations),
        }

        def apply(connection: sqlite3.Connection, revision: int) -> dict:
            if connection.execute(
                "SELECT 1 FROM certificates WHERE certificate_sha256=?", (fingerprint,)
            ).fetchone() is not None:
                raise DurableTrustRegistryConflict("CERTIFICATE_FINGERPRINT_ALREADY_REGISTERED")
            connection.execute(
                """INSERT INTO certificates(
                    certificate_sha256, certificate_der, principal_id, witness_ids_json,
                    namespace_ids_json, operations_json, status, created_revision,
                    updated_revision, retire_after_utc
                ) VALUES(?,?,?,?,?,?, 'ACTIVE', ?, ?, NULL)""",
                (
                    fingerprint, certificate_der, principal, _canonical(sorted(witnesses)),
                    _canonical(sorted(namespaces)), _canonical(sorted(allowed_operations)),
                    revision, revision,
                ),
            )
            return {"certificate_sha256": fingerprint, "status": "ACTIVE", "principal_id": principal}

        return self._mutate(
            event_type="CERTIFICATE_REGISTERED", actor_principal_id=actor_principal_id,
            expected_trust_revision=expected_trust_revision, request_id=request_id,
            request_payload=payload, certificate_sha256=fingerprint, apply=apply,
        )

    def rotate_certificate(
        self,
        old_certificate_sha256: str,
        new_certificate_der: bytes,
        *,
        actor_principal_id: str,
        expected_trust_revision: int,
        request_id: str,
        overlap_seconds: int = 0,
    ) -> DurableTrustMutationResult:
        old_fingerprint = _fingerprint(old_certificate_sha256)
        certificate = _certificate_from_der(new_certificate_der)
        now = datetime.now(timezone.utc)
        if not _certificate_valid_at(certificate, now):
            raise RemoteWitnessMtlsAuthenticationError("CLIENT_CERTIFICATE_OUTSIDE_VALIDITY")
        new_fingerprint = certificate.fingerprint(hashes.SHA256()).hex()
        if new_fingerprint == old_fingerprint:
            raise DurableTrustRegistryError("rotation requires a distinct certificate")
        if isinstance(overlap_seconds, bool) or not isinstance(overlap_seconds, int) or not 0 <= overlap_seconds <= 3600:
            raise DurableTrustRegistryError("overlap_seconds must be between 0 and 3600")
        retire_after = now + timedelta(seconds=overlap_seconds) if overlap_seconds else None
        payload = {
            "old_certificate_sha256": old_fingerprint,
            "new_certificate_sha256": new_fingerprint,
            "overlap_seconds": overlap_seconds,
        }

        def apply(connection: sqlite3.Connection, revision: int) -> dict:
            old = connection.execute(
                "SELECT * FROM certificates WHERE certificate_sha256=?", (old_fingerprint,)
            ).fetchone()
            if old is None or old["status"] != "ACTIVE":
                raise DurableTrustRegistryConflict("ROTATION_SOURCE_NOT_ACTIVE")
            if connection.execute(
                "SELECT 1 FROM certificates WHERE certificate_sha256=?", (new_fingerprint,)
            ).fetchone() is not None:
                raise DurableTrustRegistryConflict("ROTATION_TARGET_ALREADY_REGISTERED")
            old_status = "ROTATING" if overlap_seconds else "REVOKED"
            retire_text = _utc_text(retire_after) if retire_after else None
            connection.execute(
                "UPDATE certificates SET status=?, updated_revision=?, retire_after_utc=? WHERE certificate_sha256=?",
                (old_status, revision, retire_text, old_fingerprint),
            )
            connection.execute(
                """INSERT INTO certificates(
                    certificate_sha256, certificate_der, principal_id, witness_ids_json,
                    namespace_ids_json, operations_json, status, created_revision,
                    updated_revision, retire_after_utc
                ) VALUES(?,?,?,?,?,?, 'ACTIVE', ?, ?, NULL)""",
                (
                    new_fingerprint, new_certificate_der, old["principal_id"],
                    old["witness_ids_json"], old["namespace_ids_json"],
                    old["operations_json"], revision, revision,
                ),
            )
            return {
                "certificate_sha256": new_fingerprint,
                "old_certificate_sha256": old_fingerprint,
                "status": "ACTIVE",
                "old_status": old_status,
                "retire_after_utc": retire_text,
                "principal_id": old["principal_id"],
            }

        return self._mutate(
            event_type="CERTIFICATE_ROTATED", actor_principal_id=actor_principal_id,
            expected_trust_revision=expected_trust_revision, request_id=request_id,
            request_payload=payload, certificate_sha256=new_fingerprint, apply=apply,
        )

    def revoke_certificate(
        self,
        certificate_sha256: str,
        *,
        actor_principal_id: str,
        expected_trust_revision: int,
        request_id: str,
    ) -> DurableTrustMutationResult:
        return self._set_terminal_status(
            certificate_sha256, status="REVOKED", event_type="CERTIFICATE_REVOKED",
            actor_principal_id=actor_principal_id,
            expected_trust_revision=expected_trust_revision, request_id=request_id,
        )

    def disable_certificate(
        self,
        certificate_sha256: str,
        *,
        actor_principal_id: str,
        expected_trust_revision: int,
        request_id: str,
    ) -> DurableTrustMutationResult:
        return self._set_terminal_status(
            certificate_sha256, status="DISABLED", event_type="CERTIFICATE_DISABLED",
            actor_principal_id=actor_principal_id,
            expected_trust_revision=expected_trust_revision, request_id=request_id,
        )

    def _set_terminal_status(
        self,
        certificate_sha256: str,
        *,
        status: str,
        event_type: str,
        actor_principal_id: str,
        expected_trust_revision: int,
        request_id: str,
    ) -> DurableTrustMutationResult:
        fingerprint = _fingerprint(certificate_sha256)
        payload = {"certificate_sha256": fingerprint, "status": status}

        def apply(connection: sqlite3.Connection, revision: int) -> dict:
            row = connection.execute(
                "SELECT status FROM certificates WHERE certificate_sha256=?", (fingerprint,)
            ).fetchone()
            if row is None:
                raise DurableTrustRegistryConflict("CERTIFICATE_NOT_REGISTERED")
            if row["status"] in {"REVOKED", "DISABLED"}:
                if row["status"] == status:
                    return {"certificate_sha256": fingerprint, "status": status}
                raise DurableTrustRegistryConflict("CERTIFICATE_ALREADY_TERMINAL")
            connection.execute(
                "UPDATE certificates SET status=?, updated_revision=?, retire_after_utc=NULL WHERE certificate_sha256=?",
                (status, revision, fingerprint),
            )
            return {"certificate_sha256": fingerprint, "status": status}

        return self._mutate(
            event_type=event_type, actor_principal_id=actor_principal_id,
            expected_trust_revision=expected_trust_revision, request_id=request_id,
            request_payload=payload, certificate_sha256=fingerprint, apply=apply,
        )

    def finalize_rotation(
        self,
        certificate_sha256: str,
        *,
        actor_principal_id: str,
        expected_trust_revision: int,
        request_id: str,
        now: datetime | None = None,
    ) -> DurableTrustMutationResult:
        fingerprint = _fingerprint(certificate_sha256)
        instant = now or datetime.now(timezone.utc)
        if instant.tzinfo is None:
            raise DurableTrustRegistryError("now must be timezone-aware")
        payload = {"certificate_sha256": fingerprint, "status": "REVOKED"}

        def apply(connection: sqlite3.Connection, revision: int) -> dict:
            row = connection.execute(
                "SELECT status, retire_after_utc FROM certificates WHERE certificate_sha256=?",
                (fingerprint,),
            ).fetchone()
            if row is None or row["status"] != "ROTATING":
                raise DurableTrustRegistryConflict("CERTIFICATE_NOT_ROTATING")
            if row["retire_after_utc"] is None or instant.astimezone(timezone.utc) < _parse_utc(row["retire_after_utc"]):
                raise DurableTrustRegistryConflict("ROTATION_OVERLAP_NOT_EXPIRED")
            connection.execute(
                "UPDATE certificates SET status='REVOKED', updated_revision=?, retire_after_utc=NULL WHERE certificate_sha256=?",
                (revision, fingerprint),
            )
            return {"certificate_sha256": fingerprint, "status": "REVOKED"}

        return self._mutate(
            event_type="CERTIFICATE_ROTATION_FINALIZED", actor_principal_id=actor_principal_id,
            expected_trust_revision=expected_trust_revision, request_id=request_id,
            request_payload=payload, certificate_sha256=fingerprint, apply=apply,
        )

    def snapshot(self, *, minimum_trust_revision: int | None = None, now: datetime | None = None) -> RemoteWitnessMtlsTrustSnapshot:
        minimum = self.minimum_trust_revision
        if minimum_trust_revision is not None:
            if isinstance(minimum_trust_revision, bool) or not isinstance(minimum_trust_revision, int) or minimum_trust_revision < 1:
                raise DurableTrustRegistryError("minimum_trust_revision must be a positive integer")
            minimum = max(minimum, minimum_trust_revision)
        instant = now or datetime.now(timezone.utc)
        if instant.tzinfo is None:
            raise DurableTrustRegistryError("now must be timezone-aware")
        instant = instant.astimezone(timezone.utc)
        connection = self._connect()
        try:
            connection.execute("BEGIN")
            revision = self._verify_integrity(connection)
            if revision < minimum:
                raise DurableTrustRegistryIntegrityError("TRUST_REVISION_BELOW_PINNED_MINIMUM")
            bindings = []
            rows = connection.execute(
                "SELECT * FROM certificates ORDER BY certificate_sha256"
            ).fetchall()
            for row in rows:
                cert = _certificate_from_der(bytes(row["certificate_der"]))
                if cert.fingerprint(hashes.SHA256()).hex() != row["certificate_sha256"]:
                    raise DurableTrustRegistryIntegrityError("stored certificate fingerprint mismatch")
                status = row["status"]
                if status == "ROTATING":
                    retire = _parse_utc(row["retire_after_utc"]) if row["retire_after_utc"] else instant
                    status = "ACTIVE" if instant < retire else "REVOKED"
                try:
                    witnesses = frozenset(json.loads(row["witness_ids_json"]))
                    namespaces = frozenset(json.loads(row["namespace_ids_json"]))
                    operations = frozenset(json.loads(row["operations_json"]))
                    binding = RemoteWitnessMtlsPrincipalBinding(
                        certificate_sha256=row["certificate_sha256"],
                        principal_id=row["principal_id"],
                        witness_ids=witnesses,
                        namespace_ids=namespaces,
                        operations=operations,
                        status=status,
                    )
                except (TypeError, ValueError, RemoteWitnessMtlsError) as exc:
                    raise DurableTrustRegistryIntegrityError("stored certificate binding is invalid") from exc
                bindings.append(binding)
            connection.execute("COMMIT")
            return RemoteWitnessMtlsTrustSnapshot(trust_revision=revision, bindings=tuple(bindings))
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    def authenticate_peer_certificate_der(
        self,
        certificate_der: bytes,
        *,
        witness_id: str,
        namespace_id: str,
        operation: str,
        status_provider: CertificateStatusProvider | None = None,
        now: datetime | None = None,
    ) -> AuthenticatedRemoteWitnessPrincipal:
        instant = now or datetime.now(timezone.utc)
        if instant.tzinfo is None:
            raise DurableTrustRegistryError("now must be timezone-aware")
        instant = instant.astimezone(timezone.utc)
        certificate = _certificate_from_der(certificate_der)
        if not _certificate_valid_at(certificate, instant):
            raise RemoteWitnessMtlsAuthenticationError("CLIENT_CERTIFICATE_OUTSIDE_VALIDITY")
        fingerprint = certificate.fingerprint(hashes.SHA256()).hex()
        snapshot = self.snapshot(now=instant)
        authenticated = RemoteWitnessMtlsAuthenticator(snapshot).authenticate_peer_certificate_der(
            certificate_der,
            witness_id=witness_id,
            namespace_id=namespace_id,
            operation=operation,
        )
        if status_provider is not None:
            self.status_cache.check(fingerprint, status_provider, now=instant)
        return authenticated

    def authenticate_tls_socket(
        self,
        tls_socket,
        *,
        witness_id: str,
        namespace_id: str,
        operation: str,
        status_provider: CertificateStatusProvider | None = None,
        now: datetime | None = None,
    ) -> AuthenticatedRemoteWitnessPrincipal:
        """Authenticate the peer leaf from an established TLS socket on each request."""
        if not callable(getattr(tls_socket, "getpeercert", None)):
            raise RemoteWitnessMtlsAuthenticationError("TLS_PEER_CERTIFICATE_UNAVAILABLE")
        try:
            peer_der = tls_socket.getpeercert(binary_form=True)
        except (OSError, ValueError) as exc:
            raise RemoteWitnessMtlsAuthenticationError("TLS_PEER_CERTIFICATE_UNAVAILABLE") from exc
        return self.authenticate_peer_certificate_der(
            peer_der,
            witness_id=witness_id,
            namespace_id=namespace_id,
            operation=operation,
            status_provider=status_provider,
            now=now,
        )

    def get_binding_status(self, certificate_sha256: str) -> str:
        fingerprint = _fingerprint(certificate_sha256)
        connection = self._connect()
        try:
            connection.execute("BEGIN")
            self._verify_integrity(connection)
            row = connection.execute(
                "SELECT status, retire_after_utc FROM certificates WHERE certificate_sha256=?",
                (fingerprint,),
            ).fetchone()
            connection.execute("COMMIT")
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()
        if row is None:
            raise DurableTrustRegistryConflict("CERTIFICATE_NOT_REGISTERED")
        if row["status"] == "ROTATING":
            end = _parse_utc(row["retire_after_utc"]) if row["retire_after_utc"] else datetime.min.replace(tzinfo=timezone.utc)
            return "ACTIVE" if datetime.now(timezone.utc) < end else "REVOKED"
        return row["status"]

    def audit_events(self) -> tuple[dict, ...]:
        connection = self._connect()
        try:
            connection.execute("BEGIN")
            self._verify_integrity(connection)
            rows = connection.execute(
                "SELECT event_json FROM audit_events ORDER BY sequence"
            ).fetchall()
            connection.execute("COMMIT")
            return tuple(json.loads(row["event_json"]) for row in rows)
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()


__all__ = [
    "DurableTrustRegistryError",
    "DurableTrustRegistryConflict",
    "DurableTrustRegistryIntegrityError",
    "DurableTrustRegistryStaleRevision",
    "DurableTrustMutationResult",
    "CertificateStatusEvidence",
    "CertificateStatusProvider",
    "CertificateStatusCache",
    "SQLiteRemoteWitnessTrustRegistry",
]
