# Time Authority生产部署架构、Provider准入与信任域治理（ADR-111-004）

**状态：** PROPOSED / NOT APPROVED（生产架构与供应商准入设计，不构成采购、法律合规或部署批准）  
**日期：** 2026-11-29  
**任务：** Round111-TAI-02  
**关联：** ADR-111-002、ADR-111-003、Round111-TAI-01、R111-03 / R111-09 / R111-10 / R111-11  
**资源：** ASSET-000104、ASSET-000105

## 1. 决策摘要与范围

本ADR将Time Authority（TA）和上游时间戳服务的生产架构拆分为可独立审查的信任域、Provider准入能力、证据归档、密钥/证书治理、时间源治理、可用性/灾备以及生产验收门禁。

本轮只定义provider-neutral设计和尽调要求，不选定具体TSA/QTSP、云厂商、HSM、UTC源、密码套件或服务等级。项目尚未给出业务法域、时间戳的法律/合同用途、数据驻留要求、峰值QPS、可接受延迟、RPO/RTO、证据保留期和预算；这些参数必须由业务、法务、安全、运维共同批准，不能由工程实现猜测。

**核心结论：**

1. RFC 3161兼容只证明协议消息格式，不自动证明供应商的持久幂等、可恢复查询、可信UTC、法定合格服务身份或生产可用性。
2. 严格自动恢复配置文件必须具备C1原生上游幂等或C2按客户端预选稳定ID的耐久查询，并通过真实供应商故障注入；普通RFC 3161 C3不能在提交结果未知时自动重发。
3. Root、TA编排层、TSA/TSU签发域、证据归档和独立epoch/high-water见证必须建立独立管理身份和可审计的权限边界。
4. HSM、FIPS验证、TSA证书、TSA运营合规、时间源溯源、Token验证和可信列表状态是不同证据对象；任一项都不能代替其他项。
5. EU qualified electronic time stamp只是一个可选法域配置文件。若业务确实需要eIDAS合格时间戳，必须核验具体时间戳服务在相关国家Trusted List中的服务类型、资格状态和历史状态，不能只看服务商品牌、普通证书或RFC 3161端点。

## 2. 必须区分的四类资格/能力

| 类别 | 证明什么 | 不能证明什么 | 核验依据 |
|---|---|---|---|
| RFC 3161协议符合性 | TimeStampReq/Resp、messageImprint、nonce、policy、genTime、serial、Accuracy和签名等协议字段行为 | C1/C2远端幂等、法定合格状态、HSM认证、供应商SLA | RFC 3161及适用profile |
| TSP/TSA运营治理 | TSA身份、政策、运营控制、人员、审计、连续性、密钥和时间源管理 | 某一国家/法域下的qualified状态，或某个接口支持稳定operation ID | ETSI EN 319 421、EN 319 401及适用监管规则 |
| Token/客户端profile | 请求、Token、签名者证书标识、nonce、算法和Accuracy字段的互操作语义 | 供应商是否真的能在响应丢失后取回原Token | ETSI EN 319 422、RFC 3161、RFC 5816 |
| 法定/监管资格 | 某一具体信任服务在指定法域获得的状态及其适用服务范围 | 超出该法域/服务范围的法律效力，或项目自己的灾备/幂等需求 | 适用法律、正式Trusted List及监管机构记录 |

### 2.1 EU qualified time stamp作为可选法域profile

若项目法务确认需要EU/eIDAS合格时间戳，应采用明确的EU-qualified profile，而不是在通用profile中默认假定所有TSA都合格：

- eIDAS Article 41赋予qualified electronic time stamp关于时间准确性和所绑定数据完整性的法定推定效果；Article 42规定数据绑定、UTC关联的准确时间源以及合格TSP的签名/电子印章或等效方式等要求。〔SRC-000417，Articles 41-42〕
- Commission Implementing Regulation (EU) 2025/1929列出qualified time stamp服务的参考标准，并对ETSI EN 319 421 V1.3.1及EN 319 422 V1.1.1作出适用调整。该法规是法域合规要求，不等于项目的C1/C2远端幂等合同。〔SRC-000416，Annex〕
- ETSI EN 319 421 V1.3.1涉及提供时间戳的TSP政策和安全要求；EN 319 422 V1.1.1定义RFC 3161时间戳协议及Token profile。〔SRC-000418〕〔SRC-000419〕
- EU委员会说明qualified time stamp由QTSP以具体服务方式提供，并需列入成员国Trusted List；Trusted List Browser仅供浏览，不能替代对成员国正式发布的签名/封印Trusted List及服务历史状态的验证。〔SRC-000421〕〔SRC-000428〕

