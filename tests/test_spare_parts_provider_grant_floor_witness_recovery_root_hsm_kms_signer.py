from __future__ import annotations

import base64
import hashlib
import json
import unittest
from dataclasses import replace

import rfc8785
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_signer import (
    AttestationAuthorityPin,
    Ed25519SigningKeyAttestationVerifier,
    HsmKmsAttestationError,
    HsmKmsKeyPinError,
    HsmKmsProviderOutcomeUnknown,
    HsmKmsProviderSignatureError,
    HsmKmsProviderUnavailable,
    HsmKmsSigningError,
    NonExportableEd25519HsmKmsSigningAdapter,
    ProviderKeyMetadata,
    ProviderSignature,
    SigningKeyPin,
    signing_key_attestation_digest,
    signing_key_attestation_signing_bytes,
)

TRUSTED_NOW = "2026-12-03T05:00:00Z"


def _private(seed: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(
        hashlib.sha256(seed.encode("utf-8")).digest()
    )


def _public(key: Ed25519PrivateKey) -> bytes:
    from cryptography.hazmat.primitives import serialization

    return key.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )


class SyntheticHsmKmsProvider:
    """Test-only software Fake; it is not a hardware security boundary."""

    def __init__(self, private_key, metadata):
        self.private_key = private_key
        self.metadata = metadata
        self.metadata_calls = 0
        self.sign_calls = 0
        self.sign_error = None
        self.signature_override = None
        self.response_overrides = {}

    def get_key_metadata(self, key_ref):
        self.metadata_calls += 1
        self.last_key_ref = key_ref
        return self.metadata

    def sign(self, key_ref, message, *, operation_id):
        self.sign_calls += 1
        self.last_sign_key_ref = key_ref
        self.last_message = message
        self.last_operation_id = operation_id
        if self.sign_error is not None:
            raise self.sign_error
        signature = (
            self.private_key.sign(message)
            if self.signature_override is None
            else self.signature_override
        )
        values = {
            "provider_id": self.metadata.provider_id,
            "provider_account_id": self.metadata.provider_account_id,
            "key_id": self.metadata.key_id,
            "key_version": self.metadata.key_version,
            "algorithm": self.metadata.algorithm,
            "key_epoch": self.metadata.key_epoch,
            "operation_id": operation_id,
            "signature": signature,
        }
        values.update(self.response_overrides)
        return ProviderSignature(**values)


