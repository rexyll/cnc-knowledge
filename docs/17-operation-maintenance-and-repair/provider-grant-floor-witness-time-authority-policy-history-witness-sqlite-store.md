# Time Authority Policy History Witness SQLite 持久化适配器（Round115-TAI-09）

## 1. 目标

为 Round113 的 PolicyHistoryCheckpointWitness 协议提供单机 SQLite 持久化参考实现，使完整签名 checkpoint、单调 Witness sequence、前序 record digest 和 request-id 幂等结果在进程重启后可恢复；同时使 Round114 的 Ed25519 签名服务封装可以在相同外部 service key/epoch/trust pin 配置下恢复原请求记录。

本轮处理的是 Witness 状态与 request journal 的耐久化切片，不是生产远端服务。

## 2. 数据模型

新增模块：

- scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness_sqlite.py
- SQLitePolicyHistoryCheckpointWitness 实现 PolicyHistoryCheckpointWitness Protocol。
- policy_history_witness_meta 固定数据库所绑定的 Witness ID 与 schema version。
- policy_history_witness_records 追加保存完整 canonical checkpoint bytes、checkpoint digest、sequence、request ID、previous record digest 与 record digest。
- policy_history_witness_requests 追加保存 request ID、逻辑操作 payload digest、目标 policy/sequence/record digest。

签名 checkpoint 原始字段以严格 canonical JSON 存储；签名字节用严格 Base64 表示。read-back 必须重新解析、重新构造 dataclass、重算 checkpoint/record digest，并逐条验证连续 sequence 与 previous digest 链。request journal 必须与对应 record 一一匹配，并根据记录序号重算逻辑操作摘要。

## 3. 事务与恢复语义

1. 初始化和推进都先在事务外验证 checkpoint 签名及 Authority pin。
2. 每次 mutation 使用 BEGIN IMMEDIATE；先查 request ID，再执行状态判定。
3. 同 request ID + 同逻辑 payload digest 返回原 record，允许在响应丢失或进程重启后精确恢复；同 ID + 不同 payload 一律冲突。
4. 初始化必须显式 expected_absent=True，并且目标 policy 尚无记录。
5. Advance 同时比较期望 sequence 与期望 record digest；checkpoint 只允许按既有策略历史的单调规则推进。
6. record insert 与 request journal insert 在同一事务中提交；任一步失败则全部回滚。
7. 多连接/多进程的 CAS 通过 SQLite writer lock 串行化；并发竞争中仅一方能从同一旧 head 成功推进。
8. read/GetRequest 在一致只读事务中重放完整链与 journal，缺行、跳号、篡改、外键错配或 request 与 record 不一致均失败关闭。

## 4. 防篡改能力边界

数据库为本地单机文件，启用 WAL、synchronous=FULL、busy timeout 和 UPDATE/DELETE 阻断触发器。触发器只阻止正常 SQL 路径的行修改，不是 WORM，也不抵御拥有数据库文件/目录权限的攻击者替换文件、修改 schema、删除 WAL 或恢复旧备份。

Witness 服务私钥、service epoch、域外 service trust pin、PolicyHistoryAuthority pin 与最新可信 checkpoint 均不保存于该 SQLite 数据库。service key 由部署方在进程启动时从库外安全通道注入；服务整体回滚后仍可能对旧状态签署 fresh-nonce 回执，因此本轮不声称服务端状态最新性或独立防回滚。

## 5. 明确不做

- 不提供 HTTP/gRPC 服务、网络客户端或跨主机共识。
- 不实现 mTLS、client AuthN、RBAC/ABAC、双人审批或速率限制。
- 不接入 KMS/HSM、WORM、透明日志、外部 Witness 或独立管理/备份故障域。
- 不自动轮换 service epoch/key，也不把 SQLite WAL 或备份当成可信高水位。
- 不实现生产灾备、断电认证、RPO/RTO 声明或真实 TSA/PKI 集成。

## 6. 测试与状态

资源矩阵：resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-witness-sqlite-v1.csv（ASSET-000116，TAIWSQL-001～TAIWSQL-018）。

专项测试：tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness_sqlite.py。

本地合成测试与 Knowledge Quality CI 通过后，矩阵状态最多标为 LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。任何 CI 结果都不能替代独立生产故障域、WORM/外部 Anchor、真实 PKI 或服务上线审批。
