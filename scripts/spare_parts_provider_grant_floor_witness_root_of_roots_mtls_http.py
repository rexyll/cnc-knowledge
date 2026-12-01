#!/usr/bin/env python3
"""mTLS HTTP/1.1 transport adapter for the Root-of-Roots protocol.

This is a local HTTPS integration reference. It reuses the durable local
Remote Witness client-certificate registry, but keeps the Root-of-Roots
resource identity separate from the registry's route-scope alias.

It is NOT a production deployment, remote consensus backend, HTTP/2 endpoint,
production PKI, WORM service, or independent failure domain.
"""
from __future__ import annotations

import http.client
import json
import re
import socket
import ssl
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Mapping
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit

import rfc8785

from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import (
    RootOfRootsConflict,
    RootOfRootsError,
    RootOfRootsIntegrityError,
    RootOfRootsUnavailable,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_durable_trust_registry import (
    DurableTrustRegistryError,
    DurableTrustRegistryIntegrityError,
    SQLiteRemoteWitnessTrustRegistry,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_mtls_identity import (
    RemoteWitnessMtlsAuthenticationError,
    RemoteWitnessMtlsAuthorizationError,
)

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_NAMESPACE = re.compile(r"/cnc/migration/isolated/[A-Za-z0-9][A-Za-z0-9._-]{0,63}/\Z")
_OPERATIONS = frozenset({"INITIALIZE", "ADVANCE_CAS", "GET_HEAD", "GET_REQUEST", "GET_RECORD"})
_FORBIDDEN_IDENTITY_HEADERS = frozenset({
    "principal-id", "x-principal-id", "x-remote-witness-principal",
    "x-authenticated-principal", "x-witness-principal",
})


class RootOfRootsHTTPError(RuntimeError):
    """Local client/server HTTP transport error."""

    def __init__(self, code: str, status: int | None = None):
        self.code = code
        self.status = status
        super().__init__(code)


class RootOfRootsHTTPRemoteError(RootOfRootsHTTPError):
    """A non-success HTTP response from the remote adapter."""


@dataclass(frozen=True)
class RootOfRootsHTTPNamespace:
    """Fixed Root-of-Roots resource and certificate-registry route alias."""

    witness_id: str
    namespace_id: str
    namespace_generation: str
    registry_namespace_id: str

    def __post_init__(self) -> None:
        _identity(self.witness_id, "witness_id")
        _namespace(self.namespace_id)
        _identity(self.namespace_generation, "namespace_generation")
        _identity(self.registry_namespace_id, "registry_namespace_id")


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise RootOfRootsHTTPError(f"{field}_INVALID")
    return value


def _namespace(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 192 or not _NAMESPACE.fullmatch(value):
        raise RootOfRootsHTTPError("NAMESPACE_ID_INVALID")
    return value


def _strict_json_object(raw: bytes) -> dict[str, Any]:
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON object key")
            result[key] = value
        return result

    def reject_constant(value: str):
        raise ValueError(f"non-finite JSON value: {value}")

    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=pairs,
            parse_constant=reject_constant,
        )
    except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise RootOfRootsHTTPError("JSON_BODY_INVALID") from exc
    if not isinstance(value, dict):
        raise RootOfRootsHTTPError("JSON_BODY_MUST_BE_OBJECT")
    return value


def _strict_query(raw_query: str, expected: set[str]) -> dict[str, str]:
    try:
        parsed = parse_qs(
            raw_query,
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
        )
    except (ValueError, UnicodeError) as exc:
        raise RootOfRootsHTTPError("QUERY_STRING_INVALID") from exc
    if set(parsed) != expected:
        raise RootOfRootsHTTPError("QUERY_FIELDS_INVALID")
    result = {}
    for key, values in parsed.items():
        if len(values) != 1 or not values[0]:
            raise RootOfRootsHTTPError("QUERY_VALUE_INVALID")
        result[key] = values[0]
    return result


def _request_id_path(suffix: str) -> str | None:
    marker = "/requests/"
    if not suffix.startswith(marker):
        return None
    encoded = suffix[len(marker):]
    if not encoded or "/" in encoded:
        return None
    try:
        decoded = unquote(encoded, errors="strict")
    except (UnicodeError, ValueError):
        return None
    if not decoded or any(ch in decoded for ch in ("/", "\\", "\x00")):
        return None
    if quote(decoded, safe="") != encoded:
        return None
    return decoded


def _record_sequence_path(suffix: str) -> int | None:
    marker = "/records/"
    if not suffix.startswith(marker):
        return None
    encoded = suffix[len(marker):]
    if not encoded or "/" in encoded or not encoded.isascii() or not encoded.isdigit():
        return None
    if encoded.startswith("0") or len(encoded) > 19:
        return None
    try:
        value = int(encoded)
    except ValueError:
        return None
    if value < 1 or value > (1 << 63) - 1 or str(value) != encoded:
        return None
    return value


def _validate_server_context(context: ssl.SSLContext) -> None:
    if not isinstance(context, ssl.SSLContext):
        raise RootOfRootsHTTPError("SERVER_SSL_CONTEXT_REQUIRED")
    if context.protocol != ssl.PROTOCOL_TLS_SERVER:
        raise RootOfRootsHTTPError("TLS_SERVER_PROTOCOL_REQUIRED")
    if context.verify_mode != ssl.CERT_REQUIRED:
        raise RootOfRootsHTTPError("CLIENT_CERTIFICATE_REQUIRED")
    if context.minimum_version < ssl.TLSVersion.TLSv1_2:
        raise RootOfRootsHTTPError("TLS_1_2_MINIMUM_REQUIRED")


def _route_prefix(namespace: RootOfRootsHTTPNamespace) -> str:
    return (
        f"/v1/root-of-roots/witnesses/{quote(namespace.witness_id, safe='')}"
        f"/scopes/{quote(namespace.registry_namespace_id, safe='')}"
    )


def create_root_of_roots_mtls_http_server(
    address: tuple[str, int],
    *,
    namespace: RootOfRootsHTTPNamespace,
    service,
    trust_registry: SQLiteRemoteWitnessTrustRegistry,
    server_ssl_context: ssl.SSLContext,
    max_request_bytes: int = 65536,
    status_provider=None,
) -> ThreadingHTTPServer:
    """Create an HTTPS-only local Root-of-Roots gateway; caller owns its lifecycle."""
    if not isinstance(namespace, RootOfRootsHTTPNamespace):
        raise RootOfRootsHTTPError("ROOT_OF_ROOTS_HTTP_NAMESPACE_REQUIRED")
    for method in ("initialize", "advance_cas", "get_head", "get_request", "get_record"):
        if not callable(getattr(service, method, None)):
            raise RootOfRootsHTTPError(f"ROOT_OF_ROOTS_SERVICE_MISSING_{method.upper()}")
    if not isinstance(trust_registry, SQLiteRemoteWitnessTrustRegistry):
        raise RootOfRootsHTTPError("DURABLE_TRUST_REGISTRY_REQUIRED")
    _validate_server_context(server_ssl_context)
    if (
        isinstance(max_request_bytes, bool) or not isinstance(max_request_bytes, int)
        or max_request_bytes < 1024 or max_request_bytes > 1048576
    ):
        raise RootOfRootsHTTPError("MAX_REQUEST_BYTES_INVALID")

    prefix = _route_prefix(namespace)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "RootOfRootsGateway/1"
        sys_version = ""

        def log_message(self, format, *args):
            # Never log query parameters, receipt bodies or client certificate data.
            return

        def _send(self, status: int, payload: dict[str, Any]) -> None:
            try:
                raw = rfc8785.dumps(payload)
            except (TypeError, ValueError, UnicodeError):
                raw = b'{"error":{"code":"RESPONSE_SERIALIZATION_FAILED"}}'
                status = 500
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Pragma", "no-cache")
            self.end_headers()
            try:
                self.wfile.write(raw)
            except (BrokenPipeError, ConnectionResetError, ssl.SSLError, OSError):
                self.close_connection = True

        def _error(self, status: int, code: str) -> None:
            if status in {400, 401, 403, 413, 500, 503, 504}:
                self.close_connection = True
            self._send(status, {"error": {"code": code}})

        def _reject_identity_headers(self) -> None:
            for name in self.headers.keys():
                if name.lower() in _FORBIDDEN_IDENTITY_HEADERS:
                    raise RootOfRootsHTTPError("CLIENT_IDENTITY_HEADER_FORBIDDEN")

        def _authenticate(self, operation: str) -> str:
            if not isinstance(self.connection, ssl.SSLSocket):
                raise RemoteWitnessMtlsAuthenticationError("TLS_REQUIRED")
            identity = self.server.trust_registry.authenticate_tls_socket(
                self.connection,
                witness_id=self.server.namespace.witness_id,
                namespace_id=self.server.namespace.registry_namespace_id,
                operation=operation,
                status_provider=self.server.status_provider,
            )
            return identity.principal_id

        def _suffix(self):
            parsed = urlsplit(self.path)
            if parsed.scheme or parsed.netloc or parsed.fragment:
                raise RootOfRootsHTTPError("REQUEST_TARGET_INVALID")
            if parsed.path != prefix and not parsed.path.startswith(prefix + "/"):
                return parsed, None
            return parsed, parsed.path[len(prefix):]

        def _handle_error(self, exc: Exception, *, mutation: bool = False) -> None:
            if isinstance(exc, RemoteWitnessMtlsAuthenticationError):
                self._error(401, str(exc)[:96])
            elif isinstance(exc, RemoteWitnessMtlsAuthorizationError):
                self._error(403, str(exc)[:96])
            elif isinstance(exc, (DurableTrustRegistryIntegrityError, DurableTrustRegistryError)):
                self._error(503, "TRUST_REGISTRY_UNAVAILABLE")
            elif isinstance(exc, RootOfRootsHTTPError):
                self._error(400, exc.code)
            elif isinstance(exc, RootOfRootsConflict):
                self._error(409, str(exc)[:96])
            elif isinstance(exc, RootOfRootsUnavailable):
                self._error(504 if mutation else 503, "ROOT_OF_ROOTS_UNAVAILABLE")
            elif isinstance(exc, RootOfRootsIntegrityError):
                self._error(409, str(exc)[:96])
            elif isinstance(exc, RootOfRootsError):
                self._error(400, "ROOT_OF_ROOTS_REQUEST_INVALID")
            elif mutation and isinstance(exc, (TimeoutError, ConnectionError, socket.timeout)):
                self._error(504, "ROOT_OF_ROOTS_OUTCOME_UNKNOWN")
            elif isinstance(exc, (ValueError, TypeError, KeyError, UnicodeError)):
                self._error(400, "REQUEST_INVALID")
            else:
                self._error(500, "ROOT_OF_ROOTS_GATEWAY_INTERNAL_ERROR")

        def do_GET(self):
            try:
                self._reject_identity_headers()
                parsed, suffix = self._suffix()
                if suffix == "/head":
                    query = _strict_query(parsed.query, {"challenge_nonce"})
                    self._authenticate("GET_HEAD")
                    response = self.server.service.get_head(
                        self.server.namespace.witness_id,
                        self.server.namespace.namespace_id,
                        query["challenge_nonce"],
                    )
                else:
                    sequence = _record_sequence_path(suffix or "")
                    if sequence is not None:
                        query = _strict_query(parsed.query, {"challenge_nonce"})
                        self._authenticate("GET_RECORD")
                        response = self.server.service.get_record(
                            self.server.namespace.witness_id,
                            self.server.namespace.namespace_id,
                            sequence,
                            query["challenge_nonce"],
                        )
                    else:
                        request_id = _request_id_path(suffix or "")
                        if request_id is None:
                            self._error(404, "NOT_FOUND")
                            return
                        query = _strict_query(parsed.query, {"request_digest", "challenge_nonce"})
                        self._authenticate("GET_REQUEST")
                        response = self.server.service.get_request(
                            self.server.namespace.witness_id,
                            self.server.namespace.namespace_id,
                            request_id,
                            query["request_digest"],
                            query["challenge_nonce"],
                        )
                self._send(200, response)
            except Exception as exc:
                self._handle_error(exc)

        def _post(self, operation: str):
            principal = self._authenticate(operation)
            if self.headers.get("Transfer-Encoding"):
                raise RootOfRootsHTTPError("TRANSFER_ENCODING_NOT_SUPPORTED")
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise RootOfRootsHTTPError("CONTENT_TYPE_MUST_BE_APPLICATION_JSON")
            raw_length = self.headers.get("Content-Length")
            if raw_length is None or not raw_length.isdigit():
                raise RootOfRootsHTTPError("CONTENT_LENGTH_REQUIRED")
            size = int(raw_length)
            if size <= 0 or size > self.server.max_request_bytes:
                self._error(413, "REQUEST_SIZE_INVALID")
                return
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise RootOfRootsHTTPError("REQUEST_BODY_TRUNCATED")
            request = _strict_json_object(raw)
            expected_operation = operation
            if request.get("operation") != expected_operation:
                raise RootOfRootsHTTPError("REQUEST_OPERATION_ROUTE_MISMATCH")
            if (
                request.get("witness_id"),
                request.get("namespace_id"),
                request.get("namespace_generation"),
            ) != (
                self.server.namespace.witness_id,
                self.server.namespace.namespace_id,
                self.server.namespace.namespace_generation,
            ):
                raise RootOfRootsHTTPError("REQUEST_RESOURCE_ROUTE_MISMATCH")
            if "principal_id" in request or "principal" in request:
                raise RootOfRootsHTTPError("CLIENT_PRINCIPAL_FIELD_FORBIDDEN")
            # The principal is derived from the peer certificate and registry
            # authorization; it is never accepted from the request body.
            _ = principal
            response = (
                self.server.service.initialize(request)
                if operation == "INITIALIZE"
                else self.server.service.advance_cas(request)
            )
            self._send(200, response)

        def do_POST(self):
            try:
                self._reject_identity_headers()
                parsed, suffix = self._suffix()
                if parsed.query:
                    raise RootOfRootsHTTPError("POST_QUERY_NOT_SUPPORTED")
                if suffix == "/initialize":
                    self._post("INITIALIZE")
                elif suffix == "/advance-cas":
                    self._post("ADVANCE_CAS")
                else:
                    self._error(404, "NOT_FOUND")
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

    class GatewayServer(ThreadingHTTPServer):
        allow_reuse_address = True
        daemon_threads = True
        block_on_close = True

    server = GatewayServer(address, Handler)
    server.namespace = namespace
    server.service = service
    server.trust_registry = trust_registry
    server.status_provider = status_provider
    server.max_request_bytes = max_request_bytes
    try:
        server.socket = server_ssl_context.wrap_socket(server.socket, server_side=True)
    except (OSError, ssl.SSLError, ValueError) as exc:
        server.server_close()
        raise RootOfRootsHTTPError("TLS_LISTENER_WRAP_FAILED") from exc
    return server


class HTTPSRootOfRootsTransport:
    """Single-scope HTTPS client transport; no retries and no implicit receipt trust."""

    def __init__(
        self,
        base_url: str,
        *,
        namespace: RootOfRootsHTTPNamespace,
        ca_file: str,
        client_certfile: str,
        client_keyfile: str,
        timeout: float = 5.0,
        max_response_bytes: int = 1048576,
    ) -> None:
        if not isinstance(namespace, RootOfRootsHTTPNamespace):
            raise RootOfRootsHTTPError("ROOT_OF_ROOTS_HTTP_NAMESPACE_REQUIRED")
        parsed = urlsplit(base_url)
        if (
            parsed.scheme != "https" or not parsed.hostname or parsed.username
            or parsed.password or parsed.query or parsed.fragment or parsed.path not in {"", "/"}
        ):
            raise RootOfRootsHTTPError("HTTPS_BASE_URL_INVALID")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise RootOfRootsHTTPError("HTTP_TIMEOUT_INVALID")
        if (
            isinstance(max_response_bytes, bool) or not isinstance(max_response_bytes, int)
            or max_response_bytes < 1024 or max_response_bytes > 4 * 1048576
        ):
            raise RootOfRootsHTTPError("MAX_RESPONSE_BYTES_INVALID")
        try:
            context = ssl.create_default_context(cafile=ca_file)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(client_certfile, client_keyfile)
        except (OSError, ssl.SSLError, ValueError) as exc:
            raise RootOfRootsHTTPError("CLIENT_TLS_CONFIGURATION_INVALID") from exc
        self.namespace = namespace
        self._host = parsed.hostname
        self._port = parsed.port or 443
        self._context = context
        self._timeout = float(timeout)
        self._max_response_bytes = max_response_bytes
        self._prefix = _route_prefix(namespace)

    def _request(self, method: str, path: str, body: Mapping[str, Any] | None = None):
        connection = http.client.HTTPSConnection(
            self._host, self._port, context=self._context, timeout=self._timeout
        )
        try:
            headers = {"Accept": "application/json"}
            encoded = None
            if body is not None:
                encoded = rfc8785.dumps(dict(body))
                headers["Content-Type"] = "application/json"
                headers["Content-Length"] = str(len(encoded))
            connection.request(method, path, body=encoded, headers=headers)
            response = connection.getresponse()
            raw = response.read(self._max_response_bytes + 1)
            if len(raw) > self._max_response_bytes:
                raise RootOfRootsHTTPRemoteError("RESPONSE_TOO_LARGE", response.status)
            try:
                payload = _strict_json_object(raw)
            except RootOfRootsHTTPError as exc:
                raise RootOfRootsHTTPRemoteError("RESPONSE_JSON_INVALID", response.status) from exc
            if not 200 <= response.status < 300:
                error = payload.get("error", {})
                code = error.get("code") if isinstance(error, dict) else None
                if not isinstance(code, str) or not code:
                    code = "HTTP_REMOTE_ERROR"
                raise RootOfRootsHTTPRemoteError(code, response.status)
            return payload
        except RootOfRootsHTTPRemoteError:
            raise
        except (OSError, ssl.SSLError, TimeoutError, http.client.HTTPException) as exc:
            raise RootOfRootsHTTPRemoteError("ROOT_OF_ROOTS_TRANSPORT_UNAVAILABLE") from exc
        finally:
            connection.close()

    def initialize(self, request: Mapping[str, Any]) -> dict[str, Any]:
        self._assert_request_scope(request, "INITIALIZE")
        return self._request("POST", self._prefix + "/initialize", request)

    def advance_cas(self, request: Mapping[str, Any]) -> dict[str, Any]:
        self._assert_request_scope(request, "ADVANCE_CAS")
        return self._request("POST", self._prefix + "/advance-cas", request)

    def get_head(self, witness_id: str, namespace_id: str, nonce: str) -> dict[str, Any]:
        self._assert_scope(witness_id, namespace_id)
        query = urlencode({"challenge_nonce": nonce})
        return self._request("GET", self._prefix + "/head?" + query)

    def get_request(
        self, witness_id: str, namespace_id: str, request_id: str,
        request_digest: str, nonce: str,
    ) -> dict[str, Any]:
        self._assert_scope(witness_id, namespace_id)
        request_id = _identity(request_id, "request_id")
        return self._request(
            "GET", self._prefix + "/requests/" + quote(request_id, safe="")
            + "?" + urlencode({"request_digest": request_digest, "challenge_nonce": nonce})
        )

    def get_record(
        self, witness_id: str, namespace_id: str, external_sequence: int, nonce: str
    ) -> dict[str, Any]:
        self._assert_scope(witness_id, namespace_id)
        if isinstance(external_sequence, bool) or not isinstance(external_sequence, int) or external_sequence < 1:
            raise RootOfRootsHTTPError("CLIENT_RECORD_SEQUENCE_INVALID")
        query = urlencode({"challenge_nonce": nonce})
        return self._request(
            "GET", self._prefix + "/records/" + str(external_sequence) + "?" + query
        )

    def _assert_scope(self, witness_id: str, namespace_id: str) -> None:
        if (
            _identity(witness_id, "witness_id") != self.namespace.witness_id
            or _namespace(namespace_id) != self.namespace.namespace_id
        ):
            raise RootOfRootsHTTPError("CLIENT_RESOURCE_SCOPE_MISMATCH")

    def _assert_request_scope(self, request: Mapping[str, Any], operation: str) -> None:
        if not isinstance(request, Mapping) or request.get("operation") != operation:
            raise RootOfRootsHTTPError("CLIENT_REQUEST_OPERATION_MISMATCH")
        self._assert_scope(request.get("witness_id"), request.get("namespace_id"))
        if request.get("namespace_generation") != self.namespace.namespace_generation:
            raise RootOfRootsHTTPError("CLIENT_NAMESPACE_GENERATION_MISMATCH")


__all__ = [
    "HTTPSRootOfRootsTransport",
    "RootOfRootsHTTPError",
    "RootOfRootsHTTPNamespace",
    "RootOfRootsHTTPRemoteError",
    "create_root_of_roots_mtls_http_server",
]
