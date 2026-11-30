#!/usr/bin/env python3
"""Deterministic local reference model for external policy-history monotonic anchoring.

This model exercises protocol decisions only. Its in-memory Root, Continuity
Anchor and archive share one process and one failure domain; they are NOT a
distributed consensus service, WORM archive, or production anti-rollback control.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Dict, Optional


class AnchorError(RuntimeError):
    """Fail-closed protocol error with a stable machine-readable code."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def canonical_bytes(value: object) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise AnchorError("INVALID_CANONICAL_PAYLOAD") from exc


def digest(domain: str, raw: bytes) -> str:
    return hashlib.sha256(domain.encode("ascii") + b"\0" + raw).hexdigest()


@dataclass(frozen=True)
class Head:
    generation: int
    sequence: int
    record_digest: str
    envelope_digest: str
    root_position: int


@dataclass(frozen=True)
class Commit:
    generation: int
    sequence: int
    request_id: str
    request_digest: str
    record_digest: str
    envelope_digest: str
    previous_record_digest: str
    root_position: int


@dataclass(frozen=True)
class ContinuityProof:
    root_position: int
    commit_digest: str
    continuity_position: int


class ImmutableArchive:
    """Digest-addressed exact-byte archive; immutability is process-local only."""

    def __init__(self) -> None:
        self._objects: Dict[str, bytes] = {}

    def put_and_readback(self, raw: bytes) -> str:
        if type(raw) is not bytes or not raw:
            raise AnchorError("ARCHIVE_WRITE_FAILED")
        object_digest = digest("TAI-EXTERNAL-ENVELOPE-v1", raw)
        self._objects.setdefault(object_digest, raw)
        if self._objects.get(object_digest) != raw:
            raise AnchorError("ARCHIVE_READBACK_MISMATCH")
        return object_digest

    def read(self, object_digest: str) -> bytes:
        raw = self._objects.get(object_digest)
        if raw is None or digest("TAI-EXTERNAL-ENVELOPE-v1", raw) != object_digest:
            raise AnchorError("ARCHIVE_OBJECT_MISSING_OR_TAMPERED")
        return raw

    def tamper_for_test(self, object_digest: str, raw: bytes) -> None:
        self._objects[object_digest] = raw


