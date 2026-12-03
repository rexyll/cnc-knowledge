# Provider Status Proof归档与PinSet历史导出/恢复参考实现

- 轮次：Round148-TAI-43
- 阶段：Phase D3C（Proof Archive、PinSet History Export/Restore）
- 章节：CH17 运行维护、备件与信任链治理
- 前置：Round147 Phase D2、Round148 Phase D3A/D3B
- 状态：DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION
- 分支：main

## 1. 本阶段范围

D3C把D3A/D3B的Status Authority PinSet和Provider Operation Status proof证据链扩展为可导出、可校验、可在空目标库重建的参考流程。实现分为两个相互关联但不同的能力：

1. **PinSet历史导出/恢复：** 将genesis、所有签名更新、前序digest、update signer身份和head导出为完整history package；使用独立Trust Anchor验签；在外部checkpoint精确匹配后，恢复到一个新的空PinSet Journal。
2. **Status proof归档/只读验证：** 从schema v5 Operation Journal读取proof清单，将proof正文/签名、可信验证时间、Status key身份和PinSet上下文放入Ed25519签名的append-only manifest chain；Verifier只读验证完整归档链。

本阶段不提供Proof Archive回写到新Operation Journal的恢复执行器，不提供自动清理/压缩，也不把内存参考Store称为生产WORM。

主要实现文件：
- scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_lifecycle.py
- scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_operation_journal.py
- scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive.py
- tests/test_spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_lifecycle.py
- tests/test_spare_parts_provider_status_proof_archive.py
- tests/test_spare_parts_provider_grant_floor_witness_recovery_root.py

## 2. PinSet History导出与独立验证

### 2.1 export_history

StatusAuthorityPinSetJournal.export_history(checkpoint)首先用传入checkpoint刷新并重新验证本地从genesis到head的完整更新链，再生成cnc-provider-status-authority-pinset-history-v1包。包内包含：

- Provider ID、Provider Account ID、Status Authority ID；
- PinSet Update Signer ID、公钥Base64及SHA-256 fingerprint；
- genesis PinSet完整body；
- 每一条update的body、Ed25519 signature、digest和previous_digest；
- head sequence与head digest。

导出不会删除或修改本地PinSet记录。导出前必须提供checkpoint，且checkpoint必须和当前本地history的head精确一致。

### 2.2 verify_status_authority_pinset_history_export

独立验证函数要求调用者提供out-of-band StatusAuthorityPinSetTrustAnchor。验证器采用严格字段allow-list，检查Provider/Account/Authority/Update Signer身份、公钥及fingerprint，之后从genesis逐条核验：

- sequence严格递增且previous_digest连续；
- 每条更新的domain-separated Ed25519签名；
- JCS canonical body和PinSet digest；
- key lifecycle状态/epoch演进约束；
- 导出包head sequence/digest与计算结果相同。

不能从导出包自己携带的update signer key建立TOFU信任；包中的公钥必须与独立Trust Anchor一致。

### 2.3 restore_history

StatusAuthorityPinSetJournal.restore_history(database, trust_anchor, exported, external_checkpoint)执行：

1. 先完整验证导出包和所有签名更新；
2. external_checkpoint必须精确等于导出包head sequence/digest；
3. 目标数据库路径必须不存在；已存在的文件/数据库一律拒绝覆盖；
4. 在新目标中写入genesis，再按原顺序重放每条已验证更新；
5. 最后重新读取并刷新完整历史，要求恢复后的head与外部checkpoint一致。

该流程恢复的是**PinSet Journal**，不恢复Proof Archive，也不把归档proof自动注入新的Operation Journal。目标文件不允许隐式覆盖，旧库应先保全并另行审计。

## 3. Operation Journal schema v5与只读proof inventory

动态PinSet lifecycle模式下，Operation Journal schema v5在原有proof记录基础上保留：

