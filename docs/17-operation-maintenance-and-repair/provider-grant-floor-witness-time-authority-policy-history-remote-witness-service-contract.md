# Time Authority Policy History Remote Witness Service Contract

**任务：** Round121-TAI-16  
**状态：** DESIGN BASELINE / LOCAL PROTOCOL REFERENCE IN PROGRESS / NOT DEPLOYED  
**分支：** main only

## 1. 目标与安全边界

Round121将Round116的External Monotonic Anchor Contract、Round114签名回执和Round120持久化检查点收敛为明确的远端服务API契约，并提供transport-neutral客户端协议及单进程conformance fake。

目标：远端Root强一致读与CAS、按原request ID查询终态、精确envelope归档、Root提交与Continuity证据双确认、签名receipt验证、丢响应恢复、身份授权边界和不可用时fail-closed。

本Round不部署远端服务，不实现网络HTTP/gRPC服务端，不声称fake具备跨主机linearizability。mTLS、RBAC/ABAC、HSM/KMS、独立Root/Continuity管理员和备份域、WORM/透明日志仍是生产门槛。

## 2. 逻辑服务与信任边界

- **Remote Witness API Gateway：** 唯一客户端入口；从mTLS peer certificate提取principal，不接受请求体自报身份；执行deny-by-default RBAC/ABAC、namespace授权、限流和安全审计。
- **Monotonic Root：** 每(namespace_id, generation)提供quorum-linearizable GetHead、AdvanceCAS和GetRequest；事务内完成CAS、sequence推进、request terminal outcome和Root position。
- **Root Continuity Anchor：** 由独立管理/凭据/备份域管理；对每个可能向客户端确认的Root position保存连续证明；Root已提交但Continuity不可确认时服务不得返回成功。
- **Immutable Envelope Archive：** 保存原始canonical envelope bytes；写入后按digest read-back；hash pointer不是可恢复内容。
- **Receipt Signer：** 独立service identity/key，对已确认的Root+Continuity结果签发Ed25519 receipt；签名key不可与PolicyHistoryAuthority或Root数据库共用。
- **External Trust Registry：** 域外管理signer/key/service epoch/trust revision及撤销；客户端trust pin不得从被验证的响应自举。

Root、Continuity、Archive和Receipt Signer不能仅凭不同SQLite文件、容器、VM或云项目被认定为独立故障域。部署审计必须覆盖管理员、凭据、KMS、备份、恢复权限和组织级控制面。

## 3. 最小API v1

Base path：`/v1/witnesses/{witness_id}/namespaces/{namespace_id}`。principal只由服务端从mTLS证书映射。

| Endpoint | 语义 | 一致性要求 |
|---|---|---|
| `GET /head` | generation、service epoch、sequence、record/envelope digest、Root position、Continuity position和trust revision | 必须线性一致 |
| `POST /initialize` | 显式一次性bootstrap；expected-absent、外部双人审批、新generation | 必须线性一致 |
| `POST /advance-cas` | expected generation/epoch/sequence/previous digest、request ID/digest和精确envelope | 必须线性一致 |
| `GET /requests/{request_id}` | 原generation下的COMMITTED/NOT_FOUND/COMMIT_UNACKNOWLEDGED | 必须线性一致 |
| `GET /audit?from_position=&limit=` | 连续Root commit/envelope/receipt/Continuity proof导出 | 必须可验证连续性 |
| `GET /trust-status` | Root epoch、Continuity coverage、service epoch及trust revision | 安全决策必须强一致 |

禁止通用PUT覆盖、DELETE、force restore、sequence reset、generation reuse、任意namespace重命名和使用follower/cache进行安全判断。

## 4. AdvanceCAS与终态请求

客户端先将request ID、规范request bytes、request digest、namespace generation/epoch和CAS前置值写入durable client journal。原始envelope bytes按digest归档并read-back，之后才可提交Root。

Root事务原子执行：认证principal/role、检查namespace/generation/service epoch、检查expected sequence和previous digest、检查request ID未冲突、追加唯一successor、保存终态request outcome、推进Root position。相同request ID+相同request digest+相同envelope digest返回原结果；任一绑定字段不同均为IDEMPOTENCY_KEY_REUSE。