因此，EU profile准入至少保存：国家Trusted List原始文件及签名/封印验证结果、对应服务条目的服务类型和资格状态、服务状态历史、服务适用政策、证据签发时间所对应的历史状态、验证时采用的Trusted List/LOTL版本和下载/验证记录。不得仅凭网页搜索结果、浏览器显示名称或厂商网站自我声明判定合格。

### 2.2 ETSI标准版本过渡

截至2026-11-29，EU Implementing Regulation (EU) 2025/1929所列参考版本为EN 319 421 V1.3.1和EN 319 422 V1.1.1。ETSI Work Programme显示EN 319 421 V1.3.10于2026-11-26登记final draft，EN 319 422 V1.1.6于2026-11-27登记final draft；两项均仍在Drafting Stage，尚不能当作已正式发布/已被法规引用的最终版本。〔SRC-000427〕

实施必须在每次基线批准时重新核对正式发布版本、法规引用版本、过渡期和适用性。草案只用于影响分析和升级准备，不得直接替代已发布规范或在未批准情况下改写历史Token的验证策略。

## 3. 目标部署拓扑与独立信任域

建议的逻辑拓扑如下。它是职责划分，不限定部署在某一云厂商或机房。

| 信任域 | 核心职责 | 持有的权威数据/密钥 | 禁止的权限耦合 |
|---|---|---|---|
| D1 Root & Continuity | 接收带intent证据的Root提交、CommitCAS、提交位置和连续性证明 | Root提交日志、Root generation、Continuity Anchor链 | 不持有TSA签名私钥；不能自行修改TSA policy或Trusted List |
| D2 TA Orchestration | 生成/预留time_request_id、固定请求与profile、C1/C2恢复、校验响应、发出时间证据bundle | TA durable ledger、原始TSQ/TSR、请求摘要、provider profile和验证策略版本 | 不能导出或使用TSA签名私钥；不能单方面批准历史请求切换供应商/epoch |
| D3 TSA/TSU Issuance | 产生RFC 3161 Token，保护签名密钥，提供可信时间源和签发审计 | TSA签名密钥、serial分配状态、签发操作账本、时间源监测 | 应与Root管理员、TA应用管理员和证据归档管理员分离 |
| D4 Evidence Archive | 保留原始Token、请求、证书链、撤销数据、policy、验证记录和签发回执 | 内容寻址证据对象、不可变版本/保留锁、读回审计 | 归档管理员不能修改Root或TSA签发账本；应用身份不得删除已锚定对象 |
| D5 Independent Epoch Witness | 对TA/Provider代际、备份恢复和高水位提供域外回滚检测 | 独立epoch、高水位、已批准generation transition和审计摘要 | 不与TA主数据库同一管理员/同一备份账户/同一可回滚故障域 |
| D6 Security & Audit | 审核权限、密钥仪式、日志、事件响应、证书/可信列表状态 | 安全审计副本、审批记录、事件与验证证据 | 审计者只读；不能成为业务提交的隐式操作账户 |

**最低独立性原则：** 不能让同一管理员身份同时控制TA ledger、TSA签名密钥、证据归档删除策略和域外epoch witness。云账户、KMS/HSM管理员、数据库管理员、对象存储管理员、Root服务管理员应分别建角色并启用双人控制/审批。具体人员组织和职责矩阵仍需企业批准。

### 3.1 外部托管TSA/QTSP模式

适合希望由专业服务商承担TSU、可信时间源和签发私钥运营的部署模式：

- D3由服务商运营；客户侧D2必须有自己的durable request journal和证据归档。
- 合同和API必须明确服务身份、policy OID、签发Token字段、可信UTC溯源/准确度说明、serial唯一性和灾备承诺。
- 只有服务商支持经验证的C1/C2稳定恢复接口，才可进入strict automated profile。普通RFC 3161 endpoint不自动满足此条件。
- 如果选择EU-qualified服务，除了协议/技术准入，还需按具体service entry核验Trusted List资格与历史状态。
- 服务商不允许客户导出签名密钥是正常的职责分离；客户需要的是可验证的签发证据、操作查询和长期验证材料，不是TSA私钥副本。

