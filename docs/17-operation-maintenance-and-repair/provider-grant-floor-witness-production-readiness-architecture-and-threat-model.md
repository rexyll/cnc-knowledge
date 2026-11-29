# Independent Monotonicity Witness Service — Production Readiness Architecture, ADR and Threat Model

**Round:** 111  
**Status:** PROPOSED DESIGN / NOT APPROVED / NOT DEPLOYED  
**Date:** 2026-11-29  
**Scope:** CH17-T004 — independently administered provider-grant-floor monotonicity witness  
**Related designs:** Round104 EWA, Round107 Guarded Anchor, Round108 remote service protocol, Round109 volatile service reference model, Round110 durable client journal and service-epoch fencing.

## 1. Executive decision

This document turns the Round104–110 protocol and reference models into a production-readiness architecture proposal. It does not authorize deployment, migration, Restore, activation, Cutover, or connection to Production Unified schema-v2.

### 1.1 Proposed architecture

Use a vendor-neutral remote Witness API backed by a quorum-linearizable transactional store, with five separately governed trust domains:

1. **Business and local Witness:** Production Unified schema-v2 remains the only production business authority. SQLite Witness and local signing material are not their own rollback authority.
2. **External Anchor:** EWA stores the latest accepted Anchor checkpoint and pending transition.
3. **Monotonicity Witness service:** an independently administered quorum cluster stores immutable per-namespace records, request outcomes, receipt bytes and audit-chain heads.
4. **Epoch and trust root:** an independent authority allocates service epochs, binds active cluster identity, and protects the minimum accepted service generation/high-water checkpoint. It does not share the Witness service's sole database, backup credentials or break-glass administrators.
5. **Client and offline recovery:** workload clients use durable request journals and pinned trust; offline recovery controls hold separately protected verification material, immutable exports and dual-approval evidence.

A second database, container, VM or volume on the same host is not an independent trust domain. A second cloud project sharing the same organization-wide administrator, backup operator or recovery credentials is insufficient by itself.

### 1.2 ADR-111-001 — storage decision

**Decision status: provisional reference candidate, not an approved production selection.**

Use a dedicated three- or five-member etcd/Raft cluster as the first implementation candidate for a protocol adapter because this repository already has an etcd v3 transactional contract and fault-injection experience. Run it in a separate administrative account/project and failure domain. Require default linearizable reads and quorum-backed transactions for every security decision; serializable/stale reads are diagnostics only.

This is a candidate for a controlled proof-of-concept, not authorization to deploy. Managed transactional services remain candidates when their documented semantics, account isolation, recovery controls, operations ownership and cost satisfy the same contract. Spanner, DynamoDB and Azure Cosmos DB are not selected.

**A vendor label such as strongly consistent or highly available is not sufficient.** The implementation must prove the exact item/partition scope of linearizable reads, CAS semantics, transaction atomicity, idempotency retention, outage behavior, failover behavior and restore admission controls.

### 1.3 Required safety properties

- For one namespace generation, committed sequence increases exactly by one; records are immutable and hash-linked.
- A write commits only if expected service ID, service epoch, namespace generation, previous sequence and previous record digest still match.
- Namespace record, request-id outcome, receipt bytes and audit-chain head commit atomically in the selected store transaction.
- Same request ID and identical canonical request returns the original result; same ID with a different digest is rejected without mutation.
- Unknown outcomes are resolved by linearizable GetRequest against the same active service generation. Absence from a new generation is never proof of non-commit in the old generation.
- If quorum, active-epoch proof, linearizable read-back, trusted signing, authorization or required audit evidence is unavailable, fail closed.
- Backup restore is admitted only after comparison with a separately protected minimum epoch/high-water root.
- A digest detects divergence; it cannot reconstruct lost business records or replace immutable content backup.

## 2. Scope, authority and non-goals

### 2.1 Authority hierarchy

| Component | Authoritative for | Not authoritative for |
|---|---|---|
| Production Unified schema-v2 | Existing production business state and policy | This design does not replace or migrate it |
| Etcd Provider Grant Floor / selected business store | Its own business CAS and committed events | A snapshot cannot self-prove no newer external state existed |
| SQLite Witness | Local signed intent and checkpoint history | Independent anti-rollback, cross-host quorum or production truth |
| External Witness Anchor | Highest accepted Anchor checkpoint and pending transition | Recovery of missing business payloads |
| Monotonicity Witness service | Highest committed external Witness record per namespace generation | Business entitlement, inventory or general-purpose Restore authority |
| Epoch and trust root | Authorized service generation and minimum accepted epoch/high-water | Ordinary business-state mutation |
| Client request journal | Exact client intent and recovery evidence | Server commit truth or independent anti-rollback |
| Immutable audit/backup archive | Retained evidence and recovery payloads | Live linearizable CAS authority |

