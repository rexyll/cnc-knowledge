# Time Authority Root CA密钥失陷事件与历史Token追溯重评（REV-018）

**任务：** Round111-TAI-05 / REV-018  
**日期：** 2026-11-30  
**状态：** LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**关联知识实体：** KNOW-000063  
**关联矩阵：** ASSET-000109 / REV-018

## 1. 目标与安全边界

Root CA私钥被发现失陷后，既有RFC 3161 Token、TSA signer证书、历史CRL/OCSP状态和TrustPolicySnapshot不能因为“证书当时看起来有效”就自动继续标记为可信。需要将独立可信事件写入历史事件模型，再对曾使用受影响Root公钥的历史证据做逐条重评。

本切片实现本地离线模型，完成三件事：

1. 对Root密钥失陷事件建立有界时间、事件来源和独立签名授权；
2. 绑定受影响Root公钥的SPKI SHA-256、原始事故证据字节摘要和事件授权快照；
3. 对已完成CRL/OCSP裁决且REV-029 Bundle已读回的历史Token时间区间执行影响分类。

**不能把此原型当作生产事故响应系统。** 不采集真实事件、不连接Root HSM/CA、SIEM、CT日志、可信时间服务或Provider；不持久化事件账本、历史重评队列、QUARANTINE状态或审计追加链。独立事件授权快照由调用方显式固定，不能由受影响的Root CA自我签发或自我证明。

## 2. 为什么事件必须由独立授权方签名

若Root CA私钥已被认为失陷，就不能再使用同一Root密钥给“该Root已失陷”的事件签名，否则无法证明事件来源独立于被调查的密钥。

本地模型引入独立的`IncidentAuthoritySnapshot`：

- authority ID与revision；
- 有效起止时间；
- 被调用方显式固定的事件签名证书DER及SHA-256；
- 该证书对应的SPKI SHA-256；
- 允许的签名算法；
- 对上述字段进行规范化JSON后计算的snapshot digest。

当前窄profile支持RSA PKCS#1 v1.5 + SHA-256及ECDSA + SHA-256。签名证书必须允许digitalSignature，且在事件`recorded_at`时有效。独立授权证书的SPKI不得等于受影响Root的SPKI。

`RootKeyCompromiseEvent`包含事件ID、受影响Root SPKI指纹、疑似失陷时间下界、确认失陷时间上界、事件记录时间、授权快照ID/revision/digest、原始事故证据bytes、原因、签名算法和签名。规范化事件payload将原始事故证据的SHA-256纳入签名。每次历史重评都重新验证事件签名，而不是仅相信调用方构造的“Verified”对象。

**本地假设：** `IncidentAuthoritySnapshot`是外部治理流程已独立批准并安全固定的公钥快照。当前代码没有实现该授权方的CA路径构建、密钥托管、撤销查询、双人审批或快照防回滚；这些不能从“签名验证通过”推断为生产信任成立。

## 3. 失陷时间模型

事件用闭区间`[suspected_compromise_from, confirmed_compromise_by]`表达目前掌握的失陷时间边界：

- `suspected_compromise_from`：最早可能已发生私钥失陷的时间；
- `confirmed_compromise_by`：最迟已确认私钥失陷已经发生的时间；
- `recorded_at`：独立事件授权方签署/登记该事件的时间，必须不早于`confirmed_compromise_by`。

两者之间并不意味着“失陷一定发生在中点”，也不意味着确认时间就是实际失陷时间。它表示目前可审计证据支持的有界不确定区间。

历史Token使用RFC 3161验证器给出的闭区间`[genTime - Accuracy, genTime + Accuracy]`。本模块采用严格边界：

| Token时间区间 | 解释 | 重评输出 |
|---|---|---|
| Token区间上界严格早于最早疑似失陷时间 | 不受此事件影响 | NO_CHANGE / NOT_AFFECTED，保留原CRL/OCSP结论 |
| Token区间与疑似/确认失陷区间相交（包含端点相接） | 可能已受影响 | QUARANTINE_REQUIRED / POSSIBLY_AFFECTED |
| Token区间下界严格晚于最迟确认失陷时间 | 确认失陷后签发 | QUARANTINE_REQUIRED / DEFINITELY_AFFECTED |

端点相接按相交处理，不当作“严格早于”或“严格晚于”。如果没有完整Accuracy区间或时区不合法，拒绝重评输入。不得用事件`recorded_at`替代失陷时间边界。

## 4. 受影响Root识别与原始证据绑定

当前TAI-05 CRL/OCSP验证器只支持一个直接固定issuer/anchor，不是多级X.509路径构建器。重评器将事件中的`affected_key_spki_sha256`与历史TrustPolicySnapshot中的直接issuer公钥SPKI比较；不使用证书Subject字符串、CN或单纯证书序列号进行密钥身份判定。

每条历史证据必须提供：