class LocalMonotonicRoot:
    """Single-process deterministic Root fake; not linearizable across hosts."""

    def __init__(self, generation: int = 1, epoch: int = 1) -> None:
        if generation < 1 or epoch < 1:
            raise AnchorError("INVALID_NAMESPACE")
        self.generation, self.epoch = generation, epoch
        self._commits: list[Commit] = []
        self._requests: Dict[str, tuple[str, Commit]] = {}

    @property
    def head(self) -> Optional[Head]:
        if not self._commits:
            return None
        c = self._commits[-1]
        return Head(c.generation, c.sequence, c.record_digest,
                    c.envelope_digest, c.root_position)

    def advance_cas(self, *, generation: int, expected_sequence: int,
                    expected_record_digest: str, expected_epoch: int,
                    request_id: str, request_digest: str, record_digest: str,
                    envelope_digest: str, archive: ImmutableArchive) -> Commit:
        if not request_id or not request_digest or not record_digest:
            raise AnchorError("INVALID_REQUEST")
        previous = self._requests.get(request_id)
        if previous:
            if previous[0] != request_digest:
                raise AnchorError("IDEMPOTENCY_KEY_REUSE")
            return previous[1]
        if generation != self.generation or expected_epoch != self.epoch:
            raise AnchorError("EPOCH_ROLLBACK")
        current = self.head
        actual_sequence = current.sequence if current else 0
        actual_digest = current.record_digest if current else "0" * 64
        if expected_sequence != actual_sequence or expected_record_digest != actual_digest:
            raise AnchorError("CAS_CONFLICT")
        if envelope_digest != digest("TAI-EXTERNAL-ENVELOPE-v1",
                                      archive.read(envelope_digest)):
            raise AnchorError("ARCHIVE_OBJECT_MISSING_OR_TAMPERED")
        raw = archive.read(envelope_digest)
        try:
            envelope = json.loads(raw.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise AnchorError("INVALID_ENVELOPE") from exc
        if envelope.get("request_id") != request_id or envelope.get("request_digest") != request_digest:
            raise AnchorError("ENVELOPE_REQUEST_MISMATCH")
        if envelope.get("record_digest") != record_digest:
            raise AnchorError("ENVELOPE_RECORD_MISMATCH")
        seq = actual_sequence + 1
        commit = Commit(generation, seq, request_id, request_digest, record_digest,
                        envelope_digest, actual_digest, len(self._commits) + 1)
        self._commits.append(commit)
        self._requests[request_id] = (request_digest, commit)
        return commit

    def get_request(self, request_id: str, request_digest: str) -> Optional[Commit]:
        item = self._requests.get(request_id)
        if item is None:
            return None
        if item[0] != request_digest:
            raise AnchorError("IDEMPOTENCY_KEY_REUSE")
        return item[1]


class LocalContinuityAnchor:
    """Append-only-in-memory continuity witness, not an independent domain."""

    def __init__(self) -> None:
        self._proofs: list[ContinuityProof] = []
        self.available = True

    def append(self, commit: Commit) -> ContinuityProof:
        if not self.available:
            raise AnchorError("CONTINUITY_UNAVAILABLE")
        commit_digest = digest("TAI-ROOT-COMMIT-v1", canonical_bytes(commit.__dict__))
        if self._proofs and commit.root_position <= self._proofs[-1].root_position:
            existing = next((p for p in self._proofs
                             if p.root_position == commit.root_position), None)
            if existing is None or existing.commit_digest != commit_digest:
                raise AnchorError("TRUST_DOMAIN_CONFLICT")
            return existing
        if self._proofs and commit.root_position != self._proofs[-1].root_position + 1:
            raise AnchorError("CONTINUITY_PROOF_INCOMPLETE")
        if not self._proofs and commit.root_position != 1:
            raise AnchorError("CONTINUITY_PROOF_INCOMPLETE")
        proof = ContinuityProof(commit.root_position, commit_digest, len(self._proofs) + 1)
        self._proofs.append(proof)
        return proof

    def verify(self, commit: Commit) -> ContinuityProof:
        if not self.available:
            raise AnchorError("ANCHOR_UNAVAILABLE")
        matches = [p for p in self._proofs if p.root_position == commit.root_position]
        if not matches:
            raise AnchorError("CONTINUITY_PROOF_INCOMPLETE")
        expected = digest("TAI-ROOT-COMMIT-v1", canonical_bytes(commit.__dict__))
        if matches[0].commit_digest != expected:
            raise AnchorError("TRUST_DOMAIN_CONFLICT")
        return matches[0]


class ExternalAnchorReferenceModel:
    """Coordinates archive -> Root CAS -> Continuity proof -> success receipt."""

    def __init__(self, generation: int = 1, epoch: int = 1) -> None:
        self.archive = ImmutableArchive()
        self.root = LocalMonotonicRoot(generation, epoch)
        self.continuity = LocalContinuityAnchor()

    def advance(self, *, request_id: str, request: dict, record_digest: str,
                expected_sequence: int, expected_record_digest: str) -> tuple[Commit, ContinuityProof]:
        request_digest = digest("TAI-REQUEST-v1", canonical_bytes(request))
        existing = self.root.get_request(request_id, request_digest)
        if existing:
            return existing, self.continuity.verify(existing)
        envelope = {
            "generation": self.root.generation,
            "sequence": expected_sequence + 1,
            "request_id": request_id,
            "request_digest": request_digest,
            "record_digest": record_digest,
            "previous_record_digest": expected_record_digest,
        }
        raw = canonical_bytes(envelope)
        envelope_digest = self.archive.put_and_readback(raw)
        commit = self.root.advance_cas(
            generation=self.root.generation,
            expected_sequence=expected_sequence,
            expected_record_digest=expected_record_digest,
            expected_epoch=self.root.epoch,
            request_id=request_id,
            request_digest=request_digest,
            record_digest=record_digest,
            envelope_digest=envelope_digest,
            archive=self.archive,
        )
        try:
            proof = self.continuity.append(commit)
        except AnchorError as exc:
            if exc.code == "CONTINUITY_UNAVAILABLE":
                raise AnchorError("COMMIT_UNACKNOWLEDGED") from exc
            raise
        return commit, proof

    def compare_local_head(self, local: Head) -> str:
        root = self.root.head
        if root is None:
            if local.sequence:
                raise AnchorError("UNANCHORED_LOCAL_ADVANCE")
            return "MATCH"
        if local.generation < root.generation:
            raise AnchorError("EPOCH_ROLLBACK")
        if local.generation > root.generation or local.sequence > root.sequence:
            raise AnchorError("UNANCHORED_LOCAL_ADVANCE")
        if local.sequence < root.sequence:
            raise AnchorError("LOCAL_ROLLBACK_DETECTED")
        if local.record_digest != root.record_digest:
            raise AnchorError("FORK_DETECTED")
        self.continuity.verify(self.root._commits[-1])
        return "MATCH"

    def get_request(self, request_id: str, request: dict) -> Optional[tuple[Commit, ContinuityProof]]:
        request_digest = digest("TAI-REQUEST-v1", canonical_bytes(request))
        commit = self.root.get_request(request_id, request_digest)
        if commit is None:
            return None
        return commit, self.continuity.verify(commit)
