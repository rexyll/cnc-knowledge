from __future__ import annotations

import hashlib
import shutil
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_trusted_time import (
    TrustedTimeAuthorityTrustPin,
    TrustedTimeEvidenceReplayError,
    TrustedTimeEvidenceVerifier,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_time_issuer import (
    SQLiteTrustedTimeEvidenceIssuer,
    TrustedTimeIssuerConflict,
    TrustedTimeIssuerError,
    TrustedTimeIssuerIntegrityError,
    TrustedTimeIssuerUnavailable,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_attestation import (
    TrustedUtcSourceChallenge,
    TrustedUtcSourceTrustPin,
    sign_trusted_utc_source_attestation,
)


AUTHORITY_ID = "round136-time-issuer"
CLUSTER_ID = "round136-time-cluster"
KEY_ID = "round136-time-key"
SCOPE = {"system_id": "cnc-cell-round136", "environment": "synthetic"}
SOURCE_ID = "disciplined-clock-a"
QUALITY = "SYNCHRONIZED"
TRUSTED_NOW = "2026-12-02T12:00:00Z"
SOURCE_VALID_UNTIL = "2026-12-02T12:00:20Z"


def _key(seed: str = "round136-time-issuer-private-key") -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(seed.encode()).digest())


def _public_bytes(key: Ed25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )


class DeterministicTrustedUtcSource:
    def __init__(
        self,
        *,
        trust_pin,
        signing_key,
        trusted_now=TRUSTED_NOW,
        valid_until=SOURCE_VALID_UNTIL,
        quality=QUALITY,
        source_id=None,
    ):
        self.trust_pin = trust_pin
        self.signing_key = signing_key
        self.trusted_now = trusted_now
        self.valid_until = valid_until
        self.quality = quality
        self.source_id = source_id or trust_pin.source_id
        self.calls = 0
        self.unavailable = False
        self.sequence_override = None
        self.sequence_delta = 1
        self._sequence = 0
        self._lock = threading.Lock()

    def get_trusted_time(self, challenge):
        with self._lock:
            self.calls += 1
            if self.sequence_override is None:
                self._sequence += self.sequence_delta
                sequence = self._sequence
            else:
                sequence = self.sequence_override
        if self.unavailable:
            raise RuntimeError("trusted UTC source unavailable")
        parsed = TrustedUtcSourceChallenge.from_wire(challenge)
        if self.source_id != self.trust_pin.source_id:
            # This fixture can still sign an identity different from the pinned
            # source only when the test supplies a matching alternate trust pin.
            raise RuntimeError("fixture source identity differs from its trust pin")
        return sign_trusted_utc_source_attestation(
            parsed,
            trust_pin=self.trust_pin,
            signing_key=self.signing_key,
            source_sequence=sequence,
            quality_level=self.quality,
            trusted_now_utc=self.trusted_now,
            valid_until_utc=self.valid_until,
        )

class TrustedTimeIssuerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.database = self.directory / "trusted-time-issuer.sqlite3"
        self.private_key = _key()
        self.source_private_key = _key("round137-deterministic-source-key")
        self.source_trust_pin = TrustedUtcSourceTrustPin(
            source_id=SOURCE_ID,
            authority_id="round137-source-authority",
            authority_epoch=1,
            cluster_id="round137-source-cluster",
            key_id="round137-source-key",
            trust_revision=1,
            public_key=_public_bytes(self.source_private_key),
        )
        self.source = DeterministicTrustedUtcSource(
            trust_pin=self.source_trust_pin,
            signing_key=self.source_private_key,
        )
        self.issuer = self._new_issuer(self.database)

    def tearDown(self):
        self.temp.cleanup()

    def _new_issuer(
        self,
        database,
        *,
        key=None,
        source=None,
        source_trust_pin=None,
        authority_id=AUTHORITY_ID,
        allowed_source_ids=None,
        allowed_quality_levels=None,
        maximum_validity_seconds=30,
        timeout=5.0,
    ):
        return SQLiteTrustedTimeEvidenceIssuer(
            database,
            authority_id=authority_id,
            authority_epoch=1,
            cluster_id=CLUSTER_ID,
            key_id=KEY_ID,
            trust_revision=1,
            signing_key=key or self.private_key,
            trusted_utc_source=source or self.source,
            source_trust_pin=source_trust_pin or self.source_trust_pin,
            allowed_source_ids=allowed_source_ids or {SOURCE_ID},
            allowed_quality_levels=allowed_quality_levels or {QUALITY},
            maximum_validity_seconds=maximum_validity_seconds,
            timeout=timeout,
        )

    def _challenge(
        self,
        request_id="round136-request-1",
        nonce="a" * 64,
        *,
        system_id=SCOPE["system_id"],
        environment=SCOPE["environment"],
        audience="RUNTIME_TRUST_SNAPSHOT_LOAD",
        maximum_validity_seconds=30,
    ):
        return {
            "format": "cnc-trusted-time-challenge-v1",
            "request_id": request_id,
            "nonce": nonce,
            "scope": {
                "system_id": system_id,
                "environment": environment,
            },
            "audience": audience,
            "maximum_validity_seconds": maximum_validity_seconds,
        }

    def _verify(self, response, *, expected_sequence=1, scope=None):
        verifier = TrustedTimeEvidenceVerifier(
            self.issuer.trust_pin,
            expected_scope=scope or SCOPE,
            maximum_validity_seconds=30,
        )
        from scripts.spare_parts_provider_grant_floor_witness_trusted_time import (
            TrustedTimeChallenge,
        )
        wire = response
        challenge = TrustedTimeChallenge(
            request_id=wire["request_id"],
            nonce=wire["nonce"],
            system_id=wire["system_id"],
            environment=wire["environment"],
            audience=wire["audience"],
            maximum_validity_seconds=30,
        )
        verified = verifier.verify(response, challenge)
        self.assertEqual(verified.sequence, expected_sequence)
        return verified

    def test_database_path_must_be_persistent_file_backed(self):
        with self.assertRaisesRegex(TrustedTimeIssuerIntegrityError, "PERSISTENT_DATABASE_REQUIRED"):
            self._new_issuer(":memory:")
        with self.assertRaisesRegex(TrustedTimeIssuerIntegrityError, "PERSISTENT_DATABASE_REQUIRED"):
            self._new_issuer("file:shared-cache?mode=memory")

    def test_issuer_pins_its_identity_public_key_and_source_policy(self):
        response = self.issuer.get_time_evidence(self._challenge())
        self.assertEqual(response["authority_id"], AUTHORITY_ID)
        self.assertEqual(self.issuer.trust_pin.public_key, _public_bytes(self.private_key))
        reopened = self._new_issuer(self.database)
        self.assertEqual(reopened.get_sequence_for_test_only(), 1)
        with self.assertRaisesRegex(TrustedTimeIssuerIntegrityError, "PIN_MISMATCH"):
            self._new_issuer(self.database, authority_id="different-time-issuer")
        changed_key = _key("different-round136-issuer-key")
        with self.assertRaisesRegex(TrustedTimeIssuerIntegrityError, "PIN_MISMATCH"):
            self._new_issuer(self.database, key=changed_key)

    def test_evidence_comes_from_injected_trusted_utc_source_and_verifies(self):
        response = self.issuer.get_time_evidence(self._challenge())
        verified = self._verify(response)
        self.assertEqual(verified.trusted_now_utc, TRUSTED_NOW)
        self.assertEqual(verified.valid_until_utc, SOURCE_VALID_UNTIL)
        self.assertEqual(self.source.calls, 1)

    def test_issuer_does_not_read_host_wall_clock(self):
        class WallClockForbidden:
            @staticmethod
            def now(*args, **kwargs):
                raise AssertionError("issuer attempted a system wall-clock read")

        with patch(
            "scripts.spare_parts_provider_grant_floor_witness_trusted_time_issuer.datetime",
            WallClockForbidden,
            create=True,
        ), patch(
            "time.time",
            side_effect=AssertionError("issuer attempted to use the host wall clock"),
        ):
            response = self.issuer.get_time_evidence(self._challenge())
        self.assertEqual(response["trusted_now_utc"], TRUSTED_NOW)

    def test_noncanonical_source_utc_is_rejected(self):
        class NoncanonicalUtcResponse:
            def __init__(self, signed_source):
                self.signed_source = signed_source

            def get_trusted_time(self, challenge):
                response = self.signed_source.get_trusted_time(challenge)
                response["trusted_now_utc"] = "2026-12-02T12:00:00+00:00"
                return response

        bad_source = NoncanonicalUtcResponse(self.source)
        issuer = self._new_issuer(
            self.directory / "bad-canonical.sqlite3", source=bad_source
        )
        with self.assertRaisesRegex(
            TrustedTimeIssuerIntegrityError, "TRUSTED_NOW_UTC_NOT_CANONICAL_UTC"
        ):
            issuer.get_time_evidence(self._challenge())
        self.assertEqual(issuer.get_sequence_for_test_only(), 0)

    def test_source_validity_must_be_positive_and_unexpired(self):
        bad_source = DeterministicTrustedUtcSource(
            trust_pin=self.source_trust_pin,
            signing_key=self.source_private_key,
            valid_until="2026-12-02T12:00:00Z",
        )
        issuer = self._new_issuer(
            self.directory / "expired-source.sqlite3", source=bad_source
        )
        with self.assertRaisesRegex(TrustedTimeIssuerIntegrityError, "SOURCE_VALIDITY_WINDOW_INVALID"):
            issuer.get_time_evidence(self._challenge())
        self.assertEqual(issuer.get_sequence_for_test_only(), 0)

    def test_source_id_must_be_allowlisted(self):
        alternate_pin = TrustedUtcSourceTrustPin(
            source_id="unknown-clock",
            authority_id="round137-source-authority",
            authority_epoch=1,
            cluster_id="round137-source-cluster",
            key_id="round137-source-key",
            trust_revision=1,
            public_key=_public_bytes(self.source_private_key),
        )
        bad_source = DeterministicTrustedUtcSource(
            trust_pin=alternate_pin,
            signing_key=self.source_private_key,
        )
        issuer = self._new_issuer(
            self.directory / "unknown-source.sqlite3",
            source=bad_source,
            source_trust_pin=alternate_pin,
        )
        with self.assertRaisesRegex(TrustedTimeIssuerIntegrityError, "NOT_ALLOWLISTED"):
            issuer.get_time_evidence(self._challenge())
        self.assertEqual(issuer.get_sequence_for_test_only(), 0)

    def test_source_quality_must_satisfy_issuer_policy(self):
        low_quality = DeterministicTrustedUtcSource(
            trust_pin=self.source_trust_pin,
            signing_key=self.source_private_key,
            quality="HOLDOVER",
        )
        issuer = self._new_issuer(
            self.directory / "low-quality.sqlite3",
            source=low_quality,
            allowed_quality_levels={"SYNCHRONIZED"},
        )
        with self.assertRaisesRegex(TrustedTimeIssuerIntegrityError, "SOURCE_QUALITY_NOT_ALLOWED"):
            issuer.get_time_evidence(self._challenge())
        self.assertEqual(issuer.get_sequence_for_test_only(), 0)

    def test_maximum_validity_window_is_clamped_to_local_policy(self):
        issuer = self._new_issuer(
            self.directory / "ttl-clamp.sqlite3",
            maximum_validity_seconds=5,
        )
        response = issuer.get_time_evidence(
            self._challenge(maximum_validity_seconds=30)
        )
        self.assertEqual(response["valid_until_utc"], "2026-12-02T12:00:05Z")

    def test_exact_challenge_replay_returns_original_signed_response(self):
        challenge = self._challenge()
        first = self.issuer.get_time_evidence(challenge)
        self.source.unavailable = True
        replay = self.issuer.get_time_evidence(challenge)
        self.assertEqual(replay, first)
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 1)

    def test_request_id_reuse_with_changed_challenge_is_rejected(self):
        self.issuer.get_time_evidence(self._challenge())
        changed = self._challenge(nonce="b" * 64)
        with self.assertRaisesRegex(TrustedTimeIssuerConflict, "REQUEST_ID_REUSE"):
            self.issuer.get_time_evidence(changed)
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 1)

    def test_nonce_reuse_across_different_request_ids_is_rejected(self):
        self.issuer.get_time_evidence(self._challenge())
        changed = self._challenge(request_id="round136-request-2")
        with self.assertRaisesRegex(TrustedTimeIssuerConflict, "NONCE_REUSE"):
            self.issuer.get_time_evidence(changed)
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 1)

    def test_sequence_persists_and_increases_after_issuer_restart(self):
        first = self.issuer.get_time_evidence(self._challenge())
        reopened = self._new_issuer(self.database)
        second = reopened.get_time_evidence(
            self._challenge("round136-request-2", "b" * 64)
        )
        self.assertEqual((first["sequence"], second["sequence"]), (1, 2))
        self.assertEqual(reopened.get_sequence_for_test_only(), 2)

    def test_two_issuer_instances_allocate_unique_monotonic_sequences(self):
        second = self._new_issuer(self.database)
        barrier = threading.Barrier(3)
        challenges = (
            self._challenge("round136-race-a", "c" * 64),
            self._challenge("round136-race-b", "d" * 64),
        )
        def issue(issuer, challenge):
            barrier.wait()
            return issuer.get_time_evidence(challenge)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(issue, self.issuer, challenges[0])
            b = pool.submit(issue, second, challenges[1])
            barrier.wait()
            responses = [a.result(timeout=10), b.result(timeout=10)]
        self.assertEqual(sorted(x["sequence"] for x in responses), [1, 2])
        self.assertEqual(second.get_sequence_for_test_only(), 2)

    def test_two_issuer_instances_replay_the_same_challenge_without_duplicate_event(self):
        second = self._new_issuer(self.database)
        challenge = self._challenge("round136-race-same", "e" * 64)
        barrier = threading.Barrier(3)
        def issue(issuer):
            barrier.wait()
            return issuer.get_time_evidence(challenge)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(issue, self.issuer)
            b = pool.submit(issue, second)
            barrier.wait()
            first, replay = a.result(timeout=10), b.result(timeout=10)
        self.assertEqual(first, replay)
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 1)

    def test_persisted_event_tampering_fails_closed_on_restart(self):
        self.issuer.get_time_evidence(self._challenge())
        db = sqlite3.connect(self.database)
        try:
            db.execute(
                "UPDATE trusted_time_issuer_events SET event_json=? WHERE sequence=1",
                (b"{}",),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaises(TrustedTimeIssuerIntegrityError):
            self._new_issuer(self.database)

    def test_persisted_head_tampering_fails_closed_on_read(self):
        self.issuer.get_time_evidence(self._challenge())
        db = sqlite3.connect(self.database)
        try:
            db.execute(
                "UPDATE trusted_time_issuer_head SET event_digest=? WHERE singleton=1",
                ("f" * 64,),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaisesRegex(TrustedTimeIssuerIntegrityError, "HEAD_OR_SOURCE_SEQUENCE_MISMATCH"):
            self.issuer.get_sequence_for_test_only()

    def test_missing_configuration_cannot_be_reinitialized_over_existing_events(self):
        self.issuer.get_time_evidence(self._challenge())
        db = sqlite3.connect(self.database)
        try:
            db.execute("DELETE FROM trusted_time_issuer_config WHERE singleton=1")
            db.commit()
        finally:
            db.close()
        with self.assertRaisesRegex(TrustedTimeIssuerIntegrityError, "CONFIG_MISSING"):
            self._new_issuer(self.database)

    def test_source_unavailable_does_not_allocate_sequence(self):
        self.source.unavailable = True
        with self.assertRaises(TrustedTimeIssuerUnavailable):
            self.issuer.get_time_evidence(self._challenge())
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 0)

    def test_sqlite_writer_lock_fails_closed_without_allocating_sequence(self):
        locked = self._new_issuer(
            self.database,
            timeout=0.05,
        )
        db = sqlite3.connect(self.database, isolation_level=None)
        try:
            db.execute("BEGIN IMMEDIATE")
            with self.assertRaises(TrustedTimeIssuerUnavailable):
                locked.get_time_evidence(self._challenge())
        finally:
            if db.in_transaction:
                db.execute("ROLLBACK")
            db.close()
        self.assertEqual(locked.get_sequence_for_test_only(), 0)

    def test_common_snapshot_rollback_requires_an_out_of_band_sequence_floor(self):
        first_challenge = self._challenge()
        first = self.issuer.get_time_evidence(first_challenge)
        snapshot = self.directory / "issuer-sequence-1.sqlite3"
        source = sqlite3.connect(self.database)
        target = sqlite3.connect(snapshot)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()

        second_challenge = self._challenge("round136-request-2", "f" * 64)
        second = self.issuer.get_time_evidence(second_challenge)
        verifier = TrustedTimeEvidenceVerifier(
            self.issuer.trust_pin, expected_scope=SCOPE
        )
        from scripts.spare_parts_provider_grant_floor_witness_trusted_time import TrustedTimeChallenge
        v2challenge = TrustedTimeChallenge(
            request_id=second["request_id"],
            nonce=second["nonce"],
            system_id=second["system_id"],
            environment=second["environment"],
            audience=second["audience"],
            maximum_validity_seconds=30,
        )
        verifier.verify(second, v2challenge)

        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(self.database) + suffix)
            if sidecar.exists():
                sidecar.unlink()
        shutil.copyfile(snapshot, self.database)
        rolled_back = self._new_issuer(self.database)
        self.assertEqual(rolled_back.get_sequence_for_test_only(), 1)

        v1challenge = TrustedTimeChallenge(
            request_id=first["request_id"],
            nonce=first["nonce"],
            system_id=first["system_id"],
            environment=first["environment"],
            audience=first["audience"],
            maximum_validity_seconds=30,
        )
        with self.assertRaises(TrustedTimeEvidenceReplayError):
            verifier.verify(first, v1challenge)


    def test_source_sequence_is_persisted_and_rejects_duplicate_after_restart(self):
        first = self.issuer.get_time_evidence(self._challenge("source-sequence-1", "1" * 64))
        self.assertEqual(self.issuer.get_source_sequence_for_test_only(), 1)
        reopened = self._new_issuer(self.database)
        reopened.trusted_utc_source.sequence_override = 1
        with self.assertRaisesRegex(TrustedTimeIssuerConflict, "SOURCE_SEQUENCE_DUPLICATE_OR_REGRESSED"):
            reopened.get_time_evidence(self._challenge("source-sequence-2", "2" * 64))
        self.assertEqual(reopened.get_sequence_for_test_only(), 1)
        self.assertEqual(reopened.get_source_sequence_for_test_only(), 1)

    def test_source_sequence_regression_does_not_allocate_issuer_sequence(self):
        self.issuer.get_time_evidence(self._challenge("source-sequence-high", "3" * 64))
        self.source.sequence_override = 1
        with self.assertRaisesRegex(TrustedTimeIssuerConflict, "SOURCE_SEQUENCE_DUPLICATE_OR_REGRESSED"):
            self.issuer.get_time_evidence(self._challenge("source-sequence-low", "4" * 64))
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 1)
        self.assertEqual(self.issuer.get_source_sequence_for_test_only(), 1)

    def test_persisted_source_attestation_tampering_fails_closed_on_restart(self):
        self.issuer.get_time_evidence(self._challenge("source-attestation-tamper", "5" * 64))
        db = sqlite3.connect(self.database)
        try:
            row = db.execute(
                "SELECT event_json FROM trusted_time_issuer_events WHERE sequence=1"
            ).fetchone()
            import json
            event = json.loads(bytes(row[0]).decode("utf-8"))
            event["source_attestation"]["trusted_now_utc"] = "2026-12-02T12:00:01Z"
            import rfc8785
            db.execute(
                "UPDATE trusted_time_issuer_events SET event_json=? WHERE sequence=1",
                (rfc8785.dumps(event),),
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaises(TrustedTimeIssuerIntegrityError):
            self._new_issuer(self.database)

    def test_source_trust_pin_drift_is_rejected_on_restart(self):
        self.issuer.get_time_evidence(self._challenge("source-pin-drift", "6" * 64))
        changed_key = _key("round137-changed-source-key")
        changed_pin = TrustedUtcSourceTrustPin(
            source_id=SOURCE_ID,
            authority_id="round137-source-authority",
            authority_epoch=1,
            cluster_id="round137-source-cluster",
            key_id="round137-source-key",
            trust_revision=1,
            public_key=_public_bytes(changed_key),
        )
        with self.assertRaisesRegex(TrustedTimeIssuerIntegrityError, "CONFIG_PIN_MISMATCH"):
            self._new_issuer(
                self.database,
                source_trust_pin=changed_pin,
            )

    def test_round136_v1_database_requires_explicit_rebootstrap(self):
        legacy = self.directory / "trusted-time-issuer-v1.sqlite3"
        db = sqlite3.connect(legacy)
        try:
            db.executescript(
                """
                CREATE TABLE trusted_time_issuer_config(
                    singleton INTEGER PRIMARY KEY,
                    authority_id TEXT, authority_epoch INTEGER, cluster_id TEXT,
                    key_id TEXT, trust_revision INTEGER, public_key_sha256 TEXT,
                    allowed_source_ids_json BLOB, allowed_quality_levels_json BLOB,
                    maximum_validity_seconds INTEGER
                );
                CREATE TABLE trusted_time_issuer_events(
                    sequence INTEGER PRIMARY KEY, request_id TEXT UNIQUE, nonce TEXT UNIQUE,
                    request_digest TEXT, event_json BLOB, event_digest TEXT
                );
                CREATE TABLE trusted_time_issuer_head(
                    singleton INTEGER PRIMARY KEY, sequence INTEGER, event_digest TEXT
                );
                PRAGMA user_version=1;
                """
            )
        finally:
            db.close()
        with self.assertRaisesRegex(
            TrustedTimeIssuerIntegrityError,
            "LEGACY_SCHEMA_V1_REQUIRES_EXPLICIT_REBOOTSTRAP",
        ):
            self._new_issuer(legacy)

    def test_source_attestation_is_bound_to_client_scope_and_audience(self):
        source = self.issuer.get_time_evidence(self._challenge(
            "source-scope-binding", "7" * 64,
            system_id="cnc-cell-round136",
            environment="synthetic",
            audience="RUNTIME_TRUST_SNAPSHOT_LOAD",
        ))
        self._verify(source)
        with self.assertRaises(TrustedTimeIssuerConflict):
            self.issuer.get_time_evidence(self._challenge(
                "source-scope-binding", "7" * 64,
                system_id="other-cell",
                environment="synthetic",
                audience="RUNTIME_TRUST_SNAPSHOT_LOAD",
            ))
        self.assertEqual(self.issuer.get_sequence_for_test_only(), 1)


    def test_source_sequence_may_skip_forward_but_must_strictly_increase(self):
        self.source.sequence_delta = 5
        first = self.issuer.get_time_evidence(
            self._challenge("source-gap-1", "8" * 64)
        )
        second = self.issuer.get_time_evidence(
            self._challenge("source-gap-2", "9" * 64)
        )
        self.assertEqual(first["sequence"], 1)
        self.assertEqual(second["sequence"], 2)
        self.assertEqual(self.issuer.get_source_sequence_for_test_only(), 10)

    def test_persisted_source_sequence_high_water_tampering_fails_closed(self):
        self.issuer.get_time_evidence(
            self._challenge("source-head-tamper", "a" * 64)
        )
        db = sqlite3.connect(self.database)
        try:
            db.execute(
                "UPDATE trusted_time_issuer_head SET source_sequence=0 WHERE singleton=1"
            )
            db.commit()
        finally:
            db.close()
        with self.assertRaisesRegex(
            TrustedTimeIssuerIntegrityError,
            "HEAD_OR_SOURCE_SEQUENCE_MISMATCH",
        ):
            self._new_issuer(self.database)


if __name__ == "__main__":
    unittest.main()
