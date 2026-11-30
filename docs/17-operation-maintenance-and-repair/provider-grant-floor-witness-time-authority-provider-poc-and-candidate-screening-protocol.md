# Time Authority Provider候选筛选与C1/C2技术PoC协议

**任务：** Round111-TAI-03  
**日期：** 2026-11-30  
**状态：** PROPOSED / NOT APPROVED（候选筛选与技术PoC方案；尚无供应商、真实测试或采购结论）  
**关联：** ADR-111-002、ADR-111-003、ADR-111-004、Round111-TAI-01、Round111-TAI-02、R111-11  
**资源：** ASSET-000104、ASSET-000105、ASSET-000106  
**范围：** CH17 / Time Authority / Provider admission

## 1. 目标与当前结论

本文件把ADR-111-004中的供应商尽调与生产验收要求拆成可执行的候选筛选阶段和受控技术PoC。目标不是比较厂商宣传资料，而是证明某个**具体签约服务、具体API版本、具体租户/operation namespace和具体provider epoch**能否满足Time Authority的恢复契约。

**当前没有供应商候选名单，也没有供应商问卷答复或真实POC结果。** 项目尚未批准业务用途、适用法域、数据驻留范围、SLO、吞吐、延迟、RPO/RTO、证据保留期和预算，因此本轮只建立供应商无关的筛选规则、PoC合同语义和测试矩阵；不猜测候选服务地区，不以品牌知名度代替服务级核验。

本轮输出：
- 候选筛选阶段门及淘汰规则；
- C1/C2供应商适配接口的最小语义；
- 42项PoC测试矩阵（ASSET-000106）；
- 证据采集、复核和真实测试的隔离要求。

**完成边界：** 本轮只完成测试方案草案。所有42项仍为`PROPOSED_NOT_APPROVED / NOT_RUN`。没有联系或评估服务商，没有调用真实RFC 3161端点，没有上传数据、签发Token、建立证书/密钥或部署生产资源。

## 2. 供应商候选筛选流程

采用先硬门禁、后比较的流程。任何未知项均不得自动视为通过；加权总分不能抵消法定身份、C1/C2恢复或证据完整性方面的失败。

| 阶段 | 输入 | 必须产出 | 失败处理 |
|---|---|---|---|
| S0 业务/法务需求基线 | 业务用途、证据效力需求、适用法域、数据分类/驻留、预计负载、SLO、保留期、预算 | 经Business、Legal、Security、Operations批准的Service Profile | 未批准前不发正式RFP、不确定qualified目标、不进行供应商排名 |
| S1 候选身份与服务核验 | 候选法人、实际运营主体、具体时间戳服务、服务ID、端点、合同主体 | PA-001～PA-035问卷答复及逐项证据 | 公司/品牌身份无法映射到具体服务时淘汰或暂停 |
| S2 文档和合同预审 | RFC 3161/ETSI profile、API、C1/C2定义、状态机、operation ID、保留和灾备条款 | 已审阅的API/合同差距清单 | 仅有RFC 3161普通端点、没有稳定C1/C2操作恢复能力的候选不得进入strict-profile PoC |
| S3 受控技术PoC | 隔离测试租户、测试policy、约定operation namespace、故障注入窗口 | ASSET-000106执行记录、原始响应、Token DER、摘要、日志及独立复核报告 | 任一STOP级用例失败、证据不完整或测试环境与生产边界混淆，暂停候选 |
| S4 独立合规/安全审查 | 服务级Trusted List（如适用）、PKI/UTC/HSM材料、审计和DR报告 | Legal/Trust、Security、Operations各自结论 | 不允许工程团队代替法务作qualified/法律效力判断 |
| S5 选型建议 | S0批准的需求、S1～S4证据、剩余风险和退出方案 | 带条件/风险的候选比较和建议 | 仅形成建议；采购、签约、生产接入仍需独立授权 |

### 2.1 不可补偿的硬门禁

以下各项必须分别为PASS，不能用成本、品牌、响应速度或其他评分抵消：

