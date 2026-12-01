from __future__ import annotations

import base64
import ipaddress
import json
import ssl
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, unquote, urlsplit
from urllib.request import HTTPSHandler, Request, build_opener

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_http_transport import (
    HTTPRemoteWitnessTransport,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_mtls_identity import (
    RemoteWitnessMtlsAuthenticationError, RemoteWitnessMtlsAuthorizationError,
    RemoteWitnessMtlsAuthenticator, RemoteWitnessMtlsError,
    RemoteWitnessMtlsPrincipalBinding, RemoteWitnessMtlsTrustSnapshot,
    create_remote_witness_mtls_server_context,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_protocol import (
    InMemoryRemoteWitnessServiceFake, RemoteWitnessNamespace, RemoteWitnessProtocolClient,
    RemoteWitnessProtocolError, RemoteWitnessUnavailable,
)


def _wire_response(response):
    return {
        "receipt_envelope_b64": base64.b64encode(response.receipt_envelope).decode("ascii"),
        "record": None if response.record is None else {
            "generation": response.record.generation,
            "sequence": response.record.sequence,
            "request_id": response.record.request_id,
            "request_digest": response.record.request_digest,
            "record_digest": response.record.record_digest,
            "envelope_digest": response.record.envelope_digest,
            "previous_record_digest": response.record.previous_record_digest,
            "root_position": response.record.root_position,
            "continuity_position": response.record.continuity_position,
            "continuity_commit_digest": response.record.continuity_commit_digest,
        },
    }


def _write_key(path: Path, key):
    path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ))


def _issue_ca(common_name: str):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    cert = (
        x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=2))
        .add_extension(x509.BasicConstraints(ca=True, path_length=1), critical=True)
        .add_extension(x509.KeyUsage(
            digital_signature=True, content_commitment=False, key_encipherment=False,
            data_encipherment=False, key_agreement=False, key_cert_sign=True,
            crl_sign=True, encipher_only=False, decipher_only=False,
        ), critical=True)
        .sign(key, hashes.SHA256())
    )
    return key, cert


def _issue_leaf(ca_key, ca_cert, common_name: str, *, usage: str, server_ip: bool = False):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    builder = (
        x509.CertificateBuilder().subject_name(subject).issuer_name(ca_cert.subject)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(
            digital_signature=True, content_commitment=False, key_encipherment=True,
            data_encipherment=False, key_agreement=False, key_cert_sign=False,
            crl_sign=False, encipher_only=False, decipher_only=False,
        ), critical=True)
    )
    if usage == "server":
        builder = builder.add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        if server_ip:
            builder = builder.add_extension(
                x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
                critical=False,
            )
    else:
        builder = builder.add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False)
    return key, builder.sign(ca_key, hashes.SHA256())


def _write_cert(path: Path, cert):
    path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))


