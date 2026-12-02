# TrustedUtcSource独立签名证据与持久化Sequence防重放

**任务：** Round137-TAI-32  
**状态：** IN_PROGRESS（协议与验收规划阶段）  
**资产：** ASSET-000140 / KNOW-000076  
**上游：** Round135 challenge-bound Trusted Time Evidence；Round136 SQLite Issuer、mTLS HTTPS Provider与Runtime Consumer集成。

## 1. 问题定义

Round136的Issuer从注入式\`TrustedUtcSource\`取得source ID、quality、trusted UTC与valid-until mapping。Issuer按allowlist和格式检查这些字段，并以自己的Ed25519 key对外签名。但该外层签名只证明Issuer签署了所收到的数据；它没有独立验证上游source是否真的对本次client challenge声明该时间，也没有验证source自身identity、公钥pin或来源序列。

Round137在source与Issuer之间加上一层独立的challenge-bound Ed25519 attestation，使Issuer不再把普通mapping当作已认证时间来源。

## 2. 信任模型

### 2.1 TrustedUtcSourceTrustPin

客户端部署配置/独立bootstrap渠道显式提供source pin，绑定source ID、authority ID、authority epoch、cluster ID、key ID、trust revision、Ed25519 raw public key与SHA-256 fingerprint。Pin不从Issuer数据库、HTTPS响应、source attestation或mTLS peer动态学习；不使用TOFU。

单source pin是本轮明确的local-only参考范围。更换source key/source identity需要显式trust revision或epoch升级，并通过外部配置流程重新pin。

### 2.2 TrustedUtcSourceChallenge

Issuer为每次新时间请求构造source challenge，至少包含Issuer request identity、client challenge request ID与nonce、system ID/environment、audience、maximum validity seconds及fresh source challenge nonce（至少256-bit随机数）。

Source attestation必须对完整challenge签名，不能从一个system/environment/audience或request/nonce复制到另一个操作。

### 2.3 Signed source evidence

规范证据字段包括format、source ID、authority identity/epoch/cluster/key/trust revision、Issuer request identity、client challenge request ID/nonce、source challenge nonce、system/environment/audience、source sequence、quality level、canonical trusted UTC、valid-until UTC和signature_base64。

签名域与Round135外层TrustedTimeEvidence分离，采用RFC8785 canonical JSON。Verifier严格检查字段集合、Base64规范性、公钥长度、Ed25519签名、pin identity/revision、challenge绑定、UTC canonicality和有效窗。

## 3. Source sequence high-water

Source sequence和Round136 Issuer evidence sequence是两个独立计数器。Source sequence由上游签名source分配；Issuer sequence由SQLite Issuer在BEGIN IMMEDIATE事务内分配。Source sequence允许因其他consumer使用而跳号，但必须严格高于当前pinned source的持久化floor；重复/倒退一律拒绝。

精确重放相同原始client challenge时返回原始Issuer签名response和原始source attestation记录，不再次调用source、不重复消费sequence。Issuer历史event保存source evidence和source sequence；启动和每次读写都会从头重验source签名、challenge binding、source sequence严格递增、outer response binding、event chain与head。

## 4. Issuer持久化及兼容策略

Round137提升SQLite schema version，新增固定source trust pin配置与source sequence high-water验证。Source attestation验证必须发生在Issuer sequence分配之前；source sequence floor、Issuer sequence、raw source evidence、outer signed response、event record和head在同一个BEGIN IMMEDIATE事务中提交。

**Round136 v1数据库不能静默升级。** 旧事件没有上游source签名，无法在迁移时追溯补签。V1数据库应被新Issuer拒绝，并进入显式legacy archive/rebootstrap流程：
1. 保留旧数据库和原签名receipt作为legacy-unattested审计材料；
2. 不修改旧记录、不伪造source签名、不把旧source mapping标记成已认证；
3. 创建新的v2数据库；
4. 以独立source pin和新的service epoch/trust revision或service identity重新bootstrap；
5. 由外部控制面明确决定新source sequence floor与业务切换点。

## 5. 安全失败路径

Source pin缺失、identity/key/revision不匹配、签名错误、非canonical Base64、challenge mismatch、scope/audience错配、source sequence重复/回退、timestamp非canonical、validity window过期/非正、quality不满足policy、source outage或历史链损坏，均必须在Issuer sequence分配前fail-closed。

Source签名只证明受信key对本次challenge声明了时间与质量字段；不证明source物理时钟真实。若source key和物理时间源被攻陷，客户端nonce并不能修复时钟正确性。

## 6. 验收矩阵

ETSA-001～ETSA-020覆盖source trust pin、challenge、nonce、scope/audience、签名、canonical UTC、quality/TTL、source sequence high-water、replay、并发事务、历史签名校验、v1 DB fail-closed和共同快照回滚边界。当前所有ETSA场景为NOT_RUN；Round137实现和CI完成前不得标为通过。

## 7. 生产限制

本轮计划的signed source fixture与软件Ed25519 key仅用于local-only protocol conformance。生产仍需独立运营的可信时间source、硬件保护签名key、密钥轮换/撤销、独立网络/管理/备份域、source clock drift监测、审计和higher-level out-of-band time root。未经生产验证，不得将本地验收描述为可信UTC生产认证。
