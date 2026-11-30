# Time Authority Policy History 独立单调 Checkpoint Witness 契约

**任务：** Round113-TAI-07  
**日期：** 2026-11-30  
**状态：** LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**关联知识实体：** KNOW-000063  
**关联资源：** ASSET-000114  
**前置实现：** Round111-TAI-05 / REV-030；Round112-TAI-06 / ASSET-000113

## 1. 问题与目标

Round112-TAI-06已经把签名TrustPolicySnapshot历史链写入本地SQLite，并要求调用方提供数据库之外的最新TrustPolicyHistoryAnchorCheckpoint及PolicyHistoryAuthoritySnapshot。但如果当前checkpoint只保存在调用方临时内存、配置文件或与SQLite共享相同回滚权限的备份域，旧数据库恢复时仍可能同时取回旧checkpoint，无法证明历史head是否落后。

本任务定义一个专用于Time Authority策略历史的独立单调Checkpoint Witness契约。Witness保存每个policy的**完整签名TrustPolicyHistoryAnchorCheckpoint**、独立递增Witness sequence、previous record digest和当前记录digest。客户端从Witness读取最新checkpoint，再以现有REV-030验证器核验SQLite历史。

Witness sequence是独立的防回滚高水位，**不等同于策略revision**。策略revision仍由TrustPolicySnapshot历史链定义；Witness sequence在每次接受新checkpoint时加一。

## 2. 与既有External Witness Anchor的关系

仓库已存在Provider Grant Floor External Witness Anchor、其SQLite参考适配器及通用Monotonicity Witness设计。该协议保护的是Provider Grant Floor迁移的PREPARED/COMMITTED/FINALIZED状态与业务sequence/root，其attestation字段和业务语义不能直接冒充Time Authority策略revision。

本任务不修改、不复用或扩展现有Provider Grant Floor attestation claims，也不把policy ID映射成root migration intent。这里定义独立的typed PolicyHistoryCheckpointWitness Protocol；未来生产实现可以复用同类线性一致CAS服务平台，但必须使用自己的服务身份、策略范围、请求类型、记录格式和审计域。

Round112的本地SQLite数据库也不能充当Witness后端。两个SQLite文件、两个进程或同一主机不同目录都不能证明独立故障域。

## 3. 信任边界与数据模型

每条Witness记录至少绑定：

- witness_id、policy_id；
- witness sequence（首次bootstrap为0，后续每次严格+1）；
- 完整TrustPolicyHistoryAnchorCheckpoint，包括签名原始字节；
- checkpoint_digest（使用既有checkpoint canonical signing bytes及签名重算）；
- request_id、previous_record_digest、record_digest。

record_digest使用独立domain separator和规范化字段计算，并通过previous_record_digest串成Witness记录链。生产Witness必须保留不可变历史或可验证审计导出，不得只保存可覆盖的latest row。

Witness必须自行配置/固定允许的PolicyHistoryAuthority身份与revision。生产checkpoint写入时，Witness服务端必须验证其签名和Authority pin；不能根据请求中带来的任意Authority snapshot自动建立信任。Authority信任轮换不在本轮协议内；当前Witness连续性要求Authority ID、revision、snapshot digest及signature algorithm保持不变，轮换必须经过单独批准的trust transition协议。

## 4. 服务端API契约

| API | 语义 |
|---|---|
| Initialize(expected_absent=true, checkpoint, request_id) | 显式一次性bootstrap。只有独立管理面确认当前policy不存在且checkpoint经过授权核验时允许初始化；不得从SQLite自动导入旧checkpoint。 |
| GetHead(policy_id) | 线性一致读取最新Witness record及完整签名checkpoint；不允许安全决策使用陈旧副本读。 |
| AdvanceCAS(expected_sequence, expected_record_digest, checkpoint, request_id) | 比较sequence与record digest，在同一服务端强一致事务内追加下一条记录并持久化request结果/receipt。服务端自行计算sequence，不接受客户端指定的下一sequence。 |
| GetRequest(request_id) | 恢复响应丢失的请求，返回原始持久化结果；相同request ID但不同canonical请求摘要必须拒绝。 |
| GetAuditRange(from_sequence, to_sequence) | 导出完整可验证的Witness记录链和签名checkpoint，供独立审计/灾备核验。 |
| GetTrustStatus() | 返回服务epoch、当前Authority pin revision及Witness服务身份/密钥状态。 |