Root提交后Continuity Anchor追加连续证明。只有Root commit、Continuity proof与Archive read-back全部匹配时，服务才签receipt并返回COMMITTED。Root单独提交但Continuity失败/未知属于COMMIT_UNACKNOWLEDGED。

receipt必须逐字段绑定service/witness/namespace/generation/epoch/trust revision、operation、request ID/digest、fresh challenge nonce、expected previous tuple、新sequence/root position、envelope digest及Continuity position/digest。客户端保存receipt与proof。

## 5. Unknown outcome与恢复

- 网络超时/连接重置/HTTP 502/503/504不能被解释为未提交。
- 客户端必须使用**原request ID、原request digest和原namespace generation**调用线性一致GetRequest。
- GET_REQUEST=COMMITTED：验证原请求、Root commit、Continuity proof和receipt后返回原结果。
- GET_REQUEST=NOT_FOUND：只允许重发精确相同的原请求；不能换request ID。
- GET_REQUEST=COMMIT_UNACKNOWLEDGED：等待Continuity证据或进入受控隔离；不得推断成功。
- GetRequest不可用或非线性一致：保持OUTCOME_UNKNOWN，冻结该namespace写操作。
- 相同request ID不同payload、envelope或generation必须拒绝。

## 6. 状态码与错误语义

| HTTP | stable error | 处理 |
|---|---|---|
| 200 | HEAD / COMMITTED / NOT_FOUND | 验签并核对精确上下文 |
| 201 | INITIALIZED | 只允许显式bootstrap |
| 401 / 403 | UNAUTHENTICATED / PERMISSION_DENIED | 不重试为其他身份 |
| 409 | CAS_CONFLICT / IDEMPOTENCY_KEY_REUSE / GENERATION_CONFLICT | 读强一致head后重算，不伪造成功 |
| 412 | EPOCH_OR_TRUST_REVISION_MISMATCH | 停止写入并同步域外trust |
| 503 | ANCHOR_UNAVAILABLE / CONTINUITY_UNAVAILABLE | fail closed |
| 504 | OUTCOME_UNKNOWN | 原request ID执行GetRequest恢复 |

错误响应包含稳定machine-readable code与correlation ID，不泄露密钥和拓扑。

## 7. 本地协议参考切片

模块：`scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_protocol.py`。测试：`tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_protocol.py`。

当前模块提供typed transport Protocol、请求/receipt binding、Ed25519验签客户端和single-process fake。Fake使用线程锁测试同进程串行化，不证明跨主机线性一致或高可用；fake中的principal字符串不是mTLS身份认证。TAIRPC-001～015已通过Knowledge Quality Run 46467261223；专项结果与其余全库结果仅为本地合成验收。

## 8. 生产验收门槛

1. Root事务/读路径的线性一致性和CAS范围由一致性模型与多节点并发测试证明。
2. Root与Continuity具备独立管理员、凭据、KMS/HSM、备份、恢复权限和故障域。
3. Archive保存精确字节，具备保留锁/不可变性、读回和跨故障域恢复演练。
4. mTLS证书身份映射、撤销、RBAC/ABAC deny-by-default及审计经安全审查。
5. Receipt signer由HSM/KMS保护；trust pin、service epoch和撤销状态通过域外独立通道分发。
6. 真实多节点测试覆盖分区、主从切换、旧副本读取、双主、Root提交后Continuity不可用、丢响应、request重放和密钥轮换/撤销。
7. 灾备恢复证明不会接受较低Root/Continuity高水位；无法证明时保持隔离。
8. 完成威胁建模、渗透测试、运维演练、监控告警和production approval。

**状态：** API与本地协议参考切片；未部署、未选供应商、未通过生产安全审查；NOT_PRODUCTION_VALIDATION。


## CI验收结果

- 最终测试提交：`5dad0a3ea89a5ba91736feca7fac01367cf1c7fa`；Knowledge Quality Run [46467261223](https://github.com/rexyll/cnc-knowledge/actions/runs/46467261223)两个必需Job均completed/success。
- TAIRPC-001～TAIRPC-015共15项专项测试通过；全库1342 tests / 40 skipped；CH12数值资源测试143/143。
- Knowledge structure/data quality PASS（0 errors、5 warnings）；strict knowledge lint PASS（0 errors）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- 本轮结果仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。没有部署远端服务或生产故障域；本地fake线程锁不证明跨主机linearizability，fake principal不是mTLS认证。
