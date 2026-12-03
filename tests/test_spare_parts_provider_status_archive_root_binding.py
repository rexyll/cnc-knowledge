from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive import StatusProofArchiveHead
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_head import (
    SQLiteStatusProofArchiveHeadWitness,
    StatusProofArchiveHeadWitnessIntegrityError,
)
from scripts.spare_parts_provider_grant_floor_witness_status_archive_root_binding import (
    StatusArchiveRootBindingError,
    build_status_archive_root_commitment,
)

ZERO = "0" * 64


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _head(generation: int, name: str) -> StatusProofArchiveHead:
    return StatusProofArchiveHead(generation, _digest("manifest:" + name), _digest("object:" + name))


def _request(witness, operation, request_id, nonce, new_head, previous=None):
    pin = witness.trust_pin_for_test_only()
    previous = previous.to_dict() if previous else None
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
        "expected_generation": previous["generation"] if previous else 0,
        "expected_manifest_digest": previous["manifest_digest"] if previous else ZERO,
        "expected_object_sha256": previous["object_sha256"] if previous else ZERO,
        "new_head": new_head.to_dict(),
    }


class StatusArchiveRootBindingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "archive-head.sqlite"
        self.key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex("21" * 32))
        self.witness = SQLiteStatusProofArchiveHeadWitness(
            self.path,
            service_id="archive-head-witness",
            service_epoch=1,
            cluster_id="archive-head-cluster",
            key_id="archive-head-key-v1",
            trust_revision=1,
            signing_key=self.key,
            provider_id="provider-test",
            provider_account_id="account-test",
            authority_id="status-authority-test",
            lookup_contract_id="lookup-contract-test",
            archive_id="provider-status-proof-archive-v1",
        )
        self.pin = self.witness.trust_pin_for_test_only()

    def tearDown(self):
        self.temp.cleanup()

    def _publish_two_heads(self):
        first = _head(1, "first")
        self.witness.initialize(_request(
            self.witness, "INITIALIZE", "archive-init", "11" * 32, first
        ))
        second = _head(2, "second")
        self.witness.advance_cas(_request(
            self.witness, "ADVANCE_CAS", "archive-advance", "22" * 32, second, first
        ))
        return first, second

    def test_signed_genesis_audit_maps_to_deterministic_isolated_root_scope(self):
        first = _head(1, "genesis")
        self.witness.initialize(_request(
            self.witness, "INITIALIZE", "archive-genesis", "31" * 32, first
        ))
        receipt = self.witness.get_audit("32" * 32)
        binding = build_status_archive_root_commitment(
            receipt, self.pin, expected_nonce="32" * 32
        )
        self.assertEqual(binding.archive_head, first)
        self.assertIsNone(binding.previous_archive_head)
        self.assertEqual(binding.root_namespace_id.count("/"), 5)
        self.assertTrue(binding.root_namespace_id.startswith("/cnc/migration/isolated/status-archive-"))
        self.assertEqual(binding.publication_operation, "INITIALIZE")
        self.assertEqual(binding.to_root_commitment_payload()["commitment_digest"], binding.commitment_digest)

    def test_signed_audit_maps_only_latest_contiguous_generation_and_predecessor(self):
        first, second = self._publish_two_heads()
        receipt = self.witness.get_audit("33" * 32)
        binding = build_status_archive_root_commitment(
            receipt, self.pin, expected_nonce="33" * 32
        )
        self.assertEqual(binding.archive_head, second)
        self.assertEqual(binding.previous_archive_head, first)
        self.assertEqual(binding.audit_sequence, 2)
        self.assertEqual(binding.publication_operation, "ADVANCE_CAS")

    def test_different_provider_or_archive_scope_gets_a_distinct_root_namespace(self):
        self._publish_two_heads()
        receipt = self.witness.get_audit("34" * 32)
        first = build_status_archive_root_commitment(
            receipt, self.pin, expected_nonce="34" * 32
        )
        other = SQLiteStatusProofArchiveHeadWitness(
            Path(self.temp.name) / "other.sqlite",
            service_id="archive-head-witness",
            service_epoch=1,
            cluster_id="archive-head-cluster",
            key_id="archive-head-key-v1",
            trust_revision=1,
            signing_key=self.key,
            provider_id="provider-other",
            provider_account_id="account-test",
            authority_id="status-authority-test",
            lookup_contract_id="lookup-contract-test",
            archive_id="provider-status-proof-archive-v1",
        )
        other.initialize(_request(
            other, "INITIALIZE", "other-genesis", "35" * 32, _head(1, "other")
        ))
        other_receipt = other.get_audit("36" * 32)
        second = build_status_archive_root_commitment(
            other_receipt, other.trust_pin_for_test_only(), expected_nonce="36" * 32
        )
        self.assertNotEqual(first.archive_scope_digest, second.archive_scope_digest)
        self.assertNotEqual(first.root_witness_id, second.root_witness_id)
        self.assertNotEqual(first.root_namespace_id, second.root_namespace_id)

    def test_tampered_signature_wrong_nonce_and_empty_audit_fail_closed(self):
        self._publish_two_heads()
        receipt = self.witness.get_audit("41" * 32)
        tampered = dict(receipt)
        tampered["audit_events"] = list(receipt["audit_events"])
        tampered["audit_events"][-1] = dict(tampered["audit_events"][-1])
        tampered["audit_events"][-1]["event"] = dict(tampered["audit_events"][-1]["event"])
        tampered["audit_events"][-1]["event"]["new_head"]["generation"] = 99
        with self.assertRaises(StatusArchiveRootBindingError):
            build_status_archive_root_commitment(tampered, self.pin, expected_nonce="41" * 32)
        with self.assertRaises(StatusArchiveRootBindingError):
            build_status_archive_root_commitment(receipt, self.pin, expected_nonce="42" * 32)

        empty = SQLiteStatusProofArchiveHeadWitness(
            Path(self.temp.name) / "empty.sqlite",
            service_id="archive-head-witness",
            service_epoch=1,
            cluster_id="archive-head-cluster",
            key_id="archive-head-key-v1",
            trust_revision=1,
            signing_key=self.key,
            provider_id="provider-test",
            provider_account_id="account-test",
            authority_id="status-authority-test",
            lookup_contract_id="lookup-contract-test",
            archive_id="provider-status-proof-archive-v1",
        )
        with self.assertRaises(StatusArchiveRootBindingError):
            build_status_archive_root_commitment(
                empty.get_audit("43" * 32), empty.trust_pin_for_test_only(),
                expected_nonce="43" * 32,
            )


