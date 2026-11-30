# Time Authority Provider Adapter契约与离线一致性测试

**任务：** Round111-TAI-03 / Adapter implementation slice  
**日期：** 2026-11-30  
**状态：** LOCAL_SYNTHETIC_TEST_SCOPE（适配器类型契约与本地测试；非供应商或生产验证）  
**资源：** ASSET-000107  
**关联：** ADR-111-003、ADR-111-004、ASSET-000103、ASSET-000106

## 1. 目标和边界

新增的 `scripts/spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_contract.py` 定义Provider适配层的公共类型、方法形状、响应完整性检查和恢复动作决策。它把真实Provider API的差异压在适配器实现内部，向TA orchestration暴露稳定的业务语义。

**本模块没有网络客户端、供应商SDK、RFC 3161 ASN.1/CMS解析器、签名验证实现或真实Token处理。** 新增测试中的token bytes显式为synthetic bytes，不是DER/CMS、不含签名。测试Adapter为进程内字典fixture，不具备持久性、隔离域或远端服务语义。

本轮证明的是类型/状态映射契约和fail-closed策略可执行，不证明真实Provider的C1/C2、权威NotAccepted、UTC、PKI、灾备或供应商合同承诺。

## 2. Adapter interface

### 2.1 ProviderOperationKey

每个请求必须固定以下字段：

| 字段 | 约束 | 用途 |
|---|---|---|
| provider_service_id | 非空受限标识 | 具体时间戳服务身份，不是厂商品牌 |
| provider_namespace | 非空受限标识 | operation ID唯一作用域 |
| tenant_id | 非空受限标识 | 防止跨租户请求/响应混淆 |
| provider_epoch | 正整数 | 服务操作账本/集群代际fencing |
| operation_id | 非空稳定标识 | 客户端提交前选定、不得因超时而更换 |
| request_digest | 小写SHA-256 | 绑定固定请求与上下文的canonical digest |
| profile_id / profile_revision | 版本固定 | 锁定TSA/Token策略和API映射 |

这组字段必须在首次网络提交前持久化。恢复调用不得在service、namespace、tenant、epoch、operation ID、digest或profile revision任一字段变化后沿用旧请求。

### 2.2 ProviderSubmission

`ProviderSubmission.build(key, request_bytes)`计算原始请求字节的SHA-256，并将字节和摘要绑定。独立的`request_digest`仍用于调用方的canonical业务上下文；`request_bytes_sha256`用于精确TSQ字节检查。两者不可互相替代。

适配器必须提交原始字节，不得重新序列化、规范化、修改nonce、messageImprint、policy或算法字段。任何修改都应由上层创建新的业务请求/operation ID。

### 2.3 ProviderAdapter Protocol

最小接口：

```python
class ProviderAdapter(Protocol):
    capability: ProviderCapability
    def submit(self, submission: ProviderSubmission) -> bytes: ...
    def lookup(self, key: ProviderOperationKey) -> ProviderLookupResult: ...
```

真实适配器可以使用REST、gRPC、专有SDK或RFC 3161网络接口，但必须把具体服务端错误映射到明确定义的operation状态。协议层HTTP状态本身不是operation状态。

## 3. Lookup response normalization

仅接受以下显式操作状态：`NOT_ACCEPTED`、`ACCEPTED`、`PROCESSING`、`ISSUED`、`REJECTED_FINAL`。未知值默认映射为`UNKNOWN`。因此普通HTTP 404、`NOT_FOUND`、缓存未命中、超时或认证失败都不能变成`NOT_ACCEPTED`。

收到响应后必须先核对完整ProviderOperationKey。service、tenant/namespace或provider epoch不一致时立即抛出fencing/contract error，不能读Token，也不能触发重试。

### 3.1 ISSUED

必须同时返回非空、未修改的Token bytes，且不得同时携带NOT_ACCEPTED proof。缺失Token或响应自相矛盾时将状态降为UNKNOWN。更上层的Token verifier还需独立完成ASN.1/CMS、messageImprint、nonce、TSA policy、signer certificate、signature、CRL/OCSP和时间策略校验；本适配器只验证封套绑定和字节是否存在。

### 3.2 NOT_ACCEPTED

