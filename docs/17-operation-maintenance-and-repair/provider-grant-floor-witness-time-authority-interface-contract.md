# Time Authority接口契约与耐久请求恢复模型（ADR-111-003）

**状态：** PROPOSED / NOT APPROVED（接口与恢复语义设计，不是供应商选型）  
**日期：** 2026-11-29  
**关联：** ADR-111-002、Round111 Root Commit、Root Continuity Anchor、R111-03 / R111-09 / R111-10 / R111-11  
**资源：** ASSET-000102  
**范围：** 定义与具体TSA供应商、HTTP/gRPC SDK和数据库无关的Time Authority服务边界；明确普通RFC 3161请求/响应在响应丢失窗口中的能力限制。

## 1. 目标与关键结论

ADR-111-002已经提出Root CommitCAS前的intent timestamp和Root CommitCAS后的post-commit timestamp。要将该协议变成可实施接口，必须区分两个不同系统：

1. **Time Authority（TA）编排层：** 管理项目自己的time_request_id、幂等账本、authority epoch、原请求字节、恢复查询、token归档和策略版本。
2. **上游TSA签发端：** 根据RFC 3161 TimeStampReq签发带签名的TimeStampToken，提供messageImprint、nonce、policy、serial、genTime和可选accuracy等字段。

TA编排层的SQLite/数据库journal只能证明本地曾保存什么，不能凭空恢复一个已经由上游TSA签发、但在TA持久化前丢失的签名token。**TA API自身实现幂等，不等于上游TSA副作用已经实现幂等。**

本契约最重要的安全结论：

- 只有上游服务具备可证明的稳定幂等键，或支持按客户端预先确定的稳定ID查询同一远端操作时，才能在“已提交上游、响应丢失”的窗口自动恢复原token。
- 普通RFC 3161 request/response模式本身没有定义项目所需的应用级GetTimestampRequest(time_request_id)。nonce只关联请求/响应；不能用相同nonce推定上游必定返回同一签名token。
- 如果上游只提供普通RFC 3161、不能查询原始操作结果，则一旦已进入可能发送状态而响应不确定，必须保持OUTCOME_UNKNOWN；不得自动重新POST、不得生成新nonce、不得把新token冒充原始token。该能力等级不满足严格自动恢复配置文件。

## 2. 术语和身份绑定

### 2.1 独立身份

每一个时间请求都绑定以下不可变范围：

| 字段 | 含义 | 约束 |
|---|---|---|
| **time_authority_id** | TA逻辑身份 | 由独立管理域登记，不由普通应用配置任意改写 |
| **time_authority_epoch** | TA代际 | 恢复、替换或灾备切换后必须通过独立epoch authority验证 |
| **time_authority_cluster_id** | TA集群身份 | 与Root服务及业务projection身份分开 |
| **time_request_id** | 应用层时间请求ID | intent与post-commit分别生成；全生命周期不可复用 |
| **phase** | INTENT或POST_COMMIT | 参与canonical request digest |
| **root_service_id/epoch/cluster_id** | Root服务代际 | 固定本次Root请求所依赖的权威代际 |
| **root_request_id** | Root请求身份 | 与Root durable journal中的原请求一致 |
| **policy_revision** | TA及TSA接受策略版本 | 不能在恢复过程中静默替换 |
| **provider_profile_id/revision** | 上游适配器能力和版本 | 固定远端幂等/查询语义，不能在未知结果后切换供应商重发 |

time_request_id不得仅以Root request ID为键。推荐的唯一键为：

**(time_authority_id, time_authority_epoch, time_request_id)**

请求摘要必须同时绑定phase、Root服务代际、Root request ID、完整规范化业务上下文、上游TSA请求的精确DER字节摘要、nonce、请求policy、imprint算法OID和哈希值、provider profile revision及TA policy revision。

### 2.2 RFC 3161请求配置文件

项目严格配置文件至少要求：

