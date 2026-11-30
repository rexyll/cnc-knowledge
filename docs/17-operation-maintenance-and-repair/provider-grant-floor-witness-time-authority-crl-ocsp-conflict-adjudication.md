# Time Authority CRL/OCSP冲突裁决与隔离规则

**任务：** Round111-TAI-05 / REV-028  
**日期：** 2026-11-30  
**状态：** LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION（Knowledge Quality Run 46365709288通过）  
**关联知识实体：** KNOW-000063  
**关联验收矩阵：** ASSET-000109 / REV-028  
**依赖：** TAI-04 RFC 3161离线Token验证器、TAI-05 CRL/OCSP验证器与Evidence Bundle（REV-029）

## 1. 目标

当同一TSA签名者证书、同一个RFC 3161 Token时间区间和同一历史TrustPolicySnapshot下，CRL与OCSP都提供了撤销状态证据时，必须显式核对二者，不得静默挑选某一个来源作为“权威答案”。

本地裁决器只接收已经通过各自离线验证器的结果对象：

1. `verify_direct_complete_crl()` 返回的 `CRLVerificationResult`；
2. `verify_ocsp_evidence()` 返回的 `OCSPVerificationResult`；
3. `verify_revocation_evidence_bundle()` 返回的 `EvidenceBundleVerificationResult`，且其read-back必须成功。

它不解析DER、不重复检查签名、不访问网络，也不写入业务/Root账本。它只对验证结果做上下文绑定和冲突治理。

## 2. 必须一致的上下文

裁决前核对以下绑定关系：

- Token历史时间区间：CRL与OCSP的`lower/upper`必须完全一致；
- TSA signer证书SHA-256指纹一致；
- issuer证书SHA-256指纹一致；
- TrustPolicySnapshot的policy ID、revision和digest完全一致；
- Bundle policy ID/revision/digest与两份验证结果一致；
- 已通过读回验证的Bundle必须同时包含原始RFC 3161 request/token、TSA signer/issuer证书、TrustPolicySnapshot、`crl.der`、`ocsp_request.der`和`ocsp_response.der`；
- Bundle中CRL、OCSP request/response和TSA/issuer证书的SHA-256必须分别与两个验证结果中原始输入摘要相同。

任何时间窗口、信任快照、证书身份、原始证据摘要或Bundle集合不匹配，均输出`QUARANTINE_REQUIRED / EVIDENCE_CONTEXT_MISMATCH`，不能把不同Token、不同CA或不同policy下的两个状态拼在一起比较。

## 3. 裁决规则

| CRL状态 | OCSP状态 | 决策 | 原因 |
|---|---|---|---|
| GOOD | GOOD | GOOD | BOTH_SOURCES_GOOD |
| REVOKED | REVOKED且撤销时间/原因完全一致 | REVOKED | BOTH_SOURCES_REVOKED |
| GOOD | REVOKED | QUARANTINE_REQUIRED | CRL_OCSP_STATUS_CONFLICT |
| REVOKED | GOOD | QUARANTINE_REQUIRED | CRL_OCSP_STATUS_CONFLICT |
| INDETERMINATE | 任意 | QUARANTINE_REQUIRED | CRL_INDETERMINATE |
| 任意 | INDETERMINATE | QUARANTINE_REQUIRED | OCSP_INDETERMINATE |
| REVOKED | REVOKED但撤销时间或原因不同 | QUARANTINE_REQUIRED | REVOKED_METADATA_CONFLICT |
| 任意 | 任意，但Bundle未read-back、缺少原始证据或上下文不同 | QUARANTINE_REQUIRED | 对应Bundle/Context原因 |

不采用“OCSP优先于CRL”或“CRL优先于OCSP”的规则。GOOD只有在两份已验证证据同时给出GOOD、且上下文和原始字节都绑定时才能输出。REVOKED也要求双源一致。

### 3.1 为什么对双REVOKED采取严格元数据匹配

CRL可能同时包含`revocationDate`与`invalidityDate`，OCSP在当前接口中输出`revocationTime`。这些字段在不同PKI事件治理策略下可能不完全等价。当前本地profile尚未制定通用映射和裁决优先级，因此不推断两个时间“差不多”即可接受：只有CRL的`effective_revocation_time`与OCSP的`revocation_time`（UTC归一后）和reason都完全一致，才返回REVOKED；否则隔离。该规则偏保守，可能将合法但表示口径不同的证据送入人工复核，不应被解释为RFC对所有CRL/OCSP组合的普遍要求。

## 4. 返回值与调用方职责

新增模块：

`scripts/spare_parts_provider_grant_floor_witness_time_authority_conflict_adjudicator.py`

核心接口：

`adjudicate_crl_ocsp_evidence(crl_result, ocsp_result, bundle_verification=...)`

返回不可变`RevocationAdjudicationResult`，包括决策、原因码、CRL/OCSP各自状态、Token区间、TSA/issuer指纹、TrustPolicySnapshot ID/revision/digest、原始CRL/OCSP摘要、Bundle摘要、上下文不匹配字段及双方撤销时间/原因。

决策为`QUARANTINE_REQUIRED`时，调用方应停止将该TSA证书/Token标为GOOD，不得自动重取或覆盖证据。当前函数只返回隔离指令，不会更新ReferenceService、业务状态机、Root/Anchor或Provider journal；生产隔离事务与人工审批仍待单独实现。

## 5. 专项测试与本地边界

新增测试：

`tests/test_spare_parts_provider_grant_floor_witness_time_authority_conflict_adjudicator.py`

测试使用临时本地CA/TSA证书、签名CRL、nonce绑定OCSP request/response和内存Bundle，覆盖：

- CRL/OCSP双GOOD；
- CRL REVOKED / OCSP GOOD；
- CRL GOOD / OCSP REVOKED；
- 双REVOKED且时间/原因一致；
- 双REVOKED但撤销时间或原因不一致；
- CRL或OCSP任一INDETERMINATE；
- Token时间区间漂移、TrustPolicySnapshot revision漂移；
- 未完成Bundle read-back、缺失OCSP原始证据、Bundle摘要与来源验证结果不一致；
- 不支持的输入类型。

以上为临时本地证书与本地DER测试向量，不连接真实TSA、CDP/AIA、OCSP服务、外部PKI或Provider。通过仅表示这一窄profile的组合决策逻辑及字节绑定门禁通过，不是生产冲突裁决认证。

## 6. 未完成项

- 没有持久化QUARANTINE状态、隔离队列、人工复核/批准或审计事件；
- 没有对接TimeAuthorityReferenceService、Root/Continuity Anchor或ProviderAdapter；
- 没有通用X.509多级路径构建器、Responder独立撤销证据或真实TSA/PKI；
- 双REVOKED的`invalidityDate`与OCSP`revocationTime`差异仍采取保守隔离，不自动映射；
- REV-018 Root key compromise历史回溯和REV-030 TrustPolicySnapshot防回滚仍未完成。

**当前结论：** REV-028的本地裁决器实现不应改变CRL/OCSP任一单独验证器的状态；它只组合已经验证的结果，任何冲突或不确定性都必须隔离。TAI-05整体继续IN_PROGRESS，R111-11继续BLOCKING。
