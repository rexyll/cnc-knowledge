# Independent Monotonicity Witness Service — Production Readiness Architecture, ADR and Threat Model

**Round:** 111  
**Status:** PROPOSED DESIGN / NOT APPROVED / NOT DEPLOYED  
**Date:** 2026-11-29  
**Scope:** CH17-T004 — independently administered provider-grant-floor monotonicity witness  
**Related designs:** Round104 EWA, Round107 Guarded Anchor, Round108 remote service protocol, Round109 volatile service reference model, Round110 durable client journal and service-epoch fencing.

## 1. Executive decision

This document turns the Round104–110 protocol and reference models into a production-readiness architecture proposal. It does not authorize deployment, migration, Restore, activation, Cutover, or connection to Production Unified schema-v2.

### 1.1 Proposed architecture

Use a vendor-neutral Witness API and replayable serving projection, backed by an independent quorum-linearizable Root and a separately protected continuity/retention layer. The logical roles are:

1. **Business and local Witness:** Production Unified schema-v2 remains the only production business authority. SQLite Witness and local signing material are not their own rollback authority.
2. **External Anchor:** EWA stores the latest accepted Anchor checkpoint and pending transition.
3. **Witness API and serving projection:** the service authenticates and coordinates requests; its database is a replayable projection of Root-committed envelopes, not a second commit authority.
4. **Independent Epoch and High-water Root:** a separately administered quorum authority allocates service epochs, binds active cluster identity, reserves request IDs, orders namespace commits and stores terminal request outcomes. Its database and backups are not the ultimate anti-rollback proof.
5. **Immutable payload archive and Root Continuity Anchor:** the archive retains exact content-addressed envelopes; the continuity anchor records every Root position that may be acknowledged. They are protected outside the Root's database, backup and routine operator domains, with independently controlled retention and recovery.
6. **Client and offline recovery:** workload clients use durable request journals and pinned trust; offline recovery controls hold separately protected verification material, immutable exports and dual-approval evidence.

A second database, container, VM or volume on the same host is not an independent trust domain. A second cloud project sharing the same organization-wide administrator, backup operator or recovery credentials is insufficient by itself. The exact separation between Root, continuity log, immutable payload archive and their recovery principals must be proven in the target deployment.

### 1.2 ADR-111-001 — storage decision

**Decision status: provisional reference candidate, not an approved production selection.**

Use a dedicated three- or five-member etcd/Raft cluster as the first implementation candidate for a protocol adapter because this repository already has an etcd v3 transactional contract and fault-injection experience. Run it in a separate administrative account/project and failure domain. Require default linearizable reads and quorum-backed transactions for every security decision; serializable/stale reads are diagnostics only.

This is a candidate for a controlled proof-of-concept, not authorization to deploy. Managed transactional services remain candidates when their documented semantics, account isolation, recovery controls, operations ownership and cost satisfy the same contract. Spanner, DynamoDB and Azure Cosmos DB are not selected.

**A vendor label such as strongly consistent or highly available is not sufficient.** The implementation must prove the exact item/partition scope of linearizable reads, CAS semantics, transaction atomicity, idempotency retention, outage behavior, failover behavior and restore admission controls.

### 1.3 Required safety properties

- For one namespace generation, committed sequence increases exactly by one; records are immutable and hash-linked.
- A write commits only if expected service ID, service epoch, namespace generation, previous sequence and previous record digest still match.
- In the strict production profile, the independent Root atomically commits the namespace high-water position, request outcome, immutable-envelope pointer and Root audit checkpoint; the complete payload is archived before that commit.
- The Root's own acknowledged append is synchronously recorded by a separately governed Root Continuity Anchor. A serving Witness database is a replayable projection, not a competing commit authority.
- Same request ID and identical canonical request returns the original reservation/outcome; same ID with a different digest is rejected without mutation. Request tombstones are retained so an old ID cannot become reusable after compaction.
- Unknown outcomes are resolved from the original service/cluster/namespace generation against both Root and continuity evidence. Absence from a new generation is never proof of non-commit in the old generation.
- A service signature over a candidate claim is not, by itself, proof of commit. A successful acknowledgement requires a Root commit record and its matching continuity-anchor evidence.
- If quorum, active-epoch proof, linearizable read-back, trusted signing, authorization or required audit evidence is unavailable, fail closed.
- Backup restore is admitted only after comparison with the separately protected Root high-water and the complete contiguous Root Continuity Anchor suffix; a local service or Root snapshot cannot self-admit.
- A digest detects divergence; it cannot reconstruct lost business records or replace immutable content backup.

## 2. Scope, authority and non-goals

### 2.1 Authority hierarchy

| Component | Authoritative for | Not authoritative for |
|---|---|---|
| Production Unified schema-v2 | Existing production business state and policy | This design does not replace or migrate it |
| Etcd Provider Grant Floor / selected business store | Its own business CAS and committed events | A snapshot cannot self-prove no newer external state existed |
| SQLite Witness | Local signed intent and checkpoint history | Independent anti-rollback, cross-host quorum or production truth |
| External Witness Anchor | Highest accepted Anchor checkpoint and pending transition | Recovery of missing business payloads |
| Monotonicity Witness service | Authenticated API and replayable serving projection of Root-committed records | Independent commit ordering or authority to lower/reset the Root high-water |
| Epoch and trust root | Authorized service generation and epoch policy | Ordinary business-state mutation |
| Independent Root / high-water | Per-namespace committed sequence/digest, request terminal outcome and exact envelope reference | Business entitlement, inventory or general-purpose Restore authority |
| Root Continuity Anchor | Non-rollback evidence of acknowledged Root log positions and commit digests | Business-state mutation or reconstruction without retained envelope payloads |
| Client request journal | Exact client intent and recovery evidence | Server commit truth or independent anti-rollback |
| Immutable audit/backup archive | Exact payload for a Root-referenced commit, plus retained audit evidence | Live linearizable CAS authority; unreferenced objects are not commits |

The Witness service remains a security control around the Anchor, not a new business system of record. The Root determines the monotonic commit order; the Continuity Anchor protects acknowledged Root history against Root-store rollback. Neither may authorize acceptance of a lower business floor, recreate missing grant/event payloads without the retained envelope, or perform business migration.

### 2.2 Non-goals

This round does not provision cloud resources, certificates, IAM roles, KMS/HSM keys, DNS, networks or clusters; install/configure any database; connect to production APIs, databases, PLCs, CNC controllers or customer environments; execute failover, snapshot Restore, data migration, Grant-aware Restore, activation or Cutover; set numeric RPO/RTO/latency/throughput guarantees without approved BIA and measured drills; or certify compliance, PKI, HSM, vendor SLA or failure-domain claims.

