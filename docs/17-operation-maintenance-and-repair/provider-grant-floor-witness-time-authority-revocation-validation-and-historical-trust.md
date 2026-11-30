# Time Authority TSA证书撤销证据与历史信任验证方案

**任务：** Round111-TAI-05  
**日期：** 2026-11-30  
**状态：** PLANNED / IMPLEMENTATION PENDING  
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

1. 对CRL DER/PEM进行有大小限制的解析；issuer必须匹配目标TSA证书的直接签发者；CRL签名必须由该issuer证书公钥验证，issuer证书KeyUsage必须允许 `cRLSign`。
2. CRL签发者证书路径必须根据历史验证时点和调用方显式提供的信任快照验证；不得使用系统默认根集合，也不得把CRL内携带的证书自动提升为信任锚。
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

**当前状态：** 本轮只登记方案、来源和测试矩阵；验证器代码与执行结果待后续任务。R111-11仍BLOCKING；ADR-111-002/003/004仍PROPOSED / NOT APPROVED。
