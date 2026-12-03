from __future__ import annotations

import datetime as dt
import hashlib
import http.client
import ipaddress
import os
import ssl
import tempfile
import threading
import unittest
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness import (
    TrustedUtcSourceSequenceCheckpoint,
    TrustedUtcSourceSequenceWitnessBootstrapRequired,
    TrustedUtcSourceSequenceWitnessIntegrityError,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness_service import (
    SQLiteTrustedUtcSourceSequenceCheckpointWitness,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root import (
    RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness,
    SQLiteWitnessRecoveryRoot,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_service import (
    HTTPSWitnessRecoveryRoot,
    WitnessRecoveryRootMtlsAuthorizer,
    WitnessRecoveryRootMtlsClientIdentity,
    WitnessRecoveryRootServiceAuthorizationError,
    WitnessRecoveryRootServiceError,
    create_witness_recovery_root_mtls_http_server,
)

ROOT_ID = "round141-recovery-root"
ROOT_KEY_ID = "round141-recovery-root-key"
WITNESS_ID = "round141-witness"
WITNESS_KEY_ID = "round141-witness-key"
NAMESPACE = "cnc-cell-round141.synthetic"
ZERO = "0" * 64


def _key(seed: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(
        hashlib.sha256(seed.encode("utf-8")).digest()
    )


def _checkpoint(
    issuer_sequence: int = 0,
    source_sequence: int = 0,
    *,
    issuer_event_digest: str = ZERO,
    issuer_previous_event_digest: str = ZERO,
    source_attestation_digest: str = ZERO,
    source_previous_attestation_digest: str = ZERO,
) -> TrustedUtcSourceSequenceCheckpoint:
    return TrustedUtcSourceSequenceCheckpoint(
        witness_id=WITNESS_ID,
        namespace_id=NAMESPACE,
        issuer_id="round141-issuer",
        issuer_epoch=1,
        issuer_cluster_id="round141-issuer-cluster",
        issuer_key_id="round141-issuer-key",
        issuer_trust_revision=1,
        issuer_public_key_sha256=hashlib.sha256(b"round141-issuer-public").hexdigest(),
        source_id="round141-source",
        source_authority_id="round141-source-authority",
        source_authority_epoch=1,
        source_cluster_id="round141-source-cluster",
        source_key_id="round141-source-key",
        source_trust_revision=1,
        source_public_key_sha256=hashlib.sha256(b"round141-source-public").hexdigest(),
        source_pin_sha256=hashlib.sha256(b"round141-source-pin").hexdigest(),
        issuer_sequence=issuer_sequence,
        issuer_event_digest=issuer_event_digest,
        issuer_previous_event_digest=issuer_previous_event_digest,
        source_sequence=source_sequence,
        source_attestation_digest=source_attestation_digest,
        source_previous_attestation_digest=source_previous_attestation_digest,
    )


def _successor(previous: TrustedUtcSourceSequenceCheckpoint, marker: str):
    issuer_digest = hashlib.sha256(f"issuer:{marker}".encode()).hexdigest()
    source_digest = hashlib.sha256(f"source:{marker}".encode()).hexdigest()
    return _checkpoint(
        previous.issuer_sequence + 1,
        previous.source_sequence + 2,
        issuer_event_digest=issuer_digest,
        issuer_previous_event_digest=previous.issuer_event_digest,
        source_attestation_digest=source_digest,
        source_previous_attestation_digest=previous.source_attestation_digest,
    )


def _make_ca():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Round141 Test CA")])
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=2))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=True,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=None,
                decipher_only=None,
            ),
            critical=True,
        )
        .sign(key, hashes.SHA256())
    )
    return key, cert


def _make_leaf(ca_key, ca_cert, common_name, *, server=False):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    eku = ExtendedKeyUsageOID.SERVER_AUTH if server else ExtendedKeyUsageOID.CLIENT_AUTH
    builder = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(ca_cert.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([eku]), critical=False)
    )
    if server:
        builder = builder.add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            critical=False,
        )
    return key, builder.sign(ca_key, hashes.SHA256())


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


class WitnessRecoveryRootMtlsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ch17-round141-recovery-root-mtls-")
        self.directory = Path(self.temp.name)
        ca_key, ca_cert = _make_ca()
        server_key, server_cert = _make_leaf(
            ca_key, ca_cert, "round141-recovery-root.local", server=True
        )
        client_key, client_cert = _make_leaf(
            ca_key, ca_cert, "round141-authorized-client"
        )
        unknown_key, unknown_cert = _make_leaf(
            ca_key, ca_cert, "round141-unknown-client"
        )
        self.ca_path = self.directory / "ca.pem"
        self.ca_path.write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))
        self.server_cert_path, self.server_key_path = _write_pair(
            self.directory, "server", server_key, server_cert
        )
        self.client_cert_path, self.client_key_path = _write_pair(
            self.directory, "client", client_key, client_cert
        )
        self.unknown_cert_path, self.unknown_key_path = _write_pair(
            self.directory, "unknown", unknown_key, unknown_cert
        )

        self.root_key = _key("round141 root signing key")
        self.root = SQLiteWitnessRecoveryRoot(
            self.directory / "recovery-root.sqlite3",
            root_id=ROOT_ID,
            signing_key_id=ROOT_KEY_ID,
            signing_key=self.root_key,
        )
        self.witness = SQLiteTrustedUtcSourceSequenceCheckpointWitness(
            self.directory / "witness.sqlite3",
            witness_id=WITNESS_ID,
            attestation_key_id=WITNESS_KEY_ID,
            attestation_signing_key=_key("round141 witness signing key"),
        )

        fingerprint = hashlib.sha256(
            client_cert.public_bytes(serialization.Encoding.DER)
        ).hexdigest()
        self.identity = WitnessRecoveryRootMtlsClientIdentity(
            client_id="round141-client",
            certificate_fingerprint_sha256=fingerprint,
            root_id=ROOT_ID,
            allowed_witness_ids=frozenset({WITNESS_ID}),
            allowed_namespace_ids=frozenset({NAMESPACE}),
            allowed_operations=frozenset({"read", "bootstrap", "advance"}),
        )
        self.authorizer = WitnessRecoveryRootMtlsAuthorizer({
            fingerprint: self.identity
        })
        self.server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.server_context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.server_context.verify_mode = ssl.CERT_REQUIRED
        self.server_context.load_cert_chain(
            str(self.server_cert_path), str(self.server_key_path)
        )
        self.server_context.load_verify_locations(cafile=str(self.ca_path))
        self.server = create_witness_recovery_root_mtls_http_server(
            ("127.0.0.1", 0),
            recovery_root=self.root,
            authorizer=self.authorizer,
            server_ssl_context=self.server_context,
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"https://127.0.0.1:{self.server.server_address[1]}"
        self.client_context = self._client_context()
        self.remote = self._remote()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.temp.cleanup()

    def _client_context(self, *, cert_path=None, key_path=None, include_certificate=True):
        context = ssl.create_default_context(cafile=str(self.ca_path))
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        if include_certificate:
            context.load_cert_chain(
                str(cert_path or self.client_cert_path),
                str(key_path or self.client_key_path),
            )
        return context

    def _remote(self, *, public_key=None, context=None):
        return HTTPSWitnessRecoveryRoot(
            self.base_url,
            root_id=ROOT_ID,
            signing_key_id=ROOT_KEY_ID,
            signing_public_key=public_key or self.root.public_key,
            client_ssl_context=context or self.client_context,
            timeout=3.0,
        )

    def test_signed_read_receipt_returns_empty_namespace(self):
        self.assertIsNone(self.remote.read(WITNESS_ID, NAMESPACE))

    def test_remote_bootstrap_advance_and_read_verify_nonce_bound_receipts(self):
        initial = self.remote.bootstrap(WITNESS_ID, NAMESPACE)
        self.assertEqual(initial.root_sequence, 0)
        self.assertEqual(initial.witness_sequence, 0)
        witness_record = self.witness.initialize(
            _checkpoint(), request_id="round141-witness-bootstrap"
        )
        anchored = self.remote.advance(
            witness_record,
            expected_root_sequence=initial.root_sequence,
            expected_root_record_digest=initial.root_record_digest,
            request_id="round141-root-anchor-bootstrap",
        )
        self.assertEqual(anchored.witness_sequence, 1)
        self.assertEqual(
            self.remote.read(WITNESS_ID, NAMESPACE),
            anchored,
        )

    def test_remote_root_is_accepted_by_anchored_witness_wrapper(self):
        initial = self.remote.bootstrap(WITNESS_ID, NAMESPACE)
        self.assertEqual(initial.witness_sequence, 0)
        anchored = RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness(
            self.witness, self.remote
        )
        record = anchored.initialize(
            _checkpoint(), request_id="round141-wrapper-bootstrap"
        )
        self.assertEqual(record.sequence, 1)
        next_record = anchored.advance(
            _successor(record.checkpoint, "remote-next"),
            expected_sequence=record.sequence,
            expected_record_digest=record.record_digest,
            request_id="round141-wrapper-advance",
        )
        remote_head = self.remote.read(WITNESS_ID, NAMESPACE)
        self.assertEqual(remote_head.witness_sequence, next_record.sequence)
        self.assertEqual(remote_head.witness_record_digest, next_record.record_digest)

    def test_wrong_out_of_band_root_key_pin_rejects_receipt(self):
        wrong = _key("attacker root key").public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )
        client = self._remote(public_key=wrong)
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "RECEIPT_SIGNATURE_INVALID",
        ):
            client.read(WITNESS_ID, NAMESPACE)

    def test_namespace_allowlist_is_enforced_before_root_mutation(self):
        denied = WitnessRecoveryRootMtlsClientIdentity(
            client_id="round141-client",
            certificate_fingerprint_sha256=self.identity.certificate_fingerprint_sha256,
            root_id=ROOT_ID,
            allowed_witness_ids=frozenset({WITNESS_ID}),
            allowed_namespace_ids=frozenset({"cnc-cell-round141.other"}),
            allowed_operations=frozenset({"read", "bootstrap", "advance"}),
        )
        self.authorizer.replace_identities({
            denied.certificate_fingerprint_sha256: denied
        })
        with self.assertRaises(WitnessRecoveryRootServiceAuthorizationError):
            self.remote.bootstrap(WITNESS_ID, NAMESPACE)
        self.assertIsNone(self.root.read(WITNESS_ID, NAMESPACE))

    def test_operation_allowlist_blocks_bootstrap(self):
        read_only = WitnessRecoveryRootMtlsClientIdentity(
            client_id="round141-read-only",
            certificate_fingerprint_sha256=self.identity.certificate_fingerprint_sha256,
            root_id=ROOT_ID,
            allowed_witness_ids=frozenset({WITNESS_ID}),
            allowed_namespace_ids=frozenset({NAMESPACE}),
            allowed_operations=frozenset({"read"}),
        )
        self.authorizer.replace_identities({
            read_only.certificate_fingerprint_sha256: read_only
        })
        with self.assertRaises(WitnessRecoveryRootServiceAuthorizationError):
            self.remote.bootstrap(WITNESS_ID, NAMESPACE)
        self.assertIsNone(self.root.read(WITNESS_ID, NAMESPACE))

    def test_unknown_client_certificate_is_rejected(self):
        client = self._remote(
            context=self._client_context(
                cert_path=self.unknown_cert_path,
                key_path=self.unknown_key_path,
            )
        )
        with self.assertRaises(WitnessRecoveryRootServiceAuthorizationError):
            client.read(WITNESS_ID, NAMESPACE)

    def test_client_without_certificate_cannot_complete_mutual_tls(self):
        client = self._remote(
            context=self._client_context(include_certificate=False)
        )
        with self.assertRaises(Exception):
            client.read(WITNESS_ID, NAMESPACE)

    def test_identity_headers_are_rejected_before_state_mutation(self):
        connection = http.client.HTTPSConnection(
            "127.0.0.1",
            self.server.server_address[1],
            context=self.client_context,
            timeout=3.0,
        )
        try:
            body = (
                b'{"format":"cnc-witness-recovery-root-request-v1",'
                b'"namespace_id":"cnc-cell-round141.synthetic",'
                b'"operation":"bootstrap","request_nonce":"'
                + (b"a" * 64)
                + b'","root_id":"round141-recovery-root",'
                b'"witness_id":"round141-witness"}'
            )
            connection.request(
                "POST",
                "/v1/recovery-root/head",
                body=body,
                headers={
                    "Content-Type": "application/json",
                    "Content-Length": str(len(body)),
                    "X-Client-Id": "forged",
                },
            )
            response = connection.getresponse()
            self.assertEqual(response.status, 403)
        finally:
            connection.close()
        self.assertIsNone(self.root.read(WITNESS_ID, NAMESPACE))

    def test_non_post_method_is_rejected(self):
        connection = http.client.HTTPSConnection(
            "127.0.0.1",
            self.server.server_address[1],
            context=self.client_context,
            timeout=3.0,
        )
        try:
            connection.request("GET", "/v1/recovery-root/head")
            response = connection.getresponse()
            self.assertEqual(response.status, 405)
        finally:
            connection.close()

    def test_remote_client_requires_server_certificate_validation(self):
        insecure = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        insecure.check_hostname = False
        insecure.verify_mode = ssl.CERT_NONE
        with self.assertRaisesRegex(
            WitnessRecoveryRootServiceError,
            "TLS_CLIENT_MUST_VERIFY_SERVER_AND_HOSTNAME",
        ):
            self._remote(context=insecure)

    def test_unbootstrapped_root_is_not_implicitly_created_by_read(self):
        self.assertIsNone(self.remote.read(WITNESS_ID, NAMESPACE))
        with self.assertRaises(TrustedUtcSourceSequenceWitnessBootstrapRequired):
            # Root bootstrap is an explicit administrative action; the wrapper
            # refuses to initialize the Witness against a missing Root head.
            RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness(
                self.witness, self.remote
            ).read(WITNESS_ID, NAMESPACE)
        self.assertIsNone(self.root.read(WITNESS_ID, NAMESPACE))


if __name__ == "__main__":
    unittest.main()
