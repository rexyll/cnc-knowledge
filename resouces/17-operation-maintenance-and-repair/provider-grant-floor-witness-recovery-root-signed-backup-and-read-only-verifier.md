# Recovery Root签名备份与只读恢复验证器

**知识编号：** KNOW-000081  
**章节：** CH17 操作、维护与维修  
**轮次：** Round141-TAI-36 / Phase B2  
**状态：** IN_PROGRESS / LOCAL_SYNTHETIC_TEST_PENDING / NOT_PRODUCTION_VALIDATION

## 1. 目标和安全边界

Phase B2为Round140/141 Recovery Root参考实现补充一致性快照、离线OTR签名Manifest和只读恢复前验证。目标不是“有一份能验签的备份就可以恢复”，而是将备份内容完整性、Recovery Root链完整性与域外最新高水位授权分开验证。

本阶段新增模块：

- `scripts/spare_parts_provider_grant_floor_witness_recovery_root_backup.py`
- `tests/test_spare_parts_provider_grant_floor_witness_recovery_root_backup.py`
- `resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-recovery-root-backup-v1.csv`

备份包只包含两个固定文件：`root.sqlite3` 与 `manifest.json`。创建器使用SQLite Online Backup API从源数据库获得一致性快照；不复制活动WAL文件作为可独立恢复的替代品，不覆盖既有目标目录。

## 2. 双层签名与信任来源分离

Recovery Root自己的append-only记录仍由Root signing key签名；备份Manifest必须由独立OTR Ed25519 key签名。代码拒绝将同一公钥同时用于Root record和OTR Manifest签名。

Manifest摘要使用独立domain separator计算，OTR签名覆盖该摘要。Manifest记录OTR key ID和公钥SHA-256 fingerprint，但验证器不会从Manifest学习OTR公钥。验证器必须由调用方从备份包之外提供已批准的OTR公钥和key ID。

OTR签名仅证明被批准的Manifest字节和摘要来自对应密钥。它本身不证明备份是最新的，不证明密钥被离线保管，也不证明审批人身份或双人控制真实发生。

## 3. Manifest字段与一致性快照

| 字段组 | 关键内容 | 用途 |
|---|---|---|
| 格式与链 | format、backup_id、previous_manifest_digest | 识别版本、唯一备份和前序Manifest |
| Recovery Root身份 | root_id、root_signing_key_id、root_public_key_sha256 | 将备份绑定到既有Root身份和签名公钥 |
| OTR身份 | otr_key_id、otr_public_key_sha256 | 标识域外审批签名密钥 |
| SQLite快照 | schema_version、application_id、snapshot_bytes、snapshot_sha256 | 校验数据库结构、大小和精确字节 |
| Namespace高水位 | witness_id、namespace_id、root_sequence、root_record_digest、witness_sequence、witness_record_digest | 记录所有已引导namespace的双层高水位 |
| 时间与存储声明 | created_at_utc_claim、encryption_status、encryption_key_id、worm_status | 明确时间只是声明，不能把本地工具误报为加密/WORM |

快照验证不只计算文件摘要。只读验证器还检查SQLite integrity_check、foreign_key_check、application_id、user_version、表和append-only trigger集合、Root配置、公钥指纹、每条Root记录的canonical JSON、签名、前驱摘要、request digest、序列连续性以及最终head与整条签名链的一致性。

所有namespace必须在Manifest与数据库实际内容中完全一致。未引导namespace、孤儿记录、缺少head、未知schema、签名链不连续或head不匹配都会失败关闭。

## 4. 只读恢复验证门禁

`verify_recovery_root_backup()`不会恢复数据库、创建服务、修改Root high-water或执行任何业务写入。它只读取备份目录并返回明确标记为`read_only=true`、`restore_performed=false`的核验结果。

调用方必须从独立OTR控制面注入以下数据，不能从待验证备份包本身提取：

1. Recovery Root ID、signing key ID和Root公钥SHA-256 pin；
2. OTR key ID和32字节公钥pin；
3. 被OTR审批的精确Manifest digest；
4. OTR已记录的previous manifest digest；
5. 每个Witness/namespace对应的精确root sequence、root record digest、witness sequence和witness record digest。

本参考实现要求备份namespace高水位与域外OTR授权的namespace高水位精确相等。低于外部高水位的旧快照直接拒绝；高于外部高水位的快照也不自动接受，必须先由独立OTR控制面核对并签发针对该Manifest的明确授权。不得通过“取较大值”、自动推进floor或清零重建来消除差异。

Manifest的previous digest形成备份链提示，但只读验证器仍要求外部明确提供预期前驱和精确Manifest digest；单靠备份目录中的链条不能建立最新性信任。

## 5. 失败语义

| 情况 | 处理 |
|---|---|
| OTR公钥pin/key ID不匹配、签名无效 | 拒绝，不尝试其他key |
| Manifest摘要或前序摘要与域外OTR记录不符 | 拒绝旧Manifest/分叉 |
| SQLite字节摘要/长度不匹配 | 拒绝快照 |
| Root identity、公钥、schema或application ID漂移 | 拒绝快照 |
| Root record签名、前驱、request index、head或namespace集合不匹配 | 拒绝快照 |
| namespace高水位低于或不同于域外OTR授权 | 保持停写，转人工事件处置 |
| 包含未知文件、符号链接或目标覆盖 | 拒绝，不进行自动清理 |
| 工具不可用、文件读取失败或核验结果未知 | 不恢复、不启动Root、不降级到Witness本地状态 |

## 6. 本地测试覆盖

验收矩阵为ASSET-000145，编号ERRB-001～ERRB-020。专项测试覆盖有效快照、双层签名分离、错误OTR pin、Manifest摘要/前序、签名和canonical JSON篡改、SQLite字节篡改、内部Root head篡改、Manifest namespace元数据篡改、域外high-water不匹配、Root key漂移、文件集合与覆盖保护、源数据库不变和显式外部信任输入。

本轮测试只验证本机SQLite及合成Ed25519 key下的协议参考行为。最终Knowledge Quality Run 47029828453 / head 88b46a7bac6bdb3f87c88d33f6f2ed584369c3db通过；21项专项测试方法与ERRB-001～ERRB-020矩阵全部完成映射并通过；全库1818 tests / 41 skipped，两个必需Job success。状态：DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

## 7. 明确未实现/未证明事项

- 工具不加密SQLite快照；`encryption_key_id`只是外部密钥引用标签，不是加密证明。
- 工具不提供对象锁、WORM或不可删除存储；`worm_status`固定声明为未证明。
- OTR私钥实际离线、多方保管、双人审批和审批工作流尚未接入；签名密钥由调用方注入。
- 未实现云/HSM/KMS/WORM Provider、跨站点quorum、leader fencing或独立账户/网络/管理员/备份故障域。
- 未实现写入式恢复、服务切换、密钥轮换或灾备演练；验证PASS不等于允许生产解封。
- 未证明RPO=0、业务RTO、真实生产恢复能力或机床现场运行。

**最终结论：** Phase B2提供已通过本地合成CI的参考快照与只读验证器；该结果不等于生产恢复就绪。生产放行仍必须完成独立OTR、加密WORM、线性一致Root服务、隔离恢复和双人批准的外部证据。
