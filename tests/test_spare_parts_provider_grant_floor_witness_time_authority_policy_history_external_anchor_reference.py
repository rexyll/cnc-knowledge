from __future__ import annotations

import unittest

from scripts.spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_reference import (
    AnchorError, ExternalAnchorReferenceModel, Head, canonical_bytes,
)


class ExternalAnchorReferenceModelTests(unittest.TestCase):
    def setUp(self):
        self.model = ExternalAnchorReferenceModel()
        self.zero = "0" * 64

    def advance(self, request_id="req-1", request=None, record="a" * 64):
        return self.model.advance(request_id=request_id,
            request=request or {"checkpoint": "cp-1"}, record_digest=record,
            expected_sequence=0, expected_record_digest=self.zero)

    def test_archive_root_continuity_order_and_success(self):
        commit, proof = self.advance()
        self.assertEqual((commit.sequence, proof.root_position), (1, 1))
        self.assertEqual(self.model.compare_local_head(
            Head(1, 1, commit.record_digest, commit.envelope_digest, 1)), "MATCH")

    def test_exact_request_replay_returns_original_commit(self):
        first, _ = self.advance()
        second, _ = self.advance()
        self.assertEqual(first, second)

    def test_request_id_reuse_with_different_payload_fails(self):
        self.advance()
        with self.assertRaisesRegex(AnchorError, "IDEMPOTENCY_KEY_REUSE"):
            self.model.advance(request_id="req-1", request={"checkpoint": "other"},
                record_digest="b" * 64, expected_sequence=0,
                expected_record_digest=self.zero)

    def test_local_rollback_is_detected(self):
        self.advance()
        with self.assertRaisesRegex(AnchorError, "LOCAL_ROLLBACK_DETECTED"):
            self.model.compare_local_head(Head(1, 0, self.zero, "", 0))

    def test_unanchored_local_advance_is_rejected(self):
        with self.assertRaisesRegex(AnchorError, "UNANCHORED_LOCAL_ADVANCE"):
            self.model.compare_local_head(Head(1, 1, "b" * 64, "", 1))

    def test_same_sequence_different_digest_is_fork(self):
        commit, _ = self.advance()
        with self.assertRaisesRegex(AnchorError, "FORK_DETECTED"):
            self.model.compare_local_head(Head(1, 1, "b" * 64, commit.envelope_digest, 1))

    def test_continuity_outage_never_returns_success(self):
        self.model.continuity.available = False
        with self.assertRaisesRegex(AnchorError, "COMMIT_UNACKNOWLEDGED"):
            self.advance()
        self.assertEqual(self.model.root.head.sequence, 1)

    def test_unknown_outcome_resolves_after_continuity_recovers(self):
        self.model.continuity.available = False
        with self.assertRaises(AnchorError):
            self.advance()
        self.model.continuity.available = True
        resolved = self.model.get_request("req-1", {"checkpoint": "cp-1"})
        self.assertIsNotNone(resolved)
        self.assertEqual(resolved[0].sequence, 1)

    def test_archive_tampering_blocks_readback(self):
        commit, _ = self.advance()
        self.model.archive.tamper_for_test(commit.envelope_digest, b'{"tampered":true}')
        with self.assertRaisesRegex(AnchorError, "ARCHIVE_OBJECT_MISSING_OR_TAMPERED"):
            self.model.archive.read(commit.envelope_digest)

    def test_canonical_payload_rejects_nan(self):
        with self.assertRaisesRegex(AnchorError, "INVALID_CANONICAL_PAYLOAD"):
            canonical_bytes({"bad": float("nan")})


if __name__ == "__main__":
    unittest.main()
