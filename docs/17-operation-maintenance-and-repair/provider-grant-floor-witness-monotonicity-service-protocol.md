# Independent Monotonicity Witness Service — Production Protocol Design (Round108)

## 1. Status, purpose and non-goals

**Status: design baseline only; not a production implementation or certification.**

Round107 defined a `MonotonicityWitness` contract and a guarded Anchor wrapper. Its in-memory witness is a volatile test fake. This document specifies the remote service that a future production adapter could implement, in a failure domain independent of the External Witness Anchor (EWA), SQLite Witness and Etcd business authority.

The service's narrow purpose is to preserve an independently monotonic, authenticated record of each protected Anchor namespace state. It is not the Grant Floor business authority, does not reconstruct lost business data, and does not authorize Restore, migration, activation or Cutover.

Production Unified schema-v2 remains the sole production authority. No production wiring or state transition is authorized by this design.

## 2. Trust and failure domains

The intended deployment separates at least these domains:

1. **Business/Witness domain:** SQLite Witness and its signer material, where applicable.
2. **Anchor domain:** EWA durable checkpoint store and its backups.
3. **Monotonicity Witness domain:** independently administered remote service, quorum and storage; its operators, credentials, backup controls and recovery keys must not be shared with the Anchor operators.
4. **Client/Coordinator domain:** callers and their workload identities.
5. **Offline recovery domain:** independently controlled trust roots, audit export and recovery approvals.

Separate databases, containers, processes, accounts or disks on one host do not by themselves establish independent rollback or compromise domains. The service must resist rollback, deletion, cloning, unauthorized writes and restoration of stale backups by the same threat actors who can restore the Anchor.

The service protects against a stale or forked Anchor only while its own authoritative quorum and trust root remain intact. Compromise or rollback of both Anchor and monotonicity service defeats this protection. This limitation must be stated in every deployment assurance.

## 3. Logical data model

Partition records by immutable `(witness_id, namespace_id)`. A record contains:

- protocol_version and canonicalization_version;
- witness_id, namespace_id;
- monotonic_sequence (unsigned bounded integer, strictly increasing by exactly one for each accepted state change);
- checkpoint_digest (digest of the complete observed EWA checkpoint);
- pending_transition_id, pending_attestation_digest and expected_checkpoint_digest (nullable only as a complete empty tuple);
- anchor_state_digest (domain-separated digest of the complete checkpoint plus pending state);
- previous_record_digest and record_digest;
- service_epoch / cluster identity and committed_at metadata;
- policy_revision and signing_key_id.

The canonical record digest uses RFC 8785 JCS and domain separation, e.g. `CNCKB-MONOTONICITY-RECORD-V1\0 || JCS(record_without_digest)`. The service MUST reject duplicate JSON keys, unknown required-version fields, invalid identities, noncanonical digests, partial pending tuples, integer coercion (including bool/float), and noncanonical encodings.

A record is immutable once committed. Updates append a new record linked to the previous digest; no API may rewrite or delete history. Retention/compaction may move old records to immutable archival storage only if the latest trusted checkpoint, verifiable chain boundary, audit evidence and independently protected archive manifest remain available. Compaction must never reset sequence or erase the current high-water mark.

## 4. Remote API contract

The transport is HTTPS/HTTP2 or gRPC over mutually authenticated TLS. The API surface is intentionally small:

| Operation | Semantics |
|---|---|
| `GetHead(witness_id, namespace_id)` | Linearizable read of the current committed record and service epoch |
| `Initialize(..., expected_absent=true)` | One-time explicit bootstrap; succeeds only if no record exists |
| `AdvanceCAS(expected_sequence, expected_record_digest, next_state, request_id)` | Atomically append exactly sequence + 1 if both expected values match |
| `GetRequest(request_id)` | Return the durable outcome/receipt for an idempotency key |
| `GetAuditRange(from_sequence, to_sequence)` | Authorized, integrity-verifiable history export |
| `GetTrustStatus()` | Return current trust/policy revision and service signing-key metadata |

No generic PUT, DELETE, overwrite, sequence reset, force restore or arbitrary administrative mutation endpoint is permitted. Namespace creation and exceptional recovery are separate privileged workflows requiring dual control and immutable audit records.

### 4.1 AdvanceCAS request

The request binds:

