# Provider Status Authority生命周期PinSet与Nonce账本端到端集成

- 轮次：Round148-TAI-43 / Phase D3B
- 章节：CH17 运行维护、备件与信任链治理
- 前置：Round147 Phase D2、Round148 Phase D3A
- 状态：DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION

## 1. 本阶段目标

Phase D3A建立了Status Authority签名PinSet生命周期链与SQLite nonce账本，但尚未接入Round147 Adapter和Durable Coordinator。D3B将生命周期验证和nonce状态机接入实际状态查询路径，并为proof持久化记录PinSet上下文。

实现文件：
- `scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_lifecycle.py`
- `scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_signer.py`
- `scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_operation_journal.py`
- `tests/test_spare_parts_provider_grant_floor_witness_recovery_root.py`

## 2. Adapter动态PinSet验签

`NonExportableEd25519HsmKmsSigningAdapter`新增两个可选注入项：`status_authority_pinset_journal`以及`status_authority_pinset_checkpoint_provider`。启用生命周期模式时两项必须同时提供，缺少任一项均失败关闭。

每次Provider查询返回status proof后，Adapter从外部checkpoint provider取得最新checkpoint，调用PinSet Journal的`refresh()`重验从genesis到当前head的完整更新签名链，然后使用proof中的status_key_id、status_key_version和status_key_epoch查找唯一状态key。授权过程按key状态、proof issued time和当前Trusted UTC判断：
- ACTIVE：proof签发时间必须不早于valid_from，且proof当前有效；
- OVERLAP：只接受签发时间不晚于signing_not_after、当前仍早于verification_not_after的proof；
- SUSPENDED / REVOKED：立即拒绝。

验证端仍核对proof有效期不超过该状态key的max_validity_seconds，并验证canonical Ed25519签名。SUCCEEDED时还会使用业务key固定公钥重新验证Provider返回的实际签名。状态对象的Provider/account/lookup contract/operation/message/status/finality和结果摘要核对保持Round147约束。

构造Adapter时还检查Status Authority各公钥、PinSet Update Signer、Recovery Root业务签名key和Attestation Authority key之间不得复用。Update Signer必须独立于Status Authority、业务签名和attestation key域。

静态Round147固定pin模式仍保留；只有显式提供PinSet Journal和外部checkpoint provider才启用动态生命周期模式。

## 3. Operation Journal schema v4

启用生命周期模式时，`HsmKmsSigningOperationJournal`创建schema v4，并将PinSet genesis digest和Update Signer公钥fingerprint固定到journal配置。每条status proof记录新增以下验证上下文：
- status_key_id / status_key_version / status_key_epoch；
- status_pinset_sequence / status_pinset_digest。

Journal持久化入口会再次从外部checkpoint刷新PinSet、校验key lifecycle授权、复验status proof Ed25519签名，并要求PinSet sequence/digest与Adapter验签时完全相同。如果查询期间发生PinSet head变化、密钥吊销或checkpoint更新，写入边界失败关闭，不接受基于旧PinSet验证的proof。

Round147 proof正文仍保持格式v1，签名正文绑定status key ID/version/epoch；PinSet sequence/digest作为Journal中单独的不可变验证上下文保存，并非Provider签名正文的新字段。

### 3.1 迁移策略

- v1/v2：保留原有status proof reconciliation错误；不自动迁移。
- v3：启用生命周期模式时拒绝自动升级，返回`LEGACY_JOURNAL_V3_REQUIRES_STATUS_PINSET_RECONCILIATION`。
- v4：必须使用相同PinSet genesis digest和Update Signer fingerprint重新打开。
- 静态Round147模式不能打开schema v4。

v3缺少历史proof的PinSet sequence/digest和密钥生命周期状态，不能从当前PinSet追溯补造。应保留旧journal和proof字节，对UNKNOWN/DISPATCHING操作完成显式对账后再创建v4 journal。本阶段没有自动重写或迁移历史记录。

## 4. Coordinator nonce事务顺序

`DurableHsmKmsSigningCoordinator`新增可选`status_proof_nonce_ledger`与`node_id`。启用后，每次status query（包括显式rearm前的再次核验）按以下顺序执行：

1. 生成新的256-bit随机nonce；
2. 根据operation ID与nonce派生唯一request ID；
3. 原子预留nonce/request ID/operation/node，追加RESERVED；
4. Provider查询前追加DISPATCHED；
5. Adapter按最新PinSet验签；
6. Operation Journal落盘proof并在写入入口再次验签；
7. 只有proof已持久化后，Nonce Ledger才追加VERIFIED并记录proof digest。

任何Provider timeout、响应丢失、验签失败、PinSet head变化或proof落盘失败均不会回收nonce。已DISPATCHED的未知结果保持DISPATCHED；后续恢复必须使用新nonce和新request ID。若Journal已持久化而Nonce Ledger的VERIFIED追加失败，Journal proof保留，nonce仍为DISPATCHED；需进行对账，不能重用旧nonce。

这不会改变Recovery Root业务签名的稳定operation ID，也不会因status lookup未知而自动重签。

## 5. 验收矩阵

新增6项专项测试方法，映射`SLI-001～SLI-006`：
- PinSet轮换后新ACTIVE key验签，v4 proof记录保存key与PinSet上下文；
- 旧key只在签发/验证重叠窗口内继续验签；
- 紧急撤销旧key后proof拒绝、nonce保留DISPATCHED；
- Coordinator nonce顺序为RESERVED→DISPATCHED→proof durable→VERIFIED，digest与journal相同；
- schema v3至v4明确要求reconciliation；
- PinSet Update Signer与Attestation Authority key复用时拒绝。

矩阵：`resouces/17-operation-maintenance-and-repair/provider-status-authority-pinset-and-nonce-coordinator-integration-v1.csv`。

## 6. 跨节点与生产限制

外部checkpoint provider必须读取独立的Root-of-Roots/quorum/External Floor或等价单调高水位服务。生产中不能将同一SQLite对象的本地`.checkpoint`属性当作独立外部checkpoint。本轮测试helper仅用同进程对象模拟回调，不证明独立故障域。

当前接入Coordinator的具体Nonce Ledger仍为SQLite参考实现，仅保证同一事务数据库域中的原子唯一性；尚未接入多主机/跨区域共享强一致数据库或共识服务。生产部署必须使所有节点共享同一线性一致nonce唯一性域，外部服务不可用时fail-closed，不得回退节点本地nonce集合。

未完成项：真实Provider Status Authority密钥托管与后端绑定、生产PKI/HSM/KMS、外部checkpoint服务、跨主机nonce服务、WORM/独立故障域、proof归档/retention/compaction和灾备演练。

## 7. CI验收

[Knowledge Quality Run 47077236247](https://github.com/rexyll/cnc-knowledge/actions/runs/47077236247) 测试head `9cca69c90f0e4f8ac19223dbf08f82a8efb73a62` completed/success：
- 两个必需Job成功；
- 全库1934 tests / 41 skipped；
- CH12 numerical resource tests成功；
- CH17 fixture 0 errors / 5 warnings；
- offline simulation 30/30、failed=0、external_connections=NO、writes=NO；
- strict knowledge lint 0 errors。

**状态：DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。**