## 3. Trust-boundary architecture

~~~mermaid
flowchart LR
    C[Guarded Anchor client] -->|mTLS + request ID + expected epoch| G[Witness API gateway]
    G --> A[AuthN / RBAC / ABAC]
    A --> S[Witness service coordinator]
    S -->|Prepare / Bind / CommitCAS| R[Independent Epoch and High-water Root]
    R --> Q[(Root quorum transaction store)]
    R --> H[Per-namespace high-water and request ledger]
    R --> RC[Root Continuity Anchor]
    RC --> W[WORM / offline root log]
    S --> K[HSM / KMS signer]
    S --> AR[Immutable content-addressed envelope archive]
    S --> P[(Replayable Witness serving projection)]
    C --> J[(Durable client request journal)]
    C --> E[External Witness Anchor]
    E --> B[SQLite Witness / local Anchor]
    R --> D[Isolated DR restore environment]
    AR --> D
    RC --> D
    D --> R
    D --> W
~~~

The diagram is logical. Before deployment, every box must map to actual operators, identities, networks, backup controls, keys and recovery principals. Different processes or databases do not prove different security boundaries.

### 3.1 Minimum separation matrix

| Boundary | Must be separate from | Evidence required |
|---|---|---|
| Witness API and serving projection | Business/Anchor stores and independent Root control plane | Account/project, API identity, network and operator inventory |
| Root quorum store | Witness projection, immutable archive administration and routine Anchor operators | Independent owner, quorum topology, restore admission and administrator inventory |
| Root Continuity Anchor | Root database/backup credentials and Root write operators | Separate append-only control plane, monotonic predecessor checks and independent recovery principals |
| Immutable envelope archive | Mutable serving projection and ordinary Root database administrators | Conditional create, exact-version read-back, retention lock and separately reviewed deletion |
| Epoch/trust authority | Witness process configuration and ordinary service backups | Root-issued epoch statements, hardware-backed key policy and revocation evidence |
| Service signing key | Client credentials, Anchor signer and operator workstation | HSM/KMS policy, non-exportability and dual-control logs |
| Break-glass/recovery | Requester and routine service operator | Two distinct approvers, ticket, time-bound privilege and immutable event |
| Client identity | Other tenants and generic operators | Unique SAN/principal, namespace-scoped authorization and rotation/revocation evidence |

## 4. Service identity, epoch and fencing

Round110 added expected service ID/epoch checks to the local fake before request lookup, head reads and writes. That is necessary but not sufficient for production: a caller-supplied epoch compared only with a service process's own restored configuration can itself be rolled back.

### 4.1 Epoch authority

The independently governed Epoch Authority allocates a strictly increasing service epoch and issues a signed activation statement binding:
- immutable service ID;
- monotonically increasing service epoch;
- unique cluster ID and storage-lineage ID;
- permitted environment and region set;
- active service signing-key fingerprint;
- policy and trust revisions;
- activation record digest and prior epoch digest;
- validity/renewal data and authorized approval references.

A restored or replacement cluster receives a new cluster identity and strictly greater epoch before authoritative writes. The Epoch Authority stores its own minimum epoch/high-water outside the service database and ordinary service backups.

### 4.2 Every authoritative request is fenced

Production API requests must carry expected_service_id, expected_service_epoch, active cluster identity, current epoch authorization evidence, namespace_generation, expected_sequence and expected_record_digest for CAS, request_id and canonical request digest.

The service validates epoch authorization in the same authorization/commit path as the operation. A client-side configuration check alone is vulnerable to stale clients and time-of-check/time-of-use races. The client must also verify that the returned service identity/epoch is the currently authorized generation, not merely trust an epoch echoed by the server.

Two deployment modes are possible:

- **Online root validation:** query the Epoch Authority for each mutation. This provides the clearest revocation/fencing semantics but makes root availability part of write availability.
- **Short-lived signed epoch lease:** validate a root-signed lease and enforce expiration with a trusted time bound. This improves request latency but creates a bounded stale-generation acceptance window. Maximum lease duration, clock uncertainty and emergency revocation delay must be specified and measured before use.

No lease TTL or clock-drift allowance is selected here. If the root cannot be consulted and a signed lease cannot be proved current within an approved bound, authoritative writes stop.

### 4.3 Namespace generation

Namespace IDs are immutable identities, not user-chosen aliases. Namespace deletion/recreation cannot reset sequence to zero under the same logical identity. A generation UUID, root-issued namespace incarnation and tombstone are retained. A new generation requires explicit bootstrap authorization and a signed link to the retired generation; ordinary callers cannot delete, reset or reinitialize.

## 5. Data model and transaction contract

### 5.1 Canonical record

Every append-only record binds protocol/canonicalization version, service ID/epoch, cluster ID, namespace generation, witness/namespace IDs, sequence and predecessor digest, complete Anchor checkpoint and pending-state digest, operation and transition ID, request ID/digest, trust/policy revision, key ID and receipt ID, record digest and audit-chain predecessor.

Canonicalization uses RFC 8785 JCS with duplicate-key rejection before canonicalization, strict integer typing, bounded field sizes, canonical digest spelling, explicit schema versions and domain-separated hashes. Unknown fields are rejected unless the versioned extension registry explicitly permits them.

### 5.2 Strict-profile commit authority and serving projection

The Round109 single-process reference fake may keep its in-memory record, request outcome, receipt and audit update under one lock for deterministic contract testing. That local atomicity is not the proposed production transaction boundary.

For the strict production profile, there is no claim of a cross-database ACID transaction. The independent Root is the only authority for namespace commit order and terminal request outcome. Its own quorum transaction atomically validates the service generation and expected namespace head, appends the Root commit record, advances the namespace high-water, binds the request to its terminal result and immutable-envelope reference, and updates the Root audit-chain head. The immutable payload is written and verified before this transaction; the separate Root Continuity Anchor protects the Root append before the API acknowledges it.

The Witness database is a replayable serving projection. It materializes only exact envelopes referenced by Root commits, using idempotent replay keyed by service generation, namespace generation and sequence. Projection lag or loss must never cause an authoritative read to return an older head: GetHead/GetRequest either read the Root/continuity authority or prove the projection's recorded Root position is exactly current; otherwise they return unavailable/unknown.

