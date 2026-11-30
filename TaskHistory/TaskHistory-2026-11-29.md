# 每日任务历史 — 2026-11-29

> 项目时区：Asia/Shanghai（UTC+08:00）

## CNC Knowledge Base — Round 98 结项（Provider Grant Floor 外部单调检查点）

- **实际结项时间：** 2026-11-29T00:02:15+08:00。
- **Repository / branch：** rexyll/cnc-knowledge / main；未创建新分支。
- **前序记录：** [TaskHistory-2026-11-28.md](TaskHistory-2026-11-28.md) 记录了本轮计划登记、第一版实现和当时的IN_PROGRESS状态。本文件记录跨越Asia/Shanghai零点后的CI修正与最终结项，不覆盖前一日历史。
- **首轮CI问题：** Run 46162469651中，全库775项测试运行、40项环境跳过，1项新测试断言失败。失败断言错误地要求checkpoint在setUp注册Provider Receipt key和Coordinator command key后仍等于bootstrap时的记录；正确预期应是两次独立trust registry变更后sequence从1推进到3。实现的状态推进正确，测试预期已修正。
- **代码增强：** 在CAS抛异常/返回不一致结果时，均使用独立checkpoint store精确read-back；只有读回完整记录与预期sequence、authority revision、state digest完全相等才确认成功。新增回归测试覆盖CAS接口已提交但响应内容不匹配的情况。
- **最终交付：**
  - `scripts/spare_parts_provider_grant_floor_checkpoint.py`：完整Floor schema/五张业务表逻辑摘要、外部Checkpoint Store接口、单调CAS测试fake、严格空库bootstrap和受保护wrapper。
  - `tests/test_spare_parts_provider_grant_floor_checkpoint.py`：14项专项测试，覆盖正常FENCE/ACTIVATE、trust registry变化、精确重放、SQLite旧快照恢复、同revision篡改、外部checkpoint回退、bootstrap限制、业务校验失败、CAS冲突/响应丢失/异常返回精确读回及故障fail-closed。
  - 更新CH17外部Floor恢复设计第12节、章节README、根TaskPlan、CH17 TaskPlan。
