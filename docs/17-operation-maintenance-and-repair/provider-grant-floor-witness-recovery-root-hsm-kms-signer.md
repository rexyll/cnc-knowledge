# Recovery Root HSM/KMS不可导出Ed25519签名Provider接口与验证器

**知识编号：** KNOW-000083  
**章节：** CH17 操作、维护与维修  
**轮次：** Round143-TAI-38 / Phase C2  
**状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION

## 1. 目标和非目标

本阶段为Recovery Root相关服务建立后端无关的HSM/KMS签名Provider契约。调用方只持有key reference与公钥pin，不持有私钥字节；签名请求由外部Provider完成，返回值由本地公钥重新验签。

本阶段不采购、不连接AWS/Azure/GCP或其他HSM/KMS，不创建真实密钥，不引入SDK或云凭据。新增参考模块：
- `scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_signer.py`
- `tests/test_spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_signer.py`
- `resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-recovery-root-hsm-kms-signer-v1.csv`

## 2. 后端无关接口

`HsmKmsSigningProvider`定义两个最小调用：

- `get_key_metadata(key_ref)`：返回provider/account/key/version/algorithm/public key/key epoch/protection class及attestation envelope。
- `sign(key_ref, message, operation_id=...)`：对调用方给定的精确bytes签名，返回provider/account/key/version/algorithm/epoch/operation ID和签名bytes。

适配器不会请求导出私钥，也不接收私钥bytes。Provider不应在日志、异常、metadata或签名响应中暴露私钥。key reference是资源定位符，不是凭据。

`SigningKeyPin`必须从审批和可信配置通道域外注入，至少固定provider ID、provider account、key ID、key version、Ed25519算法、公钥与SHA-256 fingerprint、key epoch、HSM/KMS protection class和attestation authority ID。仅仅收到Provider声称的`protection_class=HSM/KMS`不等于信任该声明。

## 3. 独立密钥Attestation

`AttestationAuthorityPin`单独固定attestation issuer ID与Ed25519公钥，并且不得与签名key公钥相同。

标准化attestation主体绑定attestation ID/authority ID、provider ID/account、key ID/version、Ed25519 algorithm、公钥fingerprint、key epoch、HSM/KMS protection class、`private_key_exportable=false`、`key_usage=["SIGN"]`及issued/not-before/expiry UTC。

`Ed25519SigningKeyAttestationVerifier`检查严格schema、RFC8785 canonical JSON、重复JSON key、domain-separated issuer signature、全部key pin、不可导出声明、签名用途和最大有效期。可信UTC必须由调用方提供；无可信时间或attestation过期时失败关闭。

这是一个**规范化attestation envelope验证器**。真实供应商通常有自己的key attestation和管理面证据；实际生产Provider必须实现供应商专用的`SigningKeyAttestationVerifier`，验证原生证据后返回同一typed verified contract。仓库内Ed25519 verifier不是云供应商attestation，也不是硬件根。

## 4. 签名执行与结果验证

`NonExportableEd25519HsmKmsSigningAdapter.sign()`执行以下顺序：

1. 校验message必须是非空bytes，默认最大1 MiB；校验调用方稳定operation ID与可信UTC格式。
2. 每次签名前重新读取Provider metadata，不复用过期metadata缓存。
3. 将Provider/account/key/version/algorithm/public key/epoch/protection class与域外`SigningKeyPin`逐项精确比较。
4. 使用独立attestation authority pin和attestation verifier核验provider key证明。
5. 只调用一次Provider `sign()`，将message原字节和operation ID原样传入。
6. 检查Provider响应的所有身份字段、key epoch、operation ID和64字节签名，并使用固定公钥本地Ed25519验签。
7. 返回包含key ID/version/epoch、message/signature digest、operation ID和attestation digest的验证结果。

Provider不可用时直接报错，不转用软件私钥。若签名调用结果未知，抛出`HsmKmsProviderOutcomeUnknown`且不自动重试；上层必须按原operation ID向Provider/审计系统查询或进入人工对账，不能猜测成功、换key或另起ID重签。

## 5. Key rotation与安全边界

本模块只消费一个精确的key pin，不实现key registry、持久化epoch账本、双签轮换、撤销或自动回退。轮换时由外部控制面批准新的key ID/version/public-key fingerprint和严格递增的key epoch，再将新pin原子发布给调用方；旧pin必须撤销或按受控只读验证策略保留。不能通过Provider返回的“current key”自动更新信任。

调用方必须将key pin与外部Root/OTR信任revision绑定；Provider outage、attestation不可验证、key pin不匹配或signature验签失败均应停止对应安全操作。不得因HSM/KMS故障静默降级到软件key、另一云账户或未固定key。

## 6. 测试覆盖和验收

验收矩阵ASSET-000147含HKMS-001～HKMS-037，37个场景逐项映射37个专项测试方法，覆盖有效签名、精确message/operation ID、provider/account/key/version/algorithm/epoch/protection class、公钥pin、attestation签名/authority/用途/不可导出声明、有效期、canonical JSON、响应字段篡改、错误签名、输入限额、Provider unavailable、unknown outcome no-retry以及key与attestation authority分离。

测试中的`SyntheticHsmKmsProvider`使用进程内软件Ed25519私钥，attestation authority也由测试密钥模拟；它们只验证接口契约、验签路径与失败关闭逻辑。**测试签发的private_key_exportable=false是合成断言，不是硬件证明。** 最终Knowledge Quality Run 47049476930 / head 331fef56ee3aa0adafb736edc390ab136576f37d completed/success；两个必需Job全部成功；全库1882 tests / 41 skipped；37项专项测试方法全部通过；CH12成功；fixture validator 0 errors / 5 warnings；strict knowledge lint 0 errors；CH17离线30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。状态：DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。首次CI没有失败项。

## 7. 本轮未实现/后续集成

- 未连接真实HSM/KMS、云管理面、SDK、云凭据、工作负载身份或硬件attestation端点。
- 未提供真实供应商attestation verifier、硬件key generation、rotation、revoke、audit export或不可导出配置证据。
- 本轮适配器尚未替换`SQLiteWitnessRecoveryRoot`内部直接注入的`Ed25519PrivateKey`；Recovery Root Root-record/HTTPS receipt和Round141 backup Manifest签名仍需后续接入provider-neutral signer protocol。
- 未实现Provider operation journal/持久幂等、密钥epoch独立高水位、跨区quorum或HSM灾备；unknown outcome只能显式报告，不能自动修复。
- OTR离线审批key与在线Root HSM/KMS signing key必须继续分离；本模块不能替代OTR多方签名、加密/WORM或灾难恢复授权。

**当前结论：** Phase C2交付后端无关的HSM/KMS签名与attestation验证参考接口，具备本地合成测试路径；真实不可导出密钥与Recovery Root调用链集成尚未完成。
