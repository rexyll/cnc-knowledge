# Round111 Root durable client adapter — local integration boundary

**Status:** LOCAL REFERENCE INTEGRATION / NOT PRODUCTION / CI PENDING  
**Date:** 2026-11-29  
**Related model:** [Synchronous Root Commit Protocol — Local Reference Model](../../docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-commit-reference-model.md)  
**Related Round110 work:** Durable Request Journal and `DurableWitnessClient`

## 1. Objective

This addition connects a durable client-side request journal to the Round111 local Root commit coordinator. It carries the Round110 lifecycle forward:

1. persist the exact request before any Root call;
2. on restart or an unknown outcome, call `GetRequest` first;
3. resume an existing Root request with its original request ID and canonical bytes;
4. authorize an exact retry only after Root proves the request absent in the same pinned service generation;
5. mark the client request `COMMITTED` only after Root and the exact Root Continuity Anchor entry verify;
6. keep outages, generation mismatch, incomplete evidence and verification errors unresolved/fail-closed.

All values and stores are synthetic local test data. The adapter does not connect to a network service or production environment.

## 2. Why the Round110 journal format is not reused verbatim

The Round110 Witness Service v1 journal canonicalizes this request shape:

`format, operation, witness_id, namespace_id, payload`

Round111 Root must additionally bind service identity, service epoch, cluster identity, namespace generation, expected sequence and record digest, key ID, trust revision and policy revision. Its request digest also uses a Root-specific domain.

Reusing the Round110 digest for the Root request would make two different canonical request contracts appear interchangeable. That is not safe for idempotency, retry or trust binding. The original Round110 tables, digest domain and DurableWitnessClient remain unchanged.

The Root reference model now exports `build_root_request()` and `root_request_digest()` as the single canonical construction path shared by Root reservation and its client journal. The adapter's stored bytes are compared byte-for-byte with the Root's returned immutable request.

## 3. Components added

| File | Responsibility |
|---|---|
| `scripts/spare_parts_provider_grant_floor_witness_root_durable_client.py` | Root-specific journal and durable client adapter |
| `tests/test_spare_parts_provider_grant_floor_witness_root_durable_client.py` | Restart, crash-window, epoch, idempotency, concurrency and tamper tests |
| `scripts/spare_parts_provider_grant_floor_witness_root_commit_reference.py` | Shared canonical Root request construction and digest |

The new `SQLiteRootCommitClientJournal` uses its own format identifier and SQLite tables. It persists exact canonical Root request bytes before sending, retains immutable request rows, appends hash-chained state events, rejects request-ID reuse with a changed digest, detects event-chain tampering and scans `PENDING` / `OUTCOME_UNKNOWN` requests after restart.

The `DurableRootCommitClient` is a local adapter over the Root coordinator. It is deliberately not named or represented as a production network client.

## 4. State and recovery contract

| Client state | Root lookup | Client action |
|---|---|---|
| `PENDING` | `GetRequest` returns an existing request | Compare exact canonical bytes and digest; resume the same request |
| `PENDING` | Same-generation `GetRequest` returns authoritative absence | Send the already persisted exact request with its original ID |
| `OUTCOME_UNKNOWN` | Existing Root request found | Resume it; do not create a replacement request |
| `OUTCOME_UNKNOWN` | Root unavailable or generation not provable | Remain `OUTCOME_UNKNOWN`; no retry |
| `OUTCOME_UNKNOWN` | Same-generation Root absence is authoritative | Append exact-retry authorization and resend only the same canonical request and ID |
| `ROOT_COMMITTED_PENDING_CONTINUITY` | Root commit exists, anchor evidence incomplete | Recover the exact Root commit/continuity append; do not repeat namespace CAS |
| `COMMITTED` | Root commit and exact continuity entry verify | Persist terminal client evidence and return |
| Root `REJECTED` / `ABORTED` | Exact stored request verified | Persist terminal `REJECTED` state |

A newer service epoch or changed cluster cannot prove absence for an earlier generation. The client checks the pinned service ID/epoch/cluster and local Root key/trust/policy context before attempting recovery. The Root API independently rejects a mismatched active generation.

The client verifies:
- exact canonical Root request bytes and request digest;
- request ID and all pinned service/trust fields;
- Root log consistency against the full continuity chain;
- the exact commit ID, Root commit digest and Root predecessor digest at the anchored position.

The coordinator remains responsible for rebuilding the serving projection from the already committed immutable envelope. Projection is not a commit authority.

## 5. Focused test coverage

The new suite contains 9 test methods, including:
- persist-before-send and byte-for-byte Root request digest equality;
- recovery after all six Root protocol crash points, including client journal close/reopen;
- pending Root commit recovery without resubmitting Prepare/CommitCAS;
- GetRequest-first behavior and outage retention as `OUTCOME_UNKNOWN`;
- service-generation change does not authorize cross-epoch retry;
- same-ID replay idempotency and changed-intent rejection;
- terminal CAS conflict;
- two independent client journal connections concurrently submitting the same request;
- client journal event-chain tampering detection.

The six recovery checkpoints are the existing Root coordinator injection points: `after_prepare`, `after_archive_write`, `after_bind`, `after_root_commit`, `after_continuity_append`, and `after_projection`.

## 6. CI evidence and implementation status

The initial integration runs intentionally remain recorded as failures in `TaskHistory/TaskHistory-2026-11-29.md`. They exposed and drove fixes for:
- concurrent journal terminal transitions (`COMMITTED → COMMITTED`);
- an over-escaped request-ID end anchor;
- a delayed exact BindEnvelope call after another coordinator had advanced the Root request;
- delayed deterministic envelope reconstruction after another coordinator had advanced beyond PREPARED.

The Root implementation now reconstructs the envelope only from its immutable canonical request and accepts exact same-reference binding as a no-op in later bound/forward states. A different reference remains an integrity failure. An ABORTED-before-bind request has no bound reference and cannot resume.

Final [Knowledge Quality run 46269488349](https://github.com/rexyll/cnc-knowledge/actions/runs/46269488349) for head `004332aa56adf7320713a020699bac38b436be56` completed successfully:
- both required workflow jobs passed;
- 962 repository tests ran successfully, with 40 environment-gated skips;
- CH12 numerical resource tests: 143 passed;
- knowledge structure/data validation: 0 errors (200 Markdown files, 655 internal links);
- CH17 offline simulation: 30 scenarios simulated, 0 failures, `business_test_status=NOT_RUN`, `external_connections=NO`, `writes=NO`.

This is acceptance of the local reference-model contract only. It does not change any formal matrix approval/execution state or remove R111-09/R111-10 blockers. The next implementation target is ordered continuity backlog reconciliation with bounded batches and restart recovery.
 
## 7. Explicit limitations

This is still a local contract model:
- local journal, Root SQLite, Continuity SQLite and archive share the same host/filesystem/administrative boundary;
- SQLite transactions and WAL do not provide distributed consensus or independent anti-rollback;
- there is no real HTTP/gRPC transport, mTLS, production PKI, RBAC/ABAC, key rotation service or signed Root receipt;
- the candidate receipt in the archive remains unsigned claim data;
- no multi-host failure-domain test, WORM archive, Root-of-roots, external backup authority, RPO/RTO or production SLO has been proven;
- the durable client journal is not a secure secret store and must not hold private keys.

ASSET-000093, ASSET-000094 and ASSET-000095 remain `PROPOSED_NOT_APPROVED / NOT_RUN`. R111-09 and R111-10 remain `BLOCKING`. This work does not approve deployment, migration, Restore, business activation or Cutover.