### 3.2 自建TSA/TSU模式

自建模式将D3运营责任转移给项目/企业。除实现RFC 3161端点外，必须自行运营可信UTC来源、精度监测、serial唯一性持久化、TSU密钥仪式、HSM、证书、吊销、人员双控、审计、备份、灾备、物理/逻辑安全和长期验证服务。

**自建不等于qualified。** 若要求EU合格时间戳，还需满足适用法规、标准、合格评估和Trusted List列名；不能以自建HSM、FIPS证书或RFC 3161签发成功代替监管评估。

### 3.3 云KMS/HSM或通用签名服务边界

通用KMS/HSM签名接口只解决密钥保护/密码运算的一部分。它不会自动提供TSA policy、UTC可信时间源、TSTInfo、RFC 3161 Token、TSU运营控制、serial账本、证书撤销证据或合格信任服务状态。若选择此模式，仍需另建完整D3 TSA服务并独立验证。

## 4. Provider准入能力与强制合同条款

### 4.1 C1/C2/C3准入等级

| 等级 | 上游接口要求 | 严格profile准入 | 核心测试 |
|---|---|---|---|
| C1 NATIVE_IDEMPOTENCY | 客户端预先指定稳定幂等键；相同key/相同request digest返回同一operation和原始Token；相同key/不同digest明确冲突；可按key权威查询 | 候选可准入 | 上游签发后丢响应、并发相同key、故障转移、重启后精确恢复原Token DER |
| C2 DURABLE_LOOKUP | 客户端预先选择operation ID；提交之前/之后均可按该ID查询原operation；状态可区分未接受、处理中、已签发、终态拒绝；能返回原Token字节 | 候选可准入 | 丢失首次响应/句柄后仍可按原ID查询；NotAccepted在同代强一致；provider failover后恢复原记录 |
| C3 RAW_RFC3161 | 仅普通TimeStampReq/TimeStampResp，或仅在首个响应中提供不可重新查询的一次性poll reference | 不满足strict automated recovery profile | 远端可能已签发但响应丢失时，TA必须保持OUTCOME_UNKNOWN且禁止自动重新POST |

C1/C2只是协议和合同能力，不能只凭产品手册宣称。供应商必须书面承诺并通过独立故障注入：原operation ID、原canonical request digest和provider generation保持绑定；响应丢失、服务进程重启、节点切换和灾备恢复后仍能取回同一原始Token DER字节。

### 4.2 NOT_ACCEPTED不是普通404

允许同ID同字节重试的前置证据必须是供应商同一operation namespace、同一provider epoch、强一致/线性一致的权威查询结果，并证明原请求从未接受/签发。以下情况一律不是NOT_ACCEPTED：

- 普通HTTP 404、缓存未命中、异步读副本暂未看到操作；
- 不同provider cluster/epoch上的查询；
- 服务商灾备恢复到旧账本后的NotFound；
- 查询超时、权限失败、节点不可用或返回格式无法验证；
- 供应商无法提供远端状态连续性/操作账本保留证明。

### 4.3 必须写入供应商合同的条款

1. 稳定operation ID的命名空间、唯一范围、保留期限和同ID不同payload冲突语义。
2. exact-request digest算法/规范化版本、nonce、policy、imprint、provider profile revision和generation的绑定规则。
3. GetOperation读一致性、NOT_ACCEPTED证明格式、操作状态机、错误码和维护窗口。
4. 原始Token DER保留/回取、内容完整性、下载认证、服务结束后的证据移交方式。
5. Token准确度字段/外部误差边界、UTC来源与holdover披露、校准/监测报告、超限通知。
6. TSA signer证书、EKU、证书链、撤销事件、历史CRL/OCSP、算法切换和签名密钥泄漏通知。
7. 服务可用性、延迟、限流/配额、计划维护、紧急停服、事件通知、故障调查和客户审计权。
8. provider ledger、serial分配器、TSU/HSM、密钥备份和灾备恢复的独立性/持久性证据。
9. 服务商更名、收购、证书/密钥/政策/接口版本变化和终止服务时的通知、迁移及历史验证支持。
10. 数据驻留、访问控制、隐私/保密、日志最小化、保留期限、删除/保留锁和分包商清单。

