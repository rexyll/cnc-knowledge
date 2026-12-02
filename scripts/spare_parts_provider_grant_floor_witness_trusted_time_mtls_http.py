#!/usr/bin/env python3
"""mTLS HTTPS Provider Adapter for the Trusted Time Evidence Issuer.

The server authorizes clients from the TLS peer certificate fingerprint and a
preconfigured scope/audience mapping. It never trusts identity headers or
caller-supplied principal fields. This is a local integration reference, not
a production PKI, independent time root, HA service or hardware key service.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import re
import socket
import ssl
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Mapping
from urllib.parse import urlsplit

import rfc8785

from scripts.spare_parts_provider_grant_floor_witness_trusted_time import (
    TrustedTimeEvidenceUnavailable,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_time_issuer import (
    SQLiteTrustedTimeEvidenceIssuer,
    TrustedTimeIssuerConflict,
    TrustedTimeIssuerIntegrityError,
    TrustedTimeIssuerUnavailable,
    _challenge_from_wire,
)


_FINGERPRINT = re.compile(r"[0-9a-f]{64}\Z")
_IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_FORBIDDEN_IDENTITY_HEADERS = frozenset({
    "principal-id",
    "x-principal-id",
    "x-client-id",
    "x-system-id",
    "x-environment",
    "x-remote-witness-principal",
    "x-authenticated-principal",
})


class TrustedTimeMtlsError(RuntimeError):
    """Base error for the trusted-time HTTPS provider transport."""


class TrustedTimeMtlsAuthenticationError(TrustedTimeMtlsError):
    """Peer TLS certificate is absent, unknown or revoked."""


class TrustedTimeMtlsAuthorizationError(TrustedTimeMtlsError):
    """Peer certificate is valid but its system/environment/audience is not allowed."""


class TrustedTimeMtlsRemoteError(TrustedTimeMtlsError):
    """A non-success HTTPS response or malformed remote response."""


@dataclass(frozen=True)
class TrustedTimeMtlsClientIdentity:
    client_id: str
    certificate_fingerprint_sha256: str
    system_id: str
    environment: str
    allowed_audiences: frozenset[str]

    def __post_init__(self) -> None:
        for field, value in (
            ("client_id", self.client_id),
            ("system_id", self.system_id),
            ("environment", self.environment),
        ):
            if not isinstance(value, str) or not _IDENTITY.fullmatch(value):
                raise TrustedTimeMtlsAuthorizationError(f"{field.upper()}_INVALID")
        if (
            not isinstance(self.certificate_fingerprint_sha256, str)
            or not _FINGERPRINT.fullmatch(self.certificate_fingerprint_sha256)
        ):
            raise TrustedTimeMtlsAuthenticationError("CLIENT_CERTIFICATE_FINGERPRINT_INVALID")
        if not isinstance(self.allowed_audiences, frozenset) or not self.allowed_audiences:
            raise TrustedTimeMtlsAuthorizationError("CLIENT_AUDIENCE_ALLOWLIST_REQUIRED")
        for audience in self.allowed_audiences:
            if not isinstance(audience, str) or not _IDENTITY.fullmatch(audience):
                raise TrustedTimeMtlsAuthorizationError("CLIENT_AUDIENCE_INVALID")


class TrustedTimeMtlsClientAuthorizer:
    """Static, replaceable certificate-fingerprint to scope/audience allowlist.

    TLS chain validation is performed by the server SSLContext. This authorizer
    adds an exact leaf-certificate fingerprint pin and explicit application scope.
    Removing a fingerprint revokes that leaf immediately for subsequent requests.
    """

    def __init__(self, identities: Mapping[str, TrustedTimeMtlsClientIdentity]):
        if not isinstance(identities, Mapping) or not identities:
            raise TrustedTimeMtlsAuthorizationError("CLIENT_IDENTITY_ALLOWLIST_REQUIRED")
        self._lock = threading.RLock()
        self.replace_identities(identities)

    def replace_identities(self, identities: Mapping[str, TrustedTimeMtlsClientIdentity]) -> None:
        if not isinstance(identities, Mapping):
            raise TrustedTimeMtlsAuthorizationError("CLIENT_IDENTITY_ALLOWLIST_INVALID")
        normalised: dict[str, TrustedTimeMtlsClientIdentity] = {}
        for fingerprint, identity in identities.items():
            if not isinstance(identity, TrustedTimeMtlsClientIdentity):
                raise TrustedTimeMtlsAuthorizationError("CLIENT_IDENTITY_RECORD_INVALID")
            if fingerprint != identity.certificate_fingerprint_sha256:
                raise TrustedTimeMtlsAuthorizationError("CLIENT_IDENTITY_FINGERPRINT_KEY_MISMATCH")
            if fingerprint in normalised:
                raise TrustedTimeMtlsAuthorizationError("CLIENT_IDENTITY_FINGERPRINT_DUPLICATE")
            normalised[fingerprint] = identity
        with self._lock:
            self._identities = normalised

    def authorize_peer_certificate(
        self, peer_certificate_der: bytes
    ) -> TrustedTimeMtlsClientIdentity:
        if not isinstance(peer_certificate_der, bytes) or not peer_certificate_der:
            raise TrustedTimeMtlsAuthenticationError("CLIENT_CERTIFICATE_REQUIRED")
        fingerprint = hashlib.sha256(peer_certificate_der).hexdigest()
        with self._lock:
            identity = self._identities.get(fingerprint)
        if identity is None:
            raise TrustedTimeMtlsAuthenticationError("CLIENT_CERTIFICATE_NOT_AUTHORIZED")
        return identity


def _strict_json_object(raw: bytes) -> dict[str, Any]:
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key")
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
        raise TrustedTimeMtlsRemoteError("JSON_BODY_INVALID") from exc
    if not isinstance(value, dict):
        raise TrustedTimeMtlsRemoteError("JSON_BODY_MUST_BE_OBJECT")
    return value


def _validate_server_context(context: ssl.SSLContext) -> None:
    if not isinstance(context, ssl.SSLContext):
        raise TrustedTimeMtlsError("SERVER_SSL_CONTEXT_REQUIRED")
    if context.protocol != ssl.PROTOCOL_TLS_SERVER:
        raise TrustedTimeMtlsError("TLS_SERVER_PROTOCOL_REQUIRED")
    if context.verify_mode != ssl.CERT_REQUIRED:
        raise TrustedTimeMtlsError("TLS_CLIENT_CERTIFICATE_REQUIRED")
    if context.minimum_version < ssl.TLSVersion.TLSv1_2:
        raise TrustedTimeMtlsError("TLS_1_2_MINIMUM_REQUIRED")


def _validate_client_context(context: ssl.SSLContext) -> None:
    if not isinstance(context, ssl.SSLContext):
        raise TrustedTimeMtlsError("CLIENT_SSL_CONTEXT_REQUIRED")
    if context.verify_mode != ssl.CERT_REQUIRED or not context.check_hostname:
        raise TrustedTimeMtlsError("TLS_SERVER_CERTIFICATE_AND_HOSTNAME_VERIFICATION_REQUIRED")
    if context.minimum_version < ssl.TLSVersion.TLSv1_2:
        raise TrustedTimeMtlsError("TLS_1_2_MINIMUM_REQUIRED")


def create_trusted_time_mtls_http_server(
    address: tuple[str, int],
    *,
    issuer: SQLiteTrustedTimeEvidenceIssuer,
    authorizer: TrustedTimeMtlsClientAuthorizer,
    server_ssl_context: ssl.SSLContext,
    max_request_bytes: int = 16384,
) -> ThreadingHTTPServer:
    """Create a local-only HTTPS/mTLS TrustedTimeEvidenceProvider endpoint."""
    if not callable(getattr(issuer, "get_time_evidence", None)):
        raise TrustedTimeMtlsError("TRUSTED_TIME_ISSUER_REQUIRED")
    if not isinstance(authorizer, TrustedTimeMtlsClientAuthorizer):
        raise TrustedTimeMtlsError("TRUSTED_TIME_MTLS_AUTHORIZER_REQUIRED")
    _validate_server_context(server_ssl_context)
    if (
        isinstance(max_request_bytes, bool)
        or not isinstance(max_request_bytes, int)
        or max_request_bytes < 1024
        or max_request_bytes > 65536
    ):
        raise TrustedTimeMtlsError("MAX_REQUEST_BYTES_INVALID")

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "TrustedTimeEvidence/1"
        sys_version = ""

        def log_message(self, format, *args):
            return

        def _send(self, status: int, payload: Mapping[str, Any]) -> None:
            raw = rfc8785.dumps(dict(payload))
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Pragma", "no-cache")
            self.end_headers()
            self.wfile.write(raw)

        def _error(self, status: int, code: str) -> None:
            self._send(status, {"error": {"code": code}})

        def _reject_identity_headers(self) -> None:
            for name in self.headers:
                if name.lower() in _FORBIDDEN_IDENTITY_HEADERS:
                    raise TrustedTimeMtlsAuthorizationError(
                        "CLIENT_IDENTITY_HEADER_FORBIDDEN"
                    )

        def _read_challenge(self) -> dict[str, Any]:
            if self.headers.get("Transfer-Encoding"):
                raise TrustedTimeMtlsRemoteError("TRANSFER_ENCODING_NOT_SUPPORTED")
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise TrustedTimeMtlsRemoteError("CONTENT_TYPE_MUST_BE_APPLICATION_JSON")
            raw_length = self.headers.get("Content-Length")
            if raw_length is None or not raw_length.isascii() or not raw_length.isdigit():
                raise TrustedTimeMtlsRemoteError("CONTENT_LENGTH_REQUIRED")
            size = int(raw_length)
            if size <= 0 or size > self.server.max_request_bytes:
                raise TrustedTimeMtlsRemoteError("REQUEST_SIZE_INVALID")
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise TrustedTimeMtlsRemoteError("REQUEST_BODY_TRUNCATED")
            challenge = _strict_json_object(raw)
            try:
                _challenge_from_wire(challenge)
            except TrustedTimeIssuerIntegrityError as exc:
                raise TrustedTimeMtlsRemoteError("CHALLENGE_INVALID") from exc
            return challenge

        def _handle_error(self, exc: Exception) -> None:
            if isinstance(exc, TrustedTimeMtlsAuthenticationError):
                self._error(401, str(exc))
            elif isinstance(exc, TrustedTimeMtlsAuthorizationError):
                self._error(403, str(exc))
            elif isinstance(exc, TrustedTimeIssuerConflict):
                self._error(409, str(exc))
            elif isinstance(exc, TrustedTimeIssuerUnavailable):
                self._error(503, str(exc))
            elif isinstance(exc, TrustedTimeIssuerIntegrityError):
                self._error(500, "TRUSTED_TIME_ISSUER_INTEGRITY_FAILURE")
            elif isinstance(exc, TrustedTimeMtlsRemoteError):
                self._error(400, str(exc))
            else:
                self._error(500, "TRUSTED_TIME_MTLS_INTERNAL_ERROR")

        def do_POST(self):
            try:
                if self.path != "/v1/time/evidence":
                    self._error(404, "NOT_FOUND")
                    return
                self._reject_identity_headers()
                peer_certificate = self.connection.getpeercert(binary_form=True)
                identity = self.server.authorizer.authorize_peer_certificate(peer_certificate)
                challenge = self._read_challenge()
                scope = challenge["scope"]
                if (
                    scope["system_id"] != identity.system_id
                    or scope["environment"] != identity.environment
                    or challenge["audience"] not in identity.allowed_audiences
                ):
                    raise TrustedTimeMtlsAuthorizationError("CLIENT_SCOPE_OR_AUDIENCE_NOT_ALLOWED")
                response = self.server.issuer.get_time_evidence(challenge)
                self._send(200, response)
            except Exception as exc:
                self._handle_error(exc)

        def do_GET(self):
            self._error(405, "METHOD_NOT_ALLOWED")

        def do_PUT(self):
            self._error(405, "METHOD_NOT_ALLOWED")

        def do_DELETE(self):
            self._error(405, "METHOD_NOT_ALLOWED")

        def do_PATCH(self):
            self._error(405, "METHOD_NOT_ALLOWED")

    class EvidenceServer(ThreadingHTTPServer):
        allow_reuse_address = True
        daemon_threads = True
        block_on_close = True

    server = EvidenceServer(address, Handler)
    server.issuer = issuer
    server.authorizer = authorizer
    server.max_request_bytes = max_request_bytes
    try:
        server.socket = server_ssl_context.wrap_socket(server.socket, server_side=True)
    except (OSError, ssl.SSLError, ValueError) as exc:
        server.server_close()
        raise TrustedTimeMtlsError("TLS_LISTENER_WRAP_FAILED") from exc
    return server


class HTTPSTrustedTimeEvidenceProvider:
    """HTTPS/mTLS client implementing TrustedTimeEvidenceProvider.

    The caller must supply a TLS context with CA validation, hostname verification
    and a client certificate. Network retries are deliberately not performed.
    """

    def __init__(
        self,
        base_url: str,
        *,
        client_ssl_context: ssl.SSLContext,
        timeout: float = 5.0,
        max_response_bytes: int = 65536,
    ) -> None:
        parsed = urlsplit(base_url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in {"", "/"}
        ):
            raise TrustedTimeMtlsError("HTTPS_BASE_URL_INVALID")
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or timeout <= 0
            or timeout > 120
        ):
            raise TrustedTimeMtlsError("HTTP_TIMEOUT_INVALID")
        if (
            isinstance(max_response_bytes, bool)
            or not isinstance(max_response_bytes, int)
            or max_response_bytes < 1024
            or max_response_bytes > 4 * 1048576
        ):
            raise TrustedTimeMtlsError("MAX_RESPONSE_BYTES_INVALID")
        _validate_client_context(client_ssl_context)
        self._host = parsed.hostname
        self._port = parsed.port or 443
        self._context = client_ssl_context
        self._timeout = float(timeout)
        self._max_response_bytes = max_response_bytes

    def get_time_evidence(self, challenge: Mapping[str, Any]) -> dict[str, Any]:
        try:
            _challenge_from_wire(challenge)
            raw = rfc8785.dumps(dict(challenge))
        except Exception as exc:
            raise TrustedTimeMtlsError("CLIENT_CHALLENGE_INVALID") from exc
        connection = http.client.HTTPSConnection(
            self._host,
            self._port,
            context=self._context,
            timeout=self._timeout,
        )
        try:
            connection.request(
                "POST",
                "/v1/time/evidence",
                body=raw,
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "Content-Length": str(len(raw)),
                },
            )
            response = connection.getresponse()
            response_raw = response.read(self._max_response_bytes + 1)
            if len(response_raw) > self._max_response_bytes:
                raise TrustedTimeMtlsRemoteError("RESPONSE_TOO_LARGE")
            payload = _strict_json_object(response_raw)
            if not 200 <= response.status < 300:
                error = payload.get("error", {})
                code = error.get("code") if isinstance(error, dict) else None
                if not isinstance(code, str) or not code:
                    code = "HTTP_REMOTE_ERROR"
                raise TrustedTimeMtlsRemoteError(f"{response.status}:{code}")
            return payload
        except TrustedTimeMtlsRemoteError:
            raise
        except (OSError, ssl.SSLError, TimeoutError, http.client.HTTPException) as exc:
            raise TrustedTimeEvidenceUnavailable("trusted time HTTPS provider unavailable") from exc
        finally:
            connection.close()


__all__ = [
    "HTTPSTrustedTimeEvidenceProvider",
    "TrustedTimeMtlsAuthenticationError",
    "TrustedTimeMtlsAuthorizationError",
    "TrustedTimeMtlsClientAuthorizer",
    "TrustedTimeMtlsClientIdentity",
    "TrustedTimeMtlsError",
    "TrustedTimeMtlsRemoteError",
    "create_trusted_time_mtls_http_server",
]
