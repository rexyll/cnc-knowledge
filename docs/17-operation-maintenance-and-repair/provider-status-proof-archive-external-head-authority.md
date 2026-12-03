# Provider Status Proof Archive External Head Authority — Phase D3D Design

**Status:** PLANNED / DESIGN BASELINE ONLY  
**Program:** Round148-TAI-43, Phase D3D  
**Predecessor:** Phase D3C, main @ `ed5a3d1d72d253d7aba1379c46eba5f536261741`  
**Branch policy:** `main` only; do not create a branch.

## 1. Objective

Close the D3C gap between a locally verifiable append-only manifest chain and an independently protected, monotonic archive-head pointer. D3D defines the protocol and conformance boundary; it must not imply that a local fake, SQLite database, filesystem permission, or service signature alone provides production anti-rollback.

The archive object store and archive-head authority are separate trust domains:

- Object store: retains immutable content-addressed manifest objects.
- Head authority: serializes publication of the single accepted head for an archive scope.
- External floor / Root-of-Roots: supplies independently retained minimum high-water state and rollback detection.
- Client journal: preserves exact request bytes and unknown-outcome state; never invents a new request after an uncertain publication.

## 2. Canonical archive scope and head

Define a stable archive scope from the tuple:
`provider_id, provider_account_id, status_authority_id, lookup_contract_id, archive_id`.

A head record must bind:
- scope identity and authority/service epoch;
- monotonically increasing generation;
- manifest digest and content-addressed object SHA-256;
- predecessor generation, predecessor manifest digest and predecessor object SHA-256;
- PinSet checkpoint sequence and digest;
- archive signer key ID, version/epoch and public-key fingerprint;
- retention policy identity/version and explicit approval state;
- canonical creation timestamp and publication request ID/digest.

The first publication is an explicit genesis transition. A head cannot silently change scope, signer trust, PinSet genesis, or retention policy. Any such change requires a separately authorized migration/rotation record with predecessor linkage.

## 3. Required protocol operations

Define a transport-neutral protocol before binding a concrete backend:

1. `GetHead(scope, consistency=LINEARIZABLE, minimum_floor)`
2. `PublishHeadCAS(scope, expected_generation, expected_head_digest, candidate_head, request_id, request_digest)`
3. `GetRequest(scope, request_id, request_digest, recovery_nonce)`
4. `GetAudit(scope, from_generation, to_generation, consistency=LINEARIZABLE)`
5. `GetTrustStatus(scope, signer_pin_revision, service_epoch)`

Every successful mutation returns a signed receipt binding the exact request digest, scope, previous head, new head, service epoch, quorum/certificate reference and trusted time evidence. Client verification must use out-of-band service and signer pins plus the independently provisioned external floor.

## 4. Safety invariants

- CAS is linearizable per archive scope; concurrent writers cannot both publish the same expected generation.
- Generation advances by exactly one; predecessor digest/object references must match the accepted head.
- Same request ID + same request digest returns the original durable outcome; same request ID + different digest is rejected.
- A lost response is UNKNOWN, not failure. Recovery queries the original request ID and digest; no blind POST retry or new request ID.
- A candidate manifest must already exist and pass object digest, manifest signature, predecessor-chain, proof, nonce uniqueness and PinSet checkpoint verification before publication.
- The authority independently checks that the candidate extends the accepted head and that the supplied PinSet checkpoint is not below its external floor.
- A receipt signature proves which pinned key signed a response; freshness still depends on the independent floor and service failure-domain separation.
- Fork, rollback, stale floor, scope mismatch, trust revision mismatch, expired proof, duplicate proof/nonce and uncertain quorum outcome all fail closed.
- Head publication never deletes source Operation Journal proof rows or archive objects.

## 5. External Floor / Root-of-Roots integration boundary

D3D must first define a dedicated archive-head namespace and identity mapping. It must not reuse a Root/Continuity namespace or reinterpret a Root checkpoint as an archive head without an explicit typed envelope and domain separation.

The adapter contract must state exactly how archive generation/digest maps to the Root-of-Roots record, how the external floor is read and refreshed, how quorum-certified advancement is acknowledged, and how the independent External Floor Authority records the resulting high-water mark. Reusing existing Root-of-Roots and External Floor code is allowed only through typed adapters and tests proving namespace isolation, identity binding and no cross-domain request replay.

## 6. Reference implementation and test plan (next implementation increment)

Implement a transport-neutral `StatusProofArchiveHeadAuthority` protocol and deterministic in-memory conformance fake first. The fake is explicitly test-only. Add an append-only client publication journal with PREPARED / DISPATCHED / UNKNOWN / COMMITTED / FAILED_FINAL transitions and exact request-byte persistence. Do not claim distributed durability from the fake or local SQLite journal.

Required test groups:
- genesis, sequential CAS, stale writer, concurrent single-winner and fork rejection;
- scope/service epoch/signer pin/PinSet checkpoint binding;
- manifest/object absent, corrupt, wrong digest or invalid signature;
- request ID idempotency and payload-reuse conflict;
- response loss before/after authority commit and restart recovery by original request ID;
- stale/rolled-back external floor, authority ahead/behind floor, namespace collision and cross-scope replay;
- receipt tampering, wrong key/epoch, revocation and trusted-time failure;
- object-store success with head-publication failure, and head publication with client acknowledgement loss;
- no source-row deletion and no automatic garbage collection.

Every scenario must map one-to-one to an acceptance-matrix row and a focused test method.

## 7. Explicit non-goals and production gates

D3D does not deploy a production quorum, remote Root-of-Roots, HSM/KMS, WORM/Object Lock, multi-region object store, independent operators, or disaster-recovery domain. Local SQLite and in-memory fakes remain `LOCAL_SYNTHETIC_TEST_PASS` only.

Production readiness requires independently operated quorum/floor services, authenticated transport and authorization, hardware-backed key custody, immutable remote object retention, external trust distribution, operational monitoring, key rotation/revocation, retention/legal-hold workflow, and witnessed restore/failover drills with declared RPO/RTO.

## 8. Acceptance and documentation

Before implementation is marked DONE:
- all focused tests and full repository tests pass;
- Knowledge structure/data quality and CH12 required CI jobs pass;
- CH17 fixture validation and offline simulation pass;
- strict knowledge lint has zero errors;
- docs and exact resource copy are synchronized;
- acceptance matrix, ASSET-INDEX, ENTITY-REGISTRY and relationship index are updated;
- TaskPlan and TaskHistory record commit and CI evidence;
- status remains `LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION` unless independent production evidence exists.

