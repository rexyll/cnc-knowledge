# Provider Grant Floor Witness 签名证明协议 v1

## 1. 目标与范围

Round102定义并实现Witness状态证明的Ed25519认证信封，补充Round101中ABORT/FINALIZE proof主要由结构化摘要构成、无法由独立验证方认证签名来源的缺口。

本协议只交付独立Python协议模块和契约测试。它尚未接入Round101 SQLite Witness持久化状态转换，也尚未成为Etcd Floor的必需门禁。后续集成必须将实际Witness transition的精确状态读回映射成claims，并由Etcd/Coordinator侧的预配置可信公钥验证；不能由envelope自带材料建立信任。

## 2. 信任与威胁模型

- Witness signer使用与Coordinator command、Provider Receipt不同的Ed25519 key pair。私钥通过进程内依赖注入；本模块不接受/保存私钥文件，不实现KMS/HSM。
- 验证方通过独立配置/受控注册表预先固定witness_id、key_id、public_key、fingerprint和trust_revision。Envelope只携带signer key ID，不携带可自动建立信任的公钥。
- 签名证明持有已配置私钥的signer对claims签名，并绑定Witness、namespace、intent、operation、event、sequence、root、phase和revision。
- 签名不证明SQLite文件位于独立主机或独立备份故障域；不防止私钥泄漏、恶意/错误签名者或签名数据库/Witness head一起恢复旧快照。
- 防止回滚仍需验证方在Witness数据库之外保存最小可信witness_revision、sequence或root。本协议minimum_witness_revision只是比较入口，信任下限本身必须域外保存。

## 3. 规范信封

外层Envelope精确包含format、attestation、signature三个字段。format固定为cnc-provider-grant-floor-witness-attestation-envelope-v1；signature精确包含algorithm=Ed25519、key_id和value_base64。

attestation字段集合精确包括：format、witness_id、namespace_id、intent_id、intent_sha256、phase、previous_sequence、previous_root_sha256、next_sequence、next_root_sha256、operation_id、command_digest_sha256、event_sha256、witness_revision、head_sequence、head_root_sha256、pending_intent_id。operation_id和command_digest_sha256允许为null（例如管理员密钥注册事件没有Coordinator命令），其他摘要和身份按各字段约束验证；拒绝未知/缺失字段、重复JSON key、非法隔离namespace和不规范摘要。

所有摘要使用小写64位SHA-256十六进制字符串；序号是非负SQLite-safe整数，拒绝bool、浮点数、数字字符串和超界值。namespace必须是唯一隔离路径/cnc/migration/isolated/{single-id}/，不允许生产前缀、嵌套层级或路径穿越。

## 4. Phase/head不变量

| phase | 当前head | pending intent |
|---|---|---|
| PREPARED | previous sequence/root | 当前intent |
| COMMITTED | next sequence/root | 当前intent |
| ABORTED | previous sequence/root | null |
| FINALIZED | next sequence/root | null |

该矩阵定义每个签名快照的内部一致性，不表示状态转换能够跳跃。验签方还应把签名witness_revision与域外已知下限比较。ABORTED与FINALIZED不能混为同一“已结束”状态。

## 5. 签名与摘要算法

- Claims使用RFC 8785 JSON Canonicalization Scheme规范化为UTF-8 bytes。
- 签名输入为域分离常量的NUL结尾字节串、ASCII编码的key_id、点分隔符及RFC 8785 canonical claims连接，使用Ed25519；key_id本身也受签名保护，不能只替换Envelope元数据。
- Signature为规范Base64编码的64字节Ed25519 signature。
- Envelope digest为SHA-256(RFC8785(canonical envelope))；不同JSON字段顺序得到相同canonical bytes/digest。
- 验证方按(witness_id,key_id)选择预先受信public key，重算key fingerprint并验签。未知key、错误fingerprint、签名不符或调用上下文不一致均拒绝。

## 6. API和边界

模块scripts/spare_parts_provider_grant_floor_witness_attestation.py提供：
- WitnessAttestationTrustKey：调用方提供的域外可信public key记录；构造对象本身不建立信任。
- sign_witness_attestation：只对字段完整且phase/head自洽的claims签名。
- verify_witness_attestation：校验签名、trust key、expected witness/namespace/intent/phase和minimum witness revision，返回不可变VerifiedWitnessAttestation。
- parse_witness_attestation_envelope及canonical_witness_attestation_json：严格解析、拒绝重复键/未知字段并使用RFC8785 canonicalization。

本轮不修改SQLite Witness schema、不保存私钥、不新增线上HTTP API、不改变Etcd Floor原有调用成功条件，也不执行真实Etcd/Raft或生产Restore/Cutover。只有后续完成Witness→Etcd proof集成、trust key轮换/撤销和域外最小revision持久化后，attestation才能成为运行时门禁。

## 7. 测试与验收

专项测试覆盖四种phase/head正向样例、claims/signature篡改、未知signer、fingerprint、上下文绑定、最低revision、重复JSON key、未知字段、bool/float整数伪装、namespace隔离、sequence +1、phase一致性和canonical digest稳定性。

这些测试只证明本地格式、Ed25519签名及输入校验契约；不证明真实Witness物理隔离、私钥保护、不可回滚checkpoint或跨系统持久事务。


## 8. Round103 状态机集成补充

Round103将本协议接入SQLite Witness和Etcd strict-witness：Witness状态转换与签名Envelope在同一SQLite事务内提交，签名失败则整个状态转换回滚；Etcd强制模式使用域外TrustKey验证每个phase，并在启动时审核完整phase历史、revision单调性和最后签名revision与当前head的一致性。

管理员trust-key注册事件可能没有operation_id或Coordinator command digest，因此这两个claims字段允许明确为null；event、intent、namespace、head、phase仍必填且受签名保护。详细边界见[Etcd Strict-Witness集成说明](provider-grant-floor-witness-etcd-signed-attestation-integration.md)。