- protocol version;
- caller identity and intended operation;
- witness_id and namespace_id;
- request_id (client-generated cryptographically random idempotency key);
- expected_sequence and expected_record_digest;
- complete next Anchor state tuple (checkpoint digest and pending tuple);
- state_digest;
- caller's request creation time as diagnostic metadata only (never used for ordering or freshness);
- optional caller signature over the canonical request.

The service derives the new sequence; callers cannot choose it. The service recomputes state_digest, validates transition policy and authorization, and performs one quorum-linearizable conditional transaction: compare current sequence AND current record digest AND namespace generation; append immutable next record; persist request-id outcome; create signed receipt. These effects must commit atomically within the service's own consensus transaction.

A CAS with stale sequence or digest returns a typed conflict and current head metadata (subject to read authorization), without writing. A same request_id with byte-identical canonical request returns the original result. Reuse of request_id with any different request digest returns IDEMPOTENCY_KEY_REUSE and never mutates state.

### 4.2 Linearizability and read semantics

All security decisions use linearizable quorum reads, never stale follower reads or eventually consistent caches. A successful CAS has one linearization point in the committed consensus log. Read-after-write must return at least the receipt's sequence and digest. If quorum is unavailable, the service returns unavailable/unknown; it must not serve an older head as authoritative.

Follower reads may be offered only as explicitly non-authoritative diagnostics, clearly typed and unusable by the guarded Anchor wrapper. The production client must reject a response lacking a linearizable-read proof or service receipt binding.

### 4.3 Signed receipt

Every successful Initialize/AdvanceCAS returns a signed receipt binding:

- service_id, service_epoch, witness_id, namespace_id;
- request_id and canonical request digest;
- previous and new sequence;
- previous and new record digest;
- committed consensus index / term or an equivalent verifiable commit position;
- trust/policy revision and signing key ID;
- outcome and receipt version.

The receipt is signed using a service signing key protected by KMS/HSM or equivalent non-exportable key management. The client verifies it against a pinned, independently provisioned service trust root and checks identity, request digest, exact previous/new head and minimum trusted service epoch. A receipt is evidence of a committed service operation, not proof that Anchor business data is recoverable.

Service signing-key rotation requires dual authorization, overlap with old/new verification keys, explicit effective service epoch and a signed trust transition. Revocation is one-way for new receipts; historical receipts remain verifiable under retained trust metadata. Never trust a public key supplied only by the receipt itself.

## 5. Authentication, authorization and operational identity

### 5.1 mTLS

- Each client workload receives a unique certificate identity from an independently governed PKI.
- Validate full certificate chain, EKU, validity, revocation status and expected SAN identity; do not map identity from a mutable CN string.
- Bind certificate identity to a stable workload principal and environment.
- Rotate certificates with bounded overlap; reject expired, revoked, wrong-CA, wrong-SAN and wrong-EKU certificates.
- Require TLS 1.3 where supported by the selected stack; disable obsolete protocol versions and weak cipher suites.
- Service-to-service replication uses separate identities from client workloads.

mTLS authenticates the transport peer; it does not by itself grant access to a namespace or operation.

### 5.2 RBAC / ABAC

Authorization is deny-by-default and evaluated on every request. Minimum roles:

- `namespace-bootstrapper`: initialize a specifically assigned empty namespace, dual approval required;
- `anchor-writer`: GetHead and AdvanceCAS only for explicitly assigned witness/namespace tuples;
- `anchor-reader`: linearizable GetHead and approved audit range only;
- `auditor`: read receipts and audit exports, no mutation;
- `trust-admin`: propose key/policy changes but cannot alone approve them;
- `recovery-operator`: invoke a separately gated recovery workflow, never direct head overwrite;
- `service-operator`: health/metrics only, no business namespace read/write by default.

Policy attributes include environment, tenant, witness_id, namespace_id, operation, change ticket, caller workload, certificate status and policy revision. Wildcard namespace access is prohibited for normal workload identities. A compromised Anchor writer must not be able to bootstrap, delete, reset, rotate trust or recover a namespace.

### 5.3 Dual control and break-glass

Bootstrap, trust-root changes, retention/compaction, disaster recovery and any exceptional quarantine release require two distinct authenticated human approvers plus a machine-enforced change ticket. The requester cannot approve their own action. Break-glass is time-limited, scoped, separately logged, notified and reviewed; it must not provide a silent sequence reset or stale-state acceptance path.

## 6. Idempotency, retries and unknown outcomes