1. **服务身份：** 合同主体、服务运营主体、时间戳服务ID、端点、服务policy与责任主体一一对应。
2. **法域目标：** 是否要求EU qualified time stamp等法律资格必须由法务明确；若要求，核验具体服务条目和签发时历史状态，不只核验厂商或证书品牌。
3. **恢复等级：** strict automated profile只允许经真实故障注入验证的C1或C2。C3原始RFC 3161接口不得作为自动恢复能力的替代。
4. **精确请求绑定：** operation ID必须与provider namespace/tenant、provider epoch、原始请求字节摘要、policy/profile revision绑定。
5. **原Token回取：** 结果为ISSUED时必须能取回原始Token DER，并证明重取字节与首次签发字节完全相同。
6. **时间与PKI：** UTC溯源、Accuracy/误差边界、serial唯一性、签名者证书、撤销材料和适用profile均有可审计证据。
7. **安全和独立性：** 查询/提交授权、租户隔离、审计、密钥和管理员职责边界符合批准的安全模型。
8. **运营与退出：** operation账本保留、故障/灾备、事件通知、历史验证材料导出和服务退出安排可执行。

任何硬门禁为FAIL时，不进入strict-profile候选推荐；为UNKNOWN或证据不足时，状态保持BLOCKED，不作乐观推断。

## 3. Provider PoC接口语义

PoC可以使用供应商现有API，但必须能无歧义映射到以下逻辑接口。若供应商使用不同名称，候选需提交字段映射和状态转换表，不得用一份“支持幂等”的营销声明代替。

### 3.1 持久operation身份

客户端必须在发送请求前生成并持久化稳定的`operation_id`。其身份范围至少包含：

- `provider_service_id`：具体服务实例，不是品牌名称；
- `provider_namespace` / `tenant_id`：operation ID的唯一命名空间；
- `provider_epoch`：供应商操作账本/集群代际；
- `operation_id`：客户端预选、不可复用的稳定操作ID；
- `request_digest`：对固定原始请求字节和版本化上下文计算的摘要；
- `profile_id` / `profile_revision`：签发policy、算法和请求/Token profile版本；
- `request_bytes_ref`：TA本地保留的精确请求字节引用。

同一操作不能在恢复时被静默改写为另一policy、nonce、messageImprint、算法、租户、service ID或provider epoch。需要改变其中任一项时，必须创建新的业务请求，并先按未决请求处置策略解决旧操作。

### 3.2 C1：原生上游幂等

最低语义：

- `Submit(operation_id, request_bytes, request_digest)`支持客户端预选的稳定ID；
- 同一namespace/epoch下，同ID、同精确请求字节/摘要必须引用同一个operation和同一个原始Token结果；
- 同ID、不同请求字节/摘要必须返回确定的冲突，绝不覆盖原operation；
- 响应丢失后，使用相同ID及完全相同请求重试，或通过稳定查询接口取回同一个operation；
- 多节点、重启、故障转移和灾备后仍不得重复签发并把不同Token冒充原operation。

PoC必须观察到并保存原始Token DER和operation账本证据。供应商的幂等键若只在单进程内存、单节点、短暂缓存或HTTP网关中生效，不满足C1。

### 3.3 C2：预选ID与耐久查询

最低语义：

- TA先生成、持久化operation ID，再发出任何可能被Provider接受的提交；
- Provider按该ID建立可跨进程重启和服务节点切换查询的耐久操作命名空间；
- 首次响应、poll handle或HTTP连接丢失后，仍可用原operation ID查询；
- 查询至少区分`NOT_ACCEPTED`、`ACCEPTED/PROCESSING`、`ISSUED`、`REJECTED_FINAL`和`UNKNOWN`；
- `ISSUED`必须回取原始Token DER；`NOT_ACCEPTED`必须是同namespace/epoch中的权威结果。

若所谓operation ID只在首次响应中返回，或者只有拿到首次响应后才知道poll handle，则它不是C2。普通HTTP 404、缓存未命中、异步副本暂时不可见、超时、认证失败或不同epoch查询均不能解释成`NOT_ACCEPTED`。

### 3.4 状态语义及TA端恢复规则

| Provider结果 | 含义 | TA允许动作 |
|---|---|---|
| `NOT_ACCEPTED` | 同namespace/epoch权威证明该ID未被接受，且没有签发副作用 | C2可按原ID、原字节提交一次；保留证明及读取一致性证据 |
| `ACCEPTED` / `PROCESSING` | Provider已接收或正在处理 | 只轮询/查询同一operation；不得创建新ID或更换Provider |
| `ISSUED` | operation已签发 | 回取原始Token DER，验证摘要、签名/证书/profile和请求绑定，精确归档后才可标记durable |
| `REJECTED_FINAL` | 明确终态拒绝且无签发Token | 记录拒绝原因；业务上若要重新申请，必须作为新请求并经上层策略批准 |
| `UNKNOWN` / 查询异常 | 无法证明是否接受或签发 | 保持`OUTCOME_UNKNOWN`；停止自动提交，进入人工/供应商事故流程 |

