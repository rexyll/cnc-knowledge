# Time Authority TSA证书撤销证据与历史信任验证方案

**任务：** Round111-TAI-05  
**日期：** 2026-11-30  
**状态：** IN_PROGRESS / DIRECT COMPLETE CRL + STRICT OCSP LOCAL SLICES IMPLEMENTED; LONG-TERM HISTORY PENDING  
**资源：** ASSET-000109  
**知识实体：** KNOW-000063  
**关联：** ADR-111-002、ADR-111-003、ADR-111-004、KNOW-000062、ASSET-000108

## 1. 目标与边界

在Round111-TAI-04的RFC 3161 DER/CMS离线Token验证器之上，定义TSA签名证书签发时刻的撤销证据验证，以及可重现的历史信任策略。目标不是判断“证书今天是否仍有效”，而是判断Token声明签发时段内，签名者证书、证书路径和撤销状态是否有可验证的历史证据支持。

本任务所有首轮实现和测试均使用本地临时CA、TSA及OCSP responder证书，离线生成CRL和OCSP DER响应。禁止连接CDP/AIA/OCSP URL、真实TSA、外部PKI或供应商服务；禁止从生产环境获取凭据或密钥。临时私钥只能在CI临时目录生成，不得提交仓库。实现保持 `local_only=True`，不得接入非本地ProviderAdapter，不改变R111-11或任何生产审批门禁。

## 2. 历史时间区间

从已通过TAI-04结构与签名验证的TSTInfo取得UTC `genTime` 和Accuracy上界 `a`，构造闭区间：

`I = [genTime - a, genTime + a]`

不得将名义genTime当作精确瞬时值。首轮严格profile要求证书有效期和撤销状态证据覆盖整个I，而不是只覆盖区间中心点。证书有效期需要满足 `notBefore <= I.lower` 且 `notAfter >= I.upper`。

仅在当前时刻过期的证书，不因此自动丧失其可证明的历史有效性；当前尚未过期，也不能证明其在I内有效。所有时间比较统一使用带时区的UTC绝对时间，并保留原始ASN.1时间字段和解析版本。

## 3. CRL离线验证profile

依据RFC 5280，首轮只接收边界明确、可完整验证的direct complete CRL：

1. 对CRL DER进行有大小限制的严格解析；issuer必须匹配目标TSA证书的直接签发者；CRL签名必须由该issuer证书公钥验证，issuer证书KeyUsage必须允许 `cRLSign`。
2. TAI-05首个实现切片采用更窄的direct issuer profile：CRL issuer必须是TrustPolicySnapshot中按DER指纹直接固定的信任锚，TSA signer leaf必须由该CA直接签发。该切片不构建多级中间CA路径；不得使用系统默认根集合，也不得把CRL内携带的证书自动提升为信任锚。
3. 必须存在 `thisUpdate` 与 `nextUpdate`；其有效声明窗口必须覆盖整个I。检查CRL Number、Authority Key Identifier及目标证书/issuer绑定。
4. 首轮拒绝delta CRL、indirect CRL、只覆盖部分reason的CRL、无法确认distribution-point scope的CRL和未知critical扩展。未在部分scope CRL中找到serial，不得推导全局GOOD。
5. 对命中serial的记录读取 `revocationDate`、reasonCode和适用的 `invalidityDate`。撤销生效时间早于I或位于I内，分别判定REVOKED或INDETERMINATE；只有可信时间明确晚于I，才可说明该记录未在I内生效。
6. 对 `keyCompromise`/`cACompromise` 审查invalidityDate及独立失陷事件证据。不能仅因revocationDate较晚，就断言签发时私钥未失陷。失陷有效时刻未知时，历史结果必须隔离或标记INDETERMINATE。

CRL未列出目标serial，只能在issuer、scope、reason覆盖、签名、时间窗口和策略均已验证的前提下，得到该CRL范围内的局部未撤销结论，不等同于全链路历史可信。

## 4. OCSP离线验证profile

依据RFC 6960，首轮要求保留并验证原始OCSP request/response DER：

