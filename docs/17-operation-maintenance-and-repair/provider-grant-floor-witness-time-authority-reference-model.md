# Time Authority本地耐久状态机与Provider能力参考模型

**任务：** Round111-TAI-01  
**关联设计：** ADR-111-002、ADR-111-003  
**资源：** ASSET-000103  
**状态：** 本地参考实现与合成测试；不是生产实现、不是TSA适配器、不是RFC 3161验证器。  
**日期：** 2026-11-29

## 1. 目的和边界

本参考模型用于把ADR-111-003的Time Authority接口和C1/C2/C3 Provider能力分级转化成可以在本地重复执行的状态机测试。它刻意分离两个状态域：

1. Time Authority本地SQLite请求账本：负责请求身份、不可变原始请求字节、authority generation、状态转移和追加式事件链。
2. 合成Provider：用于模拟不同远端能力的行为。C1/C2使用独立的本机SQLite文件模拟耐久操作表；C3不提供可查询的耐久操作记录。Provider capability和provider epoch写入不可变request context与request digest，pending请求不能无声切换能力等级、epoch或profile revision。

本地数据库、文件目录和合成Provider并不构成独立管理域、跨主机故障域、WORM、远端TSA或防回滚根。它们只验证代码是否遵守已经定义的接口契约。所有Token均为JSON格式合成字节，带有明确的非RFC3161标识，不是DER/CMS、不包含数字签名、不证明UTC时间，也不能用于任何真实时间证明。

## 2. 实现组成

### 2.1 TimeRequestContext与canonical request digest

每个请求绑定：

- Time Authority ID、epoch和cluster ID；
- time_request_id与INTENT/POST_COMMIT阶段；
- Root service ID/epoch/cluster ID及root_request_id；
- TA policy revision；
- Provider profile ID/revision、provider epoch和provider capability；
- nonce、message-imprint算法OID、imprint摘要和TSA policy OID。

原始TimeStampReq字节由调用方提供，按bytes原样存入SQLite。request digest以固定domain separator、RFC 8785 canonical context和原始请求字节SHA-256共同计算。相同request ID只允许完全相同的规范化上下文和原始字节；不同nonce、policy、phase、provider profile、provider epoch、provider capability或请求字节会触发IDEMPOTENCY_KEY_REUSE。

### 2.2 SQLiteTimeAuthorityJournal

SQLite账本包含：

- 固定的format、authority ID、epoch和cluster元数据；
- 请求表：canonical context、原始request bytes、request digest、状态、Token digest和归档引用；
- 事件表：每个request独立的连续sequence、event type、state、canonical details、前驱digest和事件digest。

请求意图字段受SQLite trigger保护，不允许更新或删除；事件表只允许追加。每次读请求、状态转移和恢复前会重新核验请求摘要、事件顺序、前驱链接、事件digest、事件链head state，以及TOKEN_DURABLE行中的token digest/archive ref/provider operation ref与事件链head details的一致性。此模型能检测普通数据库内的篡改/删行，但同机攻击者若同时替换整个数据库及其所有副本，仍可能重建一份自洽快照；因此不能当作独立anti-rollback authority。

### 2.3 FileTimeEvidenceArchive

Token合成字节按SHA-256内容寻址保存为只写式本地文件对象。写入采用临时文件、fsync和硬链接创建，不覆盖已经存在的对象；对象创建后立即读回并比较原始字节。读取时重新计算digest。

该目录不提供对象锁定、独立账户、远端复制、不可变保留策略或WORM能力。它用于验证精确字节与恢复逻辑，不是生产证据归档。

### 2.4 合成Provider能力

| 能力 | 本地模拟行为 | 本地恢复语义 | 不代表什么 |
|---|---|---|---|
| C1_NATIVE_IDEMPOTENCY | 用authority generation与time_request_id派生稳定operation key；同key/同digest返回同一Token字节，不同digest冲突 | 响应丢失后可按同key查询并返回原Token | 不证明任何真实供应商履行原生幂等承诺 |
| C2_DURABLE_LOOKUP | 在Provider本机SQLite写入预先确定的operation ID；重复提交要求按ID查询原operation | 初次response/poll handle丢失后按客户端稳定ID查回同一记录 | 不证明供应商的查询一致性、数据库独立性或真实故障转移语义 |
| C3_RAW_RFC3161 | 仅模拟一次request/response调用，不保存可查询的远端operation ledger | response丢失或SUBMISSION_UNKNOWN后保持未知，禁止自动重发 | 不生成RFC3161响应，也不声称真实TSA必然行为 |

C1/C2的NOT_ACCEPTED结果只对这个本地SQLite fake是强一致的。生产使用必须另行证明同代、权威查询和灾备恢复；不能把本地fake测过等同于供应商通过。

## 3. 状态机

