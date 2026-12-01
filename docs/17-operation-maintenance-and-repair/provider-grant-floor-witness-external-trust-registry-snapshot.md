# External Witness Trust Registry 持久化与签名快照同步

**任务：** Round126-TAI-21  
**状态：** LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**资产：** ASSET-000129 / KNOW-000065

## 1. 目标和职责区分

Round105的`InMemoryExternalTrustRegistry`负责管理Witness Ed25519 attestation signer的公钥信任：初始注册、双签轮换、RETIRING/REVOKED生命周期和attestation验签。它是volatile状态；Round106 SQLite Anchor adapter虽然可以持久化checkpoint，却仍由调用方注入该内存Trust Registry。进程重启后，注册表没有自己的持久审计和可验证副本同步机制。

Round124的`SQLiteRemoteWitnessTrustRegistry`管理的是mTLS客户端证书到principal/Witness/namespace/HTTP operation的映射，两者不是同一注册表，也不能互相替代。本Round新增`SQLiteExternalTrustRegistry`，专门持久化Witness signer public-key trust state，并通过外部发布者签名的完整snapshot在副本之间同步。

该实现只存公钥、fingerprint、状态与审计，不存Witness签名私钥或snapshot publisher私钥。它是本地参考适配器，不是已部署的独立Root、生产PKI、在线多副本共识或生产anti-rollback authority。

## 2. 两种revision语义

本Round修正Round105模型中一个revision语义边界：

| 字段 | 含义 | 推进条件 |
|---|---|---|
| Registry `trust_revision` | 某Witness完整Trust Registry状态的全局单调revision | 初始注册、轮换、撤销等每次管理变更推进 |
| `WitnessAttestationTrustKey.trust_revision` | 单个signer key的登记revision，绑定该公钥生命周期记录 | 仅该key被注册时确定，key仍ACTIVE期间不因其他key状态变动而改变 |
| Anchor checkpoint `trust_revision` | 该namespace已经显式同步确认的Registry全局revision高水位 | 经过Anchor expected revision + checkpoint digest CAS后推进 |

轮换后再撤销旧的RETIRING key，会推进Registry全局revision，但不会改变当前ACTIVE key的登记revision。签名验证必须检查key本身登记revision和ACTIVE状态；Anchor还必须检查全局Registry revision是否已经同步。这样既避免把仍然有效的ACTIVE key误判为过期，也不会跳过对旧key撤销事件的Anchor同步。

Anchor对新的phase执行Prepare前，要求当前Registry全局revision等于该namespace已锚定的revision；key ID/fingerprint必须与Anchor一致，且签名的key enrollment revision必须等于Registry中该key的登记revision。若Registry发生新管理变更，需先完成Anchor trust synchronization。若在pending transition期间发生会使当前签名key失效的轮换或撤销，后续操作保持失败关闭并进入人工对账，不自动切换密钥。

## 3. SQLite存储和事务模型

模块：`scripts/spare_parts_provider_grant_floor_witness_external_trust_registry_sqlite.py`

核心表：

- `trust_meta`：每个Witness当前全局trust revision、active key ID及audit sequence/head。
- `trust_keys`：key ID、公钥DER/raw bytes、SHA-256 fingerprint、key enrollment revision、ACTIVE/RETIRING/REVOKED状态、注册/状态revision和Anchor生效revision。
- `trust_audit`：每次revision对应一个规范JSON事件、previous digest和event digest。

写入过程在`BEGIN IMMEDIATE`事务内重新加载并验证审计链、恢复当前内存状态机、执行CAS/双签/生命周期逻辑、保存公钥与状态、追加哈希链接审计事件并推进meta head。写入或验证失败时回滚。读取也会执行SQLite integrity_check、审计序列/previous digest/event digest/head验证、key fingerprint校验、active pointer与状态对应检查，以及最新事件state digest校验。

SQLite采用WAL、`synchronous=FULL`、busy timeout和0600文件权限；拒绝`:memory:`和数据库路径自身的符号链接。两个适配器实例通过同一文件的SQLite写事务实现单机CAS串行化；不声称跨主机quorum或多副本linearizability。

API保持Round105兼容：

| 方法 | 行为 |
|---|---|
| `register_initial` | 双审批证据和expected revision下登记首个key |
| `rotate` | 验证旧/新key对同一canonical claims双签，新增key并将旧key置为RETIRING |
| `revoke` | 单向撤销指定key并推进Registry revision |
| `revision/get_active/get_record` | 查询当前全局版本、ACTIVE key及完整生命周期记录 |
| `verify_new_attestation` | 只接受ACTIVE signer key并验签 |
| `verify_integrity/audit_events` | 验证持久化审计及状态 |
| `export_snapshot` | 导出由外部publisher key签名的完整公开信任快照 |
| `install_snapshot` | 使用外部publisher pin与minimum revision验证、导入快照 |

