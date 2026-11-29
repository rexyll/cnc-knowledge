#!/usr/bin/env python3
"""SQLite persistence adapter for the external Witness anchor reference model.

This is a single-host persistence adapter, not an independent production authority.
Trust registry lifecycle remains supplied by the caller; signing private keys are never
stored here. Each operation reloads state under BEGIN IMMEDIATE and commits one
SQLite transaction, so process restarts and concurrent local processes serialize.
"""
from __future__ import annotations
import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from typing import Any
from scripts.spare_parts_provider_grant_floor_witness_external_anchor import (
    AnchorCheckpoint, ExternalAnchorError, InMemoryExternalWitnessAnchor,
    PendingAnchorTransition,
)


class SQLiteExternalWitnessAnchor:
    """Durable single-host adapter; not a cross-database atomic transaction."""

    def __init__(self, database: str | Path, trust_registry: Any, *, timeout: float = 10.0) -> None:
        self.database = str(database)
        self.timeout = timeout
        self._engine = InMemoryExternalWitnessAnchor(trust_registry)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=self.timeout, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute(f"PRAGMA busy_timeout={int(self.timeout * 1000)}")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _initialize(self) -> None:
        db = self._connect()
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1):
                raise ExternalAnchorError("unsupported SQLite anchor schema version")
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS anchor_checkpoints (
                    witness_id TEXT NOT NULL, namespace_id TEXT NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY (witness_id, namespace_id));
                CREATE TABLE IF NOT EXISTS anchor_pending (
                    witness_id TEXT NOT NULL, namespace_id TEXT NOT NULL, transition_id TEXT NOT NULL,
                    expected_checkpoint_digest TEXT NOT NULL, attestation_digest TEXT NOT NULL,
                    envelope BLOB NOT NULL, PRIMARY KEY (witness_id, namespace_id));
                CREATE TABLE IF NOT EXISTS anchor_transition_history (
                    witness_id TEXT NOT NULL, namespace_id TEXT NOT NULL, transition_id TEXT NOT NULL,
                    attestation_digest TEXT NOT NULL,
                    PRIMARY KEY (witness_id, namespace_id, transition_id));
                PRAGMA user_version=1;
            """)
            if version == 0:
                db.execute("PRAGMA user_version=1")
        finally:
            db.close()

    def _load(self, db: sqlite3.Connection) -> None:
        self._engine._checkpoints.clear()
        self._engine._pending.clear()
        self._engine._history.clear()
        for row in db.execute("SELECT witness_id, namespace_id, payload FROM anchor_checkpoints"):
            values = json.loads(row["payload"])
            cp = AnchorCheckpoint(**values)
            if self._engine._digest({k: v for k, v in values.items() if k != "checkpoint_digest"}) != cp.checkpoint_digest:
                raise ExternalAnchorError("persisted anchor checkpoint digest mismatch")
            self._engine._checkpoints[(row["witness_id"], row["namespace_id"])] = cp
        for row in db.execute("SELECT * FROM anchor_pending"):
            wid, ns = row["witness_id"], row["namespace_id"]
            verified = self._engine._registry.verify_new_attestation(
                bytes(row["envelope"]), expected_witness_id=wid, expected_namespace=ns)
            if verified.attestation_digest != row["attestation_digest"]:
                raise ExternalAnchorError("persisted pending attestation digest mismatch")
            self._engine._pending[(wid, ns)] = PendingAnchorTransition(
                row["transition_id"], row["expected_checkpoint_digest"],
                row["attestation_digest"], verified)
        for row in db.execute("SELECT * FROM anchor_transition_history"):
            self._engine._history[(row["witness_id"], row["namespace_id"], row["transition_id"])] = row["attestation_digest"]

    def _save(self, db: sqlite3.Connection) -> None:
        db.execute("DELETE FROM anchor_checkpoints")
        db.execute("DELETE FROM anchor_pending")
        db.execute("DELETE FROM anchor_transition_history")
        for (wid, ns), cp in self._engine._checkpoints.items():
            payload = json.dumps(asdict(cp), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            db.execute("INSERT INTO anchor_checkpoints VALUES (?, ?, ?)", (wid, ns, payload))
        for (wid, ns), pending in self._engine._pending.items():
            db.execute("INSERT INTO anchor_pending VALUES (?, ?, ?, ?, ?, ?)",
                       (wid, ns, pending.transition_id, pending.expected_checkpoint_digest,
                        pending.attestation_digest, pending.verified.canonical_envelope))
        for (wid, ns, tid), digest in self._engine._history.items():
            db.execute("INSERT INTO anchor_transition_history VALUES (?, ?, ?, ?)", (wid, ns, tid, digest))

    def _write(self, method: str, *args: Any, **kwargs: Any) -> Any:
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self._load(db)
            result = getattr(self._engine, method)(*args, **kwargs)
            self._save(db)
            db.execute("COMMIT")
            return result
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def _read(self, method: str, *args: Any, **kwargs: Any) -> Any:
        db = self._connect()
        try:
            db.execute("BEGIN")
            self._load(db)
            result = getattr(self._engine, method)(*args, **kwargs)
            db.execute("COMMIT")
            return result
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def bootstrap(self, *args: Any, **kwargs: Any) -> AnchorCheckpoint:
        return self._write("bootstrap", *args, **kwargs)

    def get_checkpoint(self, *args: Any, **kwargs: Any) -> AnchorCheckpoint:
        return self._read("get_checkpoint", *args, **kwargs)

    def get_pending(self, *args: Any, **kwargs: Any) -> PendingAnchorTransition | None:
        return self._read("get_pending", *args, **kwargs)

    def synchronize_trust(self, *args: Any, **kwargs: Any) -> AnchorCheckpoint:
        return self._write("synchronize_trust", *args, **kwargs)

    def prepare(self, *args: Any, **kwargs: Any) -> PendingAnchorTransition:
        return self._write("prepare", *args, **kwargs)

    def commit(self, *args: Any, **kwargs: Any) -> AnchorCheckpoint:
        return self._write("commit", *args, **kwargs)

    def assert_witness_matches(self, *args: Any, **kwargs: Any) -> AnchorCheckpoint:
        return self._read("assert_witness_matches", *args, **kwargs)

__all__ = ["SQLiteExternalWitnessAnchor"]