The Monotonicity Witness service is a security control around the Anchor, not a new business system of record. It cannot authorize acceptance of a lower business floor, recreate missing grant/event payloads, or perform business migration.

### 2.2 Non-goals

This round does not provision cloud resources, certificates, IAM roles, KMS/HSM keys, DNS, networks or clusters; install/configure any database; connect to production APIs, databases, PLCs, CNC controllers or customer environments; execute failover, snapshot Restore, data migration, Grant-aware Restore, activation or Cutover; set numeric RPO/RTO/latency/throughput guarantees without approved BIA and measured drills; or certify compliance, PKI, HSM, vendor SLA or failure-domain claims.

## 3. Trust-boundary architecture

~~~mermaid
flowchart LR
    C[Guarded Anchor client] -->|mTLS + request ID + expected epoch| G[Witness API gateway]
    G --> A[AuthN / RBAC / ABAC]
    A --> S[Witness service coordinator]
    S --> Q[(Quorum transactional store)]
    S --> K[HSM / KMS signer]
    S --> R[Epoch and trust root]
    R --> H[Independent monotonic high-water]
    Q --> L[Append-only audit export]
    L --> W[WORM / offline archive]
    C --> J[(Durable client request journal)]
    C --> E[External Witness Anchor]
    E --> B[SQLite Witness / local Anchor]
    Q --> D[Isolated DR restore environment]
    D --> R
    D --> W
~~~

The diagram is logical. Before deployment, every box must map to actual operators, identities, networks, backup controls, keys and recovery principals. Different processes or databases do not prove different security boundaries.

### 3.1 Minimum separation matrix

| Boundary | Must be separate from | Evidence required |
|---|---|---|
| Witness compute and quorum store | Anchor store and business store | Account/project, network, cluster/member and administrator inventory |
| Epoch/high-water root | Witness database and its backup path | Independent owner, hardware/control-plane attestation and recovery procedure |
| Service signing key | Client credentials, Anchor signer and operator workstation | HSM/KMS policy, non-exportability and dual-control logs |
| Backup/archive | Live quorum administrators and workload roles | Separate account, immutable retention, independent key and restore permissions |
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

### 5.2 Single-store atomic write

The Initialize/AdvanceCAS transaction must atomically:

1. compare the authorized service epoch and cluster generation;
2. compare namespace generation and expected sequence/digest;
3. assert request ID is unused, or return the existing outcome only when its request digest is identical;
4. append the next immutable namespace record;
5. write terminal idempotency outcome and exact signed receipt bytes;
6. append/update the audit event and audit-chain head;
7. commit under the store's quorum/transaction semantics.

A successful response is sent only after commit. An uncertain transport result is resolved through linearizable GetRequest, never by generating a replacement ID or guessing the sequence.

Same-ID/different-digest returns IDEMPOTENCY_KEY_REUSE and raises a security event. A stale expected head returns a typed CAS conflict and does not partially write any object.

### 5.3 Receipt signing and the HSM transaction boundary

The current protocol asks the receipt to bind a committed service position. A database transaction generally cannot atomically commit an external KMS/HSM signing call. Production must not claim that an HSM operation and database quorum transaction form one distributed atomic transaction.

**Proposed safe construction:**
- Before the store transaction, construct a deterministic receipt claim from the known per-namespace next sequence, previous digest, new record digest, request ID/digest, namespace generation, service ID/epoch, key ID and policy/trust revision.
- Sign that exact claim using the non-exportable service signing key.
- Include the signed receipt bytes in the same atomic store transaction as the immutable record, request outcome and audit head.
- Do not return or expose the signature unless the transaction commits.
- Use the namespace tuple (generation, sequence, previous digest, record digest) as the protocol's equivalent verifiable per-namespace commit position. The client also checks that the exact receipt is visible through linearizable GetRequest/read-back when resolving an unknown outcome.

