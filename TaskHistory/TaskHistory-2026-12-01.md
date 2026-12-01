# 2026-12-01 任务历史

## Round120-TAI-15 — 外部审计检查点 SQLite 持久化参考适配器

- **登记时间：** 2026-12-01T08:12:00+08:00（Asia/Shanghai）。
- **分支基线：** main；基线提交 `bf714235f989b5309c7ad6bcd6286ca79fa374ba`。遵循main-only，不创建分支。
- **目标：** 将Round119仅内存的审计检查点单调存储推进为可重启恢复的SQLite参考适配器。
- **范围：** 精确envelope持久化、事务性CAS、trust pin固定、读取时完整验签和checkpoint链核验、旧检查点导入拒绝，以及共同快照回滚限制验证。
- **交付计划：** 实现模块、专项单测、10项CSV矩阵、专题设计文档，并同步CH17 README、资源README/ASSET-INDEX、TaskPlan和本日TaskHistory。
- **安全边界：** 本地SQLite不是独立故障域或WORM；无法检测数据库/WAL/备份被共同恢复为内部一致的旧快照。没有远端linearizable服务、HSM/KMS、mTLS/RBAC或生产防回滚。
- **实现提交：** `d59746ffc2594ad651e784db62a18d14e39c580e`（main）。
- **CI：** [Knowledge Quality Run 46459207885](https://github.com/rexyll/cnc-knowledge/actions/runs/46459207885)，head SHA与实现提交一致；Knowledge structure and data quality、CH12 numerical resource tests两个必需Job均completed/success。
- **专项测试：** 新增10项SQLite持久化适配器测试，随全库单元测试通过；覆盖精确envelope重启恢复、CAS/多实例、链连续性、trust pin、存储篡改、旧checkpoint导入和共同快照回滚限制。
- **全库测试：** 1326 tests / 40 skipped；CH12数值资源测试143/143通过。
- **质量检查：** 知识结构/数据质量PASS（0 errors、5 warnings）；严格知识校验PASS（0 errors：22 chapters、227 Markdown、735 links、262 entities、240 relationships、428 sources、837 chapter source citations）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **矩阵：** ASSET-000123 / TAICPS-001～TAICPS-010已标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，证据为Run 46459207885和实现提交。
- **安全边界：** 测试明确证明共同恢复内部一致的旧SQLite快照会回退当前head且本地适配器无法识别；没有外部单调Witness、远端quorum、WORM、独立备份域、HSM/KMS或生产部署。
- **完成结论：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## Round121-TAI-16 — Remote Witness服务API契约与客户端协议参考切片

- **登记时间：** 2026-12-01T17:20:00+08:00（Asia/Shanghai）。
- **分支基线：** main @ 10c8842f4df5851a85c1fbefdbf9ba978476aa88；不创建分支。
- **目标：** 将Round116外部单调Root/Continuity设计转化为最小远端服务API契约，并验证客户端receipt、线性读标记、CAS、request ID幂等及unknown outcome恢复规则。
- **范围：** GetHead、Initialize、AdvanceCAS、GetRequest、GetAudit、GetTrustStatus API契约；mTLS peer identity/RBAC边界；Root提交+Continuity proof双确认；nonce绑定Ed25519 receipt；错误语义和生产门槛。
- **实现：** 新增transport-neutral RemoteWitnessTransport Protocol、RemoteWitnessProtocolClient和InMemoryRemoteWitnessServiceFake。Fake仅用于协议一致性测试，不实现网络服务、跨主机linearizability或独立故障域。
- **测试矩阵：** ASSET-000124 / TAIRPC-001～TAIRPC-015，覆盖成功CAS、冲突、幂等、丢响应恢复、Continuity中断、身份/信任pin、签名篡改和并发单赢家。
- **交付文档：** CH17远端服务契约、资源CSV矩阵、TaskPlan、TaskHistory及README/ASSET-INDEX同步。
- **实现提交：** `da26bd98ca98f0d22215ea5128661b8f78c6c600`；标识符正则修复 `7842eaa47599e7bbad45d13b0e163c9bc2a0477d`；最终负向测试提交 `5dad0a3ea89a5ba91736feca7fac01367cf1c7fa`，均在main。
- **修复记录：** 首次CI暴露ID正则结束锚点被双重转义的问题，15项测试初始化失败；修复后专项测试通过，并补充正确签名但consistency=STALE的独立负向测试。
- **CI：** [Knowledge Quality Run 46467261223](https://github.com/rexyll/cnc-knowledge/actions/runs/46467261223)，最终head SHA与最终测试提交一致；两个必需Job均completed/success。
- **专项测试：** TAIRPC-001～TAIRPC-015全部覆盖并通过，包括强一致读语义、CAS、幂等、request ID重用拒绝、丢响应恢复、Root已提交但Continuity不可用、namespace/epoch及service trust pin、签名篡改、nonce replay、并发单赢家、未授权principal和stale follower拒绝。
- **全库测试：** 1342 tests / 40 skipped；CH12数值资源测试143/143通过。
- **质量检查：** Knowledge structure/data quality PASS（0 errors、5 warnings）；strict knowledge lint PASS（0 errors：22 chapters、228 Markdown、739 internal links、262 entities、240 relationships、428 sources、837 chapter source citations）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **矩阵：** ASSET-000124 / TAIRPC-001～TAIRPC-015全部标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，证据为Run 46467261223和最终测试提交。
- **边界：** 未部署HTTP/gRPC服务端、真实mTLS/RBAC、Root quorum、独立Continuity、WORM、HSM/KMS或远端灾备；没有生产审批。Fake仅为单进程volatile模型，不证明跨主机linearizability。
- **完成结论：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## Round122-TAI-17 — Remote Witness HTTP Transport Adapter 与 OpenAPI v1

- **登记时间：** 2026-12-01T09:06:00+08:00（Asia/Shanghai）。
- **分支基线：** main @ f64e91e0152dfb702bc91b61604f1cf2c334c38c；严格main-only，不创建分支。
- **目标：** 将Round121 transport-neutral Witness协议映射到HTTP客户端，并定义正式OpenAPI 3.1接口契约。
- **范围：** GetHead、AdvanceCAS、GetRequest HTTP映射；HTTPS客户端证书配置、loopback-only明文测试限制、无自动重定向、严格wire schema、响应大小上限、错误状态映射和unknown outcome恢复。
- **交付：** 标准库HTTP adapter、ThreadingHTTPServer测试harness、OpenAPI 3.1 JSON、TAIRHT-001～TAIRHT-012测试矩阵、CH17专题文档及资源登记。
- **身份约束：** HTTP adapter不发送principal_id；生产Gateway必须由mTLS peer certificate映射principal。Loopback HTTP测试只验证wire适配，不证明真实mTLS。
- **安全边界：** 未实现服务端、Root Quorum、独立Continuity、WORM、HSM/KMS或生产部署；CI通过后只标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **状态：** IN_PROGRESS；专项测试与Knowledge Quality CI待验收。


### Round122-TAI-17 — 最终验收补充

- **测试提交：** `ae518481ce8c2e0f0f9e4eb12c6f75dd7c38d5c2`；Round122实现 `95d0e3c0d45a0f73063f3e838f754ace08062fc1`；修复重复URL拼接 `8fb1cec6b842f7538144e5ba59077e17b8ff0109`。
- **CI：** [Knowledge Quality Run 46551444337](https://github.com/rexyll/cnc-knowledge/actions/runs/46551444337)两个必需Job均completed/success，最终head SHA与测试提交一致。
- **专项测试：** TAIRHT-001～TAIRHT-012全部通过。首轮CI发现namespace helper重复拼接base URL，修复后重新验收；另补充重定向拒绝、响应大小上限、GET schema无效等负向测试，避免只登记未验证的矩阵场景。
- **全库测试：** 1354 tests / 40 skipped。CH12数值资源测试143/143。
- **质量检查：** 知识结构/数据质量0 errors、5 warnings；strict lint 0 errors（22 chapters、229 Markdown、744 links、262 entities、240 relationships、428 sources、837 chapter source citations）；CH17离线30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **矩阵：** ASSET-000125 / TAIRHT-001～TAIRHT-012均标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **安全边界：** HTTP wire harness仅loopback；HTTPS要求client certificate并由SSLContext加载，但未运行真实mTLS服务端。未部署Root Quorum、独立Continuity、WORM、HSM/KMS、RBAC或跨故障域灾备。
- **完成结论：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## Round123-TAI-18 — Remote Witness mTLS Peer Identity Mapping 与 Namespace RBAC 参考实现

- **登记时间：** 2026-12-01T09:20:00+08:00（Asia/Shanghai）。
- **分支基线：** main @ 4daf2f5c3b38e6e71a9ed0e7fb9f5fbfc43a933d；严格main-only，不创建分支。
- **目标：** 将Round122客户端证书配置推进到可执行的服务端Gateway身份映射和deny-by-default授权。
- **范围：** TLS 1.2+ CERT_REQUIRED服务器上下文、peer leaf DER提取、SHA-256 fingerprint映射、principal/Witness/namespace/operation授权、REVOKED/DISABLED拒绝。
- **测试：** 临时测试CA、server/client证书、有效/未知/撤销/未受信client、多种scope和reader-only操作，完整接入Round121 RemoteWitnessProtocolClient与Round122 HTTP transport。
- **交付：** mTLS身份映射模块、10项以上专项测试、TAIRMT-001～TAIRMT-012矩阵、CH17专题及资源登记。
- **边界：** trust snapshot仅为内存参考快照；测试CA/私钥仅存临时目录。无CRL/OCSP动态刷新、SPIFFE、KMS/HSM、生产Trust Registry、生产Gateway、Root/Continuity跨故障域。
- **状态：** IN_PROGRESS；专项测试与Knowledge Quality CI待验收。


### Round123-TAI-18 — 最终验收补充

- **实现提交：** `b66dfd028799a3b62b4b30722f2853f618c03373`；指纹正则修复 `83594882c33cda1ccca51e3697bde620a8ecd143`；TLS测试server shutdown修复 `0b5acebae5bdbb09aa36cca1020edcb917e7cba8`；reader只读状态断言修复 `ae014eebdeef8cdf34d6a83a22be18b58c453a3c`。
- **CI：** [Knowledge Quality Run 46553638106](https://github.com/rexyll/cnc-knowledge/actions/runs/46553638106)最终head SHA与reader测试修复提交一致；两个必需Job均completed/success。
- **专项测试：** TAIRMT-001～TAIRMT-012全部矩阵场景覆盖并通过，使用10个专项测试方法组合验证。首轮CI发现fingerprint regex双重转义，随后修复；第二轮暴露TLS失败握手后server循环accept导致shutdown无法结束，改为将握手OSError交回socketserver请求循环；第三轮reader用例去掉“共享backend初始为空”的错误假设，改为验证AdvanceCAS拒绝后head保持不变。
- **全库测试：** 1364 tests / 40 skipped；CH12 143/143。
- **质量检查：** 结构/数据质量0 errors、5 warnings；strict lint 0 errors（22 chapters、230 Markdown、748 links、262 entities、240 relationships、428 sources、837 chapter source citations）；CH17离线30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **矩阵：** ASSET-000126 / TAIRMT-001～TAIRMT-012全部标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **边界：** 临时CA与私钥只在测试临时目录；trust snapshot为内存参考实现；无CRL/OCSP动态撤销、SPIFFE、HSM/KMS、生产Trust Registry、生产Gateway、Root Quorum或独立Continuity故障域。
- **完成结论：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

## Round124-TAI-19 — Remote Witness Durable Trust Registry 与证书生命周期（实现/CI进行中）

- **登记时间：** 2026-12-01T16:55:00+08:00（Asia/Shanghai）。
- **基线：** main @ 238955154bd9b22c760414aa7d459d92dfd0134d；严格main-only，不创建分支。
- **目标：** 将Round123的内存mTLS trust snapshot推进为可重启的SQLite本地参考注册表，提供证书登记、轮换、重叠窗口、撤销/禁用、CAS、幂等管理请求和信任审计链。
- **实现提交：** 4bdca152187d4e0d4b005301415d1c4c79b62f99（实现模块及18项专项测试；CI进行中）。
- **交付：** 新增SQLite Trust Registry模块、18项专项unittest和TAIDTR-001～018资源矩阵；新增专题文档并同步TaskPlan、TaskHistory及CH17资源索引。
- **CRL/OCSP边界：** 提供状态证据Provider契约和严格过期缓存；仅fresh GOOD放行，REVOKED/UNKNOWN/过期/Provider异常全部拒绝。没有真实CRL分发点/OCSP responder连接，Provider必须承担证据签名和issuer验证。
- **安全边界：** SQLite及WAL仍是同一主机/管理/备份域；哈希链不能防止有权管理员重写整库；minimum_trust_revision只有从域外独立单调锚注入才可检测共同回滚。未实现生产Trust Registry、跨主机一致性、WORM、HSM/KMS、生产mTLS Gateway或独立灾备。
- **当前结论：** IN_PROGRESS；不提前标记LOCAL_SYNTHETIC_TEST_PASS，待专项测试和Knowledge Quality CI验收。

### Round124-TAI-19 — 最终验收记录

- **实现提交：** `4bdca152187d4e0d4b005301415d1c4c79b62f99`；测试修复 `9cdfbac9c69d5968e2e2040c4bcad7057c1f63ac`；binding与审计状态摘要加固 `7eb4967023c9506e98cc369d32304a43009e6035`；轮换/缓存测试修复 `640561dde1b15ed5f6aea43247c8f13e3e3d383f`；registry state与idempotency ledger摘要加固 `8be0ff23cee8b70f5cd7b82fdae73002b32a7e35`，均在main。
- **文档/资源归档提交：** `10d881123f1cc49118ac5a9a82b5f5aa54e4bdfc`；包含专题、18项CSV矩阵、CH17/资源README、ASSET-INDEX、TaskPlan和TaskHistory。
- **CI：** [Knowledge Quality Run 46612757602](https://github.com/rexyll/cnc-knowledge/actions/runs/46612757602)验证最终实现/测试；[Knowledge Quality Run 46613050989](https://github.com/rexyll/cnc-knowledge/actions/runs/46613050989)验证文档/资源归档，两个Run的两个必需Job均completed/success。
- **专项测试：** TAIDTR-001～TAIDTR-018共18项通过，覆盖持久化重启、管理员allowlist、revision CAS、幂等/ID冲突、rotation overlap和即时撤销、revoke/disable、双实例并发单赢家、审计事件篡改、certificate binding和idempotency数据行篡改、域外minimum revision旧快照检测、CRL/OCSP GOOD/过期/REVOKED/UNKNOWN/服务不可用、TLS socket peer DER入口及scope拒绝。
- **全库测试：** 1382 tests / 40 skipped；CH12数值资源测试143/143。
- **质量检查：** Knowledge structure/data quality PASS（0 errors、5 warnings）；strict knowledge lint PASS（0 errors：22 chapters、231 Markdown、751 internal links、262 entities、240 relationships、428 sources、837 chapter source citations）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **安全边界：** 本轮只交付本地SQLite参考注册表。没有真实CRL/OCSP responder或Provider签名/issuer验证实现；没有生产Trust Registry、生产Gateway、HSM/KMS、WORM或远端quorum。SQLite及WAL与备份同处一个管理/恢复域；hash chain与state digest能检测局部修改，不能抵御有权限者重写整库；共同回滚只有在minimum revision由独立域外单调锚提供时才可检测。所有结果仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **完成结论：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

## Round125-TAI-20 — Remote Witness Durable mTLS HTTP Gateway（2026-12-01）

- **计划：** 先在CH17 TaskPlan新增6.11 Round125节点（提交 `c93a3e57f4875a81a171b8a8b9b78bf97ec12485`），保持main-only。
- **基线：** Round124已在Knowledge Quality Run 46613050989验收；全库1382 tests / 40 skipped、CH12 143/143、strict lint 0 errors。
- **实现：** 新增HTTPS服务端Gateway模块，绑定Round122 HTTP v1 wire contract、Round123 mTLS身份模型与Round124 SQLite Durable Trust Registry；每请求从TLS peer leaf DER解析principal并读取最新Trust Registry revision，实行Witness/namespace/operation授权后才调用注入的Witness service。
- **路由/安全：** 只开放GET head、GET request、POST advance-cas；TLS 1.2+ / CERT_REQUIRED；拒绝principal伪造header/body、重复query/JSON key、异常path、未知字段和超限body；无Trust Registry管理API和明文HTTP服务模式。
- **测试与资源：** 新增真实本地TLS临时CA集成测试及ASSET-000128 / TAIMHG-001～TAIMHG-012矩阵；测试和矩阵尚待CI验收，当前场景均NOT_RUN。
- **实现提交：** Gateway模块 `03437f6786fc229176ceabf0f49a920ec529151d`；测试初版 `171693e7d27ce2136c77a4e163b9c82fbc91e44a`；路径/错误处理修复 `dc08defcfa81343086b9708ec704ae1fe259e8fd`；测试证书fixture修复 `1bec748a6bfb7fa44344c0a52a2503906cd3c9af`；mTLS错误类型导入修复 `3ccf3e8c9cf4022a630f6c53735598aad5dfbf6e`；CSV矩阵 `357bb8fd82b54ad412788627155cf8127a88f5e2`；专题文档 `e6948da73302472ce897f5504238b217dafd19bf`。
- **当前边界：** 已写入文档和测试设计，但尚无CI结果，不能将任何测试矩阵标记为PASS。临时证书私钥只在测试临时目录；SQLite与备份仍为同一故障/管理域；无真实CRL/OCSP responder、Root quorum、独立Continuity/WORM、HSM/KMS或生产部署。


### Round125-TAI-20 — 最终验收补充

- **测试修复：** 首轮运行发现两个测试断言问题：TLS配置错误消息正则不匹配；unknown outcome恢复后测试又显式查询一次，GetRequest调用计数应为2。修复提交 `dd181cd4a0c71bb2c84bf1bd3142ad8b6434f6af` 的CI通过；随后补充无客户端证书、disabled证书即时拒绝与Transfer-Encoding拒绝三项测试，提交 `3c3ceeb52debf78289ba51f3b37a045c500f8a27` 验收通过。
- **资源/边界修复：** CSV列宽校验修复提交 `651f1d521784aeeb04b846fb7eb4de323a98c919`；TaskPlan澄清外部CRL/OCSP Provider仅显式注入时启用、当前没有真实Provider，提交 `a0c35924b3dc0505d02ea0aedfa1795bbd1cdd79`。
- **最终CI：** [Knowledge Quality Run 46623958320](https://github.com/rexyll/cnc-knowledge/actions/runs/46623958320)，两个必需Job completed/success；全库1400 tests / 40 skipped，Gateway专项18个测试方法通过；CH12 143/143；结构/数据质量0 errors/5 warnings；strict lint 0 errors；CH17离线30/30，failed=0，external_connections=NO，writes=NO。
- **矩阵结论：** ASSET-000128 / TAIMHG-001～TAIMHG-012共12项场景均标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **最终状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。没有真实CRL/OCSP responder、生产Root/Continuity quorum、跨管理域Registry、WORM、HSM/KMS或生产服务部署；SQLite与备份仍在相同管理/恢复域。


## Round126-TAI-21 — Durable External Trust Registry 与签名快照同步（2026-12-01）

- **基线：** main @ `797be90216b5cd3323dac220b3c5b8a924e31696`，Round125 Gateway已完成本地真实TLS验收。
- **计划：** 新增CH17 TaskPlan 6.12 Round126，区分Round124 mTLS client-certificate Registry与Round105 Witness Ed25519 signer Trust Registry。
- **实现提交：** 持久化/快照模块 `a83eb5f2ecbf3aac4de887d2cad843ad9f98666e`；signer enrollment revision与全局trust revision语义修复 `39c1e9bbf58c8b1483311eb64f49893e4c334aec`；持久化生命周期字段校验 `911b79c60e3f979ba3bc6898f797fa19d7e6a0de`；专项测试及修正 `8a13be23fa402b6f3bf01c7bc0544178415bb550`、`ef7328f4e1eb32d8b2943c46f4a7fce270936d87`。
- **设计/资源：** 新增 [External Trust Registry持久化与签名快照专题](../docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-external-trust-registry-snapshot.md) 与ASSET-000129 / ETTR-001～014矩阵；完成资源索引、知识实体和任务计划同步。
- **关键行为：** Public signer keys、key lifecycle、global trust revision和hash-linked audit由SQLite持久化；完整快照由独立publisher Ed25519 key签名，导入校验publisher pin、minimum revision、全链digest、state digest、audit prefix和same-revision fork。安装后必须通过每个namespace的Anchor CAS同步才可接受新key。
- **版本修复：** Registry global trust revision记录全部管理状态变化；Signer key enrollment revision在key本身生命周期内稳定。撤销RETIRING key推进全局revision，不把仍ACTIVE的new signer误判为stale；Anchor未同步全局revision之前仍拒绝新的phase。
- **最终CI：** [Knowledge Quality Run 46646825304](https://github.com/rexyll/cnc-knowledge/actions/runs/46646825304)，head `ef7328f4e1eb32d8b2943c46f4a7fce270936d87`，两个必需Job success；18/18新测试通过；全库1418 tests / 40 skipped，CH12 143/143，结构/数据质量0 errors/5 warnings，strict lint 0 errors，CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **边界：** 仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。SQLite数据库和snapshot文件仍属于调用方管理/备份域；无独立quorum、mTLS snapshot transport、WORM、HSM/KMS、生产publisher auth或跨主机一致性。审批字符串不是已认证的人类审批身份。
- **完成状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## Round127-TAI-22 — Root Continuity 3-of-5 Quorum Certificate（实施中）

- **基线：** main @ `2353f5686379dbcc064028036c1182548df952d7`；Round126签名Trust Registry快照同步已验收。
- **计划：** 新增CH17 TaskPlan 6.13，目标为对Root/Continuity共同确认的位置建立3-of-5 Ed25519签名高水位证书，并以域外minimum position/digest拒绝旧证书。
- **新增实现：** `scripts/spare_parts_provider_grant_floor_witness_root_continuity_quorum.py`；定义固定membership epoch、checkpoint digest、成员签名投票、每成员SQLite单位置单签CAS、3-of-5证书聚合/验签和外部floor验证。
- **新增测试：** `tests/test_spare_parts_provider_grant_floor_witness_root_continuity_quorum.py`，16项测试方法覆盖Root/Continuity对齐、backlog拒签、持久投票、exact replay、equivocation、3-of-5/2-of-5、重复/无效投票、多数派交集、外部高水位、篡改和并发。
- **矩阵/专题：** 新增ASSET-000130 / ETQ-001～ETQ-016及[Quorum专题](../docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-continuity-quorum.md)；CH17 README、资源README、ASSET-INDEX与ENTITY-REGISTRY已登记初始条目。
- **首轮测试反馈：** 首次新增测试运行发现两处测试夹具问题：两个独立生成的Root首条commit包含不同内容摘要，不能假定等价；陈旧position测试预期异常类型过窄。后续改为SQLite在线备份复制共同前缀，并调整拒绝断言。修正后最终CI待核验。
- **安全边界：** 多个本地SQLite文件与测试注入密钥不构成真实Raft/Paxos、独立管理/备份故障域或WORM。若达到阈值的成员数据库/密钥被共同回滚或控制，仍可能重建竞争证书；external minimum floor必须由更高层独立信任根持有。
- **状态：** IN_PROGRESS / CI_VALIDATION_PENDING / NOT_PRODUCTION_VALIDATION。


### Round127-TAI-22 — 最终验收补充

- **实现与测试：** `scripts/spare_parts_provider_grant_floor_witness_root_continuity_quorum.py`及`tests/test_spare_parts_provider_grant_floor_witness_root_continuity_quorum.py`完成；16/16测试方法通过。首轮测试发现分叉测试的独立Root初始化数据并非确定性相同，随后改用SQLite在线backup复制相同position-1前缀，再分别写入position-2分叉；陈旧position测试也按实际Conflict类型修正。
- **多数派交集：** 五个成员先对共享position-1投票；分支A的三个成员签署position-2后，分支B即使内部Root/Continuity链一致，也只能获得其余两个成员的签名，不能达到3-of-5。已签分支A的成员拒绝同位置第二次签名。
- **外部高水位：** 验证器要求域外minimum position/checkpoint digest，仅接受精确read-back或直接后继；测试覆盖同位置fork、旧证书回滚、跨位置跳号、错误前驱拒绝。
- **CI：** [Knowledge Quality Run 46650290707](https://github.com/rexyll/cnc-knowledge/actions/runs/46650290707)，head `b42fd90125dffffa519354cd6de09b0af0109182`，两个必需Job成功；全库1434 tests / 40 skipped；CH12 143/143；结构/数据质量0 errors/5 warnings；strict lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **矩阵与索引：** ASSET-000130 / ETQ-001～ETQ-016全部验收；KNOW-000066、CH17 README、资源README、ASSET-INDEX和TaskPlan已同步。
- **限制：** 3-of-5仅在单机多SQLite成员日志及测试注入密钥上模拟。无真实分布式共识、网络分区/节点替换、独立管理员/备份故障域、mTLS、WORM、HSM/KMS或Root-of-Roots生产服务；外部minimum floor必须位于成员数据库和备份之外。
- **完成状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## Round128-TAI-23 — Root-of-Roots 外部高水位服务接口与签名回执

- **基线：** main @ `7ed95443c31d3af0e16122671ca6d98e663cac0d`；Round127 3-of-5 checkpoint CI已验收。
- **计划：** 新增CH17 TaskPlan 6.14，接合Round108 Monotonicity Witness Service Contract、Round116 External Monotonic Anchor Contract与Round127 quorum certificate，定义更高层Root-of-Roots外部单调序列与签名回执接口。
- **新增实现：** `scripts/spare_parts_provider_grant_floor_witness_root_of_roots_service.py`。提供transport-neutral Protocol、process-local `InMemoryRootOfRootsService` fake、explicit expected-absent Initialize、AdvanceCAS、GetHead、GetRequest、nonce-bound Ed25519 receipts、service trust pin、external floor validator和test-only coordinated state snapshot rollback injection。
- **新增专项测试：** `tests/test_spare_parts_provider_grant_floor_witness_root_of_roots_service.py`，19/19测试方法通过。覆盖quorum certificate验证、namespace/generation绑定、3-of-5阈值、CAS并发单赢家、幂等request replay/冲突、签名身份/nonce、GetHead/GetRequest和同签名key下的服务旧快照回滚。
- **关键身份绑定修正：** Round127 quorum checkpoint显式加入成员签名覆盖的witness_id、namespace_id与namespace_generation；Root-of-Roots对证书claim与请求资源身份逐字段比较，并在外部记录和签名回执中保留generation。有效但归属其他namespace/generation的证书被拒绝。
- **回滚实验：** 服务position 2提交后，把测试fake的服务history/request ledger恢复到position 1，但继续使用同一服务签名私钥。position 1 GetHead回执签名有效；只有依赖域外保存的position 2 external floor时，客户端才拒绝其过期状态。证明签名认证不等于freshness。
- **矩阵/正文：** 新增ASSET-000131 / ETRO-001～ETRO-019及专题 `provider-grant-floor-witness-root-of-roots-service.md`；更新CH17 TaskPlan、README、资源README、ASSET-INDEX及KNOW-000067。
- **最终CI：** [Knowledge Quality Run 46655512524](https://github.com/rexyll/cnc-knowledge/actions/runs/46655512524)，head `294b6179988bd712e238d498bbef6af0e4e6eef4`，两个必需Job均completed/success；全库1453 tests / 40 skipped；CH12 143/143；结构/数据质量0 errors/5 warnings；strict lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **生产边界：** 本轮只有进程内存fake，没有真实远端服务、共识、mTLS、HSM/KMS、WORM/透明日志或独立ultimate floor。服务与其唯一外部floor共同回滚仍不可检测；未接入Production Unified schema-v2，未执行Restore/Cutover或业务写入。
- **完成状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## Round129-TAI-24 — Root-of-Roots mTLS HTTPS Transport Adapter

- **基线：** main @ `40c733a783208f16bc5f785f2994e6a3345217a5`；Round128 Root-of-Roots Protocol与external floor verifier已验收。
- **计划：** 新增CH17 TaskPlan 6.15，复用Round124 durable client certificate registry与Round125 mTLS Gateway边界，为Root-of-Roots独立实现HTTP/1.1 over TLS server和client transport。
- **新增实现：** `scripts/spare_parts_provider_grant_floor_witness_root_of_roots_mtls_http.py`。服务端要求TLS 1.2+/CERT_REQUIRED，提供Initialize、AdvanceCAS、GetHead、GetRequest四类路由；客户端`HTTPSRootOfRootsTransport`执行CA server validation、hostname verification和client certificate mutual TLS，不自动重试POST、不代替验签。
- **身份与授权：** 服务端逐请求从SSLSocket获取peer leaf DER，通过SQLiteRemoteWitnessTrustRegistry当前状态完成认证与witness/registry route namespace/operation scope授权。证书身份不接受header/body伪造。Trust Registry route namespace alias与Root-of-Roots业务namespace path/generation独立；POST业务三元组必须匹配固定目标。
- **新增专项测试：** `tests/test_spare_parts_provider_grant_floor_witness_root_of_roots_mtls_http.py`，15/15测试方法通过；真实loopback TLS、未注册证书、撤销即时生效、新证书动态注册、operation scope拒绝、principal spoof、namespace/generation mismatch、重复JSON/query、body超限、无客户端证书、method/route拒绝及409 no-retry均覆盖。
- **资源/正文：** 新增ASSET-000132 / ETRM-001～ETRM-015及专题`provider-grant-floor-witness-root-of-roots-mtls-http.md`；Round129测试矩阵与CH17/资源README、ASSET-INDEX、ENTITY-REGISTRY和TaskPlan同步。
- **代码CI：** [Knowledge Quality Run 46659881443](https://github.com/rexyll/cnc-knowledge/actions/runs/46659881443)，head `393bf2cab0548c4cd36ceb41d26e1feebb007a89`，两个必需Job均completed/success；全库1468 tests / 40 skipped；CH12 143/143；结构/数据质量0 errors/5 warnings；strict lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **边界：** 临时本地CA/leaf、SQLite Trust Registry和注入service test double只证明本地transport conformance；本轮仅HTTP/1.1，无HTTP/2、真实生产PKI/CRL/OCSP、SPIFFE、HSM/KMS、WORM、远端共识或独立管理/备份域。没有接入Production Unified schema-v2，无业务写入。
- **Unknown outcome追加测试：** 测试double先保存AdvanceCAS原请求，再模拟响应返回前ConnectionError；Gateway将mutation结果映射为504，客户端没有自动重试；客户端使用原request ID和原request digest并携带新nonce执行GetRequest，读取到原COMMITTED结果。ETRM-015覆盖该流程。
- **完成状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## Round130-TAI-25 — SQLite Durable Root-of-Roots Service Reference Adapter

- **登记时间：** 2026-12-01T22:21:00+08:00（Asia/Shanghai）。
- **基线与分支：** 从Round129已验收的main继续；全程只操作`main`，未创建分支。
- **目标：** 将Round128进程内Root-of-Roots协议fake升级为可重启恢复的单机SQLite参考服务，并注入Round129 mTLS HTTPS Gateway；保持既有请求、record、receipt、Ed25519签名和external floor协议不变。
- **核心实现：** 新增`scripts/spare_parts_provider_grant_floor_witness_root_of_roots_service_sqlite.py`。服务配置固定service identity/epoch/cluster/key/trust revision、公钥指纹和quorum membership摘要；持久化record链、规范请求、原始签名receipt与head。Initialize/AdvanceCAS在`BEGIN IMMEDIATE`事务中执行四字段CAS、quorum certificate验证、record/receipt/idempotency原子写入；读路径从SQLite重载并验完整record/request/receipt链。
- **错误关闭与并发：** SQLite连接、WAL/PRAGMA、锁等待、schema与持久化证据异常fail-closed；双实例竞争只有一个CAS赢家。拒绝内存DB和URI路径、trust/membership漂移、配置行缺失、链缺口和record/request/receipt/head篡改。
- **新增专项验证：** ETROS-001～ETROS-019全部通过。新增四字段CAS、generation绑定、链缺口、SQLite writer-lock timeout、多实例CAS、服务重启幂等恢复、common snapshot rollback的带外floor拒旧，以及真实loopback TLS/mTLS Gateway四操作集成；服务重启后经HTTPS GetHead和GetRequest恢复原结果。
- **实现/测试提交：** service adapter `39e4572aef5d38cb1e42056072fbdb1d062ab4e1`；初始化硬化 `5a9772b9f2d572e1add91cc24589badba6755756`；专项测试 `c3708000caafe82eb6f8dc852d6a30ded1549e73`、`7f0fdbbf26e6dc09573163bc85777a3272a18902`、`8d3bee8eb44cdfe0a22db069c1adce269a44a72e`、`087c49bc3fc079391ed7f371a86e59ccf892dc8f`；WAL/SQLite错误映射修正 `4c0ba59fdddbd368f4828d260f73f35994c16093`。
- **设计与资源：** 新增`docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-of-roots-sqlite.md`、`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-of-roots-sqlite-v1.csv`、ASSET-000133、KNOW-000069和REL-000241；更新CH17 TaskPlan/README、资源README/ASSET-INDEX、ENTITY-REGISTRY。
- **中间失败透明记录：** Run 46663848074曾在早期测试导入阶段失败；Run 46665481832因链缺口测试期望错误码与实现实际错误码不一致而失败。修正断言为`CHAIN_OR_REQUEST_GAP`，并补充服务重启后HTTPS GetRequest恢复验证。未隐藏失败运行。
- **最终CI：** [Knowledge Quality Run 46665910561](https://github.com/rexyll/cnc-knowledge/actions/runs/46665910561)，head `087c49bc3fc079391ed7f371a86e59ccf892dc8f`；两个必需Job均completed/success；全库1503 tests / 41 skipped（1462 passed）；CH12数值资源测试Job success；知识结构/数据质量0 errors / 5 warnings；strict lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **生产差距：** SQLite及WAL/普通备份仍在一个回滚域；共同恢复为内部一致旧快照时，本机服务不能自行检测。仍需把RootOfRootsExternalFloor置于服务数据库和普通备份之外的独立域。没有真实跨主机quorum、Raft/Paxos、WORM、生产PKI、HSM/KMS或生产机床连接，未接入Production Unified schema-v2，无业务写操作。
- **完成状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## Round131-TAI-26 — Independently Custodied Root-of-Roots External Floor Authority

- **登记时间：** 2026-12-01T22:28:00+08:00（Asia/Shanghai）。
- **基线与分支：** Round130已在main最终验证通过；本轮继续只操作main，不创建分支。
- **缺口：** \`RootOfRootsExternalFloor\`当前仍是调用方提供的四字段状态对象，尚无独立Authority服务负责floor持久化、CAS推进、签名回执和unknown-outcome恢复。若floor与Root-of-Roots服务及普通备份共同回滚，旧状态可能被重新接受。
- **计划：** 新增独立External Floor Authority Protocol、local-only SQLite conformance adapter和客户端协调器。推进floor前验证Root-of-Roots原始签名receipt、service trust pin、request identity、namespace/generation和四字段前驱；Authority自身另有独立service trust pin与nonce-bound Ed25519 receipt。
- **安全边界：** 两个SQLite文件、不同进程或软件密钥本身不等于独立故障域；共同快照回滚和Authority trust pin共同回滚的限制必须明确测试，生产仍需独立管理/存储/备份域。
- **规划提交：** \`cc1347594a8ce6a192ba1ec930e181594898ba41\`；详见CH17 TaskPlan 6.17 / Round131-TAI-26。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；已完成协议专题、ETFA-001～ETFA-022矩阵、实现模块和27项专项测试。


- **Round131补充交付（实现/验收）：** 新增专题`docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-external-floor-authority.md`、22项ETFA矩阵`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-external-floor-authority-v1.csv`、KNOW-000070、ASSET-000134和REL-000242；更新CH17 README、资源README/ASSET-INDEX和ENTITY-REGISTRY。ETFA-001～ETFA-022已逐项映射自动化测试并通过最终Knowledge Quality CI；状态LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **关键协议设计点：** Root服务head可能领先External Floor Authority多个record；floor catch-up必须依据签名record evidence逐条推进，不得把最新head一次性写入floor。仅GetRequest不足以让恢复者找到其他写入者的中间request ID，因此Round131已新增按external_sequence读取并由Root服务签名的GetRecord接口、record evidence verifier与mTLS GET_RECORD scope；目标record与当前service head分离，逐条CAS验证前驱record/checkpoint digest，ETFA-022通过。
- **当前状态：** Round130与Round131-TAI-26均DONE；Round131为LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## Round131-TAI-26 — External Floor Authority实施与本地合成验收完成

- **实现分支：** 全程只在`main`；没有创建新分支。
- **实现模块：** `scripts/spare_parts_provider_grant_floor_witness_external_floor_authority.py`。实现Authority Protocol、独立Authority trust pin、显式Root service trust pin、Ed25519 nonce-bound receipt、文件型SQLite/WAL/FULL synchronous、BEGIN IMMEDIATE四字段CAS、request/record/receipt持久化和启动/读取完整链重验。
- **客户端协调：** `RootOfRootsExternalFloorCoordinator`双重验证Root来源receipt和Authority commit receipt；Authority mutation响应未知时用相同request ID/digest执行GetRequest，不自动重试；catch-up通过Root GetRecord按sequence读取，逐条验证并推进floor+1，不需要知道其他写入者request ID，不把当前head直接复制为floor。
- **Root service扩展：** `scripts/spare_parts_provider_grant_floor_witness_root_of_roots_service.py`新增GetRecord签名证据及独立record verifier；SQLite service适配器提供持久化GetRecord；`scripts/spare_parts_provider_grant_floor_witness_root_of_roots_mtls_http.py`提供GET /records/{external_sequence}与独立GET_RECORD mTLS权限。
- **专项测试：** `tests/test_spare_parts_provider_grant_floor_witness_external_floor_authority.py` 27项专项用例（含ETFA-005 namespace/generation跨域复用拒绝）；另有Root GetRecord签名校验与mTLS路由/transport scope用例。覆盖bootstrap、签名和trust pin、四字段CAS、幂等、restart、unknown outcome、写锁超时、双实例并发、篡改、Root rollback、Authority/common snapshot rollback盲区及多record catch-up。
- **最终CI：** [Knowledge Quality Run 46675469645](https://github.com/rexyll/cnc-knowledge/actions/runs/46675469645)，head `b36c7e2d3a8a66391abb2f110a4af27c5aede9de`；两个必需Job均completed/success；全库1559 tests / 41 skipped；CH12数值资源Job success；知识结构/数据质量0 errors / 5 warnings；strict knowledge lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **验收矩阵：** ASSET-000134 / ETFA-001～ETFA-022全部具有自动化测试映射，结果LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **中间失败透明记录：** 早期CI曾暴露GetRecord证据错误映射、GET_REQUEST期间service head ahead校验和Root record verifier边界问题；修正后最终Run 46675469645通过。中间失败/取消运行不计入成功证据。
- **生产限制：** 本地两个SQLite数据库/软件密钥不构成独立管理、存储或备份故障域；Authority与唯一trust pin共同回滚仍需更高层out-of-band可信根。未实现远端共识、WORM、TPM/HSM/KMS、生产PKI或真正独立管理员/备份域；未接入Production Unified schema-v2，无生产机床业务写操作。
- **完成状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


- **最终复核补充：** 增加ETFA-005直接测试，证明Root来源receipt不可跨namespace或namespace generation复用，拒绝后floor不发生变化。最终Knowledge Quality Run 46675469645 / head `b36c7e2d3a8a66391abb2f110a4af27c5aede9de`：两项必需Job均success；全库1559 tests / 41 skipped；CH12数值资源Job成功；CH17离线30/30、failed=0、external_connections=NO、writes=NO；结构质量0 errors/5 warnings；strict lint 0 errors。ETFA-001～ETFA-022逐项测试映射均PASS。


## Round132-TAI-27 — Offline Trust Root / Dual-Service TrustPinBundle（计划启动）

- **登记时间：** 2026-12-01T23:42:00+08:00（Asia/Shanghai）。
- **基线与分支：** Round131已在main最终验证通过；继续只操作`main`，未创建分支。
- **缺口：** Round131已消费两套out-of-band trust pin，但缺少pin签发、双服务一致分发、轮换、撤销、恢复及pin自身防回滚的统一协议。若客户端从业务服务或SQLite数据库自动学习公钥，可能被伪造服务响应替换pin。
- **计划：** 新增Offline Trust Root（OTR）预置root set与阈值签名TrustPinBundle；原子绑定Root-of-Roots与External Floor Authority两个service pin。定义bootstrap、normal key rotation、emergency revocation、OTR root-set old/new双阈值迁移、trusted UTC有效窗和SQLite local-only append-only registry。
- **验收资源：** 新增专题`docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-external-trust-pin-bundle.md`、ETTB-001～ETTB-022矩阵`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-external-trust-pin-bundle-v1.csv`、KNOW-000071、ASSET-000135与REL-000243；更新CH17 README、资源README/ASSET-INDEX及ENTITY-REGISTRY。
- **安全边界：** OTR成员私钥不得入库或进入仓库；客户端必须经独立out-of-band介质预置OTR root set。OTR quorum与唯一bootstrap pin共同失陷时，需要更高层人工/独立介质恢复根。两个本地服务或SQLite文件不构成独立故障域。
- **TaskPlan提交：** `4f3d6c672f1cb88b4b98137392e545b5a4fe8851`；见CH17 TaskPlan 6.18。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；实现、42项专项测试与22项ETTB场景逐项映射均已完成。


## Round132-TAI-27 — Offline Trust Root / Dual-Service TrustPinBundle实施与本地合成验收完成

- **登记时间：** 2026-12-01T23:58:00+08:00（Asia/Shanghai）。
- **分支与基线：** 全程只操作\`main\`，未创建分支；基于Round131最终通过的main继续。
- **实现模块：** \`scripts/spare_parts_provider_grant_floor_witness_external_trust_pin_bundle.py\`。实现OTR公开TrustRootPinSet、严格多数Ed25519签名验证、RFC8785 canonical TrustPinBundle digest、Root-of-Roots与External Floor Authority双service pin绑定、RootSetTransition旧/新阈值双签、可信UTC有效期校验和SQLite local-only事件registry。
- **轮换/撤销：** NORMAL_ROTATION要求service trust revision单调增加；EMERGENCY_REVOCATION可不要求旧service key交叉签名，但必须由当前OTR quorum阈值批准；被撤销/退役的service identity/key/epoch不能重新激活。RootSetTransition必须递增revision、sequence和前驱digest，并禁止降低OTR threshold。
- **Registry强化：** SQLite采用WAL/FULL synchronous/foreign keys/busy timeout/BEGIN IMMEDIATE；bundle和root transition统一串入append-only digest事件链，exact replay返回REPLAYED且不增加event；bootstrap root/scope配置行设置不可变触发器，配置缺失但存在事件历史时fail-closed。每次读取/重启重验事件、签名和前驱链。
- **OTR密钥边界：** 实现只接受OTR公钥pin，不接收或存储OTR私钥。测试fixture私钥仅在测试进程中生成；registry只存公开root pin、bundle/transition签名和摘要。
- **专项测试：** \`tests/test_spare_parts_provider_grant_floor_witness_external_trust_pin_bundle.py\`共42项专项测试；ETTB-001～ETTB-022共22项场景全部映射至具体测试方法。覆盖OTR bootstrap threshold、重复/未知签名者、签名和canonical body篡改、双service role/scope、normal/emergency rotation、revocation anti-reactivation、trusted UTC、双阈值root rotation、threshold downgrade、old root quorum compromise boundary、SQLite重启/篡改/并发/重放及common snapshot rollback盲区。
- **最终CI：** [Knowledge Quality Run 46682301487](https://github.com/rexyll/cnc-knowledge/actions/runs/46682301487)，head \`24348192afdfa1d4f0b959996b798030105efdc8\`；两个必需Job均completed/success；全库1601 tests / 41 skipped；CH12数值资源Job success；知识结构/数据质量0 errors / 5 warnings；strict knowledge lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **资源与实体：** 新增专题\`docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-external-trust-pin-bundle.md\`、矩阵\`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-external-trust-pin-bundle-v1.csv\`、KNOW-000071、ASSET-000135与REL-000243；更新CH17 README、资源README/ASSET-INDEX、ENTITY-REGISTRY和CH17 TaskPlan 6.18。
- **中间失败透明记录：** 最初Round132测试CI有两项fixture问题：bootstrap root mismatch断言包在错误调用位置；并发测试误用同一bundle，实际验证了idempotent replay而不是不同候选的CAS竞争。修正后改为初始化时捕获bootstrap mismatch，并让两个不同合法候选同时竞争同一head。后续新增threshold downgrade、OTR compromise、exact replay和bootstrap config missing边界测试，最终Run 46682301487通过。失败/取消运行不计为验收通过。
- **生产差距：** OTR成员私钥离线分持、实际多管理员/设备/硬件故障域、独立可信UTC源、WORM、TPM/HSM/KMS、生产PKI、远端OTR quorum和恢复介质未部署。SQLite registry与唯一bootstrap root set共同回滚仍需更高层独立恢复根；未接入Production Unified schema-v2，无机床业务写操作。
- **完成状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

- **最终安全补强：** BOOTSTRAP verifier强制sequence=1与zero previous digest；Root-of-Roots与External Floor Authority service ID及Ed25519 public-key fingerprint必须互异；新增get_active_service_pins(trusted_now_utc)，过期/未生效bundle无法作为runtime active pins返回，历史状态仍可审计。
- **42项专项测试：** 新增bootstrap零前驱、双服务ID/密钥分离、运行时过期pin拒绝3项测试；修正测试fixture重复keyword后，最终全库CI通过。
- **最终CI：** [Knowledge Quality Run 46682301487](https://github.com/rexyll/cnc-knowledge/actions/runs/46682301487)，head 24348192afdfa1d4f0b959996b798030105efdc8；两个必需Job均completed/success；全库1601 tests / 41 skipped；CH12数值资源Job成功；知识结构/数据质量0 errors / 5 warnings；strict lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
