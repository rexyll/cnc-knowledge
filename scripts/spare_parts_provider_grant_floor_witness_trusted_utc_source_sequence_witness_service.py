#!/usr/bin/env python3
"""Durable SQLite and mTLS HTTPS service for TrustedUtcSource sequence witnessing.

This is a transportable reference implementation. SQLite transactions provide
single-database linearizable compare-and-swap; they do not make the host, disk,
administrator, backups or signing key an independent production fault domain.
Deploy the service on a separately administered host and configure an external
trust pin before treating it as an out-of-process witness.
"""
from __future__ import annotations

import base64
import hashlib
import http.client
import json
import os
import re
import secrets
import socket
import sqlite3
import ssl
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlsplit

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness import (
    InMemoryTrustedUtcSourceSequenceCheckpointWitness,
    TrustedUtcSourceSequenceCheckpoint,
    TrustedUtcSourceSequenceWitnessBootstrapRequired,
    TrustedUtcSourceSequenceWitnessConflict,
    TrustedUtcSourceSequenceWitnessError,
    TrustedUtcSourceSequenceWitnessIntegrityError,
    TrustedUtcSourceSequenceWitnessRecord,
    TrustedUtcSourceSequenceWitnessUnavailable,
)

_SCHEMA_VERSION = 1
_APPLICATION_ID = 0x43545731
_ZERO = "0" * 64
_IDENTITY_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_NONCE_RE = re.compile(r"[0-9a-f]{64}\Z")
_FINGERPRINT_RE = re.compile(r"[0-9a-f]{64}\Z")
_STORE_DOMAIN = b"cnc-trusted-utc-source-sequence-witness-receipt-v1\x00"
_REQUEST_FORMAT = "cnc-trusted-utc-source-sequence-witness-request-v1"
_RECEIPT_FORMAT = "cnc-trusted-utc-source-sequence-witness-receipt-v1"
_ROUTE = "/v1/witness/sequence"
_FORBIDDEN_IDENTITY_HEADERS = frozenset({
    "principal-id",
    "x-principal-id",
    "x-client-id",
    "x-witness-id",
    "x-namespace-id",
    "x-authenticated-principal",
    "x-remote-witness-principal",
})


class TrustedUtcSourceSequenceWitnessServiceError(RuntimeError):
    """Base error for the durable/remote Witness reference service."""


class TrustedUtcSourceSequenceWitnessServiceAuthenticationError(
    TrustedUtcSourceSequenceWitnessServiceError
):
    """A TLS peer is missing, unknown or revoked."""


class TrustedUtcSourceSequenceWitnessServiceAuthorizationError(
    TrustedUtcSourceSequenceWitnessServiceError
):
    """A valid peer certificate is not authorized for the requested namespace/action."""


class TrustedUtcSourceSequenceWitnessServiceRemoteError(
    TrustedUtcSourceSequenceWitnessServiceError
):
    """A remote response or HTTP operation is invalid."""


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _IDENTITY_RE.fullmatch(value):
        raise TrustedUtcSourceSequenceWitnessIntegrityError(f"{field.upper()}_INVALID")
    return value


def _strict_digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _DIGEST_RE.fullmatch(value):
        raise TrustedUtcSourceSequenceWitnessIntegrityError(f"{field.upper()}_INVALID")
    return value


def _strict_json_object(raw: bytes) -> dict[str, Any]:
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def reject_constant(value: str):
        raise ValueError(f"non-finite JSON value: {value}")

    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=pairs,
            parse_constant=reject_constant,
        )
    except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
            "JSON_BODY_INVALID"
        ) from exc
    if not isinstance(value, dict):
        raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
            "JSON_BODY_MUST_BE_OBJECT"
        )
    return value


def _canonical_object(raw: bytes, field: str) -> dict[str, Any]:
    value = _strict_json_object(raw)
    try:
        if rfc8785.dumps(value) != raw:
            raise ValueError("non-canonical JSON")
    except Exception as exc:
        raise TrustedUtcSourceSequenceWitnessIntegrityError(
            f"{field.upper()}_NONCANONICAL"
        ) from exc
    return value


def _decode_checkpoint(value: Any) -> TrustedUtcSourceSequenceCheckpoint:
    expected = set(TrustedUtcSourceSequenceCheckpoint(
        witness_id="witness-schema",
        namespace_id="namespace-schema",
        issuer_id="issuer-schema",
        issuer_epoch=1,
        issuer_cluster_id="issuer-cluster",
        issuer_key_id="issuer-key",
        issuer_trust_revision=1,
        issuer_public_key_sha256=_ZERO,
        source_id="source-schema",
        source_authority_id="source-authority",
        source_authority_epoch=1,
        source_cluster_id="source-cluster",
        source_key_id="source-key",
        source_trust_revision=1,
        source_public_key_sha256=_ZERO,
        source_pin_sha256=_ZERO,
        issuer_sequence=0,
        issuer_event_digest=_ZERO,
        issuer_previous_event_digest=_ZERO,
        source_sequence=0,
        source_attestation_digest=_ZERO,
        source_previous_attestation_digest=_ZERO,
    ).to_wire())
    if not isinstance(value, Mapping) or set(value) != expected:
        raise TrustedUtcSourceSequenceWitnessIntegrityError(
            "CHECKPOINT_WIRE_FIELDS_MISMATCH"
        )
    if value.get("format") != "cnc-trusted-utc-source-sequence-checkpoint-v1":
        raise TrustedUtcSourceSequenceWitnessIntegrityError(
            "CHECKPOINT_WIRE_FORMAT_INVALID"
        )
    return TrustedUtcSourceSequenceCheckpoint(
        witness_id=value["witness_id"],
        namespace_id=value["namespace_id"],
        issuer_id=value["issuer_id"],
        issuer_epoch=value["issuer_epoch"],
        issuer_cluster_id=value["issuer_cluster_id"],
        issuer_key_id=value["issuer_key_id"],
        issuer_trust_revision=value["issuer_trust_revision"],
        issuer_public_key_sha256=value["issuer_public_key_sha256"],
        source_id=value["source_id"],
        source_authority_id=value["source_authority_id"],
        source_authority_epoch=value["source_authority_epoch"],
        source_cluster_id=value["source_cluster_id"],
        source_key_id=value["source_key_id"],
        source_trust_revision=value["source_trust_revision"],
        source_public_key_sha256=value["source_public_key_sha256"],
        source_pin_sha256=value["source_pin_sha256"],
        issuer_sequence=value["issuer_sequence"],
        issuer_event_digest=value["issuer_event_digest"],
        issuer_previous_event_digest=value["issuer_previous_event_digest"],
        source_sequence=value["source_sequence"],
        source_attestation_digest=value["source_attestation_digest"],
        source_previous_attestation_digest=value[
            "source_previous_attestation_digest"
        ],
    )


