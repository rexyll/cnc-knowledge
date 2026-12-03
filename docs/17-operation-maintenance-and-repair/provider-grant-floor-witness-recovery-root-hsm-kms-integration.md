# Recovery Root在线HSM/KMS签名器集成

**章节：** CH17 — 操作、维护与维修  
**轮次：** Round144-TAI-39 Phase C3  
**状态：** CI_PENDING / NOT_PRODUCTION_VALIDATION

## 1. 目标与范围

将Round143提供的provider-neutral不可导出Ed25519 signer适配器接入Round140 Recovery Root append-only记录链与Round141 mTLS回执签名路径。此阶段只替换在线Recovery Root签名入口，不改变数据库记录格式、签名域、Root公钥pin、Witness业务协议或mTLS wire schema。

本阶段保留软件Ed25519 key注入方式供既有本地参考测试使用；部署HSM/KMS时必须通过`signer`参数注入provider signer，且不得同时提供`signing_key`。两种路径互斥。

## 2. 组件接口

`NonExportableEd25519HsmKmsSigningAdapter`新增只读属性：

- `key_id`：来自域外`SigningKeyPin`的固定key ID。
- `public_key`：来自域外`SigningKeyPin`的Ed25519公钥字节。
- `key_epoch`：来自域外pin的key epoch。

`SQLiteWitnessRecoveryRoot`新增注入：

```python
SQLiteWitnessRecoveryRoot(
    database,
    root_id="...",
    signing_key_id=signing_key_pin.key_id,
    signer=hsm_kms_signer,
    trusted_utc_now=trusted_utc_provider.now_utc,
)
```

Root启动时校验signer的key ID、32字节公钥、sign callable和可信UTC回调；配置数据库继续固定Root ID、签名key ID、公钥及其SHA-256。历史记录重验仅使用固定公钥，不要求从HSM导出私钥或在运行时调用私钥对象。

## 3. 签名覆盖

统一内部`_sign_payload()`处理两类在线签名：

1. Recovery Root append-only record：签名原始字节为既有`_ROOT_DOMAIN + canonical_record_json`。
2. Recovery Root transport receipt：签名原始字节为既有`_ROOT_RECEIPT_DOMAIN + RFC 8785 canonical receipt body`。

第二类被mTLS服务的`_receipt()`调用，因此Root record和nonce-bound read/bootstrap/advance receipt均可使用同一个在线HSM/KMS key及其域外公钥pin；两个签名域保持分离。

每次provider签名使用由签名用途和消息SHA-256派生的稳定operation ID，并从注入的可信UTC回调获取新鲜时间。适配器仍重新读取provider key metadata、验证独立attestation authority签名、key version/epoch/public-key fingerprint、non-exportable和SIGN-only声明，并在本地使用固定公钥验签provider返回的签名。Root再做一次本地公钥验签，随后才把签名写入记录。

## 4. 失败与事务语义

- signer与software private key必须且只能配置其一。
- HSM/KMS路径必须显式注入可信UTC回调；缺失回调在初始化时拒绝。
- UTC回调异常、provider不可用、attestation失效、key pin漂移、返回签名不合法或签名key ID不匹配时均fail-closed。
- 不在HSM路径回退到软件私钥，不由Root自动重试provider unknown outcome。
- Root记录签名发生在SQLite写事务内。签名失败会回滚Root事务，Root head不得前移；mTLS receipt失败则不返回有效receipt。
- 本地Root验证对历史签名只使用数据库启动时与域外signer配置一致的固定公钥，不依赖provider可用性。

## 5. 可信时间要求

Round140 Witness checkpoint不含可信UTC时间戳，因此不能从checkpoint推导HSM attestation验证时间，也不能把操作系统时钟伪装成可信时间。生产调用方必须将独立、已验证且具备新鲜度/来源审计的TrustedUtcSource封装为`trusted_utc_now`回调，返回UTC RFC 3339时间字符串（例如`2026-12-03T05:00:00Z`）。本轮测试使用固定合成时间，不是生产时间证据。

## 6. 测试和验收范围

Round144专项测试覆盖：
- HSM signer的key ID/public key接入Root固定配置；
- Root append-only record经provider签名、写入后从固定公钥重验；
- mTLS receipt签名由同一provider路径产生，并可由域外公钥验证；
- HSM路径缺少可信UTC时拒绝初始化；
- trusted UTC provider故障时不调用HSM；
- provider不可用时不软件回退，Root事务不推进；
- 保留现有软件key参考实现的回归覆盖。

所有测试使用合成provider、软件Fake key和测试attestation issuer，不能证明任何真实硬件或云KMS的不可导出属性。

## 7. 明确未完成项与生产门禁

本阶段不接入真实云SDK/HSM/KMS，不部署生产证书、provider账户或硬件attestation端点；不实现Root signer的持久化operation journal、provider请求幂等账本、unknown outcome查询/对账、密钥轮换/吊销或跨区灾备。当前provider operation ID只是稳定传递给provider的幂等关联值；除非真实provider明确承诺其幂等语义，否则不能认为重复调用一定安全。

HSM网络调用目前处于SQLite `BEGIN IMMEDIATE`写事务内，真实Provider延迟会延长单写者锁占用。生产部署前须完成有界超时、持久签名意图/结果journal和提交恢复协调设计，并通过并发、断网、超时但服务端已签名、响应丢失及进程崩溃注入测试。

离线OTR备份Manifest仍由Round141独立离线审批key签名；它与在线Recovery Root HSM/KMS key是不同信任域。本阶段不将在线Root signer接入Manifest signer，也不改变Round142 OTR多方审批流程。

**结论：** 本轮交付的是本地合成环境下的在线Recovery Root provider-signing集成参考，不是生产HSM/KMS部署或生产安全认证。
