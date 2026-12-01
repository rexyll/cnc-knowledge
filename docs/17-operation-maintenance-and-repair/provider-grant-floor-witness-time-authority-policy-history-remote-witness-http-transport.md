# Remote Witness HTTP Transport 与 OpenAPI v1

**任务：** Round122-TAI-17  
**状态：** LOCAL HTTP ADAPTER / OPENAPI CONTRACT / NOT PRODUCTION DEPLOYED

## 1. 目标与范围

本轮将Round121的transport-neutral `RemoteWitnessTransport` 落到标准库HTTP客户端适配器，并提供OpenAPI 3.1契约。覆盖GetHead、AdvanceCAS和GetRequest三条客户端路径；Initialize、GetAudit和GetTrustStatus在OpenAPI中定义完整请求/响应面，服务端实现留待后续集成轮次。

交付：
- `scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_http_transport.py`
- `tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_http_transport.py`
- `resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-remote-witness-http-openapi-v1.json`

## 2. TLS与身份

- 生产URL必须使用HTTPS；构造HTTP adapter时必须提供 `client_certfile`，客户端通过SSLContext加载证书链和私钥，系统默认验证服务端证书；可通过`ca_file`指定受信CA。
- 如需要私有PKI或短期凭证轮换，由上层安全配置负责提供适当CA与证书文件；私钥不进入请求体/头部或日志。
- `principal_id`是现有transport-neutral Protocol的调用参数；HTTP adapter只做本地格式校验，**绝不发送该值**。生产API Gateway必须从TLS peer certificate映射principal，并基于mTLS身份执行RBAC/ABAC。
- 明文HTTP仅允许显式开启、且目标为localhost/loopback的测试；不能用于局域网或生产网络。
- 禁止自动重定向，防止认证请求被转发到另一个authority。

## 3. HTTP映射

Base path：`/v1/witnesses/{witness_id}/namespaces/{namespace_id}`。

| Protocol method | HTTP | 行为 |
|---|---|---|
| `get_head` | `GET /head?challenge_nonce=` | 返回签名receipt envelope与当前record |
| `advance_cas` | `POST /advance-cas` | JSON携带精确base64 envelope、request digest、CAS前置值和nonce |
| `get_request` | `GET /requests/{request_id}?request_digest=&challenge_nonce=` | 对原Request ID做强一致查询 |

Wire response固定为 `receipt_envelope_b64` 与 `record` 两字段；adapter严格检查结构和大小，Ed25519/namespace/epoch/nonce/LINEARIZABLE语义继续由Round121客户端验签层检查。

## 4. 超时、错误与重试边界

- 客户端不自动重放POST。连接失败、超时、502/503/504、重定向、超大响应或POST成功后响应体损坏，都视为 `OUTCOME_UNKNOWN`，交由上层使用原Request ID执行GetRequest。
- GET失败返回Unavailable，不以本地缓存/过期follower读取替代。
- HTTP 409映射CAS/幂等冲突；401/403、404、400/412等协议拒绝不会转换为成功。
- 对POST收到409等明确冲突，不查询或更换request ID；上层读取最新线性一致head再进行决策。

## 5. OpenAPI与测试边界

OpenAPI定义mutualTLS security scheme，且所有operations默认强制该scheme。任何请求schema均不包含`principal_id`。本地测试使用127.0.0.1 ThreadingHTTPServer作为wire harness，身份由测试服务端固定映射；该测试不证明真实TLS握手、证书撤销、RBAC或跨主机Root一致性。

**明确非目标：** 未实现HTTP服务端、生产mTLS Gateway、Root Quorum、独立Continuity Anchor、WORM、HSM/KMS或跨故障域部署。不得将本轮标记为生产上线/生产防回滚。


## CI验收结果

- 最终测试提交：`ae518481ce8c2e0f0f9e4eb12c6f75dd7c38d5c2`；[Knowledge Quality Run 46551444337](https://github.com/rexyll/cnc-knowledge/actions/runs/46551444337)两个必需Job均completed/success。
- TAIRHT-001～TAIRHT-012共12项专项测试通过；全库1354 tests / 40 skipped；CH12数值资源测试143/143。
- Knowledge structure/data quality PASS（0 errors、5 warnings）；strict knowledge lint PASS（0 errors）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- 本轮仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。测试通过loopback HTTP harness执行；未配置或验证真实客户端/服务端mTLS握手、证书撤销、RBAC、远端Root quorum、独立Continuity或生产灾备。
