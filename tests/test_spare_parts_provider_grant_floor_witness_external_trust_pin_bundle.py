from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import base64
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

import rfc8785
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts import spare_parts_provider_grant_floor_witness_external_trust_pin_bundle as otr
from scripts.spare_parts_provider_grant_floor_witness_external_trust_pin_bundle import (
    OTRMemberPin,
    SQLiteTrustPinBundleRegistry,
    TrustPinBundleConflict,
    TrustPinBundleIntegrityError,
    TrustPinBundleRollback,
    TrustRootPinSet,
    verify_root_set_transition,
    verify_trust_pin_bundle,
)


SCOPE = {"system_id": "cnc-knowledge", "environment": "test"}
TRUSTED_NOW = "2026-12-01T12:00:00Z"
ISSUED_AT = "2026-12-01T11:00:00Z"
NOT_BEFORE = "2026-12-01T11:00:00Z"
EXPIRES_AT = "2026-12-02T11:00:00Z"
ZERO = "0" * 64


def _private(seed: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(seed.encode("utf-8")).digest())


def _public_bytes(key: Ed25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _root_set(prefix: str, revision: int = 1):
    keys = {f"{prefix}-{i}": _private(f"{prefix}-member-{i}") for i in range(1, 4)}
    pins = tuple(
        OTRMemberPin(member_id=member_id, public_key=_public_bytes(key))
        for member_id, key in keys.items()
    )
    return TrustRootPinSet(
        authority_id="round132-offline-trust-root",
        root_set_revision=revision,
        cluster_id="round132-otr-cluster",
        members=pins,
        threshold=2,
    ), keys


def _root_set_of_size(prefix: str, *, count: int, revision: int, threshold: int):
    keys = {f"{prefix}-{i}": _private(f"{prefix}-member-{i}") for i in range(1, count + 1)}
    pins = tuple(
        OTRMemberPin(member_id=member_id, public_key=_public_bytes(key))
        for member_id, key in keys.items()
    )
    return TrustRootPinSet(
        authority_id="round132-offline-trust-root",
        root_set_revision=revision,
        cluster_id="round132-otr-cluster",
        members=pins,
        threshold=threshold,
    ), keys


def _service_pin(role, *, service_id, cluster_id, epoch, key_id, trust_revision, key):
    public = _public_bytes(key)
    return {
        "service_role": role,
        "service_id": service_id,
        "cluster_id": cluster_id,
        "service_epoch": epoch,
        "key_id": key_id,
        "trust_revision": trust_revision,
        "public_key_base64": _b64(public),
        "public_key_sha256": hashlib.sha256(public).hexdigest(),
    }


def _signatures(body, keys, domain):
    message = domain + rfc8785.dumps(body)
    return [
        {
            "member_id": member_id,
            "signature_base64": _b64(key.sign(message)),
        }
        for member_id, key in sorted(keys.items())
    ]


def _bundle(
    *,
    sequence,
    previous_digest,
    root_set_revision,
    signers,
    root_pin,
    authority_pin,
    rotation_kind="BOOTSTRAP",
    revocations=None,
    scope=None,
    issued_at=ISSUED_AT,
    not_before=NOT_BEFORE,
    expires_at=EXPIRES_AT,
):
    body = {
        "format": "cnc-dual-service-trust-pin-bundle-v1",
        "bundle_sequence": sequence,
        "previous_bundle_digest": previous_digest,
        "root_set_revision": root_set_revision,
        "scope": dict(scope or SCOPE),
        "issued_at_utc": issued_at,
        "not_before_utc": not_before,
        "expires_at_utc": expires_at,
        "rotation_kind": rotation_kind,
        "change_reason": "Round132 synthetic test fixture",
        "audit_reference": f"fixture-{sequence}",
        "service_pins": sorted(
            [dict(root_pin), dict(authority_pin)],
            key=lambda item: item["service_role"],
        ),
        "revocations": [dict(item) for item in (revocations or [])],
    }
    return {**body, "signatures": _signatures(body, signers, otr._BUNDLE_DOMAIN)}


def _revocation(pin, revoked_at="2026-12-01T10:00:00Z", reason="suspected key compromise"):
    return {
        "service_role": pin["service_role"],
        "service_id": pin["service_id"],
        "cluster_id": pin["cluster_id"],
        "service_epoch": pin["service_epoch"],
        "key_id": pin["key_id"],
        "public_key_sha256": pin["public_key_sha256"],
        "revoked_at_utc": revoked_at,
        "reason": reason,
    }


def _transition(old_root, new_root, old_keys, new_keys, *, sequence=1, previous=ZERO,
                old_signers=None, new_signers=None):
    body = {
        "format": "cnc-offline-trust-root-set-transition-v1",
        "transition_sequence": sequence,
        "previous_transition_digest": previous,
        "old_root_set_digest": old_root.digest,
        "new_root_set": new_root.to_dict(),
        "reason": "Round132 synthetic OTR rotation",
        "issued_at_utc": ISSUED_AT,
    }
    old_selected = old_signers if old_signers is not None else old_keys
    new_selected = new_signers if new_signers is not None else new_keys
    sig_old = _signatures(body, old_selected, otr._TRANSITION_OLD_DOMAIN)
    sig_new = _signatures(body, new_selected, otr._TRANSITION_NEW_DOMAIN)
    return {**body, "signatures_old": sig_old, "signatures_new": sig_new}


class OfflineTrustPinBundleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.database = self.directory / "trust-pin-bundle.sqlite3"
        self.root_set, self.otr_keys = _root_set("otr-a")
        self.root_service_key = _private("root-of-roots-service-key-a")
        self.authority_service_key = _private("external-floor-authority-service-key-a")
        self.root_pin = _service_pin(
            "ROOT_OF_ROOTS",
            service_id="round132-root-service",
            cluster_id="round132-root-cluster",
            epoch=1,
            key_id="root-key-1",
            trust_revision=1,
            key=self.root_service_key,
        )
        self.authority_pin = _service_pin(
            "EXTERNAL_FLOOR_AUTHORITY",
            service_id="round132-floor-authority",
            cluster_id="round132-floor-cluster",
            epoch=1,
            key_id="floor-key-1",
            trust_revision=1,
            key=self.authority_service_key,
        )
        self.registry = self._new_registry()

    def tearDown(self):
        self.temp.cleanup()

    def _new_registry(self, *, root_set=None, scope=None, timeout=10.0):
        return SQLiteTrustPinBundleRegistry(
            self.database,
            bootstrap_root_set=root_set or self.root_set,
            expected_scope=scope or SCOPE,
            timeout=timeout,
        )

    def _first_bundle(self, *, signers=None, root_pin=None, authority_pin=None, **kwargs):
        return _bundle(
            sequence=1,
            previous_digest=ZERO,
            root_set_revision=self.root_set.root_set_revision,
            signers=signers or self.otr_keys,
            root_pin=root_pin or self.root_pin,
            authority_pin=authority_pin or self.authority_pin,
            **kwargs,
        )

    def _install(self, registry, bundle, *, now=TRUSTED_NOW):
        state = registry.get_state()
        return registry.install_bundle(
            bundle,
            trusted_now_utc=now,
            expected_event_sequence=state["event_sequence"],
            expected_event_digest=state["event_digest"],
        )

    def _rotation_bundle(self, first_bundle, *, signers=None, root_pin=None, authority_pin=None,
                         kind="NORMAL_ROTATION", revocations=None, sequence=2, scope=None):
        return _bundle(
            sequence=sequence,
            previous_digest=otr.trust_pin_bundle_digest(first_bundle),
            root_set_revision=self.root_set.root_set_revision,
            signers=signers or self.otr_keys,
            root_pin=root_pin or self.root_pin,
            authority_pin=authority_pin or self.authority_pin,
            rotation_kind=kind,
            revocations=revocations,
            scope=scope,
        )

    def test_valid_threshold_signed_bootstrap_installs_both_service_pins_atomically(self):
        bundle = self._first_bundle(signers={k: self.otr_keys[k] for k in list(self.otr_keys)[:2]})
        result = self._install(self.registry, bundle)
        self.assertEqual(result["outcome"], "INSTALLED")
        state = self.registry.get_state()
        self.assertEqual(state["bundle_sequence"], 1)
        self.assertEqual(set(state["active_service_pins"]), {"ROOT_OF_ROOTS", "EXTERNAL_FLOOR_AUTHORITY"})
        self.assertEqual(state["root_set_digest"], self.root_set.digest)
        self.assertEqual(state["event_sequence"], 1)

    def test_bundle_below_threshold_is_rejected_without_partial_state(self):
        bundle = self._first_bundle(signers={list(self.otr_keys)[0]: self.otr_keys[list(self.otr_keys)[0]]})
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "threshold"):
            self._install(self.registry, bundle)
        self.assertEqual(self.registry.get_state()["event_sequence"], 0)

    def test_duplicate_otr_signer_cannot_be_counted_twice(self):
        bundle = self._first_bundle()
        bundle["signatures"] = [bundle["signatures"][0], bundle["signatures"][0]]
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "duplicate"):
            self._install(self.registry, bundle)

    def test_unknown_otr_signer_is_rejected(self):
        bundle = self._first_bundle()
        message = otr._BUNDLE_DOMAIN + rfc8785.dumps({k: v for k, v in bundle.items() if k != "signatures"})
        unknown_key = _private("unknown-otr-member")
        bundle["signatures"].append({
            "member_id": "untrusted-member",
            "signature_base64": _b64(unknown_key.sign(message)),
        })
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "unknown OTR"):
            self._install(self.registry, bundle)

    def test_invalid_member_signature_is_rejected(self):
        bundle = self._first_bundle()
        bundle["signatures"][0]["signature_base64"] = _b64(b"x" * 64)
        with self.assertRaises(TrustPinBundleIntegrityError):
            self._install(self.registry, bundle)

    def test_duplicate_json_keys_are_rejected(self):
        raw = '{"format":"a","format":"b"}'
        with self.assertRaises(TrustPinBundleIntegrityError):
            otr._decode_object(raw, "fixture")

    def test_canonical_signed_body_tampering_is_rejected(self):
        bundle = self._first_bundle()
        bundle["change_reason"] = "tampered after signing"
        with self.assertRaises(TrustPinBundleIntegrityError):
            self._install(self.registry, bundle)

    def test_bundle_scope_must_match_registry_scope(self):
        bundle = self._first_bundle(scope={"system_id": "other-system", "environment": "test"})
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "scope mismatch"):
            self._install(self.registry, bundle)
        self.assertEqual(self.registry.get_state()["event_sequence"], 0)

    def test_both_service_roles_are_required_and_unique(self):
        bundle = self._first_bundle()
        bundle["service_pins"] = [bundle["service_pins"][0], bundle["service_pins"][0]]
        with self.assertRaises(TrustPinBundleIntegrityError):
            self._install(self.registry, bundle)

    def test_expired_or_not_yet_valid_bundle_is_rejected(self):
        expired = self._first_bundle(
            expires_at="2026-12-01T11:59:59Z"
        )
        early = self._first_bundle(
            not_before="2026-12-01T12:01:00Z",
            issued_at="2026-12-01T12:00:30Z",
            expires_at="2026-12-02T12:01:00Z",
        )
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "expired"):
            self._install(self.registry, expired)
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "not yet valid"):
            self._install(self.registry, early)
        self.assertEqual(self.registry.get_state()["event_sequence"], 0)

    def test_missing_or_malformed_trusted_utc_fails_closed(self):
        bundle = self._first_bundle()
        with self.assertRaises(TrustPinBundleIntegrityError):
            self.registry.install_bundle(
                bundle,
                trusted_now_utc=None,
                expected_event_sequence=0,
                expected_event_digest=ZERO,
            )
        with self.assertRaises(TrustPinBundleIntegrityError):
            self._install(self.registry, bundle, now="2026-12-01T12:00:00")
        self.assertEqual(self.registry.get_state()["event_sequence"], 0)

    def test_bundle_maximum_lifetime_is_enforced(self):
        bundle = self._first_bundle(expires_at="2027-12-01T11:00:00Z")
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "maximum"):
            verify_trust_pin_bundle(
                bundle,
                self.root_set,
                trusted_now_utc=TRUSTED_NOW,
                expected_scope=SCOPE,
                max_validity_seconds=86400,
            )

    def test_historical_bundle_signature_can_be_checked_after_expiry(self):
        bundle = self._first_bundle()
        verified = verify_trust_pin_bundle(
            bundle,
            self.root_set,
            trusted_now_utc=None,
            expected_scope=SCOPE,
            enforce_time=False,
        )
        self.assertEqual(verified.bundle_sequence, 1)

    def test_bundle_sequence_skip_and_previous_digest_mismatch_are_rejected(self):
        first = self._first_bundle()
        self._install(self.registry, first)
        skipped = self._rotation_bundle(first, sequence=3)
        with self.assertRaises(TrustPinBundleRollback):
            self._install(self.registry, skipped)
        wrong_previous = self._rotation_bundle(first)
        wrong_previous["previous_bundle_digest"] = "f" * 64
        body = {k: wrong_previous[k] for k in wrong_previous if k != "signatures"}
        wrong_previous["signatures"] = _signatures(body, self.otr_keys, otr._BUNDLE_DOMAIN)
        with self.assertRaises(TrustPinBundleRollback):
            self._install(self.registry, wrong_previous)

    def test_same_sequence_fork_is_rejected_without_overwriting_installed_bundle(self):
        first = self._first_bundle()
        self._install(self.registry, first)
        fork = self._first_bundle()
        fork["change_reason"] = "alternate bundle at same sequence"
        body = {k: fork[k] for k in fork if k != "signatures"}
        fork["signatures"] = _signatures(body, self.otr_keys, otr._BUNDLE_DOMAIN)
        with self.assertRaises(TrustPinBundleRollback):
            self._install(self.registry, fork)
        self.assertEqual(self.registry.get_state()["bundle_digest"], otr.trust_pin_bundle_digest(first))

    def test_normal_rotation_requires_increased_trust_revision_on_changed_key(self):
        first = self._first_bundle()
        self._install(self.registry, first)
        new_root_key = _private("root-of-roots-service-key-b")
        rotated = _service_pin(
            "ROOT_OF_ROOTS",
            service_id="round132-root-service",
            cluster_id="round132-root-cluster",
            epoch=1,
            key_id="root-key-2",
            trust_revision=2,
            key=new_root_key,
        )
        next_bundle = self._rotation_bundle(first, root_pin=rotated)
        result = self._install(self.registry, next_bundle)
        self.assertEqual(result["bundle_sequence"], 2)
        self.assertEqual(
            self.registry.get_state()["active_service_pins"]["ROOT_OF_ROOTS"]["key_id"],
            "root-key-2",
        )

    def test_changed_service_key_with_stale_trust_revision_is_rejected(self):
        first = self._first_bundle()
        self._install(self.registry, first)
        rotated = _service_pin(
            "ROOT_OF_ROOTS",
            service_id="round132-root-service",
            cluster_id="round132-root-cluster",
            epoch=1,
            key_id="root-key-2",
            trust_revision=1,
            key=_private("root-key-same-revision"),
        )
        with self.assertRaisesRegex(TrustPinBundleRollback, "trust revision"):
            self._install(self.registry, self._rotation_bundle(first, root_pin=rotated))

    def test_epoch_and_service_identity_changes_need_explicit_higher_revision(self):
        first = self._first_bundle()
        self._install(self.registry, first)
        rotated = _service_pin(
            "ROOT_OF_ROOTS",
            service_id="round132-root-service-next-epoch",
            cluster_id="round132-root-cluster",
            epoch=2,
            key_id="root-key-epoch-2",
            trust_revision=2,
            key=_private("root-key-epoch-2"),
        )
        result = self._install(self.registry, self._rotation_bundle(first, root_pin=rotated))
        self.assertEqual(result["bundle_sequence"], 2)

    def test_emergency_revocation_does_not_require_old_service_key_cross_signature(self):
        first = self._first_bundle()
        self._install(self.registry, first)
        replacement = _service_pin(
            "ROOT_OF_ROOTS",
            service_id="round132-root-service",
            cluster_id="round132-root-cluster",
            epoch=2,
            key_id="root-key-emergency",
            trust_revision=2,
            key=_private("root-key-emergency"),
        )
        revocation = _revocation(self.root_pin)
        next_bundle = self._rotation_bundle(
            first,
            root_pin=replacement,
            kind="EMERGENCY_REVOCATION",
            revocations=[revocation],
        )
        result = self._install(self.registry, next_bundle)
        self.assertEqual(result["bundle_sequence"], 2)
        self.assertIn(
            (self.root_pin["service_role"], self.root_pin["service_id"], self.root_pin["cluster_id"],
             self.root_pin["service_epoch"], self.root_pin["key_id"], self.root_pin["public_key_sha256"]),
            self.registry.get_state()["revoked_service_keys"],
        )

    def test_revoked_or_retired_service_key_cannot_be_reactivated(self):
        first = self._first_bundle()
        self._install(self.registry, first)
        replacement = _service_pin(
            "ROOT_OF_ROOTS",
            service_id="round132-root-service",
            cluster_id="round132-root-cluster",
            epoch=2,
            key_id="root-key-emergency",
            trust_revision=2,
            key=_private("root-key-emergency"),
        )
        emergency = self._rotation_bundle(
            first,
            root_pin=replacement,
            kind="EMERGENCY_REVOCATION",
            revocations=[_revocation(self.root_pin)],
        )
        self._install(self.registry, emergency)
        old_key_reactivated = dict(self.root_pin)
        old_key_reactivated["trust_revision"] = 3
        reactivation = self._rotation_bundle(emergency, root_pin=old_key_reactivated, sequence=3)
        with self.assertRaises(TrustPinBundleRollback):
            self._install(self.registry, reactivation)

    def test_root_set_transition_requires_old_and_new_thresholds(self):
        next_root, next_keys = _root_set("otr-b", revision=2)
        transition = _transition(self.root_set, next_root, self.otr_keys, next_keys)
        verified = verify_root_set_transition(
            transition, self.root_set, trusted_now_utc=TRUSTED_NOW
        )
        self.assertEqual(verified.new_root_set.digest, next_root.digest)
        self.assertEqual(verified.transition_sequence, 1)

    def test_root_set_transition_missing_new_threshold_is_rejected(self):
        next_root, next_keys = _root_set("otr-b", revision=2)
        transition = _transition(
            self.root_set,
            next_root,
            self.otr_keys,
            next_keys,
            new_signers={list(next_keys)[0]: next_keys[list(next_keys)[0]]},
        )
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "threshold"):
            verify_root_set_transition(
                transition, self.root_set, trusted_now_utc=TRUSTED_NOW
            )

    def test_root_set_transition_missing_old_threshold_is_rejected(self):
        next_root, next_keys = _root_set("otr-b", revision=2)
        transition = _transition(
            self.root_set,
            next_root,
            self.otr_keys,
            next_keys,
            old_signers={list(self.otr_keys)[0]: self.otr_keys[list(self.otr_keys)[0]]},
        )
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "threshold"):
            verify_root_set_transition(
                transition, self.root_set, trusted_now_utc=TRUSTED_NOW
            )

    def test_root_set_revision_downgrade_or_noop_transition_is_rejected(self):
        same_root = self.root_set
        transition = _transition(self.root_set, same_root, self.otr_keys, self.otr_keys)
        with self.assertRaises(TrustPinBundleIntegrityError):
            verify_root_set_transition(
                transition, self.root_set, trusted_now_utc=TRUSTED_NOW
            )

    def test_root_set_rotation_is_persisted_and_new_root_signs_next_bundle(self):
        first = self._first_bundle()
        self._install(self.registry, first)
        next_root, next_keys = _root_set("otr-b", revision=2)
        transition = _transition(self.root_set, next_root, self.otr_keys, next_keys)
        state = self.registry.get_state()
        installed_transition = self.registry.install_root_set_transition(
            transition,
            trusted_now_utc=TRUSTED_NOW,
            expected_event_sequence=state["event_sequence"],
            expected_event_digest=state["event_digest"],
        )
        self.assertEqual(installed_transition["root_set_revision"], 2)
        new_bundle = _bundle(
            sequence=2,
            previous_digest=otr.trust_pin_bundle_digest(first),
            root_set_revision=2,
            signers=next_keys,
            root_pin=self.root_pin,
            authority_pin=self.authority_pin,
            rotation_kind="NORMAL_ROTATION",
        )
        self._install(self.registry, new_bundle)
        state = self.registry.get_state()
        self.assertEqual(state["root_set_revision"], 2)
        self.assertEqual(state["bundle_sequence"], 2)

    def test_root_set_transition_future_issue_time_fails_closed(self):
        next_root, next_keys = _root_set("otr-b", revision=2)
        transition = _transition(self.root_set, next_root, self.otr_keys, next_keys)
        transition["issued_at_utc"] = "2026-12-02T00:00:00Z"
        body = {k: transition[k] for k in transition if k not in {"signatures_old", "signatures_new"}}
        transition["signatures_old"] = _signatures(body, self.otr_keys, otr._TRANSITION_OLD_DOMAIN)
        transition["signatures_new"] = _signatures(body, next_keys, otr._TRANSITION_NEW_DOMAIN)
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "future"):
            verify_root_set_transition(
                transition, self.root_set, trusted_now_utc=TRUSTED_NOW
            )

    def test_sqlite_restart_replays_bundle_and_root_transition_chain(self):
        first = self._first_bundle()
        self._install(self.registry, first)
        next_root, next_keys = _root_set("otr-b", revision=2)
        transition = _transition(self.root_set, next_root, self.otr_keys, next_keys)
        state = self.registry.get_state()
        self.registry.install_root_set_transition(
            transition,
            trusted_now_utc=TRUSTED_NOW,
            expected_event_sequence=state["event_sequence"],
            expected_event_digest=state["event_digest"],
        )
        reopened = self._new_registry(root_set=self.root_set)
        state = reopened.get_state()
        self.assertEqual(state["root_set_revision"], 2)
        self.assertEqual(state["bundle_sequence"], 1)
        self.assertEqual(state["bundle_digest"], otr.trust_pin_bundle_digest(first))

    def test_persisted_event_tampering_fails_closed_on_restart(self):
        self._install(self.registry, self._first_bundle())
        db = sqlite3.connect(self.database)
        try:
            db.execute("DROP TRIGGER otr_events_no_update")
            db.execute("UPDATE otr_registry_events SET event_json=? WHERE event_sequence=1", (b'{"broken":true}',))
            db.commit()
        finally:
            db.close()
        reopened = self._new_registry()
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "EVENT_DIGEST_MISMATCH"):
            reopened.get_state()

    def test_sqlite_append_only_triggers_reject_event_mutation(self):
        self._install(self.registry, self._first_bundle())
        db = sqlite3.connect(self.database)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE otr_registry_events SET event_json=? WHERE event_sequence=1", (b"{}",))
            db.rollback()
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM otr_registry_events WHERE event_sequence=1")
            db.rollback()
        finally:
            db.close()

    def test_two_registry_instances_have_one_concurrent_bundle_install_winner(self):
        first = self._first_bundle()
        self._install(self.registry, first)
        peer = self._new_registry()
        rotated_a = _service_pin(
            "ROOT_OF_ROOTS",
            service_id="round132-root-service",
            cluster_id="round132-root-cluster",
            epoch=2,
            key_id="root-key-race-a",
            trust_revision=2,
            key=_private("root-race-a"),
        )
        rotated_b = _service_pin(
            "ROOT_OF_ROOTS",
            service_id="round132-root-service",
            cluster_id="round132-root-cluster",
            epoch=2,
            key_id="root-key-race-b",
            trust_revision=2,
            key=_private("root-race-b"),
        )
        candidate_a = self._rotation_bundle(first, root_pin=rotated_a)
        candidate_b = self._rotation_bundle(first, root_pin=rotated_b)
        state = self.registry.get_state()
        expected = (state["event_sequence"], state["event_digest"])

        def install(registry, bundle):
            return registry.install_bundle(
                bundle,
                trusted_now_utc=TRUSTED_NOW,
                expected_event_sequence=expected[0],
                expected_event_digest=expected[1],
            )

        outcomes = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(install, self.registry, candidate_a),
                pool.submit(install, peer, candidate_b),
            ]
            for future in futures:
                try:
                    outcomes.append(future.result())
                except (TrustPinBundleConflict, TrustPinBundleRollback):
                    outcomes.append("CONFLICT")
        self.assertEqual(sum(1 for item in outcomes if isinstance(item, dict) and item["outcome"] == "INSTALLED"), 1)
        self.assertEqual(sum(1 for item in outcomes if item == "CONFLICT"), 1)
        self.assertEqual(self.registry.get_state()["bundle_sequence"], 2)

    def test_registry_bootstrap_root_pin_cannot_be_learned_from_database(self):
        self._install(self.registry, self._first_bundle())
        other_root, _ = _root_set("otr-untrusted")
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "BOOTSTRAP_ROOT_OR_SCOPE_MISMATCH"):
            self._new_registry(root_set=other_root)

    def test_common_snapshot_rollback_is_not_self_detecting_without_higher_pin(self):
        first = self._first_bundle()
        self._install(self.registry, first)
        snapshot = self.directory / "trust-pin-seq1.sqlite3"
        source = sqlite3.connect(self.database)
        target = sqlite3.connect(snapshot)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
        second = self._rotation_bundle(first)
        self._install(self.registry, second)
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(self.database) + suffix)
            if sidecar.exists():
                sidecar.unlink()
        shutil.copyfile(snapshot, self.database)
        restored = self._new_registry()
        # The restored database and its bootstrap root set are internally consistent.
        # Detecting this requires an independent higher-level bundle/registry floor.
        self.assertEqual(restored.get_state()["bundle_sequence"], 1)


    def test_root_set_transition_rejects_revision_reuse_and_threshold_downgrade(self):
        reused_revision, reused_keys = _root_set("otr-reused-revision", revision=1)
        revision_transition = _transition(
            self.root_set, reused_revision, self.otr_keys, reused_keys
        )
        with self.assertRaisesRegex(TrustPinBundleRollback, "revision"):
            verify_root_set_transition(
                revision_transition, self.root_set, trusted_now_utc=TRUSTED_NOW
            )

        old_root, old_keys = _root_set_of_size(
            "otr-supermajority", count=5, revision=1, threshold=4
        )
        weaker_root, weaker_keys = _root_set_of_size(
            "otr-weaker", count=5, revision=2, threshold=3
        )
        threshold_transition = _transition(
            old_root, weaker_root, old_keys, weaker_keys
        )
        with self.assertRaisesRegex(TrustPinBundleRollback, "lower"):
            verify_root_set_transition(
                threshold_transition, old_root, trusted_now_utc=TRUSTED_NOW
            )

    def test_old_otr_quorum_compromise_cannot_be_recovered_from_registry_alone(self):
        self._install(self.registry, self._first_bundle())
        replacement_root, replacement_keys = _root_set("otr-recovery", revision=2)
        transition_without_old_quorum = _transition(
            self.root_set,
            replacement_root,
            self.otr_keys,
            replacement_keys,
            old_signers={list(self.otr_keys)[0]: self.otr_keys[list(self.otr_keys)[0]]},
        )
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "threshold"):
            verify_root_set_transition(
                transition_without_old_quorum,
                self.root_set,
                trusted_now_utc=TRUSTED_NOW,
            )
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "BOOTSTRAP_ROOT_OR_SCOPE_MISMATCH"):
            self._new_registry(root_set=replacement_root)

    def test_root_set_transition_sequence_and_previous_digest_are_enforced(self):
        first = self._first_bundle()
        self._install(self.registry, first)
        replacement_root, replacement_keys = _root_set("otr-sequence", revision=2)
        invalid = _transition(
            self.root_set,
            replacement_root,
            self.otr_keys,
            replacement_keys,
            sequence=2,
            previous="f" * 64,
        )
        state = self.registry.get_state()
        with self.assertRaisesRegex(TrustPinBundleRollback, "sequence"):
            self.registry.install_root_set_transition(
                invalid,
                trusted_now_utc=TRUSTED_NOW,
                expected_event_sequence=state["event_sequence"],
                expected_event_digest=state["event_digest"],
            )
        self.assertEqual(self.registry.get_state()["root_set_revision"], 1)


    def test_exact_bundle_replay_after_expiry_is_idempotent(self):
        bundle = self._first_bundle()
        self._install(self.registry, bundle)
        before = self.registry.get_state()
        replay = self.registry.install_bundle(
            bundle,
            trusted_now_utc="2026-12-03T12:00:00Z",
            expected_event_sequence=before["event_sequence"],
            expected_event_digest=before["event_digest"],
        )
        after = self.registry.get_state()
        self.assertEqual(replay["outcome"], "REPLAYED")
        self.assertEqual(after["event_sequence"], before["event_sequence"])
        self.assertEqual(after["bundle_digest"], before["bundle_digest"])

    def test_exact_root_set_transition_replay_is_idempotent(self):
        self._install(self.registry, self._first_bundle())
        next_root, next_keys = _root_set("otr-replay", revision=2)
        transition = _transition(self.root_set, next_root, self.otr_keys, next_keys)
        state = self.registry.get_state()
        first = self.registry.install_root_set_transition(
            transition,
            trusted_now_utc=TRUSTED_NOW,
            expected_event_sequence=state["event_sequence"],
            expected_event_digest=state["event_digest"],
        )
        before = self.registry.get_state()
        replay = self.registry.install_root_set_transition(
            transition,
            trusted_now_utc="2026-12-03T12:00:00Z",
            expected_event_sequence=before["event_sequence"],
            expected_event_digest=before["event_digest"],
        )
        after = self.registry.get_state()
        self.assertEqual(first["outcome"], "INSTALLED")
        self.assertEqual(replay["outcome"], "REPLAYED")
        self.assertEqual(after["event_sequence"], before["event_sequence"])
        self.assertEqual(after["root_set_digest"], next_root.digest)

    def test_bootstrap_root_and_scope_configuration_rows_are_immutable(self):
        db = sqlite3.connect(self.database)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(
                    "UPDATE otr_registry_config SET expected_scope_json=? WHERE singleton=1",
                    (b'{"environment":"prod","system_id":"cnc-knowledge"}',),
                )
                db.commit()
            db.rollback()
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM otr_registry_config WHERE singleton=1")
                db.commit()
            db.rollback()
        finally:
            db.close()
        self.assertEqual(self.registry.get_state()["event_sequence"], 0)


    def test_missing_bootstrap_config_with_persisted_history_fails_closed(self):
        self._install(self.registry, self._first_bundle())
        db = sqlite3.connect(self.database)
        try:
            db.execute("DROP TRIGGER otr_config_no_delete")
            db.execute("DELETE FROM otr_registry_config WHERE singleton=1")
            db.commit()
        finally:
            db.close()
        with self.assertRaisesRegex(
            TrustPinBundleIntegrityError, "BOOTSTRAP_CONFIG_MISSING_WITH_HISTORY"
        ):
            self._new_registry()


    def test_bootstrap_requires_zero_previous_digest_at_verifier_boundary(self):
        bundle = self._first_bundle()
        bundle["previous_bundle_digest"] = "a" * 64
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "zero previous digest"):
            verify_trust_pin_bundle(
                bundle,
                self.root_set,
                trusted_now_utc=TRUSTED_NOW,
                expected_scope=SCOPE,
            )

    def test_two_service_pins_must_not_reuse_service_identity_or_signing_key(self):
        duplicate_identity = dict(self.authority_pin)
        duplicate_identity["service_id"] = self.root_pin["service_id"]
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "service IDs must be distinct"):
            verify_trust_pin_bundle(
                self._first_bundle(authority_pin=duplicate_identity),
                self.root_set,
                trusted_now_utc=TRUSTED_NOW,
                expected_scope=SCOPE,
            )

        duplicate_key = dict(self.authority_pin)
        duplicate_key["public_key_base64"] = self.root_pin["public_key_base64"]
        duplicate_key["public_key_sha256"] = self.root_pin["public_key_sha256"]
        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "signing keys must be distinct"):
            verify_trust_pin_bundle(
                self._first_bundle(authority_pin=duplicate_key),
                self.root_set,
                trusted_now_utc=TRUSTED_NOW,
                expected_scope=SCOPE,
            )

    def test_active_service_pins_require_a_currently_valid_trust_bundle(self):
        with self.assertRaises(otr.TrustPinBundleUnavailable):
            self.registry.get_active_service_pins(trusted_now_utc=TRUSTED_NOW)

        self._install(self.registry, self._first_bundle())
        active = self.registry.get_active_service_pins(trusted_now_utc=TRUSTED_NOW)
        self.assertEqual(set(active), {"ROOT_OF_ROOTS", "EXTERNAL_FLOOR_AUTHORITY"})

        with self.assertRaisesRegex(TrustPinBundleIntegrityError, "expired for active service trust"):
            self.registry.get_active_service_pins(
                trusted_now_utc="2026-12-02T11:00:00Z"
            )

        # The expired signed bundle remains available to historical audit/replay,
        # but it is not returned by the runtime-facing active-pin accessor.
        historical = self.registry.get_state()
        self.assertIsNotNone(historical["bundle"])
        self.assertEqual(historical["bundle_sequence"], 1)


if __name__ == "__main__":
    unittest.main()
