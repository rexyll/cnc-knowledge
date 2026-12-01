#!/usr/bin/env python3
"""mTLS peer-certificate identity mapping and deny-by-default authorization.

TLS chain verification and client-certificate presentation are performed by
the server SSLContext handshake. This module maps the already-validated peer
leaf-certificate DER fingerprint to a principal and enforces Witness,
namespace, and operation scope.

The supplied trust snapshot is immutable and in-memory. It is not a production
PKI, dynamic revocation service, durable Trust Registry, or independent
administrative trust boundary.
"""
from __future__ import annotations

import re
import ssl
from dataclasses import dataclass
from typing import FrozenSet

from cryptography import x509
from cryptography.hazmat.primitives import hashes


_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_ALLOWED_OPERATIONS = frozenset({
    "GET_HEAD", "INITIALIZE", "ADVANCE_CAS", "GET_REQUEST", "GET_RECORD",
    "GET_AUDIT", "GET_TRUST_STATUS",
})


class RemoteWitnessMtlsError(ValueError):
    """Base error for mTLS identity mapping and authorization."""


class RemoteWitnessMtlsAuthenticationError(RemoteWitnessMtlsError):
    """No usable or trusted client certificate maps to a principal."""


class RemoteWitnessMtlsAuthorizationError(RemoteWitnessMtlsError):
    """Authenticated principal is outside the requested Witness scope."""


