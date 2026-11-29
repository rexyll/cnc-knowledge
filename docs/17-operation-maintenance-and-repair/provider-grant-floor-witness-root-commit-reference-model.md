# Synchronous Root Commit Protocol — Local Reference Model (Round111)

**Status:** LOCAL REFERENCE MODEL / NOT PRODUCTION / NOT INDEPENDENTLY TRUSTED  
**Round:** 111  
**Date:** 2026-11-29  
**Related design:** [Production readiness architecture and threat model](provider-grant-floor-witness-production-readiness-architecture-and-threat-model.md)  
**Related earlier work:** Round108 service protocol, Round109 service fake, Round110 durable client journal and service-epoch fencing.

## 1. Purpose

This reference model makes the strict Round111 commit protocol executable as a deterministic local contract. It focuses on the cross-store boundary that the earlier Round109 in-memory fake and Round110 durable client did not model:

- durable request reservation before namespace commit;
- immutable envelope creation and exact read-back;
- immutable reservation-to-envelope binding;
- atomic Root namespace CAS, Root log append and terminal request position;
- synchronous, contiguous Root Continuity Anchor append;
- serving projection materialization only after Root and continuity evidence;
- restart recovery using the same request ID and original canonical request;
- explicit rejection of a Root restored behind an acknowledged continuity suffix.

The model uses synthetic test values only. It does not connect to Production Unified, external systems, CNC controllers or customer environments.

## 2. Files and local persistence layout

Implementation:

- `scripts/spare_parts_provider_grant_floor_witness_root_commit_reference.py`

Focused tests:

- `tests/test_spare_parts_provider_grant_floor_witness_root_commit_reference.py`

The test coordinator uses four local persistence areas:

| Component | Local representation | Role |
|---|---|---|
| Root authority fake | SQLite database | Request reservation, namespace head, Root append log and atomic CommitCAS |
| Immutable archive fake | Content-addressed files | Exact request/record/envelope payload, create-if-absent and digest read-back |
| Root Continuity Anchor fake | Separate SQLite database | Contiguous Root commit ID/position/digest append chain |
| Serving projection fake | Separate SQLite database | Rebuildable namespace head projection |

The files are separate for crash-window tests, but they reside in one local test environment and share the same host, filesystem, user and administrative boundary. This is **not** proof of separate accounts, administrators, regions, credentials, backup operators or failure domains. It must never be described as a production independent trust root.

## 3. Request and commit state model

The Root stores immutable request ID and canonical request digest before any namespace mutation.

| Persisted Root state | Meaning | Recovery rule |
|---|---|---|
| `PREPARED` | Request ID, exact digest and expected head are reserved | Rebuild only the deterministic envelope from the original request and request ID |
| `ENVELOPE_BOUND` | Exact archive version/digest is bound to the reservation | Retry the same CommitCAS against the same expected head |
| `ROOT_COMMITTED_PENDING_CONTINUITY` | Root transaction committed; matching continuity append not yet confirmed | Append/read back the same Root commit ID and digest; never run namespace CAS again |
| `COMMITTED` | Derived client-visible state: Root record and exact continuity entry both verify | Return the original Root result; projection may be replayed |
| `REJECTED` | Terminal CAS conflict | Retain the request tombstone; a genuinely new intent requires a new request ID |
| `ABORTED` | Local model cancelled a reservation before Root commit | Retain the tombstone; the request ID is never reused |

`OUTCOME_UNKNOWN` remains a client knowledge state, not a Root terminal state. Timeouts and unavailable stores never become authoritative `NOT_FOUND`.

The local `abort_request` helper only models a pre-commit tombstone. It does not implement human dual approval, identity proof, ticket binding or a production cancellation authority.

## 4. Strict-profile sequence implemented by the coordinator

