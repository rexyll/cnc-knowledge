# Root Commit → Root Continuity Anchor backlog reconciler

**Status:** LOCAL REFERENCE IMPLEMENTATION / CI ACCEPTED (latest main-head run 46274596897)  
**Date:** 2026-11-29  
**Related protocol:** [Synchronous Root Commit Protocol — Local Reference Model](../../docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-commit-reference-model.md)  
**Related client:** [Durable Root Client integration boundary](./provider-grant-floor-witness-root-durable-client-integration.md)

## 1. Purpose

A Root commit may be durable while its synchronous Continuity Anchor append is temporarily unavailable. Such a request remains `ROOT_COMMITTED_PENDING_CONTINUITY` and must not be reported as committed. This reconciler provides a bounded, restartable mechanism to drain an ordered Root commit suffix into the Continuity Anchor after service recovery.

It does not weaken the synchronous acknowledgement rule: client success still requires the exact Root commit and Continuity evidence to verify. The reconciler is an operational recovery path for the already-committed Root log, not an alternative authority.

## 2. Durable cursor and safety invariant

The Continuity Anchor's durable `head_position` is the only resume cursor. There is no separate in-memory queue offset or second persisted checkpoint that could drift from the append ledger.

For each run, the reconciler:
1. verifies the complete Root log and existing Continuity chain against one another;
2. reads the current Anchor `head_position`;
3. fetches no more than the configured number of contiguous Root commit proofs after that position;
4. appends each proof in increasing `root_position` order;
5. re-verifies the complete Root/Anchor relation and reports the remaining suffix.

The central invariant is:

`Anchor.position = n` means the Anchor contains the exact Root commit proofs for every position `1..n`, in order, with both the Root predecessor digest and Anchor-entry predecessor digest checked.

A position is never skipped to make progress. A Root commit beyond the next expected position is rejected as a continuity gap.

## 3. Implementation

| File | Responsibility |
|---|---|
| `scripts/spare_parts_provider_grant_floor_witness_root_commit_reference.py` | bounded proof listing, typed Root/Anchor integrity errors, `RootContinuityReconciler.inspect_backlog()`, backlog snapshots, stable failure classification and `run_once()` |
| `tests/test_spare_parts_provider_grant_floor_witness_root_continuity_reconciler.py` | Bounded batch, ordered append, restart, tamper, validation and concurrency contract tests |

`list_commit_proofs(after_position, limit)` reads a bounded contiguous slice from the immutable Root log and checks the commit body, row identity, digest and declared Root position. Its maximum slice is 1024 entries.

`RootContinuityReconciler.run_once(batch_size=32)` is one bounded pass. The supported batch range is 1–1024. Its result reports the start/end Anchor positions, Root high-water, positions reconciled, remaining count and whether the suffix is drained.

The `crash_after` argument is test-only deterministic fault injection. It interrupts after the Nth proof has been confirmed in the durable Anchor. The next process derives its cursor from the Anchor and continues after the last durable position.

## 4. Idempotency and concurrent workers

An append replay is accepted only when all immutable evidence matches:
- same `root_position`;
- same `commit_id`;
- same `commit_digest`;
- same `previous_root_digest`.

A reused commit ID with different evidence, or a different commit occupying an existing position, raises an integrity error. The append path does not overwrite an existing entry.

Two local reconciler instances may race over the same backlog. SQLite `BEGIN IMMEDIATE` serializes individual Anchor appends; a delayed worker may accept an already-present position only after reading and matching the exact entry. Concurrent workers therefore converge on one ordered prefix. This is a local SQLite concurrency property, not a claim of cross-host distributed coordination.

## 5. Failure and restart behavior

| Failure | Required behavior |
|---|---|
| Worker exits before first append | Anchor head unchanged; next run starts at the same position |
| Worker exits after some appends | Earlier positions remain durable; next run starts after the durable Anchor head |
| Anchor append succeeds but response is lost | Retry exact proof; matching existing entry is returned without a second append |
| Later position is presented before predecessor | Reject with `RootContinuityGap`; do not skip |
| Root log or Root predecessor chain is tampered | Verify before append; fail without adding Anchor entries |
| Anchor chain or head metadata is tampered | Verify before append; fail without adding more entries |
| Root is restored behind an acknowledged Anchor suffix | Fail closed; no truncation or overwrite |
| Duplicate worker has stale cursor | Confirm each existing position by exact evidence; do not trust position alone |
| Batch limit is invalid or exceeds maximum | Reject before processing |

The Anchor is append-only in the reference model. There is no operator “force advance,” truncate, reset, or gap-skipping option.

## 6. Test coverage

The reconciler suite now has 14 test methods covering:
- draining a five-commit backlog in 2/2/1 batches;
- empty backlog;
- mid-batch crash and restart recovery;
- batch and crash-injection bounds;
- out-of-order append rejection and ordered reconciliation;
- exact idempotent append and mismatched replay rejection;
- two independently opened reconcilers converging over an eight-commit suffix;
- Root log tampering;
- Anchor-chain tampering;
- stale Root snapshot / Anchor-ahead fail-closed behavior;
- bounded Root proof listing and invalid future cursor rejection;
- read-only backlog inspection, pending/drained state and no Anchor writes;
- stable typed failure classification with automatic retries disabled.

Test methods include multiple assertions and failure windows; the method count is not a formal production acceptance count.

## 7. CI evidence

