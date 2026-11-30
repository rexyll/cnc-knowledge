# Provider Grant Floor Witness 域外 Anti-Rollback Authority 设计（Round 104）

## 1. 目标与非目标

Round103已将Ed25519 Attestation接入SQLite Witness与Etcd Strict-Witness，但签名历史、Signer identity和Witness head仍位于同一SQLite回滚域。攻击者若恢复整个旧SQLite快照，数据库内签名链也可能整体回退；仅检查数据库内部revision无法识别这种整体回滚。

Round104定义位于Witness数据库之外的单调信任边界：External Witness Anchor（EWA）保存每个Witness namespace的最低已接受checkpoint、未决迁移和Trust Registry revision。恢复时必须先向EWA核对，再允许Witness进入strict-witness服务态。

本轮只交付架构与状态机设计，不把本地SQLite或Etcd InMemory fake包装成生产防回滚服务；不执行数据库迁移、恢复、业务激活或Cutover。

## 2. 信任域和权威划分

| 组件 | 保存内容 | 权威职责 | 不应承担的职责 |
|---|---|---|---|
| Production Unified schema-v2 | 现有生产业务状态 | 唯一生产业务authority | 不因本设计改变 |
| Etcd Provider Grant Floor | scope、operation、event、meta、pending | 业务CAS与原子状态推进 | 不自证整个Etcd快照未回滚 |
| SQLite Witness | intent、head、签名attestation | 本地可审计的Witness状态机 | 不保存自己的最低可信revision |
| External Witness Anchor | 单调checkpoint、pending transition、anchor revision | 对Witness回滚/分叉作域外检测 | 不重建丢失的业务正文 |
| External Trust Registry | key状态、fingerprint、trust revision、rotation链 | 认证允许签名的Witness key | 不接受Witness数据库自注册为信任根 |

EWA必须在独立管理域运行，且不能与Witness SQLite共享主机管理员、存储卷、备份凭据、快照恢复权限或同一灾备回滚域。若这些隔离条件无法证明，部署只能标记为development/test，不得宣称production anti-rollback guarantee。

## 3. Anchor checkpoint数据模型

每个(witness_id, namespace_id)维护一条强一致记录：

- anchor_revision：EWA自身CAS revision，严格单调递增。
- witness_revision：最后确认的Witness签名attestation revision。
- head_sequence、head_root_sha256：最后确认的业务事件头。
- last_attestation_digest：最后确认的规范Envelope SHA-256。
- last_phase、last_intent_id：最近确认的phase与intent。
- trust_revision、key_id、public_key_sha256：当前适用的外部信任版本。
- checkpoint_digest：以上字段的domain-separated canonical digest。
- pending_transition：至多一个未决转换，包含transition ID、expected prior checkpoint digest、目标attestation digest、目标Witness revision/sequence/root、phase和trust revision。

anchor记录必须由EWA自己的事务/线性一致CAS维护；客户端不能提交任意更低revision覆盖现值。namespace identity必须完整绑定，禁止通过换namespace绕开minimum checkpoint。首次创建只能通过受控bootstrap完成，不能由Witness数据库中的历史自动初始化。

## 4. 每个Attestation phase的两阶段锚定协议

跨SQLite与EWA不存在普通本地事务。禁止声称两个数据库可以原子提交。采用可恢复的prepare/commit协议，每次PREPARED、COMMITTED、ABORTED、FINALIZED attestation均作为独立transition锚定：

1. **读取并校验：** 从EWA线性一致读取当前checkpoint；验证Witness当前head、最后attestation、Trust Registry revision与anchor一致。任何回退、分叉或缺失历史立即隔离。
2. **Anchor Prepare：** 客户端以expected_checkpoint_digest和expected_anchor_revision调用EWA CAS。EWA写入唯一pending transition，锁定namespace；重复请求只有在transition ID与所有字段完全一致时才幂等成功。
3. **Witness Persist：** SQLite在单个BEGIN IMMEDIATE事务内写入phase状态和Ed25519 Envelope。Envelope digest、witness revision、phase、sequence/root必须与pending transition逐字段一致。
4. **Anchor Commit：** EWA再次CAS，要求pending transition仍完全一致，且目标attestation digest已经由可信Verifier验证；把checkpoint推进到目标值，清空pending，增加anchor_revision。
5. **Read-back：** 调用方必须从EWA线性一致读回并确认完整checkpoint；只有Witness状态、签名历史、Etcd协议阶段及EWA checkpoint全部一致后，才允许上层操作返回成功。

**未知结果处理：** 任一步骤响应丢失都使用同一transition ID查询并恢复；禁止创建新intent、跳过pending或推测提交成功。若EWA不可用、pending无法解析、Witness读回缺失或digest不匹配，保持OUTCOME_UNKNOWN并阻断该namespace后续写入。

