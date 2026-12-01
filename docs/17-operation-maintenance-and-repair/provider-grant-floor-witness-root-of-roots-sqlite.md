# Root-of-Roots SQLite持久化服务参考适配器

**任务：** Round130-TAI-25  
**状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**资产：** ASSET-000133 / KNOW-000069  
**实现：** \`scripts/spare_parts_provider_grant_floor_witness_root_of_roots_service_sqlite.py\`  
**测试：** \`tests/test_spare_parts_provider_grant_floor_witness_root_of_roots_service.py\`  
**资源矩阵：** \`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-of-roots-sqlite-v1.csv\`

## 1. 目标与边界

Round128定义了transport-neutral Root-of-Roots服务协议和进程内fake；Round129增加了Root-of-Roots mTLS HTTPS Gateway，但Gateway后端仍由调用方注入，Round129集成测试使用内存型服务double。进程重启会丢失该fake中的external record history和request idempotency ledger。

本轮实现文件型SQLite参考适配器 \`SQLiteRootOfRootsService\`，继续实现Round128 \`RootOfRootsService\`接口，允许Round129 HTTPS Gateway直接注入。协议请求字段、record格式、receipt格式、Ed25519签名域和外部floor verifier不因持久化而改变。

**关键边界：可重启持久化不是独立防回滚。** 本地SQLite文件、WAL、文件系统快照和备份都可能处于同一管理员/恢复域。本适配器可以检测局部行篡改、链缺失、分叉、trust配置漂移和不一致head；若数据库及相关备份被共同恢复成内部自洽的旧快照，数据库本身没有独立证据判断它已经回滚。客户端仍必须从数据库与普通备份之外取得并保存 \`RootOfRootsExternalFloor\`，对签名响应执行验签和floor比较。

## 2. 实现结构

### 2.1 服务接口

适配器提供四个与既有协议一致的操作：

- \`initialize(request)\`：只允许明确的expected-absent零高水位初始化。
- \`advance_cas(request)\`：要求请求携带当前external sequence、record digest、checkpoint position和checkpoint digest四字段前置条件。
- \`get_head(witness_id, namespace_id, nonce)\`：读取当前签名head或签名未初始化状态。
- \`get_request(witness_id, namespace_id, request_id, request_digest, nonce)\`：按原request ID与digest恢复已提交请求结果；查询响应绑定新的nonce。

模块复用Round128的请求/记录规范化、quorum certificate验证、record digest、nonce-bound receipt签名和验签实现，避免产生第二套wire协议。SQLite适配器的 \`local_only\` 属性为true，类型名称不暗示远端服务。

### 2.2 SQLite持久化模型

数据库使用文件路径，拒绝 \`:memory:\` 与 \`file:\` URI。连接启用WAL、foreign keys、busy timeout和FULL synchronous配置，并固定schema版本。

| 表 | 职责 | 关键数据 |
|---|---|---|
| \`root_of_roots_service_config\` | 首次初始化时固定服务信任配置 | service ID/epoch、cluster ID、key ID、trust revision、公钥SHA-256、quorum membership epoch/threshold/成员集合摘要 |
| \`root_of_roots_records\` | 按资源命名空间保留单调记录链 | witness、namespace、external sequence、record digest、规范JSON记录 |
| \`root_of_roots_requests\` | 保存幂等请求及其原始提交结果 | request ID/digest、规范request、原始签名receipt、external sequence |
| \`root_of_roots_heads\` | 当前head投影 | namespace generation、sequence、record digest、checkpoint position/digest |

请求结果与记录通过复合外键关联，head指向已存在的记录。成员公钥映射、threshold、membership epoch和服务签名公钥指纹共同固定；若同一数据库换用不同服务身份、签名key或quorum membership，启动必须拒绝。

### 2.3 原子写入和并发

Initialize/AdvanceCAS在同一数据库连接中执行 \`BEGIN IMMEDIATE\`。在持有SQLite写事务期间，适配器：

1. 读取并验证数据库内全部命名空间状态与当前目标链；
2. 校验service/membership trust pin；
3. 比较四字段CAS前置条件；
4. 验证3-of-N quorum certificate及其namespace/generation、checkpoint predecessor和position；
5. 构造record与nonce-bound Ed25519 receipt；
6. 原子写入record、request/receipt幂等结果与head。

事务提交是该单机SQLite实现内的写线性化点。不同进程/对象竞争相同head时，SQLite写锁和事务内重新读取使过期请求无法越过CAS。该结论只适用于此SQLite文件及其锁语义，不等于跨主机共识或远端线性一致性。

同一request ID和完全相同的request字节语义会返回持久化的原始签名receipt；同一ID被不同nonce或payload复用则拒绝。服务重启后可用GetRequest恢复已提交结果，不自动重放mutation。

### 2.4 完整性验证

打开已有数据库时，读取全部命名空间并重建内存缓存前，验证：

- record sequence从1连续递增，record规范JSON和domain digest匹配；
- 前一个record digest与checkpoint digest被下一条记录正确引用；
- 一个namespace的generation保持不变；
- request的规范JSON、request digest、request ID、sequence与对应record完全匹配；
- request中四字段CAS floor与该条记录的实际前驱一致；
- quorum certificate在固定membership下有效且与记录中的checkpoint digest、position和membership epoch一致；
- persisted receipt为规范JSON、签名正确，并绑定服务身份、nonce、request ID/digest、record和当时head；
- metadata head与实际最后一条record一致。

出现缺口、篡改、错误签名、trust drift、孤立行或head不一致时fail-closed，不自动修复、不猜测数据、不重建高水位。

## 3. 验证方案与结果

专项矩阵为ETROS-001～ETROS-019，覆盖重启恢复、精确回执重放、request ID冲突、跨实例并发CAS、文件路径限制、服务身份/签名key/quorum membership pin、配置行缺失、record/request/receipt/head篡改、共同快照回滚及外部floor拒绝旧响应。Round128既有协议测试也在SQLite适配器上复用，检查对原协议的兼容。

**最终验收：** Final: both required CI jobs completed/success; repository unit suite 1503 tests / 41 skipped (1462 passed); CH12 numerical resource job success; CH17 offline simulation 30/30 with 0 failures, external_connections=NO and writes=NO; knowledge structure/data quality 0 errors / 5 warnings; strict knowledge lint 0 errors. ETROS-001～ETROS-019 all covered and passed. Status LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION. 专项Root-of-Roots与SQLite适配器测试、mTLS Gateway四操作端到端测试、服务重启后GetRequest恢复、链缺口与数据库共同快照回滚边界验证均通过。18项矩阵状态与CI证据已逐项登记。

## 4. 运行限制和生产差距

- SQLite单文件/WAL不提供跨主机Raft/Paxos共识、远端linearizable witness或多故障域仲裁。
- 数据库、WAL、普通文件快照和备份若由同一恢复流程共同回滚，内部一致的旧状态可能重新通过本地校验。
- 签名key和quorum membership pin若只保存在同一部署配置/恢复域，也不能证明配置本身没有被回滚。
- 真正防回滚必须将external floor独立保存于服务数据库和普通备份之外，并由独立域管理；生产还需要真实多节点quorum、独立密钥管理/HSM或KMS、WORM/透明日志、独立备份/恢复权限、审计与恢复演练。
- 本轮测试仅为本地合成测试；没有连接生产服务、真实远端集群、生产PKI、HSM/KMS、WORM或机床控制器，不触及机床业务数据，也不执行任何现场写操作。

## 5. 上下游关系

- 上游：Round127 Root Continuity quorum certificate；Round128 Root-of-Roots协议、record与receipt；Round129 mTLS HTTPS Gateway与SQLite证书授权。
- 下游：真实远端Root-of-Roots部署设计、独立external floor托管、跨故障域共识/恢复演练，以及任何Production Unified schema-v2接入前的独立安全评审。