1. `PrepareRequest`: SQLite Root atomically reserves request ID, service/epoch/cluster, namespace generation, operation, canonical digest and expected head.
2. `PutIfAbsent`: the coordinator builds a deterministic record and candidate receipt claim. The archive publishes the complete canonical envelope at a content-addressed path without replacing an existing object. It reads back and verifies the exact object digest.
3. `BindEnvelope`: Root immutably binds the archive URI, version and digest to the prepared request.
4. `CommitCAS`: a single Root SQLite transaction compares active service generation and expected namespace sequence/digest, then atomically appends the Root commit log, updates namespace high-water, binds the request result and writes Root predecessor/commit digests.
5. `Root Continuity append`: a second durable store appends the exact Root position and digest, requiring the next contiguous position. The Root predecessor digest and the Continuity Anchor's own predecessor-entry digest are tracked separately; they are different hash chains. An out-of-order append or either predecessor mismatch is rejected.
6. `Projection`: after Root and continuity verification, the service may apply the exact envelope to a separate serving projection. Replays of the same record are idempotent; a gap or changed record is rejected.
7. `GetRequest / GetConfirmedHead`: the caller-visible request status is `COMMITTED` only when the Root record and exact continuity entry both verify. A namespace head is not exposed as confirmed while its latest Root commit is unanchored. Projection lag does not lower or erase the Root commit.

This is deliberately a multi-store protocol, not a cross-database ACID transaction. The local Root database is the namespace commit authority **inside this test model**. In production, both Root and its continuity anchor require independently governed deployment and recovery controls.

## 5. Crash injection and focused tests

The coordinator has deterministic crash points:

- `after_prepare`
- `after_archive_write`
- `after_bind`
- `after_root_commit`
- `after_continuity_append`
- `after_projection`

The focused test suite contains 14 test methods and covers:

- normal Root + continuity commit and projection;
- restart/recovery at each of the six persisted crash windows;
- same-ID/same-digest replay and changed-payload ID reuse rejection;
- an unreferenced archive object remaining an orphan rather than a commit;
- archive replacement/tampering rejection;
- Root commit remaining unacknowledged while continuity is pending;
- unanchored Root head reads failing closed until the matching continuity record is present;
- separate Root-log and Continuity-entry predecessor digest chains;
- out-of-order continuity append rejection and ordered recovery;
- two prepared requests against the same head producing one CAS winner;
- committed Root state surviving projection lag and idempotent projection replay;
- old service epoch not being replayed into a replacement generation;
- Root restore behind an acknowledged continuity position being quarantined;
- continuity hash-chain tampering detection;
- pre-commit abort tombstone retention;
- candidate receipt claim not being treated as a committed signature/receipt.

The formal ASSET-000093 / ASSET-000094 / ASSET-000095 matrices remain `PROPOSED_NOT_APPROVED / NOT_RUN`. Passing local unit tests does not change formal enterprise scenario approval or execution status.

The focused tests are included in the repository Knowledge Quality workflow. Commit `01bb23f63bb0af561a20a4c7527054765c169fd9` passed [Knowledge Quality run 46268102235](https://github.com/rexyll/cnc-knowledge/actions/runs/46268102235): both required jobs succeeded; 952 unit tests ran, CH12 ran 143 numerical resource tests, knowledge lint reported 0 errors / 5 warnings, and the CH17 offline scenario simulation reported 30 scenarios with 0 failures. This is repository CI evidence for the local reference model only, not execution of the formal business failure matrix or production certification.

## 6. Explicit limitations and production blockers

This reference is not:

- an etcd/Raft cluster or multi-process/multi-host linearizable Root;
- an independent account, cloud project, region, administrator or backup domain;
- a WORM/immutable object-store contract or deletion-resistant archive;
- an HSM/KMS signer, hardware trust root or Root-signed continuity checkpoint;
- a signed service or Root receipt implementation;
- a production mTLS, RBAC/ABAC or dual-control authorization system;
- an implementation of Root-of-roots anti-rollback protection;
- an integration of Round110 `DurableWitnessClient` or its SQLite request journal with a remote network service;
- a production backup, restore, RPO/RTO or SLO proof.

The `candidate_receipt_claim` is deterministic unsigned claim data only. It is not a signature and cannot prove a commit. The SQLite database's `BEGIN IMMEDIATE` serializes local writers, but it does not prove distributed consensus. The local continuity chain can be rewritten by an actor who can alter its database. The content-addressed file is locally write-once by code path, not WORM against a privileged filesystem administrator.

The ultimate Root Continuity Anchor primitive, separate recovery identities, retention/deletion controls, legal hold, Root log replication and disaster-recovery authority remain unresolved. R111-09 and R111-10 remain `BLOCKING`.

## 7. Safety boundary

Production Unified schema-v2 remains the sole production authority. No Root service, cloud resource, PKI, KMS/HSM, production network or business data was provisioned or contacted by this local model. No migration, Restore, business activation or Cutover is performed. All mismatches, ambiguous outcomes and missing continuity evidence fail closed.
