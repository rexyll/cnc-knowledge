from __future__ import annotations

import base64
import hashlib
import os
import shutil
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import rfc8785
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness import (
    InMemoryTrustedUtcSourceSequenceCheckpointWitness,
    TrustedUtcSourceSequenceCheckpoint,
    TrustedUtcSourceSequenceWitnessBootstrapRequired,
    TrustedUtcSourceSequenceWitnessConflict,
    TrustedUtcSourceSequenceWitnessIntegrityError,
    TrustedUtcSourceSequenceWitnessRecord,
    TrustedUtcSourceSequenceWitnessRollbackDetected,
    TrustedUtcSourceSequenceWitnessUnavailable,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness_service import (
    SQLiteTrustedUtcSourceSequenceCheckpointWitness,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root import (
    RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness,
    SQLiteWitnessRecoveryRoot,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_signer import (
    AttestationAuthorityPin,
    Ed25519SigningKeyAttestationVerifier,
    HsmKmsProviderUnavailable,
    NonExportableEd25519HsmKmsSigningAdapter,
    ProviderKeyMetadata,
    ProviderSignature,
    SigningKeyPin,
    signing_key_attestation_signing_bytes,
)

WITNESS_ID = "round140-witness"
WITNESS_KEY_ID = "round140-witness-key"
ROOT_ID = "round140-recovery-root"
ROOT_KEY_ID = "round140-recovery-root-key"
NAMESPACE = "cnc-cell-round140.synthetic"
ZERO = "0" * 64


def _key(seed: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(
        hashlib.sha256(seed.encode("utf-8")).digest()
    )


def _checkpoint(
    issuer_sequence: int = 0,
    source_sequence: int = 0,
    *,
    issuer_event_digest: str = ZERO,
    issuer_previous_event_digest: str = ZERO,
    source_attestation_digest: str = ZERO,
    source_previous_attestation_digest: str = ZERO,
) -> TrustedUtcSourceSequenceCheckpoint:
    return TrustedUtcSourceSequenceCheckpoint(
        witness_id=WITNESS_ID,
        namespace_id=NAMESPACE,
        issuer_id="round140-issuer",
        issuer_epoch=1,
        issuer_cluster_id="round140-issuer-cluster",
        issuer_key_id="round140-issuer-key",
        issuer_trust_revision=1,
        issuer_public_key_sha256=hashlib.sha256(b"round140-issuer-public").hexdigest(),
        source_id="round140-source",
        source_authority_id="round140-source-authority",
        source_authority_epoch=1,
        source_cluster_id="round140-source-cluster",
        source_key_id="round140-source-key",
        source_trust_revision=1,
        source_public_key_sha256=hashlib.sha256(b"round140-source-public").hexdigest(),
        source_pin_sha256=hashlib.sha256(b"round140-source-pin").hexdigest(),
        issuer_sequence=issuer_sequence,
        issuer_event_digest=issuer_event_digest,
        issuer_previous_event_digest=issuer_previous_event_digest,
        source_sequence=source_sequence,
        source_attestation_digest=source_attestation_digest,
        source_previous_attestation_digest=source_previous_attestation_digest,
    )


def _successor(previous: TrustedUtcSourceSequenceCheckpoint, marker: str):
    issuer_digest = hashlib.sha256(f"issuer:{marker}".encode()).hexdigest()
    source_digest = hashlib.sha256(f"source:{marker}".encode()).hexdigest()
    return _checkpoint(
        previous.issuer_sequence + 1,
        previous.source_sequence + 2,
        issuer_event_digest=issuer_digest,
        issuer_previous_event_digest=previous.issuer_event_digest,
        source_attestation_digest=source_digest,
        source_previous_attestation_digest=previous.source_attestation_digest,
    )


class _SyntheticRootHsmProvider:
    """Software Fake used only to test the online Root signer integration."""

    def __init__(self, private_key, metadata):
        self.private_key = private_key
        self.metadata = metadata
        self.metadata_calls = 0
        self.sign_calls = 0
        self.sign_error = None
        self.last_operation_id = None

    def get_key_metadata(self, key_ref):
        self.metadata_calls += 1
        return self.metadata

    def sign(self, key_ref, message, *, operation_id):
        self.sign_calls += 1
        self.last_operation_id = operation_id
        if self.sign_error is not None:
            raise self.sign_error
        return ProviderSignature(
            provider_id=self.metadata.provider_id,
            provider_account_id=self.metadata.provider_account_id,
            key_id=self.metadata.key_id,
            key_version=self.metadata.key_version,
            algorithm=self.metadata.algorithm,
            key_epoch=self.metadata.key_epoch,
            operation_id=operation_id,
            signature=self.private_key.sign(message),
        )


def _root_hsm_adapter():
    signing_private = _key("round144 synthetic online root HSM key")
    authority_private = _key("round144 synthetic attestation authority")
    raw_public = signing_private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    authority_public = authority_private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    pin = SigningKeyPin(
        provider_id="round144-synthetic-provider",
        provider_account_id="round144-synthetic-account",
        key_id="round144-online-root-key",
        key_version="versions/1",
        algorithm="Ed25519",
        public_key=raw_public,
        key_epoch=1,
        protection_class="KMS",
        attestation_authority_id="round144-attestation-authority",
    )
    authority_pin = AttestationAuthorityPin(
        authority_id="round144-attestation-authority",
        public_key=authority_public,
    )
    body = {
        "format": "cnc-hsm-kms-ed25519-key-attestation-v1",
        "attestation_id": "round144-attestation-1",
        "authority_id": pin.attestation_authority_id,
        "provider_id": pin.provider_id,
        "provider_account_id": pin.provider_account_id,
        "key_id": pin.key_id,
        "key_version": pin.key_version,
        "algorithm": pin.algorithm,
        "public_key_sha256": pin.public_key_sha256,
        "key_epoch": pin.key_epoch,
        "protection_class": pin.protection_class,
        "private_key_exportable": False,
        "key_usage": ["SIGN"],
        "issued_at_utc": "2026-12-03T04:55:00Z",
        "not_before_utc": "2026-12-03T04:55:00Z",
        "expires_at_utc": "2026-12-03T05:30:00Z",
    }
    envelope = {
        "body": body,
        "signature_base64": base64.b64encode(
            authority_private.sign(signing_key_attestation_signing_bytes(body))
        ).decode("ascii"),
    }
    metadata = ProviderKeyMetadata(
        provider_id=pin.provider_id,
        provider_account_id=pin.provider_account_id,
        key_id=pin.key_id,
        key_version=pin.key_version,
        algorithm=pin.algorithm,
        public_key=pin.public_key,
        key_epoch=pin.key_epoch,
        protection_class=pin.protection_class,
        attestation_envelope=envelope,
    )
    provider = _SyntheticRootHsmProvider(signing_private, metadata)
    signer = NonExportableEd25519HsmKmsSigningAdapter(
        provider=provider,
        key_ref="kms://round144/root/signing-key/1",
        key_pin=pin,
        attestation_authority_pin=authority_pin,
        attestation_verifier=Ed25519SigningKeyAttestationVerifier(
            max_validity_seconds=86_400
        ),
    )
    return signer, provider, pin


class WitnessRecoveryRootTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ch17-round140-recovery-root-")
        self.directory = Path(self.temp.name)
        self.witness_database = self.directory / "witness.sqlite3"
        self.root_database = self.directory / "recovery-root.sqlite3"
        self.witness_key = _key("round140 witness key")
        self.root_key = _key("round140 root key")
        self.witness = self._open_witness(self.witness_database)
        self.root = self._open_root(self.root_database)
        self.anchored = RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness(
            self.witness, self.root
        )

    def tearDown(self):
        self.temp.cleanup()

    def _open_witness(self, path):
        return SQLiteTrustedUtcSourceSequenceCheckpointWitness(
            path,
            witness_id=WITNESS_ID,
            attestation_key_id=WITNESS_KEY_ID,
            attestation_signing_key=self.witness_key,
        )

    def _open_root(self, path, *, key=None, key_id=ROOT_KEY_ID):
        return SQLiteWitnessRecoveryRoot(
            path,
            root_id=ROOT_ID,
            signing_key_id=key_id,
            signing_key=key or self.root_key,
        )

    def _bootstrap(self):
        self.root.bootstrap(WITNESS_ID, NAMESPACE)
        return self.anchored.initialize(
            _checkpoint(), request_id="round140-witness-genesis"
        )

    def _advance(self, previous_record, previous_checkpoint, marker="one"):
        checkpoint = _successor(previous_checkpoint, marker)
        record = self.anchored.advance(
            checkpoint,
            expected_sequence=previous_record.sequence,
            expected_record_digest=previous_record.record_digest,
            request_id=f"round140-witness-{marker}",
        )
        return record, checkpoint

    def test_hsm_kms_signer_integrates_root_record_chain_and_receipt_signing(self):
        signer, provider, pin = _root_hsm_adapter()
        database = self.directory / "hsm-recovery-root.sqlite3"
        root = SQLiteWitnessRecoveryRoot(
            database,
            root_id=ROOT_ID,
            signing_key_id=pin.key_id,
            signer=signer,
            trusted_utc_now=lambda: "2026-12-03T05:00:00Z",
        )
        zero = root.bootstrap(WITNESS_ID, NAMESPACE)
        record = self.witness.initialize(
            _checkpoint(), request_id="round144-hsm-witness-bootstrap"
        )
        head = root.advance(
            record,
            expected_root_sequence=zero.root_sequence,
            expected_root_record_digest=zero.root_record_digest,
            request_id="round144-hsm-root-anchor",
        )
        self.assertEqual(head.witness_sequence, 1)
        self.assertEqual(root.public_key, signer.public_key)
        self.assertEqual(root.signing_key_id, signer.key_id)
        self.assertEqual(provider.metadata_calls, 1)
        self.assertEqual(provider.sign_calls, 1)
        self.assertTrue(provider.last_operation_id.startswith("recovery-root-record-"))

        receipt_body = {
            "format": "synthetic-root-receipt-v1",
            "root_id": ROOT_ID,
            "witness_id": WITNESS_ID,
            "namespace_id": NAMESPACE,
            "nonce": "a" * 64,
        }
        receipt_signature = base64.b64decode(root.sign_receipt(receipt_body))
        receipt_domain = bytes.fromhex(
            "636e632d7769746e6573732d7265636f766572792d726f6f742d726563656970742d763100"
        )
        Ed25519PublicKey.from_public_bytes(pin.public_key).verify(
            receipt_signature,
            receipt_domain + rfc8785.dumps(receipt_body),
        )
        self.assertEqual(provider.sign_calls, 2)
        self.assertTrue(provider.last_operation_id.startswith("recovery-root-receipt-"))

        reopened = SQLiteWitnessRecoveryRoot(
            database,
            root_id=ROOT_ID,
            signing_key_id=pin.key_id,
            signer=signer,
            trusted_utc_now=lambda: "2026-12-03T05:00:00Z",
        )
        self.assertEqual(reopened.read(WITNESS_ID, NAMESPACE), head)

    def test_hsm_kms_signer_requires_explicit_trusted_utc_provider(self):
        signer, _provider, pin = _root_hsm_adapter()
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "TRUSTED_UTC_PROVIDER_REQUIRED",
        ):
            SQLiteWitnessRecoveryRoot(
                self.directory / "no-trusted-clock.sqlite3",
                root_id=ROOT_ID,
                signing_key_id=pin.key_id,
                signer=signer,
            )

    def test_hsm_kms_signer_failure_does_not_fallback_or_commit_root_record(self):
        signer, provider, pin = _root_hsm_adapter()
        root = SQLiteWitnessRecoveryRoot(
            self.directory / "provider-unavailable.sqlite3",
            root_id=ROOT_ID,
            signing_key_id=pin.key_id,
            signer=signer,
            trusted_utc_now=lambda: "2026-12-03T05:00:00Z",
        )
        zero = root.bootstrap(WITNESS_ID, NAMESPACE)
        record = self.witness.initialize(
            _checkpoint(), request_id="round144-provider-outage-witness-init"
        )
        provider.sign_error = HsmKmsProviderUnavailable("synthetic provider outage")
        with self.assertRaises(HsmKmsProviderUnavailable):
            root.advance(
                record,
                expected_root_sequence=zero.root_sequence,
                expected_root_record_digest=zero.root_record_digest,
                request_id="round144-provider-outage-anchor",
            )
        self.assertEqual(provider.sign_calls, 1)
        self.assertEqual(root.read(WITNESS_ID, NAMESPACE), zero)

    def test_trusted_utc_provider_failure_blocks_hsm_call(self):
        signer, provider, pin = _root_hsm_adapter()
        root = SQLiteWitnessRecoveryRoot(
            self.directory / "trusted-time-outage.sqlite3",
            root_id=ROOT_ID,
            signing_key_id=pin.key_id,
            signer=signer,
            trusted_utc_now=lambda: (_ for _ in ()).throw(RuntimeError("trusted UTC unavailable")),
        )
        zero = root.bootstrap(WITNESS_ID, NAMESPACE)
        record = self.witness.initialize(
            _checkpoint(), request_id="round144-trusted-time-outage-witness-init"
        )
        with self.assertRaisesRegex(RuntimeError, "trusted UTC unavailable"):
            root.advance(
                record,
                expected_root_sequence=zero.root_sequence,
                expected_root_record_digest=zero.root_record_digest,
                request_id="round144-trusted-time-outage-anchor",
            )
        self.assertEqual(provider.metadata_calls, 0)
        self.assertEqual(provider.sign_calls, 0)
        self.assertEqual(root.read(WITNESS_ID, NAMESPACE), zero)

    def test_recovery_root_requires_explicit_bootstrap_and_never_tofu(self):
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessBootstrapRequired,
            "RECOVERY_ROOT",
        ):
            self.anchored.read(WITNESS_ID, NAMESPACE)
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessBootstrapRequired,
            "RECOVERY_ROOT",
        ):
            self.anchored.initialize(
                _checkpoint(), request_id="must-not-auto-bootstrap"
            )
        self.assertIsNone(self.witness.read(WITNESS_ID, NAMESPACE))

    def test_explicit_root_bootstrap_establishes_zero_highwater(self):
        head = self.root.bootstrap(WITNESS_ID, NAMESPACE)
        self.assertEqual(head.root_sequence, 0)
        self.assertEqual(head.witness_sequence, 0)
        self.assertEqual(head.root_record_digest, ZERO)
        self.assertEqual(head.witness_record_digest, ZERO)
        self.assertEqual(self.root.read(WITNESS_ID, NAMESPACE), head)

    def test_root_database_uses_wal_full_sync_and_restrictive_permissions(self):
        with sqlite3.connect(self.root_database) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
            self.assertEqual(db.execute("PRAGMA synchronous").fetchone()[0], 2)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
        self.assertEqual(os.stat(self.root_database).st_mode & 0o777, 0o600)

    def test_recovery_root_and_witness_database_paths_must_differ(self):
        original = self.witness.path
        try:
            self.witness.path = self.root.path
            with self.assertRaisesRegex(
                TrustedUtcSourceSequenceWitnessIntegrityError,
                "DATABASES_MUST_DIFFER",
            ):
                RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness(
                    self.witness, self.root
                )
        finally:
            self.witness.path = original

    def test_genesis_bootstrap_is_anchored_before_becoming_visible(self):
        record = self._bootstrap()
        head = self.root.read(WITNESS_ID, NAMESPACE)
        self.assertEqual(record.sequence, 1)
        self.assertEqual(record.operation, "BOOTSTRAP")
        self.assertEqual(head.witness_sequence, record.sequence)
        self.assertEqual(head.witness_record_digest, record.record_digest)
        self.assertEqual(self.anchored.read(WITNESS_ID, NAMESPACE), record)

    def test_advance_is_anchored_before_wrapper_returns(self):
        first = self._bootstrap()
        second, _ = self._advance(first, first.checkpoint)
        head = self.root.read(WITNESS_ID, NAMESPACE)
        self.assertEqual(second.sequence, 2)
        self.assertEqual(head.witness_sequence, 2)
        self.assertEqual(head.witness_record_digest, second.record_digest)

    def test_root_and_witness_restart_preserve_monotonic_highwater(self):
        first = self._bootstrap()
        second, _ = self._advance(first, first.checkpoint)
        reopened_root = self._open_root(self.root_database)
        reopened_witness = self._open_witness(self.witness_database)
        reopened = RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness(
            reopened_witness, reopened_root
        )
        self.assertEqual(reopened.read(WITNESS_ID, NAMESPACE), second)
        self.assertEqual(reopened_root.read(WITNESS_ID, NAMESPACE).witness_sequence, 2)

    def test_restore_of_older_witness_snapshot_is_detected(self):
        first = self._bootstrap()
        with sqlite3.connect(self.witness_database) as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        snapshot = self.directory / "witness-before-advance.sqlite3"
        shutil.copy2(self.witness_database, snapshot)
        self._advance(first, first.checkpoint)
        rolled_back = self.directory / "witness-restored-old-snapshot.sqlite3"
        shutil.copy2(snapshot, rolled_back)
        restored = RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness(
            self._open_witness(rolled_back), self.root
        )
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessRollbackDetected,
            "WITNESS_ROLLBACK_DETECTED",
        ):
            restored.read(WITNESS_ID, NAMESPACE)

    def test_missing_or_recreated_witness_store_is_detected_after_anchor_exists(self):
        first = self._bootstrap()
        empty_path = self.directory / "recreated-witness.sqlite3"
        recreated = RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness(
            self._open_witness(empty_path), self.root
        )
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessRollbackDetected,
            "WITNESS_ROLLBACK_DETECTED",
        ):
            recreated.read(WITNESS_ID, NAMESPACE)
        self.assertEqual(first.sequence, 1)

    def test_same_sequence_different_local_record_is_detected_as_fork(self):
        self._bootstrap()
        fork_path = self.directory / "forked-witness.sqlite3"
        fork_store = self._open_witness(fork_path)
        fork_store.initialize(_checkpoint(), request_id="different-genesis-request")
        forked = RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness(
            fork_store, self.root
        )
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessRollbackDetected,
            "WITNESS_FORK_DETECTED",
        ):
            forked.read(WITNESS_ID, NAMESPACE)

    def test_one_committed_but_unanchored_witness_record_is_reconciled_once(self):
        first = self._bootstrap()

        def lose_response(_operation):
            raise OSError("synthetic lost response after local Witness commit")

        self.witness.after_commit_hook = lose_response
        with self.assertRaises(TrustedUtcSourceSequenceWitnessUnavailable):
            self.witness.advance(
                _successor(first.checkpoint, "pending-one"),
                expected_sequence=first.sequence,
                expected_record_digest=first.record_digest,
                request_id="round140-pending-one",
            )
        self.witness.after_commit_hook = None
        recovered = self.anchored.read(WITNESS_ID, NAMESPACE)
        head = self.root.read(WITNESS_ID, NAMESPACE)
        self.assertEqual(recovered.sequence, 2)
        self.assertEqual(head.witness_sequence, 2)
        self.assertEqual(head.witness_record_digest, recovered.record_digest)

    def test_multiple_unanchored_witness_records_fail_closed(self):
        first = self._bootstrap()
        second_checkpoint = _successor(first.checkpoint, "gap-one")
        second = self.witness.advance(
            second_checkpoint,
            expected_sequence=first.sequence,
            expected_record_digest=first.record_digest,
            request_id="round140-direct-gap-one",
        )
        third_checkpoint = _successor(second_checkpoint, "gap-two")
        self.witness.advance(
            third_checkpoint,
            expected_sequence=second.sequence,
            expected_record_digest=second.record_digest,
            request_id="round140-direct-gap-two",
        )
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessRollbackDetected,
            "MULTIPLE_UNANCHORED",
        ):
            self.anchored.read(WITNESS_ID, NAMESPACE)

    def test_recovery_root_outage_blocks_witness_mutation(self):
        first = self._bootstrap()
        self.root.unavailable = True
        with self.assertRaises(TrustedUtcSourceSequenceWitnessUnavailable):
            self.anchored.advance(
                _successor(first.checkpoint, "root-offline"),
                expected_sequence=first.sequence,
                expected_record_digest=first.record_digest,
                request_id="round140-root-offline",
            )
        self.root.unavailable = False
        self.assertEqual(
            self.witness.read(WITNESS_ID, NAMESPACE).record_digest,
            first.record_digest,
        )

    def test_exact_recovery_root_request_replay_is_idempotent(self):
        zero = self.root.bootstrap(WITNESS_ID, NAMESPACE)
        record = self.witness.initialize(
            _checkpoint(), request_id="round140-raw-bootstrap"
        )
        first = self.root.advance(
            record,
            expected_root_sequence=zero.root_sequence,
            expected_root_record_digest=zero.root_record_digest,
            request_id="round140-root-anchor-bootstrap",
        )
        next_checkpoint = _successor(record.checkpoint, "after-root-bootstrap")
        next_record = self.witness.advance(
            next_checkpoint,
            expected_sequence=record.sequence,
            expected_record_digest=record.record_digest,
            request_id="round140-after-root-bootstrap",
        )
        second = self.root.advance(
            next_record,
            expected_root_sequence=first.root_sequence,
            expected_root_record_digest=first.root_record_digest,
            request_id="round140-root-anchor-second-record",
        )
        replay = self.root.advance(
            record,
            expected_root_sequence=zero.root_sequence,
            expected_root_record_digest=zero.root_record_digest,
            request_id="round140-root-anchor-bootstrap",
        )
        self.assertEqual(first, replay)
        self.assertEqual(self.root.read(WITNESS_ID, NAMESPACE), second)

    def test_recovery_root_request_id_cannot_be_reused_with_another_payload(self):
        zero = self.root.bootstrap(WITNESS_ID, NAMESPACE)
        first_store = self.witness
        first = first_store.initialize(
            _checkpoint(), request_id="round140-raw-bootstrap"
        )
        self.root.advance(
            first,
            expected_root_sequence=zero.root_sequence,
            expected_root_record_digest=zero.root_record_digest,
            request_id="round140-root-reused-id",
        )
        alternate = self._open_witness(self.directory / "alternate.sqlite3")
        other = alternate.initialize(
            _checkpoint(), request_id="round140-other-bootstrap"
        )
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessConflict,
            "REQUEST_ID_REUSE",
        ):
            self.root.advance(
                other,
                expected_root_sequence=zero.root_sequence,
                expected_root_record_digest=zero.root_record_digest,
                request_id="round140-root-reused-id",
            )

    def test_concurrent_root_cas_has_exactly_one_winner(self):
        zero = self.root.bootstrap(WITNESS_ID, NAMESPACE)
        left = self._open_witness(self.directory / "left.sqlite3").initialize(
            _checkpoint(), request_id="round140-left-bootstrap"
        )
        right = self._open_witness(self.directory / "right.sqlite3").initialize(
            _checkpoint(), request_id="round140-right-bootstrap"
        )

        def attempt(record, request_id):
            try:
                self.root.advance(
                    record,
                    expected_root_sequence=zero.root_sequence,
                    expected_root_record_digest=zero.root_record_digest,
                    request_id=request_id,
                )
                return "won"
            except TrustedUtcSourceSequenceWitnessConflict:
                return "conflict"

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(
                lambda args: attempt(*args),
                [(left, "round140-root-left"), (right, "round140-root-right")],
            ))
        self.assertEqual(results.count("won"), 1)
        self.assertEqual(results.count("conflict"), 1)
        self.assertEqual(self.root.read(WITNESS_ID, NAMESPACE).witness_sequence, 1)

    def test_root_record_signature_and_canonical_body_are_revalidated(self):
        self._bootstrap()
        db = sqlite3.connect(self.root_database)
        try:
            db.execute("DROP TRIGGER root_records_no_update")
            row = db.execute("SELECT record_json FROM root_records").fetchone()
            db.execute(
                "UPDATE root_records SET record_json=?",
                (bytes(row[0]) + b" ",),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "RECORD_CHAIN_OR_SIGNATURE_INVALID",
        ):
            self.root.read(WITNESS_ID, NAMESPACE)

    def test_root_head_rollback_or_tampering_is_detected_against_signed_chain(self):
        self._bootstrap()
        with sqlite3.connect(self.root_database) as db:
            db.execute(
                "UPDATE root_heads SET witness_sequence=0,witness_record_digest=?",
                (ZERO,),
            )
            db.commit()
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "HEAD_DOES_NOT_MATCH_SIGNED_CHAIN",
        ):
            self.root.read(WITNESS_ID, NAMESPACE)

    def test_recovery_root_signer_or_key_id_drift_fails_closed(self):
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "PINNED_IDENTITY_OR_SIGNER_DRIFT",
        ):
            self._open_root(self.root_database, key=_key("different round140 root key"))
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "PINNED_IDENTITY_OR_SIGNER_DRIFT",
        ):
            self._open_root(
                self.root_database,
                key_id="round140-rotated-root-key",
            )

    def test_unknown_recovery_root_schema_fails_closed(self):
        with sqlite3.connect(self.root_database) as db:
            db.execute("PRAGMA user_version=99")
            db.commit()
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "SCHEMA_OR_APPLICATION_ID_INVALID",
        ):
            self._open_root(self.root_database)

    def test_root_database_rejects_memory_storage(self):
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "FILE_DATABASE_REQUIRED",
        ):
            SQLiteWitnessRecoveryRoot(
                ":memory:",
                root_id=ROOT_ID,
                signing_key_id=ROOT_KEY_ID,
                signing_key=self.root_key,
            )

    def test_root_head_is_bound_to_witness_and_namespace(self):
        self._bootstrap()
        other_namespace = "cnc-cell-round140.other"
        self.assertIsNone(self.root.read(WITNESS_ID, other_namespace))
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessBootstrapRequired,
            "EXPLICIT_BOOTSTRAP_REQUIRED",
        ):
            RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness(
                self.witness, self.root
            ).read(WITNESS_ID, other_namespace)


if __name__ == "__main__":
    unittest.main()
