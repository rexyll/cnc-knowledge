# Remote Witness mTLS Peer Identity Mapping 与 Namespace RBAC 参考实现

**任务：** Round123-TAI-18  
**状态：** LOCAL TLS INTEGRATION REFERENCE / NOT PRODUCTION DEPLOYED

## 1. 目标

Round122的HTTP客户端能装载client certificate，但没有Gateway实现从TLS peer certificate映射principal、执行namespace scope和操作级授权。本轮补齐该边界，并通过临时本地CA、真实TLS socket握手进行集成测试。

## 2. 身份链

1. TLS server context设为 `CERT_REQUIRED`，执行客户端证书链验证；测试/生产上下文至少TLS 1.2。
2. HTTP Handler从当前TLS连接 `getpeercert(binary_form=True)` 取得peer leaf certificate DER。
3. Gateway使用SHA-256 fingerprint精确查询独立配置的Trust Snapshot，不读取 `principal_id` 请求头、cookie或body字段。
4. 映射principal后，检查binding状态、witness_id、namespace_id及operation。
5. 只有ACTIVE且scope/operation均匹配的principal才可进入Remote Witness业务处理；其他情况分别返回401/403并保持无副作用。

## 3. 数据模型与错误语义

- `RemoteWitnessMtlsPrincipalBinding`：certificate SHA-256、principal ID、允许的Witness集合、namespace集合、operation集合与ACTIVE/REVOKED/DISABLED状态。
- `RemoteWitnessMtlsTrustSnapshot`：不可变trust revision与无重复fingerprint的binding tuple。
- `RemoteWitnessMtlsAuthenticator`：从TLS socket读取peer DER并返回Authenticated principal；不接受调用方声明的身份字段。
- `create_remote_witness_mtls_server_context`：TLS 1.2+、服务端证书、受信client CA和CERT_REQUIRED。

| 条件 | 结果 | 含义 |
|---|---|---|
| 无peer certificate / 无效DER | 401 Authentication Error | 不形成principal |
| fingerprint不在snapshot | 401 UNKNOWN_CLIENT_CERTIFICATE | 默认拒绝 |
| binding REVOKED/DISABLED | 401 | 撤销/禁用证书不可用 |
| witness或namespace不在allowlist | 403 WITNESS_NAMESPACE_SCOPE_DENIED | 不越权访问 |
| operation不在allowlist | 403 OPERATION_NOT_PERMITTED | 例如reader不能AdvanceCAS |
| 全部匹配 | Authenticated principal | 进入业务handler |

## 4. TLS集成测试

专项测试使用cryptography生成短期测试CA、服务器证书和多种客户端证书，启动真实的本地TLS socket HTTP server：
- 合法mTLS客户端通过Gateway映射，并使用Round121协议客户端完成GetHead/AdvanceCAS/receipt验证。
- 没有客户端证书或客户端证书由不受信CA签发时，TLS握手失败。
- 受信CA签发但未登记、已撤销证书被Gateway拒绝。
- reader证书可读取但不能AdvanceCAS。
- namespace scope、无效DER和重复fingerprint均失败关闭。
- 使用不匹配的server CA验证客户端拒绝错误服务端身份。
- 故意把客户端的本地principal配置成不同名称，服务器仍只能得到证书fingerprint映射的principal。

**限制：** 测试CA、证书与私钥仅在临时目录生成并在测试结束时删除；本轮trust snapshot是内存参考快照，不是持久化Trust Registry。未实现CRL/OCSP自动刷新、短期证书签发、KMS/HSM、SPIFFE工作负载身份、生产API Gateway部署、Root/Continuity跨故障域或生产审批。测试通过只属于LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## CI验收结果

- 最终测试提交：`ae014eebdeef8cdf34d6a83a22be18b58c453a3c`；[Knowledge Quality Run 46553638106](https://github.com/rexyll/cnc-knowledge/actions/runs/46553638106)两个必需Job均completed/success。
- TAIRMT-001～TAIRMT-012全部矩阵场景覆盖并通过，涉及真实TLS握手、peer fingerprint principal mapping、未知/撤销/不受信客户端、namespace和operation授权，以及端到端Remote Witness receipt。
- 全库1364 tests / 40 skipped；CH12 143/143；CH17离线30/30、failed=0；知识结构/数据质量0 errors/5 warnings；strict knowledge lint 0 errors。
- 结果仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。临时CA和内存trust snapshot没有验证生产PKI、动态撤销、HSM/KMS、独立管理域或生产Gateway。