A successful acknowledgement is issued only after the Root commit and matching Root Continuity Anchor evidence are confirmed by authoritative reads. The serving projection may be rebuilt after acknowledgement from the retained envelope; it does not define or reverse the commit. An uncertain result is resolved using the original request ID and original service generation, never by generating a replacement ID or guessing a sequence.

Same-ID/different-digest returns IDEMPOTENCY_KEY_REUSE and raises a security event. A stale expected head returns a typed terminal CAS conflict with no Root head movement or partial Root transaction.

### 5.3 Receipt signing and the HSM transaction boundary

A database or Root transaction generally cannot atomically commit an external KMS/HSM signing call. The design therefore distinguishes a signed candidate claim from proof of a committed operation.

- The service may construct and sign a deterministic candidate receipt claim binding the exact canonical request digest, service ID/epoch/cluster, namespace generation, expected previous sequence and digest, proposed next record digest, key ID and trust/policy revisions.
- A service signature proves only that the signer approved those exact bytes. If the archive write or Root CAS does not commit, the signature is an uncommitted candidate and must not be represented as a commit receipt.
- The Root commit record binds the exact envelope digest/archive version and request outcome. The client verifies the candidate receipt against that exact envelope and obtains authoritative Root plus Continuity Anchor evidence for the same request ID and commit position.
- If a separately Root-signed checkpoint is required, the preferred contract is a deterministic attestation over an already committed Root record. Attestation generation is idempotent and cannot allocate another namespace sequence or change the committed payload. If HSM/KMS is unavailable after Root commit, the commit remains in the Root ledger but the client remains OUTCOME_UNKNOWN until the required proof is obtainable; it must not create a replacement request.
- If the chosen Root implementation signs a deterministic candidate checkpoint before its commit transaction, the signature is only a candidate until that exact signature and claim are stored in the atomic Root transaction and the committed Root position is confirmed. A detached signature is never sufficient.

The Root Continuity Anchor must independently confirm the committed Root log position before the API acknowledges COMMITTED. If the cryptographic or provider design cannot prove the Root signature, envelope pointer and Root transaction refer to the same immutable request, R111-03 remains blocking.

### 5.4 Idempotency retention

- The Root reserves request IDs in the full scope of service ID, service epoch, cluster ID, namespace generation and request ID. The reservation binds the canonical request digest, operation, expected head and pinned trust/policy/key revisions.
- PREPARED and ROOT_COMMITTED_PENDING_CONTINUITY requests cannot expire or be garbage-collected. Terminal request IDs retain permanent anti-reuse tombstones even if large payloads are archived.
- A request ID plus identical digest returns the same reservation, envelope binding or terminal outcome. The same ID with a different digest is rejected at the Root before any new envelope can be adopted.
- Request IDs are never intentionally reused across epochs or namespace generations. Querying a retired generation is an explicit historical lookup, not an implicit retry against a replacement generation.
- Archive retention must outlive every Root reference to an envelope and the approved recovery/audit horizon. A referenced envelope cannot be deleted while any live or restored Root may require it.

Retention and legal-hold policy must be measured, independently administered and audited.

### 5.5 ADR-111-002 — Trusted Root commit time attestation (proposed)

The Root log position and predecessor-digest chain remain the only commit-order authority. A timestamp token is orthogonal evidence about when immutable request material and a committed Root record existed; it MUST NOT allocate, reorder or replace Root positions.

The candidate strict profile uses two independently verifiable RFC 3161 timestamp tokens:
1. **Intent token, before Root CommitCAS.** The Time Authority timestamps a domain-separated digest of the exact canonical request, immutable envelope digest, pinned service ID/epoch/cluster, expected namespace head and trust/policy/key revisions. Root CommitCAS is prohibited until this token has been verified and its immutable evidence digest is bound into the Root commit core.
2. **Commit token, after Root CommitCAS.** Once Root position and commit digest are durable, the Time Authority timestamps a domain-separated digest of the exact service generation, Root position, commit ID, Root predecessor digest, commit digest and intent-evidence digest. This token is not inserted into the already-hashed Root commit core; it is stored as an immutable sidecar and its evidence-bundle digest is bound into the Root Continuity Anchor entry.

The intent token establishes a lower time bound for the commit under the enforced causal protocol; the commit token establishes an upper time bound. With accepted token times (g_i, g_c) and bounded accuracies (a_i, a_c), the Root commit time is reported as an interval:
`[g_i - a_i, g_c + a_c]`.
This is a bound, not an exact commit timestamp. A monitoring-time interval `[now_lower, now_upper]` is also required before a commit-age interval can be reported. If either token, its accuracy bound, or the current-time uncertainty is unavailable, the age metric is `UNKNOWN/INDETERMINATE`, not an invented scalar.

The Time Authority must provide a durable application-level request ledger keyed by stable time-request ID, exact nonce binding, and GetTimestampRequest recovery that returns the original token bytes. RFC 3161 defines token fields, nonce correlation, TSA serials and optional transport polling; it does not by itself define this project's durable idempotency ledger. An unknown timestamp response is resolved by querying the same request ID. Do not issue a new nonce or silently accept a later token as the original result.

The Root Continuity Anchor must verify the intent and commit tokens against a pinned TSA identity/policy, preserve or reference the exact DER token bytes in an independently retained evidence archive, and append the evidence-bundle digest with the Root proof. A client may report COMMITTED under this strict profile only after Root commit, both time proofs, Anchor append and exact read-back all agree. A post-commit TSA outage leaves the request pending and unacknowledged; it does not cause another Root CommitCAS.

This is a proposed protocol boundary, not a TSA vendor selection or implementation approval. See [ADR-111-002](./provider-grant-floor-witness-root-commit-time-attestation-adr.md). R111-11 is blocking for the strict time-attested profile and any age-based SLO until the Time Authority, its accuracy policy, idempotency ledger, independent trust domain and rollback drills are approved.

## 6. Technology comparison and conditional selection

Platform names do not define guarantees; exact account configuration, consistency mode, region topology, API call and SDK option matter.

