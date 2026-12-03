# Trusted Time Evidence持久化Issuer与mTLS HTTPS Provider

**任务：** Round136-TAI-31  
**状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**资产：** ASSET-000139 / KNOW-000075  
**上游：** Round134 Runtime Operation Context expiry guard；Round135 challenge-bound Trusted Time Evidence协议、Ed25519 verifier与Runtime集成。

## 1. 目标与信任边界

Round135已建立客户端challenge、独立预置Trusted Time Authority pin、nonce/request/scope/audience绑定的签名时间证据，以及每次顶层操作fresh evidence guard。Round136补齐Issuer服务端与mTLS HTTPS Provider参考实现，使Runtime Consumer可通过网络传输取得签名时间证据。

Issuer只能使用构造时显式注入的\`TrustedUtcSource\`。模块本身不调用\`datetime.now\`、\`time.time\`或系统墙上时钟，也不接受调用方在HTTP body中提交时间戳作为fallback。时间声明的物理正确性由TrustedUtcSource的独立来源、管理与硬件环境负责；本轮的deterministic source仅是合成测试fixture。

**状态限定：** Issuer和HTTP adapter均为local-only参考实现。loopback mTLS及软件签名不代表生产可信UTC、生产CA、硬件安全密钥或独立故障域已经部署。

## 2. 核心协议与数据模型

### 2.1 TrustedUtcSource

\`TrustedUtcSource\`是构造Issuer时必须注入的Protocol，接口为\`get_trusted_time(challenge)\`。返回字段严格限定为：

| 字段 | 含义 |
|---|---|
| \`source_id\` | 本地policy允许列表中的时间来源标识 |
| \`quality_level\` | 必须属于配置允许的质量等级 |
| \`trusted_now_utc\` | canonical UTC时间，格式为\`YYYY-MM-DDTHH:MM:SSZ\` |
| \`valid_until_utc\` | 来源证据的UTC有效截止时间 |

Issuer验证字段精确性、source allowlist、quality allowlist、canonical UTC、正向有效窗，并将最终validity window裁剪为\`min(issuer policy, client challenge maximum)\`。source outage、格式错误、过期或质量不合格均fail-closed，且不分配sequence。

### 2.2 SQLiteTrustedTimeEvidenceIssuer

\`SQLiteTrustedTimeEvidenceIssuer\`实现Round135的\`TrustedTimeEvidenceProvider\` Protocol，并公开\`local_only = True\`。Issuer在启动时固定：

- authority ID、epoch、cluster ID、key ID、trust revision；
- Ed25519公钥SHA-256 fingerprint；
- allowed source IDs、allowed quality levels与maximum validity policy。

签名私钥仅由调用方注入的Ed25519对象持有，不序列化到数据库、仓库或HTTP配置。配置pin不匹配、配置行丢失但已有状态、schema版本不兼容时拒绝启动。

SQLite使用文件路径，拒绝\`:memory:\`和URI模式；启用WAL、FULL synchronous、foreign keys和busy timeout。持久化结构如下：

| 表 | 职责 |
|---|---|
| \`trusted_time_issuer_config\` | 固定Issuer身份、公钥指纹和时间来源policy |
| \`trusted_time_issuer_events\` | 保存sequence、request ID、nonce、request digest、challenge、source evidence、原始签名response和previous event digest |
| \`trusted_time_issuer_head\` | 保存当前sequence与event digest投影 |

### 2.3 原子签发与幂等

每个请求按两阶段检查、一个事务提交：

1. 在\`BEGIN IMMEDIATE\`事务中验证configuration和完整历史链，检查request ID/nonce是否已存在；若为完全相同challenge，提交只读事务并返回原始签名response。
2. 若是新challenge，则在事务外调用注入的TrustedUtcSource；source失败不会占用sequence或nonce。
3. 重新进入\`BEGIN IMMEDIATE\`，再次验证configuration/history并重查request ID/nonce，以处理多实例竞争。
4. 使用当前head分配唯一递增sequence，构造challenge-bound evidence并以Ed25519签名。
5. 将source evidence、challenge、签名response、事件摘要/前驱digest和head更新在同一个事务中提交。

同一request ID及同一nonce的完全相同challenge精确重放会返回同一原始签名response；request ID被不同challenge复用、nonce被其他request复用均拒绝。SQLite事务提交是这个单机参考实现的sequence分配线性化点。不同Issuer实例竞争时，不会为同一challenge重复追加事件，也不会产生重复sequence。

启动、读取和签发前都会重新读取所有events，验证sequence连续、event digest、previous digest、challenge/request binding、nonce唯一性、source policy、response与source timestamp binding、Ed25519签名和head一致性。局部篡改、缺口和head错配fail-closed。

## 3. mTLS HTTPS Transport

### 3.1 服务端身份授权

\`create_trusted_time_mtls_http_server\`要求TLS server SSLContext、TLS 1.2或以上，以及\`CERT_REQUIRED\`客户端证书模式。TLS层通过受信CA验证客户端证书链；应用层再计算叶证书DER的SHA-256 fingerprint，并与\`TrustedTimeMtlsClientAuthorizer\`中预配置的fingerprint→client identity映射进行精确比较。

每个client identity绑定：

- client ID；
- leaf certificate SHA-256 fingerprint；
- system ID；
- environment；
- allowed audience集合。

只有证书授权和challenge scope/audience同时匹配，Issuer才会被调用。证书撤销通过从allowlist移除fingerprint生效；证书轮换必须显式安装新fingerprint并移除旧fingerprint。服务端拒绝principal/client/system/environment等身份header，不信任调用方自报身份。

### 3.2 HTTP wire contract

仅开放：

- \`POST /v1/time/evidence\`：接收Round135规范challenge JSON并返回原签名TrustedTimeEvidence。

GET、PUT、DELETE、PATCH返回405；未知路径返回404。服务端限制请求体大小、拒绝Transfer-Encoding与重复JSON key；响应设置\`Cache-Control: no-store\`和\`Pragma: no-cache\`。

服务端错误映射包括：401证书缺失/未知、403 scope/audience拒绝、409 request/nonce冲突、503 TrustedUtcSource或SQLite不可用、500持久化完整性错误、400 challenge/body格式错误。

### 3.3 HTTPS Client Provider

\`HTTPSTrustedTimeEvidenceProvider\`直接实现\`TrustedTimeEvidenceProvider.get_time_evidence(challenge)\`。构造时要求调用方提供启用CA验证、hostname verification和client certificate的SSLContext；最低TLS版本为1.2。客户端不自动重试，网络/握手失败转为\`TrustedTimeEvidenceUnavailable\`，HTTP非成功响应转为明确远端错误。

客户端仍由Round135的\`TrustedTimeEvidenceClient\`持有独立TrustedTimeAuthorityTrustPin，并在收到response后验证authority身份、Ed25519签名、nonce、request ID、scope、audience、sequence和validity window；TLS成功本身不等于时间证据可信。

## 4. Runtime集成

\`TrustPinBundleRuntimeConsumer\`接收由\`TrustedTimeEvidenceClient\`包裹的HTTPS Provider。加载双服务Runtime snapshot时，它先请求fresh challenge-bound time evidence，再以验证后的trusted UTC读取Registry原子snapshot。Runtime每个guarded顶层操作仍会请求新的challenge，不会缓存先前HTTP response作为下一操作时间。

端到端测试覆盖：
1. 使用临时CA、loopback mTLS、SQLite Issuer与HTTPS Provider装载有效双服务Runtime snapshot；
2. TrustedUtcSource故障导致HTTPS 503，Runtime context构建返回不可用；Root-of-Roots与External Floor Authority均不发生调用，Issuer sequence保持不变。

## 5. 验收矩阵与测试映射

资源矩阵为ETTI-001～ETTI-020，逐项映射到35项专项测试（Issuer 21项、mTLS/Runtime 14项）。场景覆盖source injection、禁止host wall clock、canonical UTC、source quality/allowlist/TTL、issuer pin、request/nonce幂等、sequence restart、multi-instance CAS、SQLite path/config/tamper/lock/common rollback、mTLS身份/证书生命周期/scope/audience、TLS peer验证、HTTP error mapping和Runtime零副作用。

**最终验收：** [Knowledge Quality Run 46902174636](https://github.com/rexyll/cnc-knowledge/actions/runs/46902174636)，head \`0ad5ad0628b9a75eaad4974fbc4ccdaa287b6403\`；两个必需Job均completed/success；全库1681 tests / 41 skipped；CH12数值资源Job success；知识结构/数据质量0 errors / 5 warnings；strict knowledge lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。ETTI-001～ETTI-020全部逐项映射到自动化测试。

## 6. 生产限制

- 本轮的TrustedUtcSource由测试fixture确定性提供，不验证真实时间源的物理时钟或PTP/GPS/认证NTP质量。
- SQLite文件、WAL、普通快照和备份处于同一主机/恢复域时，共同恢复为旧状态无法由Issuer自身发现；需独立sequence floor或hardware monotonic root。
- 软件私钥注入仅避免私钥落盘，不提供HSM/KMS保护或密钥分持。
- mTLS测试使用临时测试CA和loopback服务，不代表企业生产CA、吊销基础设施、跨机HA、独立管理员或网络/备份故障域。
- 生产仍需独立时间来源、硬件密钥保护、独立管理/网络/备份故障域、时钟漂移监控、审计与恢复演练。

**完成状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## 7. 多实例Source Sequence顺序与SQLite写锁

跨Issuer实例发放时，必须避免source已经按sequence=1、2给出两份attestation，但Issuer数据库按sequence=2、1的反向顺序提交。若source调用位于数据库写事务外，这种调度在竞态下可能让后提交的sequence=1被正确拒绝，导致并发请求随机失败。

当前实现将TrustedUtcSource.get_trusted_time()纳入同一数据库BEGIN IMMEDIATE写事务：先完整重验历史与request/nonce幂等性，再取得source attestation、检查source sequence严格递增、写入event及head并提交。相同SQLite数据库的多实例因此先取得写事务的一方先调用source，后取得者只能在前一请求提交后取下一source sequence。source不可用或attestation不合格时事务回滚，不分配Issuer sequence或event。

**运行条件：** TrustedUtcSource实现必须为外部请求配置有限连接/读取deadline。该策略会在source请求期间持有SQLite writer reservation；多实例请求在该期间等待至配置的SQLite busy timeout，超时即fail-closed。跨主机共享文件系统仍不构成分布式共识。

**回归测试：** test_two_issuer_instances_allocate_unique_monotonic_sequences在两个Issuer实例并发条件下验证数据库sequence和source sequence都严格递增。


## 8. Round140跨实例并发回归验收

Round140将source取证调用与Issuer event/head提交纳入同一SQLite BEGIN IMMEDIATE写事务，并通过两个Issuer实例并发测试验证source sequence与Issuer sequence单调一致。该回归随全库套件通过 [Knowledge Quality Run 47020711249](https://github.com/rexyll/cnc-knowledge/actions/runs/47020711249)，测试head 3e6302a701d17643f863ddc038bb076b1b1a5962：1784 tests / 41 skipped；两个必需job success；CH12 success；strict knowledge lint 0 errors。该顺序修正要求TrustedUtcSource adapter为外部I/O配置有限deadline；写锁期间其他writer受SQLite busy timeout约束，超时则fail-closed。
