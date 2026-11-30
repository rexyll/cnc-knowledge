# Task History — 2026-11-30

## Round111-TAI-03：Provider候选筛选与C1/C2技术PoC协议

- **分支与基线：** 仅在 `main` 工作；开始时HEAD为 `4f0e18ec4aa624d5b5cc132b055026ba4e3706ca`。仓库分支列表仅包含 `main`，本轮没有创建新分支。
- **目标：** 将ADR-111-004的provider-neutral尽调和生产准入要求拆成候选筛选阶段、可验证的C1/C2接口合同、真实故障注入场景及PoC证据规范。
- **新增正文：** `docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-provider-poc-and-candidate-screening-protocol.md`，定义S0～S5筛选阶段、不可补偿的硬门禁、operation ID/namespace/epoch/request digest绑定、C1原生幂等、C2稳定ID查询、Provider状态机、NOT_ACCEPTED权威证明、隔离测试控制、证据包、PASS/FAIL/BLOCKED判定与退出评估。
- **新增资源：** `resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-provider-poc-matrix-v1.csv`，登记ASSET-000106，共42项POC场景。涵盖相同请求幂等、并发、同ID异请求冲突、服务端接受后响应丢失、同/跨节点查询、最终一致性与404陷阱、超时/认证失败、节点/区域故障、provider epoch fencing、split-brain、账本灾备回滚、原始DER逐字节回取、serial/nonce/imprint/Accuracy、PKI/撤销、安全隔离、审计、限流、DR和退出。
- **设计原则：** strict automated profile只考虑经真实故障注入验证的C1/C2；C1同ID同请求必须返回同一operation/Token，C2必须支持客户端预选ID且首次响应丢失后可查询；NOT_ACCEPTED必须由同namespace/epoch权威强一致查询证明。普通404、缓存未命中、超时、认证失败、跨epoch NotFound不是NOT_ACCEPTED。结果未知时禁止换ID、跨Provider重试或推断未接受。
- **同步更新：** CH17任务计划、正文README、资源README、ASSET-INDEX、根TaskPlan已登记TAI-03和ASSET-000106。
- **状态：** 协议与矩阵只是PROPOSED草案；POC-001～042全部 `PROPOSED_NOT_APPROVED / NOT_RUN`。尚无候选供应商、问卷答复或真实测试；未联系厂商、未调用真实TSA、未签发Token、未创建任何密钥/证书、未采购、未部署、未接生产Root/Anchor。
- **前置缺口：** 业务用途/法域/法律效力、数据驻留、吞吐/延迟/可用性、RPO/RTO、证据保留期和预算仍需Business/Legal/Security/Operations批准。S0未批准前不发正式RFP、不作qualified服务目标判断。
- **验收限制：** 后续仓库CI只验证文档/索引/CSV结构和现有自动化测试，不证明任何供应商C1/C2声明、可信UTC、PKI、远端幂等或生产恢复。R111-11继续BLOCKING；ADR-111-002/003/004仍PROPOSED / NOT APPROVED。


## Round111-TAI-03 Adapter实施切片：Provider Adapter契约模块与离线测试

- **基线：** 开始前main HEAD为 `7c46895b40b735e05ee99c3e65c8f32f4f3312c6`；只在main操作，不创建分支。
- **新增模块：** `scripts/spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_contract.py`。定义ProviderOperationKey（service/namespace/tenant/epoch/operation ID/request digest/profile revision）、ProviderSubmission原始请求字节SHA-256校验、ProviderAdapter Protocol、ProviderLookupResult、NotAccepted proof、Lookup状态评估和RecoveryAction。
- **Fail-closed行为：** 未知状态/HTTP 404/NOT_FOUND/CACHE_MISS→UNKNOWN；服务、namespace/tenant、epoch mismatch→拒绝响应；C2 NotAccepted必须绑定相同完整operation key、LINEARIZABLE、存在ledger revision/payload/signature且通过外部提供的proof verifier；C1仅允许同ID同字节的幂等重放；C2未经权威NotAccepted不得重提；C3在未知窗口始终不自动重发。
- **测试：** 新增 `tests/test_spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_contract.py`，覆盖键和digest校验、Protocol结构、C1 exact replay/conflict、404归一、跨service/tenant/epoch拒绝、C2 proof验证/弱一致/错误签名/错误digest/无verifier、ISSUED Token byte要求、C1/C2/C3恢复决策及strict capability门禁。新增ASSET-000107 / ADP-001～ADP-022共22项测试场景。
- **资源/文档：** 新增Provider Adapter契约说明和CSV矩阵；同步CH17 TaskPlan、正文README、资源README、ASSET-INDEX与根TaskPlan。
- **限制：** 本地fixture为进程内字典，不是持久账本；无网络、无供应商SDK、无DER/CMS/X.509验证、无真实签名或UTC；新Protocol尚未注入TimeAuthorityReferenceService。矩阵已由Run 46345651389中的22项本地contract test通过并标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不等同真实Provider C1/C2证明。


### Adapter契约首轮CI失败记录（2026-11-30）