AdvanceCAS必须同时比较expected_sequence和expected_record_digest。单独比较revision、checkpoint digest或request ID不足以阻止并发分叉和跨请求重放。CAS成功的记录、幂等请求结果和签名receipt必须在Witness服务自身的一个线性一致事务中提交。

## 5. 客户端发布和验证顺序

### 5.1 初始化

1. 由独立审批/恢复控制域确认该policy的Witness namespace确实未初始化。
2. 调用Round112 SQLite store读取完整历史，并用待登记checkpoint和PolicyHistoryAuthoritySnapshot执行REV-030验证。
3. 只有结果为ACCEPT / VERIFIED才允许发起Initialize(expected_absent=true)。
4. 读取Witness head并确认sequence=0、checkpoint digest和policy ID完全一致。
5. 未确认Witness初始化成功前，不得把本地SQLite历史报告为具备外部防回滚保护。

### 5.2 新revision发布

1. SQLite先完成一条签名策略历史记录的事务追加。
2. 生成由当前PolicyHistoryAuthority签名的新first/head checkpoint。
3. 本地SQLite store必须使用该候选checkpoint成功返回ACCEPT / VERIFIED；未通过时不得调用Witness推进。
4. 读取Witness当前sequence/record digest，调用AdvanceCAS发布新checkpoint。
5. 通过GetRequest处理响应丢失；恢复必须使用完全相同request ID和canonical checkpoint，不可生成新的request绕过未知结果。
6. 线性一致读回Witness head；客户端再次使用Witness返回的完整checkpoint验证SQLite历史。只有本地历史与最新Witness checkpoint完全匹配才可返回成功。

如果SQLite append成功但Witness不可用或CAS结果未知，本地数据库已经领先于Witness；此时必须对该policy fail-closed，不得使用旧checkpoint把新revision当作已锚定。恢复只能以原request ID精确重试/查证，或进入人工隔离。

### 5.3 启动和恢复验证

1. 从独立Witness服务线性一致读取最新记录及完整checkpoint。
2. 验证Witness receipt/service identity、record digest和previous record链；本地参考fake不提供生产receipt。
3. 将checkpoint及独立PolicyHistoryAuthoritySnapshot传给Round112 SQLite store的verify_history。
4. 旧SQLite备份若head落后于Witness checkpoint，REV-030应返回REVISION_ROLLBACK；SQLite比Witness新而尚未锚定时，返回ANCHOR_HEAD_MISMATCH。
5. Witness缺失、不可用、返回旧副本、身份/epoch漂移、record digest链不完整、checkpoint签名/Authority pin错误均fail-closed。

## 6. CAS、幂等和单调语义

- Bootstrap只允许显式expected_absent；不可因Witness数据丢失而自动重新初始化。
- Witness sequence首次为0；每个成功checkpoint advance恰好+1，不允许跳号、回退、复用或清零。
- 策略first_revision在一个Witness连续性区间内固定；策略head_revision每次只能+1。
- 同policy下Authority ID/revision/snapshot digest和signature algorithm必须保持不变；Authority轮换需要另一套双控制审批协议。
- request_id必须绑定操作类型、policy_id、expected sequence/digest和完整checkpoint digest；精确重放返回同一receipt，ID复用不同内容拒绝。
- CAS冲突返回typed conflict和当前head（如授权允许），不静默重试、不覆盖。
- 生产Witness不可用、quorum丢失或只能提供陈旧读时，安全接口不可返回成功。

