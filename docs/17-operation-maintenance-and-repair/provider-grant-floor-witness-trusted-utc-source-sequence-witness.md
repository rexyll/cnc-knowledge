# TrustedUtcSource序列外部高水位见证（Round138-TAI-33）

## 1. 目标与问题边界

Round137已建立challenge-bound Ed25519 TrustedUtcSource attestation，并在SQLite Trusted Time Evidence Issuer内持久化source sequence high-water、Issuer sequence、source evidence、签名response和事件链。

但这些数据保存在同一个本地SQLite/WAL/备份恢复域。若数据库及其WAL/普通备份被共同恢复到一个内部一致的旧快照，Issuer重新启动后只能证明“当前读到的本地历史自洽”，不能单靠本地历史证明该快照仍是最新状态。source sequence防重放因此仍有明确的共同快照回滚盲区。

Round138引入一个独立注入的Checkpoint Witness契约：在向调用方返回Trusted Time Evidence之前，必须先将Issuer/source最新进度通过Witness自己的单调CAS链锚定。Witness namespace必须显式bootstrap，不允许自动TOFU或在丢失记录后自行重建信任基线。

## 2. 信任边界与非目标

- Witness协议目标是由部署侧提供**单独管理、单调且线性一致**的服务。其独立性不是由Python Protocol名称或单独一个对象自动获得的。
- 本轮包含的InMemoryTrustedUtcSourceSequenceCheckpointWitness仅为本地合成测试fake，标记local_only=True；其内存状态可随进程消失，不具备跨主机、独立管理员、独立备份或生产耐久性。
- 本轮不实现远端HTTPS服务、mTLS Gateway、生产RBAC、Raft/Paxos共识、WORM、HSM/KMS、TPM monotonic counter或独立灾备域。
- 本轮不证明TrustedUtcSource物理时钟正确。Ed25519签名只证明受pin保护的key对指定challenge作出声明。
- 不修改Round137 source attestation wire format、Round137 Issuer签名格式或Round136/137历史；不提供旧数据库静默升级、补签或自动rebootstrap。

## 3. 检查点数据模型

TrustedUtcSourceSequenceCheckpoint是Issuer已完整重验历史后导出的不可变摘要，包含：

1. Witness ID及namespace ID。
2. Issuer身份：authority ID、epoch、cluster、key ID、trust revision和公钥SHA-256。
3. Source身份：source ID、authority ID、epoch、cluster、key ID、trust revision、公钥SHA-256及source trust pin digest。
4. 当前Issuer sequence、latest event digest、latest event predecessor digest。
5. 当前source sequence、latest source-attestation digest、latest source-attestation predecessor digest。

Issuer新增只读get_authenticated_checkpoint()。此方法先验证配置pin和完整历史链，再从head与最后一个事件派生检查点；不暴露私钥，也不接受调用者提供的摘要作为可信状态。

Genesis使用Issuer/source sequence均为0，事件和attestation摘要均为64个零字符。非Genesis必须同时具有非零Issuer/source sequence及对应摘要。缺字段、未知字段、非法digest或不一致Genesis均拒绝。

## 4. Witness记录与CAS协议

TrustedUtcSourceSequenceCheckpointWitness定义三个操作：

| 操作 | 约束 |
|---|---|
| read(witness_id, namespace_id) | 读取当前完整记录；缺失返回未bootstrap状态；无法确认最新状态时拒绝继续签发。 |
| initialize(checkpoint, request_id) | 只允许Issuer/source均处于Genesis的检查点；创建Witness自身sequence=1的BOOTSTRAP记录。 |
| advance(checkpoint, expected_sequence, expected_record_digest, request_id) | 使用Witness当前sequence和record digest执行CAS；只接受严格连续的Issuer successor。 |

每条Witness记录都有独立的Witness sequence、previous record digest、request ID、操作类型、完整checkpoint及record digest。Witness record digest由专用domain separator与RFC8785 canonical JSON计算，不复用Issuer event digest或source attestation digest。

每次advance必须同时满足：
- Witness expected sequence和expected record digest精确匹配当前head；
- Witness ID、namespace和Issuer/source所有身份pin与Genesis保持一致；
- issuer_sequence恰好增加1；
- issuer_previous_event_digest等于Witness当前checkpoint的issuer_event_digest；
- source_sequence严格递增（允许跳号，不允许重复或回退）；
- source_previous_attestation_digest等于Witness当前checkpoint的source_attestation_digest。

相同request ID及相同canonical操作可精确重放并返回原记录；相同request ID对应不同操作摘要必须拒绝。CAS冲突不能以重试新request ID掩盖。

## 5. Anchored Issuer调用顺序

AnchoredTrustedTimeEvidenceIssuer包装既有Issuer与Witness，不接管签名或source获取逻辑：

1. **Preflight：** 先读取Issuer的authenticated checkpoint，再读取Witness。Witness未bootstrap或不可用时，不触发TrustedUtcSource，也不调用Issuer签发。
2. **状态比较：**
   - 本地与Witness检查点完全一致：允许进入本次请求；
   - 本地恰好领先一个Issuer事件，且两个previous digest都精确指向Witness已锚定head：视为上次本地提交后Witness确认结果未知，使用checkpoint digest派生稳定request ID补齐同一successor；
   - 本地落后于Witness：判定数据库回滚，fail-closed；
   - 本地同sequence但digest不同：判定fork；
   - 本地领先超过一个事件或前驱不匹配：要求人工核对，不自动猜测、不批量补锚。
3. **签发：** 状态对齐后调用既有Issuer。精确client challenge replay由Issuer返回原response，不重新消费source sequence。
4. **Postflight：** 重新读取Issuer已验证检查点。没有新增事件时必须与Witness完全相同；若新增恰好一个事件，则CAS推进Witness。
5. **返回门槛：** 只有Witness已确认对应checkpoint，才把response返回调用方。Witness提交前失败或响应丢失时，调用方得到unknown outcome；使用原client request ID/challenge重试，先完成pending checkpoint恢复，再从Issuer幂等记录取回原response。

该顺序解决的是正常协议路径中的单个pending event恢复，不等于任意多事件自动修复。若本地状态领先超过一个事件，或Witness和Issuer身份不一致，必须停机隔离并依据独立审计证据执行人工reconciliation。

## 6. 测试矩阵

资源矩阵：resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-trusted-utc-source-sequence-witness-v1.csv。

ETSW-001～ETSW-018覆盖显式Genesis bootstrap、禁止自动bootstrap、身份pin、双链前驱绑定、CAS、source sequence单调、Witness确认后才返回、exact replay、提交前失败、提交后响应丢失、单事件pending恢复、Witness outage零副作用、共同快照回滚、多事件gap、篡改、request-ID幂等和checkpoint schema fail-closed。

## 7. 状态与验收边界

当前代码、测试和矩阵状态以本轮TaskPlan及TaskHistory中最终CI记录为准。测试若通过，只能标注LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

生产部署至少还需：经独立控制面bootstrap的Witness身份与密钥pin、独立网络/管理/存储/备份故障域、服务端持久化与线性一致CAS、服务端认证receipt、mTLS与最小权限授权、独立审计/WORM、恢复演练以及Witness自身的更高层回滚保护。不得将本地内存fake视为上述任一项已完成。
