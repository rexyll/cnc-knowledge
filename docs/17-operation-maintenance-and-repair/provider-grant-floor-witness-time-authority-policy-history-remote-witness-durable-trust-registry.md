# Remote Witness Durable Trust Registry 与证书生命周期参考实现

**任务：** Round124-TAI-19  
**状态：** LOCAL SQLITE REFERENCE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION

## 1. 目标与边界

Round123提供了由TLS peer leaf fingerprint映射principal的mTLS认证器，但其TrustSnapshot是启动时装载的内存对象，不能持久化变更，也没有完整的证书轮换/生命周期事务。本轮新增文件型SQLite参考注册表，补充可重启的certificate binding、单调trust revision、CAS管理变更、幂等request ID及哈希链接审计记录。

本模块是面向协议/状态机测试的本地参考实现。它不是生产PKI、CA或证书签发服务；不负责TLS证书链验证，不等于域外独立Trust Registry，也不提供跨主机线性一致性、WORM、HSM/KMS或生产灾备。

## 2. 数据与事务模型

SQLiteRemoteWitnessTrustRegistry保存以下内容：

- 证书：精确leaf DER、SHA-256 fingerprint、principal、Witness/namespace/operation scopes、生命周期状态及revision。
- trust_meta：当前trust revision、audit sequence及audit chain head digest。
- audit_events：每个revision恰好一条事件，包含前序digest和事件digest；bootstrap为revision/sequence 1。
- idempotency_requests：request ID、请求摘要和原始结果，避免管理调用在响应丢失后重复执行。

写操作使用BEGIN IMMEDIATE，并要求调用方提交expected_trust_revision。revision不匹配时拒绝；成功变更在同一SQLite事务内写入证书状态、审计事件、head和幂等结果。相同request ID与相同规范化请求返回原结果；相同ID对应不同请求摘要时拒绝。

SQLite要求文件路径，禁止:memory:和数据库路径本身为符号链接；使用WAL、synchronous=FULL、busy timeout与文件权限限制。读取会执行SQLite完整性检查，并逐条验证审计序列、revision、previous digest、event digest及meta head。任何缺口、分叉、损坏或低于调用方配置的minimum revision均失败关闭。

## 3. 证书生命周期

状态及转换：

| 状态 | 含义 | 认证结果 |
|---|---|---|
| ACTIVE | 已登记且有效 | 继续检查证书期限、TLS链和scope |
| ROTATING | 轮换中的旧证书 | 仅在显式overlap窗口内继续接受 |
| REVOKED | 已撤销或轮换窗口结束 | 拒绝 |
| DISABLED | 管理员禁用 | 拒绝 |

register_certificate从DER自行计算指纹；要求leaf证书具有BasicConstraints CA=false和Client Authentication EKU。TLS链是否由受信CA签发，仍必须由mTLS server SSLContext完成，不能由指纹表代替。

rotate_certificate在一次CAS事务内新增新证书并更新旧证书：overlap为0时立即撤销旧证书；非0时旧证书变为ROTATING，在到期前旧/新证书均可通过，过期后旧证书在动态snapshot中映射为拒绝状态。finalize_rotation在overlap结束后把旧证书正式转为REVOKED。revoke_certificate与disable_certificate立即生效，并各自增加revision。

每次认证从SQLite重新读取并验证当前snapshot，不复用进程启动时的旧trust revision。因而本地单机多个Gateway实例可观察同一文件已提交的变更；这不表示已解决多主机缓存失效、分布式一致性或数据库文件分发问题。

## 4. CRL/OCSP状态刷新与缓存

本轮提供CertificateStatusProvider接口和CertificateStatusCache策略，不内置在线CRL/OCSP客户端。Provider必须自行验证返回证据的签名/签发者链、证书序列号或fingerprint关联、响应者授权与协议约束，然后给出精确fingerprint对应的CertificateStatusEvidence。

缓存只复用仍处于this_update <= now < next_update窗口内的证据，且证据有效期不得超过默认1小时。缓存过期后必须刷新；刷新异常、未来生效、过期、超长有效期、指纹错配、UNKNOWN或REVOKED全部拒绝，不提供stale-while-revalidate或网络故障时放行。只有新鲜GOOD证据允许继续。该策略不代表本轮已连接任何真实CRL分发点或OCSP responder。

TLS证书链校验、证书notBefore/notAfter校验、Trust Registry生命周期状态与外部CRL/OCSP状态是不同检查层；生产部署必须全部完成，不能因fingerprint命中就跳过任一层。

