from __future__ import annotations

import base64
import hashlib
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_attestation import (
    CLAIMS_FORMAT, ENVELOPE_FORMAT, WitnessAttestationError, WitnessAttestationTrustKey,
    sign_witness_attestation, verify_witness_attestation,
)

_WITNESS_ID = "witness-east-1"
_KEY_ID = "witness-signing-2026a"
_NAMESPACE = "/cnc/migration/isolated/round102-attest/"


def _key_pair(seed: bytes = b"round102-witness-key"):
    private = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(seed).digest())
    public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    trust = WitnessAttestationTrustKey(
        witness_id=_WITNESS_ID, key_id=_KEY_ID, public_key=public,
        public_key_sha256=hashlib.sha256(public).hexdigest(), trust_revision=3,
    )
    return private, trust


def _claims(phase: str = "PREPARED", **overrides):
    previous_root, next_root = "1" * 64, "2" * 64
    head = {
        "PREPARED": (4, previous_root, "intent-102"),
        "COMMITTED": (5, next_root, "intent-102"),
        "ABORTED": (4, previous_root, None),
        "FINALIZED": (5, next_root, None),
    }[phase]
    value = {
        "format": CLAIMS_FORMAT, "witness_id": _WITNESS_ID, "namespace_id": _NAMESPACE,
        "intent_id": "intent-102", "intent_sha256": "a" * 64, "phase": phase,
        "previous_sequence": 4, "previous_root_sha256": previous_root,
        "next_sequence": 5, "next_root_sha256": next_root, "operation_id": "operation-102",
        "command_digest_sha256": "b" * 64, "event_sha256": "c" * 64,
        "witness_revision": {"PREPARED": 8, "COMMITTED": 9, "ABORTED": 9, "FINALIZED": 10}[phase],
        "head_sequence": head[0], "head_root_sha256": head[1], "pending_intent_id": head[2],
    }
    value.update(overrides)
    return value