def _decode_record(value: Any) -> TrustedUtcSourceSequenceWitnessRecord:
    expected = {
        "format",
        "witness_id",
        "namespace_id",
        "sequence",
        "previous_record_digest",
        "request_id",
        "operation",
        "checkpoint",
        "checkpoint_digest",
        "record_digest",
    }
    if not isinstance(value, Mapping) or set(value) != expected:
        raise TrustedUtcSourceSequenceWitnessIntegrityError(
            "WITNESS_RECORD_WIRE_FIELDS_MISMATCH"
        )
    if value.get("format") != "cnc-trusted-utc-source-sequence-witness-record-v1":
        raise TrustedUtcSourceSequenceWitnessIntegrityError(
            "WITNESS_RECORD_WIRE_FORMAT_INVALID"
        )
    checkpoint = _decode_checkpoint(value["checkpoint"])
    if value["checkpoint_digest"] != checkpoint.checkpoint_digest:
        raise TrustedUtcSourceSequenceWitnessIntegrityError(
            "WITNESS_RECORD_CHECKPOINT_DIGEST_MISMATCH"
        )
    return TrustedUtcSourceSequenceWitnessRecord(
        witness_id=value["witness_id"],
        namespace_id=value["namespace_id"],
        sequence=value["sequence"],
        previous_record_digest=value["previous_record_digest"],
        request_id=value["request_id"],
        operation=value["operation"],
        checkpoint=checkpoint,
        record_digest=value["record_digest"],
    )