class HsmKmsNonExportableSigningAdapterTests(unittest.TestCase):
    def setUp(self):
        self.signing_private = _private("round143 signing key")
        self.attestation_private = _private("round143 attestation authority")
        self.pin = SigningKeyPin(
            provider_id="synthetic-kms-provider",
            provider_account_id="synthetic-account-17",
            key_id="recovery-root-signing-key",
            key_version="versions/7",
            algorithm="Ed25519",
            public_key=_public(self.signing_private),
            key_epoch=7,
            protection_class="KMS",
            attestation_authority_id="synthetic-key-attestation-authority",
        )
        self.authority_pin = AttestationAuthorityPin(
            authority_id="synthetic-key-attestation-authority",
            public_key=_public(self.attestation_private),
        )
        self.verifier = Ed25519SigningKeyAttestationVerifier(
            max_validity_seconds=86_400
        )
        self.attestation_body = self._attestation_body()
        self.envelope = self._attestation_envelope(self.attestation_body)
        self.metadata = ProviderKeyMetadata(
            provider_id=self.pin.provider_id,
            provider_account_id=self.pin.provider_account_id,
            key_id=self.pin.key_id,
            key_version=self.pin.key_version,
            algorithm=self.pin.algorithm,
            public_key=self.pin.public_key,
            key_epoch=self.pin.key_epoch,
            protection_class=self.pin.protection_class,
            attestation_envelope=self.envelope,
        )
        self.provider = SyntheticHsmKmsProvider(
            self.signing_private, self.metadata
        )
        self.adapter = self._adapter()

    def _attestation_body(self, **overrides):
        body = {
            "format": "cnc-hsm-kms-ed25519-key-attestation-v1",
            "attestation_id": "synthetic-attestation-0007",
            "authority_id": self.pin.attestation_authority_id,
            "provider_id": self.pin.provider_id,
            "provider_account_id": self.pin.provider_account_id,
            "key_id": self.pin.key_id,
            "key_version": self.pin.key_version,
            "algorithm": self.pin.algorithm,
            "public_key_sha256": self.pin.public_key_sha256,
            "key_epoch": self.pin.key_epoch,
            "protection_class": self.pin.protection_class,
            "private_key_exportable": False,
            "key_usage": ["SIGN"],
            "issued_at_utc": "2026-12-03T04:55:00Z",
            "not_before_utc": "2026-12-03T04:55:00Z",
            "expires_at_utc": "2026-12-03T05:30:00Z",
        }
        body.update(overrides)
        return body

    def _attestation_envelope(self, body, *, valid_signature=True):
        signature = self.attestation_private.sign(
            signing_key_attestation_signing_bytes(body)
        )
        if not valid_signature:
            signature = b"x" * 64
        return {
            "body": body,
            "signature_base64": base64.b64encode(signature).decode("ascii"),
        }

    def _adapter(
        self,
        *,
        provider=None,
        key_pin=None,
        authority_pin=None,
        verifier=None,
        max_message_bytes=1_048_576,
    ):
        return NonExportableEd25519HsmKmsSigningAdapter(
            provider=self.provider if provider is None else provider,
            key_ref="kms://synthetic/project/recovery-root/key/7",
            key_pin=self.pin if key_pin is None else key_pin,
            attestation_authority_pin=(
                self.authority_pin if authority_pin is None else authority_pin
            ),
            attestation_verifier=self.verifier if verifier is None else verifier,
            max_message_bytes=max_message_bytes,
        )

    def _replace_metadata(self, **overrides):
        self.provider.metadata = replace(self.metadata, **overrides)

    def _resign_attestation(self, **body_overrides):
        body = self._attestation_body(**body_overrides)
        self.provider.metadata = replace(
            self.metadata,
            attestation_envelope=self._attestation_envelope(body),
        )

    def test_valid_provider_signature_is_verified_against_pinned_public_key(self):
        message = b"round143 recovery-root canonical record"
        result = self.adapter.sign(
            message,
            operation_id="operation-143-001",
            trusted_now_utc=TRUSTED_NOW,
        )
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        Ed25519PublicKey.from_public_bytes(self.pin.public_key).verify(
            result.signature, message
        )
        self.assertEqual(result.key_id, self.pin.key_id)
        self.assertEqual(result.key_epoch, 7)
        self.assertEqual(result.message_sha256, hashlib.sha256(message).hexdigest())
        self.assertTrue(result.attestation_verified)
        self.assertTrue(result.cryptographic_signature_verified)
        self.assertEqual(self.provider.metadata_calls, 1)
        self.assertEqual(self.provider.sign_calls, 1)

    def test_adapter_passes_exact_message_and_stable_operation_id_to_provider(self):
        message = b"exact bytes must not be transformed"
        self.adapter.sign(
            message,
            operation_id="round143-request-2",
            trusted_now_utc=TRUSTED_NOW,
        )
        self.assertEqual(self.provider.last_message, message)
        self.assertEqual(self.provider.last_operation_id, "round143-request-2")
        self.assertEqual(self.provider.last_key_ref, self.provider.last_sign_key_ref)

    def test_provider_identity_mismatch_fails_before_signing(self):
        self._replace_metadata(provider_id="other-provider")
        with self.assertRaisesRegex(HsmKmsKeyPinError, "provider_id"):
            self.adapter.sign(b"x", operation_id="op-3", trusted_now_utc=TRUSTED_NOW)
        self.assertEqual(self.provider.sign_calls, 0)

    def test_provider_account_mismatch_fails_before_signing(self):
        self._replace_metadata(provider_account_id="other-account")
        with self.assertRaisesRegex(HsmKmsKeyPinError, "provider_account_id"):
            self.adapter.sign(b"x", operation_id="op-4", trusted_now_utc=TRUSTED_NOW)
        self.assertEqual(self.provider.sign_calls, 0)

    def test_key_id_mismatch_fails_before_signing(self):
        self._replace_metadata(key_id="different-key")
        with self.assertRaisesRegex(HsmKmsKeyPinError, "key_id"):
            self.adapter.sign(b"x", operation_id="op-5", trusted_now_utc=TRUSTED_NOW)

    def test_key_version_mismatch_fails_before_signing(self):
        self._replace_metadata(key_version="versions/6")
        with self.assertRaisesRegex(HsmKmsKeyPinError, "key_version"):
            self.adapter.sign(b"x", operation_id="op-6", trusted_now_utc=TRUSTED_NOW)

    def test_algorithm_downgrade_is_rejected(self):
        self._replace_metadata(algorithm="RSA-SHA256")
        with self.assertRaisesRegex(HsmKmsKeyPinError, "algorithm"):
            self.adapter.sign(b"x", operation_id="op-7", trusted_now_utc=TRUSTED_NOW)

    def test_key_epoch_rollback_is_rejected(self):
        self._replace_metadata(key_epoch=6)
        with self.assertRaisesRegex(HsmKmsKeyPinError, "key_epoch"):
            self.adapter.sign(b"x", operation_id="op-8", trusted_now_utc=TRUSTED_NOW)

    def test_protection_class_change_is_rejected(self):
        self._replace_metadata(protection_class="SOFTWARE")
        with self.assertRaisesRegex(HsmKmsKeyPinError, "protection_class"):
            self.adapter.sign(b"x", operation_id="op-9", trusted_now_utc=TRUSTED_NOW)

    def test_provider_public_key_change_is_rejected(self):
        other = _private("round143 other provider key")
        self._replace_metadata(public_key=_public(other))
        with self.assertRaisesRegex(HsmKmsKeyPinError, "PUBLIC_KEY_PIN_MISMATCH"):
            self.adapter.sign(b"x", operation_id="op-10", trusted_now_utc=TRUSTED_NOW)

    def test_wrong_key_public_key_fingerprint_in_attestation_is_rejected(self):
        self._resign_attestation(public_key_sha256="a" * 64)
        with self.assertRaisesRegex(HsmKmsAttestationError, "KEY_BINDING_MISMATCH"):
            self.adapter.sign(b"x", operation_id="op-11", trusted_now_utc=TRUSTED_NOW)
        self.assertEqual(self.provider.sign_calls, 0)

    def test_invalid_attestation_signature_is_rejected(self):
        self.provider.metadata = replace(
            self.metadata,
            attestation_envelope=self._attestation_envelope(
                self.attestation_body, valid_signature=False
            ),
        )
        with self.assertRaisesRegex(HsmKmsAttestationError, "SIGNATURE_INVALID"):
            self.adapter.sign(b"x", operation_id="op-12", trusted_now_utc=TRUSTED_NOW)
        self.assertEqual(self.provider.sign_calls, 0)

    def test_exportable_private_key_attestation_is_rejected(self):
        self._resign_attestation(private_key_exportable=True)
        with self.assertRaisesRegex(HsmKmsAttestationError, "KEY_IS_EXPORTABLE"):
            self.adapter.sign(b"x", operation_id="op-13", trusted_now_utc=TRUSTED_NOW)

    def test_attestation_with_non_signing_usage_is_rejected(self):
        self._resign_attestation(key_usage=["SIGN", "DECRYPT"])
        with self.assertRaisesRegex(HsmKmsAttestationError, "KEY_USAGE_INVALID"):
            self.adapter.sign(b"x", operation_id="op-14", trusted_now_utc=TRUSTED_NOW)

    def test_wrong_attestation_authority_id_is_rejected(self):
        self._resign_attestation(authority_id="other-authority")
        with self.assertRaisesRegex(HsmKmsAttestationError, "AUTHORITY_MISMATCH"):
            self.adapter.sign(b"x", operation_id="op-15", trusted_now_utc=TRUSTED_NOW)

    def test_expired_attestation_is_rejected(self):
        self._resign_attestation(
            issued_at_utc="2026-12-03T04:00:00Z",
            not_before_utc="2026-12-03T04:00:00Z",
            expires_at_utc="2026-12-03T04:59:59Z",
        )
        with self.assertRaisesRegex(HsmKmsAttestationError, "ATTESTATION_EXPIRED"):
            self.adapter.sign(b"x", operation_id="op-16", trusted_now_utc=TRUSTED_NOW)

    def test_not_yet_valid_attestation_is_rejected(self):
        self._resign_attestation(
            issued_at_utc="2026-12-03T05:05:00Z",
            not_before_utc="2026-12-03T05:05:00Z",
            expires_at_utc="2026-12-03T05:30:00Z",
        )
        with self.assertRaisesRegex(HsmKmsAttestationError, "NOT_YET_VALID"):
            self.adapter.sign(b"x", operation_id="op-17", trusted_now_utc=TRUSTED_NOW)

    def test_attestation_lifetime_above_policy_is_rejected(self):
        self._resign_attestation(
            issued_at_utc="2026-12-03T04:00:00Z",
            not_before_utc="2026-12-03T04:00:00Z",
            expires_at_utc="2026-12-04T05:00:01Z",
        )
        with self.assertRaisesRegex(HsmKmsAttestationError, "VALIDITY_EXCEEDS_POLICY"):
            self.adapter.sign(b"x", operation_id="op-18", trusted_now_utc=TRUSTED_NOW)

    def test_attestation_provider_account_binding_is_enforced(self):
        self._resign_attestation(provider_account_id="another-account")
        with self.assertRaisesRegex(HsmKmsAttestationError, "KEY_BINDING_MISMATCH:provider_account_id"):
            self.adapter.sign(b"x", operation_id="op-19", trusted_now_utc=TRUSTED_NOW)

    def test_attestation_authority_public_key_must_not_equal_signing_key(self):
        same = AttestationAuthorityPin(
            authority_id=self.pin.attestation_authority_id,
            public_key=self.pin.public_key,
        )
        with self.assertRaisesRegex(HsmKmsAttestationError, "MUST_BE_DISTINCT"):
            self._adapter(authority_pin=same)

    def test_response_key_identity_mismatch_is_rejected(self):
        self.provider.response_overrides["key_id"] = "substituted-key"
        with self.assertRaisesRegex(HsmKmsProviderSignatureError, "key_id"):
            self.adapter.sign(b"x", operation_id="op-20", trusted_now_utc=TRUSTED_NOW)

    def test_response_operation_id_mismatch_is_rejected(self):
        self.provider.response_overrides["operation_id"] = "other-operation"
        with self.assertRaisesRegex(HsmKmsProviderSignatureError, "operation_id"):
            self.adapter.sign(b"x", operation_id="op-21", trusted_now_utc=TRUSTED_NOW)

    def test_invalid_provider_signature_is_rejected(self):
        self.provider.signature_override = b"x" * 64
        with self.assertRaisesRegex(HsmKmsProviderSignatureError, "SIGNATURE_INVALID"):
            self.adapter.sign(b"x", operation_id="op-22", trusted_now_utc=TRUSTED_NOW)

    def test_provider_signature_with_wrong_length_is_rejected(self):
        self.provider.signature_override = b"short"
        with self.assertRaisesRegex(HsmKmsProviderSignatureError, "SIGNATURE_BYTES_INVALID"):
            self.adapter.sign(b"x", operation_id="op-23", trusted_now_utc=TRUSTED_NOW)

    def test_empty_or_non_bytes_message_is_rejected_before_provider_call(self):
        for value in (b"", "not bytes", None):
            with self.subTest(value=value):
                with self.assertRaises(HsmKmsSigningError):
                    self.adapter.sign(
                        value, operation_id="op-24", trusted_now_utc=TRUSTED_NOW
                    )
        self.assertEqual(self.provider.metadata_calls, 0)
        self.assertEqual(self.provider.sign_calls, 0)

    def test_oversized_message_is_rejected_before_provider_call(self):
        adapter = self._adapter(max_message_bytes=8)
        with self.assertRaisesRegex(HsmKmsSigningError, "EXCEEDS_LIMIT"):
            adapter.sign(b"x" * 9, operation_id="op-25", trusted_now_utc=TRUSTED_NOW)
        self.assertEqual(self.provider.sign_calls, 0)

    def test_invalid_operation_id_is_rejected_before_provider_call(self):
        with self.assertRaisesRegex(HsmKmsSigningError, "OPERATION_ID_INVALID"):
            self.adapter.sign(b"x", operation_id="contains spaces", trusted_now_utc=TRUSTED_NOW)
        self.assertEqual(self.provider.metadata_calls, 0)

    def test_malformed_trusted_time_is_rejected_before_provider_call(self):
        with self.assertRaisesRegex(HsmKmsAttestationError, "TRUSTED_NOW_UTC_INVALID"):
            self.adapter.sign(b"x", operation_id="op-27", trusted_now_utc="local-time")
        self.assertEqual(self.provider.metadata_calls, 0)

    def test_duplicate_json_attestation_keys_are_rejected(self):
        raw = (
            b'{"body":{},"signature_base64":"' + b"0" * 88
            + b'","signature_base64":"' + b"1" * 88 + b'"}'
        )
        self.provider.metadata = replace(self.metadata, attestation_envelope=raw)
        with self.assertRaisesRegex(HsmKmsAttestationError, "DUPLICATE_JSON_KEY"):
            self.adapter.sign(b"x", operation_id="op-28", trusted_now_utc=TRUSTED_NOW)

    def test_noncanonical_attestation_bytes_are_rejected(self):
        raw = rfc8785.dumps(self.envelope) + b"\n"
        self.provider.metadata = replace(self.metadata, attestation_envelope=raw)
        with self.assertRaisesRegex(HsmKmsAttestationError, "NOT_CANONICAL"):
            self.adapter.sign(b"x", operation_id="op-29", trusted_now_utc=TRUSTED_NOW)

    def test_provider_unavailable_does_not_fallback_to_software_signing(self):
        self.provider.sign_error = HsmKmsProviderUnavailable("synthetic provider down")
        with self.assertRaises(HsmKmsProviderUnavailable):
            self.adapter.sign(b"x", operation_id="op-30", trusted_now_utc=TRUSTED_NOW)
        self.assertEqual(self.provider.sign_calls, 1)
        self.assertEqual(self.provider.metadata_calls, 1)

    def test_unknown_provider_outcome_is_not_retried(self):
        self.provider.sign_error = HsmKmsProviderOutcomeUnknown("synthetic response lost")
        with self.assertRaises(HsmKmsProviderOutcomeUnknown):
            self.adapter.sign(b"x", operation_id="op-31", trusted_now_utc=TRUSTED_NOW)
        self.assertEqual(self.provider.sign_calls, 1)

    def test_metadata_is_reloaded_for_each_sign_operation(self):
        self.adapter.sign(b"x1", operation_id="op-32a", trusted_now_utc=TRUSTED_NOW)
        self.adapter.sign(b"x2", operation_id="op-32b", trusted_now_utc=TRUSTED_NOW)
        self.assertEqual(self.provider.metadata_calls, 2)
        self.assertEqual(self.provider.sign_calls, 2)

    def test_signing_pin_does_not_contain_private_key_material(self):
        self.assertFalse(hasattr(self.pin, "private_key"))
        self.assertEqual(self.pin.public_key, _public(self.signing_private))
        self.assertNotEqual(self.authority_pin.public_key, self.pin.public_key)

    def test_adapter_requires_a_separate_attestation_authority_pin(self):
        with self.assertRaises(HsmKmsAttestationError):
            NonExportableEd25519HsmKmsSigningAdapter(
                provider=self.provider,
                key_ref="kms://synthetic/project/recovery-root/key/7",
                key_pin=self.pin,
                attestation_authority_pin=None,
                attestation_verifier=self.verifier,
            )

    def test_signing_key_pin_rejects_software_protection_class(self):
        with self.assertRaisesRegex(HsmKmsKeyPinError, "PROTECTION_CLASS_UNSUPPORTED"):
            SigningKeyPin(
                provider_id="synthetic-kms-provider",
                provider_account_id="synthetic-account-17",
                key_id="recovery-root-signing-key",
                key_version="versions/7",
                algorithm="Ed25519",
                public_key=self.pin.public_key,
                key_epoch=7,
                protection_class="SOFTWARE",
                attestation_authority_id=self.pin.attestation_authority_id,
            )

    def test_key_attestation_digest_is_domain_separated_and_stable(self):
        digest = signing_key_attestation_digest(self.attestation_body)
        self.assertEqual(digest, signing_key_attestation_digest(dict(self.attestation_body)))
        self.assertEqual(len(digest), 64)
        self.assertTrue(signing_key_attestation_signing_bytes(self.attestation_body).startswith(
            b"cnc-hsm-kms-ed25519-key-attestation-signature-v1\x00"
        ))


if __name__ == "__main__":
    unittest.main()
