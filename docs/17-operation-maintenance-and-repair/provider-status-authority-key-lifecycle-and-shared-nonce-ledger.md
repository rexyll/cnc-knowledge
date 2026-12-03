# Recovery Root HSM/KMS Provider状态Authority密钥生命周期与Nonce共享账本参考实现

- 轮次：Round148-TAI-43
- 阶段：Phase D3A（生命周期与防重放基础组件）
- 章节：CH17 运行维护、备件与信任链治理
- 基线：Round147-TAI-42 Phase D2
- 实现状态：DONE / LOCAL_SYNTHETIC_TEST_PASS
- 验证边界：NOT_PRODUCTION_VALIDATION
- 当前操作分支：`main`

## 1. 目标与范围

Round147已经为Provider operation status response增加独立Ed25519签名证明和逐请求256-bit nonce，但信任配置仍是单一固定Status Authority公钥；Coordinator也只在每个本地journal中保存已使用nonce。若Status Authority轮换、暂停或紧急撤销，旧配置缺少可验证的生命周期演进记录；若多个进程/节点分别维护nonce集合，也无法形成全局唯一性。

Round148 Phase D3A建立两个可复用的基础组件：

1. **签名的Status Authority PinSet生命周期链**：记录状态签名密钥的版本/epoch、激活、轮换重叠、暂停和撤销；每次pin-set更新由独立的pin-set update signer签署，并通过sequence、previous digest与外部高水位checkpoint防止静默回滚。
2. **事务化Nonce防重放账本参考实现**：对nonce/request ID全局唯一约束（限同一共享数据库事务域），记录reserve、dispatch、verified/rejected事件；超时或结果未知时不回收nonce。

本阶段交付的是独立的参考模块与自动化测试，不是现有Round147 Adapter/operation journal的端到端替换。Phase D3B仍需把pin-set解析接入proof verifier、把nonce ledger接入Durable Coordinator，并明确外部共享强一致服务和跨故障域checkpoint接口。

## 2. Status Authority Key Lifecycle Pin

实现文件：

`scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_lifecycle.py`

`StatusAuthorityKeyLifecyclePin`固定：
- provider_id、provider_account_id、authority_id；
- key_id、key_version、严格递增key_epoch；
- Ed25519算法、公钥及SHA-256 fingerprint；
- max_validity_seconds（1～3600秒）；
- lifecycle state、valid_from_utc；
- 轮换时的signing_not_after_utc与verification_not_after_utc；
- 撤销时的revoked_at_utc。

不保存私钥。状态私钥必须与Recovery Root业务签名key、Key Attestation Authority key和PinSet Update Signer key相互独立。PinSet Update Signer只授权信任配置变更，不替代Provider Status Authority对单次status proof的签名。

### 2.1 状态机

| 当前状态 | 允许的后继状态 | 验证语义 |
|---|---|---|
| ACTIVE | ACTIVE / OVERLAP / SUSPENDED / REVOKED | 当前有效密钥；签发时间不得早于valid_from_utc |
| OVERLAP | OVERLAP / SUSPENDED / REVOKED | 仅允许在signing截止时点之前签发的证明；验证必须发生在verification截止时点之前 |
| SUSPENDED | SUSPENDED / REVOKED | 立即拒绝该key签发的proof |
| REVOKED | REVOKED | 不可恢复、不可重新激活；立即拒绝 |

状态演进只能单向收紧。PinSet不能删除历史key记录；现有key的authority、key ID/version/epoch、算法、公钥、fingerprint、最大proof有效期和valid_from均不可改写。已暂停或已撤销的key不能重新激活；重新启用必须创建更高epoch的新key。

一个pin-set必须且只能有一个ACTIVE key。key ID、epoch和公钥fingerprint不得重复。每次轮换必须使用大于历史最大epoch的新身份，并同步将旧ACTIVE key转为OVERLAP、SUSPENDED或REVOKED。

### 2.2 双截止时间和证明有效期

轮换中的旧key使用两个独立时间边界：

- `signing_not_after_utc`：Provider必须停止用旧key签发新status proof的时点；
- `verification_not_after_utc`：验证端停止接受旧key proof的时点。

验证端同时检查proof issued time和当前Trusted UTC。proof必须在旧key的签发窗口内产生，验证必须在重叠窗口结束前完成。代码还强制：

`verification_not_after_utc >= signing_not_after_utc + max_validity_seconds`

否则返回`OVERLAP_VERIFICATION_WINDOW_SHORTER_THAN_MAX_PROOF_VALIDITY`。该检查避免在允许的最后一刻签发的、仍处于最大有效期内的proof被重叠窗口过早截断。Trusted UTC必须来自独立可信时间源；本地系统时钟不能自动成为可信UTC证据。

SUSPENDED和REVOKED在当前pin-set下立即fail-closed，不因proof声称签发较早而自动豁免。历史审计如需重建撤销前的信任状态，必须保留对应的完整pin-set版本链和撤销事件，并由后续审计策略明确处理；本阶段不提供历史信任例外机制。

