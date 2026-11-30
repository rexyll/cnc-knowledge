from __future__ import annotations

import hashlib
import json
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID

from scripts.spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle import (
    _policy_snapshot_bytes,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history import (
    PolicyHistoryAuthoritySnapshot,
    TrustPolicyHistoryAnchorCheckpoint,
    TrustPolicyHistoryDecision,
    TrustPolicyHistoryStatus,
    TrustPolicySnapshotHistoryRecord,
    trust_policy_history_anchor_signing_bytes,
    trust_policy_snapshot_record_signing_bytes,
    verify_trust_policy_snapshot_history,
)
from scripts.spare_parts_provider_grant_floor_witness_time_authority_revocation import TrustPolicySnapshot

UTC = timezone.utc
NOW = datetime.now(UTC).replace(microsecond=0)


def _usage(*, ca: bool, digital_signature: bool = True, crl_sign: bool = False):
    return x509.KeyUsage(
        digital_signature=digital_signature,
        content_commitment=False,
        key_encipherment=False,
        data_encipherment=False,
        key_agreement=False,
        key_cert_sign=ca,
        crl_sign=crl_sign,
        encipher_only=False,
        decipher_only=False,
    )


class TrustPolicyHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        root_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI05 Policy History Root")])
        cls.root_cert = (
            x509.CertificateBuilder()
            .subject_name(root_name)
            .issuer_name(root_name)
            .public_key(cls.root_key.public_key())
            .serial_number(30001)
            .not_valid_before((NOW - timedelta(days=365)).replace(tzinfo=None))
            .not_valid_after((NOW + timedelta(days=365)).replace(tzinfo=None))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(_usage(ca=True, crl_sign=True), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cls.root_key.public_key()), critical=False)
            .sign(cls.root_key, hashes.SHA256())
        )
        cls.root_der = cls.root_cert.public_bytes(serialization.Encoding.DER)

        cls.authority_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        authority_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Independent Policy History Authority")])
        cls.authority_cert = (
            x509.CertificateBuilder()
            .subject_name(authority_name)
            .issuer_name(authority_name)
            .public_key(cls.authority_key.public_key())
            .serial_number(30002)
            .not_valid_before((NOW - timedelta(days=30)).replace(tzinfo=None))
            .not_valid_after((NOW + timedelta(days=30)).replace(tzinfo=None))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(_usage(ca=True), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cls.authority_key.public_key()), critical=False)
            .sign(cls.authority_key, hashes.SHA256())
        )
        cls.authority_der = cls.authority_cert.public_bytes(serialization.Encoding.DER)
        cls.authority = PolicyHistoryAuthoritySnapshot(
            authority_id="tai05-policy-history-authority",
            revision=3,
            effective_from=NOW - timedelta(days=20),
            effective_until=NOW + timedelta(days=20),
            signing_certificate_der=cls.authority_der,
        )

    def setUp(self):
        self.policy_id = "tai05-history-policy"

    def _policy(self, revision: int) -> TrustPolicySnapshot:
        return TrustPolicySnapshot(
            policy_id=self.policy_id,
            revision=revision,
            effective_from=NOW - timedelta(days=60),
            effective_until=NOW + timedelta(days=60),
            trust_anchor_certificates_der=(self.root_der,),
            allowed_signature_hashes=("sha256", "sha384", "sha512"),
            max_crl_bytes=4 * 1024 * 1024 + (revision - 7) * 1024,
        )

    def _record(self, policy, previous_digest=None, recorded_at=None, *, authority=None, signing_key=None, raw_snapshot=None):
        authority = authority or self.authority
        signing_key = signing_key or self.authority_key
        snapshot_bytes = raw_snapshot if raw_snapshot is not None else _policy_snapshot_bytes(policy)
        placeholder = TrustPolicySnapshotHistoryRecord(
            policy_id=policy.policy_id,
            revision=policy.revision,
            snapshot_bytes=snapshot_bytes,
            snapshot_sha256=hashlib.sha256(snapshot_bytes).hexdigest(),
            previous_record_digest=previous_digest,
            recorded_at=recorded_at or (NOW + timedelta(seconds=policy.revision - 7)),
            authority_id=authority.authority_id,
            authority_revision=authority.revision,
            authority_snapshot_digest=authority.snapshot_digest,
            signature_algorithm="rsa-pkcs1v15-sha256",
            signature=b"placeholder",
        )
        signature = signing_key.sign(
            trust_policy_snapshot_record_signing_bytes(placeholder),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return replace(placeholder, signature=signature)

    def _chain(self, count=3, first_revision=7, *, authority=None, signing_key=None):
        records = []
        previous = None
        for offset in range(count):
            policy = self._policy(first_revision + offset)
            record = self._record(
                policy,
                previous,
                authority=authority,
                signing_key=signing_key,
            )
            records.append(record)
            previous = record.record_digest
        return tuple(records)

    def _checkpoint(self, records, *, first_revision=None, head_record_digest=None, authority=None, signing_key=None, created_at=None):
        authority = authority or self.authority
        signing_key = signing_key or self.authority_key
        head = records[-1]
        placeholder = TrustPolicyHistoryAnchorCheckpoint(
            policy_id=head.policy_id,
            first_revision=first_revision if first_revision is not None else records[0].revision,
            head_revision=head.revision,
            head_record_digest=head_record_digest or head.record_digest,
            head_snapshot_sha256=head.snapshot_sha256,
            created_at=created_at or NOW + timedelta(hours=1),
            authority_id=authority.authority_id,
            authority_revision=authority.revision,
            authority_snapshot_digest=authority.snapshot_digest,
            signature_algorithm="rsa-pkcs1v15-sha256",
            signature=b"placeholder",
        )
        signature = signing_key.sign(
            trust_policy_history_anchor_signing_bytes(placeholder),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return replace(placeholder, signature=signature)

    @staticmethod
    def _readback(records):
        return {record.revision: record.snapshot_bytes for record in records}

    def _verify(self, records, checkpoint=None, readback=None, authority=None):
        checkpoint = checkpoint or self._checkpoint(records)
        return verify_trust_policy_snapshot_history(
            records,
            readback_snapshots=self._readback(records) if readback is None else readback,
            trusted_checkpoint=checkpoint,
            authority_snapshot=authority or self.authority,
        )

    def test_valid_contiguous_history_and_checkpoint_are_accepted(self):
        records = self._chain()
        result = self._verify(records)
        self.assertEqual(result.decision, TrustPolicyHistoryDecision.ACCEPT)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.VERIFIED)
        self.assertEqual(result.verified_record_count, 3)
        self.assertEqual(result.observed_first_revision, 7)
        self.assertEqual(result.observed_head_revision, 9)
        self.assertTrue(result.local_only)

    def test_mutated_readback_snapshot_requires_quarantine(self):
        records = self._chain()
        readback = self._readback(records)
        readback[8] = readback[8] + b" "
        result = self._verify(records, readback=readback)
        self.assertEqual(result.decision, TrustPolicyHistoryDecision.QUARANTINE_REQUIRED)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.SNAPSHOT_MUTATED)

    def test_missing_historical_snapshot_requires_quarantine(self):
        records = self._chain()
        readback = self._readback(records)
        del readback[8]
        result = self._verify(records, readback=readback)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.SNAPSHOT_MISSING)

    def test_extra_unreferenced_snapshot_requires_quarantine(self):
        records = self._chain()
        readback = self._readback(records)
        readback[99] = b"orphan"
        result = self._verify(records, readback=readback)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.SNAPSHOT_SET_MISMATCH)

    def test_tampered_record_signature_requires_quarantine(self):
        records = self._chain()
        bad_signature = records[1].signature[:-1] + bytes([records[1].signature[-1] ^ 1])
        tampered = (records[0], replace(records[1], signature=bad_signature), records[2])
        result = self._verify(tampered)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.RECORD_SIGNATURE_INVALID)

    def test_changed_embedded_snapshot_invalidates_signed_record(self):
        records = self._chain()
        changed = records[1].snapshot_bytes + b" "
        tampered = (records[0], replace(records[1], snapshot_bytes=changed), records[2])
        result = self._verify(tampered)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.RECORD_SIGNATURE_INVALID)

    def test_snapshot_payload_digest_mismatch_is_rejected_even_when_record_is_resigned(self):
        policy = self._policy(7)
        payload = json.loads(_policy_snapshot_bytes(policy).decode("utf-8"))
        payload["snapshot_digest"] = "0" * 64
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        record = self._record(policy, raw_snapshot=raw)
        checkpoint = self._checkpoint((record,))
        result = self._verify((record,), checkpoint=checkpoint)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.SNAPSHOT_INVALID)

    def test_noncanonical_snapshot_json_is_rejected(self):
        policy = self._policy(7)
        raw = _policy_snapshot_bytes(policy) + b"\n"
        record = self._record(policy, raw_snapshot=raw)
        checkpoint = self._checkpoint((record,))
        result = self._verify((record,), checkpoint=checkpoint)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.SNAPSHOT_INVALID)

    def test_truncated_history_head_is_detected_as_revision_rollback(self):
        records = self._chain()
        truncated = records[:2]
        checkpoint = self._checkpoint(records)
        result = self._verify(truncated, checkpoint=checkpoint, readback=self._readback(truncated))
        self.assertEqual(result.status, TrustPolicyHistoryStatus.REVISION_ROLLBACK)

    def test_missing_history_prefix_is_detected(self):
        records = self._chain()
        truncated = records[1:]
        checkpoint = self._checkpoint(records)
        result = self._verify(truncated, checkpoint=checkpoint, readback=self._readback(truncated))
        self.assertEqual(result.status, TrustPolicyHistoryStatus.HISTORY_PREFIX_MISSING)

    def test_empty_history_against_nonempty_checkpoint_is_rollback(self):
        records = self._chain()
        checkpoint = self._checkpoint(records)
        result = self._verify((), checkpoint=checkpoint, readback={})
        self.assertEqual(result.status, TrustPolicyHistoryStatus.REVISION_ROLLBACK)

    def test_revision_gap_is_detected(self):
        first = self._record(self._policy(7))
        third = self._record(self._policy(9), first.record_digest)
        records = (first, third)
        checkpoint = self._checkpoint(records)
        result = self._verify(records, checkpoint=checkpoint)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.REVISION_GAP)

    def test_broken_previous_record_digest_is_detected(self):
        first = self._record(self._policy(7))
        second = self._record(self._policy(8), "f" * 64)
        records = (first, second)
        checkpoint = self._checkpoint(records)
        result = self._verify(records, checkpoint=checkpoint)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.CHAIN_BROKEN)

    def test_duplicate_revision_is_detected(self):
        first = self._record(self._policy(7))
        records = (first, first)
        checkpoint = self._checkpoint(records)
        result = self._verify(records, checkpoint=checkpoint)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.REVISION_DUPLICATE)

    def test_signed_checkpoint_with_wrong_head_is_detected(self):
        records = self._chain()
        checkpoint = self._checkpoint(records, head_record_digest="f" * 64)
        result = self._verify(records, checkpoint=checkpoint)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.ANCHOR_HEAD_MISMATCH)

    def test_checkpoint_signature_tampering_is_detected(self):
        records = self._chain()
        checkpoint = self._checkpoint(records)
        bad_signature = checkpoint.signature[:-1] + bytes([checkpoint.signature[-1] ^ 1])
        result = self._verify(records, checkpoint=replace(checkpoint, signature=bad_signature))
        self.assertEqual(result.status, TrustPolicyHistoryStatus.ANCHOR_SIGNATURE_INVALID)

    def test_record_authority_revision_mismatch_is_detected(self):
        records = list(self._chain())
        records[1] = replace(records[1], authority_revision=records[1].authority_revision + 1)
        # Re-sign the now mismatching authority revision, so the typed pin check is exercised.
        placeholder = replace(records[1], signature=b"placeholder")
        signature = self.authority_key.sign(
            trust_policy_snapshot_record_signing_bytes(placeholder),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        records[1] = replace(placeholder, signature=signature)
        checkpoint = self._checkpoint(tuple(records))
        result = self._verify(tuple(records), checkpoint=checkpoint)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.AUTHORITY_MISMATCH)

    def test_history_authority_key_must_not_be_a_policy_trust_anchor(self):
        authority = PolicyHistoryAuthoritySnapshot(
            authority_id="root-reused-as-history-authority",
            revision=1,
            effective_from=NOW - timedelta(days=10),
            effective_until=NOW + timedelta(days=10),
            signing_certificate_der=self.root_der,
        )
        records = self._chain(count=1, authority=authority, signing_key=self.root_key)
        checkpoint = self._checkpoint(records, authority=authority, signing_key=self.root_key)
        result = self._verify(records, checkpoint=checkpoint, authority=authority)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.AUTHORITY_KEY_REUSED)

    def test_record_timestamps_must_be_monotonic_and_anchor_must_follow_head(self):
        first = self._record(self._policy(7), recorded_at=NOW)
        second = self._record(self._policy(8), first.record_digest, recorded_at=NOW - timedelta(seconds=1))
        records = (first, second)
        checkpoint = self._checkpoint(records)
        result = self._verify(records, checkpoint=checkpoint)
        self.assertEqual(result.status, TrustPolicyHistoryStatus.TIME_ORDER_INVALID)

    def test_checkpoint_authority_mismatch_is_detected(self):
        records = self._chain()
        wrong_authority = PolicyHistoryAuthoritySnapshot(
            authority_id="different-policy-history-authority",
            revision=1,
            effective_from=NOW - timedelta(days=10),
            effective_until=NOW + timedelta(days=10),
            signing_certificate_der=self.authority_der,
        )
        result = self._verify(records, authority=self.authority, checkpoint=self._checkpoint(
            records,
            authority=wrong_authority,
            signing_key=self.authority_key,
        ))
        self.assertEqual(result.status, TrustPolicyHistoryStatus.AUTHORITY_MISMATCH)


if __name__ == "__main__":
    unittest.main()
