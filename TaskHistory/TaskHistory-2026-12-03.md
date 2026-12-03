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
