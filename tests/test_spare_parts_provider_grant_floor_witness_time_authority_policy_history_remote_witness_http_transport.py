from __future__ import annotations

import base64
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

import rfc8785
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_http_transport import (
    HTTPRemoteWitnessTransport,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_protocol import (
    InMemoryRemoteWitnessServiceFake, RemoteOutcomeUnknown, RemoteWitnessConflict,
    RemoteWitnessNamespace, RemoteWitnessProtocolClient, RemoteWitnessProtocolError,
    RemoteWitnessUnavailable,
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


class _WitnessHTTPHandler(BaseHTTPRequestHandler):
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

    def _context(self, parsed):
        namespace = self.server.namespace
        expected = (
            f"/v1/witnesses/{namespace.witness_id}/namespaces/{namespace.namespace_id}"
        )
        if not parsed.path.startswith(expected):
            raise ValueError("NAMESPACE_OR_EPOCH_MISMATCH")
        return namespace, parsed.path[len(expected):]

    def do_GET(self):
        parsed = urlsplit(self.path)
        query = parse_qs(parsed.query)
        try:
            namespace, suffix = self._context(parsed)
            principal = self.server.mapped_principal  # test gateway identity mapping
            if suffix == "/head":
                if self.server.redirect_next_head:
                    self.server.redirect_next_head = False
                    self.send_response(302)
                    self.send_header("Location", "https://redirect.invalid/steal")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if self.server.corrupt_next_head_response:
                    self.server.corrupt_next_head_response = False
                    self._send(200, {"unexpected": "shape"})
                    return
                if self.server.oversize_next_head_response:
                    self.server.oversize_next_head_response = False
                    self._send(200, {"large": "x" * 10000})
                    return
                response = self.server.service.get_head(
                    namespace, principal_id=principal,
                    challenge_nonce=query["challenge_nonce"][0],
                )
                self._send(200, _wire_response(response))
                return
            if suffix.startswith("/requests/"):
                request_id = unquote(suffix.rsplit("/", 1)[1])
                response = self.server.service.get_request(
                    namespace, principal_id=principal, request_id=request_id,
                    request_digest=query["request_digest"][0],
                    challenge_nonce=query["challenge_nonce"][0],
                )
                self._send(200, _wire_response(response))
                return
            self._send(404, {"error": {"code": "NOT_FOUND"}})
        except RemoteWitnessConflict as exc:
            self._send(409, {"error": {"code": str(exc)}})
        except RemoteWitnessUnavailable as exc:
            self._send(503, {"error": {"code": str(exc)}})
        except RemoteWitnessProtocolError as exc:
            self._send(403 if "PERMISSION_DENIED" in str(exc) else 400,
                       {"error": {"code": str(exc)}})
        except Exception:
            self._send(400, {"error": {"code": "BAD_REQUEST"}})

    def do_POST(self):
        parsed = urlsplit(self.path)
        try:
            namespace, suffix = self._context(parsed)
            if suffix != "/advance-cas":
                self._send(404, {"error": {"code": "NOT_FOUND"}})
                return
            size = int(self.headers.get("Content-Length", "0"))
            if size <= 0 or size > 65536:
                self._send(413, {"error": {"code": "REQUEST_SIZE_INVALID"}})
                return
            payload = json.loads(self.rfile.read(size).decode("utf-8"))
            self.server.principal_field_seen = self.server.principal_field_seen or "principal_id" in payload
            response = self.server.service.advance_cas(
                namespace, principal_id=self.server.mapped_principal,
                request_id=payload["request_id"],
                request_digest=payload["request_digest"],
                request_payload=payload["request_payload"],
                expected_sequence=payload["expected_sequence"],
                expected_record_digest=payload["expected_record_digest"],
                record_digest=payload["record_digest"],
                envelope=base64.b64decode(payload["envelope_b64"], validate=True),
                challenge_nonce=payload["challenge_nonce"],
            )
            if self.server.corrupt_next_advance_response:
                self.server.corrupt_next_advance_response = False
                self._send(200, {"broken": True})
                return
            if self.server.oversize_next_advance_response:
                self.server.oversize_next_advance_response = False
                self._send(200, {"large": "x" * 10000})
                return
            self._send(200, _wire_response(response))
        except RemoteOutcomeUnknown as exc:
            self._send(504, {"error": {"code": str(exc)}})
        except RemoteWitnessConflict as exc:
            self._send(409, {"error": {"code": str(exc)}})
        except RemoteWitnessUnavailable as exc:
            self._send(503, {"error": {"code": str(exc)}})
        except RemoteWitnessProtocolError as exc:
            self._send(403 if "PERMISSION_DENIED" in str(exc) else 400,
                       {"error": {"code": str(exc)}})
        except Exception:
            self._send(400, {"error": {"code": "BAD_REQUEST"}})


class HTTPRemoteWitnessTransportTests(unittest.TestCase):
    def setUp(self):
        self.namespace = RemoteWitnessNamespace(
            "witness-http-A", "policy-history-http-A", "root-http-A", 1, 1)
        self.service = InMemoryRemoteWitnessServiceFake(
            self.namespace, key_id="http-service-key",
            signing_key=Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33))),
        )
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _WitnessHTTPHandler)
        self.server.namespace = self.namespace
        self.server.service = self.service
        self.server.mapped_principal = "cnc-knowledge-test-client"
        self.server.principal_field_seen = False
        self.server.corrupt_next_advance_response = False
        self.server.redirect_next_head = False
        self.server.corrupt_next_head_response = False
        self.server.oversize_next_head_response = False
        self.server.oversize_next_advance_response = False
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        base_url = f"http://127.0.0.1:{self.server.server_port}"
        self.transport = HTTPRemoteWitnessTransport(
            base_url, allow_insecure_loopback=True, timeout=2.0)
        self.client = RemoteWitnessProtocolClient(
            self.transport, self.namespace, self.service.trust_snapshot(),
            principal_id="cnc-knowledge-test-client",
        )
        self.zero = "0" * 64

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2.0)

    def request_payload(self):
        return {"checkpoint_digest": "b" * 64, "phase": "ADVANCE"}

    def request_digest(self):
        return self.client.make_request_digest(
            request_id="http-request-1", request=self.request_payload(),
            expected_sequence=0, expected_record_digest=self.zero,
            record_digest="a" * 64,
        )

    def test_http_get_head_and_advance_round_trip(self):
        self.assertIsNone(self.client.get_head())
        record = self.client.advance_cas(
            request_id="http-request-1", request=self.request_payload(),
            expected_sequence=0, expected_record_digest=self.zero,
            record_digest="a" * 64,
        )
        self.assertEqual((record.sequence, record.root_position, record.continuity_position), (1, 1, 1))
        self.assertEqual(self.client.get_head(), record)

    def test_mtls_principal_is_not_sent_in_body_or_header(self):
        self.client.advance_cas(
            request_id="http-request-1", request=self.request_payload(),
            expected_sequence=0, expected_record_digest=self.zero,
            record_digest="a" * 64,
        )
        self.assertFalse(self.server.principal_field_seen)

    def test_lost_http_response_resolves_by_original_request_id(self):
        self.service.drop_advance_response_once = True
        record = self.client.advance_cas(
            request_id="http-request-1", request=self.request_payload(),
            expected_sequence=0, expected_record_digest=self.zero,
            record_digest="a" * 64,
        )
        self.assertEqual(record.sequence, 1)
        self.assertEqual(self.client.get_request("http-request-1", record.request_digest), record)

    def test_malformed_http_response_after_post_is_treated_as_unknown(self):
        self.server.corrupt_next_advance_response = True
        record = self.client.advance_cas(
            request_id="http-request-1", request=self.request_payload(),
            expected_sequence=0, expected_record_digest=self.zero,
            record_digest="a" * 64,
        )
        self.assertEqual(record.sequence, 1)

    def test_stale_cas_maps_to_conflict_without_second_commit(self):
        self.client.advance_cas(
            request_id="http-request-1", request=self.request_payload(),
            expected_sequence=0, expected_record_digest=self.zero,
            record_digest="a" * 64,
        )
        with self.assertRaisesRegex(RemoteWitnessConflict, "CAS_CONFLICT"):
            self.client.advance_cas(
                request_id="http-request-2", request={"phase": "next"},
                expected_sequence=0, expected_record_digest=self.zero,
                record_digest="c" * 64,
            )
        self.assertEqual(self.client.get_head().sequence, 1)

    def test_root_commit_without_continuity_never_returns_success(self):
        self.service.continuity_available = False
        with self.assertRaises(RemoteWitnessUnavailable):
            self.client.advance_cas(
                request_id="http-request-1", request=self.request_payload(),
                expected_sequence=0, expected_record_digest=self.zero,
                record_digest="a" * 64,
            )
        self.service.continuity_available = True
        record = self.client.get_request("http-request-1", self.request_digest())
        self.assertEqual(record.sequence, 1)

    def test_plain_http_is_rejected_outside_explicit_loopback_tests(self):
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "loopback tests"):
            HTTPRemoteWitnessTransport("http://example.invalid", allow_insecure_loopback=True)

    def test_https_requires_client_certificate_configuration(self):
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "client_certfile"):
            HTTPRemoteWitnessTransport("https://witness.example.invalid")

    def test_openapi_contract_is_present_and_prohibits_principal_field(self):
        import pathlib
        spec_path = pathlib.Path(
            "resouces/17-operation-maintenance-and-repair/"
            "provider-grant-floor-witness-time-authority-policy-history-remote-witness-http-openapi-v1.json"
        )
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        self.assertEqual(spec["openapi"], "3.1.0")
        self.assertIn("/v1/witnesses/{witness_id}/namespaces/{namespace_id}/advance-cas", spec["paths"])
        request_schema = spec["components"]["schemas"]["AdvanceCASRequest"]
        self.assertNotIn("principal_id", request_schema["properties"])
        self.assertEqual(spec["components"]["securitySchemes"]["mtls"]["type"], "mutualTLS")


    def test_redirect_is_rejected_and_not_followed(self):
        self.server.redirect_next_head = True
        with self.assertRaisesRegex(RemoteWitnessUnavailable, "HTTP_REDIRECT_NOT_ALLOWED"):
            self.client.get_head()

    def test_oversized_get_fails_and_oversized_post_is_resolved(self):
        self.transport.max_response_bytes = 8192
        self.server.oversize_next_head_response = True
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "exceeds configured size limit"):
            self.client.get_head()

        self.server.oversize_next_advance_response = True
        record = self.client.advance_cas(
            request_id="http-request-oversize",
            request=self.request_payload(),
            expected_sequence=0,
            expected_record_digest=self.zero,
            record_digest="a" * 64,
        )
        self.assertEqual(record.sequence, 1)

    def test_get_with_invalid_wire_schema_fails_closed(self):
        self.server.corrupt_next_head_response = True
        with self.assertRaisesRegex(RemoteWitnessProtocolError, "response schema is invalid"):
            self.client.get_head()



if __name__ == "__main__":
    unittest.main()