class SQLiteTrustedUtcSourceSequenceCheckpointWitness:
    """Durable append-only Witness record chain backed by one SQLite database.

    Each write uses BEGIN IMMEDIATE and a compare-and-swap against the stored
    witness head. WAL plus synchronous=FULL supports durable process-restart
    semantics for the configured SQLite storage. This is not a multi-host
    consensus service and remains subject to the host/storage restore domain.
    """

    reference_only = True
    durable_sqlite = True
    independent_fault_domain = False

    def __init__(
        self,
        database: str | Path,
        *,
        witness_id: str,
        attestation_key_id: str,
        attestation_signing_key: Ed25519PrivateKey | bytes,
        timeout: float = 5.0,
    ) -> None:
        self.path = Path(database).expanduser()
        if str(database) == ":memory:" or not self.path.name:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "DURABLE_WITNESS_DATABASE_PATH_REQUIRED"
            )
        self.witness_id = _identity(witness_id, "witness_id")
        self.attestation_key_id = _identity(attestation_key_id, "attestation_key_id")
        if isinstance(attestation_signing_key, bytes):
            if len(attestation_signing_key) != 32:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "WITNESS_SIGNING_KEY_LENGTH_INVALID"
                )
            self._signing_key = Ed25519PrivateKey.from_private_bytes(
                attestation_signing_key
            )
        elif isinstance(attestation_signing_key, Ed25519PrivateKey):
            self._signing_key = attestation_signing_key
        else:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_SIGNING_KEY_REQUIRED"
            )
        self.public_key = self._signing_key.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )
        self.public_key_sha256 = hashlib.sha256(self.public_key).hexdigest()
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or timeout <= 0
            or timeout > 120
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_SQLITE_TIMEOUT_INVALID"
            )
        self.timeout = float(timeout)
        self.after_commit_hook = None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            str(self.path),
            timeout=self.timeout,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute(f"PRAGMA busy_timeout={int(self.timeout * 1000)}")
        return connection

    def _initialize(self) -> None:
        connection = self._connect()
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            application_id = int(connection.execute("PRAGMA application_id").fetchone()[0])
            if version == 0:
                existing = connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' "
                    "AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
                if existing:
                    raise TrustedUtcSourceSequenceWitnessIntegrityError(
                        "WITNESS_DATABASE_UNVERSIONED_SCHEMA_PRESENT"
                    )
                if application_id not in {0, _APPLICATION_ID}:
                    raise TrustedUtcSourceSequenceWitnessIntegrityError(
                        "WITNESS_DATABASE_APPLICATION_ID_INVALID"
                    )
                connection.executescript("""
                    BEGIN EXCLUSIVE;
                    CREATE TABLE witness_config (
                        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                        witness_id TEXT NOT NULL,
                        attestation_key_id TEXT NOT NULL,
                        public_key_sha256 TEXT NOT NULL,
                        public_key BLOB NOT NULL,
                        schema_version INTEGER NOT NULL
                    );
                    CREATE TABLE witness_namespaces (
                        namespace_id TEXT PRIMARY KEY,
                        head_sequence INTEGER NOT NULL CHECK(head_sequence>=0),
                        head_record_digest TEXT NOT NULL,
                        genesis_marker TEXT NOT NULL
                    );
                    CREATE TABLE witness_records (
                        namespace_id TEXT NOT NULL,
                        sequence INTEGER NOT NULL CHECK(sequence>=1),
                        request_id TEXT NOT NULL,
                        operation TEXT NOT NULL CHECK(operation IN ('BOOTSTRAP','ADVANCE')),
                        record_digest TEXT NOT NULL,
                        record_json BLOB NOT NULL,
                        PRIMARY KEY(namespace_id,sequence),
                        UNIQUE(namespace_id,request_id),
                        FOREIGN KEY(namespace_id) REFERENCES witness_namespaces(namespace_id)
                    );
                    CREATE TABLE witness_requests (
                        namespace_id TEXT NOT NULL,
                        request_id TEXT NOT NULL,
                        request_digest TEXT NOT NULL,
                        record_sequence INTEGER NOT NULL,
                        PRIMARY KEY(namespace_id,request_id),
                        FOREIGN KEY(namespace_id,record_sequence)
                            REFERENCES witness_records(namespace_id,sequence)
                    );
                    CREATE TRIGGER witness_records_no_update
                    BEFORE UPDATE ON witness_records BEGIN
                        SELECT RAISE(ABORT,'Witness records are append-only');
                    END;
                    CREATE TRIGGER witness_records_no_delete
                    BEFORE DELETE ON witness_records BEGIN
                        SELECT RAISE(ABORT,'Witness records are append-only');
                    END;
                    CREATE TRIGGER witness_requests_no_update
                    BEFORE UPDATE ON witness_requests BEGIN
                        SELECT RAISE(ABORT,'Witness requests are append-only');
                    END;
                    CREATE TRIGGER witness_requests_no_delete
                    BEFORE DELETE ON witness_requests BEGIN
                        SELECT RAISE(ABORT,'Witness requests are append-only');
                    END;
                    CREATE TRIGGER witness_config_no_update
                    BEFORE UPDATE ON witness_config BEGIN
                        SELECT RAISE(ABORT,'Witness identity is pinned');
                    END;
                    CREATE TRIGGER witness_config_no_delete
                    BEFORE DELETE ON witness_config BEGIN
                        SELECT RAISE(ABORT,'Witness identity is pinned');
                    END;
                """)
                connection.execute(
                    "INSERT INTO witness_config VALUES(1,?,?,?,?,?)",
                    (
                        self.witness_id,
                        self.attestation_key_id,
                        self.public_key_sha256,
                        self.public_key,
                        _SCHEMA_VERSION,
                    ),
                )
                connection.execute(f"PRAGMA application_id={_APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")
                connection.execute("COMMIT")
                try:
                    os.chmod(self.path, 0o600)
                except OSError:
                    pass
            elif version != _SCHEMA_VERSION or application_id != _APPLICATION_ID:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "WITNESS_DATABASE_SCHEMA_VERSION_OR_APPLICATION_ID_INVALID"
                )
            self._validate_config(connection)
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    def _validate_config(self, connection: sqlite3.Connection) -> None:
        row = connection.execute(
            "SELECT * FROM witness_config WHERE singleton=1"
        ).fetchone()
        if row is None:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_DATABASE_CONFIG_MISSING"
            )
        if (
            row["witness_id"] != self.witness_id
            or row["attestation_key_id"] != self.attestation_key_id
            or bytes(row["public_key"]) != self.public_key
            or row["public_key_sha256"] != self.public_key_sha256
            or row["schema_version"] != _SCHEMA_VERSION
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_PINNED_SIGNER_OR_SCHEMA_DRIFT"
            )

    @staticmethod
    def _make_record(
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
        *,
        sequence: int,
        previous_record_digest: str,
        request_id: str,
        operation: str,
    ) -> TrustedUtcSourceSequenceWitnessRecord:
        return InMemoryTrustedUtcSourceSequenceCheckpointWitness._make_record(
            checkpoint,
            sequence=sequence,
            previous_record_digest=previous_record_digest,
            request_id=request_id,
            operation=operation,
        )

    @staticmethod
    def _request_digest(
        operation: str,
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
        *,
        expected_sequence: int | None = None,
        expected_record_digest: str | None = None,
    ) -> str:
        return InMemoryTrustedUtcSourceSequenceCheckpointWitness._request_digest(
            operation,
            checkpoint,
            expected_sequence=expected_sequence,
            expected_record_digest=expected_record_digest,
        )

    @staticmethod
    def _validate_genesis(checkpoint: TrustedUtcSourceSequenceCheckpoint) -> None:
        InMemoryTrustedUtcSourceSequenceCheckpointWitness._validate_genesis(checkpoint)

    def _load_record(
        self,
        connection: sqlite3.Connection,
        namespace_id: str,
        sequence: int,
    ) -> TrustedUtcSourceSequenceWitnessRecord:
        row = connection.execute(
            "SELECT record_json FROM witness_records WHERE namespace_id=? AND sequence=?",
            (namespace_id, sequence),
        ).fetchone()
        if row is None:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_RECORD_MISSING"
            )
        value = _canonical_object(bytes(row["record_json"]), "witness_record")
        record = _decode_record(value)
        return record

    def _validate_history(
        self,
        connection: sqlite3.Connection,
        namespace_id: str,
    ) -> TrustedUtcSourceSequenceWitnessRecord | None:
        namespace = connection.execute(
            "SELECT * FROM witness_namespaces WHERE namespace_id=?",
            (namespace_id,),
        ).fetchone()
        if namespace is None:
            record_count = connection.execute(
                "SELECT COUNT(*) FROM witness_records WHERE namespace_id=?",
                (namespace_id,),
            ).fetchone()[0]
            request_count = connection.execute(
                "SELECT COUNT(*) FROM witness_requests WHERE namespace_id=?",
                (namespace_id,),
            ).fetchone()[0]
            if record_count or request_count:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "WITNESS_ORPHAN_HISTORY_WITHOUT_NAMESPACE"
                )
            return None

        rows = connection.execute(
            "SELECT sequence,request_id,operation,record_digest "
            "FROM witness_records WHERE namespace_id=? ORDER BY sequence",
            (namespace_id,),
        ).fetchall()
        if not rows:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_NAMESPACE_HAS_EMPTY_RECORD_CHAIN"
            )
        previous_record: TrustedUtcSourceSequenceWitnessRecord | None = None
        last_record: TrustedUtcSourceSequenceWitnessRecord | None = None
        for expected_sequence, row in enumerate(rows, start=1):
            if row["sequence"] != expected_sequence:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "WITNESS_RECORD_SEQUENCE_GAP"
                )
            record = self._load_record(connection, namespace_id, expected_sequence)
            if (
                record.witness_id != self.witness_id
                or record.namespace_id != namespace_id
                or record.sequence != expected_sequence
                or record.request_id != row["request_id"]
                or record.operation != row["operation"]
                or record.record_digest != row["record_digest"]
            ):
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "WITNESS_RECORD_INDEX_MISMATCH"
                )
            if expected_sequence == 1:
                self._validate_genesis(record.checkpoint)
                if (
                    record.operation != "BOOTSTRAP"
                    or record.previous_record_digest != _ZERO
                ):
                    raise TrustedUtcSourceSequenceWitnessIntegrityError(
                        "WITNESS_GENESIS_RECORD_INVALID"
                    )
            else:
                if previous_record is None:
                    raise TrustedUtcSourceSequenceWitnessIntegrityError(
                        "WITNESS_HISTORY_PREDECESSOR_MISSING"
                    )
                previous = previous_record.checkpoint
                current = record.checkpoint
                if (
                    record.operation != "ADVANCE"
                    or record.previous_record_digest != previous_record.record_digest
                    or current.identity_tuple != previous.identity_tuple
                    or current.issuer_sequence != previous.issuer_sequence + 1
                    or current.issuer_previous_event_digest
                        != previous.issuer_event_digest
                    or current.source_sequence <= previous.source_sequence
                    or current.source_previous_attestation_digest
                        != previous.source_attestation_digest
                ):
                    raise TrustedUtcSourceSequenceWitnessIntegrityError(
                        "WITNESS_HISTORY_SUCCESSOR_INVALID"
                    )
            request = connection.execute(
                "SELECT request_digest,record_sequence FROM witness_requests "
                "WHERE namespace_id=? AND request_id=?",
                (namespace_id, record.request_id),
            ).fetchone()
            if request is None or request["record_sequence"] != expected_sequence:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "WITNESS_REQUEST_INDEX_MISSING_OR_INVALID"
                )
            if record.operation == "BOOTSTRAP":
                expected_request_digest = self._request_digest(
                    "BOOTSTRAP", record.checkpoint
                )
            else:
                expected_request_digest = self._request_digest(
                    "ADVANCE",
                    record.checkpoint,
                    expected_sequence=expected_sequence - 1,
                    expected_record_digest=record.previous_record_digest,
                )
            if request["request_digest"] != expected_request_digest:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "WITNESS_REQUEST_DIGEST_MISMATCH"
                )
            previous_record = record
            last_record = record

        request_count = connection.execute(
            "SELECT COUNT(*) FROM witness_requests WHERE namespace_id=?",
            (namespace_id,),
        ).fetchone()[0]
        if request_count != len(rows):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_REQUEST_RECORD_CARDINALITY_MISMATCH"
            )
        if (
            namespace["head_sequence"] != last_record.sequence
            or namespace["head_record_digest"] != last_record.record_digest
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_HEAD_DOES_NOT_MATCH_RECORD_CHAIN"
            )
        return last_record

    def _record_for_request(
        self,
        connection: sqlite3.Connection,
        namespace_id: str,
        request_id: str,
        request_digest: str,
    ) -> TrustedUtcSourceSequenceWitnessRecord | None:
        row = connection.execute(
            "SELECT request_digest,record_sequence FROM witness_requests "
            "WHERE namespace_id=? AND request_id=?",
            (namespace_id, request_id),
        ).fetchone()
        if row is None:
            return None
        if row["request_digest"] != request_digest:
            raise TrustedUtcSourceSequenceWitnessConflict(
                "WITNESS_REQUEST_ID_REUSE"
            )
        return self._load_record(
            connection, namespace_id, int(row["record_sequence"])
        )

    def _insert_record(
        self,
        connection: sqlite3.Connection,
        record: TrustedUtcSourceSequenceWitnessRecord,
        request_digest: str,
    ) -> None:
        raw = rfc8785.dumps(record.to_wire())
        connection.execute(
            "INSERT INTO witness_records VALUES(?,?,?,?,?,?)",
            (
                record.namespace_id,
                record.sequence,
                record.request_id,
                record.operation,
                record.record_digest,
                raw,
            ),
        )
        connection.execute(
            "INSERT INTO witness_requests VALUES(?,?,?,?)",
            (
                record.namespace_id,
                record.request_id,
                request_digest,
                record.sequence,
            ),
        )

    def _after_commit(self, operation: str) -> None:
        if self.after_commit_hook is None:
            return
        try:
            self.after_commit_hook(operation)
        except Exception as exc:
            raise TrustedUtcSourceSequenceWitnessUnavailable(
                f"WITNESS_{operation}_RESPONSE_LOST_AFTER_COMMIT"
            ) from exc

    def read(
        self, witness_id: str, namespace_id: str
    ) -> TrustedUtcSourceSequenceWitnessRecord | None:
        if _identity(witness_id, "witness_id") != self.witness_id:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_ID_MISMATCH"
            )
        namespace_id = _identity(namespace_id, "namespace_id")
        connection = self._connect()
        try:
            connection.execute("BEGIN")
            self._validate_config(connection)
            record = self._validate_history(connection, namespace_id)
            connection.execute("COMMIT")
            return record
        except (TrustedUtcSourceSequenceWitnessError,):
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        except sqlite3.Error as exc:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise TrustedUtcSourceSequenceWitnessUnavailable(
                "WITNESS_SQLITE_READ_UNAVAILABLE"
            ) from exc
        finally:
            connection.close()

    def initialize(
        self,
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
        *,
        request_id: str,
    ) -> TrustedUtcSourceSequenceWitnessRecord:
        _identity(request_id, "request_id")
        if checkpoint.witness_id != self.witness_id:
            raise TrustedUtcSourceSequenceWitnessIntegrityError("WITNESS_ID_MISMATCH")
        self._validate_genesis(checkpoint)
        namespace_id = _identity(checkpoint.namespace_id, "namespace_id")
        request_digest = self._request_digest("BOOTSTRAP", checkpoint)
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            self._validate_config(connection)
            self._validate_history(connection, namespace_id)
            existing = self._record_for_request(
                connection, namespace_id, request_id, request_digest
            )
            if existing is not None:
                connection.execute("COMMIT")
                return existing
            namespace = connection.execute(
                "SELECT namespace_id FROM witness_namespaces WHERE namespace_id=?",
                (namespace_id,),
            ).fetchone()
            if namespace is not None:
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "WITNESS_ALREADY_BOOTSTRAPPED"
                )
            connection.execute(
                "INSERT INTO witness_namespaces VALUES(?,?,?,?)",
                (namespace_id, 0, _ZERO, "GENESIS"),
            )
            record = self._make_record(
                checkpoint,
                sequence=1,
                previous_record_digest=_ZERO,
                request_id=request_id,
                operation="BOOTSTRAP",
            )
            self._insert_record(connection, record, request_digest)
            cursor = connection.execute(
                "UPDATE witness_namespaces SET head_sequence=1,head_record_digest=? "
                "WHERE namespace_id=? AND head_sequence=0 AND head_record_digest=?",
                (record.record_digest, namespace_id, _ZERO),
            )
            if cursor.rowcount != 1:
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "WITNESS_BOOTSTRAP_COMPARE_AND_SWAP_FAILED"
                )
            connection.execute("COMMIT")
        except TrustedUtcSourceSequenceWitnessError:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        except sqlite3.Error as exc:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise TrustedUtcSourceSequenceWitnessUnavailable(
                "WITNESS_SQLITE_BOOTSTRAP_UNAVAILABLE"
            ) from exc
        finally:
            connection.close()
        self._after_commit("BOOTSTRAP")
        return record

    def advance(
        self,
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
        *,
        expected_sequence: int,
        expected_record_digest: str,
        request_id: str,
    ) -> TrustedUtcSourceSequenceWitnessRecord:
        if isinstance(expected_sequence, bool) or not isinstance(expected_sequence, int) or expected_sequence < 1:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "EXPECTED_WITNESS_SEQUENCE_INVALID"
            )
        _strict_digest(expected_record_digest, "expected_record_digest")
        _identity(request_id, "request_id")
        if checkpoint.witness_id != self.witness_id:
            raise TrustedUtcSourceSequenceWitnessIntegrityError("WITNESS_ID_MISMATCH")
        namespace_id = _identity(checkpoint.namespace_id, "namespace_id")
        request_digest = self._request_digest(
            "ADVANCE",
            checkpoint,
            expected_sequence=expected_sequence,
            expected_record_digest=expected_record_digest,
        )
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            self._validate_config(connection)
            current = self._validate_history(connection, namespace_id)
            existing = self._record_for_request(
                connection, namespace_id, request_id, request_digest
            )
            if existing is not None:
                connection.execute("COMMIT")
                return existing
            if current is None:
                raise TrustedUtcSourceSequenceWitnessBootstrapRequired(
                    "WITNESS_BOOTSTRAP_REQUIRED"
                )
            if (
                current.sequence != expected_sequence
                or current.record_digest != expected_record_digest
            ):
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "WITNESS_EXPECTED_HEAD_MISMATCH"
                )
            previous = current.checkpoint
            if checkpoint.identity_tuple != previous.identity_tuple:
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "WITNESS_PINNED_IDENTITY_CHANGED"
                )
            if (
                checkpoint.issuer_sequence != previous.issuer_sequence + 1
                or checkpoint.issuer_previous_event_digest != previous.issuer_event_digest
                or checkpoint.source_sequence <= previous.source_sequence
                or checkpoint.source_previous_attestation_digest
                    != previous.source_attestation_digest
            ):
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "WITNESS_CHECKPOINT_NOT_A_MONOTONIC_SUCCESSOR"
                )
            record = self._make_record(
                checkpoint,
                sequence=current.sequence + 1,
                previous_record_digest=current.record_digest,
                request_id=request_id,
                operation="ADVANCE",
            )
            self._insert_record(connection, record, request_digest)
            cursor = connection.execute(
                "UPDATE witness_namespaces SET head_sequence=?,head_record_digest=? "
                "WHERE namespace_id=? AND head_sequence=? AND head_record_digest=?",
                (
                    record.sequence,
                    record.record_digest,
                    namespace_id,
                    expected_sequence,
                    expected_record_digest,
                ),
            )
            if cursor.rowcount != 1:
                raise TrustedUtcSourceSequenceWitnessConflict(
                    "WITNESS_EXPECTED_HEAD_MISMATCH"
                )
            connection.execute("COMMIT")
        except TrustedUtcSourceSequenceWitnessError:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        except sqlite3.Error as exc:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise TrustedUtcSourceSequenceWitnessUnavailable(
                "WITNESS_SQLITE_ADVANCE_UNAVAILABLE"
            ) from exc
        finally:
            connection.close()
        self._after_commit("ADVANCE")
        return record

    def sign_receipt(self, body: Mapping[str, Any]) -> str:
        signature = self._signing_key.sign(_STORE_DOMAIN + rfc8785.dumps(dict(body)))
        return base64.b64encode(signature).decode("ascii")