`approvers=("admin-a","admin-b")`仍只是模型输入的两个不同标识字符串，不会自行认证真实审批人。生产使用需由独立管理面先认证审批人和双人控制，再调用注册表。

## 4. 签名snapshot格式与复制语义

Snapshot包含：

- Witness identity、Registry全局trust revision及active key pointer；
- 按key ID排序的完整公钥记录和生命周期状态；
- 从revision 1开始的完整audit event history；
- audit head digest和当前binding state digest；
- 独立publisher key ID、publisher公钥fingerprint及Ed25519签名。

Snapshot签名使用版本化domain separation和RFC 8785 canonical JSON。导入端必须通过**外部配置的publisher key ID、公钥和minimum trust revision**验证签名；不能从snapshot自身的公钥或未经验证的响应建立publisher trust。

导入事务遵循以下拒绝规则：

1. Snapshot revision低于外部minimum trust revision：拒绝。
2. Snapshot revision低于本地已接受revision：拒绝回滚。
3. 相同revision但state digest或audit head不同：拒绝分叉。
4. 高版本snapshot未精确包含本地已有audit history前缀：拒绝非前缀合并。
5. Audit序列存在缺口、previous digest断链、event digest/state digest不匹配或key fingerprint错误：拒绝。
6. 精确相同revision和digest的重复安装：幂等返回，不虚增revision。

这是一种完整snapshot安装模型，不是自动多主复制。调用方负责安全传输、重试、版本监控和副本隔离。

## 5. 导入后必须单独同步Anchor

Snapshot复制不会自动使新key在所有Witness namespace上生效。每个Anchor namespace必须使用自己的当前checkpoint：

`expected_anchor_revision + expected_checkpoint_digest`

调用Round105/106的`synchronize_trust` CAS完成信任revision同步。若active key发生变化，其`activation_anchor_revision`必须精确绑定到该namespace的下一Anchor revision。若只是撤销已退休旧key等状态变化、active key/fingerprint未改变，则Anchor推进全局trust revision，但继续保留active key的原始enrollment revision。

在Anchor同步成功前，Prepare拒绝新revision或新key；Anchor不可用、snapshot publisher pin缺失、minimum revision无法外部确认或目标namespace仍有未决pending时，保持fail-closed。多namespace部署必须逐namespace完成同步并核对，不得把某个namespace的成功等同于全局切换完成。

## 6. 测试矩阵

资源：`ETTR-001～ETTR-014`，ASSET-000129。

专项测试覆盖初始注册重启、双签轮换、公钥ID不可复用、撤销、同数据库双实例CAS、key/audit数据篡改、publisher pin和签名校验、snapshot exact replay、minimum revision、回滚/分叉/非前缀拒绝、复制后Anchor CAS同步，以及撤销RETIRING key后ACTIVE key的版本语义。

## 7. 安全、灾备与生产边界

- 这些SQLite实例即便放在不同目录或不同测试数据库中，也不构成不同物理/管理/备份/恢复故障域。
- Snapshot publisher私钥由调用者外部管理；本轮未实现HSM/KMS、双人审批身份认证、mTLS snapshot transport、WORM、在线quorum、跨主机共识或独立Root-of-Roots。
- `minimum_trust_revision`只有由独立受保护控制面提供时才能检测本地数据库/snapshot共同回滚；若minimum pin与snapshot、数据库一起回滚，当前适配器无法自行证明自己仍是最新版本。
- Hash-linked audit/state digest可检测局部篡改、缺口和不一致，不能抵御有权管理员重写整个数据库及完整审计链。
- Snapshot是公钥信任状态副本，不包含Witness事件正文、私钥、Anchor checkpoint、生产批准或业务数据，不能单凭它完成业务恢复。
- 生产部署仍须证明Root/Continuity/Trust Registry分别具有独立管理员、凭据、备份恢复权限和故障域，并完成真实多副本分区/故障转移、线性一致CAS、密钥托管、撤销延迟和灾备恢复演练。

因此，本轮最多标记为`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。


## 8. 最终验收

Knowledge Quality Run [46646825304](https://github.com/rexyll/cnc-knowledge/actions/runs/46646825304) 的两个必需Job均completed/success。18/18新专项测试通过，对应ETTR-001～ETTR-014共14项矩阵场景；全库1418 tests / 40 skipped；CH12数值资源143/143；知识结构/数据质量0 errors、5 warnings；strict knowledge lint 0 errors；CH17离线模拟30/30、failed=0、external_connections=NO、writes=NO。

结果只证明测试环境中的SQLite持久化、签名snapshot校验/导入和本地Anchor CAS行为。没有证明独立管理员或备份故障域、Root quorum、跨主机linearizability、WORM、HSM/KMS或真实publisher认证服务。
