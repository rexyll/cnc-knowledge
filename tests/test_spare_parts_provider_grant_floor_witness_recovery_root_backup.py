from __future__ import annotations

import base64
import hashlib
import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

import rfc8785
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness import (
    TrustedUtcSourceSequenceCheckpoint,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness_service import (
    SQLiteTrustedUtcSourceSequenceCheckpointWitness,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root import (
    SQLiteWitnessRecoveryRoot,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_backup import (
    RecoveryRootBackupError,
    create_recovery_root_backup,
    verify_recovery_root_backup,
)
import scripts.spare_parts_provider_grant_floor_witness_recovery_root_backup as backup_module

ROOT_ID = "round141-recovery-root"
ROOT_KEY_ID = "round141-recovery-root-key"
WITNESS_ID = "round141-witness"
WITNESS_KEY_ID = "round141-witness-key"
NAMESPACE = "cnc-cell-round141.synthetic"
ZERO = "0" * 64


def _key(seed: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(
        hashlib.sha256(seed.encode("utf-8")).digest()
    )


def _checkpoint() -> TrustedUtcSourceSequenceCheckpoint:
    return TrustedUtcSourceSequenceCheckpoint(
        witness_id=WITNESS_ID,
        namespace_id=NAMESPACE,
        issuer_id="round141-issuer",
        issuer_epoch=1,
        issuer_cluster_id="round141-issuer-cluster",
        issuer_key_id="round141-issuer-key",
        issuer_trust_revision=1,
        issuer_public_key_sha256=hashlib.sha256(b"round141-issuer-public").hexdigest(),
        source_id="round141-source",
        source_authority_id="round141-source-authority",
        source_authority_epoch=1,
        source_cluster_id="round141-source-cluster",
        source_key_id="round141-source-key",
        source_trust_revision=1,
        source_public_key_sha256=hashlib.sha256(b"round141-source-public").hexdigest(),
        source_pin_sha256=hashlib.sha256(b"round141-source-pin").hexdigest(),
        issuer_sequence=0,
        issuer_event_digest=ZERO,
        issuer_previous_event_digest=ZERO,
        source_sequence=0,
        source_attestation_digest=ZERO,
        source_previous_attestation_digest=ZERO,
    )


class RecoveryRootBackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ch17-round141-root-backup-")
        self.directory = Path(self.temp.name)
        self.root_database = self.directory / "recovery-root.sqlite3"
        self.witness_database = self.directory / "witness.sqlite3"
        self.root_key = _key("round141 online root signer")
        self.otr_key = _key("round141 independent offline OTR signer")
        self.root = SQLiteWitnessRecoveryRoot(
            self.root_database,
            root_id=ROOT_ID,
            signing_key_id=ROOT_KEY_ID,
            signing_key=self.root_key,
        )
        self.witness = SQLiteTrustedUtcSourceSequenceCheckpointWitness(
            self.witness_database,
            witness_id=WITNESS_ID,
            attestation_key_id=WITNESS_KEY_ID,
            attestation_signing_key=_key("round141 witness signer"),
        )
        self.root.bootstrap(WITNESS_ID, NAMESPACE)
        record = self.witness.initialize(
            _checkpoint(), request_id="round141-witness-bootstrap"
        )
        initial = self.root.read(WITNESS_ID, NAMESPACE)
        self.root.advance(
            record,
            expected_root_sequence=initial.root_sequence,
            expected_root_record_digest=initial.root_record_digest,
            request_id="round141-root-anchor-bootstrap",
        )
        self.otr_public_key = self.otr_key.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )

    def tearDown(self):
        self.temp.cleanup()

    def _heads(self):
        head = self.root.read(WITNESS_ID, NAMESPACE)
        return [{
            "witness_id": head.witness_id,
            "namespace_id": head.namespace_id,
            "root_sequence": head.root_sequence,
            "root_record_digest": head.root_record_digest,
            "witness_sequence": head.witness_sequence,
            "witness_record_digest": head.witness_record_digest,
        }]

    def _create(self, name="backup-a"):
        destination = self.directory / name
        envelope = create_recovery_root_backup(
            self.root_database,
            destination,
            root_id=ROOT_ID,
            root_signing_key_id=ROOT_KEY_ID,
            root_public_key_sha256=self.root.public_key_sha256,
            otr_key_id="round141-offline-otr-key",
            otr_signing_key=self.otr_key,
            backup_id=name,
            previous_manifest_digest=ZERO,
            created_at_utc_claim="2026-12-03T11:40:00+08:00",
            encryption_key_id="external-key-reference-not-proof",
        )
        return destination, envelope

    def _verify(self, directory, envelope, **overrides):
        args = {
            "expected_root_id": ROOT_ID,
            "expected_root_signing_key_id": ROOT_KEY_ID,
            "expected_root_public_key_sha256": self.root.public_key_sha256,
            "expected_otr_key_id": "round141-offline-otr-key",
            "expected_otr_public_key": self.otr_public_key,
            "expected_manifest_digest": envelope["manifest_digest"],
            "expected_previous_manifest_digest": ZERO,
            "expected_namespace_heads": self._heads(),
        }
        args.update(overrides)
        return verify_recovery_root_backup(directory, **args)

    def _rewrite_signed_manifest(self, directory, envelope, body):
        digest = hashlib.sha256(
            backup_module._MANIFEST_DOMAIN + rfc8785.dumps(body)
        ).hexdigest()
        signature = self.otr_key.sign(
            backup_module._OTR_SIGNATURE_DOMAIN + bytes.fromhex(digest)
        )
        rewritten = {
            "body": body,
            "manifest_digest": digest,
            "signature_base64": base64.b64encode(signature).decode("ascii"),
        }
        (directory / "manifest.json").write_bytes(rfc8785.dumps(rewritten))
        return rewritten

    def test_valid_signed_snapshot_verifies_without_restore(self):
        directory, envelope = self._create()
        report = self._verify(directory, envelope)
        self.assertEqual(report.backup_id, "backup-a")
        self.assertEqual(report.root_id, ROOT_ID)
        self.assertEqual(report.namespace_heads[0].witness_sequence, 1)
        self.assertTrue(report.read_only)
        self.assertFalse(report.restore_performed)
        self.assertFalse(report.encryption_verified)
        self.assertFalse(report.worm_verified)

    def test_snapshot_is_a_sqlite_online_backup_with_exact_namespace_heads(self):
        directory, envelope = self._create()
        body = envelope["body"]
        self.assertEqual(body["snapshot_consistency"], "SQLITE_ONLINE_BACKUP_API")
        self.assertEqual(body["namespace_heads"], self._heads())
        self.assertEqual(body["encryption_status"], "NOT_ENCRYPTED_BY_THIS_REFERENCE_TOOL")
        self.assertEqual(body["worm_status"], "NOT_PROVEN_BY_THIS_REFERENCE_TOOL")
        self.assertTrue((directory / "root.sqlite3").is_file())

    def test_wrong_otr_public_key_is_rejected(self):
        directory, envelope = self._create()
        wrong_key = _key("wrong OTR key").public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        with self.assertRaisesRegex(RecoveryRootBackupError, "FINGERPRINT_MISMATCH"):
            self._verify(directory, envelope, expected_otr_public_key=wrong_key)

    def test_wrong_otr_key_id_is_rejected(self):
        directory, envelope = self._create()
        with self.assertRaisesRegex(RecoveryRootBackupError, "IDENTITY_PIN_MISMATCH"):
            self._verify(directory, envelope, expected_otr_key_id="other-otr-key")

    def test_manifest_digest_must_match_out_of_band_otr_checkpoint(self):
        directory, envelope = self._create()
        with self.assertRaisesRegex(RecoveryRootBackupError, "APPROVED_MANIFEST_DIGEST"):
            self._verify(directory, envelope, expected_manifest_digest="f" * 64)

    def test_manifest_predecessor_must_match_out_of_band_chain_head(self):
        directory, envelope = self._create()
        with self.assertRaisesRegex(RecoveryRootBackupError, "PREDECESSOR_MISMATCH"):
            self._verify(
                directory, envelope,
                expected_previous_manifest_digest="1" * 64,
            )

    def test_manifest_signature_tampering_is_rejected(self):
        directory, envelope = self._create()
        raw = json.loads((directory / "manifest.json").read_text("utf-8"))
        signature = raw["signature_base64"]
        raw["signature_base64"] = ("A" if signature[0] != "A" else "B") + signature[1:]
        (directory / "manifest.json").write_bytes(rfc8785.dumps(raw))
        with self.assertRaises(RecoveryRootBackupError):
            self._verify(directory, envelope)

    def test_noncanonical_manifest_is_rejected(self):
        directory, envelope = self._create()
        raw = (directory / "manifest.json").read_bytes()
        (directory / "manifest.json").write_bytes(raw + b"\n")
        with self.assertRaisesRegex(RecoveryRootBackupError, "NOT_CANONICAL"):
            self._verify(directory, envelope)

    def test_snapshot_byte_tampering_is_rejected(self):
        directory, envelope = self._create()
        with (directory / "root.sqlite3").open("ab") as stream:
            stream.write(b"tamper")
        with self.assertRaisesRegex(RecoveryRootBackupError, "SIZE_OR_DIGEST_MISMATCH"):
            self._verify(directory, envelope)

    def test_snapshot_head_tampering_is_detected_even_with_resigned_manifest(self):
        directory, envelope = self._create()
        snapshot = directory / "root.sqlite3"
        connection = sqlite3.connect(snapshot)
        connection.execute(
            "UPDATE root_heads SET witness_sequence=99 WHERE witness_id=? AND namespace_id=?",
            (WITNESS_ID, NAMESPACE),
        )
        connection.commit()
        connection.close()
        body = dict(envelope["body"])
        body["snapshot_bytes"] = snapshot.stat().st_size
        body["snapshot_sha256"] = hashlib.sha256(snapshot.read_bytes()).hexdigest()
        resigned = self._rewrite_signed_manifest(directory, envelope, body)
        with self.assertRaisesRegex(RecoveryRootBackupError, "HEAD_DOES_NOT_MATCH"):
            self._verify(directory, resigned, expected_manifest_digest=resigned["manifest_digest"])

    def test_snapshot_namespace_metadata_must_match_signed_chain(self):
        directory, envelope = self._create()
        body = dict(envelope["body"])
        body["namespace_heads"] = [{
            **body["namespace_heads"][0],
            "witness_sequence": 0,
        }]
        resigned = self._rewrite_signed_manifest(directory, envelope, body)
        with self.assertRaisesRegex(RecoveryRootBackupError, "MANIFEST_NAMESPACE_HEADS"):
            self._verify(directory, resigned, expected_manifest_digest=resigned["manifest_digest"])

    def test_otr_namespace_high_water_is_required_to_match_exactly(self):
        directory, envelope = self._create()
        stale = [{
            **self._heads()[0],
            "root_sequence": 0,
            "root_record_digest": ZERO,
            "witness_sequence": 0,
            "witness_record_digest": ZERO,
        }]
        with self.assertRaisesRegex(RecoveryRootBackupError, "OTR_NAMESPACE_HIGH_WATERS"):
            self._verify(directory, envelope, expected_namespace_heads=stale)

    def test_root_signer_identity_and_fingerprint_are_pinned_out_of_band(self):
        directory, envelope = self._create()
        with self.assertRaisesRegex(RecoveryRootBackupError, "IDENTITY_PIN_MISMATCH"):
            self._verify(directory, envelope, expected_root_signing_key_id="rotated-root-key")
        with self.assertRaisesRegex(RecoveryRootBackupError, "IDENTITY_PIN_MISMATCH"):
            self._verify(directory, envelope, expected_root_public_key_sha256="a" * 64)

    def test_package_rejects_unexpected_extra_files(self):
        directory, envelope = self._create()
        (directory / "untracked.txt").write_text("untracked", encoding="utf-8")
        with self.assertRaisesRegex(RecoveryRootBackupError, "FILE_SET_INVALID"):
            self._verify(directory, envelope)

    def test_destination_is_never_overwritten(self):
        directory, envelope = self._create()
        before = (directory / "manifest.json").read_bytes()
        with self.assertRaisesRegex(RecoveryRootBackupError, "DESTINATION_ALREADY_EXISTS"):
            create_recovery_root_backup(
                self.root_database,
                directory,
                root_id=ROOT_ID,
                root_signing_key_id=ROOT_KEY_ID,
                root_public_key_sha256=self.root.public_key_sha256,
                otr_key_id="round141-offline-otr-key",
                otr_signing_key=self.otr_key,
                backup_id="backup-reuse",
            )
        self.assertEqual((directory / "manifest.json").read_bytes(), before)

    def test_source_root_head_is_unchanged_by_backup_and_verification(self):
        before = self._heads()
        directory, envelope = self._create()
        self._verify(directory, envelope)
        self.assertEqual(self._heads(), before)

    def test_wrong_source_root_pin_blocks_backup_creation(self):
        destination = self.directory / "wrong-pin"
        with self.assertRaisesRegex(RecoveryRootBackupError, "IDENTITY_OR_KEY_PIN_MISMATCH"):
            create_recovery_root_backup(
                self.root_database,
                destination,
                root_id=ROOT_ID,
                root_signing_key_id=ROOT_KEY_ID,
                root_public_key_sha256="a" * 64,
                otr_key_id="round141-offline-otr-key",
                otr_signing_key=self.otr_key,
                backup_id="wrong-pin",
            )
        self.assertFalse(destination.exists())

    def test_otr_signer_must_be_independent_from_online_root_signer(self):
        with self.assertRaisesRegex(RecoveryRootBackupError, "OTR_SIGNER_MUST_BE_INDEPENDENT"):
            create_recovery_root_backup(
                self.root_database,
                self.directory / "shared-key",
                root_id=ROOT_ID,
                root_signing_key_id=ROOT_KEY_ID,
                root_public_key_sha256=self.root.public_key_sha256,
                otr_key_id="misconfigured-same-key",
                otr_signing_key=self.root_key,
                backup_id="shared-key",
            )
        self.assertFalse((self.directory / "shared-key").exists())

    def test_backup_requires_explicit_otr_signing_key(self):
        with self.assertRaisesRegex(RecoveryRootBackupError, "OTR_ED25519_SIGNER_REQUIRED"):
            create_recovery_root_backup(
                self.root_database,
                self.directory / "no-otr",
                root_id=ROOT_ID,
                root_signing_key_id=ROOT_KEY_ID,
                root_public_key_sha256=self.root.public_key_sha256,
                otr_key_id="round141-offline-otr-key",
                otr_signing_key=b"not-a-key",
                backup_id="no-otr",
            )

    def test_verifier_requires_complete_external_namespace_floor(self):
        directory, envelope = self._create()
        with self.assertRaisesRegex(RecoveryRootBackupError, "OTR_NAMESPACE_HIGH_WATERS"):
            self._verify(directory, envelope, expected_namespace_heads=[])

    def test_recovery_root_backup_is_not_an_implicit_trust_source(self):
        directory, envelope = self._create()
        with self.assertRaises(TypeError):
            verify_recovery_root_backup(directory)


if __name__ == "__main__":
    unittest.main()