## 5. 崩溃窗口与恢复矩阵

| 崩溃位置 | 重启时观测 | 唯一允许的处理 |
|---|---|---|
| Anchor Prepare前 | 无pending，旧checkpoint | 重新验证旧head后，可按原请求发起Prepare |
| Anchor Prepare已提交、Witness未提交 | EWA有pending，Witness无目标attestation | 锁保持；不得自动清除/过期；通过受控、签名的取消证明完成abort，或人工隔离 |
| Witness已提交、Anchor Commit前 | EWA有pending，Witness存在完全匹配的目标Envelope | 验签后以原transition ID完成Anchor Commit |
| Anchor Commit已提交、响应丢失 | EWA checkpoint已是目标值，无pending | 精确read-back确认，不重复推进 |
| Anchor Commit后Witness被恢复旧快照 | EWA revision/root/digest高于SQLite | 拒绝启动写服务；只允许取回可信备份/事件正文后受控重建 |
| Witness比Anchor更新 | SQLite有额外phase或更高revision | 视为未锚定状态，fail-closed；不得自动adopt |
| EWA自身回滚或不可用 | 无法证明anchor单调性 | 停止strict-witness服务；不能用Witness副本替代EWA |

Anchor Prepare pending不得靠TTL自动释放。TTL只能用于告警和运维SLO，不构成取消授权。取消必须是新的单调Anchor transition，包含原pending digest、原因、操作者身份和审批证据；不能删除历史。

## 6. 防止整体回滚、分叉和重放

- 每次启动及每笔phase前，严格比对witness_revision、head_sequence/root、last_attestation_digest、trust_revision与EWA checkpoint。
- 对已见过的transition ID，只接受字段完全相同的精确重放；同ID不同digest属于冲突。
- 对相同prior checkpoint的并发分支，EWA CAS只允许一个pending胜出；失败方必须重新读取，不得自行生成旁路checkpoint。
- 旧签名即使密码学有效，只要revision低于EWA checkpoint或其prior digest不匹配，就拒绝。
- Anchor记录采用append-only审计日志或可验证透明日志；checkpoint digest包含前一checkpoint digest，形成跨revision链。
- namespace删除、重建、迁移必须使用EWA管理面单独审批；不得通过创建新namespace清除旧namespace的最低可信值。

## 7. Trust Registry、轮换与撤销

Trust Registry与Anchor checkpoint分离，但两者通过trust_revision绑定。注册表至少保存witness_id、key_id、public key、fingerprint、状态（PENDING/ACTIVE/RETIRING/REVOKED）、生效时间、撤销时间、trust revision和审计事件digest。

- 初始信任只能由域外管理面通过双人审批建立；不能从SQLite signer identity或attestation envelope自动导入。
- 新key激活必须产生递增trust revision；EWA以CAS推进适用trust revision后，Witness才可使用新key签发新phase。
- 轮换事件由旧key和新key共同签名，绑定旧/新fingerprint、key ID、生效anchor revision和trust revision；验证方校验完整轮换链。
- 撤销采用单调状态变化；撤销后拒绝该key签发的后续phase。历史签名是否仍可验证必须依据签名时间/anchor顺序和撤销策略，不可简单把历史全部判为无效。
- Trust Registry不可用、revision落后或与Anchor记录不一致时，禁止写入；不能回退到Witness DB中的pinned signer row。

## 8. Etcd Strict-Witness集成顺序

Round101/103的Etcd事务序列保留，不改变Etcd业务Txn原子写集。EWA在Witness每个phase落盘前后增加外部checkpoint门禁：

EWA Prepare → SQLite Witness phase + signature → EWA Commit → Etcd下一阶段

Etcd业务COMMIT仍须等待Witness COMMITTED与EWA COMMITTED checkpoint确认；Etcd FINALIZE仍须等待相应Witness FINALIZED及EWA checkpoint确认。最终成功条件增加EWA无pending且checkpoint与Witness/Etcd final head一致。对Etcd unknown outcome仍使用原intent与原Txn read-back，不允许EWA单独推断Etcd业务提交结果。

若Etcd已COMMIT而EWA或Witness不可用，系统保持pending并停止该namespace后续写入；恢复时先读取Etcd、Witness、EWA三方精确证据，再推进原intent。不得回滚已经确定提交的Etcd业务状态。

## 9. 生产部署要求与可验证性

生产EWA至少需要：独立服务/管理域、强一致CAS存储、跨故障域副本、受控备份与恢复、mTLS身份认证、细粒度RBAC、双人审批管理面、不可变审计日志、监控告警及定期恢复演练。关键验收必须证明EWA快照恢复不能降低外部已确认的anchor revision；若EWA自身无法提供该保证，需再由更高层独立信任根/透明日志锚定。