- status key ID/version/epoch；
- PinSet sequence/digest；
- proof签发时间、过期时间和journal记录时间；
- verified_at_utc，即Adapter使用Trusted UTC完成proof验证的时间。

HsmKmsSigningOperationJournal.all_status_proofs()提供一致的只读proof inventory，归档入口不需要直接查询SQLite表结构。

升级门禁：
- schema v3进入PinSet lifecycle模式仍要求显式PinSet reconciliation；
- schema v4缺少可信proof验证时间，进入v5时返回LEGACY_JOURNAL_V4_REQUIRES_STATUS_PROOF_ARCHIVE_RECONCILIATION；
- 不自动为旧proof补造verified_at_utc、PinSet历史或其他信任上下文。

旧journal应先做只读盘点、保存原始数据库和WAL/SHM证据，再通过单独审批流程决定重建新schema。不得通过默认当前时间填补历史验证时间。

## 4. 签名Status Proof Archive

### 4.1 Archive Snapshot入口

StatusProofArchiveWriter.append_journal_snapshot(journal, ...)是schema v5的只读快照入口。它要求：

- journal.schema_version为5；
- journal携带StatusAuthorityPinSetJournal；
- journal Provider/Account/Authority与Status PinSet Trust Anchor一致；
- journal存在外部PinSet checkpoint provider；
- 调用方传入StatusAuthorityPinSetCheckpoint；
- proof inventory非空。

入口导出PinSet history并读取all_status_proofs()，然后交给append_batch执行统一校验和归档。传入checkpoint必须来自独立受保护的高水位来源；本地参考实现只验证该checkpoint与导出的PinSet head相等，不能证明调用方所接checkpoint服务本身真实、独立或防回滚。

### 4.2 Proof逐条验证

每条归档proof记录保留：
- exact proof body bytes和signature bytes；
- proof ID、operation ID、request nonce、proof digest和status；
- Provider/Account/lookup contract/Status Authority上下文；
- issued_at_utc、expires_at_utc、verified_at_utc、recorded_at_utc；
- status key ID/version/epoch；
- status_pinset_sequence和status_pinset_digest。

归档过程重新核验canonical JCS body、proof digest、Ed25519 status proof signature、所有上下文绑定、时效、Trusted verification time和指定历史PinSet中的key lifecycle授权。历史proof可以使用其记录时对应的历史PinSet验证；但proof不能声称在一个已经撤销该key的较新PinSet上验证成功。

### 4.3 Manifest签名与追加链

每个archive manifest包含batch ID、generation、previous manifest digest/object SHA、Provider/Account/Authority/lookup contract、archive signer身份、公钥fingerprint、PinSet history/head/checkpoint、retention policy、创建时间、记录数和全部proof records。

- Manifest采用JCS canonical serialization；
- 先计算domain-separated manifest digest，再由独立Ed25519 archive signer签名；
- Archive signer不得复用PinSet Update Signer、任何Status Authority lifecycle key、业务签名key或Attestation Authority key；
- 后续generation追加前，Writer先验证前序完整archive chain；
- 新PinSet history必须保留上一代history的精确前缀，不能在相同genesis下切换到另一条PinSet fork；
- 跨代proof ID和request nonce不得重复；
- manifest必须绑定外部PinSet checkpoint；checkpoint与history head不匹配时，在写入对象前拒绝。

### 4.4 Content-addressed对象与结果协调

Writer和Verifier通过ImmutableStatusProofArchiveStore Protocol访问content-addressed objects。当前提供两种本地实现：

- InMemoryImmutableStatusProofArchiveStore：内存测试替身，带有测试专用corruption接口，用于模拟写入响应丢失和对象篡改。
- FileSystemImmutableStatusProofArchiveStore：本地持久reference store；目录权限要求无group/other访问（创建时0700），对象使用SHA-256文件名、O_EXCL create-only写入及0600权限；拒绝目录/对象symlink，写入后fsync文件和目录，并在read/reopen时校验对象hash。该API没有删除/覆盖操作。