@dataclass(frozen=True)
class TrustedUtcSourceSequenceWitnessMtlsClientIdentity:
    client_id: str
    certificate_fingerprint_sha256: str
    witness_id: str
    allowed_namespace_ids: frozenset[str]
    allowed_operations: frozenset[str]

    def __post_init__(self) -> None:
        _identity(self.client_id, "client_id")
        _identity(self.witness_id, "witness_id")
        if (
            not isinstance(self.certificate_fingerprint_sha256, str)
            or not _FINGERPRINT_RE.fullmatch(self.certificate_fingerprint_sha256)
        ):
            raise TrustedUtcSourceSequenceWitnessServiceAuthenticationError(
                "CLIENT_CERTIFICATE_FINGERPRINT_INVALID"
            )
        if not isinstance(self.allowed_namespace_ids, frozenset) or not self.allowed_namespace_ids:
            raise TrustedUtcSourceSequenceWitnessServiceAuthorizationError(
                "CLIENT_NAMESPACE_ALLOWLIST_REQUIRED"
            )
        for namespace_id in self.allowed_namespace_ids:
            _identity(namespace_id, "namespace_id")
        valid_operations = {"read", "initialize", "advance"}
        if (
            not isinstance(self.allowed_operations, frozenset)
            or not self.allowed_operations
            or not self.allowed_operations.issubset(valid_operations)
        ):
            raise TrustedUtcSourceSequenceWitnessServiceAuthorizationError(
                "CLIENT_OPERATION_ALLOWLIST_INVALID"
            )


