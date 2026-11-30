#!/usr/bin/env python3
"""Durable local SQLite store for signed Time Authority audit checkpoints.

This adapter improves restart durability and transactional compare-and-swap only.
A SQLite file and its backups remain one rollback domain; this is not an
independent monotonic anchor, WORM service, remote quorum, or production control.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_audit_checkpoint import (
    AuditCheckpointError,
    AuditCheckpointTrust,
    VerifiedAuditCheckpoint,
    _ZERO,
    _sha,
    verify_audit_checkpoint,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_reference import AnchorError
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_sqlite import (
    _connect as _connect_db,
    _initialize_database,
    _path as _persistent_path,
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_checkpoint_store_meta(
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    signer_id TEXT NOT NULL,
    signer_epoch INTEGER NOT NULL,
    key_id TEXT NOT NULL,
    public_key_sha256 TEXT NOT NULL,
    trust_revision INTEGER NOT NULL,
    revoked_key_ids_json TEXT NOT NULL,
    head_sequence INTEGER NOT NULL CHECK(head_sequence>=0),
    head_digest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_checkpoint_store_records(
    checkpoint_sequence INTEGER PRIMARY KEY CHECK(checkpoint_sequence>=1),
    previous_checkpoint_digest TEXT NOT NULL,
    checkpoint_digest TEXT NOT NULL UNIQUE,
    envelope BLOB NOT NULL
);
"""