- **Run：** [Knowledge Quality run 46345491028](https://github.com/rexyll/cnc-knowledge/actions/runs/46345491028)，对应提交 `123a2b07fb408ad6e6317c4da230e8b6e3aeee71`，最终FAIL。
- **结果：** 全库1030项测试运行、40项环境skip；新Adapter专项测试中15项ERROR。根因一是身份/Digest正则的结束锚点在生成时多转义一层，合法值被拒绝；根因二是参数校验异常类型继承ProviderAdapterError（RuntimeError），而3项测试错误期待ValueError。CH12数值资源Job成功；知识质量Job因上述单元测试失败。
- **修复：** 将正则结束锚点改为单层转义；将三项参数校验断言改为ProviderAdapterError。保留原失败Run，不将其覆盖为成功；修复提交触发新main-head CI。


## Round111-TAI-03 Adapter契约修复与最终CI验收（2026-11-30）

- **修复提交：** `2806040d5fcf61acc6726bb94694148ccdc294ac`，仅推进main。
- **最终CI：** [Knowledge Quality run 46345651389](https://github.com/rexyll/cnc-knowledge/actions/runs/46345651389) completed/success；Run head_sha与main HEAD精确一致；Knowledge structure and data quality与CH12 numerical resource tests两个必需Job均success。
- **测试结果：** 全库Ran 1030 tests / OK (skipped=40)；新增Provider Adapter专项22项全部PASS；CH12数值资源143项通过；严格知识库lint RESULT PASS (0 errors)，210 Markdown files、690 internal links；CH17离线模拟30项/0失败，business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **矩阵更新：** ASSET-000107扩展至ADP-001～ADP-022共22项，并全部标记`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。这些测试只验证本地类型/封套/状态映射和恢复动作，不是外部服务或生产验收。
- **失败透明记录：** 首轮Run 46345491028保留为FAIL（1030 tests / 40 skipped / 15 errors）。根因是Python正则结束锚点双重转义导致合法身份字段无法构造，以及3项参数校验测试错误期待ValueError。修复代码后第二轮Run 46345651389完整通过。
- **持续限制：** 新ProviderAdapter Protocol尚未注入TimeAuthorityReferenceService；fixture仍是进程内fake，无真实网络/供应商SDK/远端操作账本/DER-CMS/X.509/签名/UTC。未联系供应商、未执行真实PoC或采购。R111-11继续BLOCKING；ADR-111-002/003/004仍PROPOSED / NOT APPROVED。


## Round111-TAI-03 Adapter → ReferenceService Protocol注入最终验收（2026-11-30）

- **实现提交：** `d1d5c8b8611d0d3ff590f0fbede28b8fcade925d`；针对本地请求字节/tenant key篡改再加测试提交`e1316df7c5b0eab8d56c7a568d024a9e6af55935`，仅在main工作。
- **实现：** 新增`SyntheticSQLiteProviderAdapter`本地桥接模块；ReferenceService的advance/_send/recover均通过ProviderAdapter Protocol的operation_key_for/submit/lookup/verify_not_accepted执行。旧SyntheticTimeStampProvider入参在服务边界自动包装；journal schema保持不变。
- **身份和恢复约束：** ProviderOperationKey增加client_request_id，绑定service/namespace/tenant/epoch/operation ID/request digest/profile；Local Adapter将请求字节与journal原字节逐字节比较。C1 UNKNOWN仅相同key/原始bytes重放；C2无完整proof保持SUBMISSION_UNKNOWN；C3未知结果不lookup/不自动重发。
- **证明限制：** Local NotAccepted proof以`LOCAL-SYNTHETIC-PROOF-NOT-CRYPTOGRAPHIC`固定marker表示，验证逻辑仅适用于本地fixture，不能视作签名或远端强一致证据。
- **测试：** 新增4项ReferenceService集成和fencing测试；现有C1/C2/C3恢复、并发、崩溃、归档测试均经Adapter桥接运行。ASSET-000107从22项扩展到ADP-001～ADP-027共27项。
- **CI：** [Knowledge Quality Run 46346792653](https://github.com/rexyll/cnc-knowledge/actions/runs/46346792653)completed/success，两个必需Job均成功；全库1034 tests/40 skipped，CH12 143项，严格知识库lint 0 errors，210 Markdown/690 internal links，CH17离线模拟30项/0失败，无外部连接/业务写入。
- **状态边界：** 仅完成本地Protocol桥接与合成恢复路径；未实现真实Provider网络适配器、RFC 3161 DER/CMS或签名/UTC/PKI验证，未执行供应商POC。R111-11继续BLOCKING；ADR-111-002/003/004仍PROPOSED / NOT APPROVED。


## Round111-TAI-03 Adapter实施切片三 — Token Evidence Verifier抽象与local-only隔离

- **开始基线：** main HEAD为`a07d6d14e596b028608467c94783258140226dff`（已含本切片任务节点）；只在main操作，不创建分支。
- **审查发现：** 虽然TimeAuthorityReferenceService已通过ProviderAdapter Protocol执行提交/查询/恢复，但`_persist_token()`仍直接调用`_verify_synthetic_token()`，协调器因此绑定本地合成JSON Token格式。
- **实现：** 新增`TimeEvidenceVerifier` Protocol和`SyntheticTimeEvidenceVerifier`；服务构造时支持Verifier注入。Verifier必须明确声明布尔值`local_only`；ProviderAdapter Protocol也要求显式声明该属性。local-only verifier拒绝非本地Adapter，并在advance/recover改变请求状态或触达Provider前执行门禁。
- **失败处理：** Token验证前不写归档；Verifier异常被收敛为完整性错误并将请求置为`QUARANTINED`；验证成功后仍以原始Token bytes进行内容寻址存储和精确read-back。
- **测试：** 新增ADP-028～ADP-031四项专项测试，覆盖注入Verifier、Token原始字节一致、非本地Adapter在首次提交与恢复路径均被提前拒绝，以及Verifier异常不归档/不进入TOKEN_DURABLE。
- **文档/资源：** 更新CH17 Adapter契约说明、ADP-001～ADP-031矩阵、ASSET-000107索引、CH17正文/资源README和根/章节任务计划。
- **当前状态：** 实施已提交，Knowledge Quality两个必需Job待执行；新增矩阵行暂记`PENDING_CI / NOT_PRODUCTION_VALIDATION`，不提前宣称通过。无真实Provider、RFC 3161密码学/证书/UTC验证、供应商POC或生产接入；R111-11继续BLOCKING。


### 切片三首轮CI失败与修复（2026-11-30）

- **失败运行：** [Knowledge Quality Run 46347963094](https://github.com/rexyll/cnc-knowledge/actions/runs/46347963094)，对应提交`f0132569f2fee0a1fac79e398af5e72e18957cdc`。单元测试运行1038项（40 skipped），仅1项失败；CH12 numerical resource tests未报告失败。
- **根因：** 将`ProviderAdapter`协议扩展为必须声明`local_only`后，旧的`InMemoryC1Adapter`结构测试夹具未声明该字段，`test_protocol_is_structural_and_test_adapter_conforms`因结构不完整而失败。这是测试夹具迁移遗漏，不是隐藏/忽略的验证失败。
- **修复：** 测试Adapter显式标记`local_only=True`并增加断言；同时将`TimeEvidenceVerifier.verify()`收紧为必须返回布尔单例`True`，False/None/异常统一fail-closed；新增ADP-032覆盖False返回隔离和不归档。
- **状态：** 修复已提交，等待新main-head CI；保留Run 46347963094失败记录，不将其覆盖为成功。


### 切片三读取端Verifier一致性补强（2026-11-30）

- **追加审查：** 在注入Verifier已用于`_persist_token()`后，继续发现`get_time_evidence()`归档读取路径仍直接调用`_verify_synthetic_token()`。
- **修复：** 读取端现在也通过同一注入Verifier对归档原始字节复验；只有显式返回True才向调用方返回证据，异常或False/None均fail-closed。更新注入Verifier测试，要求归档前和读取时两次接收完全相同Token bytes。
- **状态：** 已提交，等待main-head Knowledge Quality CI。此处不修改既有journal schema，也不重新序列化Token bytes。


## Round111-TAI-03 Adapter实施切片三最终验收（2026-11-30T11:38:51+08:00）

- **最终实现提交：** `b999c64f06ebe79fea94152d43d81a3dd3c2c4fb`；仅推进main。
- **最终CI：** [Knowledge Quality Run 46348282179](https://github.com/rexyll/cnc-knowledge/actions/runs/46348282179)对应head SHA与最终提交一致，两个必需Job completed/success：Knowledge structure and data quality、CH12 numerical resource tests。
- **测试结果：** 全库1039 tests / OK (skipped=40)；CH12数值资源143 tests通过；strict knowledge lint 0 errors / 5既有warnings；CH17离线合成检查30项、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **交付：** `TimeEvidenceVerifier` Protocol、local-only `SyntheticTimeEvidenceVerifier`、ProviderAdapter.local_only显式声明、Verifier显式True门槛、advance/recover前置隔离、原始Token bytes归档前验证与读取时复验、失败QUARANTINED且不归档；ASSET-000107扩展ADP-001～ADP-032，32项均为`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。
- **失败透明：** 首轮Run 46347963094因既有InMemoryC1Adapter测试夹具缺少local_only字段而失败（1038 tests/40 skipped，1 failure）；保留该失败。修复后Run 46348165930和最终代码Run 46348282179通过。后者包含读取端注入Verifier复验改动。
- **状态边界：** 切片三标记DONE仅表示本地接口、隔离与合成测试完成。未实现真实RFC 3161 DER/ASN.1/CMS、签名/证书/撤销/可信UTC/Accuracy验证；无真实Provider、供应商POC、分布式账本或生产部署。ADR-111-002/003/004仍PROPOSED / NOT APPROVED，R111-11继续BLOCKING；Round111-TAI-03整体仍IN_PROGRESS。

## Round111-TAI-04 — RFC 3161离线Token验证器任务规划

- **基线：** main HEAD为`ea9daec4d6a295879b41430555ce5ad98aed0655`；仅在main工作，不创建分支。
- **目标：** 为已注入的TimeEvidenceVerifier协议建立真实RFC 3161 DER/CMS解析与OpenSSL签名/证书链离线验证原型。
- **方案：** 固定asn1crypto解析请求、CMS SignedData、TSTInfo与ESSCertID(v2)；通过OpenSSL `ts -verify`命令验证原始Token DER与原始request DER、显式固定CA bundle和untrusted链；匹配messageImprint、nonce、policy、serial、genTime及Accuracy。
- **安全边界：** 本地临时CA/TSA密钥仅在测试临时目录创建，不进入Git；验证器保持local_only=True。无外部TSA连接、无生产证书、无C1/C2或可信UTC结论；CRL/OCSP长期撤销、UTC traceability/holdover、Root/Anchor生产集成另行规划。
- **交付与验收：** RFC3161 verifier模块、依赖、OpenSSL离线fixture和正负向测试、ASSET-000108矩阵、CH17正文/索引/README/历史同步；最终由Knowledge Quality两个必需Job验收。
- **状态：** PLANNED；R111-11继续BLOCKING，ADR-111-002/003/004仍PROPOSED / NOT APPROVED。

## Round111-TAI-04 — RFC 3161 DER/CMS离线Token验证器最终验收（2026-11-30）

- **规划提交：** `b143b5c9f97a62d3a882581856ef69e20089da16`；先登记任务节点和离线边界。
- **实现提交：** `62627ef97dcb4687b0a96286fb0a8a3c3425cdc7`，新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_rfc3161_verifier.py`、15项专项测试的初始版本及`asn1crypto==1.5.1`依赖。追加负向用例与修复提交：`a1ab5643a4af408c9f79c18ca2c0f787571be272`、`1f6874c7b49c45fab93fc42e9a2b433d507fe879`、`e8cb36f8fbb892ba5a8e5346e1a35563dc722908`。
- **实现：** asn1crypto严格解析原始TimeStampReq DER、CMS ContentInfo/SignedData、TSTInfo、SignerInfo与ESSCertID/ESSCertIDv2；校验SHA-256 imprint、nonce、policy、serial、genTime和Accuracy。OpenSSL`ts -verify`按原始request/token、显式CA bundle、可选untrusted链及Token genTime执行签名/证书路径检查。原始DER只写入临时文件供验证，不重新编码、不替换Token。
- **隔离边界：** `OpenSSLTimeStampTokenVerifier.local_only=True`；不允许用于非本地Provider Adapter。临时CA/TSA密钥仅由测试在临时目录创建；无外部TSA连接、无真实Provider、无生产证书/密钥。Accuracy缺失时必须传入有限正数的policy bound；本原型仅接收该数值，不负责企业policy批准或revision管理。
- **测试：** TST-001～TST-015共15项，覆盖有效真实DER/CMS测试Token、Accuracy fallback、错误CA、签名篡改、错误imprint/nonce/policy、SHA-1请求、错误eContentType、多SignerInfo、缺少ESS标识、Accuracy越界、尾随DER、OpenSSL不可用及Token原始字节不变。
- **CI最终验收：** [Knowledge Quality Run 46350378435](https://github.com/rexyll/cnc-knowledge/actions/runs/46350378435)对应最终实现提交`e8cb36f8fbb892ba5a8e5346e1a35563dc722908`，两个必需Job均success。全库1054 tests / OK (skipped=40)；新增RFC 3161 15项全部PASS；CH12 143 tests通过；strict knowledge lint 0 errors / 5 warnings；CH17离线模拟30项、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **失败透明记录：** 首轮扩大负向测试时Run 46350179109因asn1crypto动态TSTInfo OctetString字段错误使用字节赋值而ERROR；改为通过ParsableOctetString的ASN.1对象赋值后，Run 46350291384仍因旧解析对象缓存而未真正改变Accuracy，测试未触发拒绝分支；最终将重新编码后的TSTInfo ASN.1对象直接赋回encapsulated content，Run 46350378435通过。两次失败均保留，不覆盖。
- **状态边界：** 子任务DONE只代表本地真实DER/CMS结构与OpenSSL签名/显式信任根验证原型。未验证CRL/OCSP/历史撤销、可信UTC溯源/holdover、全局serial唯一、真实Provider C1/C2、HSM、分布式证据归档或生产Root/Anchor。R111-11继续BLOCKING；ADR-111-002/003/004仍PROPOSED / NOT APPROVED。


## Round111-TAI-05 — TSA证书撤销证据与历史信任策略任务规划（2026-11-30T12:37:00+08:00）

- **基线：** 仅在main分支继续；开始HEAD为`51ef7135877daff997dc33399552a112a5ff5de7`，仓库当时仅有main分支。
- **前置审查：** 审核TAI-04的DER/CMS解析、OpenSSL签名和显式CA路径边界；确认其明确未实现CRL/OCSP与历史撤销证据。
- **标准依据：** RFC 5280（SRC-000429）定义CRL字段、issuer、thisUpdate/nextUpdate、revocationDate和CRL处理；RFC 6960（SRC-000430）区分OCSP thisUpdate、nextUpdate、producedAt、revocationTime及Responder授权。实现时需复核适用更新、勘误和密码库当前API。
- **方案决策：** 时间判断使用Token的genTime±Accuracy区间；首轮仅接受完整direct CRL、带request nonce且CertID精确匹配的OCSP响应；delta/indirect/部分scope CRL、Unknown、过期/缺失历史快照、冲突证据及未授权Responder均fail-closed。
- **历史治理：** 新增不可变TrustPolicySnapshot规划，按签发时间和证据时间选择信任根/算法/撤销policy版本；正常过期/轮换与key compromise回溯分开处理，invalidityDate/compromise effective time可触发历史重评。
- **交付：** 新增TAI-05方案文档、KNOW-000063、SRC-000429/430、ASSET-000109（30项故障矩阵），同步CH17与Root TaskPlan、README、资源索引和实体登记。
- **状态：** 本组提交只完成计划与资源登记；没有撤销验证器代码或测试执行，REV-001～REV-030全部PROPOSED_NOT_APPROVED / NOT_RUN。无外部网络、无真实TSA/PKI。R111-11仍BLOCKING；ADR-111-002/003/004仍PROPOSED / NOT APPROVED。


## Round111-TAI-05实施切片一 — Direct Complete CRL与历史TrustPolicySnapshot（2026-11-30T12:37:00+08:00）

- **实现提交：** `4bbb8a97cd5f934c0a9d7e4a67ae5873bf445a30`新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_revocation.py`及33项专项测试`tests/test_spare_parts_provider_grant_floor_witness_time_authority_revocation.py`。模块使用固定cryptography 50.0.2依赖中的x509 API；只处理本地DER，不发网络请求。
- **实现范围：** 形成闭区间`genTime ± Accuracy`；冻结TrustPolicySnapshot保存policy ID/revision、生效区间、直接固定CA DER/指纹、允许摘要算法及CRL大小上限；只接受TSA leaf与完整CRL均由一个直接固定CA签发的窄profile。检查TSA证书签名、critical且独占timeStamping EKU、KeyUsage、AKI/SKI、证书有效期；检查CRL DER/issuer/签名/AKI/CRL Number/cRLSign/thisUpdate/nextUpdate，拒绝delta/indirect/partial scope和未知critical扩展；按serial、reason、revocationDate和invalidityDate输出GOOD/REVOKED/INDETERMINATE局部状态。
- **测试结果：** CRL专项33/33通过；REV-001～REV-017映射的17个矩阵场景通过。CI最终在修复提交`9ed4cc18d95c1da8617a6c74911ee8ce5f38aecc`验收：[Knowledge Quality Run 46360481223](https://github.com/rexyll/cnc-knowledge/actions/runs/46360481223)，head SHA一致，两个必需Job completed/success；全库1088 tests / OK (skipped=40)，CH12数值资源143项通过，strict knowledge lint 0 errors（22章、212 Markdown、697 links、262 entities、240 relationships、427 sources、833 chapter source citations），CH17离线模拟30项/0失败/无外部连接/无业务写入。
- **失败透明记录：** 首轮实现提交`4bbb8a97cd5f934c0a9d7e4a67ae5873bf445a30`的Run 46360217310全库1087 tests / 40 skipped，仅既有`test_two_concurrent_c2_workers_converge_through_stable_lookup`失败；CRL专项33项在该次Run中均通过。根因是旧SQLite journal `get_request()`分多次SELECT读取request row与audit chain，在另一个连接提交状态变更时可能混合两个数据库快照，报`request state differs from audit-chain head`。修复提交`9ed4cc18d95c1da8617a6c74911ee8ce5f38aecc`将读取和完整性校验放入同一只读事务，并增加snapshot回归断言；最终Run 46360481223通过。初次失败被保留，不覆盖。
- **矩阵与边界：** REV-001～REV-017标记`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`；REV-018～REV-030保持`PROPOSED_NOT_APPROVED / NOT_RUN`。当前为直接信任CA窄profile，不是多级X.509路径构建器；无OCSP、根密钥失陷事件评估、证据bundle原始Token/request归档、冲突裁决或Provider Adapter接入。CRL GOOD只是指定issuer/scope/时间窗口下的局部结论，不证明真实TSA、可信UTC、生产PKI或qualified timestamp合规。TAI-05整体继续IN_PROGRESS。


## Round111-TAI-05实施切片二 — Strict Offline OCSP验证（2026-11-30）

- **实现提交：** `e3cdd0a157fc765d0209c3798ffc5d70c3740f71`新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_ocsp_verifier.py`及OCSP专项测试；随后修复测试夹具/扩展验证的提交包括`2a2af38d8efc8fe6e5b446c5c27f9e514451b6c7`、`e7a3d2e48bcbd007a532fb3d201d8c1823293d7e`；进一步增加issuer digitalSignature与delegated OCSPNoCheck门禁的最终提交为`2701fef58d5d1b355acacbde21d1e36abe00a741`。
- **实现范围：** 原始OCSP request/response DER大小有界且canonical；单SHA-256 CertID/单Request/单SingleResponse；request/response nonce必需，32..128 octets精确回显；只接受SUCCESSFUL并验证签名；thisUpdate/nextUpdate覆盖Token genTime±Accuracy，producedAt位于状态窗口且被历史TrustPolicySnapshot覆盖；支持ResponderID byName/byKeyHash、issuer直接签名或一个直接委派Responder。RSA PKCS#1 v1.5/ECDSA限定SHA-256/384/512。
- **Responder安全：** issuer直接签名必须有digitalSignature KeyUsage。delegated responder需由同issuer直接签发、在producedAt有效、OCSPSigning EKU、digitalSignature、AKI/SKI匹配、响应中嵌入一次，并含CA签发的非关键OCSPNoCheck。当前接口没有独立Responder CRL/OCSP输入；NoCheck是CA不再单独检查Responder撤销的声明，不等同于系统核验其未撤销。
- **标准记录：** 新增SRC-000431记录RFC 9654。requester nonce 32字节下限/128字节上限来自更新规范；项目还要求精确回显作为严格本地profile。RFC允许部分长度大于32字节的响应不回显，因此此配置有意牺牲部分互操作性以保持本地请求/响应关联确定性。
- **测试/矩阵：** OCSP专项28/28通过；CRL专项33/33通过，合计61项专项单测。REV-019～REV-027九类场景通过；与REV-001～REV-017合计26/30类矩阵场景为`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。REV-018、REV-028～REV-030仍`PROPOSED_NOT_APPROVED / NOT_RUN`。
- **最终CI：** [Knowledge Quality Run 46361927789](https://github.com/rexyll/cnc-knowledge/actions/runs/46361927789)，head SHA为最终提交`2701fef58d5d1b355acacbde21d1e36abe00a741`，两个必需Job completed/success；全库1116 tests / OK (skipped=40)，CH12 143项数值资源通过，strict lint 0 errors，CH17离线模拟30/0失败、无外部连接、无业务写入。
- **失败透明记录：** Run 46361262539有5项fixture/扩展错误路径失败；Run 46361457730有2项类级Responder fixture污染导致的负向测试失败。修复包含nextUpdate缺失哨兵、显式Responder cert/key入参、扩展错误分类和producedAt检查；Run 46361588985通过第一轮修复；增加签名用途/NoCheck门禁后，最终Run 46361927789通过。历史失败均保留，不覆盖。
- **未完成项：** REV-018 Root key compromise可信事件/追溯重评；REV-028 CRL/OCSP相互矛盾时QUARANTINE裁决；REV-029原始Token/request/CRL/OCSP字节的完整bundle归档/read-back；REV-030历史TrustPolicySnapshot变更/丢失检测。多级证书链、Responder独立撤销证据、真实TSA/PKI和Provider接入也未完成。TAI-05继续IN_PROGRESS，R111-11 BLOCKING。

## Round111-TAI-05实施切片三 — 原始证据Bundle与read-back完整性（2026-11-30）

- **实现：** 新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle.py`，提供不可变内存Artifact、策略快照规范化字节、SHA-256清单、确定性Bundle摘要和调用方read-back逐字节校验；不执行文件/对象存储或网络I/O。
- **测试：** 新增`tests/test_spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle.py`共21项，覆盖CRL-only、OCSP-only、双证据、摘要/策略快照篡改、read-back缺失/额外/改写、大小和不可变字节门禁；本地隔离测试21/21通过，仓库CI待确认。
- **资源：** 新增ASSET-000110 manifest CSV模板；更新KNOW-000063至article_version 0.4并登记配套专题文档。
- **状态边界：** REV-029正式矩阵状态待Knowledge Quality CI后更新。无持久化/WORM/独立签名或Anchor；REV-018 Root compromise、REV-028 CRL/OCSP冲突、REV-030历史策略防回滚尚未实现。TAI-05继续IN_PROGRESS，R111-11仍BLOCKING。

## Round111-TAI-05实施切片三 — Evidence Bundle本地合成验收（2026-11-30）

- **代码提交：** `46863bc5a084870bc2e84fa1996fd3734e32ca5f`，新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle.py`、`tests/test_spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle.py`、专题文档及ASSET-000110 manifest模板。
- **测试：** Evidence Bundle专项21/21通过；覆盖CRL-only、OCSP-only、CRL+OCSP、确定性Manifest、policy snapshot绑定、read-back集合精确匹配/字节比较，以及大小、空字节、可变字节和篡改拒绝。
- **最终CI：** [Knowledge Quality Run 46364537301](https://github.com/rexyll/cnc-knowledge/actions/runs/46364537301)对应上述代码提交，两个必需Job均completed/success；全库1137 tests / OK (skipped=40)，CH12数值资源143 tests通过，strict knowledge lint 0 errors（22 chapters、213 Markdown、701 internal links、262 entities、240 relationships、428 sources、837 chapter source citations）。
- **CH17隔离边界：** 30项既有离线场景模拟、0失败；business_test_status=NOT_RUN、external_connections=NO、writes=NO。Evidence Bundle是内存态纯函数，只验证调用方提供的read-back映射，不具备持久化对象存储、WORM、独立签名/Anchor或生产归档能力；摘要不是数字签名。
- **矩阵更新：** REV-029标记`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`；累计REV-001～REV-017、REV-019～REV-027、REV-029共27/30类本地合成场景通过。REV-018 Root key compromise、REV-028 CRL/OCSP冲突裁决、REV-030 TrustPolicySnapshot变更/丢失检测仍`PROPOSED_NOT_APPROVED / NOT_RUN`。TAI-05保持IN_PROGRESS；R111-11仍BLOCKING；ADR-111-002/003/004仍PROPOSED / NOT APPROVED。

## Round111-TAI-05实施切片五 — CRL/OCSP冲突裁决与隔离（2026-11-30）

- **基线：** 仅在`main`继续，开始HEAD为`c9d634560fa0ee8ab8f412de215e34a36de5d626`；REV-001～REV-017、REV-019～REV-027、REV-029共27/30类本地合成场景已有通过记录，REV-028本轮推进。
- **实现：** 新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_conflict_adjudicator.py`，组合已验证的`CRLVerificationResult`、`OCSPVerificationResult`及REV-029 `EvidenceBundleVerificationResult`；比较Token区间、TSA/issuer指纹、policy ID/revision/digest和原始证据SHA-256。
- **裁决：** 双GOOD且绑定一致才GOOD；双REVOKED且CRL有效撤销时间/OCSP revocationTime、reason完全相同才REVOKED。GOOD/REVOKED冲突、任一INDETERMINATE、双REVOKED元数据不一致、Bundle未read-back/缺证据、原始摘要或上下文漂移均要求`QUARANTINE_REQUIRED`；不设任何来源优先级。
- **测试：** 新增`tests/test_spare_parts_provider_grant_floor_witness_time_authority_conflict_adjudicator.py`共15项；本地使用临时CA/TSA、签名CRL、nonce-bound OCSP DER和内存Evidence Bundle。测试覆盖双GOOD、两种状态冲突、双REVOKED一致/不一致、Unknown、上下文漂移、Bundle read-back缺失、原始证据不全和digest错配。仓库CI待运行。
- **边界：** 当前裁决器只返回隔离指令，不持久化QUARANTINE状态，不接ReferenceService/Root/Anchor/Provider；双REVOKED严格时间比对可能对invalidityDate语义差异采取保守隔离。REV-018 Root key compromise及REV-030历史TrustPolicySnapshot防回滚尚未完成；TAI-05继续IN_PROGRESS，R111-11仍BLOCKING。

## Round111-TAI-05实施切片五 — CRL/OCSP冲突裁决与隔离验收（2026-11-30）

- **实现提交：** `2a462805618b6c299091e744354df3399a55398b`，新增本地裁决模块、15项专项测试和CRL/OCSP冲突治理专题。
- **测试结果：** 新增15/15通过，覆盖双GOOD、CRL/OCSP相反状态、双REVOKED的时间/原因匹配与不匹配、CRL/OCSP INDETERMINATE、Token时间区间与TrustPolicySnapshot漂移、Bundle未read-back/缺少OCSP原始字节/摘要错配、错误输入类型。
- **最终CI：** [Knowledge Quality Run 46365709288](https://github.com/rexyll/cnc-knowledge/actions/runs/46365709288)对应最终代码提交，两个必需Job completed/success；全库1152 tests / OK (skipped=40)，CH12 143 tests通过，strict knowledge lint 0 errors（22 chapters、214 Markdown、704 internal links、262 entities、240 relationships、428 sources、837 chapter source citations）；CH17离线模拟30项、0失败、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **矩阵：** REV-028标记`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。当前累计REV-001～REV-017、REV-019～REV-029共28/30类本地合成场景通过；仅REV-018 Root key compromise历史重评与REV-030 TrustPolicySnapshot变更/丢失/防回滚未执行。
- **安全边界：** 只返回QUARANTINE_REQUIRED，不持久化隔离状态、不接ReferenceService/Root/Anchor/Provider；双REVOKED元数据严格比对可能对invalidityDate与OCSP revocationTime口径差异保守隔离。Direct pinned issuer窄profile、非生产验证；R111-11继续BLOCKING，ADR-111-002/003/004继续PROPOSED / NOT APPROVED。
 
## Round111-TAI-05实施切片六 — Root CA密钥失陷事件与历史Token重评（2026-11-30）

- **实现：** 新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_root_compromise_replay.py`。原始事件在每次重评时由独立Incident Authority pin重新验签；事件签名覆盖Root SPKI SHA-256、疑似/确认时间、authority snapshot、登记时间及原始事故证据SHA-256。
- **模型：** 事件使用`[suspected_compromise_from, confirmed_compromise_by]`有界不确定窗口；Token完整genTime±Accuracy上界严格早于疑似时间才NO_CHANGE；区间接触/跨越窗口为POSSIBLY_AFFECTED并隔离；Token区间下界严格晚于确认时间为DEFINITELY_AFFECTED并隔离。
- **测试：** 新增`tests/test_spare_parts_provider_grant_floor_witness_time_authority_root_compromise_replay.py`共17项；覆盖独立签名、源证据篡改、authority revision/有效期、时间窗反转、禁止同Root自证、Token早于/相交/晚于失陷窗、无关Root、Bundle未read-back/摘要或策略错配、prior quarantine保留。
- **资源：** 新增ASSET-000111 CSV重评登记模板；模板为空，不代表有真实事故或实际重评记录。
- **边界：** 当前只生成单Token本地重评建议；不连接真实Incident Authority/HSM/SIEM，不存储事故/重评账本，不批量扫描历史Bundle，不持久化QUARANTINE或人工审批，不覆盖多级CA链。仓库CI待执行，REV-018正式状态待验收。
 
## Round111-TAI-05实施切片六 — Root CA密钥失陷事件与历史Token重评验收（2026-11-30）

- **实现提交：** `9a0345c68340e66b900a4feba5a7a801029bbeb3`；OCSP fixture修复提交：`235375eb1711ddd6be42f3cb56ba570558d25c62`。
- **专项测试：** 17/17通过。覆盖独立Incident Authority签名、事件/调查证据篡改、authority revision/时间覆盖、事件上下界校验、禁止同Root自证、Token区间早于/跨越/晚于失陷窗口、无关Root、Bundle/TrustPolicySnapshot绑定、prior quarantine保持。
- **最终CI：** [Knowledge Quality Run 46367410069](https://github.com/rexyll/cnc-knowledge/actions/runs/46367410069)，对应修复提交head SHA，两个必需Job均completed/success；全库1169 tests / OK (skipped=40)，CH12数值资源143通过，strict knowledge lint 0 errors（22章、215 Markdown、706内部链接、262实体、240关系、428来源、837章节来源引用）；CH17离线模拟30项、0失败、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **失败透明：** 首次代码提交Run 46367289506的9个ERROR均由本地OCSP fixture调用`OCSPResponseBuilder.add_response()`未给GOOD状态显式传入`revocation_time=None`和`revocation_reason=None`导致；8项事件独立签名/时间边界测试通过。修复仅补齐fixture参数，保留失败运行；修复提交为`235375eb1711ddd6be42f3cb56ba570558d25c62`，最终Run 46367410069通过。
- **矩阵：** REV-018标记`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`；REV-001～REV-029共29/30类场景已有本地合成验收，REV-030仍`PROPOSED_NOT_APPROVED / NOT_RUN`。
- **边界：** 不连接真实Incident Authority/HSM/SIEM，不持久化事故/重评账本，不批量扫描历史Bundle，不持久化QUARANTINE/人工审批；direct pinned issuer窄profile，非生产验证。TAI-05整体继续IN_PROGRESS，R111-11仍BLOCKING。


## Round111-TAI-05实施切片七 — TrustPolicySnapshot历史链与防回滚（REV-030）

- **实现：** 新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history.py`，将完整canonical TrustPolicySnapshot bytes、SHA-256、独立PolicyHistoryAuthority签名和previous record digest绑定为revision链。
- **checkpoint：** 独立签名head checkpoint同时固定first_revision、head_revision、head record digest和head snapshot SHA-256；每条快照需精确read-back。检测快照缺失/篡改、历史前缀截断、head回滚、revision跳号/重复、previous digest断裂、Authority pin错配、签名错误和checkpoint漂移。
- **测试：** 新增`tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history.py`共20项；构造独立临时PolicyHistoryAuthority和CA信任锚、三代canonical快照、签名记录与checkpoint。
- **资源：** 新增ASSET-000112历史checkpoint登记模板；模板无外部锚定配置。
- **边界：** checkpoint与authority pin必须由调用方独立保存；若与历史库一起同步回滚，本地验证无法识别。未接WORM/透明日志/HSM/KMS或生产业务QUARANTINE。REV-030本地模型已准备，仓库CI待执行；REV-001～REV-029已通过29/30场景，REV-030尚不计入通过。


## Round111-TAI-05实施切片七 — TrustPolicySnapshot历史链与防回滚验收（REV-030）

- **实现提交：** `069157c84fa150780cebf4de21729d8d4aafff90`；fixture修复提交：`c859ad07ef9a4f45780a61f09b071df13fcf2c34`；SPKI helper修复提交：`fbbb9e3d19654551033e3ba5a386edd5aaff85a3`。
- **专项测试：** 20/20通过；覆盖连续三代快照、canonical JSON/DER与内部digest、逐revision读回、丢失/篡改/多余数据、revision回滚/前缀截断/跳号/重复、previous digest断裂、记录和checkpoint签名、Authority key隔离及时间排序。
- **最终CI：** [Knowledge Quality Run 46395950546](https://github.com/rexyll/cnc-knowledge/actions/runs/46395950546)：head SHA `fbbb9e3d19654551033e3ba5a386edd5aaff85a3`，REV-030专项20/20，全库1189 tests / 40 skipped，CH12 143 tests，strict knowledge lint 0 errors（22章、216 Markdown、709 links、262 entities、240 relations、428 sources、837 citations）；CH17离线模拟30/30、0失败、无外部连接/业务写入。仅本地合成验证，不是生产验证。
- **失败透明：** Run 46395541646的18项失败均由fixture把max_crl_bytes设到本地profile上限之外；修复后Run 46395726108有14项因SPKI helper漏定义而失败，6项通过。补齐fixture上限和helper后Run 46395950546最终通过；失败记录均保留。
- **矩阵：** REV-030标记`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`；REV-001～REV-030累计30/30类本地合成场景已通过。所有30项均不是生产验证。
- **边界：** PolicyHistoryAuthority pin和最新first/head checkpoint需由调用方独立保护；若攻击者能同步回滚历史库和checkpoint，本地模型不能识别协同回滚。无外部WORM/透明日志/HSM/KMS/单调硬件计数器或生产QUARANTINE。TAI-05仍IN_PROGRESS，R111-11仍BLOCKING。


## Round112-TAI-06实施切片一（2026-11-30T18:50:49+08:00）

- **状态：** IN_PROGRESS；已创建实现/测试/文档/矩阵，等待Knowledge Quality CI，当前不作为已验收任务。
- **所在分支：** main。
- **交付文件：** `scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_sqlite.py`；`tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history_sqlite.py`；`docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-sqlite-adapter.md`；`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-sqlite-v1.csv`；同步CH17 TaskPlan、README及ASSET-INDEX。
- **实现摘要：** BEGIN IMMEDIATE追加事务、精确重复幂等、签名与canonical snapshot追加前校验、UPDATE/DELETE触发器、重启读取与外部checkpoint验证；18项专项测试已编写。
- **验收结果：** 待CI；18个TAISQL场景均保持PROPOSED_NOT_APPROVED / NOT_RUN。未连接外部网络/Provider，未使用生产PKI/WORM/HSM。
- **提交SHA：** 待提交后补录。
- **遗留事项：** CI运行、修复可能出现的测试/lint错误、按实际结果更新ASSET-000113，不将本地SQLite描述为独立防回滚域。


## Round112-TAI-06最终本地合成CI验收（2026-11-30T18:54:10+08:00）

- **实现提交：** `94cc475d321ebbc839f0bd6d30f57b8bea6c7835`；验收记录继续留在main，不创建分支。
- **CI：** [Knowledge Quality Run 46404138116](https://github.com/rexyll/cnc-knowledge/actions/runs/46404138116)，head SHA与实现提交一致，两个必需Job completed/success。
- **专项测试：** SQLite历史适配器18/18通过；日志逐项确认重启恢复、并发幂等、revision与previous digest校验、签名失败、SQL更新/删除触发器、行篡改和旧备份回滚场景均为ok。
- **全库结果：** 1207 tests / 40 skipped；CH12数值资源143 tests通过；strict knowledge lint 0 errors（217 Markdown、713内部链接、837章节来源引用）。
- **CH17隔离边界：** 离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **ASSET-000113：** TAISQL-001～TAISQL-018全部更新为`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`，每行保留CI run与提交SHA证据。
- **任务状态：** SQLite本地适配器实现切片完成（DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。这不关闭Round111遗留生产门禁，也不把Round112后续外部Anchor/WORM/HSM/PKI工作认定完成。
- **安全限制：** SQL触发器不是WORM；SQLite不持有checkpoint/Authority pin/private key；旧备份回滚检测依赖调用方提供真实独立保存的当前checkpoint。无WORM、透明日志、外部Witness、HSM/KMS、真实TSA/PKI、持久化QUARANTINE、断电或灾备认证。
- **失败记录：** 本次Run 46404138116最终成功；该轮未出现需要代码修复的失败测试。CI中的40项skip属于专用环境集成测试门禁，不计入通过数。


## Round113-TAI-07任务登记（2026-11-30）

- **任务：** Time Authority Policy History独立单调Checkpoint Witness契约。
- **基线：** main `d67f4e418b631a1b9966358a0bda962a2bb82f9b`；无新分支。
- **设计决定：** 现有Provider Grant Floor External Witness保护的是migration phase/root序列，不直接复用其attestation claims。为Time Authority签名checkpoint定义独立typed witness协议，保存完整checkpoint、单调序号、previous record digest和request idempotency。
- **计划交付：** Protocol + in-memory fake、SQLite store验证/发布组合函数、17项专项测试、专题文档、ASSET-000114及CH17计划/索引更新。
- **状态：** IN_PROGRESS；本次先提交计划、协议设计和场景矩阵，随后补实现与CI。尚无测试通过证据，所有TAIWIT场景均NOT_RUN。
- **生产限制：** 不部署远端服务、WORM/透明日志、mTLS/RBAC、服务端receipt签名或独立故障域；Authority rotation另行设计。


## Round113-TAI-07实现切片一（2026-11-30T19:18:00+08:00）

- **计划提交：** 2c4bd90b4f8865f427edcb68acd5a6900d0db5a4（协议设计、任务计划、ASSET-000114矩阵与索引）。
- **实现：** 新增scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness.py与对应17项专项测试；提供Protocol、易失InMemory fake及与Round112 SQLite store的bootstrap/publish/verify组合入口。
- **安全语义：** 保存完整签名checkpoint；Witness sequence独立于policy revision；CAS同时比较expected_sequence和expected_record_digest；request ID绑定完整checkpoint digest并支持GetRequest式恢复；Authority pin轮换要求独立trust transition。
- **验收：** 等待Knowledge Quality CI；17项矩阵仍全部PROPOSED_NOT_APPROVED / NOT_RUN。当前没有远端Witness服务、mTLS、服务端signed receipt、WORM、独立故障域或生产验证。
- **提交SHA：** 实现提交后补录。


## Round113-TAI-07最终本地合成CI验收（2026-11-30T19:22:00+08:00）

- **实现提交：** `1d7c1a63a543fe81d68927605ca97fc61e99f1a3`；分支main。
- **CI：** [Knowledge Quality Run 46407034744](https://github.com/rexyll/cnc-knowledge/actions/runs/46407034744)，head SHA与实现提交一致，两个必需Job completed/success。
- **专项测试：** TAIWIT-001～TAIWIT-017共17/17通过；日志逐项确认bootstrap、签名/Authority pin、sequence/CAS、GetRequest式lost-response恢复、ID复用冲突、checkpoint回退、SQLite old backup、并发CAS均为ok。
- **全库结果：** 1224 tests / 40 skipped；CH12数值资源143 tests通过；strict knowledge lint 0 errors（218 Markdown、717内部链接、837章节来源引用）。
- **CH17隔离边界：** 离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **ASSET-000114：** TAIWIT-001～TAIWIT-017全部更新为`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`，每行保留CI Run和实现提交SHA。
- **任务状态：** typed PolicyHistoryCheckpointWitness Protocol + volatile InMemory fake + Round112 SQLite组合入口本地实现切片完成（DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- **生产限制：** 没有远端Witness、跨主机强一致CAS、mTLS/RBAC、服务端签名receipt、WORM、独立管理/备份域或Witness自身上层回滚保护。不得声称生产防回滚、零RPO或可信耐久性。
- **失败记录：** 本次Run 46407034744最终成功，新增17项全部通过，无需修复失败测试；40项skip为专用环境集成门禁，不计入通过数。

## Round114-TAI-08任务登记（2026-11-30）

- **任务：** Policy History Witness专用签名服务回执与客户端验证。
- **基线：** 仅main，不创建分支。
- **设计：** 独立Ed25519 service identity和专用receipt domain separator；服务响应key与策略历史PolicyHistoryAuthority key严格分离。
- **计划：** 传输无关receipt envelope、域外service trust pin、fresh challenge nonce、in-process signed fake、客户端验签器和16项专项测试；同步CH17文档与ASSET-000115。
- **状态：** IN_PROGRESS；协议/矩阵登记，代码和CI待执行。
- **生产限制：** 不含remote service、mTLS/client AuthN/RBAC、linearizable storage proof、durable request journal、KMS/HSM、WORM、独立服务故障域或service rollback protection。持钥服务回滚后仍能用fresh nonce签旧record。

## Round114-TAI-08最终本地合成验收（2026-11-30）

- **实现模块：** `scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness_receipt.py`；专项测试：`tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness_receipt.py`。
- **安全语义：** 独立Ed25519服务签名key；域外固定Witness ID/key ID/public key fingerprint/service epoch/trust revision；RFC8785严格canonical envelope；逻辑request digest与每次调用challenge nonce分离；签名回执绑定operation、policy/request范围、record sequence/checkpoint/previous/record digest；GetRequest新nonce精确恢复。
- **专项测试：** 18/18通过，覆盖TAIWR-001～016的16个矩阵场景，包括恶意签名/记录篡改、wrong pin/epoch、跨operation/policy/request、摘要与nonce错配、duplicate/extra JSON field、bad JSON/base64、oversized envelope和恢复/NOT_FOUND。
- **CI：** [Knowledge Quality Run 46411915983](https://github.com/rexyll/cnc-knowledge/actions/runs/46411915983)，head `470a5ac6f586586ad11aedaac533e23ab6a44613`，两个必需Job成功。全库1242 tests / 40 skipped；CH12 143；strict lint 0 errors；结构/数据质量0 errors、5 warnings；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **资产：** ASSET-000115 / TAIWR-001～TAIWR-016全标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **限制：** in-process facade单进程易失；没有远端服务、mTLS/RBAC、linearizable storage、durable request journal、KMS/HSM、WORM、独立故障域或Witness自身anti-rollback。receipt证明被pin key签署特定响应，但不能证明状态最新或抵御合法服务端整体回滚。


## Round115-TAI-09任务登记（2026-11-30T20:01:12+08:00）

- **任务：** Time Authority Policy History Witness SQLite持久化适配器。
- **基线：** main，Round114最新归档提交f99964962ffd49307269573de9daa3423f500b71；无新分支。
- **交付文件：** scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness_sqlite.py；tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness_sqlite.py；docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-witness-sqlite-store.md；resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-witness-sqlite-v1.csv。
- **设计：** 独立Witness metadata固定ID与schema；完整checkpoint字节、Witness record链及request-id逻辑payload digest映射分表存储；BEGIN IMMEDIATE将record与request journal原子提交；restart后read/GetRequest验证完整链；复用Round114服务回执层，service key/epoch/trust pin从库外注入。
- **场景：** ASSET-000116，TAIWSQL-001～TAIWSQL-018；包括重启、幂等、CAS、并发、数据库篡改、链断裂、错误身份、触发器和签名GetRequest恢复。
- **初始状态：** IN_PROGRESS；本次新增18项专项测试与资源规格，尚未运行仓库Knowledge Quality CI；所有矩阵行保持PROPOSED_NOT_APPROVED / NOT_RUN。
- **安全边界：** SQLite为单机参考存储；触发器不是WORM，文件/备份整体回滚仍不可由本地数据库自身检测；无remote service、mTLS/RBAC、linearizable multi-host CAS、KMS/HSM或独立故障域。
- **时间：** 登记时间2026-11-30T20:01:12+08:00（Asia/Shanghai）。


## Round115-TAI-09最终本地合成验收（2026-11-30T20:03:23+08:00）

- **提交：** 5ecafbc416772ce753c5a10647c203e0da85ba97，仅main；Knowledge Quality Run [46414720041](https://github.com/rexyll/cnc-knowledge/actions/runs/46414720041)对应head SHA一致，两个必需Job均success。
- **专项测试：** TAIWSQL-001～TAIWSQL-018共18/18通过；覆盖重启、精确重试、request-id冲突、双字段CAS、两个SQLite实例并发单赢家、签名GetRequest重启恢复、checkpoint/record/request journal篡改和链缺口fail-closed。
- **全库验证：** 1260 tests / 40 skipped；CH12数值资源测试143通过；strict knowledge lint 0 errors（220 Markdown、721 links、262 entities、240 relationships、428 sources、837 chapter source citations）；结构/数据质量0 errors、5 warnings。
- **CH17离线场景：** 30/30 simulated，failed=0，business_test_status=NOT_RUN，external_connections=NO，writes=NO。
- **资源：** ASSET-000116 / TAIWSQL-001～TAIWSQL-018全部标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；实体KNOW-000063、CH17 README、资源README和ASSET-INDEX已同步。
- **安全边界：** SQLite只用于单机参考持久化，UPDATE/DELETE触发器不是WORM；文件/备份整体回滚不能由该存储自身识别。没有remote service、mTLS/RBAC、跨主机线性一致、独立故障域、KMS/HSM或生产Witness anti-rollback。
- **结论：** Round115完成本地合成验收；生产服务与独立反回滚门禁保持未完成。

## Round116-TAI-10任务登记（2026-11-30T20:30:00+08:00）

- **基线：** main @ ad8c7498718dfb5bcb3982090f593c7636e33799；遵循main-only，不创建分支。
- **目标：** 定义Time Authority Policy History外部单调Root与独立Root Continuity Anchor，检测SQLite/Witness/本机备份整体回滚、fork和unknown outcome。
- **新增正文：** docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-external-monotonic-anchor-contract.md。
- **新增资源：** resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-external-anchor-v1.csv，ASSET-000117，TAIEA-001～TAIEA-020。
- **关键约束：** Root的quorum-linearizable high-water与Root Continuity Anchor分域管理；精确immutable envelope必须归档并read-back；只有Root commit与Continuity evidence匹配后才允许返回成功receipt；哈希不能替代数据备份。
- **状态：** DESIGN_IN_PROGRESS；矩阵全部PROPOSED_NOT_APPROVED / NOT_RUN；没有供应商、远端服务、WORM、mTLS/RBAC、HSM或生产接线。


## Round116-TAI-10 implementation slice 1 — deterministic external-anchor reference model

- Added `scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_reference.py` and ten focused unit tests.
- Model flow: canonical request digest -> exact envelope archive/read-back -> Root CAS and request outcome -> Continuity proof -> success return. A Root commit without Continuity proof raises `COMMIT_UNACKNOWLEDGED`; retry resolves using the original request ID and payload.
- Includes domain-separated SHA-256, generation/epoch checks, exact request idempotency, local-head rollback/unanchored/fork classification and archive tamper detection.
- Added a dedicated ASSET-000118 local-model test matrix. All results are pending CI at this point; TAIEA-001..020 remain PROPOSED_NOT_APPROVED / NOT_RUN.
- Critical boundary: Root, Continuity and archive are in-process fakes in one rollback domain. No quorum consensus, independent administrators/backups, WORM, network, mTLS, RBAC, HSM/KMS, dual-control or production service is implemented.
- Status: IMPLEMENTATION_IN_PROGRESS; local model only, NOT_PRODUCTION_VALIDATION.


### Round116-TAI-10 local reference model — CI验收结果

- **修复提交：** `cef69166f4403645fe1a75eb3605e55202877a40`，main；修复Continuity对已提交但未确认Root position的幂等补写，使原request ID恢复可完成连续性确认。
- **CI：** [Knowledge Quality Run 46419016168](https://github.com/rexyll/cnc-knowledge/actions/runs/46419016168)，head SHA与修复提交一致；两个必需Job均completed/success。
- **专项测试：** TAIEM-001～TAIEM-010共10/10通过；覆盖archive read-back、Root/Continuity顺序、幂等与ID冲突、local rollback/unanchored/fork、Continuity outage、unknown outcome恢复、archive tamper和canonical JSON拒绝。
- **全库：** 1270 tests；CH12数值资源Job success；strict knowledge lint PASS（22 chapters、222 Markdown、728 internal links、262 entities、240 relationships、428 sources、837 chapter source citations，0 errors）。
- **矩阵：** ASSET-000118 / TAIEM-001～TAIEM-010标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，并关联CI run与commit。
- **边界：** 所有组件仍是同进程fakes；没有远端quorum、独立Root/Continuity管理与备份域、WORM、mTLS/RBAC、HSM/KMS或真实灾备。TAIEA-001～TAIEA-020仍PROPOSED_NOT_APPROVED / NOT_RUN。仅协议逻辑本地合成验收，不是生产防回滚证明。


## Round117-TAI-11 — Durable Root / Continuity / Client Request Journal Reference Adapters

- **目标：** 在Round116内存参考模型基础上实现跨进程重启可恢复的本地持久化协议切片，分离Root高水位、Continuity证明和客户端精确请求日志。
- **实现：** `scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_sqlite.py`；包含SQLiteExternalMonotonicRoot、SQLiteRootContinuityAnchor、SQLiteClientRequestJournal。
- **Root：** 固定root_id/generation/epoch；BEGIN IMMEDIATE事务执行sequence + previous digest CAS；commit与request outcome同事务写入；原request ID精确恢复，payload重用冲突拒绝。
- **Continuity：** 独立SQLite文件保存连续Root position及commit digest；幂等补写、重启后verify、缺口与分叉拒绝。
- **客户端日志：** 先保存canonical request bytes及digest，再推进PREPARED → ROOT_COMMITTED → ACKNOWLEDGED；重启后按request ID查询Root并恢复Continuity确认。
- **测试：** ASSET-000119 / TAIDB-001～TAIDB-010；覆盖重启、identity/epoch pin、CAS、幂等、冲突、continuity gap/fork、journal状态顺序及持久化路径。
- **限制：** Root、Continuity、Client Journal虽然使用不同SQLite文件，但仍在同一主机/管理/备份域；不构成独立故障域、WORM或生产anti-rollback。远端quorum、mTLS/RBAC、HSM/KMS、双人审批、独立备份和灾备未实现。
- **状态：** 实现已提交；CI待验收。仅本地持久化参考模型，NOT_PRODUCTION_VALIDATION。


### Round117-TAI-11 本地持久化参考实现 — CI验收结果

- **提交：** `3c27bfc402de268163ee6b8abcdb9b4e39cbdcf9`（SQLite schema初始化事务修复）及 `741c5e1c696ca2c13ab328c6b077d5d98e89063f`（文档、矩阵与实体同步），均在main。
- **CI：** [Knowledge Quality Run 46422074635](https://github.com/rexyll/cnc-knowledge/actions/runs/46422074635)，head SHA为741c5e1c...，两个必需Job均completed/success。
- **专项测试：** TAIDB-001～TAIDB-010共10项通过；全库1281 tests / 40 skipped。
- **结构/数据质量：** PASS，0 errors、5 warnings；严格知识校验PASS，0 errors。CH12数值资源Job success。
- **矩阵：** ASSET-000119 / TAIDB-001～TAIDB-010标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，并关联Run 46422074635与commit。
- **边界：** 三个SQLite文件虽分离，但仍处于同主机、同管理和潜在同备份/恢复域；不能证明Root与Continuity独立，也不能检测三个文件被一起回滚。无远端quorum、WORM、mTLS/RBAC、HSM/KMS、独立管理员/备份/灾备或生产部署。TAIEA-001～020继续保持PROPOSED_NOT_APPROVED / NOT_RUN。


### Round117-TAI-12 — Durable anchor recovery coordinator

- 新增 `scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_recovery.py`，协调Root、Continuity和Client Journal的重启恢复；Root/Continuity适配器新增完整有序日志只读接口。
- 恢复前校验Root从position/sequence 1开始的完整链、previous_record_digest连续性，以及Continuity是否为Root日志的精确前缀；Root高于Continuity时逐条补写缺失证明，不跳过中间position。
- PREPARED且Root无request outcome时返回可重试状态，不伪造提交；Root已提交时按request_id与request_digest定位原commit，恢复ROOT_COMMITTED、Continuity证明及ACKNOWLEDGED。
- 对Continuity超前、proof fork、Root链损坏、Journal位置冲突、ACK后Root/Continuity缺失等情况fail closed；已ACK的请求只允许核验原始证据，不重新签发成功。
- 新增TAIRC-001～TAIRC-012，覆盖未提交重试、Root已提交未知结果、Continuity补写、幂等、超前/分叉、Root链损坏、已ACK后回滚、身份epoch pin及重启恢复。
- **限制：** 这仍是同一主机SQLite参考实现。协调器只能检测可观察到的单侧丢失/不一致；Root、Continuity与Journal若被共同回滚到相互一致的旧快照，仍无法识别。无远端quorum、WORM、独立管理员/备份域或生产服务。
- **状态：** 本地实现切片，等待CI；NOT_PRODUCTION_VALIDATION。TAIEA-001～TAIEA-020仍为PROPOSED_NOT_APPROVED / NOT_RUN。


## Round117-TAI-12恢复协调器 — CI验收结果

- **实现提交：** `eb8a1c3bbe4e6338cd715437ae86c8f93b2771fa`；随后修复ACK后Root缺失的错误分类顺序，最终验收提交 `a8576e5c1d295784e40e4d87d71e67a8d4c6819a`。
- **CI：** [Knowledge Quality Run 46424610717](https://github.com/rexyll/cnc-knowledge/actions/runs/46424610717)，head SHA与修复提交一致，两个必需Job均completed/success。
- **专项测试：** TAIRC-001～TAIRC-012全部通过；全库1294 tests / 40 skipped。
- **质量检查：** Knowledge structure/data quality PASS（0 errors、5 warnings）；strict knowledge validation PASS（0 errors）；CH17离线模拟30/30、failed=0、external_connections=NO、writes=NO；CH12 numerical resource Job success。
- **矩阵：** ASSET-000120 / TAIRC-001～TAIRC-012标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **边界：** 本地SQLite恢复协调和单侧回滚检测；不能识别Root、Continuity与Client Journal被共同回滚到相互一致的旧快照。无独立故障域、远端quorum、WORM、独立备份管理员或生产服务；TAIEA-001～TAIEA-020仍PROPOSED_NOT_APPROVED / NOT_RUN。


## Round118-TAI-13 — 恢复故障注入与审计链

### Round118-TAI-13 — Recovery fault injection and hash-chained audit

- 扩展 SQLiteClientRequestJournal：新增本地恢复审计表，按单调审计位置、前序摘要和事件摘要构建哈希链；提供完整读取与链完整性校验接口。
- 扩展恢复协调器：记录恢复开始、Root提交发现、客户端状态推进、Continuity证明补写、ACK前后及拒绝/可重试事件；审计记录随客户端Journal持久化。
- 新增可注入故障检查点：Root结果读取后、Journal推进后、每条Continuity证明写入后、ACK之前和ACK之后。故障注入仅供测试，生产默认不配置。
- 新增重启恢复测试：覆盖多个连续请求的顺序补证、各关键持久化边界中断后重启重入、ACK后崩溃幂等，以及审计日志重启读取与摘要链篡改检测。
- 新增共同快照回滚边界测试：同时恢复Root、Continuity、Journal旧快照后，系统仍能将旧请求判定为一致状态，却看不到快照之后的新请求；这明确证明本地三库无法独立检测协同回滚。
- 新增TAIRF-001～TAIRF-012故障注入/审计矩阵，关联ASSET-000121。
- **安全边界：** 审计链与业务数据库位于同一Journal文件、同一主机和备份域。无外部签名检查点/WORM/独立管理域时，具备局部篡改检测能力，但攻击者可重写或共同回滚整条审计链；不得称为不可篡改审计或生产防回滚。
- **状态：** 等待本轮CI；NOT_PRODUCTION_VALIDATION。TAIEA-001～TAIEA-020仍为PROPOSED_NOT_APPROVED / NOT_RUN。


## Round118-TAI-13 — CI验收记录

- **实现提交：** ecb581f5cae985b63545ccf5a770670e83b13e8c（main）。
- **CI：** [Knowledge Quality Run 46427722849](https://github.com/rexyll/cnc-knowledge/actions/runs/46427722849)，head SHA与实现提交一致，Knowledge structure and data quality、CH12 numerical resource tests两个Job均completed/success。
- **专项测试：** 恢复协调器测试22/22通过，覆盖12项TAIRF矩阵场景及原有恢复场景。
- **全库测试：** 1303 tests / 40 skipped。
- **质量检查：** Knowledge structure/data quality PASS（0 errors、5 warnings）；strict validation PASS（0 errors）；CH17离线模拟30/30、failed=0、external_connections=NO、writes=NO；CH12数值资源测试143/143通过。
- **安全边界：** 审计链位于Client Journal同一SQLite文件，不是WORM或独立可信锚。测试确认Root、Continuity、Journal共同恢复旧快照时，新请求会消失且旧状态仍显得一致；本地模型无法检测此类协同回滚。所有结果仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## Round119-TAI-14 — 外部审计签名检查点（2026-11-30）

- 新增Ed25519签名检查点模块与12项专项测试：RFC8785 canonical envelope、domain separation、signer/key/epoch/trust pin、撤销key、checkpoint sequence/previous digest、离线验签、导出导入及本地Root/Continuity/审计高水位比对。
- 新增ASSET-000122与TAISC-001～TAISC-012矩阵；同步CH17文档、README、TaskPlan与KNOW-000063。
- 本地单调存储为in-memory fake，仅用于协议测试；没有独立管理/备份域、WORM、远端线性一致存储、HSM/KMS或生产签名服务。签名不能证明状态最新，合法私钥持有人仍可对回滚状态重新签名。
- 状态：等待Knowledge Quality CI；NOT_PRODUCTION_VALIDATION。


## Round119-TAI-14 — CI验收结果

- **实现提交：** `9d3347f4a114c769adf7914adc0a77faf20a922c`（main；修复撤销key的验签时机）。
- **CI：** [Knowledge Quality Run 46437079901](https://github.com/rexyll/cnc-knowledge/actions/runs/46437079901)，head SHA与修复提交一致；Knowledge structure and data quality、CH12 numerical resource tests两个Job均completed/success。
- **专项测试：** TAISC-001～TAISC-012共12项通过；覆盖签名/离线验签、导出导入、签名篡改、错误signer/key/epoch pin、key撤销、检查点单调CAS/链、旧检查点回滚、audit回滚/重写、Root回滚及本地领先状态。
- **全库测试：** 1316 tests / 40 skipped；CH12数值资源测试143 tests通过。
- **质量检查：** Knowledge structure/data quality PASS（0 errors、5 warnings）；strict knowledge lint PASS（0 errors）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **安全边界：** 结果仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。Ed25519签名验证了被pin私钥对特定快照的签署，不证明快照最新；InMemory checkpoint store仍是同进程fake。无独立管理/备份域、WORM、远端线性一致存储、HSM/KMS或生产签名服务。
