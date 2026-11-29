# Provider Grant Floor Witness — Durable Client Request Journal Reference Model

## Purpose

Round110 adds a local SQLite client request journal for the Round108/109 monotonicity-witness protocol. Its narrow purpose is to preserve the exact request identity and canonical payload across a client-process restart, so an unknown outcome is never resolved by inventing a replacement request ID or reconstructing a different request.

This is a local test reference model. It is not a production client, remote transport, or independent anti-rollback authority.

## Persisted request identity

Each immutable request row binds:

- request ID;
- operation (Initialize or AdvanceCAS);
- witness ID and isolated migration namespace;
- RFC 8785 canonical request bytes and request digest;
- local creation time in Unix milliseconds.

The canonical request binds protocol format, operation, witness, namespace, and the complete operation payload. The request ID is the idempotency key and is deliberately not embedded in the canonical payload digest.

## State machine and event journal

State changes are append-only events chained by SHA-256:

- PENDING: request bytes and request ID were committed to SQLite before network/service invocation;
- OUTCOME_UNKNOWN: the client cannot determine whether the service committed;
- COMMITTED: a caller has supplied a receipt digest after independently validating the service receipt;
- REJECTED: terminal rejection.

A retry from OUTCOME_UNKNOWN to PENDING is permitted only when the caller explicitly asserts that the service proved the original request was not committed. The exact canonical request and original request ID remain unchanged. The journal does not itself authenticate that evidence; a future service-client coordinator must verify GetRequest and its authenticated result before authorizing retry.

SQLite uses WAL and synchronous=FULL for file-backed journals. Request and event rows have update/delete triggers. verify_integrity rechecks canonical request bytes, request digest, event sequence, event hash chain, state transitions, and event-specific bindings.

## Crash and recovery contract

1. Create the journal request and commit the transaction.
2. Only then invoke the service using the stored request ID and canonical payload.
3. If the response is lost or the service is unavailable, append OUTCOME_UNKNOWN.
4. After process restart, enumerate PENDING and OUTCOME_UNKNOWN requests.
5. Query GetRequest with the original request ID before any retry.
6. If a committed result is returned, verify the receipt against the independently pinned service identity, epoch, key ID and public key, and compare its request digest with the journal.
7. The GetRequest lookup and any exact retry must be fenced by the pinned service ID and service epoch, checked atomically by the service before request lookup, replay, or mutation. A mismatch is not a not-found result.
8. Only if the same pinned service generation explicitly proves no committed result exists may the exact stored request be retried with the same request ID.
9. If the service is unavailable, the response is ambiguous, or trust metadata differs, keep the request unresolved and fail closed.

End-to-end coordinator: `scripts/spare_parts_provider_grant_floor_witness_durable_client.py` implements persist-before-send, GetRequest-first recovery, receipt verification against a pinned service ID/epoch/key ID/public key/trust revision/policy revision, and exact same-ID replay only after GetRequest proves non-commit. `mark_committed` remains a low-level journal primitive that accepts a digest; the coordinator calls it only after receipt verification. Direct callers must not treat the journal API itself as a signature verifier.

## Integrity and trust limits

- A local SQLite hash chain detects accidental or unsophisticated local edits, but a privileged attacker able to replace the database and recompute all hashes can rewrite it. It is not an independently protected high-water mark.
- SQLite triggers are defense-in-depth, not tamper-proof storage.
- The journal stores no private key, credential, or trusted public key.
- Service ID, epoch, key ID, trust revision, and policy revision must be pinned and checked by the eventual client coordinator; this local journal alone does not establish trust continuity.
- Process restart persistence applies to the local journal only. The Round109 in-memory service fake remains volatile and loses its records and idempotency cache when its process is recreated. A new service epoch prevents the old client from treating the new instance's empty request cache as proof that the old generation did not commit; it does not itself make the epoch durable or independently monotonic.
- No production service, production authority, migration, Restore, activation, or Cutover is involved.

## Validation

