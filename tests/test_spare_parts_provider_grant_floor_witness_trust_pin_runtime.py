from __future__ import annotations

import base64
import hashlib
import inspect
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
from unittest.mock import Mock, patch

import rfc8785
from cryptography.hazmat.primitives import serialization

from scripts.spare_parts_provider_grant_floor_witness_external_trust_pin_bundle import (
    TrustPinBundleConflict,
    TrustPinBundleIntegrityError,
    TrustPinBundleUnavailable,
)
from scripts.spare_parts_provider_grant_floor_witness_trust_pin_runtime import (
    RuntimeTrustPinSnapshot,
    TrustPinBundleRuntimeConsumer,
    TrustPinBundleRuntimeOperationContext,
)
from scripts.spare_parts_provider_grant_floor_witness_external_floor_authority import (
    RootOfRootsExternalFloorAuthorityTrustPin,
)
from scripts.spare_parts_provider_grant_floor_witness_root_of_roots_service import (
    RootOfRootsTrustPin,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_time import (
    TrustedTimeAuthorityTrustPin,
    TrustedTimeEvidenceClient,
    TrustedTimeEvidenceIntegrityError,
    TrustedTimeEvidenceUnavailable,
)
import test_spare_parts_provider_grant_floor_witness_external_trust_pin_bundle as otr_fixture

TRUSTED_NOW = otr_fixture.TRUSTED_NOW
SCOPE = otr_fixture.SCOPE
_private = otr_fixture._private
_service_pin = otr_fixture._service_pin
_revocation = otr_fixture._revocation


_TIME_EVIDENCE_DOMAIN = b"cnc-trusted-time-evidence-v1\x00"


class _LocalSignedTimeProvider:
    """Deterministic test-only signer; never used as a production time source."""

    def __init__(self, signing_key):
        self.signing_key = signing_key
        self.current_time = TRUSTED_NOW
        self.sequence = 0
        self.requests = []
        self.unavailable = False

    def get_time_evidence(self, challenge):
        if self.unavailable:
            raise RuntimeError("simulated time authority outage")
        self.requests.append(dict(challenge))
        self.sequence += 1
        try:
            trusted = datetime.strptime(
                self.current_time, "%Y-%m-%dT%H:%M:%SZ"
            ).replace(tzinfo=timezone.utc)
            valid_until = (trusted + timedelta(seconds=20)).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
        except (TypeError, ValueError):
            valid_until = "2026-12-01T12:00:20Z"
        scope = challenge["scope"]
        body = {
            "format": "cnc-trusted-time-evidence-v1",
            "authority_id": "round135-time-authority",
            "authority_epoch": 1,
            "cluster_id": "round135-time-cluster",
            "key_id": "time-key-1",
            "trust_revision": 1,
            "request_id": challenge["request_id"],
            "nonce": challenge["nonce"],
            "system_id": scope["system_id"],
            "environment": scope["environment"],
            "audience": challenge["audience"],
            "trusted_now_utc": self.current_time,
            "valid_until_utc": valid_until,
            "sequence": self.sequence,
        }
        import base64
        signature = self.signing_key.sign(
            _TIME_EVIDENCE_DOMAIN + rfc8785.dumps(body)
        )
        return {
            **body,
            "signature_base64": base64.b64encode(signature).decode("ascii"),
        }


class TrustPinBundleRuntimeConsumerTests(unittest.TestCase):
    def setUp(self):
        self.fixture = otr_fixture.OfflineTrustPinBundleTests()
        self.fixture.setUp()
        self.registry = self.fixture.registry
        self.time_private_key = _private("round135-time-authority-signing-key")
        raw_time_public_key = self.time_private_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        self.time_pin = TrustedTimeAuthorityTrustPin(
            authority_id="round135-time-authority",
            authority_epoch=1,
            cluster_id="round135-time-cluster",
            key_id="time-key-1",
            trust_revision=1,
            public_key=raw_time_public_key,
        )
        self.time_provider = _LocalSignedTimeProvider(self.time_private_key)
        self.time_client = self._new_time_client()
        self.consumer = TrustPinBundleRuntimeConsumer(
            self.registry,
            expected_scope=SCOPE,
            trusted_time_client=self.time_client,
        )

    def _new_time_client(self, scope=SCOPE):
        return TrustedTimeEvidenceClient(
            self.time_provider,
            self.time_pin,
            expected_scope=scope,
            maximum_validity_seconds=30,
        )

    def tearDown(self):
        self.fixture.tearDown()

    def _installed_bootstrap(self):
        bundle = self.fixture._first_bundle()
        self.fixture._install(self.registry, bundle)
        return bundle

    def _rotate_both_service_pins(self, first, *, install=True):
        root_key = _private("round133-root-service-key-b")
        authority_key = _private("round133-authority-service-key-b")
        root_pin = _service_pin(
            "ROOT_OF_ROOTS",
            service_id="round132-root-service",
            cluster_id="round132-root-cluster",
            epoch=1,
            key_id="root-key-2",
            trust_revision=2,
            key=root_key,
        )
        authority_pin = _service_pin(
            "EXTERNAL_FLOOR_AUTHORITY",
            service_id="round132-floor-authority",
            cluster_id="round132-floor-cluster",
            epoch=1,
            key_id="floor-key-2",
            trust_revision=2,
            key=authority_key,
        )
        next_bundle = self.fixture._rotation_bundle(
            first,
            root_pin=root_pin,
            authority_pin=authority_pin,
        )
        if install:
            self.fixture._install(self.registry, next_bundle)
        return root_pin, authority_pin, next_bundle

    def test_registry_snapshot_returns_both_pins_and_metadata_from_one_read(self):
        self._installed_bootstrap()
        snapshot = self.registry.get_active_service_pin_snapshot(
            trusted_now_utc=TRUSTED_NOW
        )
        self.assertEqual(
            snapshot["format"],
            "cnc-trust-pin-bundle-runtime-source-snapshot-v1",
        )
        self.assertEqual(snapshot["bundle_sequence"], 1)
        self.assertEqual(set(snapshot["service_pins"]), {
            "ROOT_OF_ROOTS",
            "EXTERNAL_FLOOR_AUTHORITY",
        })
        self.assertEqual(snapshot["service_pins"]["ROOT_OF_ROOTS"]["key_id"], "root-key-1")
        self.assertEqual(snapshot["service_pins"]["EXTERNAL_FLOOR_AUTHORITY"]["key_id"], "floor-key-1")
        self.assertEqual(snapshot["scope"], SCOPE)
        self.assertEqual(snapshot["trusted_now_utc"], TRUSTED_NOW)
        self.assertEqual(snapshot["bundle_digest"], self.registry.get_state()["bundle_digest"])

    def test_runtime_consumer_builds_typed_pair_and_coordinator_from_same_bundle(self):
        self._installed_bootstrap()
        context = self.consumer.build_operation_context(
            object(),
            object(),
        )
        self.assertIsInstance(context.snapshot, RuntimeTrustPinSnapshot)
        self.assertIsInstance(context.snapshot.root_of_roots_pin, RootOfRootsTrustPin)
        self.assertIsInstance(
            context.snapshot.external_floor_authority_pin,
            RootOfRootsExternalFloorAuthorityTrustPin,
        )
        self.assertFalse(hasattr(context, "coordinator"))
        self.assertFalse(hasattr(context, "root_service"))
        self.assertFalse(hasattr(context, "authority"))
        self.assertEqual(context.snapshot.bundle_sequence, 1)
        self.assertEqual(context.snapshot.root_of_roots_pin.key_id, "root-key-1")
        self.assertEqual(context.snapshot.external_floor_authority_pin.key_id, "floor-key-1")

    def test_runtime_consumer_never_uses_a_second_audit_read_for_pin_metadata(self):
        self._installed_bootstrap()
        inner = self.registry

        class AtomicOnlyRegistry:
            def __init__(self):
                self.atomic_reads = 0
                self.audit_reads = 0

            def get_active_service_pin_snapshot(self, *, trusted_now_utc):
                self.atomic_reads += 1
                return inner.get_active_service_pin_snapshot(
                    trusted_now_utc=trusted_now_utc
                )

            def get_state(self):
                self.audit_reads += 1
                raise AssertionError("runtime consumer must not fall back to get_state")

        wrapped = AtomicOnlyRegistry()
        consumer = TrustPinBundleRuntimeConsumer(wrapped, expected_scope=SCOPE, trusted_time_client=self.time_client)
        consumer.load_snapshot()
        self.assertEqual(wrapped.atomic_reads, 1)
        self.assertEqual(wrapped.audit_reads, 0)

    def test_runtime_scope_mismatch_fails_closed(self):
        self._installed_bootstrap()
        consumer = TrustPinBundleRuntimeConsumer(
            self.registry,
            expected_scope={"system_id": "another-system", "environment": "synthetic"},
            trusted_time_client=self._new_time_client(
                scope={"system_id": "another-system", "environment": "synthetic"}
            ),
        )
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "scope"):
            consumer.load_snapshot()

    def test_runtime_consumer_rechecks_base64_and_fingerprint_from_atomic_snapshot(self):
        self._installed_bootstrap()
        inner = self.registry

        class TamperedRegistry:
            def __init__(self, mutation):
                self.mutation = mutation

            def get_active_service_pin_snapshot(self, *, trusted_now_utc):
                result = inner.get_active_service_pin_snapshot(
                    trusted_now_utc=trusted_now_utc
                )
                pin = result["service_pins"]["ROOT_OF_ROOTS"]
                if self.mutation == "fingerprint":
                    pin["public_key_sha256"] = "f" * 64
                elif self.mutation == "malformed_base64":
                    pin["public_key_base64"] = "not base64!"
                else:
                    pin["public_key_base64"] = base64.b64encode(b"short").decode("ascii")
                return result

        for mutation, expected in (
            ("fingerprint", "fingerprint mismatch"),
            ("malformed_base64", "base64 is invalid"),
            ("wrong_length", "canonical 32-byte Ed25519 data"),
        ):
            with self.subTest(mutation=mutation):
                consumer = TrustPinBundleRuntimeConsumer(
                    TamperedRegistry(mutation),
                    expected_scope=SCOPE,
                    trusted_time_client=self.time_client,
                )
                with self.assertRaisesRegex(TrustPinBundleIntegrityError, expected):
                    consumer.load_snapshot()

    def test_snapshot_and_operation_context_fail_closed_after_expiry(self):
        self._installed_bootstrap()
        coordinator = Mock()
        with patch(
            "scripts.spare_parts_provider_grant_floor_witness_trust_pin_runtime."
            "RootOfRootsExternalFloorAuthorityCoordinator",
            return_value=coordinator,
        ):
            context = self.consumer.build_operation_context(object(), object())
        self.time_provider.current_time = "2026-12-02T11:00:00Z"
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "expired"):
            context.advance_from_root_receipt(
                {"format": "root-receipt-v1"},
                authority_request_id="expired-snapshot-advance",
                authority_nonce="a" * 64,
                floor_read_nonce="b" * 64,
                authority_recovery_nonce="c" * 64,
            )
        coordinator.advance_from_root_receipt.assert_not_called()
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "expired"):
            self.consumer.load_snapshot()

    def test_bundle_rotation_changes_both_pins_as_one_new_context_and_preserves_old_snapshot(self):
        first = self._installed_bootstrap()
        old_context = self.consumer.build_operation_context(
            object(), object()
        )
        new_root, new_authority, _ = self._rotate_both_service_pins(first)
        new_context = self.consumer.build_operation_context(
            object(), object()
        )

        self.assertEqual(old_context.snapshot.bundle_sequence, 1)
        self.assertEqual(old_context.snapshot.root_of_roots_pin.key_id, "root-key-1")
        self.assertEqual(old_context.snapshot.external_floor_authority_pin.key_id, "floor-key-1")
        self.assertEqual(new_context.snapshot.bundle_sequence, 2)
        self.assertEqual(new_context.snapshot.root_of_roots_pin.key_id, "root-key-2")
        self.assertEqual(new_context.snapshot.external_floor_authority_pin.key_id, "floor-key-2")
        self.assertEqual(
            new_context.snapshot.root_of_roots_pin.public_key,
            base64.b64decode(new_root["public_key_base64"]),
        )
        self.assertEqual(
            new_context.snapshot.external_floor_authority_pin.public_key,
            base64.b64decode(new_authority["public_key_base64"]),
        )
        self.assertNotEqual(old_context.snapshot.snapshot_digest, new_context.snapshot.snapshot_digest)

    def test_runtime_snapshot_is_immutable(self):
        self._installed_bootstrap()
        snapshot = self.consumer.load_snapshot()
        with self.assertRaises(FrozenInstanceError):
            snapshot.bundle_sequence = 7

    def test_concurrent_runtime_readers_never_observe_mixed_bundle_pair(self):
        first = self._installed_bootstrap()
        next_root, next_authority, next_bundle = self._rotate_both_service_pins(
            first, install=False
        )
        old_pair = ("root-key-1", "floor-key-1", 1)
        new_pair = (next_root["key_id"], next_authority["key_id"], 2)
        reader_started = threading.Event()
        writer_committed = threading.Event()

        def reader():
            observations = []
            initial = self.registry.get_active_service_pin_snapshot(
                trusted_now_utc=TRUSTED_NOW
            )
            observations.append((
                initial["service_pins"]["ROOT_OF_ROOTS"]["key_id"],
                initial["service_pins"]["EXTERNAL_FLOOR_AUTHORITY"]["key_id"],
                initial["bundle_sequence"],
            ))
            reader_started.set()
            while not writer_committed.is_set():
                raw = self.registry.get_active_service_pin_snapshot(
                    trusted_now_utc=TRUSTED_NOW
                )
                observations.append((
                    raw["service_pins"]["ROOT_OF_ROOTS"]["key_id"],
                    raw["service_pins"]["EXTERNAL_FLOOR_AUTHORITY"]["key_id"],
                    raw["bundle_sequence"],
                ))
            final = self.registry.get_active_service_pin_snapshot(
                trusted_now_utc=TRUSTED_NOW
            )
            observations.append((
                final["service_pins"]["ROOT_OF_ROOTS"]["key_id"],
                final["service_pins"]["EXTERNAL_FLOOR_AUTHORITY"]["key_id"],
                final["bundle_sequence"],
            ))
            return observations

        def writer():
            if not reader_started.wait(timeout=5):
                raise AssertionError("reader did not start before writer")
            self.fixture._install(self.registry, next_bundle)
            writer_committed.set()

        with ThreadPoolExecutor(max_workers=2) as pool:
            read_future = pool.submit(reader)
            write_future = pool.submit(writer)
            write_future.result()
            observations = read_future.result()

        self.assertIn(old_pair, observations)
        self.assertIn(new_pair, observations)
        self.assertTrue(set(observations).issubset({old_pair, new_pair}))


    def test_runtime_consumer_rejects_duplicate_service_identity_or_public_key(self):
        self._installed_bootstrap()
        inner = self.registry

        class MutatedRegistry:
            def __init__(self, mutation):
                self.mutation = mutation

            def get_active_service_pin_snapshot(self, *, trusted_now_utc):
                result = inner.get_active_service_pin_snapshot(
                    trusted_now_utc=trusted_now_utc
                )
                root = result["service_pins"]["ROOT_OF_ROOTS"]
                authority = result["service_pins"]["EXTERNAL_FLOOR_AUTHORITY"]
                if self.mutation == "service_id":
                    authority["service_id"] = root["service_id"]
                else:
                    authority["public_key_base64"] = root["public_key_base64"]
                    authority["public_key_sha256"] = root["public_key_sha256"]
                return result

        for mutation, expected in (
            ("service_id", "service IDs must be distinct"),
            ("public_key", "public-key fingerprints must be distinct"),
        ):
            with self.subTest(mutation=mutation):
                consumer = TrustPinBundleRuntimeConsumer(
                    MutatedRegistry(mutation),
                    expected_scope=SCOPE,
                    trusted_time_client=self.time_client,
                )
                with self.assertRaisesRegex(TrustPinBundleIntegrityError, expected):
                    consumer.load_snapshot()

    def test_runtime_consumer_requires_exactly_one_pin_for_each_service_role(self):
        self._installed_bootstrap()
        inner = self.registry

        class MissingAuthorityRegistry:
            def get_active_service_pin_snapshot(self, *, trusted_now_utc):
                result = inner.get_active_service_pin_snapshot(
                    trusted_now_utc=trusted_now_utc
                )
                result["service_pins"].pop("EXTERNAL_FLOOR_AUTHORITY")
                return result

        consumer = TrustPinBundleRuntimeConsumer(
            MissingAuthorityRegistry(),
            expected_scope=SCOPE,
            trusted_time_client=self.time_client,
        )
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "both distinct service roles"):
            consumer.load_snapshot()

    def test_runtime_snapshot_reconstructs_same_typed_pair_after_registry_restart(self):
        self._installed_bootstrap()
        first = self.consumer.load_snapshot()
        reopened = self.fixture._new_registry()
        consumer = TrustPinBundleRuntimeConsumer(reopened, expected_scope=SCOPE, trusted_time_client=self.time_client)
        after_restart = consumer.load_snapshot()
        self.assertEqual(first.bundle_sequence, after_restart.bundle_sequence)
        self.assertEqual(first.bundle_digest, after_restart.bundle_digest)
        self.assertEqual(first.snapshot_digest, after_restart.snapshot_digest)
        self.assertEqual(first.root_of_roots_pin, after_restart.root_of_roots_pin)
        self.assertEqual(
            first.external_floor_authority_pin,
            after_restart.external_floor_authority_pin,
        )

    def test_runtime_snapshot_digest_binds_bundle_metadata_and_both_service_pins(self):
        first_bundle = self._installed_bootstrap()
        first = self.consumer.load_snapshot()
        self._rotate_both_service_pins(first_bundle)
        second = self.consumer.load_snapshot()
        self.assertNotEqual(first.snapshot_digest, second.snapshot_digest)
        self.assertNotEqual(first.bundle_digest, second.bundle_digest)
        self.assertNotEqual(
            first.root_of_roots_pin.public_key,
            second.root_of_roots_pin.public_key,
        )
        self.assertNotEqual(
            first.external_floor_authority_pin.public_key,
            second.external_floor_authority_pin.public_key,
        )


    def test_runtime_consumer_rejects_a_bundle_before_not_before(self):
        self._installed_bootstrap()
        self.time_provider.current_time = "2026-12-01T10:59:59Z"
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "not yet valid"):
            self.consumer.load_snapshot()

    def test_new_runtime_context_after_emergency_revocation_excludes_old_service_key(self):
        first = self._installed_bootstrap()
        replacement_key = _private("round133-root-emergency-replacement")
        replacement_pin = _service_pin(
            "ROOT_OF_ROOTS",
            service_id="round132-root-service",
            cluster_id="round132-root-cluster",
            epoch=2,
            key_id="root-key-emergency",
            trust_revision=2,
            key=replacement_key,
        )
        emergency_bundle = self.fixture._rotation_bundle(
            first,
            root_pin=replacement_pin,
            kind="EMERGENCY_REVOCATION",
            revocations=[_revocation(self.fixture.root_pin)],
        )
        self.fixture._install(self.registry, emergency_bundle)

        context = self.consumer.build_operation_context(
            object(), object()
        )
        self.assertEqual(context.snapshot.bundle_sequence, 2)
        self.assertEqual(context.snapshot.root_of_roots_pin.key_id, "root-key-emergency")
        self.assertEqual(
            context.snapshot.root_of_roots_pin.public_key,
            base64.b64decode(replacement_pin["public_key_base64"]),
        )
        self.assertNotEqual(
            context.snapshot.root_of_roots_pin.public_key,
            base64.b64decode(self.fixture.root_pin["public_key_base64"]),
        )
        self.assertEqual(context.snapshot.external_floor_authority_pin.key_id, "floor-key-1")


    def test_runtime_snapshot_rejects_tampered_bundle_and_root_metadata(self):
        self._installed_bootstrap()
        snapshot = self.consumer.load_snapshot()
        mutations = (
            {"bundle_sequence": 2},
            {"bundle_digest": "f" * 64},
            {"root_set_revision": snapshot.root_set_revision + 1},
            {"root_set_digest": "e" * 64},
            {"system_id": "another-system"},
            {"environment": "production"},
        )
        for changed in mutations:
            with self.subTest(changed=changed):
                with self.assertRaisesRegex(TrustPinBundleIntegrityError, "snapshot digest mismatch"):
                    RuntimeTrustPinSnapshot(
                        **{
                            **snapshot.__dict__,
                            **changed,
                        }
                    )

    def test_corrupt_or_unavailable_registry_fails_closed_without_audit_fallback(self):
        self._installed_bootstrap()

        class UnavailableRegistry:
            def get_active_service_pin_snapshot(self, *, trusted_now_utc):
                raise TrustPinBundleUnavailable("simulated registry outage")

            def get_state(self):
                raise AssertionError("runtime consumer must never use audit state as fallback")

        unavailable = TrustPinBundleRuntimeConsumer(
            UnavailableRegistry(),
            expected_scope=SCOPE,
            trusted_time_client=self.time_client,
        )
        with self.assertRaises(TrustPinBundleUnavailable):
            unavailable.load_snapshot()

        # Corrupt a replayed event after dropping the local append-only trigger.
        db = sqlite3.connect(self.fixture.database)
        try:
            db.execute("DROP TRIGGER otr_events_no_update")
            db.execute(
                "UPDATE otr_registry_events SET event_json=? WHERE event_sequence=1",
                (b"{}",),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaises(TrustPinBundleIntegrityError):
            self.consumer.load_snapshot()

    def test_two_bundle_installers_race_on_one_registry_head_while_runtime_readers_observe_atomic_pairs(self):
        first = self._installed_bootstrap()
        state = self.registry.get_state()
        expected_sequence = state["event_sequence"]
        expected_digest = state["event_digest"]

        root_a = _service_pin(
            "ROOT_OF_ROOTS", service_id="round132-root-service",
            cluster_id="round132-root-cluster", epoch=1,
            key_id="root-key-race-a", trust_revision=2,
            key=_private("round133-race-a-root"),
        )
        authority_a = _service_pin(
            "EXTERNAL_FLOOR_AUTHORITY", service_id="round132-floor-authority",
            cluster_id="round132-floor-cluster", epoch=1,
            key_id="floor-key-race-a", trust_revision=2,
            key=_private("round133-race-a-authority"),
        )
        root_b = _service_pin(
            "ROOT_OF_ROOTS", service_id="round132-root-service",
            cluster_id="round132-root-cluster", epoch=1,
            key_id="root-key-race-b", trust_revision=2,
            key=_private("round133-race-b-root"),
        )
        authority_b = _service_pin(
            "EXTERNAL_FLOOR_AUTHORITY", service_id="round132-floor-authority",
            cluster_id="round132-floor-cluster", epoch=1,
            key_id="floor-key-race-b", trust_revision=2,
            key=_private("round133-race-b-authority"),
        )
        bundle_a = self.fixture._rotation_bundle(
            first, root_pin=root_a, authority_pin=authority_a
        )
        bundle_b = self.fixture._rotation_bundle(
            first, root_pin=root_b, authority_pin=authority_b
        )
        barrier = threading.Barrier(3)
        writer_done = threading.Event()

        expected_pairs = {
            ("root-key-1", "floor-key-1", 1),
            ("root-key-race-a", "floor-key-race-a", 2),
            ("root-key-race-b", "floor-key-race-b", 2),
        }

        def install(bundle):
            barrier.wait()
            try:
                result = self.registry.install_bundle(
                    bundle,
                    trusted_now_utc=TRUSTED_NOW,
                    expected_event_sequence=expected_sequence,
                    expected_event_digest=expected_digest,
                )
                return ("INSTALLED", result)
            except TrustPinBundleConflict:
                return ("CONFLICT", None)

        def observe():
            observations = []
            barrier.wait()
            for _ in range(24):
                raw = self.registry.get_active_service_pin_snapshot(
                    trusted_now_utc=TRUSTED_NOW
                )
                observations.append((
                    raw["service_pins"]["ROOT_OF_ROOTS"]["key_id"],
                    raw["service_pins"]["EXTERNAL_FLOOR_AUTHORITY"]["key_id"],
                    raw["bundle_sequence"],
                ))
            writer_done.set()
            return observations

        with ThreadPoolExecutor(max_workers=3) as pool:
            fa = pool.submit(install, bundle_a)
            fb = pool.submit(install, bundle_b)
            reader = pool.submit(observe)
            outcomes = [fa.result(timeout=10), fb.result(timeout=10)]
            observations = reader.result(timeout=10)

        self.assertEqual(sorted(x[0] for x in outcomes), ["CONFLICT", "INSTALLED"])
        self.assertTrue(observations)
        self.assertTrue(set(observations).issubset(expected_pairs))
        final = self.registry.get_active_service_pin_snapshot(
            trusted_now_utc=TRUSTED_NOW
        )
        final_pair = (
            final["service_pins"]["ROOT_OF_ROOTS"]["key_id"],
            final["service_pins"]["EXTERNAL_FLOOR_AUTHORITY"]["key_id"],
            final["bundle_sequence"],
        )
        self.assertIn(final_pair, expected_pairs - {("root-key-1", "floor-key-1", 1)})


    def test_guarded_context_fetches_fresh_signed_evidence_for_each_entrypoint(self):
        self._installed_bootstrap()
        coordinator = Mock()
        with patch(
            "scripts.spare_parts_provider_grant_floor_witness_trust_pin_runtime."
            "RootOfRootsExternalFloorAuthorityCoordinator",
            return_value=coordinator,
        ):
            context = self.consumer.build_operation_context(object(), object())

        for method in (
            context.advance_from_root_receipt,
            context.recover_and_advance_from_root_request,
            context.catch_up_from_root_service,
        ):
            self.assertNotIn("trusted_now_utc", inspect.signature(method).parameters)

        baseline = len(self.time_provider.requests)
        context.advance_from_root_receipt(
            {"format": "root-receipt-v1"},
            authority_request_id="fresh-time-advance",
            authority_nonce="4" * 64,
            floor_read_nonce="5" * 64,
            authority_recovery_nonce="6" * 64,
        )
        context.recover_and_advance_from_root_request(
            witness_id="time-witness",
            namespace_id="time-namespace",
            namespace_generation="time-generation",
            root_request_id="root-request-time",
            root_request_digest="a" * 64,
            root_recovery_nonce="b" * 64,
            authority_request_id="fresh-time-recover",
            authority_nonce="c" * 64,
            floor_read_nonce="d" * 64,
            authority_recovery_nonce="e" * 64,
        )
        context.catch_up_from_root_service(
            witness_id="time-witness",
            namespace_id="time-namespace",
            namespace_generation="time-generation",
            floor_read_nonce="f" * 64,
        )
        new_requests = self.time_provider.requests[baseline:]
        self.assertEqual(len(new_requests), 3)
        self.assertEqual(
            [x["audience"] for x in new_requests],
            ["ROOT_FLOOR_ADVANCE", "ROOT_FLOOR_RECOVER", "ROOT_FLOOR_CATCH_UP"],
        )
        self.assertEqual(len({x["nonce"] for x in new_requests}), 3)
        self.assertEqual(len({x["request_id"] for x in new_requests}), 3)
        coordinator.advance_from_root_receipt.assert_called_once()
        coordinator.recover_and_advance_from_root_request.assert_called_once()
        coordinator.catch_up_from_root_service.assert_called_once()

    def test_expired_context_blocks_all_three_operations_before_coordinator_side_effects(self):
        self._installed_bootstrap()
        coordinator = Mock()
        with patch(
            "scripts.spare_parts_provider_grant_floor_witness_trust_pin_runtime."
            "RootOfRootsExternalFloorAuthorityCoordinator",
            return_value=coordinator,
        ):
            context = self.consumer.build_operation_context(
                object(), object()
            )
        self.time_provider.current_time = "2026-12-02T11:00:00Z"
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "expired"):
            context.advance_from_root_receipt(
                {"format": "root-receipt"},
                authority_request_id="guarded-advance",
                authority_nonce="a" * 64,
                floor_read_nonce="b" * 64,
                authority_recovery_nonce="c" * 64,
            )
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "expired"):
            context.recover_and_advance_from_root_request(
                witness_id="witness-guard",
                namespace_id="namespace-guard",
                namespace_generation="generation-guard",
                root_request_id="root-request-guard",
                root_request_digest="d" * 64,
                root_recovery_nonce="e" * 64,
                authority_request_id="guarded-recover",
                authority_nonce="f" * 64,
                floor_read_nonce="1" * 64,
                authority_recovery_nonce="2" * 64,
            )
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "expired"):
            context.catch_up_from_root_service(
                witness_id="witness-guard",
                namespace_id="namespace-guard",
                namespace_generation="generation-guard",
                floor_read_nonce="3" * 64,
            )
        coordinator.advance_from_root_receipt.assert_not_called()
        coordinator.recover_and_advance_from_root_request.assert_not_called()
        coordinator.catch_up_from_root_service.assert_not_called()

    def test_time_provider_unavailable_blocks_all_guarded_operations_before_coordinator_dispatch(self):
        self._installed_bootstrap()
        coordinator = Mock()
        with patch(
            "scripts.spare_parts_provider_grant_floor_witness_trust_pin_runtime."
            "RootOfRootsExternalFloorAuthorityCoordinator",
            return_value=coordinator,
        ):
            context = self.consumer.build_operation_context(object(), object())

        request_count = len(self.time_provider.requests)
        self.time_provider.unavailable = True

        with self.assertRaises(TrustedTimeEvidenceUnavailable):
            context.advance_from_root_receipt(
                {"format": "root-receipt-v1"},
                authority_request_id="time-provider-down-advance",
                authority_nonce="1" * 64,
                floor_read_nonce="2" * 64,
                authority_recovery_nonce="3" * 64,
            )
        with self.assertRaises(TrustedTimeEvidenceUnavailable):
            context.recover_and_advance_from_root_request(
                witness_id="time-witness",
                namespace_id="time-namespace",
                namespace_generation="time-generation",
                root_request_id="time-root-request",
                root_request_digest="a" * 64,
                root_recovery_nonce="b" * 64,
                authority_request_id="time-provider-down-recover",
                authority_nonce="4" * 64,
                floor_read_nonce="5" * 64,
                authority_recovery_nonce="6" * 64,
            )
        with self.assertRaises(TrustedTimeEvidenceUnavailable):
            context.catch_up_from_root_service(
                witness_id="time-witness",
                namespace_id="time-namespace",
                namespace_generation="time-generation",
                floor_read_nonce="7" * 64,
            )

        self.assertEqual(len(self.time_provider.requests), request_count)
        coordinator.advance_from_root_receipt.assert_not_called()
        coordinator.recover_and_advance_from_root_request.assert_not_called()
        coordinator.catch_up_from_root_service.assert_not_called()

    def test_valid_guarded_operation_delegates_once_with_the_original_arguments(self):
        self._installed_bootstrap()
        coordinator = Mock()
        expected = object()
        coordinator.advance_from_root_receipt.return_value = expected
        with patch(
            "scripts.spare_parts_provider_grant_floor_witness_trust_pin_runtime."
            "RootOfRootsExternalFloorAuthorityCoordinator",
            return_value=coordinator,
        ):
            context = self.consumer.build_operation_context(
                object(), object()
            )
        receipt = {"format": "root-receipt-v1"}
        actual = context.advance_from_root_receipt(
            receipt,
            authority_request_id="guarded-valid-advance",
            authority_nonce="4" * 64,
            floor_read_nonce="5" * 64,
            authority_recovery_nonce="6" * 64,
        )
        self.assertIs(actual, expected)
        coordinator.advance_from_root_receipt.assert_called_once_with(
            receipt,
            authority_request_id="guarded-valid-advance",
            authority_nonce="4" * 64,
            floor_read_nonce="5" * 64,
            authority_recovery_nonce="6" * 64,
            minimum_floor=None,
        )

    def test_all_guarded_entrypoints_reject_noncanonical_time_before_dispatch(self):
        self._installed_bootstrap()
        coordinator = Mock()
        with patch(
            "scripts.spare_parts_provider_grant_floor_witness_trust_pin_runtime."
            "RootOfRootsExternalFloorAuthorityCoordinator",
            return_value=coordinator,
        ):
            context = self.consumer.build_operation_context(
                object(), object()
            )
        self.time_provider.current_time = "2026-12-01T12:00:00+00:00"
        with self.assertRaisesRegex(TrustedTimeEvidenceIntegrityError, "canonical UTC"):
            context.advance_from_root_receipt(
                {"format": "root-receipt-v1"},
                authority_request_id="guarded-invalid-time",
                authority_nonce="7" * 64,
                floor_read_nonce="8" * 64,
                authority_recovery_nonce="9" * 64,
            )
        coordinator.advance_from_root_receipt.assert_not_called()

    def test_old_context_retains_captured_pair_but_cannot_start_operation_after_rotation_expiry(self):
        first = self._installed_bootstrap()
        coordinator = Mock()
        with patch(
            "scripts.spare_parts_provider_grant_floor_witness_trust_pin_runtime."
            "RootOfRootsExternalFloorAuthorityCoordinator",
            return_value=coordinator,
        ):
            old_context = self.consumer.build_operation_context(
                object(), object()
            )
        old_digest = old_context.snapshot.snapshot_digest
        self._rotate_both_service_pins(first)
        fresh = self.consumer.load_snapshot()
        self.assertEqual(old_context.snapshot.snapshot_digest, old_digest)
        self.assertEqual(old_context.snapshot.root_of_roots_pin.key_id, "root-key-1")
        self.assertEqual(old_context.snapshot.external_floor_authority_pin.key_id, "floor-key-1")
        self.assertEqual(fresh.root_of_roots_pin.key_id, "root-key-2")
        self.assertEqual(fresh.external_floor_authority_pin.key_id, "floor-key-2")
        self.time_provider.current_time = "2026-12-02T11:00:00Z"
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "expired"):
            old_context.catch_up_from_root_service(
                witness_id="witness-guard",
                namespace_id="runtime-namespace",
                namespace_generation="generation-guard",
                floor_read_nonce="a" * 64,
            )
        coordinator.catch_up_from_root_service.assert_not_called()

    def test_operation_context_does_not_forward_unknown_coordinator_attributes(self):
        self._installed_bootstrap()
        coordinator = Mock()
        with patch(
            "scripts.spare_parts_provider_grant_floor_witness_trust_pin_runtime."
            "RootOfRootsExternalFloorAuthorityCoordinator",
            return_value=coordinator,
        ):
            context = self.consumer.build_operation_context(
                object(), object()
            )
        self.assertFalse(hasattr(context, "coordinator"))
        self.assertFalse(hasattr(context, "get_head"))
        self.assertFalse(hasattr(context, "initialize_floor"))
        with self.assertRaises(AttributeError):
            _ = context.coordinator



if __name__ == "__main__":
    unittest.main()
