from __future__ import annotations

import base64
import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import rfc8785
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_signer import (
    provider_operation_status_proof_digest,
    provider_operation_status_proof_signing_bytes,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_lifecycle import (
    StatusAuthorityKeyLifecyclePin,
    StatusAuthorityPinSet,
    StatusAuthorityPinSetCheckpoint,
    StatusAuthorityPinSetTrustAnchor,
    build_pinset_update_envelope,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive import (
    InMemoryImmutableStatusProofArchiveStore,
    StatusProofArchiveConflictError,
    StatusProofArchiveHead,
    StatusProofArchiveIntegrityError,
    StatusProofArchivePolicyError,
    StatusProofArchiveUnavailableError,
    StatusProofArchiveVerifier,
    StatusProofArchiveWriter,
)

ZERO = "0" * 64
PROVIDER = "archive-synthetic-provider"
ACCOUNT = "archive-synthetic-account"
AUTHORITY = "archive-synthetic-status-authority"
CONTRACT = "archive-synthetic-lookup-contract"


def _key(seed: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(
        hashlib.sha256(seed.encode("utf-8")).digest()
    )


def _public(key: Ed25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )


def _history(private_keys=None):
    status_key = _key("round148 archive status key")
    update_key = _key("round148 archive pinset update key")
    business_key = _key("round148 archive business signing key")
    attestation_key = _key("round148 archive attestation authority key")
    archive_key = _key("round148 archive independent archive signing key")
    trust = StatusAuthorityPinSetTrustAnchor(
        provider_id=PROVIDER,
        provider_account_id=ACCOUNT,
        authority_id=AUTHORITY,
        update_signer_id="archive-pinset-update-signer",
        update_signer_public_key=_public(update_key),
    )
    status_pin = StatusAuthorityKeyLifecyclePin(
        provider_id=PROVIDER,
        provider_account_id=ACCOUNT,
        authority_id=AUTHORITY,
        key_id="archive-status-key-v1",
        key_version="versions/1",
        key_epoch=1,
        algorithm="Ed25519",
        public_key=_public(status_key),
        max_validity_seconds=300,
        valid_from_utc="2026-01-01T00:00:00Z",
    )
    genesis = StatusAuthorityPinSet(
        provider_id=PROVIDER,
        provider_account_id=ACCOUNT,
        authority_id=AUTHORITY,
        sequence=0,
        previous_digest=ZERO,
        active_key_id=status_pin.key_id,
        keys=(status_pin,),
    )
    history = {
        "format": "cnc-provider-status-authority-pinset-history-v1",
        "provider_id": PROVIDER,
        "provider_account_id": ACCOUNT,
        "authority_id": AUTHORITY,
        "update_signer_id": trust.update_signer_id,
        "update_signer_public_key_base64": base64.b64encode(
            trust.update_signer_public_key
        ).decode("ascii"),
        "update_signer_public_key_sha256": hashlib.sha256(
            trust.update_signer_public_key
        ).hexdigest(),
        "genesis_pinset": genesis.body(),
        "updates": [],
        "head_sequence": 0,
        "head_digest": genesis.digest,
    }
    return {
        "status_key": status_key,
        "update_key": update_key,
        "business_key": business_key,
        "attestation_key": attestation_key,
        "archive_key": archive_key,
        "trust": trust,
        "status_pin": status_pin,
        "genesis": genesis,
        "history": history,
    }


def _record(ctx, proof_id: str, nonce: str, *, pinset_sequence: int = 0):
    issued = "2026-01-02T00:00:00Z"
    expires = "2026-01-02T00:04:00Z"
    verified = "2026-01-02T00:00:30Z"
    recorded = "2026-01-02T00:00:31Z"
    message_sha256 = hashlib.sha256(
        ("archive-message:" + proof_id).encode("utf-8")
    ).hexdigest()
    body = {
        "format": "cnc-hsm-kms-provider-operation-status-proof-v1",
        "proof_id": proof_id,
        "authority_id": AUTHORITY,
        "status_key_id": ctx["status_pin"].key_id,
        "status_key_version": ctx["status_pin"].key_version,
        "status_key_epoch": ctx["status_pin"].key_epoch,
        "provider_id": PROVIDER,
        "provider_account_id": ACCOUNT,
        "lookup_contract_id": CONTRACT,
        "operation_id": "archive-operation-" + proof_id,
        "key_id": "archive-business-key",
        "key_version": "versions/1",
        "key_epoch": 1,
        "message_sha256": message_sha256,
        "status": "NOT_FOUND",
        "failure_code": None,
        "not_found_is_final": False,
        "result_signature_sha256": None,
        "request_nonce": nonce,
        "issued_at_utc": issued,
        "expires_at_utc": expires,
    }
    proof_body = bytes(rfc8785.dumps(body))
    proof_signature = ctx["status_key"].sign(
        provider_operation_status_proof_signing_bytes(body)
    )
    return SimpleNamespace(
        proof_id=proof_id,
        operation_id=body["operation_id"],
        request_nonce=nonce,
        proof_digest=provider_operation_status_proof_digest(body),
        status="NOT_FOUND",
        status_authority_id=AUTHORITY,
        proof_body=proof_body,
        proof_signature=proof_signature,
        proof_issued_at_utc=issued,
        proof_expires_at_utc=expires,
        verified_at_utc=verified,
        recorded_at_utc=recorded,
        status_key_id=ctx["status_pin"].key_id,
        status_key_version=ctx["status_pin"].key_version,
        status_key_epoch=ctx["status_pin"].key_epoch,
        status_pinset_sequence=pinset_sequence,
        status_pinset_digest=ctx["genesis"].digest,
        lookup_contract_id=CONTRACT,
    )


class StatusProofArchiveTests(unittest.TestCase):
    def setUp(self):
        self.ctx = _history()
        self.store = InMemoryImmutableStatusProofArchiveStore()
        self.writer = StatusProofArchiveWriter(
            self.store,
            archive_signer_id="offline-status-proof-archive-signer",
            archive_signing_key=self.ctx["archive_key"],
            trust_anchor=self.ctx["trust"],
            additional_forbidden_public_keys=(
                _public(self.ctx["business_key"]),
                _public(self.ctx["attestation_key"]),
            ),
        )
        self.verifier = StatusProofArchiveVerifier(
            self.store,
            archive_signer_id="offline-status-proof-archive-signer",
            archive_signer_public_key=_public(self.ctx["archive_key"]),
            trust_anchor=self.ctx["trust"],
            additional_forbidden_public_keys=(
                _public(self.ctx["business_key"]),
                _public(self.ctx["attestation_key"]),
            ),
        )
        self.retention_policy = {
            "policy_id": "retention-not-approved",
            "policy_version": "draft-1",
            "approval_status": "NOT_APPROVED",
            "retain_until_utc": None,
            "legal_hold": False,
        }

    def _checkpoint(self, history=None):
        value = history or self.ctx["history"]
        return StatusAuthorityPinSetCheckpoint(
            sequence=value["head_sequence"],
            digest=value["head_digest"],
        )

    def _append(self, records, *, previous_head=None, batch="archive-batch-1", history=None):
        value = history or self.ctx["history"]
        return self.writer.append_batch(
            records,
            pinset_history=value,
            archive_batch_id=batch,
            created_at_utc="2026-01-02T01:00:00Z",
            retention_policy=self.retention_policy,
            pinset_checkpoint=self._checkpoint(value),
            previous_head=previous_head,
            max_records=10,
            max_batch_bytes=1_000_000,
        )

    def _verify(self, head, verifier=None, history=None):
        return (verifier or self.verifier).verify_chain(
            head,
            expected_provider_id=PROVIDER,
            expected_provider_account_id=ACCOUNT,
            expected_authority_id=AUTHORITY,
            expected_lookup_contract_id=CONTRACT,
            expected_pinset_checkpoint=self._checkpoint(history),
        )

    def test_signed_archive_round_trip_preserves_exact_proof_bytes_and_is_read_only(self):
        record = _record(self.ctx, "proof-archive-001", "1" * 64)
        head = self._append((record,))
        report, rows = self._verify(head)
        self.assertEqual(report.generation, 1)
        self.assertEqual(report.manifest_count, 1)
        self.assertEqual(report.proof_count, 1)
        self.assertEqual(report.proof_ids, ("proof-archive-001",))
        self.assertTrue(report.read_only)
        self.assertEqual(
            base64.b64decode(rows[0]["proof_body_base64"], validate=True),
            record.proof_body,
        )
        self.assertEqual(
            base64.b64decode(rows[0]["proof_signature_base64"], validate=True),
            record.proof_signature,
        )
        self.assertFalse(self.writer.deletes_source_rows)
        self.assertFalse(self.writer.commits_external_head)
        self.assertFalse(hasattr(self.store, "delete"))

    def test_archive_writer_reconciles_lost_put_response_by_content_address(self):
        self.store.lose_next_put_response = True
        head = self._append((_record(self.ctx, "proof-lost-response", "2" * 64),))
        report, _rows = self._verify(head)
        self.assertEqual(report.proof_count, 1)
        self.assertEqual(self.store.object_count, 1)

    def test_archive_object_tampering_is_detected(self):
        head = self._append((_record(self.ctx, "proof-tamper", "3" * 64),))
        self.store.corrupt_for_test(head.object_sha256, b'{"tampered":true}')
        with self.assertRaisesRegex(
            StatusProofArchiveIntegrityError, "ARCHIVE_OBJECT_DIGEST_MISMATCH"
        ):
            self._verify(head)

    def test_wrong_archive_signer_pin_is_rejected(self):
        head = self._append((_record(self.ctx, "proof-wrong-archive-pin", "4" * 64),))
        wrong = StatusProofArchiveVerifier(
            self.store,
            archive_signer_id="offline-status-proof-archive-signer",
            archive_signer_public_key=_public(_key("wrong archive verification key")),
            trust_anchor=self.ctx["trust"],
            additional_forbidden_public_keys=(
                _public(self.ctx["business_key"]),
                _public(self.ctx["attestation_key"]),
            ),
        )
        with self.assertRaises(StatusProofArchiveIntegrityError):
            self._verify(head, verifier=wrong)

    def test_historical_proof_remains_verifiable_under_its_original_pinset(self):
        old_pin = self.ctx["status_pin"]
        next_status_key = _key("round148 archive rotated status key")
        retired = replace(
            old_pin,
            state="REVOKED",
            revoked_at_utc="2026-01-03T00:00:00Z",
        )
        active = StatusAuthorityKeyLifecyclePin(
            provider_id=PROVIDER,
            provider_account_id=ACCOUNT,
            authority_id=AUTHORITY,
            key_id="archive-status-key-v2",
            key_version="versions/2",
            key_epoch=2,
            algorithm="Ed25519",
            public_key=_public(next_status_key),
            max_validity_seconds=300,
            valid_from_utc="2026-01-03T00:00:00Z",
        )
        proposed = StatusAuthorityPinSet(
            provider_id=PROVIDER,
            provider_account_id=ACCOUNT,
            authority_id=AUTHORITY,
            sequence=1,
            previous_digest=self.ctx["genesis"].digest,
            active_key_id=active.key_id,
            keys=(retired, active),
        )
        envelope = build_pinset_update_envelope(
            proposed, self.ctx["update_key"]
        )
        history = dict(self.ctx["history"])
        history["updates"] = [{
            "body": proposed.body(),
            "signature_base64": envelope["signature_base64"],
            "digest": proposed.digest,
            "previous_digest": self.ctx["genesis"].digest,
        }]
        history["head_sequence"] = 1
        history["head_digest"] = proposed.digest
        record = _record(self.ctx, "proof-before-revocation", "5" * 64)
        head = self._append((record,), history=history)
        report, _rows = self._verify(head, history=history)
        self.assertEqual(report.proof_count, 1)

    def test_archived_proof_cannot_claim_a_key_after_its_revocation(self):
        old_pin = self.ctx["status_pin"]
        next_status_key = _key("round148 archive active status key")
        retired = replace(
            old_pin,
            state="REVOKED",
            revoked_at_utc="2026-01-03T00:00:00Z",
        )
        active = StatusAuthorityKeyLifecyclePin(
            provider_id=PROVIDER,
            provider_account_id=ACCOUNT,
            authority_id=AUTHORITY,
            key_id="archive-status-key-v2",
            key_version="versions/2",
            key_epoch=2,
            algorithm="Ed25519",
            public_key=_public(next_status_key),
            max_validity_seconds=300,
            valid_from_utc="2026-01-03T00:00:00Z",
        )
        proposed = StatusAuthorityPinSet(
            provider_id=PROVIDER,
            provider_account_id=ACCOUNT,
            authority_id=AUTHORITY,
            sequence=1,
            previous_digest=self.ctx["genesis"].digest,
            active_key_id=active.key_id,
            keys=(retired, active),
        )
        envelope = build_pinset_update_envelope(proposed, self.ctx["update_key"])
        history = dict(self.ctx["history"])
        history["updates"] = [{
            "body": proposed.body(),
            "signature_base64": envelope["signature_base64"],
            "digest": proposed.digest,
            "previous_digest": self.ctx["genesis"].digest,
        }]
        history["head_sequence"] = 1
        history["head_digest"] = proposed.digest
        record = _record(self.ctx, "proof-falsely-claims-new-pinset", "6" * 64)
        record.status_pinset_sequence = 1
        record.status_pinset_digest = proposed.digest
        with self.assertRaises(StatusProofArchiveIntegrityError):
            self._append((record,), history=history)

    def test_manifest_chain_is_append_only_and_rejects_nonce_reuse(self):
        first = self._append(
            (_record(self.ctx, "proof-chain-1", "7" * 64),),
            batch="archive-batch-1",
        )
        second = self._append(
            (_record(self.ctx, "proof-chain-2", "8" * 64),),
            previous_head=first,
            batch="archive-batch-2",
        )
        report, rows = self._verify(second)
        self.assertEqual(report.generation, 2)
        self.assertEqual(report.manifest_count, 2)
        self.assertEqual(report.proof_count, 2)
        self.assertEqual(len(rows), 2)
        with self.assertRaisesRegex(
            StatusProofArchiveConflictError, "ARCHIVE_CHAIN_DUPLICATE_PROOF_OR_NONCE"
        ):
            self._append(
                (_record(self.ctx, "proof-chain-3", "7" * 64),),
                previous_head=second,
                batch="archive-batch-3",
            )

    def test_archive_requires_external_pinset_checkpoint_to_match_exported_head(self):
        record = _record(self.ctx, "proof-checkpoint-mismatch", "b" * 64)
        wrong_checkpoint = StatusAuthorityPinSetCheckpoint(
            sequence=1,
            digest="c" * 64,
        )
        with self.assertRaisesRegex(
            StatusProofArchiveIntegrityError,
            "ARCHIVE_PINSET_EXTERNAL_CHECKPOINT_MISMATCH",
        ):
            self.writer.append_batch(
                (record,),
                pinset_history=self.ctx["history"],
                archive_batch_id="archive-checkpoint-mismatch",
                created_at_utc="2026-01-02T01:00:00Z",
                retention_policy=self.retention_policy,
                pinset_checkpoint=wrong_checkpoint,
            )
        self.assertEqual(self.store.object_count, 0)

    def test_archive_chain_rejects_pinset_history_fork_between_generations(self):
        def rotated_history(seed: str):
            old_overlap = replace(
                self.ctx["status_pin"],
                state="OVERLAP",
                signing_not_after_utc="2026-01-03T00:00:00Z",
                verification_not_after_utc="2026-01-03T00:05:00Z",
            )
            status_key = _key(seed)
            active = StatusAuthorityKeyLifecyclePin(
                provider_id=PROVIDER,
                provider_account_id=ACCOUNT,
                authority_id=AUTHORITY,
                key_id="archive-status-key-v2",
                key_version="versions/2",
                key_epoch=2,
                algorithm="Ed25519",
                public_key=_public(status_key),
                max_validity_seconds=300,
                valid_from_utc="2026-01-03T00:00:00Z",
            )
            proposed = StatusAuthorityPinSet(
                provider_id=PROVIDER,
                provider_account_id=ACCOUNT,
                authority_id=AUTHORITY,
                sequence=1,
                previous_digest=self.ctx["genesis"].digest,
                active_key_id=active.key_id,
                keys=(old_overlap, active),
            )
            envelope = build_pinset_update_envelope(
                proposed, self.ctx["update_key"]
            )
            history = dict(self.ctx["history"])
            history["updates"] = [{
                "body": proposed.body(),
                "signature_base64": envelope["signature_base64"],
                "digest": proposed.digest,
                "previous_digest": self.ctx["genesis"].digest,
            }]
            history["head_sequence"] = 1
            history["head_digest"] = proposed.digest
            return history

        first_history = rotated_history("archive pinset branch one")
        second_history = rotated_history("archive pinset branch two")
        self.assertNotEqual(
            first_history["head_digest"], second_history["head_digest"]
        )
        first = self._append(
            (_record(self.ctx, "proof-fork-first", "d" * 64),),
            history=first_history,
            batch="archive-fork-first",
        )
        with self.assertRaisesRegex(
            StatusProofArchiveIntegrityError,
            "ARCHIVE_NEW_PINSET_HISTORY_NOT_DESCENDANT_OF_PREVIOUS",
        ):
            self._append(
                (_record(self.ctx, "proof-fork-second", "e" * 64),),
                previous_head=first,
                history=second_history,
                batch="archive-fork-second",
            )
        self.assertEqual(self.store.object_count, 1)

    def test_archive_signer_must_be_separate_from_status_authority(self):
        status_signer = StatusProofArchiveWriter(
            self.store,
            archive_signer_id="misconfigured-status-key-as-archive",
            archive_signing_key=self.ctx["status_key"],
            trust_anchor=self.ctx["trust"],
            additional_forbidden_public_keys=(
                _public(self.ctx["business_key"]),
                _public(self.ctx["attestation_key"]),
            ),
        )
        with self.assertRaisesRegex(
            StatusProofArchivePolicyError, "ARCHIVE_SIGNER_COLLIDES_WITH_STATUS_AUTHORITY_KEY"
        ):
            status_signer.append_batch(
                (_record(self.ctx, "proof-key-collision", "9" * 64),),
                pinset_history=self.ctx["history"],
                archive_batch_id="archive-key-collision",
                created_at_utc="2026-01-02T01:00:00Z",
                retention_policy=self.retention_policy,
                pinset_checkpoint=self._checkpoint(),
            )

    def test_retention_policy_does_not_invent_an_unapproved_expiry(self):
        bad_policy = {
            "policy_id": "not-approved",
            "policy_version": "draft",
            "approval_status": "APPROVED",
            "retain_until_utc": None,
            "legal_hold": False,
        }
        with self.assertRaisesRegex(
            StatusProofArchivePolicyError,
            "APPROVED_RETENTION_REQUIRES_END_OR_LEGAL_HOLD",
        ):
            self.writer.append_batch(
                (_record(self.ctx, "proof-retention", "a" * 64),),
                pinset_history=self.ctx["history"],
                archive_batch_id="archive-retention",
                created_at_utc="2026-01-02T01:00:00Z",
                retention_policy=bad_policy,
                pinset_checkpoint=self._checkpoint(),
            )

    def test_archive_requires_independent_business_and_attestation_key_pins(self):
        with self.assertRaisesRegex(
            StatusProofArchivePolicyError,
            "ARCHIVE_BUSINESS_AND_ATTESTATION_KEY_PINS_REQUIRED",
        ):
            StatusProofArchiveWriter(
                self.store,
                archive_signer_id="archive-without-key-domain-pins",
                archive_signing_key=self.ctx["archive_key"],
                trust_anchor=self.ctx["trust"],
            )


if __name__ == "__main__":
    unittest.main()