必须进行以下故障注入和演练：

1. 整个Witness SQLite恢复到旧备份（包含attestation和signer表），EWA仍保持最新值，启动被拒绝。
2. 恢复到旧Etcd snapshot，Witness/EWA保留最新值，Floor保持隔离并触发受控重建。
3. Anchor Prepare、Witness commit、Anchor Commit每个窗口断电/丢响应，原transition可精确恢复且不重复推进。
4. 两客户端争用同prior checkpoint，只有一个CAS胜出。
5. 旧key重放、key ID alias、rotation中断、撤销竞态、trust revision回退均被拒绝。
6. EWA不可用、读到旧副本、网络分区、主从切换时不能错误返回成功。
7. 备份恢复、灾备切换、审计日志核验与人工审批全流程留档。

## 10. RPO/RTO与诚实边界

EWA只锚定已成功提交的checkpoint。Anchor Prepare期间尚未完成的transition属于pending；服务不得将其报告为业务成功。若Anchor Commit已确认而Witness副本丢失，EWA能检测回滚，但不能仅凭digest重建scope、operation、trust或event正文。恢复需要可信业务日志/备份；缺失正文时保持写隔离并逐scope受控重建。

零RPO不能由本地SQLite WAL/FULL、签名或一个独立文件证明。只有经验证的独立故障域、强一致复制、备份策略和恢复演练才能给出有条件的RPO/RTO声明。任何未完成演练的指标标记为UNKNOWN，不得填入推测值。

## 11. Round104交付范围与后续实现门槛

本轮冻结协议与威胁模型，不实现生产EWA、Trust Registry、KMS/HSM或Etcd adapter。Round105实现应先建立严格接口与本地故障注入参考模型，但必须清楚标记本地模型不能证明独立故障域；只有完成生产后端与故障域审计，才允许启用production strict mode。

Production Unified schema-v2仍是唯一生产业务authority；本设计不授权数据迁移、Grant-aware Restore、业务激活或Cutover。任何包含Grant history的通用Restore继续fail-closed。



## 12. Round105 本地参考模型实现与边界

Round105新增[进程内Anchor/Trust Registry参考实现](../../scripts/spare_parts_provider_grant_floor_witness_external_anchor.py)和[专项测试](../../tests/test_spare_parts_provider_grant_floor_witness_external_anchor.py)。实现拆分为InMemoryExternalTrustRegistry与InMemoryExternalWitnessAnchor，复用Round102 Ed25519 verifier。Anchor checkpoint包含anchor/witness revision、head sequence/root、pending intent、last attestation digest/phase/intent、trust revision/key fingerprint、previous checkpoint digest和last transition ID；checkpoint摘要使用RFC8785 canonical JSON及domain separator。

状态机严格限制PREPARED→COMMITTED→FINALIZED或PREPARED→ABORTED；每phase witness_revision必须恰为锚定revision+1，绑定相同intent和head/root。FINALIZED必须与此前COMMITTED的anchored next head一致；ABORTED保持previous head并清除pending。Anchor Prepare以expected anchor revision + checkpoint digest CAS；一个namespace至多一个pending。相同transition的精确Prepare重放幂等，Commit使用原transition ID和完全相同Envelope恢复，已完成Commit的精确readback幂等；同ID不同Envelope、过期CAS、并发竞争均拒绝。对账接口将Witness revision/head/root/last digest/pending与Anchor逐字段比较，可识别旧快照、超前状态和分叉。

Trust Registry要求初始注册使用两个不同审批标记；key rotation需旧/新key对同一canonical rotation claims双签、trust revision递增、key_id不可复用，并把effective_anchor_revision绑定到Anchor下一revision。Anchor在双审批的trust sync后才接受新key；撤销单向推进并拒绝该key签发新phase。

**严格边界：** 两个实现均为进程内volatile模型，进程退出后状态丢失；没有持久化、重启恢复、跨进程/跨主机线性一致、生产mTLS/RBAC、可验证审批身份或独立物理/备份故障域。审批字符串仅为测试占位。当前未接入SQLite Witness/Etcd业务事务，也不模拟真实生产EWA。该实现只能验证协议逻辑，不能宣称生产anti-rollback保证。

CI：[Knowledge Quality Run 46251056949](https://github.com/rexyll/cnc-knowledge/actions/runs/46251056949)，两个必需Job均success；全库850项运行、40项跳过、810项通过；CH12 143项通过；lint 0 errors / 5 warnings；结构/data 0 errors；CH17离线模拟30项、failed=0、external_connections=NO、writes=NO。
