from __future__ import annotations

import base64
from dataclasses import replace
import hashlib
import json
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
    HsmKmsProviderOutcomeUnknown,
    HsmKmsProviderSignatureError,
    HsmKmsProviderUnavailable,
    NonExportableEd25519HsmKmsSigningAdapter,
    ProviderOperationLookupContractPin,
    ProviderOperationStatusAuthorityPin,
    ProviderKeyMetadata,
    ProviderOperationStatus,
    ProviderSignature,
    SigningKeyPin,
    provider_operation_status_proof_signing_bytes,
    signing_key_attestation_signing_bytes,
)

from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_operation_journal import (
    DurableHsmKmsSigningCoordinator,
    HsmKmsOperationJournalError,
    HsmKmsSigningOperationJournal,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive import (
    FileSystemImmutableStatusProofArchiveStore,
    InMemoryImmutableStatusProofArchiveStore,
    StatusProofArchiveIntegrityError,
    StatusProofArchiveVerifier,
    StatusProofArchiveWriter,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_lifecycle import (
    SQLiteStatusProofNonceLedger,
    StatusAuthorityKeyLifecyclePin,
    StatusAuthorityPinSet,
    StatusAuthorityPinSetCheckpoint,
    StatusAuthorityPinSetJournal,
    StatusAuthorityPinSetTrustAnchor,
    build_pinset_update_envelope,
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


def _round147_status_private_key():
    return _key("round147 synthetic operation-status proof key")


def _round147_status_pin(provider_id: str, provider_account_id: str):
    private_key = _round147_status_private_key()
    public_key = private_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return ProviderOperationStatusAuthorityPin(
        provider_id=provider_id,
        provider_account_id=provider_account_id,
        authority_id="round147-synthetic-status-authority",
        key_id="round147-status-proof-key",
        key_version="versions/3",
        key_epoch=3,
        algorithm="Ed25519",
        public_key=public_key,
        max_validity_seconds=300,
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

    def __init__(
        self, private_key, metadata, status_private_key, status_authority_pin
    ):
        self.private_key = private_key
        self.metadata = metadata
        self.status_private_key = status_private_key
        self.status_authority_pin = status_authority_pin
        self.metadata_calls = 0
        self.sign_calls = 0
        self.sign_error = None
        self.last_operation_id = None
        self.operation_results = {}
        self.operation_status_override = None
        self.lose_response_after_sign = False
        self.before_sign_hook = None

    def get_key_metadata(self, key_ref):
        self.metadata_calls += 1
        return self.metadata

    def sign(self, key_ref, message, *, operation_id):
        self.sign_calls += 1
        self.last_operation_id = operation_id
        if self.before_sign_hook is not None:
            self.before_sign_hook()
        if self.sign_error is not None:
            raise self.sign_error
        result = ProviderSignature(
            provider_id=self.metadata.provider_id,
            provider_account_id=self.metadata.provider_account_id,
            key_id=self.metadata.key_id,
            key_version=self.metadata.key_version,
            algorithm=self.metadata.algorithm,
            key_epoch=self.metadata.key_epoch,
            operation_id=operation_id,
            signature=self.private_key.sign(message),
        )
        self.operation_results[operation_id] = result
        if self.lose_response_after_sign:
            self.lose_response_after_sign = False
            raise HsmKmsProviderOutcomeUnknown("synthetic response lost after provider commit")
        return result

    def status_response(
        self,
        requested_operation_id,
        requested_message_sha256,
        requested_request_nonce,
        status,
        *,
        result=None,
        failure_code=None,
        not_found_is_final=False,
        **overrides,
    ):
        values = {
            "operation_id": requested_operation_id,
            "status": status,
            "provider_id": self.metadata.provider_id,
            "provider_account_id": self.metadata.provider_account_id,
            "lookup_contract_id": self.lookup_contract_id,
            "key_id": self.metadata.key_id,
            "key_version": self.metadata.key_version,
            "key_epoch": self.metadata.key_epoch,
            "message_sha256": requested_message_sha256,
            "result": result,
            "failure_code": failure_code,
            "not_found_is_final": not_found_is_final,
        }
        values.update(overrides)
        signature_digest = (
            hashlib.sha256(values["result"].signature).hexdigest()
            if isinstance(values["result"], ProviderSignature)
            and isinstance(values["result"].signature, bytes)
            else None
        )
        body = {
            "format": "cnc-hsm-kms-provider-operation-status-proof-v1",
            "proof_id": "proof-" + hashlib.sha256(
                (str(values["operation_id"]) + requested_request_nonce).encode()
            ).hexdigest(),
            "authority_id": self.status_authority_pin.authority_id,
            "status_key_id": self.status_authority_pin.key_id,
            "status_key_version": self.status_authority_pin.key_version,
            "status_key_epoch": self.status_authority_pin.key_epoch,
            "provider_id": values["provider_id"],
            "provider_account_id": values["provider_account_id"],
            "lookup_contract_id": values["lookup_contract_id"],
            "operation_id": values["operation_id"],
            "key_id": values["key_id"],
            "key_version": values["key_version"],
            "key_epoch": values["key_epoch"],
            "message_sha256": values["message_sha256"],
            "status": values["status"],
            "failure_code": values["failure_code"],
            "not_found_is_final": values["not_found_is_final"],
            "result_signature_sha256": signature_digest,
            "request_nonce": requested_request_nonce,
            "issued_at_utc": "2026-12-03T05:00:00Z",
            "expires_at_utc": "2026-12-03T05:04:00Z",
        }
        proof_signature = self.status_private_key.sign(
            provider_operation_status_proof_signing_bytes(body)
        )
        values["proof_envelope"] = {
            "body": body,
            "signature_base64": base64.b64encode(proof_signature).decode("ascii"),
        }
        return ProviderOperationStatus(**values)

    def get_operation_status(
        self, key_ref, *, operation_id, message_sha256, request_nonce
    ):
        if self.operation_status_override is not None:
            override = self.operation_status_override
            if isinstance(override, ProviderOperationStatus):
                return override
            status_value = override.pop("status", "NOT_FOUND")
            default_finality = (
                self.terminal_not_found if status_value == "NOT_FOUND" else False
            )
            return self.status_response(
                operation_id,
                message_sha256,
                request_nonce,
                status_value,
                not_found_is_final=override.pop(
                    "not_found_is_final", default_finality
                ),
                **override,
            )
        result = self.operation_results.get(operation_id)
        if result is None:
            return self.status_response(
                operation_id,
                message_sha256,
                request_nonce,
                "NOT_FOUND",
                not_found_is_final=self.terminal_not_found,
            )
        return self.status_response(
            operation_id,
            message_sha256,
            request_nonce,
            "SUCCEEDED",
            result=result,
        )


def _root_hsm_adapter(
    journal_path,
    lookup_contract_pin=None,
    *,
    status_lifecycle=False,
    nonce_ledger_path=None,
):
    signing_private = _key("round144 synthetic online root HSM key")
    authority_private = _key("round144 synthetic attestation authority")
    raw_public = signing_private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    authority_public = authority_private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    status_private = _round147_status_private_key()
    status_public = status_private.public_key().public_bytes(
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
    status_authority_pin = _round147_status_pin(
        pin.provider_id, pin.provider_account_id
    )
    contract_pin = lookup_contract_pin or ProviderOperationLookupContractPin(
        provider_id=pin.provider_id,
        provider_account_id=pin.provider_account_id,
        contract_id="round146-synthetic-operation-lookup-v1",
        idempotency_model="PERSISTENT_BY_OPERATION_ID",
        consistency_model="LINEARIZABLE",
        terminal_not_found=True,
        idempotency_retention_seconds=604_800,
        operation_status_retention_seconds=604_800,
        status_authority_pin=status_authority_pin,
    )
    status_authority_pin = contract_pin.status_authority_pin
    status_authority_pinset_journal = None
    status_authority_pinset_checkpoint_provider = None
    synthetic_pinset_update_key = None
    if status_lifecycle:
        synthetic_pinset_update_key = _key("round148 synthetic pinset update signer")
        update_public = synthetic_pinset_update_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        trust_anchor = StatusAuthorityPinSetTrustAnchor(
            provider_id=pin.provider_id,
            provider_account_id=pin.provider_account_id,
            authority_id=status_authority_pin.authority_id,
            update_signer_id="round148-synthetic-pinset-update-authority",
            update_signer_public_key=update_public,
        )
        genesis_status_key = StatusAuthorityKeyLifecyclePin(
            provider_id=pin.provider_id,
            provider_account_id=pin.provider_account_id,
            authority_id=status_authority_pin.authority_id,
            key_id=status_authority_pin.key_id,
            key_version=status_authority_pin.key_version,
            key_epoch=status_authority_pin.key_epoch,
            algorithm=status_authority_pin.algorithm,
            public_key=status_authority_pin.public_key,
            max_validity_seconds=status_authority_pin.max_validity_seconds,
            state="ACTIVE",
            valid_from_utc="2026-01-01T00:00:00Z",
        )
        genesis_pinset = StatusAuthorityPinSet(
            provider_id=pin.provider_id,
            provider_account_id=pin.provider_account_id,
            authority_id=status_authority_pin.authority_id,
            sequence=0,
            previous_digest="0" * 64,
            active_key_id=genesis_status_key.key_id,
            keys=(genesis_status_key,),
        )
        pinset_database = Path(journal_path).with_name(
            Path(journal_path).stem + "-status-pinset.sqlite3"
        )
        status_authority_pinset_journal = StatusAuthorityPinSetJournal(
            pinset_database,
            trust_anchor=trust_anchor,
            genesis_pinset=genesis_pinset,
            checkpoint=StatusAuthorityPinSetCheckpoint(0, genesis_pinset.digest),
        )
        status_authority_pinset_journal.synthetic_update_private_key = synthetic_pinset_update_key
        status_authority_pinset_checkpoint_provider = (
            lambda: status_authority_pinset_journal.checkpoint
        )
    provider = _SyntheticRootHsmProvider(
        signing_private, metadata, status_private, status_authority_pin
    )
    provider.lookup_contract_id = contract_pin.contract_id
    provider.terminal_not_found = contract_pin.terminal_not_found
    adapter = NonExportableEd25519HsmKmsSigningAdapter(
        provider=provider,
        key_ref="kms://round145/root/signing-key/1",
        key_pin=pin,
        attestation_authority_pin=authority_pin,
        attestation_verifier=Ed25519SigningKeyAttestationVerifier(
            max_validity_seconds=86_400
        ),
        operation_lookup_contract_pin=contract_pin,
        status_authority_pinset_journal=status_authority_pinset_journal,
        status_authority_pinset_checkpoint_provider=status_authority_pinset_checkpoint_provider,
    )
    journal = HsmKmsSigningOperationJournal(
        journal_path,
        root_id=ROOT_ID,
        provider_id=pin.provider_id,
        provider_account_id=pin.provider_account_id,
        key_id=pin.key_id,
        key_version=pin.key_version,
        key_epoch=pin.key_epoch,
        public_key=pin.public_key,
        operation_lookup_contract_id=contract_pin.contract_id,
        status_authority_id=status_authority_pin.authority_id,
        status_key_id=status_authority_pin.key_id,
        status_key_version=status_authority_pin.key_version,
        status_key_epoch=status_authority_pin.key_epoch,
        status_public_key=status_authority_pin.public_key,
        status_authority_pinset_journal=status_authority_pinset_journal,
        status_authority_pinset_checkpoint_provider=status_authority_pinset_checkpoint_provider,
    )
    nonce_ledger = (
        SQLiteStatusProofNonceLedger(nonce_ledger_path)
        if nonce_ledger_path is not None else None
    )
    signer = DurableHsmKmsSigningCoordinator(
        adapter=adapter,
        journal=journal,
        root_id=ROOT_ID,
        status_proof_nonce_ledger=nonce_ledger,
        node_id="round148-synthetic-node" if nonce_ledger is not None else None,
    )
    signer.synthetic_status_pinset_update_key = synthetic_pinset_update_key
    signer.synthetic_status_nonce_ledger = nonce_ledger
    return signer, provider, pin, journal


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
        signer, provider, pin, journal = _root_hsm_adapter(self.directory / "round145-operation-journal.sqlite3")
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

    def test_hsm_signing_operation_response_loss_is_reconciled_without_resigning(self):
        journal_path = self.directory / "round145-response-loss-journal.sqlite3"
        signer, provider, pin, journal = _root_hsm_adapter(journal_path)
        database = self.directory / "round145-response-loss-root.sqlite3"
        root = SQLiteWitnessRecoveryRoot(
            database,
            root_id=ROOT_ID,
            signing_key_id=pin.key_id,
            signer=signer,
            trusted_utc_now=lambda: "2026-12-03T05:00:00Z",
        )
        zero = root.bootstrap(WITNESS_ID, NAMESPACE)
        record = self.witness.initialize(
            _checkpoint(), request_id="round145-response-loss-witness-bootstrap"
        )
        provider.lose_response_after_sign = True
        with self.assertRaises(HsmKmsProviderOutcomeUnknown):
            root.advance(
                record,
                expected_root_sequence=zero.root_sequence,
                expected_root_record_digest=zero.root_record_digest,
                request_id="round145-response-loss-root-anchor",
            )
        operation_id = provider.last_operation_id
        pending = journal.get(operation_id)
        self.assertEqual(pending.state, "UNKNOWN")
        self.assertEqual(provider.sign_calls, 1)
        self.assertEqual(root.read(WITNESS_ID, NAMESPACE), zero)

        recovered = root.advance(
            record,
            expected_root_sequence=zero.root_sequence,
            expected_root_record_digest=zero.root_record_digest,
            request_id="round145-response-loss-root-anchor",
        )
        self.assertEqual(recovered.witness_sequence, 1)
        self.assertEqual(provider.sign_calls, 1)
        self.assertEqual(journal.get(operation_id).state, "COMMITTED")
        self.assertEqual(
            [event["to_state"] for event in journal.events(operation_id)],
            ["PREPARED", "DISPATCHING", "UNKNOWN", "UNKNOWN", "SIGNED", "COMMITTED"],
        )

    def test_hsm_provider_call_occurs_outside_recovery_root_write_transaction(self):
        signer, provider, pin, journal = _root_hsm_adapter(
            self.directory / "round145-unlocked-signing-journal.sqlite3"
        )
        database = self.directory / "round145-unlocked-signing-root.sqlite3"
        root = SQLiteWitnessRecoveryRoot(
            database,
            root_id=ROOT_ID,
            signing_key_id=pin.key_id,
            signer=signer,
            trusted_utc_now=lambda: "2026-12-03T05:00:00Z",
        )
        zero = root.bootstrap(WITNESS_ID, NAMESPACE)
        record = self.witness.initialize(
            _checkpoint(), request_id="round145-unlocked-witness-bootstrap"
        )

        def acquire_root_writer_during_provider_io():
            with sqlite3.connect(database, timeout=0.2, isolation_level=None) as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("ROLLBACK")

        provider.before_sign_hook = acquire_root_writer_during_provider_io
        head = root.advance(
            record,
            expected_root_sequence=zero.root_sequence,
            expected_root_record_digest=zero.root_record_digest,
            request_id="round145-unlocked-root-anchor",
        )
        self.assertEqual(head.witness_sequence, 1)
        self.assertEqual(provider.sign_calls, 1)
        self.assertEqual(journal.get(provider.last_operation_id).state, "COMMITTED")

    def test_signing_journal_rejects_operation_id_payload_reuse(self):
        signer, _provider, _pin, journal = _root_hsm_adapter(
            self.directory / "round145-reuse-journal.sqlite3"
        )
        message = b"first operation payload"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        journal.prepare(operation_id, "record", message)
        with self.assertRaisesRegex(
            HsmKmsOperationJournalError,
            "OPERATION_ID_REUSE_WITH_DIFFERENT_PAYLOAD",
        ):
            journal.prepare(operation_id, "record", b"different payload")

    def test_signing_journal_requires_explicit_rearm_after_definitive_not_found(self):
        signer, provider, _pin, journal = _root_hsm_adapter(
            self.directory / "round145-not-found-journal.sqlite3"
        )
        message = b"unknown operation that provider has not accepted"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        journal.prepare(operation_id, "record", message)
        self.assertTrue(journal.claim_dispatch(operation_id))
        journal.mark_unknown(operation_id, "synthetic process crash after dispatch")

        with self.assertRaises(HsmKmsProviderOutcomeUnknown):
            signer.sign(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:00:00Z",
            )
        self.assertEqual(journal.get(operation_id).state, "UNKNOWN")
        self.assertEqual(provider.sign_calls, 0)

        with self.assertRaisesRegex(
            HsmKmsOperationJournalError,
            "EXPLICIT_NOT_FOUND_CONFIRMATION_REQUIRED",
        ):
            journal.rearm_after_confirmed_not_found(
                operation_id,
                confirmed_not_found=False,
                approval_ref="ticket-145-01",
            )
        signer.rearm_after_confirmed_not_found(
            operation_id,
            message=message,
            trusted_now_utc="2026-12-03T05:00:00Z",
            confirmed_not_found=True,
            approval_ref="ticket-145-01",
        )
        result = signer.sign(
            message,
            operation_id=operation_id,
            trusted_now_utc="2026-12-03T05:00:00Z",
        )
        self.assertEqual(result.operation_id, operation_id)
        self.assertEqual(provider.sign_calls, 1)
        self.assertEqual(journal.get(operation_id).state, "SIGNED")
        self.assertEqual(len(journal.status_proofs_for_operation(operation_id)), 2)

    def test_provider_pending_operation_is_unknown_and_never_resubmitted(self):
        signer, provider, _pin, journal = _root_hsm_adapter(
            self.directory / "round145-pending-journal.sqlite3"
        )
        message = b"provider operation remains pending"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        journal.prepare(operation_id, "record", message)
        self.assertTrue(journal.claim_dispatch(operation_id))
        journal.mark_unknown(operation_id, "synthetic restart")
        provider.operation_status_override = {"status": "PENDING"}
        with self.assertRaises(HsmKmsProviderOutcomeUnknown):
            signer.sign(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:00:00Z",
            )
        self.assertEqual(journal.get(operation_id).state, "UNKNOWN")
        self.assertEqual(provider.sign_calls, 0)

    def test_provider_not_found_without_final_consistency_is_rejected(self):
        signer, provider, _pin, journal = _root_hsm_adapter(
            self.directory / "round145-nonfinal-not-found-journal.sqlite3"
        )
        message = b"provider lookup is eventually consistent"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        journal.prepare(operation_id, "record", message)
        self.assertTrue(journal.claim_dispatch(operation_id))
        journal.mark_unknown(operation_id, "synthetic restart")
        provider.operation_status_override = {
            "status": "NOT_FOUND",
            "not_found_is_final": False,
        }
        with self.assertRaises(HsmKmsProviderOutcomeUnknown):
            signer.sign(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:00:00Z",
            )
        self.assertEqual(journal.get(operation_id).state, "UNKNOWN")
        self.assertEqual(provider.sign_calls, 0)
        proofs = journal.status_proofs_for_operation(operation_id)
        self.assertEqual(len(proofs), 1)
        self.assertEqual(proofs[0].status, "NOT_FOUND")
        self.assertEqual(len(proofs[0].proof_signature), 64)

    def test_provider_status_identity_and_message_binding_fail_closed(self):
        message = b"provider status must bind exact request context"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        mismatches = {
            "operation_id": "other-operation",
            "provider_id": "other-provider",
            "provider_account_id": "other-account",
            "lookup_contract_id": "other-contract",
            "key_id": "other-key",
            "key_version": "versions/99",
            "key_epoch": 99,
            "message_sha256": "f" * 64,
        }
        for field, value in mismatches.items():
            with self.subTest(field=field):
                signer, provider, _pin, journal = _root_hsm_adapter(
                    self.directory / f"round146-status-binding-{field}.sqlite3"
                )
                journal.prepare(operation_id, "record", message)
                self.assertTrue(journal.claim_dispatch(operation_id))
                journal.mark_unknown(operation_id, "synthetic restart")
                provider.operation_status_override = {
                    "status": "NOT_FOUND",
                    "not_found_is_final": True,
                    field: value,
                }
                with self.assertRaisesRegex(
                    HsmKmsProviderSignatureError,
                    "STATUS_PROOF_.*BINDING_MISMATCH",
                ):
                    signer.sign(
                        message,
                        operation_id=operation_id,
                        trusted_now_utc="2026-12-03T05:00:00Z",
                    )
                self.assertEqual(provider.sign_calls, 0)
                self.assertEqual(journal.get(operation_id).state, "UNKNOWN")

    def test_terminal_not_found_requires_pinned_linearizable_lookup_contract(self):
        with self.assertRaisesRegex(
            HsmKmsProviderSignatureError,
            "TERMINAL_NOT_FOUND_REQUIRES_LINEARIZABLE_LOOKUP",
        ):
            ProviderOperationLookupContractPin(
                provider_id="round144-synthetic-provider",
                provider_account_id="round144-synthetic-account",
                contract_id="round146-eventual-lookup",
                idempotency_model="PERSISTENT_BY_OPERATION_ID",
                consistency_model="EVENTUAL",
                terminal_not_found=True,
                idempotency_retention_seconds=604_800,
                operation_status_retention_seconds=604_800,
                status_authority_pin=_round147_status_pin(
                    "round144-synthetic-provider", "round144-synthetic-account"
                ),
            )

    def test_operation_idempotency_retention_must_cover_status_retention(self):
        with self.assertRaisesRegex(
            HsmKmsProviderSignatureError,
            "IDEMPOTENCY_RETENTION_SHORTER_THAN_STATUS_RETENTION",
        ):
            ProviderOperationLookupContractPin(
                provider_id="round144-synthetic-provider",
                provider_account_id="round144-synthetic-account",
                contract_id="round146-short-idempotency-retention",
                idempotency_model="PERSISTENT_BY_OPERATION_ID",
                consistency_model="LINEARIZABLE",
                terminal_not_found=True,
                idempotency_retention_seconds=60,
                operation_status_retention_seconds=600,
                status_authority_pin=_round147_status_pin("round144-synthetic-provider", "round144-synthetic-account"),
            )

    def test_provider_cannot_claim_terminal_not_found_without_qualified_pin(self):
        lookup_pin = ProviderOperationLookupContractPin(
            provider_id="round144-synthetic-provider",
            provider_account_id="round144-synthetic-account",
            contract_id="round146-no-terminal-not-found",
            idempotency_model="PERSISTENT_BY_OPERATION_ID",
            consistency_model="EVENTUAL",
            terminal_not_found=False,
            idempotency_retention_seconds=604_800,
            operation_status_retention_seconds=604_800,
            status_authority_pin=_round147_status_pin("round144-synthetic-provider", "round144-synthetic-account"),
        )
        signer, provider, _pin, journal = _root_hsm_adapter(
            self.directory / "round146-no-terminal-not-found.sqlite3",
            lookup_contract_pin=lookup_pin,
        )
        message = b"eventual provider lookup must not authorize rearm"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        journal.prepare(operation_id, "record", message)
        self.assertTrue(journal.claim_dispatch(operation_id))
        journal.mark_unknown(operation_id, "synthetic restart")
        provider.operation_status_override = {
            "status": "NOT_FOUND",
            "not_found_is_final": True,
        }
        with self.assertRaisesRegex(
            HsmKmsProviderSignatureError,
            "PROVIDER_NOT_FOUND_FINALITY_NOT_AUTHORIZED_BY_PIN",
        ):
            signer.sign(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:00:00Z",
            )
        self.assertEqual(journal.get(operation_id).state, "UNKNOWN")
        self.assertEqual(provider.sign_calls, 0)

    def test_operation_lookup_contract_must_pin_provider_and_account(self):
        mismatched = ProviderOperationLookupContractPin(
            provider_id="unqualified-provider",
            provider_account_id="round144-synthetic-account",
            contract_id="round146-wrong-provider",
            idempotency_model="PERSISTENT_BY_OPERATION_ID",
            consistency_model="LINEARIZABLE",
            terminal_not_found=True,
            idempotency_retention_seconds=604_800,
            operation_status_retention_seconds=604_800,
            status_authority_pin=_round147_status_pin("unqualified-provider", "round144-synthetic-account"),
        )
        with self.assertRaisesRegex(
            HsmKmsProviderSignatureError,
            "OPERATION_LOOKUP_CONTRACT_PROVIDER_PIN_MISMATCH",
        ):
            _root_hsm_adapter(
                self.directory / "round146-wrong-provider-contract.sqlite3",
                lookup_contract_pin=mismatched,
            )

    def test_operation_lookup_contract_requires_persistent_idempotency(self):
        with self.assertRaisesRegex(
            HsmKmsProviderSignatureError,
            "OPERATION_ID_IDEMPOTENCY_NOT_QUALIFIED",
        ):
            ProviderOperationLookupContractPin(
                provider_id="round144-synthetic-provider",
                provider_account_id="round144-synthetic-account",
                contract_id="round146-ephemeral-idempotency",
                idempotency_model="BEST_EFFORT",
                consistency_model="LINEARIZABLE",
                terminal_not_found=True,
                idempotency_retention_seconds=604_800,
                operation_status_retention_seconds=604_800,
                status_authority_pin=_round147_status_pin("round144-synthetic-provider", "round144-synthetic-account"),
            )

    def test_legacy_journal_v2_fails_closed_until_status_proofs_can_be_reconciled(self):
        signer, _provider, pin, _journal = _root_hsm_adapter(
            self.directory / "round147-v3-reference-journal.sqlite3"
        )
        legacy_database = self.directory / "round147-legacy-v2.sqlite3"
        with sqlite3.connect(legacy_database) as db:
            db.execute("PRAGMA application_id=1128811057")
            db.execute("PRAGMA user_version=2")
        status_pin = signer.adapter.operation_lookup_contract_pin.status_authority_pin
        with self.assertRaisesRegex(
            HsmKmsOperationJournalError,
            "LEGACY_JOURNAL_V2_REQUIRES_STATUS_PROOF_RECONCILIATION",
        ):
            HsmKmsSigningOperationJournal(
                legacy_database,
                root_id=ROOT_ID,
                provider_id=pin.provider_id,
                provider_account_id=pin.provider_account_id,
                key_id=pin.key_id,
                key_version=pin.key_version,
                key_epoch=pin.key_epoch,
                public_key=pin.public_key,
                operation_lookup_contract_id=signer.journal.operation_lookup_contract_id,
                status_authority_id=status_pin.authority_id,
                status_key_id=status_pin.key_id,
                status_key_version=status_pin.key_version,
                status_key_epoch=status_pin.key_epoch,
                status_public_key=status_pin.public_key,
            )

    def test_legacy_journal_v1_fails_closed_until_lookup_contract_is_reconciled(self):
        _signer, _provider, pin, _journal = _root_hsm_adapter(
            self.directory / "round146-v2-reference-journal.sqlite3"
        )
        legacy_database = self.directory / "round146-legacy-v1.sqlite3"
        with sqlite3.connect(legacy_database) as db:
            db.execute("PRAGMA application_id=1128811057")
            db.execute("PRAGMA user_version=1")
        with self.assertRaisesRegex(
            HsmKmsOperationJournalError,
            "LEGACY_JOURNAL_V1_REQUIRES_STATUS_PROOF_RECONCILIATION",
        ):
            HsmKmsSigningOperationJournal(
                legacy_database,
                root_id=ROOT_ID,
                provider_id=pin.provider_id,
                provider_account_id=pin.provider_account_id,
                key_id=pin.key_id,
                key_version=pin.key_version,
                key_epoch=pin.key_epoch,
                public_key=pin.public_key,
                operation_lookup_contract_id="round146-synthetic-operation-lookup-v1",
                status_authority_id=_signer.adapter.operation_lookup_contract_pin.status_authority_pin.authority_id,
                status_key_id=_signer.adapter.operation_lookup_contract_pin.status_authority_pin.key_id,
                status_key_version=_signer.adapter.operation_lookup_contract_pin.status_authority_pin.key_version,
                status_key_epoch=_signer.adapter.operation_lookup_contract_pin.status_authority_pin.key_epoch,
                status_public_key=_signer.adapter.operation_lookup_contract_pin.status_authority_pin.public_key,
            )

    def test_journal_pins_operation_lookup_contract_across_reopen(self):
        database = self.directory / "round146-contract-pinned-journal.sqlite3"
        signer, _provider, pin, journal = _root_hsm_adapter(database)
        with self.assertRaisesRegex(
            HsmKmsOperationJournalError,
            "PINNED_JOURNAL_IDENTITY_DRIFT",
        ):
            HsmKmsSigningOperationJournal(
                database,
                root_id=ROOT_ID,
                provider_id=pin.provider_id,
                provider_account_id=pin.provider_account_id,
                key_id=pin.key_id,
                key_version=pin.key_version,
                key_epoch=pin.key_epoch,
                public_key=pin.public_key,
                operation_lookup_contract_id="different-operation-lookup-contract",
                status_authority_id=signer.adapter.operation_lookup_contract_pin.status_authority_pin.authority_id,
                status_key_id=signer.adapter.operation_lookup_contract_pin.status_authority_pin.key_id,
                status_key_version=signer.adapter.operation_lookup_contract_pin.status_authority_pin.key_version,
                status_key_epoch=signer.adapter.operation_lookup_contract_pin.status_authority_pin.key_epoch,
                status_public_key=signer.adapter.operation_lookup_contract_pin.status_authority_pin.public_key,
            )
        self.assertEqual(journal.operation_lookup_contract_id, "round146-synthetic-operation-lookup-v1")

    def test_status_proof_is_signed_by_independent_pinned_authority_and_persisted(self):
        signer, provider, _pin, _journal = _root_hsm_adapter(
            self.directory / "round147-status-proof-valid.sqlite3"
        )
        message = b"nonce-bound signed status proof"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        provider.operation_status_override = {
            "status": "NOT_FOUND",
            "not_found_is_final": True,
        }
        prepared = signer.journal.prepare(operation_id, "record", message)
        self.assertEqual(prepared.state, "PREPARED")
        self.assertTrue(signer.journal.claim_dispatch(operation_id))
        signer.journal.mark_unknown(operation_id, "synthetic restart")
        with self.assertRaises(HsmKmsProviderOutcomeUnknown):
            signer.sign(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:00:00Z",
            )
        proofs = signer.journal.status_proofs_for_operation(operation_id)
        self.assertEqual(len(proofs), 1)
        proof = proofs[0]
        self.assertEqual(proof.status, "NOT_FOUND")
        self.assertEqual(proof.status_authority_id, "round147-synthetic-status-authority")
        self.assertNotEqual(
            signer.adapter.operation_lookup_contract_pin.status_authority_pin.public_key,
            signer.adapter.public_key,
        )
        self.assertNotEqual(
            signer.adapter.operation_lookup_contract_pin.status_authority_pin.public_key,
            signer.adapter._authority_pin.public_key,
        )
        Ed25519PublicKey.from_public_bytes(
            signer.adapter.operation_lookup_contract_pin.status_authority_pin.public_key
        ).verify(
            proof.proof_signature,
            provider_operation_status_proof_signing_bytes(
                json.loads(proof.proof_body.decode("utf-8"))
            ),
        )
        self.assertEqual(signer.journal.get(operation_id).state, "UNKNOWN")

    def test_journal_reverifies_provider_status_proof_before_durable_insert(self):
        signer, provider, _pin, journal = _root_hsm_adapter(
            self.directory / "round147-journal-proof-reverify.sqlite3"
        )
        message = b"journal independently re-verifies signed proof"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        journal.prepare(operation_id, "record", message)
        self.assertTrue(journal.claim_dispatch(operation_id))
        journal.mark_unknown(operation_id, "synthetic restart")
        nonce = "9" * 64
        verified = signer.adapter.get_operation_status(
            message,
            operation_id=operation_id,
            trusted_now_utc="2026-12-03T05:00:00Z",
            request_nonce=nonce,
        )
        forged = replace(verified, proof_signature=b"x" * 64)
        with self.assertRaisesRegex(
            HsmKmsOperationJournalError,
            "STATUS_PROOF_SIGNATURE_REVERIFICATION_FAILED",
        ):
            journal.record_status_proof(operation_id, forged)
        forged_finality = replace(verified, not_found_is_final=False)
        with self.assertRaisesRegex(
            HsmKmsOperationJournalError,
            "STATUS_PROOF_BODY_DIGEST_MISMATCH",
        ):
            journal.record_status_proof(operation_id, forged_finality)
        self.assertEqual(journal.status_proofs_for_operation(operation_id), ())
        journal.record_status_proof(operation_id, verified)
        persisted = journal.status_proofs_for_operation(operation_id)
        self.assertEqual(len(persisted), 1)
        self.assertEqual(persisted[0].proof_digest, verified.proof_digest)

    def test_status_proof_replay_with_a_different_request_nonce_is_rejected(self):
        signer, provider, _pin, _journal = _root_hsm_adapter(
            self.directory / "round147-status-proof-replay.sqlite3"
        )
        message = b"status proof replay must not pass"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        provider.operation_status_override = provider.status_response(
            operation_id,
            hashlib.sha256(message).hexdigest(),
            "b" * 64,
            "NOT_FOUND",
            not_found_is_final=True,
        )
        with self.assertRaisesRegex(
            HsmKmsProviderSignatureError,
            "STATUS_PROOF_REQUEST_NONCE_MISMATCH",
        ):
            signer.adapter.get_operation_status(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:00:00Z",
                request_nonce="c" * 64,
            )

    def test_status_proof_signature_tampering_is_rejected(self):
        signer, provider, _pin, _journal = _root_hsm_adapter(
            self.directory / "round147-status-proof-tamper.sqlite3"
        )
        message = b"status proof body tampering"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        response = provider.status_response(
            operation_id,
            hashlib.sha256(message).hexdigest(),
            "d" * 64,
            "NOT_FOUND",
            not_found_is_final=True,
        )
        envelope = dict(response.proof_envelope)
        body = dict(envelope["body"])
        body["status"] = "SUCCEEDED"
        envelope["body"] = body
        provider.operation_status_override = replace(response, proof_envelope=envelope)
        with self.assertRaisesRegex(
            HsmKmsProviderSignatureError,
            "STATUS_PROOF_SIGNATURE_INVALID",
        ):
            signer.adapter.get_operation_status(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:00:00Z",
                request_nonce="d" * 64,
            )

    def test_status_proof_from_unpinned_signing_key_is_rejected(self):
        signer, provider, _pin, _journal = _root_hsm_adapter(
            self.directory / "round147-status-proof-wrong-key.sqlite3"
        )
        message = b"status proof key substitution"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        provider.status_private_key = _key("round147 attacker substituted status key")
        with self.assertRaisesRegex(
            HsmKmsProviderSignatureError,
            "STATUS_PROOF_SIGNATURE_INVALID",
        ):
            signer.adapter.get_operation_status(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:00:00Z",
                request_nonce="e" * 64,
            )

    def test_expired_status_proof_is_rejected_using_trusted_utc(self):
        signer, provider, _pin, _journal = _root_hsm_adapter(
            self.directory / "round147-status-proof-expired.sqlite3"
        )
        message = b"expired status proof"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        provider.operation_status_override = {
            "status": "NOT_FOUND",
            "not_found_is_final": True,
        }
        with self.assertRaisesRegex(
            HsmKmsProviderSignatureError,
            "STATUS_PROOF_NOT_CURRENT",
        ):
            signer.adapter.get_operation_status(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:04:00Z",
                request_nonce="f" * 64,
            )

    def test_success_status_proof_binds_provider_result_signature_digest(self):
        signer, provider, _pin, _journal = _root_hsm_adapter(
            self.directory / "round147-status-proof-result.sqlite3"
        )
        message = b"success result digest binding"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        result = provider.sign(
            "kms://round145/root/signing-key/1",
            message,
            operation_id=operation_id,
        )
        response = provider.status_response(
            operation_id,
            hashlib.sha256(message).hexdigest(),
            "1" * 64,
            "SUCCEEDED",
            result=result,
        )
        changed = replace(response, result=replace(result, signature=b"x" * 64))
        provider.operation_status_override = changed
        with self.assertRaisesRegex(
            HsmKmsProviderSignatureError,
            "PROVIDER_STATUS_OBJECT_PROOF_MISMATCH",
        ):
            signer.adapter.get_operation_status(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:00:00Z",
                request_nonce="1" * 64,
            )

    def test_root_write_commit_response_loss_replays_without_resigning(self):
        signer, provider, pin, journal = _root_hsm_adapter(
            self.directory / "round145-root-response-journal.sqlite3"
        )
        database = self.directory / "round145-root-response-root.sqlite3"
        root = SQLiteWitnessRecoveryRoot(
            database,
            root_id=ROOT_ID,
            signing_key_id=pin.key_id,
            signer=signer,
            trusted_utc_now=lambda: "2026-12-03T05:00:00Z",
        )
        zero = root.bootstrap(WITNESS_ID, NAMESPACE)
        record = self.witness.initialize(
            _checkpoint(), request_id="round145-root-response-witness-bootstrap"
        )

        def lose_root_response(_operation):
            raise OSError("synthetic response lost after Root database commit")

        root.after_commit_hook = lose_root_response
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessUnavailable,
            "RESPONSE_LOST_AFTER_COMMIT",
        ):
            root.advance(
                record,
                expected_root_sequence=zero.root_sequence,
                expected_root_record_digest=zero.root_record_digest,
                request_id="round145-root-response-anchor",
            )
        operation_id = provider.last_operation_id
        self.assertEqual(journal.get(operation_id).state, "COMMITTED")
        self.assertEqual(provider.sign_calls, 1)
        root.after_commit_hook = None

        replay = root.advance(
            record,
            expected_root_sequence=zero.root_sequence,
            expected_root_record_digest=zero.root_record_digest,
            request_id="round145-root-response-anchor",
        )
        self.assertEqual(replay.witness_sequence, 1)
        self.assertEqual(provider.sign_calls, 1)
        self.assertEqual(journal.get(operation_id).state, "COMMITTED")

    def test_mtls_receipt_replay_reuses_durable_signature(self):
        signer, provider, pin, journal = _root_hsm_adapter(
            self.directory / "round145-receipt-replay-journal.sqlite3"
        )
        root = SQLiteWitnessRecoveryRoot(
            self.directory / "round145-receipt-replay-root.sqlite3",
            root_id=ROOT_ID,
            signing_key_id=pin.key_id,
            signer=signer,
            trusted_utc_now=lambda: "2026-12-03T05:00:00Z",
        )
        body = {
            "format": "round145-root-receipt-v1",
            "root_id": ROOT_ID,
            "witness_id": WITNESS_ID,
            "namespace_id": NAMESPACE,
            "nonce": "b" * 64,
        }
        first = root.sign_receipt(body)
        second = root.sign_receipt(body)
        self.assertEqual(first, second)
        self.assertEqual(provider.sign_calls, 1)
        self.assertEqual(journal.get(provider.last_operation_id).state, "COMMITTED")

    def test_hsm_signing_journal_must_not_share_recovery_root_database(self):
        database = self.directory / "round145-collocated.sqlite3"
        signer, _provider, pin, _journal = _root_hsm_adapter(database)
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "JOURNAL_MUST_BE_SEPARATE_DATABASE",
        ):
            SQLiteWitnessRecoveryRoot(
                database,
                root_id=ROOT_ID,
                signing_key_id=pin.key_id,
                signer=signer,
                trusted_utc_now=lambda: "2026-12-03T05:00:00Z",
            )

    def test_hsm_kms_signer_requires_explicit_trusted_utc_provider(self):
        signer, _provider, pin, _journal = _root_hsm_adapter(self.directory / "round145-no-time-journal.sqlite3")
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
        signer, provider, pin, journal = _root_hsm_adapter(
            self.directory / "round145-provider-unavailable-journal.sqlite3"
        )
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
        signer, provider, pin, journal = _root_hsm_adapter(
            self.directory / "round145-trusted-time-outage-journal.sqlite3"
        )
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


    def _rotate_status_pinset(self, signer):
        old_pinset = signer.synthetic_status_pinset_update_key
        journal = signer.adapter.status_authority_pinset_journal
        previous = journal.current
        old = previous.keys[0]
        old_overlap = replace(
            old,
            state="OVERLAP",
            signing_not_after_utc="2026-12-03T05:00:00Z",
            verification_not_after_utc="2026-12-03T05:05:00Z",
        )
        new_private = _key("round148 rotated status proof signing key")
        new_public = new_private.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        new = StatusAuthorityKeyLifecyclePin(
            provider_id=old.provider_id,
            provider_account_id=old.provider_account_id,
            authority_id=old.authority_id,
            key_id="round148-status-proof-key-v4",
            key_version="versions/4",
            key_epoch=old.key_epoch + 1,
            algorithm="Ed25519",
            public_key=new_public,
            max_validity_seconds=old.max_validity_seconds,
            state="ACTIVE",
            valid_from_utc="2026-12-03T05:00:00Z",
        )
        proposed = StatusAuthorityPinSet(
            provider_id=previous.provider_id,
            provider_account_id=previous.provider_account_id,
            authority_id=previous.authority_id,
            sequence=previous.sequence + 1,
            previous_digest=previous.digest,
            active_key_id=new.key_id,
            keys=(old_overlap, new),
        )
        envelope = build_pinset_update_envelope(proposed, old_pinset)
        checkpoint = journal.append_update(proposed, envelope)
        self.assertEqual(checkpoint.sequence, 1)
        return old, old_overlap, new, new_private, proposed

    def test_lifecycle_pinset_rotation_verifies_new_key_and_persists_pinset_context(self):
        signer, provider, _pin, journal = _root_hsm_adapter(
            self.directory / "round148-lifecycle-rotation.sqlite3",
            status_lifecycle=True,
        )
        message = b"round148 lifecycle rotated status proof"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        journal.prepare(operation_id, "record", message)
        self.assertTrue(journal.claim_dispatch(operation_id))
        journal.mark_unknown(operation_id, "synthetic restart")
        _old, _overlap, new, new_private, pinset = self._rotate_status_pinset(signer)
        provider.status_private_key = new_private
        provider.status_authority_pin = ProviderOperationStatusAuthorityPin(
            provider_id=new.provider_id,
            provider_account_id=new.provider_account_id,
            authority_id=new.authority_id,
            key_id=new.key_id,
            key_version=new.key_version,
            key_epoch=new.key_epoch,
            algorithm=new.algorithm,
            public_key=new.public_key,
            max_validity_seconds=new.max_validity_seconds,
        )
        with self.assertRaises(HsmKmsProviderOutcomeUnknown):
            signer.sign(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:01:00Z",
            )
        proof = journal.status_proofs_for_operation(operation_id)[0]
        self.assertEqual(journal.schema_version, 5)
        self.assertEqual(proof.status_key_id, new.key_id)
        self.assertEqual(proof.status_key_version, new.key_version)
        self.assertEqual(proof.status_key_epoch, new.key_epoch)
        self.assertEqual(proof.status_pinset_sequence, pinset.sequence)
        self.assertEqual(proof.status_pinset_digest, pinset.digest)

    def test_lifecycle_pinset_accepts_old_key_only_inside_signed_overlap_window(self):
        signer, provider, _pin, journal = _root_hsm_adapter(
            self.directory / "round148-lifecycle-overlap.sqlite3",
            status_lifecycle=True,
        )
        message = b"round148 status proof with overlapping old key"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        journal.prepare(operation_id, "record", message)
        self.assertTrue(journal.claim_dispatch(operation_id))
        journal.mark_unknown(operation_id, "synthetic restart")
        old, _overlap, _new, _new_private, pinset = self._rotate_status_pinset(signer)
        provider.status_private_key = _round147_status_private_key()
        provider.status_authority_pin = ProviderOperationStatusAuthorityPin(
            provider_id=old.provider_id,
            provider_account_id=old.provider_account_id,
            authority_id=old.authority_id,
            key_id=old.key_id,
            key_version=old.key_version,
            key_epoch=old.key_epoch,
            algorithm=old.algorithm,
            public_key=old.public_key,
            max_validity_seconds=old.max_validity_seconds,
        )
        with self.assertRaises(HsmKmsProviderOutcomeUnknown):
            signer.sign(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:01:00Z",
            )
        proof = journal.status_proofs_for_operation(operation_id)[0]
        self.assertEqual(proof.status_key_id, old.key_id)
        self.assertEqual(proof.status_pinset_sequence, pinset.sequence)
        self.assertEqual(journal.get(operation_id).state, "UNKNOWN")

    def test_lifecycle_emergency_revocation_rejects_old_status_key_and_nonce_stays_dispatched(self):
        signer, provider, _pin, journal = _root_hsm_adapter(
            self.directory / "round148-lifecycle-revoke.sqlite3",
            status_lifecycle=True,
            nonce_ledger_path=self.directory / "round148-lifecycle-revoke-nonce.sqlite3",
        )
        message = b"round148 revoked status authority key must fail closed"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        journal.prepare(operation_id, "record", message)
        self.assertTrue(journal.claim_dispatch(operation_id))
        journal.mark_unknown(operation_id, "synthetic restart")
        old, _overlap, new, _new_private, pinset = self._rotate_status_pinset(signer)
        revoked_old = replace(
            old,
            state="REVOKED",
            signing_not_after_utc=None,
            verification_not_after_utc=None,
            revoked_at_utc="2026-12-03T05:00:30Z",
        )
        current = signer.adapter.status_authority_pinset_journal.current
        revoked_set = StatusAuthorityPinSet(
            provider_id=current.provider_id,
            provider_account_id=current.provider_account_id,
            authority_id=current.authority_id,
            sequence=current.sequence + 1,
            previous_digest=current.digest,
            active_key_id=new.key_id,
            keys=(revoked_old, current.keys[1]),
        )
        signed = build_pinset_update_envelope(
            revoked_set, signer.synthetic_status_pinset_update_key
        )
        signer.adapter.status_authority_pinset_journal.append_update(revoked_set, signed)
        provider.status_private_key = _round147_status_private_key()
        provider.status_authority_pin = ProviderOperationStatusAuthorityPin(
            provider_id=old.provider_id,
            provider_account_id=old.provider_account_id,
            authority_id=old.authority_id,
            key_id=old.key_id,
            key_version=old.key_version,
            key_epoch=old.key_epoch,
            algorithm=old.algorithm,
            public_key=old.public_key,
            max_validity_seconds=old.max_validity_seconds,
        )
        with self.assertRaisesRegex(
            HsmKmsProviderSignatureError, "STATUS_AUTHORITY_PINSET_KEY_OR_CHECKPOINT_REJECTED"
        ):
            signer.sign(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:01:00Z",
            )
        ledger = signer.synthetic_status_nonce_ledger
        self.assertEqual(len(ledger.nonces()), 1)
        self.assertEqual(ledger.state(ledger.nonces()[0]), "DISPATCHED")
        self.assertEqual(journal.status_proofs_for_operation(operation_id), ())
        self.assertEqual(pinset.sequence, 1)

    def test_coordinator_reserves_and_verifies_nonce_in_shared_ledger(self):
        ledger_path = self.directory / "round148-nonce-coordinator.sqlite3"
        signer, provider, _pin, journal = _root_hsm_adapter(
            self.directory / "round148-nonce-coordinator.sqlite3.db",
            status_lifecycle=True,
            nonce_ledger_path=ledger_path,
        )
        message = b"round148 coordinator uses nonce ledger"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        journal.prepare(operation_id, "record", message)
        self.assertTrue(journal.claim_dispatch(operation_id))
        journal.mark_unknown(operation_id, "synthetic restart")
        with self.assertRaises(HsmKmsProviderOutcomeUnknown):
            signer.sign(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:01:00Z",
            )
        ledger = signer.synthetic_status_nonce_ledger
        nonces = ledger.nonces()
        self.assertEqual(len(nonces), 1)
        self.assertEqual(ledger.state(nonces[0]), "VERIFIED")
        events = ledger.events(nonces[0])
        self.assertEqual(
            [event["to_state"] for event in events],
            ["RESERVED", "DISPATCHED", "VERIFIED"],
        )
        proof = journal.status_proofs_for_operation(operation_id)[0]
        self.assertEqual(events[-1]["proof_digest"], proof.proof_digest)

    def test_status_proof_inventory_exports_trusted_verification_time_for_archive(self):
        signer, provider, _pin, journal = _root_hsm_adapter(
            self.directory / "round148-proof-archive-inventory.sqlite3",
            status_lifecycle=True,
        )
        message = b"round148 verified status proof archive inventory"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        provider.operation_status_override = {
            "status": "NOT_FOUND",
            "not_found_is_final": True,
        }
        journal.prepare(operation_id, "record", message)
        self.assertTrue(journal.claim_dispatch(operation_id))
        journal.mark_unknown(operation_id, "synthetic restart")
        with self.assertRaises(HsmKmsProviderOutcomeUnknown):
            signer.sign(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:01:00Z",
            )
        proofs = journal.all_status_proofs()
        self.assertEqual(len(proofs), 1)
        self.assertEqual(proofs[0].status, "NOT_FOUND")
        self.assertEqual(proofs[0].verified_at_utc, "2026-12-03T05:01:00Z")
        self.assertEqual(proofs[0].status_pinset_sequence, 0)
        self.assertEqual(proofs[0].status_pinset_digest, signer.adapter.status_authority_pinset_journal.current.digest)

    def test_schema_v5_journal_snapshot_archives_proofs_and_pinset_history_read_only(self):
        signer, provider, pin, journal = _root_hsm_adapter(
            self.directory / "round148-journal-to-proof-archive.sqlite3",
            status_lifecycle=True,
        )
        message = b"round148 journal snapshot archive end-to-end"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        provider.operation_status_override = {
            "status": "NOT_FOUND",
            "not_found_is_final": True,
        }
        journal.prepare(operation_id, "record", message)
        self.assertTrue(journal.claim_dispatch(operation_id))
        journal.mark_unknown(operation_id, "synthetic restart")
        with self.assertRaises(HsmKmsProviderOutcomeUnknown):
            signer.sign(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:02:00Z",
            )

        pinset_journal = journal.status_authority_pinset_journal
        checkpoint = journal.status_authority_pinset_checkpoint_provider()
        archive_key = _key("round148 independent proof archive signer")
        store = InMemoryImmutableStatusProofArchiveStore()
        writer = StatusProofArchiveWriter(
            store,
            archive_signer_id="round148-independent-proof-archive",
            archive_signing_key=archive_key,
            trust_anchor=pinset_journal.trust_anchor,
            additional_forbidden_public_keys=(
                pin.public_key,
                signer.adapter._authority_pin.public_key,
            ),
        )
        retention_policy = {
            "policy_id": "not-approved-yet",
            "policy_version": "draft-1",
            "approval_status": "NOT_APPROVED",
            "retain_until_utc": None,
            "legal_hold": False,
        }
        head = writer.append_journal_snapshot(
            journal,
            pinset_checkpoint=checkpoint,
            archive_batch_id="round148-journal-archive-001",
            created_at_utc="2026-12-03T05:03:00Z",
            retention_policy=retention_policy,
        )
        verifier = StatusProofArchiveVerifier(
            store,
            archive_signer_id="round148-independent-proof-archive",
            archive_signer_public_key=archive_key.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw
            ),
            trust_anchor=pinset_journal.trust_anchor,
            additional_forbidden_public_keys=(
                pin.public_key,
                signer.adapter._authority_pin.public_key,
            ),
        )
        report, records = verifier.verify_chain(
            head,
            expected_provider_id=journal.provider_id,
            expected_provider_account_id=journal.provider_account_id,
            expected_authority_id=journal.status_authority_id,
            expected_lookup_contract_id=journal.operation_lookup_contract_id,
            expected_pinset_checkpoint=checkpoint,
        )
        self.assertEqual(report.proof_count, 1)
        self.assertEqual(records[0]["status"], "NOT_FOUND")
        self.assertEqual(
            records[0]["verified_at_utc"], "2026-12-03T05:02:00Z"
        )
        self.assertEqual(len(journal.all_status_proofs()), 1)
        self.assertFalse(writer.deletes_source_rows)
        self.assertFalse(writer.commits_external_head)

    def test_filesystem_archive_store_persists_content_addressed_objects_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory(prefix="round148-proof-archive-store-") as temp:
            root = Path(temp) / "objects"
            store = FileSystemImmutableStatusProofArchiveStore(root)
            payload = b"canonical archive object survives process restart"
            object_sha256 = store.put_immutable(payload)
            self.assertEqual(store.object_count, 1)

            reopened = FileSystemImmutableStatusProofArchiveStore(root)
            self.assertEqual(reopened.read(object_sha256), payload)
            self.assertEqual(reopened.put_immutable(payload), object_sha256)
            self.assertEqual(reopened.object_count, 1)
            self.assertEqual((root / object_sha256).stat().st_mode & 0o777, 0o600)

            (root / object_sha256).write_bytes(b"tampered archive object")
            with self.assertRaisesRegex(
                StatusProofArchiveIntegrityError,
                "ARCHIVE_OBJECT_DIGEST_MISMATCH",
            ):
                FileSystemImmutableStatusProofArchiveStore(root).read(object_sha256)
            with self.assertRaisesRegex(
                StatusProofArchiveIntegrityError,
                "ARCHIVE_OBJECT_DIGEST_MISMATCH",
            ):
                FileSystemImmutableStatusProofArchiveStore(root).put_immutable(payload)

    def test_filesystem_archive_store_reopens_and_verifies_signed_snapshot_chain(self):
        signer, provider, pin, journal = _root_hsm_adapter(
            self.directory / "round148-filesystem-proof-archive.sqlite3",
            status_lifecycle=True,
        )
        message = b"round148 filesystem archive survives process restart"
        operation_id = "recovery-root-record-" + hashlib.sha256(message).hexdigest()
        provider.operation_status_override = {
            "status": "NOT_FOUND",
            "not_found_is_final": True,
        }
        journal.prepare(operation_id, "record", message)
        self.assertTrue(journal.claim_dispatch(operation_id))
        journal.mark_unknown(operation_id, "synthetic restart")
        with self.assertRaises(HsmKmsProviderOutcomeUnknown):
            signer.sign(
                message,
                operation_id=operation_id,
                trusted_now_utc="2026-12-03T05:02:00Z",
            )

        pinset_journal = journal.status_authority_pinset_journal
        checkpoint = journal.status_authority_pinset_checkpoint_provider()
        archive_key = _key("round148 independent durable filesystem archive signer")
        archive_directory = self.directory / "durable-status-proof-archive"
        first_store = FileSystemImmutableStatusProofArchiveStore(archive_directory)
        writer = StatusProofArchiveWriter(
            first_store,
            archive_signer_id="round148-durable-proof-archive",
            archive_signing_key=archive_key,
            trust_anchor=pinset_journal.trust_anchor,
            additional_forbidden_public_keys=(
                pin.public_key,
                signer.adapter._authority_pin.public_key,
            ),
        )
        retention_policy = {
            "policy_id": "not-approved-yet",
            "policy_version": "draft-1",
            "approval_status": "NOT_APPROVED",
            "retain_until_utc": None,
            "legal_hold": False,
        }
        head = writer.append_journal_snapshot(
            journal,
            pinset_checkpoint=checkpoint,
            archive_batch_id="round148-durable-journal-archive-001",
            created_at_utc="2026-12-03T05:03:00Z",
            retention_policy=retention_policy,
        )

        reopened_store = FileSystemImmutableStatusProofArchiveStore(archive_directory)
        verifier = StatusProofArchiveVerifier(
            reopened_store,
            archive_signer_id="round148-durable-proof-archive",
            archive_signer_public_key=archive_key.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw
            ),
            trust_anchor=pinset_journal.trust_anchor,
            additional_forbidden_public_keys=(
                pin.public_key,
                signer.adapter._authority_pin.public_key,
            ),
        )
        report, records = verifier.verify_chain(
            head,
            expected_provider_id=journal.provider_id,
            expected_provider_account_id=journal.provider_account_id,
            expected_authority_id=journal.status_authority_id,
            expected_lookup_contract_id=journal.operation_lookup_contract_id,
            expected_pinset_checkpoint=checkpoint,
        )
        self.assertEqual(report.generation, 1)
        self.assertEqual(report.manifest_count, 1)
        self.assertEqual(report.proof_count, 1)
        self.assertEqual(records[0]["status"], "NOT_FOUND")
        self.assertEqual(
            records[0]["verified_at_utc"], "2026-12-03T05:02:00Z"
        )
        self.assertEqual(reopened_store.object_count, 1)
        self.assertEqual(len(journal.all_status_proofs()), 1)
        self.assertFalse(writer.deletes_source_rows)
        self.assertFalse(writer.commits_external_head)

    def test_schema_v4_journal_requires_explicit_archive_time_reconciliation(self):
        path = self.directory / "round148-v4-to-v5-archive-reconciliation.sqlite3"
        signer, _provider, _pin, journal = _root_hsm_adapter(
            path, status_lifecycle=True
        )
        self.assertEqual(journal.schema_version, 5)
        with sqlite3.connect(path) as db:
            db.execute("UPDATE journal_config SET schema_version=4")
            db.execute("PRAGMA user_version=4")
            db.commit()
        with self.assertRaisesRegex(
            HsmKmsOperationJournalError,
            "LEGACY_JOURNAL_V4_REQUIRES_STATUS_PROOF_ARCHIVE_RECONCILIATION",
        ):
            _root_hsm_adapter(path, status_lifecycle=True)

    def test_pinset_update_signer_must_be_independent_from_attestation_authority(self):
        signer, provider, pin, _journal = _root_hsm_adapter(
            self.directory / "round148-update-key-domain.sqlite3",
            status_lifecycle=True,
        )
        existing = signer.adapter.status_authority_pinset_journal
        authority_key = signer.adapter._authority_pin.public_key
        bad_anchor = StatusAuthorityPinSetTrustAnchor(
            provider_id=pin.provider_id,
            provider_account_id=pin.provider_account_id,
            authority_id=existing.genesis.authority_id,
            update_signer_id="round148-misconfigured-update-signer",
            update_signer_public_key=authority_key,
        )
        bad_journal = StatusAuthorityPinSetJournal(
            self.directory / "round148-update-key-domain-pinset.sqlite3",
            trust_anchor=bad_anchor,
            genesis_pinset=existing.genesis,
            checkpoint=StatusAuthorityPinSetCheckpoint(
                0, existing.genesis.digest
            ),
        )
        with self.assertRaisesRegex(
            HsmKmsProviderSignatureError,
            "STATUS_PINSET_UPDATE_SIGNER_MUST_BE_INDEPENDENT",
        ):
            NonExportableEd25519HsmKmsSigningAdapter(
                provider=provider,
                key_ref="kms://round145/root/signing-key/1",
                key_pin=pin,
                attestation_authority_pin=signer.adapter._authority_pin,
                attestation_verifier=signer.adapter._attestation_verifier,
                operation_lookup_contract_pin=signer.adapter.operation_lookup_contract_pin,
                status_authority_pinset_journal=bad_journal,
                status_authority_pinset_checkpoint_provider=lambda: bad_journal.checkpoint,
            )

    def test_schema_v3_journal_requires_explicit_pinset_reconciliation(self):
        path = self.directory / "round148-v3-to-v4-reconciliation.sqlite3"
        _signer, _provider, _pin, _journal = _root_hsm_adapter(path)
        with self.assertRaisesRegex(
            HsmKmsOperationJournalError,
            "LEGACY_JOURNAL_V3_REQUIRES_STATUS_PINSET_RECONCILIATION",
        ):
            _root_hsm_adapter(path, status_lifecycle=True)


if __name__ == "__main__":
    unittest.main()
