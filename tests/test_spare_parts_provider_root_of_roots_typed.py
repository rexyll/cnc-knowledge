from __future__ import annotations

import base64
import hashlib
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_root_continuity_quorum import (
    RootContinuityQuorumMembership,
    _vote_input,
    root_continuity_checkpoint_digest,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_quorum import (
    ArchiveHeadCheckpoint,
    SQLiteStatusProofArchiveHeadQuorumReplica,
    StatusProofArchiveHeadQuorumMembership,
    archive_head_checkpoint_digest,
    build_archive_head_quorum_certificate,
)
from scripts.spare_parts_provider_status_proof_archive_external_floor import (
    StatusProofArchiveExternalFloor,
    StatusProofArchiveExternalFloorIntegrityError,
    verify_archive_floor_root_typed_catch_up,
    verify_archive_floor_minimum_and_catch_up,
)
from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_typed import (
    InMemoryRootOfRootsTypedService,
    RootOfRootsTypedConflict,
    RootOfRootsTypedIntegrityError,
    root_continuity_membership_id,
    root_of_roots_typed_request_digest,
    verify_root_of_roots_typed_receipt,
)

ZERO = "0" * 64
ROOT_KIND = "ROOT_CONTINUITY"
ARCHIVE_KIND = "STATUS_PROOF_ARCHIVE_HEAD"


def _private(label):
    return Ed25519PrivateKey.from_private_bytes(
        hashlib.sha256(("d3d-b2:" + label).encode("ascii")).digest()
    )


def _public(key):
    return key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )


class TypedRootOfRootsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.archive_keys = {f"archive-{i}": _private(f"archive-{i}") for i in range(5)}
        self.root_keys = {f"root-{i}": _private(f"root-{i}") for i in range(5)}
        self.archive_membership = StatusProofArchiveHeadQuorumMembership(
            membership_id="archive-membership-v1",
            membership_epoch=3,
            member_public_keys={key: _public(value) for key, value in self.archive_keys.items()},
        )
        self.root_membership = RootContinuityQuorumMembership(
            membership_epoch=2,
            member_public_keys={key: _public(value) for key, value in self.root_keys.items()},
        )
        self.service = InMemoryRootOfRootsTypedService(
            service_id="typed-root-service",
            service_epoch=1,
            cluster_id="typed-root-cluster",
            key_id="typed-root-key",
            trust_revision=1,
            signing_key=_private("service"),
            root_continuity_membership=self.root_membership,
            archive_memberships={self.archive_membership.membership_id: self.archive_membership},
        )
        self.pin = self.service.trust_pin_for_test_only()
        self.witness = "archive-witness-1"
        self.namespace = "/cnc/migration/isolated/archive-head-v1/"
        self.namespace_generation = "archive-generation-v1"

    def tearDown(self):
        self.temp.cleanup()

    def _archive_checkpoint(self, generation=1, previous=None, manifest_digit="1"):
        previous = previous
        return ArchiveHeadCheckpoint(
            provider_id="provider-1",
            provider_account_id="account-1",
            authority_id="authority-1",
            lookup_contract_id="lookup-1",
            archive_id="archive-1",
            generation=generation,
            manifest_digest=manifest_digit * 64,
            object_sha256=("a" if manifest_digit == "1" else "b") * 64,
            previous_manifest_digest=previous.manifest_digest if previous else ZERO,
            previous_object_sha256=previous.object_sha256 if previous else ZERO,
            pinset_checkpoint_sequence=0,
            pinset_checkpoint_digest="c" * 64,
            archive_signer_id="archive-signer",
            archive_signer_public_key_sha256="d" * 64,
            retention_policy_digest="e" * 64,
            membership_id=self.archive_membership.membership_id,
            membership_epoch=self.archive_membership.membership_epoch,
            previous_archive_checkpoint_digest=archive_head_checkpoint_digest(previous) if previous else ZERO,
        )

    def _archive_certificate(self, checkpoint, suffix):
        votes = []
        for member_id, key in self.archive_keys.items():
            replica = SQLiteStatusProofArchiveHeadQuorumReplica(
                self.directory / f"{suffix}-{member_id}.sqlite3",
                member_id=member_id,
                membership=self.archive_membership,
                signing_key=key,
            )
            votes.append(replica.vote(checkpoint))
        return build_archive_head_quorum_certificate(checkpoint, votes, self.archive_membership)

    def _request(self, certificate, *, operation="INITIALIZE", kind=ARCHIVE_KIND,
                 archive_id="archive-1", request_id="request-1", nonce="1" * 64,
                 expected=(0, ZERO, 0, ZERO), witness=None, namespace=None,
                 namespace_generation=None):
        return {
            "format": "cnc-root-of-roots-typed-request-v2",
            "operation": operation,
            "checkpoint_kind": kind,
            "archive_id": archive_id if kind == ARCHIVE_KIND else None,
            "witness_id": witness or self.witness,
            "namespace_id": namespace or self.namespace,
            "namespace_generation": namespace_generation or self.namespace_generation,
            "request_id": request_id,
            "nonce": nonce,
            "expected_external_sequence": expected[0],
            "expected_record_digest": expected[1],
            "expected_checkpoint_position": expected[2],
            "expected_checkpoint_digest": expected[3],
            "expected_absent": operation == "INITIALIZE",
            "certificate": certificate,
        }

    def _verify(self, receipt, request, operation):
        return verify_root_of_roots_typed_receipt(
            receipt,
            self.pin,
            expected_nonce=request["nonce"],
            expected_operation=operation,
            expected_checkpoint_kind=request["checkpoint_kind"],
            expected_witness_id=request["witness_id"],
            expected_namespace_id=request["namespace_id"],
            expected_namespace_generation=request["namespace_generation"],
            expected_archive_id=request["archive_id"],
            expected_request_id=request.get("request_id"),
            expected_request_digest=(
                root_of_roots_typed_request_digest(request)
                if operation in {"INITIALIZE", "ADVANCE_CAS"}
                else request.get("request_digest")
            ),
        )

    def _root_continuity_certificate(self):
        checkpoint = {
            "format": "cnc-root-continuity-quorum-checkpoint-v1",
            "membership_epoch": self.root_membership.membership_epoch,
            "position": 1,
            "witness_id": "root-witness-1",
            "namespace_id": "/cnc/migration/isolated/root-continuity-v1/",
            "namespace_generation": "root-generation-v1",
            "service_id": "root-service",
            "service_epoch": 1,
            "cluster_id": "root-cluster",
            "root_position": 1,
            "root_commit_id": "root-commit-1",
            "root_commit_digest": "1" * 64,
            "root_previous_digest": ZERO,
            "continuity_position": 1,
            "continuity_entry_digest": "2" * 64,
            "continuity_previous_digest": ZERO,
            "previous_checkpoint_digest": ZERO,
        }
        digest = root_continuity_checkpoint_digest(checkpoint)
        votes = []
        for member_id, key in self.root_keys.items():
            body = {
                "format": "cnc-root-continuity-quorum-vote-v1",
                "member_id": member_id,
                "membership_epoch": self.root_membership.membership_epoch,
                "checkpoint_digest": digest,
            }
            votes.append({
                **body,
                "signature_base64": base64.b64encode(
                    key.sign(_vote_input(member_id, self.root_membership.membership_epoch, digest))
                ).decode("ascii"),
            })
        from scripts.spare_parts_provider_grant_floor_witness_root_continuity_quorum import build_quorum_certificate
        return build_quorum_certificate(checkpoint, votes, self.root_membership)

    def test_archive_typed_initialize_returns_v2_record_and_signed_receipt(self):
        checkpoint = self._archive_checkpoint()
        certificate = self._archive_certificate(checkpoint, "genesis")
        request = self._request(certificate)
        receipt = self.service.initialize_typed(request)
        verified = self._verify(receipt, request, "INITIALIZE")
        self.assertEqual(verified.outcome, "COMMITTED")
        self.assertEqual(verified.record["format"], "cnc-root-of-roots-record-v2")
        self.assertEqual(verified.record["checkpoint_kind"], ARCHIVE_KIND)
        self.assertEqual(verified.record["archive_id"], "archive-1")
        self.assertEqual(verified.record["checkpoint_digest"], archive_head_checkpoint_digest(checkpoint))

    def test_archive_typed_advance_requires_typed_previous_checkpoint(self):
        first = self._archive_checkpoint()
        first_cert = self._archive_certificate(first, "advance-gen1")
        first_request = self._request(first_cert)
        first_receipt = self.service.initialize_typed(first_request)
        first_record = first_receipt["record"]
        second = self._archive_checkpoint(2, first, "2")
        second_cert = self._archive_certificate(second, "advance-gen2")
        expected = (
            first_record["external_sequence"], first_record["record_digest"],
            first_record["checkpoint_position"], first_record["checkpoint_digest"],
        )
        request = self._request(
            second_cert, operation="ADVANCE_CAS", request_id="request-2",
            nonce="2" * 64, expected=expected,
        )
        receipt = self.service.advance_typed_cas(request)
        verified = self._verify(receipt, request, "ADVANCE_CAS")
        self.assertEqual(verified.record["checkpoint_position"], 2)
        self.assertEqual(verified.record["previous_checkpoint_digest"], first_record["checkpoint_digest"])

    def test_root_continuity_kind_routes_to_existing_v1_quorum_verifier(self):
        certificate = self._root_continuity_certificate()
        request = self._request(
            certificate, kind=ROOT_KIND, archive_id=None,
            witness="root-witness-1", namespace="/cnc/migration/isolated/root-continuity-v1/",
            namespace_generation="root-generation-v1",
        )
        receipt = self.service.initialize_typed(request)
        verified = verify_root_of_roots_typed_receipt(
            receipt, self.pin, expected_nonce=request["nonce"], expected_operation="INITIALIZE",
            expected_checkpoint_kind=ROOT_KIND, expected_witness_id=request["witness_id"],
            expected_namespace_id=request["namespace_id"], expected_namespace_generation=request["namespace_generation"],
            expected_archive_id=None, expected_request_id=request["request_id"],
            expected_request_digest=root_of_roots_typed_request_digest(request),
        )
        self.assertEqual(verified.record["membership_id"], root_continuity_membership_id(self.root_membership))
        self.assertIsNone(verified.record["archive_id"])

    def test_archive_certificate_cannot_be_submitted_as_root_continuity(self):
        certificate = self._archive_certificate(self._archive_checkpoint(), "wrong-kind")
        request = self._request(certificate, kind=ROOT_KIND, archive_id=None)
        with self.assertRaises(RootOfRootsTypedIntegrityError):
            self.service.initialize_typed(request)

    def test_unknown_checkpoint_kind_is_rejected(self):
        request = self._request({}, kind="UNKNOWN_KIND")
        with self.assertRaises(RootOfRootsTypedIntegrityError):
            self.service.initialize_typed(request)

    def test_namespace_cannot_mix_checkpoint_kinds(self):
        archive_certificate = self._archive_certificate(self._archive_checkpoint(), "namespace-kind")
        request = self._request(archive_certificate)
        self.service.initialize_typed(request)
        root_certificate = self._root_continuity_certificate()
        second = self._request(
            root_certificate, operation="ADVANCE_CAS", kind=ROOT_KIND, archive_id=None,
            request_id="root-on-archive-namespace", nonce="3" * 64,
            expected=(1, self.service._history[(self.witness, self.namespace)][-1]["record_digest"],
                      1, self.service._history[(self.witness, self.namespace)][-1]["checkpoint_digest"]),
        )
        with self.assertRaises(RootOfRootsTypedConflict):
            self.service.advance_typed_cas(second)

    def test_archive_id_is_pinned_by_certificate_and_request(self):
        certificate = self._archive_certificate(self._archive_checkpoint(), "archive-id")
        request = self._request(certificate, archive_id="other-archive")
        with self.assertRaises(RootOfRootsTypedIntegrityError):
            self.service.initialize_typed(request)

    def test_v1_receipt_cannot_be_accepted_as_typed_v2(self):
        certificate = self._archive_certificate(self._archive_checkpoint(), "v1-receipt")
        request = self._request(certificate)
        receipt = self.service.initialize_typed(request)
        malformed = dict(receipt)
        malformed["format"] = "cnc-root-of-roots-receipt-v1"
        with self.assertRaises(RootOfRootsTypedIntegrityError):
            self._verify(malformed, request, "INITIALIZE")

    def test_receipt_signature_and_nonce_are_bound(self):
        certificate = self._archive_certificate(self._archive_checkpoint(), "tamper")
        request = self._request(certificate)
        receipt = self.service.initialize_typed(request)
        malformed = dict(receipt)
        malformed["outcome"] = "NOT_FOUND"
        with self.assertRaises(RootOfRootsTypedIntegrityError):
            self._verify(malformed, request, "INITIALIZE")
        with self.assertRaises(RootOfRootsTypedIntegrityError):
            verify_root_of_roots_typed_receipt(
                receipt, self.pin, expected_nonce="f" * 64, expected_operation="INITIALIZE",
                expected_checkpoint_kind=ARCHIVE_KIND, expected_witness_id=self.witness,
                expected_namespace_id=self.namespace, expected_namespace_generation=self.namespace_generation,
                expected_archive_id="archive-1", expected_request_id="request-1",
                expected_request_digest=root_of_roots_typed_request_digest(request),
            )

    def test_request_idempotency_and_conflicting_reuse(self):
        certificate = self._archive_certificate(self._archive_checkpoint(), "idempotency")
        request = self._request(certificate)
        first = self.service.initialize_typed(request)
        second = self.service.initialize_typed(request)
        self.assertEqual(first, second)
        conflicting = dict(request)
        conflicting["nonce"] = "9" * 64
        with self.assertRaises(RootOfRootsTypedConflict):
            self.service.initialize_typed(conflicting)

    def test_get_head_request_and_record_return_signed_typed_receipts(self):
        checkpoint = self._archive_checkpoint()
        certificate = self._archive_certificate(checkpoint, "reads")
        request = self._request(certificate)
        receipt = self.service.initialize_typed(request)
        head = self.service.get_typed_head(
            self.witness, self.namespace, self.namespace_generation, ARCHIVE_KIND, "archive-1", "a" * 64
        )
        self.assertEqual(head["outcome"], "HEAD")
        found = self.service.get_typed_request(
            self.witness, self.namespace, self.namespace_generation, ARCHIVE_KIND, "archive-1",
            request["request_id"], root_of_roots_typed_request_digest(request), "b" * 64,
        )
        self.assertEqual(found["outcome"], "COMMITTED")
        record = self.service.get_typed_record(
            self.witness, self.namespace, self.namespace_generation, ARCHIVE_KIND, "archive-1", 1, "c" * 64
        )
        self.assertEqual(record["outcome"], "RECORD")
        self.assertEqual(record["record"]["record_digest"], receipt["record"]["record_digest"])


    def _three_record_archive_chain_for_catch_up(self):
        checkpoints = []
        records = []
        previous = None
        for generation, digit in ((1, "1"), (2, "2"), (3, "3")):
            checkpoint = self._archive_checkpoint(generation, previous, digit)
            certificate = self._archive_certificate(checkpoint, f"catch-up-{generation}")
            operation = "INITIALIZE" if generation == 1 else "ADVANCE_CAS"
            expected = (0, ZERO, 0, ZERO) if generation == 1 else (
                records[-1]["external_sequence"], records[-1]["record_digest"],
                records[-1]["checkpoint_position"], records[-1]["checkpoint_digest"],
            )
            request = self._request(
                certificate, operation=operation, request_id=f"catch-up-request-{generation}",
                nonce=str(generation) * 64, expected=expected,
            )
            receipt = self.service.initialize_typed(request) if generation == 1 else self.service.advance_typed_cas(request)
            records.append(receipt["record"])
            checkpoints.append(checkpoint)
            previous = checkpoint
        first = records[0]
        starting = StatusProofArchiveExternalFloor(
            external_sequence=1, archive_generation=1,
            manifest_digest=checkpoints[0].manifest_digest,
            object_sha256=checkpoints[0].object_sha256,
            archive_checkpoint_digest=first["checkpoint_digest"],
            root_record_digest=first["record_digest"],
        )
        head = self.service.get_typed_head(
            self.witness, self.namespace, self.namespace_generation,
            ARCHIVE_KIND, "archive-1", "a" * 64,
        )
        receipts = [
            self.service.get_typed_record(
                self.witness, self.namespace, self.namespace_generation,
                ARCHIVE_KIND, "archive-1", sequence, nonce,
            )
            for sequence, nonce in ((2, "b" * 64), (3, "c" * 64))
        ]
        return starting, head, receipts

    def test_archive_floor_catch_up_verifies_every_intermediate_typed_record(self):
        starting, head, receipts = self._three_record_archive_chain_for_catch_up()
        caught_up = verify_archive_floor_root_typed_catch_up(
            head, receipts, self.pin, self.archive_membership, starting,
            expected_head_nonce="a" * 64, record_nonces=["b" * 64, "c" * 64],
            witness_id=self.witness, namespace_id=self.namespace,
            namespace_generation=self.namespace_generation, archive_id="archive-1",
        )
        self.assertEqual(caught_up.external_sequence, 3)
        self.assertEqual(caught_up.archive_generation, 3)
        self.assertEqual(caught_up.root_record_digest, receipts[-1]["record"]["record_digest"])


    def test_minimum_floor_entrypoint_binds_observed_intermediate_floor(self):
        minimum, head, receipts = self._three_record_archive_chain_for_catch_up()
        record = receipts[0]["record"]
        checkpoint = record["checkpoint"]
        observed = StatusProofArchiveExternalFloor(
            external_sequence=record["external_sequence"],
            archive_generation=checkpoint["generation"],
            manifest_digest=checkpoint["manifest_digest"],
            object_sha256=checkpoint["object_sha256"],
            archive_checkpoint_digest=record["checkpoint_digest"],
            root_record_digest=record["record_digest"],
        )
        caught_up = verify_archive_floor_minimum_and_catch_up(
            observed, minimum, head, receipts, self.pin, self.archive_membership,
            expected_head_nonce="a" * 64, record_nonces=["b" * 64, "c" * 64],
            witness_id=self.witness, namespace_id=self.namespace,
            namespace_generation=self.namespace_generation, archive_id="archive-1",
        )
        self.assertEqual(caught_up.external_sequence, 3)

    def test_minimum_floor_entrypoint_rejects_unrelated_observed_floor(self):
        minimum, head, receipts = self._three_record_archive_chain_for_catch_up()
        record = receipts[0]["record"]
        checkpoint = record["checkpoint"]
        fork = StatusProofArchiveExternalFloor(
            external_sequence=record["external_sequence"],
            archive_generation=checkpoint["generation"],
            manifest_digest="f" * 64,
            object_sha256=checkpoint["object_sha256"],
            archive_checkpoint_digest=record["checkpoint_digest"],
            root_record_digest=record["record_digest"],
        )
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "OBSERVED_FLOOR_NOT_BOUND_TO_VERIFIED_CHAIN"):
            verify_archive_floor_minimum_and_catch_up(
                fork, minimum, head, receipts, self.pin, self.archive_membership,
                expected_head_nonce="a" * 64, record_nonces=["b" * 64, "c" * 64],
                witness_id=self.witness, namespace_id=self.namespace,
                namespace_generation=self.namespace_generation, archive_id="archive-1",
            )

    def test_archive_floor_catch_up_rejects_missing_intermediate_record(self):
        starting, head, receipts = self._three_record_archive_chain_for_catch_up()
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "EVERY_INTERMEDIATE_RECORD"):
            verify_archive_floor_root_typed_catch_up(
                head, receipts[:1], self.pin, self.archive_membership, starting,
                expected_head_nonce="a" * 64, record_nonces=["b" * 64],
                witness_id=self.witness, namespace_id=self.namespace,
                namespace_generation=self.namespace_generation, archive_id="archive-1",
            )

    def test_archive_floor_catch_up_rejects_reordered_record_receipts(self):
        starting, head, receipts = self._three_record_archive_chain_for_catch_up()
        with self.assertRaises(StatusProofArchiveExternalFloorIntegrityError):
            verify_archive_floor_root_typed_catch_up(
                head, list(reversed(receipts)), self.pin, self.archive_membership, starting,
                expected_head_nonce="a" * 64, record_nonces=["b" * 64, "c" * 64],
                witness_id=self.witness, namespace_id=self.namespace,
                namespace_generation=self.namespace_generation, archive_id="archive-1",
            )

    def test_archive_record_requires_checkpoint_predecessor_to_match_record_chain(self):
        first = self._archive_checkpoint()
        first_request = self._request(self._archive_certificate(first, "chain-first"))
        first_record = self.service.initialize_typed(first_request)["record"]
        second = self._archive_checkpoint(2, first, "2")
        second_request = self._request(
            self._archive_certificate(second, "chain-second"),
            operation="ADVANCE_CAS", request_id="chain-second-request",
            nonce="7" * 64,
            expected=(1, first_record["record_digest"], 1, first_record["checkpoint_digest"]),
        )
        second_record = self.service.advance_typed_cas(second_request)["record"]
        malformed = dict(second_record)
        malformed["previous_checkpoint_digest"] = "f" * 64
        body = {key: malformed[key] for key in malformed if key != "record_digest"}
        import rfc8785
        malformed["record_digest"] = hashlib.sha256(
            b"cnc-root-of-roots-record-v2\\0" + rfc8785.dumps(body)
        ).hexdigest()
        from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_typed import _normalise_typed_record
        with self.assertRaisesRegex(RootOfRootsTypedIntegrityError, "RECORD_CHECKPOINT_PREDECESSOR_MISMATCH"):
            _normalise_typed_record(malformed)

    def test_non_genesis_record_requires_both_predecessor_digests(self):
        first = self._archive_checkpoint()
        first_request = self._request(self._archive_certificate(first, "pred-first"))
        first_record = self.service.initialize_typed(first_request)["record"]
        second = self._archive_checkpoint(2, first, "2")
        second_request = self._request(
            self._archive_certificate(second, "pred-second"),
            operation="ADVANCE_CAS", request_id="pred-second-request",
            nonce="8" * 64,
            expected=(1, first_record["record_digest"], 1, first_record["checkpoint_digest"]),
        )
        record = dict(self.service.advance_typed_cas(second_request)["record"])
        record["previous_record_digest"] = ZERO
        import rfc8785
        body = {key: record[key] for key in record if key != "record_digest"}
        record["record_digest"] = hashlib.sha256(
            b"cnc-root-of-roots-record-v2\\0" + rfc8785.dumps(body)
        ).hexdigest()
        from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_typed import _normalise_typed_record
        with self.assertRaisesRegex(RootOfRootsTypedIntegrityError, "RECORD_NON_GENESIS_PREDECESSOR_REQUIRED"):
            _normalise_typed_record(record)

    def test_receipt_operation_must_match_outcome(self):
        certificate = self._archive_certificate(self._archive_checkpoint(), "outcome-kind")
        request = self._request(certificate)
        receipt = self.service.initialize_typed(request)
        malformed = dict(receipt)
        malformed["outcome"] = "NOT_FOUND"
        malformed.pop("signature_base64")
        signature = self.service.signing_key.sign(
            b"cnc-root-of-roots-typed-receipt-v2\\0" + __import__("rfc8785").dumps(malformed)
        )
        malformed["signature_base64"] = base64.b64encode(signature).decode("ascii")
        with self.assertRaisesRegex(RootOfRootsTypedIntegrityError, "RECEIPT_OUTCOME_INVALID"):
            self._verify(malformed, request, "INITIALIZE")

    def test_concurrent_cas_has_one_winner(self):
        first = self._archive_checkpoint()
        first_certificate = self._archive_certificate(first, "cas-first")
        first_request = self._request(first_certificate)
        first_receipt = self.service.initialize_typed(first_request)
        current = first_receipt["record"]
        expected = (1, current["record_digest"], 1, current["checkpoint_digest"])
        candidates = [
            self._archive_checkpoint(2, first, "2"),
            self._archive_checkpoint(2, first, "3"),
        ]
        requests = [
            self._request(
                self._archive_certificate(candidate, f"cas-{index}"),
                operation="ADVANCE_CAS", request_id=f"cas-request-{index}",
                nonce=str(index + 4) * 64, expected=expected,
            )
            for index, candidate in enumerate(candidates)
        ]
        def submit(request):
            try:
                return self.service.advance_typed_cas(request)["outcome"]
            except RootOfRootsTypedConflict:
                return "CONFLICT"
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(submit, requests))
        self.assertEqual(sorted(outcomes), ["COMMITTED", "CONFLICT"])


    def test_archive_floor_catch_up_can_resume_from_verified_intermediate_floor(self):
        starting, head, receipts = self._three_record_archive_chain_for_catch_up()
        middle = receipts[0]["record"]
        checkpoint = middle["checkpoint"]
        resumed_floor = StatusProofArchiveExternalFloor(
            external_sequence=middle["external_sequence"],
            archive_generation=checkpoint["generation"],
            manifest_digest=checkpoint["manifest_digest"],
            object_sha256=checkpoint["object_sha256"],
            archive_checkpoint_digest=middle["checkpoint_digest"],
            root_record_digest=middle["record_digest"],
        )
        caught_up = verify_archive_floor_root_typed_catch_up(
            head, receipts[1:], self.pin, self.archive_membership, resumed_floor,
            expected_head_nonce="a" * 64, record_nonces=["c" * 64],
            witness_id=self.witness, namespace_id=self.namespace,
            namespace_generation=self.namespace_generation, archive_id="archive-1",
        )
        self.assertEqual(caught_up.external_sequence, 3)
        self.assertEqual(caught_up.root_record_digest, receipts[-1]["record"]["record_digest"])

    def test_archive_floor_catch_up_rejects_head_and_record_nonce_tampering(self):
        starting, head, receipts = self._three_record_archive_chain_for_catch_up()
        with self.assertRaises(StatusProofArchiveExternalFloorIntegrityError):
            verify_archive_floor_root_typed_catch_up(
                head, receipts, self.pin, self.archive_membership, starting,
                expected_head_nonce="f" * 64, record_nonces=["b" * 64, "c" * 64],
                witness_id=self.witness, namespace_id=self.namespace,
                namespace_generation=self.namespace_generation, archive_id="archive-1",
            )
        with self.assertRaises(StatusProofArchiveExternalFloorIntegrityError):
            verify_archive_floor_root_typed_catch_up(
                head, receipts, self.pin, self.archive_membership, starting,
                expected_head_nonce="a" * 64, record_nonces=["f" * 64, "c" * 64],
                witness_id=self.witness, namespace_id=self.namespace,
                namespace_generation=self.namespace_generation, archive_id="archive-1",
            )

    def test_archive_floor_catch_up_rejects_head_behind_starting_floor(self):
        starting, head, receipts = self._three_record_archive_chain_for_catch_up()
        middle = receipts[0]["record"]
        checkpoint = middle["checkpoint"]
        advanced_floor = StatusProofArchiveExternalFloor(
            external_sequence=4,
            archive_generation=4,
            manifest_digest=checkpoint["manifest_digest"],
            object_sha256=checkpoint["object_sha256"],
            archive_checkpoint_digest=middle["checkpoint_digest"],
            root_record_digest=middle["record_digest"],
        )
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "HEAD_BELOW_EXTERNAL_FLOOR"):
            verify_archive_floor_root_typed_catch_up(
                head, [], self.pin, self.archive_membership, advanced_floor,
                expected_head_nonce="a" * 64, record_nonces=[],
                witness_id=self.witness, namespace_id=self.namespace,
                namespace_generation=self.namespace_generation, archive_id="archive-1",
            )


if __name__ == "__main__":
    unittest.main()