| Candidate | Documented semantics relevant here | Advantages | Constraints and risks | Round111 assessment |
|---|---|---|---|---|
| Dedicated etcd/Raft | etcd documents linearizability for operations by default; serializable read mode may be stale. Snapshot restore can move revision backward; revision bump/mark-compacted mitigates watch-cache issues. | Native compare-and-swap transaction model, explicit quorum, control over key schema and receipts, existing repository integration. | Self-operated quorum, backup/restore and version lifecycle burden; revision bump does not restore missing records or create an external anti-rollback root; shared admin/backup domains defeat independence. | First reference adapter candidate; security paths must use linearizable Range and Txn. |
| Google Cloud Spanner | Default serializable transactions provide external consistency; strong reads observe committed transactions up to read start. | Managed transactional store and cross-row/table transaction semantics; less consensus-cluster operation. | Vendor/project/IAM/backup trust, cost and region design; still needs independent Epoch Authority/high-water and schema-specific conformance. | Strong managed candidate; benchmark and account-isolation review required. |
| DynamoDB regional table / Global Tables | Tables and LSIs support optional strongly consistent reads; GSIs/streams are eventually consistent. Transactions provide all-or-nothing multi-item operations with documented serializable isolation boundaries. Global Tables default to MREC unless explicitly created as MRSC; MRSC has account/region topology constraints. | Managed durability, conditional writes and transactions; regional table may suit a single home region. | Never use GSI/Streams for authoritative head/request reads. MREC is not suitable for linearizable cross-region decisions. MRSC configuration is not interchangeable with multi-account MREC. | Candidate only with explicit MRSC or regional single-home design and conformance proof for every path. |
| Azure Cosmos DB | Strong consistency is documented as linearizable. Strong multi-region writes have cross-region commit latency and availability implications; multiple-write-region accounts do not support Strong consistency. | Managed global distribution and configurable consistency. | Strong mode reduces availability during relevant failures and incurs global replication cost/latency; SDK/request overrides must not weaken reads. | Candidate when single-write-region Strong semantics and latency/availability tradeoffs fit; not a multi-writer Strong solution. |

### 6.1 Required conformance tests regardless of provider

The adapter proves:
- GetHead/GetRequest are linearizable at the authoritative item/partition scope;
- conditional writes compare namespace generation, sequence, digest, epoch and request ID in one atomic transaction;
- record, idempotency result, receipt and audit update are all-or-nothing;
- authoritative reads cannot silently fall back to stale replicas or eventual indexes;
- quorum loss/transaction uncertainty returns unavailable/unknown, not stale success;
- restore is isolated and fenced by independent high-water;
- SDK retry behavior cannot change request ID or replay a semantically different request.

### 6.2 etcd candidate details

- Use three members only when their failure-domain separation is acceptable; use five only when added tolerance justifies measured latency and operating complexity.
- Place members across independent zones, network, storage and administration. Three processes on one host are not three failure domains.
- Keep security GetHead/GetRequest and CAS linearizable; never set serializable mode on authoritative reads.
- Put namespace head, immutable record, request outcome, receipt and audit-head update in a single Txn compare/success branch.
- Use strict mTLS/auth and prefix-scoped RBAC; no broad writer role for normal clients.
- Do not use Lease TTL as the namespace monotonicity mechanism.
- Restore snapshots in isolation, inspect snapshot revision/hash, compare independent high-water, allocate a new service epoch and cluster identity, then consider admission. Revision bump/mark-compacted helps invalidate old watch cursors; it does not restore writes after the snapshot or establish external high-water.

## 7. Authentication, authorization and key lifecycle

### 7.1 Transport identity

Require mutual TLS; target TLS 1.3 where supported by all selected clients/infrastructure. Use unique workload identities with URI SAN and explicit EKU; validate chain, trust domain, SAN, expiry, revocation and environment. Separate client workload certificates, replication identities, operators, auditors and recovery operators. Rotate certificates with bounded overlap and observable stale-identity rejection. Keep private keys in non-exportable KMS/HSM storage; never store them in repository, CI artifacts, SQLite journals, logs, CSVs or diagnostics.

mTLS authenticates a transport peer; it does not authorize namespace access.

### 7.2 RBAC/ABAC

Deny by default; authorize every request by principal, action, environment, witness ID, namespace ID/generation, operation, policy revision and change ticket.

| Role | Allowed | Explicitly denied |
|---|---|---|
| Namespace bootstrapper | Bootstrap assigned empty namespace under dual control | Delete/reset, trust admin, arbitrary namespace |
| Anchor writer | Linearizable GetHead/GetRequest and AdvanceCAS for assigned scopes | Initialize, delete, audit deletion, key rotation, restore |
| Anchor reader | Read assigned head and approved audit range | Mutation |
| Auditor | Read signed audit exports and verification metadata | Mutation and unrelated secret payloads |
| Trust proposer | Submit key/policy proposal | Self-approval or unilateral activation |
| Trust approver | Approve independently submitted change | Approve own request or routine writes |
| Service operator | Health, metrics, safe member maintenance | Business namespace read/write or epoch alteration |
| Recovery operator | Start isolated restore under dual approval | Force-set head, lower sequence, bypass high-water |
| Security administrator | Manage identity/policy under change control | Direct business-state mutation |

Namespace wildcard access is prohibited for routine clients. Operator/security-admin actions use separate identities and immutable audit.

### 7.3 Signing-key rotation and revocation

Separate service receipt key from client mTLS, encryption and Epoch Authority keys. Trust Registry pins key ID, algorithm, fingerprint, status, trust revision and effective service epoch. Rotation binds old/new fingerprints and IDs, policy revision, effective epoch and prior trust digest; require dual control and, where policy permits, old/new key signatures. Old keys may verify historical receipts under explicit policy but cannot sign new receipts after revocation. A key ID cannot be rebound. HSM/KMS outage blocks success-receipt issuance; no software-key fallback. Key compromise triggers quarantine, revocation, epoch advance, trust-root publication and historical receipt review.

## 8. Audit, integrity and anti-rollback

### 8.1 Audit chain

Every committed request and privileged operation has an append-only event binding service ID/epoch/cluster, namespace generation, caller principal, effective authorization decision, operation, request ID/digest, result, prior/new sequence and record digest, trust/policy revision, signing key, transaction/read-back outcome, correlation ID, change ticket and approval references.

Maintain a domain-separated hash chain or Merkle root. Periodically export signed manifests/checkpoint roots to a WORM/offline archive controlled by a separate principal. A local hash chain is tamper-evident only relative to a trusted external checkpoint; an actor who can rewrite all rows and recompute every hash can defeat a database-local chain.

### 8.2 Independent high-water

The Epoch Authority stores per-service active epoch and minimum accepted service/namespace high-water digest or signed checkpoint manifest. Update only through conditional monotonic operations with prior-root digest. It cannot be restored from the Witness service's own backup.

A practical model is a minimal, tightly governed epoch/checkpoint registry with hardware-backed root signing and immutable external audit copies. If the root is unavailable, no service restore admission, epoch rotation, namespace reset or authoritative recovery is permitted. Compromise of both Witness service and independent root remains outside this guarantee and must be declared as a catastrophic residual threat.