1. OCSP请求必须含nonce；请求CertID精确指向目标TSA证书及预期issuer。响应只接受一个目标SingleResponse，CertID各字段精确匹配。
2. 响应必须为SUCCESSFUL，nonce必须与请求完全一致。缺失、重复、错配或解析不确定均拒绝。nonce只关联request/response，不替代Provider幂等ID，也不提供可信时间。
3. 根据ResponderID唯一定位响应签名者并验证签名。只接受issuer直接响应，或由该issuer直接签发、具有 `id-kp-OCSPSigning` EKU的delegated responder；首轮拒绝多层或跨CA委派。
4. delegated responder证书路径按 `producedAt` 验证，并使用显式TrustPolicySnapshot；签名、响应者身份、证书路径和用途授权分别检查。不得使用跳过签名/证书验证的选项或默认信任根。
5. 严格区分时间字段：`thisUpdate`是响应者最近确认状态正确的时点；`nextUpdate`是期望取得更新状态信息的截止时点；`producedAt`是响应签署时点；`revocationTime`是证书撤销或hold生效时点。不得混用。
6. 首轮要求 `nextUpdate` 存在，且OCSP状态声明窗口 `[thisUpdate, nextUpdate)` 覆盖整个I。UNKNOWN、REVOKED、非SUCCESSFUL、超出窗口、缺失nextUpdate或无法验证响应签名者均不能返回GOOD。

OCSP GOOD只是在指定CertID、签名响应者、状态窗口和历史policy下的证书状态声明；不证明Responder的UTC准确，也不自动证明CA未发生尚未反映到该响应的私钥失陷。

### 4.1 已实现的严格本地profile

- 原始request/response必须为规范DER，大小分别受64 KiB/4 MiB限制；请求只允许一个Request，不接受requestorName或请求签名；响应只允许一个SingleResponse。
- CertID固定SHA-256，并逐字段绑定issuerNameHash、issuerKeyHash和TSA serial；SingleResponse的CertID必须与原始request及目标TSA证书完全一致。
- nonce必须存在、非关键、长度32..128 octets，响应必须精确回显请求值；不允许额外OCSP request/response扩展，SingleResponse扩展首轮也不支持。该规则采用RFC 9654的请求端至少32字节和最大128字节边界，同时把精确回显作为项目严格profile要求；RFC 9654允许部分较长nonce响应不回显，因此本profile不宣称兼容所有合规Responder。〔SRC-000431〕
- 必须为SUCCESSFUL；thisUpdate/nextUpdate必须存在且`[thisUpdate,nextUpdate)`覆盖完整Token时间区间；producedAt必须在该状态新鲜度窗口内；TrustPolicySnapshot必须同时覆盖Token时间区间和producedAt。
- 支持ResponderID byName/byKeyHash。签名者必须唯一定位为issuer或唯一嵌入的delegated responder；拒绝多证书、无签名者证书、错误ResponderID及未知/额外扩展。
- 直接issuer签名需有digitalSignature KeyUsage。Delegated responder须由同一issuer直接签发、在producedAt有效，具有id-kp-OCSPSigning EKU、digitalSignature KeyUsage、匹配AKI/SKI，并在Response中嵌入一次。
- 由于当前接口不接收delegated responder独立CRL/OCSP状态证据，严格profile要求其证书具有CA签发的**非关键OCSPNoCheck**扩展；缺失或标记为critical时拒绝。这意味着该策略信任响应者证书有效期内不再单独检查撤销状态，响应者私钥失陷风险必须按独立CA风险治理；不得把OCSPNoCheck误写为“已验证 responder 未撤销”。〔SRC-000430〕
- 签名算法仅接受本地profile明确允许的RSA PKCS#1 v1.5或ECDSA + SHA-256/384/512组合；RSA-PSS及其他算法不在本切片范围。证书路径依旧只接受显式固定的直接CA，不构建多级X.509链。



## 5. 不可变历史信任快照

每次验证必须引用不可变 `TrustPolicySnapshot`，至少包括：