C1允许在严格相同operation ID与请求字节上重放幂等提交；C2优先按ID查询，只有取得经验证的权威`NOT_ACCEPTED`才允许原ID/原字节提交。任一情况都不允许换ID“试一次”。C3在响应结果未知时保持`OUTCOME_UNKNOWN`，禁止自动重发。

### 3.5 NOT_ACCEPTED证明的最低检查

必须同时满足：

1. Provider响应来自约定的权威查询接口，不是一般资源读取或缓存；
2. 查询命名空间、tenant、operation ID和provider epoch与原提交完全一致；
3. 供应商书面说明该读取语义为线性一致/强一致或提供等价、可验证的“不存在”证明；
4. 操作账本、请求入口和灾备切换不会出现“已签发但恢复后丢失操作记录”的窗口；
5. 响应中有可审计的查询时间/版本/epoch/状态来源；签名或认证保护足以防止伪造、跨租户和降级；
6. `NOT_ACCEPTED`不只是“当前节点没查到”。若无法证明，则结果必须为UNKNOWN。

## 4. PoC执行控制与证据包

### 4.1 执行前置

- 已完成S0并批准测试目标、法域profile、数据分类和测试SLO；如S0尚未批准，只能进行纸面问卷，不得签发任何有法律或业务用途的Token。
- 供应商书面批准使用隔离测试租户、测试凭据、测试policy和约定故障注入窗口。
- 生产租户、生产API凭据、真实业务数据、生产Root/Anchor、生产证书私钥和生产归档账户不得用于PoC。
- 由项目指定PoC负责人、供应商技术负责人、独立安全见证人和证据保管人；提交/查询权限分离并记录审批。
- 固定测试程序版本、配置、provider service ID、API版本、tenant、namespace、provider epoch、policy revision及故障注入脚本摘要。
- 事先确定数据脱敏、日志保留和清理方式；原始DER测试样本和关键日志按证据策略保全。

### 4.2 每个用例必须保留的证据

- 测试ID、步骤编号、执行人/见证人、批准的测试窗口、程序/脚本版本及其摘要；
- Provider服务ID、API版本、tenant、operation namespace、provider epoch、policy/profile revision；
- TA在提交前固定的operation ID、原始请求字节、请求摘要、nonce、messageImprint和上下文；
- 请求/响应原始报文或可审计脱敏副本、HTTP/协议状态、Provider operation状态和响应头/版本标识；
- 断网、进程终止、节点切换、响应丢弃或恢复动作的精确注入点和证明；
- 首次及恢复取回的原始Token DER、SHA-256摘要、字节长度和逐字节比较结果；
- 序列号、genTime、Accuracy、policy、signer certificate ID、证书链、CRL/OCSP和验证器结果；
- Provider审计/操作账本摘录、故障工单、服务商书面解释和缺陷编号；
- PASS/FAIL/BLOCKED结论、偏差、风险接受人及复测引用。

客户端本地时间、文件mtime、CI运行时间或普通应用日志时间不得被当作可信UTC证据。需要可信时间证明时，应遵循ADR-111-002和已批准的独立时间证据策略。

### 4.3 证据包组织

建议每个候选独立建包，目录结构固定如下（仅为未来PoC归档约定，当前不创建候选目录或上传任何供应商材料）：

```text
candidate-<service-id>/
  00-approvals/
  01-provider-identity/
  02-api-contract/
  03-test-plan-and-config/
  04-raw-requests/
  05-raw-responses/
  06-token-der/
  07-provider-ledger-and-audit/
  08-pki-time-source/
  09-fault-injection/
  10-results-and-deviations/
  11-independent-review/
  12-exit-and-retention/
```

秘密凭据、私钥、访问令牌和个人数据不得进入Git仓库。仓库只保存经授权、脱敏、可复核的结论和证据索引；具体原始证据保存在经批准的受控证据库中。

## 5. PASS / FAIL / BLOCKED判定

