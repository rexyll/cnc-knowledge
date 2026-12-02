# TrustPinBundle运行时双服务pin原子消费器

**任务：** Round133-TAI-28  
**状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**实体：** KNOW-000072 / ASSET-000136 / REL-000244  
**依赖：** Round131 External Floor Authority typed trust pin与协调器；Round132 Offline Trust Root、TrustPinBundle和SQLiteTrustPinBundleRegistry。

## 1. 问题定义

Round132已能验证并持久化同一bundle中的Root-of-Roots与External Floor Authority两个service pin，并提供运行时有效性检查。但registry当前的get_active_service_pins(trusted_now_utc)只返回字典。实际客户端构造Root服务和Authority typed trust pin时，需要把字段映射成两个不同的数据类型。

如果调用方分别读取两个pin、再分别构造两类client，或先调用active-pin读取、之后再调用get_state读取bundle metadata，就会产生TOCTOU窗口：bundle可能在两次读取间轮换，导致Root pin来自bundle N、Authority pin来自bundle N+1。单个bundle的签名并不自动保护调用方在多次读取后自行拼接的runtime pair。

## 2. 安全目标与不变量

1. 一个RuntimeTrustPinSnapshot必须源自一次SQLite只读事务、一次完整事件链重放和一个current TrustPinBundle。
2. RootOfRootsTrustPin与RootOfRootsExternalFloorAuthorityTrustPin必须从同一个bundle、同一个service pin map创建；调用方不能分别传入。
3. Snapshot绑定bundle sequence/digest、OTR root-set revision/digest、registry scope、issued/not-before/expiry和装载时trusted UTC。
4. Base64公钥必须严格解码后再规范重编码；SHA-256 fingerprint必须与公钥字节匹配；Root和Authority service ID及Ed25519 key fingerprint必须互异。
5. Runtime context只在显式trusted UTC处于bundle有效窗内创建。过期/未生效bundle不能用于新context；历史审计仍可通过registry get_state获取，但不允许作为runtime fallback。
6. 每个新的顶层协调操作开始时重新装载一个context。该次顶层操作内使用固定的完整pair，不允许在过程中分别刷新一边pin。
7. bundle轮换在SQLite事务提交前对读者不可见；读者只能看到旧bundle完整pair或新bundle完整pair。
8. Snapshot/context不代表跨进程、跨主机或跨管理员故障域独立性；local-only registry的共同回滚限制保留。

## 3. Registry原子读取API

在SQLiteTrustPinBundleRegistry增加：

get_active_service_pin_snapshot(trusted_now_utc)

实现约束：
- 只创建一个SQLite连接、只执行一个read transaction。
- 在事务内部调用_assert_configuration并重放完整OTR event chain，验证每个bundle/root transition的digest、签名、sequence和前驱。
- 从同一次重放结果提取current bundle、bundle digest、root-set revision/digest、scope、service pins及validity fields。
- 在同一事务读取一致状态，检查trusted UTC满足not-before和expiry，检查双service roles完整。
- 返回防止调用方混用不同读取结果的整体snapshot payload；不能实现成get_active_service_pins()后再次get_state()。
- SQLite异常、配置丢失、历史链损坏、bundle缺失、scope缺失或时间异常均fail-closed。

原有get_active_service_pins可以保留为兼容入口，但新runtime consumer只调用原子snapshot API。get_state仍用于审计，不代表bundle在当前时间可用于运行时。

## 4. Typed runtime snapshot

新增不可变RuntimeTrustPinSnapshot，包含：
- root_of_roots_pin: RootOfRootsTrustPin
- external_floor_authority_pin: RootOfRootsExternalFloorAuthorityTrustPin
- bundle_sequence、bundle_digest
- root_set_revision、root_set_digest
- system_id、environment
- issued_at_utc、not_before_utc、expires_at_utc
- trusted_now_utc、snapshot_digest

两个typed pin严格映射：

| TrustPinBundle字段 | Root-of-Roots typed pin | External Floor Authority typed pin |
|---|---|---|
| service ID | service_id | authority_id |
| epoch | service_epoch | authority_epoch |
| cluster | cluster_id | cluster_id |
| key ID | key_id | key_id |
| trust revision | trust_revision | trust_revision |
| Ed25519 public key | raw 32-byte public_key | raw 32-byte public_key |

转换步骤：
1. 读取固定role对应的service pin，禁止基于列表顺序推断role。
2. Base64 strict decode，要求长度32字节、再编码结果与输入完全相同。
3. 重新计算SHA-256并与public_key_sha256比较。
4. 构造各自typed pin；不把原始dict透传给Root或Authority verifier。
5. 再次检查service ID及public-key fingerprint不相同。
6. 规范化scope与时间字段，计算snapshot digest，使其绑定两个typed pin的身份、公钥指纹及bundle/root metadata。