文件系统store允许进程重启后重新打开同一目录并继续验证signed manifest chain。若PUT响应丢失，Writer仍按预期content address读取并比对同一payload；不使用新时间戳/新内容推测重试，也不会删除源proof rows。

## 5. 只读验证器与恢复边界

StatusProofArchiveVerifier.verify_chain要求调用方同时提供：
- 精确的archive head（generation、manifest digest、object SHA）；
- Provider/Account/Authority/lookup contract预期身份；
- 独立PinSet Trust Anchor；
- 与当前PinSet head精确匹配的外部checkpoint；
- 独立archive signer公钥。

验证器沿previous object/digest反向遍历完整manifest链，并逐代检查object SHA、canonical envelope、manifest Ed25519签名、scope、retention policy、PinSet history前缀/sequence/checkpoint、proof signature、nonce唯一性及proof ID唯一性。返回read-only verification report和proof records，不修改Store或Journal。

这里有两个必须区分的恢复动作：
- **已实现：** PinSet history export、signature verify和恢复到新的空PinSet Journal。
- **尚未实现：** 从Proof Archive重建新的Operation Journal、恢复operation state/业务签名、提交或回放Root状态。

因此Proof Archive验证成功只证明该归档包及其证明链可按所提供trust anchors复核，不等于整个签名业务数据库已完成灾备恢复。

## 6. Retention policy与归档处置

Manifest显式保存policy ID/version、approval status、retain-until UTC和legal-hold：

- NOT_APPROVED不得声称已批准的retain-until或legal hold；
- APPROVED必须给出retain-until或legal hold；
- 不允许系统自行编造法规或业务保留期限。

当前只是归档元数据和策略门禁。尚无保留期限调度器、legal-hold工作流、自动清理、GC、压缩或删除实现。源Operation Journal中的proof rows仍保留，归档完成不是删除源数据的授权。

## 7. 推荐调用顺序

1. 从独立、受保护、单调递增的Root-of-Roots/Quorum/External Floor获取PinSet checkpoint。
2. 对schema v5 Journal调用append_journal_snapshot，生成signed archive object和StatusProofArchiveHead。
3. 将content-addressed对象写入真正具备版本锁/WORM/独立故障域能力的存储；当前参考Store不能承担此角色。
4. 由独立服务使用CAS或等价单调规则发布archive head。Writer本身不提交head，也不能防止外部head指针回滚。
5. 恢复演练时，先用外部保存的archive head、archive signer pin、PinSet Trust Anchor和external checkpoint执行verify_chain。
6. 只有PinSet history独立验证通过且外部checkpoint一致时，才可向新的空库执行restore_history。
7. proof归档记录仅作为证据读取；Operation Journal重建需另行设计审批、状态重放和业务签名恢复方案。

## 8. D3C验收矩阵

资源文件：resouces/17-operation-maintenance-and-repair/provider-status-proof-archive-and-pinset-recovery-v1.csv。

22项场景分别覆盖PinSet export/verify/restore（5项）、signed archive/manifest/retention（12项）、schema v5 journal inventory/snapshot集成（3项）及filesystem archive store持久性/重开复验（2项）。专项测试方法：
- PinSet lifecycle测试中的export/tamper/restore/checkpoint/nonempty-target 5项；
- test_spare_parts_provider_status_proof_archive.py中的12项archive writer/verifier测试；
- test_spare_parts_provider_grant_floor_witness_recovery_root.py中的inventory、schema v5 snapshot和schema v4 migration gate 3项。
- 同一Journal集成测试文件中的Filesystem Store持久对象篡改检测、跨实例重开和完整manifest链复验2项（FS-001/FS-002）。

合计22项矩阵场景映射22项专项测试方法。

## 9. CI验收

