from __future__ import annotations

import hashlib
import unittest
from dataclasses import FrozenInstanceError

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_attestation import (
    TrustedUtcSourceAttestationError,
    TrustedUtcSourceChallenge,
    TrustedUtcSourceTrustPin,
    create_trusted_utc_source_challenge,
    sign_trusted_utc_source_attestation,
    verify_trusted_utc_source_attestation,
)


SOURCE_ID = "round137-source-a"
ISSUER_ID = "round137-issuer"
TRUSTED_NOW = "2026-12-02T12:00:00Z"
VALID_UNTIL = "2026-12-02T12:00:20Z"
QUALITY = frozenset({"SYNCHRONIZED", "HOLDOVER"})


def _key(seed: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(seed.encode()).digest())


def _public_bytes(key: Ed25519PrivateKey) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return key.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )


class TrustedUtcSourceAttestationTests(unittest.TestCase):
    def setUp(self):
        self.private_key = _key("round137-source-a-private-key")
        self.pin = TrustedUtcSourceTrustPin(
            source_id=SOURCE_ID,
            authority_id="round137-source-authority",
            authority_epoch=2,
            cluster_id="round137-source-cluster",
            key_id="round137-source-key",
            trust_revision=3,
            public_key=_public_bytes(self.private_key),
        )
        self.challenge = self._challenge()
        self.attestation = self._sign()

    def _challenge(self, **overrides):
        values = {
            "trust_pin": self.pin,
            "issuer_id": ISSUER_ID,
            "issuer_epoch": 1,
            "issuer_cluster_id": "round137-issuer-cluster",
            "issuer_key_id": "round137-issuer-key",
            "issuer_trust_revision": 4,
            "client_request_id": "client-request-001",
            "client_nonce": "a" * 64,
            "system_id": "cnc-cell-001",
            "environment": "synthetic",
            "audience": "RUNTIME_TRUST_SNAPSHOT_LOAD",
            "maximum_validity_seconds": 30,
        }
        values.update(overrides)
        return create_trusted_utc_source_challenge(**values)

    def _sign(
        self,
        challenge=None,
        *,
        signing_key=None,
        sequence=17,
        quality="SYNCHRONIZED",
        trusted_now=TRUSTED_NOW,
        valid_until=VALID_UNTIL,
    ):
        return sign_trusted_utc_source_attestation(
            challenge or self.challenge,
            trust_pin=self.pin,
            signing_key=signing_key or self.private_key,
            source_sequence=sequence,
            quality_level=quality,
            trusted_now_utc=trusted_now,
            valid_until_utc=valid_until,
        )

    def _verify(self, attestation=None, pin=None, challenge=None, allowed=QUALITY):
        return verify_trusted_utc_source_attestation(
            attestation or self.attestation,
            pin or self.pin,
            challenge or self.challenge,
            allowed_quality_levels=allowed,
        )

    def test_valid_pinned_source_attestation_returns_immutable_verified_evidence(self):
        evidence = self._verify()
        self.assertEqual(evidence.source_id, SOURCE_ID)
        self.assertEqual(evidence.source_sequence, 17)
        self.assertEqual(evidence.client_request_id, "client-request-001")
        self.assertEqual(evidence.audience, "RUNTIME_TRUST_SNAPSHOT_LOAD")
        self.assertEqual(len(evidence.evidence_digest), 64)
        with self.assertRaises(FrozenInstanceError):
            evidence.source_sequence = 18

    def test_wrong_source_identity_or_trust_revision_is_rejected(self):
        changed_values = (
            {"source_id": "different-source"},
            {"authority_id": "different-authority"},
            {"authority_epoch": self.pin.authority_epoch + 1},
            {"cluster_id": "different-cluster"},
            {"key_id": "different-key"},
            {"trust_revision": self.pin.trust_revision + 1},
        )
        for change in changed_values:
            with self.subTest(change=change):
                pin_values = {
                    "source_id": self.pin.source_id,
                    "authority_id": self.pin.authority_id,
                    "authority_epoch": self.pin.authority_epoch,
                    "cluster_id": self.pin.cluster_id,
                    "key_id": self.pin.key_id,
                    "trust_revision": self.pin.trust_revision,
                    "public_key": self.pin.public_key,
                }
                pin_values.update(change)
                changed_pin = TrustedUtcSourceTrustPin(**pin_values)
                with self.assertRaisesRegex(TrustedUtcSourceAttestationError, "TRUST_PIN_MISMATCH"):
                    self._verify(pin=changed_pin)

    def test_changed_pinned_public_key_rejects_attestation_signature(self):
        wrong_key_pin = TrustedUtcSourceTrustPin(
            source_id=SOURCE_ID,
            authority_id=self.pin.authority_id,
            authority_epoch=self.pin.authority_epoch,
            cluster_id=self.pin.cluster_id,
            key_id=self.pin.key_id,
            trust_revision=self.pin.trust_revision,
            public_key=_public_bytes(_key("round137-unpinned-key")),
        )
        with self.assertRaisesRegex(TrustedUtcSourceAttestationError, "SIGNATURE_INVALID"):
            self._verify(pin=wrong_key_pin)

    def test_validly_encoded_but_tampered_payload_fails_ed25519_verification(self):
        tampered = dict(self.attestation)
        tampered["quality_level"] = "HOLDOVER"
        with self.assertRaisesRegex(TrustedUtcSourceAttestationError, "SIGNATURE_INVALID"):
            self._verify(attestation=tampered)

    def test_noncanonical_or_invalid_signature_base64_is_rejected(self):
        tampered = dict(self.attestation)
        tampered["signature_base64"] = "not-base64!"
        with self.assertRaisesRegex(TrustedUtcSourceAttestationError, "SIGNATURE_INVALID"):
            self._verify(attestation=tampered)

    def test_missing_or_extra_attestation_fields_are_rejected(self):
        missing = dict(self.attestation)
        missing.pop("source_nonce")
        extra = dict(self.attestation)
        extra["unrecognized"] = "value"
        with self.assertRaisesRegex(TrustedUtcSourceAttestationError, "FIELDS_MISMATCH"):
            self._verify(attestation=missing)
        with self.assertRaisesRegex(TrustedUtcSourceAttestationError, "FIELDS_MISMATCH"):
            self._verify(attestation=extra)

    def test_fresh_source_challenges_use_distinct_source_request_ids_and_nonces(self):
        first = self._challenge()
        second = self._challenge()
        self.assertNotEqual(first.source_request_id, second.source_request_id)
        self.assertNotEqual(first.source_nonce, second.source_nonce)
        self.assertEqual(len(first.source_nonce), 64)
        self.assertEqual(len(second.source_nonce), 64)

    def test_replayed_attestation_against_a_fresh_source_challenge_is_rejected(self):
        fresh = self._challenge()
        with self.assertRaisesRegex(TrustedUtcSourceAttestationError, "CHALLENGE_MISMATCH"):
            self._verify(challenge=fresh)

    def test_client_request_nonce_and_system_environment_scope_are_bound(self):
        cases = (
            {"client_request_id": "other-client-request"},
            {"client_nonce": "b" * 64},
            {"system_id": "other-system"},
            {"environment": "production"},
        )
        for values in cases:
            with self.subTest(values=values):
                challenge = self._challenge(**values)
                with self.assertRaisesRegex(TrustedUtcSourceAttestationError, "CHALLENGE_MISMATCH"):
                    self._verify(challenge=challenge)

    def test_audience_and_maximum_validity_are_bound_to_source_challenge(self):
        for values in (
            {"audience": "ROOT_FLOOR_ADVANCE"},
            {"maximum_validity_seconds": 10},
            {"issuer_id": "different-issuer"},
            {"issuer_epoch": 2},
            {"issuer_cluster_id": "different-issuer-cluster"},
            {"issuer_key_id": "different-issuer-key"},
            {"issuer_trust_revision": 5},
        ):
            with self.subTest(values=values):
                with self.assertRaisesRegex(TrustedUtcSourceAttestationError, "CHALLENGE_MISMATCH"):
                    self._verify(challenge=self._challenge(**values))

    def test_quality_must_be_in_the_explicit_allowlist(self):
        with self.assertRaisesRegex(TrustedUtcSourceAttestationError, "QUALITY_NOT_ALLOWED"):
            self._verify(allowed=frozenset({"HOLDOVER"}))

    def test_source_validity_window_must_be_positive_and_within_challenge_limit(self):
        expired = self._sign(valid_until=TRUSTED_NOW)
        excessive = self._sign(valid_until="2026-12-02T12:00:31Z")
        with self.assertRaisesRegex(TrustedUtcSourceAttestationError, "VALIDITY_WINDOW_INVALID"):
            self._verify(attestation=expired)
        with self.assertRaisesRegex(TrustedUtcSourceAttestationError, "VALIDITY_WINDOW_INVALID"):
            self._verify(attestation=excessive)

    def test_signer_must_hold_the_private_key_matching_the_out_of_band_pin(self):
        with self.assertRaisesRegex(TrustedUtcSourceAttestationError, "DOES_NOT_MATCH_PIN"):
            self._sign(signing_key=_key("round137-different-signing-key"))

    def test_source_sequence_must_be_a_positive_integer(self):
        with self.assertRaisesRegex(TrustedUtcSourceAttestationError, "SOURCE_SEQUENCE_INVALID"):
            sign_trusted_utc_source_attestation(
                self.challenge,
                trust_pin=self.pin,
                signing_key=self.private_key,
                source_sequence=0,
                quality_level="SYNCHRONIZED",
                trusted_now_utc=TRUSTED_NOW,
                valid_until_utc=VALID_UNTIL,
            )


if __name__ == "__main__":
    unittest.main()
