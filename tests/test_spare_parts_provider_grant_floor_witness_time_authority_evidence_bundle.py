from __future__ import annotations

import hashlib
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import TimeAuthorityIntegrityError
from scripts.spare_parts_provider_grant_floor_witness_time_authority_revocation import TrustPolicySnapshot
from scripts.spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle import (
    build_revocation_evidence_bundle,
    verify_revocation_evidence_bundle,
    _calculate_bundle_digest,
)

UTC = timezone.utc
_NOW = datetime(2030, 1, 1, 12, 0, 0, tzinfo=UTC)


class EvidenceBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI-05 Evidence Fixture CA")])
        certificate = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(1001)
            .not_valid_before(_NOW - timedelta(days=365))
            .not_valid_after(_NOW + timedelta(days=365))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA256())
        )
        cls.ca_der = certificate.public_bytes(serialization.Encoding.DER)

    def setUp(self) -> None:
        self.policy = TrustPolicySnapshot(
            policy_id="tai05-local-fixture",
            revision=7,
            effective_from=_NOW - timedelta(days=30),
            effective_until=_NOW + timedelta(days=30),
            trust_anchor_certificates_der=(self.ca_der,),
            allowed_signature_hashes=("sha256", "sha384", "sha512"),
            max_crl_bytes=4 * 1024 * 1024,
        )
        self.base = {
            "bundle_id": "tai05-test-bundle-001",
            "timestamp_request_der": b"timestamp-request-original-der",
            "timestamp_token_der": b"timestamp-token-original-cms-der",
            "tsa_certificate_der": b"tsa-signer-certificate-der",
            "issuer_certificate_der": self.ca_der,
            "trust_policy": self.policy,
            "crl_der": b"complete-crl-original-der",
        }

    def _build(self, **overrides):
        values = dict(self.base)
        values.update(overrides)
        return build_revocation_evidence_bundle(**values)

    @staticmethod
    def _readback(bundle):
        return {artifact.name: artifact.raw_bytes for artifact in bundle.artifacts}

    def _verify(self, bundle, **kwargs):
        options = {"readback_artifacts": self._readback(bundle), "trust_policy": self.policy}
        options.update(kwargs)
        return verify_revocation_evidence_bundle(bundle, **options)

    def test_complete_crl_bundle_verifies_exact_readback(self):
        bundle = self._build()
        result = self._verify(bundle)
        self.assertTrue(result.readback_verified)
        self.assertTrue(result.local_only)
        self.assertEqual(result.bundle_id, bundle.bundle_id)
        self.assertEqual(result.bundle_digest, bundle.bundle_digest)

    def test_ocsp_only_bundle_verifies(self):
        bundle = self._build(
            crl_der=None,
            ocsp_request_der=b"ocsp-request-der",
            ocsp_response_der=b"ocsp-response-der",
        )
        self.assertTrue(self._verify(bundle).readback_verified)

    def test_combined_crl_and_ocsp_bundle_verifies(self):
        bundle = self._build(
            ocsp_request_der=b"ocsp-request-der",
            ocsp_response_der=b"ocsp-response-der",
        )
        self.assertTrue(self._verify(bundle).readback_verified)

    def test_artifact_order_and_digest_are_deterministic(self):
        first = self._build(
            ocsp_request_der=b"ocsp-request-der",
            ocsp_response_der=b"ocsp-response-der",
        )
        second = self._build(
            ocsp_request_der=b"ocsp-request-der",
            ocsp_response_der=b"ocsp-response-der",
        )
        self.assertEqual(
            tuple(a.name for a in first.artifacts),
            tuple(sorted(a.name for a in first.artifacts)),
        )
        self.assertEqual(first.bundle_digest, second.bundle_digest)
        self.assertEqual(first.artifacts, second.artifacts)

    def test_bundle_requires_crl_or_complete_ocsp_pair(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "at least one CRL"):
            self._build(crl_der=None)

    def test_ocsp_request_and_response_must_be_paired(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "supplied together"):
            self._build(ocsp_request_der=b"request-only")

    def test_mutable_bytearray_is_rejected(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "immutable bytes"):
            self._build(timestamp_token_der=bytearray(b"token"))

    def test_empty_artifact_is_rejected(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "non-empty immutable bytes"):
            self._build(crl_der=b"")

    def test_per_artifact_size_limit_is_enforced(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "size limit"):
            self._build(timestamp_request_der=b"x" * (64 * 1024 + 1))

    def test_trust_policy_identity_mismatch_is_rejected(self):
        bundle = self._build()
        other_policy = TrustPolicySnapshot(
            policy_id="tai05-local-fixture",
            revision=8,
            effective_from=_NOW - timedelta(days=30),
            effective_until=_NOW + timedelta(days=30),
            trust_anchor_certificates_der=(self.ca_der,),
            allowed_signature_hashes=("sha256", "sha384", "sha512"),
            max_crl_bytes=4 * 1024 * 1024,
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "identity or digest mismatch"):
            verify_revocation_evidence_bundle(
                bundle,
                readback_artifacts=self._readback(bundle),
                trust_policy=other_policy,
            )

    def test_missing_readback_artifact_is_rejected(self):
        bundle = self._build()
        readback = self._readback(bundle)
        readback.pop("crl.der")
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "set does not exactly match"):
            self._verify(bundle, readback_artifacts=readback)

    def test_extra_readback_artifact_is_rejected(self):
        bundle = self._build()
        readback = self._readback(bundle)
        readback["unexpected.bin"] = b"unexpected"
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "set does not exactly match"):
            self._verify(bundle, readback_artifacts=readback)

    def test_changed_readback_bytes_are_rejected(self):
        bundle = self._build()
        readback = self._readback(bundle)
        readback["crl.der"] = b"changed-crl"
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "read-back size mismatch|read-back SHA-256 mismatch"):
            self._verify(bundle, readback_artifacts=readback)

    def test_mutable_readback_value_is_rejected(self):
        bundle = self._build()
        readback = self._readback(bundle)
        readback["crl.der"] = bytearray(readback["crl.der"])
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "read-back value must be immutable bytes"):
            self._verify(bundle, readback_artifacts=readback)

    def test_embedded_raw_byte_tampering_is_rejected(self):
        bundle = self._build()
        artifacts = tuple(
            replace(item, raw_bytes=b"tampered") if item.name == "crl.der" else item
            for item in bundle.artifacts
        )
        tampered = replace(bundle, artifacts=artifacts)
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "embedded size mismatch|embedded SHA-256 mismatch"):
            self._verify(tampered)

    def test_manifest_digest_tampering_is_rejected(self):
        bundle = self._build()
        tampered = replace(bundle, bundle_digest="0" * 64)
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "manifest digest mismatch"):
            self._verify(tampered)

    def test_artifact_sha_metadata_tampering_is_rejected(self):
        bundle = self._build()
        artifacts = tuple(
            replace(item, sha256="0" * 64) if item.name == "crl.der" else item
            for item in bundle.artifacts
        )
        tampered = replace(bundle, artifacts=artifacts)
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "embedded SHA-256 mismatch"):
            self._verify(tampered)

    def test_duplicate_artifact_names_are_rejected(self):
        bundle = self._build()
        tampered = replace(bundle, artifacts=bundle.artifacts + (bundle.artifacts[0],))
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "duplicate artifact names"):
            self._verify(tampered)

    def test_noncanonical_artifact_order_is_rejected(self):
        bundle = self._build()
        tampered = replace(bundle, artifacts=tuple(reversed(bundle.artifacts)))
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "canonical name order"):
            self._verify(tampered)

    def test_policy_snapshot_artifact_must_match_supplied_snapshot(self):
        bundle = self._build()
        artifacts = tuple(
            replace(
                item,
                raw_bytes=item.raw_bytes + b" ",
                size_bytes=item.size_bytes + 1,
                sha256=hashlib.sha256(item.raw_bytes + b" ").hexdigest(),
            )
            if item.name == "trust_policy_snapshot.json"
            else item
            for item in bundle.artifacts
        )
        changed = replace(bundle, artifacts=artifacts)
        changed = replace(
            changed,
            bundle_digest=_calculate_bundle_digest(
                bundle_id=changed.bundle_id,
                schema_version=changed.schema_version,
                policy_id=changed.policy_id,
                policy_revision=changed.policy_revision,
                policy_digest=changed.policy_digest,
                artifacts=changed.artifacts,
            ),
        )
        readback = {item.name: item.raw_bytes for item in changed.artifacts}
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "serialized TrustPolicySnapshot artifact differs"):
            self._verify(changed, readback_artifacts=readback)

    def test_bundle_identifier_validation(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "bundle_id"):
            self._build(bundle_id="../unsafe/path")


if __name__ == "__main__":
    unittest.main()
