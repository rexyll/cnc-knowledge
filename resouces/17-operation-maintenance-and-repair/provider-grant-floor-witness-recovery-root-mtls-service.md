# Recovery Root远程mTLS服务与独立客户端适配器

**编号：** KNOW-000080  
**章节：** CH17 操作、维护与维修  
**轮次：** Round141-TAI-36 / Phase B1  
**状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION

## 1. 背景与目标

Round140已经提供本地SQLite Recovery Root和双层高水位包装器，但包装器此前只接受本地SQLite类，无法将Recovery Root服务部署到独立主机后供Witness客户端访问。本阶段增加HTTPS/mTLS传输与远程客户端，使Recovery Root可以通过网络独立运行；本阶段仍是参考实现和loopback合成测试，不代表已建立生产独立故障域。

## 2. 模块与接口

新增 `scripts/spare_parts_provider_grant_floor_witness_recovery_root_service.py`，包含：

- `WitnessRecoveryRootMtlsClientIdentity`：把客户端证书SHA-256指纹绑定到Root ID、Witness ID白名单、namespace白名单和operation白名单。
- `WitnessRecoveryRootMtlsAuthorizer`：只按TLS peer leaf证书DER指纹授权；不从HTTP身份Header读取principal。
- `create_witness_recovery_root_mtls_http_server`：仅提供 `POST /v1/recovery-root/head`，强制TLS 1.2或更高版本及客户端证书验证。
- `HTTPSWitnessRecoveryRoot`：验证服务端证书链和hostname，使用带外预置的Recovery Root Ed25519公钥验证receipt，并实现本地Root接口的 `read/bootstrap/advance` 方法。

Recovery Root本地适配器增加 `sign_receipt`，使用独立于root ledger签名的receipt domain separator。远程client暴露root ID、key ID、公钥和三个接口方法；Round140 wrapper因此改为依赖显式方法/身份/公钥契约，而不再锁定SQLite具体实现。若Witness与Recovery Root适配器都暴露本地路径，仍会拒绝相同数据库文件。

## 3. 协议约束

### 3.1 请求共同字段

每个请求必须是RFC 8785 canonical JSON对象，包含：

- `format`: `cnc-witness-recovery-root-request-v1`
- `operation`: `read`、`bootstrap`或`advance`
- `root_id`、`witness_id`、`namespace_id`
- `request_nonce`: 32字节随机数的64位小写十六进制编码

`advance`还必须提供Witness record wire object、稳定`request_id`、`expected_root_sequence`和`expected_root_record_digest`。record的Witness ID/namespace必须与请求scope一致；Root adapter仍负责完整链、前驱、CAS与幂等重验。read和bootstrap不携带record或隐式信任创建参数。

### 3.2 服务端授权与限制

- TLS server context必须为`CERT_REQUIRED`；不接受缺少客户端证书的连接。
- peer leaf DER证书SHA-256 fingerprint必须精确命中预置identity。
- identity同时限制Root ID、Witness ID集合、namespace集合和操作集合。
- 禁止使用`X-Client-Id`、`X-Witness-Id`、`X-Root-Id`、`X-Namespace-Id`等身份Header。
- 只接受指定POST路由；拒绝其他HTTP方法、Transfer-Encoding、非JSON、缺失/非法Content-Length、超限请求体和非canonical JSON。
- 请求nonce在receipt中原样绑定；服务不把客户端提供的HTTP身份字段当作认证依据。

### 3.3 签名回执与客户端校验

响应回执字段固定为`format/root_id/key_id/witness_id/namespace_id/operation/request_nonce/head/signature_base64`。签名覆盖除signature字段外的完整canonical回执body，并使用独立receipt domain。客户端校验字段集合、Root/key/Witness/namespace/operation/nonce绑定、Base64规范性、Ed25519签名和head的Root/Witness/namespace scope。

客户端公钥必须由部署/信任引导流程带外配置；不得从未验证的HTTPS响应或本地备份中学习Root公钥。HTTPS客户端要求CA链验证和hostname校验。传输超时被视为结果未知，不自动重试；上层必须使用原stable request ID进行exact replay/reconciliation，不得降级到本地Witness。

## 4. 测试场景与映射

配套矩阵：`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-recovery-root-mtls-v1.csv`，编号ERRM-001～ERRM-018。测试文件：`tests/test_spare_parts_provider_grant_floor_witness_recovery_root_service.py`，当前包含12个专项测试方法，部分用例覆盖多个矩阵维度。测试范围包括：

- loopback临时CA/leaf证书下的mTLS成功、未知客户端证书和缺失客户端证书拒绝；
- Root/Witness/namespace/operation授权及越权时状态不变；
- 伪造身份Header拒绝、POST-only；
- 空head只读、显式Root bootstrap、Root advance和nonce-bound签名receipt；
- 错误带外Root公钥pin拒绝；
- HTTPS证书验证策略和Round140 wrapper通过远程Root完成Witness bootstrap/advance。

最终验收：Knowledge Quality Run 47028924629 / head b12700316f632464c633ae40b1eb3c6c45bb7bc7 completed/success；全库1797 tests / 41 skipped，12项专项测试方法通过并映射ERRM-001～ERRM-018，两个必需Job success，strict lint 0 errors，CH17离线30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。该结果仅为loopback mTLS本地合成验收，不证明生产PKI或独立故障域。

## 5. 生产边界

此实现仅支持注入式Ed25519软件私钥的SQLite reference adapter和loopback集成测试。它没有实现或证明：

- HSM/KMS不可导出签名、密钥轮换/吊销或多方阈值OTR；
- 独立云账号/项目、独立管理员/IAM、网络管理面、存储与备份隔离；
- 跨主机共识、跨区域线性一致CAS、quorum/leader fencing；
- WORM/对象锁定备份、OTR签名恢复manifest或灾备恢复演练；
- RPO=0、业务RTO、真实生产PKI或生产故障域独立性。

不要把loopback TLS、不同文件路径、不同进程或本地软件密钥称作生产独立故障域。生产部署仍须按Round141灾备设计专题完成三个安全域隔离、密钥分权、离线审批、恢复演练和责任人证据。Root服务不可达、结果未知或证据链不完整时必须fail-closed；禁止静默回退到local-only Witness。
