from __future__ import annotations

import base64
import datetime as dt
import http.client
import ipaddress
import json
import os
import sqlite3
import ssl
import tempfile
import threading
import unittest
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_durable_trust_registry import (
    SQLiteRemoteWitnessTrustRegistry,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_http_transport import (
    HTTPRemoteWitnessTransport,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_mtls_http_gateway import (
    RemoteWitnessHTTPGatewayError,
    create_remote_witness_mtls_http_gateway_server,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_mtls_identity import (
    create_remote_witness_mtls_server_context,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_protocol import (
    InMemoryRemoteWitnessServiceFake,
    RemoteOutcomeUnknown,
    RemoteWitnessNamespace,
    RemoteWitnessProtocolClient,
    RemoteWitnessProtocolError,
    RemoteWitnessServiceTrust,
    RemoteWitnessUnavailable,
)


_OPERATIONS = frozenset({"GET_HEAD", "GET_REQUEST", "ADVANCE_CAS"})
_ZERO = "0" * 64


def _make_ca():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "CNC Knowledge Test CA")])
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
                digital_signature=True, content_commitment=False, key_encipherment=True,
                data_encipherment=False, key_agreement=False, key_cert_sign=True,
                crl_sign=True, encipher_only=None, decipher_only=None,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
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
                digital_signature=True, content_commitment=False, key_encipherment=True,
                data_encipherment=False, key_agreement=False, key_cert_sign=False,
                crl_sign=False, encipher_only=None, decipher_only=None,
            ),
            critical=True,
        )
        .add_extension(x509.ExtendedKeyUsage([eku]), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
    )
    if server:
        builder = builder.add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
            critical=False,
        )
    cert = builder.sign(ca_key, hashes.SHA256())
    return key, cert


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


class _CountingService:
    def __init__(self, service):
        self.service = service
        self.calls = {"get_head": 0, "get_request": 0, "advance_cas": 0}

    def get_head(self, *args, **kwargs):
        self.calls["get_head"] += 1
        return self.service.get_head(*args, **kwargs)

    def get_request(self, *args, **kwargs):
        self.calls["get_request"] += 1
        return self.service.get_request(*args, **kwargs)

    def advance_cas(self, *args, **kwargs):
        self.calls["advance_cas"] += 1
        return self.service.advance_cas(*args, **kwargs)


class DurableMtlsHTTPGatewayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.ca_key, self.ca_cert = _make_ca()
        self.server_key, self.server_cert = _make_leaf(
            self.ca_key, self.ca_cert, "localhost", server=True)
        self.client_key, self.client_cert = _make_leaf(
            self.ca_key, self.ca_cert, "gateway-client-A")
        self.unknown_key, self.unknown_cert = _make_leaf(
            self.ca_key, self.ca_cert, "gateway-client-unknown")
        self.server_cert_path, self.server_key_path = _write_pair(
            self.directory, "server", self.server_key, self.server_cert)
        self.client_cert_path, self.client_key_path = _write_pair(
            self.directory, "client", self.client_key, self.client_cert)
        self.unknown_cert_path, self.unknown_key_path = _write_pair(
            self.directory, "unknown", self.unknown_key, self.unknown_cert)
        self.ca_path = self.directory / "ca.pem"
        self.ca_path.write_bytes(self.ca_cert.public_bytes(serialization.Encoding.PEM))

        self.namespace = RemoteWitnessNamespace(
            "witness-gateway-A", "policy-history-gateway-A", "root-gateway-A", 1, 1)
        service = InMemoryRemoteWitnessServiceFake(
            self.namespace,
            key_id="gateway-service-key",
            signing_key=ed25519.Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33))),
            allowed_principals=("gateway-client-A", "gateway-reader"),
        )
        self.service = _CountingService(service)
        self.registry = SQLiteRemoteWitnessTrustRegistry(
            self.directory / "trust-registry.sqlite",
            admin_principal_ids={"gateway-admin"},
        )
        registered = self.registry.register_certificate(
            self.client_cert.public_bytes(serialization.Encoding.DER),
            principal_id="gateway-client-A",
            witness_ids={self.namespace.witness_id},
            namespace_ids={self.namespace.namespace_id},
            operations=_OPERATIONS,
            actor_principal_id="gateway-admin",
            expected_trust_revision=self.registry.trust_revision,
            request_id="bootstrap-client-A",
        )
        self.client_fingerprint = registered.certificate_sha256

        server_context = create_remote_witness_mtls_server_context(
            server_certfile=str(self.server_cert_path),
            server_keyfile=str(self.server_key_path),
            client_ca_file=str(self.ca_path),
        )
        self.server = create_remote_witness_mtls_http_gateway_server(
            ("127.0.0.1", 0),
            namespace=self.namespace,
            service=self.service,
            trust_registry=self.registry,
            server_ssl_context=server_context,
            max_request_bytes=8192,
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"https://127.0.0.1:{self.server.server_port}"
        self.transport = self._transport(self.client_cert_path, self.client_key_path)
        self.trust = RemoteWitnessServiceTrust(
            witness_id=self.namespace.witness_id,
            namespace_id=self.namespace.namespace_id,
            service_id=self.namespace.service_id,
            generation=self.namespace.generation,
            service_epoch=self.namespace.service_epoch,
            key_id=service.key_id,
            public_key=service.public_key,
            public_key_sha256=__import__("hashlib").sha256(service.public_key).hexdigest(),
            trust_revision=1,
        )
        self.client = RemoteWitnessProtocolClient(
            self.transport, self.namespace, self.trust, principal_id="gateway-client-A")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.temp.cleanup()

    def _transport(self, cert_path, key_path):
        return HTTPRemoteWitnessTransport(
            self.base_url,
            ca_file=str(self.ca_path),
            client_certfile=str(cert_path),
            client_keyfile=str(key_path),
            timeout=3,
        )

    def _raw(self, method, path, *, body=None, headers=None, cert_path=None, key_path=None):
        context = ssl.create_default_context(cafile=str(self.ca_path))
        if cert_path is not None:
            context.load_cert_chain(str(cert_path), str(key_path))
        connection = http.client.HTTPSConnection(
            "127.0.0.1", self.server.server_port, context=context, timeout=3)
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        result = (response.status, response.read())
        connection.close()
        return result

    def _payload(self):
        return {"checkpoint_digest": "b" * 64, "phase": "ADVANCE"}

    def test_real_tls_round_trip_uses_registry_principal_and_wire_receipts(self):
        self.assertIsNone(self.client.get_head())
        record = self.client.advance_cas(
            request_id="gateway-request-1",
            request=self._payload(),
            expected_sequence=0,
            expected_record_digest=_ZERO,
            record_digest="a" * 64,
        )
        self.assertEqual((record.sequence, record.root_position, record.continuity_position), (1, 1, 1))
        self.assertEqual(self.client.get_head(), record)
        self.assertEqual(self.service.calls, {"get_head": 2, "get_request": 0, "advance_cas": 1})

    def test_unregistered_client_certificate_is_rejected_before_service(self):
        client = RemoteWitnessProtocolClient(
            self._transport(self.unknown_cert_path, self.unknown_key_path),
            self.namespace, self.trust, principal_id="untrusted-claimed-name")
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "UNKNOWN_CLIENT_CERTIFICATE"):
            client.get_head()
        self.assertEqual(sum(self.service.calls.values()), 0)

    def test_revocation_takes_effect_on_the_next_http_request(self):
        self.registry.revoke_certificate(
            self.client_fingerprint,
            actor_principal_id="gateway-admin",
            expected_trust_revision=self.registry.trust_revision,
            request_id="revoke-client-A",
        )
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "CLIENT_CERTIFICATE_REVOKED_OR_DISABLED"):
            self.client.get_head()
        self.assertEqual(sum(self.service.calls.values()), 0)

    def test_newly_registered_certificate_is_visible_without_gateway_restart(self):
        # The new identity is registered after the Gateway has started.
        reader_key, reader_cert = _make_leaf(self.ca_key, self.ca_cert, "gateway-reader")
        reader_cert_path, reader_key_path = _write_pair(
            self.directory, "reader-valid", reader_key, reader_cert)
        self.registry.register_certificate(
            reader_cert.public_bytes(serialization.Encoding.DER),
            principal_id="gateway-reader",
            witness_ids={self.namespace.witness_id},
            namespace_ids={self.namespace.namespace_id},
            operations=_OPERATIONS,
            actor_principal_id="gateway-admin",
            expected_trust_revision=self.registry.trust_revision,
            request_id="register-reader",
        )
        reader_client = RemoteWitnessProtocolClient(
            self._transport(reader_cert_path, reader_key_path),
            self.namespace, self.trust, principal_id="gateway-reader")
        self.assertIsNone(reader_client.get_head())
        self.assertEqual(self.service.calls["get_head"], 1)

    def test_scope_denial_happens_before_witness_service_call(self):
        reader_key, reader_cert = _make_leaf(self.ca_key, self.ca_cert, "gateway-read-only")
        reader_cert_path, reader_key_path = _write_pair(
            self.directory, "read-only", reader_key, reader_cert)
        self.registry.register_certificate(
            reader_cert.public_bytes(serialization.Encoding.DER),
            principal_id="gateway-reader",
            witness_ids={self.namespace.witness_id},
            namespace_ids={self.namespace.namespace_id},
            operations={"GET_HEAD"},
            actor_principal_id="gateway-admin",
            expected_trust_revision=self.registry.trust_revision,
            request_id="register-read-only",
        )
        readonly_client = RemoteWitnessProtocolClient(
            self._transport(reader_cert_path, reader_key_path),
            self.namespace, self.trust, principal_id="gateway-reader")
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "OPERATION_NOT_PERMITTED"):
            readonly_client.advance_cas(
                request_id="should-not-run",
                request=self._payload(),
                expected_sequence=0,
                expected_record_digest=_ZERO,
                record_digest="a" * 64,
            )
        self.assertEqual(self.service.calls["advance_cas"], 0)

    def test_spoofed_principal_header_is_rejected(self):
        status, raw = self._raw(
            "GET",
            "/v1/witnesses/witness-gateway-A/namespaces/policy-history-gateway-A/head?challenge_nonce=" + "1" * 64,
            headers={"X-Remote-Witness-Principal": "gateway-client-A"},
            cert_path=self.client_cert_path,
            key_path=self.client_key_path,
        )
        self.assertEqual(status, 400)
        self.assertIn(b"CLIENT_IDENTITY_HEADER_FORBIDDEN", raw)
        self.assertEqual(self.service.calls["get_head"], 0)

    def test_duplicate_query_parameter_is_rejected(self):
        status, raw = self._raw(
            "GET",
            "/v1/witnesses/witness-gateway-A/namespaces/policy-history-gateway-A/head?challenge_nonce="
            + "1" * 64 + "&challenge_nonce=" + "2" * 64,
            cert_path=self.client_cert_path,
            key_path=self.client_key_path,
        )
        self.assertEqual(status, 400)
        self.assertIn(b"QUERY_VALUE_INVALID", raw)
        self.assertEqual(self.service.calls["get_head"], 0)

    def test_namespace_mismatch_and_unknown_routes_do_not_call_service(self):
        status, raw = self._raw(
            "GET",
            "/v1/witnesses/other-witness/namespaces/policy-history-gateway-A/head?challenge_nonce=" + "1" * 64,
            cert_path=self.client_cert_path,
            key_path=self.client_key_path,
        )
        self.assertEqual(status, 404)
        self.assertIn(b"NOT_FOUND", raw)
        self.assertEqual(sum(self.service.calls.values()), 0)

    def test_duplicate_json_keys_are_rejected_before_service(self):
        body = b'{"request_id":"one","request_id":"two"}'
        status, raw = self._raw(
            "POST",
            "/v1/witnesses/witness-gateway-A/namespaces/policy-history-gateway-A/advance-cas",
            body=body,
            headers={"Content-Type": "application/json"},
            cert_path=self.client_cert_path,
            key_path=self.client_key_path,
        )
        self.assertEqual(status, 400)
        self.assertIn(b"JSON_BODY_INVALID", raw)
        self.assertEqual(self.service.calls["advance_cas"], 0)

    def test_principal_body_field_is_rejected(self):
        body = json.dumps({"principal_id": "gateway-client-A"}).encode()
        status, raw = self._raw(
            "POST",
            "/v1/witnesses/witness-gateway-A/namespaces/policy-history-gateway-A/advance-cas",
            body=body,
            headers={"Content-Type": "application/json"},
            cert_path=self.client_cert_path,
            key_path=self.client_key_path,
        )
        self.assertEqual(status, 400)
        self.assertIn(b"REQUEST_FIELDS_INVALID", raw)
        self.assertEqual(self.service.calls["advance_cas"], 0)

    def test_oversized_request_is_rejected_without_service_call(self):
        body = b"x" * 8193
        status, raw = self._raw(
            "POST",
            "/v1/witnesses/witness-gateway-A/namespaces/policy-history-gateway-A/advance-cas",
            body=body,
            headers={"Content-Type": "application/json"},
            cert_path=self.client_cert_path,
            key_path=self.client_key_path,
        )
        self.assertEqual(status, 413)
        self.assertIn(b"REQUEST_SIZE_INVALID", raw)
        self.assertEqual(self.service.calls["advance_cas"], 0)

    def test_lost_post_response_is_recovered_using_original_request_id(self):
        self.service.service.drop_advance_response_once = True
        record = self.client.advance_cas(
            request_id="gateway-lost-response",
            request=self._payload(),
            expected_sequence=0,
            expected_record_digest=_ZERO,
            record_digest="a" * 64,
        )
        self.assertEqual(record.sequence, 1)
        self.assertEqual(
            self.client.get_request("gateway-lost-response", record.request_digest), record)
        self.assertEqual(self.service.calls["advance_cas"], 1)
        # One lookup is the client's automatic recovery; the second is this
        # explicit postcondition read proving the original request is retained.
        self.assertEqual(self.service.calls["get_request"], 2)

    def test_registry_state_tampering_fails_closed_before_service_call(self):
        with sqlite3.connect(self.registry.database_path) as connection:
            connection.execute("UPDATE certificates SET principal_id='attacker'")
        with self.assertRaises(RemoteWitnessUnavailable):
            self.client.get_head()
        self.assertEqual(self.service.calls["get_head"], 0)

    def test_disabled_certificate_is_rejected_on_the_next_request(self):
        reader_key, reader_cert = _make_leaf(self.ca_key, self.ca_cert, "gateway-disabled")
        reader_cert_path, reader_key_path = _write_pair(
            self.directory, "disabled", reader_key, reader_cert)
        registered = self.registry.register_certificate(
            reader_cert.public_bytes(serialization.Encoding.DER),
            principal_id="gateway-reader",
            witness_ids={self.namespace.witness_id},
            namespace_ids={self.namespace.namespace_id},
            operations=_OPERATIONS,
            actor_principal_id="gateway-admin",
            expected_trust_revision=self.registry.trust_revision,
            request_id="register-disabled-client",
        )
        reader_client = RemoteWitnessProtocolClient(
            self._transport(reader_cert_path, reader_key_path),
            self.namespace, self.trust, principal_id="gateway-reader")
        self.registry.disable_certificate(
            registered.certificate_sha256,
            actor_principal_id="gateway-admin",
            expected_trust_revision=self.registry.trust_revision,
            request_id="disable-client",
        )
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "CLIENT_CERTIFICATE_REVOKED_OR_DISABLED"):
            reader_client.get_head()
        self.assertEqual(self.service.calls["get_head"], 0)

    def test_tls_handshake_rejects_connections_without_client_certificate(self):
        context = ssl.create_default_context(cafile=str(self.ca_path))
        connection = http.client.HTTPSConnection(
            "127.0.0.1", self.server.server_port, context=context, timeout=3)
        try:
            with self.assertRaises((ssl.SSLError, OSError, http.client.HTTPException)):
                connection.request(
                    "GET",
                    "/v1/witnesses/witness-gateway-A/namespaces/policy-history-gateway-A/head?challenge_nonce="
                    + "1" * 64,
                )
                response = connection.getresponse()
                response.read()
        finally:
            connection.close()
        self.assertEqual(self.service.calls["get_head"], 0)

    def test_transfer_encoding_is_rejected(self):
        status, raw = self._raw(
            "POST",
            "/v1/witnesses/witness-gateway-A/namespaces/policy-history-gateway-A/advance-cas",
            body=b"0\\r\\n\\r\\n",
            headers={"Content-Type": "application/json", "Transfer-Encoding": "chunked"},
            cert_path=self.client_cert_path,
            key_path=self.client_key_path,
        )
        self.assertEqual(status, 400)
        self.assertIn(b"TRANSFER_ENCODING_NOT_SUPPORTED", raw)
        self.assertEqual(self.service.calls["advance_cas"], 0)

    def test_gateway_requires_cert_required_server_tls_context(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(self.server_cert_path), str(self.server_key_path))
        context.load_verify_locations(cafile=str(self.ca_path))
        context.verify_mode = ssl.CERT_OPTIONAL
        with self.assertRaisesRegex(RemoteWitnessHTTPGatewayError, "require client certificates"):
            create_remote_witness_mtls_http_gateway_server(
                ("127.0.0.1", 0),
                namespace=self.namespace,
                service=self.service,
                trust_registry=self.registry,
                server_ssl_context=context,
            )

    def test_nonexistent_admin_endpoint_and_unsupported_methods_are_not_exposed(self):
        status, raw = self._raw(
            "GET",
            "/v1/admin/trust-registry",
            cert_path=self.client_cert_path,
            key_path=self.client_key_path,
        )
        self.assertEqual(status, 404)
        status, raw = self._raw(
            "DELETE",
            "/v1/witnesses/witness-gateway-A/namespaces/policy-history-gateway-A/head",
            cert_path=self.client_cert_path,
            key_path=self.client_key_path,
        )
        self.assertEqual(status, 405)
        self.assertEqual(sum(self.service.calls.values()), 0)


if __name__ == "__main__":
    unittest.main()