- **主要新增/修正提交：** 修正断言 `caa025ef0b562d1771f9053b2c7bc6aca79b752c`；CAS异常返回读回 `5f01e384dd9a8cf1ba93857bd20aa2f0fa96691f`；增加异常返回回归测试 `858a44a40a274e50200b4469e389de87671bd4db`。文档结项提交以本文件后续Commit SHA为准。
- **最终CI证据：** [Knowledge Quality Run 46162907743](https://github.com/rexyll/cnc-knowledge/actions/runs/46162907743)，对应最终代码/测试提交 `858a44a40a274e50200b4469e389de87671bd4db`，两个必需Job均completed/success：
  - Knowledge structure and data quality：全库776项unittest运行，40项环境跳过，其余736项通过；strict knowledge lint 0 errors / 5 warnings。
  - CH12 numerical resource tests：143项通过。
- **边界：** 本地CI仅验证单进程SQLite wrapper和in-memory CAS fake。fake不持久化，无法验证自身备份回滚；wrapper不提供跨进程锁。未连接真实etcd、Coordinator、Provider、KMS/HSM、object storage或IAM/RBAC；生产持久化、线性一致的外部checkpoint authority仍需另行实现。Production Unified schema-v2仍为唯一authority；Grant-aware Restore未实现，含Grant历史备份的通用Restore继续fail-closed；未执行候选导入、Restore、应用激活或Cutover。
- **状态：** DONE（2026-11-29；最终主分支Knowledge Quality CI两个必需Job全部成功）。

## CNC Knowledge Base — Round 99（Provider Grant Floor Etcd-native 单事务权威架构设计）

- **实际工作时间：** 2026-11-29T00:07:02+08:00 至 2026-11-29T00:09:11+08:00（Asia/Shanghai）。
- **Repository / branch：** rexyll/cnc-knowledge / main；未创建新分支。
- **前置结论：** Round98证明的只是单进程SQLite wrapper + in-memory CAS fake。SQLite业务事务与外部checkpoint CAS不是共同事务，CAS失败时只能fail-closed；不能将其包装成生产Etcd authority。
- **现有代码审计：**
  - scripts/spare_parts_provider_authority_store.py 已有 CoordinatorAuthorityStore、EtcdV3CoordinatorAuthorityStore、typed Compare/Put/Get/Delete及Txn分支Get；etcd mutating transport timeout归类为 AuthorityStoreOutcomeUnknownError，不自动重试。
  - scripts/spare_parts_provider_etcd3gw_driver.py 提供Etcd v3 Gateway driver，但由调用方注入/配置；本次未连接真实Etcd。
  - DurableCoordinatorAuthorityBackend仍是SQLite业务服务接口，不是Etcd Grant Floor业务状态机；scripts/spare_parts_provider_grant_floor.py仍是SQLite schema v5。
  - InMemoryEtcdV3Client只是契约测试替身，不证明Raft quorum、多节点持久性或生产故障行为。
- **设计交付：**
  - 新增 docs/17-operation-maintenance-and-repair/provider-grant-floor-etcd-native-atomicity-design.md。
  - 定义隔离Etcd namespace /cnc/migration/isolated/{single-id}/provider-grant-floor/v1/ 和meta/scope/operation/Provider key/Coordinator key/event键布局；实体路径由规范化身份摘要派生。
  - 规定FENCE reserve、ACTIVATE reserve、Provider signed Receipt confirm、Coordinator/Provider key lifecycle全部通过Etcd一个Txn进行Compare+Put；meta authority revision、trust revision、event sequence和state-root随业务记录一同原子变化。
  - 对验签时读取的Coordinator/Provider trust row增加Txn VALUE/MOD Compare约束；trust key或scope/operation有并发变化必须重新读取和重新验签。
  - Mutating Txn结果未知时只通过原operation ID和原signed envelope精确读回；完整scope/operation/event/meta/root匹配才确认，部分或不可能组合隔离。
  - 单独定义Etcd snapshot整体回滚边界：Etcd内部revision/state-root无法检测整群旧snapshot恢复。
  - 设计域外witness严格耐久模式：Witness PREPARE、Etcd PREPARE/COMMIT、Witness COMMIT、Etcd FINALIZE；FINALIZE前阻断下一笔写，调用方在Witness已确认且Etcd最终状态读回前不收到成功。明确周期性witness只具备有限RPO，不得表述为零丢失。
- **主要提交：** TaskPlan登记 963106fa606db1a10c478205768b45fa91a315ed / 266b4408bf9d4af6fa1b4bf69e2abd40e8a27299；设计文档 ac7cb81b5992fb7d2793894fd9d736583dcde090；Witness严格提交协议补充 0ff3dc613e3ec001cc9afd6054b95fbabf0c9026。
- **边界：** 本轮只交付架构设计，不实现Etcd-native Grant Floor service或生产witness adapter，不连接真实Etcd/Coordinator/Provider/KMS/HSM，不配置RBAC，不执行SQLite迁移、候选导入、Restore、应用激活或Cutover。Production Unified schema-v2仍为唯一authority；Grant历史通用Restore继续fail-closed。
- **状态（当时）：** IN_PROGRESS；这是完成设计文档和初步同步时的阶段记录。后续完成状态见本文件下方“Round 99 最终CI与结项”小节。
### Round 99 设计审查补充（2026-11-29）

- 新增设计细化提交：c9ccad04ea93a5fcb1df033ad2f286fdebdf6630。
- 补充Witness PREPARE的取消语义：Etcd PREPARE响应未知时，不可仅凭一次线性一致Range尚未发现pending intent就把Witness记录标记ABORTED；必须精确恢复原Txn，或在Etcd明确Compare失败/ABORT事务精确成功后结束intent。Etcd COMMIT确定完成后只能继续Witness COMMIT与Etcd FINALIZE，不允许再ABORT。
- 补充整体Etcd snapshot rollback后的数据恢复边界：witness sequence/root只能检测回滚，不能重建scope/operation/key/event正文；完整事件日志或受信备份/补齐日志缺失时，保持写隔离并逐scope受控重建。
- 明确单一namespace全局meta/event sequence会序列化各scope写入，形成吞吐热点；本轮接受作为v1正确性基线，未来分片必须另行证明root与全序关系。
- Round99仍为架构设计，不实现Etcd-native Floor service，不连接真实Etcd或配置RBAC，不执行迁移/Restore/Cutover；等待全库质量CI通过后再标记DONE。
### Round 99 最终CI与结项（2026-11-29）

- **设计版本CI：** [Knowledge Quality Run 46163880663](https://github.com/rexyll/cnc-knowledge/actions/runs/46163880663)，两个必需Job均success，验证Etcd-native设计文档、witness恢复语义和阶段性记录。
- **最终文档同步验收：** [Knowledge Quality Run 46164190439](https://github.com/rexyll/cnc-knowledge/actions/runs/46164190439)，对应最新Round99文档/历史同步提交 head SHA f02f21b4b1da32f4b9b4c4a40c4a9c93043f1d94，两个必需Job均completed/success。
- Knowledge structure and data quality：全库776项unittest运行，40项环境跳过，其余736项通过；knowledge lint 0 errors / 5 warnings；结构/data检查0 errors；CH17离线场景模拟30项、failed=0，明确business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- CH12 numerical resource tests：143项通过。
- **结论：** Round99 Etcd-native Provider Grant Floor原子权威与域外Witness架构设计完成（DONE）。Etcd-native业务状态机、生产Witness持久服务、实际Etcd/RBAC/KMS/HSM、真实多节点和快照恢复演练均未实施；Production Unified schema-v2仍为唯一authority；Grant-aware Restore/Cutover仍不允许执行。

## Round 100 — Etcd-native Provider Grant Floor本地参考状态机（2026-11-29，Asia/Shanghai）

- **Repository / branch：** `rexyll/cnc-knowledge` / `main`；只在main提交，没有创建新分支。
- **目标：** 将Round99冻结的Etcd-native atomicity设计落实为隔离namespace下的本地参考状态机和可复现契约测试；不修改Production Unified schema-v2 authority。
- **主要交付：**
  - 新增 `scripts/spare_parts_provider_grant_floor_etcd.py`。使用 `CoordinatorAuthorityStore` / `EtcdV3CoordinatorAuthorityStore` KV/Txn端口，新增 `EtcdProviderGrantFloorAuthority`、冲突/损坏异常类型和event-chain校验。
  - 显式bootstrap只接受完全空的 `/cnc/migration/isolated/{single-id}/provider-grant-floor/v1/` prefix；未bootstrap或非空未锚定历史不自动接管。
  - scope、operation ID、Provider key、Coordinator key以identity SHA-256作为路径段；存储值保留并校验完整原始identity，canonical JSON拒绝重复JSON key、非有限值及非canonical value。
  - signed Coordinator FENCE/ACTIVATE envelope与Provider signed Receipt均验签；验签读取到的Coordinator/Provider trust row在最终业务Txn中用exact VALUE Compare固定。Coordinator/Provider key owner lifecycle支持ACTIVE到RETIRING/REVOKED单向变化。
  - FENCE/ACTIVATE reservation和Receipt confirmation在一个Etcd Txn内Compare+Put scope、operation、event与meta；trust key变更在一个Txn内推进trust row、event与meta。authority/trust revision、event sequence和state-root不会跨两个事务拆分。
  - exact operation replay不重复推进revision/event；同scope竞争由scope revision + namespace meta CAS仲裁。单scope snapshot用一个read-only Etcd Txn读取meta/scope，写前全量验证既有append-only event chain。
  - mutating Txn结果未知只在预期scope/operation/trust/event/meta完整写集逐键逐值read-back匹配时确认；readback不可用仍保留OUTCOME_UNKNOWN，不换operation ID或generation。默认24个compare/op、192 KiB请求预算，超限拒绝且不拆分原子写集。
  - 新增 `tests/test_spare_parts_provider_grant_floor_etcd.py` 共14个测试方法，覆盖FENCE→Receipt→ACTIVATE→Receipt、签名与receipt exact replay、operation ID冲突、同scope并发、Coordinator与Provider trust revoke race、Txn响应丢失、readback不可用、无效Receipt、事件链篡改后继续写拒绝、scope identity tamper、namespace/bootstrap与txn budget、trust lifecycle。
- **提交记录：** 计划登记 `ab5eb701c72071e2f82151a49f1d07fa35f1492b` / `3278bb62496c7c6d00d32b8f016414dcb26eb703`；服务初始提交 `320d30dcbe2024d1bb3aaad272f7065247a28e29`；主要测试 `92aa923be622499229401961ee586995f0a283b8`；trust/event integrity `774d1dda7cde523563c3c90aa0fa2a6204126963`；linearizable snapshot `c99b93d63a5a117a2c853e48750f024a946fcdd3`；最终Coordinator timestamp语义修复 `68c412206671f1fa966e4b54a8a4ab3d03a1e004`。
- **最终代码CI：** [Knowledge Quality Run 46166245575](https://github.com/rexyll/cnc-knowledge/actions/runs/46166245575)，head SHA `68c412206671f1fa966e4b54a8a4ab3d03a1e004`，两个必需Job均completed/success。Knowledge structure and data quality：790项unittest运行、40项跳过，全部其余750项通过；lint 0 errors / 5 warnings；结构/data检查0 errors；CH17离线场景30项、failed=0，business_test_status=NOT_RUN、external_connections=NO、writes=NO。CH12 numerical resource tests：143项通过。
- **失败修复记录：** 初轮CI发现Receipt operation遗漏Coordinator/Lease claims、unknown read-back exception分类泄漏、bootstrap测试fixture复用、冲突异常未定义以及Coordinator retiring时间精确重放边界问题；全部修正后最终代码CI通过。最终实现还补充精确trust record复用、全event chain写前校验和同revision snapshot读取。
- **文档同步：** 更新Etcd-native设计文档§14、CH17 README、根TaskPlan、CH17章节TaskPlan；本轮状态均登记DONE。
- **限制：** Etcd契约测试仅使用 `EtcdV3CoordinatorAuthorityStore + InMemoryEtcdV3Client` 单进程fake；没有真实Etcd server/Raft/quorum、多主机/网络分区、生产RBAC/KMS/HSM或snapshot恢复验证。外部Witness PREPARE/COMMIT/FINALIZE仍是设计、非实现；Etcd整群旧snapshot rollback无法由自身meta/root检测。Production Unified schema-v2仍为唯一生产authority；没有迁移、Grant-aware Restore、业务激活或Cutover，含Grant history的通用Restore继续fail-closed。
- **状态：** DONE（2026-11-29；Round100参考状态机、14项专项测试及代码CI通过）。


## Round 101 — Etcd Floor 域外Witness持久化与逐笔提交协议参考实现（2026-11-29，Asia/Shanghai）

- **Repository / branch：** `rexyll/cnc-knowledge` / `main`；只在main工作，没有创建新分支。
- **任务目标：** 把Round99 witness strict durability设计和Round100 Etcd-native Floor参考服务连起来，建立可重启的本地Witness持久化状态机、Etcd逐笔PREPARE/COMMIT/FINALIZE路径与未知结果故障测试。
- **主要新增文件：**
  - `scripts/spare_parts_provider_grant_floor_witness.py`：新增 `ProviderGrantFloorWitnessIntent`、namespace head/intent record、Etcd abort/finalize proof结构、`SQLiteProviderGrantFloorWitnessAuthority` 与 `EtcdProviderGrantFloorWitnessProtocol`。
  - `tests/test_spare_parts_provider_grant_floor_witness.py`：覆盖Witness持久化、intent生命周期、strict Etcd端到端、各阶段unknown outcome、ABORT/COMMIT仲裁与重启恢复。
- **Witness持久化行为：** 独立SQLite文件，WAL + `synchronous=FULL`；通过 `BEGIN IMMEDIATE` 与head CAS保护每namespace单pending intent。intent不可变绑定namespace、intent ID、previous/next sequence/root、operation ID、command digest、canonical event正文/摘要及protocol version。PREPARE/COMMIT/ABORT/FINALIZED均支持精确重放与持久查询；已ABORTED ID禁止重用，COMMITTED/FINALIZED不能ABORT。
- **Etcd strict-witness集成：** Round100 Etcd Floor增加 `witness_store`、`require_witness`、`bootstrap_witness`配置；要求只对全新空Etcd Floor执行Witness bootstrap，不为已有非空历史自动adopt。逐笔写入按Witness PREPARE → Etcd PREPARE → Etcd业务COMMIT（单Txn写scope/operation/trust/event/meta并保留pending）→ Witness COMMIT → Etcd FINALIZE → Witness FINALIZED完成。
- **pending门禁：** Etcd pending intent存在时，未配置Witness的普通Floor写/读取拒绝绕过。配置Witness时snapshot、operation status及幂等trust路径先进行reconciliation；PREPARED但没有Etcd PREPARE/ABORT证据时不猜测，保持OUTCOME_UNKNOWN并要求原operation/signed command继续恢复。
- **COMMIT/ABORT竞争与证明：** Etcd COMMIT/ABORT使用相同intent与prepared meta Compare。Etcd PREPARE compare明确失败后新增 `witness/aborted/{intent-id-sha256}` marker；Etcd ABORT Txn同时写meta/pending清理与abort marker。marker绑定intent hash、previous sequence/root及当前meta digest。只有重启后marker内容、intent、previous head和meta digest精确匹配，才恢复Witness ABORT；marker缺失、未知或冲突时保持隔离。Etcd COMMIT确定后禁止ABORT。
- **unknown outcome/restart：** Witness PREPARE/COMMIT/ABORT/FINALIZED与Etcd PREPARE/COMMIT/ABORT/FINALIZE均在模拟lost response情况下使用原intent精确读回；读回不可用保留OUTCOME_UNKNOWN。测试覆盖进程在Etcd PREPARE后、Etcd COMMIT与Witness COMMIT之间、Etcd FINALIZE后Witness cleanup前，以及Etcd ABORT/abort marker后Witness ABORT前退出并重启恢复。
- **重要修复记录：** 修正Witness PREPARE compare failure代码分支、intent fixture按当前Witness head生成、bootstrap only-empty限制、Coordinator/Etcd compare错误断言，以及构造器对于PREPARED/COMMITTED跨系统合法中间态的核验。增加marker Compare防止ABORTED intent在同ID重试时重新PREPARE/COMMIT。
- **主要提交：** Witness模块 `7f66e4247e4b9229624aade78ea298ca9d763d0b`；Etcd strict-witness接入 `4b4d787dc9eec56bbb2526ba53a16059eb1e726b`；首批测试 `69aa90c3d0c8747752f5c2dde743f4df627142f1`；重启恢复 `4bd8d3c3c66540d0fe3dc47c7946020a41957536`；abort marker `7540fe409a3c7947de4439f1dcbc599be6c9ac44`；ABORT重启/复用防护 `b824f4b9958a9c69122721d9fc2c367a6e402c07`；最新恢复用例 `11d3902f1c4e5bff5d0f4184b50079faad83a6a2`。
- **最终代码CI：** [Knowledge Quality Run 46241436503](https://github.com/rexyll/cnc-knowledge/actions/runs/46241436503)，head SHA `11d3902f1c4e5bff5d0f4184b50079faad83a6a2`，两个必需Job均completed/success。Knowledge structure and data quality：813项unittest运行、40项跳过，其余773项通过；knowledge lint 0 errors / 5 warnings；结构/data检查0 errors；CH17离线模拟30项、failed=0，business_test_status=NOT_RUN、external_connections=NO、writes=NO。CH12 numerical resource tests：143项通过。
- **文档同步：** 更新Etcd-native atomicity设计文档§15、CH17 README、根TaskPlan、CH17章节TaskPlan；Round101登记DONE。
- **限制：** SQLite Witness是本地持久化参考，WAL/FULL不证明其与Etcd位于独立主机/卷/备份故障域；同主机同时回滚仍可能导致两边一起回退。Etcd abort marker也在Etcd回滚域内。abort/finalize proof是本地协议生成的结构化digest证据，未使用KMS/HSM签名attestation。Etcd交互只使用 `EtcdV3CoordinatorAuthorityStore + InMemoryEtcdV3Client` 单进程契约fake，没有真实Etcd/Raft/quorum、多主机/网络分区/RBAC/快照恢复/RPO演练。Production Unified schema-v2仍是唯一生产authority；未执行迁移、Grant-aware Restore、业务激活或Cutover，含Grant history的通用Restore继续fail-closed。
- **状态：** DONE（2026-11-29；Round101本地strict-witness参考协议及故障/重启测试通过main Knowledge Quality CI）。


## CNC Knowledge Base — Round 102（Witness Ed25519 状态证明协议，2026-11-29，Asia/Shanghai）

- **Repository / branch：** rexyll/cnc-knowledge / main；遵守仅在main操作，未创建分支。
- **背景：** Round101已实现Witness持久状态机和Etcd strict-witness逐笔提交参考流程，但Witness的ABORT/FINALIZE proof主要由结构化摘要构成，没有独立的签名来源认证。
- **计划交付：**
  - 新增scripts/spare_parts_provider_grant_floor_witness_attestation.py，包含严格Witness attestation claims/envelope、RFC 8785 canonical JSON、domain-separated Ed25519签名/验签、外部信任公钥指纹和trust revision，以及不可变验签结果。
  - 新增tests/test_spare_parts_provider_grant_floor_witness_attestation.py，16个测试覆盖四种phase、签名和claims篡改、unknown signer、fingerprint、上下文绑定、minimum revision、重复JSON key、未知字段、整数和namespace边界、phase/head一致性及canonical digest。
  - 新增docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-attestation-protocol.md，冻结claims字段、phase/head矩阵、签名输入、域外信任和诚实边界。
- **安全语义：** Envelope不携带公钥，不允许自带key建立信任；Verifier通过域外配置固定(witness_id,key_id,public_key,fingerprint,trust_revision)。签名覆盖namespace、intent、operation、command/event digest、前后sequence/root、Witness revision、phase/head和pending状态。minimum revision必须来自Witness数据库之外的可信存储。
- **限制：** 协议模块尚未集成到Round101 SQLite Witness状态转换和Etcd Floor成功门禁；不提供KMS/HSM、独立物理/备份故障域、不可回滚锚点或真实Etcd/Raft验证。签名只能证明指定key对claims签名，不能防止整个Witness数据库/签名记录被回滚；Grant-aware Restore/Cutover继续禁止，含Grant历史通用Restore保持fail-closed。
- **最终代码CI：** [Knowledge Quality Run 46242883695](https://github.com/rexyll/cnc-knowledge/actions/runs/46242883695)，代码提交329a7e4b799fbc156a88d834d0fadcb73ae035e9，两个必需Job均completed/success。全库829项unittest运行、40项环境跳过、789项通过；新增16项Witness attestation测试全部通过；CH12数值资源143项通过；knowledge lint 0 errors / 5 warnings；结构/data检查0 errors；CH17离线模拟30项、failed=0，business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **关键安全修正：** 签名输入采用domain separator + ASCII key_id + 分隔符 + RFC8785 canonical claims；额外测试证明将Envelope key_id替换为同一公钥的别名后验签失败，防止key lifecycle语义被元数据重标记绕过。
- **提交：** Round102协议及测试最终代码提交329a7e4b799fbc156a88d834d0fadcb73ae035e9；遵守只在main操作，未创建分支。
- **状态：** DONE（2026-11-29；代码与16项专项测试、CH17资源检查及全库Knowledge Quality CI通过）。



## CNC Knowledge Base — Round 103（Witness签名证明接入Etcd Strict-Witness，2026-11-29，Asia/Shanghai）

- Repository/branch：rexyll/cnc-knowledge / main；只在main操作，未创建新分支。
- 实现：SQLite Witness构造器支持witness_id、attestation_key_id及进程内Ed25519 private key；数据库固定Signer identity与public-key fingerprint，不保存private key。PREPARED/COMMITTED/ABORTED/FINALIZED签名Envelope、digest和Witness revision与head/intent状态在同一SQLite事务提交。
- 防篡改：新增append-only witness_attestations表及UPDATE/DELETE触发器；Signer identity表也禁止普通UPDATE/DELETE。启动历史审核核对每个intent预期phase链、签名、immutable claims、revision单调性及最后签名revision与Witness当前head revision相等。
- Etcd集成：Etcd Floor强制模式要求外部WitnessAttestationTrustKey与SQLite pinned signer identity完全匹配；每阶段成功或unknown-outcome精确读回后验签。无Coordinator命令的管理员事件允许operation_id/command_digest_sha256为null。
- 测试覆盖：完整签名生命周期、历史phase审核、缺失/错误TrustKey、拒绝unsigned Witness、attestation tamper、Signer身份不可替换，以及既有Etcd lost-response、restart recovery、COMMIT/ABORT仲裁和pending fail-closed用例。
- 主要提交：SQLite签名持久化 9c13557e8bfa5bba0f400cad1dd802242f7e3678；Etcd TrustKey门禁 e9d03fc1ec6b6e80fc75bcc31c4131d6deeca05f；admin-null claims修正 b7105218621f5aad6a3b477269f435457d1403e4；集成测试 d804eb3fd3bf2794e181b2c78d7a4e4354febf65；Signer重启恢复 9a3e5e62fc32f61fe61c85441151f158d80c3533；验签导入修复 1733f5c31eb2d16813909dd53d400ee7773d4ffb；Signer固定及head revision审计 feafa4ab4421cb542e67bacaffa85a8ea415bf6c。
- 最终CI：[Knowledge Quality Run 46244437063](https://github.com/rexyll/cnc-knowledge/actions/runs/46244437063)，最终代码HEAD feafa4ab4421cb542e67bacaffa85a8ea415bf6c，两个必需Job均success；全库834项运行、40项跳过、794项通过；CH12 143项通过；lint 0 errors / 5 warnings；结构/data 0 errors；CH17离线模拟30项、failed=0、external_connections=NO、writes=NO。
- 边界：仅本地SQLite和Etcd InMemory契约Fake；无KMS/HSM、生产TrustKey注册表/rotation/revocation、域外anti-rollback anchor、独立物理/备份故障域或真实Etcd/Raft/quorum。整库旧快照回滚不能由同一回滚域内的签名表自证。Production Unified schema-v2仍为唯一生产authority；Grant-aware Restore/Cutover未实现，含Grant history的通用Restore继续fail-closed。
- 状态：DONE（2026-11-29；代码、集成测试和全库Knowledge Quality CI通过main）。
## CNC Knowledge Base — Round 104（Witness 域外 Anti-Rollback Authority 设计，2026-11-29，Asia/Shanghai）

- **Repository/branch：** rexyll/cnc-knowledge / main；只在main操作，未创建分支。
- **背景：** Round103已把Ed25519签名接入SQLite Witness和Etcd strict-witness，但Signer identity、attestation表、Witness head同属SQLite回滚域；整库旧快照恢复仍可整体回退revision和签名历史。
- **交付：** 新增provider-grant-floor-witness-external-anchor-design.md，定义External Witness Anchor（EWA）与External Trust Registry信任边界、单调checkpoint、CAS、pending transition、跨库Prepare/Commit恢复、整体回滚/分叉检测、key rotation/revocation、Etcd三方协调和生产故障演练要求。
- **核心协议：** 每个Witness phase使用EWA Prepare CAS → SQLite Witness phase+signature单事务 → EWA Commit CAS → 线性一致read-back。明确跨存储不具备普通原子事务；pending不允许TTL自动释放；未知结果只能沿用原transition ID恢复。Witness低于EWA或高于EWA均fail-closed；Etcd确定COMMIT后不得回滚。
- **信任治理：** Trust Registry必须域外初始化并双人审批；trust revision单调；轮换要求旧/新key双签；撤销单向；Anchor checkpoint绑定key fingerprint与trust revision。EWA不可用或不能证明自身单调性时停止strict-witness服务。
- **本轮限制：** 只交付设计，不实现生产EWA/Trust Registry/KMS/HSM/Etcd adapter；本地SQLite/Etcd fake不具备物理独立故障域证明。RPO/RTO未演练前为UNKNOWN；digest不能重建丢失的scope/operation/event正文。
- **安全边界：** Production Unified schema-v2仍为唯一生产authority；不执行迁移、Restore、业务激活或Cutover；含Grant history的通用Restore继续fail-closed。
- **最终CI：** [Knowledge Quality Run 46247132914](https://github.com/rexyll/cnc-knowledge/actions/runs/46247132914)，两个必需Job均completed/success；全库834项unittest运行、40项跳过、794项通过；CH12 143项通过；knowledge lint 0 errors / 5 warnings；结构/data检查0 errors；CH17离线模拟30项、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **状态：** DONE（2026-11-29；域外Anchor与Trust Registry架构、跨存储恢复协议及安全边界设计通过main Knowledge Quality CI）。



## CNC Knowledge Base — Round 105（External Witness Anchor / Trust Registry 本地参考模型，2026-11-29，Asia/Shanghai）

- **Repository / branch：** rexyll/cnc-knowledge / main；仅在main提交，未创建分支。
- **背景：** Round104完成EWA域外checkpoint、CAS、pending transition与Trust Registry协议设计；本轮将关键逻辑实现为可故障注入的本地参考模型。
- **新增代码：** scripts/spare_parts_provider_grant_floor_witness_external_anchor.py；新增专项测试tests/test_spare_parts_provider_grant_floor_witness_external_anchor.py。
- **Anchor模型：** InMemoryExternalWitnessAnchor维护按(witness_id, namespace_id)分区的checkpoint、单调anchor_revision、witness_revision、head sequence/root、pending intent、last attestation digest、phase/intent、trust revision/key fingerprint、previous checkpoint digest与last transition ID。使用RFC8785 canonical JSON + domain-separated SHA-256 checkpoint digest；Prepare使用expected revision + digest CAS，每namespace单pending；精确重放幂等、同ID异内容和过期CAS拒绝；Commit需原transition ID和相同attestation digest，支持lost-response精确readback。
- **phase约束：** 严格PREPARED→COMMITTED→FINALIZED或PREPARED→ABORTED；Witness revision逐phase严格+1；COMMITTED绑定next head，FINALIZED核对已提交head，ABORTED保持previous head并清pending。禁止跳相/乱序。
- **Trust Registry：** 初始注册需两个不同审批标记；轮换要求旧/新Ed25519 key对相同canonical claims双签、trust revision递增、key_id不可复用及effective_anchor_revision精确绑定；Anchor须双审批同步trust revision后才接受新key；撤销单向，撤销key不能签发新phase。
- **测试覆盖：** bootstrap、CAS/pending、exact replay/readback、old whole-Witness snapshot、ahead/fork、lost commit response、transition ID reuse、concurrent CAS one-winner、phase完整生命周期/ABORT终态、双签轮换、anchor trust sync、revocation、审批及revision约束。专项16项全部通过。
- **最终CI：** [Knowledge Quality Run 46251056949](https://github.com/rexyll/cnc-knowledge/actions/runs/46251056949)，head SHA c11283b7b9482b1f518d8db7d793df465dc3eb8b，两个必需Job均completed/success；全库850项unittest运行、40项跳过、810项通过；CH12 143项通过；knowledge lint 0 errors / 5 warnings；结构/data 0 errors；CH17离线模拟30项、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **实现修正记录：** 初次把key rotation的effective_anchor_revision绑定到checkpoint后，测试fixture仍使用旧激活revision，导致两项rotation用例失败；将fixture与锚点同步目标统一后，最终CI全部通过。
- **限制：** 这是进程内volatile reference model，进程退出状态丢失；不具备持久化/重启恢复、真实多进程/分布式线性一致、生产审批身份认证、mTLS/RBAC或独立物理故障域；approver字符串仅为测试占位。未接入SQLite Witness、Etcd业务Txn或Production Unified，不构成生产anti-rollback服务。
- **安全边界：** Production Unified schema-v2仍为唯一生产authority；不执行迁移、Restore、业务激活或Cutover；含Grant history的通用Restore继续fail-closed。
- **状态：** DONE（本地协议参考模型、16项专项测试及全库Knowledge Quality CI通过main）。


## CNC Knowledge Base — Round106（SQLite External Witness Anchor 持久化适配器，2026-11-29，Asia/Shanghai）

- **Repository / branch：** rexyll/cnc-knowledge / main；仅在main操作，未创建分支。
- **目标：** 将Round105进程内Anchor参考模型状态持久化，验证重启后checkpoint、pending transition和transition history可恢复。
- **新增实现：** `scripts/spare_parts_provider_grant_floor_witness_external_anchor_sqlite.py`，独立SQLite文件保存checkpoint、pending signed envelope和transition ID历史；每次写操作使用`BEGIN IMMEDIATE`重新加载、执行业务状态机并持久化；WAL、`synchronous=FULL`；启动/重开时重新计算checkpoint digest并重验pending签名。私钥不保存。
- **新增测试：** `tests/test_spare_parts_provider_grant_floor_witness_external_anchor_sqlite.py`，覆盖checkpoint重开、pending重启后继续commit、commit exact replay和checkpoint载荷篡改拒绝。
- **设计文档：** `docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-external-anchor-sqlite-adapter.md`。
- **限制：** Trust Registry仍由调用方注入，InMemory registry不持久化；Anchor数据库自身整库回滚不能由库内数据检测；两个SQLite文件不构成独立故障域；跨Witness/Anchor/Etcd不具备共同原子事务；当前测试不等于断电/WAL认证。生产Unified schema-v2仍为唯一authority；未接入生产Witness/Etcd，不执行迁移、Restore、激活或Cutover。
- **状态：** IN_PROGRESS，待CI验证。


## CNC Knowledge Base — Round106（SQLite External Witness Anchor 持久化适配器，2026-11-29，Asia/Shanghai）

- **Repository / branch：** rexyll/cnc-knowledge / main；仅在main操作，未创建分支。
- **交付：** 新增`SQLiteExternalWitnessAnchor`，将Round105 checkpoint、pending签名Envelope和transition history持久化到独立SQLite文件；WAL、`synchronous=FULL`、busy timeout；每个写操作在`BEGIN IMMEDIATE`事务中重新加载状态、执行原状态机并写回；checkpoint摘要和pending Envelope在重开时重验；不保存私钥。
- **专项测试：** 6项全部通过，分别覆盖checkpoint重开、pending重启恢复并继续commit、commit exact replay、checkpoint篡改拒绝、SQLite backup/restore恢复pending、两个Adapter实例并发Prepare精确重放。
- **提交：** 实现/文档/任务计划 `6b89018edb96456142e11f0bb66774fe175efdd5`；追加backup与并发测试 `08a6f02a76615ecda6d85ada1cc8b31d1fa62231`。
- **最终CI：** [Knowledge Quality Run 46253164725](https://github.com/rexyll/cnc-knowledge/actions/runs/46253164725)，head `08a6f02a76615ecda6d85ada1cc8b31d1fa62231`，两个必需Job均success；全库856项unittest运行、40项跳过；CH12数值资源143项通过；knowledge lint 0 errors / 5 warnings；结构/data检查0 errors；CH17离线模拟30项、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **限制：** 当前Trust Registry由调用方注入，InMemory实现volatile；SQLite backup/restore仅测试API恢复，不等于断电/WAL崩溃认证；Anchor自身整库回滚无法由该库内数据自证，需独立域外monotonic witness；单机SQLite不构成生产EWA/独立物理故障域；跨Witness/Anchor/Etcd无共同原子事务。
- **安全边界：** Production Unified schema-v2仍为唯一生产authority；未接入生产Witness/Etcd，不执行迁移、Restore、激活或Cutover；含Grant history的通用Restore继续fail-closed。
- **状态：** DONE（单机持久化参考适配器及6项专项测试、全库Knowledge Quality CI通过main；生产资格验证明确留待后续）。


## CNC Knowledge Base — Round107（Anchor 独立单调性见证，2026-11-29，Asia/Shanghai）

- **目标：** 解决Round106 Anchor SQLite数据库整库恢复到旧快照时无法自证未回滚的问题。
- **新增设计：** `docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-external-anchor-monotonicity-witness.md`。定义独立单调见证记录、CAS推进、状态摘要、未知结果fail-closed和生产独立故障域要求。
- **新增实现：** `scripts/spare_parts_provider_grant_floor_witness_monotonicity.py`。提供`MonotonicityWitness`接口、`MonotonicityGuardedAnchor` wrapper和仅供测试使用的`InMemoryMonotonicityWitness`。见证记录同时绑定checkpoint与pending transition，避免仅prepare阶段发生回滚而checkpoint digest未变时漏检。
- **新增测试：** `tests/test_spare_parts_provider_grant_floor_witness_monotonicity.py`，覆盖commit后恢复旧Anchor快照、prepare前快照恢复、见证记录缺失、Anchor提交后外部CAS不可用导致未知结果等场景。
- **安全限制：** 内存见证仅为测试fake，不提供重启持久性或生产独立故障域。生产见证必须由独立回滚/故障域中的持久线性化CAS服务提供；同机第二个SQLite文件不够。Anchor与见证之间仍无分布式原子事务，未知结果必须fail-closed并人工协调。
- **状态：** IN_PROGRESS，待专项和全库CI验证。


## CNC Knowledge Base — Round107（Anchor 独立单调性见证，2026-11-29，Asia/Shanghai）

- **目标：** 使Round106 Anchor整库旧快照回滚可由Anchor数据库之外的单调见证识别。
- **新增实现：** `scripts/spare_parts_provider_grant_floor_witness_monotonicity.py`，提供MonotonicityWitness协议、MonotonicityGuardedAnchor和仅用于测试的InMemoryMonotonicityWitness。状态摘要覆盖checkpoint digest与pending transition ID/attestation digest/expected checkpoint digest；受保护读写前核对外部记录，状态改变后以CAS推进外部序号和hash chain。
- **专项测试：** commit后旧快照恢复、prepare前快照恢复、外部见证记录缺失、Anchor操作提交后外部CAS故障导致未知结果等场景均按预期拒绝/保持fail-closed。
- **首轮CI问题：** Run 46254170408中4项新测试因fixture常量未定义失败；已修复并提交 `2d01333aa78105253a3bcb859f2149af5107756d`，最终CI通过。
- **最终CI：** [Knowledge Quality Run 46254273077](https://github.com/rexyll/cnc-knowledge/actions/runs/46254273077)，head `2d01333aa78105253a3bcb859f2149af5107756d`，两个必需Job均success；全库872项unittest运行、40项环境跳过；knowledge lint 0 errors / 5 warnings；结构/data 0 errors；CH17离线模拟30项、failed=0、external_connections=NO、writes=NO；CH12 numerical resource job success。
- **安全限制：** InMemory witness volatile，仅为测试fake；生产仍需独立故障/回滚域中的durable linearizable CAS服务，具备认证、审计、防回滚、防删除。Anchor提交与外部CAS无共同原子事务；未知结果不自动协调。未接入生产业务。
- **生产边界：** Production Unified schema-v2仍是唯一authority；未执行迁移、Restore、激活或Cutover。
- **状态：** DONE（协议参考实现与CI通过；生产单调见证服务未交付）。



## CNC Knowledge Base — Round108（独立单调见证远程服务生产级协议，2026-11-29，Asia/Shanghai）

- **Repository / branch：** rexyll/cnc-knowledge / main；仅在main操作，未创建分支。
- **目标：** 将Round107的MonotonicityWitness接口契约细化为可实现、可验收的远程服务协议，明确服务自身的线性一致性、身份授权、签名回执、幂等未知结果、HA和灾备边界。
- **交付：** 新增`docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-monotonicity-service-protocol.md`。定义不可变单调记录模型、GetHead/Initialize/AdvanceCAS/GetRequest/Audit API、quorum线性化CAS、exact request_id重试和签名receipt；定义mTLS、SAN/EKU、RBAC/ABAC、双人审批、KMS/HSM签名密钥轮换；定义3/5节点多数派、无quorum fail-closed、隔离恢复、独立高水位根、备份防回滚和RPO/RTO UNKNOWN原则。
- **技术选型：** 对Etcd、独立云托管服务和硬件信任根进行条件式评估；Etcd仅作为首个参考候选，必须处于独立账号/运维/备份域，并由另一个独立高水位根保护，不能把Etcd自身快照当作反回滚根。
- **故障矩阵：** 新增MW-01～MW-35，覆盖成员故障、失去quorum、网络分区、CAS竞争、幂等键复用、响应丢失、Anchor旧快照、服务自身备份回滚、mTLS/RBAC、双人审批、签名密钥轮换、审计篡改、磁盘故障和恢复。
- **限制：** 本轮仅协议设计；未实现远程服务/客户端adapter，未配置真实PKI/RBAC/KMS/HSM/硬件根，未运行多区集群、灾备或故障注入测试；无生产SLA或RPO/RTO声明。Production Unified schema-v2仍为唯一生产authority；不执行迁移、Restore、激活或Cutover。
- **最终验证：** [Knowledge Quality Run 46255927941](https://github.com/rexyll/cnc-knowledge/actions/runs/46255927941) 两个必需Job均success；全库872项unittest运行、40项环境跳过；CH12数值资源测试通过；CH17离线模拟30项、failed=0、external_connections=NO、writes=NO；knowledge lint 0 errors；结构/data检查0 errors。
- **状态：** DONE（2026-11-29；协议设计和文档同步通过main Knowledge Quality CI，生产远程服务仍未实现）。



## CNC Knowledge Base — Round 109 计划（独立单调见证服务本地契约参考实现，2026-11-29，Asia/Shanghai）

- **基线：** 仓库main HEAD b4dd68276e656a880ed8ca5047e9adb0e14c5c2e；Round108远程服务协议已完成，当前MonotonicityWitness只有进程内最小接口fake。
- **目标：** 构建仅供测试的进程内服务端契约模型，补齐显式bootstrap、线性化CAS、request_id幂等、GetRequest未知结果恢复、Ed25519签名receipt、append-only audit及服务epoch。
- **核心不变量：** CAS比较expected sequence和record digest；服务端生成严格+1 sequence；记录、幂等结果和receipt原子提交；同ID同请求返回原结果，同ID异请求拒绝；提交后响应丢失只能通过原request_id精确恢复；无quorum/服务不可用不允许旧head fallback。
- **测试计划：** bootstrap/namespace隔离、CAS竞争单赢家、request exact replay与ID reuse、提交前失败、提交后响应丢失、receipt签名与claims篡改、错误trust key、audit chain篡改、并发读写。
- **限制：** 本轮只计划本地volatile模型，不实现远程API、真实PKI/mTLS/RBAC、KMS/HSM、Etcd/Raft/quorum、持久化或独立高水位根；不接入Production Unified/SQLite Witness/Etcd业务authority，不执行迁移、Restore、激活或Cutover。Production Unified schema-v2仍为唯一生产authority。
- **状态：** PLANNED；代码、专项测试和Knowledge Quality CI尚未执行。


## Round 109 实施进度（2026-11-29）

- 已新增本地参考模块 `scripts/spare_parts_provider_grant_floor_witness_service.py` 和专项测试 `tests/test_spare_parts_provider_grant_floor_witness_service.py`。
- 已新增实现边界文档 `docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-monotonicity-service-reference-model.md`。
- 当前实现范围：显式Initialize、GetHead、双字段AdvanceCAS、GetRequest、AuditRange、request_id幂等、提交前失败/提交后响应丢失/服务不可用故障注入、Ed25519签名回执和固定公钥验签、审计链完整性、并发单赢家、namespace隔离和调用方状态对象隔离。
- 首轮CI曾因namespace正则定义遗漏而失败，已修正；后续提交正在重新验证。不得把早期失败运行标记为通过。
- **状态：IN PROGRESS。** 本地volatile fake不提供远程API、跨进程持久性、真实quorum、mTLS/RBAC、KMS/HSM或独立高水位根；未接入生产authority，不执行迁移、Restore、激活或Cutover。


## Round 109 质量门禁结果与下一步（2026-11-29）

- **通过提交：** `5cf26ab0910dc6a17206b6de37f2fcf74db0a5cf`。
- **Knowledge Quality：** [Run 46258604499](https://github.com/rexyll/cnc-knowledge/actions/runs/46258604499)，两个必需Job均success。
- **全库单元测试：** 888项运行，40项环境跳过，结果OK。
- **本地服务模型覆盖：** 显式bootstrap、双字段CAS、request_id幂等/ID复用拒绝、提交前失败、提交后响应丢失后GetRequest恢复、服务不可用fail-closed、Ed25519签名回执及固定公钥/key_id验签、claims篡改、严格checkpoint/pending完整元组、namespace隔离、并发单赢家、record/audit链篡改检测、调用方状态对象隔离。
- **过程纠错：** CI曾发现namespace正则定义遗漏和一条旧测试断言仍使用嵌套旧state字段；均已修正。修正后通过提交的CI结果如上，早期失败运行不计入验收。
- **下一步：** 新增Round107 MonotonicityWitness接口适配器，验证Initialize/Read/Advance到本地服务API的映射，并对Guarded Anchor执行提交前失败、提交后响应丢失、CAS冲突和恢复未知结果的故障语义联测。
- **状态：** IN PROGRESS。实现仍为进程内volatile fake；不具备生产持久性、独立故障域、真实quorum、mTLS/RBAC、KMS/HSM或独立高水位根；未接入生产authority，不执行迁移、Restore、激活或Cutover。


## Round 109 — Round107接口适配与故障语义联测（2026-11-29）

- **新增适配器：** `scripts/spare_parts_provider_grant_floor_witness_service_adapter.py`，实现Round107 `MonotonicityWitness` 的initialize/read/advance协议形状。
- **摘要兼容：** Round107 protocol record digest与服务端record digest不同；适配器转换并映射两种摘要。Guarded Anchor接口仍暴露Round107 digest，服务端AdvanceCAS仍使用服务digest，避免将服务端内部格式泄漏给既有Guarded Anchor。
- **Guarded Anchor联测：** 正常prepare/commit；提交前失败后GetRequest证明未提交并以原request_id和原请求精确重试；提交后响应丢失后通过原request_id恢复；服务不可用时不返回旧head并fail-closed。
- **CI验收：** [Knowledge Quality run 46259289180](https://github.com/rexyll/cnc-knowledge/actions/runs/46259289180)，两个必需Job均success；全库905项单元测试运行、40项环境跳过；CH12数值资源测试143项通过。
- **过程纠错：** 第一版适配器直接透传服务digest导致与Round107 Guarded Anchor摘要不兼容；CI捕获后已增加双摘要映射并重新通过。早期失败运行不计入最终验收。
- **下一步：** 测试两个独立适配器实例共享同一服务时的head读取、CAS竞争和未知结果恢复；明确进程重启后请求ID的持久化限制；完善服务协议边界文档。
- **状态：** IN PROGRESS。所有实现仍是进程内volatile test fake；没有远程网络、持久性、真实quorum、mTLS/RBAC、KMS/HSM或独立高水位根；未接入生产authority，不执行迁移、Restore、激活或Cutover。


## Round 109 多适配器与客户端未知请求恢复（2026-11-29）

- **多实例摘要恢复：** 两个独立 `MonotonicityWitnessServiceAdapter` 实例共享一个本地服务；新实例即使没有本地digest映射，也能从当前service head重算Round107 protocol digest并恢复service digest映射。
- **并发CAS：** 两个适配器基于同一旧head并发调用AdvanceCAS，服务锁序列化提交，严格只有一个成功，另一个得到CAS conflict。
- **未决request_id：** 适配器在进程内缓存(operation, witness, namespace, request digest)到request_id映射。若操作结果未知且GetRequest不可用，后续同一请求继续使用原request_id；服务恢复后先查GetRequest，若明确不存在才重试原request_id和原canonical request。该缓存不跨进程重启，也不替代生产客户端durable request journal。
- **CI验收：** [Knowledge Quality run 46259766192](https://github.com/rexyll/cnc-knowledge/actions/runs/46259766192)，两个必需Job均success；全库908项单元测试运行、40项环境跳过；CH12数值资源测试Job成功。
- **下一步：** 评审客户端durable request journal与服务端持久化/共识边界；补齐进程重启后的unknown-outcome限制说明；完成Round109最终文档审查和全库CI。
- **状态：** IN PROGRESS。模型及适配器均为进程内volatile test fake；未实现持久化服务、真实quorum、远程API、mTLS/RBAC、KMS/HSM或独立高水位根；未接入生产authority，不执行迁移、Restore、激活或Cutover。


## Round109 结项与Round110计划（2026-11-29）

- **Round109结项：** DONE。服务本地参考模型、Round107协议适配器、双摘要映射、Ed25519签名回执、request幂等、提交前精确重试、提交后响应丢失恢复、服务不可用fail-closed、严格状态元组、record/audit链完整性、多适配器摘要恢复及并发单赢家均已实现。
- **最终CI：** [Knowledge Quality run 46259935065](https://github.com/rexyll/cnc-knowledge/actions/runs/46259935065)，两个必需Job均success；全库908项单元测试运行、40项环境跳过；CH12数值资源Job成功。
- **边界：** 服务仍为进程内volatile fake；客户端未决request_id缓存不跨进程重启。没有生产远程API、持久化、真实quorum、mTLS/RBAC、KMS/HSM或独立高水位根。

## Round110 计划：客户端Durable Request Journal本地参考模型

- 新增独立SQLite本地journal，发送前事务性保存request_id、operation、witness/namespace、canonical request bytes/digest、expected head及PENDING状态。
- 进程重启后扫描PENDING/OUTCOME_UNKNOWN，先用原request_id查询GetRequest；有已提交receipt则按固定trust key验签并核对request digest；服务明确未提交才重发完全相同的request；服务不可用或结果仍未知则fail-closed。
- Journal记录不可原地改写；篡改、摘要不符、request_id复用、service epoch/key/trust revision不符均隔离。
- 测试崩溃点、响应丢失、重启恢复、并发恢复、服务不可用及journal篡改。
- 仅本地测试SQLite，不保存私钥或凭证，不连接生产服务，不将本地磁盘journal视为独立防回滚authority。
- **状态：PLANNED。**


## Round110 首个实现阶段（2026-11-29）

- 新增 `scripts/spare_parts_provider_grant_floor_witness_request_journal.py`：SQLite本地客户端request journal，file-backed配置WAL + synchronous FULL，使用BEGIN IMMEDIATE事务。
- 新增 `tests/test_spare_parts_provider_grant_floor_witness_request_journal.py`：覆盖persist-before-send、request digest与Round109服务协议一致、request ID幂等/冲突、OUTCOME_UNKNOWN重启恢复、proof-gated exact retry、COMMITTED/REJECTED终态、SQLite不可变触发器、request/event篡改检测、输入校验和并发重复登记。
- 新增 `docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-client-request-journal.md`，明确本地SQLite可检测一般篡改但不能抵抗有文件权限攻击者的重写/回滚；不存储凭证，不验证签名，不连接生产服务。
- **CI：** 代码提交 `8b8700dbe6fd878d54086691dbe90b12d2438cb2` 对应Knowledge Quality两个必需Job通过；全库919项测试运行、40项环境跳过；CH12资源测试Job成功。
- **下一步：** 将journal与Round109 adapter做本地集成，保证先落盘再发送；用模拟服务覆盖提交成功、响应丢失、服务明确未提交和进程重启后的GetRequest/精确重放。
- **状态：** IN PROGRESS。journal仅为客户端本地恢复记录，不是独立anti-rollback authority；服务端仍是volatile fake。


## Round110：Durable Client Request Journal（2026-11-29）

- 新增 `scripts/spare_parts_provider_grant_floor_witness_request_journal.py`：SQLite WAL、synchronous=FULL、RFC8785 canonical request、request digest、不可变request/event行、PENDING/OUTCOME_UNKNOWN/COMMITTED/REJECTED状态及SHA-256 append-only event chain。
- 精确重试要求服务明确证明原请求未提交；保持原request_id和canonical request不变。进程重启后可重新打开journal并枚举未决请求。
- 专项测试覆盖重复请求幂等、ID复用拒绝、重启恢复、proof-gated retry、终态、SQLite不可变触发器、request/event篡改和并发重复prepare。
- 新增参考文档 `docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-request-journal-reference-model.md`，明确journal仅为本地客户端持久化，不是独立防回滚authority；当前mark_committed只接收摘要，不能替代receipt验签。
- 顺手修复Round109 adapter eager setdefault导致request_id factory被无谓调用的问题，改为惰性分配并加入断言。
- **CI：** [Knowledge Quality run 46260863461](https://github.com/rexyll/cnc-knowledge/actions/runs/46260863461)，两个必需Job成功；全库918项运行、40项环境跳过；CH12数值资源测试143项通过。
- **下一步：** 实现journal与Round109服务fake的端到端coordinator：先持久化再发送；超时后GetRequest；固定service/epoch/key/trust revision验签；服务证明未提交后原样重试；跨进程重启故障注入。
- **状态：** IN PROGRESS。服务fake仍为进程内volatile；SQLite journal不是独立高水位根；未连接生产authority，不执行迁移、Restore、激活或Cutover。


## Round110 端到端客户端恢复联测（2026-11-29）

- 新增 `scripts/spare_parts_provider_grant_floor_witness_durable_client.py`：DurableWitnessClient实现先落盘后发送；重启恢复时优先GetRequest；服务明确未提交后才使用原request_id和原canonical payload重试。
- receipt校验使用调用方固定公钥，并绑定service_id、service_epoch、key_id、trust_revision、policy_revision、request_id、request_digest、operation、witness/namespace和record digest。
- 如果服务已有提交结果但receipt/trust验证失败，journal状态保持OUTCOME_UNKNOWN，不写入COMMITTED，也不盲目重发。
- Round109 `MonotonicityWitnessServiceAdapter` 增加可选SQLite journal集成，Round107 Guarded Anchor可沿用现有协议形状。
- 专项联测覆盖Initialize、AdvanceCAS、提交前失败、提交后响应丢失后重启恢复、服务不可用后重启恢复和epoch不匹配。
- **CI：** [Knowledge Quality run 46261609378](https://github.com/rexyll/cnc-knowledge/actions/runs/46261609378)，两个必需Job成功；全库925项运行、40项环境跳过；CH12资源测试143项通过。
- **下一步：** journal损坏/事件链删改、trust revision和key rotation、多个客户端进程并发恢复、adapter journal与DurableWitnessClient状态语义一致性审查。
- **状态：** IN PROGRESS。服务fake仍是volatile；本地journal不是独立防回滚authority；未连接生产authority，不执行迁移、Restore、激活或Cutover。


## Round110 adapter GetRequest-first恢复补强（2026-11-29）

- 可选SQLite journal的Round107 adapter路径在任何重放前先用原request_id查询GetRequest；已有结果则验签后更新journal；只有服务明确返回WitnessNotFound才重放原请求；服务不可用则保留OUTCOME_UNKNOWN并fail-closed。
- 新增测试：首次Initialize在commit后丢失响应，adapter通过GetRequest恢复；关闭并重开journal后再次调用相同Initialize，find_request返回同一request_id，GetRequest-first恢复，不分配替代ID。
- **CI：** [Knowledge Quality run 46262085892](https://github.com/rexyll/cnc-knowledge/actions/runs/46262085892)，两个必需Job成功；全库926项运行、40项环境跳过；CH12 143项通过。
- **下一步：** 事件链删除/重排/合法重算篡改、service epoch/key/trust/policy revision轮换、跨进程并发恢复及journal损坏隔离。
- **状态：** IN PROGRESS。服务fake仍为volatile；SQLite journal不是独立防回滚authority。


## Round110 并发恢复与完整性验证（2026-11-29）

- 新增首个journal事件被删除（绕过SQLite触发器）的检测；事件序列缺失时verify_integrity拒绝。
- 新增trust_revision不匹配场景：服务端结果即使已提交，客户端无法在固定信任配置下验签/确认时，journal保持OUTCOME_UNKNOWN，不能写成COMMITTED。
- 两个独立SQLite连接的客户端并发恢复同一OUTCOME_UNKNOWN请求。修复竞争：另一客户端已将journal推进到COMMITTED/REJECTED时，当前客户端重读并接受终态，不会再发起retry授权或重新发送。
- Round107 adapter journal支持按operation/witness/namespace/canonical payload定位已有request，重启后GetRequest-first恢复Initialize和AdvanceCAS，复用原request_id。
- **CI：** [Knowledge Quality run 46262626337](https://github.com/rexyll/cnc-knowledge/actions/runs/46262626337)，两个必需Job均success；全库934项运行、40项环境跳过；CH12资源测试Job成功。
- **下一步：** 明确本地hash chain无法抵抗攻击者整体重写数据库并重算hash的限制；测试key rotation/service epoch变更、并发Initialize/AdvanceCAS及journal文件恢复策略。
- **状态：** IN PROGRESS。SQLite journal是客户端崩溃恢复工具，不是独立防回滚authority；Round109 service fake仍为进程内volatile。


## Round110 恢复与信任轮换专项验证（2026-11-29）

- **AdvanceCAS崩溃恢复：** 新增服务已提交但响应丢失后关闭/重开SQLite journal，再通过原request_id恢复AdvanceCAS结果。
- **签名key轮换：** 使用新key_id/public key签名的服务结果，旧trust必须拒绝并保持OUTCOME_UNKNOWN；更新固定key identity/public key/trust revision后，可对同一request_id执行GetRequest并完成恢复。
- **适配器跨重启AdvanceCAS：** 新增service `get_record(sequence)`和journal `find_advance_request`；新adapter从journal中的原请求恢复service-native expected digest，再读取历史记录验证Round107 protocol digest，最后GetRequest-first恢复原结果，不分配替代request_id。
- **最新CI：** [Knowledge Quality run 46263008402](https://github.com/rexyll/cnc-knowledge/actions/runs/46263008402)，两个必需Job均success；全库936项单元测试运行、40项环境跳过；CH12数值资源测试143项通过。
- **下一步：** 完成Round110最终审查：统一DurableWitnessClient与adapter journal状态转换语义；明确本地SQLite event chain无法独立防止有权限攻击者对整个文件做tail truncation/rollback；检查trust revision/key/policy变化的fail-closed路径。生产独立服务仍不在本轮范围。
- **状态：** IN PROGRESS。服务端仍为volatile fake；客户端SQLite不是独立anti-rollback authority；未接入生产authority，不执行迁移、Restore、激活或Cutover。


## Round110 结项（2026-11-29）

- **状态：DONE。** 完成SQLite durable request journal、DurableWitnessClient coordinator、Round109 adapter可选journal集成、GetRequest-first、同request_id/同canonical payload精确重试、Initialize与AdvanceCAS跨journal重启恢复。
- **信任与完整性：** receipt固定公钥/服务ID/epoch/key ID/trust revision/policy revision校验；key rotation、epoch/policy mismatch、record payload tampering、journal request/event tampering、event deletion和canonical request lookup integrity均有测试。
- **并发：** 两个独立SQLite client connections对同一OUTCOME_UNKNOWN请求并发恢复，服务端幂等且journal终态协调；adapter并发CAS仍单赢家。
- **最终CI：** [Knowledge Quality run 46263404626](https://github.com/rexyll/cnc-knowledge/actions/runs/46263404626)，两个必需Job均success；全库937项测试运行、40项环境跳过；CH12数值资源测试143项通过。
- **明确限制：** 服务端为volatile fake；SQLite journal的hash chain/trigger不能抵抗有文件权限攻击者重写整个数据库、tail truncation或恢复旧快照；没有生产独立故障域或anti-rollback authority。

## Round111计划：独立单调见证服务生产就绪架构与威胁模型

- 对比Etcd/Raft与托管一致性数据库，确定线性化CAS、quorum、服务epoch、请求结果保留和独立高水位方案。
- 明确信任域：独立管理/故障域、PKI/mTLS、RBAC/ABAC、KMS/HSM、key rotation、receipt验证、不可变审计。
- 建立故障与攻击模型：rollback/delete/fork、管理员滥用、凭证泄漏、key compromise、quorum loss、网络分区、响应丢失、备份回滚和跨域灾备。
- 输出ADR、trust-boundary diagram、threat model、failure matrix、运维/灾备checklist和production acceptance criteria。
- **限制：** 只做设计和离线验证，不部署、不连接生产、不执行迁移、Restore、激活或Cutover。
- **状态：PLANNED。**


## Round110 服务epoch边界加固（2026-11-29）

- **发现的问题：** 旧service epoch的请求可能已提交但响应丢失；若服务端重启/替换后丢失请求幂等缓存，新epoch的GetRequest(NotFound)不能证明旧epoch未提交，若继续沿用旧request_id向新epoch重放，会跨服务代际执行不安全重试。
- **实现：** Round109参考服务新增expected_service_id与expected_service_epoch条件；Initialize、AdvanceCAS、GetRequest、GetHead、GetRecord在服务锁内、查询幂等缓存或修改状态前校验条件。DurableWitnessClient和Round107 adapter在GetRequest和精确重试/读路径传递调用方固定的服务身份及epoch。
- **回归测试：** 错误固定epoch首发前拒绝且不产生服务端写入；模拟旧epoch在响应丢失前已提交，再用空状态新epoch实例恢复，客户端保持OUTCOME_UNKNOWN且新实例不产生记录。
- **安全边界：** 仅为本地volatile fake的原子条件校验。生产远程API必须在认证请求和服务端原子事务中强制expected service ID/epoch；客户端单独预检查无法消除TOCTOU。fake构造时指定的epoch不是耐久或独立单调信任根。
- **状态：** IN_PROGRESS，待专项测试与Knowledge Quality CI验证。


## Round110 服务epoch边界验收结果（2026-11-29）

- **修复提交：** `4b463cf399bda6f8ded672e784031578f562d210` 实现服务端expected service ID/epoch原子前置条件；`735ca7bfc0b14106b3788e51f1530fc2534f500a` 修正tampering测试double对新参数的透传。
- **首轮问题：** run 46263825737仅有一个既有TamperingReadService测试double未接收新增关键字参数，导致TypeError；修复后未再出现同类失败。
- **最终CI：** [Knowledge Quality run 46263869417](https://github.com/rexyll/cnc-knowledge/actions/runs/46263869417)，两个必需Job均success；全库938项测试运行、40项环境跳过；CH12数值资源143项通过；knowledge lint 0 errors（结构/data检查通过）。
- **验收结论：** 旧epoch请求提交后丢失响应，切换到空状态新epoch服务时，旧客户端不能因新实例GetRequest未找到而重放；journal继续OUTCOME_UNKNOWN，替代服务不产生记录。错误固定epoch的初始请求在服务端原子边界被拒绝，保持PENDING且无副作用。
- **Round110状态：DONE。** 仅代表本地参考模型和测试范围完成，不代表生产服务已交付。
- **生产限制：** 服务fake仍为volatile；epoch数值不具备持久单调性或独立信任根；真实服务需在认证API/原子事务中强制expected service ID/epoch，并用独立故障域保护epoch与高水位。SQLite本地hash chain不能防御具备文件权限者整体重写、tail truncation或旧快照回滚。


## Round110补充结项：service epoch原子fencing（2026-11-29）

- **风险：** 旧服务epoch可能已经提交请求但响应丢失；若服务端volatile幂等缓存随实例替换而丢失，新epoch的GetRequest(NotFound)不能证明旧epoch未提交。若客户端跨epoch重放原request_id，可能在新服务代际重复执行。
- **实现：** DurableWitnessClient和Round107 adapter在GetRequest、Initialize、AdvanceCAS、GetHead、GetRecord请求中传递调用方固定的service_id/service_epoch；本地服务在同一锁区间、检查幂等缓存/读取head/写入前校验expected service generation。epoch mismatch不是NotFound，不授权重试。
- **测试：** 错误epoch首发前拒绝且无服务端写入；旧epoch提交后响应丢失，换成无历史记录的新epoch实例后，旧客户端保持OUTCOME_UNKNOWN且新实例没有记录；不能跨epoch重放。
- **CI：** [Knowledge Quality run 46263869417](https://github.com/rexyll/cnc-knowledge/actions/runs/46263869417)，两个必需Job均success；全库938项单元测试运行、40项环境跳过；CH12 143项通过。
- **边界：** 本地fake的epoch由构造参数指定，不是耐久或独立单调信任根；生产服务必须在认证API和服务端原子事务中强制epoch precondition，客户端预检查本身不能消除TOCTOU。
- **Round110状态：** DONE；Round111将把独立epoch/high-water保护纳入生产就绪架构和威胁模型。


## Round111启动：生产就绪架构与威胁模型（2026-11-29）

- **前置状态：** Round110已DONE；最终代码验证run 46263869417和文档同步run 46264028348两个必需Job均成功。
- **既有设计复核：** 复核Round104 EWA、Round107 Guarded Anchor、Round108远程Witness协议、Round109 volatile service fake与Round110 durable journal/service epoch fencing。确认本地fake与SQLite journal均不能构成生产独立防回滚根。
- **官方平台资料比较：** 核对etcd v3.6 API一致性/快照恢复、Spanner external consistency/strong reads、DynamoDB读一致性/事务/Global Tables、Azure Cosmos DB Strong一致性限制。设计文档登记官方来源URL和查阅日期。
- **首版交付：** 新增生产就绪架构/ADR/威胁模型文档；新增32项威胁/故障矩阵ASSET-000093和32项生产验收门禁ASSET-000094，均归档于CH17 `resouces` 并登记索引。
- **首要安全议题：** service epoch必须由独立Root Authority发放并检查，不能只依赖进程自身配置；HSM/KMS签名与数据库事务并非天然原子，receipt的签名、存储和GetRequest read-back必须有确定协议。
- **状态：** IN PROGRESS，待Knowledge Quality CI、CSV结构检查和下一轮设计细化。未创建/访问云资源、证书、密钥或生产服务；无迁移、Restore、激活或Cutover。


## Round111同步high-water提交协议补强（2026-11-29）

- **发现的设计缺口：** 若独立root仅周期性/异步锚定，服务整体回滚到最近锚点之后，仍可能丢失已向客户端确认的未锚定记录；不能宣称所有已确认写入均具备零回滚保护。
- **设计修正：** 严格模式下每笔已确认AdvanceCAS须先将完整确定性envelope写入独立不可变对象归档，再由独立Epoch/High-water Root以CAS同步追加request ID/digest、namespace generation、sequence/record digest、archive version/digest及签名checkpoint；root append作为权威commit point，quorum DB仅从该envelope物化服务读模型。客户端仍persist-before-send，unknown outcome仍使用原request ID GetRequest恢复。
- **关键语义：** 已归档但未被root引用的envelope只是orphan，不得自动提升为提交；root提交后本地物化失败时必须按原request恢复；周期性root checkpoint只能声明其未锚定窗口，不能宣称保护全部已确认记录。
- **验收：** 新增G1-03门禁，验收清单由31项增至32项；新增风险R111-09，标记BLOCKING，要求验证root幂等、归档保留和步骤2–5所有崩溃窗口。
- **状态：** IN PROGRESS；本次为设计约束加固，尚无独立root实现或生产验证。

## Round111同步Root提交状态机与崩溃矩阵（2026-11-29）

- **架构一致性修正：** 修正原稿中“selected store单库原子提交”与独立Root/不可变归档/服务projection跨故障域模型的冲突。明确Root quorum transaction原子提交namespace high-water、request终态、envelope指针和Root audit；Witness服务数据库仅为可重放projection。
- **请求预留：** 新增Root PrepareRequest状态，按service ID/epoch、cluster ID、namespace generation、request ID绑定canonical request digest、expected head及固定key/trust/policy revision；同ID同digest幂等返回，异digest拒绝。不同request ID可并行预留同一head，最终只由CommitCAS单赢家。
- **不可变envelope：** 明确PutIfAbsent确定性对象键、精确version/digest读回、BindEnvelope不可变绑定；上传响应丢失时先查原对象，禁止覆盖或再生成不同内容。未被Root引用的对象只是orphan，不是提交。
- **Root提交和连续性：** Root CommitCAS原子校验service/cluster epoch、namespace generation、expected sequence/digest、reservation和envelope binding；提交记录后进入ROOT_COMMITTED_PENDING_CONTINUITY。随后每个Root commit必须同步追加独立Root Continuity Anchor并读回验证；只有两边证据一致才返回COMMITTED。投影滞后不回滚Root提交，按原envelope幂等重建。
- **未知结果语义：** 新增PREPARED、ENVELOPE_BOUND、ROOT_COMMITTED_PENDING_CONTINUITY、COMMITTED、REJECTED、ABORTED状态表。OUTCOME_UNKNOWN是客户端知识状态；Root/Anchor不可用不等于NOT_FOUND；新epoch NotFound不能授权旧请求重放；禁止新request ID、猜sequence或自动修改原payload。
- **Root-of-roots风险：** 明确Root本身也需独立连续性锚保护。终端anchor的不可回滚原语、删除/保留治理与灾难性妥协边界仍未选定/验证；新增R111-10 BLOCKING和G1-04门禁。R111-09保持BLOCKING。
- **新增资源：** `provider-grant-floor-witness-round111-synchronous-root-commit-crash-matrix-v1.csv`（ASSET-000095，32项，12列），覆盖请求预留、归档、绑定、Root CAS、Root连续性、签名、投影、epoch fencing、Root恢复；ASSET-000094由32项扩充为33项。
- **静态校验：** 新矩阵构造时通过列宽（12列）、唯一ID（32项）、初始状态枚举检查；该结果仅是文件生成/结构校验，不是服务故障注入或正式验收。所有场景仍PROPOSED_NOT_APPROVED / NOT_RUN。
- **边界：** 仅修改架构/计划/资源和历史文档；未实现Root/Anchor adapter，未运行真实分布式POC，未创建/连接云或生产服务；不执行迁移、Restore、激活或Cutover。Round111保持IN PROGRESS。

## Round111本地Root提交参考模型与崩溃恢复POC（2026-11-29）

- **新增实现：** `scripts/spare_parts_provider_grant_floor_witness_root_commit_reference.py`。使用SQLite Root authority保存PrepareRequest预留、namespace head、Root global append log与CommitCAS结果；使用独立SQLite continuity fake保存Root commit ID/position/digest的连续追加；使用本地content-addressed文件目录保存immutable envelope；使用独立SQLite serving projection演示Root提交后的幂等物化。
- **协议流程：** PrepareRequest绑定canonical request digest、service/epoch/cluster、namespace generation及expected head；archive PutIfAbsent原子发布内容寻址对象并精确读回；BindEnvelope固定对象version/digest；Root CommitCAS在一个SQLite事务中更新Root log、namespace high-water和请求状态；Root Continuity Anchor要求连续Root位置及前驱摘要；只有Root + continuity证据匹配后才将查询状态派生为COMMITTED。
- **恢复：** 支持PREPARED、ENVELOPE_BOUND、ROOT_COMMITTED_PENDING_CONTINUITY、COMMITTED（由Root/anchor读回派生）、REJECTED、ABORTED；OUTCOME_UNKNOWN仍为客户端知识状态。6个注入崩溃点覆盖Prepare、archive写入、Bind、Root Commit、continuity append和projection；重启后仅按原request_id/原payload继续。
- **安全加固：** archive改为临时文件fsync后硬链接原子发布，不覆盖既有摘要对象；continuity查验前先验证完整hash chain；service generation更换后旧prepared request不能跨epoch恢复；预提交abort保留ID tombstone。
- **新增测试：** `tests/test_spare_parts_provider_grant_floor_witness_root_commit_reference.py`，14项专项用例覆盖正常提交、六个crash window、幂等/ID复用、orphan envelope、archive篡改、continuity pending/gap、并发head CAS单赢家、projection lag恢复、epoch替换、Root restore落后anchor、anchor chain篡改、abort tombstone和candidate receipt非提交语义。
- **CI首轮失败与修复：** Knowledge Quality run [46267543108](https://github.com/rexyll/cnc-knowledge/actions/runs/46267543108)在新测试中发现Root恢复读取canonical request后未将expected_sequence/payload等字段暴露给状态机helper，导致14项测试路径中的请求恢复出现KeyError；已展平解码视图、调整abort测试语义，后续run待确认。该失败运行明确保留为FAIL，不得记为通过。
- **文档/索引：** 新增`provider-grant-floor-witness-root-commit-reference-model.md`；新增ASSET-000096并更新CH17 README、资源README、CH17 TaskPlan、根TaskPlan和本历史记录。ASSET-000093～000095仍均PROPOSED_NOT_APPROVED / NOT_RUN。
- **关键限制：** SQLite Root/continuity/archive/projection虽为不同本地文件，仍共享同机、同用户、同备份与管理员边界；无真正etcd/Raft共识、云/跨区独立域、WORM、真实HSM/PKI、Root-of-roots终端锚、dual-control或Round110 DurableWitnessClient网络接入。该POC仅验证本地状态机与崩溃语义，不能作为生产安全证明。R111-09和R111-10保持BLOCKING。
- **安全边界：** 未创建/访问云资源或生产服务；未连接Production Unified；未执行迁移、Restore、业务激活或Cutover。Round111保持IN PROGRESS。

## Round111 Root提交参考模型最终CI验收（2026-11-29）

- **最终提交：** `01bb23f63bb0af561a20a4c7527054765c169fd9`（`fix(ch17): persist continuity-chain predecessor digest`）。
- **最终Knowledge Quality：** [Run 46268102235](https://github.com/rexyll/cnc-knowledge/actions/runs/46268102235)，两个必需Job均success。Knowledge structure/data job：全库952项unittest运行，40项环境skip；fixture readiness PASS（0 errors / 5 warnings）；CH17离线模拟30项、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO；knowledge lint 0 errors。CH12 numerical resource tests job：143项通过。
- **失败原因闭环：** 首轮请求解码字段未展平；后续修正envelope仅绑定冻结canonical request，避免PREPARED/ENVELOPE_BOUND状态变化导致摘要不一致；连续性锚将Root log predecessor digest与Anchor自身链前驱digest分开维护，防止把两条hash chain混用；新增GetConfirmedHead，最新Root commit无匹配continuity entry时拒绝向客户端返回confirmed head。相关失败运行保留为历史，不计成功。
- **测试覆盖：** 14个本地专项测试方法，包含六个可注入持久化崩溃窗口、restart exact recovery、same-ID idempotency / changed-payload reuse拒绝、orphan envelope、archive tamper、continuity pending/gap/chain tamper、同head CAS单赢家、projection lag replay、epoch replacement、Root restore behind anchor、pre-commit ABORTED tombstone及candidate receipt非签名边界。
- **结论：** Round111本地Root commit状态机参考模型完成当前本地契约范围验证；不代表etcd/Raft或跨故障域生产验证，不证明独立Root Continuity Anchor、WORM/HSM、真实mTLS/RBAC或Root-of-roots安全。ASSET-000093～000095仍全部PROPOSED_NOT_APPROVED / NOT_RUN；R111-09/R111-10继续BLOCKING。Round111维持IN PROGRESS。



## Round111 Durable Root Client集成（2026-11-29）

- 新增 `scripts/spare_parts_provider_grant_floor_witness_root_durable_client.py`：Root专用 `SQLiteRootCommitClientJournal` 与 `DurableRootCommitClient`；新增 `tests/test_spare_parts_provider_grant_floor_witness_root_durable_client.py`。
- **不复用Round110摘要格式：** Round110格式为Witness Service v1，Round111请求还绑定service ID/epoch/cluster、namespace generation、expected sequence/digest、key ID、trust revision和policy revision，且使用Root专用digest domain。共用Root侧`build_root_request`和`root_request_digest`，确保本地journal canonical bytes与Root保留请求完全一致；Round110接口保持兼容。
- **恢复语义：** 客户端发送前持久化；恢复时GetRequest-first；已存在请求按原ID继续；只有同一固定service ID/epoch/cluster权威查询为NotFound时才为OUTCOME_UNKNOWN请求追加精确重试授权；Root/Continuity exact proof验证后本地才标记COMMITTED。
- **测试覆盖：** 六个持久崩溃窗口重启恢复、已Root提交但待Continuity时不重复提交、GetRequest不可用保持unknown、generation rollover拒绝旧请求重放、同ID幂等/变payload拒绝、CAS冲突终态、双客户端并发与journal事件篡改。
- **失败与修复记录：** 首轮新增测试CI run `46268808045` 发现两个并发客户端都验证同一Root commit后，journal可能出现`COMMITTED → COMMITTED`竞态；后续改为终态转移幂等。run `46268870437`进一步暴露request ID正则结束锚双重转义，导致14项测试失败；修复后当前main代码提交为`742bedff8a8d17fc78d73f09226de98d51bcbc1b`。这些失败均保留，不能算作验收通过。
- **CI状态：** 最新代码提交触发的Knowledge Quality run `46268911341` 当时仍pending；后续将以包含文档/任务记录的最新main-head workflow验收为准。
- **安全边界：** 本地fake；SQLite journal/Root/Continuity/archive仍共享主机和管理域。无真实远程Root transport、PKI/mTLS、RBAC、HSM、WORM、Root-of-roots或生产DR。ASSET-000093/094/095仍`PROPOSED_NOT_APPROVED / NOT_RUN`，R111-09/R111-10仍BLOCKING。


### Round111 Durable Root Client integration — final CI acceptance (2026-11-29)

- **Final code/test head:** `004332aa56adf7320713a020699bac38b436be56`; final [Knowledge Quality run 46269488349](https://github.com/rexyll/cnc-knowledge/actions/runs/46269488349) completed successfully. Both required jobs passed.
- **Full repository tests:** 962 tests ran successfully; 40 environment-gated tests were skipped.
- **CH12 numerical resources:** 143 tests passed.
- **Knowledge structure and data quality:** `RESULT: PASS (0 errors)`; current lint scan includes 200 Markdown files and 655 internal links.
- **CH17 simulation:** 30 scenarios simulated, 0 failures; `business_test_status=NOT_RUN`, `external_connections=NO`, `writes=NO`. This is offline fixture validation, not a business acceptance test.
- **Concurrency defects found and fixed:** run `46269107135` exposed a delayed `BindEnvelope` replay after another coordinator had advanced a request beyond `ENVELOPE_BOUND`; run `46269333110` exposed a second race where a delayed coordinator attempted to reconstruct the envelope after the request had already advanced beyond `PREPARED`. The Root reference now permits only exact, deterministic envelope reconstruction/rebinding for already-bound forward states; differing references remain integrity errors, and an ABORTED-before-bind request remains blocked. Added regression coverage for post-commit envelope rebuild, exact bind replay, wrong-reference rejection and ABORTED tombstone preservation.
- **Earlier failures retained:** run `46268808045` exposed concurrent local journal `COMMITTED → COMMITTED`; run `46268870437` exposed the over-escaped request-ID regex; run `46269107135` and `46269333110` exposed the two Root recovery races above. These failed runs remain recorded as failures; final acceptance is based on run `46269488349`, not by rewriting their outcomes.
- **Implementation outcome:** Root-specific durable client journal and adapter now use byte-identical canonical request construction to the Root, retain Round110 journal compatibility, enforce persist-before-send/GetRequest-first/exact same-generation same-ID retry, and mark local COMMITTED only after Root plus exact continuity evidence verifies. The local synthetic integration suite has 9 test methods; Root reference suite now also checks monotonic exact-envelope replay.
- **Next work:** design/implement ordered Root-commit-to-continuity backlog reconciliation and validate interrupted batch recovery. R111-09/R111-10 remain BLOCKING; ASSET-000093/094/095 remain `PROPOSED_NOT_APPROVED / NOT_RUN`.
- **Security boundary unchanged:** all stores remain local and share host/filesystem/administrative control; no remote Root, independent failure domain, WORM, enterprise PKI/mTLS, RBAC/ABAC, HSM/KMS, Root-of-roots, production DR or production integration has been proven.


## Round111 Root Continuity backlog reconciler (2026-11-29)

- **Implementation:** added a bounded Root-to-Continuity backlog worker. Root proof slices are validated against canonical commit JSON and commit digest; batches are capped at 1024.
- **Durable cursor:** Continuity Anchor `head_position` is the only resume cursor. Each append is individually durable; after interruption, the next run resumes at the first position after the Anchor head.
- **Strict replay:** append idempotency now checks Root position, commit ID, commit digest and Root predecessor digest. Same ID at another position, or another ID/evidence at an occupied position, is rejected.
- **Concurrent recovery:** separate local workers use SQLite transactional append and confirm already-present entries only when all Root evidence matches.
- **Tests:** added `tests/test_spare_parts_provider_grant_floor_witness_root_continuity_reconciler.py` covering bounded 2/2/1 batches, empty backlog, mid-batch restart, range bounds, out-of-order gaps, exact replay, two workers, Root/Anchor tamper and stale Root restore.
- **CI:** source commit `d11e18a057571125021369f95e9afbb520b9dc10` first passed the existing suite; new test commit `72b33c62f5255ac658056e9e4d5b1b071bc1a2f6` is under validation. Final acceptance will cite the completed latest main-head run, not an intermediate code-only run.
- **Boundary:** all stores remain same-host local fakes. No network scheduler, cross-host coordination, WORM, PKI/mTLS, KMS/HSM or Root-of-roots has been implemented. R111-09 / R111-10 remain BLOCKING; formal matrices are still PROPOSED_NOT_APPROVED / NOT_RUN.


## Round111 Root Continuity 运维观测与失败分类（2026-11-29）

- **工作范围：** 在有界Root Commit → Continuity backlog reconciler上补齐只读预检与运维故障语义，不改变权威提交协议，不引入scheduler/background worker/自动重试。
- **代码：** 扩展scripts/spare_parts_provider_grant_floor_witness_root_commit_reference.py。新增RootContinuityBacklogSnapshot / RootContinuityBacklogState；inspect_backlog()只读验证完整Root/Anchor链并报告Root high-water、Anchor head、pending count、首个未锚定position及VERIFIED_DRAINED/VERIFIED_BACKLOG。批次结果同步暴露状态和下一待处理position。
- **失败分类：** 新增Root log integrity、Anchor chain integrity、Root-behind-Anchor、Root/Anchor divergence、Anchor evidence conflict等typed errors，以及classify_root_continuity_failure()稳定类别：CONTINUITY_GAP、ANCHOR_CHAIN_INVALID、ANCHOR_EVIDENCE_CONFLICT、ROOT_LOG_INVALID、ROOT_BEHIND_ANCHOR、ROOT_ANCHOR_DIVERGENCE、ROOT_GENERATION_MISMATCH、ROOT_REQUEST_CONFLICT、STORAGE_FAILURE等。所有类别automatic_retry_allowed=false；分类仅作观测和操作建议，不修改状态。
- **测试：** tests/test_spare_parts_provider_grant_floor_witness_root_continuity_reconciler.py由11个扩展为14个测试方法；新增read-only无写检查、backlog状态切换、错误分类和typed error验证。CI待运行，不提前记为通过。
- **资源：** 新增ASSET-000099 resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-continuity-operations-observability.md；同步CH17任务计划、正文README、资源README和ASSET索引。
- **数据限制：** Root log当前没有经过认证的commit timestamp；不使用文件mtime、客户端本地时钟或CI时间伪造backlog age。现阶段只提供位置/数量积压。吞吐、年龄告警、重试预算、SLO和batch阈值待生产架构/运维评审。
- **状态边界：** 仅本地SQLite合成参考模型；没有真实跨故障域、分布式调度或生产运维平台。R111-09/R111-10继续BLOCKING；ASSET-000093/094/095仍PROPOSED_NOT_APPROVED / NOT_RUN；不进行生产部署、云资源操作、迁移、Restore、激活或Cutover。


### Round111 Root Continuity 运维观测首轮CI失败记录（2026-11-29）

- **CI run：** [Knowledge Quality run 46275862593](https://github.com/rexyll/cnc-knowledge/actions/runs/46275862593)，对应main提交 f1fb8b4729ccbe7f036a46c14393e96f6879c57c。
- **结果：** Knowledge structure and data quality Job在全库单元测试阶段失败；976项测试运行，40项环境skip，1项ERROR。错误是新增分类测试使用RootGenerationMismatch时漏掉测试文件import，属于测试导入遗漏；不是生产/外部服务故障。该run保留为FAIL，不计为验收通过。
- **其他覆盖：** 新增14个Root Continuity reconciler专项方法中，读写预检、typed错误、Root log篡改等其余13项通过。CH12数值资源Job在本次读取时仍处于运行中；不把它单独作为全run验收。
- **修复：** 测试模块补充RootGenerationMismatch导入；继续执行新的main-head CI，只有两个必需Job均success才可更新最终验收状态。


### Round111 Root Continuity 运维观测与失败分类 — 最终CI验收（2026-11-29）

- **修复提交：** `1a0aad2e2e28f594bc5202706e74d8bc2881c785`（`test(ch17): fix Root continuity failure classification import`），只在main更新。
- **最终CI：** [Knowledge Quality run 46276043088](https://github.com/rexyll/cnc-knowledge/actions/runs/46276043088) completed/success；run的head_sha与main HEAD精确一致；Knowledge structure and data quality及CH12 numerical resource tests两个必需Job均success。
- **测试数据：** 全库 `Ran 976 tests` / `OK (skipped=40)`；CH12数值资源测试143项通过；strict knowledge validation `RESULT: PASS (0 errors)`，202 Markdown files、661 internal links；CH17模拟 `simulated=30; failed=0; business_test_status=NOT_RUN; external_connections=NO; writes=NO`。
- **功能验收：** 新增只读backlog inspection、状态/首个未锚定position、typed failure categories、operator动作建议及automatic_retry_allowed=false；Root Continuity专项套件14个方法通过。
- **首轮失败已保留：** run 46275862593在976项测试中有1个ERROR，原因是新增分类测试漏导入`RootGenerationMismatch`；修复提交只补该导入并保留首轮失败记录，新run通过。没有把失败run改写为成功。
- **资源：** ASSET-000099说明、ASSET-INDEX、CH17 TaskPlan、根TaskPlan和README已同步最终结果。
- **边界：** 当前只证明同机本地SQLite synthetic reference model；不证明真实分布式/跨故障域恢复、WORM、HSM/KMS、Root-of-roots或生产监控。没有可信commit timestamp，未报告积压年龄或SLO；没有scheduler、自动重试、云/生产访问、迁移、Restore、激活或Cutover。R111-09/R111-10继续BLOCKING，ASSET-000093/000094/000095仍PROPOSED_NOT_APPROVED / NOT_RUN。


## Round111 Root Commit可信时间证明协议设计（ADR-111-002，2026-11-29）

- **现存缺口：** Root/Anchor已有单调position和digest链，但没有能独立验签并绑定具体Root commit的可信时间证据。Root本机时钟、SQLite/file mtime、CI时间和普通应用日志不能作为可信commit time。
- **标准核验：** 查阅IETF RFC 3161、RFC 5816和RFC 8915。RFC 3161提供带messageImprint、UTC genTime、accuracy、policy、serial/nonce和TSA签名的proof-of-existence token；accuracy定义genTime上下界。RFC 5816更新TSA signer cert identifier支持ESSCertIDv2。RFC 8915保护NTP同步包身份/完整性/防重放，但不是对某个Root commit的长期签名时间戳。
- **拟议架构：** ADR-111-002采用两阶段时间证据：Root CommitCAS前intent token绑定canonical request、envelope digest、service generation和expected namespace head；Root CommitCAS后commit token绑定最终Root position、commit ID、predecessor digest和commit digest。Root commit core只绑定pre-token evidence digest；post token以sidecar bundle存储，bundle digest进入Continuity Anchor entry，避免循环摘要。
- **时间语义：** 两token的genTime/accuracy形成commit-time interval，不宣称精确点时间；监控时钟也必须有可信的current-time uncertainty interval，age按上下界三态判断（DEFINITELY_OVERDUE / DEFINITELY_WITHIN / INDETERMINATE）。
- **幂等/恢复：** RFC 3161 nonce仅做request-response相关性；项目还需要Time Authority的durable request ledger和GetTimestampRequest按原time_request_id返回原DER token。post-commit token缺失时保持ROOT_COMMITTED_PENDING_TIME_PROOF，不重复Root CommitCAS、不追加Anchor、不确认COMMITTED。
- **交付：** 新增ADR正文、资源说明ASSET-000100和16条时间证据故障矩阵ASSET-000101；同步生产架构ADR、CH17 TaskPlan、Root TaskPlan、README和历史记录。
- **状态/边界：** 设计草案，PROPOSED / NOT_APPROVED；未选择TSA vendor、trust policy、UTC source、accuracy阈值或多TSA方案。未调用真实TSA、未部署外部服务、未改Root/Anchor实现。R111-11对strict time-attested profile与time-based SLO为BLOCKING；R111-03/09/10继续BLOCKING；ASSET-000093～000095状态不变。


### Round111 Root Commit可信时间证明设计 — 仓库CI验收（2026-11-29）

- **提交：** `d868ee655c02c31de97e205ef97037b87f35a42e`；[Knowledge Quality run 46277392974](https://github.com/rexyll/cnc-knowledge/actions/runs/46277392974) completed/success，Knowledge structure and data quality与CH12 numerical resource tests两个必需Job均成功。
- **验收数据：** 全库 `Ran 976 tests` / `OK (skipped=40)`；CH12 143项通过；strict knowledge validation `RESULT: PASS (0 errors)`，204 Markdown files、665 internal links；CH17离线模拟 `simulated=30; failed=0; business_test_status=NOT_RUN; external_connections=NO; writes=NO`。
- **限制：** 此CI验证文档、索引、链接及既有测试，不是TSA token签发/验证测试，不验证真实UTC准确度、Time Authority serial/ledger防回滚、独立管理域或Root/Anchor分布式恢复。
- **设计状态：** ADR-111-002和ASSET-000100仍PROPOSED / NOT_APPROVED；ASSET-000101 16项时间证明故障矩阵仍PROPOSED_NOT_APPROVED / NOT_RUN；R111-11继续对strict time-attested profile和时间年龄SLO保持BLOCKING。


## Round111 Time Authority接口契约与耐久恢复语义（2026-11-29）

- **目标：** 将ADR-111-002中的Time Authority要求细化为provider-neutral API、状态机、远端能力等级和上线验收门槛；重点分析普通RFC 3161在“远端已签发、响应/原DER未持久化”窗口是否可安全恢复。
- **标准核验：** RFC 3161 §2.1要求每个新token的serial唯一，并明确该属性在服务中断/崩溃后保持；§2.4.1/2.4.2规定nonce可选、若请求含nonce则token必须原样回显，Accuracy字段可选且缺失时可从TSA policy等其他渠道取得精度；§3.3只定义可选poll transport。RFC 3161没有定义本项目的应用层稳定request ID和原token查询接口。RFC 5816允许ESSCertIDv2；RFC 8915保护NTP同步包，不替代commit专属token。
- **关键纠偏：** 相同nonce不保证TSA返回相同serial、genTime或DER token；本地TA journal不能恢复其持久化前丢失的远端签名副作用。新增C1原生上游幂等键、C2按客户端预选ID的durable lookup、C3普通RFC 3161三档能力；C3在SUBMISSION_UNKNOWN后必须保持OUTCOME_UNKNOWN且禁止自动重发。poll handle若只存在于丢失的初次响应，也不能算C2。
- **交付：** 新增ADR-111-003接口契约文档、ASSET-000102 27项契约/故障验收矩阵；同步ADR-111-002补充说明、CH17 TaskPlan、章节README、资源README、ASSET索引及根TaskPlan。
- **边界：** 仅协议/接口设计，无代码实现、无供应商选型、无真实TSA调用、无PKI/HSM/KMS或生产Root/Anchor连接。所有27项矩阵状态为PROPOSED_NOT_APPROVED / NOT_RUN；R111-11仍BLOCKING，不能宣称strict time-attested profile或age-SLO已验收。
- **CI：** 本次文档提交push后由Knowledge Quality workflow自动验证；提交和workflow结果以本文件后续验收记录为准，不将仓库lint/测试等同于远端TSA语义验证。


**Round111 Time Authority接口契约（ADR-111-003）— 仓库CI最终验收（2026-11-29）：** 提交 `b137b6825544053584abb7dbdd4b1253805103d9` 的 [Knowledge Quality run 46279076967](https://github.com/rexyll/cnc-knowledge/actions/runs/46279076967) completed/success，两个必需Job均成功：全库976项测试运行、40项环境skip；CH12数值资源测试143项通过；Knowledge lint 0 errors（205 Markdown files、673 internal links）；CH17离线模拟30项、0失败、business_test_status=NOT_RUN、external_connections=NO、writes=NO。  
本次只验证仓库文档、链接、既有测试和离线合成检查；27项ASSET-000102矩阵仍全部PROPOSED_NOT_APPROVED / NOT_RUN。CI没有调用真实TSA、没有测试远端C1/C2幂等/查询承诺、没有验证可信UTC、原DER远端恢复或生产Root/Anchor。ADR-111-003仍PROPOSED / NOT APPROVED；R111-11仍BLOCKING。


## Round111-TAI-01 Time Authority本地耐久参考模型（2026-11-29，实施中）

- **任务计划：** 已登记在根TaskPlan及CH17子计划；状态IN_PROGRESS。
- **实现草案：** 新增本地SQLite Time Authority journal、固定authority ID/epoch/cluster、原始请求bytes与request digest、append-only事件链、内容寻址Token合成字节归档，以及C1/C2/C3 synthetic provider能力模型。
- **测试草案：** 新增32项专项unittest，覆盖request ID冲突、响应丢失、提交窗口崩溃、C1/C2 exact recovery、C3 unknown不重发、并发、epoch/profile mismatch、错误nonce隔离、归档损坏和事件链篡改。
- **资源：** 新增参考模型边界文档和ASSET-000103测试矩阵；矩阵初始状态PENDING_CI。
- **严格边界：** Token字节是明确标记的synthetic JSON，不是RFC 3161 DER/CMS，不含签名，不证明UTC；Provider是本机fake，不能证明真实供应商C1/C2承诺或独立故障域。没有接入真实TSA/Root/Anchor，没有生产部署或密钥材料。
- **后续验收：** 先由Knowledge Quality运行专项和全库测试；只有CI通过后才将本地矩阵更新为synthetic-test pass。生产ADR审批及R111-11继续BLOCKING。


### Round111-TAI-01 第二轮能力与代际fencing加固（2026-11-29）

- Provider capability（C1/C2/C3）和provider epoch已加入不可变TimeRequestContext及canonical request digest，Provider提交/查询/恢复路径均核对profile ID、revision、capability和epoch；不允许对未决请求静默降级或换代。
- C3无稳定操作查询句柄时，TOKEN_DURABLE记录不填充伪造provider_operation_ref；C1/C2只记录本地fake定义的稳定operation ID。
- journal完整性检查进一步绑定TOKEN_DURABLE行中的token digest、archive ref、provider operation ref与最后一条TOKEN_ARCHIVED_AND_READ_BACK事件；非durable状态不允许携带Token/archive元数据。
- 专项测试从28项扩展到32项；新增能力降级拒绝、provider epoch mismatch、C3无operation handle和durable row metadata tamper场景。当前加固提交待CI确认。


### Round111-TAI-01 本地Time Authority参考模型最终合成验收（2026-11-29）

- **实现提交：** `cdec7fd506df57de0bbc76f9d4a992c174771ecc`。
- **CI：** [Knowledge Quality run 46280507605](https://github.com/rexyll/cnc-knowledge/actions/runs/46280507605) completed/success；Knowledge structure and data quality、CH12 numerical resource tests两个必需Job均success。
- **测试：** 全库1008项测试运行、40项环境skip；新增Time Authority参考模型专项32项全部通过。CH12数值资源测试143项通过；strict knowledge lint 0 errors、5项既有非阻断warning；CH17离线模拟30项、0失败、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **安全加固：** provider capability与provider epoch固定绑定请求摘要；未决请求禁止降级或跨代恢复；C3不填充伪造远端operation handle；TOKEN_DURABLE元数据与事件链head核验。
- **资源：** ASSET-000103 32条全部标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **限制：** 仅本地SQLite/文件与synthetic provider模型；Token为非DER/CMS合成JSON，不含签名，不证明UTC；未接入真实TSA、未验证供应商C1/C2能力、远端幂等/NotFound、PKI、accuracy、独立故障域或生产Root/Anchor。ADR-111-002/003仍PROPOSED / NOT APPROVED；R111-11仍BLOCKING。


## Round111-TAI-02 Time Authority生产架构与Provider准入设计（2026-11-29）

- **目标：** 将ADR-111-003接口契约和TAI-01本地合成参考模型提升为供应商尽调、生产信任域和上线验收设计。
- **架构：** 定义D1 Root/Continuity、D2 TA Orchestration、D3 TSA/TSU Issuance、D4 Evidence Archive、D5 Independent Epoch Witness、D6 Security/Audit六个职责域；比较托管TSA/QTSP、自建TSA/TSU和云KMS/HSM签名服务的职责边界。
- **Provider门禁：** strict automated profile要求真实上游C1原生幂等或C2稳定operation ID查询及原始Token DER回取；C3普通RFC 3161在结果不确定时保持OUTCOME_UNKNOWN，禁止自动重发。NotAccepted必须同代、权威和强一致。
- **治理：** 纳入UTC/Accuracy、serial唯一性、TSA signer/ESSCertIDv2、CRL/OCSP、HSM/FIPS边界、密钥仪式、Archive/WORM、独立epoch witness、split-brain、RPO/RTO、监控、事件响应和供应商退出。
- **法域/标准：** EU-qualified time stamp作为可选法域profile，需验证具体服务Trusted List条目及历史状态；RFC3161、ETSI运营/Token profile、eIDAS监管要求、NIST SP 800-57与FIPS CMVP状态分开判断。ETSI EN 319 421 V1.3.10与EN 319 422 V1.1.6在2026-11-29的Work Programme中仍为Drafting Stage final draft，不当作已发布版本。
- **交付：** ADR-111-004正文；PA-001～PA-035供应商尽调问卷ASSET-000104；ARCH-001～ARCH-040生产验收矩阵ASSET-000105；新增SRC-000416～SRC-000428及KNOW-000062。
- **边界：** 未选供应商/法域/时间源/HSM/算法/精度阈值/SLA/RPO/RTO/保留期限；未采购、未连接真实TSA、未部署证书密钥或生产服务。所有尽调/生产验收项仍待审批/执行，R111-11继续BLOCKING。


### Round111-TAI-02 文档与知识库质量CI最终验收（2026-11-29）

- **实现提交：** `faacada4a1e001d611252d768a13577e68c33b0a`。
- **CI：** [Knowledge Quality run 46282207458](https://github.com/rexyll/cnc-knowledge/actions/runs/46282207458) completed/success；Knowledge structure and data quality与CH12 numerical resource tests两个必需Job均success。
- **验收：** 全库1008项测试运行、40项环境skip；CH12数值资源143项通过；strict knowledge lint 0 errors、5项既有非阻断warning；知识结构检查207 Markdown files、683 internal links、0 errors；CH17离线模拟30项、0失败、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **资源登记：** KNOW-000062、SRC-000416～SRC-000428、ASSET-000104（PA-001～PA-035）、ASSET-000105（ARCH-001～ARCH-040）。
- **状态边界：** 该CI只验证仓库文档/来源/索引/CSV结构和已有自动化测试。供应商问卷尚未发给供应商，矩阵40项均PROPOSED_NOT_APPROVED / NOT_RUN；未调用真实TSA、未验证真实C1/C2、未评估QTSP/Trusted List、未创建HSM/证书或部署生产服务。ADR-111-002/003/004仍PROPOSED / NOT APPROVED；R111-11仍BLOCKING。