### 8.2.1 Synchronous high-water anchoring for acknowledged writes

A periodic or asynchronous export is useful for audit and recovery, but it does **not** guarantee rollback detection for every acknowledged record. If the Root store and its local backups are restored to a point after the latest external export but before the most recent acknowledged Root commits, the external evidence cannot prove the missing suffix. The exposure window is at least the unanchored export interval. Periodic checkpoints alone therefore cannot support a zero-rollback claim.

For the strict profile, every acknowledged AdvanceCAS must have (a) a Root commit record, (b) a matching synchronous append to the independent Root Continuity Anchor, and (c) a retrievable immutable envelope. The proposed flow is:

1. The client persists the exact canonical request, request ID and expected Root/service generation in its durable journal before network transmission.
2. The client calls Root PrepareRequest. The Root binds the request ID to the immutable request digest and expected head. The operation is idempotent; it does not advance namespace high-water.
3. The Witness service derives the candidate immutable record and deterministic envelope from the exact request and pinned service/key/trust/policy revisions. It writes the complete envelope (record, candidate receipt claim/signature, outcome fields and audit evidence) using conditional PutIfAbsent to a content-addressed archive in a separately administered failure domain, then reads back the exact object version and digest.
4. The service calls Root BindEnvelope, which idempotently binds that exact archive version/digest to the PREPARED reservation. A different pointer or digest for the same reservation is rejected.
5. Root CommitCAS atomically verifies the active service ID/epoch/cluster, namespace generation, expected previous sequence/digest, PREPARED reservation and bound envelope. In one Root quorum transaction it appends the immutable Root commit record, advances the namespace high-water, stores the request outcome and envelope pointer, and appends the Root audit-chain head. The request enters ROOT_COMMITTED_PENDING_CONTINUITY. This defines the per-namespace commit order.
6. The Root commit record includes a monotonically ordered global Root log position and predecessor digest. The exact position/digest is synchronously appended to the independent Root Continuity Anchor using compare-and-append. The anchor accepts only the next contiguous Root position; it cannot skip or reorder a gap. The append is idempotent by Root commit ID and digest, and is read back from the continuity authority. Until this succeeds, the API must not acknowledge COMMITTED.
7. Later Root positions may remain pending behind an unanchored earlier position, but no acknowledgement may leap over a gap. The strict profile applies backpressure or fails closed when the Root-to-anchor queue is not advancing. Once the Root + Continuity Anchor pair is verified, the service may idempotently materialize the serving projection from the exact archived envelope. The projection records the Root position it represents; if it is behind, ahead or inconsistent, authoritative reads must query the Root or fail closed rather than serve a stale value.
8. The API returns COMMITTED only after linearizable Root GetRequest confirms the terminal result and the Continuity Anchor confirms the matching Root commit digest. Projection lag does not undo the commit; it only prevents serving an unverified projection. If response or projection materialization is lost, the client queries the same request ID and recovers the original result; no replacement ID is generated.

This is a multi-domain protocol, not a cross-database ACID transaction. The Root transaction defines namespace commit order; the Continuity Anchor protects the Root log position against rollback; the immutable archive preserves the exact payload; the Witness database is a replayable projection. The strict profile intentionally fails closed when the Root or Continuity Anchor is unavailable. If a lower-availability mode uses periodic anchoring, it must declare its maximum unanchored exposure and may not claim every acknowledged write is protected against rollback.

An envelope that exists in the archive but is not referenced by a Root commit is an orphan, not a committed Witness state. A Root commit without a matching Continuity Anchor record is ROOT_COMMITTED_PENDING_CONTINUITY, not an acknowledged success. Orphans are never auto-promoted. A Root-committed record whose serving projection is missing remains committed; recover the exact archived envelope and replay it idempotently without advancing the namespace sequence.

### 8.2.2 Request reservation, immutable envelope and binding

The Root PrepareRequest key is scoped by immutable service ID, service epoch, cluster ID, namespace generation and request ID. The request digest covers the canonical request bytes, operation, witness/namespace identity, expected previous sequence and digest, transition/checkpoint payload, canonicalization version, pinned signing-key ID/fingerprint, and trust/policy revisions. The Root stores the digest and all fields needed to verify that a replay is the same intent.

- Same scope + same request ID + same digest returns the original reservation and state.
- Same scope + same request ID + different digest returns IDEMPOTENCY_KEY_REUSE, records a security event and does not mutate the reservation, archive pointer or namespace head.
- Concurrent requests with different IDs may both reserve the same expected head. Reservation is not a lock and does not allocate the winning sequence; CommitCAS performs the final compare. At most one can advance a given head.
- The archive object key is deterministic from the request scope. PutIfAbsent must be write-once. If the upload response is lost, read the exact key/version and compare the complete digest before retrying; never overwrite or regenerate a different envelope under the same request.
- BindEnvelope is idempotent for the exact same version/digest and permanently rejects a changed pointer. Read-back mismatch, object replacement or digest collision quarantines the request and blocks commit.
- PREPARED reservations and archive references are retained until a terminal Root outcome is established. Cleanup of unbound orphan envelopes requires a separately approved retention/hold procedure and must never infer commit from object presence alone.

### 8.2.3 Root commit state machine and recovery semantics

The Root exposes the following durable request states:

| Root state | Meaning | Permitted recovery |
|---|---|---|
| PREPARED | Request ID and digest reserved; no namespace commit | Resume the exact same canonical request and request ID; produce/bind the original deterministic envelope |
| ENVELOPE_BOUND | Exact immutable archive version/digest bound; no namespace commit | Retry the same CommitCAS with the exact expected head and request ID |
| ROOT_COMMITTED_PENDING_CONTINUITY | Root namespace commit exists, but matching continuity append is not yet confirmed | Query Root and Continuity Anchor; finish the same commit's continuity append idempotently; do not acknowledge |
| COMMITTED | Root commit and matching Continuity Anchor record are both confirmed | Return original Root proof/receipt; materialize or repair serving projection without changing sequence |
| REJECTED | Terminal failure such as stale-head CAS or invalid active epoch | Do not reuse this request ID; a genuinely new intent after re-reading state requires a new ID |
| ABORTED | Governance-approved terminal cancellation, permitted only when no Root commit can have occurred | Retain permanent tombstone; never reuse the ID |

