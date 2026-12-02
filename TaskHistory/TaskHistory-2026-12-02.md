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