The client must persist the exact canonical request and request_id before transmission. After timeout, connection reset or lost response:

1. Query GetRequest(request_id) using linearizable semantics.
2. If a committed receipt exists, verify its signature and exact request digest, then accept that exact result.
3. If the service proves the request was not committed, retry the exact same request_id and byte-identical canonical request.
4. If the outcome cannot be established because quorum/readback is unavailable, return OUTCOME_UNKNOWN and fail closed. Do not generate a new request_id, increment from a guessed sequence, or synthesize a receipt.
5. If the idempotency record conflicts with the request digest, quarantine the namespace and raise a security event.

Request-id outcome retention must exceed the maximum supported client outage, retry and recovery window. Before pruning idempotency records, retain an immutable receipt/index proof sufficient to reject replay or ID reuse indefinitely (or use a documented cryptographic epoch scheme with non-reusable IDs). No TTL may silently free a pending transition or idempotency key while an outcome can still be ambiguous.

## 7. Availability, replication and disaster recovery

### 7.1 Quorum topology

The service must run an odd-sized consensus cluster across independent failure zones, with a majority required for authoritative writes and linearizable reads. A three-member topology tolerates one member loss, not two; five members may tolerate two, subject to latency and operational constraints. Nodes must not share a single power, storage, network, administrative or credential failure domain.

No quorum means no authoritative mutation and no stale-head fallback. Split-brain writes are forbidden. Membership changes use the consensus system's safe reconfiguration protocol and are audited; never restore a member by copying an arbitrary stale data directory into a live cluster.

### 7.2 Backup and restore

- Use consistent, authenticated snapshots plus continuous/periodic immutable audit export.
- Encrypt backups with independently managed keys; separate backup administrators and credentials from cluster operators.
- Store at least one immutable/offline or separately administered copy.
- Record snapshot index, term, service epoch, latest namespace sequence/digest inventory and manifest digest.
- Restore into an isolated new cluster first; never overwrite the live authoritative cluster in place.
- Compare restored state with independently retained high-water evidence and signed receipts. If restored sequence/digest is behind the trusted high-water mark, reject service admission.
- If the high-water evidence is missing or contradictory, quarantine; do not infer that the restored snapshot is authoritative.
- Rejoin/rebuild replicas from the current quorum or a verified snapshot through the consensus system's supported procedure.

A backup is not a monotonicity root. If the service and its only high-water evidence are rolled back together, rollback detection is lost. At least one independent root (e.g. separately administered hardware-backed monotonic counter, external transparency log with witnessed checkpoints, or separately controlled cloud trust service) must anchor the service epoch/high-water. This root itself needs a recovery and compromise model.

### 7.3 RPO/RTO

No numeric RPO/RTO is claimed in this design. They remain UNKNOWN until the chosen platform, replication topology, backup cadence, independent high-water mechanism and failure exercises are measured. A zero-RPO or zero-window guarantee must not be inferred from consensus replication or a successful unit test.

## 8. Anchor integration protocol

For each protected Anchor mutation:

1. Read Anchor checkpoint and pending state from its authoritative adapter.
2. Obtain a linearizable monotonicity head from the remote service; verify service identity, epoch and receipt chain.
3. Compare the complete Anchor state digest to the monotonicity record. Missing record, stale Anchor, ahead Anchor, fork, epoch mismatch or digest mismatch is fail-closed.
4. Execute the Anchor operation using its own CAS/transaction contract.
5. If the complete protected state changed, call AdvanceCAS with the exact prior sequence/digest and new state digest.
6. Return success only after verifying the signed service receipt and linearizable read-back.
7. If Anchor commits but the remote service does not, the result is OUTCOME_UNKNOWN. Subsequent guarded access detects divergence and quarantines; no automatic repair/adoption.
8. Exact replay that leaves Anchor state unchanged does not advance monotonicity sequence, but must still validate the current external head.

There is no cross-store atomic transaction between Anchor and remote service. The protocol deliberately chooses fail-closed availability loss over accepting an unanchored state. Operator recovery must use immutable receipts, Anchor transition history and independently protected audit evidence. Digest-only evidence cannot reconstruct missing business records.

## 9. Fault-injection and acceptance matrix

Every scenario must run against the selected production candidate in an isolated environment; expected outcomes are mandatory. Formal enterprise approval is separate from passing these tests.

