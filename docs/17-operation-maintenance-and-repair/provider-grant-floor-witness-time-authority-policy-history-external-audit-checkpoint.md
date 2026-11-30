# Time Authority 外部审计签名检查点协议与本地参考模型

## 目的

Round118将恢复事件写入Client Journal同库哈希链，但整库可被重写或与Root/Continuity共同回滚。本轮增加可离线验证的签名快照格式，使检查点可由外部流程导出并交由独立保存者保管。

## 检查点内容

检查点采用RFC 8785 canonical JSON与Ed25519签名，使用独立domain separator。签名claims绑定：

- signer ID、signer epoch、key ID、trust revision；
- checkpoint sequence与previous checkpoint digest；
- Root ID/generation/position/sequence/record digest；
- Continuity ID/position/commit digest；
- Client recovery audit position/head digest。

验签方必须通过带外渠道获得signer公钥、身份、epoch、key ID和trust revision。不得从未验证的envelope自举信任。密钥撤销通过新的带外trust snapshot表达；key rotation必须先发布新pin并明确旧key撤销/过渡窗口，不允许仅凭签名方自述完成信任迁移。

## 检查与状态

- 签名、格式、身份、epoch、key ID或trust revision不匹配：拒绝。
- 已撤销key：拒绝。
- 检查点序列或previous digest不连续：拒绝。
- 本地audit/root/continuity位置低于检查点：对应rollback错误。
- 同位置摘要不一致：对应head rewrite错误。
- 本地状态高于检查点：返回LOCAL_AHEAD_OF_CHECKPOINT，先完成新检查点，不将其误判为回滚。
- 导入的旧检查点低于已知单调存储head：CHECKPOINT_STORE_ROLLBACK。

## 离线恢复

检查点envelope是自包含的，可复制到离线验证环境。验证者使用带外trust pin验签，再将本地恢复出的Root、Continuity与audit head和签名claims比较。检查点应同时保存于与业务系统不同的管理员、备份、密钥与故障域；至少保留多份独立副本和可审计的密钥轮换记录。若检查点存储自身可被整体回滚，客户端必须另有更高层的单调锚或透明日志。

## 本地参考实现

模块：`scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_audit_checkpoint.py`。

测试：`tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_audit_checkpoint.py`。

矩阵：`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-external-audit-checkpoint-v1.csv`。

当前 `InMemoryIndependentAuditCheckpointStore` 仅是协议测试fake，运行于同一进程。即使使用Ed25519签名，本地fake仍不提供独立保存、WORM或远端单调性。签名只证明特定私钥对特定快照签名，不证明该快照最新；若合法签名私钥持有人对回滚状态重新签名，单靠验签无法发现。

## 生产落地门槛

1. 将签名私钥置于独立HSM/KMS或受控签名服务，执行双人审批与审计。
2. 将检查点保存至独立管理与备份域的WORM/透明日志或具备线性一致CAS的服务。
3. 验证保存服务自身的epoch、序列、灾备恢复和防回滚能力。
4. 明确公钥pin发布、轮换、撤销、紧急恢复和离线信任包流程。
5. 执行跨故障域、灾备、密钥失陷与全量回滚演练后，才可申请生产批准。

**状态：** 本地协议参考实现；CI待验收；NOT_PRODUCTION_VALIDATION。


## CI验收结果

- 实现提交：`9d3347f4a114c769adf7914adc0a77faf20a922c`；Knowledge Quality Run [46437079901](https://github.com/rexyll/cnc-knowledge/actions/runs/46437079901)两个必需Job均completed/success。
- TAISC-001～TAISC-012共12项通过；全库1316 tests / 40 skipped；CH12 143 tests；结构/数据质量0 errors、5 warnings；strict lint 0 errors；CH17离线模拟30/30、failed=0、无外部连接与写入。
- 本地参考切片，仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。后续提交`98b48df81d15345cf97691fdcdf4ac12cd546ac9`仅恢复同一已验收实现到最终main树；其对应CI仍在运行中。