The Round110 unit tests cover write-before-send state (PENDING), canonical request idempotency and ID-reuse rejection, reopen/recovery of OUTCOME_UNKNOWN, proof-gated exact retry, terminal committed/rejected states, immutable-row triggers, request-row tampering, event-chain tampering, namespace/operation/digest validation, and concurrent duplicate preparation.

Latest Knowledge Quality validation for the lazy request-ID allocation regression fix: run 46260863461, both required jobs successful; full suite 918 tests with 40 environment skips; CH12 numerical resource tests successful (143 tests).

## Remaining work

- Add a coordinator that connects the journal to the service fake and performs GetRequest recovery, pinned receipt verification, exact retry, and journal state updates end to end.
- Persist and compare service identity/epoch/key/trust/policy revision in the client's trust configuration; changes must fail closed.
- Exercise process restart at each crash boundary, including after service commit but before journal COMMITTED.
- Keep the distinction between a durable client journal and a durable, independently administered monotonicity service explicit.


## End-to-end client coordinator

The Round110 implementation now includes `scripts/spare_parts_provider_grant_floor_witness_durable_client.py`. It commits the canonical request to SQLite before sending, performs GetRequest-first recovery, retries only after the service proves the original request was not committed, and preserves the original request ID and payload. Receipt verification uses an out-of-band pinned public key and checks service ID, epoch, key ID, trust revision, policy revision, request identity/digest, operation, witness/namespace and record digest. If a result exists but its receipt or trust context cannot be verified, the journal remains OUTCOME_UNKNOWN rather than being marked COMMITTED.

