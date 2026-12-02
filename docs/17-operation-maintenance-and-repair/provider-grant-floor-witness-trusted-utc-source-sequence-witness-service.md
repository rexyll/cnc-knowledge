# TrustedUtcSource序列Witness持久化服务与mTLS远程接口（Round139-TAI-34）

## 1. 目标

Round138定义了TrustedUtcSource sequence checkpoint witness的transport-neutral Protocol和Anchored Issuer wrapper，但只提供进程内存fake。进程结束或对象重建后，内存head与request-id幂等表都会丢失，不能作为持久化Witness服务。

Round139新增三层参考实现：

1. SQLite durable store：持久化Witness namespace、单调record chain、CAS head和request-id幂等记录。
2. HTTPS/mTLS service：通过TLS peer证书链和叶证书SHA-256 fingerprint认证客户端，再用显式namespace/operation allowlist授权。
3. HTTPS/mTLS client：实现Round138的TrustedUtcSourceSequenceCheckpointWitness Protocol；对服务端返回的Witness record执行nonce-bound Ed25519 receipt验签，receipt public key必须由部署侧out-of-band pin。

原有AnchoredTrustedTimeEvidenceIssuer可直接接收该HTTP client，不需要修改Round138的调用顺序。

## 2. SQLite持久化模型

实现：scripts/spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness_service.py中的SQLiteTrustedUtcSourceSequenceCheckpointWitness。

SQLite只保存public key、key ID和fingerprint，不保存Witness Ed25519 private key。Private key由service启动时从受控secret source注入；客户端的public-key pin由独立部署配置预先提供，不允许通过首次HTTPS响应TOFU学习。

Schema v1包含：

- witness_config：单例Witness ID、attestation key ID、公钥和SHA-256；触发器禁止修改/删除。
- witness_namespaces：每个namespace的当前Witness sequence和record digest head。
- witness_records：BOOTSTRAP/ADVANCE append-only记录，按namespace/sequence唯一。
- witness_requests：namespace/request ID到request digest和record sequence的幂等索引。

每次写操作使用BEGIN IMMEDIATE获取SQLite writer reservation，在一个事务内执行：

1. 校验database schema/application ID和Pinned signer identity；
2. 完整重放并验证当前namespace的记录链、previous digest、Issuer/source双链前驱、request索引和head；
3. 查找request ID；同request digest精确返回旧记录，payload不同则冲突；
4. 对expected witness sequence与expected record digest执行CAS；
5. append record/request index并推进namespace head；
6. COMMIT后再返回结果。

SQLite采用WAL、synchronous=FULL、foreign keys和busy timeout。记录/请求/config使用append-only或pinned triggers；head是可变索引，但每次读取/写入均必须与完整append-only record chain一致。

## 3. mTLS服务端与客户端

服务端入口：
- 工厂：create_trusted_utc_source_sequence_witness_mtls_http_server
- 路径：POST /v1/witness/sequence
- 操作：read、initialize、advance
- HTTP methods：除POST外均拒绝
- request JSON：RFC8785 canonical object；严格字段集合；拒绝duplicate keys、transfer-encoding、缺失/超长Content-Length和非canonical body。
- 不接受client-id、witness-id、namespace-id或principal身份Header。客户端身份来自TLS peer leaf certificate fingerprint。
- TrustedUtcSourceSequenceWitnessMtlsClientIdentity将client ID、fingerprint、Witness ID、namespace allowlist和operation allowlist绑定在一起。

每个成功响应是Ed25519签名receipt，绑定Witness ID、key ID、namespace、operation、客户端本次请求的256-bit随机nonce及record（或空namespace的null record）。客户端必须同时验证：

1. TLS服务端证书链及hostname；
2. 响应字段集合、Witness/key/namespace/operation与本次request nonce；
3. receipt的canonical Base64和Ed25519签名；
4. record digest、checkpoint digest和record结构。

