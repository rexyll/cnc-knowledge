# Root Continuity 运维观测与失败分类

**Status:** LOCAL REFERENCE MODEL ADDENDUM / CI ACCEPTED (main-head run 46276043088)  
**Date:** 2026-11-29  
**Related implementation:** scripts/spare_parts_provider_grant_floor_witness_root_commit_reference.py  
**Related tests:** tests/test_spare_parts_provider_grant_floor_witness_root_continuity_reconciler.py  
**Asset:** ASSET-000099

## 1. Scope

This addendum defines read-only backlog inspection, stable failure classification and conservative operator controls for the Root Commit → Continuity Anchor reconciler. It does not add a scheduler, a background worker, an automatic retry loop, alert delivery or production thresholds.

## 2. Read-only preflight

RootContinuityReconciler.inspect_backlog() verifies the complete Root log and Anchor chain relation and returns Root high-water, sampled Anchor head, pending count, first unanchored position, VERIFIED_DRAINED or VERIFIED_BACKLOG state, and the implementation hard maximum batch size.

The Anchor head is sampled before full-chain verification. A concurrent worker may advance the Anchor while inspection runs, so a snapshot may conservatively over-report pending positions. The API never writes to either authority. It is an observation, not a new durable cursor; the Anchor head remains the sole resume cursor.

## 3. Failure categories

| Code | Meaning | Operator action |
|---|---|---|
| CONTINUITY_GAP | The next expected predecessor is absent | Stop; verify the missing predecessor; never skip |
| ANCHOR_CHAIN_INVALID | Anchor hash chain or head metadata is invalid | Stop writes; preserve both stores for independent integrity review |
| ANCHOR_EVIDENCE_CONFLICT | Position or commit ID is already bound to different evidence | Stop; do not overwrite or force-advance |
| ROOT_LOG_INVALID | Root log sequence, digest or high-water is invalid | Preserve Root storage; do not rebuild or truncate |
| ROOT_BEHIND_ANCHOR | Root is behind an acknowledged Anchor position | Reject stale Root; recover only from an independently trusted copy |
| ROOT_ANCHOR_DIVERGENCE | Root and Anchor disagree on an acknowledged position | Preserve both chains and escalate independent reconciliation |
| ROOT_GENERATION_MISMATCH | Pinned service ID, epoch or cluster differs | Verify the pinned generation before resuming |
| STORAGE_FAILURE | Local SQLite reports a storage/locking failure | Stop writes; check storage health, then inspect read-only |
| ROOT_REQUEST_CONFLICT / REQUEST_REJECTED | Request or caller precondition conflict | Retain the original request; correct caller/policy inputs without mutating immutable request data |

The classifier always sets automatic_retry_allowed=false. A storage exception does not prove that the last operation had no effect. After an interruption, inspect Root and Anchor first, then resume only under the same pinned generation and from the verified Anchor head.

## 4. Pause and resume rules

Pause immediately on any integrity error, unexplained gap, Root/Anchor mismatch, service-generation mismatch or storage-health failure. Do not truncate either chain, skip a position, replace a request ID, or force-advance the Anchor.

Resume only after the underlying cause is understood, both complete chains verify, Root is not behind Anchor, the intended service generation is pinned, and an operator authorizes one bounded run. Any uncertain append is resolved by exact proof inspection/replay; never by synthesizing new evidence.

Production policy still needs an independent review of invocation ownership, cross-host concurrency, batch size, alert thresholds, escalation paths and maintenance controls. This local model approves none of those values.

## 5. Metric limits

The current Root log has no trusted commit timestamp, and Anchor entries bind only ordered proof fields. The reference model can report backlog positions/count, not authoritative backlog age, oldest wall-clock commit time, throughput rate, latency percentile or age-based SLO.

Do not infer age from file modification time, local wall clock, client timestamps or CI timestamps. Before production age-based alerting, a trusted timestamp authority, clock-skew bound, retention policy and timestamp binding into authenticated Root evidence must be designed and verified.

## 6. Acceptance boundary

This is a local SQLite reference-model extension only. No cross-fault-domain behavior, distributed scheduler, remote transport, WORM, PKI/mTLS, KMS/HSM, Root-of-roots or production operations platform was tested. R111-09 and R111-10 remain BLOCKING. ASSET-000093/000094/000095 remain PROPOSED_NOT_APPROVED / NOT_RUN. No production migration, Restore, activation or Cutover is authorized.


## 7. CI evidence

The current main-head [Knowledge Quality run 46276043088](https://github.com/rexyll/cnc-knowledge/actions/runs/46276043088) at `1a0aad2e2e28f594bc5202706e74d8bc2881c785` passed both required jobs:
- 976 repository tests passed; 40 environment-gated tests skipped;
- CH12 numerical-resource tests: 143 passed;
- strict knowledge validation: 0 errors, 202 Markdown files and 661 internal links;
- CH17 offline simulation: 30 scenarios, 0 failed, no external connections or writes; business acceptance remains NOT_RUN.

The first run `46275862593` remains recorded as failed due to a missing test import; the corrective commit `1a0aad2e` includes the import and the passing rerun. This acceptance applies to the local synthetic model only.
