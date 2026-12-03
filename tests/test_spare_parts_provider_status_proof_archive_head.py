from __future__ import annotations

import hashlib
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive import (
    StatusProofArchiveHead,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_head import (
    SQLiteStatusProofArchiveHeadWitness,
    StatusProofArchiveHeadFloor,
    StatusProofArchiveHeadWitnessConflict,
    StatusProofArchiveHeadWitnessCoordinator,
    StatusProofArchiveHeadWitnessIntegrityError,
    StatusProofArchiveHeadWitnessUnavailable,
    archive_head_witness_request_digest,
    verify_status_proof_archive_head_witness_receipt,
)

ZERO = "0" * 64


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _head(generation: int, label: str) -> StatusProofArchiveHead:
    return StatusProofArchiveHead(
        generation=generation,
        manifest_digest=_digest(f"manifest:{label}"),
        object_sha256=_digest(f"object:{label}"),
    )


def _witness(path: Path, key: Ed25519PrivateKey | None = None):
    return SQLiteStatusProofArchiveHeadWitness(
        path,
        service_id="archive-head-witness",
        service_epoch=1,
        cluster_id="archive-head-cluster",
        key_id="archive-head-key-v1",
        trust_revision=1,
        signing_key=key or Ed25519PrivateKey.from_private_bytes(bytes.fromhex("11" * 32)),
        provider_id="provider-test",
        provider_account_id="account-test",
        authority_id="status-authority-test",
        lookup_contract_id="lookup-contract-test",
        archive_id="provider-status-proof-archive-v1",
    )


def _request(witness, operation, request_id, nonce, new_head, previous=None):
    if previous is None:
        expected_generation = 0
        expected_manifest_digest = ZERO
        expected_object_sha256 = ZERO
    else:
        expected_generation = previous.generation
        expected_manifest_digest = previous.manifest_digest
        expected_object_sha256 = previous.object_sha256
    pin = witness.trust_pin_for_test_only()
    return {
        "format": "cnc-provider-status-proof-archive-head-request-v1",
        "operation": operation,
        "service_id": pin.service_id,
        "service_epoch": pin.service_epoch,
        "cluster_id": pin.cluster_id,
        "key_id": pin.key_id,
        "trust_revision": pin.trust_revision,
        "provider_id": pin.provider_id,
        "provider_account_id": pin.provider_account_id,
        "authority_id": pin.authority_id,
        "lookup_contract_id": pin.lookup_contract_id,
        "archive_id": pin.archive_id,
        "request_id": request_id,
        "nonce": nonce,
        "expected_generation": expected_generation,
        "expected_manifest_digest": expected_manifest_digest,
        "expected_object_sha256": expected_object_sha256,
        "new_head": new_head.to_dict(),
    }


class _LoseFirstMutationResponse:
    def __init__(self, wrapped):
        self.wrapped = wrapped

    def initialize(self, request):
        self.wrapped.initialize(request)
        raise StatusProofArchiveHeadWitnessUnavailable("simulated lost response")

    def advance_cas(self, request):
        self.wrapped.advance_cas(request)
        raise StatusProofArchiveHeadWitnessUnavailable("simulated lost response")

    def get_head(self, nonce):
        return self.wrapped.get_head(nonce)

    def get_request(self, request_id, request_digest, nonce):
        return self.wrapped.get_request(request_id, request_digest, nonce)

    def get_audit(self, nonce):
        return self.wrapped.get_audit(nonce)

    def get_trust_status(self, nonce):
        return self.wrapped.get_trust_status(nonce)

    def publish_head_cas(self, request):
        operation = request.get("operation")
        if operation == "INITIALIZE":
            return self.initialize(request)
        return self.advance_cas(request)


class StatusProofArchiveHeadWitnessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "witness.sqlite"
        self.witness = _witness(self.path)
        self.pin = self.witness.trust_pin_for_test_only()

    def tearDown(self):
        self.temp.cleanup()

    def test_empty_head_and_signed_initialize(self):
        empty = self.witness.get_head("01" * 32)
        verified_empty = verify_status_proof_archive_head_witness_receipt(
            empty, self.pin, expected_nonce="01" * 32,
            expected_operation="GET_HEAD",
        )
        self.assertEqual(verified_empty.outcome, "NOT_INITIALIZED")
        self.assertIsNone(verified_empty.head)

        head = _head(1, "one")
        request = _request(
            self.witness, "INITIALIZE", "request-1", "02" * 32, head
        )
        receipt = self.witness.initialize(request)
        verified = verify_status_proof_archive_head_witness_receipt(
            receipt, self.pin, expected_nonce="02" * 32,
            expected_operation="INITIALIZE", expected_request_id="request-1",
            expected_request_digest=archive_head_witness_request_digest(request),
        )
        self.assertEqual(verified.outcome, "COMMITTED")
        self.assertEqual(verified.head, head)

    def test_advance_cas_and_reject_stale_expected_head(self):
        first = _head(1, "first")
        self.witness.initialize(
            _request(self.witness, "INITIALIZE", "init", "03" * 32, first)
        )
        second = _head(2, "second")
        advance = _request(
            self.witness, "ADVANCE_CAS", "advance-2", "04" * 32, second, first
        )
        verified = verify_status_proof_archive_head_witness_receipt(
            self.witness.advance_cas(advance), self.pin,
            expected_nonce="04" * 32, expected_operation="ADVANCE_CAS",
            expected_request_id="advance-2",
            expected_request_digest=archive_head_witness_request_digest(advance),
        )
        self.assertEqual(verified.head, second)
        stale = _request(
            self.witness, "ADVANCE_CAS", "stale", "05" * 32,
            _head(2, "other"), first,
        )
        with self.assertRaises(StatusProofArchiveHeadWitnessConflict):
            self.witness.advance_cas(stale)

    def test_exact_request_replay_is_idempotent_without_duplicate_event(self):
        head = _head(1, "idempotent")
        request = _request(
            self.witness, "INITIALIZE", "stable-request", "06" * 32, head
        )
        first = self.witness.initialize(request)
        second = self.witness.initialize(request)
        a = verify_status_proof_archive_head_witness_receipt(
            first, self.pin, expected_nonce="06" * 32,
            expected_operation="INITIALIZE", expected_request_id="stable-request",
            expected_request_digest=archive_head_witness_request_digest(request),
        )
        b = verify_status_proof_archive_head_witness_receipt(
            second, self.pin, expected_nonce="06" * 32,
            expected_operation="INITIALIZE", expected_request_id="stable-request",
            expected_request_digest=archive_head_witness_request_digest(request),
        )
        self.assertEqual(a.head, b.head)
        self.assertEqual(a.event_sequence, 1)
        self.assertEqual(b.event_sequence, 1)

        conflict = dict(request)
        conflict["new_head"] = _head(1, "different").to_dict()
        with self.assertRaises(StatusProofArchiveHeadWitnessConflict):
            self.witness.initialize(conflict)

    def test_get_request_recovers_exact_committed_operation(self):
        head = _head(1, "recover")
        request = _request(
            self.witness, "INITIALIZE", "recover-request", "08" * 32, head
        )
        self.witness.initialize(request)
        digest = archive_head_witness_request_digest(request)
        receipt = self.witness.get_request(
            "recover-request", digest, "09" * 32
        )
        verified = verify_status_proof_archive_head_witness_receipt(
            receipt, self.pin, expected_nonce="09" * 32,
            expected_operation="GET_REQUEST", expected_request_id="recover-request",
            expected_request_digest=digest,
        )
        self.assertEqual(verified.outcome, "COMMITTED")
        self.assertEqual(verified.head, head)

    def test_request_id_wrong_digest_is_not_reported_as_not_found(self):
        head = _head(1, "digest")
        request = _request(
            self.witness, "INITIALIZE", "request-digest", "0a" * 32, head
        )
        self.witness.initialize(request)
        with self.assertRaises(StatusProofArchiveHeadWitnessConflict):
            self.witness.get_request(
                "request-digest", _digest("wrong"), "0b" * 32
            )

    def test_receipt_nonce_and_out_of_band_floor_are_enforced(self):
        head = _head(1, "floor")
        self.witness.initialize(
            _request(self.witness, "INITIALIZE", "floor-init", "0c" * 32, head)
        )
        receipt = self.witness.get_head("0d" * 32)
        with self.assertRaises(StatusProofArchiveHeadWitnessIntegrityError):
            verify_status_proof_archive_head_witness_receipt(
                receipt, self.pin, expected_nonce="0e" * 32,
                expected_operation="GET_HEAD",
            )
        wrong_floor = StatusProofArchiveHeadFloor(
            generation=1, manifest_digest=_digest("fork"),
            object_sha256=_digest("fork-object"),
        )
        with self.assertRaises(StatusProofArchiveHeadWitnessIntegrityError):
            verify_status_proof_archive_head_witness_receipt(
                receipt, self.pin, expected_nonce="0d" * 32,
                expected_operation="GET_HEAD", minimum_head=wrong_floor,
            )
        older_floor = StatusProofArchiveHeadFloor(
            generation=1, manifest_digest=head.manifest_digest,
            object_sha256=head.object_sha256,
        )
        verified = verify_status_proof_archive_head_witness_receipt(
            receipt, self.pin, expected_nonce="0d" * 32,
            expected_operation="GET_HEAD", minimum_head=older_floor,
        )
        self.assertEqual(verified.head, head)

    def test_signed_audit_and_trust_status_endpoints(self):
        head = _head(1, "audit")
        self.witness.initialize(
            _request(self.witness, "INITIALIZE", "audit-init", "0e" * 32, head)
        )
        audit = self.witness.get_audit("0f" * 32)
        verified_audit = verify_status_proof_archive_head_witness_receipt(
            audit, self.pin, expected_nonce="0f" * 32,
            expected_operation="GET_AUDIT",
        )
        self.assertEqual(verified_audit.event_sequence, 1)
        self.assertEqual(len(audit["audit_events"]), 1)

        status = self.witness.get_trust_status("10" * 32)
        verified_status = verify_status_proof_archive_head_witness_receipt(
            status, self.pin, expected_nonce="10" * 32,
            expected_operation="GET_TRUST_STATUS",
        )
        self.assertEqual(verified_status.head, head)
        self.assertFalse(status["trust_status"]["rollback_resistant"])
        self.assertFalse(status["trust_status"]["cross_node_supported"])

    def test_database_reopen_preserves_head_and_event_chain(self):
        head = _head(1, "reopen")
        self.witness.initialize(
            _request(self.witness, "INITIALIZE", "reopen-init", "0f" * 32, head)
        )
        reopened = _witness(self.path)
        receipt = reopened.get_head("10" * 32)
        verified = verify_status_proof_archive_head_witness_receipt(
            receipt, reopened.trust_pin_for_test_only(),
            expected_nonce="10" * 32, expected_operation="GET_HEAD",
        )
        self.assertEqual(verified.head, head)

    def test_reopen_with_changed_trust_configuration_fails_closed(self):
        head = _head(1, "pin")
        self.witness.initialize(
            _request(self.witness, "INITIALIZE", "pin-init", "11" * 32, head)
        )
        with self.assertRaises(StatusProofArchiveHeadWitnessIntegrityError):
            SQLiteStatusProofArchiveHeadWitness(
                self.path, service_id="other-service", service_epoch=1,
                cluster_id="archive-head-cluster", key_id="archive-head-key-v1",
                trust_revision=1,
                signing_key=Ed25519PrivateKey.from_private_bytes(bytes.fromhex("11" * 32)),
                provider_id="provider-test", provider_account_id="account-test",
                authority_id="status-authority-test", lookup_contract_id="lookup-contract-test",
                archive_id="provider-status-proof-archive-v1",
            )

    def test_audit_chain_tampering_is_detected(self):
        head = _head(1, "tamper")
        self.witness.initialize(
            _request(self.witness, "INITIALIZE", "tamper-init", "12" * 32, head)
        )
        with sqlite3.connect(self.path) as db:
            db.execute(
                "UPDATE audit_events SET event_json=? WHERE sequence=1",
                ('{"operation":"ALTERED"}',),
            )
        with self.assertRaises(StatusProofArchiveHeadWitnessIntegrityError):
            self.witness.get_head("13" * 32)

    def test_head_row_rewrite_without_audit_is_detected(self):
        head = _head(1, "head-rewrite")
        self.witness.initialize(
            _request(self.witness, "INITIALIZE", "head-rewrite-init", "22" * 32, head)
        )
        replacement = _head(1, "replacement").to_dict()
        with sqlite3.connect(self.path) as db:
            db.execute(
                "UPDATE archive_head SET head_json=? WHERE singleton=1",
                (__import__("json").dumps(replacement, sort_keys=True, separators=(",", ":")),),
            )
        with self.assertRaises(StatusProofArchiveHeadWitnessIntegrityError):
            self.witness.get_head("23" * 32)

    def test_concurrent_advances_have_single_cas_winner(self):
        first = _head(1, "concurrent-first")
        self.witness.initialize(
            _request(self.witness, "INITIALIZE", "concurrent-init", "14" * 32, first)
        )
        candidates = [_head(2, "candidate-a"), _head(2, "candidate-b")]
        barrier = threading.Barrier(2)
        outcomes = []
        others = [_witness(self.path), _witness(self.path)]

        def attempt(index):
            other = others[index]
            request = _request(
                other, "ADVANCE_CAS", f"concurrent-{index}",
                f"{15 + index:02x}" * 32, candidates[index], first,
            )
            barrier.wait()
            try:
                other.advance_cas(request)
                outcomes.append("COMMITTED")
            except StatusProofArchiveHeadWitnessConflict:
                outcomes.append("CONFLICT")

        threads = [threading.Thread(target=attempt, args=(i,)) for i in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertCountEqual(outcomes, ["COMMITTED", "CONFLICT"])

    def test_coordinator_recovers_lost_initialize_response_by_same_request_id(self):
        head = _head(1, "coordinator")
        witness = _LoseFirstMutationResponse(self.witness)
        coordinator = StatusProofArchiveHeadWitnessCoordinator(
            witness, self.pin
        )
        fake_verifier = SimpleNamespace(
            verify_chain=lambda candidate, **kwargs: (
                SimpleNamespace(head=candidate, previous_head=None, read_only=True), (),
            )
        )
        result = coordinator.publish_verified_head(
            fake_verifier, head,
            expected_provider_id="provider-test",
            expected_provider_account_id="account-test",
            expected_authority_id="status-authority-test",
            expected_lookup_contract_id="lookup-contract-test",
            expected_pinset_checkpoint=object(),
            read_nonce="16" * 32,
            request_id="coordinator-request",
            request_nonce="17" * 32,
            recovery_nonce="18" * 32,
        )
        self.assertEqual(result.operation, "GET_REQUEST")
        self.assertEqual(result.outcome, "COMMITTED")
        self.assertEqual(result.head, head)

    def test_coordinator_rejects_a_manifest_fork_from_the_current_head(self):
        current_head = _head(1, "current")
        self.witness.initialize(
            _request(self.witness, "INITIALIZE", "fork-init", "1d" * 32, current_head)
        )
        candidate = _head(2, "forked-second-generation")
        coordinator = StatusProofArchiveHeadWitnessCoordinator(self.witness, self.pin)
        fake_verifier = SimpleNamespace(
            verify_chain=lambda *_args, **_kwargs: (
                SimpleNamespace(head=candidate, previous_head=_head(1, "different-branch"), read_only=True), (),
            )
        )
        with self.assertRaises(StatusProofArchiveHeadWitnessIntegrityError):
            coordinator.publish_verified_head(
                fake_verifier, candidate,
                expected_provider_id="provider-test",
                expected_provider_account_id="account-test",
                expected_authority_id="status-authority-test",
                expected_lookup_contract_id="lookup-contract-test",
                expected_pinset_checkpoint=object(),
                read_nonce="1e" * 32,
                request_id="fork-attempt",
                request_nonce="1f" * 32,
                recovery_nonce="20" * 32,
            )
        observed = self.witness.get_head("21" * 32)
        self.assertEqual(observed["head"], current_head.to_dict())

    def test_verifier_scope_must_match_witness_scope(self):
        head = _head(1, "wrong-scope")
        coordinator = StatusProofArchiveHeadWitnessCoordinator(
            self.witness, self.pin
        )

        class TrackingVerifier:
            called = False

            def verify_chain(self, *_args, **_kwargs):
                self.called = True
                return SimpleNamespace(head=head, previous_head=None, read_only=True), ()

        verifier = TrackingVerifier()
        with self.assertRaises(StatusProofArchiveHeadWitnessIntegrityError):
            coordinator.publish_verified_head(
                verifier, head,
                expected_provider_id="different-provider",
                expected_provider_account_id="account-test",
                expected_authority_id="status-authority-test",
                expected_lookup_contract_id="lookup-contract-test",
                expected_pinset_checkpoint=object(),
                read_nonce="24" * 32,
                request_id="wrong-scope",
                request_nonce="25" * 32,
                recovery_nonce="26" * 32,
            )
        self.assertFalse(verifier.called)
        current = self.witness.get_head("27" * 32)
        self.assertEqual(current["outcome"], "NOT_INITIALIZED")

    def test_coordinator_does_not_publish_without_archive_verification(self):
        head = _head(1, "unverified")
        coordinator = StatusProofArchiveHeadWitnessCoordinator(
            self.witness, self.pin
        )

        class RejectingVerifier:
            def verify_chain(self, *_args, **_kwargs):
                raise ValueError("archive chain invalid")

        with self.assertRaises(ValueError):
            coordinator.publish_verified_head(
                RejectingVerifier(), head,
                expected_provider_id="provider-test",
                expected_provider_account_id="account-test",
                expected_authority_id="status-authority-test",
                expected_lookup_contract_id="lookup-contract-test",
                expected_pinset_checkpoint=object(),
                read_nonce="19" * 32,
                request_id="never-published",
                request_nonce="1a" * 32,
                recovery_nonce="1b" * 32,
            )
        current = self.witness.get_head("1c" * 32)
        self.assertEqual(current["outcome"], "NOT_INITIALIZED")


if __name__ == "__main__":
    unittest.main()