- 已完成冲突裁决的`RevocationAdjudicationResult`；
- 已成功read-back的`EvidenceBundleVerificationResult`；
- 匹配的`TrustPolicySnapshot`；
- Bundle必须含原始TimeStampReq/Token、TSA signer/issuer证书、策略快照、CRL、OCSP request和response；
- Bundle摘要须与先前CRL/OCSP裁决结果一致；
- TSA/issuer证书、CRL、OCSP请求/响应及TrustPolicySnapshot原始摘要须与前一阶段结果逐项一致。

如果Bundle缺失、未read-back、policy/证书/来源摘要不一致，或者prior adjudication已是QUARANTINE_REQUIRED，则继续隔离，不能因本次事件判定“Root不相关”而清除以前的隔离决定。

## 5. 实现接口

实现文件：

`scripts/spare_parts_provider_grant_floor_witness_time_authority_root_compromise_replay.py`

主要数据结构：

- `IncidentAuthoritySnapshot`：独立事件签名授权快照；
- `RootKeyCompromiseEvent`：待验证的原始签名事件；
- `VerifiedRootKeyCompromiseEvent`：事件签名/证据摘要验证结果；
- `RootCompromiseImpactResult`：单条历史Token重评输出，保留事件digest、事故源证据digest、Bundle digest、policy revision、issuer fingerprint及既有CRL/OCSP决策。

核心接口：

- `verify_root_key_compromise_event(event, authority_snapshot=...)`：校验独立授权方pin、事件时间、原始事故证据摘要和签名。
- `evaluate_root_key_compromise_impact(event, authority_snapshot=..., trust_policy=..., adjudication=..., bundle_verification=...)`：每次重评时重新验证原始事件签名，再对一条已绑定历史证据做影响分类。

决策只表示本地重评建议：`NO_CHANGE`或`QUARANTINE_REQUIRED`。它不会把既有GOOD重写为REVOKED，也不会自动撤销Token；它只对可能/确定受影响的证据提出隔离要求并保存原因码。

## 6. 本地测试

测试文件：

`tests/test_spare_parts_provider_grant_floor_witness_time_authority_root_compromise_replay.py`

17项本地测试使用两个不同的临时RSA密钥域（受影响Root CA与独立Incident Authority）、TSA证书、签名CRL、nonce-bound OCSP request/response及REV-029内存Bundle，覆盖：

- 独立Incident Authority签名验证；
- 事故签名篡改、原始调查证据字节篡改；
- authority revision错配、疑似/确认时间上下界反转、记录时间早于确认边界、授权快照过期；
- 禁止Incident Authority复用受影响Root key；
- Token区间严格早于疑似失陷时间；
- Token区间跨越/接触失陷窗口；
- Token区间严格晚于确认失陷时间；
- 事件所指Root与历史issuer无关；
- Bundle未read-back、issuer摘要/历史policy错配；
- prior QUARANTINE状态保持隔离；
- 重评结果保留事件、事故证据和Bundle摘要。

测试中的事故证据是合成bytes，CA/授权证书和签名均由测试临时生成；不代表真实事件或外部授权流程。通过只表示该离线参考模型及本地时间边界分类逻辑通过。

## 7. 未实现与后续门禁

1. 没有接入真实独立Incident Authority、双人审批、HSM/KMS或签名证书链/撤销验证；
2. 没有把事件追加到持久化Root/Continuity Anchor、WORM或独立审计透明日志；
3. 没有批量扫描全量历史Token/Bundles、断点续跑、重评队列或重评完成率治理；
4. 没有持久化QUARANTINE、人工复核/批准、解除隔离或业务状态回滚；
5. 没有覆盖多级CA/交叉签名/中间CA失陷的路径图；当前只支持已存在的direct pinned issuer窄profile；
6. 没有自动决定历史签名密钥在失陷窗口之前的可信度，也不证明实际攻击开始时间；
7. REV-030仍需独立实现TrustPolicySnapshot修改、丢失、回滚与单调revision/外部Anchor检测。

**当前结论：** REV-018已完成本地合成验收，但不能视为生产事故治理能力。TAI-05整体仍IN_PROGRESS，REV-030未执行，R111-11继续BLOCKING。

## 8. REV-018最终验收记录

**最终CI验收：** [Knowledge Quality Run 46367410069](https://github.com/rexyll/cnc-knowledge/actions/runs/46367410069)，对应fixture修复提交`235375eb1711ddd6be42f3cb56ba570558d25c62`（实现提交`9a0345c68340e66b900a4feba5a7a801029bbeb3`）；两个必需Job success，REV-018专项17/17通过，全库1169 tests / 40 skipped，CH12 143 tests，strict knowledge lint 0 errors（22章、215 Markdown、706 links、262 entities、240 relationships、428 sources、837 citations）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。只代表本地合成验证，不是生产验证。

**失败透明：** 初始Run 46367289506的9个ERROR均由GOOD状态OCSP fixture遗漏`revocation_time=None`与`revocation_reason=None`参数引起；8项独立事件/时间边界测试通过。仅修复夹具后，Run 46367410069全部通过；失败运行保留。