## 5. 密钥、证书与密码模块治理

### 5.1 TSA签名密钥

- 私钥应由TSA运营方的TSU专用密钥体系保护；优先在适用的HSM/受保护密码边界内生成并使用，不以普通应用文件或TA数据库保存私钥。
- 密钥生成、启用、备份、迁移、轮换、吊销、销毁和紧急替换应有版本化策略、仪式记录、双人控制和审计证据。
- 不允许通过TA客户端、Root服务或普通运维账号读取私钥明文。
- 密钥泄漏与正常到期/轮换是不同事件：疑似泄漏需安全事件流程、受影响Token范围分析、吊销状态与历史验证策略评估。
- 旧证书、链、吊销数据、算法策略和验证器版本必须长期留存，支持在签发者证书已过期后验证历史Token签发时状态。

密钥治理可参考NIST SP 800-57 Part 1 Rev.5，但具体算法/密钥长度仍由适用法域、行业规则、风险等级和版本化密码策略批准。〔SRC-000422〕

### 5.2 HSM/FIPS证据

采购文件不能只写“FIPS certified HSM”。至少要核验：

- 具体密码模块名称、厂商、硬件/固件版本、运行环境和部署配置是否完全落在证书Security Policy定义的验证边界内；
- FIPS 140-3证书编号、验证等级、算法证书、证书状态、撤销/历史状态及适用版本；
- 若机构策略要求“active validation”，必须从CMVP Validated Modules正式列表核对active status；Modules In Process里的Pending Review、Review或Comment Resolution仅表示验证流程状态，不等于已验证模块；
- 若使用FIPS 140-2旧模块，需按当前CMVP状态和组织政策重新判断；NIST FAQ说明2026-09-22起active list仅保留FIPS 140-3验证。〔SRC-000423〕〔SRC-000424〕

FIPS认证只覆盖证书界定的密码模块和运行条件。它不证明TSA的UTC准确度、RFC 3161正确性、C1/C2幂等、运营政策、独立灾备或eIDAS qualified状态。

### 5.3 Token和签名者验证

TA至少应验证：

- 原始DER/CMS结构、PKIStatusInfo、messageImprint算法OID与digest、requested policy、nonce、genTime、serial、Accuracy；
- TSA signer证书标识（按适用profile支持ESSCertID/ESSCertIDv2）、签名值、证书链、有效期语义、critical timestamping EKU、密钥用途；
- 签发时/验证时适用的CRL/OCSP及历史信任材料；
- TSA服务身份、provider epoch、profile/policy revision与请求账本匹配；
- 原Token DER字节与provider取回字节及归档读回字节完全一致。

RFC 5816更新RFC 3161的ESSCertIDv2证书标识机制；它并不替代证书链、撤销状态或历史验证证据。〔SRC-000426〕

## 6. 可信时间源、Accuracy与Serial

### 6.1 UTC和不确定度

若业务采用EU qualified profile，需按eIDAS Article 42和Implementing Regulation (EU) 2025/1929适用要求，建立UTC关联、准确度和数据绑定证据。〔SRC-000416〕〔SRC-000417〕

所有profile都必须记录：

- UTC来源、来源责任主体、溯源/校准依据、数据更新周期和监测结果；
- 正常运行与holdover状态的最大误差界限、告警条件、时间源丢失/偏离时的停止签发行为；
- Token中的Accuracy字段是否存在；若不存在，引用经批准、版本化TSA policy提供的最大误差范围；
- 每次签发时所适用的时间源/Accuracy policy revision和验证证据引用。

不允许用“时间服务器已同步”或NTP连接成功代替有界时间不确定度证明。NTS/NTP安全传输可以保护时间同步会话，但不能单独构成某个Root Commit的签名时间证明。

### 6.2 Serial语义

RFC 3161要求同一TSA为每个Token分配唯一serial，并要求服务中断/崩溃后仍保持唯一；RFC并未要求serial数值严格递增。〔SRC-000425〕

因此：
- Provider必须证明跨崩溃、并发签发、节点切换和灾备恢复的serial唯一性；
- 若企业另要求数值单调/high-water，必须在供应商policy/ledger和独立恢复控制中单独定义，不能宣称这是RFC自动保证；
- 重复serial、签发账本丢失、split-brain或serial分配状态回滚必须触发隔离和安全审查。

