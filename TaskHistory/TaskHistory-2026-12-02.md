# TaskHistory — 2026-12-02

## Round133-TAI-28 — Atomic TrustPinBundle Runtime Consumer and Dual-Service Typed Pin Snapshot

- **基线与分支：** 从Round132最终验收后的\`main\`继续；本轮全程只操作\`main\`，未创建新分支。
- **目标：** 将同一已验证TrustPinBundle里的Root-of-Roots与External Floor Authority两个service pin，通过一个SQLite只读事务原子读取，并转换成强类型双pin RuntimeTrustPinSnapshot；每个新的顶层操作从同一个snapshot构建Round131 coordinator context，避免两次读取形成混合bundle信任状态。
- **Registry实现：** \`scripts/spare_parts_provider_grant_floor_witness_external_trust_pin_bundle.py\`新增\`get_active_service_pin_snapshot(trusted_now_utc)\`。在同一个只读事务中检查bootstrap config、重放/验签完整append-only事件链、检查bundle有效期、读取bundle sequence/digest、root-set revision/digest、scope和两个service pins；不使用分离的get_active_service_pins/get_state读取。
- **Runtime模块：** 新增\`scripts/spare_parts_provider_grant_floor_witness_trust_pin_runtime.py\`。实现冻结的\`RuntimeTrustPinSnapshot\`、\`TrustPinBundleRuntimeConsumer\`及\`TrustPinBundleRuntimeOperationContext\`。严格验证service role、32-byte Ed25519 key、规范Base64、SHA-256 fingerprint、双service ID/key互异、expected scope、not-before/expiry及snapshot digest；通过同一snapshot构建Round131 coordinator。
- **上下文语义：** bundle轮换后既有operation context保留原captured pair；新的顶层操作需显式trusted UTC并重新load snapshot。消费器不会从Root/Authority响应学习key，不调用get_state作为runtime metadata fallback，也不自动更换正在执行的对象。
- **专项测试：** \`tests/test_spare_parts_provider_grant_floor_witness_trust_pin_runtime.py\`共18项独立测试方法。覆盖ETRC-001～ETRC-018：atomic source snapshot、typed pair、无第二次audit read、scope、Base64/fingerprint、snapshot metadata tamper、not-before/expiry、coordinator绑定、rotation原子观察、context immutable、emergency revocation、restart、registry corruption/unavailable fail-closed、两个bundle writers对同一event head CAS竞争及并发reader完整pair观察。
- **验收矩阵：** ASSET-000136 / \`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-trust-pin-runtime-v1.csv\`，ETRC-001～ETRC-018全部有逐项测试方法映射，18/18标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **最终代码CI：** [Knowledge Quality Run 46885637763](https://github.com/rexyll/cnc-knowledge/actions/runs/46885637763)，head \`40b5fd1e57094d77f84a18aa38b063a00f3e79e1\`；两个必需Job均completed/success；全库1619 tests / 41 skipped；CH12 numerical resource job success；knowledge structure/data quality 0 errors / 5 warnings；strict knowledge lint 0 errors；CH17 offline simulation 30/30、failed=0、external_connections=NO、writes=NO。
- **交付物：** Round133专题\`docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-trust-pin-runtime.md\`、矩阵CSV、KNOW-000072/ASSET-000136/REL-000244，更新CH17 TaskPlan 6.19、章节README、资源README、ASSET-INDEX及ENTITY-REGISTRY。
- **生产限制：** 本轮证明本机SQLite registry事务与运行时pin对组装的一致性，不证明OTR成员私钥已分持到独立管理员、硬件或备份故障域。未部署生产PKI、远端共识、WORM、TPM/HSM/KMS或独立可信时间源。不得将local-only验证视为生产信任根认证。
- **完成状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## Round134-TAI-29 — Expiry-Enforced Runtime Operation Context（计划启动）

- **基线与分支：** Round133已通过最终HEAD CI；继续只在`main`工作，不创建新分支。
- **问题：** Round133的`TrustPinBundleRuntimeOperationContext`仍公开raw coordinator，并要求调用方可选调用`assert_usable(trusted_now_utc)`。缓存context可能在bundle expiry之后被直接用于新顶层操作。
- **计划：** 隐藏raw coordinator，提供advance_from_root_receipt、recover_and_advance_from_root_request和catch_up_from_root_service三个guarded facade入口；每个入口必须显式接收canonical trusted UTC，并在内部coordinator调用之前检查snapshot not-before/expiry。expired context不得产生Root/Authority副作用；操作开始后仍使用captured immutable pin pair完成该顶层调用。
- **资源：** 新增专题`docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-trust-runtime-guard.md`、ETRG-001～ETRG-018矩阵`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-trust-runtime-guard-v1.csv`、KNOW-000073、ASSET-000137与REL-000245；更新CH17 README、资源README/ASSET-INDEX和ENTITY-REGISTRY。
- **生产边界：** Python私有字段不是防恶意代码或进程内存篡改的安全边界；调用方必须注入独立trusted UTC。ETRG场景当前全部NOT_RUN。
- **状态：** IN_PROGRESS；下一步实现guarded facade并补齐18项测试。


## Round134-TAI-29 — Expiry-Enforced Runtime Operation Context实施与本地合成验收完成

- **实现模块：** 更新\`scripts/spare_parts_provider_grant_floor_witness_trust_pin_runtime.py\`。OperationContext不再公开raw \`coordinator\`；内部引用仅保存在私有\`_coordinator\`字段。新增guarded \`advance_from_root_receipt\`、\`recover_and_advance_from_root_request\`、\`catch_up_from_root_service\`三个公共入口。
- **强制时间门禁：** 三个入口的\`trusted_now_utc\`均为required keyword-only参数；每次调用在内部coordinator dispatch前执行captured snapshot的not-before/expiry校验。未提供时间不能调用、非canonical UTC拒绝、到期context无法开启新操作；不读取系统墙上时钟或旧snapshot装载时间作为fallback。
- **单次操作语义：** 一次顶层操作使用启动时captured immutable双service pin pair。bundle rotation不会在操作中途单侧hot-swap；后续新顶层操作必须重新建立RuntimeOperationContext。
- **专项测试：** \`tests/test_spare_parts_provider_grant_floor_witness_trust_pin_runtime.py\`共24项独立测试方法，其中Round134新增6项。覆盖raw coordinator/任意属性不暴露、三入口显式trusted UTC、三入口过期零副作用、有效时间委派一次且参数不变、非canonical时间拒绝、旧context跨bundle rotation保持原pair但不得在过期后开始新操作。
- **验收矩阵：** ASSET-000137 / \`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-trust-runtime-guard-v1.csv\`；ETRG-001～ETRG-018全部逐项绑定测试方法，18/18状态LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **最终代码CI：** [Knowledge Quality Run 46888013779](https://github.com/rexyll/cnc-knowledge/actions/runs/46888013779)，head \`8f6ec3a04c3568f31b6dc46ac49574d8c9c9fe6b\`；两个必需Job均completed/success；全库1625 tests / 41 skipped；CH12 numerical resource job success；knowledge structure/data quality 0 errors / 5 warnings；strict knowledge lint 0 errors；CH17 offline simulation 30/30、failed=0、external_connections=NO、writes=NO。
- **中间失败透明记录：** 首次新API测试出现两个fixture NameError（缺少OperationContext测试导入、未定义NAMESPACE fixture）；修正后Run 46888013779通过。早期仅包含实现、尚未同步旧测试的run也失败于旧测试访问已删除的公开coordinator属性，不作为通过证据。
- **生产与安全边界：** Python私有字段/guarded facade只约束正常应用API路径，不是防御恶意Python、反射/调试器或进程内存篡改的隔离机制。trusted UTC仍需由调用方从独立可信时间源提供；未部署生产时间权威、PKI/HSM/KMS、独立OTR管理员/硬件/备份故障域。此轮不构成生产PKI或独立防回滚认证。
- **完成状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
