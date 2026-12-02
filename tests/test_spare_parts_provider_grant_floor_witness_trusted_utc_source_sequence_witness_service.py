from __future__ import annotations

import datetime as dt
import hashlib
import http.client
import ipaddress
import os
import sqlite3
import ssl
import tempfile
import threading
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from scripts.spare_parts_provider_grant_floor_witness_trusted_time import (
    TrustedTimeEvidenceVerifier,
    TrustedTimeChallenge,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_time_issuer import (
    SQLiteTrustedTimeEvidenceIssuer,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_attestation import (
    DeterministicSignedTrustedUtcSource,
    TrustedUtcSourceTrustPin,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness import (
    AnchoredTrustedTimeEvidenceIssuer,
    TrustedUtcSourceSequenceCheckpoint,
    TrustedUtcSourceSequenceWitnessBootstrapRequired,
    TrustedUtcSourceSequenceWitnessConflict,
    TrustedUtcSourceSequenceWitnessIntegrityError,
    TrustedUtcSourceSequenceWitnessUnavailable,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness_service import (
    HTTPSTrustedUtcSourceSequenceCheckpointWitness,
    SQLiteTrustedUtcSourceSequenceCheckpointWitness,
    TrustedUtcSourceSequenceWitnessMtlsAuthorizer,
    TrustedUtcSourceSequenceWitnessMtlsClientIdentity,
    TrustedUtcSourceSequenceWitnessServiceAuthenticationError,
    TrustedUtcSourceSequenceWitnessServiceAuthorizationError,
    TrustedUtcSourceSequenceWitnessServiceRemoteError,
    create_trusted_utc_source_sequence_witness_mtls_http_server,
)

WITNESS_ID = "round139-witness"
KEY_ID = "round139-witness-key"
NAMESPACE = "cnc-cell-round139.synthetic"
ZERO = "0" * 64
ISSUER_ID = "round139-issuer"
SOURCE_ID = "round139-source"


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
        issuer_id=ISSUER_ID,
        issuer_epoch=1,
        issuer_cluster_id="round139-issuer-cluster",
        issuer_key_id="round139-issuer-key",
        issuer_trust_revision=1,
        issuer_public_key_sha256=hashlib.sha256(b"round139-issuer-public").hexdigest(),
        source_id=SOURCE_ID,
        source_authority_id="round139-source-authority",
        source_authority_epoch=1,
        source_cluster_id="round139-source-cluster",
        source_key_id="round139-source-key",
        source_trust_revision=1,
        source_public_key_sha256=hashlib.sha256(b"round139-source-public").hexdigest(),
        source_pin_sha256=hashlib.sha256(b"round139-source-pin").hexdigest(),
        issuer_sequence=issuer_sequence,
        issuer_event_digest=issuer_event_digest,
        issuer_previous_event_digest=issuer_previous_event_digest,
        source_sequence=source_sequence,
        source_attestation_digest=source_attestation_digest,
        source_previous_attestation_digest=source_previous_attestation_digest,
    )


def _successor(previous: TrustedUtcSourceSequenceCheckpoint, marker: str = "next"):
    issuer_digest = hashlib.sha256(f"issuer-event:{marker}".encode()).hexdigest()
    source_digest = hashlib.sha256(f"source-attestation:{marker}".encode()).hexdigest()
    return _checkpoint(
        previous.issuer_sequence + 1,
        previous.source_sequence + 2,
        issuer_event_digest=issuer_digest,
        issuer_previous_event_digest=previous.issuer_event_digest,
        source_attestation_digest=source_digest,
        source_previous_attestation_digest=previous.source_attestation_digest,
    )


class SQLiteTrustedUtcSourceSequenceWitnessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ch17-round139-witness-")
        self.directory = Path(self.temp.name)
        self.database = self.directory / "witness.sqlite3"
        self.key = _key("round139 durable witness key")
        self.witness = self._open()

    def tearDown(self):
        self.temp.cleanup()

    def _open(self, *, database=None, key=None, key_id=KEY_ID):
        return SQLiteTrustedUtcSourceSequenceCheckpointWitness(
            database or self.database,
            witness_id=WITNESS_ID,
            attestation_key_id=key_id,
            attestation_signing_key=key or self.key,
            timeout=5.0,
        )

    def _bootstrap(self, *, witness=None, namespace=NAMESPACE, request_id="round139-bootstrap"):
        cp = _checkpoint()
        if namespace != NAMESPACE:
            cp = TrustedUtcSourceSequenceCheckpoint(
                **{
                    **cp.__dict__,
                    "namespace_id": namespace,
                }
            )
        return (witness or self.witness).initialize(cp, request_id=request_id)

    def test_database_uses_wal_full_sync_and_restrictive_file_mode(self):
        with sqlite3.connect(self.database) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
            self.assertEqual(db.execute("PRAGMA synchronous").fetchone()[0], 2)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
        self.assertEqual(os.stat(self.database).st_mode & 0o777, 0o600)

    def test_explicit_genesis_bootstrap_persists_across_reconstruction(self):
        first = self._bootstrap()
        reopened = self._open()
        self.assertEqual(reopened.read(WITNESS_ID, NAMESPACE), first)
        self.assertEqual(first.sequence, 1)
        self.assertEqual(first.operation, "BOOTSTRAP")
        self.assertEqual(first.checkpoint.issuer_sequence, 0)
        self.assertEqual(first.checkpoint.source_sequence, 0)

    def test_bootstrap_exact_replay_is_idempotent_after_restart(self):
        first = self._bootstrap()
        reopened = self._open()
        replay = reopened.initialize(_checkpoint(), request_id="round139-bootstrap")
        self.assertEqual(replay, first)
        self.assertEqual(reopened.read(WITNESS_ID, NAMESPACE).sequence, 1)

    def test_bootstrap_request_id_reuse_with_changed_checkpoint_is_rejected(self):
        self._bootstrap()
        changed = _checkpoint()
        changed = TrustedUtcSourceSequenceCheckpoint(
            **{**changed.__dict__, "issuer_key_id": "changed-issuer-key"}
        )
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessConflict, "REQUEST_ID_REUSE"
        ):
            self.witness.initialize(changed, request_id="round139-bootstrap")

    def test_namespace_bootstrap_cannot_be_repeated_with_new_request(self):
        self._bootstrap()
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessConflict, "ALREADY_BOOTSTRAPPED"
        ):
            self.witness.initialize(_checkpoint(), request_id="round139-bootstrap-2")

    def test_unbootstrapped_namespace_reads_empty_and_cannot_advance(self):
        self.assertIsNone(self.witness.read(WITNESS_ID, NAMESPACE))
        with self.assertRaises(TrustedUtcSourceSequenceWitnessBootstrapRequired):
            self.witness.advance(
                _successor(_checkpoint()),
                expected_sequence=1,
                expected_record_digest="a" * 64,
                request_id="round139-advance-before-bootstrap",
            )

    def test_advance_persists_record_and_previous_digest_chain(self):
        bootstrap = self._bootstrap()
        cp2 = _successor(bootstrap.checkpoint, "event-2")
        record = self.witness.advance(
            cp2,
            expected_sequence=bootstrap.sequence,
            expected_record_digest=bootstrap.record_digest,
            request_id="round139-advance-1",
        )
        reopened = self._open()
        self.assertEqual(reopened.read(WITNESS_ID, NAMESPACE), record)
        self.assertEqual(record.sequence, 2)
        self.assertEqual(record.previous_record_digest, bootstrap.record_digest)
        self.assertEqual(record.checkpoint, cp2)

    def test_advance_exact_replay_survives_restart(self):
        bootstrap = self._bootstrap()
        cp2 = _successor(bootstrap.checkpoint, "event-2")
        first = self.witness.advance(
            cp2,
            expected_sequence=bootstrap.sequence,
            expected_record_digest=bootstrap.record_digest,
            request_id="round139-advance-replay",
        )
        reopened = self._open()
        replay = reopened.advance(
            cp2,
            expected_sequence=bootstrap.sequence,
            expected_record_digest=bootstrap.record_digest,
            request_id="round139-advance-replay",
        )
        self.assertEqual(replay, first)

    def test_same_request_id_with_different_advance_payload_is_rejected(self):
        bootstrap = self._bootstrap()
        cp2 = _successor(bootstrap.checkpoint, "event-2")
        self.witness.advance(
            cp2,
            expected_sequence=bootstrap.sequence,
            expected_record_digest=bootstrap.record_digest,
            request_id="round139-same-request",
        )
        cp3 = _successor(cp2, "event-3")
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessConflict, "REQUEST_ID_REUSE"
        ):
            self.witness.advance(
                cp3,
                expected_sequence=2,
                expected_record_digest="b" * 64,
                request_id="round139-same-request",
            )

    def test_stale_compare_and_swap_is_rejected_without_mutation(self):
        bootstrap = self._bootstrap()
        cp2 = _successor(bootstrap.checkpoint, "event-2")
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessConflict, "EXPECTED_HEAD_MISMATCH"
        ):
            self.witness.advance(
                cp2,
                expected_sequence=bootstrap.sequence + 1,
                expected_record_digest=bootstrap.record_digest,
                request_id="round139-stale-cas",
            )
        self.assertEqual(self.witness.read(WITNESS_ID, NAMESPACE), bootstrap)

    def test_concurrent_cas_has_exactly_one_winner_across_store_instances(self):
        first_store = self._open()
        second_store = self._open()
        bootstrap = self._bootstrap(witness=first_store)
        checkpoint = _successor(bootstrap.checkpoint, "concurrent-successor")
        barrier = threading.Barrier(2)

        def advance(store, request_id):
            barrier.wait(timeout=3)
            try:
                return ("success", store.advance(
                    checkpoint,
                    expected_sequence=bootstrap.sequence,
                    expected_record_digest=bootstrap.record_digest,
                    request_id=request_id,
                ))
            except TrustedUtcSourceSequenceWitnessConflict as exc:
                return ("conflict", str(exc))

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(
                lambda args: advance(*args),
                [
                    (first_store, "round139-race-a"),
                    (second_store, "round139-race-b"),
                ],
            ))
        self.assertEqual(sum(kind == "success" for kind, _ in results), 1)
        self.assertEqual(sum(kind == "conflict" for kind, _ in results), 1)
        self.assertEqual(self._open().read(WITNESS_ID, NAMESPACE).sequence, 2)

    def test_two_namespaces_have_independent_heads(self):
        first = self._bootstrap(namespace=NAMESPACE, request_id="bootstrap-ns-a")
        namespace_b = "cnc-cell-round139.other"
        second = self._bootstrap(namespace=namespace_b, request_id="bootstrap-ns-b")
        self.assertEqual(first.namespace_id, NAMESPACE)
        self.assertEqual(second.namespace_id, namespace_b)
        self.assertEqual(self.witness.read(WITNESS_ID, NAMESPACE).sequence, 1)
        self.assertEqual(self.witness.read(WITNESS_ID, namespace_b).sequence, 1)

    def test_commit_response_loss_is_reconciled_by_exact_request_after_restart(self):
        self.witness.after_commit_hook = lambda operation: (
            (_ for _ in ()).throw(TimeoutError("lost response"))
            if operation == "BOOTSTRAP" else None
        )
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessUnavailable, "RESPONSE_LOST_AFTER_COMMIT"
        ):
            self._bootstrap()
        self.witness.after_commit_hook = None
        reopened = self._open()
        replay = reopened.initialize(_checkpoint(), request_id="round139-bootstrap")
        self.assertEqual(replay.sequence, 1)
        self.assertEqual(reopened.read(WITNESS_ID, NAMESPACE), replay)

    def test_advance_response_loss_is_reconciled_by_exact_request_after_restart(self):
        bootstrap = self._bootstrap()
        cp2 = _successor(bootstrap.checkpoint, "response-lost")
        self.witness.after_commit_hook = lambda operation: (
            (_ for _ in ()).throw(TimeoutError("lost response"))
            if operation == "ADVANCE" else None
        )
        with self.assertRaises(TrustedUtcSourceSequenceWitnessUnavailable):
            self.witness.advance(
                cp2,
                expected_sequence=1,
                expected_record_digest=bootstrap.record_digest,
                request_id="round139-advance-lost",
            )
        self.witness.after_commit_hook = None
        reopened = self._open()
        replay = reopened.advance(
            cp2,
            expected_sequence=1,
            expected_record_digest=bootstrap.record_digest,
            request_id="round139-advance-lost",
        )
        self.assertEqual(replay.sequence, 2)
        self.assertEqual(reopened.read(WITNESS_ID, NAMESPACE), replay)

    def test_append_only_triggers_reject_record_and_request_mutation(self):
        bootstrap = self._bootstrap()
        db = sqlite3.connect(self.database)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(
                    "UPDATE witness_records SET record_digest=? WHERE namespace_id=? AND sequence=1",
                    ("f" * 64, NAMESPACE),
                )
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(
                    "DELETE FROM witness_requests WHERE namespace_id=?",
                    (NAMESPACE,),
                )
        finally:
            db.close()
        self.assertEqual(self.witness.read(WITNESS_ID, NAMESPACE), bootstrap)

    def test_record_tamper_is_detected_after_trigger_bypass(self):
        self._bootstrap()
        db = sqlite3.connect(self.database)
        try:
            db.execute("DROP TRIGGER witness_records_no_update")
            db.execute(
                "UPDATE witness_records SET record_digest=? WHERE namespace_id=? AND sequence=1",
                ("f" * 64, NAMESPACE),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaises(TrustedUtcSourceSequenceWitnessIntegrityError):
            self.witness.read(WITNESS_ID, NAMESPACE)

    def test_head_tamper_is_detected_against_append_only_record_chain(self):
        self._bootstrap()
        db = sqlite3.connect(self.database)
        try:
            db.execute(
                "UPDATE witness_namespaces SET head_record_digest=? WHERE namespace_id=?",
                ("f" * 64, NAMESPACE),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "HEAD_DOES_NOT_MATCH",
        ):
            self.witness.read(WITNESS_ID, NAMESPACE)

    def test_request_index_tamper_is_detected(self):
        self._bootstrap()
        db = sqlite3.connect(self.database)
        try:
            db.execute("DROP TRIGGER witness_requests_no_update")
            db.execute(
                "UPDATE witness_requests SET request_digest=? WHERE namespace_id=?",
                ("f" * 64, NAMESPACE),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaises(TrustedUtcSourceSequenceWitnessIntegrityError):
            self.witness.read(WITNESS_ID, NAMESPACE)

    def test_database_rejects_a_changed_signing_key_or_key_id(self):
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "PINNED_SIGNER_OR_SCHEMA_DRIFT",
        ):
            self._open(key=_key("different witness key"))
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "PINNED_SIGNER_OR_SCHEMA_DRIFT",
        ):
            self._open(key_id="round139-rotated-key")


    def test_database_rejects_witness_identity_drift(self):
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "PINNED_SIGNER_OR_SCHEMA_DRIFT",
        ):
            SQLiteTrustedUtcSourceSequenceCheckpointWitness(
                self.database,
                witness_id="different-round139-witness",
                attestation_key_id=KEY_ID,
                attestation_signing_key=self.key,
            )

    def test_unknown_database_schema_version_fails_closed(self):
        db = sqlite3.connect(self.database)
        try:
            db.execute("PRAGMA user_version=77")
            db.commit()
        finally:
            db.close()
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "SCHEMA_VERSION_OR_APPLICATION_ID_INVALID",
        ):
            self._open()

    def test_non_file_database_path_is_rejected(self):
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "DURABLE_WITNESS_DATABASE_PATH_REQUIRED",
        ):
            SQLiteTrustedUtcSourceSequenceCheckpointWitness(
                ":memory:",
                witness_id=WITNESS_ID,
                attestation_key_id=KEY_ID,
                attestation_signing_key=self.key,
            )


