# Provider Status Proof Archive External Head Authority — Phase D3D Design

**Status:** IMPLEMENTATION SLICE COMMITTED / PENDING CI / NOT_PRODUCTION_VALIDATION  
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



## 9. D3D implementation slice A — local scoped Head Witness reference

本轮已在 main 实现D3D第一段，不把这一段描述为完整生产Head Authority：

- 新增 scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_head.py，包含transport-neutral StatusProofArchiveHeadWitness protocol、StatusProofArchiveHeadWitnessTrustPin、StatusProofArchiveHeadFloor、签名receipt verifier、SQLite reference adapter和publication coordinator。
- Witness trust pin固定 service_id/service_epoch/cluster_id/key_id/trust_revision 以及 provider_id/provider_account_id/authority_id/lookup_contract_id/archive_id；请求与receipt均绑定完整scope。
- SQLite使用 BEGIN IMMEDIATE 对generation/head三元组执行CAS；初始generation必须为1，后续严格递增1；request ID与canonical request digest绑定。精确重放返回原提交结果，不增加重复audit event；payload复用冲突。
- GetHead、GetRequest、GetAudit、GetTrustStatus均返回Ed25519 nonce-bound signed receipt。客户端对receipt进行带外key pin、service epoch、scope、nonce、request digest及签名验证；GetAudit额外校验事件链与head的一致性；GetTrustStatus明确报告本地参考能力。
- StatusProofArchiveHeadWitnessCoordinator先运行D3C StatusProofArchiveVerifier.verify_chain，再验证候选manifest的直接前驱与当前Witness head精确相同，最后执行CAS；unknown outcome使用原request ID/digest和新的recovery nonce调用GetRequest。验证器scope必须与Witness scope一致。
- D3C StatusProofArchiveVerificationReport新增只读 previous_head，由最新manifest的predecessor字段提取，并在完整manifest链验签成功后提供给Coordinator作分叉阻断依据。
- 新增 tests/test_spare_parts_provider_status_proof_archive_head.py，16项专项测试方法覆盖WHA-001～WHA-018共18项场景，包括空head/genesis、CAS、幂等/冲突、未知结果恢复、nonce与域外minimum floor、GetAudit/GetTrustStatus、重启、trust pin、audit篡改、head/audit不一致、并发单赢家、Verifier失败、前驱分叉和scope mismatch。
- 资源矩阵：resouces/17-operation-maintenance-and-repair/provider-status-proof-archive-external-head-authority-v1.csv；ASSET-000155。

**本段的明确限制：** SQLiteStatusProofArchiveHeadWitness是单机持久化参考适配器，rollback_resistant=false、cross_node_supported=false。minimum_head由调用方提供，本模块不创建或推进域外floor。D3D设计要求的Root-of-Roots/Quorum/External Floor typed adapter、真正跨主机LINEARIZABLE服务、独立签名/管理员/备份故障域、mTLS/RBAC、WORM/Object Lock、client publication journal及完整灾备仍未完成。不能把SQLite audit链或签名receipt解释为生产防回滚证明。

**当前验收状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。Knowledge Quality Run 47114916898 / tested head b6652ea449b6aa5fa368175f1aa394bea5afe359 completed/success；全库1972 tests / 41 skipped，两个必需Job success，CH12 numerical resource tests success，CH17 fixture 0 errors / 5 warnings，离线模拟30/30且failed=0、external_connections=NO、writes=NO，strict knowledge lint 0 errors。 该结果仅证明本地合成测试通过，不构成生产防回滚/多主机一致性/Quorum/WORM验证。
