# Recovery Root备份OTR多方审批声明与签名验证

**知识编号：** KNOW-000082  
**章节：** CH17 操作、维护与维修  
**轮次：** Round142-TAI-37 / Phase C1  
**状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION

## 1. 目标与范围

本阶段在Round141 Phase B2 Recovery Root一致性备份与只读验证器之上，增加独立OTR多方审批声明格式及阈值签名验证。复用既有`TrustRootPinSet`和`OTRMemberPin`，不创建平行OTR公钥注册体系。

新增模块：

- `scripts/spare_parts_provider_grant_floor_witness_recovery_root_backup_otr_approval.py`
- `tests/test_spare_parts_provider_grant_floor_witness_recovery_root_backup_otr_approval.py`
- `resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-recovery-root-otr-approval-v1.csv`

用途固定为`BACKUP_ARCHIVE`：仅批准指定的、已经过只读验证的备份Manifest作为归档对象。它不是灾难恢复执行许可，不授权数据库写入、服务启动、Root high-water推进或站点解封；验证报告固定为`restore_authorized=false`。

## 2. 信任根、策略和阈值

验证器必须接收从备份包和审批封套之外取得的：

1. 已由既有TrustPinBundle/RootSetTransition链验证的`TrustRootPinSet`；
2. 域外固定的审批策略对象及`expected_policy_digest`；
3. 域外固定的`expected_otr_root_set_digest`；
4. 独立OTR审批账本中的expected approval sequence、previous approval digest和本次批准的精确approval digest；
5. 独立可信时间源提供的`trusted_now_utc`。

沿用既有TrustRootPinSet约束：成员ID和公钥唯一、奇数成员集合、阈值必须是严格多数。审批策略的`minimum_signatures`不得低于Root Set阈值，也不得超过成员数。审批封套不能携带新公钥、降低阈值或更换Root Set。

默认要求请求发起者`requested_by`不得出现在approver签名成员集合中。成员ID只是外部身份体系中的逻辑标识；代码无法仅凭Ed25519签名证明真实自然人、设备保管人或组织审批流程。

## 3. 审批声明和签名

审批主体使用RFC 8785 canonical JSON，并由专用domain separator隔离签名。声明绑定：
- 审批ID、单调序列、前序审批摘要；
- purpose、policy ID/revision/digest；
- OTR authority/cluster/root-set revision/digest；
- requested_by、change_ticket_id、生效/过期时间；
- backup ID、Manifest digest及previous Manifest digest；
- Recovery Root ID、signing key ID、公钥指纹；
- snapshot SHA-256及全部namespace双层high-water摘要。

每个签名只包含member ID和canonical Base64 Ed25519签名。未知成员、重复成员、无效签名、非canonical编码均拒绝；签名数同时满足策略阈值与既有OTR Root Set阈值。私钥不会传入本模块，模块只提供待签名字节/摘要函数及公钥验证。

## 4. 两阶段验证顺序

1. 先执行Round141 `verify_recovery_root_backup()`，使用包外Root/Manifest signer pin、批准的Manifest digest、前序Manifest digest和逐namespace精确high-water，取得只读`RecoveryRootBackupVerificationReport`。
2. 使用`build_recovery_root_backup_otr_approval_body()`生成待签名主体。
3. 每位OTR成员在其受控签名环境中对`recovery_root_backup_otr_approval_signing_bytes(body)`返回的字节签名；私钥不进入服务进程。
4. 汇集签名形成`{body, approval_digest, signatures}`封套。
5. 使用`verify_recovery_root_backup_otr_approval()`，注入域外Root Set、策略、approval sequence/previous digest/approved digest及trusted UTC。
6. 只有基础备份核验和OTR审批核验都成功，才可把该对象登记为BACKUP_ARCHIVE已批准对象。

审批声明必须精确匹配已验证报告中的backup ID、Manifest/previous digest、Root身份和公钥指纹、snapshot SHA-256及所有namespace high-water。任一值改变都需重新审批。

## 5. 防重放与时效

验证器要求approval sequence、previous approval digest及最终approval digest精确匹配外部OTR审批账本的expected值。旧审批、跳号、分叉或重放均拒绝。该模块不持久化审批账本，也无法自行识别OTR账本回滚；生产调用方必须由独立OTR控制面保护该head。

时间采用严格UTC格式，审批必须已经生效且未过期，且有效窗口不得超过域外固定策略的最大期限。可信UTC不可用、OTR head不可用或策略未能固定时必须fail-closed，不允许退回本机时间。

## 6. 测试覆盖与CI验收

验收矩阵ASSET-000146包含OTRA-001～OTRA-027，27项均逐项映射到独立专项测试方法，覆盖有效2-of-3阈值签名、低阈值、重复/未知成员、错误签名、requester分离、Root Set/策略pin、序列/前驱/摘要、备份与namespace绑定、时间、canonical JSON及归档用途隔离。

最终Knowledge Quality Run 47035664045 / head 77eb79e72368aaccbd31b01ded28163f25410714 completed/success；Knowledge structure and data quality与CH12 numerical resource tests两个必需Job全部成功。全库1845 tests / 41 skipped；本模块27项专项测试方法全部通过；fixture validator RESULT PASS (0 errors, 5 warnings)；strict knowledge lint RESULT PASS (0 errors)；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。状态：DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

首次Run 47032612628在两项原始JSON负向测试中暴露测试helper把bytes当字典读取的问题（2 errors）；验证器拒绝逻辑和其余25项专项测试均通过。修复helper后Run 47035664045 全库复跑成功；首次失败Run不计入验收证据。

## 7. 明确未实现/未证明事项

当前测试只使用合成Ed25519密钥和合成备份验证报告。该模块不生成/持有OTR私钥，不实现真实人员身份认证、可信签名工作站、持久化审批journal、HSM/KMS、加密/WORM或独立管理员/存储故障域。它不执行restore，也不把BACKUP_ARCHIVE审批提升为RESTORE授权。

**最终结论：** 本阶段提供已通过本地合成CI的OTR阈值审批声明与验证参考实现；真实离线custody、组织级双人/多方审批、独立审批账本和WORM仍需单独部署验收。
