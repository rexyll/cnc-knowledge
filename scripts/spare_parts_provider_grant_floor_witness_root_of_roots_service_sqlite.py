#!/usr/bin/env python3
"""Durable local SQLite reference adapter for the Root-of-Roots service protocol.

This adapter adds restart persistence and transactional single-host CAS only.
The database, WAL, filesystem snapshots and backups remain one rollback domain;
this module is not a remote quorum, WORM archive or production anti-rollback root.
"""
from __future__ import annotations

import base64
import hashlib
import sqlite3
import threading
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from typing import Any, Mapping

from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import (
    InMemoryRootOfRootsService,
    RootOfRootsConflict,
    RootOfRootsError,
    RootOfRootsExternalFloor,
    RootOfRootsIntegrityError,
    RootOfRootsUnavailable,
    _canonical,
    _decode_object,
    _digest,
    _identity,
    _integer,
    _namespace,
    _normalise_record,
    _normalise_request,
    _nonce,
    root_of_roots_request_digest,
    verify_root_of_roots_receipt,
)


_SCHEMA_VERSION = 1
_ZERO = "0" * 64

_SCHEMA = """
CREATE TABLE IF NOT EXISTS root_of_roots_service_config(
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    service_id TEXT NOT NULL,
    service_epoch INTEGER NOT NULL CHECK(service_epoch>=1),
    cluster_id TEXT NOT NULL,
    key_id TEXT NOT NULL,
    trust_revision INTEGER NOT NULL CHECK(trust_revision>=1),
    service_public_key_sha256 TEXT NOT NULL,
    membership_epoch INTEGER NOT NULL CHECK(membership_epoch>=1),
    membership_threshold INTEGER NOT NULL CHECK(membership_threshold>=1),
    membership_sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS root_of_roots_records(
    witness_id TEXT NOT NULL,
    namespace_id TEXT NOT NULL,
    external_sequence INTEGER NOT NULL CHECK(external_sequence>=1),
    record_digest TEXT NOT NULL,
    record_json BLOB NOT NULL,
    PRIMARY KEY(witness_id,namespace_id,external_sequence),
    UNIQUE(witness_id,namespace_id,record_digest)
);
CREATE TABLE IF NOT EXISTS root_of_roots_requests(
    witness_id TEXT NOT NULL,
    namespace_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    request_digest TEXT NOT NULL,
    request_json BLOB NOT NULL,
    receipt_json BLOB NOT NULL,
    external_sequence INTEGER NOT NULL CHECK(external_sequence>=1),
    PRIMARY KEY(witness_id,namespace_id,request_id),
    UNIQUE(witness_id,namespace_id,external_sequence),
    FOREIGN KEY(witness_id,namespace_id,external_sequence)
        REFERENCES root_of_roots_records(witness_id,namespace_id,external_sequence)
);
CREATE TABLE IF NOT EXISTS root_of_roots_heads(
    witness_id TEXT NOT NULL,
    namespace_id TEXT NOT NULL,
    namespace_generation TEXT NOT NULL,
    external_sequence INTEGER NOT NULL CHECK(external_sequence>=1),
    record_digest TEXT NOT NULL,
    checkpoint_position INTEGER NOT NULL CHECK(checkpoint_position>=1),
    checkpoint_digest TEXT NOT NULL,
    PRIMARY KEY(witness_id,namespace_id),
    FOREIGN KEY(witness_id,namespace_id,external_sequence)
        REFERENCES root_of_roots_records(witness_id,namespace_id,external_sequence)
);
"""


def _database_path(value: str | Path) -> str:
    raw = str(value)
    if not raw or raw == ":memory:" or raw.startswith("file:"):
        raise RootOfRootsError("PERSISTENT_DATABASE_REQUIRED")
    path = str(Path(raw).expanduser().resolve())
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    return path


def _canonical_object(raw: bytes, field: str) -> dict[str, Any]:
    value = _decode_object(raw, field)
    if _canonical(value) != raw:
        raise RootOfRootsIntegrityError(f"{field} is not canonical JSON")
    return value