## 7. TA、Root与Evidence Archive部署要求

### 7.1 TA Orchestration HA

- D2 TA API节点可以多实例部署，但同一time_request_id的Reserve/BeginSubmission/状态事件必须由线性一致或经证明等价的事务/唯一约束串行化。
- Durable ledger应包含不可变原始请求、canonical digest、authority ID/epoch、Root generation、provider ID/epoch/capability/profile revision、policy revision、状态事件链和最终Token归档引用。
- 备份恢复前必须由D5独立epoch witness验证generation/high-water；旧快照不能自行重置generation或让未决请求重新进入RESERVED。
- 同一未决请求必须固定到原provider/profile/epoch。Provider切换只能为新请求采用新的profile；历史未知请求应在旧generation中查询，或保持隔离，不得自动改投另一TSA。

### 7.2 Evidence Archive

每一份已锚定时间证据至少保存：

- 原始TimeStampReq DER、TimeStampResp DER和原始TimeStampToken DER；
- TSQ/token digest、nonce、imprint algorithm OID/imprint、policy OID、serial、genTime、Accuracy原值/来源；
- provider service ID、provider epoch、profile revision、稳定operation ref（仅C1/C2且由Provider实际返回/确认时）；
- signer certificate、证书链、CRL/OCSP、历史TSA policy、时间源/准确度说明、Trusted List快照（若适用）；
- verifier版本、验证策略revision、逐项校验结果和时间证据；
- archive object ID、immutable version、retain-until/保留锁、精确读回摘要和审计引用。

归档需要独立的不可变保留策略/权限域和经验证读回。文件目录、对象存储版本控制或“管理员承诺不删除”本身不等于WORM。归档副本不能与TA数据库共用唯一管理凭据或同一可回滚备份域。

### 7.3 网络与身份

- TA到Provider使用经批准的服务身份和双向TLS；证书身份绑定服务端点/provider profile，不接受临时跳转到未批准域名。
- Provider API认证、租户隔离、操作查询权限、签发权限和管理权限分离。
- Root客户端只向TA提交绑定后的Root摘要和必要请求上下文，不获得TSA管理接口或HSM操作权限。
- D2/D3/D4/D5的运维API隔离于业务提交API；健康检查、日志、指标不得泄露Token私钥材料或敏感payload。
- mTLS只证明通道/对端身份的一部分；仍需业务级授权、operation scope和审计。

## 8. 可用性、灾备和运营控制

生产设计不得先填入未经批准的数字SLO。业务影响分析须为以下项目分别批准目标值、测量口径和责任人：

- TA API可用性、预约/查询延迟、签发延迟、最大并发/配额、失败率；
- C1/C2 operation ledger和token retrieval的可用性、持久性和保留期限；
- Root/Anchor与TA/Provider故障时的允许状态、业务阻断策略和人工升级时间；
- 证据Archive RPO/RTO、不可变保留期、跨区域复制和历史验证可用性；
- UTC来源最大不确定度、holdover最长允许窗口、失去溯源后的停止签发阈值；
- HSM/证书/Trusted List/密码策略轮换窗口与紧急撤销处理时限。

灾备与故障演练至少覆盖：单节点、整AZ、跨区域链路分区、Provider operation ledger恢复、HSM不可用、时间源偏离、签名证书撤销、Archive对象损坏、TA ledger旧快照恢复、D5 witness不可用、Root与Anchor恢复点不一致、Provider换代及Token查询服务退出。

任何有歧义的提交结果都必须保留OUTCOME_UNKNOWN；不能以切换另一个Provider、创建新nonce、重新签发一个不同Token或推进Root/Anchor作为修复。

## 9. 监控、审计与事件响应

建议监测项（阈值待批准）：

- Reserve/BeginSubmission/Provider submit/GetOperation/Token durable各阶段成功率、延迟、错误类别和UNKNOWN数量；
- UNKNOWN待恢复记录数、最老记录年龄；只有当前时间和签发时间不确定度都有界时才计算年龄区间；
- Token验签失败、nonce/imprint/policy不匹配、重复serial、准确度缺失/超限、证书过期/撤销、Trusted List服务状态变化；
- HSM状态、密钥生命周期事件、时间源溯源/holdover/偏差、UTC来源切换；
- TA ledger/Provider operation ledger/Archive/D5 witness高水位差异、备份年龄、恢复generation和审计链缺口；
- Provider SLA、限流、维护公告、事件响应、API版本/政策revision变化。

