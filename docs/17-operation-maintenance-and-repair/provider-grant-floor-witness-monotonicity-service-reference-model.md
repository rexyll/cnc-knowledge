# Round109 — Local Monotonicity Witness Service Reference Model

## Status and scope

**Status: implementation in progress; volatile test fake only.** This document describes the executable local model introduced for Round109. It does not claim a production deployment, independent failure domain, persistence, or distributed consensus.

Production Unified schema-v2 remains the only production authority. The model is not wired into Production Unified, SQLite Witness, Etcd business authority, migration, Restore, activation, or Cutover.

## Module and public API

Implementation: \`scripts/spare_parts_provider_grant_floor_witness_service.py\`

Test suite: \`tests/test_spare_parts_provider_grant_floor_witness_service.py\`

| API | Contract |
|---|---|
| \`initialize(witness_id, namespace_id, state, request_id, expected_absent=True)\` | One-time sequence-zero bootstrap; explicit absence precondition |
| \`get_head(witness_id, namespace_id)\` | Current head under the service process lock |
| \`advance_cas(... expected_sequence, expected_record_digest, next_state, request_id)\` | Compare both expected head values and append exactly one sequence |
| \`get_request(request_id)\` | Retrieve the exact committed outcome for an idempotency key |
| \`audit_range(witness_id, namespace_id, from_sequence, to_sequence)\` | Read a bounded append-only audit range |
| \`verify_audit(witness_id, namespace_id)\` | Recompute the audit chain and match every event to its immutable record |
| \`verify_service_receipt(... trusted_public_key, expected context ...)\` | Verify Ed25519 receipt against an out-of-band pinned key and exact request context |

Namespaces are restricted to one isolated migration namespace path. Request IDs are globally unique within the local service fake. A repeated request ID with the same canonical request returns the original result; reuse with a different request or namespace is rejected.

## Canonicalization and cryptographic binding

- State and request digests use RFC 8785 JCS with distinct SHA-256 domain separators.
- Each record binds witness identity, namespace, service epoch, sequence, complete state, state digest, previous record digest, and commit index.
- The receipt binds service identity/epoch, witness/namespace, request ID and digest, operation, previous/current sequence and record digest, commit index, trust/policy revision, and key ID.
- The receipt verifier accepts only a caller-pinned 32-byte Ed25519 public key. The receipt cannot introduce its own trust root.
- Duplicate JSON keys are rejected when state is supplied as JSON bytes/text. Boolean values are not accepted as integer sequence values.
- Caller-owned and returned state objects are deep-copied so mutation outside the service cannot rewrite committed state.

## Atomicity and failure injection

Within one process-local reentrant lock, a successful mutation creates the immutable record, receipt, request outcome, head pointer, and audit event. This models a single local critical section only; it is not a claim of cross-process or distributed atomicity.

Deterministic one-shot failure modes:
- \`before_commit\`: reject before changing the head or request ledger.
- \`after_commit_response_lost\`: commit all local state, then return OUTCOME_UNKNOWN; callers recover by querying the original request ID.
- service unavailable: all authoritative reads and writes fail rather than returning a stale head.

The client-facing recovery rule is to retain the exact original request ID and canonical request. No guessed sequence, new request ID, or synthesized receipt is permitted.

## Verification coverage

The dedicated tests cover explicit bootstrap, idempotent replay, request-ID reuse, CAS mismatch, exact sequence increment, pre-commit failure and retry, post-commit lost-response recovery, unavailable behavior, receipt signature and claim tampering, pinned-key mismatch, namespace isolation, concurrent single-winner CAS, audit-range integrity, audit tampering, duplicate JSON keys, namespace validation, bool-as-integer rejection, and mutation isolation.

## Explicit non-goals and production gaps

This model is volatile and process-local. It does not implement HTTP/gRPC, mTLS, PKI identity, RBAC/ABAC, durable request deduplication, Raft/Etcd/quorum, independent administration, backup/restore governance, anti-rollback hardware, KMS/HSM, independent high-water roots, key rotation operations, service SLOs, or disaster recovery. A process restart erases all state and private test key material. A local mutex is not distributed linearizability.

No production use is authorized by this implementation. Any future production adapter must separately prove durable linearizable CAS, request-result retention, independent trust provisioning, service epoch/high-water protection, authenticated authorization, immutable audit, backup/restore resistance, quorum loss behavior, and disaster recovery.


The current state payload is deliberately narrow and exact: `checkpoint_digest`, `pending_transition_id`, `pending_attestation_digest`, and `pending_expected_checkpoint_digest`. The checkpoint digest must be canonical lowercase SHA-256. The three pending fields must be either all null or all present with validated identity/digests; partial pending tuples and unknown state fields are rejected.


## CI verification

The implementation and strict state/receipt validation passed [Knowledge Quality run 46258604499](https://github.com/rexyll/cnc-knowledge/actions/runs/46258604499): both required jobs succeeded; the full unit suite ran 888 tests with 40 environment skips. The next implementation step is a compatibility adapter for the Round107 MonotonicityWitness protocol and failure-semantics tests against MonotonicityGuardedAnchor.

## Round107 adapter integration

Added `scripts/spare_parts_provider_grant_floor_witness_service_adapter.py` to implement the Round107 initialize/read/advance protocol shape over the Round109 service fake. The adapter maps Round107 protocol record digests to service-native record digests: callers retain the legacy protocol digest while service CAS uses the service digest. Guarded Anchor integration tests cover normal prepare/commit, exact retry after a proven pre-commit failure, recovery after a committed response is lost, and fail-closed behavior when the service is unavailable.

Validation: [Knowledge Quality run 46259289180](https://github.com/rexyll/cnc-knowledge/actions/runs/46259289180) passed both required jobs. Full unit suite: 905 tests, 40 environment skips. CH12 numerical resource suite: 143 tests passed. Round109 remains in progress; next verify multiple adapter instances, concurrent CAS and process-restart limitations.

## Multi-adapter and request-retry verification

Two independent adapters sharing the same local service were tested. A fresh adapter can reconstruct the legacy-protocol-to-service digest mapping from the current service head. Concurrent CAS attempts against the same old head have exactly one winner. The adapter retains unresolved request IDs in process memory; after a temporary outage it queries the original request and, only when the service proves it was not committed, retries the identical request with the same ID. This cache is not durable and does not survive process restart; it is not a production client request journal.

Validation: [Knowledge Quality run 46259766192](https://github.com/rexyll/cnc-knowledge/actions/runs/46259766192) passed both required jobs. Full unit suite: 908 tests, 40 environment skips. The next step is final boundary review of client durable-request journaling versus server-side persistence/consensus and restart behavior.

## Round109 completion

Round109 is complete. The local volatile service model, Round107 protocol adapter, dual-digest mapping, Ed25519 receipts, idempotency, failure injection, strict checkpoint/pending tuple, record/audit chain verification, multi-adapter CAS and unknown-outcome recovery are implemented and tested. Final validation: [Knowledge Quality run 46259935065](https://github.com/rexyll/cnc-knowledge/actions/runs/46259935065), both required jobs succeeded; 908 unit tests ran with 40 environment skips.

## Round110 plan — Local Durable Client Request Journal

Implement a separate local SQLite journal that persists the exact canonical request, request ID, request digest, expected head and PENDING status before transmission. After restart, query GetRequest with the original ID; verify a committed receipt against pinned trust and request digest, retry only when the service proves the request was not committed, and remain fail-closed when the outcome is unknown or the service is unavailable. Test crash points, lost responses, restart recovery, ID reuse, journal tampering, trust/key/epoch changes and concurrent recovery. This remains a local test model: no credentials or private keys, no production connection, and no claim that ordinary local SQLite is an independent anti-rollback authority.