OUTCOME_UNKNOWN is a client knowledge state, not a Root terminal state. A timeout or unavailable Root/Continuity Anchor is not NOT_FOUND. GetRequest may return authoritative NOT_FOUND only for the exact original service/cluster/namespace generation after a linearizable lookup in the active Root ledger and the continuity/recovery index. NOT_FOUND in a replacement epoch never proves that an old-epoch request did not commit. If the original generation's ledger or continuity evidence cannot be queried, keep OUTCOME_UNKNOWN and escalate.

Recovery is Root-first and exact:
- PREPARED / ENVELOPE_BOUND: fetch the client journal's exact request, then query or recreate only the exact deterministic envelope and retry the same state transition.
- ROOT_COMMITTED_PENDING_CONTINUITY: locate the Root commit by the original request ID; append/read back the same Root digest in the Continuity Anchor. Never rerun the namespace CAS.
- COMMITTED: verify the Root record, continuity proof, archive version/digest and candidate receipt; return the exact result and rebuild the projection idempotently.
- REJECTED / ABORTED: terminal. A different future intent is a distinct request with a new ID.
- Same-generation authoritative NOT_FOUND: only an exact replay of the original canonical request with the original ID may be considered. The request digest must match; never guess sequence or create a substitute ID.

A Root CommitCAS rejection caused by stale expected sequence/digest is terminal for that request. After re-reading the Root head, a user-authorized new intent uses a new request ID; the old reservation/tombstone remains retained. No client or service may automatically mutate the original payload to make the stale request pass.

### 8.2.4 Root continuity, restore lineage and ultimate trust boundary

The Root is itself a security-critical stateful system. Storing its epoch and high-water only in the Root's own database or backups is circular: an administrator who can restore both can make the Root appear to have forgotten its own acknowledged suffix. Therefore the Root Continuity Anchor must be separately administered, use independent credentials and recovery principals, and preserve an append-only sequence of Root commit IDs, Root log positions, predecessor digests, commit digests, service/cluster epochs and envelope references. Every acknowledged Root commit must synchronously appear there.

On startup, restore or failover, the Root compares its recovered log against the Continuity Anchor. A Root behind the anchor must be quarantined and reconstructed from the anchored commit record plus the exact retained envelope; it must not serve NOT_FOUND, accept writes or reopen traffic while any anchored position is missing. A Root that is ahead of, forked from or inconsistent with the continuity log also fails closed pending reconciliation. Before reopening a restored or replacement Root, the independent Epoch Authority issues a new cluster identity and higher service epoch. A request prepared or committed in an old generation that cannot be proven against its original Root/continuity history remains OUTCOME_UNKNOWN; a replacement generation's NotFound cannot authorize replay or reuse of that old request ID.

The Continuity Anchor itself must terminate at an explicitly declared non-rollback trust boundary: for example, an independently administered append-only/WORM control plane combined with separately protected hardware-backed trust and offline recovery evidence. The actual primitive, deletion/retention controls, recovery authority and compromise boundary are unresolved and must be proven, not assumed from a vendor label. If the project cannot identify and test a credible terminal anchor, the strict zero-unacknowledged-rollback claim is not established and production remains blocked. Compromise or rollback of both the Root Continuity Anchor and its declared ultimate trust anchor is a catastrophic residual risk, not something a local hash chain can solve.

A Root may never lower a high-water because the serving projection is stale, an object is temporarily unavailable, an operator requests rollback, or a backup is older. Any recovery that cannot prove the complete anchored suffix and exact envelope availability remains quarantined.

## 9. Operations, observability and SLO model

### 9.1 Required metrics and alerts

| Signal | Alert condition | Required response |
|---|---|---|
| Quorum/member health | Majority loss, member flaps or repeated elections | Stop writes when quorum is uncertain; preserve diagnostics |
| Linearizable read/Txn latency | Approved SLO exceeded or contention grows | Capacity/region investigation; no stale-read fallback |
| CAS conflicts | Sudden increase or hot namespace | Detect competing writers/retry storm; preserve idempotency |
| OUTCOME_UNKNOWN | Count > 0 or age exceeds approved recovery objective | Resolve with original request ID; never generate replacement ID |
| Epoch mismatch | Stale epoch, unknown cluster ID or root mismatch | Quarantine cluster/namespace; security incident |
| Receipt validation | Invalid signature/digest/key/policy or missing read-back | Reject result; keep unknown state; incident |
| Trust/certificate | Near expiry, revoked identity use, unknown CA/SAN/EKU | Rotate/deny and investigate |
| Audit export | Manifest lag, broken chain or WORM retention error | Block privileged changes; preserve checkpoint |
| Backup integrity | Missing/old/invalid snapshot or high-water mismatch | Do not admit restore; open DR incident |
| Storage pressure | Disk/throughput/transaction limit near bound | Scale before hard failure; fail closed if durability uncertain |
| Epoch root | Unavailable, stale revision or signature failure | Block epoch changes and authoritative recovery |
| Root time attestation | Missing token, invalid imprint/nonce/signature, unapproved policy or missing accuracy bound | Keep the strict-profile request pending; do not acknowledge COMMITTED or publish commit age |
| Time authority ledger/serial | Duplicate/rollback serial, request-ID mismatch or loss of original response | Quarantine the authority; preserve tokens and stop timestamp-dependent acknowledgements |
| Age interval | Current clock uncertainty unavailable or age interval straddles a threshold | Report UNKNOWN/INDETERMINATE; do not convert to a point estimate |

Metrics distinguish diagnostic follower reads from authoritative linearizable reads. Root sequence/digest remains commit order and anti-rollback evidence; an accepted TSA token is separate proof-of-existence/time evidence, not an ordering primitive. Local wall-clock values remain diagnostic only.

The strict time-attested profile adds:
- intent/commit timestamp proof state and pending counts;
- token signature, imprint, nonce, TSA identity, policy revision, accuracy and revocation-validation status;
- time-evidence archive/Anchor bundle-digest verification;
- monitoring-clock uncertainty and an age interval rather than an unqualified scalar.

If the lower age bound exceeds an approved threshold, the event is definitely older than that threshold under the accepted uncertainty model. If the interval overlaps the threshold, report INDETERMINATE. No age alert or SLO is enabled until both the commit-time interval and current monitoring-time uncertainty are valid.

### 9.2 SLO, RPO and RTO policy

No numeric value is selected. Service and business owners must conduct a BIA and measure load/failure drills. Report authoritative GetHead/GetRequest/AdvanceCAS availability, p50/p95/p99 latency under contention, quorum recovery/election time, oldest unknown outcome, request retention, backup verification age, full restore/reconciliation duration and audit-export lag.

