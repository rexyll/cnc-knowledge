# Root-of-Roots独立外部高水位托管协议与客户端协调器

**任务：** Round131-TAI-26  
**状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**资产：** ASSET-000134 / KNOW-000070  
**依赖：** Round127 Root Continuity quorum certificate；Round128 Root-of-Roots签名receipt与\`RootOfRootsExternalFloor\`；Round129 mTLS HTTPS Gateway；Round130 SQLite Durable Root-of-Roots Service。

## 1. 问题定义

Round128的\`RootOfRootsExternalFloor\`是一个由调用方提供的四字段状态对象：

- \`external_sequence\`
- \`record_digest\`
- \`checkpoint_position\`
- \`checkpoint_digest\`

Round130已将Root-of-Roots记录链、请求幂等结果和签名receipt保存在SQLite中。但四字段floor本身还没有独立的托管服务、持久化接口、签名回执、幂等推进和unknown-outcome恢复协议。如果客户端从Root-of-Roots数据库或同一备份恢复floor，Root服务和floor可能共同回滚到相同旧状态，客户端就缺少拒绝证据。

Round131将该floor升级为独立的External Floor Authority API，并为客户端定义有序协调协议。它是本地参考实现与conformance设计，不代表真正部署了独立故障域。

## 2. 信任域与角色

### 2.1 Root-of-Roots Service

负责接受quorum-certified checkpoint并维护外部record链，提供Initialize、AdvanceCAS、GetHead、GetRequest和按sequence读取的GetRecord。GetRecord返回目标历史record与调用时的当前head，整个响应由Root-of-Roots service Ed25519密钥签名；mTLS Gateway使用独立GET_RECORD operation scope授权。

### 2.2 External Floor Authority

独立保存每个(witness, namespace, generation)的四字段floor，验证Root-of-Roots service receipt后再执行自身CAS。Authority有独立的service ID/epoch/cluster/key ID/trust revision和Ed25519 signing key。它固定Root-of-Roots service trust pin，但不得从Root服务数据库、Authority自身数据库或普通备份中自动学习该pin。

### 2.3 Client Coordinator

协调Root服务和External Floor Authority。客户端独立持有两套out-of-band trust pins：Root-of-Roots service pin和External Floor Authority pin。任何一端无法验签、不可用、namespace不匹配或状态不确定时均fail-closed，不允许退回到同一数据库读取floor。

## 3. Authority协议

Transport-neutral Authority API由参考实现提供：

- \`initialize_floor(request)\`：只接受显式expected-absent和全零floor；必须附带已验签的Root-of-Roots genesis receipt。
- \`advance_floor_cas(request)\`：在四字段CAS匹配时，把floor严格推进一个external sequence/checkpoint position；请求携带Root-of-Roots service签名证据。
- \`get_floor(witness_id, namespace_id, generation, nonce)\`：返回nonce-bound Authority签名floor receipt。
- \`get_request(witness_id, namespace_id, request_id, request_digest, nonce)\`：恢复一次floor推进是否已提交。

每个推进请求保存规范request、request digest、来源Root receipt、推进后的四字段floor以及Authority原始签名receipt。SQLite参考实现使用WAL、FULL synchronous、foreign keys、busy timeout和BEGIN IMMEDIATE事务，原子写入record、request/idempotency结果及head；每次重启和读操作重新验证完整历史链。相同request exact replay必须返回原始签名receipt；request ID被不同payload或nonce复用时拒绝。签名回执绑定Authority身份/epoch/cluster/key/trust revision、namespace/generation、request ID/digest、nonce和floor四字段。

## 4. Root receipt验证与floor推进

Authority必须在修改状态前验证Root-of-Roots service来源证据：

1. 使用固定Root service trust pin验证Ed25519签名、service identity/epoch/cluster/key/trust revision。
2. 校验operation、nonce、request ID/digest、witness/namespace/generation与Authority请求scope一致。
3. 从被签名receipt中提取目标record，重新规范化并验证record digest。
4. 目标record的external sequence必须恰为当前floor的下一位；record的previous record digest和previous checkpoint digest必须分别等于当前floor对应digest；checkpoint position必须恰好加一。
5. 只有完成来源证据验证和四字段CAS后，Authority才可在一个事务中持久化floor、request outcome和Authority receipt。

不得仅凭客户端传入的record、digest或sequence推进floor；不得把Root服务返回的当前head直接当作可跳跃的floor目标。

## 5. Floor滞后多个record时的catch-up

一个必须显式设计的竞态是：Root-of-Roots已经提交到position \(n+1\)，而External Floor Authority仍在\(n-1\)。例如客户端在提交position \(n\) 后崩溃，另一客户端随后又提交了position \(n+1\)。

此时不能将Authority直接推进到\(n+1\)，因为中间position \(n\)尚未在Authority中逐条确认。只靠GetRequest也不够，因为恢复客户端未必知道其他写入者的request ID。协调器改用GetRecord(external_sequence)读取带签名的历史record，先验证并推进\(n\)，再取得并验证\(n+1\)。

因此，专用record-evidence verifier必须区分：
- **目标record：** 本次准备推进到Authority的历史record，必须恰好是当前floor的下一条；
- **当前service head：** Root服务此刻的最新head，可以高于目标record，但不能低于目标record，且必须属于相同service和namespace/generation。

当head高于目标record时，不应将可逐条验证的历史record误判为分叉；同时不能因为head已更高就跳过中间record。每次Authority推进仍只允许一个position。

## 6. 客户端协调顺序

1. 从External Floor Authority读取当前floor并使用独立Authority trust pin验签。
2. 向Root-of-Roots执行Initialize/AdvanceCAS，保留原始request ID/digest和nonce。
3. 使用Root service trust pin验签其mutation receipt，并将目标record与当前floor比较。
4. 将来源receipt和四字段expected floor提交给External Floor Authority执行CAS。
5. 验证Authority签名回执，只有确认floor推进成功后才向上层报告双层提交完成。
6. 若Authority推进响应丢失，使用原request ID/digest调用Authority GetRequest；不生成新的mutation ID、不自动重放推进请求。
7. 若Root服务提交成功而Authority未推进，恢复时从原请求证据逐条catch-up；若Root服务head低于Authority floor、同序列digest分叉或跳跃，则拒绝并进入审计/恢复流程。

## 7. 持久化与并发设计

本轮计划提供\`local_only\` SQLite参考适配器，采用WAL、FULL synchronous、foreign keys、busy timeout和事务CAS。Authority配置固定自身签名公钥指纹与Root-of-Roots trust pin；floor history、request ledger、signed receipt和metadata head在事务中原子提交。多实例并发时必须只有一个四字段CAS赢家。所有读取重新验证完整floor链、前驱关系、request/receipt绑定和metadata head。

本地SQLite参考实现不能证明管理域独立。两个SQLite文件、两个进程或两把不同软件密钥都不等于跨主机或跨管理员故障域。Authority对Root-of-Roots使用独立配置的trust pin；客户端另行持有Authority trust pin，两者都不会从对应数据库自动学习。

## 8. 验收矩阵与当前状态

资源矩阵为ETFA-001～ETFA-022，22项全部具有自动化测试映射。新增26项Authority专项测试；另有Root GetRecord签名验证、SQLite持久化读路径和mTLS GET_RECORD route/transport scope测试。最终验收：[Knowledge Quality Run 46673635867](https://github.com/rexyll/cnc-knowledge/actions/runs/46673635867)，head `52d6e7da1aba9b4fe1d3ac217f00e6e37898b7fc`；两个必需Job success；全库1558 tests / 41 skipped；CH12数值资源Job success；知识结构/数据质量0 errors / 5 warnings；strict lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。矩阵为LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

## 9. 明确的生产边界

- 本地两个SQLite文件不等于独立failure domain。
- Authority自身若与其唯一trust pin、签名key和普通备份共同回滚，本地验证仍无法自行发现。
- 生产必须将External Floor Authority放在不同管理、存储和备份故障域；Authority trust pin通过独立渠道配置；必要时使用TPM/HSM/KMS、WORM/透明日志、独立管理员、独立恢复权限和演练。
- 按sequence读取历史record的服务签名和mTLS授权也必须纳入测试。本轮不宣称真实远端共识、生产mTLS公网部署、HSM/KMS或独立ultimate root已经实现，也不接入Production Unified schema-v2，不执行机床业务写操作。


## 10. 最终实现与验证结果

- **Authority API与实现：** `RootOfRootsExternalFloorAuthority` Protocol、`SQLiteRootOfRootsExternalFloorAuthority` local-only reference adapter、`RootOfRootsExternalFloorCoordinator`客户端协调器。
- **Root历史记录证据：** `get_record(witness_id, namespace_id, external_sequence, nonce)`返回指定record和当时head的签名receipt；`verify_root_of_roots_record_receipt`检查service pin、nonce、namespace/generation、sequence和四字段前驱。mTLS GET_RECORD使用独立操作权限。
- **Catch-up：** `catch_up_from_root_service`先读取并验签Authority floor，再以floor+1为序号循环获取GetRecord，逐条验证、CAS推进；不依赖未知写入者的request ID，不把service head直接写入floor。head在过程中回退或分叉时拒绝。
- **专项用例：** 26项Authority测试通过，覆盖锁超时、精确幂等、重启、unknown outcome、request ID冲突、存储篡改、并发CAS和共同快照回滚盲区。
- **最终CI：** [Knowledge Quality Run 46673635867](https://github.com/rexyll/cnc-knowledge/actions/runs/46673635867)。全库1558 tests / 41 skipped；知识质量0 errors / 5 warnings；strict lint 0 errors；CH17离线30/30。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

**限制：** 这是本地合成参考实现。测试证明协议与本地持久化/transport边界，不证明External Floor Authority已部署到独立管理、存储或备份故障域；Authority自身及其唯一trust pin共同回滚仍需更高层独立可信根。
