# Time Authority 外部审计检查点 SQLite 持久化参考适配器

## 目标与范围

Round120-TAI-15将Round119的 `InMemoryIndependentAuditCheckpointStore` 替换为一个可在进程重启后恢复的本地持久化参考适配器。它只推进三个属性：检查点原始envelope持久化、事务性单调CAS，以及每次读取时重新验签并核验完整checkpoint digest链。

实现不改变Ed25519 envelope格式、签名claims、domain separator或离线验签协议。签名私钥不进入SQLite；数据库只保存带外trust pin的身份字段/公钥指纹、撤销集合快照、精确envelope bytes和head位置。

## 数据与事务约束

- 首次创建时固定 `signer_id / signer_epoch / key_id / public_key SHA-256 / trust_revision / revoked_key_ids`。重新打开时若trust snapshot不一致则拒绝；密钥轮换应走显式迁移或新存储，不得静默覆盖pin。
- 每个checkpoint保存精确原始envelope、sequence、previous digest和envelope SHA-256。每次读取完整重验Ed25519签名、sequence连续性、previous digest、行摘要和meta head。
- append在 `BEGIN IMMEDIATE` 事务内读取head、验证expected sequence和previous digest、插入记录并更新meta。两个adapter实例并发提交时由SQLite写事务串行化；过期CAS必须失败。
- 空库只能在sequence=1、previous digest为全零摘要时追加。已存在检查点后，缺口、分叉、行摘要错配、meta head错配或trust pin变化均fail closed。
- `history()` 返回完整已验签链；`head()` 返回最新已验签记录；导入验签必须同时与当前持久化head比对，低于head的旧检查点拒绝。

## 本地参考实现

- 实现：`scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_audit_checkpoint_sqlite.py`
- 测试：`tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_audit_checkpoint_sqlite.py`
- 矩阵：`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-external-audit-checkpoint-sqlite-v1.csv`
- 资产：ASSET-000123；TAICPS-001～TAICPS-010。

## 明确的安全边界

这是同一主机上的SQLite文件，不是独立单调硬件、远端linearizable Root、WORM或透明日志。事务与完整哈希链能检测可观察到的局部篡改、缺口和不一致，但无法检测数据库文件及其WAL/备份被共同恢复为一个内部一致的旧快照；专项测试会明确演示该限制。分离数据库文件不自动构成独立管理域或独立故障域。

本轮不实现远端服务、网络协议、mTLS、RBAC、HSM/KMS、独立管理员、跨故障域备份、可信时间、自动密钥轮换或生产部署。不得将本地持久化结果表述为生产级防回滚证明。

**验收状态：** CI前为 `PROPOSED_NOT_APPROVED / NOT_RUN`；只有专项测试和Knowledge Quality CI成功后，方可更新为 `LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。


## CI验收结果

- 实现提交：`d59746ffc2594ad651e784db62a18d14e39c580e`；Knowledge Quality Run [46459207885](https://github.com/rexyll/cnc-knowledge/actions/runs/46459207885)两个必需Job均completed/success。
- TAICPS-001～TAICPS-010共10项专项测试通过；全库1326 tests / 40 skipped；CH12数值资源测试143/143通过。
- Knowledge structure/data quality PASS（0 errors、5 warnings）；strict knowledge lint PASS（0 errors）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- 结果仅为LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。共同SQLite快照回滚限制已通过专项测试显式验证；不得将本地参考适配器描述为生产级防回滚服务。