## 5. 防回滚与恢复边界

构造注册表时可从外部配置注入minimum_trust_revision。如果数据库恢复到更低revision，读取和启动校验会失败关闭。该值只有在来自独立保护的单调锚、远端Witness或等效控制面时才具有域外防回滚意义；若调用者与SQLite文件一起恢复该配置，本地实现无法发现共同回滚。

审计hash chain可检测单条/局部记录篡改、缺口和head不一致，但数据库管理员若能同时重写全部事件及meta，或共同恢复内部一致的旧数据库/WAL备份，仍可能重写历史。本轮没有签名审计、外部WORM、独立管理员、异地备份或生产anti-rollback能力。

SQLite文件/WAL备份、恢复、复制与跨主机共享语义尚未作为生产方案验证；禁止把本地测试PASS解释为高可用或灾备验收。

## 6. 主要API

| 方法 | 行为 |
|---|---|
| register_certificate | 验证leaf DER，按expected revision登记ACTIVE binding |
| rotate_certificate | 原子注册新证书并将旧证书撤销或置为限时ROTATING |
| revoke_certificate | 立即撤销并推进revision |
| disable_certificate | 管理性禁用并推进revision |
| finalize_rotation | overlap窗口结束后撤销旧证书 |
| snapshot | 读取最新持久化revision与bindings |
| authenticate_peer_certificate_der | 每次从持久化snapshot鉴权，并可选检查外部CRL/OCSP Provider |
| verify_integrity / audit_events | 核验SQLite与审计链 |

管理方法必须提供管理员principal、expected revision和稳定request ID。管理员principal allowlist及minimum revision由构造参数注入；它们本身不是数据库内自举的信任来源。`actor_principal_id`只是上游身份断言，本模块不会自行验证调用者身份或授权令牌。生产Gateway必须先从受认证的管理面会话/peer identity派生管理员principal，再调用管理API，不能直接接受客户端body中未经认证的principal字符串。

## 7. 测试矩阵与验收

资源矩阵：TAIDTR-001～TAIDTR-018，资产编号ASSET-000127。

专项测试覆盖持久化重启、管理员约束、CAS、幂等与ID复用、轮换重叠窗口、立即撤销、revoke/disable、双实例并发、审计事件及binding/idempotency数据行篡改、TLS socket-like peer DER适配入口（单测stub）、外部minimum revision回滚检测、CRL/OCSP新鲜度/撤销/未知/不可用以及scope拒绝。

CI通过仅可标记为LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。未完成真实CA/PKI接入、OCSP/CRL签名验证Provider、独立域外Trust Registry、HSM/KMS、生产Gateway、远端quorum、外部单调锚/WORM和跨故障域恢复演练。

## CI验收结果

- **实现/测试提交：** `8be0ff23cee8b70f5cd7b82fdae73002b32a7e35`；该提交包含SQLite trust registry与18项专项测试。
- **代码验收：** [Knowledge Quality Run 46612757602](https://github.com/rexyll/cnc-knowledge/actions/runs/46612757602) 两个必需Job均成功。
- **文档/资源验收：** [Knowledge Quality Run 46613050989](https://github.com/rexyll/cnc-knowledge/actions/runs/46613050989) 对归档文档、资源矩阵和索引进行再次验证，两个必需Job均成功；文档归档提交为 `10d881123f1cc49118ac5a9a82b5f5aa54e4bdfc`。
- **专项测试与全库：** TAIDTR-001～TAIDTR-018共18项场景通过；全库1382 tests / 40 skipped；CH12数值资源测试143/143通过。
- **质量：** Knowledge structure/data quality PASS（0 errors、5 warnings）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO；strict knowledge lint PASS（0 errors：22 chapters、231 Markdown、751 internal links、262 entities、240 relationships、428 sources、837 chapter source citations）。
- **边界：** 结果仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。未接真实CRL分发点或OCSP responder；Provider签名/issuer验证尚需生产实现。SQLite、WAL和备份仍在同一管理/恢复域，审计链不能抵御拥有整库改写权限的管理员；minimum revision必须来自独立域外单调锚才能检测共同回滚。无生产Trust Registry、跨主机linearizability、WORM、HSM/KMS、生产Gateway或独立灾备。


**TLS边界补充：** 本轮socket适配测试使用提供`getpeercert(binary_form=True)`的测试stub验证调用路径和peer DER映射；它不替代真实TLS握手或证书链验证。生产调用必须传入已由CERT_REQUIRED `SSLContext`完成客户端证书链验证的TLS socket。