- 使用经批准的collision-resistant message-imprint算法；算法OID、digest长度和domain separation均进入验证策略。
- 显式生成高熵nonce并在发送前持久化；即使RFC 3161允许nonce可选，本项目配置文件也要求nonce，并要求返回token精确回显。
- 请求中明确指定批准的TSA policy；不接受未经批准的policy变更。
- 显式请求TSA signer证书（certReq=TRUE），但不能把响应携带证书当作信任根；仍须执行固定trust bundle、证书链和timestamping EKU验证。
- 仅提交域分离摘要，不提交客户业务明文、凭据、私钥或不必要的个人数据。
- 对TimeStampReq的原始DER字节做不可变归档/摘要记录。恢复时不重新序列化并假定生成了“相同请求”。

grantedWithMods不是默认可接受结果。只有当版本化策略逐字段列出允许的修改，并且修改不改变imprint、nonce、policy、算法及项目绑定语义时，才可由专门profile接受；否则进入隔离状态。

## 3. TA抽象接口

以下是逻辑接口，不规定REST、gRPC或具体供应商API。

### 3.1 ReserveTimeRequest(request)

**输入：** 完整不可变请求上下文、原始TimeStampReq DER、request digest、nonce、Root generation、phase、policy revision和provider profile revision。

**成功语义：**

- 通过一个线性一致写入，创建RESERVED记录并持久化精确请求字节/摘要。
- 同一唯一键、同一request digest的重复调用返回原记录，不创建第二项。
- 同一唯一键但request digest不同，返回IDEMPOTENCY_KEY_REUSE并产生安全审计事件。
- 记录包含创建者身份、权限决策、策略版本和审计前驱摘要。
- 记录及其ID tombstone的保留期不得短于Root引用和审计/灾备期限；不得因清理业务payload而释放ID重用。

**失败语义：** TA不能确认持久化时返回不可用/未知，不得向上游发送。

### 3.2 BeginSubmission(time_request_id, expected_digest)

- 对RESERVED执行线性一致CAS，持久化切换至SUBMISSION_UNKNOWN后，才允许任何上游网络发送。
- 同一请求并发提交只允许一个worker取得首次提交权。
- 此转换发生后，服务崩溃可能发生在真正发送之前，也可能发生在发送之后；因此SUBMISSION_UNKNOWN不能被误报为“已发送”，但恢复方也不得推断“肯定未发送”。
- 若进程崩溃时状态仍为RESERVED，且账本/epoch完整性已通过验证，则可安全启动首次提交；一旦已写入SUBMISSION_UNKNOWN，必须按provider capability执行恢复，不允许本地盲目重发。

### 3.3 GetTimeRequest(time_request_id, expected_digest, expected_epoch)

**查询必须线性一致或具有等价可证明的读后写一致性。** 返回：

| 状态 | 含义 | 客户端动作 |
|---|---|---|
| RESERVED | 仅持久预留，尚未进入提交窗口 | 可启动首次提交 |
| SUBMISSION_UNKNOWN | 已进入提交窗口，远端结果未知 | 按provider profile恢复；不允许盲目重发 |
| PROVIDER_PENDING | 上游返回可恢复的稳定操作句柄，尚未取得token | 仅按原句柄/原ID查询 |
| TOKEN_DURABLE | 原始token DER已在TA不可变证据归档中落盘并精确读回 | 返回原DER字节与完整验证元数据 |
| FINAL_REJECTED | 上游明确返回终态拒绝，且该请求没有token结果 | 记录拒绝证据；不得将拒绝解释为token签发 |
| QUARANTINED | 发现账本、代际、签名、token或归档完整性异常 | 停止恢复并进行人工安全审查 |
| UNAVAILABLE/UNKNOWN | 当前无法建立状态真实性 | 保持上层OUTCOME_UNKNOWN并fail-closed |