## 7. 本地参考模型交付边界

本轮新增：

- Protocol：PolicyHistoryCheckpointWitness；
- volatile fake：InMemoryPolicyHistoryCheckpointWitness；
- 组合入口：initialize_policy_history_witness()、publish_policy_history_checkpoint()、verify_policy_history_with_witness()；
- 专项测试：tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness.py；
- 故障矩阵：ASSET-000114 / TAIWIT-001..TAIWIT-017。

Fake只在单进程内存中保存最新record和request idempotency结果，不提供跨进程持久化、网络、mTLS、服务端receipt签名、WORM、独立物理故障域或灾备恢复。它只能测试类型契约、CAS、幂等和fail-closed组合语义。

## 8. 生产化门禁

生产Witness至少需要独立管理与故障域、强一致/线性一致CAS存储、持久request journal、服务端身份与签名receipt、mTLS与RBAC、Authority pin管理、不可变审计导出、独立备份恢复以及防回滚控制。Witness服务自己的整体回滚也必须由其更高层信任根、硬件单调计数器或可验证透明日志保护。

必须演练响应丢失、服务重启、双客户端CAS竞争、分区/quorum丢失、旧副本读、备份恢复、请求ID重用、Authority轮换/撤销、Witness整体回滚、SQLite整体回滚和SQLite领先Witness的未知结果窗口。没有完成的故障域审计和恢复演练不得宣称零RPO、生产防回滚或可信耐久性。

**明确非目标：** 不实现远端Witness服务、网络客户端、云数据库、WORM/透明日志、HSM/KMS、Authority key rotation、真实TSA/PKI或生产隔离队列；不改变Round111的ADR/R111审批状态。


## 9. 实现切片一进展（2026-11-30T19:18:00+08:00）

实现模块：scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness.py。公开类型为PolicyHistoryCheckpointWitness、PolicyHistoryCheckpointWitnessRecord、InMemoryPolicyHistoryCheckpointWitness；组合入口为initialize_policy_history_witness()、publish_policy_history_checkpoint()和verify_policy_history_with_witness()。

新增17项专项测试，覆盖完整checkpoint bootstrap、签名/Authority pin错误、sequence和record digest双字段CAS、head revision连续推进、first_revision与Authority pin漂移拒绝、精确GetRequest式lost-response恢复、request ID payload冲突、SQLite领先Witness和旧数据库备份回滚、并发CAS单赢家。当前仍为IN_PROGRESS，等待Knowledge Quality CI；TAIWIT矩阵所有行保持PROPOSED_NOT_APPROVED / NOT_RUN。

**本地fake的实现限制：** 只在单进程内存保留latest record与request result；不提供服务端签名receipt、跨进程耐久性、远端传输、mTLS/RBAC、独立备份/恢复或独立物理故障域。生产Witness仍需单独部署与审计，不能用本地fake替代。


## 9. 最终本地合成验收结果

**CI：** [Knowledge Quality Run 46407034744](https://github.com/rexyll/cnc-knowledge/actions/runs/46407034744)，对应提交head `1d7c1a63a543fe81d68927605ca97fc61e99f1a3`，两个必需Job completed/success。

- Witness专项测试：17/17通过；CI日志逐项显示全部17个测试均为ok。
- 全库单元测试：1224 tests / 40 skipped；CH12数值资源测试：143 tests通过。
- Strict knowledge lint：0 errors；统计为218 Markdown、717 internal links、837 chapter source citations。
- CH17离线模拟：30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- ASSET-000114矩阵：TAIWIT-001～TAIWIT-017全部为`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。

**验收范围限制：** 仅本地合成的Protocol、InMemory fake、SQLite store组合流程。fake没有持久性、网络、mTLS/RBAC、服务端签名receipt、独立管理/备份/故障域或WORM。生产部署必须由独立服务提供线性一致CAS、可靠幂等请求账本和经审计的回滚保护；本次不宣称生产anti-rollback。
