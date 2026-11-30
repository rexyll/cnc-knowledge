# Time Authority TrustPolicySnapshot历史SQLite持久化适配器

**任务：** Round112-TAI-06  
**日期：** 2026-11-30  
**状态：** LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**关联知识实体：** KNOW-000063  
**关联资源：** ASSET-000113  
**前置模型：** Round111-TAI-05 / REV-030

## 1. 目标与边界

本模块把Round111-TAI-05已经定义的签名TrustPolicySnapshot历史链写入本地SQLite文件，提供追加、重启读取、精确字节核验和调用方提供的外部checkpoint验证入口。它是单主机/单数据库文件适配器，不是新的信任根，也不替代REV-030的签名验证器。

SQLite中只保存历史记录本身：policy ID、revision、原始canonical snapshot BLOB、snapshot SHA-256、previous record digest、记录时间、Authority ID/revision/snapshot digest、签名算法、签名原始字节和record digest。每个policy ID独立维护revision链。

以下数据明确不写入SQLite：
- PolicyHistoryAuthority私钥；
- PolicyHistoryAuthoritySnapshot信任pin；
- TrustPolicyHistoryAnchorCheckpoint或最新head checkpoint；
- WORM/透明日志/外部Witness位置及任何生产密钥材料。

调用方必须从数据库外部的可信位置向验证接口传入最新TrustPolicyHistoryAnchorCheckpoint和PolicyHistoryAuthoritySnapshot。若SQLite文件与外部checkpoint被攻击者同步回滚，当前本地模型无法检测协同回滚。

## 2. 数据库与事务模型

表名为trust_policy_snapshot_history。主键为(policy_id, revision)，保存每条签名记录的完整字段及独立持久化的record digest。

- 初始化时固定SQLite schema version 1；未知版本拒绝启动，不自动降级或重建。
- 文件数据库启用WAL和synchronous=FULL；每次操作使用独立连接，并设置busy timeout。
- 每次追加在BEGIN IMMEDIATE事务内完成：读取当前head、检查revision和previous digest、验证签名与snapshot、插入整行、提交。多个线程/进程的写事务由SQLite写锁串行化。
- 主键(policy_id, revision)拒绝同policy同revision重复插入；完全相同的重复请求作为幂等重试返回False，同revision不同内容拒绝。
- 首条记录允许从任意经checkpoint固定的正revision开始，但previous digest必须为空；后续revision必须严格加1、previous digest必须等于当前head record digest，记录时间不得倒退。
- 使用触发器拒绝常规SQL UPDATE和DELETE；不提供覆盖、删除、压缩或自动修复接口。
- 历史记录上限与REV-030验证器保持一致，为每个policy 512条。超过上限必须另行设计和评审，不自动裁剪历史前缀。

## 3. API与恢复流程

模块：scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_sqlite.py

公开接口：
- SQLiteTrustPolicySnapshotHistoryStore(database, timeout=15.0)：创建或打开持久化SQLite文件；不支持:memory:，因为每次操作使用独立连接。
- append(record, authority_snapshot=...) -> bool：用调用方提供的Authority pin验证记录签名后追加。新插入返回True；完全相同的已存在记录返回False；任何身份、签名、revision、链路或持久化冲突均抛出SQLiteTrustPolicyHistoryError。
- load_history(policy_id)：在单个只读事务中读取该policy的有序记录与原始snapshot bytes，返回SQLiteTrustPolicyHistoryReadback。
- verify_history(policy_id, trusted_checkpoint=..., authority_snapshot=...)：重新读取SQLite内容，并把外部checkpoint和Authority pin直接传给现有verify_trust_policy_snapshot_history()。只有ACCEPT / VERIFIED才可继续使用该历史策略；其他状态均须按QUARANTINE_REQUIRED处理。

典型恢复顺序：
1. 从独立可信配置/控制域取得PolicyHistoryAuthoritySnapshot和最新head checkpoint；
2. 打开SQLite并读取指定policy完整历史；
3. 重新计算record digest与snapshot SHA-256，严格解析canonical snapshot；
4. 由既有验证器复核每条记录签名、Authority pin、revision连续性、previous digest、精确读回字节和first/head checkpoint；
5. 只有结果为ACCEPT / VERIFIED才允许调用方继续；否则隔离，禁止自动补造缺失revision或回写“修复”数据。

## 4. 并发与幂等语义

