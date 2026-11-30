# External Anchor Recovery Fault Injection and Audit

- Chapter: CH17 — Operation, Maintenance and Repair
- Round: 118 / TAI-13
- Asset: ASSET-000121
- Status: LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION

## Scope

Exercise recovery restarts at durable state boundaries and preserve a verifiable local audit trail. The implementation extends the SQLite client request journal with an ordered hash-chained event table and adds deterministic test failpoints to the recovery coordinator.

## Failure boundaries

1. After Root request outcome lookup.
2. After client journal moves to ROOT_COMMITTED.
3. After each ordered Continuity proof append.
4. Immediately before client ACKNOWLEDGED commit.
5. Immediately after client ACKNOWLEDGED commit.

A restart must reconcile from persisted Root, Continuity, and journal state without creating duplicate Root commits or continuity proofs. Multiple outstanding Root commits must be backfilled in strict position order.

## Audit record

Each event contains audit position, request ID, event name, canonical JSON details, previous event digest, and its own digest under domain TAI-RECOVERY-AUDIT-v1. The verifier checks contiguous positions and the complete digest chain. Events cover recovery start, Root outcome discovery, journal state changes, continuity proof append, pre-ACK, ACK, retryable outcomes, and selected rejection paths.

## Explicit security limitation

The audit table is in the same SQLite file as Client Journal. Its hash chain detects accidental/simple mutation when the prior digest chain is retained, but it is not WORM, not independently signed, and not independently anchored. An attacker able to rewrite or roll back the database can rewrite the audit history too.

The test suite deliberately restores Root, Continuity, and Client Journal together to a mutually consistent old snapshot. The system sees a valid old state and cannot know that a newer request once existed. This demonstrates the coordinated rollback boundary; it is not a successful anti-rollback control.

## Acceptance matrix

See resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-external-anchor-sqlite-v1.csv, scenarios TAIRF-001 through TAIRF-012.

## Production boundary

No external monotonic Root, independent Continuity service, WORM/transparency log, independently retained signed checkpoint, separate administrator/backup domain, HSM/KMS, mTLS/RBAC service, or production deployment is delivered by this slice. All test results must be labeled LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION.


## CI acceptance

Knowledge Quality Run 46427722849 completed successfully on commit ecb581f5cae985b63545ccf5a770670e83b13e8c. All 22 recovery coordinator tests passed; the repository suite passed 1303 tests with 40 skipped. The 12 TAIRF matrix scenarios are recorded as LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION. The coordinated three-database snapshot rollback scenario intentionally demonstrates an undetectable boundary.