**NotFound规则：** 只有TA能证明该请求从未离开RESERVED，或具有上游强一致、同epoch、可审计的权威查询结果并证明远端从未接受请求时，才能返回可授权首次提交/精确重试的NOT_ACCEPTED。普通404、缓存未命中、旧备份读结果、不同authority epoch的NotFound都不满足此条件。任何账本损坏、复制滞后或epoch不一致都必须返回UNKNOWN/QUARANTINED。

### 3.4 GetTimeEvidence(time_request_id)

只有在TOKEN_DURABLE后返回：

- 精确原始DER token字节（不得重签、重编码或按字段重构）；
- token SHA-256、TimeStampReq DER SHA-256；
- authority/provider身份和代际、provider operation reference；
- 原始nonce、imprint algorithm OID/imprint、TSA policy OID、serial、genTime、accuracy字段是否存在及其值；
- signer certificate fingerprint、ESSCertID/ESSCertIDv2模式、信任链和撤销证据引用；
- verifier版本、policy revision、验证时间证据、每一检查项的结果；
- 归档object ID、immutable version、保留锁/删除保护证明和精确读回摘要。

若归档中的token字节与最初收到的DER不一致，不得通过重新ASN.1编码“修复”；直接隔离。

## 4. Provider能力等级

| 等级 | 上游能力 | 未知结果恢复 | 能否用于严格profile |
|---|---|---|---|
| TA-C1 NATIVE_IDEMPOTENCY | 上游接受客户端稳定幂等键；同key/同request永远返回同一终态和原token；不同request冲突；可按key强一致查询 | 用原key查询并取得原始token/终态；需验证该承诺跨服务重启、故障转移、备份恢复成立 | **候选可用**，通过故障矩阵和独立评审后 |
| TA-C2 DURABLE_LOOKUP | 上游提供以客户端预选稳定ID查询操作的耐久账本；查询能区分尚未接受、处理中、已签发和终态拒绝 | 使用原ID查询原operation；只有强一致权威NotAccepted才可授权首次/精确重试 | **候选可用**，必须证明handle在不可逆签发前可恢复，不能只依赖一次性响应 |
| TA-C3 RAW_RFC3161 | 只有普通RFC 3161 request/response或仅有不具备稳定预查询能力的poll reference | token响应丢失后无法证明原token是否已经签发，也无法保证重新提交能取回原token | **不满足严格自动恢复profile**；SUBMISSION_UNKNOWN须保持未知并人工对账 |

注意：RFC 3161 §3.3描述的poll reference和check-back时间属于可选传输机制；若初始响应/句柄本身丢失，且服务没有按客户端稳定ID查找操作的能力，仍不能证明可恢复原token。不能把一个只在响应中返回的一次性poll reference当成天然的幂等键。

**禁止能力降级：** 一项请求进入SUBMISSION_UNKNOWN后，不得从C1/C2切换至另一TSA或C3重新签发来“补齐”。供应商、profile、authority epoch或策略revision变化只能影响新请求；历史请求必须在其原代际/原profile下查询，或被隔离并按人工治理流程处理。

## 5. 为什么普通RFC 3161不能单独满足exact-replay

RFC 3161定义TimeStampReq与TimeStampResp格式。nonce是请求者生成、用于匹配响应的可选值；如请求包含nonce，返回token必须包含相同nonce。它不是服务器端幂等键，也没有要求TSA根据同一nonce返回相同serial、genTime和完全相同的DER token。

因此存在以下不可消除窗口：

1. TA已持久化请求，并将其标记为SUBMISSION_UNKNOWN。
2. 上游TSA收到请求，生成一个合法token。
3. 网络响应在到达TA前丢失，或TA在持久化原始DER之前崩溃。
4. TA重启后仅知道原请求和nonce，不知道原token DER。
5. 将原TimeStampReq再次发送给普通RFC 3161端点，可能得到另一个签发结果；即使messageImprint和nonce相同，也不能据此声称是原始token。

