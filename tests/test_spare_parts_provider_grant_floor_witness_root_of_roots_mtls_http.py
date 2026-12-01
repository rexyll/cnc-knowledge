from __future__ import annotations

import datetime as dt
import http.client
import ipaddress
import json
import os
import ssl
import tempfile
import threading
import unittest
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_mtls_http import (
    HTTPSRootOfRootsTransport,
    RootOfRootsHTTPNamespace,
    RootOfRootsHTTPRemoteError,
    create_root_of_roots_mtls_http_server,
)
from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import (
    RootOfRootsConflict,
    root_of_roots_request_digest,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_durable_trust_registry import (
    SQLiteRemoteWitnessTrustRegistry,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_mtls_identity import (
    create_remote_witness_mtls_server_context,
)

WITNESS = "round129-witness"
BUSINESS_NAMESPACE = "/cnc/migration/isolated/round129/"
NAMESPACE_GENERATION = "round129-generation"
REGISTRY_NAMESPACE = "root-of-roots-round129"
OPERATIONS = {"INITIALIZE", "ADVANCE_CAS", "GET_HEAD", "GET_REQUEST", "GET_RECORD"}


def _make_ca():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "CNC Round129 Test CA")])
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


class _RootOfRootsService:
    def __init__(self):
        self.calls = {"initialize": 0, "advance_cas": 0, "get_head": 0, "get_request": 0, "get_record": 0}
        self.failure = None
        self.last_request = None
        self.requests = {}
        self.drop_next_advance_response = False

    def _count(self, operation):
        self.calls[operation] += 1
        if self.failure is not None:
            raise self.failure

    def initialize(self, request):
        self._count("initialize")
        self.last_request = dict(request)
        self.requests[request["request_id"]] = dict(request)
        return {"operation": "INITIALIZE", "outcome": "COMMITTED", "request": dict(request)}

    def advance_cas(self, request):
        self._count("advance_cas")
        self.last_request = dict(request)
        self.requests[request["request_id"]] = dict(request)
        if self.drop_next_advance_response:
            self.drop_next_advance_response = False
            # The test double commits the original request before the gateway
            # observes a lost response. The client must resolve, not retry.
            raise ConnectionError("simulated connection loss after commit")
        return {"operation": "ADVANCE_CAS", "outcome": "COMMITTED", "request": dict(request)}

    def get_head(self, witness_id, namespace_id, nonce):
        self._count("get_head")
        return {
            "operation": "GET_HEAD", "witness_id": witness_id,
            "namespace_id": namespace_id, "nonce": nonce, "head": None,
        }

    def get_request(self, witness_id, namespace_id, request_id, request_digest, nonce):
        self._count("get_request")
        request = self.requests.get(request_id)
        return {
            "operation": "GET_REQUEST", "witness_id": witness_id,
            "namespace_id": namespace_id, "request_id": request_id,
            "request_digest": request_digest, "nonce": nonce,
            "outcome": "COMMITTED" if request is not None else "NOT_FOUND",
            "record": request,
        }

    def get_record(self, witness_id, namespace_id, external_sequence, nonce):
        self._count("get_record")
        return {
            "operation": "GET_RECORD",
            "outcome": "RECORD",
            "witness_id": witness_id,
            "namespace_id": namespace_id,
            "external_sequence": external_sequence,
            "nonce": nonce,
            "record": {"external_sequence": external_sequence},
            "head": {"external_sequence": external_sequence + 1},
        }


class RootOfRootsMtlsHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.ca_key, self.ca_cert = _make_ca()
        self.server_key, self.server_cert = _make_leaf(
            self.ca_key, self.ca_cert, "localhost", server=True)
        self.client_key, self.client_cert = _make_leaf(
            self.ca_key, self.ca_cert, "round129-client")
        self.unknown_key, self.unknown_cert = _make_leaf(
            self.ca_key, self.ca_cert, "round129-unregistered")
        self.reader_key, self.reader_cert = _make_leaf(
            self.ca_key, self.ca_cert, "round129-read-only")
        self.server_cert_path, self.server_key_path = _write_pair(
            self.directory, "server", self.server_key, self.server_cert)
        self.client_cert_path, self.client_key_path = _write_pair(
            self.directory, "client", self.client_key, self.client_cert)
        self.unknown_cert_path, self.unknown_key_path = _write_pair(
            self.directory, "unknown", self.unknown_key, self.unknown_cert)
        self.reader_cert_path, self.reader_key_path = _write_pair(
            self.directory, "reader", self.reader_key, self.reader_cert)
        self.ca_path = self.directory / "ca.pem"
        self.ca_path.write_bytes(self.ca_cert.public_bytes(serialization.Encoding.PEM))

        self.namespace = RootOfRootsHTTPNamespace(
            WITNESS, BUSINESS_NAMESPACE, NAMESPACE_GENERATION, REGISTRY_NAMESPACE)
        self.service = _RootOfRootsService()
        self.registry = SQLiteRemoteWitnessTrustRegistry(
            self.directory / "trust-registry.sqlite",
            admin_principal_ids={"round129-admin"},
        )
        registered = self.registry.register_certificate(
            self.client_cert.public_bytes(serialization.Encoding.DER),
            principal_id="round129-client",
            witness_ids={WITNESS},
            namespace_ids={REGISTRY_NAMESPACE},
            operations=OPERATIONS,
            actor_principal_id="round129-admin",
            expected_trust_revision=self.registry.trust_revision,
            request_id="round129-register-client",
        )
        self.client_fingerprint = registered.certificate_sha256

        server_context = create_remote_witness_mtls_server_context(
            server_certfile=str(self.server_cert_path),
            server_keyfile=str(self.server_key_path),
            client_ca_file=str(self.ca_path),
        )
        self.server = create_root_of_roots_mtls_http_server(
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

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.temp.cleanup()

    def _transport(self, cert, key):
        return HTTPSRootOfRootsTransport(
            self.base_url,
            namespace=self.namespace,
            ca_file=str(self.ca_path),
            client_certfile=str(cert),
            client_keyfile=str(key),
            timeout=3,
        )

    def _request(self, operation="ADVANCE_CAS"):
        return {
            "format": "cnc-root-of-roots-request-v1",
            "operation": operation,
            "witness_id": WITNESS,
            "namespace_id": BUSINESS_NAMESPACE,
            "namespace_generation": NAMESPACE_GENERATION,
            "request_id": "round129-request-1",
            "nonce": "1" * 64,
            "expected_external_sequence": 1,
            "expected_record_digest": "a" * 64,
            "expected_checkpoint_position": 1,
            "expected_checkpoint_digest": "b" * 64,
            "expected_absent": False,
            "certificate": {"fixture": "not-a-real-quorum-certificate"},
        }

    def _raw(self, method, path, *, body=None, headers=None, cert_path=None, key_path=None):
        context = ssl.create_default_context(cafile=str(self.ca_path))
        if cert_path is not None:
            context.load_cert_chain(str(cert_path), str(key_path))
        connection = http.client.HTTPSConnection(
            "127.0.0.1", self.server.server_port, context=context, timeout=3)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def _prefix(self):
        from urllib.parse import quote
        return (
            f"/v1/root-of-roots/witnesses/{quote(WITNESS, safe='')}"
            f"/scopes/{quote(REGISTRY_NAMESPACE, safe='')}"
        )

    def test_real_tls_round_trip_covers_all_four_root_of_roots_operations(self):
        init = self._request("INITIALIZE")
        init["expected_external_sequence"] = 0
        init["expected_record_digest"] = "0" * 64
        init["expected_checkpoint_position"] = 0
        init["expected_checkpoint_digest"] = "0" * 64
        init["expected_absent"] = True
        self.assertEqual(self.transport.initialize(init)["operation"], "INITIALIZE")
        self.assertEqual(self.transport.advance_cas(self._request())["operation"], "ADVANCE_CAS")
        self.assertEqual(self.transport.get_head(WITNESS, BUSINESS_NAMESPACE, "2" * 64)["operation"], "GET_HEAD")
        self.assertEqual(
            self.transport.get_request(WITNESS, BUSINESS_NAMESPACE, "round129-request-1", "c" * 64, "3" * 64)["operation"],
            "GET_REQUEST",
        )
        self.assertEqual(
            self.service.calls,
            {"initialize": 1, "advance_cas": 1, "get_head": 1, "get_request": 1, "get_record": 0},
        )

    def test_unregistered_certificate_is_rejected_before_service_call(self):
        transport = self._transport(self.unknown_cert_path, self.unknown_key_path)
        with self.assertRaises(RootOfRootsHTTPRemoteError) as caught:
            transport.get_head(WITNESS, BUSINESS_NAMESPACE, "4" * 64)
        self.assertEqual(caught.exception.status, 401)
        self.assertEqual(sum(self.service.calls.values()), 0)

    def test_certificate_revocation_applies_on_next_request(self):
        self.registry.revoke_certificate(
            self.client_fingerprint,
            actor_principal_id="round129-admin",
            expected_trust_revision=self.registry.trust_revision,
            request_id="round129-revoke-client",
        )
        with self.assertRaises(RootOfRootsHTTPRemoteError) as caught:
            self.transport.get_head(WITNESS, BUSINESS_NAMESPACE, "5" * 64)
        self.assertEqual(caught.exception.status, 401)
        self.assertEqual(sum(self.service.calls.values()), 0)

    def test_newly_registered_certificate_is_visible_without_gateway_restart(self):
        self.registry.register_certificate(
            self.reader_cert.public_bytes(serialization.Encoding.DER),
            principal_id="round129-reader",
            witness_ids={WITNESS},
            namespace_ids={REGISTRY_NAMESPACE},
            operations={"GET_HEAD"},
            actor_principal_id="round129-admin",
            expected_trust_revision=self.registry.trust_revision,
            request_id="round129-register-reader",
        )
        reader = self._transport(self.reader_cert_path, self.reader_key_path)
        self.assertEqual(reader.get_head(WITNESS, BUSINESS_NAMESPACE, "6" * 64)["operation"], "GET_HEAD")
        self.assertEqual(self.service.calls["get_head"], 1)

    def test_operation_scope_denial_happens_before_service_call(self):
        self.registry.register_certificate(
            self.reader_cert.public_bytes(serialization.Encoding.DER),
            principal_id="round129-read-only",
            witness_ids={WITNESS},
            namespace_ids={REGISTRY_NAMESPACE},
            operations={"GET_HEAD"},
            actor_principal_id="round129-admin",
            expected_trust_revision=self.registry.trust_revision,
            request_id="round129-register-read-only",
        )
        reader = self._transport(self.reader_cert_path, self.reader_key_path)
        with self.assertRaises(RootOfRootsHTTPRemoteError) as caught:
            reader.advance_cas(self._request())
        self.assertEqual(caught.exception.status, 403)
        self.assertEqual(self.service.calls["advance_cas"], 0)

    def test_spoofed_principal_header_is_rejected(self):
        status, _ = self._raw(
            "GET", self._prefix() + "/head?challenge_nonce=" + "7" * 64,
            headers={"X-Principal-Id": "round129-admin"},
            cert_path=self.client_cert_path, key_path=self.client_key_path)
        self.assertEqual(status, 400)
        self.assertEqual(sum(self.service.calls.values()), 0)

    def test_request_business_namespace_and_generation_must_match_fixed_route(self):
        request = self._request()
        request["namespace_generation"] = "attacker-generation"
        status, _ = self._raw(
            "POST", self._prefix() + "/advance-cas",
            body=json.dumps(request).encode(),
            headers={"Content-Type": "application/json"},
            cert_path=self.client_cert_path, key_path=self.client_key_path)
        self.assertEqual(status, 400)
        self.assertEqual(self.service.calls["advance_cas"], 0)

    def test_duplicate_json_key_is_rejected_before_service_call(self):
        raw = (
            b'{"format":"cnc-root-of-roots-request-v1","operation":"ADVANCE_CAS",'
            b'"operation":"INITIALIZE"}'
        )
        status, _ = self._raw(
            "POST", self._prefix() + "/advance-cas",
            body=raw, headers={"Content-Type": "application/json"},
            cert_path=self.client_cert_path, key_path=self.client_key_path)
        self.assertEqual(status, 400)
        self.assertEqual(self.service.calls["advance_cas"], 0)

    def test_duplicate_query_parameter_is_rejected(self):
        status, _ = self._raw(
            "GET", self._prefix() + "/head?challenge_nonce=" + "8" * 64
            + "&challenge_nonce=" + "9" * 64,
            cert_path=self.client_cert_path, key_path=self.client_key_path)
        self.assertEqual(status, 400)
        self.assertEqual(self.service.calls["get_head"], 0)

    def test_oversized_request_is_rejected_without_service_call(self):
        body = b"{" + b" " * 9000 + b"}"
        status, _ = self._raw(
            "POST", self._prefix() + "/advance-cas",
            body=body, headers={"Content-Type": "application/json"},
            cert_path=self.client_cert_path, key_path=self.client_key_path)
        self.assertEqual(status, 413)
        self.assertEqual(self.service.calls["advance_cas"], 0)

    def test_missing_client_certificate_fails_tls_handshake(self):
        with self.assertRaises((ssl.SSLError, OSError, http.client.HTTPException)):
            self._raw(
                "GET", self._prefix() + "/head?challenge_nonce=" + "a" * 64)

    def test_unsupported_methods_and_routes_are_not_exposed(self):
        status, _ = self._raw(
            "PUT", self._prefix() + "/advance-cas",
            cert_path=self.client_cert_path, key_path=self.client_key_path)
        self.assertEqual(status, 405)
        status, _ = self._raw(
            "GET", self._prefix() + "/admin",
            cert_path=self.client_cert_path, key_path=self.client_key_path)
        self.assertEqual(status, 404)
        self.assertEqual(sum(self.service.calls.values()), 0)

    def test_invalid_content_type_is_rejected_after_auth_before_service_call(self):
        status, _ = self._raw(
            "POST", self._prefix() + "/advance-cas",
            body=b"{}",
            headers={"Content-Type": "text/plain"},
            cert_path=self.client_cert_path, key_path=self.client_key_path)
        self.assertEqual(status, 400)
        self.assertEqual(self.service.calls["advance_cas"], 0)


    def test_get_record_route_and_transport_are_scoped_and_authorized(self):
        response = self.transport.get_record(
            WITNESS, BUSINESS_NAMESPACE, 4, "7" * 64
        )
        self.assertEqual(response["operation"], "GET_RECORD")
        self.assertEqual(response["external_sequence"], 4)
        self.assertEqual(self.service.calls["get_record"], 1)
        self.assertEqual(self.service.calls["get_head"], 0)

    def test_lost_advance_response_is_resolved_by_original_request_id(self):
        request = self._request()
        request["request_id"] = "round129-lost-response-request"
        self.service.drop_next_advance_response = True
        with self.assertRaises(RootOfRootsHTTPRemoteError) as caught:
            self.transport.advance_cas(request)
        self.assertEqual(caught.exception.status, 504)
        self.assertEqual(self.service.calls["advance_cas"], 1)

        recovered = self.transport.get_request(
            WITNESS,
            BUSINESS_NAMESPACE,
            request["request_id"],
            root_of_roots_request_digest(request),
            "d" * 64,
        )
        self.assertEqual(recovered["operation"], "GET_REQUEST")
        self.assertEqual(recovered["outcome"], "COMMITTED")
        self.assertEqual(recovered["record"]["request_id"], request["request_id"])
        self.assertEqual(self.service.calls["advance_cas"], 1)
        self.assertEqual(self.service.calls["get_request"], 1)

    def test_transport_preserves_http_conflict_without_automatic_retry(self):
        self.service.failure = RootOfRootsConflict("EXTERNAL_HIGH_WATER_CAS_CONFLICT")
        with self.assertRaises(RootOfRootsHTTPRemoteError) as caught:
            self.transport.advance_cas(self._request())
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(self.service.calls["advance_cas"], 1)


if __name__ == "__main__":
    unittest.main()