A signature over a precomputed claim alone is not proof that a transaction committed. If a selected platform requires a physical Raft term/index rather than a namespace sequence/digest, this construction is insufficient: a versioned two-stage receipt-completion protocol or signer integrated with the replicated state machine is required, followed by crash testing at every boundary. This remains a production blocker until resolved.

### 5.4 Idempotency retention

- Request IDs are random, unique within a service generation and never intentionally reused.
- The canonical request and digest are immutable.
- PENDING and OUTCOME_UNKNOWN records cannot expire or be garbage-collected.
- Terminal records remain queryable beyond the maximum client outage, retry horizon and disaster-recovery window.
- If payload compaction is needed, retain a permanent tombstone of request ID, digest, terminal state and receipt/archive proof so reuse is rejected.
- Service, namespace and trust generation transitions cannot silently reinterpret old request IDs.

Server idempotency retention must exceed the client's durable journal and every supported restore point. The retention policy must be measured and audited.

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

A periodic or asynchronous export is useful for audit and recovery, but it does **not** guarantee rollback detection for every acknowledged record. If the quorum database and its local backups are restored to a point after the latest external export but before the most recent acknowledged commits, the external root cannot prove the missing suffix. The exposure window is at least the unanchored export interval. Periodic checkpoints alone therefore cannot support a zero-rollback claim.

For the strict profile, every acknowledged AdvanceCAS must be synchronously anchored in an independent root. A proposed split-store commit protocol is:

1. The client persists the exact canonical request and request ID in its durable journal.
2. The Witness service computes the next immutable record and deterministic receipt envelope. The complete envelope (record, request result, receipt claim/signature and audit fields) is conditionally written to an immutable content-addressed archive in a separately administered failure domain, then read back by exact version and digest.
3. The Epoch/High-water Root performs a monotonic conditional append comparing active service epoch, namespace generation, previous sequence/digest and request ID. It stores the new sequence/digest, request digest, envelope digest/archive version and signed commit checkpoint. **This root append is the authoritative per-namespace commit point.**
4. The quorum database materializes the committed record, request outcome, receipt and audit pointer from that exact archived envelope. It cannot invent a different sequence or result.
5. The API returns COMMITTED only after the root's linearizable GetRequest/GetHead confirms the commit and the serving projection is verified. If response or projection finalization is lost, the client remains OUTCOME_UNKNOWN and queries the same request ID; no replacement ID is generated.

The root must bind request ID to request digest and terminal result so changed-payload reuse is rejected even when the serving projection is unavailable. An envelope archived but not referenced by a committed root entry is an orphan, not a committed Witness state; it must never be promoted automatically.

This is a multi-domain protocol, not a cross-database ACID transaction. The root's conditional append defines commit order; immutable envelope storage makes the exact committed record recoverable; the quorum database is the serving/index projection. Every acknowledged change consumes one root append and depends on root availability. If a future implementation instead selects periodic root checkpoints, it must state the maximum unanchored window as an explicit residual rollback exposure and cannot claim every acknowledged service record is protected.

This exact protocol (root idempotency, archive object retention, root outage behavior and crashes between steps 2–5) remains a blocking proof-of-concept item before production. It must preserve Round108 API semantics and Round110 GetRequest-first/service-epoch fencing.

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

Metrics distinguish diagnostic follower reads from authoritative linearizable reads. Wall-clock timestamps are operational metadata, not commit order or anti-rollback evidence.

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
| R111-09 | Synchronous root append/commit protocol | Periodic checkpoints leave an unanchored acknowledged suffix; root and serving DB are not one ACID transaction | Archive-envelope + root-CAS + local-materialization crash-window POC, including root idempotency | BLOCKING |

### 14.1 Recommended next engineering sequence

1. Review and freeze this architecture proposal; do not wire it into production.
2. Implement a provider-neutral conformance test contract in isolated development only.
3. Build disposable etcd and managed-store comparison POCs using synthetic namespaces and no business data.
4. Validate receipt/HSM and epoch-root protocols before throughput optimization.
5. Execute failure-matrix rows in a disposable environment; store logs, config versions and hashes under CH17 resources.
6. Conduct independent security/design review; update ADR and risk register.
7. Obtain separate approval before any production deployment or business-authority change.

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

## 17. Round111 status

**IN PROGRESS — initial architecture/ADR, trust-boundary model, threat model, operations/DR checklist and acceptance gates drafted.** No provider is finally selected; R111-02 (independent Epoch Authority) and R111-03 (receipt/HSM commit boundary) remain explicit production blockers.