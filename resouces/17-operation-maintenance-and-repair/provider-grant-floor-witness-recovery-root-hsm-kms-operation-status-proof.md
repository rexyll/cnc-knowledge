# Recovery Root HSM/KMS Provider Operation Status签名证明与Nonce防重放

- 轮次：Round147-TAI-42
- 阶段：Phase D2
- 章节：CH17 运行维护、备件与信任链治理
- 基线：Round146-TAI-41 Phase D1
- 验收状态：CI_PENDING
- 证据等级：LOCAL_SYNTHETIC_TEST / NOT_PRODUCTION_VALIDATION

## 1. 目标与威胁模型

Round146为Provider operation lookup增加out-of-band资格合同及响应字段绑定，但`ProviderOperationStatus`仍是认证API传输内的普通归一化对象。它没有独立密码学证明；一旦SDK、代理、缓存、传输边界或调用方对象被错误替换，仍可能把未经认证的状态字段带入UNKNOWN协调流程。

Round147为Provider状态查询增加独立Ed25519签名证明（status proof）。该状态证明密钥独立于：
- Recovery Root在线记录/receipt签名密钥；
- HSM/KMS key attestation authority的签名密钥。

每次状态查询生成独立256-bit随机nonce；Provider状态签名证明绑定该nonce、操作上下文、消息摘要、查询合同、key epoch和状态结果。客户端先验证证明，再把原始证明正文/签名持久化进append-only journal。未验证证明不得推进UNKNOWN状态机，也不得授权重签或Root提交。

## 2. 独立Provider Status Authority Pin

新增`ProviderOperationStatusAuthorityPin`，由部署时域外安全配置注入，固定：
- provider_id / provider_account_id；
- status authority_id；
- status key_id / key_version / key_epoch；
- algorithm=Ed25519；
- 32-byte public key；
- max_validity_seconds（默认300秒，上限3600秒）。

`ProviderOperationLookupContractPin`现在必须携带Status Authority Pin；其Provider和Account必须与lookup合同完全一致。Adapter拒绝status public key与业务签名key或attestation authority key相同的情况，并要求状态authority ID和业务key/attestation authority ID不同。

状态签名公钥不是从状态响应本身学习或自动信任的；必须由域外部署配置固定。真实Provider要进入生产，仍须独立验证状态密钥控制、密钥轮换/吊销、签名服务身份及其与实际Provider查询后端的绑定。

## 3. Canonical Status Proof协议

Provider响应包含归一化状态字段和`proof_envelope={body,signature_base64}`。证明正文格式为：

`cnc-hsm-kms-provider-operation-status-proof-v1`

签名域：

`cnc-hsm-kms-provider-operation-status-proof-signature-v1\0`

摘要另使用独立digest域，避免签名域与对象摘要域混用。正文通过RFC 8785/JCS canonical JSON编码，并固定以下字段：
- proof_id、format、authority_id；
- status_key_id / status_key_version / status_key_epoch；
- provider_id / provider_account_id / lookup_contract_id；
- operation_id；
- key_id / key_version / key_epoch；
- message_sha256；
- status（SUCCEEDED/PENDING/FAILED/NOT_FOUND）；
- failure_code / not_found_is_final；
- result_signature_sha256（SUCCEEDED时必须绑定返回签名，其它状态为null）；
- request_nonce；
- issued_at_utc / expires_at_utc。

证明不得包含私钥或可复用的credential。Envelope仅包含canonical body和Ed25519 signature Base64；拒绝重复JSON key、额外/缺失字段、非canonical编码、非法Base64或错误长度签名。

## 4. Nonce、时效与验证顺序

Durable Coordinator每次查询使用`secrets.token_hex(32)`生成新的256-bit nonce，通过Provider SDK传入查询，并要求状态证明原样回显。不得复用上一查询nonce；旧证明即使签名正确，只要nonce不匹配当前请求也必须拒绝。

Adapter按顺序验证：
1. message bytes非空、大小受限；operation ID、request nonce及Trusted UTC格式有效；
2. Provider当前key metadata与SigningKeyPin一致，且key attestation通过既有独立authority验证；
3. 状态Envelope字段、canonical body与状态签名格式有效；
4. status authority ID、key ID/version/epoch和签名，均与域外Status Authority Pin一致；
5. request nonce严格匹配本次请求；状态证明issued/expires窗口覆盖可信UTC；窗口长度不得超过pin设定的max validity；
6. proof body中的Provider/account、lookup contract、operation ID、业务key ID/version/epoch、message SHA-256与本地pin及请求完全匹配；
7. 归一化`ProviderOperationStatus`对象的所有字段必须和已签名正文一致；
8. SUCCEEDED状态还要检查result_signature_sha256，并用Recovery Root固定业务公钥对原始message bytes重新验证真实业务签名。

任何一项失败都fail-closed，不更新Root，不接受状态对象中的未签名字段，也不自动重发Provider sign请求。

## 5. 状态语义