仅当以下条件全部满足才被标记为`authoritative_not_accepted=true`：
- proof绑定完整、完全相同的service/namespace/tenant/epoch/operation ID/request digest/profile key；
- consistency level明确为LINEARIZABLE；
- 包含ledger revision、非空proof payload与signature；
- 调用方提供独立的`verify_not_accepted(proof)`并验证成功。

缺少verifier、签名错误、proof字段缺失、弱一致/最终一致读、跨epoch、不同租户或不同摘要时，一律归一为UNKNOWN。模块不内置任何假定的密码算法或供应商签名格式。

### 3.3 ACCEPTED / PROCESSING / UNKNOWN / REJECTED_FINAL

这些状态不得携带Token bytes或NotAccepted proof。ACCEPTED/PROCESSING只可查询/轮询同一operation；UNKNOWN保持未决；REJECTED_FINAL禁止相同操作自动重试，应由上层业务策略决定是否产生全新请求。

## 4. Recovery action matrix

| Capability | Lookup assessment | Action | 约束 |
|---|---|---|---|
| C1 | ISSUED | RETRIEVE_TOKEN | 精确回取同一Token bytes |
| C1 | ACCEPTED/PROCESSING | POLL_SAME_OPERATION | 不改变operation ID |
| C1 | NOT_ACCEPTED/UNKNOWN | RETRY_SAME_ID_EXACT_BYTES | 仅依赖经合同和实测验证的C1原生幂等；键与请求字节必须完全不变 |
| C2 | ISSUED | RETRIEVE_TOKEN | 精确回取同一Token bytes |
| C2 | ACCEPTED/PROCESSING | POLL_SAME_OPERATION | 只查询原稳定ID |
| C2 | 具有有效权威proof的NOT_ACCEPTED | RETRY_SAME_ID_EXACT_BYTES | 同namespace/epoch强一致证明后，原ID原字节提交 |
| C2 | UNKNOWN/无效NOT_ACCEPTED proof | KEEP_OUTCOME_UNKNOWN | 不得以404、缓存未命中或弱一致NotFound重发 |
| C3 | 所有未决恢复状态 | KEEP_OUTCOME_UNKNOWN | 不自动重发，不伪造operation handle |

C1相同ID/相同请求的重放安全性本身就是C1供应商合同和故障注入的核心前提；本地测试不能建立该远端事实。C2没有原生幂等承诺时，只能在权威NotAccepted证明后用相同ID/字节重新提交。

## 5. Automated tests and coverage

新增测试文件`tests/test_spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_contract.py`覆盖：
- operation key完整性、tenant/namespace/epoch与profile约束；
- 原始request bytes摘要固定和篡改拒绝；
- Protocol结构化契约；
- 本地C1 fake同ID同字节重放和异字节冲突；
- 普通404、NOT_FOUND、CACHE_MISS统一降级为UNKNOWN；
- 跨service/tenant/epoch响应拒绝；
- C2线性一致NotAccepted proof、错误签名、错误摘要、弱一致、缺失verifier等失败路径；
- ISSUED必须携带非空token bytes，非终态携带token时降级；
- C1/C2/C3恢复动作矩阵和strict-profile能力门禁。

对应ASSET-000107 / ADP-001～ADP-027为本地适配器契约及集成场景。ADP-001～ADP-022由Knowledge Quality Run 46345651389通过；扩展后的27项（含ReferenceService Protocol注入、C2缺proof fail-closed、C1 UNKNOWN同key重放、C3 no-resubmit和本地request/tenant fencing）由Run 46346792653通过。全部标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不能用于供应商准入或strict-profile生产批准。

## 6. ReferenceService Protocol注入与本地合成桥接