## 5. Runtime Consumer与Operation Context

新增TrustPinBundleRuntimeConsumer：
- 构造时固定registry及expected scope，不接受服务响应更新scope。
- load_snapshot(trusted_now_utc)通过一次get_active_service_pin_snapshot创建RuntimeTrustPinSnapshot。
- build_operation_context(root_service, authority, trusted_now_utc)使用同一个RuntimeTrustPinSnapshot同时构建Round131 RootOfRootsExternalFloorCoordinator。禁止传入一新一旧两个独立pin。
- 任何异常均不回退到registry get_state、服务端返回公钥或环境变量中的未验证pin。
- 每个新的顶层操作调用build_operation_context获取新bundle版本；不要跨bundle rotation或expiry长期缓存operation context。

OperationContext在一个顶层协调调用内保持固定的typed pair。若bundle rotation发生于调用期间，正在执行的操作继续使用其captured pair；后续顶层操作必须重新加载已提交的新bundle。若有效期已到，新的context创建失败。生产系统仍需为长时间操作定义最大运行时长和deadline，而不能认为创建context时有效就可以无限期使用。

## 6. 并发与轮换语义

两个进程同时读取、一个进程安装bundle N+1时：
- 读事务先于提交开始：返回N的完整Root/Authority pair及N的metadata。
- 读事务在提交后开始：返回N+1的完整Root/Authority pair及N+1的metadata。
- 不允许返回N的Root pin与N+1的Authority pin，或metadata与pins不属于同一bundle。
- 如果bundle N+1撤销/替换了旧key，新顶层操作只能得到新pair；旧OperationContext不会自动变成新pair，调用方必须重新构造context。
- registry writer CAS失败不影响读者当前已提交snapshot。

## 7. 验收矩阵与当前状态

资源矩阵ETRC-001～ETRC-018共18项，均已映射到18项独立测试方法。最终验收：[Knowledge Quality Run 46885637763](https://github.com/rexyll/cnc-knowledge/actions/runs/46885637763)，head `40b5fd1e57094d77f84a18aa38b063a00f3e79e1`；两个必需Job success；全库1619 tests / 41 skipped；CH12数值资源Job success；知识结构/数据质量0 errors / 5 warnings；strict lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。18项矩阵状态LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

## 8. 生产边界

- Registry事务只保证本地SQLite内部一致性，不提供远端共识/WORM或跨管理员故障域。
- Runtime snapshot是某一时点的bundle版本，不是永不过期的凭证；每次新的顶层操作必须重载并校验trusted UTC。
- 操作中途不得单独替换某一服务pin；若要换版本，应结束/中止当前操作并建立新context。
- 生产仍需独立OTR bootstrap root、离线私钥分持、独立可信时间源、硬件/管理员故障域和恢复演练。
- 不接入Production Unified schema-v2，不连接真实生产PKI/HSM/KMS，不执行机床业务写操作。


## 9. 最终实现与验证

- **Registry API：** `get_active_service_pin_snapshot(trusted_now_utc)`通过一个SQLite只读事务读取current event replay、current bundle、bundle sequence/digest、root-set revision/digest、scope、validity interval和双service pin；不通过两次独立读取拼接版本。
- **Runtime Consumer：** `TrustPinBundleRuntimeConsumer.load_snapshot`只调用一次原子snapshot API；使用固定expected scope将Root与Authority pin转换为各自强类型；严格验证Base64规范编码、32-byte Ed25519 key、SHA-256 fingerprint、service role及双service identity/key分离。
- **不可变上下文：** `RuntimeTrustPinSnapshot`冻结保存两类typed pin、bundle/root metadata、scope和有效期，并校验snapshot digest；`build_operation_context`用同一对象的两个typed pin构建Round131 coordinator。旧context在轮换后保持原captured pair，新顶层操作重新获取bundle。
- **专项用例：** 18项独立测试覆盖ETRC-001～ETRC-018；新增元数据tamper、Registry事件损坏/不可用无fallback、两个不同bundle同时竞争相同event head且runtime reader不观察混合pair。
- **最终CI：** [Knowledge Quality Run 46885637763](https://github.com/rexyll/cnc-knowledge/actions/runs/46885637763)：全库1619 tests / 41 skipped；两项必需Job success；CH12 numerical resource job success；knowledge structure/data 0 errors / 5 warnings；strict lint 0 errors；CH17 offline 30/30。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

**生产限制：** 该实现证明本机SQLite registry事务和客户端双pin组装的原子性，不证明OTR成员密钥已经分持到独立管理员/硬件/备份故障域。仍需独立bootstrap root set、可信时间源和生产密钥治理。