class TrustedUtcSourceSequenceWitnessMtlsAuthorizer:
    """Exact client leaf-fingerprint to Witness namespace/operation authorization."""

    def __init__(
        self,
        identities: Mapping[str, TrustedUtcSourceSequenceWitnessMtlsClientIdentity],
    ) -> None:
        self._lock = threading.RLock()
        self.replace_identities(identities)

    def replace_identities(
        self,
        identities: Mapping[str, TrustedUtcSourceSequenceWitnessMtlsClientIdentity],
    ) -> None:
        if not isinstance(identities, Mapping) or not identities:
            raise TrustedUtcSourceSequenceWitnessServiceAuthorizationError(
                "CLIENT_IDENTITY_ALLOWLIST_REQUIRED"
            )
        normalized = {}
        for fingerprint, identity in identities.items():
            if not isinstance(identity, TrustedUtcSourceSequenceWitnessMtlsClientIdentity):
                raise TrustedUtcSourceSequenceWitnessServiceAuthorizationError(
                    "CLIENT_IDENTITY_RECORD_INVALID"
                )
            if fingerprint != identity.certificate_fingerprint_sha256:
                raise TrustedUtcSourceSequenceWitnessServiceAuthorizationError(
                    "CLIENT_IDENTITY_FINGERPRINT_KEY_MISMATCH"
                )
            if fingerprint in normalized:
                raise TrustedUtcSourceSequenceWitnessServiceAuthorizationError(
                    "CLIENT_IDENTITY_FINGERPRINT_DUPLICATE"
                )
            normalized[fingerprint] = identity
        with self._lock:
            self._identities = normalized

    def authorize_peer_certificate(
        self, peer_certificate_der: bytes
    ) -> TrustedUtcSourceSequenceWitnessMtlsClientIdentity:
        if not isinstance(peer_certificate_der, bytes) or not peer_certificate_der:
            raise TrustedUtcSourceSequenceWitnessServiceAuthenticationError(
                "CLIENT_CERTIFICATE_REQUIRED"
            )
        fingerprint = hashlib.sha256(peer_certificate_der).hexdigest()
        with self._lock:
            identity = self._identities.get(fingerprint)
        if identity is None:
            raise TrustedUtcSourceSequenceWitnessServiceAuthenticationError(
                "CLIENT_CERTIFICATE_NOT_AUTHORIZED"
            )
        return identity