**结论：** 没有C1/C2上游能力或等价的供应商级操作查询/持久回执，TA只能做到本地防止重复发起，不能证明远端 exactly-once，也不能满足“恢复必须取回原token字节”的严格要求。安全优先的行为是保持UNKNOWN，而不是用第二个token覆盖不确定的第一次签发。

## 6. Token验证配置文件

每个token在进入TOKEN_DURABLE前至少执行：

1. DER/CMS结构严格解析；拒绝非规范/多余字节、重复关键属性、未知且不允许的算法或不符合profile的扩展。
2. PKIStatusInfo状态与token存在性一致；默认只接受granted，grantedWithMods必须经过明确允许列表。
3. messageImprint算法OID和值与原TimeStampReq精确相等，digest长度与算法一致。
4. 请求中的nonce必须回显且相同；请求ID、phase、Root服务代际与TA durable ledger保持绑定。
5. TSA signer certificate由SigningCertificate/SigningCertificateV2证书标识精确定位；验证签名、证书链、有效期语义、critical timestamping EKU及其专用密钥用途。
6. 按历史policy验证TSA policy OID、可信UTC来源、时间溯源、精度界限、闰秒处理和holdover声明。
7. 读取UTC genTime；Accuracy存在时按RFC 3161的seconds/millis/micros语义计算界限；Accuracy缺失时必须从已批准、版本化TSA policy取得可审计的最大误差界限，否则commit-time interval不可用，严格profile不得前进。
8. 验证TSA serial唯一性。RFC 3161要求同一TSA的serial对每个token唯一，并要求服务中断/崩溃后保持此属性；**该要求不等同于serial数值严格递增**。若企业另要求单调serial/high-water，必须由供应商策略和durable issuance ledger额外证明，不能声称这是RFC自动提供的属性。
9. 保留验证所需的签名证书、证书链、CRL/OCSP或适用撤销证据、历史policy、时间溯源与验证软件版本，以便长期验证。若签名私钥疑似泄漏，应按密钥泄漏事件处理；不能作为普通轮换静默通过。
10. 原token DER字节及其摘要先持久化、独立归档并精确读回，再将TA状态变为TOKEN_DURABLE。

RFC 5816更新RFC 3161的签名者证书标识机制，允许通过ESSCertIDv2采用SHA-1以外的哈希标识。NTS（RFC 8915）保护NTP同步通信的身份/完整性/防重放，但不是绑定某个Root commit的签名归档token，不可替代上述步骤。

## 7. 恢复算法与Root状态门槛

### 7.1 Intent phase

1. Root request与immutable envelope已准备好，生成intent time request及精确DER。
2. TA执行ReserveTimeRequest并读回确认RESERVED。
3. TA执行BeginSubmission，确保SUBMISSION_UNKNOWN先持久化。
4. 只按C1/C2指定能力执行原请求查询/提交；C3在结果不确定时停止。
5. 精确token DER归档、读回和完整验证通过后，返回TOKEN_DURABLE。
6. Root将intent evidence digest绑定到immutable envelope/Root commit core；没有此证据不得CommitCAS。

### 7.2 Post-commit phase

1. Root CommitCAS成功后，以精确Root position、commit ID、predecessor digest和commit digest生成独立post-commit request。
2. 同样执行Reserve → BeginSubmission → provider-specific exact recovery。
3. post token与intent token共同形成immutable time-evidence bundle；bundle必须保留两个token原始DER及历史验证材料。
4. Continuity Anchor append绑定Root proof与bundle digest，并做精确read-back。
5. 只有Root、两份token、bundle和Anchor完全匹配，客户端才可以记录COMMITTED。
6. post token不可获得时保持ROOT_COMMITTED_PENDING_TIME_PROOF；不再次执行Root CommitCAS，不追加缺少bundle的Anchor，不进行COMMITTED ACK。