The previous reconciler baseline passed [Knowledge Quality run 46274780831](https://github.com/rexyll/cnc-knowledge/actions/runs/46274780831) on main head `5f9d037a5d49ff53a9b4f40c1342ce6bfd2936a0`: 973 tests ran successfully (40 environment skips), CH12 numerical resources 143 passed, repository validation 0 errors (201 Markdown files / 659 internal links), and CH17 offline simulation 30 scenarios / 0 failures with no external connections or writes.

That baseline does not include the operational observability changes in this revision. Acceptance of this revision will be recorded only after its own latest main-head Knowledge Quality run succeeds. CI remains synthetic local-contract evidence, not production or formal matrix acceptance.

## 8. Operational usage model

A production worker would be scheduled or invoked by a controlled recovery operator with:
- a fixed maximum batch size approved by service policy;
- a single pinned Root generation;
- separate credentials and network identities for Root and Continuity;
- durable logs recording batch start/end, Root head, Anchor head, count and typed failure;
- rate/concurrency limits and alerting on sustained backlog age or gap/integrity errors.

This repository implementation intentionally provides only the local `run_once` contract. It does not create a scheduler, background thread, automatic retry loop, external API, production dashboard or alert delivery.

## 9. Read-only backlog inspection and telemetry

`RootContinuityReconciler.inspect_backlog()` performs no writes. It verifies the full Root log and Anchor chain relation, then returns a `RootContinuityBacklogSnapshot` with Root high-water, sampled Anchor head, pending count, first unanchored position, verified state (`VERIFIED_DRAINED` or `VERIFIED_BACKLOG`) and the implementation hard batch maximum.

The Anchor position is sampled before full Root/Anchor verification. If another worker advances the Anchor during inspection, the snapshot may conservatively over-report the remaining suffix. Re-run the read-only inspection when a current view is needed. It never reports an unverified chain as healthy.

The batch result exposes the same drained/backlog state and first unanchored position. These values are observations, not additional persisted progress; the Anchor head remains the sole durable resume cursor.

## 10. Failure classification and operator controls

`classify_root_continuity_failure(error)` maps typed failures to stable categories and an operator action without changing state. Categories include `CONTINUITY_GAP`, `ANCHOR_CHAIN_INVALID`, `ANCHOR_EVIDENCE_CONFLICT`, `ROOT_LOG_INVALID`, `ROOT_BEHIND_ANCHOR`, `ROOT_ANCHOR_DIVERGENCE`, `ROOT_GENERATION_MISMATCH`, `ROOT_REQUEST_CONFLICT` and `STORAGE_FAILURE`.

All classifications set `automatic_retry_allowed=false`. A gap means stop and verify the missing predecessor; never skip. Root/Anchor integrity failures mean stop writes and preserve both stores; do not overwrite, truncate or force-advance. A Root-behind-Anchor condition requires recovery from an independently trusted copy, not acceptance of the stale Root. A storage interruption requires checking store health and performing read-only inspection before a controlled resume under the same pinned service generation.

There is no automatic retry budget or loop. A transient-looking local SQLite error is not proof that the previous operation had no effect. Production policy must separately approve invocation ownership, concurrency controls, batch size, escalation and alert thresholds; this code assigns no production values.

## 11. Backlog age, throughput and alerting limits

The Root log currently has no trusted commit timestamp, and the Anchor entry binds only ordered immutable proof fields. The model can measure positional backlog (`root_head_position - anchor_head_position`) but cannot produce authoritative backlog age, oldest-commit wall-clock time, throughput rate, retry-rate SLO or delay percentile.

Do not derive age from file modification time, local wall clock, client timestamps or CI timestamps. A future production design must select a timestamp authority, define clock-skew and retention semantics, bind the timestamp into authenticated Root commit evidence, and validate monitoring integrity before age-based thresholds are approved. Until then, only verified backlog count/position may be exposed; alert thresholds must be approved outside this codebase.

## 12. Explicit limitations

- Root SQLite, Anchor SQLite, client journal and archive share the same host, filesystem, OS identity, administrator and backup domain.
- SQLite transaction serialization is not a distributed lease or cross-host leader election.
- No remote transport, mTLS, production PKI, RBAC/ABAC, KMS/HSM, WORM storage, independent administrative domain or Root-of-roots has been implemented.
- No actual multi-host crash, partition, disk-loss, regional DR, RPO/RTO or SLO acceptance was performed.
- This is synthetic local contract evidence only. It does not approve production migration, Restore, activation or Cutover.

R111-09 (cross-fault-domain Root commit/reconciliation) and R111-10 (Root-of-roots continuity and terminal trust anchor) remain BLOCKING. Formal matrix assets ASSET-000093/000094/000095 remain `PROPOSED_NOT_APPROVED / NOT_RUN`; this observability layer does not change those statuses.


### 2026-11-29 operations observability extension — final CI acceptance

The operational observability extension (read-only backlog inspection, stable typed failure classification and conservative operator controls) is included in main-head [Knowledge Quality run 46276043088](https://github.com/rexyll/cnc-knowledge/actions/runs/46276043088), commit `1a0aad2e2e28f594bc5202706e74d8bc2881c785`. Both required jobs passed:
- repository unit tests: 976 passed; 40 environment-gated tests skipped;
- CH12 numerical-resource tests: 143 passed;
- strict knowledge validation: `RESULT: PASS (0 errors)`, 202 Markdown files and 661 internal links;
- CH17 offline simulation: 30 scenarios, 0 failures, `business_test_status=NOT_RUN`, `external_connections=NO`, `writes=NO`.

The run includes the 14-method reconciler test suite and the ASSET-000099 operations addendum. The earlier run 46275862593 failed only because the new classification test omitted a `RootGenerationMismatch` import; the failure is preserved in TaskHistory and the missing import was fixed in commit `1a0aad2e`. Neither run is evidence of distributed production recovery or formal acceptance of R111-09/R111-10.
