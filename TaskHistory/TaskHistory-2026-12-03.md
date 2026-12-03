# Task History — 2026-12-03

## Round140-TAI-35 — Witness自身防回滚与第二层Recovery Root（启动/实施记录）

- **基线与分支：** 从Round139归档head 3c00f0c8dcff635f848578196849609cc626534f继续；核验Knowledge Quality Run 46923420960已completed/success；仅在main操作，不创建分支。
- **目标：** 补齐Round139 durable SQLite/mTLS Witness自身没有外部持久化高水位的问题，增加第二层Recovery Root；Recovery Root单调记录Round139 Witness自己的sequence与record digest。
- **实现：** 新增scripts/spare_parts_provider_grant_floor_witness_recovery_root.py：Recovery Root独立Root ID/key pin、Ed25519 signed append-only root chain、WAL/FULL、request idempotency、CAS、history/signature/head重验和显式zero-floor bootstrap；新增Round139 Protocol decorator，强制preflight→Witness commit→Recovery Root anchor→postflight。
- **恢复语义：** 只允许一条本地Witness领先记录按稳定request ID补锚，且previous digest必须匹配；旧快照回滚、同序列fork、多事件gap、root outage、缺少root bootstrap均fail-closed。
- **测试与资源：** 新增22项专项测试和ASSET-000143 / ERRT-001～ERRT-022矩阵；对应KNOW-000079、REL-000251及CH17专题文档和索引已登记。当前CI尚未运行/通过，不将测试标记为已验收。
- **生产边界：** 本地双SQLite文件仅为synthetic reference；不同路径不等于不同主机/管理员/存储/备份故障域。Recovery Root自身还依赖更高层OTR、多方签名、WORM或独立外部高水位。未部署真实生产mTLS Root transport、HSM/KMS、WORM及灾备quorum；未连接真实机床或执行外部业务写入。
- **状态：** IN_PROGRESS / LOCAL_SYNTHETIC_TEST_PENDING / NOT_PRODUCTION_VALIDATION。


## Round140-TAI-35 — CI失败分析与修复记录

- **首次CI：** Knowledge Quality Run 47020007582，代码head a7be062d5f2f5b75489e94cdf68260480e8d64b2；CH12 numerical resource job success；Knowledge structure/data quality job在全库1784 tests / 41 skipped中失败（1 failure、2 errors）。
- **Round140断言修正：** 明确bootstrap后的Recovery Root零高水位是持久化head对象而不是None；未bootstrap的另一个namespace应抛出BootstrapRequired，不应期待RollbackDetected。
- **跨轮次Issuer并发修复：** 首轮还暴露既有Round137 test_two_issuer_instances_allocate_unique_monotonic_sequences竞态。原逻辑在BEGIN IMMEDIATE事务外取得source sequence，source先后顺序与SQLite event提交顺序可反转。现把source attestation调用、sequence检查、Issuer event/head更新与COMMIT置于同一BEGIN IMMEDIATE事务中，使共享数据库的Issuer实例先后取得writer reservation后按相同顺序调用source并提交。Source adapter必须配置有限I/O deadline；持锁期间其他writer按busy timeout等待，失败即fail-closed。
- **幂等响应强化：** Recovery Root旧request exact replay必须返回该request原始root head，而不是后来推进后的当前head；扩展测试为后续再推进一个root记录后重放旧request，仍返回原响应。
- **下一轮证据：** 本修复后的最终CI run/head待生成；首次失败run不作为验收证据。


## Round140-TAI-35 — 最终验收与证据归档