| ID | Injection | Required outcome |
|---|---|---|
| MW-01 | One replica lost | Quorum service continues; receipts remain linearizable |
| MW-02 | Majority lost | Reads/writes requiring authority fail unavailable; no stale fallback |
| MW-03 | Network partition with minority isolated | Minority cannot commit or serve authoritative head |
| MW-04 | Asymmetric partition / delayed packets | No dual leader or duplicate sequence |
| MW-05 | CAS race from N clients | Exactly one winner for a given expected head |
| MW-06 | Same request ID, same bytes | Exact original receipt returned |
| MW-07 | Same request ID, changed bytes | IDEMPOTENCY_KEY_REUSE; no mutation |
| MW-08 | Commit succeeds, response dropped | GetRequest returns exact signed receipt |
| MW-09 | Request never committed, response dropped | Exact same request can be retried safely |
| MW-10 | Quorum/readback unavailable after timeout | OUTCOME_UNKNOWN; caller fails closed |
| MW-11 | Stale follower response | Client rejects as non-authoritative |
| MW-12 | Anchor restored to old committed snapshot | Guard rejects digest/sequence mismatch |
| MW-13 | Anchor restored to pre-Prepare snapshot | Guard detects pending tuple rollback even if checkpoint digest unchanged |
| MW-14 | Anchor commits, service CAS unavailable | Unknown outcome; later access quarantines mismatch |
| MW-15 | Service backup restored behind high-water | New cluster admission rejected |
| MW-16 | Service DB and local backups rolled back together | Independent root detects lower epoch/head or service remains quarantined |
| MW-17 | Service epoch/cluster ID cloned | Duplicate identity rejected by independent trust root |
| MW-18 | Invalid CA/SAN/EKU, expired/revoked client cert | mTLS handshake/request denied |
| MW-19 | Valid cert, unauthorized namespace | RBAC/ABAC deny; no metadata leakage beyond policy |
| MW-20 | Anchor writer attempts bootstrap/reset/trust admin | Permission denied and audit alert |
| MW-21 | One approver or self-approval | Dual-control workflow rejected |
| MW-22 | Service signing key replaced/aliased | Receipt verification fails unless authorized trust transition |
| MW-23 | Old key revoked | New receipts under old key rejected; historical receipt verification follows policy |
| MW-24 | Audit record altered/deleted | Hash/signature/retention verification fails; alert |
| MW-25 | Clock skew or wall-clock rollback | Sequence/CAS unaffected; wall clock never establishes order |
| MW-26 | Disk full / write failure | No success receipt unless quorum commit is durable |
| MW-27 | Process crash around consensus commit | Restart/readback yields one exact outcome; no duplicate append |
| MW-28 | Backup restore during live traffic | Restore isolated; no live head overwrite |
| MW-29 | Retention/compaction races with audit export | No loss of verifiable chain boundary or request-id protection |
| MW-30 | Trust/policy revision changes during request | Request evaluated against one committed policy revision; stale authorization rejected |
| MW-31 | Client loses local pending request journal | No guessed retry; operator recovery from request ID/immutable audit or quarantine |
| MW-32 | Service unavailable during Anchor read | Protected operation fails closed; no cached old head |
| MW-33 | Namespace identity/path collision | Canonical identity validation rejects collision/alias |
| MW-34 | External high-water root unavailable | No bootstrap, restore admission or authoritative recovery |
| MW-35 | Entire service plus its local backups rolled back | Independent root detects; if root also compromised, explicitly classify protection defeated |

Minimum acceptance requires all mandatory cases, multi-zone quorum tests, long-duration soak, load/latency under contention, restore drills, credential rotation/revocation, independent security review and signed evidence retention. The matrix is proposed and has not been executed or approved as enterprise acceptance.

## 10. Technology option assessment

### 10.1 Etcd cluster

**Strengths:** mature Raft-based quorum, linearizable KV/Txn, compare-and-swap primitives, operational familiarity with the repository's existing Etcd v3 work, explicit leases and revision semantics.

**Risks/requirements:** an Etcd cluster is not automatically independent if it shares operators, cloud account, credentials, backup system or failure domain with Anchor. Do not use TTL leases for monotonic high-water records. Configure TLS/mTLS and least-privilege auth; test snapshot restore rollback against an independent root. Use one key/transaction design that atomically appends record, request-id outcome and receipt metadata. Verify exact Etcd version, limits, compaction and restore behavior.

