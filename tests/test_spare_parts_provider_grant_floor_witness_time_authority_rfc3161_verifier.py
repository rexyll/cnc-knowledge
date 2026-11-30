from __future__ import annotations

import copy
import hashlib
import shutil
import subprocess
import tempfile
import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from asn1crypto import cms, tsp

from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    ProviderCapability,
    TimeAuthorityIntegrityError,
    TimeAuthorityRequestRecord,
    TimeRequestContext,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_rfc3161_verifier import (
    OpenSSLTimeStampTokenVerifier,
    parse_rfc3161_token,
)

POLICY_OID = "1.3.6.1.4.1.55555.1.1"
SHA256_OID = "2.16.840.1.101.3.4.2.1"
ACCURACY_BOUND = Decimal("2")


class RFC3161OpenSSLVerifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.openssl = shutil.which("openssl")
        if cls.openssl is None:
            raise unittest.SkipTest("OpenSSL CLI is required for offline RFC 3161 tests")
        cls.temp = tempfile.TemporaryDirectory(prefix="cnc-rfc3161-fixture-")
        cls.directory = Path(cls.temp.name)
        cls._create_authorities()
        cls._create_wrong_trust_anchor()
        cls._write_tsa_config(include_accuracy=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @classmethod
    def _run(cls, *args):
        try:
            result = subprocess.run(
                list(args),
                check=False,
                capture_output=True,
                text=True,
                timeout=30,
                shell=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise AssertionError(f"OpenSSL fixture command timed out: {args[1:3]}") from exc
        if result.returncode != 0:
            raise AssertionError(
                f"OpenSSL fixture command failed ({result.returncode}): "
                f"{result.stderr[-1200:]}"
            )
        return result

    @classmethod
    def _create_authorities(cls):
        d = cls.directory
        cls._run(
            cls.openssl, "genpkey", "-algorithm", "RSA",
            "-pkeyopt", "rsa_keygen_bits:2048", "-out", str(d / "ca.key"),
        )
        cls._run(
            cls.openssl, "req", "-new", "-x509", "-key", str(d / "ca.key"),
            "-sha256", "-days", "2", "-subj", "/CN=CH17 Local RFC3161 Test Root",
            "-out", str(d / "ca.pem"),
            "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign",
        )
        cls._run(
            cls.openssl, "genpkey", "-algorithm", "RSA",
            "-pkeyopt", "rsa_keygen_bits:2048", "-out", str(d / "tsa.key"),
        )
        cls._run(
            cls.openssl, "req", "-new", "-key", str(d / "tsa.key"),
            "-subj", "/CN=CH17 Local Test TSA", "-out", str(d / "tsa.csr"),
        )
        (d / "tsa.ext").write_text(
            "basicConstraints=critical,CA:FALSE\n"
            "keyUsage=critical,digitalSignature\n"
            "extendedKeyUsage=critical,timeStamping\n"
            "subjectKeyIdentifier=hash\n"
            "authorityKeyIdentifier=keyid,issuer\n",
            encoding="ascii",
        )
        cls._run(
            cls.openssl, "x509", "-req", "-in", str(d / "tsa.csr"),
            "-CA", str(d / "ca.pem"), "-CAkey", str(d / "ca.key"),
            "-CAcreateserial", "-days", "1", "-sha256",
            "-extfile", str(d / "tsa.ext"), "-out", str(d / "tsa.pem"),
        )

    @classmethod
    def _create_wrong_trust_anchor(cls):
        d = cls.directory
        cls._run(
            cls.openssl, "genpkey", "-algorithm", "RSA",
            "-pkeyopt", "rsa_keygen_bits:2048", "-out", str(d / "wrong-ca.key"),
        )
        cls._run(
            cls.openssl, "req", "-new", "-x509", "-key", str(d / "wrong-ca.key"),
            "-sha256", "-days", "2", "-subj", "/CN=Unrelated Trust Root",
            "-out", str(d / "wrong-ca.pem"),
            "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign",
        )

    @classmethod
    def _write_tsa_config(cls, *, include_accuracy: bool):
        d = cls.directory
        accuracy = (
            "accuracy = secs:1, millisecs:500, microsecs:100\n"
            if include_accuracy else ""
        )
        (d / "tsa.cnf").write_text(
            "[ tsa ]\n"
            "default_tsa = tsa_config1\n"
            "[ tsa_config1 ]\n"
            f"dir = {d}\n"
            f"serial = {d / 'serial'}\n"
            f"signer_cert = {d / 'tsa.pem'}\n"
            f"certs = {d / 'ca.pem'}\n"
            f"signer_key = {d / 'tsa.key'}\n"
            "signer_digest = sha256\n"
            f"default_policy = {POLICY_OID}\n"
            f"other_policies = {POLICY_OID}\n"
            "digests = sha256\n"
            + accuracy
            + "ordering = yes\n"
            "tsa_name = yes\n"
            "ess_cert_id_chain = no\n"
            "ess_cert_id_alg = sha256\n",
            encoding="ascii",
        )

    @classmethod
    def _create_request_token(cls, label: str, payload: bytes, *, include_accuracy=True):
        d = cls.directory
        data_path = d / f"{label}.bin"
        request_path = d / f"{label}.tsq"
        token_path = d / f"{label}.der"
        data_path.write_bytes(payload)
        cls._run(
            cls.openssl, "ts", "-query", "-data", str(data_path), "-sha256",
            "-cert", "-tspolicy", POLICY_OID, "-out", str(request_path),
        )
        if include_accuracy:
            config_path = d / "tsa.cnf"
        else:
            cls._write_tsa_config(include_accuracy=False)
            config_path = d / "tsa.cnf"
        cls._run(
            cls.openssl, "ts", "-reply", "-config", str(config_path),
            "-queryfile", str(request_path), "-token_out", "-out", str(token_path),
        )
        if not include_accuracy:
            cls._write_tsa_config(include_accuracy=True)
        return request_path.read_bytes(), token_path.read_bytes()

    @staticmethod
    def _make_record(request_der: bytes, *, nonce_override: str | None = None,
                     policy_override: str | None = None,
                     imprint_override: str | None = None):
        request = tsp.TimeStampReq.load(request_der, strict=True)
        nonce = str(request["nonce"].native)
        imprint = bytes(request["message_imprint"]["hashed_message"].native).hex()
        context = TimeRequestContext(
            authority_id="rfc3161-test-authority",
            authority_epoch=1,
            authority_cluster_id="rfc3161-test-cluster",
            time_request_id="rfc3161-test-request",
            phase="INTENT",
            root_service_id="rfc3161-test-root",
            root_service_epoch=1,
            root_cluster_id="rfc3161-test-root-cluster",
            root_request_id="rfc3161-test-root-request",
            policy_revision=1,
            provider_profile_id="openssl-local-tsa",
            provider_profile_revision=1,
            provider_epoch=1,
            provider_capability=ProviderCapability.C1_NATIVE_IDEMPOTENCY.value,
            nonce=nonce if nonce_override is None else nonce_override,
            imprint_algorithm_oid=SHA256_OID,
            imprint_hex=imprint if imprint_override is None else imprint_override,
            tsa_policy_oid=POLICY_OID if policy_override is None else policy_override,
        )
        return TimeAuthorityRequestRecord(
            request_id=context.time_request_id,
            context=context,
            request_der=request_der,
            request_digest=hashlib.sha256(request_der).hexdigest(),
            state="SUBMISSION_UNKNOWN",
            event_count=2,
            provider_operation_ref="",
            token_digest="",
            archive_ref="",
        )

    def _verifier(self, *, wrong_ca=False):
        return OpenSSLTimeStampTokenVerifier(
            ca_file=self.directory / ("wrong-ca.pem" if wrong_ca else "ca.pem"),
            policy_accuracy_bound_seconds=ACCURACY_BOUND,
            openssl_binary=self.openssl,
            timeout_seconds=15,
        )

    def test_valid_der_cms_token_verifies_against_original_request_and_pinned_ca(self):
        request_der, token_der = self._create_request_token(
            "valid", b"CH17 RFC3161 verifier offline test vector\n"
        )
        record = self._make_record(request_der)
        metadata = parse_rfc3161_token(
            record, token_der, policy_accuracy_bound_seconds=ACCURACY_BOUND
        )

        self.assertTrue(self._verifier().local_only)
        self.assertTrue(self._verifier().verify(record, token_der))
        self.assertEqual(metadata.policy_oid, POLICY_OID)
        self.assertEqual(metadata.imprint_algorithm_oid, SHA256_OID)
        self.assertGreater(metadata.serial_number, 0)
        self.assertEqual(metadata.accuracy_upper_bound_seconds, Decimal("1.5001"))
        self.assertEqual(metadata.accuracy_source, "token-accuracy")
        self.assertEqual(metadata.gen_time.utcoffset().total_seconds(), 0)
        self.assertEqual(metadata.signer_certificate_id_attribute, "signing_certificate_v2")

    def test_missing_token_accuracy_uses_explicit_versioned_policy_bound(self):
        request_der, token_der = self._create_request_token(
            "no-accuracy", b"CH17 no-accuracy policy fallback test\n",
            include_accuracy=False,
        )
        metadata = parse_rfc3161_token(
            self._make_record(request_der), token_der,
            policy_accuracy_bound_seconds=ACCURACY_BOUND,
        )
        self.assertEqual(metadata.accuracy_upper_bound_seconds, ACCURACY_BOUND)
        self.assertEqual(metadata.accuracy_source, "versioned-policy-bound")

    def test_signature_tampering_is_rejected_by_openssl(self):
        request_der, token_der = self._create_request_token(
            "signature-tamper", b"CH17 signature tamper test\n"
        )
        content_info = cms.ContentInfo.load(token_der, strict=True)
        signature = bytes(content_info["content"]["signer_infos"][0]["signature"].native)
        offset = token_der.rfind(signature)
        self.assertGreaterEqual(offset, 0)
        tampered = bytearray(token_der)
        tampered[offset] ^= 0x01

        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "signature/trust"):
            self._verifier().verify(self._make_record(request_der), bytes(tampered))

    def test_wrong_ca_bundle_is_rejected(self):
        request_der, token_der = self._create_request_token(
            "wrong-ca", b"CH17 wrong CA test\n"
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "signature/trust"):
            self._verifier(wrong_ca=True).verify(self._make_record(request_der), token_der)

    def test_request_nonce_mismatch_is_rejected(self):
        request_der, token_der = self._create_request_token(
            "nonce-mismatch", b"CH17 nonce mismatch test\n"
        )
        record = self._make_record(request_der)
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "nonce differs"):
            self._verifier().verify(
                replace(record, context=replace(record.context, nonce=str(int(record.context.nonce) + 1))),
                token_der,
            )

    def test_request_policy_mismatch_is_rejected(self):
        request_der, token_der = self._create_request_token(
            "policy-mismatch", b"CH17 policy mismatch test\n"
        )
        record = self._make_record(request_der, policy_override="1.2.3.4")
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "policy is absent"):
            self._verifier().verify(record, token_der)

    def test_request_imprint_mismatch_is_rejected(self):
        request_der, token_der = self._create_request_token(
            "imprint-mismatch", b"CH17 imprint mismatch test\n"
        )
        record = self._make_record(request_der, imprint_override="0" * 64)
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "imprint differs"):
            self._verifier().verify(record, token_der)

    def test_trailing_bytes_after_token_are_rejected(self):
        request_der, token_der = self._create_request_token(
            "trailing", b"CH17 trailing token bytes test\n"
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "DER decoding failed"):
            self._verifier().verify(self._make_record(request_der), token_der + b"\x00")

    def test_openssl_missing_or_unusable_trust_configuration_fails_closed(self):
        request_der, token_der = self._create_request_token(
            "missing-openssl", b"CH17 missing openssl binary test\n"
        )
        record = self._make_record(request_der)
        unavailable = OpenSSLTimeStampTokenVerifier(
            ca_file=self.directory / "ca.pem",
            policy_accuracy_bound_seconds=ACCURACY_BOUND,
            openssl_binary=str(self.directory / "not-installed-openssl"),
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "unavailable"):
            unavailable.verify(record, token_der)

    def test_token_is_never_reencoded_by_verifier(self):
        request_der, token_der = self._create_request_token(
            "byte-preservation", b"CH17 exact token bytes test\n"
        )
        record = self._make_record(request_der)
        before = hashlib.sha256(token_der).hexdigest()
        self.assertTrue(self._verifier().verify(record, token_der))
        self.assertEqual(hashlib.sha256(token_der).hexdigest(), before)



    def test_sha1_request_profile_is_rejected(self):
        request_der, token_der = self._create_request_token(
            "sha1-request", b"CH17 disallowed SHA1 request test\\n"
        )
        request = tsp.TimeStampReq.load(request_der, strict=True)
        request["message_imprint"]["hash_algorithm"]["algorithm"] = "sha1"
        modified_request = request.dump()
        record = self._make_record(modified_request)

        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "not approved SHA-256"):
            parse_rfc3161_token(
                record, token_der, policy_accuracy_bound_seconds=ACCURACY_BOUND
            )

    def test_wrong_tstinfo_content_type_is_rejected(self):
        request_der, token_der = self._create_request_token(
            "wrong-content-type", b"CH17 wrong content type test\\n"
        )
        token = cms.ContentInfo.load(token_der, strict=True)
        token["content"]["encap_content_info"]["content_type"] = "data"
        modified_token = token.dump()

        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "eContentType"):
            parse_rfc3161_token(
                self._make_record(request_der), modified_token,
                policy_accuracy_bound_seconds=ACCURACY_BOUND,
            )

    def test_multiple_signer_infos_are_rejected(self):
        request_der, token_der = self._create_request_token(
            "multiple-signers", b"CH17 multi signer test\\n"
        )
        token = cms.ContentInfo.load(token_der, strict=True)
        signed_data = token["content"]
        signer = copy.deepcopy(signed_data["signer_infos"][0])
        signed_data["signer_infos"] = cms.SignerInfos([signer, copy.deepcopy(signer)])
        modified_token = token.dump()

        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "exactly one"):
            parse_rfc3161_token(
                self._make_record(request_der), modified_token,
                policy_accuracy_bound_seconds=ACCURACY_BOUND,
            )

    def test_missing_ess_signer_certificate_identifier_is_rejected(self):
        request_der, token_der = self._create_request_token(
            "missing-ess", b"CH17 missing ESS attribute test\\n"
        )
        token = cms.ContentInfo.load(token_der, strict=True)
        signed_data = token["content"]
        signer = copy.deepcopy(signed_data["signer_infos"][0])
        attrs = [
            copy.deepcopy(attribute)
            for attribute in signer["signed_attrs"]
            if attribute["type"].native not in (
                "signing_certificate", "signing_certificate_v2"
            )
        ]
        signer["signed_attrs"] = cms.CMSAttributes(attrs)
        signed_data["signer_infos"] = cms.SignerInfos([signer])
        modified_token = token.dump()

        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "ESSCertID"):
            parse_rfc3161_token(
                self._make_record(request_der), modified_token,
                policy_accuracy_bound_seconds=ACCURACY_BOUND,
            )

    def test_accuracy_millis_out_of_range_is_rejected(self):
        request_der, token_der = self._create_request_token(
            "bad-accuracy", b"CH17 malformed Accuracy test\\n"
        )
        token = cms.ContentInfo.load(token_der, strict=True)
        signed_data = token["content"]
        tst_info = copy.deepcopy(signed_data["encap_content_info"]["content"].parsed)
        tst_info["accuracy"]["millis"] = 1000
        signed_data["encap_content_info"]["content"].set(tst_info.dump())
        modified_token = token.dump()

        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "millis is invalid"):
            parse_rfc3161_token(
                self._make_record(request_der), modified_token,
                policy_accuracy_bound_seconds=ACCURACY_BOUND,
            )

if __name__ == "__main__":
    unittest.main()