- **最终代码/测试head：** 3e6302a701d17643f863ddc038bb076b1b1a5962（main；fix(ch17): serialize trusted time source and anchor replay）。无新分支。
- **最终CI：** [Knowledge Quality Run 47020711249](https://github.com/rexyll/cnc-knowledge/actions/runs/47020711249)，status=completed / conclusion=success；Knowledge structure and data quality、CH12 numerical resource tests两个必需job均completed/success。
- **全库测试：** 1784 tests / 41 skipped，结果OK；Round140 Recovery Root 22个专项方法全部通过，ERRT-023复用Round137 test_two_issuer_instances_allocate_unique_monotonic_sequences并发source/issuer sequence回归亦通过。
- **知识质量：** strict scripts/knowledge_lint.py --strict 输出 RESULT: PASS (0 errors)；Knowledge structure/data quality validator RESULT: PASS (0 errors)；CH12 numerical resource tests job success。
- **CH17离线自检：** simulated=30; failed=0; business_test_status=NOT_RUN; external_connections=NO; writes=NO。该记录仅表示合成离线情景模拟，不代表业务验收。
- **安全边界：** 本地双SQLite文件、软件Ed25519 key及自动化合成测试不构成生产独立主机/管理员/存储/备份故障域证明；未实现生产Recovery Root mTLS transport、HSM/KMS、WORM、独立OTR更高层回滚锚和多站点quorum。Round140完成状态为LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **矩阵更新：** ASSET-000143 / ERRT-001～ERRT-023状态与证据按本次实际CI更新；22项Round140专项方法+1项Round137跨轮次回归，不把business_test_status=NOT_RUN改写成PASS。


## Round141-TAI-36 — Recovery Root生产独立故障域与灾难恢复设计（阶段A）

- **基线：** main HEAD 019c281f9355d2981b332ba9a58ccb026531691f；Round140最终代码/测试Run 47020711249 success，文档归档Run 47021428251 success。仅在main继续，无新分支。
- **目标：** 把Round140本地双SQLite anti-rollback reference提升为可执行的生产安全拓扑、离线OTR和灾难恢复设计，避免把“路径分离”误认为“故障域独立”。
- **阶段A交付：** 新增Recovery Root生产部署/DR专题文档；规定Witness、在线Recovery Root、离线OTR/备份三个安全域；定义Root signer/HSM、TLS CA、备份加密key、OTR审批key分离；设计WORM签名manifest、按namespace高水位校验、只读恢复、双人审批、active epoch/leader fencing、故障处置表、监控与生产放行门禁。
- **关键安全要求：** RPO=0仅作为已确认推进的目标；若无法证明Root确认写入持久化且不会在故障切换中丢失，必须停写。业务RTO尚未确认，不自行编造。禁止无共识/quorum的双活写入和静默降级到本地Witness。
- **阶段边界：** 当前只有设计文档，不连接真实云/HSM/KMS/WORM/PKI，不执行外部业务写入，不生成生产密钥，不声称生产独立故障域或RPO/RTO已达标。
- **状态：** IN_PROGRESS / DESIGN_ONLY / NOT_PRODUCTION_VALIDATION；待继续补充远程Recovery Root API、签名备份manifest与只读恢复验证器的实现计划。

## Round141-TAI-36 — Recovery Root远程mTLS服务与客户端适配器（阶段B1）

- **基线：** main head `e2e2e97f93c625096b8b555948e6937f34f51798`；Round141阶段A文档归档Run 47023535098已completed/success。仅在main工作，不创建新分支。
- **实现：** 新增`scripts/spare_parts_provider_grant_floor_witness_recovery_root_service.py`，实现mTLS服务端、客户端证书SHA-256指纹授权、Root/Witness/namespace/operation白名单、POST-only接口、canonical JSON、请求/响应大小上限、显式绑定Witness ID（包括空head read）的nonce-bound Ed25519 receipt与HTTPS远程client。Root本地适配器增加独立receipt签名domain；Round140 wrapper改为依赖固定root adapter方法/身份/公钥契约，支持远程client。
- **API：** `read/bootstrap/advance`；advance仍由Root SQLite adapter执行sequence/predecessor/request-id/CAS验证。客户端要求TLS CA/hostname校验与带外Root公钥pin，无自动重试/本地fallback。
- **测试：** 新增12个专项测试方法，覆盖空head读取、显式bootstrap、远程advance、远程wrapper集成、wrong Root pin、unknown/missing client certificate、namespace/operation拒绝、身份Header拒绝、POST-only和TLS校验。
- **矩阵/登记：** 新增ASSET-000144 / ERRM-001～ERRM-018、KNOW-000080、REL-000252；相应专题文档及资源副本、章节README、资源README、ASSET-INDEX和TaskPlan已更新。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。B1最终验收见紧随其后的CI记录。
- **生产边界：** loopback mTLS、临时CA、SQLite和软件Ed25519 signer不构成生产PKI、HSM/KMS/WORM或独立主机/管理员/存储/备份故障域；未证明跨主机共识、RPO/RTO或生产恢复能力。


### Round141 Phase B1 — 最终CI验收记录

- **最终验证head：** `b12700316f632464c633ae40b1eb3c6c45bb7bc7`（main）。
- **最终CI：** [Knowledge Quality Run 47028924629](https://github.com/rexyll/cnc-knowledge/actions/runs/47028924629) completed/success；Knowledge structure and data quality、CH12 numerical resource tests两个必需Job均completed/success。
- **全库测试：** 1797 tests / 41 skipped；12项Recovery Root mTLS专项测试全部通过，ERRM-001～ERRM-018逐项映射完成。
- **质量门禁：** knowledge structure/data validator RESULT PASS (0 errors)；strict knowledge lint RESULT PASS (0 errors)；CH12 numerical resource tests success；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **失败修正记录：** 首次提交导入路径错误（Run 47027137600）；导入修复后Run 47027828271暴露Round137 TimeAuthority并发终态事件竞态。通过同一BEGIN IMMEDIATE事务内的终态保护及迟到恢复事件回归测试修复；最终Run 47028924629通过。中间失败Run不作为验收证据。
- **生产边界：** loopback mTLS与临时证书只验证本地合成协议；未部署生产PKI、HSM/KMS、WORM或独立主机/管理员/存储/备份故障域。无真实生产恢复演练或机床业务写操作。

## Round141-TAI-36 — Recovery Root签名备份与只读恢复验证器（阶段B2结项记录）

- **基线与分支：** 在`main`继续；无新分支。
- **实现：** 新增`scripts/spare_parts_provider_grant_floor_witness_recovery_root_backup.py`。采用SQLite Online Backup API生成一致性快照；Manifest绑定Root ID/key ID/key fingerprint、OTR key ID/fingerprint、schema/application ID、快照长度/SHA-256、previous Manifest digest及全namespace Root/Witness high-water。
- **信任分离：** Manifest必须由独立OTR Ed25519 key签名；代码拒绝OTR signer与Root online signer复用公钥。只读Verifier不从包内学习OTR key，要求域外精确Manifest digest、predecessor digest、Root key pin及逐namespace精确high-water。
- **恢复边界：** 验证器只读取固定包文件与SQLite数据库，重新验证Root append-only记录链/签名/前驱/request digest/head；报告`restore_performed=false`。没有数据库恢复写入、服务启动或高水位自动重置。
- **测试/资源：** 新增20项ERRB场景矩阵（ASSET-000145）、KNOW-000081、REL-000253、专题文档和资源副本、章节/资源README与ENTITY/ASSET索引。
- **最终CI：** [Knowledge Quality Run 47029828453](https://github.com/rexyll/cnc-knowledge/actions/runs/47029828453)，验证head `88b46a7bac6bdb3f87c88d33f6f2ed584369c3db`；Knowledge structure and data quality、CH12 numerical resource tests两个必需Job均completed/success。
- **专项与全库测试：** 新增21项Recovery Root backup专项测试方法全部通过；ERRB-001～ERRB-020全部逐项映射自动化测试；全库1818 tests / 41 skipped。
- **质量门禁：** CH17 fixture validator RESULT PASS (0 errors, 5 warnings)；strict knowledge lint RESULT PASS (0 errors)；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **中间失败与修复：** Run 47029757232验证旧版快照封装时，发现SQLite旁路WAL/SHM文件导致精确备份包文件集测试失败（10 failures / 2 errors）；最终实现先完成SQLite WAL checkpoint，再固定为DELETE journal，移除旁路文件，并通过immutable read-only验证方式避免重新生成sidecar。Run 47029828453在修复head上全绿；失败运行不计入通过证据。
- **完成状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。此结果仅证明本机SQLite/合成Ed25519参考实现；不证明生产加密、WORM、OTR离线custody/双人审批、写入式restore、独立故障域或RPO/RTO。
- **生产边界：** 未实现快照加密、WORM/对象锁、HSM/KMS/远端OTR、OTR多方审批、生产故障域隔离或写入式restore；未证明RPO/RTO或生产恢复能力。


## Round142-TAI-37 Phase C1 — Recovery Root备份OTR多方审批声明与签名验证（完成）

- **基线与分支：** 在`main`继续；不创建新分支。基线Round141最终main HEAD `b8ca1bc4662596f0912ef04ee4aae48efa862e33`，Phase B2核心验收Run 47029828453成功，最终文档状态Run 47030842139成功。
- **设计复用：** 复用Round132 `TrustRootPinSet`、`OTRMemberPin`和Root Set严格多数阈值；不接受审批封套携带的新公钥。
- **实现：** 新增`scripts/spare_parts_provider_grant_floor_witness_recovery_root_backup_otr_approval.py`，基于已只读验证的`RecoveryRootBackupVerificationReport`构建审批body，提供domain-separated signing bytes/digest与阈值验证；OTR私钥不传入模块。
- **绑定/控制：** 精确绑定Manifest/previous digest、snapshot digest、Root身份与全namespace high-water；要求外部固定Root Set/policy/approval digest/sequence/predecessor/trusted UTC；默认requester不得同时计入approver。purpose固定BACKUP_ARCHIVE，restore_authorized=false。
- **测试/资源：** 新增`tests/test_spare_parts_provider_grant_floor_witness_recovery_root_backup_otr_approval.py`、ASSET-000146 / OTRA-001～OTRA-027、KNOW-000082、REL-000254和docs/resouces完整文档副本。
- **最终CI：** [Knowledge Quality Run 47035664045](https://github.com/rexyll/cnc-knowledge/actions/runs/47035664045)验证head `77eb79e72368aaccbd31b01ded28163f25410714`；Knowledge structure and data quality与CH12 numerical resource tests两个必需Job均completed/success。
- **专项与全库测试：** 27项OTR审批专项测试方法全部通过；OTRA-001～OTRA-027全部逐项映射；全库1845 tests / 41 skipped。
- **质量门禁：** CH17 fixture validator RESULT PASS (0 errors, 5 warnings)；strict knowledge lint RESULT PASS (0 errors)；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **首次CI失败与修复：** Run 47032612628的全库测试为1845 tests / 41 skipped，其中两项raw JSON负向测试报TypeError，原因是测试helper在传入bytes时提前按字典访问approval_digest。调整helper使bytes输入走独立测试fixture的域外digest后，Run 47035664045完整复跑成功。首次失败Run不计入验收证据。
- **完成状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。仅证明合成密钥/备份报告下的本地协议参考行为；不证明OTR离线custody、真实人员身份、多方审批组织流程、持久审批账本、HSM/KMS、WORM或独立故障域。

## Round143-TAI-38 Phase C2 — Recovery Root HSM/KMS不可导出签名Provider接口（完成）

- **基线与分支：** 在`main`继续；不创建新分支。基线Round142最终main HEAD `5ef6763716c0ecd52689bd74e60da85dcb5c16ab`，Phase C1代码验收Run 47035664045、文档归档Run 47036258123均成功。
- **实现：** 新增`scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_signer.py`，定义provider-neutral metadata/sign Protocol、域外SigningKeyPin/AttestationAuthorityPin、规范化Attestation验证、HSM/KMS Ed25519签名适配器和本地公钥验签。
- **安全规则：** 每次签名前fresh metadata；固定provider/account/key/version/algorithm/public-key fingerprint/key epoch/protection class；Attestation需由独立authority pin验证，non-exportable、SIGN-only、trusted UTC和有效期全部满足；不接收私钥bytes，不自动回退或重试unknown outcome。
- **测试/资源：** 新增37项专项测试`tests/test_spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_signer.py`；ASSET-000147 / HKMS-001～HKMS-037；KNOW-000083、REL-000255和docs/resouces专题文档。
- **最终CI：** [Knowledge Quality Run 47049476930](https://github.com/rexyll/cnc-knowledge/actions/runs/47049476930)验证head `331fef56ee3aa0adafb736edc390ab136576f37d`；Knowledge structure and data quality与CH12 numerical resource tests两个必需Job均completed/success。
- **专项与全库测试：** 37项HSM/KMS signer专项测试方法全部通过；HKMS-001～HKMS-037全部逐项映射；全库1882 tests / 41 skipped。
- **质量门禁：** CH17 fixture validator RESULT PASS (0 errors, 5 warnings)；strict knowledge lint RESULT PASS (0 errors)；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **完成状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **重要限制：** Synthetic provider与attestation issuer仅是测试Fake；不证明真实硬件不可导出。当前`SQLiteWitnessRecoveryRoot`和Round141 Manifest signer仍直接注入Ed25519PrivateKey，调用链集成留待后续。无真实HSM/KMS SDK、供应商attestation、rotation/revoke或持久化operation journal。

## Round144-TAI-39 Phase C3 — Recovery Root在线HSM/KMS签名调用链集成

- **基线与分支：** 基于Round143 main HEAD `b9b0753e1cc21203428ac0be0d7d1aa3203e0193`；继续在`main`操作，不创建新分支。
- **实现：** `SQLiteWitnessRecoveryRoot`新增provider-neutral signer注入及`trusted_utc_now`回调；Root record和mTLS nonce-bound receipt统一经`_sign_payload()`签名。历史Root record重验改为只使用固定Ed25519公钥，不再依赖私钥对象。
- **Adapter：** Round143 HSM/KMS adapter新增只读`key_id`、`public_key`和`key_epoch`属性；Root校验signer key ID、公钥长度与接口，并将完整原始签名域消息、稳定operation ID和新鲜trusted UTC交给adapter；Root对返回签名再次本地验签。
- **失败语义：** HSM/KMS signer与software private key二选一；HSM模式必须显式注入可信UTC provider。UTC/provider/attestation/key pin/signature故障均无软件fallback、无自动重试，Root advance事务回滚。mTLS服务通过既有`sign_receipt`自动使用同一Root signer，wire format不变。
- **测试/资源：** 新增4项Recovery Root HSM集成测试与ASSET-000148 / RHKI-001～RHKI-010；新增KNOW-000084、REL-000256/000257、专题文档及资源副本。
- **未完成项：** 没有真实HSM/KMS SDK或生产attestation；没有持久化provider operation journal/unknown-outcome reconciliation；Provider调用仍位于SQLite写事务中，生产前必须解决延迟/锁占用和有界I/O。离线OTR Manifest仍使用独立离线签名密钥，本轮不将在线Root signer复用到OTR信任域。
- **验收状态：** CI_PENDING；所有自动化结果以新提交对应的GitHub Actions为准。LOCAL_SYNTHETIC_TEST / NOT_PRODUCTION_VALIDATION。


## Round145-TAI-40 Phase C4 — Recovery Root HSM/KMS签名操作journal与unknown-outcome恢复

- **基线：** Round144 main HEAD `69432d35dc58672656ca64209e1d0a1820bda2c1`，继续在`main`操作，不创建新分支。
- **新增模块：** `scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_operation_journal.py`，持久化PREPARED/DISPATCHING/UNKNOWN/SIGNED/COMMITTED/FAILED_FINAL状态、operation ID、精确签名message、已验证签名和状态事件；journal使用独立SQLite路径并固定Root/key identity。
- **Provider接口：** 扩展operation status lookup；SUCCEEDED复用并验签原签名，PENDING维持UNKNOWN，FAILED终态停止，NOT_FOUND必须具备Provider强一致终态保证且仍需人工审批才允许rearm；禁止因timeout/unavailable直接重签。
- **Root调用顺序：** 改为只读预检→journal durable intent/Provider网络签名→Root写事务重新验证head并CAS提交；Provider网络调用不持有Root SQLite写事务。Root commit后若响应丢失，同request replay检查既有record并补齐journal COMMITTED。
- **专项测试：** 新增9项集成测试；RHOJ-001～RHOJ-012矩阵映射包含unknown outcome、PENDING/non-final NOT_FOUND、rearm、provider response loss、Root commit-response-loss、receipt nonce重放、payload复用和Root/journal路径隔离。
- **最终CI：** [Knowledge Quality Run 47061735380](https://github.com/rexyll/cnc-knowledge/actions/runs/47061735380)验证tested head `50de023cb7688258d43749326ef6684722fd56c1`，completed/success；Round145实现提交为`a268dc4`，随后两次修正提交为`db9f262`（Provider status dataclass/Protocol装饰器归位）和`50de023`（补齐只读pinned key_version）。两个必需Job均success。
- **全库测试：** 1895 tests / 41 skipped；CH12 numerical resource tests success。
- **CH17门禁：** fixture validator 0 errors / 5 warnings；离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO；strict knowledge lint 0 errors。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **边界：** 本地SQLite journal不是生产外部审计账本或独立故障域；Synthetic Provider内存状态不证明真实供应商幂等/状态查询；不声明生产HSM/KMS、WORM、加密、密钥轮换/吊销或灾备能力。


## Round146-TAI-41 Phase D1 — Provider Operation Lookup资格合同与状态响应绑定

- **基线：** Round145最终metadata main head `10a3df70fc1f35c4dc01acf2b0fcc268a4ef76bc`；Round146实现提交`f882bf1`，负向测试参数修复及legacy journal错误码提交`428752d`。
- **实现：** 新增`ProviderOperationLookupContractPin`；限定`PERSISTENT_BY_OPERATION_ID`，并绑定provider/account、consistency model、terminal NOT_FOUND策略及两个retention窗口。ProviderOperationStatus响应绑定operation ID、provider/account、contract ID、key ID/version/epoch和message SHA-256。
- **Journal：** schema v2在journal_config和每条operation中固定lookup contract ID；schema v1不自动迁移，返回`LEGACY_JOURNAL_V1_REQUIRES_LOOKUP_CONTRACT_RECONCILIATION`。
- **测试/资源：** 新增8项专项测试方法，ASSET-000150 / ROLC-001～ROLC-010。
- **CI：** [Knowledge Quality Run 47063874149](https://github.com/rexyll/cnc-knowledge/actions/runs/47063874149)验证tested head `428752d7d3ce75b4a4c81229f4822c4477fb2a96` completed/success；两个必需Job success；全库1903 tests / 41 skipped；CH12成功；CH17 fixture 0 errors / 5 warnings；离线30/30、failed=0、external_connections=NO、writes=NO；strict lint 0 errors。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **边界：** 查询资格pin是域外配置；当前状态响应不是Provider签名状态证明。真实Provider endpoint身份、幂等语义、LINEARIZABLE查询与状态保留仍需供应商证据/生产验收；本地SQLite不证明独立故障域或WORM。


## Round147-TAI-42 Phase D2 — Provider Operation Status签名证明与Nonce防重放

- **基线：** Round146最终文档main head `b5cd88510b2cb6b195e87005a013d65463998c3a`；Round147实现提交`0579b4b`，测试/写入边界修正提交`fc4845b`。
- **实现：** 增加独立ProviderOperationStatusAuthorityPin；每次status query由Coordinator生成`secrets.token_hex(32)` nonce；Provider使用独立Ed25519 status key对canonical proof body签名。证明绑定provider/account、lookup contract、operation ID、key ID/version/epoch、message SHA-256、status/failure/finality、result signature SHA-256、nonce和有效期；adapter以Trusted UTC验证nonce/签名/上下文，SUCCEEDED时再验证业务签名。
- **Journal：** schema v3固定Provider ID/account、Root和业务key identity、lookup contract、status authority/key/public-key fingerprint；新增append-only operation_status_proofs表。proof持久化入口再次验签、核对provider/account/contract/key/message和状态对象字段；v1/v2禁止自动升级。
- **专项测试/资源：** 新增8项测试方法，ASSET-000151 / RSP-001～RSP-012。
- **CI：** [Knowledge Quality Run 47069051898](https://github.com/rexyll/cnc-knowledge/actions/runs/47069051898)验证tested head `fc4845b8bec85d4143c8ab5c3548be4d1f5bea2e`，completed/success；两个必需Job success；全库1911 tests / 41 skipped；CH12 success；CH17 fixture 0 errors / 5 warnings；离线30/30、failed=0、external_connections=NO、writes=NO；strict lint 0 errors。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **边界：** Synthetic Provider不证明真实状态key的硬件保护、供应商状态服务与后端数据库的绑定或状态语义真实性；真实状态key lifecycle、Provider API/PKI和分布式防重放仍未部署。


## Round148-TAI-43 Phase D3A — Provider Status Authority密钥生命周期与Nonce共享账本基础组件

- **基线：** Round147文档main head `88c1881c02c3c896b4a4e91871f7fa896725d270`；本轮始终在`main`执行，未创建新分支。
- **实现提交：** `c19c5f367dcba13b06a994e32044e0af719a6aca`新增Status Authority lifecycle/PinSet/nonce ledger参考模块；`66b89b891aa24fd265f96abf9e236a8f90baabbc`新增16项初始专项测试；`dd92841b5eff188d90b5898e990984fe9bf336bb`增加overlap verification window至少覆盖max proof validity的强制约束和第17项回归测试。
- **关键机制：** Signed PinSet update chain固定Provider/account/authority和历史key身份；sequence/predecessor digest、单调epoch与单向状态迁移；旧key使用signing/verification双截止窗口；SUSPENDED/REVOKED立即fail-closed；独立外部checkpoint用于检测pinset history rollback。
- **Nonce账本：** SQLite唯一nonce/request ID reservation与追加式事件；状态RESERVED→DISPATCHED→VERIFIED/REJECTED；timeout后DISPATCHED nonce不回收。测试覆盖跨连接重复预留和并发单赢家。
- **资源/登记：** 新增KNOW-000088、ASSET-000152、REL-000264/000265；新增专题文档、resouces同步副本及SAL-001～SAL-016矩阵，更新CH17 README/Resource README/ASSET-INDEX/TaskPlan/ENTITY-REGISTRY/relationship README。
- **CI：** [Knowledge Quality Run 47072911879](https://github.com/rexyll/cnc-knowledge/actions/runs/47072911879)验证tested head `dd92841b5eff188d90b5898e990984fe9bf336bb`，completed/success；两个必需Job success；全库1928 tests / 41 skipped；CH12 success；CH17 fixture 0 errors / 5 warnings；离线30/30、failed=0、external_connections=NO、writes=NO；strict lint 0 errors。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **明确遗留：** Round147 Adapter与Coordinator未切换到PinSet/nonce ledger，operation journal schema v3保持原样；未实现多主机共享强一致nonce服务、真实外部checkpoint服务、proof retention/compaction/WORM、生产Status Authority PKI/HSM/KMS及独立故障域灾备。下一步Phase D3B完成端到端集成和恢复演练。
- **完成时间（项目时区）：** 2026-12-03T17:12:43.992+08:00。



## Round148-TAI-43 Phase D3B — Provider Status Authority PinSet与Nonce账本端到端集成

- **基线：** Round148 D3A代码与文档已完成；本阶段继续只在`main`执行，未创建新分支。
- **代码提交：** `2dbb1a6`为PinSet Journal增加外部checkpoint refresh和genesis update signer独立性检查；`fc9ddcc`使Adapter按动态PinSet key ID/version/epoch与Trusted UTC验证status proof；`88f1742`新增Operation Journal schema v4、proof PinSet上下文二次验证及Coordinator nonce reservation/dispatch/verified流程；`20d1478`增加生命周期/nonce测试fixture；`efe20cb`增加轮换、overlap、撤销、nonce流程与v3迁移测试；`b666810`和`9cca69c`强化Update Signer与业务/attestation密钥域隔离及回归测试。
- **Adapter：** 每次status proof按外部checkpoint刷新完整PinSet历史链，按proof key identity授权ACTIVE/OVERLAP状态；SUSPENDED/REVOKED fail-closed；Update Signer、Status Authority、业务签名和Attestation Authority公钥不得复用。
- **Journal：** 动态模式使用schema v4；固定PinSet genesis digest及Update Signer fingerprint；proof记录status key identity和PinSet sequence/digest；持久化入口再次refresh、授权和验签。v3不自动转v4，必须显式对账。
- **Coordinator：** nonce ledger顺序为RESERVED→DISPATCHED→proof verified/durable→VERIFIED；任何unknown/failure不回收已DISPATCHED nonce，后续查询必须使用新nonce。
- **矩阵/实体：** 新增KNOW-000089、ASSET-000153、REL-000266/000267；SLI-001～SLI-006共6项场景映射6项新增专项测试方法；新增专题文档与resouces同步副本及CSV矩阵。
- **CI：** [Knowledge Quality Run 47077236247](https://github.com/rexyll/cnc-knowledge/actions/runs/47077236247)测试head `9cca69c90f0e4f8ac19223dbf08f82a8efb73a62` completed/success；两个必需Job均success；全库1934 tests / 41 skipped；CH12 success；CH17 fixture 0 errors / 5 warnings；离线30/30、failed=0、external_connections=NO、writes=NO；strict lint 0 errors。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **明确遗留：** 尚未连接生产外部checkpoint服务、跨主机共享强一致nonce ledger、真实Status Authority PKI/HSM/KMS、WORM或独立灾备故障域；proof retention/归档/压缩与恢复演练仍待D3C。SQLite ledger不可视为生产多节点全局防重放服务。


## Round148-TAI-43 Phase D3C — Provider Status Proof归档与PinSet历史恢复

- **基线：** D3B在main完成并通过Run 47077236247；本阶段继续只在`main`执行，不创建新分支。
- **归档链：** PinSet history导出完整genesis、update signature、predecessor/digest和head；依赖out-of-band Trust Anchor及精确外部checkpoint做独立验签和空库恢复。Operation Journal schema v5只读proof inventory增加verified_at_utc，禁止为旧v4 proof补造历史验证时间。
- **签名Archive：** StatusProofArchiveWriter把schema v5 proof和PinSet history封装为独立Ed25519签名、JCS canonical、content-addressed manifest追加链；Verifier只读验证proof、PinSet历史、external checkpoint、prefix continuity和跨代nonce/proof唯一性。源proof rows不删除，Writer不提交external archive head。
- **Filesystem Store：** 新增`FileSystemImmutableStatusProofArchiveStore`，支持SHA-256对象寻址、O_EXCL create-only、0700目录/0600对象、fsync/read-back与摘要检测；新Store实例重开后成功复验完整signed manifest chain。InMemory Store继续作为测试替身。它只是本地持久参考实现，不是WORM/Object Lock、防回滚或跨节点对象存储。
- **矩阵/登记：** ASSET-000154 / PHR-001～005、PPA-001～012、JRN-001～003、FS-001～002共22项场景，22项专项测试方法；KNOW-000090、REL-000268/269。同步docs和resouces专题、章节/资源README、ASSET-INDEX、ENTITY-REGISTRY、relationships README及TaskPlan。
- **CI：** [Knowledge Quality Run 47084936051](https://github.com/rexyll/cnc-knowledge/actions/runs/47084936051)测试head `34e4cc21f8c48193874c230fb9f8e2b7fadd15fd` completed/success；两个必需Job success；全库1956 tests / 41 skipped；CH12 success；fixture 0 errors / 5 warnings；离线30/30、failed=0、external_connections=NO、writes=NO；strict lint 0 errors。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **明确遗留：** 外部archive head仍未接Root-of-Roots/Quorum/External Floor；未部署WORM/对象锁或独立故障域远程对象存储；无retention scheduler/legal hold/GC/compaction、Operation Journal恢复执行器和跨故障域灾备。保留原始proof journal，不做自动删除。
- **完成时间（项目时区）：** 2026-12-03T18:29:15.467+08:00。


## Round148-TAI-43 Phase D3D — Provider Status Proof Archive外部Head Authority协议（设计基线）

- **核查基线：** main HEAD `ed5a3d1d72d253d7aba1379c46eba5f536261741`；最新提交为D3C文档索引扩展。Knowledge Quality Run 47086571524 completed/success，Knowledge structure and data quality、CH12 numerical resource tests两个Job均success。
- **D3C状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。FileSystem archive store仅提供本地持久对象与摘要核验，不能防止管理员从卷/快照/备份层回滚；external archive head尚未受独立单调服务保护。
- **D3D设计：** 新增外部archive head authority设计基线，定义archive scope、generation/predecessor、manifest/object digest、PinSet checkpoint、signer/retention binding、linearizable CAS、durable request idempotency、unknown-outcome recovery及Root-of-Roots/Quorum/External Floor typed adapter边界。
- **明确状态：** 仅完成设计基线登记，尚无D3D实现、专项测试、矩阵或生产服务。下一实施增量必须先实现transport-neutral protocol与test fake，再进行Root-of-Roots typed integration；本地模型不得标记为production anti-rollback。


## Round148-TAI-43 Phase D3D-A — Provider Status Proof Archive Head Witness本地参考实现（CI待验收）

- **基线：** main @ d98c893dedebc65e3b4603d7d4275be608414209；继续仅在main操作，不创建新分支。
- **实现：** 新增 scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_head.py，定义transport-neutral StatusProofArchiveHeadWitness、固定service/provider/account/authority/lookup contract/archive_id scope、Ed25519 nonce-bound receipt verifier、SQLite reference adapter与publication coordinator。
- **接口与状态：** GetHead、PublishHeadCAS、GetRequest、GetAudit、GetTrustStatus；SQLite BEGIN IMMEDIATE generation+1 CAS、durable request ID精确幂等、append-only audit hash chain、重启配置pin/audit/head校验；lost response按原request ID/digest和新recovery nonce读取原结果。
- **发布安全：** Coordinator先运行D3C完整archive chain verifier；D3C VerificationReport增加previous_head，Coordinator要求候选manifest直接前驱与Witness当前head相同；Verifier预期scope必须与Witness trust pin完全一致，阻断跨Provider/Account/Authority/lookup contract误发布。
- **测试/矩阵：** 新增16项专项测试方法；ASSET-000155 / WHA-001～WHA-018共18项场景；含scope mismatch、manifest fork、head/audit独立改写、并发CAS、unknown-outcome恢复和Verifier门禁。
- **同步：** docs/resouces专题、CSV矩阵、CH17 docs/resource README、ASSET-INDEX、ENTITY-REGISTRY、REL-000270/271、章节TaskPlan与根TaskPlan。
- **边界：** SQLite是单机持久参考，rollback_resistant=false、cross_node_supported=false；minimum_head由域外调用方提供；Root-of-Roots/Quorum/External Floor typed adapter、真正远端LINEARIZABLE服务、mTLS/RBAC、WORM和独立灾备未实现。
- **当前状态：** IMPLEMENTED / PENDING_CI / NOT_PRODUCTION_VALIDATION；以本提交对应Knowledge Quality Run验收为准。


## Round148-TAI-43 Phase D3D-A — CI修复与验收完成

- **提交序列：** D3D-A实现 2ec05a466ec40a67783dacda2e23f515c9e99ece；receipt archive_id字段及fixture修复 243a71b48cb9c6deb76e45b21d583ba77af1b107；GetAudit解析/验证顺序修复 56691779567d3b62d043ca1948d9457dfe586ed8；结构化实体库补齐KNOW-000091与ASSET-000155 b6652ea449b6aa5fa368175f1aa394bea5afe359。
- **CI：** Knowledge Quality Run 47114916898 completed/success；两个必需Job均success。
- **单元测试：** 1972 tests，41 skipped，OK。
- **CH12：** numerical resource tests success。
- **CH17 fixture：** PASS，0 errors / 5 warnings。
- **离线模拟：** 30/30，failed=0；external_connections=NO；writes=NO。
- **严格知识校验：** 0 errors。
- **结果：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **范围限制：** 仅本地SQLite单机参考实现；rollback_resistant=false、cross_node_supported=false；生产Root-of-Roots/Quorum/External Floor、remote LINEARIZABLE、mTLS/RBAC、WORM/Object Lock及独立故障域仍未实现。


## Round148-TAI-43 Phase D3D-B — Archive Head Quorum / External Floor设计门禁

- **前置：** D3D-A实现提交 b6652ea449b6aa5fa368175f1aa394bea5afe359；代码验收Run 47114916898 success；登记文档复验Run 47116472938 success。
- **复核：** 现有RootContinuityQuorumMembership/verify_quorum_certificate固定验证Root/Continuity checkpoint；build_root_continuity_checkpoint要求真实Root/Continuity链完全对齐；Root-of-Roots service仅接受RootContinuity quorum certificate；RootOfRootsExternalFloor绑定四字段Root record。D3C archive manifest字段/语义不同，不能直接复用。
- **决策：** 设计ArchiveHeadCheckpoint独立schema/domain、3-of-5 archive quorum membership/vote、Root-of-Roots typed checkpoint kind与record v2（保持旧v1兼容）、StatusProofArchiveExternalFloor及逐代catch-up。
- **设计文档：** docs/17-operation-maintenance-and-repair/provider-status-proof-archive-quorum-floor-integration-design.md；resouces同步。
- **状态：** DESIGN / NOT_IMPLEMENTED；本轮只形成设计门禁，不改变Root/Continuity协议，不宣称生产quorum或anti-rollback。


## Round148-TAI-43 Phase D3D-B1 — ArchiveHeadCheckpoint与独立3-of-5 Quorum参考实现

- **实现提交：** 843349426899be2b02f876441ec9a6c41ceb05b；新增 scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_quorum.py 与 tests/test_spare_parts_provider_status_proof_archive_quorum.py。
- **类型/协议：** ArchiveHeadCheckpoint绑定Provider/account/Authority/lookup contract/archive_id、generation、manifest/object digest与双前驱、PinSet checkpoint、archive signer fingerprint、retention policy digest、membership ID/epoch；独立checkpoint kind与digest domain。
- **Quorum：** 固定5成员/3票；独立Ed25519 vote/certificate domain；拒绝RootContinuity membership复用、重复key/voter、非成员、坏签名、错误前驱和archive scope错配。
- **成员账本：** SQLite单成员持久vote log；同一archive/generation精确重放幂等，同代不同checkpoint拒绝equivocation；并发冲突单一赢家。
- **测试/矩阵：** 18项专项测试方法；ASSET-000156 / BQF-001～BQF-018；KNOW-000092 / REL-000272/273。
- **CI：** Knowledge Quality Run 47120352615 completed/success；全库1988 tests / 41 skipped；CH12 success；CH17 fixture 0 errors / 5 warnings；离线模拟30/30、failed=0、external_connections=NO、writes=NO；strict lint 0 errors。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **边界：** SQLite member replicas不证明独立主机/管理员/备份故障域；Root-of-Roots typed record v2、Archive External Floor typed Authority、端到端Coordinator/catch-up尚未实现。


## Round148-TAI-43 Phase D3D-B1 — 最终安全强化复验

- **最终提交：** `db1faa4d362010d8c03ff3799397a8feddb16bd5`；相较初始B1提交增加JCS严格JSON解析、membership digest pin、类型化previous checkpoint和manifest/object双前驱核验、PinSet genesis sequence=0支持。
- **负向测试夹具：** 使用隔离vote log构造有效签名的manifest predecessor fork，使quorum verifier可独立验证域外minimum checkpoint约束；成员主投票日志仍拒绝同代equivocation。
- **专项测试：** 18项方法；BQF-001～BQF-018共18项矩阵场景。
- **最终CI：** [Knowledge Quality Run 47122990774](https://github.com/rexyll/cnc-knowledge/actions/runs/47122990774) completed/success；1990 tests / 41 skipped；两个必需Job success；CH12 success；CH17 fixture 0 errors / 5 warnings；离线30/30、failed=0、external_connections=NO、writes=NO；strict lint 0 errors。
- **结论：** D3D-B1 DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。D3D-B2 Root-of-Roots typed record v2、B3 Archive External Floor、B4 publication coordinator仍待实施。


## Round148-TAI-43 Phase D3D-B2 — Root-of-Roots Typed Checkpoint / Record v2

- **实现基线：** 新增 scripts/spare_parts_provider_grant_floor_witness_root_of_roots_typed.py 与 tests/test_spare_parts_provider_root_of_roots_typed.py；实现显式ROOT_CONTINUITY / STATUS_PROOF_ARCHIVE_HEAD路由、typed request/record/receipt v2、archive membership registry、namespace kind/archive scope pin、CAS、request ID/digest幂等和nonce-bound GetHead/GetRequest/GetRecord。
- **兼容：** ROOT_CONTINUITY仍调用既有verify_quorum_certificate；Archive Head仅接受D3D-B1 verify_archive_head_quorum_certificate。不修改Root/Continuity v1 checkpoint、vote、certificate schema及签名域。
- **安全强化：** 非genesis typed record必须具备非零previous checkpoint/record digest；Archive checkpoint的previous_archive_checkpoint_digest必须等于record previous_checkpoint_digest；receipt outcome按operation约束。
- **测试/矩阵：** 新增3项record predecessor与receipt outcome负向测试，专项测试共15项；ASSET-000157 / BTR-001～BTR-015。
- **文档：** docs/resouces专题双份；同步Root TaskPlan、章节TaskPlan、CH17 README、资源README、ASSET-INDEX、ENTITY-REGISTRY和relationship README。
- **CI：** Knowledge Quality Run 47129071534 / tested head 7f4728cf7ed79fe0179b93a265ff196cccefb847 completed/success；全库2005 tests / 41 skipped，CH12 143 tests success，两个必需Job success，CH17 fixture 0 errors / 5 warnings，离线模拟30/30、failed=0、external_connections=NO、writes=NO，strict lint 0 errors。
- **边界：** 当前仅InMemoryRootOfRootsTypedService本地参考，local_reference_only=true、cross_node_supported=false、rollback_resistant=false；没有生产持久服务、远端线性一致CAS、Archive External Floor或端到端Coordinator。


## Round148-TAI-43 Phase D3D-B3 — Archive External Floor typed Authority设计门禁

- **前置：** D3D-B2 Root-of-Roots typed record v2通过Run 47130865887；2005 tests / 41 skipped，CH12 143 tests success，CH17 fixture 0 errors / 5 warnings，离线30/30，strict lint 0 errors。
- **类型决策：** 新增StatusProofArchiveExternalFloor六字段（external_sequence、archive_generation、manifest_digest、object_sha256、archive_checkpoint_digest、root_record_digest），不复用RootOfRootsExternalFloor四字段。
- **Authority pin：** 固定Root-of-Roots typed service trust pin、archive quorum membership ID/epoch/digest、Provider/account/authority/lookup contract/archive scope及namespace。
- **证据门禁：** mutation只接受D3D-B2 STATUS_PROOF_ARCHIVE_HEAD typed v2 COMMITTED receipt；receipt绑定source receipt/record digest、request ID/digest、nonce及完整floor；验证manifest/object/Archive checkpoint/Root record四类前驱。
- **恢复门禁：** 原request ID/digest加新nonce执行GetRequest；catch-up逐条GetRecord与CAS；caller提供域外minimum archive floor。共同快照回滚且无域外floor时不得声称可检测。
- **设计文档：** docs/resouces专题同步；B3-A～B3-E实施切片已登记。
- **状态：** DESIGN / NOT_IMPLEMENTED；本轮未新增代码、quorum或anti-rollback生产能力。

## Round148-TAI-43 Phase D3D-B3-A — Archive External Floor typed schema与receipt verifier

- **实现：** scripts/spare_parts_provider_status_proof_archive_external_floor.py，新增六字段StatusProofArchiveExternalFloor、独立Authority trust pin、archive membership digest、JCS request/receipt、独立Ed25519 receipt domain。
- **来源证据适配：** 调用D3D-B2 verify_root_of_roots_typed_receipt，只接受STATUS_PROOF_ARCHIVE_HEAD typed v2 COMMITTED；验证Root service trust pin、witness/namespace/archive scope、archive membership ID/epoch/digest、Provider/account/authority/lookup contract及manifest/object/Archive checkpoint/Root record前驱。
- **请求/回执：** request绑定operation、Authority/archive/provider scope、namespace、request ID、nonce、完整expected floor和source typed receipt；signed receipt绑定trust revision、request digest/nonce、current/previous floor及source receipt/record digest。
- **测试/资源：** tests/test_spare_parts_provider_status_proof_archive_external_floor.py，9项专项测试；ASSET-000158 / BFA-001～BFA-009。
- **状态：** B3-A实现已提交，CI待验收；本切片不含SQLite CAS、GetFloor/GetRequest/GetRecord、catch-up或生产anti-rollback能力。

## Round148-TAI-43 Phase D3D-B3-B — Archive External Floor SQLite持久化参考服务

- **实现：** scripts/spare_parts_provider_status_proof_archive_external_floor_sqlite.py，文件型SQLite WAL、synchronous=FULL、BEGIN IMMEDIATE、配置trust/membership pin、expected-genesis初始化、六字段CAS、append-only record/request/journal及head projection。
- **幂等：** exact canonical request replay返回原始签名receipt；相同request ID但请求digest不同则拒绝；stale expected floor不产生部分记录。
- **恢复验证：** 重启重新验证配置pin、canonical request、Root typed source receipt、Floor Authority签名receipt、source receipt/record digest、record hash chain、journal hash chain和head projection。
- **测试/资源：** tests/test_spare_parts_provider_status_proof_archive_external_floor_sqlite.py，14项专项测试；ASSET-000159 / BFB-001～BFB-014。
- **状态：** B3-B实现已提交，CI待验收；本地SQLite reference，rollback_resistant=false、cross_node_supported=false。B3-C只读恢复/catch-up/minimum floor未实现。


### Round148-TAI-43 Phase D3D-B3-C — Archive External Floor recovery/read API/catch-up（设计门禁）

- **前置完成：** B3-A/B在Run 47141363819通过Knowledge Quality CI；全仓2028 tests passed / 41 skipped，CH12 143 tests success。标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **设计：** 独立read-receipt v1签名域，不改变B3-A mutation receipt v1；GetFloor/GetRequest/GetRecord；unknown-outcome使用原request_id+原request_digest+新nonce查询，只有NOT_FOUND才重放完全相同request。
- **追赶：** Root typed GET_HEAD后按external_sequence+1逐条GET_RECORD验签，逐条检查Archive manifest/object/checkpoint/Root record双链并执行单步Floor CAS；禁止直接复制head、跳代或越过缺失记录。
- **minimum floor：** 仅接受调用方提供的域外独立minimum；本地低于minimum报ROLLBACK，同序号不同digest报FORK_OR_ROLLBACK；本地领先时读取历史对应record比较；未提供则显式minimum_floor_checked=false。
- **矩阵：** BFC-001～BFC-018；DESIGN GATE / IMPLEMENTATION NOT STARTED。生产rollback resistance与cross-node支持仍false。