class SQLiteRootOfRootsService(InMemoryRootOfRootsService):
    """Restart-persistent local adapter implementing RootOfRootsService.

    Every mutation is one BEGIN IMMEDIATE transaction containing the verified
    chain read, four-field CAS, new record, signed receipt and idempotency result.
    Reads reload from SQLite instead of trusting constructor-time memory.
    """

    local_only = True

    def __init__(
        self,
        database: str | Path,
        *,
        service_id: str,
        service_epoch: int,
        cluster_id: str,
        key_id: str,
        trust_revision: int,
        signing_key,
        membership,
        timeout: float = 15.0,
    ) -> None:
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or timeout <= 0
            or timeout > 300
        ):
            raise RootOfRootsError("SQLITE_TIMEOUT_INVALID")
        self.database = _database_path(database)
        self.timeout = float(timeout)
        super().__init__(
            service_id=service_id,
            service_epoch=service_epoch,
            cluster_id=cluster_id,
            key_id=key_id,
            trust_revision=trust_revision,
            signing_key=signing_key,
            membership=membership,
        )
        self._initialize_database()
        self._initialize_configuration_and_validate()

    def _connect(self) -> sqlite3.Connection:
        db = None
        try:
            db = sqlite3.connect(
                self.database,
                timeout=self.timeout,
                isolation_level=None,
            )
            db.row_factory = sqlite3.Row
            db.execute(f"PRAGMA busy_timeout={max(1, int(self.timeout * 1000))}")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            return db
        except sqlite3.Error as exc:
            if db is not None:
                db.close()
            raise RootOfRootsUnavailable("ROOT_OF_ROOTS_SQLITE_UNAVAILABLE") from exc

    def _initialize_database(self) -> None:
        db = self._connect()
        try:
            mode = str(db.execute("PRAGMA journal_mode=WAL").fetchone()[0]).lower()
            if mode != "wal":
                raise RootOfRootsUnavailable("ROOT_OF_ROOTS_SQLITE_WAL_REQUIRED")
            db.execute("BEGIN IMMEDIATE")
            current = int(db.execute("PRAGMA user_version").fetchone()[0])
            if current not in (0, _SCHEMA_VERSION):
                raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_SQLITE_SCHEMA_VERSION_UNSUPPORTED")
            for statement in _SCHEMA.split(";"):
                if statement.strip():
                    db.execute(statement)
            if current == 0:
                db.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")
            db.execute("COMMIT")
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise RootOfRootsUnavailable("ROOT_OF_ROOTS_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def _membership_pin(self) -> tuple[int, int, str]:
        members = [
            [member_id, base64.b64encode(public_key).decode("ascii")]
            for member_id, public_key in self.membership.member_public_keys.items()
        ]
        body = {
            "membership_epoch": self.membership.membership_epoch,
            "threshold": self.membership.threshold,
            "members": members,
        }
        return (
            self.membership.membership_epoch,
            self.membership.threshold,
            hashlib.sha256(_canonical(body)).hexdigest(),
        )

    def _configuration(self) -> tuple[Any, ...]:
        membership_epoch, membership_threshold, membership_sha256 = self._membership_pin()
        public_key_sha256 = hashlib.sha256(
            self.signing_key.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw
            )
        ).hexdigest()
        return (
            self.service_id,
            self.service_epoch,
            self.cluster_id,
            self.key_id,
            self.trust_revision,
            public_key_sha256,
            membership_epoch,
            membership_threshold,
            membership_sha256,
        )

    def _assert_configuration(self, db: sqlite3.Connection) -> None:
        row = db.execute(
            "SELECT * FROM root_of_roots_service_config WHERE singleton=1"
        ).fetchone()
        if row is None:
            raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_SQLITE_CONFIG_MISSING")
        actual = (
            str(row["service_id"]),
            int(row["service_epoch"]),
            str(row["cluster_id"]),
            str(row["key_id"]),
            int(row["trust_revision"]),
            str(row["service_public_key_sha256"]),
            int(row["membership_epoch"]),
            int(row["membership_threshold"]),
            str(row["membership_sha256"]),
        )
        if actual != self._configuration():
            raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_TRUST_OR_MEMBERSHIP_PIN_MISMATCH")

    def _initialize_configuration_and_validate(self) -> None:
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM root_of_roots_service_config WHERE singleton=1"
            ).fetchone()
            if row is None:
                existing_data = any(
                    db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone() is not None
                    for table in (
                        "root_of_roots_records",
                        "root_of_roots_requests",
                        "root_of_roots_heads",
                    )
                )
                if existing_data:
                    raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_SQLITE_CONFIG_MISSING")
                db.execute(
                    """INSERT INTO root_of_roots_service_config
                    (singleton,service_id,service_epoch,cluster_id,key_id,trust_revision,
                     service_public_key_sha256,membership_epoch,membership_threshold,membership_sha256)
                    VALUES(1,?,?,?,?,?,?,?,?,?)""",
                    self._configuration(),
                )
            else:
                self._assert_configuration(db)
            self._refresh_all(db)
            db.execute("COMMIT")
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise RootOfRootsUnavailable("ROOT_OF_ROOTS_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def _load_namespace(
        self,
        db: sqlite3.Connection,
        key: tuple[str, str],
    ) -> tuple[list[dict[str, Any]], dict[tuple[str, str, str], tuple[str, dict[str, Any]]]]:
        witness_id, namespace_id = key
        record_rows = db.execute(
            """SELECT * FROM root_of_roots_records
            WHERE witness_id=? AND namespace_id=? ORDER BY external_sequence""",
            key,
        ).fetchall()
        request_rows = db.execute(
            """SELECT * FROM root_of_roots_requests
            WHERE witness_id=? AND namespace_id=? ORDER BY external_sequence""",
            key,
        ).fetchall()
        head_row = db.execute(
            """SELECT * FROM root_of_roots_heads
            WHERE witness_id=? AND namespace_id=?""",
            key,
        ).fetchone()

        if not record_rows:
            if request_rows or head_row is not None:
                raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_SQLITE_ORPHAN_HEAD_OR_REQUEST")
            return [], {}
        if head_row is None or len(request_rows) != len(record_rows):
            raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_SQLITE_CHAIN_OR_REQUEST_GAP")

        history: list[dict[str, Any]] = []
        request_map: dict[tuple[str, str, str], tuple[str, dict[str, Any]]] = {}
        previous_record: dict[str, Any] | None = None
        generation: str | None = None

        for expected_sequence, record_row in enumerate(record_rows, 1):
            record_raw = bytes(record_row["record_json"])
            record = _normalise_record(
                _canonical_object(record_raw, "Root-of-Roots persisted record")
            )
            if (
                str(record_row["witness_id"]) != witness_id
                or str(record_row["namespace_id"]) != namespace_id
                or int(record_row["external_sequence"]) != expected_sequence
                or str(record_row["record_digest"]) != record["record_digest"]
                or record["external_sequence"] != expected_sequence
            ):
                raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_SQLITE_RECORD_ROW_MISMATCH")
            if generation is None:
                generation = record["namespace_generation"]
            elif record["namespace_generation"] != generation:
                raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_NAMESPACE_GENERATION_CHANGED")
            expected_previous_record = previous_record["record_digest"] if previous_record else _ZERO
            expected_previous_checkpoint = previous_record["checkpoint_digest"] if previous_record else _ZERO
            if (
                record["previous_record_digest"] != expected_previous_record
                or record["previous_checkpoint_digest"] != expected_previous_checkpoint
                or record["checkpoint_position"] != expected_sequence
            ):
                raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_SQLITE_RECORD_CHAIN_INVALID")

            request_row = request_rows[expected_sequence - 1]
            request_raw = bytes(request_row["request_json"])
            request_value = _canonical_object(request_raw, "Root-of-Roots persisted request")
            operation = "INITIALIZE" if expected_sequence == 1 else "ADVANCE_CAS"
            request = _normalise_request(request_value, operation)
            request_digest = root_of_roots_request_digest(request)
            request_id = request["request_id"]
            if (
                str(request_row["witness_id"]) != witness_id
                or str(request_row["namespace_id"]) != namespace_id
                or str(request_row["request_id"]) != request_id
                or str(request_row["request_digest"]) != request_digest
                or int(request_row["external_sequence"]) != expected_sequence
                or record["request_id"] != request_id
                or record["request_digest"] != request_digest
            ):
                raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_SQLITE_REQUEST_BINDING_INVALID")

            expected_floor = (
                previous_record["external_sequence"] if previous_record else 0,
                previous_record["record_digest"] if previous_record else _ZERO,
                previous_record["checkpoint_position"] if previous_record else 0,
                previous_record["checkpoint_digest"] if previous_record else _ZERO,
            )
            actual_floor = (
                request["expected_external_sequence"],
                request["expected_record_digest"],
                request["expected_checkpoint_position"],
                request["expected_checkpoint_digest"],
            )
            if actual_floor != expected_floor or request["expected_absent"] != (expected_sequence == 1):
                raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_SQLITE_REQUEST_CAS_BINDING_INVALID")

            try:
                verified_certificate = self._verify_request_certificate(request, previous_record)
            except RootOfRootsError as exc:
                raise RootOfRootsIntegrityError(
                    "ROOT_OF_ROOTS_SQLITE_PERSISTED_QUORUM_CERTIFICATE_INVALID"
                ) from exc
            if (
                record["quorum_certificate_digest"] != verified_certificate.certificate_digest
                or record["checkpoint_digest"] != verified_certificate.checkpoint_digest
                or record["checkpoint_position"] != verified_certificate.position
                or record["membership_epoch"] != verified_certificate.checkpoint["membership_epoch"]
            ):
                raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_SQLITE_CERTIFICATE_RECORD_MISMATCH")

            receipt_raw = bytes(request_row["receipt_json"])
            receipt = _canonical_object(receipt_raw, "Root-of-Roots persisted receipt")
            floor = RootOfRootsExternalFloor.from_record(previous_record) if previous_record else RootOfRootsExternalFloor()
            try:
                verified_receipt = verify_root_of_roots_receipt(
                    receipt,
                    self.trust_pin_for_test_only(),
                    floor,
                    expected_nonce=request["nonce"],
                    expected_operation=operation,
                    expected_witness_id=witness_id,
                    expected_namespace_id=namespace_id,
                    expected_namespace_generation=generation,
                    expected_request_id=request_id,
                    expected_request_digest=request_digest,
                )
            except RootOfRootsError as exc:
                raise RootOfRootsIntegrityError(
                    "ROOT_OF_ROOTS_SQLITE_PERSISTED_RECEIPT_INVALID"
                ) from exc
            if (
                verified_receipt.outcome != "COMMITTED"
                or verified_receipt.record_digest != record["record_digest"]
                or verified_receipt.head_record_digest != record["record_digest"]
                or receipt.get("record") != record
            ):
                raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_SQLITE_RECEIPT_RECORD_MISMATCH")

            request_key = (witness_id, namespace_id, request_id)
            if request_key in request_map:
                raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_SQLITE_DUPLICATE_REQUEST_ID")
            request_map[request_key] = (request_digest, receipt)
            history.append(record)
            previous_record = record

        if int(head_row["external_sequence"]) != len(history):
            raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_SQLITE_HEAD_SEQUENCE_MISMATCH")
        last = history[-1]
        if (
            str(head_row["namespace_generation"]) != generation
            or str(head_row["record_digest"]) != last["record_digest"]
            or int(head_row["checkpoint_position"]) != last["checkpoint_position"]
            or str(head_row["checkpoint_digest"]) != last["checkpoint_digest"]
        ):
            raise RootOfRootsIntegrityError("ROOT_OF_ROOTS_SQLITE_HEAD_MISMATCH")
        return history, request_map

    def _refresh_namespace(self, db: sqlite3.Connection, key: tuple[str, str]) -> None:
        history, requests = self._load_namespace(db, key)
        if history:
            self._history[key] = history
        else:
            self._history.pop(key, None)
        for request_key in tuple(self._requests):
            if request_key[:2] == key:
                del self._requests[request_key]
        self._requests.update(requests)

    def _refresh_all(self, db: sqlite3.Connection) -> None:
        rows = db.execute(
            """SELECT witness_id,namespace_id FROM root_of_roots_heads
            UNION SELECT witness_id,namespace_id FROM root_of_roots_records
            UNION SELECT witness_id,namespace_id FROM root_of_roots_requests"""
        ).fetchall()
        history: dict[tuple[str, str], list[dict[str, Any]]] = {}
        requests: dict[tuple[str, str, str], tuple[str, dict[str, Any]]] = {}
        for row in rows:
            key = (str(row["witness_id"]), str(row["namespace_id"]))
            chain, outcomes = self._load_namespace(db, key)
            if chain:
                history[key] = chain
            requests.update(outcomes)
        self._history = history
        self._requests = requests

    def _mutate(self, value: Mapping[str, Any], operation: str) -> dict[str, Any]:
        request = _normalise_request(value, operation)
        key = (request["witness_id"], request["namespace_id"])
        request_key = (*key, request["request_id"])
        request_digest = root_of_roots_request_digest(request)
        with self._lock:
            try:
                db = self._connect()
            except sqlite3.Error as exc:
                raise RootOfRootsUnavailable("ROOT_OF_ROOTS_SQLITE_UNAVAILABLE") from exc
            snapshot = super().snapshot_for_test_only()
            try:
                db.execute("BEGIN IMMEDIATE")
                self._assert_configuration(db)
                self._refresh_all(db)
                prior = self._requests.get(request_key)
                receipt = super()._commit(request, operation)
                if prior is None:
                    record = receipt["record"]
                    record_raw = _canonical(record)
                    request_raw = _canonical(request)
                    receipt_raw = _canonical(receipt)
                    db.execute(
                        """INSERT INTO root_of_roots_records
                        (witness_id,namespace_id,external_sequence,record_digest,record_json)
                        VALUES(?,?,?,?,?)""",
                        (key[0], key[1], record["external_sequence"], record["record_digest"], record_raw),
                    )
                    db.execute(
                        """INSERT INTO root_of_roots_requests
                        (witness_id,namespace_id,request_id,request_digest,request_json,receipt_json,external_sequence)
                        VALUES(?,?,?,?,?,?,?)""",
                        (
                            key[0], key[1], request["request_id"], request_digest,
                            request_raw, receipt_raw, record["external_sequence"],
                        ),
                    )
                    db.execute(
                        """INSERT INTO root_of_roots_heads
                        (witness_id,namespace_id,namespace_generation,external_sequence,
                         record_digest,checkpoint_position,checkpoint_digest)
                        VALUES(?,?,?,?,?,?,?)
                        ON CONFLICT(witness_id,namespace_id) DO UPDATE SET
                            namespace_generation=excluded.namespace_generation,
                            external_sequence=excluded.external_sequence,
                            record_digest=excluded.record_digest,
                            checkpoint_position=excluded.checkpoint_position,
                            checkpoint_digest=excluded.checkpoint_digest""",
                        (
                            key[0], key[1], record["namespace_generation"],
                            record["external_sequence"], record["record_digest"],
                            record["checkpoint_position"], record["checkpoint_digest"],
                        ),
                    )
                db.execute("COMMIT")
                return receipt
            except sqlite3.Error as exc:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                super().restore_snapshot_for_test_only(snapshot)
                raise RootOfRootsUnavailable("ROOT_OF_ROOTS_SQLITE_UNAVAILABLE") from exc
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                super().restore_snapshot_for_test_only(snapshot)
                raise
            finally:
                db.close()

    def initialize(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._mutate(request, "INITIALIZE")

    def advance_cas(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._mutate(request, "ADVANCE_CAS")

    def get_head(self, witness_id: str, namespace_id: str, nonce: str) -> dict[str, Any]:
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _namespace(namespace_id)
        nonce = _nonce(nonce)
        with self._lock:
            db = self._connect()
            try:
                db.execute("BEGIN")
                self._assert_configuration(db)
                self._refresh_namespace(db, (witness_id, namespace_id))
                receipt = super().get_head(witness_id, namespace_id, nonce)
                db.execute("COMMIT")
                return receipt
            except sqlite3.Error as exc:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise RootOfRootsUnavailable("ROOT_OF_ROOTS_SQLITE_UNAVAILABLE") from exc
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
            finally:
                db.close()

    def get_request(
        self,
        witness_id: str,
        namespace_id: str,
        request_id: str,
        request_digest: str,
        nonce: str,
    ) -> dict[str, Any]:
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _namespace(namespace_id)
        request_id = _identity(request_id, "request_id")
        request_digest = _digest(request_digest, "request_digest")
        nonce = _nonce(nonce)
        with self._lock:
            db = self._connect()
            try:
                db.execute("BEGIN")
                self._assert_configuration(db)
                self._refresh_namespace(db, (witness_id, namespace_id))
                receipt = super().get_request(
                    witness_id, namespace_id, request_id, request_digest, nonce
                )
                db.execute("COMMIT")
                return receipt
            except sqlite3.Error as exc:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise RootOfRootsUnavailable("ROOT_OF_ROOTS_SQLITE_UNAVAILABLE") from exc
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
            finally:
                db.close()


    def get_record(
        self, witness_id: str, namespace_id: str, external_sequence: int, nonce: str
    ) -> dict[str, Any]:
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _namespace(namespace_id)
        external_sequence = _integer(external_sequence, "external_sequence", 1)
        nonce = _nonce(nonce)
        with self._lock:
            db = self._connect()
            try:
                db.execute("BEGIN")
                self._assert_configuration(db)
                self._refresh_namespace(db, (witness_id, namespace_id))
                receipt = super().get_record(
                    witness_id, namespace_id, external_sequence, nonce
                )
                db.execute("COMMIT")
                return receipt
            except sqlite3.Error as exc:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise RootOfRootsUnavailable("ROOT_OF_ROOTS_SQLITE_UNAVAILABLE") from exc
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
            finally:
                db.close()


__all__ = ["SQLiteRootOfRootsService"]