[Knowledge Quality Run 47084936051](https://github.com/rexyll/cnc-knowledge/actions/runs/47084936051)验证tested head 34e4cc21f8c48193874c230fb9f8e2b7fadd15fd，completed/success：
- 两个必需Job均成功；
- 全库1956 tests / 41 skipped；
- CH12 numerical resource tests成功；
- CH17 fixture validator 0 errors / 5 warnings；
- offline simulation 30/30、failed=0、external_connections=NO、writes=NO；
- strict knowledge lint 0 errors。

状态：DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

## 10. 生产边界

- 当前提供InMemory测试Store和FileSystem本地持久reference Store；Filesystem Store使用create-only content-addressed文件、0700目录/0600对象、symlink拒绝和fsync/read-back，但rollback_resistant=false、cross_node_supported=false。高权限文件系统管理员仍可从目录/卷/快照层面替换、删除或回滚对象，因此不是WORM/Object Lock；尚无S3/Object Lock/远程加密对象存储或多节点共享后端。
- archive head没有写入外部单调高水位服务；完整archive chain的最新head仍需独立外部CAS/Quorum/Root-of-Roots保护，否则whole-chain pointer rollback无法由本地Verifier自行感知。
- 调用方传入的PinSet checkpoint必须来自独立服务；当前代码不证明生产checkpoint来源和服务故障域独立。
- PinSet恢复仅针对新建空PinSet Journal；没有Proof Archive到Operation Journal的恢复执行器。
- retention目前只有manifest策略门禁，没有执行调度、legal hold流程、自动清理或压缩。
- 源proof journal不删除；归档和journal不是跨数据库原子事务。
- 真实Provider Status Authority、生产PKI/HSM/KMS、WORM、跨区域多副本和灾备演练均未验证。

**最终状态：DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。** 本地Filesystem Store已通过重开与完整manifest链复验；不构成WORM或防回滚证明。


## 11. D3C 本地文件持久归档 Store 扩展

在保留 `InMemoryImmutableStatusProofArchiveStore` 作为测试替身的基础上，新增 `FileSystemImmutableStatusProofArchiveStore` 本地持久化参考实现。Writer/Verifier现在依赖 `ImmutableStatusProofArchiveStore` Protocol，可使用内存测试Store或本地文件Store，不改变proof、manifest和PinSet history wire format。

文件Store以原始signed envelope的SHA-256作为对象名，使用create-only `O_EXCL` 防止API覆盖既有对象；对象写入后执行flush/fsync与read-back digest核验，目录权限为0700、对象权限为0600，并拒绝最终归档目录/对象符号链接。相同内容重复写入按content address幂等返回；文件字节被篡改后，读取和相同对象再次写入都必须报告digest mismatch。新实例可重开同一目录，继续读取并验证完整签名manifest链。

新增两个场景 `FS-001～FS-002`，分别覆盖文件对象的跨实例持久化/篡改检测，以及FileSystem Store重开后对完整签名归档链、proof、PinSet和checkpoint的复核；对应两个新增专项测试方法。D3C总矩阵更新为22项场景/22项专项测试方法。

**重要边界：** FileSystem Store只提供本地进程重启后的持久性和内容摘要检测，不是WORM/Object Lock，不具备rollback resistance，也不支持跨节点共享。拥有足够文件系统权限的管理员仍可从目录、卷、快照或备份层面替换、删除、恢复旧对象。外部archive head仍需由独立单调服务通过CAS/Quorum/Root-of-Roots提交；本轮未实现该服务，也未实现proof归档回写Operation Journal。

**本地Store专项验收：** [Knowledge Quality Run 47084936051](https://github.com/rexyll/cnc-knowledge/actions/runs/47084936051) / tested head `34e4cc21f8c48193874c230fb9f8e2b7fadd15fd` completed/success；全库1956 tests / 41 skipped，两个必需Job成功，CH12成功，fixture 0 errors / 5 warnings，离线30/30，strict lint 0 errors。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