新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_local.py`，实现`SyntheticSQLiteProviderAdapter`。`TimeAuthorityReferenceService`的`advance/_send/recover`现在通过`ProviderAdapter`结构协议执行`operation_key_for()`、`submit(ProviderSubmission)`、`lookup(ProviderOperationKey)`与`verify_not_accepted()`；旧的SyntheticTimeStampProvider入参在服务边界自动包装，从而保持既有调用入口和journal schema兼容。

### 6.1 操作身份绑定

ProviderOperationKey增加`client_request_id`作为TA本地相关键。Local Adapter从SQLite journal解析原记录，并验证service ID、namespace、tenant、provider epoch、operation ID、request digest、profile revision与原始request bytes。键或字节不一致时在触达底层Provider前拒绝。

### 6.2 C1/C2/C3状态机集成

- C1：ISSUED时回取原Token；UNKNOWN允许仅对相同operation key和原始请求字节执行幂等重放；不改变ID、namespace、epoch或profile。
- C2：只有完整key绑定且由`verify_not_accepted()`验证通过的NOT_ACCEPTED proof才允许相同ID/字节重新提交；缺失/无效proof归一为UNKNOWN并保持SUBMISSION_UNKNOWN。
- C3：恢复不执行lookup、不自动重发；丢失响应后保持OUTCOME_UNKNOWN，继续禁止第二次POST。

### 6.3 本地NotAccepted proof的边界

Local Adapter为覆盖C2代码分支生成带`LOCAL-SYNTHETIC-PROOF-NOT-CRYPTOGRAPHIC`固定标记的fixture proof；verifier只比较完整key、payload、revision和fixture marker。它不是签名、不是密码学可信证明、不是外部Provider的一致性证据，也不证明独立故障域。生产Adapter必须实现供应商/协议专属、经独立审查的proof验证，不能复用该marker。

### 6.4 集成测试与验收

新增ReferenceService集成用例：Protocol实例端到端C1响应丢失恢复、C2缺少NOT_ACCEPTED proof时零提交、C1 UNKNOWN时同key重放、journal request bytes与tenant key漂移拦截；现有C1/C2/C3状态机、并发、重启和归档测试也统一经Adapter桥接执行。ASSET-000107扩展至ADP-001～ADP-027共27项。

[Knowledge Quality Run 46346792653](https://github.com/rexyll/cnc-knowledge/actions/runs/46346792653)两个必需Job均success：全库1034测试/40环境skip，Adapter集成测试包含于全库测试，CH12 143项通过，strict lint 0 errors（210 Markdown / 690 links）；CH17离线模拟30项/0失败，无外部连接/业务写入。

**边界：** 这些结果只证明本地合成Adapter桥接和TA状态机回归。无真实Provider、网络、RFC 3161 DER/CMS、签名/证书/撤销/UTC校验或供应商故障域验证；R111-11仍BLOCKING，ADR-111-002/003/004仍PROPOSED / NOT APPROVED。


## 7. Time Evidence Verifier隔离

Time Authority coordinator现通过`TimeEvidenceVerifier`验证Provider返回的原始Token bytes，不再直接绑定`_verify_synthetic_token()`。Verifier接口接收完整的本地请求记录和未修改Token字节；签发归档前验证、证据读取时复验均调用同一注入Verifier。仅当Verifier显式返回布尔值`True`才允许内容寻址归档和read-back；返回`False`、`None`或抛出异常均为验证失败。验证异常或无效字节会将请求隔离为`QUARANTINED`，不得写入Token归档或标记`TOKEN_DURABLE`。

默认`SyntheticTimeEvidenceVerifier`仅为离线回归兼容，显式声明`local_only=True`，只识别项目本地合成JSON Token；它不是RFC 3161验证器，不解析ASN.1/CMS，不验证签名、证书链、撤销状态、可信UTC或Accuracy。

`ProviderAdapter`现在必须显式声明布尔值`local_only`。当Verifier为local-only时，非本地ProviderAdapter在任何提交窗口状态变更、lookup或submit之前被拒绝；测试覆盖advance和recover两条路径。将来生产Adapter必须配套独立审查的非local verifier；本次未实现该Verifier，也未开放真实Provider接入。


本地结构测试夹具也必须显式声明`local_only=True`。验证器返回值采用严格正向确认：只有布尔单例`True`通过，`False`或`None`均拒绝，避免“未给出否定”被误解为验证成功。

读取端的`get_time_evidence()`同样使用注入的Verifier复验归档原始字节，并且在验证成功前不向调用方返回证据；这避免服务写入路径和证据读取路径采用不同Token格式假设。


### 切片三本地验收（2026-11-30）

[Knowledge Quality Run 46348282179](https://github.com/rexyll/cnc-knowledge/actions/runs/46348282179)在最终提交`b999c64f06ebe79fea94152d43d81a3dd3c2c4fb`上通过：全库1039 tests/40 skipped；CH12 143 tests通过；知识lint 0 errors/5 warnings；CH17离线合成检查30项、0失败、无外部连接和业务写入。ASSET-000107扩展至ADP-001～ADP-032，全部标记`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。这只证明本地接口和夹具行为，不证明真实Provider、RFC 3161密码学、UTC或生产服务能力。
