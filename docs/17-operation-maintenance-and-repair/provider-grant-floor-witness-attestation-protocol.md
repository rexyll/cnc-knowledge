# Provider Grant Floor Witness 签名证明协议 v1

## 1. 目标与范围

Round102定义并实现Witness状态证明的Ed25519认证信封。它补充Round101的SQLite Witness持久化参考状态机：现有Etcd ABORT/FINALIZE proof主要是结构化摘要，尚不能独立证明证明材料由受信Witness signer生成。

本协议只交付独立Python协议模块和契约测试。它**尚未接入**Round101 SQLite Witness的持久化状态转换，也尚未成为Etcd Floor的必需门禁。后续集成必须将实际Witness transition的精确状态读回映射成claims，并在Etcd/Coordinator侧使用预先配置的可信公钥验证，不能从envelope自带材料建立信任。

## 2. 信任与威胁模型

- Witness signer使用与Coordinator command、Provider Receipt不同的Ed25519 key pair。私钥通过进程内依赖注入；本模块不接受或保存私钥文件，不实现KMS/HSM。
- 验证方必须通过独立配置/受控注册表预先固定(witness_id, key_id, public_key, fingerprint, trust_revision)。Attestation envelope只携带signer key ID，不携带可自动建立信任的公钥。
- 签名证明持有已配置私钥的signer对这些claims作出签名，并绑定Witness、namespace、intent、operation、event、sequence、root、phase和revision。
- 签名**不证明**SQLite文件位于独立主机或独立备份故障域；不防止私钥泄漏；不防止拥有私钥的恶意/错误Witness对错误状态签名；也不防止签名数据库、Witness head与密钥材料被整体恢复到旧快照。
- 防止回滚必须继续依赖验证方域外保存的最小可信witness_revision/sequence/root（或不可回滚外部日志/存储）。minimum_witness_revision只是下限比较入口，信任下限本身必须在Witness数据库之外。

## 3. 规范信封

外层Envelope精确包含format、attestation、signature三个字段。format固定为cnc-provider-grant-floor-witness-attestation-envelope-v1；signature精确包含algorithm=Ed25519、key_id和value_base64。

attestation字段集合必须精确等于：
- format：固定cnc-provider-grant-floor-witness-attestation-v1
- witness_id、namespace_id：稳定Witness身份及唯一隔离路径/cnc/migration/isolated/{single-id}/
- intent_id、intent_sha256：不可变提交意图及其规范摘要
- phase：PREPARED、COMMITTED、ABORTED、FINALIZED之一
- previous_sequence、previous_root_sha256、next_sequence、next_root_sha256：前后Witness head，next_sequence必须恰好+1
- operation_id、command_digest_sha256、event_sha256：业务操作、原Coordinator command及规范事件摘要
- witness_revision：Witness状态revision
- head_sequence、head_root_sha256、pending_intent_id：签名时的当前head和pending intent

所有摘要使用小写64位SHA-256十六进制字符串；序号为非负SQLite-safe整数，拒绝bool、浮点数、数字字符串和超界值。namespace必须为唯一隔离路径，不允许生产前缀、嵌套层级或路径穿越。

## 4. Phase/head不变量

| phase | 当前head | pending intent |
|---|---|---|
| PREPARED | previous sequence/root | 当前intent |
| COMMITTED | next sequence/root | 当前intent |
| ABORTED | previous sequence/root | null |
| FINALIZED | next sequence/root | null |

这定义每个签名快照的内部一致性，不表示状态转换能够跳跃。验签方还应把签名的witness_revision与域外已知下限比较。ABORTED与FINALIZED不能混为同一“已结束”状态。

## 5. 签名与摘要算法

- Claims使用RFC 8785 JSON Canonicalization Scheme规范化为UTF-8 bytes。
- 签名输入为域分离常量 cnc-provider-grant-floor-witness-attestation-v1 的NUL结尾字节串与canonical claims连接，使用Ed25519。
- Signature为规范Base64编码的64字节Ed25519 signature。
- Envelope digest为SHA-256(RFC8785(canonical envelope))。不同JSON字段顺序得到同一canonical bytes/digest。
- 验证方按(witness_id,key_id)选择预先受信public key，重算key fingerprint并验签；未知key、错误fingerprint、签名不符或调用上下文不一致均拒绝。

## 6. API和边界

模块scripts/spare_parts_provider_grant_floor_witness_attestation.py提供：
- WitnessAttestationTrustKey：调用方提供的域外可信public key记录；构造对象本身不建立信任。
- sign_witness_attestation(claims, key_id, private_key)：仅对字段完整且phase/head自洽的claims签名。
- verify_witness_attestation(envelope, trust_key, expected_witness_id, expected_namespace, expected_intent_id, expected_phase, minimum_witness_revision)：验签后返回不可变VerifiedWitnessAttestation。
- parse_witness_attestation_envelope()与canonical_witness_attestation_json()：严格解析、拒绝重复键/未知字段并使用RFC8785 canonicalization。

本轮不修改SQLite Witness schema，不保存私钥，不新增线上HTTP API，不改变Etcd Floor原有调用成功条件，不执行真实Etcd/Raft或生产Restore/Cutover。只有后续完成Witness→Etcd proof集成、trust key轮换/撤销和域外最小revision持久化后，attestation才能成为运行时门禁。

## 7. 测试与验收

tests/test_spare_parts_provider_grant_floor_witness_attestation.py覆盖四种phase/head正向样例、claims/signature篡改、未知signer、fingerprint、上下文绑定、最低revision、重复JSON key、未知字段、bool/float整数伪装、namespace隔离、sequence +1、phase一致性和canonical digest稳定性。

**安全说明：** 这些测试只证明本地格式、Ed25519签名及输入校验契约；不证明真实Witness物理隔离、私钥保护、不可回滚checkpoint或跨系统持久事务。
