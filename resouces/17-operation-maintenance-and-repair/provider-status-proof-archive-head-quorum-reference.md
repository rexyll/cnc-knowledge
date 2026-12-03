# Provider Status Proof Archive独立Quorum Checkpoint参考实现

**阶段：** Round148-TAI-43 Phase D3D-B1  
**状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**知识实体：** KNOW-000092  
**资源矩阵：** ASSET-000156 / BQF-001～BQF-016  
**实现：** scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_quorum.py  
**测试：** tests/test_spare_parts_provider_status_proof_archive_quorum.py  
**前置：** D3D-A scoped archive head witness；D3C signed manifest/object verifier

## 1. 本轮范围

D3D-B1只实现archive专用typed checkpoint、独立3-of-5 quorum membership、签名vote、quorum certificate与本地单成员SQLite vote ledger。它不修改现有Root/Continuity quorum协议，也不宣称Root-of-Roots typed record或External Floor Authority已经集成。

## 2. ArchiveHeadCheckpoint

新增不可与Root/Continuity checkpoint混淆的ArchiveHeadCheckpoint类型。Checkpoint绑定：

- Provider ID、Provider account ID、Status Authority ID、lookup contract ID和archive ID；
- archive generation、manifest digest、object SHA-256及manifest/object两个直接前驱；
- PinSet checkpoint sequence/digest；
- archive signer ID及签名公钥SHA-256 fingerprint；
- retention policy digest；
- archive membership ID/epoch；
- previous archive checkpoint digest。

Checkpoint kind固定为STATUS_PROOF_ARCHIVE_HEAD；format为status-proof-archive-head-checkpoint/v1。canonicalization使用JCS，checkpoint digest使用独立domain separator。Genesis的三个predecessor必须全零；后续generation必须提供非零前驱。

Checkpoint factory要求调用D3C StatusProofArchiveVerifier.verify_chain，对指定head重新验证完整manifest/proof/PinSet链，再从immutable store读取对象，复核对象摘要、manifest digest、scope、PinSet checkpoint、archive signer和retention policy。archive_id来自调用方固定配置，且被写入checkpoint签名体，避免跨archive重放。

## 3. 独立3-of-5 Quorum

新增StatusProofArchiveHeadQuorumMembership，固定五个不同成员及其Ed25519公钥fingerprint，threshold固定3-of-5。成员公钥重复、成员ID重复、非五成员、错误threshold均拒绝。

Vote签名域为MCA/CH17/STATUS-PROOF-ARCHIVE-HEAD/VOTE/v1；签名内容绑定membership ID/epoch、checkpoint kind/digest和member ID。Certificate绑定typed checkpoint、membership、epoch、规范排序的votes及certificate digest。Verifier要求至少3个唯一成员的有效签名，并校验checkpoint严格扩展调用方minimum generation/digest。

RootContinuityQuorumMembership不能传入该API；Root/Continuity投票日志和archive quorum投票日志使用不同类型、domain和数据库表。

## 4. SQLite成员投票参考账本

SQLiteStatusProofArchiveHeadQuorumReplica为单成员提供文件型SQLite/WAL vote ledger。每个成员独立注入私钥与数据库路径；配置固定member ID、membership ID/epoch和公钥fingerprint。相同archive/generation/checkpoint的重放返回原vote；同一archive/generation的不同checkpoint拒绝equivocation。事务使用BEGIN IMMEDIATE，支持同进程并发竞争时单一持久结果。

该实现只模拟成员级持久投票账本。五个SQLite文件不等于五台独立主机、独立管理员或独立备份故障域；数据库及密钥仍可能处于同一回滚域。

## 5. 专项测试与CI

新增18项专项测试方法，映射BQF-001～BQF-018：5成员/3阈值、重复key fingerprint、checkpoint kind/domain隔离、3-of-5成功、阈值不足、重复/非成员投票者、坏签名、前驱generation、archive_id隔离、SQLite重启幂等、equivocation、并发竞争、RootContinuity membership类型隔离、manifest verifier factory及scope mismatch；PinSet genesis sequence=0；类型化minimum checkpoint的manifest/object双前驱精确匹配。

Knowledge Quality Run 47122990774 / tested head db1faa4d362010d8c03ff3799397a8feddb16bd5 completed/success；全库1990 tests / 41 skipped，两个必需Job success，CH12 success，CH17 fixture 0 errors / 5 warnings，离线模拟30/30、failed=0、external_connections=NO、writes=NO，strict knowledge lint 0 errors。

## 6. 尚未实现的边界

- Root-of-Roots typed checkpoint kind / record v2尚未实现；
- StatusProofArchiveExternalFloor typed Authority及其独立签名receipt、CAS、GetRequest、catch-up尚未实现；
- D3D-A/D3C与quorum/floor的完整publication coordinator尚未实现；
- 没有生产quorum、远端线性一致性、独立主机/管理员/备份故障域、HSM/KMS、mTLS/RBAC、WORM/Object Lock或灾备演练；
- 本地SQLite成员账本不具备rollback resistance或cross-node consensus。

本轮仅标记DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。D3D-B2～B5继续按设计文档实施。
