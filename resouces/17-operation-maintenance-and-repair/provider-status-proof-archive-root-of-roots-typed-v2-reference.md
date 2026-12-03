# Provider Status Proof Archive — Root-of-Roots Typed Checkpoint v2参考实现

> 状态：D3D-B2 / LOCAL SYNTHETIC REFERENCE / NOT PRODUCTION VALIDATION  
> 范围：Archive Head checkpoint kind路由、typed Root-of-Roots record v2、签名receipt及本地内存服务；不包含Archive External Floor或端到端publisher。

## 1. 目标与边界

D3D-B2把D3D-B1产生的ArchiveHeadQuorumCertificate接入独立Root-of-Roots typed protocol。该阶段不修改既有Root/Continuity v1 request、record、receipt、签名域或RootContinuityQuorumMembership验证器；新协议使用显式checkpoint_kind、独立request/record/receipt v2格式及domain-separated digest/signature。

当前实现为InMemoryRootOfRootsTypedService，标记local_reference_only=true、cross_node_supported=false、rollback_resistant=false。它证明类型路由、签名证据、CAS、幂等和并发语义的本地合成行为，不是持久化Root-of-Roots服务、分布式共识、外部单调存储或生产防回滚权威。

## 2. 代码与类型

- 实现：scripts/spare_parts_provider_grant_floor_witness_root_of_roots_typed.py
- 测试：tests/test_spare_parts_provider_root_of_roots_typed.py
- 核心服务：InMemoryRootOfRootsTypedService
- 类型化记录：cnc-root-of-roots-record-v2
- 请求：cnc-root-of-roots-typed-request-v2
- 签名receipt：cnc-root-of-roots-typed-receipt-v2
- checkpoint kind：ROOT_CONTINUITY、STATUS_PROOF_ARCHIVE_HEAD

Archive membership registry仅接受StatusProofArchiveHeadQuorumMembership实例；Root/Continuity路由仅接受RootContinuityQuorumMembership及既有verify_quorum_certificate。两类membership、checkpoint digest和certificate verifier不可互换。

## 3. Typed record绑定

v2 record绑定checkpoint kind、witness/namespace/namespace generation、Root-of-Roots service identity、external sequence、checkpoint position/digest、membership ID/epoch、archive_id（仅Archive kind）、typed checkpoint body、quorum certificate digest、previous checkpoint digest、previous record digest及稳定request ID/digest。

Archive记录必须满足archive_id、membership、generation/position和checkpoint digest一致；其previous_checkpoint_digest必须等于ArchiveHeadCheckpoint.previous_archive_checkpoint_digest。Root/Continuity记录继续由既有RootContinuity checkpoint digest校验。genesis两项前驱必须为全零；非genesis两项前驱均必须非零。

## 4. Namespace与request安全

- 一个(witness_id, namespace_id)只能绑定一种checkpoint kind、archive_id和namespace_generation；不允许混用Root/Continuity与Archive Head。
- Archive请求的archive_id必须与quorum checkpoint/certificate一致；不同archive不可共用该namespace。
- request ID绑定canonical request digest；相同请求精确幂等，request ID被不同digest复用时拒绝。
- INITIALIZE要求expected-absent和零floor；ADVANCE_CAS要求已初始化且完整CAS四元组匹配。
- GetHead、GetRequest、GetRecord返回独立nonce-bound typed signed receipt；receipt必须匹配service trust pin、operation、kind、namespace、archive scope、request binding和nonce。
- receipt outcome按operation限定：写入仅COMMITTED，GetHead仅HEAD/NOT_INITIALIZED，GetRequest仅COMMITTED/NOT_FOUND，GetRecord仅RECORD。

## 5. 测试覆盖

专项测试覆盖Archive初始化与推进、Root/Continuity旧quorum verifier路由、错误kind证书、未知kind、namespace kind混用、archive_id错配、v1 receipt伪装、receipt签名/nonce/outcome绑定、request幂等与冲突复用、GetHead/GetRequest/GetRecord签名读取、并发CAS单一赢家，以及本轮强化的record前驱链完整性。

专项矩阵：resouces/17-operation-maintenance-and-repair/provider-status-proof-archive-root-of-roots-typed-v2-v1.csv；ASSET-000157；BTR-001～BTR-015。

## 6. 尚未实现

- 真实持久化或远端Root-of-Roots typed service、线性一致CAS、跨节点共识及服务端耐久request journal。
- StatusProofArchiveExternalFloor typed authority、独立floor签名receipt、CAS、GetRequest和域外minimum archive floor。
- D3C/D3D-A/B1/B2 publication coordinator、unknown-outcome恢复、逐代catch-up与local-head-ahead恢复。
- 生产mTLS/RBAC、HSM/KMS、独立管理员/备份故障域、WORM/Object Lock和灾备演练。

因此B2完成仅代表本地typed v2 reference通过项目知识质量门禁，不代表生产Root-of-Roots、quorum或anti-rollback能力已经部署。