- **PASS：** 用例已按批准配置执行；所有前置、实际结果和证据齐全；独立复核可重复验证关键结果。
- **FAIL：** 已执行且实际行为违反预先定义的预期，例如同ID/异请求被接受、响应丢失后产生第二个Token、原DER无法精确取回、旧epoch状态被错误解释为NOT_ACCEPTED。
- **BLOCKED：** 未获授权、测试环境不可用、证据不足、供应商拒绝故障注入、版本/配置未固定或外部依赖不可验证。BLOCKED不等于PASS，也不应记为供应商缺陷，除非合同/测试约定已把该能力列为必须项且供应商明确拒绝/无法提供。
- **N/A：** 只适用于与候选声明能力不相关的用例。例如C1专有语义测试可对仅声明C2的候选标N/A，但C2的稳定查询仍需覆盖。不得把C1/C2的必需场景统一标N/A以绕过硬门禁。

**候选strict-profile准入：** POC-005～POC-026中适用于其能力等级的所有恢复、命名空间、代际、灾备和精确回取场景必须通过；POC-027～POC-042的请求绑定、时间、PKI、安全、运营和退出门禁也必须满足批准的profile。任一STOP级场景FAIL即拒绝strict-profile准入；任一STOP级场景BLOCKED则候选保持未决。

## 6. PoC矩阵内容概览

ASSET-000106的POC-001～POC-042覆盖：
- 需求基线、服务身份和隔离测试环境；
- 客户端预选operation ID、相同请求幂等、并发、请求冲突和响应丢失；
- 原ID查询、权威NOT_ACCEPTED、缓存/最终一致性陷阱、异常状态；
- 节点/区域故障转移、provider epoch fencing、split-brain和账本灾备回滚；
- operation retention、原始DER回取和精确字节验证；
- request digest/profile绑定、租户/授权隔离；
- TSA serial、nonce、messageImprint、genTime/Accuracy；
- signer证书、撤销材料、审计、限流和灾备；
- 服务退出和历史证据移交。

42条目前全部为`PROPOSED_NOT_APPROVED / NOT_RUN`，没有供应商、运行日期或测试结果。该矩阵只定义预期行为，不能作为真实Provider能力的支持证据。

## 7. 选型比较和最终建议格式

只有候选完成S0～S4后才形成比较表。每个候选至少比较：

- 服务身份和业务法域适配；
- C1/C2级别及每项故障注入证据；
- operation namespace、epoch和恢复/保留契约；
- UTC/Accuracy、serial、签名者证书及长期验证材料；
- 安全、管理职责分离、灾备、数据驻留和审计；
- 可用性/延迟/容量与合同SLA；
- 数据导出、历史Token验证、供应商退出与迁移成本；
- 未决问题、风险责任人、补救期限及是否影响strict profile。

不预设供应商排名或总分权重。待S0业务需求批准后，再由Business、Legal、Security、Architecture和Operations共同确定权重、否决项与风险接受权限。

## 8. 现有材料复用关系

| 既有材料 | 本轮用途 |
|---|---|
| ADR-111-003 / ASSET-000102 | TA API、持久请求ID、C1/C2/C3、OUTCOME_UNKNOWN及恢复边界 |
| TAI-01 / ASSET-000103 | 本地fake状态机和本地幂等模型；只用于理解TA侧预期，不作为远端Provider证明 |
| ADR-111-004 | 六信任域、Provider准入、证据归档、PKI/UTC/HA/DR治理 |
| PA-001～PA-035 / ASSET-000104 | 候选身份、能力声明、合同和证据收集 |
| ARCH-001～ARCH-040 / ASSET-000105 | 生产架构和Go-live门禁；本轮不改变其批准状态 |
| SRC-000425 / SRC-000426 | RFC 3161与RFC 5816协议依据；协议符合不代表C1/C2或合格服务 |

## 9. 未解决输入与下一步

进入真实供应商筛选前，仍需批准或明确：
1. 业务证据的用途、法律效力要求与业务法域；
2. 是否需要EU qualified time stamp或其他特定监管profile；
3. 数据驻留/跨境限制与数据分类；
4. 吞吐、延迟、可用性、RPO/RTO、证据保留期；
5. 候选供应商与允许进行故障注入的测试窗口；
6. 采购预算、合同约束、责任主体及退出政策。

在上述输入尚未确定时，后续可继续细化本地接口适配器的契约测试规范和证据采集工具，但不得宣称已完成候选供应商筛选或真实POC。R111-11继续BLOCKING；ADR-111-002/003/004继续PROPOSED / NOT APPROVED。
