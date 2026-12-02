from __future__ import annotations

import base64
import hashlib
import re
import time
import unittest
from dataclasses import FrozenInstanceError
from unittest.mock import patch

import rfc8785
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_trusted_time import (
    TrustedTimeAuthorityTrustPin,
    TrustedTimeChallenge,
    TrustedTimeEvidenceClient,
    TrustedTimeEvidenceIntegrityError,
    TrustedTimeEvidenceReplayError,
    TrustedTimeEvidenceUnavailable,
    TrustedTimeEvidenceVerifier,
    create_trusted_time_challenge,
)


_TIME_DOMAIN = b"cnc-trusted-time-evidence-v1\x00"
_SCOPE = {"system_id": "cnc-cell-01", "environment": "synthetic"}
_TRUSTED_NOW = "2026-12-02T12:00:00Z"
_VALID_UNTIL = "2026-12-02T12:00:20Z"


def _key(seed: str = "round135-dedicated-time-authority") -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(seed.encode()).digest())


class TrustedTimeEvidenceProtocolTests(unittest.TestCase):
    def setUp(self):
        self.private_key = _key()
        self.pin = TrustedTimeAuthorityTrustPin(
            authority_id="round135-time-authority",
            authority_epoch=1,
            cluster_id="round135-time-cluster",
            key_id="time-key-01",
            trust_revision=1,
            public_key=self.private_key.public_key().public_bytes_raw(),
        )
        self.challenge = TrustedTimeChallenge(
            request_id="time-request-001",
            nonce="a" * 64,
            system_id=_SCOPE["system_id"],
            environment=_SCOPE["environment"],
            audience="RUNTIME_TRUST_SNAPSHOT_LOAD",
            maximum_validity_seconds=30,
        )
        self.verifier = TrustedTimeEvidenceVerifier(
            self.pin,
            expected_scope=_SCOPE,
            maximum_validity_seconds=30,
        )

    @staticmethod
    def _challenge(
        *,
        request_id="time-request-001",
        nonce="a" * 64,
        system_id=_SCOPE["system_id"],
        environment=_SCOPE["environment"],
        audience="RUNTIME_TRUST_SNAPSHOT_LOAD",
        maximum_validity_seconds=30,
    ):
        return TrustedTimeChallenge(
            request_id=request_id,
            nonce=nonce,
            system_id=system_id,
            environment=environment,
            audience=audience,
            maximum_validity_seconds=maximum_validity_seconds,
        )

    def _response(self, challenge=None, *, signing_key=None, **overrides):
        challenge = challenge or self.challenge
        body = {
            "format": "cnc-trusted-time-evidence-v1",
            "authority_id": self.pin.authority_id,
            "authority_epoch": self.pin.authority_epoch,
            "cluster_id": self.pin.cluster_id,
            "key_id": self.pin.key_id,
            "trust_revision": self.pin.trust_revision,
            "request_id": challenge.request_id,
            "nonce": challenge.nonce,
            "system_id": challenge.system_id,
            "environment": challenge.environment,
            "audience": challenge.audience,
            "trusted_now_utc": _TRUSTED_NOW,
            "valid_until_utc": _VALID_UNTIL,
            "sequence": 1,
        }
        body.update(overrides)
        signer = signing_key or self.private_key
        signature = signer.sign(_TIME_DOMAIN + rfc8785.dumps(body))
        return {
            **body,
            "signature_base64": base64.b64encode(signature).decode("ascii"),
        }

    def _verify(self, response, challenge=None, verifier=None):
        return (verifier or self.verifier).verify(
            response, challenge or self.challenge
        )

    def test_preprovisioned_pin_accepts_only_exact_authority_identity(self):
        verified = self._verify(self._response())
        self.assertEqual(verified.authority_id, "round135-time-authority")
        wrong_pin = TrustedTimeAuthorityTrustPin(
            authority_id="untrusted-time-authority",
            authority_epoch=1,
            cluster_id="round135-time-cluster",
            key_id="time-key-01",
            trust_revision=1,
            public_key=self.pin.public_key,
        )
        with self.assertRaisesRegex(TrustedTimeEvidenceIntegrityError, "trust pin mismatch"):
            TrustedTimeEvidenceVerifier(
                wrong_pin, expected_scope=_SCOPE
            ).verify(self._response(), self.challenge)

    def test_challenge_nonce_and_request_id_are_fresh_256_bit_values(self):
        first = create_trusted_time_challenge(
            system_id=_SCOPE["system_id"],
            environment=_SCOPE["environment"],
            audience="ROOT_FLOOR_ADVANCE",
        )
        second = create_trusted_time_challenge(
            system_id=_SCOPE["system_id"],
            environment=_SCOPE["environment"],
            audience="ROOT_FLOOR_RECOVER",
        )
        self.assertRegex(first.nonce, r"^[0-9a-f]{64}$")
        self.assertRegex(second.nonce, r"^[0-9a-f]{64}$")
        self.assertRegex(first.request_id, r"^tte-[0-9a-f]{32}$")
        self.assertRegex(second.request_id, r"^tte-[0-9a-f]{32}$")
        self.assertNotEqual(first.nonce, second.nonce)
        self.assertNotEqual(first.request_id, second.request_id)

    def test_nonce_is_bound_to_outstanding_challenge(self):
        response = self._response(nonce="b" * 64)
        with self.assertRaisesRegex(TrustedTimeEvidenceIntegrityError, "outstanding challenge"):
            self._verify(response)

    def test_request_id_is_bound_to_outstanding_challenge(self):
        response = self._response(request_id="different-request-id")
        with self.assertRaisesRegex(TrustedTimeEvidenceIntegrityError, "outstanding challenge"):
            self._verify(response)

    def test_system_and_environment_scope_are_bound(self):
        for change in (
            {"system_id": "another-cnc-cell"},
            {"environment": "production"},
        ):
            with self.subTest(change=change):
                with self.assertRaisesRegex(TrustedTimeEvidenceIntegrityError, "outstanding challenge"):
                    self._verify(self._response(**change))

    def test_audience_is_bound_to_outstanding_challenge(self):
        response = self._response(audience="ROOT_FLOOR_CATCH_UP")
        with self.assertRaisesRegex(TrustedTimeEvidenceIntegrityError, "outstanding challenge"):
            self._verify(response)

    def test_authority_id_epoch_cluster_key_and_revision_are_pinned(self):
        mutations = (
            {"authority_id": "other-authority"},
            {"authority_epoch": 2},
            {"cluster_id": "other-cluster"},
            {"key_id": "other-key"},
            {"trust_revision": 2},
        )
        for change in mutations:
            with self.subTest(change=change):
                with self.assertRaisesRegex(TrustedTimeEvidenceIntegrityError, "trust pin mismatch"):
                    self._verify(self._response(**change))

    def test_valid_evidence_returns_immutable_result_and_digest(self):
        response = self._response()
        verified = self._verify(response)
        self.assertEqual(verified.trusted_now_utc, _TRUSTED_NOW)
        self.assertEqual(verified.valid_until_utc, _VALID_UNTIL)
        self.assertEqual(verified.sequence, 1)
        self.assertRegex(verified.evidence_digest, r"^[0-9a-f]{64}$")
        with self.assertRaises(FrozenInstanceError):
            verified.trusted_now_utc = "2026-12-02T13:00:00Z"

    def test_signature_tampering_of_time_or_sequence_is_rejected(self):
        original = self._response()
        for field, value in (
            ("trusted_now_utc", "2026-12-02T12:00:01Z"),
            ("valid_until_utc", "2026-12-02T12:00:21Z"),
            ("sequence", 2),
            ("environment", "production"),
        ):
            with self.subTest(field=field):
                tampered = dict(original)
                tampered[field] = value
                expected = (
                    "outstanding challenge"
                    if field == "environment"
                    else "signature is invalid"
                )
                with self.assertRaisesRegex(TrustedTimeEvidenceIntegrityError, expected):
                    self._verify(tampered)

    def test_signature_base64_encoding_is_strict(self):
        response = self._response()
        response["signature_base64"] = "%%%not-base64%%%"
        with self.assertRaises(TrustedTimeEvidenceIntegrityError):
            self._verify(response)

    def test_public_key_must_be_exactly_32_bytes(self):
        with self.assertRaisesRegex(TrustedTimeEvidenceIntegrityError, "exactly 32"):
            TrustedTimeAuthorityTrustPin(
                authority_id="round135-time-authority",
                authority_epoch=1,
                cluster_id="round135-time-cluster",
                key_id="time-key-01",
                trust_revision=1,
                public_key=b"x" * 31,
            )

    def test_timestamp_requires_canonical_utc_seconds(self):
        invalid_values = (
            "2026-12-02T12:00:00+00:00",
            "2026-12-02T12:00:00.000Z",
            "2026-12-02T12:00:00",
            "2026-13-02T12:00:00Z",
        )
        for value in invalid_values:
            with self.subTest(value=value):
                with self.assertRaises(TrustedTimeEvidenceIntegrityError):
                    self._verify(self._response(trusted_now_utc=value))

    def test_evidence_validity_window_must_be_positive(self):
        with self.assertRaisesRegex(TrustedTimeEvidenceIntegrityError, "validity window"):
            self._verify(
                self._response(valid_until_utc="2026-12-02T12:00:00Z")
            )

    def test_evidence_validity_window_cannot_exceed_policy(self):
        with self.assertRaisesRegex(TrustedTimeEvidenceIntegrityError, "maximum"):
            self._verify(
                self._response(valid_until_utc="2026-12-02T12:00:31Z")
            )

    def test_old_signed_response_cannot_be_replayed_for_a_new_challenge(self):
        old_response = self._response()
        new_challenge = self._challenge(
            request_id="time-request-002",
            nonce="c" * 64,
            audience="ROOT_FLOOR_ADVANCE",
        )
        with self.assertRaisesRegex(TrustedTimeEvidenceIntegrityError, "outstanding challenge"):
            self._verify(old_response, new_challenge)

    def test_authority_sequence_must_strictly_increase(self):
        first = self._verify(self._response(sequence=4))
        self.assertEqual(first.sequence, 4)
        for sequence in (4, 3):
            challenge = self._challenge(
                request_id=f"time-sequence-{sequence}",
                nonce=("d" if sequence == 4 else "e") * 64,
                audience="ROOT_FLOOR_RECOVER",
            )
            with self.subTest(sequence=sequence):
                with self.assertRaises(TrustedTimeEvidenceReplayError):
                    self._verify(
                        self._response(challenge, sequence=sequence),
                        challenge,
                    )

    def test_failed_verification_does_not_consume_authority_sequence(self):
        invalid = self._response(sequence=7)
        invalid["signature_base64"] = base64.b64encode(b"z" * 64).decode("ascii")
        with self.assertRaises(TrustedTimeEvidenceIntegrityError):
            self._verify(invalid)
        challenge = self._challenge(
            request_id="time-sequence-valid-after-failure",
            nonce="f" * 64,
            audience="ROOT_FLOOR_ADVANCE",
        )
        verified = self._verify(
            self._response(challenge, sequence=7), challenge
        )
        self.assertEqual(verified.sequence, 7)

    def test_client_fetches_a_fresh_challenge_for_each_operation(self):
        class Provider:
            def __init__(self, outer):
                self.outer = outer
                self.sequence = 0
                self.requests = []

            def get_time_evidence(self, challenge_wire):
                self.requests.append(dict(challenge_wire))
                self.sequence += 1
                challenge = self.outer._challenge(
                    request_id=challenge_wire["request_id"],
                    nonce=challenge_wire["nonce"],
                    system_id=challenge_wire["scope"]["system_id"],
                    environment=challenge_wire["scope"]["environment"],
                    audience=challenge_wire["audience"],
                    maximum_validity_seconds=challenge_wire["maximum_validity_seconds"],
                )
                return self.outer._response(challenge, sequence=self.sequence)

        provider = Provider(self)
        client = TrustedTimeEvidenceClient(
            provider, self.pin, expected_scope=_SCOPE, maximum_validity_seconds=30
        )
        first = client.fetch_verified_time(audience="ROOT_FLOOR_ADVANCE")
        second = client.fetch_verified_time(audience="ROOT_FLOOR_RECOVER")
        self.assertEqual([first.sequence, second.sequence], [1, 2])
        self.assertEqual(len(provider.requests), 2)
        self.assertNotEqual(provider.requests[0]["nonce"], provider.requests[1]["nonce"])
        self.assertNotEqual(provider.requests[0]["request_id"], provider.requests[1]["request_id"])
        self.assertEqual(
            [x["audience"] for x in provider.requests],
            ["ROOT_FLOOR_ADVANCE", "ROOT_FLOOR_RECOVER"],
        )

    def test_provider_failure_is_explicit_and_never_falls_back_to_wall_clock(self):
        class FailedProvider:
            def get_time_evidence(self, challenge):
                raise RuntimeError("time authority offline")

        client = TrustedTimeEvidenceClient(
            FailedProvider(), self.pin, expected_scope=_SCOPE
        )
        with patch("time.time", side_effect=AssertionError("host wall clock fallback used")):
            with self.assertRaises(TrustedTimeEvidenceUnavailable):
                client.fetch_verified_time(audience="ROOT_FLOOR_ADVANCE")

    def test_challenge_can_reduce_maximum_validity_below_client_policy(self):
        challenge = self._challenge(maximum_validity_seconds=5)
        response = self._response(
            challenge,
            valid_until_utc="2026-12-02T12:00:06Z",
        )
        with self.assertRaisesRegex(TrustedTimeEvidenceIntegrityError, "maximum"):
            self._verify(response, challenge)


if __name__ == "__main__":
    unittest.main()
