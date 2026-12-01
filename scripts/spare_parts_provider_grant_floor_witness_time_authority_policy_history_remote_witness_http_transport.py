#!/usr/bin/env python3
"""HTTP transport adapter for the Time Authority Remote Witness protocol.

Uses the Python standard library only. HTTPS requires a client certificate
configured through SSLContext.load_cert_chain (PEM cert/key). Plain HTTP is
allowed only for explicitly opted-in loopback tests. No principal header/body
field is sent: production identity is derived by the gateway from the mTLS
peer certificate.
"""
from __future__ import annotations

import base64
import ipaddress
import json
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Mapping

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_protocol import (
    RemoteOutcomeUnknown,
    RemoteWitnessConflict,
    RemoteWitnessNamespace,
    RemoteWitnessProtocolError,
    RemoteWitnessRecord,
    RemoteWitnessServiceResponse,
    RemoteWitnessTransport,
    RemoteWitnessUnavailable,
    _identity,
    _nonce,
    _hex,
)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Never forward authenticated Witness requests to a redirect target."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class HTTPRemoteWitnessTransport:
    """HTTP/1.1 transport adapter implementing RemoteWitnessTransport.

    The adapter deliberately does not send the protocol client's principal_id.
    On a production HTTPS connection, the caller's client certificate is loaded
    into the SSLContext and the service gateway maps the mTLS peer certificate
    to a principal. The explicit loopback HTTP switch exists solely for tests.
    Mutation requests are never retried automatically.
    """

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 5.0,
        ca_file: str | None = None,
        client_certfile: str | None = None,
        client_keyfile: str | None = None,
        allow_insecure_loopback: bool = False,
        max_response_bytes: int = 131072,
    ) -> None:
        if not isinstance(base_url, str) or not base_url or base_url.strip() != base_url:
            raise RemoteWitnessProtocolError("base_url is required")
        parsed = urllib.parse.urlsplit(base_url)
        if parsed.scheme not in {"https", "http"} or not parsed.hostname:
            raise RemoteWitnessProtocolError("base_url must be an absolute HTTPS URL")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise RemoteWitnessProtocolError("base_url must not contain credentials, query or fragment")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise RemoteWitnessProtocolError("timeout must be positive")
        if isinstance(max_response_bytes, bool) or not isinstance(max_response_bytes, int) or max_response_bytes < 1024:
            raise RemoteWitnessProtocolError("max_response_bytes must be at least 1024")

        self.base_url = base_url.rstrip("/")
        self.timeout = float(timeout)
        self.max_response_bytes = max_response_bytes
        self._ssl_context: ssl.SSLContext | None = None

        if parsed.scheme == "https":
            if not client_certfile:
                raise RemoteWitnessProtocolError(
                    "HTTPS requires client_certfile; configure a client certificate for mTLS"
                )
            try:
                context = ssl.create_default_context(cafile=ca_file)
                context.load_cert_chain(certfile=client_certfile, keyfile=client_keyfile)
            except (OSError, ssl.SSLError, ValueError) as exc:
                raise RemoteWitnessProtocolError("unable to configure the mTLS client identity") from exc
            self._ssl_context = context
            handlers = [_NoRedirectHandler(), urllib.request.HTTPSHandler(context=context)]
        else:
            host = parsed.hostname.lower()
            is_loopback = host == "localhost"
            try:
                is_loopback = is_loopback or ipaddress.ip_address(host).is_loopback
            except ValueError:
                pass
            if not (allow_insecure_loopback and is_loopback):
                raise RemoteWitnessProtocolError(
                    "plain HTTP is restricted to explicitly enabled loopback tests"
                )
            handlers = [_NoRedirectHandler()]

        self._opener = urllib.request.build_opener(*handlers)

    def _namespace_prefix(self, namespace: RemoteWitnessNamespace) -> str:
        wid = urllib.parse.quote(namespace.witness_id, safe="")
        nid = urllib.parse.quote(namespace.namespace_id, safe="")
        return f"{self.base_url}/v1/witnesses/{wid}/namespaces/{nid}"

    def _request(self, method: str, path: str, *, body: Mapping[str, Any] | None = None,
                 mutation: bool = False) -> bytes:
        headers = {"Accept": "application/json", "User-Agent": "cnc-knowledge-remote-witness/1"}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, sort_keys=True, separators=(",", ":"),
                              ensure_ascii=False, allow_nan=False).encode("utf-8")
        request = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            response = self._opener.open(request, timeout=self.timeout)
            with response:
                status = response.getcode()
                content_type = response.headers.get("Content-Type", "")
                raw = response.read(self.max_response_bytes + 1)
        except urllib.error.HTTPError as exc:
            raw = exc.read(self.max_response_bytes + 1)
            self._raise_status(exc.code, raw, mutation=mutation)
            raise AssertionError("unreachable")
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
            if mutation:
                raise RemoteOutcomeUnknown("HTTP_TRANSPORT_OUTCOME_UNKNOWN") from exc
            raise RemoteWitnessUnavailable("HTTP_TRANSPORT_UNAVAILABLE") from exc

        if len(raw) > self.max_response_bytes:
            if mutation:
                raise RemoteOutcomeUnknown("HTTP_RESPONSE_TOO_LARGE_AFTER_MUTATION")
            raise RemoteWitnessProtocolError("HTTP response exceeds configured size limit")
        if status < 200 or status >= 300:
            self._raise_status(status, raw, mutation=mutation)
        if not content_type.lower().split(";", 1)[0].strip() == "application/json":
            if mutation:
                raise RemoteOutcomeUnknown("HTTP_RESPONSE_CONTENT_TYPE_UNKNOWN_AFTER_MUTATION")
            raise RemoteWitnessProtocolError("Witness response Content-Type must be application/json")
        return raw

    @staticmethod
    def _error_code(raw: bytes, fallback: str) -> str:
        try:
            value = json.loads(raw.decode("utf-8"))
            error = value.get("error", {}) if isinstance(value, dict) else {}
            code = error.get("code") if isinstance(error, dict) else None
            if isinstance(code, str) and code and len(code) <= 96:
                return code
        except (UnicodeError, json.JSONDecodeError):
            pass
        return fallback

    def _raise_status(self, status: int, raw: bytes, *, mutation: bool) -> None:
        code = self._error_code(raw, f"HTTP_{status}")
        if status == 409:
            raise RemoteWitnessConflict(code)
        if status in {401, 403, 404, 400, 422, 412}:
            raise RemoteWitnessProtocolError(code)
        if status in {301, 302, 303, 307, 308}:
            if mutation:
                raise RemoteOutcomeUnknown("HTTP_REDIRECT_AFTER_MUTATION")
            raise RemoteWitnessUnavailable("HTTP_REDIRECT_NOT_ALLOWED")
        if mutation:
            # 5xx, throttling, proxy errors and gateway timeouts can occur after
            # the Root transaction; only linearizable GetRequest can resolve them.
            raise RemoteOutcomeUnknown(code)
        raise RemoteWitnessUnavailable(code)

    def _decode_response(self, raw: bytes, *, mutation: bool = False) -> RemoteWitnessServiceResponse:
        try:
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict) or set(payload) != {"receipt_envelope_b64", "record"}:
                raise ValueError("response fields mismatch")
            envelope_b64 = payload["receipt_envelope_b64"]
            if not isinstance(envelope_b64, str):
                raise ValueError("receipt envelope must be base64 text")
            envelope = base64.b64decode(envelope_b64, validate=True)
            if not envelope or len(envelope) > 32768:
                raise ValueError("receipt envelope length invalid")
            record_data = payload["record"]
            record = None
            if record_data is not None:
                fields = {
                    "generation", "sequence", "request_id", "request_digest",
                    "record_digest", "envelope_digest", "previous_record_digest",
                    "root_position", "continuity_position", "continuity_commit_digest",
                }
                if not isinstance(record_data, dict) or set(record_data) != fields:
                    raise ValueError("record schema invalid")
                record = RemoteWitnessRecord(**record_data)
            return RemoteWitnessServiceResponse(record=record, receipt_envelope=envelope)
        except (UnicodeError, json.JSONDecodeError, ValueError, TypeError, KeyError) as exc:
            if mutation:
                raise RemoteOutcomeUnknown("HTTP_RESPONSE_INVALID_AFTER_MUTATION") from exc
            raise RemoteWitnessProtocolError("HTTP Witness response schema is invalid") from exc

    def get_head(self, namespace: RemoteWitnessNamespace, *, principal_id: str,
                 challenge_nonce: str) -> RemoteWitnessServiceResponse:
        _identity(principal_id, "principal_id")  # local syntax only; never sent as identity
        nonce = _nonce(challenge_nonce)
        query = urllib.parse.urlencode({"challenge_nonce": nonce})
        raw = self._request("GET", f"{self._namespace_prefix(namespace)}/head?{query}")
        return self._decode_response(raw)

    def advance_cas(self, namespace: RemoteWitnessNamespace, *, principal_id: str,
                    request_id: str, request_digest: str, request_payload: Mapping[str, Any],
                    expected_sequence: int, expected_record_digest: str, record_digest: str,
                    envelope: bytes, challenge_nonce: str) -> RemoteWitnessServiceResponse:
        _identity(principal_id, "principal_id")  # local syntax only; never sent as identity
        _identity(request_id, "request_id")
        _hex(request_digest, "request_digest")
        _hex(expected_record_digest, "expected_record_digest")
        _hex(record_digest, "record_digest")
        nonce = _nonce(challenge_nonce)
        if type(envelope) is not bytes or not envelope or len(envelope) > 65536:
            raise RemoteWitnessProtocolError("commit envelope size/type is invalid")
        body = {
            "request_id": request_id,
            "request_digest": request_digest,
            "request_payload": dict(request_payload),
            "expected_sequence": expected_sequence,
            "expected_record_digest": expected_record_digest,
            "record_digest": record_digest,
            "envelope_b64": base64.b64encode(envelope).decode("ascii"),
            "challenge_nonce": nonce,
        }
        raw = self._request("POST", f"{self._namespace_prefix(namespace)}/advance-cas",
                            body=body, mutation=True)
        return self._decode_response(raw, mutation=True)

    def get_request(self, namespace: RemoteWitnessNamespace, *, principal_id: str,
                    request_id: str, request_digest: str,
                    challenge_nonce: str) -> RemoteWitnessServiceResponse:
        _identity(principal_id, "principal_id")  # local syntax only; never sent as identity
        _identity(request_id, "request_id")
        _hex(request_digest, "request_digest")
        nonce = _nonce(challenge_nonce)
        query = urllib.parse.urlencode({
            "request_digest": request_digest,
            "challenge_nonce": nonce,
        })
        path = f"{self._namespace_prefix(namespace)}/requests/{urllib.parse.quote(request_id, safe='')}?{query}"
        raw = self._request("GET", path)
        return self._decode_response(raw)


__all__ = ["HTTPRemoteWitnessTransport"]
