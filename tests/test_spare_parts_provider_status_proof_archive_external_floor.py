from __future__ import annotations

import hashlib
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import RootOfRootsTrustPin
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_quorum import StatusProofArchiveHeadQuorumMembership
from scripts.spare_parts_provider_status_proof_archive_external_floor import (
    StatusProofArchiveExternalFloor,
    StatusProofArchiveExternalFloorAuthorityTrustPin,
    StatusProofArchiveExternalFloorIntegrityError,
    archive_external_floor_digest,
    compare_archive_external_floor_to_minimum,
    archive_external_floor_request_digest,
    archive_membership_digest,
    normalize_archive_external_floor,
    normalize_archive_external_floor_request,
    sign_archive_external_floor_receipt,
    verify_archive_external_floor_receipt,
)

ZERO = "0" * 64


def _key(label):
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(("archive-floor-b3a:" + label).encode()).digest())


def _public(key):
    return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


class ArchiveExternalFloorSchemaTests(unittest.TestCase):
    def setUp(self):
        self.authority_key = _key("authority")
        self.root_key = _key("root")
        self.members = {f"member-{i}": _key(f"member-{i}") for i in range(5)}
        self.membership = StatusProofArchiveHeadQuorumMembership(
            membership_id="archive-membership-b3a", membership_epoch=7,
            member_public_keys={name: _public(key) for name, key in self.members.items()},
        )
        self.root_pin = RootOfRootsTrustPin(
            service_id="root-service", service_epoch=3, cluster_id="root-cluster",
            key_id="root-key-v3", trust_revision=4, public_key=_public(self.root_key),
        )
        self.pin = StatusProofArchiveExternalFloorAuthorityTrustPin(
            authority_id="archive-floor-authority", authority_epoch=2,
            cluster_id="archive-floor-cluster", key_id="archive-floor-key-v2",
            trust_revision=5, public_key=_public(self.authority_key),
            root_of_roots_pin=self.root_pin,
            archive_membership_id=self.membership.membership_id,
            archive_membership_epoch=self.membership.membership_epoch,
            archive_membership_digest=archive_membership_digest(self.membership),
            provider_id="provider-1", provider_account_id="account-1",
            provider_authority_id="status-authority-1", lookup_contract_id="lookup-v1",
            archive_id="archive-1", witness_id="witness-1",
            namespace_id="/cnc/migration/isolated/archive-floor/",
            namespace_generation="generation-1",
        )

    def _receipt(self):
        floor = StatusProofArchiveExternalFloor(
            external_sequence=1, archive_generation=1,
            manifest_digest="1" * 64, object_sha256="2" * 64,
            archive_checkpoint_digest="3" * 64, root_record_digest="4" * 64,
        )
        previous = StatusProofArchiveExternalFloor()
        body = {
            "format": "status-proof-archive-external-floor-receipt/v1",
            "authority_id": self.pin.authority_id,
            "authority_epoch": self.pin.authority_epoch,
            "cluster_id": self.pin.cluster_id,
            "key_id": self.pin.key_id,
            "trust_revision": self.pin.trust_revision,
            "operation": "INITIALIZE_FLOOR",
            "outcome": "COMMITTED",
            "archive_id": self.pin.archive_id,
            "provider_id": self.pin.provider_id,
            "provider_account_id": self.pin.provider_account_id,
            "provider_authority_id": self.pin.provider_authority_id,
            "lookup_contract_id": self.pin.lookup_contract_id,
            "witness_id": self.pin.witness_id,
            "namespace_id": self.pin.namespace_id,
            "namespace_generation": self.pin.namespace_generation,
            "request_id": "request-1",
            "request_digest": "5" * 64,
            "nonce": "6" * 64,
            "floor": floor.to_dict(),
            "previous_floor": previous.to_dict(),
            "source_receipt_digest": "7" * 64,
            "source_record_digest": floor.root_record_digest,
        }
        return sign_archive_external_floor_receipt(body, self.authority_key)

    def test_genesis_floor_is_exactly_six_zero_fields(self):
        floor = StatusProofArchiveExternalFloor()
        self.assertEqual(floor.external_sequence, 0)
        self.assertEqual(floor.archive_generation, 0)
        self.assertEqual(archive_external_floor_digest(floor), archive_external_floor_digest(floor.to_dict()))

    def test_genesis_floor_rejects_partial_nonzero_state(self):
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "GENESIS_FLOOR_MUST_BE_ALL_ZERO"):
            StatusProofArchiveExternalFloor(manifest_digest="1" * 64)

    def test_initialized_floor_requires_all_digests_and_matching_sequence(self):
        with self.assertRaises(StatusProofArchiveExternalFloorIntegrityError):
            StatusProofArchiveExternalFloor(external_sequence=2, archive_generation=1,
                manifest_digest="1" * 64, object_sha256="2" * 64,
                archive_checkpoint_digest="3" * 64, root_record_digest="4" * 64)

    def test_old_four_field_root_floor_is_not_accepted(self):
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "FLOOR_FIELDS_INVALID"):
            normalize_archive_external_floor({
                "external_sequence": 1, "record_digest": "1" * 64,
                "checkpoint_position": 1, "checkpoint_digest": "2" * 64,
            })

    def test_membership_digest_is_pinned_to_epoch_and_member_keys(self):
        digest = archive_membership_digest(self.membership)
        self.assertEqual(digest, self.pin.archive_membership_digest)
        changed = StatusProofArchiveHeadQuorumMembership(
            membership_id=self.membership.membership_id, membership_epoch=8,
            member_public_keys={name: _public(key) for name, key in self.members.items()},
        )
        self.assertNotEqual(archive_membership_digest(changed), digest)

    def test_request_requires_exact_fields_and_typed_archive_floor(self):
        request = {
            "format": "status-proof-archive-external-floor-request/v1",
            "operation": "INITIALIZE_FLOOR",
            "authority_id": self.pin.authority_id,
            "authority_epoch": self.pin.authority_epoch,
            "archive_id": self.pin.archive_id,
            "provider_id": self.pin.provider_id,
            "provider_account_id": self.pin.provider_account_id,
            "provider_authority_id": self.pin.provider_authority_id,
            "lookup_contract_id": self.pin.lookup_contract_id,
            "witness_id": self.pin.witness_id,
            "namespace_id": self.pin.namespace_id,
            "namespace_generation": self.pin.namespace_generation,
            "request_id": "request-1",
            "nonce": "8" * 64,
            "expected_floor": StatusProofArchiveExternalFloor().to_dict(),
            "root_typed_receipt": {"opaque": "signed-source"},
        }
        normalized = normalize_archive_external_floor_request(request)
        self.assertEqual(archive_external_floor_request_digest(normalized), archive_external_floor_request_digest(request))
        request["expected_floor"] = {"external_sequence": 0, "record_digest": ZERO}
        with self.assertRaises(StatusProofArchiveExternalFloorIntegrityError):
            normalize_archive_external_floor_request(request)

    def test_floor_authority_receipt_signature_and_scope_verify(self):
        receipt = self._receipt()
        verified = verify_archive_external_floor_receipt(
            receipt, self.pin, expected_nonce="6" * 64,
            expected_operation="INITIALIZE_FLOOR", expected_request_id="request-1",
            expected_request_digest="5" * 64,
        )
        self.assertEqual(verified["floor"]["archive_generation"], 1)

    def test_floor_authority_receipt_rejects_nonce_replay(self):
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "FLOOR_RECEIPT_REQUEST_BINDING_MISMATCH"):
            verify_archive_external_floor_receipt(
                self._receipt(), self.pin, expected_nonce="9" * 64,
                expected_operation="INITIALIZE_FLOOR", expected_request_id="request-1",
                expected_request_digest="5" * 64,
            )

    def test_floor_authority_receipt_rejects_signature_tampering(self):
        receipt = self._receipt()
        receipt["floor"]["manifest_digest"] = "a" * 64
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "FLOOR_RECEIPT_SIGNATURE_INVALID"):
            verify_archive_external_floor_receipt(
                receipt, self.pin, expected_nonce="6" * 64,
                expected_operation="INITIALIZE_FLOOR", expected_request_id="request-1",
                expected_request_digest="5" * 64,
            )


    def test_out_of_band_minimum_comparison_accepts_exact_floor(self):
        floor = StatusProofArchiveExternalFloor(
            external_sequence=2, archive_generation=2,
            manifest_digest="1" * 64, object_sha256="2" * 64,
            archive_checkpoint_digest="3" * 64, root_record_digest="4" * 64,
        )
        self.assertEqual(
            compare_archive_external_floor_to_minimum(floor, floor),
            "EQUAL_TO_OUT_OF_BAND_MINIMUM",
        )

    def test_out_of_band_minimum_rejects_rollback(self):
        minimum = StatusProofArchiveExternalFloor(
            external_sequence=2, archive_generation=2,
            manifest_digest="1" * 64, object_sha256="2" * 64,
            archive_checkpoint_digest="3" * 64, root_record_digest="4" * 64,
        )
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "BELOW_OUT_OF_BAND_MINIMUM"):
            compare_archive_external_floor_to_minimum(StatusProofArchiveExternalFloor(), minimum)

    def test_out_of_band_minimum_rejects_same_sequence_fork(self):
        minimum = StatusProofArchiveExternalFloor(
            external_sequence=2, archive_generation=2,
            manifest_digest="1" * 64, object_sha256="2" * 64,
            archive_checkpoint_digest="3" * 64, root_record_digest="4" * 64,
        )
        fork = StatusProofArchiveExternalFloor(
            external_sequence=2, archive_generation=2,
            manifest_digest="a" * 64, object_sha256="2" * 64,
            archive_checkpoint_digest="3" * 64, root_record_digest="4" * 64,
        )
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "FORK_AT_OUT_OF_BAND_MINIMUM"):
            compare_archive_external_floor_to_minimum(fork, minimum)

    def test_out_of_band_minimum_ahead_floor_requires_sequential_verification(self):
        minimum = StatusProofArchiveExternalFloor(
            external_sequence=1, archive_generation=1,
            manifest_digest="1" * 64, object_sha256="2" * 64,
            archive_checkpoint_digest="3" * 64, root_record_digest="4" * 64,
        )
        observed = StatusProofArchiveExternalFloor(
            external_sequence=3, archive_generation=3,
            manifest_digest="5" * 64, object_sha256="6" * 64,
            archive_checkpoint_digest="7" * 64, root_record_digest="8" * 64,
        )
        self.assertEqual(
            compare_archive_external_floor_to_minimum(observed, minimum),
            "ABOVE_MINIMUM_REQUIRES_SEQUENTIAL_CHAIN_VERIFICATION",
        )


if __name__ == "__main__":
    unittest.main()