客户端public key必须由独立控制面预置；receipt签名不是生产HSM证明。客户端不自动重试网络请求，避免改变request语义。未知提交结果使用同一稳定Witness request ID由调用方幂等恢复。

## 4. 参考部署方式

服务应部署在与Issuer不同的主机/管理账户/备份域，SQLite数据库置于该服务独占的本地持久磁盘；mTLS server certificate、client CA、client fingerprint allowlist、Witness signing private key和客户端out-of-band public-key pin均通过部署侧secret/config管理。

启动时应显式设置：
- witness ID与不可复用的attestation key ID；
- Witness SQLite database路径；
- 注入的Ed25519 private key；
- TLS server certificate/private key；
- 仅信任指定client CA的server SSLContext（CERT_REQUIRED、TLS 1.2或更高）；
- 每个client的leaf fingerprint、namespace allowlist及read/initialize/advance权限。

客户端配置：
- HTTPS base URL；
- 验证server certificate chain和hostname的client SSLContext；
- client certificate/private key；
- 经out-of-band渠道获取的Witness ID、attestation key ID和32-byte Ed25519 public key。

Bootstrap仍然必须由运维控制面显式执行；不得因数据库为空、备份恢复或服务重建而自动创建新Genesis。Signer key、Witness ID或schema版本变化必须fail-closed，另行执行经过批准的身份轮换/迁移。

## 5. 恢复、并发和失败语义

- 同一个SQLite数据库的多个进程/实例通过BEGIN IMMEDIATE与head CAS竞争，只有一个不同request的并发advance可成功；精确request replay返回既有结果。
- 服务在commit后、响应返回前崩溃时，数据库记录已经提交；客户端收到transport unavailable，原request ID重试会读回同一记录。
- 如果service在write之前失败，head不变。
- 如果数据库schema/config/key pin或历史链损坏，服务拒绝读取和写入，不创建新namespace。
- Witness response loss不触发新的Issuer/source序列分配；由Round138 Anchored wrapper的稳定catch-up request ID恢复。
- 如果Witness数据库本身被旧快照恢复，Witness自身也可能被回滚。本轮没有Witness的更高层独立恢复根，不能宣称已经解决Witness自身的共同快照回滚。

## 6. 安全边界

这是可运行的持久化SQLite + loopback mTLS合成参考服务，不是分布式共识系统，也不是自动具备独立故障域的生产服务。

SQLite的线性化CAS仅覆盖单一数据库文件/支持SQLite锁语义的本地文件系统；不应把SQLite WAL放在不支持其锁/同步语义的共享网络文件系统上，也不应把多个跨主机实例直接指向同一个普通网络盘。

本轮CI只验证本机loopback mTLS、证书指纹授权、签名receipt、SQLite重启、进程级并发、响应丢失和Anchored Issuer集成。未验证真实异地部署、跨主机故障切换、生产CA、HSM/KMS、WORM、独立管理员/备份域、恶意管理员恢复或Witness自身的anti-rollback。

生产仍需独立运行的持久化服务、存储级防回滚、最小权限管理员、可审计key rotation、独立备份/恢复演练、监控和更高层out-of-band root。source signature仍不证明物理UTC时钟真实。

## 7. 测试矩阵

资源矩阵：resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-trusted-utc-source-sequence-witness-service-v1.csv。

ETSR-001～ETSR-020覆盖WAL/FULL/schema/config pin、restart durable replay、append-only tamper detection、完整链与head验证、Genesis/namespace isolation、idempotency与request conflict、BEGIN IMMEDIATE CAS、cross-instance race、commit-response loss、signer drift、mTLS证书认证、namespace/operation授权、身份Header拒绝、POST-only、Ed25519 pinned receipt、nonce binding、TLS server-chain验证和Anchored remote Issuer集成。

## 8. 交付状态

实现与验收状态以CH17 TaskPlan 6.25、当日TaskHistory及CI实际head为准。通过loopback测试只标注LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
