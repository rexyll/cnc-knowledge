# Provider Grant Floor Witness Ed25519 Attestation — Etcd Strict-Witness 集成（Round 103）

## 1. 目标与边界

Round102定义了Witness Attestation v1格式。本轮把签名证明接入SQLite Witness状态机，并要求Etcd-native Floor strict-witness模式逐阶段验签、启动审核历史。

本轮仍是本地参考实现：SQLite Witness文件与Etcd InMemoryEtcdV3Client契约Fake，不代表独立生产故障域、Etcd Raft/quorum或生产迁移已经完成。

## 2. Signer配置与密钥边界

SQLiteProviderGrantFloorWitnessAuthority支持witness_id、attestation_key_id、attestation_signing_key三个可选构造参数。三者必须同时提供。private key可以是Ed25519PrivateKey对象或32字节raw private key，只驻留进程内，不写入SQLite。

首次开启签名时，Witness数据库固定单个Signer identity：witness_id、key_id、公钥SHA-256 fingerprint和trust revision。应用层不能更换Signer；SQLite触发器阻止Signer identity的普通UPDATE/DELETE。当前trust revision固定为1，尚无轮换/撤销状态机。

## 3. Witness表与原子性

新增witness_signer_identity与witness_attestations两张表。前者固定Signer身份，不保存private key；后者按namespace、intent、phase唯一保存witness_revision、canonical envelope JSON、envelope SHA-256及创建时间，并有UPDATE/DELETE拒绝触发器。

PREPARE、COMMIT、ABORT、FINALIZE过程先在BEGIN IMMEDIATE事务内推进原Witness namespace head/intent，再根据事务内修改后的真实head和revision构造claims、生成Ed25519签名并写入witness_attestations，最后一起提交。签名或插入失败，业务状态和attestation整体rollback。完整Envelope在读取时重新检查canonical encoding及SHA-256。

四阶段phase/head约束沿用Round102：PREPARED对应previous head且pending指向当前intent；COMMITTED对应next head且pending仍指向当前intent；ABORTED保留previous head且pending为null；FINALIZED对应next head且pending为null。

## 4. Etcd强制验签模式

EtcdProviderGrantFloorAuthority新增require_signed_witness_attestations和witness_attestation_trust_key。强制模式必须同时启用require_witness、提供签名Witness authority与域外TrustKey。Etcd构造器比较外部TrustKey的witness_id/key_id/public fingerprint/trust revision与SQLite pinned signer identity；缺少TrustKey、Witness未配置Signer或key mismatch均在业务写入前拒绝。

每个_witness_prepare、_witness_commit、_witness_abort、_witness_finalize完成后都读取对应phase envelope，按预先固定的外部TrustKey验签，并绑定namespace、intent、phase以及immutable intent字段（intent digest、operation ID、command digest、event digest、previous/next sequence/root）。Unknown Outcome只有原intent精确读回成功后才进一步验签，不会因签名检查失败而返回成功。

## 5. 启动历史审核

强制模式构造Etcd Floor时审核namespace全部Witness intent：PREPARED应有且只有PREPARED；COMMITTED应有PREPARED + COMMITTED；ABORTED应有PREPARED + ABORTED；FINALIZED应有PREPARED + COMMITTED + FINALIZED。所有Envelope需通过外部TrustKey验签并精确匹配immutable intent。Attestation revision按namespace排序后必须严格单调；总数必须与intent生命周期预期phase数一致；最后一条attestation revision必须等于当前Witness namespace head revision。unsigned历史、缺失phase、额外phase、digest/身份不匹配、非单调revision或head revision不等均fail-closed。

## 6. 管理事件与nullable claims

Coordinator/Provider trust key注册等管理员事件可能没有业务operation ID或Coordinator signed command。Round102 claims中的operation_id和command_digest_sha256因此允许明确为null；若非null则仍需满足身份/摘要格式。event_sha256、intent、namespace、前后head、phase和Witness signer identity始终必填且受签名覆盖。这样不会为没有发生的Coordinator command伪造digest。

## 7. 测试和验收

集成测试使用独立SQLite文件、独立Ed25519 Witness signer与外部TrustKey，并保留Etcd InMemory契约Fake。测试覆盖全部Witness阶段签名、启动phase链和head revision审核、缺失/错误TrustKey、拒绝unsigned Witness、tampered envelope及digest mismatch检测、Signer identity不可静默替换，以及原有lost-response、COMMIT/ABORT仲裁、restart recovery和pending fail-closed行为。

最终CI：Knowledge Quality Run 46244437063；全库834项运行、40项跳过、794项通过；CH12 143项通过；lint 0 errors / 5 warnings；结构/data 0 errors；CH17 offline simulation 30项、failed=0、external_connections=NO、writes=NO。

## 8. 未实现的生产能力

- private key仅内存注入；无KMS/HSM、受控Signer服务、密钥轮换/撤销或审批工作流。
- public TrustKey由调用方提供；无持久化生产trust registry、多Signer quorum或域外minimum witness_revision/root anchor。
- SQLite Witness与Etcd未部署在独立物理/备份故障域；两者及attestation表一起恢复旧快照时，签名不能自行识别整体回滚。
- Etcd仅由仓库InMemory契约Fake验证；无真实Etcd server/Raft/quorum、多主机网络分区、RBAC/mTLS或生产snapshot restore/RPO演练。
- Production Unified schema-v2仍是唯一生产authority；没有Grant-aware Restore/Cutover，含Grant history的通用Restore继续fail-closed.