class SQLiteAuditCheckpointStore:
    """Transactional, restart-persistent checkpoint history in a local SQLite file.

    The trust tuple is pinned when the store is first created. A trust change
    requires an explicit migration/new store instead of silently rewriting the
    verification context. Every read re-verifies the full signed chain.
    """

    local_only = True

    def __init__(self, database: str | Path, trust: AuditCheckpointTrust,
                 timeout: float = 15.0) -> None:
        if not isinstance(trust, AuditCheckpointTrust):
            raise AuditCheckpointError("AUDIT_CHECKPOINT_TRUST_REQUIRED")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise AuditCheckpointError("INVALID_CHECKPOINT_STORE_CONFIGURATION")
        if trust.key_id in trust.revoked_key_ids:
            raise AuditCheckpointError("SIGNING_KEY_REVOKED")
        self.database = str(database)
        self.trust = trust
        self.timeout = float(timeout)
        try:
            self.database = _persistent_path(database)
            _initialize_database(self.database, self.timeout, _SCHEMA, 1)
        except AnchorError as exc:
            raise AuditCheckpointError(str(exc)) from exc

        db = _connect_db(self.database, self.timeout)
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM audit_checkpoint_store_meta WHERE singleton=1"
            ).fetchone()
            if row is None:
                db.execute(
                    """INSERT INTO audit_checkpoint_store_meta
                    (singleton,signer_id,signer_epoch,key_id,public_key_sha256,
                     trust_revision,revoked_key_ids_json,head_sequence,head_digest)
                    VALUES(1,?,?,?,?,?,?,0,?)""",
                    self._trust_values() + (_ZERO,),
                )
            else:
                self._assert_trust_pin(row)
                self._read_chain(db, row)
            db.execute("COMMIT")
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def _trust_values(self) -> tuple:
        revoked = json.dumps(sorted(set(self.trust.revoked_key_ids)),
                             ensure_ascii=True, separators=(",", ":"))
        return (
            self.trust.signer_id,
            self.trust.signer_epoch,
            self.trust.key_id,
            _sha(self.trust.public_key),
            self.trust.trust_revision,
            revoked,
        )

    def _assert_trust_pin(self, row: sqlite3.Row) -> None:
        actual = (
            str(row["signer_id"]), int(row["signer_epoch"]), str(row["key_id"]),
            str(row["public_key_sha256"]), int(row["trust_revision"]),
            str(row["revoked_key_ids_json"]),
        )
        if actual != self._trust_values():
            raise AuditCheckpointError("CHECKPOINT_TRUST_PIN_MISMATCH")

    def _read_chain(self, db: sqlite3.Connection,
                    meta: sqlite3.Row | None = None) -> list[VerifiedAuditCheckpoint]:
        if meta is None:
            meta = db.execute(
                "SELECT * FROM audit_checkpoint_store_meta WHERE singleton=1"
            ).fetchone()
        if meta is None:
            raise AuditCheckpointError("CHECKPOINT_STORE_UNINITIALIZED")
        self._assert_trust_pin(meta)
        rows = db.execute(
            "SELECT * FROM audit_checkpoint_store_records ORDER BY checkpoint_sequence"
        ).fetchall()
        verified_records: list[VerifiedAuditCheckpoint] = []
        previous_digest = _ZERO
        for expected_sequence, row in enumerate(rows, 1):
            raw = bytes(row["envelope"])
            verified = verify_audit_checkpoint(raw, self.trust)
            claims = verified.claims
            if (
                int(row["checkpoint_sequence"]) != expected_sequence
                or claims["checkpoint_sequence"] != expected_sequence
                or str(row["previous_checkpoint_digest"]) != previous_digest
                or claims["previous_checkpoint_digest"] != previous_digest
                or str(row["checkpoint_digest"]) != verified.checkpoint_digest
            ):
                raise AuditCheckpointError("CHECKPOINT_STORE_CORRUPT")
            verified_records.append(verified)
            previous_digest = verified.checkpoint_digest

        head_sequence = len(verified_records)
        if (
            int(meta["head_sequence"]) != head_sequence
            or str(meta["head_digest"]) != previous_digest
        ):
            raise AuditCheckpointError("CHECKPOINT_STORE_HEAD_MISMATCH")
        return verified_records

    def append(self, envelope: bytes, *, expected_sequence: int) -> VerifiedAuditCheckpoint:
        verified = verify_audit_checkpoint(envelope, self.trust)
        claims = verified.claims
        db = _connect_db(self.database, self.timeout)
        try:
            db.execute("BEGIN IMMEDIATE")
            meta = db.execute(
                "SELECT * FROM audit_checkpoint_store_meta WHERE singleton=1"
            ).fetchone()
            records = self._read_chain(db, meta)
            current_sequence = len(records)
            current_digest = records[-1].checkpoint_digest if records else _ZERO
            if isinstance(expected_sequence, bool) or expected_sequence != current_sequence:
                raise AuditCheckpointError("CHECKPOINT_CAS_CONFLICT")
            if (
                claims["checkpoint_sequence"] != current_sequence + 1
                or claims["previous_checkpoint_digest"] != current_digest
            ):
                raise AuditCheckpointError("CHECKPOINT_SEQUENCE_OR_CHAIN_INVALID")
            db.execute(
                """INSERT INTO audit_checkpoint_store_records
                (checkpoint_sequence,previous_checkpoint_digest,checkpoint_digest,envelope)
                VALUES(?,?,?,?)""",
                (claims["checkpoint_sequence"], claims["previous_checkpoint_digest"],
                 verified.checkpoint_digest, sqlite3.Binary(verified.envelope)),
            )
            db.execute(
                """UPDATE audit_checkpoint_store_meta
                SET head_sequence=?,head_digest=? WHERE singleton=1""",
                (claims["checkpoint_sequence"], verified.checkpoint_digest),
            )
            db.execute("COMMIT")
            return verified
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def history(self) -> list[VerifiedAuditCheckpoint]:
        db = _connect_db(self.database, self.timeout)
        try:
            return self._read_chain(db)
        finally:
            db.close()

    def head(self) -> VerifiedAuditCheckpoint | None:
        records = self.history()
        return records[-1] if records else None

    def verify_import_against_head(self, envelope: bytes) -> VerifiedAuditCheckpoint:
        imported = verify_audit_checkpoint(envelope, self.trust)
        current = self.head()
        if current is None:
            raise AuditCheckpointError("CHECKPOINT_STORE_UNINITIALIZED")
        if imported.checkpoint_digest != current.checkpoint_digest:
            if imported.claims["checkpoint_sequence"] < current.claims["checkpoint_sequence"]:
                raise AuditCheckpointError("CHECKPOINT_STORE_ROLLBACK")
            raise AuditCheckpointError("CHECKPOINT_STORE_FORK_OR_REWRITE")
        return imported