The Round109 Round107-protocol adapter also supports optional SQLite journal integration. Durable client and adapter calls carry an expected service ID and epoch on GetRequest, Initialize, AdvanceCAS, GetHead, and GetRecord; the reference service validates these preconditions inside the same lock as lookup/replay/mutation. An epoch mismatch is rejected before treating a missing request as proof of non-commit. End-to-end tests cover Initialize, AdvanceCAS, pre-commit failure, post-commit lost response followed by journal reopen, service outage followed by recovery, and epoch mismatch. Validation: [Knowledge Quality run 46261609378](https://github.com/rexyll/cnc-knowledge/actions/runs/46261609378), both required jobs successful; full suite 925 tests with 40 environment skips; CH12 numerical tests 143 passed.

Remaining production gaps: the Round109 service is still an in-memory volatile fake, and its constructor-supplied epoch is not a durable monotonic authority. The local SQLite journal cannot prevent whole-file rewrite, tail truncation, deletion, or snapshot rollback by an actor with filesystem access. A production service must implement authenticated service-ID/epoch preconditions atomically, retain idempotency outcomes across the required recovery horizon, and protect its epoch/high-water state in an independently administered failure domain.


## Adapter journal recovery ordering

When the optional SQLite journal is enabled on the Round107 adapter, every replay now begins with GetRequest using the original request ID. A committed result is verified and recorded; only an explicit not-found result authorizes sending the exact journaled request again. An unavailable GetRequest leaves the journal unresolved and fails closed. A restart test closes/reopens SQLite after a committed response is lost, then confirms the adapter finds the same request ID and recovers the result without allocating a replacement ID.

Validation: [Knowledge Quality run 46262085892](https://github.com/rexyll/cnc-knowledge/actions/runs/46262085892), both required jobs successful; 926 full-suite tests with 40 environment skips; CH12 numerical resource suite passed 143 tests.


## Concurrent recovery and integrity validation

Added coverage for deletion of the first event after bypassing SQLite triggers, trust-revision mismatch, and two independent SQLite connections recovering the same OUTCOME_UNKNOWN request concurrently. The concurrency test exposed a race where one client had already committed while another still attempted retry authorization; the client now reloads the journal after a transition conflict and accepts a terminal COMMITTED/REJECTED state rather than resending. The Round107 adapter's optional journal path also locates the original request by operation, witness, namespace and canonical payload, then uses GetRequest-first recovery after restart for Initialize and AdvanceCAS.

Validation: [Knowledge Quality run 46262626337](https://github.com/rexyll/cnc-knowledge/actions/runs/46262626337), both required jobs successful; full suite 934 tests with 40 environment skips; CH12 numerical resource job successful.


## Expanded validation

The latest suite covers client restart after lost Initialize and AdvanceCAS responses, service outage recovery, pre-commit exact replay, concurrent independent clients, request/event tampering and event deletion, record payload tampering, trust epoch/policy revision mismatch, signing-key rotation with old-trust rejection and new-trust recovery, and Round107 adapter journal recovery for Initialize and AdvanceCAS across journal reopen.

Latest validation: [Knowledge Quality run 46263008402](https://github.com/rexyll/cnc-knowledge/actions/runs/46263008402), both required jobs succeeded; 936 unit tests ran with 40 environment skips; CH12 numerical resource suite passed 143 tests.

## Round110 completion

Round110 is complete. The local SQLite request journal, persist-before-send coordinator, GetRequest-first recovery, exact same-request replay, receipt/trust verification, restart recovery for Initialize and AdvanceCAS, optional Round107 adapter integration, multi-client concurrency, journal tamper detection, event deletion detection, signing-key rotation tests, and service-epoch-fenced recovery are implemented. Final validation: [Knowledge Quality run 46263869417](https://github.com/rexyll/cnc-knowledge/actions/runs/46263869417), both required jobs succeeded; 938 unit tests ran with 40 environment skips; CH12 numerical resource tests passed 143 tests; knowledge lint reported 0 errors.

Limitations remain explicit: the service is still a volatile in-process fake, and local SQLite does not prevent whole-file rewrite, tail truncation, or snapshot rollback by an actor with filesystem access.

## Round111 plan — Production-readiness architecture and threat model

Produce an architecture decision record, trust-boundary diagram, threat model, failure matrix, operations/DR checklist, and production acceptance criteria for an independently administered monotonicity witness service. Compare Etcd/Raft and managed consistency-store options; define quorum, linearizable CAS, service epochs, independent high-water protection, PKI/mTLS, RBAC/ABAC, KMS/HSM, immutable audit, backup/DR and SLO/RPO/RTO. Design and offline review only; no production deployment or connection.

## Service-epoch-fenced recovery

The client now supplies its pinned `service_id` and `service_epoch` as explicit preconditions to every GetRequest and exact Initialize/AdvanceCAS replay. The reference fake checks those preconditions while holding its service lock and before checking the idempotency cache or modifying a head. The Round107 adapter uses the same fence for GetRequest, GetHead, GetRecord and writes.

This closes an important generation-boundary ambiguity: after the old service generation committed a request but lost its response, replacing the volatile fake with an empty instance at a new epoch must not let GetRequest(NotFound) authorize a replay in that new generation. The regression test proves the old request remains OUTCOME_UNKNOWN and the replacement service remains uninitialized. A wrong pinned epoch on a not-yet-dispatched request leaves it PENDING and causes no service-side write.

A production remote service must enforce the expected service identity/epoch as an authenticated, atomic request precondition. A client-side metadata check alone is subject to a time-of-check/time-of-use race. The local fake's constructor-supplied epoch is test data, not a durable epoch authority; a production epoch must be protected by the independently administered trust/anti-rollback mechanism described in the monotonicity service protocol.


## Service-epoch-fenced recovery

All DurableWitnessClient and Round107 adapter reads/writes/retries now carry a pinned service ID and epoch. The local service validates the expected generation under the same lock and before idempotency lookup, head reads, record reads, or mutation. A new empty service instance at a new epoch therefore cannot return a NotFound that authorizes replay of a request that may have committed in the old generation. Wrong-epoch first attempts are rejected before any service-side write.

Validation: [Knowledge Quality run 46263869417](https://github.com/rexyll/cnc-knowledge/actions/runs/46263869417), both required jobs passed; 938 unit tests ran with 40 environment skips; CH12 numerical resource tests passed 143 tests. The fake's constructor-supplied epoch is not a durable or independent monotonic trust root; production must enforce the generation precondition inside the authenticated server-side transaction.