| 状态 | 已签证明要求 | Coordinator行为 |
|---|---|---|
| SUCCEEDED | nonce/上下文正确；result签名摘要匹配；业务Ed25519签名再次验真 | 将原签名结果保存为SIGNED并复用，不再次sign |
| PENDING | 已签状态为PENDING；不含failure/result；finality=false | 保持UNKNOWN，只允许后续新nonce查询 |
| FAILED | 已签失败代码非空；不含签名结果；由Provider资格合同定义为终态失败 | 标记FAILED_FINAL，不自动重试 |
| NOT_FOUND（非终态） | 已签NOT_FOUND；finality=false | 保持UNKNOWN，不允许rearm |
| NOT_FOUND（终态） | 已签NOT_FOUND；finality=true；Round146 pin须批准LINEARIZABLE与持久operation-ID幂等 | 证明记录持久化后仍须操作员显式确认和approval_ref方可rearm |

状态证明只证明受pin控制的Status Authority对正文签了名；它本身不证明供应商后端真实无误，也不替代Round146对查询一致性/保留窗口的资格审查。

## 6. Journal schema v3

`HsmKmsSigningOperationJournal`升级为schema v3：
- `journal_config`固定provider_id/account、Root ID、业务key ID/version/epoch、公钥fingerprint、lookup contract ID及Status Authority身份/key ID/version/epoch/public-key fingerprint；
- 每条`signing_operations`记录固定provider/account、lookup合同、Root、业务key与精确message摘要；
- 新增`operation_status_proofs`表保存proof ID、operation ID、request nonce、proof digest、status、status authority ID、canonical proof body、proof signature、issued/expires和本地recorded时间；
- proof ID为主键，request nonce全局唯一，operation与nonce复合唯一；表使用UPDATE/DELETE拒绝触发器；
- journal写入VerifiedProviderOperationStatus时，再用自身固定status public key复验proof签名，并校验对象字段与proof body完全一致；状态证明写入同一operation的状态审计事件，但不改变当前业务状态。

schema v1/v2没有独立状态证明公钥、历史状态证明或对应的Provider身份固定字段，不能安全自动升级。打开旧journal时返回`LEGACY_JOURNAL_V1_REQUIRES_STATUS_PROOF_RECONCILIATION`或`LEGACY_JOURNAL_V2_REQUIRES_STATUS_PROOF_RECONCILIATION`。应保留原文件、对账所有UNKNOWN/DISPATCHING操作，再由明确的运维迁移流程处理；本阶段不提供自动迁移。

## 7. 验收矩阵与专项测试

新增8项专项测试方法，ASSET-000151 / RSP-001～RSP-012共12项场景。重点覆盖独立状态key、proof nonce重放、签名正文篡改、状态key替换、过期证明、成功签名摘要、journal二次验签和v1/v2 fail-closed。测试Provider使用确定性software fake，只验证协议和本地拒绝路径，不是硬件边界。

## 8. 安全边界和生产门禁

- Synthetic Provider的状态私钥由测试代码产生，不是真实HSM/KMS状态key，也不证明供应商状态服务与其后端账本的绑定。
- Out-of-band Status Authority Pin本身必须通过独立供应商资格审查、状态key custody证据、证书/公钥分发及轮换/吊销控制。pin错误会使错误密钥成为被信任的密钥。
- 独立签名仅证明状态密钥对正文签名；操作状态真实性仍依赖该密钥只由真实Provider状态服务控制。若status key服务与operation数据库脱离、可被独立操纵，签名证明不会自动证明后端真相。
- LINEARIZABLE终态NOT_FOUND仍依赖Round146供应商一致性合同；状态签名不能把EVENTUAL查询变成LINEARIZABLE。
- max_validity_seconds、Trusted UTC和nonce减轻重放/过期风险，但本地journal不是分布式全局nonce防重放服务；多节点部署需共享防重放策略或Provider提供nonce消费去重审计。
- 本地SQLite journal不是WORM/防回滚/独立故障域，拥有文件权限的管理员仍可替换整个数据库；生产应使用有审计、防回滚和访问隔离的账本。
- 未连接真实HSM/KMS SDK、真实Provider状态服务或生产PKI；未验证真实状态key rotation/revoke、密钥托管、跨区复制、故障注入或供应商后端一致性。
- 在线Root signer与离线OTR backup Manifest key domain继续隔离；此阶段不更改OTR恢复授权流程。

## 9. 验收记录

- 实现提交：`0579b4b4b3dcdb28bedafd2c57cd7ae3b878c24c`
- 后续修正提交：`fc4845b8bec85d4143c8ab5c3548be4d1f5bea2e`
- 最终验收：[Knowledge Quality Run 47069051898](https://github.com/rexyll/cnc-knowledge/actions/runs/47069051898) / tested head `fc4845b8bec85d4143c8ab5c3548be4d1f5bea2e` completed/success；两个必需Job success；全库1911 tests / 41 skipped；CH12 numerical resource tests success；CH17 fixture validator 0 errors / 5 warnings；CH17离线模拟30/30、failed=0、external_connections=NO、writes=NO；strict knowledge lint 0 errors。
- 状态：DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。该结果仅验证本地Synthetic Provider和journal协议路径，不代表真实供应商状态密钥或HSM/KMS生产部署已验收。
