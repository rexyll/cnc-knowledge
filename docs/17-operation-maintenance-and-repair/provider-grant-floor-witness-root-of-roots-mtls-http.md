# Root-of-Roots mTLS HTTPS Transport Adapter

**任务：** Round129-TAI-24  
**状态：** LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**资产：** ASSET-000132 / KNOW-000068  
**依赖：** Round124 Durable Remote Witness Trust Registry、Round125 mTLS HTTP Gateway、Round128 Root-of-Roots Service Protocol。

## 1. 本轮目标

Round128定义Root-of-Roots transport-neutral service Protocol和receipt verifier，但尚无网络传输入口。Round129新增专用mTLS HTTPS/HTTP/1.1 server和Python HTTP client transport，让调用方通过真实TLS socket向注入的Root-of-Roots service fake发送Initialize、AdvanceCAS、GetHead、GetRequest操作。

本模块是本地传输集成参考实现，不是生产Root-of-Roots服务、真实共识集群或独立信任域。TLS握手/证书授权通过本地SQLite Durable Remote Witness Trust Registry验证；业务Root-of-Roots仍是调用方注入的service，本轮测试用service test double验证路由、请求转发和HTTP错误语义。

## 2. Route scope与业务资源身份

模块：`scripts/spare_parts_provider_grant_floor_witness_root_of_roots_mtls_http.py`

`RootOfRootsHTTPNamespace`明确区分两类namespace：

- **registry_namespace_id：** 简短的Trust Registry scope别名，证书绑定它来表达可访问的HTTP route namespace。
- **namespace_id：** Round128业务资源使用的隔离路径，如`/cnc/migration/isolated/<namespace>/`；它和`witness_id`、`namespace_generation`一起进入Round127 quorum checkpoint与Round128 Root-of-Roots签名记录。

HTTP path包含witness与registry route scope；POST请求体必须包含业务resource三元组，并与Gateway启动配置逐项相等。route alias仅用于证书授权，不可取代业务namespace，也不能由客户端自行选择另一业务路径。这样避免将Round124 Trust Registry的短scope编码限制与Root-of-Roots业务namespace混为一谈。

## 3. mTLS服务端处理顺序

`create_root_of_roots_mtls_http_server`要求TLS server SSLContext、`CERT_REQUIRED`和TLS 1.2或更新版本。服务端只暴露四种业务路由：

| HTTP operation | Route | Trust Registry operation |
|---|---|---|
| Initialize | POST `/initialize` | INITIALIZE |
| AdvanceCAS | POST `/advance-cas` | ADVANCE_CAS |
| GetHead | GET `/head?challenge_nonce=...` | GET_HEAD |
| GetRequest | GET `/requests/{request_id}?request_digest=...&challenge_nonce=...` | GET_REQUEST |

每个请求首先拒绝伪造principal类header，再从已建立的`SSLSocket`读取peer leaf证书，调用`SQLiteRemoteWitnessTrustRegistry.authenticate_tls_socket`。认证和witness/route namespace/operation scope授权通过后，POST才检查Content-Length和解析strict JSON body。身份从TLS peer证书绑定推导，不允许从header/body声明principal。

SQLite Trust Registry对每个请求重新读取并验证，不缓存启动时的旧snapshot。因此注册、撤销、disabled或rotation状态变更对下一条请求立即生效。Trust Registry损坏或不可用时Gateway fail-closed。

## 4. Strict HTTP semantics

Server拒绝：HTTP非TLS模式、无client certificate、Transfer-Encoding、非application/json、缺失/非数字Content-Length、超限body、重复JSON key、非有限JSON常数、重复query参数、未知query字段、未知route、未支持method、principal伪造header/body字段，以及与固定route不匹配的业务namespace/generation。

错误映射包括：401 peer认证失败、403证书scope/操作授权失败、400不合法HTTP/schema、404未知route、405未支持method、409 Root-of-Roots CAS/idempotency冲突、503 Registry或Root-of-Roots unavailable、504 mutation outcome unknown。错误响应不回显request payload、证书内容、私钥或授权材料。

## 5. HTTPS client transport

`HTTPSRootOfRootsTransport`要求HTTPS base URL、CA trust file、client cert/key、正数timeout与bounded response。客户端使用标准TLS server certificate/hostname验证、TLS 1.2+和显式client certificate。它提供四个service-compatible方法，返回原始JSON response（包括签名receipt），不替调用方验证receipt，也不更新RootOfRootsExternalFloor。

POST没有自动retry。遇到连接失败或HTTP 504时，上层必须保留原request ID和canonical request bytes；不能通过创建新request ID规避unknown outcome，应使用GetRequest恢复原请求结果。客户端后续必须继续调用Round128 `verify_root_of_roots_receipt`，以带外trust pin与external floor验证响应签名、nonce和freshness。

## 6. 专项测试与验收

资源矩阵：`ETRM-001～ETRM-015`，ASSET-000132。专项15个测试方法涵盖真实loopback TLS四操作round trip、未知证书、动态撤销/注册、operation scope拒绝、principal header伪造、namespace/generation不匹配、重复JSON/query、超限body、无客户端证书握手拒绝、不支持method/route、content-type和409冲突/no retry。

Knowledge Quality Run [46659881443](https://github.com/rexyll/cnc-knowledge/actions/runs/46659881443)两个必需Job均completed/success；新增15个专项测试方法通过；全库1468 tests / 40 skipped；CH12 143/143；结构/数据质量0 errors、5 warnings；strict knowledge lint 0 errors；CH17离线模拟30/30、failed=0、external_connections=NO、writes=NO。

## 7. 生产差距与禁区

此处TLS CA与leaf证书由临时测试CA生成，Trust Registry是本地SQLite，service使用测试double；本轮只实现HTTP/1.1，不声明HTTP/2。没有生产PKI/CA、真实CRL/OCSP responder、SPIFFE、HSM/KMS、WORM、远端共识、独立备份/管理员域、独立ultimate floor、容量/DoS测试或公网部署。Trust Registry仍可与其备份共同回滚。mTLS只认证通信peer并执行本地注册表scope授权，不能替代Root-of-Roots quorum、receipt验证或外部freshness floor。

本轮没有接入Production Unified schema-v2，不执行Restore/Cutover或业务写入。所有结果只标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## 8.1 Unknown outcome恢复验收补充

ETRM-015让服务test double先持久记录AdvanceCAS原请求，再在HTTP响应返回前模拟ConnectionError。Gateway返回504，transport不自动重放POST；客户端用完全相同的request ID与request digest、另一个challenge nonce调用GetRequest，拿回原COMMITTED结果。该用例验证传输层不会以新request掩盖unknown outcome，也不会在客户端透明重试mutation。

Round129最终CI：[Knowledge Quality Run 46659881443](https://github.com/rexyll/cnc-knowledge/actions/runs/46659881443)，head `393bf2cab0548c4cd36ceb41d26e1feebb007a89`；15/15专项测试通过、全库1468 tests / 40 skipped、CH12 143/143、0结构/数据错误、5 warnings、strict lint 0 errors、CH17离线30/30。
