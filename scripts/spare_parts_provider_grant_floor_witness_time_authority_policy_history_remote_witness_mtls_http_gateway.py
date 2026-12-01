#!/usr/bin/env python3
"""HTTPS server gateway joining real mTLS peer identity to the durable registry.

The server accepts only a CERT_REQUIRED TLS listener. Every request obtains the
peer leaf DER from the established SSLSocket and asks the SQLite Trust Registry
to authenticate and authorize that identity against its current durable state.
This is a local reference adapter, not a production Remote Witness deployment.
"""
from __future__ import annotations

import base64
import json
import ssl
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlsplit

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_durable_trust_registry import (
    DurableTrustRegistryError,
    DurableTrustRegistryIntegrityError,
    SQLiteRemoteWitnessTrustRegistry,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_mtls_identity import (
    RemoteWitnessMtlsAuthenticationError,
    RemoteWitnessMtlsAuthorizationError,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_mtls_identity import (
    RemoteWitnessMtlsError,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_protocol import (
    RemoteOutcomeUnknown,
    RemoteWitnessConflict,
    RemoteWitnessNamespace,
    RemoteWitnessProtocolError,
    RemoteWitnessUnavailable,
    RemoteWitnessServiceResponse,
)


class RemoteWitnessHTTPGatewayError(ValueError):
    """Gateway configuration or wire-protocol error."""


def _wire_response(response: RemoteWitnessServiceResponse) -> dict[str, Any]:
    record = response.record
    return {
        "receipt_envelope_b64": base64.b64encode(response.receipt_envelope).decode("ascii"),
        "record": None if record is None else asdict(record),
    }


def _strict_json_object(raw: bytes) -> dict[str, Any]:
    def pairs(pairs_list):
        result = {}
        for key, value in pairs_list:
            if key in result:
                raise ValueError("duplicate JSON object key")
            result[key] = value
        return result

    def reject_constant(value: str):
        raise ValueError(f"non-finite JSON constant: {value}")

    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=pairs,
            parse_constant=reject_constant,
        )
    except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise RemoteWitnessHTTPGatewayError("JSON_BODY_INVALID") from exc
    if not isinstance(value, dict):
        raise RemoteWitnessHTTPGatewayError("JSON_BODY_MUST_BE_OBJECT")
    return value


def _strict_query(raw_query: str, expected_keys: set[str]) -> dict[str, str]:
    try:
        parsed = parse_qs(
            raw_query,
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
        )
    except (ValueError, UnicodeError) as exc:
        raise RemoteWitnessHTTPGatewayError("QUERY_STRING_INVALID") from exc
    if set(parsed) != expected_keys:
        raise RemoteWitnessHTTPGatewayError("QUERY_FIELDS_INVALID")
    result = {}
    for key, values in parsed.items():
        if len(values) != 1 or not values[0]:
            raise RemoteWitnessHTTPGatewayError("QUERY_VALUE_INVALID")
        result[key] = values[0]
    return result


def _record_id(path_suffix: str) -> str | None:
    prefix = "/requests/"
    if not path_suffix.startswith(prefix):
        return None
    encoded = path_suffix[len(prefix):]
    if not encoded or "/" in encoded:
        return None
    try:
        value = unquote(encoded, errors="strict")
    except (UnicodeError, ValueError):
        return None
    if not value or "/" in value or "\\" in value or "\x00" in value:
        return None
    if quote(value, safe="") != encoded:
        # Require a single canonical path representation. Hex digit casing in
        # percent escapes is intentionally canonicalized by urllib.parse.quote.
        return None
    return value


def _validate_server_tls_context(context: ssl.SSLContext) -> None:
    if not isinstance(context, ssl.SSLContext):
        raise RemoteWitnessHTTPGatewayError("server_ssl_context must be an SSLContext")
    if context.protocol != ssl.PROTOCOL_TLS_SERVER:
        raise RemoteWitnessHTTPGatewayError("server SSLContext must use PROTOCOL_TLS_SERVER")
    if context.verify_mode != ssl.CERT_REQUIRED:
        raise RemoteWitnessHTTPGatewayError("server SSLContext must require client certificates")
    if context.minimum_version < ssl.TLSVersion.TLSv1_2:
        raise RemoteWitnessHTTPGatewayError("server TLS minimum must be TLS 1.2 or newer")


def create_remote_witness_mtls_http_gateway_server(
    address: tuple[str, int],
    *,
    namespace: RemoteWitnessNamespace,
    service,
    trust_registry: SQLiteRemoteWitnessTrustRegistry,
    server_ssl_context: ssl.SSLContext,
    max_request_bytes: int = 65536,
    status_provider=None,
) -> ThreadingHTTPServer:
    """Create an HTTPS-only threaded Gateway server.

    The supplied SSLContext must already load the server certificate/key and
    the client CA and must set CERT_REQUIRED. The returned server is bound to
    the requested address but is not started; the caller owns serve_forever()
    and shutdown().
    """
    if not isinstance(namespace, RemoteWitnessNamespace):
        raise RemoteWitnessHTTPGatewayError("a RemoteWitnessNamespace is required")
    for method in ("get_head", "get_request", "advance_cas"):
        if not callable(getattr(service, method, None)):
            raise RemoteWitnessHTTPGatewayError(f"Witness service lacks {method}")
    if not isinstance(trust_registry, SQLiteRemoteWitnessTrustRegistry):
        raise RemoteWitnessHTTPGatewayError("SQLiteRemoteWitnessTrustRegistry is required")
    _validate_server_tls_context(server_ssl_context)
    if (isinstance(max_request_bytes, bool) or not isinstance(max_request_bytes, int)
            or max_request_bytes < 1024 or max_request_bytes > 1048576):
        raise RemoteWitnessHTTPGatewayError("max_request_bytes must be between 1024 and 1048576")

    namespace_prefix = (
        f"/v1/witnesses/{quote(namespace.witness_id, safe='')}"
        f"/namespaces/{quote(namespace.namespace_id, safe='')}"
    )

    class GatewayHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "RemoteWitnessGateway/1"
        sys_version = ""

        def log_message(self, format, *args):
            # Do not log request query/body, peer certificate material or secrets.
            return

        def _send(self, status: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(
                payload, sort_keys=True, separators=(",", ":"),
                ensure_ascii=True, allow_nan=False,
            ).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(raw)
            except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
                self.close_connection = True

        def _error(self, status: int, code: str) -> None:
            if status in {400, 401, 403, 413, 500, 503}:
                self.close_connection = True
            self._send(status, {"error": {"code": code}})

        def _reject_spoofed_identity_headers(self) -> None:
            forbidden = {
                "principal-id", "x-principal-id", "x-remote-witness-principal",
                "x-authenticated-principal", "x-witness-principal",
            }
            for name in self.headers.keys():
                if name.lower() in forbidden:
                    raise RemoteWitnessHTTPGatewayError("CLIENT_IDENTITY_HEADER_FORBIDDEN")

        def _authenticate(self, operation: str) -> str:
            if not isinstance(self.connection, ssl.SSLSocket):
                raise RemoteWitnessMtlsAuthenticationError("TLS_REQUIRED")
            authenticated = self.server.trust_registry.authenticate_tls_socket(
                self.connection,
                witness_id=self.server.namespace.witness_id,
                namespace_id=self.server.namespace.namespace_id,
                operation=operation,
                status_provider=self.server.status_provider,
            )
            return authenticated.principal_id

        def _route(self):
            parsed = urlsplit(self.path)
            if parsed.scheme or parsed.netloc or parsed.fragment:
                raise RemoteWitnessHTTPGatewayError("REQUEST_TARGET_INVALID")
            if parsed.path != namespace_prefix and not parsed.path.startswith(namespace_prefix + "/"):
                return parsed, None
            suffix = parsed.path[len(namespace_prefix):]
            return parsed, suffix

        def _handle_error(self, exc: Exception, *, mutation: bool = False) -> None:
            if isinstance(exc, RemoteWitnessMtlsAuthenticationError):
                self._error(401, str(exc)[:96])
            elif isinstance(exc, RemoteWitnessMtlsAuthorizationError):
                self._error(403, str(exc)[:96])
            elif isinstance(exc, (DurableTrustRegistryIntegrityError, DurableTrustRegistryError)):
                self._error(503, "TRUST_REGISTRY_UNAVAILABLE")
            elif isinstance(exc, RemoteWitnessHTTPGatewayError):
                self._error(400, str(exc)[:96])
            elif isinstance(exc, RemoteOutcomeUnknown):
                self._error(504, str(exc)[:96])
            elif isinstance(exc, RemoteWitnessConflict):
                self._error(409, str(exc)[:96])
            elif isinstance(exc, RemoteWitnessUnavailable):
                self._error(503, str(exc)[:96])
            elif isinstance(exc, RemoteWitnessProtocolError):
                code = str(exc)[:96]
                self._error(403 if code == "PERMISSION_DENIED" else 400, code)
            elif isinstance(exc, (ValueError, TypeError, KeyError, UnicodeError)):
                self._error(400, "REQUEST_INVALID")
            else:
                self._error(500, "GATEWAY_INTERNAL_ERROR")

        def do_GET(self):
            try:
                self._reject_spoofed_identity_headers()
                parsed, suffix = self._route()
                if suffix == "/head":
                    operation = "GET_HEAD"
                    query = _strict_query(parsed.query, {"challenge_nonce"})
                    principal = self._authenticate(operation)
                    response = self.server.service.get_head(
                        self.server.namespace,
                        principal_id=principal,
                        challenge_nonce=query["challenge_nonce"],
                    )
                else:
                    request_id = _record_id(suffix or "")
                    if request_id is None:
                        if suffix is None or not suffix.startswith("/requests/"):
                            self._error(404, "NOT_FOUND")
                            return
                        raise RemoteWitnessHTTPGatewayError("REQUEST_ID_PATH_INVALID")
                    operation = "GET_REQUEST"
                    query = _strict_query(parsed.query, {"request_digest", "challenge_nonce"})
                    principal = self._authenticate(operation)
                    response = self.server.service.get_request(
                        self.server.namespace,
                        principal_id=principal,
                        request_id=request_id,
                        request_digest=query["request_digest"],
                        challenge_nonce=query["challenge_nonce"],
                    )
                self._send(200, _wire_response(response))
            except Exception as exc:
                self._handle_error(exc)

        def do_POST(self):
            try:
                self._reject_spoofed_identity_headers()
                parsed, suffix = self._route()
                if suffix != "/advance-cas":
                    self._error(404, "NOT_FOUND")
                    return
                # Authenticate before reading or parsing any application payload.
                principal = self._authenticate("ADVANCE_CAS")
                if self.headers.get("Transfer-Encoding"):
                    raise RemoteWitnessHTTPGatewayError("TRANSFER_ENCODING_NOT_SUPPORTED")
                content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                if content_type != "application/json":
                    raise RemoteWitnessHTTPGatewayError("CONTENT_TYPE_MUST_BE_APPLICATION_JSON")
                raw_length = self.headers.get("Content-Length")
                if raw_length is None or not raw_length.isdigit():
                    raise RemoteWitnessHTTPGatewayError("CONTENT_LENGTH_REQUIRED")
                size = int(raw_length)
                if size <= 0 or size > self.server.max_request_bytes:
                    self._error(413, "REQUEST_SIZE_INVALID")
                    return
                raw = self.rfile.read(size)
                if len(raw) != size:
                    raise RemoteWitnessHTTPGatewayError("REQUEST_BODY_TRUNCATED")
                payload = _strict_json_object(raw)
                expected_fields = {
                    "request_id", "request_digest", "request_payload",
                    "expected_sequence", "expected_record_digest", "record_digest",
                    "envelope_b64", "challenge_nonce",
                }
                if set(payload) != expected_fields or "principal_id" in payload:
                    raise RemoteWitnessHTTPGatewayError("REQUEST_FIELDS_INVALID")
                if not isinstance(payload["request_payload"], dict):
                    raise RemoteWitnessHTTPGatewayError("REQUEST_PAYLOAD_MUST_BE_OBJECT")
                if (isinstance(payload["expected_sequence"], bool)
                        or not isinstance(payload["expected_sequence"], int)
                        or payload["expected_sequence"] < 0):
                    raise RemoteWitnessHTTPGatewayError("EXPECTED_SEQUENCE_INVALID")
                try:
                    envelope = base64.b64decode(payload["envelope_b64"], validate=True)
                except (ValueError, TypeError) as exc:
                    raise RemoteWitnessHTTPGatewayError("ENVELOPE_BASE64_INVALID") from exc
                if not envelope or len(envelope) > 65536:
                    raise RemoteWitnessHTTPGatewayError("ENVELOPE_SIZE_INVALID")
                response = self.server.service.advance_cas(
                    self.server.namespace,
                    principal_id=principal,
                    request_id=payload["request_id"],
                    request_digest=payload["request_digest"],
                    request_payload=payload["request_payload"],
                    expected_sequence=payload["expected_sequence"],
                    expected_record_digest=payload["expected_record_digest"],
                    record_digest=payload["record_digest"],
                    envelope=envelope,
                    challenge_nonce=payload["challenge_nonce"],
                )
                self._send(200, _wire_response(response))
            except Exception as exc:
                self._handle_error(exc, mutation=True)

        def do_PUT(self):
            self._error(405, "METHOD_NOT_ALLOWED")

        def do_DELETE(self):
            self._error(405, "METHOD_NOT_ALLOWED")

        def do_PATCH(self):
            self._error(405, "METHOD_NOT_ALLOWED")

        def do_OPTIONS(self):
            self._error(405, "METHOD_NOT_ALLOWED")

    class GatewayHTTPServer(ThreadingHTTPServer):
        allow_reuse_address = True
        daemon_threads = True
        block_on_close = True

    server = GatewayHTTPServer(address, GatewayHandler)
    server.namespace = namespace
    server.service = service
    server.trust_registry = trust_registry
    server.status_provider = status_provider
    server.max_request_bytes = max_request_bytes
    try:
        server.socket = server_ssl_context.wrap_socket(server.socket, server_side=True)
    except (OSError, ssl.SSLError, ValueError) as exc:
        server.server_close()
        raise RemoteWitnessHTTPGatewayError("unable to wrap listener with required TLS") from exc
    return server


__all__ = [
    "RemoteWitnessHTTPGatewayError",
    "create_remote_witness_mtls_http_gateway_server",
]