**Assessment:** best first candidate for a reference adapter because the repository already has Etcd v3 contract and integration experience; production suitability remains conditional on separate administration/failure domain and independent anti-rollback root.

### 10.2 Independent managed cloud service

**Strengths:** can separate account/project, IAM, KMS, audit and backup ownership; managed multi-zone consensus may reduce operational burden.

**Risks/requirements:** provider-specific durability/consistency guarantees must be verified; control-plane compromise, account recovery, region-wide outages and provider backup rollback remain in scope. Require documented linearizable conditional writes, signed receipt support or client-verifiable immutable log, private connectivity, independent IAM and exportable audit evidence.

**Assessment:** potentially strongest operational separation when deployed in a separately governed account/organization and paired with an independent high-water root. No specific vendor is selected.

### 10.3 Hardware-backed trust root

**Strengths:** TPM monotonic NV counter, HSM-backed key, secure element or other hardware trust anchor can make selected rollback/clone attacks harder.

**Risks/requirements:** hardware counters have finite endurance/capacity and lifecycle constraints; HA across sites, replacement, disaster recovery, firmware trust, physical compromise and operator authorization are difficult. A signing HSM alone does not create a monotonic counter or consensus database.

**Assessment:** use as an independent root for service epoch/checkpoint anchoring or signing, not as the entire high-availability record service without a specific design and tested hardware semantics.

### 10.4 Recommended staged architecture

1. Candidate reference implementation: separately administered three- or five-member Etcd cluster, strict linearizable Txn/Range, mTLS, narrow RBAC and append-only records.
2. Independent anti-rollback root: hardware-backed monotonic epoch or a separately administered external transparency/witness service; do not keep the only high-water copy in the same Etcd cluster or backup domain.
3. Signed receipts: KMS/HSM-protected service key, pinned trust root and audited dual-control rotation.
4. Recovery: isolated restore plus high-water comparison, signed audit export and explicit quarantine/reconciliation.
5. Only after threat-model review, real multi-zone failure injection, independent security review and approved RPO/RTO may a production adapter be proposed.

## 11. Observability and audit

Required metrics: quorum health, linearizable read/write latency, CAS conflicts, request idempotency hits/conflicts, OUTCOME_UNKNOWN count/age, pending namespace count, receipt verification failures, authorization denials, certificate expiry/revocation, trust revision, service epoch, latest sequence, backup age, high-water divergence and restore quarantine count.

Audit events must include actor principal, certificate fingerprint, role/policy revision, namespace, request_id, request digest, expected/new sequence and digest, result, receipt digest, change ticket, approvers and timestamp. Audit export must be append-only, signed and stored outside the service's primary rollback domain. Avoid logging private keys, bearer tokens or full sensitive business payloads.

Alert on any sequence rollback, digest mismatch, duplicate service identity, unexpected bootstrap, trust-root change, audit gap, unauthorized operation or restore admission failure. Security events must never be auto-cleared by a later successful CAS.

## 12. Security invariants and unresolved decisions

Hard invariants:

- The authoritative sequence never decreases or resets.
- Every state change is one quorum-linearizable CAS from an exact prior head.
- No success without durable commit and verifiable signed receipt.
- Unknown outcomes reuse the exact request ID and request bytes.
- No stale follower or cache is authoritative.
- No TTL expiry silently releases a pending state or idempotency key.
- Anchor and monotonicity service are independently administered and independently recoverable.
- Service rollback is checked against a further independent high-water root.
- No digest is treated as a substitute for recoverable event/business data.
- No automatic repair, adopt, reset or forced restore on mismatch.

Decisions still required before implementation: chosen consensus platform/version; independent cloud/account topology; PKI and certificate lifecycle; RBAC policy engine; service signing KMS/HSM; hardware/external high-water root; retention and audit archive; RPO/RTO targets; load/latency SLOs; operational ownership; security threat model; recovery approver model. These must be resolved by design review, not guessed.

## 13. Round108 verification and boundary

This round delivers a protocol and test matrix only. No remote service, client adapter, production certificate, RBAC policy, KMS/HSM key, hardware root, multi-zone cluster, backup workflow or fault-injection run is delivered. No RPO/RTO or production SLA is asserted.

Production Unified schema-v2 remains the sole production authority. The existing in-memory monotonicity witness remains a volatile test fake. No production migration, Restore, activation, Cutover or Grant-aware Restore is performed. Generic Restore involving Grant history remains fail-closed.