def _make_ca():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Round139 Test CA")])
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


class TrustedUtcSourceSequenceWitnessMtlsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ch17-round139-mtls-")
        self.directory = Path(self.temp.name)
        self.ca_key, self.ca_cert = _make_ca()
        self.server_key, self.server_cert = _make_leaf(
            self.ca_key, self.ca_cert, "round139-witness.local", server=True
        )
        self.client_key, self.client_cert = _make_leaf(
            self.ca_key, self.ca_cert, "round139-authorized-client"
        )
        self.unknown_key, self.unknown_cert = _make_leaf(
            self.ca_key, self.ca_cert, "round139-unknown-client"
        )
        self.ca_path = self.directory / "ca.pem"
        self.ca_path.write_bytes(self.ca_cert.public_bytes(serialization.Encoding.PEM))
        self.server_cert_path, self.server_key_path = _write_pair(
            self.directory, "server", self.server_key, self.server_cert
        )
        self.client_cert_path, self.client_key_path = _write_pair(
            self.directory, "client", self.client_key, self.client_cert
        )
        self.unknown_cert_path, self.unknown_key_path = _write_pair(
            self.directory, "unknown", self.unknown_key, self.unknown_cert
        )

        self.store_key = _key("round139 mTLS Witness signer")
        self.store = SQLiteTrustedUtcSourceSequenceCheckpointWitness(
            self.directory / "remote-witness.sqlite3",
            witness_id=WITNESS_ID,
            attestation_key_id=KEY_ID,
            attestation_signing_key=self.store_key,
        )
        fingerprint = hashlib.sha256(
            self.client_cert.public_bytes(serialization.Encoding.DER)
        ).hexdigest()
        self.client_identity = TrustedUtcSourceSequenceWitnessMtlsClientIdentity(
            client_id="round139-client",
            certificate_fingerprint_sha256=fingerprint,
            witness_id=WITNESS_ID,
            allowed_namespace_ids=frozenset({NAMESPACE}),
            allowed_operations=frozenset({"read", "initialize", "advance"}),
        )
        self.authorizer = TrustedUtcSourceSequenceWitnessMtlsAuthorizer({
            fingerprint: self.client_identity
        })
        self.server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.server_context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.server_context.verify_mode = ssl.CERT_REQUIRED
        self.server_context.load_cert_chain(
            str(self.server_cert_path), str(self.server_key_path)
        )
        self.server_context.load_verify_locations(cafile=str(self.ca_path))
        self.server = create_trusted_utc_source_sequence_witness_mtls_http_server(
            ("127.0.0.1", 0),
            witness=self.store,
            authorizer=self.authorizer,
            server_ssl_context=self.server_context,
        )
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()
        self.base_url = f"https://127.0.0.1:{self.server.server_address[1]}"
        self.client_context = self._client_context()
        self.remote = self._remote()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.temp.cleanup()

    def _client_context(self, *, cert_path=None, key_path=None, ca_path=None):
        context = ssl.create_default_context(cafile=str(ca_path or self.ca_path))
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        if cert_path is not False and key_path is not False:
            context.load_cert_chain(
                str(cert_path or self.client_cert_path),
                str(key_path or self.client_key_path),
            )
        return context

    def _remote(self, *, public_key=None, context=None):
        return HTTPSTrustedUtcSourceSequenceCheckpointWitness(
            self.base_url,
            witness_id=WITNESS_ID,
            attestation_key_id=KEY_ID,
            attestation_public_key=public_key or self.store.public_key,
            client_ssl_context=context or self.client_context,
            timeout=3.0,
        )

    def test_mtls_client_reads_signed_empty_namespace_receipt(self):
        self.assertIsNone(self.remote.read(WITNESS_ID, NAMESPACE))

    def test_mtls_remote_bootstrap_and_advance_use_signed_nonce_bound_receipts(self):
        bootstrap = self.remote.initialize(
            _checkpoint(), request_id="round139-remote-bootstrap"
        )
        self.assertEqual(bootstrap.sequence, 1)
        cp2 = _successor(bootstrap.checkpoint, "remote-event-2")
        advanced = self.remote.advance(
            cp2,
            expected_sequence=bootstrap.sequence,
            expected_record_digest=bootstrap.record_digest,
            request_id="round139-remote-advance",
        )
        self.assertEqual(advanced.sequence, 2)
        self.assertEqual(
            self.remote.read(WITNESS_ID, NAMESPACE),
            advanced,
        )

    def test_remote_witness_can_be_reconstructed_after_server_store_restart(self):
        bootstrap = self.remote.initialize(
            _checkpoint(), request_id="round139-restart-bootstrap"
        )
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        reopened = SQLiteTrustedUtcSourceSequenceCheckpointWitness(
            self.directory / "remote-witness.sqlite3",
            witness_id=WITNESS_ID,
            attestation_key_id=KEY_ID,
            attestation_signing_key=self.store_key,
        )
        self.store = reopened
        self.server = create_trusted_utc_source_sequence_witness_mtls_http_server(
            ("127.0.0.1", self.server.server_address[1]),
            witness=self.store,
            authorizer=self.authorizer,
            server_ssl_context=self.server_context,
        )
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()
        self.assertEqual(self.remote.read(WITNESS_ID, NAMESPACE), bootstrap)

    def test_remote_anchored_issuer_integration_returns_only_after_remote_cas(self):
        issuer_key = _key("round139 real test issuer")
        source_key = _key("round139 real test source")
        source_pin = TrustedUtcSourceTrustPin(
            source_id="round139-time-source",
            authority_id="round139-time-source-authority",
            authority_epoch=1,
            cluster_id="round139-time-source-cluster",
            key_id="round139-time-source-key",
            trust_revision=1,
            public_key=source_key.public_key().public_bytes(
                serialization.Encoding.Raw,
                serialization.PublicFormat.Raw,
            ),
        )
        source = DeterministicSignedTrustedUtcSource(
            trust_pin=source_pin,
            signing_key=source_key,
            trusted_now_utc="2026-12-02T12:00:00Z",
            valid_until_utc="2026-12-02T12:00:20Z",
        )
        issuer = SQLiteTrustedTimeEvidenceIssuer(
            self.directory / "wrapped-issuer.sqlite3",
            authority_id="round139-wrapped-issuer",
            authority_epoch=1,
            cluster_id="round139-wrapped-cluster",
            key_id="round139-wrapped-key",
            trust_revision=1,
            signing_key=issuer_key,
            trusted_utc_source=source,
            source_trust_pin=source_pin,
            allowed_source_ids={source_pin.source_id},
            allowed_quality_levels={"SYNCHRONIZED"},
            maximum_validity_seconds=20,
        )
        anchored = AnchoredTrustedTimeEvidenceIssuer(
            issuer,
            self.remote,
            witness_id=WITNESS_ID,
            namespace_id=NAMESPACE,
        )
        anchored.bootstrap_witness(request_id="round139-wrapper-bootstrap")
        challenge = {
            "format": "cnc-trusted-time-challenge-v1",
            "request_id": "round139-wrapper-request",
            "nonce": "a" * 64,
            "scope": {"system_id": "cnc-cell-round139", "environment": "synthetic"},
            "audience": "RUNTIME_TRUST_SNAPSHOT_LOAD",
            "maximum_validity_seconds": 20,
        }
        response = anchored.get_time_evidence(challenge)
        from scripts.spare_parts_provider_grant_floor_witness_trusted_time import (
            TrustedTimeEvidenceVerifier,
        )
        verifier = TrustedTimeEvidenceVerifier(
            issuer.trust_pin,
            expected_scope=challenge["scope"],
            maximum_validity_seconds=20,
        )
        wire_challenge = TrustedTimeChallenge(
            request_id=challenge["request_id"],
            nonce=challenge["nonce"],
            system_id=challenge["scope"]["system_id"],
            environment=challenge["scope"]["environment"],
            audience=challenge["audience"],
            maximum_validity_seconds=20,
        )
        self.assertEqual(verifier.verify(response, wire_challenge).sequence, 1)
        remote_head = self.remote.read(WITNESS_ID, NAMESPACE)
        self.assertEqual(remote_head.checkpoint.issuer_sequence, 1)
        self.assertEqual(remote_head.checkpoint.source_sequence, 1)

    def test_unknown_client_certificate_is_rejected(self):
        fingerprint = hashlib.sha256(
            self.unknown_cert.public_bytes(serialization.Encoding.DER)
        ).hexdigest()
        unknown_context = self._client_context(
            cert_path=self.unknown_cert_path,
            key_path=self.unknown_key_path,
        )
        unknown = TrustedUtcSourceSequenceWitnessMtlsClientIdentity(
            client_id="round139-unknown",
            certificate_fingerprint_sha256=fingerprint,
            witness_id=WITNESS_ID,
            allowed_namespace_ids=frozenset({NAMESPACE}),
            allowed_operations=frozenset({"read"}),
        )
        self.authorizer.replace_identities({fingerprint: unknown})
        with self.assertRaises(TrustedUtcSourceSequenceWitnessServiceAuthorizationError):
            self.remote.read(WITNESS_ID, NAMESPACE)

    def test_client_without_certificate_fails_mutual_tls_handshake(self):
        no_cert_context = self._client_context(cert_path=False, key_path=False)
        no_cert = self._remote(context=no_cert_context)
        with self.assertRaises(TrustedUtcSourceSequenceWitnessUnavailable):
            no_cert.read(WITNESS_ID, NAMESPACE)

    def test_namespace_allowlist_is_checked_before_witness_call(self):
        other = "cnc-cell-round139.not-allowed"
        with self.assertRaises(TrustedUtcSourceSequenceWitnessServiceAuthorizationError):
            self.remote.read(WITNESS_ID, other)

    def test_operation_allowlist_blocks_bootstrap_for_read_only_client(self):
        identity = TrustedUtcSourceSequenceWitnessMtlsClientIdentity(
            client_id="round139-read-only",
            certificate_fingerprint_sha256=self.client_identity.certificate_fingerprint_sha256,
            witness_id=WITNESS_ID,
            allowed_namespace_ids=frozenset({NAMESPACE}),
            allowed_operations=frozenset({"read"}),
        )
        self.authorizer.replace_identities({
            identity.certificate_fingerprint_sha256: identity
        })
        with self.assertRaises(TrustedUtcSourceSequenceWitnessServiceAuthorizationError):
            self.remote.initialize(
                _checkpoint(), request_id="round139-read-only-bootstrap"
            )

    def test_certificate_fingerprint_revocation_takes_effect_on_next_request(self):
        changed = TrustedUtcSourceSequenceWitnessMtlsClientIdentity(
            client_id="round139-other-cert",
            certificate_fingerprint_sha256="f" * 64,
            witness_id=WITNESS_ID,
            allowed_namespace_ids=frozenset({NAMESPACE}),
            allowed_operations=frozenset({"read"}),
        )
        self.authorizer.replace_identities({
            changed.certificate_fingerprint_sha256: changed
        })
        with self.assertRaises(TrustedUtcSourceSequenceWitnessServiceAuthorizationError):
            self.remote.read(WITNESS_ID, NAMESPACE)


    def test_server_certificate_chain_is_validated_by_remote_client(self):
        wrong_ca_key, wrong_ca_cert = _make_ca()
        wrong_ca_path = self.directory / "wrong-ca.pem"
        wrong_ca_path.write_bytes(
            wrong_ca_cert.public_bytes(serialization.Encoding.PEM)
        )
        wrong_context = self._client_context(ca_path=wrong_ca_path)
        wrong_pin_client = self._remote(context=wrong_context)
        with self.assertRaises(TrustedUtcSourceSequenceWitnessUnavailable):
            wrong_pin_client.read(WITNESS_ID, NAMESPACE)

    def test_wrong_out_of_band_witness_signing_key_pin_is_rejected(self):
        bad = self._remote(public_key=_key("not the witness signer").public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        ))
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "RECEIPT_SIGNATURE_INVALID",
        ):
            bad.read(WITNESS_ID, NAMESPACE)

    def test_forged_identity_headers_are_rejected(self):
        connection = http.client.HTTPSConnection(
            "127.0.0.1",
            self.server.server_address[1],
            context=self.client_context,
            timeout=3.0,
        )
        try:
            body = (
                b'{"format":"cnc-trusted-utc-source-sequence-witness-request-v1",'
                b'"operation":"read","namespace_id":"' + NAMESPACE.encode() +
                b'","request_nonce":"' + b"1" * 64 + b'"}'
            )
            connection.request(
                "POST",
                "/v1/witness/sequence",
                body=body,
                headers={
                    "Content-Type": "application/json",
                    "Content-Length": str(len(body)),
                    "X-Witness-Id": "attacker-controlled",
                },
            )
            response = connection.getresponse()
            value = response.read()
            self.assertEqual(response.status, 403)
            self.assertIn(b"CLIENT_IDENTITY_HEADER_FORBIDDEN", value)
        finally:
            connection.close()

    def test_only_post_witness_sequence_endpoint_is_supported(self):
        connection = http.client.HTTPSConnection(
            "127.0.0.1",
            self.server.server_address[1],
            context=self.client_context,
            timeout=3.0,
        )
        try:
            connection.request("GET", "/v1/witness/sequence")
            response = connection.getresponse()
            self.assertEqual(response.status, 405)
        finally:
            connection.close()

    def test_receipt_signature_tampering_is_rejected(self):
        original = self.store.sign_receipt

        def sign_altered(body):
            altered = dict(body)
            altered["request_nonce"] = "f" * 64
            return original(altered)

        self.store.sign_receipt = sign_altered
        with self.assertRaisesRegex(
            TrustedUtcSourceSequenceWitnessIntegrityError,
            "RECEIPT_SIGNATURE_INVALID",
        ):
            self.remote.read(WITNESS_ID, NAMESPACE)

    def test_mtls_request_exact_replay_is_durable_and_idempotent(self):
        first = self.remote.initialize(
            _checkpoint(), request_id="round139-http-exact-replay"
        )
        replay = self.remote.initialize(
            _checkpoint(), request_id="round139-http-exact-replay"
        )
        self.assertEqual(first, replay)
        self.assertEqual(self.remote.read(WITNESS_ID, NAMESPACE), first)


if __name__ == "__main__":
    unittest.main()