- `policy_id`、单调递增的`policy_revision`、适用时间范围及审批状态；
- trust anchor证书SHA-256指纹集合、根/中间证书版本及有效期；
- TSA EKU、KeyUsage、允许的签名/摘要算法、路径构建和名称约束；
- CRL/OCSP profile、Responder允许列表、reason/scope覆盖、新鲜度规则和证据大小上限；
- 冲突证据处置、UNKNOWN/INDETERMINATE策略、撤销和key compromise回溯规则；
- policy生效/废止时间、变更原因、批准人角色及快照摘要。

历史验证必须按Token签发时间和证据时间选择当时适用的快照，不能以最新根集合或算法清单静默重写历史结论。正常证书过期/根轮换与后来确认的密钥失陷/错误签发必须分开处理：前者可保留有证据支持的历史有效性；后者可能按失陷有效时间触发历史Token重新评估，并保留原结论、触发原因、输入证据摘要和新结论的追加式审计记录。

历史快照缺失、根指纹不可重建、路径版本不完整或重大失陷时刻未知时，结论为INDETERMINATE，禁止补用当前系统根库得出GOOD。

## 6. 原始证据绑定

验证结果应绑定：原始TimeStampReq DER SHA-256、TimeStampToken DER SHA-256、TSA signer证书DER SHA-256、CRL DER SHA-256、OCSP request/response DER SHA-256、TrustPolicySnapshot ID/revision/digest、验证器及密码库版本、genTime/Accuracy区间、全部CRL/OCSP时间字段、签名与路径验证结果。

原始DER按字节保存并执行read-back摘要核对。解析后的对象不得重新编码后替代输入证据。任何摘要不匹配、重复或矛盾证据、快照漂移及归档回读差异均进入QUARANTINED；不得静默选取一份“看起来更新”的证据。

## 7. 首轮排除项

- 在线AIA/CDP/OCSP抓取、DNS/HTTP代理、真实TSA或Provider API。
- delta/indirect CRL、复杂distribution point、多层Responder委派及未知critical扩展。
- 多TSA quorum、UTC traceability/holdover、生产时钟校准、HSM和Root/Anchor写入。
- 自动推断CA私钥失陷时刻、法律效力或qualified timestamp资格。
- 自动导入操作系统根库、网络补证、忽略未知状态、fail-open或用人工猜测填补历史证据。

## 8. 交付与验收

- 本地only CRL/OCSP验证模块、历史TrustPolicySnapshot模型和证据绑定清单。
- 本地CA/TSA/OCSP responder fixture及至少30项负向/边界测试；不提交私钥。
- ASSET-000109矩阵每项保留真实执行状态；未运行前统一为PROPOSED_NOT_APPROVED / NOT_RUN。
- 同步CH17正文、实体/来源、资源索引、README、根计划/章节计划及TaskHistory。
- 通过Knowledge Quality两个必需Job、全库单测、CH12资源回归、strict lint和CH17离线门禁后，才可将本地场景标为LOCAL_SYNTHETIC_TEST_PASS。即使全部通过，也不得表述为真实TSA/生产PKI验证。

## 9. 实施切片一：Direct Complete CRL与历史信任快照

### 9.1 实现文件与适用profile

- 实现：`scripts/spare_parts_provider_grant_floor_witness_time_authority_revocation.py`
- 专项测试：`tests/test_spare_parts_provider_grant_floor_witness_time_authority_revocation.py`
- 算法依赖使用仓库已固定的`cryptography==50.0.2`；测试CA/TSA密钥与CRL只在测试临时目录生成。
- 当前只接受DER输入。TrustPolicySnapshot为冻结数据对象，包含policy ID/revision、生效区间、显式DER根证书、签名摘要算法允许列表和CRL大小上限；摘要按规范化字段和信任锚SHA-256指纹计算。
- 验证范围被刻意限制为：TSA signer证书由单个已固定CA直接签发，CRL也由同一CA直接签发。代码验证直接签名、issuer、BasicConstraints、KeyUsage中的keyCertSign/cRLSign、SKI/AKI、TSA critical且独占的timeStamping EKU、证书有效期、CRL Number、CRL AKI、CRL签名和完整时间窗口。
- 拒绝delta/indirect CRL、部分reason/分发点scope、未知critical扩展、重复serial、缺失thisUpdate/nextUpdate、超尺寸或非规范DER。
- `revocationDate`与`invalidityDate`取更早的有效时间；早于区间下界为REVOKED，落入区间为INDETERMINATE，晚于区间且非失陷类型时才可返回该profile范围内的GOOD。keyCompromise/cACompromise缺少invalidityDate时，不能因较晚revocationDate推断历史安全。

