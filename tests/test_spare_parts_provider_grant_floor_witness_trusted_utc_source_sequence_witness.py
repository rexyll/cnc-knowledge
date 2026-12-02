from __future__ import annotations

import hashlib
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_trusted_time import (
    TrustedTimeEvidenceVerifier,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_time_issuer import (
    SQLiteTrustedTimeEvidenceIssuer,
    TrustedTimeIssuerConflict,
    TrustedTimeIssuerIntegrityError,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_attestation import (
    DeterministicSignedTrustedUtcSource,
    TrustedUtcSourceTrustPin,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness import (
    AnchoredTrustedTimeEvidenceIssuer,
    InMemoryTrustedUtcSourceSequenceCheckpointWitness,
    TrustedUtcSourceSequenceCheckpoint,
    TrustedUtcSourceSequenceWitnessBootstrapRequired,
    TrustedUtcSourceSequenceWitnessConflict,
    TrustedUtcSourceSequenceWitnessIntegrityError,
    TrustedUtcSourceSequenceWitnessRollbackDetected,
    TrustedUtcSourceSequenceWitnessUnavailable,
)

AUTHORITY_ID = "round138-time-issuer"
CLUSTER_ID = "round138-time-cluster"
KEY_ID = "round138-time-key"
SCOPE = {"system_id": "cnc-cell-round138", "environment": "synthetic"}
SOURCE_ID = "disciplined-clock-round138"
TRUSTED_NOW = "2026-12-02T12:00:00Z"
SOURCE_VALID_UNTIL = "2026-12-02T12:00:20Z"


def _key(seed: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(seed.encode()).digest())


def _public_bytes(key: Ed25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )


class TrustedUtcSourceSequenceWitnessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.database = self.directory / "trusted-time-issuer.sqlite3"
        self.issuer_key = _key("round138-issuer-signing-key")
        self.source_key = _key("round138-source-signing-key")
        self.source_pin = TrustedUtcSourceTrustPin(
            source_id=SOURCE_ID,
            authority_id="round138-source-authority",
            authority_epoch=1,
            cluster_id="round138-source-cluster",
            key_id="round138-source-key",
            trust_revision=1,
            public_key=_public_bytes(self.source_key),
        )
        self.source = self._source()
        self.issuer = self._new_issuer(self.database)
        self.witness = InMemoryTrustedUtcSourceSequenceCheckpointWitness()
        self.anchored = self._anchored()

    def tearDown(self):
        self.temp.cleanup()

    def _source(self, *, sequence_override=None):
        source = DeterministicSignedTrustedUtcSource(
            trust_pin=self.source_pin,
            signing_key=self.source_key,
            trusted_now_utc=TRUSTED_NOW,
            valid_until_utc=SOURCE_VALID_UNTIL,
        )
        source.sequence_override = sequence_override
        return source

    def _new_issuer(self, database, *, source=None, key=None):
        return SQLiteTrustedTimeEvidenceIssuer(
            database,
            authority_id=AUTHORITY_ID,
            authority_epoch=1,
            cluster_id=CLUSTER_ID,
            key_id=KEY_ID,
            trust_revision=1,
            signing_key=key or self.issuer_key,
            trusted_utc_source=source or self.source,
            source_trust_pin=self.source_pin,
            allowed_source_ids={SOURCE_ID},
            allowed_quality_levels={"SYNCHRONIZED", "HOLDOVER"},
            maximum_validity_seconds=30,
            timeout=5.0,
        )

    def _anchored(self, *, issuer=None, witness=None):
        return AnchoredTrustedTimeEvidenceIssuer(
            issuer or self.issuer,
            witness or self.witness,
            witness_id="round138-source-sequence-witness",
            namespace_id="cnc-cell-round138.synthetic",
        )

    def _challenge(self, request_id="round138-request-1", nonce="a" * 64):
        return {
            "format": "cnc-trusted-time-challenge-v1",
            "request_id": request_id,
            "nonce": nonce,
            "scope": dict(SCOPE),
            "audience": "RUNTIME_TRUST_SNAPSHOT_LOAD",
            "maximum_validity_seconds": 30,
        }

    def _bootstrap(self):
        return self.anchored.bootstrap_witness(request_id="round138-bootstrap-001")

    def _verify_response(self, response, expected_sequence):
        verifier = TrustedTimeEvidenceVerifier(
            self.issuer.trust_pin,
            expected_scope=SCOPE,
            maximum_validity_seconds=30,
        )
        from scripts.spare_parts_provider_grant_floor_witness_trusted_time import (
            TrustedTimeChallenge,
        )
        challenge = TrustedTimeChallenge(
            request_id=response["request_id"],
            nonce=response["nonce"],
            system_id=response["system_id"],
            environment=response["environment"],
            audience=response["audience"],
            maximum_validity_seconds=30,
        )
        verified = verifier.verify(response, challenge)
        self.assertEqual(verified.sequence, expected_sequence)
        return verified

    def test_wrapper_requires_explicit_bootstrap_and_has_no_source_side_effect(self):
        with self.assertRaises(TrustedUtcSourceSequenceWitnessBootstrapRequired):
            self.anchored.get_time_evidence(self._challenge())
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)
        self.assertEqual(self.source.calls, 0)
        self.assertIsNone(self.witness.read(
            "round138-source-sequence-witness",
            "cnc-cell-round138.synthetic",
        ))

    def test_issuer_checkpoint_exposes_verified_genesis_and_identity_pins(self):
        checkpoint = self.issuer.get_authenticated_checkpoint()
        self.assertEqual(checkpoint["authority_id"], AUTHORITY_ID)
        self.assertEqual(checkpoint["source_id"], SOURCE_ID)
        self.assertEqual(checkpoint["issuer_sequence"], 0)
        self.assertEqual(checkpoint["source_sequence"], 0)
        typed = TrustedUtcSourceSequenceCheckpoint.from_issuer_checkpoint(
            checkpoint,
            witness_id="witness-round138",
            namespace_id="namespace-round138",
        )
        self.assertEqual(typed.issuer_event_digest, "0" * 64)
        self.assertEqual(typed.source_attestation_digest, "0" * 64)
        self.assertEqual(len(typed.checkpoint_digest), 64)

    def test_bootstrap_is_explicit_zero_state_and_idempotent(self):
        first = self._bootstrap()
        replay = self.anchored.bootstrap_witness(request_id="round138-bootstrap-001")
        self.assertEqual(first, replay)
        self.assertEqual(first.sequence, 1)
        self.assertEqual(first.operation, "BOOTSTRAP")
        self.assertEqual(first.checkpoint.issuer_sequence, 0)
        self.assertEqual(first.checkpoint.source_sequence, 0)
        self.assertEqual(self.source.calls, 0)
        self.assertEqual(
            self.witness.read(first.witness_id, first.namespace_id),
            first,
        )

    def test_bootstrap_cannot_be_reinitialized_with_a_different_request(self):
        self._bootstrap()
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessConflict,
            "ALREADY_BOOTSTRAPPED",
        ):
            self.anchored.bootstrap_witness(request_id="round138-bootstrap-002")

    def test_bootstrap_is_rejected_after_issuer_has_advanced(self):
        self.issuer.get_time_evidence(self._challenge())
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessConflict,
            "PRISTINE_ISSUER",
        ):
            self._bootstrap()
        self.assertIsNone(self.witness.read(
            "round138-source-sequence-witness",
            "cnc-cell-round138.synthetic",
        ))

    def test_first_issuance_is_returned_only_after_checkpoint_acknowledgement(self):
        self._bootstrap()
        response = self.anchored.get_time_evidence(self._challenge())
        self._verify_response(response, 1)
        record = self.witness.read(
            "round138-source-sequence-witness",
            "cnc-cell-round138.synthetic",
        )
        self.assertEqual(record.sequence, 2)
        self.assertEqual(record.operation, "ADVANCE")
        self.assertEqual(record.checkpoint.issuer_sequence, 1)
        self.assertEqual(record.checkpoint.source_sequence, 1)
        self.assertEqual(
            record.checkpoint.checkpoint_digest,
            TrustedUtcSourceSequenceCheckpoint.from_issuer_checkpoint(
                self.issuer.get_authenticated_checkpoint(),
                witness_id=record.witness_id,
                namespace_id=record.namespace_id,
            ).checkpoint_digest,
        )

    def test_exact_client_replay_does_not_consume_source_or_witness_sequence(self):
        self._bootstrap()
        challenge = self._challenge()
        first = self.anchored.get_time_evidence(challenge)
        record = self.witness.read(
            "round138-source-sequence-witness",
            "cnc-cell-round138.synthetic",
        )
        source_calls = self.source.calls
        replay = self.anchored.get_time_evidence(challenge)
        after = self.witness.read(record.witness_id, record.namespace_id)
        self.assertEqual(first, replay)
        self.assertEqual(after, record)
        self.assertEqual(self.source.calls, source_calls)
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 1)

    def test_each_new_issuer_event_advances_the_witness_chain_once(self):
        self._bootstrap()
        first = self.anchored.get_time_evidence(self._challenge("round138-1", "1" * 64))
        second = self.anchored.get_time_evidence(self._challenge("round138-2", "2" * 64))
        self._verify_response(first, 1)
        self._verify_response(second, 2)
        record = self.witness.read(
            "round138-source-sequence-witness",
            "cnc-cell-round138.synthetic",
        )
        self.assertEqual(record.sequence, 3)
        self.assertEqual(record.checkpoint.issuer_sequence, 2)
        self.assertEqual(record.checkpoint.source_sequence, 2)

    def test_witness_read_outage_causes_zero_issuer_and_source_side_effects(self):
        self._bootstrap()
        self.witness.unavailable = True
        with self.assertRaises(TrustedUtcSourceSequenceWitnessUnavailable):
            self.anchored.get_time_evidence(self._challenge())
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)
        self.assertEqual(self.source.calls, 0)

    def test_unknown_advance_before_commit_is_recovered_on_exact_retry(self):
        self._bootstrap()
        challenge = self._challenge()
        self.witness.fail_next_advance = True
        with self.assertRaises(TrustedUtcSourceSequenceWitnessUnavailable):
            self.anchored.get_time_evidence(challenge)
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 1)
        self.assertEqual(
            self.witness.read(
                "round138-source-sequence-witness",
                "cnc-cell-round138.synthetic",
            ).sequence,
            1,
        )
        calls_before_retry = self.source.calls
        response = self.anchored.get_time_evidence(challenge)
        self._verify_response(response, 1)
        self.assertEqual(self.source.calls, calls_before_retry)
        self.assertEqual(
            self.witness.read(
                "round138-source-sequence-witness",
                "cnc-cell-round138.synthetic",
            ).sequence,
            2,
        )

    def test_lost_advance_response_after_commit_is_reconciled_by_exact_retry(self):
        self._bootstrap()
        challenge = self._challenge()
        self.witness.lose_next_advance_response = True
        with self.assertRaises(TrustedUtcSourceSequenceWitnessUnavailable):
            self.anchored.get_time_evidence(challenge)
        calls_before_retry = self.source.calls
        witnessed = self.witness.read(
            "round138-source-sequence-witness",
            "cnc-cell-round138.synthetic",
        )
        self.assertEqual(witnessed.checkpoint.issuer_sequence, 1)
        response = self.anchored.get_time_evidence(challenge)
        self._verify_response(response, 1)
        self.assertEqual(self.source.calls, calls_before_retry)
        self.assertEqual(
            self.witness.read(witnessed.witness_id, witnessed.namespace_id),
            witnessed,
        )

    def test_pending_single_issuer_commit_is_anchored_before_next_new_operation(self):
        self._bootstrap()
        self.witness.fail_next_advance = True
        with self.assertRaises(TrustedUtcSourceSequenceWitnessUnavailable):
            self.anchored.get_time_evidence(self._challenge("round138-pending", "3" * 64))
        response = self.anchored.get_time_evidence(
            self._challenge("round138-following", "4" * 64)
        )
        self._verify_response(response, 2)
        record = self.witness.read(
            "round138-source-sequence-witness",
            "cnc-cell-round138.synthetic",
        )
        self.assertEqual(record.sequence, 3)
        self.assertEqual(record.checkpoint.issuer_sequence, 2)
        self.assertEqual(self.source.calls, 2)

    def test_common_snapshot_database_rollback_is_rejected_against_witness(self):
        self._bootstrap()
        snapshot = self.directory / "issuer-genesis.sqlite3"
        source_db = sqlite3.connect(self.database)
        target_db = sqlite3.connect(snapshot)
        try:
            source_db.backup(target_db)
        finally:
            target_db.close()
            source_db.close()

        self.anchored.get_time_evidence(self._challenge())
        rolled_back_source = self._source()
        rolled_back_issuer = self._new_issuer(snapshot, source=rolled_back_source)
        rolled_back_wrapper = self._anchored(issuer=rolled_back_issuer)
        with self.assertRaises(TrustedUtcSourceSequenceWitnessRollbackDetected):
            rolled_back_wrapper.get_time_evidence(
                self._challenge("round138-after-rollback", "5" * 64)
            )
        self.assertEqual(rolled_back_source.calls, 0)
        self.assertEqual(rolled_back_issuer.get_sequence_for_test_only(), 0)

    def test_more_than_one_unwitnessed_issuer_event_requires_manual_reconciliation(self):
        self._bootstrap()
        self.issuer.get_time_evidence(self._challenge("round138-unanchored-1", "6" * 64))
        self.issuer.get_time_evidence(self._challenge("round138-unanchored-2", "7" * 64))
        source_calls = self.source.calls
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "MORE_THAN_ONE",
        ):
            self.anchored.get_time_evidence(
                self._challenge("round138-unanchored-3", "8" * 64)
            )
        self.assertEqual(self.source.calls, source_calls)

    def test_witness_identity_pins_cannot_change_during_advance(self):
        bootstrap = self._bootstrap()
        self.issuer.get_time_evidence(self._challenge())
        checkpoint = TrustedUtcSourceSequenceCheckpoint.from_issuer_checkpoint(
            self.issuer.get_authenticated_checkpoint(),
            witness_id=bootstrap.witness_id,
            namespace_id=bootstrap.namespace_id,
        )
        changed = replace(checkpoint, issuer_key_id="rotated-issuer-key")
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessConflict,
            "PINNED_IDENTITY_CHANGED",
        ):
            self.witness.advance(
                changed,
                expected_sequence=bootstrap.sequence,
                expected_record_digest=bootstrap.record_digest,
                request_id="round138-identity-change",
            )

    def test_checkpoint_predecessor_digest_mismatch_is_rejected(self):
        bootstrap = self._bootstrap()
        self.issuer.get_time_evidence(self._challenge())
        checkpoint = TrustedUtcSourceSequenceCheckpoint.from_issuer_checkpoint(
            self.issuer.get_authenticated_checkpoint(),
            witness_id=bootstrap.witness_id,
            namespace_id=bootstrap.namespace_id,
        )
        changed = replace(checkpoint, issuer_previous_event_digest="f" * 64)
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessConflict,
            "NOT_A_MONOTONIC_SUCCESSOR",
        ):
            self.witness.advance(
                changed,
                expected_sequence=bootstrap.sequence,
                expected_record_digest=bootstrap.record_digest,
                request_id="round138-bad-predecessor",
            )

    def test_source_sequence_must_advance_even_when_issuer_sequence_advances(self):
        self._bootstrap()
        self.anchored.get_time_evidence(self._challenge("round138-source-seq-1", "9" * 64))
        self.source.sequence_override = 1
        with self.assertRaisesRegex(
            TrustedTimeIssuerConflict,
            "SOURCE_SEQUENCE_DUPLICATE_OR_REGRESSED",
        ):
            self.anchored.get_time_evidence(
                self._challenge("round138-source-seq-repeat", "b" * 64)
            )
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 1)
        self.assertEqual(
            self.witness.read(
                "round138-source-sequence-witness",
                "cnc-cell-round138.synthetic",
            ).checkpoint.issuer_sequence,
            1,
        )

    def test_witness_cas_rejects_a_stale_expected_head(self):
        bootstrap = self._bootstrap()
        self.anchored.get_time_evidence(self._challenge())
        checkpoint = TrustedUtcSourceSequenceCheckpoint.from_issuer_checkpoint(
            self.issuer.get_authenticated_checkpoint(),
            witness_id=bootstrap.witness_id,
            namespace_id=bootstrap.namespace_id,
        )
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessConflict,
            "EXPECTED_HEAD_MISMATCH",
        ):
            self.witness.advance(
                checkpoint,
                expected_sequence=bootstrap.sequence,
                expected_record_digest=bootstrap.record_digest,
                request_id="round138-stale-cas",
            )

    def test_witness_request_id_exact_replay_and_payload_conflict(self):
        bootstrap = self._bootstrap()
        self.issuer.get_time_evidence(self._challenge())
        checkpoint = TrustedUtcSourceSequenceCheckpoint.from_issuer_checkpoint(
            self.issuer.get_authenticated_checkpoint(),
            witness_id=bootstrap.witness_id,
            namespace_id=bootstrap.namespace_id,
        )
        first = self.witness.advance(
            checkpoint,
            expected_sequence=bootstrap.sequence,
            expected_record_digest=bootstrap.record_digest,
            request_id="round138-manual-cas",
        )
        replay = self.witness.advance(
            checkpoint,
            expected_sequence=bootstrap.sequence,
            expected_record_digest=bootstrap.record_digest,
            request_id="round138-manual-cas",
        )
        self.assertEqual(first, replay)
        self.issuer.get_time_evidence(self._challenge("round138-next", "c" * 64))
        next_checkpoint = TrustedUtcSourceSequenceCheckpoint.from_issuer_checkpoint(
            self.issuer.get_authenticated_checkpoint(),
            witness_id=bootstrap.witness_id,
            namespace_id=bootstrap.namespace_id,
        )
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessConflict,
            "REQUEST_ID_REUSE",
        ):
            self.witness.advance(
                next_checkpoint,
                expected_sequence=first.sequence,
                expected_record_digest=first.record_digest,
                request_id="round138-manual-cas",
            )

    def test_witness_record_digest_tampering_fails_closed_on_read(self):
        bootstrap = self._bootstrap()
        object.__setattr__(bootstrap, "record_digest", "f" * 64)
        with self.assertRaises(TrustedUtcSourceSequenceWitnessIntegrityError):
            self.anchored.get_time_evidence(self._challenge())
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)
        self.assertEqual(self.source.calls, 0)

    def test_issuer_authenticated_checkpoint_revalidates_persisted_head(self):
        self.issuer.get_time_evidence(self._challenge())
        db = sqlite3.connect(self.database)
        try:
            db.execute(
                "UPDATE trusted_time_issuer_head SET source_sequence=0 WHERE singleton=1"
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaises(TrustedTimeIssuerIntegrityError):
            self.issuer.get_authenticated_checkpoint()

    def test_checkpoint_mapping_rejects_missing_or_extra_fields(self):
        checkpoint = self.issuer.get_authenticated_checkpoint()
        with self.assertRaises(TrustedUtcSourceSequenceWitnessIntegrityError):
            TrustedUtcSourceSequenceCheckpoint.from_issuer_checkpoint(
                {**checkpoint, "untrusted_extra": True},
                witness_id="witness-round138",
                namespace_id="namespace-round138",
            )
        with self.assertRaises(TrustedUtcSourceSequenceWitnessIntegrityError):
            TrustedUtcSourceSequenceCheckpoint.from_issuer_checkpoint(
                {key: value for key, value in checkpoint.items() if key != "source_pin_sha256"},
                witness_id="witness-round138",
                namespace_id="namespace-round138",
            )


if __name__ == "__main__":
    unittest.main()
