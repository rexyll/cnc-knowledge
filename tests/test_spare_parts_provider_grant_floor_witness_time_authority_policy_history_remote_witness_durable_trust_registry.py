from __future__ import annotations

import shutil
import sqlite3
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_durable_trust_registry import (
    CertificateStatusEvidence,
    DurableTrustRegistryConflict,
    DurableTrustRegistryError,
    DurableTrustRegistryIntegrityError,
    DurableTrustRegistryStaleRevision,
    SQLiteRemoteWitnessTrustRegistry,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_mtls_identity import (
    RemoteWitnessMtlsAuthenticationError,
    RemoteWitnessMtlsAuthorizationError,
)


def _client_certificate(common_name: str, *, client_auth: bool = True, is_ca: bool = False) -> bytes:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=2))
        .not_valid_after(now + timedelta(days=2))
        .add_extension(x509.BasicConstraints(ca=is_ca, path_length=0 if is_ca else None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=True,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=is_ca,
                crl_sign=is_ca,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
    )
    usage = ExtendedKeyUsageOID.CLIENT_AUTH if client_auth else ExtendedKeyUsageOID.SERVER_AUTH
    builder = builder.add_extension(x509.ExtendedKeyUsage([usage]), critical=False)
    certificate = builder.sign(key, hashes.SHA256())
    return certificate.public_bytes(serialization.Encoding.DER)



class _TlsSocketStub:
    def __init__(self, certificate_der):
        self.certificate_der = certificate_der
        self.binary_form_requested = False

    def getpeercert(self, *, binary_form=False):
        self.binary_form_requested = binary_form
        return self.certificate_der if binary_form else None


class _StatusProvider:
    def __init__(self, evidence=None, error=None):
        self.evidence = evidence
        self.error = error
        self.calls = 0

    def get_certificate_status(self, certificate_sha256):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.evidence


class DurableRemoteWitnessTrustRegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.database = self.root / "trust-registry.sqlite3"
        self.admins = {"trust-admin"}
        self.registry = SQLiteRemoteWitnessTrustRegistry(
            self.database, admin_principal_ids=self.admins,
        )
        self.cert_a = _client_certificate("client-A")
        self.cert_b = _client_certificate("client-B")
        self.cert_c = _client_certificate("client-C")
        self.witnesses = {"witness-A"}
        self.namespaces = {"namespace-A"}
        self.operations = {"GET_HEAD", "GET_REQUEST", "ADVANCE_CAS"}

    def tearDown(self):
        self.tmp.cleanup()

    def _register(self, certificate=None, *, request_id="register-A", expected=1):
        return self.registry.register_certificate(
            certificate or self.cert_a,
            principal_id="remote-client-A",
            witness_ids=self.witnesses,
            namespace_ids=self.namespaces,
            operations=self.operations,
            actor_principal_id="trust-admin",
            expected_trust_revision=expected,
            request_id=request_id,
        )

    def _authenticate(self, certificate=None, *, now=None, status_provider=None):
        return self.registry.authenticate_peer_certificate_der(
            certificate or self.cert_a,
            witness_id="witness-A",
            namespace_id="namespace-A",
            operation="GET_HEAD",
            now=now,
            status_provider=status_provider,
        )

    def test_register_reopen_and_authenticate_uses_durable_snapshot(self):
        result = self._register()
        self.assertEqual(result.trust_revision, 2)
        self.assertEqual(result.status, "ACTIVE")
        reopened = SQLiteRemoteWitnessTrustRegistry(
            self.database, admin_principal_ids=self.admins,
        )
        principal = reopened.authenticate_peer_certificate_der(
            self.cert_a, witness_id="witness-A",
            namespace_id="namespace-A", operation="GET_HEAD",
        )
        self.assertEqual(principal.principal_id, "remote-client-A")
        self.assertEqual(principal.trust_revision, 2)
        self.assertEqual(reopened.get_binding_status(result.certificate_sha256), "ACTIVE")
        self.assertEqual(len(reopened.audit_events()), 2)
        self.assertEqual(reopened.verify_integrity(), 2)

    def test_admin_scope_and_leaf_client_certificate_are_required(self):
        with self.assertRaisesRegex(DurableTrustRegistryError, "TRUST_REGISTRY_ADMIN_REQUIRED"):
            self.registry.register_certificate(
                self.cert_a, principal_id="remote-client-A",
                witness_ids=self.witnesses, namespace_ids=self.namespaces,
                operations=self.operations, actor_principal_id="ordinary-reader",
                expected_trust_revision=1, request_id="unauthorized-register",
            )
        with self.assertRaises(RemoteWitnessMtlsAuthenticationError):
            self._register(certificate=_client_certificate("ca-cert", is_ca=True))
        with self.assertRaises(RemoteWitnessMtlsAuthenticationError):
            self._register(certificate=_client_certificate("server-only", client_auth=False))
        self.assertEqual(self.registry.trust_revision, 1)

    def test_revision_compare_and_swap_rejects_stale_mutation(self):
        self._register()
        with self.assertRaises(DurableTrustRegistryStaleRevision):
            self.registry.register_certificate(
                self.cert_b, principal_id="remote-client-B",
                witness_ids=self.witnesses, namespace_ids=self.namespaces,
                operations=self.operations, actor_principal_id="trust-admin",
                expected_trust_revision=1, request_id="stale-register",
            )
        self.assertEqual(self.registry.trust_revision, 2)

    def test_idempotent_request_replay_returns_original_result(self):
        first = self._register(request_id="same-register")
        replay = self._register(request_id="same-register", expected=1)
        self.assertEqual(first, replay)
        self.assertEqual(self.registry.trust_revision, 2)
        self.assertEqual(len(self.registry.audit_events()), 2)

    def test_request_id_reuse_with_different_certificate_is_rejected(self):
        self._register(request_id="reused-id")
        with self.assertRaisesRegex(DurableTrustRegistryConflict, "IDEMPOTENCY_KEY_REUSED"):
            self._register(self.cert_b, request_id="reused-id", expected=2)
        self.assertEqual(self.registry.trust_revision, 2)

    def test_rotation_allows_bounded_overlap_then_revokes_old_certificate(self):
        registered = self._register()
        old_fingerprint = registered.certificate_sha256
        rotated = self.registry.rotate_certificate(
            old_fingerprint,
            self.cert_b,
            actor_principal_id="trust-admin",
            expected_trust_revision=2,
            request_id="rotate-with-overlap",
            overlap_seconds=30,
        )
        self.assertEqual(rotated.trust_revision, 3)
        self.assertEqual(self._authenticate().principal_id, "remote-client-A")
        new_principal = self._authenticate(self.cert_b)
        self.assertEqual(new_principal.principal_id, "remote-client-A")
        self.assertEqual(self.registry.get_binding_status(old_fingerprint), "ACTIVE")
        finalized = self.registry.finalize_rotation(
            old_fingerprint,
            actor_principal_id="trust-admin",
            expected_trust_revision=3,
            request_id="finalize-old-cert",
            now=datetime.now(timezone.utc) + timedelta(seconds=31),
        )
        self.assertEqual(finalized.trust_revision, 4)
        with self.assertRaisesRegex(RemoteWitnessMtlsAuthenticationError, "REVOKED_OR_DISABLED"):
            self._authenticate()

    def test_zero_overlap_rotation_revokes_old_certificate_atomically(self):
        self._register()
        old_fingerprint = self.registry.snapshot().bindings[0].certificate_sha256
        self.registry.rotate_certificate(
            old_fingerprint, self.cert_b,
            actor_principal_id="trust-admin", expected_trust_revision=2,
            request_id="rotate-no-overlap", overlap_seconds=0,
        )
        with self.assertRaisesRegex(RemoteWitnessMtlsAuthenticationError, "REVOKED_OR_DISABLED"):
            self._authenticate()
        self.assertEqual(self._authenticate(self.cert_b).principal_id, "remote-client-A")

    def test_revoke_and_disable_are_immediate_and_persisted(self):
        registered = self._register()
        self.registry.disable_certificate(
            registered.certificate_sha256, actor_principal_id="trust-admin",
            expected_trust_revision=2, request_id="disable-A",
        )
        reopened = SQLiteRemoteWitnessTrustRegistry(
            self.database, admin_principal_ids=self.admins,
        )
        self.assertEqual(reopened.get_binding_status(registered.certificate_sha256), "DISABLED")
        with self.assertRaisesRegex(RemoteWitnessMtlsAuthenticationError, "REVOKED_OR_DISABLED"):
            self._authenticate()
        with self.assertRaises(DurableTrustRegistryConflict):
            reopened.revoke_certificate(
                registered.certificate_sha256, actor_principal_id="trust-admin",
                expected_trust_revision=3, request_id="revoke-disabled",
            )

    def test_two_registry_instances_have_one_winner_for_same_revision(self):
        left = self.registry
        right = SQLiteRemoteWitnessTrustRegistry(
            self.database, admin_principal_ids=self.admins,
        )
        barrier = threading.Barrier(2)
        outcomes = []
        result_lock = threading.Lock()

        def write(registry, certificate, request_id):
            barrier.wait(timeout=5)
            try:
                value = registry.register_certificate(
                    certificate, principal_id=request_id,
                    witness_ids=self.witnesses, namespace_ids=self.namespaces,
                    operations=self.operations, actor_principal_id="trust-admin",
                    expected_trust_revision=1, request_id=request_id,
                )
                outcome = ("success", value.trust_revision)
            except DurableTrustRegistryStaleRevision:
                outcome = ("stale", None)
            with result_lock:
                outcomes.append(outcome)

        threads = [
            threading.Thread(target=write, args=(left, self.cert_a, "concurrent-A")),
            threading.Thread(target=write, args=(right, self.cert_b, "concurrent-B")),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertCountEqual([item[0] for item in outcomes], ["success", "stale"])
        self.assertEqual(self.registry.trust_revision, 2)
        self.assertEqual(len(self.registry.snapshot().bindings), 1)

    def test_corrupted_audit_event_fails_closed_on_reopen(self):
        self._register()
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "UPDATE audit_events SET event_json=? WHERE sequence=2",
                ('{"event_type":"FORGED"}',),
            )
        with self.assertRaises(DurableTrustRegistryIntegrityError):
            SQLiteRemoteWitnessTrustRegistry(
                self.database, admin_principal_ids=self.admins,
            )

    def test_independently_pinned_minimum_detects_older_database_restore(self):
        self._register()
        backup_path = self.root / "older-backup.sqlite3"
        with sqlite3.connect(self.database) as source, sqlite3.connect(backup_path) as backup:
            source.backup(backup)
        fingerprint = self.registry.snapshot().bindings[0].certificate_sha256
        self.registry.revoke_certificate(
            fingerprint, actor_principal_id="trust-admin",
            expected_trust_revision=2, request_id="revoke-after-backup",
        )
        restored_path = self.root / "restored.sqlite3"
        shutil.copy2(backup_path, restored_path)
        with self.assertRaisesRegex(DurableTrustRegistryIntegrityError, "TRUST_REVISION_BELOW_PINNED_MINIMUM"):
            SQLiteRemoteWitnessTrustRegistry(
                restored_path, admin_principal_ids=self.admins,
                minimum_trust_revision=3,
            )

    def test_fresh_good_status_is_cached_but_stale_evidence_fails_closed(self):
        self._register()
        now = datetime.now(timezone.utc)
        fingerprint = self.registry.snapshot().bindings[0].certificate_sha256
        good = CertificateStatusEvidence(
            certificate_sha256=fingerprint, status="GOOD",
            this_update=now - timedelta(seconds=5),
            next_update=now + timedelta(seconds=20), source="OCSP",
        )
        provider = _StatusProvider(evidence=good)
        self._authenticate(now=now, status_provider=provider)
        self._authenticate(now=now + timedelta(seconds=1), status_provider=provider)
        self.assertEqual(provider.calls, 1)
        with self.assertRaisesRegex(RemoteWitnessMtlsAuthenticationError, "CERTIFICATE_STATUS_STALE"):
            self._authenticate(now=now + timedelta(seconds=21), status_provider=provider)

    def test_revoked_unknown_and_unavailable_external_status_are_denied(self):
        self._register()
        now = datetime.now(timezone.utc)
        fingerprint = self.registry.snapshot().bindings[0].certificate_sha256
        for status, error in (
            ("REVOKED", "CERTIFICATE_STATUS_REVOKED"),
            ("UNKNOWN", "CERTIFICATE_STATUS_UNKNOWN"),
        ):
            self.registry.status_cache.invalidate(fingerprint)
            provider = _StatusProvider(evidence=CertificateStatusEvidence(
                certificate_sha256=fingerprint, status=status,
                this_update=now - timedelta(seconds=1),
                next_update=now + timedelta(seconds=30), source="CRL",
            ))
            with self.assertRaisesRegex(RemoteWitnessMtlsAuthenticationError, error):
                self._authenticate(now=now, status_provider=provider)
        self.registry.status_cache.invalidate(fingerprint)
        with self.assertRaisesRegex(RemoteWitnessMtlsAuthenticationError, "CERTIFICATE_STATUS_UNAVAILABLE"):
            self._authenticate(
                now=now,
                status_provider=_StatusProvider(error=OSError("status endpoint unavailable")),
            )

    def test_snapshot_and_authentication_reject_wrong_scope(self):
        self._register()
        with self.assertRaisesRegex(RemoteWitnessMtlsAuthorizationError, "WITNESS_NAMESPACE_SCOPE_DENIED"):
            self.registry.authenticate_peer_certificate_der(
                self.cert_a, witness_id="other-witness",
                namespace_id="namespace-A", operation="GET_HEAD",
            )
        with self.assertRaisesRegex(RemoteWitnessMtlsAuthorizationError, "OPERATION_NOT_PERMITTED"):
            self.registry.authenticate_peer_certificate_der(
                self.cert_a, witness_id="witness-A",
                namespace_id="namespace-A", operation="INITIALIZE",
            )

    def test_memory_database_and_invalid_revision_pins_are_rejected(self):
        with self.assertRaisesRegex(DurableTrustRegistryError, "file-backed"):
            SQLiteRemoteWitnessTrustRegistry(
                ":memory:", admin_principal_ids=self.admins,
            )
        with self.assertRaises(DurableTrustRegistryError):
            SQLiteRemoteWitnessTrustRegistry(
                self.root / "other.sqlite3", admin_principal_ids=self.admins,
                minimum_trust_revision=0,
            )


    def test_binding_row_tampering_is_detected_against_latest_audit_state_digest(self):
        self._register()
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "UPDATE certificates SET principal_id=?",
                ("attacker-controlled-principal",),
            )
        with self.assertRaisesRegex(
            DurableTrustRegistryIntegrityError,
            "persisted state digest mismatch",
        ):
            SQLiteRemoteWitnessTrustRegistry(
                self.database, admin_principal_ids=self.admins,
            )

    def test_tls_socket_adapter_reads_peer_der_and_uses_current_durable_snapshot(self):
        self._register()
        tls_socket = _TlsSocketStub(self.cert_a)
        principal = self.registry.authenticate_tls_socket(
            tls_socket,
            witness_id="witness-A",
            namespace_id="namespace-A",
            operation="GET_HEAD",
        )
        self.assertTrue(tls_socket.binary_form_requested)
        self.assertEqual(principal.principal_id, "remote-client-A")
        self.assertEqual(principal.trust_revision, 2)


    def test_idempotency_row_tampering_is_detected_against_latest_audit_state_digest(self):
        self._register()
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "UPDATE idempotency_requests SET result_json=?",
                ("{}",),
            )
        with self.assertRaisesRegex(
            DurableTrustRegistryIntegrityError,
            "persisted state digest mismatch",
        ):
            SQLiteRemoteWitnessTrustRegistry(
                self.database, admin_principal_ids=self.admins,
            )


if __name__ == "__main__":
    unittest.main()