class WitnessAttestationProtocolTests(unittest.TestCase):
    def setUp(self):
        self.private_key, self.trust_key = _key_pair()

    def _signed(self, phase="PREPARED", **overrides):
        return sign_witness_attestation(
            _claims(phase, **overrides), key_id=_KEY_ID, private_key=self.private_key
        )

    def test_valid_attestations_cover_all_four_witness_phases(self):
        for phase in ("PREPARED", "COMMITTED", "ABORTED", "FINALIZED"):
            with self.subTest(phase=phase):
                verified = verify_witness_attestation(
                    self._signed(phase), trust_key=self.trust_key,
                    expected_witness_id=_WITNESS_ID, expected_namespace=_NAMESPACE,
                    expected_intent_id="intent-102", expected_phase=phase,
                    minimum_witness_revision=8,
                )
                self.assertEqual(verified.phase, phase)
                self.assertEqual(verified.namespace_id, _NAMESPACE)
                self.assertEqual(verified.intent_id, "intent-102")
                self.assertEqual(verified.trust_revision, 3)
                self.assertEqual(len(verified.attestation_digest), 64)
                self.assertIsInstance(verified.canonical_envelope, bytes)

    def test_claim_tamper_is_rejected_even_when_envelope_digest_is_recomputed(self):
        envelope = self._signed()
        envelope["attestation"]["operation_id"] = "operation-forged"
        with self.assertRaisesRegex(WitnessAttestationError, "signature verification failed"):
            verify_witness_attestation(envelope, trust_key=self.trust_key)

    def test_signature_tamper_is_rejected(self):
        envelope = self._signed()
        raw = bytearray(base64.b64decode(envelope["signature"]["value_base64"]))
        raw[0] ^= 0x01
        envelope["signature"]["value_base64"] = base64.b64encode(raw).decode("ascii")
        with self.assertRaisesRegex(WitnessAttestationError, "signature verification failed"):
            verify_witness_attestation(envelope, trust_key=self.trust_key)

    def test_unknown_or_wrong_signing_key_is_rejected(self):
        private, _ = _key_pair(b"other-witness-key")
        envelope = sign_witness_attestation(_claims(), key_id="other-key", private_key=private)
        with self.assertRaisesRegex(WitnessAttestationError, "signer identity"):
            verify_witness_attestation(envelope, trust_key=self.trust_key)

    def test_trust_key_fingerprint_mismatch_is_rejected_at_registration(self):
        _, valid = _key_pair()
        with self.assertRaisesRegex(WitnessAttestationError, "fingerprint"):
            WitnessAttestationTrustKey(
                witness_id=valid.witness_id, key_id=valid.key_id, public_key=valid.public_key,
                public_key_sha256="0" * 64, trust_revision=valid.trust_revision,
            )

    def test_signature_verified_but_wrong_external_context_is_rejected(self):
        envelope = self._signed()
        with self.assertRaisesRegex(WitnessAttestationError, "namespace"):
            verify_witness_attestation(
                envelope, trust_key=self.trust_key,
                expected_namespace="/cnc/migration/isolated/another/",
            )
        with self.assertRaisesRegex(WitnessAttestationError, "intent"):
            verify_witness_attestation(
                envelope, trust_key=self.trust_key, expected_intent_id="other-intent"
            )

    def test_minimum_witness_revision_rejects_rollbacked_record(self):
        with self.assertRaisesRegex(WitnessAttestationError, "below the trusted minimum"):
            verify_witness_attestation(
                self._signed(), trust_key=self.trust_key, minimum_witness_revision=9
            )

    def test_duplicate_json_keys_are_rejected_before_signature_verification(self):
        raw = (
            '{"format":"' + ENVELOPE_FORMAT + '","format":"' + ENVELOPE_FORMAT +
            '","attestation":{},"signature":{}}'
        )
        with self.assertRaisesRegex(WitnessAttestationError, "duplicate JSON key"):
            verify_witness_attestation(raw, trust_key=self.trust_key)

    def test_unknown_envelope_and_claim_fields_are_rejected(self):
        envelope = self._signed()
        envelope["unexpected"] = True
        with self.assertRaisesRegex(WitnessAttestationError, "envelope fields"):
            verify_witness_attestation(envelope, trust_key=self.trust_key)
        claims = _claims()
        claims["unreviewed_field"] = "value"
        with self.assertRaisesRegex(WitnessAttestationError, "claim fields"):
            sign_witness_attestation(claims, key_id=_KEY_ID, private_key=self.private_key)

    def test_boolean_and_float_values_are_not_accepted_as_sequence_integers(self):
        for invalid in (True, 4.0, "4"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(WitnessAttestationError):
                    sign_witness_attestation(
                        _claims(previous_sequence=invalid), key_id=_KEY_ID, private_key=self.private_key
                    )

    def test_namespace_must_be_exactly_one_isolated_migration_prefix(self):
        invalid = (
            "/cnc/migration/isolated/", "/cnc/migration/isolated/id/nested/",
            "/cnc/production/provider-grant-floor/", "/cnc/migration/isolated/../",
            "/cnc/migration/isolated/valid/extra/",
        )
        for namespace in invalid:
            with self.subTest(namespace=namespace):
                with self.assertRaises(WitnessAttestationError):
                    sign_witness_attestation(
                        _claims(namespace_id=namespace), key_id=_KEY_ID, private_key=self.private_key
                    )

    def test_phase_must_match_head_and_pending_intent(self):
        invalid = (
            ("PREPARED", {"head_sequence": 5}),
            ("COMMITTED", {"pending_intent_id": None}),
            ("ABORTED", {"pending_intent_id": "intent-102"}),
            ("FINALIZED", {"head_root_sha256": "1" * 64}),
        )
        for phase, overrides in invalid:
            with self.subTest(phase=phase):
                with self.assertRaisesRegex(WitnessAttestationError, "phase does not match"):
                    sign_witness_attestation(
                        _claims(phase, **overrides), key_id=_KEY_ID, private_key=self.private_key
                    )

    def test_sequence_must_advance_by_exactly_one(self):
        with self.assertRaisesRegex(WitnessAttestationError, "exactly previous_sequence"):
            sign_witness_attestation(
                _claims(next_sequence=6), key_id=_KEY_ID, private_key=self.private_key
            )

    def test_trust_key_cannot_be_reused_across_witness_identities(self):
        envelope = sign_witness_attestation(
            _claims(witness_id="witness-west-2"), key_id=_KEY_ID, private_key=self.private_key
        )
        with self.assertRaisesRegex(WitnessAttestationError, "signer identity"):
            verify_witness_attestation(envelope, trust_key=self.trust_key)

    def test_canonical_digest_is_stable_for_equivalent_json_object_order(self):
        envelope = self._signed("FINALIZED")
        reordered = {
            "signature": dict(envelope["signature"]),
            "attestation": dict(reversed(list(envelope["attestation"].items()))),
            "format": envelope["format"],
        }
        first = verify_witness_attestation(envelope, trust_key=self.trust_key)
        second = verify_witness_attestation(reordered, trust_key=self.trust_key)
        self.assertEqual(first.attestation_digest, second.attestation_digest)
        self.assertEqual(first.canonical_envelope, second.canonical_envelope)


if __name__ == "__main__":
    unittest.main()