BEGIN IMMEDIATE保证每次追加的head读取、链路检查和INSERT属于同一写事务。相同记录并发到达时，一个调用插入，其余调用在取得写锁后读取已存在行并以精确相等判断幂等成功。不同revision并发到达时，较高revision若先于前序revision提交会被判为revision gap；调用方应在前序记录成功提交后重试，不进行隐式排队或重排。

事务提交成功后，后续新进程通过同一文件重新加载记录。WAL和FULL同步配置提升SQLite本地提交的持久性设置，但不证明具体文件系统、控制器写缓存、虚拟化层或硬件在所有断电场景下都满足耐久承诺；本任务不声明断电认证。

## 5. 完整性与安全限制

- 追加前验证签名记录结构、Authority ID/revision/snapshot digest、签名算法、证书时间覆盖、签名以及snapshot policy ID/revision。
- 读取时重算snapshot SHA-256和record digest，检查canonical snapshot字节、身份与内部digest。
- SQL触发器只阻止常规DML更新/删除，不抵御有文件系统权限的攻击者替换数据库、删除触发器、修改schema、回滚备份或篡改WAL。
- SQLite里的snapshot BLOB和外部read-back映射来自同一持久化行，不能当成独立故障域；其价值是重启后的字节读取和结构/摘要再校验。
- 独立checkpoint只由调用方提供，适用于检测旧数据库备份相对当前checkpoint的head回退；若checkpoint本身从同一回滚域读取，不具备协同回滚检测能力。
- 不接WORM、透明日志、外部Witness、HSM/KMS、云对象存储、真实TSA/PKI或Provider；不持有私钥，不提供生产隔离账本。

## 6. 本地合成测试

测试文件：tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history_sqlite.py

专项测试覆盖：
1. 进程重启/重新打开数据库后恢复记录并通过外部checkpoint验证；
2. 精确重复追加幂等与同revision异内容拒绝；
3. 首条previous digest、revision跳号/回退、previous digest断裂和记录时间倒退；
4. Authority签名错误、snapshot policy身份不匹配；
5. 多policy隔离、并发同记录追加；
6. SQL UPDATE/DELETE触发器、存储行篡改检测；
7. 旧备份相对于域外head checkpoint的回滚检测；
8. checkpoint/Authority pin不落库，以及:memory:不支持边界。

ASSET-000113将每个故障场景逐项登记。实现和测试在仓库CI通过前仍为IN_PROGRESS；只有Knowledge Quality CI通过后，才可将相应矩阵场景标记为LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

## 7. 后续生产化工作

1. 评估并部署与业务SQLite隔离的WORM或透明日志，外部保存每次record与最新checkpoint；
2. 由批准的HSM/KMS托管Authority私钥，制定签发、轮换、撤销和双人审批流程；
3. 对checkpoint建立独立控制域、单调generation与跨故障域恢复流程；
4. 为生产业务增加持久化QUARANTINE、人工复核、解封审批和审计事件；
5. 执行真实PKI/TSA/Provider、备份回滚、文件损坏、断电和灾难恢复验收。

**结论：** 本切片只建立本地SQLite追加存储和外部checkpoint核验接入点。任何测试通过都只代表本地合成场景，不代表WORM、外部防回滚、可靠断电恢复、真实TSA/PKI或生产能力。


## 8. 最终本地合成验收

**CI：** [Knowledge Quality Run 46404138116](https://github.com/rexyll/cnc-knowledge/actions/runs/46404138116)，对应提交head `94cc475d321ebbc839f0bd6d30f57b8bea6c7835`，两个必需Job completed/success。

- SQLite适配器专项测试：18/18通过；CI日志逐项显示18个测试均为ok。
- 全库：1207 tests / 40 skipped；CH12数值资源：143 tests通过。
- Strict knowledge lint：0 errors；当前仓库统计为217 Markdown、713 internal links、837 chapter source citations。
- CH17离线模拟：30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- ASSET-000113矩阵TAISQL-001～TAISQL-018：全部为`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。

**通过范围：** 仅为本地合成SQLite持久化与恢复模型。上述通过结果不代表真实电源故障下持久性、文件系统/控制器缓存行为、WORM、外部Anchor、独立故障域或生产防回滚。外部checkpoint与Authority pin仍需由调用方从SQLite之外提供；若二者与数据库一起被回滚，本地验证无法识别协同回滚。生产化待办见第7节。