def _identity(value: str, field: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise RemoteWitnessMtlsError(f"{field} is invalid")
    return value


def _fingerprint(value: str) -> str:
    if not isinstance(value, str) or not _HEX.fullmatch(value):
        raise RemoteWitnessMtlsError("certificate_sha256 must be lowercase SHA-256 hex")
    return value


@dataclass(frozen=True)
class RemoteWitnessMtlsPrincipalBinding:
    """Map one certificate fingerprint to one principal and explicit scopes."""

    certificate_sha256: str
    principal_id: str
    witness_ids: FrozenSet[str]
    namespace_ids: FrozenSet[str]
    operations: FrozenSet[str]
    status: str = "ACTIVE"

    def __post_init__(self) -> None:
        _fingerprint(self.certificate_sha256)
        _identity(self.principal_id, "principal_id")
        if not isinstance(self.witness_ids, frozenset) or not self.witness_ids:
            raise RemoteWitnessMtlsError("witness_ids must be a non-empty frozenset")
        if not isinstance(self.namespace_ids, frozenset) or not self.namespace_ids:
            raise RemoteWitnessMtlsError("namespace_ids must be a non-empty frozenset")
        if not isinstance(self.operations, frozenset) or not self.operations:
            raise RemoteWitnessMtlsError("operations must be a non-empty frozenset")
        for value in self.witness_ids:
            _identity(value, "witness_id")
        for value in self.namespace_ids:
            _identity(value, "namespace_id")
        if not self.operations.issubset(_ALLOWED_OPERATIONS):
            raise RemoteWitnessMtlsError("operations contains an unsupported API operation")
        if self.status not in {"ACTIVE", "REVOKED", "DISABLED"}:
            raise RemoteWitnessMtlsError("principal binding status is invalid")


@dataclass(frozen=True)
class RemoteWitnessMtlsTrustSnapshot:
    """Versioned trust mapping provisioned independently of an HTTP request."""

    trust_revision: int
    bindings: tuple[RemoteWitnessMtlsPrincipalBinding, ...]

    def __post_init__(self) -> None:
        if isinstance(self.trust_revision, bool) or not isinstance(self.trust_revision, int) or self.trust_revision < 1:
            raise RemoteWitnessMtlsError("trust_revision must be a positive integer")
        if not isinstance(self.bindings, tuple):
            raise RemoteWitnessMtlsError("bindings must be an immutable tuple")
        if any(not isinstance(item, RemoteWitnessMtlsPrincipalBinding) for item in self.bindings):
            raise RemoteWitnessMtlsError("bindings contain an invalid entry")
        fingerprints = [item.certificate_sha256 for item in self.bindings]
        if len(fingerprints) != len(set(fingerprints)):
            raise RemoteWitnessMtlsError("duplicate certificate fingerprint in trust snapshot")


@dataclass(frozen=True)
class AuthenticatedRemoteWitnessPrincipal:
    principal_id: str
    certificate_sha256: str
    trust_revision: int
    witness_id: str
    namespace_id: str
    operation: str


class RemoteWitnessMtlsAuthenticator:
    """Derive principal exclusively from a TLS peer certificate fingerprint."""

    def __init__(self, trust: RemoteWitnessMtlsTrustSnapshot) -> None:
        if not isinstance(trust, RemoteWitnessMtlsTrustSnapshot):
            raise RemoteWitnessMtlsError("a pinned RemoteWitnessMtlsTrustSnapshot is required")
        self.trust_revision = trust.trust_revision
        self._by_fingerprint = {item.certificate_sha256: item for item in trust.bindings}

    def authenticate_peer_certificate_der(
        self,
        certificate_der: bytes,
        *,
        witness_id: str,
        namespace_id: str,
        operation: str,
    ) -> AuthenticatedRemoteWitnessPrincipal:
        """Map a TLS-validated leaf certificate; direct use is for tests/adapters."""
        if type(certificate_der) is not bytes or not certificate_der:
            raise RemoteWitnessMtlsAuthenticationError("CLIENT_CERTIFICATE_REQUIRED")
        wid = _identity(witness_id, "witness_id")
        nid = _identity(namespace_id, "namespace_id")
        if operation not in _ALLOWED_OPERATIONS:
            raise RemoteWitnessMtlsAuthorizationError("OPERATION_NOT_PERMITTED")
        try:
            certificate = x509.load_der_x509_certificate(certificate_der)
            fingerprint = certificate.fingerprint(hashes.SHA256()).hex()
        except (ValueError, TypeError) as exc:
            raise RemoteWitnessMtlsAuthenticationError("CLIENT_CERTIFICATE_INVALID") from exc

        binding = self._by_fingerprint.get(fingerprint)
        if binding is None:
            raise RemoteWitnessMtlsAuthenticationError("UNKNOWN_CLIENT_CERTIFICATE")
        if binding.status != "ACTIVE":
            raise RemoteWitnessMtlsAuthenticationError("CLIENT_CERTIFICATE_REVOKED_OR_DISABLED")
        if wid not in binding.witness_ids or nid not in binding.namespace_ids:
            raise RemoteWitnessMtlsAuthorizationError("WITNESS_NAMESPACE_SCOPE_DENIED")
        if operation not in binding.operations:
            raise RemoteWitnessMtlsAuthorizationError("OPERATION_NOT_PERMITTED")
        return AuthenticatedRemoteWitnessPrincipal(
            principal_id=binding.principal_id,
            certificate_sha256=fingerprint,
            trust_revision=self.trust_revision,
            witness_id=wid,
            namespace_id=nid,
            operation=operation,
        )

    def authenticate_tls_socket(
        self,
        tls_socket: ssl.SSLSocket,
        *,
        witness_id: str,
        namespace_id: str,
        operation: str,
    ) -> AuthenticatedRemoteWitnessPrincipal:
        """Read the peer leaf certificate from the established TLS connection."""
        if not callable(getattr(tls_socket, "getpeercert", None)):
            raise RemoteWitnessMtlsAuthenticationError("TLS_PEER_CERTIFICATE_UNAVAILABLE")
        try:
            peer_der = tls_socket.getpeercert(binary_form=True)
        except (OSError, ssl.SSLError) as exc:
            raise RemoteWitnessMtlsAuthenticationError("TLS_PEER_CERTIFICATE_UNAVAILABLE") from exc
        return self.authenticate_peer_certificate_der(
            peer_der, witness_id=witness_id, namespace_id=namespace_id,
            operation=operation,
        )


def create_remote_witness_mtls_server_context(
    *,
    server_certfile: str,
    server_keyfile: str,
    client_ca_file: str,
) -> ssl.SSLContext:
    """Create a TLS 1.2+ server context that requires a CA-validated client cert."""
    if not server_certfile or not server_keyfile or not client_ca_file:
        raise RemoteWitnessMtlsError("server certificate, key and client CA are required")
    try:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.verify_mode = ssl.CERT_REQUIRED
        context.load_cert_chain(certfile=server_certfile, keyfile=server_keyfile)
        context.load_verify_locations(cafile=client_ca_file)
        context.set_alpn_protocols(["http/1.1"])
        return context
    except (OSError, ssl.SSLError, ValueError) as exc:
        raise RemoteWitnessMtlsError("unable to configure mutual TLS server context") from exc


__all__ = [
    "RemoteWitnessMtlsError",
    "RemoteWitnessMtlsAuthenticationError",
    "RemoteWitnessMtlsAuthorizationError",
    "RemoteWitnessMtlsPrincipalBinding",
    "RemoteWitnessMtlsTrustSnapshot",
    "AuthenticatedRemoteWitnessPrincipal",
    "RemoteWitnessMtlsAuthenticator",
    "create_remote_witness_mtls_server_context",
]