## 3. Signed PinSet Update协议

`StatusAuthorityPinSet`按provider/account/authority建立单调更新链，包含：
- format=`cnc-provider-status-authority-pinset-v1`；
- sequence；
- previous_digest；
- active_key_id；
- 按key_epoch递增排序的完整历史key列表。

更新Envelope包含canonical body和Ed25519 signature。签名使用独立domain separation：

`cnc-provider-status-authority-pinset-update-signature-v1\\0`

PinSet digest也使用独立digest domain，避免把签名用途与对象标识混用。更新时验证：
1. Provider、account与authority身份未改变；
2. sequence严格增加1，previous_digest等于当前pin-set digest；
3. 新增key的epoch大于历史最大epoch；
4. 旧key记录不删除，密钥材料和身份不被改写；
5. 状态迁移遵循单向规则，不能恢复已暂停/撤销key；
6. update envelope正文与拟追加PinSet完全一致；
7. update signer与所有Status Authority key公钥不同，Ed25519签名通过固定Trust Anchor验证。

Trust Anchor中的update signer公钥必须通过独立可信渠道分发和保管。该签名证明配置更新者获准签署pin-set，不证明新Status Authority私钥确由真实Provider控制；Provider仍需提供密钥托管、身份与状态查询后端绑定证据。

## 4. PinSet Journal与外部防回滚Checkpoint

`StatusAuthorityPinSetJournal`使用独立SQLite参考journal：
- 从sequence 0 genesis开始；
- 每次只追加完整pin-set body、digest、previous digest与update signature；
- 对历史记录设置UPDATE/DELETE拒绝触发器；
- 重开时从genesis逐条复验更新签名、sequence、predecessor和digest链；
- 要求调用方提供`StatusAuthorityPinSetCheckpoint(sequence,digest)`，且其值与journal当前head完全一致。

Checkpoint必须存放在该SQLite journal之外的独立、受保护、单调高水位服务中。推荐未来映射到已有Root-of-Roots / quorum / External Floor Authority体系，但本轮没有自动连接这些服务。

必须理解以下故障边界：
- 如果journal回滚或被截短，而外部checkpoint仍保持较高sequence/digest，重开必须失败关闭；
- 如果本地pin-set追加已提交，但进程在外部checkpoint更新前崩溃，旧checkpoint与新journal head不一致，重开同样失败关闭；运维需通过受控恢复流程核对签名链并推进外部checkpoint；
- 如果数据库和外部checkpoint一起被同一故障域回滚，当前本地实现无法发现。外部checkpoint的独立故障域和防回滚能力是安全前提；
- SQLite append-only trigger不是WORM。拥有足够本地管理权限者仍可能替换数据库或移除trigger。

`StatusAuthorityPinSetJournal.rollback_resistant=False`是有意保留的能力声明，不得将此本地SQLite引用实现宣传为生产anti-rollback服务。

## 5. Nonce Ledger协议与事务语义

`SQLiteStatusProofNonceLedger`使用两张表：

- `nonce_requests`：nonce为主键、request_id唯一，固定operation_id、node_id和reserved_at_utc；
- `nonce_events`：仅追加事件，保存状态转移、时间及已验证proof digest。

Nonce必须为64字符小写hex（256-bit随机值）；request ID、operation ID和node ID均进行严格身份格式校验。reserve在`BEGIN IMMEDIATE`事务中插入nonce request及RESERVED事件；唯一约束冲突统一返回`NONCE_OR_REQUEST_ID_REPLAY`。状态仅允许：

`RESERVED → DISPATCHED → VERIFIED`

或

`RESERVED / DISPATCHED → REJECTED`

重复dispatch、终态回退和未预留nonce的transition均拒绝。Provider查询已经dispatch但发生timeout/connection loss时，nonce保留为DISPATCHED；不得把它恢复为可用状态，也不得以相同nonce重新发起查询。后续核验必须使用全新nonce和新request ID。

数据库使用WAL、FULL synchronous、busy timeout及显式事务。多连接/多进程对同一SQLite事务域的竞争通过主键/唯一约束串行化。本地自动化测试覆盖两个独立ledger实例共享同一数据库文件时的重复nonce与并发单赢家行为。

### 5.1 跨节点限制

当前实现的准确能力是**共享同一个本地SQLite事务数据库时的跨连接/跨进程唯一性参考模型**，不是多主机集群协议。它没有连接中央数据库、Redis、共识服务或跨区域强一致存储，也没有实现节点成员管理、网络分区仲裁、租约或共识提交。

生产多节点必须替换成满足线性一致/等价强一致事务语义的共享nonce ledger，并保证所有节点在相同唯一性域中对nonce和request ID做原子预留。不能把每个节点独立的SQLite文件、弱一致缓存或普通网络共享文件系统视为全局防重放账本。若共享账本不可达，必须fail-closed，不允许退化为节点本地nonce集合。