**RPO/RTO remain UNKNOWN until full fault-domain drills.** A zero-RPO claim may apply only to acknowledged quorum commits within the documented failure model; it does not imply all upstream Anchor/Witness data is reconstructable or Restore completes with zero downtime. Loss of quorum and every independent high-water/immutable copy removes the basis to prove latest state.

## 10. Backup, restore and disaster recovery

### 10.1 Backup requirements

Use quorum-supported consistent snapshots and verify them cryptographically; export immutable signed audit/receipt manifests; encrypt backups with keys outside routine cluster administration; keep an immutable/offline or separately administered copy; record snapshot ID, schema/protocol version, source cluster ID, epoch, store revision, namespace head inventory, audit root, manifest digest and verification time. Retention/deletion requires separate policy, dual approval and proof that idempotency/high-water survives compaction.

A database snapshot, signed SQLite chain or local request journal is not the anti-rollback root.

### 10.2 Restore admission workflow

1. Declare service unavailable and quarantine client writes. Never restore over the live authoritative cluster.
2. Recover/verify Epoch Authority and immutable high-water/audit evidence first.
3. Restore candidate snapshot into an isolated new cluster with new cluster identity.
4. Verify snapshot integrity, schema, record chain, request ledger, audit chain, receipts and per-namespace inventory.
5. Compare every namespace with independent high-water. Lower sequence, unknown namespace, missing request outcome or digest mismatch blocks admission.
6. Allocate a strictly greater service epoch and bind it to the new cluster only after dual approval and evidence review.
7. Reconcile missing payloads from trusted business logs/backup. A digest cannot rebuild payloads.
8. Run restore/split-brain tests; verify endpoint/certificate/cluster identity and root read-back.
9. Admit the new cluster through a controlled change. Revoke old cluster credentials and epoch; never reactivate it.
10. Re-enable clients only after they obtain current epoch/trust status and their durable journals can recover against the active generation. Old-generation unknown requests remain quarantined; an empty new GetRequest is not replay permission.

For etcd, revision bump and mark-compacted can invalidate old watch cursors after restore. They do not restore data written after the snapshot, establish an independent high-water or replace Epoch Authority comparison.

### 10.3 DR exercises

Rehearse one-member loss, majority loss, asymmetric partitions; stale full-cluster restore behind independent high-water; service restore after key rotation/revocation; zone/region loss into a new cluster; root outage and recovery; audit archive loss/delay; Anchor and Witness restored to different points; client journal loss/truncation; and recovery with missing payloads. A drill succeeds only when latest external high-water is proven, all namespaces reconcile, old writers are fenced and evidence is independently reviewed.

## 11. Threat model

### 11.1 Adversaries and failure classes

- **T1 — Local database/host attacker:** alter/restore SQLite Witness or client journal.
- **T2 — Workload compromise:** steal a writer certificate/token or exploit API process.
- **T3 — Privileged operator:** administer cluster, backup, cloud account or trust policy.
- **T4 — Signing-key attacker:** abuse receipt key/HSM policy or rotation.
- **T5 — Network fault/adversary:** partition, delay, duplicate, reorder or drop traffic.
- **T6 — Storage/consensus failure:** quorum loss, member corruption, stale restore or recovery split.
- **T7 — Root compromise:** control Epoch Authority/high-water; can defeat the independent guarantee.
- **T8 — Client recovery failure:** lose/rollback journal, reuse ID or send stale epoch.

### 11.2 STRIDE-oriented coverage

| Class | Example | Primary control |
|---|---|---|
| Spoofing | Stolen client cert, rogue endpoint, fake service ID | mTLS workload SAN, root-pinned cluster identity, current epoch proof |
| Tampering | Rewrite head, receipt, request ledger or audit | Atomic quorum transaction, hash chain, signed receipt, immutable archive, external high-water |
| Repudiation | Operator denies reset/key rotation/restore | Dual approvals, ticket binding, signed audit and WORM export |
| Information disclosure | Cross-namespace head/audit read | Scope-aware RBAC/ABAC, deny-by-default, metadata minimization |
| Denial of service | Quorum loss, HSM outage, disk full | Fail-closed semantics, capacity monitoring, measured RTO and restore plan |
| Elevation of privilege | Writer bootstraps or resets namespace | Separate bootstrap/trust/recovery roles, dual control and no generic delete API |

### 11.3 Residual risks

Monotonicity cannot be guaranteed if an attacker rolls back/replaces both Witness service and every independent root/high-water source, or controls all trusted signer/approver identities. Hashes cannot reconstruct deleted business payloads. These require independent organizational controls, retained source records and an explicitly declared catastrophic compromise boundary.

## 12. Production readiness and operations checklist

Every item remains unapproved and unexecuted until evidence and an owner are recorded:

1. Name business, security, service, platform, PKI, KMS/HSM, backup, audit and recovery owners.
2. Approve the threat model and prove independent administrator/credential boundaries.
3. Select store and record exact consistency mode, region topology, API calls, SDK overrides and retry behavior.
4. Prove atomic record + request outcome + receipt + audit update.
5. Approve namespace-generation and service-epoch issuance, renewal, revocation and emergency fencing.
6. Approve mTLS identity profile, certificate rotation and revocation checks.
7. Approve namespace-scoped RBAC/ABAC and dual-control management workflows.
8. Protect signing/root keys; test HSM/KMS outage and policy denial.
9. Configure append-only audit, immutable external export, retention and independent verification.
10. Establish encrypted backup, immutable copy, restore isolation, high-water comparison and old-cluster revocation.
11. Measure load, contention, quorum and cross-zone failures.
12. Define SLOs, RPO/RTO, on-call escalation, unknown-outcome runbooks and security incident triggers.
13. Complete restore, rollback, split-brain, key compromise and root-outage drills.
14. Obtain independent security review, operator sign-off and architecture approval before production adapter enablement.

## 13. Production acceptance gates

