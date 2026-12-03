from __future__ import annotations

import base64
import hashlib
import json
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_external_trust_pin_bundle import (
    OTRMemberPin,
    TrustRootPinSet,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_backup import (
    RecoveryRootBackupVerificationReport,
    RecoveryRootNamespaceHead,
)
from scripts.spare_parts_provider_grant_floor_witness_recovery_root_backup_otr_approval import (
    RecoveryRootBackupApprovalPolicy,
    RecoveryRootBackupOtrApprovalError,
    build_recovery_root_backup_otr_approval_body,
    recovery_root_backup_otr_approval_digest,
    recovery_root_backup_otr_approval_signing_bytes,
    verify_recovery_root_backup_otr_approval,
)

ZERO = "0" * 64
PREVIOUS_APPROVAL = "1" * 64
TRUSTED_NOW = "2026-12-03T03:05:00Z"


def _private(seed: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(
        hashlib.sha256(seed.encode("utf-8")).digest()
    )


def _public(key: Ed25519PrivateKey) -> bytes:
    from cryptography.hazmat.primitives import serialization

    return key.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )


class RecoveryRootBackupOtrApprovalTests(unittest.TestCase):
    def setUp(self):
        self.keys = {
            "member-a": _private("round142 otr member a"),
            "member-b": _private("round142 otr member b"),
            "member-c": _private("round142 otr member c"),
            "outsider": _private("round142 unpinned outsider"),
        }
        self.root_set = TrustRootPinSet(
            authority_id="round142-offline-authority",
            root_set_revision=4,
            cluster_id="round142-offline-cluster",
            members=tuple(
                OTRMemberPin(member_id=name, public_key=_public(self.keys[name]))
                for name in ("member-a", "member-b", "member-c")
            ),
            threshold=2,
        )
        self.policy = RecoveryRootBackupApprovalPolicy(
            policy_id="round142-recovery-backup-approval",
            revision=2,
            minimum_signatures=2,
            max_validity_seconds=1800,
            require_requester_exclusion=True,
        )
        self.backup = RecoveryRootBackupVerificationReport(
            backup_id="round142-backup-0001",
            manifest_digest="a" * 64,
            previous_manifest_digest="b" * 64,
            root_id="round142-recovery-root",
            root_signing_key_id="round142-root-key",
            root_public_key_sha256="c" * 64,
            snapshot_sha256="d" * 64,
            namespace_heads=(
                RecoveryRootNamespaceHead(
                    witness_id="round142-witness-a",
                    namespace_id="cell-a",
                    root_sequence=8,
                    root_record_digest="e" * 64,
                    witness_sequence=7,
                    witness_record_digest="f" * 64,
                ),
                RecoveryRootNamespaceHead(
                    witness_id="round142-witness-b",
                    namespace_id="cell-b",
                    root_sequence=3,
                    root_record_digest="0" * 63 + "1",
                    witness_sequence=3,
                    witness_record_digest="0" * 63 + "2",
                ),
            ),
            read_only=True,
            restore_performed=False,
        )

    def _body(self, **overrides):
        values = {
            "approval_id": "round142-approval-0001",
            "approval_sequence": 12,
            "previous_approval_digest": PREVIOUS_APPROVAL,
            "requested_by": "change-requestor-17",
            "change_ticket_id": "CHG-2026-142",
            "issued_at_utc": "2026-12-03T03:00:00Z",
            "not_before_utc": "2026-12-03T03:00:00Z",
            "expires_at_utc": "2026-12-03T03:20:00Z",
        }
        values.update(overrides)
        return build_recovery_root_backup_otr_approval_body(
            self.backup,
            otr_root_set=self.root_set,
            approval_policy=self.policy,
            **values,
        )

    def _signature(self, body, member_id):
        return {
            "member_id": member_id,
            "signature_base64": base64.b64encode(
                self.keys[member_id].sign(
                    recovery_root_backup_otr_approval_signing_bytes(body)
                )
            ).decode("ascii"),
        }

    def _envelope(self, body=None, signers=("member-a", "member-b")):
        body = self._body() if body is None else body
        return {
            "body": body,
            "approval_digest": recovery_root_backup_otr_approval_digest(body),
            "signatures": [self._signature(body, name) for name in signers],
        }

    def _verify(self, envelope, **overrides):
        expected_approval_digest = overrides.pop("expected_approval_digest", None)
        if expected_approval_digest is None:
            if isinstance(envelope, dict):
                expected_approval_digest = envelope["approval_digest"]
            else:
                expected_approval_digest = self._envelope()["approval_digest"]
        args = {
            "otr_root_set": self.root_set,
            "approval_policy": self.policy,
            "expected_otr_root_set_digest": self.root_set.digest,
            "expected_policy_digest": self.policy.digest,
            "expected_approval_digest": expected_approval_digest,
            "expected_approval_sequence": 12,
            "expected_previous_approval_digest": PREVIOUS_APPROVAL,
            "trusted_now_utc": TRUSTED_NOW,
        }
        args.update(overrides)
        return verify_recovery_root_backup_otr_approval(
            envelope, self.backup, **args
        )

    def _resign_with(self, envelope, body, signers=("member-a", "member-b")):
        return {
            "body": body,
            "approval_digest": recovery_root_backup_otr_approval_digest(body),
            "signatures": [self._signature(body, name) for name in signers],
        }

    def test_valid_threshold_approval_binds_verified_backup_report(self):
        report = self._verify(self._envelope())
        self.assertEqual(report.approver_member_ids, ("member-a", "member-b"))
        self.assertEqual(report.required_signatures, 2)
        self.assertEqual(report.backup_id, self.backup.backup_id)
        self.assertEqual(report.manifest_digest, self.backup.manifest_digest)
        self.assertEqual(report.snapshot_sha256, self.backup.snapshot_sha256)
        self.assertEqual(report.approval_sequence, 12)
        self.assertTrue(report.verified)
        self.assertFalse(report.restore_authorized)

    def test_below_threshold_is_rejected(self):
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "THRESHOLD_NOT_MET"
        ):
            self._verify(self._envelope(signers=("member-a",)))

    def test_duplicate_member_signature_cannot_be_counted_twice(self):
        body = self._body()
        signature = self._signature(body, "member-a")
        envelope = {
            "body": body,
            "approval_digest": recovery_root_backup_otr_approval_digest(body),
            "signatures": [signature, dict(signature)],
        }
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "DUPLICATE_SIGNER"
        ):
            self._verify(envelope)

    def test_unknown_otr_member_is_rejected(self):
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "UNKNOWN_SIGNER"
        ):
            self._verify(self._envelope(signers=("member-a", "outsider")))

    def test_invalid_member_signature_is_rejected(self):
        envelope = self._envelope()
        envelope["signatures"][0]["signature_base64"] = base64.b64encode(
            b"x" * 64
        ).decode("ascii")
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "SIGNATURE_INVALID"
        ):
            self._verify(envelope)

    def test_requester_cannot_also_count_as_an_approver(self):
        body = self._body(requested_by="member-a")
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "REQUESTER_CANNOT_APPROVE"
        ):
            self._verify(self._envelope(body))

    def test_unpinned_otr_root_set_digest_is_rejected(self):
        envelope = self._envelope()
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "OUT_OF_BAND_OTR_ROOT_SET_DIGEST"
        ):
            self._verify(envelope, expected_otr_root_set_digest="9" * 64)

    def test_unpinned_policy_digest_is_rejected(self):
        envelope = self._envelope()
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "OUT_OF_BAND_APPROVAL_POLICY_DIGEST"
        ):
            self._verify(envelope, expected_policy_digest="9" * 64)

    def test_policy_revision_must_match_signed_approval(self):
        envelope = self._envelope()
        changed_policy = RecoveryRootBackupApprovalPolicy(
            policy_id=self.policy.policy_id,
            revision=3,
            minimum_signatures=2,
            max_validity_seconds=1800,
        )
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "APPROVAL_POLICY_MISMATCH"
        ):
            self._verify(
                envelope,
                approval_policy=changed_policy,
                expected_policy_digest=changed_policy.digest,
            )

    def test_approval_sequence_must_match_external_otr_high_water(self):
        envelope = self._envelope()
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "APPROVAL_SEQUENCE_MISMATCH"
        ):
            self._verify(envelope, expected_approval_sequence=13)

    def test_previous_approval_digest_must_match_external_head(self):
        envelope = self._envelope()
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "APPROVAL_PREDECESSOR_MISMATCH"
        ):
            self._verify(envelope, expected_previous_approval_digest="9" * 64)

    def test_approval_digest_must_match_external_otr_pin(self):
        envelope = self._envelope()
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "OUT_OF_BAND_APPROVAL_DIGEST_MISMATCH"
        ):
            self._verify(envelope, expected_approval_digest="9" * 64)

    def test_approval_must_bind_exact_manifest_digest(self):
        body = self._body()
        body["manifest_digest"] = "9" * 64
        envelope = self._resign_with(self._envelope(), body)
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "BINDING_MISMATCH:manifest_digest"
        ):
            self._verify(envelope)

    def test_approval_must_bind_previous_manifest_digest(self):
        body = self._body()
        body["previous_manifest_digest"] = "9" * 64
        envelope = self._resign_with(self._envelope(), body)
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "BINDING_MISMATCH:previous_manifest_digest"
        ):
            self._verify(envelope)

    def test_approval_must_bind_snapshot_digest(self):
        body = self._body()
        body["snapshot_sha256"] = "9" * 64
        envelope = self._resign_with(self._envelope(), body)
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "BINDING_MISMATCH:snapshot_sha256"
        ):
            self._verify(envelope)

    def test_approval_must_bind_every_namespace_high_water(self):
        body = self._body()
        body["namespace_heads_digest"] = "9" * 64
        envelope = self._resign_with(self._envelope(), body)
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "BINDING_MISMATCH:namespace_heads_digest"
        ):
            self._verify(envelope)

    def test_approval_must_bind_root_identity_and_signing_key(self):
        body = self._body()
        body["root_signing_key_id"] = "other-root-key"
        envelope = self._resign_with(self._envelope(), body)
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "BINDING_MISMATCH:root_signing_key_id"
        ):
            self._verify(envelope)

    def test_approval_that_was_not_yet_valid_is_rejected(self):
        body = self._body(
            issued_at_utc="2026-12-03T03:10:00Z",
            not_before_utc="2026-12-03T03:10:00Z",
            expires_at_utc="2026-12-03T03:20:00Z",
        )
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "APPROVAL_NOT_YET_VALID"
        ):
            self._verify(self._envelope(body))

    def test_expired_approval_is_rejected(self):
        envelope = self._envelope()
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "APPROVAL_EXPIRED"
        ):
            self._verify(envelope, trusted_now_utc="2026-12-03T03:21:00Z")

    def test_approval_lifetime_cannot_exceed_pinned_policy(self):
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "VALIDITY_EXCEEDS_POLICY"
        ):
            self._body(
                not_before_utc="2026-12-03T03:00:00Z",
                expires_at_utc="2026-12-03T04:00:00Z",
            )

    def test_malformed_trusted_utc_fails_closed(self):
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "TRUSTED_NOW_UTC_INVALID"
        ):
            self._verify(self._envelope(), trusted_now_utc="local-clock")

    def test_noncanonical_approval_json_is_rejected(self):
        raw = json.dumps(
            self._envelope(), sort_keys=True, separators=(",", ":")
        ).encode("utf-8") + b"\n"
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "APPROVAL_NOT_CANONICAL"
        ):
            self._verify(raw)

    def test_duplicate_json_envelope_keys_are_rejected(self):
        raw = (
            b'{"body":{},"approval_digest":"' + b"0" * 64
            + b'","approval_digest":"' + b"1" * 64
            + b'","signatures":[]}'
        )
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "DUPLICATE_JSON_KEY"
        ):
            self._verify(raw)

    def test_unknown_envelope_fields_are_rejected(self):
        envelope = self._envelope()
        envelope["approved"] = True
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "ENVELOPE_FIELDS_INVALID"
        ):
            self._verify(envelope)

    def test_policy_cannot_lower_existing_otr_root_threshold(self):
        low_policy = RecoveryRootBackupApprovalPolicy(
            policy_id="round142-low-threshold-policy",
            revision=1,
            minimum_signatures=1,
            max_validity_seconds=1800,
        )
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "THRESHOLD_BELOW_OTR_ROOT"
        ):
            verify_recovery_root_backup_otr_approval(
                self._envelope(),
                self.backup,
                otr_root_set=self.root_set,
                approval_policy=low_policy,
                expected_otr_root_set_digest=self.root_set.digest,
                expected_policy_digest=low_policy.digest,
                expected_approval_digest="a" * 64,
                expected_approval_sequence=12,
                expected_previous_approval_digest=PREVIOUS_APPROVAL,
                trusted_now_utc=TRUSTED_NOW,
            )

    def test_report_must_be_a_read_only_verified_backup(self):
        unsafe = RecoveryRootBackupVerificationReport(
            backup_id=self.backup.backup_id,
            manifest_digest=self.backup.manifest_digest,
            previous_manifest_digest=self.backup.previous_manifest_digest,
            root_id=self.backup.root_id,
            root_signing_key_id=self.backup.root_signing_key_id,
            root_public_key_sha256=self.backup.root_public_key_sha256,
            snapshot_sha256=self.backup.snapshot_sha256,
            namespace_heads=self.backup.namespace_heads,
            read_only=False,
            restore_performed=False,
        )
        with self.assertRaisesRegex(
            RecoveryRootBackupOtrApprovalError, "NOT_READ_ONLY_VERIFIED"
        ):
            build_recovery_root_backup_otr_approval_body(
                unsafe,
                otr_root_set=self.root_set,
                approval_policy=self.policy,
                approval_id="round142-approval-unsafe",
                approval_sequence=1,
                previous_approval_digest=ZERO,
                requested_by="change-requestor-17",
                change_ticket_id="CHG-2026-142",
                issued_at_utc="2026-12-03T03:00:00Z",
                not_before_utc="2026-12-03T03:00:00Z",
                expires_at_utc="2026-12-03T03:20:00Z",
            )

    def test_approval_is_not_a_restore_authorization(self):
        report = self._verify(self._envelope())
        self.assertFalse(report.restore_authorized)
        self.assertEqual(report.purpose, "BACKUP_ARCHIVE")


if __name__ == "__main__":
    unittest.main()
