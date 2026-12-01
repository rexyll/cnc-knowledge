# Remote Witness mTLS HTTP Gateway 服务端参考实现

**任务：** Round125-TAI-20  
**状态：** LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION

## 1. 目标与实现边界

Round122建立了HTTP v1客户端wire adapter，Round123建立了基于TLS peer leaf fingerprint的身份映射，Round124增加了SQLite持久化Trust Registry。此前三部分没有形成一个由真实TLS socket驱动的服务端入口。本专题新增本地HTTPS Gateway，将三者接合：每个请求从已完成TLS握手的socket读取客户端leaf DER，通过SQLite Trust Registry的最新状态执行认证和Witness/namespace/operation授权，然后才调用注入的Witness service。

Gateway是协议和集成测试参考实现，不是生产Remote Witness服务。它不会启动Root quorum、Continuity Anchor、WORM或生产信任管理服务，也不包含CA签发服务、PKI路径构建器或真实CRL/OCSP客户端。

## 2. HTTPS监听与身份来源

入口函数：

`create_remote_witness_mtls_http_gateway_server(address, namespace, service, trust_registry, server_ssl_context, ...)`

传入的server SSLContext必须使用`PROTOCOL_TLS_SERVER`、TLS 1.2或更新版本，并设置`CERT_REQUIRED`。监听socket在返回前由该Context包装；因此普通HTTP连接不属于该服务的支持模式。

HTTP handler不接受客户端提供的principal。每个受支持请求均调用：

`trust_registry.authenticate_tls_socket(self.connection, witness_id=..., namespace_id=..., operation=...)`

该方法从已建立TLS socket取出peer leaf DER，检查leaf用途和有效期、计算SHA-256 fingerprint、重新读取并验证持久化Trust Registry、检查证书状态及scope，返回经过本地注册表授权的principal。即使同一Gateway进程长期运行，也不缓存旧TrustSnapshot，因此注册、撤销、禁用或轮换提交后，下一个新请求会看到最新revision。

TLS握手中的客户端CA链验证由server SSLContext完成；SQLite Registry中的fingerprint绑定不能替代TLS证书链验证。可选的`CertificateStatusProvider`可用于CRL/OCSP状态证据；若注入Provider，则Round124的缓存仅接受有效期内的新鲜GOOD，撤销、未知、过期或Provider异常拒绝。当前项目没有配置真实Provider或连接真实Responder。

## 3. HTTP v1路由与请求语义

仅开放与Round122客户端适配器一致的三条路由：

| 方法与路径 | 授权操作 | 行为 |
|---|---|---|
| GET `/v1/witnesses/{witness_id}/namespaces/{namespace_id}/head` | GET_HEAD | 返回签名服务回执及当前记录 |
| GET `.../requests/{request_id}` | GET_REQUEST | 按request ID与request digest查询原结果 |
| POST `.../advance-cas` | ADVANCE_CAS | 提交已规范化、绑定request ID与CAS上下文的请求 |

GET请求必须提供唯一且非空的`challenge_nonce`；GetRequest还必须提供`request_digest`。POST仅接受`application/json`和Round122定义的精确字段集合：`request_id`、`request_digest`、`request_payload`、`expected_sequence`、`expected_record_digest`、`record_digest`、`envelope_b64`、`challenge_nonce`。拒绝重复JSON key、未知字段、principal字段、非对象payload、无效base64、超限body及不支持的Transfer-Encoding。

服务端在解析POST业务body之前先完成peer身份认证与授权；错误身份、授权或注册表完整性异常不会调用Witness service。请求大小有可配置上限，硬范围为1 KiB至1 MiB；默认64 KiB。错误响应不回显证书、密钥、请求payload或敏感身份材料。

## 4. 错误映射

| 条件 | HTTP状态 | 处理原则 |
|---|---:|---|
| 未知、撤销、禁用或无效peer证书 | 401 | 不调用业务service |
| Witness/namespace/operation scope拒绝 | 403 | 不调用业务service |
| 非法path/query/JSON/字段或方法 | 400/404/405 | 拒绝歧义输入 |
| CAS冲突或request ID冲突 | 409 | 不自动重试mutation |
| POST结果未知 | 504 | 客户端只能按原request ID执行GetRequest恢复 |
| Registry损坏、审计链异常或存储不可用 | 503 | fail-closed |
| 未预期服务端异常 | 500 | 返回通用错误，不泄露内部异常 |

## 5. 身份管理与安全控制

本Gateway没有Trust Registry管理API。证书登记、轮换、撤销、禁用及minimum revision调整必须通过受控的带外管理流程调用Round124注册表接口；不得通过HTTP body/header传入管理员principal。注册表管理principal allowlist仍是由部署方配置的外部信任输入。

Gateway拒绝常见principal类伪造请求头，也要求POST使用精确schema；principal始终从TLS peer证书绑定推导。服务端对每个请求执行scope授权，以防某证书对一个Witness/namespace的授权被错误复用于另一个目标。

## 6. 测试矩阵

资源矩阵：`TAIMHG-001～TAIMHG-012`，资产编号ASSET-000128。

测试使用临时本地CA，分别生成服务端和客户端证书，并在loopback上运行真实TLS握手与HTTP请求。用例覆盖有效客户端、未知证书、动态撤销/注册、scope拒绝、身份伪造字段、path/query歧义、重复JSON字段、body大小、POST unknown outcome恢复、Registry局部篡改和管理路由不可用。

本地TLS集成测试并不等于公网部署、生产PKI运营或生产安全验收。测试CA与私钥仅写入临时目录并在测试结束后清理。

## 7. 生产化缺口与回滚边界

- 服务实例、Witness service、Root、Continuity与Registry当前没有真实生产部署；Round125使用Round121内存Fake作为注入业务service。
- Round124 Registry是本机SQLite/WAL，仍与其备份处于同一主机和管理域。审计链可检测局部篡改，但不能抵御有权限者重写全部数据库状态。
- minimum trust revision只有从独立单调锚注入时才具备共同回滚检测价值；若配置与数据库一起回滚，本地Gateway无法自行识别。
- 本轮没有真实CRL分发点/OCSP responder、Provider签名与issuer验证实现、SPIFFE、HSM/KMS、WORM、跨主机线性一致服务、Root quorum或独立Continuity故障域。
- 需要生产使用时，必须另行完成威胁建模、密钥托管、双人管理、独立故障域、容量与DoS控制、可观测性、备份恢复演练、证书状态服务、部署加固和正式安全评审；本地CI不能替代这些工作。

因此，所有本轮结果最多标记为`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。


## 8. 最终验收记录

Knowledge Quality Run [46623958320](https://github.com/rexyll/cnc-knowledge/actions/runs/46623958320) 的两个必需Job均completed/success。全库单元测试1400 passed / 40 skipped；CH12数值资源测试143/143；知识结构/数据质量检查0 errors、5 warnings；严格知识校验0 errors；CH17离线模拟30/30、failed=0、external_connections=NO、writes=NO。Gateway专项测试共18个测试方法通过，覆盖TAIMHG-001～012十二个矩阵场景。

该结果只证明本地临时CA、loopback TLS listener、SQLite注册表与注入Fake的组合通过自动化测试。它不构成生产部署、独立信任域或生产PKI安全评估。
