# Recovery Root HSM/KMS Provider Operation Lookup资格合同与响应绑定

- 轮次：Round146-TAI-41
- 阶段：Phase D1
- 章节：CH17 运行维护、备件与信任链治理
- 基线：Round145-TAI-40 Phase C4
- 验收状态：CI_PENDING
- 证据等级：LOCAL_SYNTHETIC_TEST / NOT_PRODUCTION_VALIDATION

## 1. 背景与风险

Round145已建立持久签名意图和按稳定operation ID查询Provider操作状态。但原始状态对象只包含operation ID/status/可选签名或错误字段。即使SUCCEEDED结果的Ed25519签名会被本地验证，PENDING、FAILED和NOT_FOUND等状态也缺少provider/account、key version/epoch、原始message摘要及查询合同版本绑定。

如果不同Provider账户、key epoch、payload或lookup策略的状态响应被混用，UNKNOWN操作就可能被错误解释。尤其不能仅凭Provider响应中的`not_found_is_final=true`布尔值就允许重新签名；终态NOT_FOUND必须来自部署前独立资格审查并固定的Provider operation lookup合同。

## 2. Out-of-band Provider Operation Lookup资格Pin

新增`ProviderOperationLookupContractPin`，由部署配置/受控密钥治理流程独立注入，至少固定：

- provider_id与provider_account_id；
- 不可复用的contract_id/版本标识；
- idempotency_model，当前只允许`PERSISTENT_BY_OPERATION_ID`；
- consistency_model：`LINEARIZABLE`或`EVENTUAL`；
- terminal_not_found策略；
- idempotency_retention_seconds；
- operation_status_retention_seconds。

资格规则：

1. operation ID必须在Provider承诺的保留窗口内持久幂等；不接受best-effort或仅短期去重。
2. idempotency retention不得短于operation status retention。否则Provider仍保留状态时，去重记录可能已过期，复用相同operation ID仍可能执行第二次签名。
3. `terminal_not_found=true`必须同时固定`consistency_model=LINEARIZABLE`。EVENTUAL查询不得声明终态NOT_FOUND。
4. contract pin中的provider/account必须与SigningKeyPin完全一致。
5. Durable coordinator必须持有lookup contract pin；journal schema v2把contract_id固定写入journal_config和每条signing operation，重启后合同漂移即拒绝继续。

合同pin是部署前的外部资格记录，不由Provider在查询时临时自我声明。修改一致性模型、幂等语义或保留窗口必须使用新contract_id，禁止复用旧版本标识。

## 3. ProviderOperationStatus响应绑定

Provider查询接口按operation ID查询时，同时传入待签message SHA-256。响应必须绑定：

- operation_id；
- provider_id、provider_account_id；
- lookup_contract_id；
- key_id、key_version、key_epoch；
- message_sha256；
- status及该状态所需的result/failure/not-found finality字段。

所有身份/消息上下文必须与本次调用和本地immutable pin完全一致。任何漂移都抛出ProviderOperationStatus binding error，操作保持UNKNOWN，不允许转到重签或Root提交路径。

状态规则：

| Provider状态 | 合法响应条件 | Coordinator行为 |
|---|---|---|
| SUCCEEDED | 响应身份和message摘要匹配；含签名结果；签名由pinned Ed25519公钥对精确message重新验证 | 保存为SIGNED并复用原签名 |
| PENDING | 不含signature/failure；not_found_is_final=false | 保持UNKNOWN，只能再次查询 |
| FAILED | 不含signature；failure_code非空；该状态由Provider API定义为终态 | 标记FAILED_FINAL，不自动重试 |
| NOT_FOUND（非终态） | 不含signature/failure；not_found_is_final=false | 保持UNKNOWN，不允许rearm |
| NOT_FOUND（终态） | 不含signature/failure；not_found_is_final=true；pin必须批准LINEARIZABLE + persistent operation-ID idempotency | 仍需操作员显式确认和approval_ref后才能rearm |

Provider声称final NOT_FOUND但当前pin未授权时，adapter直接拒绝。即使pin允许，也不自动rearm；继续使用Round145的人工确认/审批引用门禁。

## 4. Journal schema v2

`HsmKmsSigningOperationJournal`升级到schema v2：

- journal_config固定operation_lookup_contract_id；
- 每条signing_operations记录也固定operation_lookup_contract_id；
- immutable trigger覆盖lookup contract ID；
- reopen时检查journal config与Coordinator中的contract pin一致；
- 同一operation ID若使用不同payload或不同lookup contract，fail-closed。

旧schema v1没有持久化lookup contract ID，无法证明其UNKNOWN操作是在何种查询一致性/幂等合同下发出。v2打开v1 journal时返回`LEGACY_JOURNAL_V1_REQUIRES_LOOKUP_CONTRACT_RECONCILIATION`，不自动迁移、不自动重发。必须先保留旧账本并完成所有DISPATCHING/UNKNOWN操作对账，再由显式运维流程决定迁移/重建；本阶段不提供自动迁移工具。

## 5. 测试及矩阵

新增8项Provider lookup资格与响应绑定专项测试方法。场景矩阵为ASSET-000150 / ROLC-001～ROLC-010，覆盖provider/account pin、持久幂等资格、LINEARIZABLE终态NOT_FOUND、retention关系、响应上下文逐字段错配、人工rearm前置条件、journal合同固定和v1 fail-closed。部分场景共享同一个参数化测试方法，并复用Round145的Provider response-loss签名验真测试。

## 6. 安全边界与生产门禁

- `ProviderOperationStatus`是Provider SDK返回的归一化对象；本阶段对其做上下文绑定，但**没有建立一套由Provider签名的状态证明协议**。状态真实性依赖真实SDK/API的认证传输、端点身份校验及供应商承诺的查询一致性合同。
- out-of-band pin只有经供应商文档/合同、实际API语义、重试/重复请求实验、保留窗口证据和故障注入资格审查后，才能在生产环境配置为可信。测试中的Synthetic Provider不能证明这些承诺。
- 供应商必须明确operation ID幂等作用域、并发提交语义、请求在途时查询NOT_FOUND的定义、终态失败语义、状态/去重保留窗口以及跨区域行为。不能证明LINEARIZABLE时，terminal_not_found必须为false。
- 真实Provider返回终态NOT_FOUND仍需人工双人审批/工单机制确认；当前approval_ref只是引用字符串，不是已部署的人事身份认证、双人控制或审批系统。
- 本地SQLite journal schema v2仅固定配置和状态字段；它不是防篡改外部账本，不抵御有数据库管理员权限的恶意修改/整体回滚，也不构成WORM或跨故障域存储。
- 未连接真实HSM/KMS、云SDK、生产PKI或Provider服务；未测真实网络分区/供应商后端一致性。未实现真实Provider签名状态票据、key rotation/revoke或生产灾难恢复。
- 在线Root signer和离线OTR Manifest继续使用各自key域，互不替代。

## 7. 验收记录

- GitHub Actions：[Knowledge Quality Run 47063874149](https://github.com/rexyll/cnc-knowledge/actions/runs/47063874149)
- tested head：`428752d7d3ce75b4a4c81229f4822c4477fb2a96`
- 结果：completed/success；两个必需Job success；全库1903 tests / 41 skipped；CH12 numerical resource tests success；CH17 fixture validator 0 errors / 5 warnings；CH17离线模拟30/30、failed=0、external_connections=NO、writes=NO；strict knowledge lint 0 errors。
- 状态：DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

该验收只证明本地代码路径、数据绑定和Synthetic Provider测试行为；不表示真实Provider lookup合同已经通过供应商资格审计。