### 7.3 时间/年龄的数值规则

若intent token的时间为g_i、最大误差为a_i，post token的时间为g_c、最大误差为a_c，则：

[
t_{commit}in[g_i-a_i,;g_c+a_c]
]

若当前监控时刻也只有区间[n_l,n_u]，则年龄区间为：

[
agein[max(0,n_l-(g_c+a_c)),;max(0,n_u-(g_i-a_i))]
]

只有当age_lower > threshold才能判定DEFINITELY_OVERDUE；只有当age_upper <= threshold才能判定DEFINITELY_WITHIN；其余为INDETERMINATE。任何一端缺少可验证精度界限时，不输出point estimate或时间SLO结论。

## 8. 上线前验收门槛

以下均是拟定要求，不代表已执行：

- C1/C2至少一条路径通过上游供应商书面能力声明、协议级集成测试和独立故障注入；不得把纯本地fake当作远端签发幂等证据。
- 覆盖预留后崩溃、开始提交前后崩溃、远端签发后响应丢失、TA落盘前崩溃、归档写入后响应丢失、并发重复提交、provider handle丢失、上游not-found滞后、TA备份回滚和authority epoch切换。
- 证明远端NotAccepted语义强一致且同代；若无法证明，必须返回UNKNOWN。
- 证明token DER按字节完全相同地恢复；不得只比较imprint或解码字段。
- 证明provider serial唯一性持久、请求账本与token归档具有独立备份/防回滚、历史trust/policy可验证。
- 双TSA或多TSA是否要求、准确度上限、允许区间宽度、UTC溯源、可用性与延迟预算仍须由业务影响分析和独立治理评审决策。
- Root/Continuity严格profile与时间年龄SLO的审批必须独立于本地仓库CI。

## 9. 资源与验证矩阵

- 现有ADR-111-002：[Root Commit可信时间证明协议](./provider-grant-floor-witness-root-commit-time-attestation-adr.md)。
- 现有ASSET-000101：[16项Root可信时间证明故障矩阵](../../resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-commit-time-attestation-failure-matrix-v1.csv)。
- 本轮ASSET-000102：[Time Authority接口与恢复契约验收矩阵](../../resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-interface-contract-v1.csv)。

ASSET-000102包含接口幂等、provider capability、远端副作用响应丢失、NotFound可信性、exact DER恢复、authority rollback、serial语义、accuracy、证书和Anchor绑定场景。矩阵所有案例保持PROPOSED_NOT_APPROVED / NOT_RUN；未对真实TSA或生产环境执行。

## 10. 官方标准与边界

1. IETF [RFC 3161 — Time-Stamp Protocol](https://www.rfc-editor.org/rfc/rfc3161.html)：§2.1规定TSA使用可信时间源、为每个新token包含唯一整数、serial在中断/崩溃后仍保持唯一；§2.2规定请求方校验imprint、nonce、签名及证书状态；§2.4.1/2.4.2描述nonce、policy、token字段、genTime与Accuracy；§3.3是可选TCP poll transport；§4讨论TSA运营与密钥撤销风险。
2. IETF [RFC 5816 — ESSCertIDv2 Update for RFC 3161](https://www.rfc-editor.org/rfc/rfc5816.html)：允许用ESSCertIDv2及SHA-1以外的哈希标识TSA signer certificate。
3. IETF [RFC 8915 — Network Time Security for NTP](https://www.rfc-editor.org/rfc/rfc8915.html)：定义NTP客户端/服务器时间同步中的TLS/AEAD保护，不构成针对指定Root commit的签名时间证明。

**最终状态：** 本文是provider-neutral接口/故障语义提案，PROPOSED / NOT APPROVED。未选择供应商/算法套件/accuracy数值/多TSA门槛；未实现TA、未创建证书/HSM/KMS/云资源、未调用真实TSA、未连接生产Root或Anchor；R111-11继续BLOCKING。
