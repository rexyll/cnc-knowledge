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
| `scripts/spare_parts_provider_grant_floor_witness_root_commit_reference.py` | `SQLiteRootAuthority.list_commit_proofs()`, stricter exact-replay checks in `SQLiteRootContinuityAnchor.append()`, `RootContinuityReconciler`, and `RootContinuityBatchResult` |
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

The new suite has 11 test methods covering:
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
- bounded Root proof listing and invalid future cursor rejection.

Test methods include multiple assertions and failure windows; the method count is not a formal production acceptance count.

## 7. CI evidence

The latest main-head [Knowledge Quality run 46274596897](https://github.com/rexyll/cnc-knowledge/actions/runs/46274596897) completed successfully, with both required jobs passing:
- full repository suite: 973 tests ran successfully; 40 environment-gated tests were skipped;
- CH12 numerical-resource suite: 143 tests passed;
- repository structure/data check: `RESULT: PASS (0 errors)`, covering 201 Markdown files and 659 internal links;
- CH17 offline simulation: 30 scenarios, 0 failures, `business_test_status=NOT_RUN`, `external_connections=NO`, `writes=NO`.

The full main-head run covers the current reconciler implementation, its 11-method dedicated test suite, the ASSET-000098 documentation and the task-plan/resource index updates. The successful CI proves only the local synthetic contract and does not constitute a production or formal acceptance-matrix execution.

## 8. Operational usage model

A production worker would be scheduled or invoked by a controlled recovery operator with:
- a fixed maximum batch size approved by service policy;
- a single pinned Root generation;
- separate credentials and network identities for Root and Continuity;
- durable logs recording batch start/end, Root head, Anchor head, count and typed failure;
- rate/concurrency limits and alerting on sustained backlog age or gap/integrity errors.

This repository implementation intentionally provides only the local `run_once` contract. It does not create a scheduler, background thread, automatic retry loop, external API, production dashboard or alert delivery.

## 9. Explicit limitations

- Root SQLite, Anchor SQLite, client journal and archive share the same host, filesystem, OS identity, administrator and backup domain.
- SQLite transaction serialization is not a distributed lease or cross-host leader election.
- No remote transport, mTLS, production PKI, RBAC/ABAC, KMS/HSM, WORM storage, independent administrative domain or Root-of-roots has been implemented.
- No actual multi-host crash, partition, disk-loss, regional DR, RPO/RTO or SLO acceptance was performed.
- This is synthetic local contract evidence only. It does not approve production migration, Restore, activation or Cutover.

R111-09 (cross-fault-domain Root commit/reconciliation) and R111-10 (Root-of-roots continuity and terminal trust anchor) remain BLOCKING. Formal matrix assets ASSET-000093/000094/000095 remain `PROPOSED_NOT_APPROVED / NOT_RUN`.
