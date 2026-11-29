from __future__ import annotations
import sqlite3
from pathlib import Path
from scripts.spare_parts_provider_grant_floor_witness_external_anchor import ExternalAnchorCorruption
from scripts.spare_parts_provider_grant_floor_witness_external_anchor_sqlite import SQLiteExternalWitnessAnchor
from scripts.spare_parts_provider_grant_floor_witness_monotonicity import InMemoryMonotonicityWitness, MonotonicityGuardedAnchor
from tests.test_spare_parts_provider_grant_floor_witness_external_anchor_sqlite import SQLiteExternalWitnessAnchorTests

_WITNESS = "witness-round106"
_NAMESPACE = "/cnc/migration/isolated/round106-anchor/"


class MonotonicityGuardTests(SQLiteExternalWitnessAnchorTests):
    def _backup(self, path: Path) -> None:
        with sqlite3.connect(self.path) as source, sqlite3.connect(path) as target:
            source.backup(target)

    def _restore(self, path: Path) -> None:
        with sqlite3.connect(path) as source, sqlite3.connect(self.path) as target:
            source.backup(target)

    def _guard(self, witness=None):
        witness = witness or InMemoryMonotonicityWitness()
        witness.initialize(self.anchor.get_checkpoint(_WITNESS, _NAMESPACE),
                           self.anchor.get_pending(_WITNESS, _NAMESPACE))
        return MonotonicityGuardedAnchor(self.anchor, witness), witness

    def test_old_anchor_snapshot_after_commit_is_rejected(self):
        old = Path(self.temp.name) / "old-anchor.sqlite3"
        self._backup(old)
        guarded, witness = self._guard()
        envelope = self.envelope()
        guarded.prepare(_WITNESS, _NAMESPACE, "transition-rollback", envelope,
                        expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest)
        guarded.commit(_WITNESS, _NAMESPACE, "transition-rollback", envelope)
        self._restore(old)
        reopened = MonotonicityGuardedAnchor(SQLiteExternalWitnessAnchor(self.path, self.registry), witness)
        with self.assertRaises(ExternalAnchorCorruption):
            reopened.get_checkpoint(_WITNESS, _NAMESPACE)

    def test_pending_only_snapshot_rollback_is_rejected(self):
        old = Path(self.temp.name) / "pre-prepare.sqlite3"
        self._backup(old)
        guarded, witness = self._guard()
        envelope = self.envelope()
        guarded.prepare(_WITNESS, _NAMESPACE, "transition-pending", envelope,
                        expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest)
        self._restore(old)
        reopened = MonotonicityGuardedAnchor(SQLiteExternalWitnessAnchor(self.path, self.registry), witness)
        with self.assertRaises(ExternalAnchorCorruption):
            reopened.get_pending(_WITNESS, _NAMESPACE)

    def test_missing_external_record_fails_closed(self):
        guarded = MonotonicityGuardedAnchor(self.anchor, InMemoryMonotonicityWitness())
        with self.assertRaises(ExternalAnchorCorruption):
            guarded.get_checkpoint(_WITNESS, _NAMESPACE)

    def test_witness_advance_failure_leaves_unknown_outcome_fail_closed(self):
        class UnavailableWitness(InMemoryMonotonicityWitness):
            def advance(self, *args, **kwargs):
                raise RuntimeError("simulated external CAS unavailable")
        witness = UnavailableWitness()
        witness.initialize(self.cp, None)
        guarded = MonotonicityGuardedAnchor(self.anchor, witness)
        envelope = self.envelope()
        with self.assertRaises(RuntimeError):
            guarded.prepare(_WITNESS, _NAMESPACE, "transition-unknown", envelope,
                            expected_anchor_revision=0, expected_checkpoint_digest=self.cp.checkpoint_digest)
        with self.assertRaises(ExternalAnchorCorruption):
            guarded.get_pending(_WITNESS, _NAMESPACE)


if __name__ == "__main__":
    import unittest
    unittest.main()
