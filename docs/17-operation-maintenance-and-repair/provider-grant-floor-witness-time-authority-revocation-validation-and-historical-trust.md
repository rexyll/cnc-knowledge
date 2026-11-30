# Time Authority TSA证书撤销证据与历史信任验证方案

**任务：** Round111-TAI-05  
**日期：** 2026-11-30  
**状态：** IN_PROGRESS / DIRECT COMPLETE CRL SLICE IMPLEMENTED; OCSP AND LONG-TERM HISTORY PENDING  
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
