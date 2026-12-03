#!/usr/bin/env python3
"""mTLS transport for the CH17 second-level Witness Recovery Root.

This is a transportable reference implementation, not proof of an independent
production fault domain. Run the SQLite adapter on separately administered
infrastructure and pin the Recovery Root signing key out of band.
"""
from __future__ import annotations

import base64
import hashlib
import http.client
import json
import re
import secrets
import socket
import ssl
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Mapping
from urllib.parse import urlsplit

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness import (
    TrustedUtcSourceSequenceWitnessBootstrapRequired,
    TrustedUtcSourceSequenceWitnessConflict,
    TrustedUtcSourceSequenceWitnessError,
    TrustedUtcSourceSequenceWitnessIntegrityError,
    TrustedUtcSourceSequenceWitnessRecord,
    TrustedUtcSourceSequenceWitnessUnavailable,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness_service import (
    _decode_record,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root import (
    SQLiteWitnessRecoveryRoot,
    WitnessRecoveryRootHead,
)

_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
_NONCE_RE = re.compile(r"[0-9a-f]{64}\Z")
_FINGERPRINT_RE = re.compile(r"[0-9a-f]{64}\Z")
_REQUEST_FORMAT = "cnc-witness-recovery-root-request-v1"
_RECEIPT_FORMAT = "cnc-witness-recovery-root-receipt-v1"
_RECEIPT_DOMAIN = b"cnc-witness-recovery-root-receipt-v1\x00"
_ROUTE = "/v1/recovery-root/head"
_FORBIDDEN_IDENTITY_HEADERS = frozenset({
    "principal-id",
    "x-principal-id",
    "x-client-id",
    "x-root-id",
    "x-witness-id",
    "x-namespace-id",
    "x-authenticated-principal",
    "x-remote-root-principal",
})


class WitnessRecoveryRootServiceError(RuntimeError):
    """Base error for the Recovery Root mTLS transport."""


class WitnessRecoveryRootServiceAuthenticationError(WitnessRecoveryRootServiceError):
    """The TLS peer is missing, unknown, or revoked."""


class WitnessRecoveryRootServiceAuthorizationError(WitnessRecoveryRootServiceError):
    """The authenticated peer is not allowed to access this scope or operation."""


class WitnessRecoveryRootServiceRemoteError(WitnessRecoveryRootServiceError):
    """An HTTP request or response violates the transport contract."""


def _identity(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise TrustedUtcSourceSequenceWitnessIntegrityError(
            f"RECOVERY_ROOT_SERVICE_{field.upper()}_INVALID"
        )
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _DIGEST_RE.fullmatch(value):
        raise TrustedUtcSourceSequenceWitnessIntegrityError(
            f"RECOVERY_ROOT_SERVICE_{field.upper()}_INVALID"
        )
    return value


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
        raise WitnessRecoveryRootServiceRemoteError(
            "RECOVERY_ROOT_JSON_BODY_INVALID"
        ) from exc
    if not isinstance(value, dict):
        raise WitnessRecoveryRootServiceRemoteError(
            "RECOVERY_ROOT_JSON_OBJECT_REQUIRED"
        )
    return value


def _head_to_wire(head: WitnessRecoveryRootHead | None) -> dict[str, Any] | None:
    if head is None:
        return None
    return {
        "format": "cnc-witness-recovery-root-head-v1",
        "root_id": head.root_id,
        "witness_id": head.witness_id,
        "namespace_id": head.namespace_id,
        "root_sequence": head.root_sequence,
        "root_record_digest": head.root_record_digest,
        "witness_sequence": head.witness_sequence,
        "witness_record_digest": head.witness_record_digest,
    }


def _decode_head(value: Any) -> WitnessRecoveryRootHead | None:
    if value is None:
        return None
    expected = {
        "format",
        "root_id",
        "witness_id",
        "namespace_id",
        "root_sequence",
        "root_record_digest",
        "witness_sequence",
        "witness_record_digest",
    }
    if not isinstance(value, Mapping) or set(value) != expected:
        raise TrustedUtcSourceSequenceWitnessIntegrityError(
            "RECOVERY_ROOT_HEAD_WIRE_FIELDS_MISMATCH"
        )
    if value["format"] != "cnc-witness-recovery-root-head-v1":
        raise TrustedUtcSourceSequenceWitnessIntegrityError(
            "RECOVERY_ROOT_HEAD_WIRE_FORMAT_INVALID"
        )
    for field in ("root_sequence", "witness_sequence"):
        if (
            isinstance(value[field], bool)
            or not isinstance(value[field], int)
            or value[field] < 0
        ):
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                f"RECOVERY_ROOT_HEAD_{field.upper()}_INVALID"
            )
    return WitnessRecoveryRootHead(
        root_id=_identity(value["root_id"], "root_id"),
        witness_id=_identity(value["witness_id"], "witness_id"),
        namespace_id=_identity(value["namespace_id"], "namespace_id"),
        root_sequence=value["root_sequence"],
        root_record_digest=_digest(value["root_record_digest"], "root_record_digest"),
        witness_sequence=value["witness_sequence"],
        witness_record_digest=_digest(
            value["witness_record_digest"], "witness_record_digest"
        ),
    )


@dataclass(frozen=True)
class WitnessRecoveryRootMtlsClientIdentity:
    client_id: str
    certificate_fingerprint_sha256: str
    root_id: str
    allowed_witness_ids: frozenset[str]
    allowed_namespace_ids: frozenset[str]
    allowed_operations: frozenset[str]

    def __post_init__(self) -> None:
        _identity(self.client_id, "client_id")
        _identity(self.root_id, "root_id")
        if (
            not isinstance(self.certificate_fingerprint_sha256, str)
            or not _FINGERPRINT_RE.fullmatch(self.certificate_fingerprint_sha256)
        ):
            raise WitnessRecoveryRootServiceAuthenticationError(
                "RECOVERY_ROOT_CLIENT_CERTIFICATE_FINGERPRINT_INVALID"
            )
        if (
            not isinstance(self.allowed_witness_ids, frozenset)
            or not self.allowed_witness_ids
        ):
            raise WitnessRecoveryRootServiceAuthorizationError(
                "RECOVERY_ROOT_CLIENT_WITNESS_ALLOWLIST_REQUIRED"
            )
        if (
            not isinstance(self.allowed_namespace_ids, frozenset)
            or not self.allowed_namespace_ids
        ):
            raise WitnessRecoveryRootServiceAuthorizationError(
                "RECOVERY_ROOT_CLIENT_NAMESPACE_ALLOWLIST_REQUIRED"
            )
        for value in self.allowed_witness_ids:
            _identity(value, "witness_id")
        for value in self.allowed_namespace_ids:
            _identity(value, "namespace_id")
        valid = {"read", "bootstrap", "advance"}
        if (
            not isinstance(self.allowed_operations, frozenset)
            or not self.allowed_operations
            or not self.allowed_operations.issubset(valid)
        ):
            raise WitnessRecoveryRootServiceAuthorizationError(
                "RECOVERY_ROOT_CLIENT_OPERATION_ALLOWLIST_INVALID"
            )


class WitnessRecoveryRootMtlsAuthorizer:
    """Exact leaf-certificate fingerprint to root/witness/namespace/action mapping."""

    def __init__(
        self,
        identities: Mapping[str, WitnessRecoveryRootMtlsClientIdentity],
    ) -> None:
        self._lock = threading.RLock()
        self.replace_identities(identities)

    def replace_identities(
        self,
        identities: Mapping[str, WitnessRecoveryRootMtlsClientIdentity],
    ) -> None:
        if not isinstance(identities, Mapping) or not identities:
            raise WitnessRecoveryRootServiceAuthorizationError(
                "RECOVERY_ROOT_CLIENT_IDENTITY_ALLOWLIST_REQUIRED"
            )
        normalized = {}
        for fingerprint, identity in identities.items():
            if not isinstance(identity, WitnessRecoveryRootMtlsClientIdentity):
                raise WitnessRecoveryRootServiceAuthorizationError(
                    "RECOVERY_ROOT_CLIENT_IDENTITY_INVALID"
                )
            if fingerprint != identity.certificate_fingerprint_sha256:
                raise WitnessRecoveryRootServiceAuthorizationError(
                    "RECOVERY_ROOT_CLIENT_FINGERPRINT_KEY_MISMATCH"
                )
            if fingerprint in normalized:
                raise WitnessRecoveryRootServiceAuthorizationError(
                    "RECOVERY_ROOT_CLIENT_FINGERPRINT_DUPLICATE"
                )
            normalized[fingerprint] = identity
        with self._lock:
            self._identities = normalized

    def authorize_peer_certificate(
        self, peer_certificate_der: bytes
    ) -> WitnessRecoveryRootMtlsClientIdentity:
        if not isinstance(peer_certificate_der, bytes) or not peer_certificate_der:
            raise WitnessRecoveryRootServiceAuthenticationError(
                "RECOVERY_ROOT_CLIENT_CERTIFICATE_REQUIRED"
            )
        fingerprint = hashlib.sha256(peer_certificate_der).hexdigest()
        with self._lock:
            identity = self._identities.get(fingerprint)
        if identity is None:
            raise WitnessRecoveryRootServiceAuthenticationError(
                "RECOVERY_ROOT_CLIENT_CERTIFICATE_NOT_AUTHORIZED"
            )
        return identity


def _validate_server_context(context: ssl.SSLContext) -> None:
    if (
        not isinstance(context, ssl.SSLContext)
        or context.protocol != ssl.PROTOCOL_TLS_SERVER
        or context.verify_mode != ssl.CERT_REQUIRED
        or context.minimum_version < ssl.TLSVersion.TLSv1_2
    ):
        raise WitnessRecoveryRootServiceError(
            "RECOVERY_ROOT_TLS_SERVER_MUST_REQUIRE_CLIENT_CERTIFICATE"
        )


def _validate_client_context(context: ssl.SSLContext) -> None:
    if (
        not isinstance(context, ssl.SSLContext)
        or context.verify_mode != ssl.CERT_REQUIRED
        or not context.check_hostname
        or context.minimum_version < ssl.TLSVersion.TLSv1_2
    ):
        raise WitnessRecoveryRootServiceError(
            "RECOVERY_ROOT_TLS_CLIENT_MUST_VERIFY_SERVER_AND_HOSTNAME"
        )


def create_witness_recovery_root_mtls_http_server(
    address: tuple[str, int],
    *,
    recovery_root: SQLiteWitnessRecoveryRoot,
    authorizer: WitnessRecoveryRootMtlsAuthorizer,
    server_ssl_context: ssl.SSLContext,
    max_request_bytes: int = 65536,
) -> ThreadingHTTPServer:
    """Create the POST-only HTTPS/mTLS Recovery Root reference endpoint."""
    if not isinstance(recovery_root, SQLiteWitnessRecoveryRoot):
        raise WitnessRecoveryRootServiceError(
            "RECOVERY_ROOT_DURABLE_STORE_REQUIRED"
        )
    if not isinstance(authorizer, WitnessRecoveryRootMtlsAuthorizer):
        raise WitnessRecoveryRootServiceError(
            "RECOVERY_ROOT_MTLS_AUTHORIZER_REQUIRED"
        )
    _validate_server_context(server_ssl_context)
    if (
        isinstance(max_request_bytes, bool)
        or not isinstance(max_request_bytes, int)
        or max_request_bytes < 1024
        or max_request_bytes > 4 * 1048576
    ):
        raise WitnessRecoveryRootServiceError(
            "RECOVERY_ROOT_MAX_REQUEST_BYTES_INVALID"
        )

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "WitnessRecoveryRoot/1"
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
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(raw)
            self.close_connection = True

        def _error(self, status: int, code: str) -> None:
            self._send(status, {"error": {"code": code}})

        def _read_request(self) -> dict[str, Any]:
            if self.headers.get("Transfer-Encoding"):
                raise WitnessRecoveryRootServiceRemoteError(
                    "RECOVERY_ROOT_TRANSFER_ENCODING_NOT_SUPPORTED"
                )
            content_type = self.headers.get(
                "Content-Type", ""
            ).split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise WitnessRecoveryRootServiceRemoteError(
                    "RECOVERY_ROOT_CONTENT_TYPE_INVALID"
                )
            raw_length = self.headers.get("Content-Length")
            if (
                raw_length is None
                or not raw_length.isascii()
                or not raw_length.isdigit()
            ):
                raise WitnessRecoveryRootServiceRemoteError(
                    "RECOVERY_ROOT_CONTENT_LENGTH_REQUIRED"
                )
            size = int(raw_length)
            if size <= 0 or size > self.server.max_request_bytes:
                raise WitnessRecoveryRootServiceRemoteError(
                    "RECOVERY_ROOT_REQUEST_SIZE_INVALID"
                )
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise WitnessRecoveryRootServiceRemoteError(
                    "RECOVERY_ROOT_REQUEST_BODY_TRUNCATED"
                )
            value = _strict_json_object(raw)
            if rfc8785.dumps(value) != raw:
                raise WitnessRecoveryRootServiceRemoteError(
                    "RECOVERY_ROOT_REQUEST_JSON_NONCANONICAL"
                )
            return value

        def _reject_identity_headers(self) -> None:
            for name in self.headers:
                if name.lower() in _FORBIDDEN_IDENTITY_HEADERS:
                    raise WitnessRecoveryRootServiceAuthorizationError(
                        "RECOVERY_ROOT_IDENTITY_HEADER_FORBIDDEN"
                    )

        def _receipt(
            self,
            *,
            witness_id: str,
            namespace_id: str,
            operation: str,
            request_nonce: str,
            head: WitnessRecoveryRootHead | None,
        ) -> dict[str, Any]:
            body = {
                "format": _RECEIPT_FORMAT,
                "root_id": self.server.recovery_root.root_id,
                "key_id": self.server.recovery_root.signing_key_id,
                "witness_id": witness_id,
                "namespace_id": namespace_id,
                "operation": operation,
                "request_nonce": request_nonce,
                "head": _head_to_wire(head),
            }
            return {
                **body,
                "signature_base64": self.server.recovery_root.sign_receipt(body),
            }

        def _handle_error(self, exc: Exception) -> None:
            if isinstance(exc, WitnessRecoveryRootServiceAuthenticationError):
                self._error(401, str(exc))
            elif isinstance(exc, WitnessRecoveryRootServiceAuthorizationError):
                self._error(403, str(exc))
            elif isinstance(exc, TrustedUtcSourceSequenceWitnessBootstrapRequired):
                self._error(409, str(exc))
            elif isinstance(exc, TrustedUtcSourceSequenceWitnessConflict):
                self._error(409, str(exc))
            elif isinstance(exc, TrustedUtcSourceSequenceWitnessUnavailable):
                self._error(503, str(exc))
            elif isinstance(exc, TrustedUtcSourceSequenceWitnessIntegrityError):
                self._error(500, str(exc))
            elif isinstance(exc, WitnessRecoveryRootServiceRemoteError):
                self._error(400, str(exc))
            else:
                self._error(500, "RECOVERY_ROOT_SERVICE_INTERNAL_ERROR")

        def do_POST(self):
            try:
                if self.path != _ROUTE:
                    self._error(404, "NOT_FOUND")
                    return
                self._reject_identity_headers()
                peer = self.connection.getpeercert(binary_form=True)
                identity = self.server.authorizer.authorize_peer_certificate(peer)
                request = self._read_request()
                operation = request.get("operation")
                root_id = request.get("root_id")
                witness_id = _identity(request.get("witness_id"), "witness_id")
                namespace_id = _identity(request.get("namespace_id"), "namespace_id")
                request_nonce = request.get("request_nonce")
                if operation not in {"read", "bootstrap", "advance"}:
                    raise WitnessRecoveryRootServiceRemoteError(
                        "RECOVERY_ROOT_OPERATION_INVALID"
                    )
                if (
                    not isinstance(request_nonce, str)
                    or not _NONCE_RE.fullmatch(request_nonce)
                ):
                    raise WitnessRecoveryRootServiceRemoteError(
                        "RECOVERY_ROOT_REQUEST_NONCE_INVALID"
                    )
                if request.get("format") != _REQUEST_FORMAT:
                    raise WitnessRecoveryRootServiceRemoteError(
                        "RECOVERY_ROOT_REQUEST_FORMAT_INVALID"
                    )
                if root_id != self.server.recovery_root.root_id or identity.root_id != root_id:
                    raise WitnessRecoveryRootServiceAuthorizationError(
                        "RECOVERY_ROOT_CLIENT_ROOT_SCOPE_NOT_ALLOWED"
                    )
                if (
                    witness_id not in identity.allowed_witness_ids
                    or namespace_id not in identity.allowed_namespace_ids
                    or operation not in identity.allowed_operations
                ):
                    raise WitnessRecoveryRootServiceAuthorizationError(
                        "RECOVERY_ROOT_CLIENT_SCOPE_OR_OPERATION_NOT_ALLOWED"
                    )

                common = {
                    "format", "operation", "root_id", "witness_id",
                    "namespace_id", "request_nonce",
                }
                if operation == "read":
                    if set(request) != common:
                        raise WitnessRecoveryRootServiceRemoteError(
                            "RECOVERY_ROOT_READ_FIELDS_MISMATCH"
                        )
                    head = self.server.recovery_root.read(witness_id, namespace_id)
                elif operation == "bootstrap":
                    if set(request) != common:
                        raise WitnessRecoveryRootServiceRemoteError(
                            "RECOVERY_ROOT_BOOTSTRAP_FIELDS_MISMATCH"
                        )
                    head = self.server.recovery_root.bootstrap(witness_id, namespace_id)
                else:
                    expected = common | {
                        "request_id", "record", "expected_root_sequence",
                        "expected_root_record_digest",
                    }
                    if set(request) != expected:
                        raise WitnessRecoveryRootServiceRemoteError(
                            "RECOVERY_ROOT_ADVANCE_FIELDS_MISMATCH"
                        )
                    record = _decode_record(request["record"])
                    if (
                        record.witness_id != witness_id
                        or record.namespace_id != namespace_id
                    ):
                        raise WitnessRecoveryRootServiceAuthorizationError(
                            "RECOVERY_ROOT_RECORD_SCOPE_MISMATCH"
                        )
                    expected_sequence = request["expected_root_sequence"]
                    if (
                        isinstance(expected_sequence, bool)
                        or not isinstance(expected_sequence, int)
                        or expected_sequence < 0
                    ):
                        raise WitnessRecoveryRootServiceRemoteError(
                            "RECOVERY_ROOT_EXPECTED_SEQUENCE_INVALID"
                        )
                    head = self.server.recovery_root.advance(
                        record,
                        expected_root_sequence=expected_sequence,
                        expected_root_record_digest=_digest(
                            request["expected_root_record_digest"],
                            "expected_root_record_digest",
                        ),
                        request_id=_identity(request["request_id"], "request_id"),
                    )
                self._send(
                    200,
                    self._receipt(
                        witness_id=witness_id,
                        namespace_id=namespace_id,
                        operation=operation,
                        request_nonce=request_nonce,
                        head=head,
                    ),
                )
            except Exception as exc:
                self._handle_error(exc)

        def _method_not_allowed(self):
            self._error(405, "METHOD_NOT_ALLOWED")

        do_GET = _method_not_allowed
        do_HEAD = _method_not_allowed
        do_PUT = _method_not_allowed
        do_DELETE = _method_not_allowed
        do_PATCH = _method_not_allowed
        do_OPTIONS = _method_not_allowed

    class RecoveryRootHTTPServer(ThreadingHTTPServer):
        allow_reuse_address = True
        daemon_threads = True
        block_on_close = True

    server = RecoveryRootHTTPServer(address, Handler)
    server.recovery_root = recovery_root
    server.authorizer = authorizer
    server.max_request_bytes = max_request_bytes
    try:
        server.socket = server_ssl_context.wrap_socket(server.socket, server_side=True)
    except (OSError, ssl.SSLError, ValueError) as exc:
        server.server_close()
        raise WitnessRecoveryRootServiceError(
            "RECOVERY_ROOT_TLS_LISTENER_WRAP_FAILED"
        ) from exc
    return server


class HTTPSWitnessRecoveryRoot:
    """mTLS client implementing the Recovery Root read/bootstrap/advance contract.

    No automatic retry is performed. Callers must reconcile a timeout using the
    same stable request ID and must never fall back to a local Witness.
    """

    reference_only = True
    durable_remote_client = True
    independent_fault_domain = False

    def __init__(
        self,
        base_url: str,
        *,
        root_id: str,
        signing_key_id: str,
        signing_public_key: bytes,
        client_ssl_context: ssl.SSLContext,
        timeout: float = 5.0,
        max_response_bytes: int = 4 * 1048576,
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
            raise WitnessRecoveryRootServiceError(
                "RECOVERY_ROOT_HTTPS_BASE_URL_INVALID"
            )
        self.root_id = _identity(root_id, "root_id")
        self.signing_key_id = _identity(signing_key_id, "signing_key_id")
        if not isinstance(signing_public_key, bytes) or len(signing_public_key) != 32:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_SIGNING_PUBLIC_KEY_INVALID"
            )
        self.public_key = signing_public_key
        self.public_key_sha256 = hashlib.sha256(signing_public_key).hexdigest()
        self._public_key = Ed25519PublicKey.from_public_bytes(signing_public_key)
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or timeout <= 0
            or timeout > 120
        ):
            raise WitnessRecoveryRootServiceError(
                "RECOVERY_ROOT_HTTP_TIMEOUT_INVALID"
            )
        if (
            isinstance(max_response_bytes, bool)
            or not isinstance(max_response_bytes, int)
            or max_response_bytes < 1024
            or max_response_bytes > 8 * 1048576
        ):
            raise WitnessRecoveryRootServiceError(
                "RECOVERY_ROOT_MAX_RESPONSE_BYTES_INVALID"
            )
        _validate_client_context(client_ssl_context)
        self._host = parsed.hostname
        self._port = parsed.port or 443
        self._context = client_ssl_context
        self._timeout = float(timeout)
        self._max_response_bytes = max_response_bytes

    def _request(
        self,
        operation: str,
        witness_id: str,
        namespace_id: str,
        *,
        record: TrustedUtcSourceSequenceWitnessRecord | None = None,
        expected_root_sequence: int | None = None,
        expected_root_record_digest: str | None = None,
        request_id: str | None = None,
    ) -> WitnessRecoveryRootHead | None:
        witness_id = _identity(witness_id, "witness_id")
        namespace_id = _identity(namespace_id, "namespace_id")
        request_nonce = secrets.token_hex(32)
        payload: dict[str, Any] = {
            "format": _REQUEST_FORMAT,
            "operation": operation,
            "root_id": self.root_id,
            "witness_id": witness_id,
            "namespace_id": namespace_id,
            "request_nonce": request_nonce,
        }
        if operation == "advance":
            if (
                not isinstance(record, TrustedUtcSourceSequenceWitnessRecord)
                or record.witness_id != witness_id
                or record.namespace_id != namespace_id
            ):
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_CLIENT_RECORD_SCOPE_MISMATCH"
                )
            if (
                isinstance(expected_root_sequence, bool)
                or not isinstance(expected_root_sequence, int)
                or expected_root_sequence < 0
            ):
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_CLIENT_EXPECTED_SEQUENCE_INVALID"
                )
            payload.update({
                "request_id": _identity(request_id, "request_id"),
                "record": record.to_wire(),
                "expected_root_sequence": expected_root_sequence,
                "expected_root_record_digest": _digest(
                    expected_root_record_digest,
                    "expected_root_record_digest",
                ),
            })
        raw = rfc8785.dumps(payload)
        connection = http.client.HTTPSConnection(
            self._host,
            self._port,
            context=self._context,
            timeout=self._timeout,
        )
        try:
            connection.request(
                "POST",
                _ROUTE,
                body=raw,
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "Content-Length": str(len(raw)),
                },
            )
            response = connection.getresponse()
            content_type = response.getheader(
                "Content-Type", ""
            ).split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise WitnessRecoveryRootServiceRemoteError(
                    "RECOVERY_ROOT_RESPONSE_CONTENT_TYPE_INVALID"
                )
            response_raw = response.read(self._max_response_bytes + 1)
            if len(response_raw) > self._max_response_bytes:
                raise WitnessRecoveryRootServiceRemoteError(
                    "RECOVERY_ROOT_RESPONSE_TOO_LARGE"
                )
            value = _strict_json_object(response_raw)
            if rfc8785.dumps(value) != response_raw:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_RESPONSE_JSON_NONCANONICAL"
                )
            if not 200 <= response.status < 300:
                error = value.get("error", {})
                code = error.get("code") if isinstance(error, dict) else None
                if not isinstance(code, str) or not code:
                    code = "RECOVERY_ROOT_HTTP_REMOTE_ERROR"
                if code == "RECOVERY_ROOT_EXPLICIT_BOOTSTRAP_REQUIRED":
                    raise TrustedUtcSourceSequenceWitnessBootstrapRequired(code)
                if response.status == 409:
                    raise TrustedUtcSourceSequenceWitnessConflict(code)
                if response.status == 503:
                    raise TrustedUtcSourceSequenceWitnessUnavailable(code)
                if response.status in {400, 500}:
                    raise TrustedUtcSourceSequenceWitnessIntegrityError(code)
                if response.status in {401, 403}:
                    raise WitnessRecoveryRootServiceAuthorizationError(code)
                raise WitnessRecoveryRootServiceRemoteError(
                    f"{response.status}:{code}"
                )
            expected_fields = {
                "format", "root_id", "key_id", "witness_id", "namespace_id",
                "operation", "request_nonce", "head", "signature_base64",
            }
            if set(value) != expected_fields:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_RECEIPT_FIELDS_MISMATCH"
                )
            if (
                value["format"] != _RECEIPT_FORMAT
                or value["root_id"] != self.root_id
                or value["key_id"] != self.signing_key_id
                or value["witness_id"] != witness_id
                or value["namespace_id"] != namespace_id
                or value["operation"] != operation
                or value["request_nonce"] != request_nonce
            ):
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_RECEIPT_BINDING_MISMATCH"
                )
            signature_text = value["signature_base64"]
            try:
                if not isinstance(signature_text, str):
                    raise ValueError("signature type")
                signature = base64.b64decode(signature_text, validate=True)
                if base64.b64encode(signature).decode("ascii") != signature_text:
                    raise ValueError("noncanonical Base64")
                if len(signature) != 64:
                    raise ValueError("signature length")
                body = {
                    key: value[key]
                    for key in expected_fields
                    if key != "signature_base64"
                }
                self._public_key.verify(
                    signature, _RECEIPT_DOMAIN + rfc8785.dumps(body)
                )
            except (ValueError, InvalidSignature) as exc:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_RECEIPT_SIGNATURE_INVALID"
                ) from exc
            head = _decode_head(value["head"])
            if head is not None and (
                head.root_id != self.root_id
                or head.witness_id != witness_id
                or head.namespace_id != namespace_id
            ):
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_RECEIPT_HEAD_SCOPE_MISMATCH"
                )
            if operation != "read" and head is None:
                raise TrustedUtcSourceSequenceWitnessIntegrityError(
                    "RECOVERY_ROOT_MUTATION_RECEIPT_HEAD_MISSING"
                )
            return head
        except (
            TrustedUtcSourceSequenceWitnessError,
            WitnessRecoveryRootServiceError,
        ):
            raise
        except (
            OSError, ssl.SSLError, TimeoutError, http.client.HTTPException,
            socket.timeout,
        ) as exc:
            raise TrustedUtcSourceSequenceWitnessUnavailable(
                "RECOVERY_ROOT_HTTPS_TRANSPORT_UNAVAILABLE"
            ) from exc
        finally:
            connection.close()

    def read(
        self, witness_id: str, namespace_id: str
    ) -> WitnessRecoveryRootHead | None:
        return self._request("read", witness_id, namespace_id)

    def bootstrap(
        self, witness_id: str, namespace_id: str
    ) -> WitnessRecoveryRootHead:
        head = self._request("bootstrap", witness_id, namespace_id)
        if head is None:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_BOOTSTRAP_RECEIPT_HEAD_MISSING"
            )
        return head

    def advance(
        self,
        record: TrustedUtcSourceSequenceWitnessRecord,
        *,
        expected_root_sequence: int,
        expected_root_record_digest: str,
        request_id: str,
    ) -> WitnessRecoveryRootHead:
        head = self._request(
            "advance",
            record.witness_id,
            record.namespace_id,
            record=record,
            expected_root_sequence=expected_root_sequence,
            expected_root_record_digest=expected_root_record_digest,
            request_id=request_id,
        )
        if head is None:
            raise TrustedUtcSourceSequenceWitnessIntegrityError(
                "RECOVERY_ROOT_ADVANCE_RECEIPT_HEAD_MISSING"
            )
        return head


__all__ = [
    "HTTPSWitnessRecoveryRoot",
    "WitnessRecoveryRootMtlsAuthorizer",
    "WitnessRecoveryRootMtlsClientIdentity",
    "WitnessRecoveryRootServiceAuthenticationError",
    "WitnessRecoveryRootServiceAuthorizationError",
    "WitnessRecoveryRootServiceError",
    "WitnessRecoveryRootServiceRemoteError",
    "create_witness_recovery_root_mtls_http_server",
]