当前`record_verified`接收上层已验真的proof digest；它本身不执行Provider签名验证，也不替代Round147 Adapter的signature/context verification。D3B需在协调器中保证reservation的operation/request上下文与最终proof绑定。

## 6. Proof保留、归档和灾难恢复

本阶段没有实现自动过期删除、压缩、保留策略执行器或归档清理。当前原则是：
- nonce永不复用；已使用nonce记录不可静默删除；
- pin-set历史不能覆盖或删除；
- status proof正文、签名、digest与审计事件按既有Round147 journal保留；
- 任何备份/迁移/归档都需保留原始字节、哈希、签名、sequence、predecessor和可信时间证据；
- 在授权的外部不可变归档及恢复校验未建立前，不做静默删除或压缩；
- 恢复时需校验pin-set完整链、外部checkpoint、nonce ledger完整性、operation proof记录与Provider operation状态；DISPATCHED/UNKNOWN结果不得因恢复而自动重发sign或复用旧nonce。

本地SQLite文件、WAL及备份仍处于同一可能故障域的风险必须单独评估。必须定期演练：恢复到旧checkpoint、恢复缺少尾部pinset记录的备份、nonce ledger丢失、journal与外部checkpoint不一致，以及Provider查询返回UNKNOWN时的人工对账流程。本轮只实现核心检测/拒绝逻辑，不声称已具备生产灾备与保留服务。

## 7. 专项测试与验收矩阵

新增17个专项测试方法，映射16项`SAL-001～SAL-016`场景：
- 签名pinset轮换、predecessor/sequence和update signer验证；
- epoch/identity不可复用、key状态迁移不可回滚；
- ACTIVE/OVERLAP/SUSPENDED/REVOKED验证及双截止时间；
- 最大proof有效期与overlap窗口一致；
- 外部checkpoint重开核验、历史缺失和rollback mismatch拒绝；
- 两个ledger实例的nonce重复、request ID重复和并发单赢家；
- reservation到VERIFIED的状态机、timeout后保留DISPATCHED且禁止回收；
- 非canonical nonce与memory database拒绝。

测试文件：

`tests/test_spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_lifecycle.py`

资源矩阵：

`resouces/17-operation-maintenance-and-repair/provider-status-authority-lifecycle-and-shared-nonce-ledger-v1.csv`

## 8. 与Round147现有链路的集成边界

Round147既有`NonExportableEd25519HsmKmsSigningAdapter`仍使用单一固定`ProviderOperationStatusAuthorityPin`；Round147 operation journal仍为schema v3并固定单一status key identity。D3A没有改变该Adapter、Durable Coordinator或journal schema，也没有在现有status query路径中自动预留/消费本轮nonce ledger。

因此：
- 此模块当前提供签名PinSet、密钥生命周期解析、checkpoint校验和nonce账本API；
- 实际状态proof依然由Round147现有固定pin路径验证；
- 现有proof table仍不读取轮换PinSet；
- 不能宣称已实现多节点全局nonce replay prevention；
- 不能把D3A组件视为已部署的生产Status Authority PKI。

**后续Phase D3B**：把PinSet Journal与Adapter的状态key解析绑定；将状态key id/version/epoch与对应pinset sequence/digest记录进proof审计上下文；把nonce reserve/dispatch/verified流程接入Durable Coordinator；对外部nonce store与checkpoint服务增加强一致协议契约；完成并发、竞态、provider timeout、key rotation时在途proof、紧急revoke、重启与灾备端到端测试。若需要变更Round147 journal schema，必须提供显式受控迁移/历史对账策略，不得自动迁移旧v1/v2日志或静默重写v3历史。

## 9. 安全边界与生产门禁

- 所有测试密钥均由software test key生成；没有连接真实HSM/KMS或Provider状态服务。
- PinSet Update Signer Trust Anchor的分发、托管、轮换、吊销和紧急恢复尚未生产验证。
- 签名更新链只能证明受信update signer批准了某个PinSet；不能证明Provider状态key custody或数据库状态真实性。
- PinSet journal虽有本地append-only triggers，但不是WORM、不可篡改存储或独立故障域。
- Nonce ledger仅对同一个SQLite事务域提供本地原子唯一性；集群共享强一致后端尚未实现。
- proof retention、归档、加密、外部防回滚、跨区域复制、恢复点/恢复时间目标及多管理员治理尚未验收。
- 当前结果仅为`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。不代表供应商认证、生产HSM/KMS、生产PKI或多节点服务通过。

## 10. CI验收

[Knowledge Quality Run 47072911879](https://github.com/rexyll/cnc-knowledge/actions/runs/47072911879) 对应测试head `dd92841b5eff188d90b5898e990984fe9bf336bb`，completed/success：
- 两个必需Job均成功；
- 全库1928 tests / 41 skipped；
- CH12 numerical resource tests成功；
- CH17 fixture validator 0 errors / 5 warnings；
- CH17 offline simulation 30/30、failed=0、external_connections=NO、writes=NO；
- strict knowledge lint 0 errors。

状态：**DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION**。