| 当前状态 | 事件 | 新状态 | 处理要求 |
|---|---|---|---|
| 不存在 | ReserveTimeRequest | RESERVED | 同一事务持久化不可变context和原始request bytes |
| RESERVED | BeginSubmission成功 | SUBMISSION_UNKNOWN | 发送任何Provider请求前，先持久化提交窗口已经打开 |
| SUBMISSION_UNKNOWN | C1/C2 lookup得到ISSUED | SUBMISSION_UNKNOWN | 验证合成Token绑定，再写归档并精确读回 |
| SUBMISSION_UNKNOWN | Token归档读回成功 | TOKEN_DURABLE | 账本登记Token digest与归档引用 |
| SUBMISSION_UNKNOWN | C1/C2权威NOT_ACCEPTED | SUBMISSION_UNKNOWN | 只允许同ID、同context、同原始请求字节精确提交 |
| SUBMISSION_UNKNOWN | C3或Provider查询不可用 | SUBMISSION_UNKNOWN | OUTCOME_UNKNOWN；不猜测远端未接受，不自动重发 |
| RESERVED/SUBMISSION_UNKNOWN | 合成Token绑定校验失败 | QUARANTINED | 保留证据，禁止Root/Anchor前进 |

本参考模型未实现终态业务拒绝、TSA密码学验签或生产级审计导出。状态值的范围仅用于本地契约验证。

## 4. 请求处理和恢复顺序

首次提交：

1. 使用固定身份和原始request bytes调用reserve。
2. SQLite以BEGIN IMMEDIATE保护request ID唯一性；同ID同digest返回原记录，同ID不同digest拒绝。
3. begin_submission把状态原子地从RESERVED改为SUBMISSION_UNKNOWN。
4. 只有取得这次状态转换权的worker才执行首次Provider提交。
5. Provider返回Token后先核对合成字段绑定，再把原始Token bytes写入内容寻址归档并精确读回。
6. 最后将账本转换为TOKEN_DURABLE。

崩溃恢复：

- 若仍为RESERVED，可以按流程启动首次提交。
- 若已经是SUBMISSION_UNKNOWN，C1/C2必须先查询原稳定operation ID。只有合成Provider明确返回NOT_ACCEPTED时，才可以用同一request ID和相同原始bytes重发。
- C1/C2报告ISSUED时取回原始Token bytes，不生成新Token。
- C3无查询接口；即使该worker实际上在发送前就崩溃，也无法从本地状态证明远端一定未接受，因此保留OUTCOME_UNKNOWN。
- 若Token已签发但本地归档失败，C1/C2可重新查询相同operation并恢复原字节；C3则仍为未知，不得自动发出第二次请求。
- 重复调用advance遇到TOKEN_DURABLE只返回原证据，不再次向Provider提交。

## 5. 专项测试

专项测试文件：\`tests/test_spare_parts_provider_grant_floor_witness_time_authority_reference.py\`。包含32个测试方法，覆盖：

- request ID相同/不同payload、nonce和policy的幂等冲突；
- C1响应丢失、重启恢复、提交窗口崩溃后精确重试；
- C2稳定ID查询、丢失初次响应和重启恢复；
- C3响应丢失、提交前崩溃和归档失败，验证不自动重发；
- C1/C2两worker并发收敛与单次合成签发；
- provider profile revision和Time Authority epoch固定绑定；
- 错误nonce进入QUARANTINED；
- 原始Token字节归档、读取、摘要校验和归档篡改检测；
- 请求journal事件链篡改、删行和多事件恢复检查。

运行方式：

\`python -m unittest tests.test_spare_parts_provider_grant_floor_witness_time_authority_reference\`

仓库Knowledge Quality workflow还会执行全库单元测试、CH12数值资源测试、CH17其他离线合成检查和strict knowledge lint。

## 6. 生产边界

以下能力均未在本参考模型中实现或验证：

- 真实RFC 3161 DER/CMS编码、TSA签名生成或签名验证；
- X.509链、timestamping EKU、ESSCertIDv2、CRL/OCSP和长期验证；
- 可信UTC源、genTime accuracy、时间溯源、holdover或闰秒；
- 供应商C1原生幂等或C2远端稳定查询能力；
- 跨主机/跨区域复制、独立管理域、外部epoch authority、WORM、HSM/KMS；
- 真实Root/Continuity Anchor连接、生产控制面、SLO或告警。

ASSET-000103故障/测试矩阵只记录本地合成测试用例。通过本地unittest和GitHub Actions只能证明该参考模型在给定fixture下符合代码契约，不能解除ADR-111-002/003审批要求或R111-11生产阻塞。


## 7. 本地合成测试验收记录（2026-11-29）

- **实现提交：** `cdec7fd506df57de0bbc76f9d4a992c174771ecc`。
- **CI：** [Knowledge Quality run 46280507605](https://github.com/rexyll/cnc-knowledge/actions/runs/46280507605) completed/success，两个必需Job均success。
- **测试结果：** 全库1008项测试运行、40项环境skip；本模型32项专项测试全部通过；CH12数值资源143项通过；strict knowledge lint 0 errors（检查输出仍有5项既有非阻断warning）；CH17离线30项模拟、0失败、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **矩阵状态：** ASSET-000103的32项均为 `LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。这只表示本地合成实现达到代码测试预期。
- **限制：** 不含真实RFC 3161 DER/CMS、签名与X.509验证；没有真实TSA、供应商C1/C2 SLA/幂等能力、可信UTC、准确度、远端NotFound一致性、跨主机或独立防回滚域验证；没有生产Root/Anchor接入。ADR-111-002/003继续PROPOSED / NOT APPROVED，R111-11继续BLOCKING。