事件响应要区分：签发结果未知、Token不可信、Signer key compromise、时间源超限、Provider账本回滚、证据归档损坏、Trusted List资格状态变化和Root/Anchor divergence。各事件都应有隔离范围、禁止操作、证据保全、恢复批准和复核责任人。

## 10. 分阶段准入与部署路径

| 阶段 | 目标 | 准入证据 | 退出条件 |
|---|---|---|---|
| S0 业务/法域确认 | 确认时间戳用途、法律价值、范围、保留和SLO | 业务影响分析、法务意见、数据驻留/隐私要求 | 需求Owner批准profile和关键阈值 |
| S1 Provider RFI | 收集服务身份、标准/资格、C1/C2接口、时间源、准确度、密钥和灾备证据 | 本ADR问卷、官方Trusted List/证书/审计报告、合同答复 | 至少一个候选满足技术/法域最低门槛 |
| S2 风险/架构评审 | 明确信任域、责任、合规/安全控制和退出计划 | 威胁模型、数据流图、RACI、供应链/第三方风险审查 | 架构/安全/法务批准 |
| S3 真实Provider sandbox POC | 验证C1/C2真实端到端恢复 | 真实Provider签发后断开响应、服务重启、查询原operation、原Token DER字节比较 | exact recovery、NOT_ACCEPTED和generation行为通过独立见证 |
| S4 Pre-production | 完成HA/DR、PKI/UTC、Archive、Root/Anchor联调 | 故障注入、证书/时间源、备份恢复、权限和审计证据 | 所有阻断门禁通过；签发策略审批 |
| S5 受控试运行 | 限定namespace/业务流量和手工审查 | 运行报告、错误预算、告警和回退演练 | 业务/安全/运维联合放行 |
| S6 正式运行 | 扩大适用范围并持续复核 | 定期独立审计、证书/算法/Trusted List/合同变更审查 | 发生重大事件或基线失效则暂停 |

## 11. 不能由本次文档替代的批准项

以下项目没有被项目当前信息确定，不在此猜测：

- 时间戳适用的国家/地区法律和是否需要EU-qualified service；
- 业务需要C1、C2的哪种上游接口契约，或者允许C3人工流程的哪些用途；
- TSA供应商、签发服务身份、时间源、UTC accuracy目标和允许holdover；
- 密码算法套件、签名密钥等级、HSM型号、认证边界、密钥轮换/撤销策略；
- Root/TA/Archive/D5的部署地域、独立运营者、RPO/RTO、保留期限；
- SLA、QPS、最大延迟、成本、配额、审计权、退出和迁移计划。

未经这些批准，ADR-111-004与ASSET-000104/000105只作为设计提案和尽调框架。

## 12. 资源、来源与验收状态

- ASSET-000104：Provider供应商尽调问卷，回答和证据均待收集。
- ASSET-000105：Time Authority生产部署架构验收矩阵，所有项目初始PROPOSED_NOT_APPROVED / NOT_RUN。
- 本文引用SRC-000416～SRC-000428。外部标准、法规和手册仅保留合法元数据与官方链接，不复制受版权保护全文。

**最终状态：** PROPOSED / NOT APPROVED。没有供应商被选定/评估，没有接入真实TSA，没有创建HSM/KMS/证书/生产云资源，没有真实签发Token或完成生产故障演练。ADR-111-002/003/004继续PROPOSED / NOT APPROVED；R111-11仍为BLOCKING。


## 13. 仓库质量门禁记录（2026-11-29）

提交 `faacada4a1e001d611252d768a13577e68c33b0a` 的 [Knowledge Quality run 46282207458](https://github.com/rexyll/cnc-knowledge/actions/runs/46282207458) 两个必需Job均通过：全库1008项测试运行/40项环境skip；CH12 143项通过；strict lint 0 errors（5项既有非阻断warning）；知识结构检查207个Markdown文件、683条内部链接、0 errors；CH17离线模拟30项/0失败/无外部连接/无业务写入。该运行不代表供应商尽调或生产门禁已执行；PA-001～PA-035尚未评价，ARCH-001～ARCH-040仍PROPOSED_NOT_APPROVED / NOT_RUN。
