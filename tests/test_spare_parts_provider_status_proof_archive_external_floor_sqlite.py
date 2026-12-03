from __future__ import annotations

import hashlib
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import MappingProxyType
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import RootOfRootsTrustPin
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_quorum import StatusProofArchiveHeadQuorumMembership
from scripts.spare_parts_provider_status_proof_archive_external_floor import (
    StatusProofArchiveExternalFloor,
    StatusProofArchiveExternalFloorAuthorityTrustPin,
    StatusProofArchiveExternalFloorConflict,
    StatusProofArchiveExternalFloorIntegrityError,
    VerifiedArchiveFloorSource,
    _RECEIPT_DOMAIN,
    _domain_digest,
    archive_membership_digest,
)
from scripts.spare_parts_provider_status_proof_archive_external_floor_sqlite import (
    SQLiteStatusProofArchiveExternalFloorAuthority,
)

ZERO = "0" * 64


def _key(label: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(("archive-floor-sqlite-b3b:" + label).encode()).digest())


def _public(key: Ed25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


class SQLiteArchiveExternalFloorAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.authority_key = _key("authority")
        self.root_key = _key("root")
        self.member_keys = {f"member-{i}": _key(f"member-{i}") for i in range(5)}
        self.membership = StatusProofArchiveHeadQuorumMembership(
            membership_id="archive-membership-sqlite-b3b", membership_epoch=11,
            member_public_keys={name: _public(key) for name, key in self.member_keys.items()},
        )
        self.root_pin = RootOfRootsTrustPin(
            service_id="root-service-sqlite-b3b", service_epoch=5,
            cluster_id="root-cluster-sqlite-b3b", key_id="root-key-sqlite-b3b",
            trust_revision=6, public_key=_public(self.root_key),
        )
        self.pin = self._make_pin()
        self.database = self.directory / "archive-floor.sqlite3"
        self._open()

    def _make_pin(self, *, authority_epoch=3):
        return StatusProofArchiveExternalFloorAuthorityTrustPin(
            authority_id="archive-floor-authority-sqlite-b3b",
            authority_epoch=authority_epoch, cluster_id="archive-floor-cluster-sqlite-b3b",
            key_id="archive-floor-key-sqlite-b3b", trust_revision=7,
            public_key=_public(self.authority_key), root_of_roots_pin=self.root_pin,
            archive_membership_id=self.membership.membership_id,
            archive_membership_epoch=self.membership.membership_epoch,
            archive_membership_digest=archive_membership_digest(self.membership),
            provider_id="provider-sqlite-b3b", provider_account_id="account-sqlite-b3b",
            provider_authority_id="provider-authority-sqlite-b3b",
            lookup_contract_id="lookup-contract-sqlite-b3b", archive_id="archive-sqlite-b3b",
            witness_id="witness-sqlite-b3b",
            namespace_id="/cnc/migration/isolated/archive-floor-sqlite-b3b/",
            namespace_generation="namespace-generation-b3b",
        )

    def _open(self, pin=None):
        self.service = SQLiteStatusProofArchiveExternalFloorAuthority(
            self.database, pin=pin or self.pin, membership=self.membership,
            signing_key=self.authority_key,
        )

    def tearDown(self):
        self.temp.cleanup()

    def _source(self, receipt_value, pin, membership, *, operation, expected_nonce, previous_floor):
        seq = previous_floor.external_sequence + 1
        floor = StatusProofArchiveExternalFloor(
            external_sequence=seq, archive_generation=seq,
            manifest_digest=f"{seq:064x}", object_sha256=f"{seq + 10:064x}",
            archive_checkpoint_digest=f"{seq + 20:064x}", root_record_digest=f"{seq + 30:064x}",
        )
        source_digest = _domain_digest(_RECEIPT_DOMAIN, dict(receipt_value))
        record = {"record_digest": floor.root_record_digest, "external_sequence": seq}
        return VerifiedArchiveFloorSource(
            operation=operation, source_receipt_digest=source_digest,
            source_record_digest=floor.root_record_digest, previous_floor=previous_floor,
            floor=floor, record=MappingProxyType(record),
        )

    def _request(self, operation, request_id, previous_floor=None, nonce_char="a"):
        previous_floor = previous_floor or StatusProofArchiveExternalFloor()
        return {
            "format": "status-proof-archive-external-floor-request/v1",
            "operation": operation,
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
            "request_id": request_id,
            "nonce": nonce_char * 64,
            "expected_floor": previous_floor.to_dict(),
            "root_typed_receipt": {"synthetic_source_receipt": request_id},
        }

    def _call(self, request):
        with patch(
            "scripts.spare_parts_provider_status_proof_archive_external_floor_sqlite.verify_archive_floor_source_receipt",
            side_effect=self._source,
        ):
            if request["operation"] == "INITIALIZE_FLOOR":
                return self.service.initialize_floor(request)
            return self.service.advance_floor_cas(request)

    def test_initialize_is_expected_absent_and_persists_six_field_floor(self):
        request = self._request("INITIALIZE_FLOOR", "initialize-1")
        receipt = self._call(request)
        self.assertEqual(receipt["outcome"], "COMMITTED")
        self.assertEqual(receipt["floor"]["external_sequence"], 1)
        self.assertEqual(receipt["floor"]["archive_generation"], 1)
        self.assertEqual(receipt["previous_floor"], StatusProofArchiveExternalFloor().to_dict())
        with sqlite3.connect(self.database) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM archive_floor_records").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM archive_floor_journal").fetchone()[0], 1)

    def test_exact_request_replay_returns_byte_equivalent_receipt_without_new_record(self):
        request = self._request("INITIALIZE_FLOOR", "initialize-replay")
        first = self._call(request)
        second = self._call(request)
        self.assertEqual(first, second)
        with sqlite3.connect(self.database) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM archive_floor_records").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM archive_floor_journal").fetchone()[0], 1)

    def test_request_id_reuse_with_changed_nonce_is_rejected(self):
        request = self._request("INITIALIZE_FLOOR", "initialize-conflict")
        self._call(request)
        changed = dict(request, nonce="b" * 64)
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorConflict, "IDEMPOTENCY_KEY_REUSE"):
            self._call(changed)

    def test_stale_expected_floor_cannot_advance_or_create_partial_rows(self):
        self._call(self._request("INITIALIZE_FLOOR", "initialize-stale"))
        stale = self._request("ADVANCE_FLOOR_CAS", "advance-stale", nonce_char="c")
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorConflict, "ARCHIVE_EXTERNAL_FLOOR_CAS_CONFLICT"):
            self._call(stale)
        with sqlite3.connect(self.database) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM archive_floor_records").fetchone()[0], 1)

    def test_advance_requires_current_floor_and_increments_sequence(self):
        first = self._call(self._request("INITIALIZE_FLOOR", "initialize-advance"))
        previous = StatusProofArchiveExternalFloor(
            external_sequence=1, archive_generation=1,
            manifest_digest=first["floor"]["manifest_digest"],
            object_sha256=first["floor"]["object_sha256"],
            archive_checkpoint_digest=first["floor"]["archive_checkpoint_digest"],
            root_record_digest=first["floor"]["root_record_digest"],
        )
        second = self._call(self._request("ADVANCE_FLOOR_CAS", "advance-2", previous, "d"))
        self.assertEqual(second["floor"]["external_sequence"], 2)
        self.assertEqual(second["floor"]["archive_generation"], 2)
        self.assertEqual(second["previous_floor"], previous.to_dict())

    def test_restart_revalidates_configuration_records_receipts_and_journal(self):
        receipt = self._call(self._request("INITIALIZE_FLOOR", "restart-1"))
        self.service = None
        with patch(
            "scripts.spare_parts_provider_status_proof_archive_external_floor_sqlite.verify_archive_floor_source_receipt",
            side_effect=self._source,
        ):
            self._open()
        replay = self._call(self._request("INITIALIZE_FLOOR", "restart-1"))
        self.assertEqual(replay, receipt)

    def test_authority_or_membership_pin_change_fails_closed_on_restart(self):
        self._call(self._request("INITIALIZE_FLOOR", "pin-change"))
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "TRUST_OR_MEMBERSHIP_PIN_MISMATCH"):
            self._open(self._make_pin(authority_epoch=4))

    def test_append_only_record_trigger_rejects_update_and_delete(self):
        self._call(self._request("INITIALIZE_FLOOR", "append-only"))
        with sqlite3.connect(self.database) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE archive_floor_records SET floor_digest=? WHERE external_sequence=1", ("f" * 64,))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM archive_floor_journal WHERE journal_sequence=1")

    def test_restart_detects_record_tampering_even_if_trigger_is_removed(self):
        self._call(self._request("INITIALIZE_FLOOR", "tamper-record"))
        with sqlite3.connect(self.database) as db:
            db.execute("DROP TRIGGER archive_floor_records_no_update")
            db.execute("UPDATE archive_floor_records SET floor_digest=? WHERE external_sequence=1", ("f" * 64,))
        self.service = None
        with patch(
            "scripts.spare_parts_provider_status_proof_archive_external_floor_sqlite.verify_archive_floor_source_receipt",
            side_effect=self._source,
        ):
            with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "RECORD_CHAIN_INVALID"):
                self._open()

    def test_concurrent_expected_absent_initializers_have_single_cas_winner(self):
        requests = [
            self._request("INITIALIZE_FLOOR", "race-a", nonce_char="e"),
            self._request("INITIALIZE_FLOOR", "race-b", nonce_char="f"),
        ]
        def submit(request):
            try:
                return self.service.initialize_floor(request)["outcome"]
            except StatusProofArchiveExternalFloorConflict:
                return "CONFLICT"
        with patch(
            "scripts.spare_parts_provider_status_proof_archive_external_floor_sqlite.verify_archive_floor_source_receipt",
            side_effect=self._source,
        ):
            with ThreadPoolExecutor(max_workers=2) as pool:
                outcomes = list(pool.map(submit, requests))
        self.assertEqual(sorted(outcomes), ["COMMITTED", "CONFLICT"])
        with sqlite3.connect(self.database) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM archive_floor_records").fetchone()[0], 1)

    def test_authority_signing_key_must_match_out_of_band_pin(self):
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "AUTHORITY_SIGNING_KEY_DOES_NOT_MATCH_TRUST_PIN"):
            SQLiteStatusProofArchiveExternalFloorAuthority(
                self.directory / "wrong-key.sqlite3", pin=self.pin, membership=self.membership,
                signing_key=_key("wrong-authority"),
            )

    def test_membership_digest_mismatch_is_rejected_before_database_use(self):
        changed = StatusProofArchiveHeadQuorumMembership(
            membership_id=self.membership.membership_id,
            membership_epoch=self.membership.membership_epoch + 1,
            member_public_keys=self.membership.member_public_keys,
        )
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "ARCHIVE_MEMBERSHIP_TRUST_PIN_MISMATCH"):
            SQLiteStatusProofArchiveExternalFloorAuthority(
                self.directory / "wrong-membership.sqlite3", pin=self.pin, membership=changed,
                signing_key=self.authority_key,
            )

    def test_in_memory_database_is_not_accepted_as_durable_reference(self):
        with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "PERSISTENT_DATABASE_REQUIRED"):
            SQLiteStatusProofArchiveExternalFloorAuthority(
                ":memory:", pin=self.pin, membership=self.membership, signing_key=self.authority_key,
            )

    def test_failed_source_verification_leaves_no_mutation(self):
        request = self._request("INITIALIZE_FLOOR", "source-rejected")
        with patch(
            "scripts.spare_parts_provider_status_proof_archive_external_floor_sqlite.verify_archive_floor_source_receipt",
            side_effect=StatusProofArchiveExternalFloorIntegrityError("SOURCE_REJECTED"),
        ):
            with self.assertRaisesRegex(StatusProofArchiveExternalFloorIntegrityError, "SOURCE_REJECTED"):
                self.service.initialize_floor(request)
        with sqlite3.connect(self.database) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM archive_floor_records").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM archive_floor_requests").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