### 9.2 测试与CI证据

- 新增33项CRL/TrustPolicy本地测试，REV-001～REV-017映射的17类场景在本轮CI中通过；30项总矩阵其余场景仍未执行。
- 最终实现与修复提交：`9ed4cc18d95c1da8617a6c74911ee8ce5f38aecc`；[Knowledge Quality Run 46360481223](https://github.com/rexyll/cnc-knowledge/actions/runs/46360481223)对应HEAD一致，两个必需Job均completed/success。
- CI结果：全库1088 tests / OK (skipped=40)；CRL专项33/33通过；CH12数值资源143项通过；strict knowledge lint 0 errors（22章、212 Markdown、697 internal links、262 entities、240 relationships、427 sources、833 chapter source citations）；CH17离线模拟30项、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。

### 9.3 明确限制

- 这是本地离线CRL纯校验函数和最小历史快照对象，不是通用X.509路径构建器或已接入TimeEvidenceVerifier/ProviderAdapter的生产组件；当前不支持中间CA链、OCSP、Root key compromise事件重评、历史policy撤销事件、原始Token/请求/CRL归档bundle、CRL/OCSP冲突裁决或证据read-back。
- CRL返回GOOD只代表指定直接信任CA、该CRL签名/issuer/scope、完整时间窗口和当前允许算法profile下的局部未撤销判断，不等于整条PKI路径或TSA服务整体可信。
- 本地测试成功不代表真实TSA、生产PKI、可信UTC、法律效力或qualified timestamp合规。后续仍需OCSP、完整证据bundle和关键失陷事件重评。

**当前状态：** TAI-05整体继续IN_PROGRESS；直接签发CA的完整CRL和基础历史TrustPolicySnapshot切片已通过本地CI。OCSP、Root key compromise回溯、原始证据归档/冲突处理尚未实现。R111-11仍BLOCKING；ADR-111-002/003/004仍PROPOSED / NOT APPROVED。

## 10. 实施切片二：严格离线OCSP验证

### 10.1 实现文件与profile

- 实现：`scripts/spare_parts_provider_grant_floor_witness_time_authority_ocsp_verifier.py`
- 专项测试：`tests/test_spare_parts_provider_grant_floor_witness_time_authority_ocsp_verifier.py`
- 运行于仓库固定的`cryptography==50.0.2`环境，并使用asn1crypto对OCSP request结构做额外严格检查；所有request/response均为本地临时CA/TSA/Responder合成DER。
- 只接受单一SHA-256 CertID、一个SingleResponse、nonce绑定、SUCCESSFUL响应及完整时间窗口；不存在网络获取路径。
- 支持直接issuer响应或一个由同issuer直接签发的delegated responder。issuer响应检查digitalSignature；委派Responder检查证书签名、producedAt有效期、EKU、KeyUsage、AKI/SKI、ResponderID和嵌入证书。
- 当前不提供delegated responder独立撤销证据输入，因此只有CA签发的非关键OCSPNoCheck可以通过；这是明确的local policy选择，不是撤销查询结果。
- nonce采用32..128字节、精确回显、只含nonce扩展的严格profile。RFC 9654规定实现该更新的请求者使用至少32字节，最大128字节；但部分大于32字节的响应可不回显，本项目选择拒绝该类结果以维持确定性绑定。〔SRC-000431〕

### 10.2 测试与CI证据

- 新增OCSP专项28项单元测试，覆盖GOOD直签/委派Responder、ResponderID Name、CertID、nonce缺失/错配/长度、SHA-1拒绝、响应状态、UNKNOWN、revocationTime在区间前/内/后、keyCompromise不确定、thisUpdate/nextUpdate/producedAt、历史policy覆盖、未固定issuer、委派EKU/NoCheck/证书有效期/嵌入、扩展和签名篡改。
- ASSET-000109矩阵REV-019～REV-027共9类OCSP场景对应测试通过；REV-018及REV-028～REV-030仍未运行。加上CRL REV-001～REV-017，当前30类矩阵26类本地合成通过、4类未执行；专项单元测试合计61项（CRL 33 + OCSP 28），这两个计数口径不同。
- 最终实现提交：`2701fef58d5d1b355acacbde21d1e36abe00a741`；[Knowledge Quality Run 46361927789](https://github.com/rexyll/cnc-knowledge/actions/runs/46361927789) head SHA一致，两个必需Job completed/success。
- CI结果：全库1116 tests / OK (skipped=40)；CH12数值资源Job通过（143项）；strict knowledge lint 0 errors（22章、212 Markdown、697 internal links、262 entities、240 relationships、427 sources、833 chapter source citations）；CH17离线模拟30项、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- 初始OCSP CI失败保持透明：Run 46361262539的5项失败来自nextUpdate helper没有真实生成缺失字段、共享Responder fixture泄漏和扩展错误路径分类；Run 46361457730的2项失败来自classmethod测试构造器仍读取类级Responder fixture。已改为显式Responder证书/密钥fixture、区分缺失值哨兵、精确分类critical扩展并强化producedAt检查；Run 46361588985通过第一轮夹具修复，进一步增加KeyUsage/OCSPNoCheck门禁后由Run 46361927789最终通过。失败运行未覆盖或删除。

### 10.3 明确限制

- CRL/OCSP都只支持单个直接固定CA的窄信任域，不是通用多级X.509路径构建器，也未连接TimeEvidenceVerifier/ProviderAdapter。
- 不实现根密钥失陷事件的可信时间登记、历史批量重评、CRL/OCSP冲突裁决、不可变原始证据bundle归档/read-back、快照篡改检测和外部审计链。
- OCSPNoCheck意味着本profile不独立检查委派Responder证书撤销；这项限制必须进入后续生产policy审批，不允许默认为任意Responder可用。
- 本地合成证书和状态响应不代表真实TSA、生产PKI、可信UTC、法律效力或qualified timestamp合规。

**当前状态：** TAI-05的Direct Complete CRL与严格离线OCSP两个子切片已通过本地CI；REV-001～REV-017及REV-019～REV-027共26类矩阵场景通过。REV-018 Root key compromise、REV-028 CRL/OCSP conflict、REV-029 raw evidence binding、REV-030 policy snapshot mutation仍未执行。TAI-05整体IN_PROGRESS；R111-11继续BLOCKING；ADR-111-002/003/004仍PROPOSED / NOT APPROVED。

## 11. 实施切片三：原始证据Bundle与读回完整性（REV-029）

新增配套专题 [Time Authority证据Bundle：原始DER绑定与读回完整性](./provider-grant-floor-witness-time-authority-evidence-bundle.md)。模块 `scripts/spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle.py` 以不可变内存Artifact保存原始TimeStampReq/Token、TSA/issuer证书、历史TrustPolicySnapshot及CRL或成对OCSP证据；对每个Artifact记录大小和SHA-256，对确定性规范化Manifest计算Bundle摘要。

- 构建阶段要求至少提供CRL或完整OCSP request/response pair；拒绝空/可变bytes、超尺寸、重复/未知Artifact和不成对OCSP数据。
- 验证阶段对内嵌原始字节、TrustPolicySnapshot规范化内容、read-back精确Artifact集合、大小、SHA-256和逐字节相等性进行检查；任一差异抛出`TimeAuthorityIntegrityError`，上层必须按`QUARANTINE_REQUIRED`处理。
- 新增21项本地单测，覆盖CRL-only、OCSP-only、双证据、确定性排序与摘要、策略快照漂移、read-back缺失/多余/改变、内嵌字节篡改、Artifact SHA篡改、Manifest摘要篡改、重复名称和大小限制。当前是内存纯函数，不包含文件系统/对象存储持久化、WORM、独立签名或Root/Anchor写入。
- 新增资源模板`provider-grant-floor-witness-time-authority-evidence-bundle-manifest-template.csv`，登记为ASSET-000110；REV-029由本地合成测试和仓库CI确认通过。
- **最终CI：** [Knowledge Quality Run 46364537301](https://github.com/rexyll/cnc-knowledge/actions/runs/46364537301)，对应代码提交`46863bc5a084870bc2e84fa1996fd3734e32ca5f`，两个必需Job成功；Bundle专项21项通过，全库1137 tests / 40 skipped，CH12 143 tests通过，strict lint 0 errors（213 Markdown、701 internal links、262 entities、240 relationships、428 sources、837 chapter source citations）。CH17离线模拟30项/0失败、无外部连接/业务写入。


**状态边界：** 此切片只覆盖证据封装/摘要/read-back完整性检查，不提供真实性、不可否认性、存储持久性或外部防回滚。REV-018 Root key compromise、REV-028 CRL/OCSP冲突裁决、REV-030 TrustPolicySnapshot外部防回滚仍未完成；TAI-05继续IN_PROGRESS，R111-11继续BLOCKING。

## 12. 实施切片四：CRL/OCSP冲突裁决与隔离（REV-028）

新增专题 [Time Authority CRL/OCSP冲突裁决与隔离规则](./provider-grant-floor-witness-time-authority-crl-ocsp-conflict-adjudication.md) 和纯本地组合模块 `scripts/spare_parts_provider_grant_floor_witness_time_authority_conflict_adjudicator.py`。裁决器要求CRL/OCSP状态来自各自离线验证结果，并要求REV-029 Bundle已read-back验证且含全部原始证据；比较Token时间区间、TSA/issuer指纹、policy ID/revision/digest及CRL/OCSP原始输入摘要。

- 双GOOD且上下文完全一致才返回GOOD；双REVOKED只有撤销有效时间与reason完全一致才返回REVOKED。
- GOOD/REVOKED冲突、任一INDETERMINATE、双REVOKED元数据差异、Bundle未read-back/缺少原始OCSP或上下文漂移均返回`QUARANTINE_REQUIRED`；不设置CRL或OCSP优先级。
- 新增15项本地测试，使用临时CA/TSA和真实DER格式的签名CRL、nonce-bound OCSP请求/响应及内存Bundle；覆盖双GOOD、两种冲突方向、双REVOKED、元数据差异、Unknown、区间/策略漂移、Bundle缺失/摘要错配和未读回。
- **保守限制：** 当前要求CRL effective_revocation_time与OCSP revocation_time、reason完全一致；`invalidityDate`与OCSP时间口径差异可能引发隔离。该模块仅返回隔离指令，不持久化QUARANTINE状态，也未接ReferenceService/Root/Provider。
- **最终验收：** [Knowledge Quality Run 46365709288](https://github.com/rexyll/cnc-knowledge/actions/runs/46365709288)两个必需Job success；REV-028专项15/15通过，全库1152 tests / 40 skipped，CH12 143 tests通过，strict lint 0 errors，结构检查22 chapters、214 Markdown、704 internal links、262 entities、240 relationships、428 sources、837 chapter source citations。CH17离线模拟30/0失败，business_test_status=NOT_RUN、external_connections=NO、writes=NO。REV-028标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；REV-018与REV-030仍未完成。
 
## 13. Root CA密钥失陷事件与历史Token追溯重评（REV-018）

新增专题 [Root CA密钥失陷事件与历史Token追溯重评](./provider-grant-floor-witness-time-authority-root-compromise-historical-replay.md)，本地实现模块：

`scripts/spare_parts_provider_grant_floor_witness_time_authority_root_compromise_replay.py`

- **事件来源：** Root密钥失陷事件由独立Incident Authority签名；授权快照包含authority ID/revision、有效区间、固定签名证书DER/指纹、SPKI和允许算法。事件将原始事故证据SHA-256纳入签名；每次历史重评重新验证事件签名。禁止事件授权方复用受影响Root密钥。
- **时间语义：** 以最早疑似失陷时间和最迟确认失陷时间为闭区间；Token必须使用完整genTime±Accuracy闭区间。Token上界严格早于疑似失陷下界才NO_CHANGE；区间相交/触边为POSSIBLY_AFFECTED并QUARANTINE_REQUIRED；Token下界严格晚于确认失陷上界为DEFINITELY_AFFECTED并QUARANTINE_REQUIRED。
- **证据绑定：** 要求既有CRL/OCSP裁决、TrustPolicySnapshot及REV-029 Bundle read-back结果一致；校验直接issuer Root的SPKI SHA-256、证书/CRL/OCSP/策略原始Artifact摘要和Bundle digest。prior decision已隔离时保持隔离。
- **测试：** 新增17项本地测试，使用独立临时Incident Authority、Root CA/TSA证书、签名CRL、nonce-bound OCSP和内存Bundle；覆盖事件签名、来源字节篡改、授权快照、时间边界、不同Root、Bundle/策略错配及prior quarantine保持。
- **资源：** 新增ASSET-000111 `provider-grant-floor-witness-time-authority-root-compromise-replay-ledger-template.csv`；空模板不代表发生过真实事故、授权审批或生产重评。
- **边界：** 只有本地事件/单条Token重评纯函数；不接真实Incident Authority/HSM/SIEM，不持久化事件账本、历史重评队列或QUARANTINE状态，不覆盖多级CA路径或生产信任治理。当前状态为`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。[Knowledge Quality Run 46367410069](https://github.com/rexyll/cnc-knowledge/actions/runs/46367410069) for implementation commit `9a0345c68340e66b900a4feba5a7a801029bbeb3`, with the fixture correction in `235375eb1711ddd6be42f3cb56ba570558d25c62`; two required jobs success; root-compromise replay tests 17/17; repository 1169 tests / 40 skipped; CH12 143 tests; strict knowledge lint 0 errors (22 chapters, 215 Markdown, 706 internal links, 262 entities, 240 relationships, 428 sources, 837 chapter citations); CH17 simulation 30/30, failed=0, business_test_status=NOT_RUN, external_connections=NO, writes=NO. Local synthetic test only; NOT_PRODUCTION_VALIDATION.

## 14. 历史TrustPolicySnapshot防篡改与防回滚（REV-030）

新增专题 [Time Authority历史TrustPolicySnapshot防篡改与防回滚](./provider-grant-floor-witness-time-authority-policy-snapshot-history-and-anti-rollback.md) 和本地模块：

`scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history.py`

- 每个revision保留完整canonical TrustPolicySnapshot JSON原始字节（包括trust anchor DER Base64）、原始字节SHA-256、前一条record digest、记录时间、独立PolicyHistoryAuthority pin与数字签名。
- 独立签名checkpoint固定policy ID、first_revision、head_revision、head record digest和head snapshot SHA-256；每条记录revision必须连续递增，previous digest精确指向上一条record。
- 核验执行schema/DER/fingerprint/snapshot digest、每条签名、逐revision read-back字节、revision集合、时间顺序和first/head checkpoint比对；缺失、篡改、截断、回滚、跳号、重复、链断裂、Authority pin漂移或checkpoint不符一律QUARANTINE_REQUIRED。
- 新增20项本地合成测试。模块要求调用方从独立位置提供PolicyHistoryAuthoritySnapshot和当前可信checkpoint；不接外部WORM/Anchor、透明日志、HSM/KMS或对象存储。若历史数据与checkpoint同处一个可回滚域，本地校验无法发现同步回滚。
- 新增ASSET-000112历史checkpoint登记模板，空白模板不代表真实外部锚定配置。
- **状态：** REV-030已通过本地合成验收，详见[专题说明](./provider-grant-floor-witness-time-authority-policy-snapshot-history-and-anti-rollback.md)。

### 15. REV-030最终验收

**最终CI验收：** [Knowledge Quality Run 46395950546](https://github.com/rexyll/cnc-knowledge/actions/runs/46395950546)，head SHA `fbbb9e3d19654551033e3ba5a386edd5aaff85a3`；REV-030专项20/20通过，全库1189 tests / 40 skipped，CH12 143 tests，strict knowledge lint 0 errors（22章、216 Markdown、709内部链接、262实体、240关系、428来源、837章节来源引用）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。仅本地合成验证，NOT_PRODUCTION_VALIDATION。