- **G0 — Authority and scope:** Production Unified remains sole business authority; change owners approved.
- **G1 — Isolation:** separate operational/account/backup/key/root domains are evidenced.
- **G2 — Consistency:** provider conformance proves linearizable GetHead/GetRequest and atomic CAS in every configured mode.
- **G3 — Idempotency:** same-ID replay stable; changed payload rejected; retention exceeds recovery window; no unknown request expired.
- **G4 — Epoch fencing:** old cluster/epoch cannot commit an accepted state after failover/restore; root rejects lower epoch and duplicate cluster identity.
- **G5 — Receipts:** HSM/KMS signature, record inclusion, logical commit position, rotation and revocation are specified and crash-tested.
- **G6 — Authorization:** mTLS identity, namespace ABAC, privileged role separation and dual approval verified.
- **G7 — Audit:** append-only chain, immutable export, independent verification and retention proven.
- **G8 — Disaster recovery:** isolated restore behind newer high-water rejected; approved recovery produces higher epoch and verified namespace inventory.
- **G9 — Operations:** metrics, alerts, on-call, SLO/RPO/RTO and runbooks have named owners and evidence.
- **G10 — Independent review:** threat model, penetration/security review, operational exercise and management approval complete.

Any failed or UNKNOWN gate blocks production enablement. Unit tests and the Round109 local fake do not satisfy G1, G4, G8 or G10.

## 14. Unresolved decisions and risk register

| ID | Decision / risk | Why it matters | Required closure evidence | Status |
|---|---|---|---|---|
| R111-01 | Final storage provider/topology | Consistency and failure domains differ | Comparative POC and operations review | OPEN |
| R111-02 | Independent Epoch Authority | Restored service must not self-assert stale epoch | Root threat model and restore drill | BLOCKING |
| R111-03 | Receipt/HSM commit boundary | External signing is not part of a DB transaction by assumption | Versioned receipt specification and crash-window POC | BLOCKING |
| R111-04 | Idempotency archive/retention | Early outcome expiry can authorize unsafe replay | Retention proof and archive verification | OPEN |
| R111-05 | RPO/RTO/service SLO | No measured production baseline | BIA and fault drills | OPEN |
| R111-06 | Backup/immutable archive provider | Snapshot and root may share compromise domain | Separate-account restore drill | OPEN |
| R111-07 | Human dual-control identity | Approval strings do not prove two distinct humans | Federated identity and approval audit | OPEN |
| R111-08 | HSM/KMS integration | Signing availability/compromise boundary | Provider signing/rotation/revocation tests | OPEN |
| R111-09 | Synchronous root append/commit protocol | Prepare, envelope binding, Root CAS, continuity append and projection recovery span multiple failure domains | Crash-window POC for request reservation, immutable archive, Root CAS, continuity anchor and exact replay | BLOCKING |
| R111-10 | Root-of-roots continuity and restore lineage | The Root can itself be rolled back unless its acknowledged log is protected outside its own database/backup domain | Independent terminal anchor selection, append-only root-log proof, restore/rollback injection and recovery authority review | BLOCKING |
| R111-11 | Trusted Root commit time authority and evidence bracket | Root/local host clocks are not portable proof; raw timestamps do not bind both pre-commit intent and the exact committed Root digest, and RFC 3161 alone does not supply this project's durable request-ID lookup ledger | Approved independent TSA/Time Authority; durable exact GetTimestampRequest; two-phase intent/commit tokens; accuracy/UTC traceability, signature/revocation and serial rollback verification; Root/Anchor evidence binding; clock and crash-window drills | BLOCKING for strict time-attested profile and time-based SLO |

### 14.1 Recommended next engineering sequence

1. Review and freeze this architecture proposal; do not wire it into production.
2. Implement a provider-neutral conformance test contract in isolated development only.
3. Build disposable etcd and managed-store comparison POCs using synthetic namespaces and no business data.
4. Validate receipt/HSM and epoch-root protocols before throughput optimization.
5. Define and review the dedicated synchronous Root-commit crash matrix (prepare, archive, bind, Root CAS, time-proof acquisition/binding, continuity append, projection and recovery); keep all cases NOT_RUN until an authorized environment exists.
6. Validate a provider-neutral Time Authority contract, exact-request recovery and timestamp-token verification in isolated development; do not infer idempotency from RFC 3161 nonce semantics alone.
7. Execute approved failure-matrix rows only in a disposable environment; store logs, config versions and hashes under CH17 resources.
8. Conduct independent security/design review; update ADR and risk register.
9. Obtain separate approval before any production deployment or business-authority change.

## 15. Evidence and status

- This is an architecture proposal, not a deployment guide or certification.
- Failure and acceptance matrices are design scenarios with status PROPOSED_NOT_APPROVED / NOT_RUN.
- No cloud account, cluster, PKI, KMS/HSM or production service was created or contacted.
- Production Unified schema-v2 authority is unchanged.
- Migration, Restore, activation and Cutover remain out of scope and unauthorized.

## 16. Official platform references

Official documentation reviewed 2026-11-29. Revalidate exact service version, region, account configuration and API mode before a future POC.

1. etcd v3.6 API guarantees: https://etcd.io/docs/v3.6/learning/api_guarantees/
2. etcd v3.6 disaster recovery and snapshot restore: https://etcd.io/docs/v3.6/op-guide/recovery/
3. Google Cloud Spanner TrueTime and external consistency: https://docs.cloud.google.com/spanner/docs/true-time-external-consistency
4. Google Cloud Spanner reads: https://docs.cloud.google.com/spanner/docs/reads
5. Amazon DynamoDB read consistency: https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html
6. Amazon DynamoDB transaction API and isolation levels: https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html
7. Amazon DynamoDB Global Tables: https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/GlobalTables.html
8. Amazon DynamoDB Global Tables security/consistency details: https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/globaltables-security.html
9. Azure Cosmos DB consistency levels: https://learn.microsoft.com/en-us/azure/cosmos-db/consistency-levels
10. Azure Cosmos DB reliability and multi-region constraints: https://learn.microsoft.com/en-us/azure/reliability/reliability-cosmos-db-nosql
11. IETF RFC 3161, Time-Stamp Protocol (TSP): https://www.rfc-editor.org/rfc/rfc3161
12. IETF RFC 5816, ESSCertIDv2 update for RFC 3161: https://www.rfc-editor.org/rfc/rfc5816
13. IETF RFC 8915, Network Time Security for NTP: https://www.rfc-editor.org/rfc/rfc8915

## 17. Round111 status

**IN PROGRESS — architecture/ADR, trust-boundary model, threat model, operations/DR checklist and acceptance gates drafted; the strict Root commit protocol now has an explicit request-reservation state machine and crash matrix.** No Root/Anchor storage provider, terminal Root Continuity Anchor primitive or Time Authority/TSA provider is finally selected. R111-02, R111-03, R111-09, R111-10 and R111-11 remain production blockers. All design matrices remain PROPOSED_NOT_APPROVED / NOT_RUN; no remote service or production environment was deployed or contacted.