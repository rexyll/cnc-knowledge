#!/usr/bin/env python3
"""Fail-closed recovery coordinator with durable local audit and fault injection.

Root, Continuity and Client Journal are single-host SQLite reference adapters.
The local audit hash chain is tamper-evident only while its trust anchor is
preserved; it is not WORM and cannot detect coordinated rollback.
"""
from __future__ import annotations

import json
from typing import Any, Callable, Optional

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_reference import (
    AnchorError, Commit, canonical_bytes, digest,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_sqlite import (
    SQLiteClientRequestJournal, SQLiteExternalMonotonicRoot, SQLiteRootContinuityAnchor,
)

_ZERO = "0" * 64


class ExternalAnchorRecoveryCoordinator:
    """Reconcile requests, record durable milestones, and expose test failpoints."""

    def __init__(self, root: SQLiteExternalMonotonicRoot,
                 continuity: SQLiteRootContinuityAnchor,
                 journal: SQLiteClientRequestJournal,
                 failpoint: Optional[Callable[[str], None]] = None) -> None:
        self.root, self.continuity, self.journal = root, continuity, journal
        self.failpoint = failpoint

    @staticmethod
    def _validate_root_chain(commits: list[Commit]) -> None:
        previous = _ZERO
        for position, commit in enumerate(commits, 1):
            if (commit.root_position != position or commit.sequence != position or
                    commit.previous_record_digest != previous or commit.generation < 1):
                raise AnchorError("ROOT_LOG_CHAIN_INVALID")
            if not commit.request_id or not commit.request_digest or not commit.record_digest:
                raise AnchorError("ROOT_LOG_RECORD_INVALID")
            previous = commit.record_digest

    @staticmethod
    def _commit_digest(commit: Commit) -> str:
        return digest("TAI-ROOT-COMMIT-v1", canonical_bytes(commit.__dict__))

    def _audit(self, request_id: str, event: str, **details: Any) -> None:
        self.journal.append_recovery_audit(request_id, event, details)

    def _checkpoint(self, name: str) -> None:
        if self.failpoint is not None:
            self.failpoint(name)

    def recover(self, request_id: str) -> dict[str, Any]:
        row = self.journal.get(request_id)
        if row is None:
            raise AnchorError("JOURNAL_REQUEST_MISSING")
        request_digest = row["request_digest"]
        raw = row["request_bytes"]
        try:
            json.loads(raw.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise AnchorError("CLIENT_JOURNAL_CORRUPT") from exc
        if digest("TAI-REQUEST-v1", raw) != request_digest:
            raise AnchorError("CLIENT_JOURNAL_CORRUPT")

        self._audit(request_id, "RECOVERY_STARTED", journal_state=row["state"],
                    request_digest=request_digest)
        commits = self.root.get_commits()
        proofs = self.continuity.get_proofs()
        self._validate_root_chain(commits)

        commit = self.root.get_request(request_id, request_digest)
        if commit is None and row["state"] != "PREPARED":
            self._audit(request_id, "RECOVERY_REJECTED", reason="ROOT_COMMIT_MISSING",
                        journal_state=row["state"])
            raise AnchorError("ROOT_COMMIT_MISSING")

        if len(proofs) > len(commits):
            self._audit(request_id, "RECOVERY_REJECTED", reason="CONTINUITY_AHEAD_OF_ROOT")
            raise AnchorError("CONTINUITY_AHEAD_OF_ROOT")
        for index, proof in enumerate(proofs):
            root_item = commits[index]
            if (proof.root_position != index + 1 or proof.continuity_position != index + 1 or
                    proof.commit_digest != self._commit_digest(root_item)):
                self._audit(request_id, "RECOVERY_REJECTED", reason="TRUST_DOMAIN_CONFLICT",
                            root_position=index + 1)
                raise AnchorError("TRUST_DOMAIN_CONFLICT")

        if commit is None:
            self._audit(request_id, "RETRYABLE_NOT_COMMITTED",
                        continuity_position=len(proofs))
            return {"status": "RETRYABLE_NOT_COMMITTED", "request_id": request_id,
                    "root_position": None, "continuity_position": len(proofs)}

        self._audit(request_id, "ROOT_COMMIT_FOUND", root_position=commit.root_position,
                    record_digest=commit.record_digest)
        self._checkpoint("after_root_commit_found")

        if commit.root_position < 1 or commit.root_position > len(commits):
            raise AnchorError("ROOT_REQUEST_POSITION_INVALID")
        if commits[commit.root_position - 1] != commit:
            raise AnchorError("ROOT_REQUEST_LOOKUP_CONFLICT")
        if row["root_position"] is not None and int(row["root_position"]) != commit.root_position:
            raise AnchorError("JOURNAL_ROOT_POSITION_CONFLICT")

        if row["state"] == "ACKNOWLEDGED":
            if len(proofs) < commit.root_position:
                self._audit(request_id, "RECOVERY_REJECTED",
                            reason="ACKNOWLEDGEMENT_ROLLBACK_DETECTED",
                            root_position=commit.root_position)
                raise AnchorError("ACKNOWLEDGEMENT_ROLLBACK_DETECTED")
            proof = self.continuity.verify(commit)
            if row["continuity_position"] is None or int(row["continuity_position"]) != proof.continuity_position:
                raise AnchorError("JOURNAL_CONTINUITY_POSITION_CONFLICT")
            self._audit(request_id, "ALREADY_ACKNOWLEDGED",
                        root_position=commit.root_position,
                        continuity_position=proof.continuity_position)
            self._checkpoint("after_already_acknowledged")
            return {"status": "ALREADY_ACKNOWLEDGED", "request_id": request_id,
                    "root_position": commit.root_position,
                    "continuity_position": proof.continuity_position}

        if row["state"] == "PREPARED":
            self.journal.mark_root_committed(request_id, commit.root_position)
            self._audit(request_id, "JOURNAL_ROOT_COMMITTED",
                        root_position=commit.root_position)
            self._checkpoint("after_journal_root_committed")
        elif row["state"] != "ROOT_COMMITTED":
            raise AnchorError("JOURNAL_STATE_INVALID")

        # Reconcile every missing intermediate proof in strict Root order.
        for item in commits[len(proofs):commit.root_position]:
            proof_item = self.continuity.append(item)
            self._audit(request_id, "CONTINUITY_PROOF_APPENDED",
                        root_position=item.root_position,
                        continuity_position=proof_item.continuity_position,
                        commit_digest=proof_item.commit_digest)
            self._checkpoint(f"after_continuity_append:{item.root_position}")

        proof = self.continuity.verify(commit)
        self._audit(request_id, "BEFORE_JOURNAL_ACKNOWLEDGED",
                    root_position=commit.root_position,
                    continuity_position=proof.continuity_position)
        self._checkpoint("before_journal_acknowledged")
        self.journal.mark_acknowledged(request_id, commit.root_position,
                                       proof.continuity_position)
        self._audit(request_id, "JOURNAL_ACKNOWLEDGED",
                    root_position=commit.root_position,
                    continuity_position=proof.continuity_position)
        self._checkpoint("after_journal_acknowledged")
        return {"status": "RECOVERED_ACKNOWLEDGED", "request_id": request_id,
                "root_position": commit.root_position,
                "continuity_position": proof.continuity_position}
