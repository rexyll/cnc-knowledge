from __future__ import annotations

import datetime as dt
import hashlib
import http.client
import ipaddress
import json
import os
import ssl
import tempfile
import threading
import unittest
from pathlib import Path

import rfc8785
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from scripts.spare_parts_provider_grant_floor_witness_trusted_time import (
    TrustedTimeEvidenceClient,
    TrustedTimeEvidenceUnavailable,
    TrustedTimeEvidenceVerifier,
    create_trusted_time_challenge,
)
from scripts.spare_parts_provider_grant_floor_witness_trust_pin_runtime import (
    TrustPinBundleRuntimeConsumer,
)
import test_spare_parts_provider_grant_floor_witness_external_trust_pin_bundle as otr_fixture
from scripts.spare_parts_provider_grant_floor_witness_trusted_time_issuer import (
    SQLiteTrustedTimeEvidenceIssuer,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_attestation import (
    DeterministicSignedTrustedUtcSource,
    TrustedUtcSourceTrustPin,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_time_mtls_http import (
    HTTPSTrustedTimeEvidenceProvider,
    TrustedTimeMtlsClientAuthorizer,
    TrustedTimeMtlsClientIdentity,
    TrustedTimeMtlsRemoteError,
    create_trusted_time_mtls_http_server,
)


SYSTEM_ID = "cnc-mtls-cell-01"
ENVIRONMENT = "synthetic"
ALLOWED_AUDIENCES = frozenset({
    "RUNTIME_TRUST_SNAPSHOT_LOAD",
    "ROOT_FLOOR_ADVANCE",
})


def _make_ca(common_name="Round136 Trusted Time Test CA"):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=2))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=True,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=None,
                decipher_only=None,
            ),
            critical=True,
        )
        .sign(key, hashes.SHA256())
    )
    return key, cert


def _make_leaf(ca_key, ca_cert, common_name, *, server=False):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    eku = ExtendedKeyUsageOID.SERVER_AUTH if server else ExtendedKeyUsageOID.CLIENT_AUTH
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(ca_cert.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=True,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=None,
                decipher_only=None,
            ),
            critical=True,
        )
        .add_extension(x509.ExtendedKeyUsage([eku]), critical=False)
    )
    if server:
        builder = builder.add_extension(
            x509.SubjectAlternativeName([
                x509.IPAddress(ipaddress.ip_address("127.0.0.1"))
            ]),
            critical=False,
        )
    return key, builder.sign(ca_key, hashes.SHA256())


def _write_pair(directory: Path, stem: str, key, cert):
    cert_path = directory / f"{stem}.crt.pem"
    key_path = directory / f"{stem}.key.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    os.chmod(key_path, 0o600)
    return cert_path, key_path


class TrustedTimeMtlsHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.ca_key, self.ca_cert = _make_ca()
        self.server_key, self.server_cert = _make_leaf(
            self.ca_key, self.ca_cert, "round136-time.local", server=True
        )
        self.client_key, self.client_cert = _make_leaf(
            self.ca_key, self.ca_cert, "round136-client-a"
        )
        self.unknown_key, self.unknown_cert = _make_leaf(
            self.ca_key, self.ca_cert, "round136-client-unknown"
        )
        self.rotated_key, self.rotated_cert = _make_leaf(
            self.ca_key, self.ca_cert, "round136-client-rotated"
        )
        self.ca_path = self.directory / "ca.pem"
        self.ca_path.write_bytes(self.ca_cert.public_bytes(serialization.Encoding.PEM))
        self.server_cert_path, self.server_key_path = _write_pair(
            self.directory, "server", self.server_key, self.server_cert
        )
        self.client_cert_path, self.client_key_path = _write_pair(
            self.directory, "client", self.client_key, self.client_cert
        )
        self.unknown_cert_path, self.unknown_key_path = _write_pair(
            self.directory, "unknown", self.unknown_key, self.unknown_cert
        )
        self.rotated_cert_path, self.rotated_key_path = _write_pair(
            self.directory, "rotated", self.rotated_key, self.rotated_cert
        )

        self.issuer_key = Ed25519PrivateKey.from_private_bytes(
            hashlib.sha256(b"round137-mtls-issuer-key").digest()
        )
        self.source_private_key = Ed25519PrivateKey.from_private_bytes(
            hashlib.sha256(b"round137-mtls-source-key").digest()
        )
        self.source_trust_pin = TrustedUtcSourceTrustPin(
            source_id="round137-disciplined-source",
            authority_id="round137-source-authority",
            authority_epoch=1,
            cluster_id="round137-source-cluster",
            key_id="round137-source-key",
            trust_revision=1,
            public_key=self.source_private_key.public_key().public_bytes(
                serialization.Encoding.Raw,
                serialization.PublicFormat.Raw,
            ),
        )
        self.source = DeterministicSignedTrustedUtcSource(
            self.source_trust_pin,
            self.source_private_key,
            trusted_now_utc="2026-12-02T12:00:00Z",
            valid_until_utc="2026-12-02T12:00:20Z",
            quality_level="SYNCHRONIZED",
        )
        self.issuer = SQLiteTrustedTimeEvidenceIssuer(
            self.directory / "issuer.sqlite3",
            authority_id="round137-mtls-issuer",
            authority_epoch=1,
            cluster_id="round137-mtls-cluster",
            key_id="round137-mtls-key",
            trust_revision=1,
            signing_key=self.issuer_key,
            trusted_utc_source=self.source,
            source_trust_pin=self.source_trust_pin,
            allowed_source_ids={"round137-disciplined-source"},
            allowed_quality_levels={"SYNCHRONIZED"},
            maximum_validity_seconds=20,
        )

        self.client_identity = self._identity(self.client_cert, "client-a")
        self.authorizer = TrustedTimeMtlsClientAuthorizer({
            self.client_identity.certificate_fingerprint_sha256: self.client_identity
        })
        self.server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.server_context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.server_context.verify_mode = ssl.CERT_REQUIRED
        self.server_context.load_cert_chain(
            str(self.server_cert_path), str(self.server_key_path)
        )
        self.server_context.load_verify_locations(cafile=str(self.ca_path))
        self.server = create_trusted_time_mtls_http_server(
            ("127.0.0.1", 0),
            issuer=self.issuer,
            authorizer=self.authorizer,
            server_ssl_context=self.server_context,
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"https://127.0.0.1:{self.server.server_address[1]}"
        self.provider = self._provider(self.client_cert_path, self.client_key_path)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.temp.cleanup()

    @staticmethod
    def _identity(cert, client_id):
        fingerprint = hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest()
        return TrustedTimeMtlsClientIdentity(
            client_id=client_id,
            certificate_fingerprint_sha256=fingerprint,
            system_id=SYSTEM_ID,
            environment=ENVIRONMENT,
            allowed_audiences=ALLOWED_AUDIENCES,
        )

    def _provider(self, cert_path=None, key_path=None, ca_path=None):
        context = ssl.create_default_context(cafile=str(ca_path or self.ca_path))
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        if cert_path and key_path:
            context.load_cert_chain(str(cert_path), str(key_path))
        return HTTPSTrustedTimeEvidenceProvider(
            self.base_url,
            client_ssl_context=context,
            timeout=3.0,
        )

    def _challenge(self, *, system_id=SYSTEM_ID, environment=ENVIRONMENT, audience="ROOT_FLOOR_ADVANCE"):
        return create_trusted_time_challenge(
            system_id=system_id,
            environment=environment,
            audience=audience,
            maximum_validity_seconds=20,
        )

    def test_authorized_peer_certificate_returns_signed_challenge_bound_evidence(self):
        challenge = self._challenge()
        response = self.provider.get_time_evidence(challenge.to_wire())
        verifier = TrustedTimeEvidenceVerifier(
            self.issuer.trust_pin,
            expected_scope={"system_id": SYSTEM_ID, "environment": ENVIRONMENT},
            maximum_validity_seconds=20,
        )
        verified = verifier.verify(response, challenge)
        self.assertEqual(verified.sequence, 1)
        self.assertEqual(verified.audience, "ROOT_FLOOR_ADVANCE")
        self.assertEqual(self.source.calls, 1)

    def test_unknown_client_certificate_is_rejected(self):
        unknown = self._provider(self.unknown_cert_path, self.unknown_key_path)
        with self.assertRaisesRegex(TrustedTimeMtlsRemoteError, "401:CLIENT_CERTIFICATE_NOT_AUTHORIZED"):
            unknown.get_time_evidence(self._challenge().to_wire())
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)

    def test_system_scope_mismatch_is_rejected_before_issuer_call(self):
        challenge = self._challenge(system_id="another-system")
        with self.assertRaisesRegex(TrustedTimeMtlsRemoteError, "403:CLIENT_SCOPE_OR_AUDIENCE_NOT_ALLOWED"):
            self.provider.get_time_evidence(challenge.to_wire())
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)
        self.assertEqual(self.source.calls, 0)

    def test_environment_scope_mismatch_is_rejected_before_issuer_call(self):
        challenge = self._challenge(environment="production")
        with self.assertRaisesRegex(TrustedTimeMtlsRemoteError, "403:CLIENT_SCOPE_OR_AUDIENCE_NOT_ALLOWED"):
            self.provider.get_time_evidence(challenge.to_wire())
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)

    def test_unallowlisted_audience_is_rejected_before_issuer_call(self):
        challenge = self._challenge(audience="UNAUTHORIZED_OPERATION")
        with self.assertRaisesRegex(TrustedTimeMtlsRemoteError, "403:CLIENT_SCOPE_OR_AUDIENCE_NOT_ALLOWED"):
            self.provider.get_time_evidence(challenge.to_wire())
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)

    def test_certificate_revocation_takes_effect_for_subsequent_requests(self):
        self.authorizer.replace_identities({})
        with self.assertRaisesRegex(TrustedTimeMtlsRemoteError, "401:CLIENT_CERTIFICATE_NOT_AUTHORIZED"):
            self.provider.get_time_evidence(self._challenge().to_wire())
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)

    def test_certificate_rotation_rejects_old_fingerprint_and_accepts_new_identity(self):
        rotated_identity = self._identity(self.rotated_cert, "client-rotated")
        self.authorizer.replace_identities({
            rotated_identity.certificate_fingerprint_sha256: rotated_identity
        })
        with self.assertRaisesRegex(TrustedTimeMtlsRemoteError, "401:CLIENT_CERTIFICATE_NOT_AUTHORIZED"):
            self.provider.get_time_evidence(self._challenge().to_wire())
        rotated_provider = self._provider(self.rotated_cert_path, self.rotated_key_path)
        challenge = self._challenge()
        response = rotated_provider.get_time_evidence(challenge.to_wire())
        verified = TrustedTimeEvidenceVerifier(
            self.issuer.trust_pin,
            expected_scope={"system_id": SYSTEM_ID, "environment": ENVIRONMENT},
            maximum_validity_seconds=20,
        ).verify(response, challenge)
        self.assertEqual(verified.sequence, 1)

    def test_forged_identity_headers_are_rejected(self):
        connection = http.client.HTTPSConnection(
            "127.0.0.1",
            self.server.server_address[1],
            context=self.provider._context,
            timeout=3.0,
        )
        challenge = self._challenge().to_wire()
        raw = rfc8785.dumps(challenge)
        try:
            connection.request(
                "POST",
                "/v1/time/evidence",
                body=raw,
                headers={
                    "Content-Type": "application/json",
                    "Content-Length": str(len(raw)),
                    "X-Client-ID": "administrator",
                },
            )
            response = connection.getresponse()
            response.read()
            self.assertEqual(response.status, 403)
        finally:
            connection.close()
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)
        self.assertEqual(self.source.calls, 0)

    def test_missing_client_certificate_fails_mutual_tls_handshake(self):
        no_cert_provider = self._provider()
        with self.assertRaises(TrustedTimeEvidenceUnavailable):
            no_cert_provider.get_time_evidence(self._challenge().to_wire())
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)

    def test_server_certificate_chain_is_validated_by_provider(self):
        bad_ca_key, bad_ca_cert = _make_ca("Untrusted Test CA")
        bad_ca_path = self.directory / "bad-ca.pem"
        bad_ca_path.write_bytes(bad_ca_cert.public_bytes(serialization.Encoding.PEM))
        bad_ca_provider = self._provider(
            self.client_cert_path, self.client_key_path, ca_path=bad_ca_path
        )
        with self.assertRaises(TrustedTimeEvidenceUnavailable):
            bad_ca_provider.get_time_evidence(self._challenge().to_wire())
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)

    def test_http_get_is_not_a_supported_time_evidence_operation(self):
        connection = http.client.HTTPSConnection(
            "127.0.0.1",
            self.server.server_address[1],
            context=self.provider._context,
            timeout=3.0,
        )
        try:
            connection.request("GET", "/v1/time/evidence")
            response = connection.getresponse()
            response.read()
            self.assertEqual(response.status, 405)
        finally:
            connection.close()
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)

    def test_issuer_source_failure_maps_to_service_unavailable_and_no_sequence(self):
        self.source.unavailable = True
        with self.assertRaisesRegex(TrustedTimeMtlsRemoteError, "503:TRUSTED_UTC_SOURCE_UNAVAILABLE"):
            self.provider.get_time_evidence(self._challenge().to_wire())
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)


    def _runtime_consumer(self):
        fixture = otr_fixture.OfflineTrustPinBundleTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        bundle = fixture._first_bundle(
            issued_at="2026-12-02T11:00:00Z",
            not_before="2026-12-02T11:00:00Z",
            expires_at="2026-12-02T13:00:00Z",
        )
        fixture._install(fixture.registry, bundle, now="2026-12-02T12:00:00Z")

        identity = TrustedTimeMtlsClientIdentity(
            client_id="round136-runtime-client",
            certificate_fingerprint_sha256=self.client_identity.certificate_fingerprint_sha256,
            system_id=otr_fixture.SCOPE["system_id"],
            environment=otr_fixture.SCOPE["environment"],
            allowed_audiences=frozenset({"RUNTIME_TRUST_SNAPSHOT_LOAD"}),
        )
        self.authorizer.replace_identities({
            identity.certificate_fingerprint_sha256: identity
        })
        time_client = TrustedTimeEvidenceClient(
            self.provider,
            self.issuer.trust_pin,
            expected_scope=otr_fixture.SCOPE,
            maximum_validity_seconds=20,
        )
        consumer = TrustPinBundleRuntimeConsumer(
            fixture.registry,
            expected_scope=otr_fixture.SCOPE,
            trusted_time_client=time_client,
        )
        return fixture, consumer

    def test_https_provider_integrates_with_runtime_consumer_snapshot_loading(self):
        fixture, consumer = self._runtime_consumer()
        snapshot = consumer.load_snapshot()
        self.assertEqual(snapshot.bundle_sequence, 1)
        self.assertEqual(snapshot.trusted_now_utc, "2026-12-02T12:00:00Z")
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 1)

    def test_https_time_provider_outage_blocks_runtime_context_before_root_or_authority_calls(self):
        _fixture, consumer = self._runtime_consumer()
        self.source.unavailable = True

        class Spy:
            def __init__(self):
                self.calls = 0

            def __getattr__(self, name):
                def called(*args, **kwargs):
                    self.calls += 1
                    raise AssertionError(f"unexpected provider call: {name}")
                return called

        root_service = Spy()
        authority = Spy()
        with self.assertRaises(TrustedTimeEvidenceUnavailable):
            consumer.build_operation_context(root_service, authority)
        self.assertEqual(root_service.calls, 0)
        self.assertEqual(authority.calls, 0)
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)


if __name__ == "__main__":
    unittest.main()
