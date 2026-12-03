# Archive External Floor SQLite持久化参考服务 — B3-B

**实现：** `scripts/spare_parts_provider_status_proof_archive_external_floor_sqlite.py`  
**测试：** `tests/test_spare_parts_provider_status_proof_archive_external_floor_sqlite.py`  
**矩阵：** `resouces/17-operation-maintenance-and-repair/provider-status-proof-archive-external-floor-sqlite-v1.csv`  
**状态：** LOCAL_SYNTHETIC_TEST_PASS（Run 47141363819）；NOT PRODUCTION VALIDATION。

## 1. 数据库与事务边界

- 仅接受文件型数据库，拒绝`:memory:`和URI数据库路径。
- WAL、synchronous=FULL、busy_timeout、foreign_keys启用。
- 所有写操作使用`BEGIN IMMEDIATE`，同一事务内完成配置pin验证、floor读取与CAS、Root typed source receipt复验、Authority签名receipt、record/request/journal/head写入。
- 单实例线程锁仅减少同对象并发；SQLite事务承担本机多连接写者串行化，不宣称跨主机线性一致。

## 2. 表与完整性

- `archive_floor_authority_config`：固定Authority身份/epoch/cluster/key/trust revision、公钥指纹、Root-of-Roots trust pin、Archive membership digest及Provider/archive/witness/namespace scope。
- `archive_floor_records`：每代一个六字段floor、floor digest、previous record digest、record digest、request绑定和签名receipt；UPDATE/DELETE触发器拒绝修改。
- `archive_floor_requests`：request ID、JCS request digest/bytes、原始receipt及external sequence；用于精确幂等。
- `archive_floor_journal`：每代一条事件，包含previous event digest和当前event digest；UPDATE/DELETE触发器拒绝修改。
- `archive_floor_head`：可重建的当前head投影，重启时必须与完整记录链末端一致。

## 3. 初始化和CAS

- `INITIALIZE_FLOOR`仅允许数据库无record时以完整genesis floor（六字段严格全零）作为expected floor。
- `ADVANCE_FLOOR_CAS`要求已初始化；expected floor六字段必须与当前head完全相等。
- Source adapter必须通过D3D-B2 typed Root receipt验证，要求Archive Head + COMMITTED、固定Root/Archive/Provider/namespace/membership trust scope、quorum证书摘要及逐代前驱。
- Floor successor的external_sequence与archive_generation必须逐代递增；manifest/object/Archive checkpoint/Root record四类前驱由B3-A source verifier校验。
- stale CAS、错误operation、request scope不匹配或source proof拒绝时回滚整个事务，不写入部分记录。

## 4. 幂等与重启验证

相同request ID且request digest及canonical bytes完全相同，返回数据库中保存的原签名receipt，不增加record或journal。相同request ID但request内容变化，返回`IDEMPOTENCY_KEY_REUSE`。

重启时验证配置pin、记录/请求/事件数量一致、每条request canonical bytes及digest、Root typed source receipt、Floor Authority receipt签名及source digest、floor sequence、record digest链、journal event digest链和head projection。删除配置但保留数据、记录缺口、请求/receipt错配、链摘要变化或head不匹配均fail-closed。

## 5. 测试覆盖

BFB-001～BFB-014覆盖文件型数据库约束、expected-genesis初始化、exact replay、request ID冲突、stale CAS、逐代advance、重启验证、trust pin变更、append-only触发器、篡改检测、并发expected-absent单赢家、authority signing key与pin匹配、membership digest匹配及source verification失败无副作用。

## 6. 明确不实现

本切片不提供GetFloor/GetRequest/GetRecord、unknown-outcome恢复查询、逐代catch-up、域外minimum floor比较、快照回滚检测或远端分布式一致性。SQLite文件、WAL、卷快照和备份可被同一管理员/故障域共同回滚。能力标记固定为`rollback_resistant=false`、`cross_node_supported=false`；任何测试PASS仅表示LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