class _MtlsWitnessHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        return

    def _send(self, status, value):
        raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _authenticate(self, operation):
        return self.server.authenticator.authenticate_tls_socket(
            self.connection,
            witness_id=self.server.namespace.witness_id,
            namespace_id=self.server.namespace.namespace_id,
            operation=operation,
        )

    def _auth_error(self, exc):
        if isinstance(exc, RemoteWitnessMtlsAuthenticationError):
            self._send(401, {"error": {"code": str(exc)}})
        elif isinstance(exc, RemoteWitnessMtlsAuthorizationError):
            self._send(403, {"error": {"code": str(exc)}})
        else:
            self._send(400, {"error": {"code": "BAD_REQUEST"}})

    def do_GET(self):
        parsed = urlsplit(self.path)
        namespace = self.server.namespace
        prefix = f"/v1/witnesses/{namespace.witness_id}/namespaces/{namespace.namespace_id}"
        if not parsed.path.startswith(prefix):
            self._send(404, {"error": {"code": "NOT_FOUND"}})
            return
        suffix = parsed.path[len(prefix):]
        try:
            if suffix == "/head":
                principal = self._authenticate("GET_HEAD")
                response = self.server.service.get_head(
                    namespace, principal_id=principal.principal_id,
                    challenge_nonce=parse_qs(parsed.query)["challenge_nonce"][0],
                )
            elif suffix.startswith("/requests/"):
                principal = self._authenticate("GET_REQUEST")
                request_id = unquote(suffix.rsplit("/", 1)[1])
                query = parse_qs(parsed.query)
                response = self.server.service.get_request(
                    namespace, principal_id=principal.principal_id,
                    request_id=request_id, request_digest=query["request_digest"][0],
                    challenge_nonce=query["challenge_nonce"][0],
                )
            else:
                self._send(404, {"error": {"code": "NOT_FOUND"}})
                return
            self._send(200, _wire_response(response))
        except (RemoteWitnessMtlsAuthenticationError, RemoteWitnessMtlsAuthorizationError) as exc:
            self._auth_error(exc)
        except Exception:
            self._send(400, {"error": {"code": "BAD_REQUEST"}})

    def do_POST(self):
        namespace = self.server.namespace
        prefix = f"/v1/witnesses/{namespace.witness_id}/namespaces/{namespace.namespace_id}"
        if urlsplit(self.path).path != prefix + "/advance-cas":
            self._send(404, {"error": {"code": "NOT_FOUND"}})
            return
        try:
            principal = self._authenticate("ADVANCE_CAS")
            size = int(self.headers.get("Content-Length", "0"))
            if size <= 0 or size > 65536:
                self._send(413, {"error": {"code": "REQUEST_SIZE_INVALID"}})
                return
            payload = json.loads(self.rfile.read(size).decode("utf-8"))
            if "principal_id" in payload:
                self._send(400, {"error": {"code": "CALLER_IDENTITY_MUST_NOT_BE_IN_BODY"}})
                return
            response = self.server.service.advance_cas(
                namespace, principal_id=principal.principal_id,
                request_id=payload["request_id"], request_digest=payload["request_digest"],
                request_payload=payload["request_payload"],
                expected_sequence=payload["expected_sequence"],
                expected_record_digest=payload["expected_record_digest"],
                record_digest=payload["record_digest"],
                envelope=base64.b64decode(payload["envelope_b64"], validate=True),
                challenge_nonce=payload["challenge_nonce"],
            )
            self._send(200, _wire_response(response))
        except (RemoteWitnessMtlsAuthenticationError, RemoteWitnessMtlsAuthorizationError) as exc:
            self._auth_error(exc)
        except Exception:
            self._send(400, {"error": {"code": "BAD_REQUEST"}})


class _TlsHTTPServer(ThreadingHTTPServer):
    """Wrap each accepted socket and finish mTLS before HTTP parsing."""

    daemon_threads = True

    def __init__(self, server_address, request_handler, tls_context):
        self.tls_context = tls_context
        super().__init__(server_address, request_handler)

    def get_request(self):
        raw_socket, address = super().get_request()
        raw_socket.settimeout(5.0)
        try:
            tls_socket = self.tls_context.wrap_socket(raw_socket, server_side=True)
        except (OSError, ssl.SSLError, TimeoutError):
            raw_socket.close()
            # socketserver's request loop catches OSError and continues. Do not
            # accept another socket here: doing so would block shutdown() while
            # waiting for a new connection after a rejected TLS handshake.
            raise
        tls_socket.settimeout(None)
        return tls_socket, address


class RemoteWitnessMtlsIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.directory = Path(cls.tmp.name)

        cls.ca_key, cls.ca_cert = _issue_ca("remote-witness-test-root")
        cls.server_key, cls.server_cert = _issue_leaf(
            cls.ca_key, cls.ca_cert, "remote-witness-test-server",
            usage="server", server_ip=True,
        )
        cls.admin_key, cls.admin_cert = _issue_leaf(
            cls.ca_key, cls.ca_cert, "remote-witness-client-admin", usage="client")
        cls.reader_key, cls.reader_cert = _issue_leaf(
            cls.ca_key, cls.ca_cert, "remote-witness-client-reader", usage="client")
        cls.revoked_key, cls.revoked_cert = _issue_leaf(
            cls.ca_key, cls.ca_cert, "remote-witness-client-revoked", usage="client")
        cls.unknown_key, cls.unknown_cert = _issue_leaf(
            cls.ca_key, cls.ca_cert, "remote-witness-client-unknown", usage="client")
        cls.bad_ca_key, cls.bad_ca_cert = _issue_ca("remote-witness-untrusted-root")
        cls.untrusted_client_key, cls.untrusted_client_cert = _issue_leaf(
            cls.bad_ca_key, cls.bad_ca_cert, "remote-witness-untrusted-client", usage="client")

        def save(name, key=None, cert=None):
            key_path = cls.directory / f"{name}.key"
            cert_path = cls.directory / f"{name}.crt"
            if key is not None:
                _write_key(key_path, key)
            if cert is not None:
                _write_cert(cert_path, cert)
            return (str(cert_path) if cert is not None else None,
                    str(key_path) if key is not None else None)

        cls.ca_path = cls.directory / "ca.crt"
        _write_cert(cls.ca_path, cls.ca_cert)
        cls.bad_ca_path = cls.directory / "bad-ca.crt"
        _write_cert(cls.bad_ca_path, cls.bad_ca_cert)
        cls.server_cert_path, cls.server_key_path = save(
            "server", cls.server_key, cls.server_cert)
        cls.admin_cert_path, cls.admin_key_path = save(
            "admin", cls.admin_key, cls.admin_cert)
        cls.reader_cert_path, cls.reader_key_path = save(
            "reader", cls.reader_key, cls.reader_cert)
        cls.revoked_cert_path, cls.revoked_key_path = save(
            "revoked", cls.revoked_key, cls.revoked_cert)
        cls.unknown_cert_path, cls.unknown_key_path = save(
            "unknown", cls.unknown_key, cls.unknown_cert)
        cls.untrusted_cert_path, cls.untrusted_key_path = save(
            "untrusted", cls.untrusted_client_key, cls.untrusted_client_cert)

        def binding(cert, principal, operations, status="ACTIVE"):
            return RemoteWitnessMtlsPrincipalBinding(
                certificate_sha256=cert.fingerprint(hashes.SHA256()).hex(),
                principal_id=principal,
                witness_ids=frozenset({"witness-mtls-A"}),
                namespace_ids=frozenset({"namespace-mtls-A"}),
                operations=frozenset(operations),
                status=status,
            )

        cls.snapshot = RemoteWitnessMtlsTrustSnapshot(
            trust_revision=7,
            bindings=(
                binding(cls.admin_cert, "remote-witness-admin", {
                    "GET_HEAD", "ADVANCE_CAS", "GET_REQUEST", "GET_AUDIT", "GET_TRUST_STATUS"}),
                binding(cls.reader_cert, "remote-witness-reader", {"GET_HEAD", "GET_REQUEST"}),
                binding(cls.revoked_cert, "remote-witness-revoked", {"GET_HEAD"}, "REVOKED"),
            ),
        )
        cls.authenticator = RemoteWitnessMtlsAuthenticator(cls.snapshot)
        cls.namespace = RemoteWitnessNamespace(
            "witness-mtls-A", "namespace-mtls-A", "remote-root-mtls-A", 1, 7)
        cls.service = InMemoryRemoteWitnessServiceFake(
            cls.namespace, key_id="remote-service-key",
            signing_key=bytes(range(32)),
            allowed_principals=("remote-witness-admin", "remote-witness-reader"),
        )
        tls_context = create_remote_witness_mtls_server_context(
            server_certfile=cls.server_cert_path,
            server_keyfile=cls.server_key_path,
            client_ca_file=str(cls.ca_path),
        )
        cls.server = _TlsHTTPServer(("127.0.0.1", 0), _MtlsWitnessHandler, tls_context)
        cls.server.namespace = cls.namespace
        cls.server.service = cls.service
        cls.server.authenticator = cls.authenticator
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"https://127.0.0.1:{cls.server.server_port}"
        cls.service_trust = cls.service.trust_snapshot()
        cls.admin_transport = HTTPRemoteWitnessTransport(
            cls.base_url, ca_file=str(cls.ca_path),
            client_certfile=cls.admin_cert_path, client_keyfile=cls.admin_key_path,
            timeout=3.0,
        )
        # Deliberately not the server-mapped principal: this value must never be
        # transmitted or used as authentication. The peer certificate is authority.
        cls.admin_client = RemoteWitnessProtocolClient(
            cls.admin_transport, cls.namespace, cls.service_trust,
            principal_id="client-local-claimed-name",
        )

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3.0)
        cls.tmp.cleanup()

    def _client(self, cert_path, key_path, *, ca_path=None, principal="local-client-config"):
        transport = HTTPRemoteWitnessTransport(
            self.base_url, ca_file=str(ca_path or self.ca_path),
            client_certfile=cert_path, client_keyfile=key_path, timeout=3.0,
        )
        return RemoteWitnessProtocolClient(
            transport, self.namespace, self.service_trust, principal_id=principal,
        )

    def test_mtls_peer_certificate_maps_to_principal_and_protocol_roundtrips(self):
        self.assertIsNone(self.admin_client.get_head())
        record = self.admin_client.advance_cas(
            request_id="mtls-request-1", request={"checkpoint": "mtls"},
            expected_sequence=0, expected_record_digest="0" * 64,
            record_digest="a" * 64,
        )
        self.assertEqual(record.sequence, 1)
        self.assertEqual(self.admin_client.get_head(), record)
        mapped = self.authenticator.authenticate_peer_certificate_der(
            self.admin_cert.public_bytes(serialization.Encoding.DER),
            witness_id="witness-mtls-A", namespace_id="namespace-mtls-A",
            operation="GET_HEAD",
        )
        self.assertEqual(mapped.principal_id, "remote-witness-admin")
        self.assertNotEqual(mapped.principal_id, self.admin_client.principal_id)

    def test_server_requires_client_certificate_at_tls_handshake(self):
        context = ssl.create_default_context(cafile=str(self.ca_path))
        opener = build_opener(HTTPSHandler(context=context))
        request = Request(self.base_url + "/v1/witnesses/witness-mtls-A/namespaces/namespace-mtls-A/head")
        with self.assertRaises((URLError, ssl.SSLError, OSError)):
            opener.open(request, timeout=3.0)

    def test_server_rejects_client_certificate_from_untrusted_ca(self):
        client = self._client(self.untrusted_cert_path, self.untrusted_key_path)
        with self.assertRaises(RemoteWitnessUnavailable):
            client.get_head()

    def test_trusted_but_unregistered_client_certificate_is_rejected_by_gateway(self):
        client = self._client(self.unknown_cert_path, self.unknown_key_path)
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "UNKNOWN_CLIENT_CERTIFICATE"):
            client.get_head()

    def test_revoked_certificate_is_rejected_by_gateway(self):
        client = self._client(self.revoked_cert_path, self.revoked_key_path)
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "CLIENT_CERTIFICATE_REVOKED_OR_DISABLED"):
            client.get_head()

    def test_read_only_principal_cannot_advance(self):
        client = self._client(self.reader_cert_path, self.reader_key_path)
        before = client.get_head()
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "OPERATION_NOT_PERMITTED"):
            client.advance_cas(
                request_id="reader-denied", request={"checkpoint": "must-deny"},
                expected_sequence=0 if before is None else before.sequence,
                expected_record_digest="0" * 64 if before is None else before.record_digest,
                record_digest="b" * 64,
            )
        self.assertEqual(self.admin_client.get_head(), before)

    def test_namespace_scope_is_deny_by_default(self):
        der = self.admin_cert.public_bytes(serialization.Encoding.DER)
        with self.assertRaisesRegex(RemoteWitnessMtlsAuthorizationError, "WITNESS_NAMESPACE_SCOPE_DENIED"):
            self.authenticator.authenticate_peer_certificate_der(
                der, witness_id="other-witness", namespace_id="namespace-mtls-A",
                operation="GET_HEAD",
            )
        with self.assertRaisesRegex(RemoteWitnessMtlsAuthorizationError, "WITNESS_NAMESPACE_SCOPE_DENIED"):
            self.authenticator.authenticate_peer_certificate_der(
                der, witness_id="witness-mtls-A", namespace_id="other-namespace",
                operation="GET_HEAD",
            )

    def test_invalid_or_missing_peer_certificate_fails_closed(self):
        with self.assertRaisesRegex(RemoteWitnessMtlsAuthenticationError, "CLIENT_CERTIFICATE_REQUIRED"):
            self.authenticator.authenticate_peer_certificate_der(
                b"", witness_id="witness-mtls-A",
                namespace_id="namespace-mtls-A", operation="GET_HEAD",
            )
        with self.assertRaises(RemoteWitnessMtlsAuthenticationError):
            self.authenticator.authenticate_peer_certificate_der(
                b"not-a-certificate", witness_id="witness-mtls-A",
                namespace_id="namespace-mtls-A", operation="GET_HEAD",
            )

    def test_duplicate_fingerprint_is_rejected_in_trust_snapshot(self):
        binding = self.snapshot.bindings[0]
        with self.assertRaisesRegex(RemoteWitnessMtlsError, "duplicate certificate fingerprint"):
            RemoteWitnessMtlsTrustSnapshot(trust_revision=8, bindings=(binding, binding))

    def test_untrusted_server_ca_is_rejected_by_client(self):
        transport = HTTPRemoteWitnessTransport(
            self.base_url, ca_file=str(self.bad_ca_path),
            client_certfile=self.admin_cert_path, client_keyfile=self.admin_key_path,
            timeout=3.0,
        )
        client = RemoteWitnessProtocolClient(
            transport, self.namespace, self.service_trust,
            principal_id="local-client-config",
        )
        with self.assertRaises(RemoteWitnessUnavailable):
            client.get_head()


if __name__ == "__main__":
    unittest.main()