def _validate_server_context(context: ssl.SSLContext) -> None:
    if (
        not isinstance(context, ssl.SSLContext)
        or context.protocol != ssl.PROTOCOL_TLS_SERVER
        or context.verify_mode != ssl.CERT_REQUIRED
        or context.minimum_version < ssl.TLSVersion.TLSv1_2
    ):
        raise TrustedUtcSourceSequenceWitnessServiceError(
            "TLS_SERVER_CONTEXT_MUST_REQUIRE_CLIENT_CERTIFICATE"
        )


def _validate_client_context(context: ssl.SSLContext) -> None:
    if (
        not isinstance(context, ssl.SSLContext)
        or context.verify_mode != ssl.CERT_REQUIRED
        or not context.check_hostname
        or context.minimum_version < ssl.TLSVersion.TLSv1_2
    ):
        raise TrustedUtcSourceSequenceWitnessServiceError(
            "TLS_CLIENT_CONTEXT_MUST_VERIFY_SERVER_AND_HOSTNAME"
        )


def create_trusted_utc_source_sequence_witness_mtls_http_server(
    address: tuple[str, int],
    *,
    witness: SQLiteTrustedUtcSourceSequenceCheckpointWitness,
    authorizer: TrustedUtcSourceSequenceWitnessMtlsAuthorizer,
    server_ssl_context: ssl.SSLContext,
    max_request_bytes: int = 65536,
) -> ThreadingHTTPServer:
    """Create the HTTPS/mTLS Witness service endpoint."""

    if not isinstance(witness, SQLiteTrustedUtcSourceSequenceCheckpointWitness):
        raise TrustedUtcSourceSequenceWitnessServiceError(
            "DURABLE_WITNESS_STORE_REQUIRED"
        )
    if not isinstance(authorizer, TrustedUtcSourceSequenceWitnessMtlsAuthorizer):
        raise TrustedUtcSourceSequenceWitnessServiceError(
            "WITNESS_MTLS_AUTHORIZER_REQUIRED"
        )
    _validate_server_context(server_ssl_context)
    if (
        isinstance(max_request_bytes, bool)
        or not isinstance(max_request_bytes, int)
        or max_request_bytes < 1024
        or max_request_bytes > 4 * 1048576
    ):
        raise TrustedUtcSourceSequenceWitnessServiceError(
            "MAX_REQUEST_BYTES_INVALID"
        )

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "TrustedUtcSequenceWitness/1"
        sys_version = ""

        def log_message(self, format, *args):
            return

        def _send(self, status: int, payload: Mapping[str, Any]) -> None:
            raw = rfc8785.dumps(dict(payload))
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Pragma", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(raw)
            self.close_connection = True

        def _error(self, status: int, code: str) -> None:
            self._send(status, {"error": {"code": code}})

        def _read_request(self) -> dict[str, Any]:
            if self.headers.get("Transfer-Encoding"):
                raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                    "TRANSFER_ENCODING_NOT_SUPPORTED"
                )
            content_type = self.headers.get(
                "Content-Type", ""
            ).split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                    "CONTENT_TYPE_MUST_BE_APPLICATION_JSON"
                )
            raw_length = self.headers.get("Content-Length")
            if (
                raw_length is None
                or not raw_length.isascii()
                or not raw_length.isdigit()
            ):
                raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                    "CONTENT_LENGTH_REQUIRED"
                )
            size = int(raw_length)
            if size <= 0 or size > self.server.max_request_bytes:
                raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                    "REQUEST_SIZE_INVALID"
                )
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                    "REQUEST_BODY_TRUNCATED"
                )
            value = _strict_json_object(raw)
            if rfc8785.dumps(value) != raw:
                raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                    "REQUEST_JSON_NOT_CANONICAL"
                )
            return value

        def _reject_identity_headers(self) -> None:
            for name in self.headers:
                if name.lower() in _FORBIDDEN_IDENTITY_HEADERS:
                    raise TrustedUtcSourceSequenceWitnessServiceAuthorizationError(
                        "CLIENT_IDENTITY_HEADER_FORBIDDEN"
                    )

        def _receipt(
            self,
            *,
            namespace_id: str,
            operation: str,
            request_nonce: str,
            record: TrustedUtcSourceSequenceWitnessRecord | None,
        ) -> dict[str, Any]:
            body = {
                "format": _RECEIPT_FORMAT,
                "witness_id": self.server.witness.witness_id,
                "key_id": self.server.witness.attestation_key_id,
                "namespace_id": namespace_id,
                "operation": operation,
                "request_nonce": request_nonce,
                "record": record.to_wire() if record is not None else None,
            }
            return {
                **body,
                "signature_base64": self.server.witness.sign_receipt(body),
            }

        def _handle_error(self, exc: Exception) -> None:
            if isinstance(exc, TrustedUtcSourceSequenceWitnessServiceAuthenticationError):
                self._error(401, str(exc))
            elif isinstance(exc, TrustedUtcSourceSequenceWitnessServiceAuthorizationError):
                self._error(403, str(exc))
            elif isinstance(exc, TrustedUtcSourceSequenceWitnessBootstrapRequired):
                self._error(409, str(exc))
            elif isinstance(exc, TrustedUtcSourceSequenceWitnessConflict):
                self._error(409, str(exc))
            elif isinstance(exc, TrustedUtcSourceSequenceWitnessUnavailable):
                self._error(503, str(exc))
            elif isinstance(exc, TrustedUtcSourceSequenceWitnessIntegrityError):
                self._error(500, str(exc))
            elif isinstance(exc, TrustedUtcSourceSequenceWitnessServiceRemoteError):
                self._error(400, str(exc))
            else:
                self._error(500, "WITNESS_SERVICE_INTERNAL_ERROR")

        def do_POST(self):
            try:
                if self.path != _ROUTE:
                    self._error(404, "NOT_FOUND")
                    return
                self._reject_identity_headers()
                peer = self.connection.getpeercert(binary_form=True)
                identity = self.server.authorizer.authorize_peer_certificate(peer)
                request = self._read_request()
                operation = request.get("operation")
                namespace_id = request.get("namespace_id")
                request_nonce = request.get("request_nonce")
                if not isinstance(operation, str) or operation not in {
                    "read", "initialize", "advance"
                }:
                    raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                        "WITNESS_OPERATION_INVALID"
                    )
                namespace_id = _identity(namespace_id, "namespace_id")
                if (
                    not isinstance(request_nonce, str)
                    or not _NONCE_RE.fullmatch(request_nonce)
                ):
                    raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                        "REQUEST_NONCE_INVALID"
                    )
                if identity.witness_id != self.server.witness.witness_id:
                    raise TrustedUtcSourceSequenceWitnessServiceAuthorizationError(
                        "CLIENT_WITNESS_SCOPE_NOT_ALLOWED"
                    )
                if (
                    namespace_id not in identity.allowed_namespace_ids
                    or operation not in identity.allowed_operations
                ):
                    raise TrustedUtcSourceSequenceWitnessServiceAuthorizationError(
                        "CLIENT_NAMESPACE_OR_OPERATION_NOT_ALLOWED"
                    )

                common = {"format", "operation", "namespace_id", "request_nonce"}
                if request.get("format") != _REQUEST_FORMAT:
                    raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                        "REQUEST_FORMAT_INVALID"
                    )
                if operation == "read":
                    if set(request) != common:
                        raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                            "READ_REQUEST_FIELDS_MISMATCH"
                        )
                    record = self.server.witness.read(
                        self.server.witness.witness_id, namespace_id
                    )
                elif operation == "initialize":
                    if set(request) != common | {"request_id", "checkpoint"}:
                        raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                            "INITIALIZE_REQUEST_FIELDS_MISMATCH"
                        )
                    checkpoint = _decode_checkpoint(request["checkpoint"])
                    if (
                        checkpoint.witness_id != self.server.witness.witness_id
                        or checkpoint.namespace_id != namespace_id
                    ):
                        raise TrustedUtcSourceSequenceWitnessServiceAuthorizationError(
                            "CHECKPOINT_WITNESS_OR_NAMESPACE_MISMATCH"
                        )
                    record = self.server.witness.initialize(
                        checkpoint,
                        request_id=_identity(request["request_id"], "request_id"),
                    )
                else:
                    if set(request) != common | {
                        "request_id",
                        "checkpoint",
                        "expected_sequence",
                        "expected_record_digest",
                    }:
                        raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                            "ADVANCE_REQUEST_FIELDS_MISMATCH"
                        )
                    checkpoint = _decode_checkpoint(request["checkpoint"])
                    if (
                        checkpoint.witness_id != self.server.witness.witness_id
                        or checkpoint.namespace_id != namespace_id
                    ):
                        raise TrustedUtcSourceSequenceWitnessServiceAuthorizationError(
                            "CHECKPOINT_WITNESS_OR_NAMESPACE_MISMATCH"
                        )
                    record = self.server.witness.advance(
                        checkpoint,
                        expected_sequence=request["expected_sequence"],
                        expected_record_digest=request["expected_record_digest"],
                        request_id=_identity(request["request_id"], "request_id"),
                    )
                self._send(
                    200,
                    self._receipt(
                        namespace_id=namespace_id,
                        operation=operation,
                        request_nonce=request_nonce,
                        record=record,
                    ),
                )
            except Exception as exc:
                self._handle_error(exc)

        def do_GET(self):
            self._error(405, "METHOD_NOT_ALLOWED")

        def do_PUT(self):
            self._error(405, "METHOD_NOT_ALLOWED")

        def do_DELETE(self):
            self._error(405, "METHOD_NOT_ALLOWED")

        def do_PATCH(self):
            self._error(405, "METHOD_NOT_ALLOWED")

    class WitnessHTTPServer(ThreadingHTTPServer):
        allow_reuse_address = True
        daemon_threads = True
        block_on_close = True

    server = WitnessHTTPServer(address, Handler)
    server.witness = witness
    server.authorizer = authorizer
    server.max_request_bytes = max_request_bytes
    try:
        server.socket = server_ssl_context.wrap_socket(
            server.socket, server_side=True
        )
    except (OSError, ssl.SSLError, ValueError) as exc:
        server.server_close()
        raise TrustedUtcSourceSequenceWitnessServiceError(
            "WITNESS_TLS_LISTENER_WRAP_FAILED"
        ) from exc
    return server


class HTTPSTrustedUtcSourceSequenceCheckpointWitness:
    """mTLS client implementing TrustedUtcSourceSequenceCheckpointWitness.

    A nonce-bound Ed25519 receipt is verified against an out-of-band public-key
    pin after TLS server-chain/hostname validation. The client performs no
    automatic retries; unknown outcomes are reconciled by the caller's exact
    stable Witness request ID.
    """

    reference_only = True
    durable_remote_client = True

    def __init__(
        self,
        base_url: str,
        *,
        witness_id: str,
        attestation_key_id: str,
        attestation_public_key: bytes,
        client_ssl_context: ssl.SSLContext,
        timeout: float = 5.0,
        max_response_bytes: int = 4 * 1048576,
    ) -> None:
        parsed = urlsplit(base_url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in {"", "/"}
        ):
            raise TrustedUtcSourceSequenceWitnessServiceError(
                "WITNESS_HTTPS_BASE_URL_INVALID"
            )
        self.witness_id = _identity(witness_id, "witness_id")
        self.attestation_key_id = _identity(attestation_key_id, "attestation_key_id")
        if not isinstance(attestation_public_key, bytes) or len(attestation_public_key) != 32:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_ATTESTATION_PUBLIC_KEY_INVALID"
            )
        self._public_key = Ed25519PublicKey.from_public_bytes(
            attestation_public_key
        )
        self._public_key_sha256 = hashlib.sha256(attestation_public_key).hexdigest()
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or timeout <= 0
            or timeout > 120
        ):
            raise TrustedUtcSourceSequenceWitnessServiceError(
                "WITNESS_HTTP_TIMEOUT_INVALID"
            )
        if (
            isinstance(max_response_bytes, bool)
            or not isinstance(max_response_bytes, int)
            or max_response_bytes < 1024
            or max_response_bytes > 8 * 1048576
        ):
            raise TrustedUtcSourceSequenceWitnessServiceError(
                "WITNESS_MAX_RESPONSE_BYTES_INVALID"
            )
        _validate_client_context(client_ssl_context)
        self._host = parsed.hostname
        self._port = parsed.port or 443
        self._context = client_ssl_context
        self._timeout = float(timeout)
        self._max_response_bytes = max_response_bytes

    def _request(
        self,
        operation: str,
        namespace_id: str,
        *,
        checkpoint: TrustedUtcSourceSequenceCheckpoint | None = None,
        expected_sequence: int | None = None,
        expected_record_digest: str | None = None,
        request_id: str | None = None,
    ) -> TrustedUtcSourceSequenceWitnessRecord | None:
        namespace_id = _identity(namespace_id, "namespace_id")
        request_nonce = secrets.token_hex(32)
        payload: dict[str, Any] = {
            "format": _REQUEST_FORMAT,
            "operation": operation,
            "namespace_id": namespace_id,
            "request_nonce": request_nonce,
        }
        if operation in {"initialize", "advance"}:
            if checkpoint is None or checkpoint.witness_id != self.witness_id or checkpoint.namespace_id != namespace_id:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "CLIENT_CHECKPOINT_SCOPE_MISMATCH"
                )
            payload["checkpoint"] = checkpoint.to_wire()
            payload["request_id"] = _identity(request_id, "request_id")
        if operation == "advance":
            if (
                isinstance(expected_sequence, bool)
                or not isinstance(expected_sequence, int)
                or expected_sequence < 1
            ):
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "EXPECTED_WITNESS_SEQUENCE_INVALID"
                )
            payload["expected_sequence"] = expected_sequence
            payload["expected_record_digest"] = _strict_digest(
                expected_record_digest, "expected_record_digest"
            )
        raw = rfc8785.dumps(payload)
        connection = http.client.HTTPSConnection(
            self._host,
            self._port,
            context=self._context,
            timeout=self._timeout,
        )
        try:
            connection.request(
                "POST",
                _ROUTE,
                body=raw,
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "Content-Length": str(len(raw)),
                },
            )
            response = connection.getresponse()
            content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                    "WITNESS_RESPONSE_CONTENT_TYPE_INVALID"
                )
            response_raw = response.read(self._max_response_bytes + 1)
            if len(response_raw) > self._max_response_bytes:
                raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                    "WITNESS_RESPONSE_TOO_LARGE"
                )
            value = _strict_json_object(response_raw)
            if rfc8785.dumps(value) != response_raw:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "WITNESS_RESPONSE_JSON_NONCANONICAL"
                )
            if not 200 <= response.status < 300:
                error = value.get("error", {})
                code = error.get("code") if isinstance(error, dict) else None
                if not isinstance(code, str) or not code:
                    code = "WITNESS_HTTP_REMOTE_ERROR"
                if code == "WITNESS_BOOTSTRAP_REQUIRED":
                    raise TrustedUtcSourceSequenceWitnessBootstrapRequired(code)
                if response.status == 409:
                    raise TrustedUtcSourceSequenceWitnessConflict(code)
                if response.status == 503:
                    raise TrustedUtcSourceSequenceWitnessUnavailable(code)
                if response.status in {400, 500}:
                    raise TrustedUtcSourceSequenceWitnessIntegrityError(code)
                if response.status in {401, 403}:
                    raise TrustedUtcSourceSequenceWitnessServiceAuthorizationError(code)
                raise TrustedUtcSourceSequenceWitnessServiceRemoteError(
                    f"{response.status}:{code}"
                )
            expected = {
                "format",
                "witness_id",
                "key_id",
                "namespace_id",
                "operation",
                "request_nonce",
                "record",
                "signature_base64",
            }
            if set(value) != expected:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "WITNESS_RECEIPT_FIELDS_MISMATCH"
                )
            if (
                value["format"] != _RECEIPT_FORMAT
                or value["witness_id"] != self.witness_id
                or value["key_id"] != self.attestation_key_id
                or value["namespace_id"] != namespace_id
                or value["operation"] != operation
                or value["request_nonce"] != request_nonce
            ):
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "WITNESS_RECEIPT_BINDING_MISMATCH"
                )
            signature_text = value["signature_base64"]
            try:
                if not isinstance(signature_text, str):
                    raise ValueError("signature type")
                signature = base64.b64decode(signature_text, validate=True)
                if base64.b64encode(signature).decode("ascii") != signature_text:
                    raise ValueError("noncanonical Base64")
                if len(signature) != 64:
                    raise ValueError("signature length")
                body = {key: value[key] for key in expected if key != "signature_base64"}
                self._public_key.verify(
                    signature,
                    _STORE_DOMAIN + rfc8785.dumps(body),
                )
            except (ValueError, InvalidSignature) as exc:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "WITNESS_RECEIPT_SIGNATURE_INVALID"
                ) from exc
            record_value = value["record"]
            if record_value is None:
                if operation != "read":
                    raise TrustedUtcSourceSequenceWitnessIntegrityError(
                        "WITNESS_OPERATION_RECEIPT_RECORD_MISSING"
                    )
                return None
            record = _decode_record(record_value)
            if (
                record.witness_id != self.witness_id
                or record.namespace_id != namespace_id
            ):
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "WITNESS_RECEIPT_RECORD_SCOPE_MISMATCH"
                )
            return record
        except (
            TrustedUtcSourceSequenceWitnessError,
            TrustedUtcSourceSequenceWitnessServiceError,
        ):
            raise
        except (OSError, ssl.SSLError, TimeoutError, http.client.HTTPException, socket.timeout) as exc:
            raise TrustedUtcSourceSequenceWitnessUnavailable(
                "WITNESS_HTTPS_TRANSPORT_UNAVAILABLE"
            ) from exc
        finally:
            connection.close()

    def read(
        self, witness_id: str, namespace_id: str
    ) -> TrustedUtcSourceSequenceWitnessRecord | None:
        if _identity(witness_id, "witness_id") != self.witness_id:
            raise TrustedUtcSourceSequenceWitnessIntegrityError("WITNESS_ID_MISMATCH")
        return self._request("read", namespace_id)

    def initialize(
        self,
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
        *,
        request_id: str,
    ) -> TrustedUtcSourceSequenceWitnessRecord:
        record = self._request(
            "initialize",
            checkpoint.namespace_id,
            checkpoint=checkpoint,
            request_id=request_id,
        )
        if record is None:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_BOOTSTRAP_RECEIPT_RECORD_MISSING"
            )
        return record

    def advance(
        self,
        checkpoint: TrustedUtcSourceSequenceCheckpoint,
        *,
        expected_sequence: int,
        expected_record_digest: str,
        request_id: str,
    ) -> TrustedUtcSourceSequenceWitnessRecord:
        record = self._request(
            "advance",
            checkpoint.namespace_id,
            checkpoint=checkpoint,
            expected_sequence=expected_sequence,
            expected_record_digest=expected_record_digest,
            request_id=request_id,
        )
        if record is None:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "WITNESS_ADVANCE_RECEIPT_RECORD_MISSING"
            )
        return record


__all__ = [
    "HTTPSTrustedUtcSourceSequenceCheckpointWitness",
    "SQLiteTrustedUtcSourceSequenceCheckpointWitness",
    "TrustedUtcSourceSequenceWitnessMtlsAuthorizer",
    "TrustedUtcSourceSequenceWitnessMtlsClientIdentity",
    "TrustedUtcSourceSequenceWitnessServiceAuthenticationError",
    "TrustedUtcSourceSequenceWitnessServiceAuthorizationError",
    "TrustedUtcSourceSequenceWitnessServiceError",
    "TrustedUtcSourceSequenceWitnessServiceRemoteError",
    "create_trusted_utc_source_sequence_witness_mtls_http_server",
]
