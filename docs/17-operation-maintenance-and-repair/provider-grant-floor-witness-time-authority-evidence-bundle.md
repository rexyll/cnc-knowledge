# Time Authority证据Bundle：原始DER绑定与读回完整性

**任务：** Round111-TAI-05 / REV-029  
**日期：** 2026-11-30  
**状态：** LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**关联知识实体：** KNOW-000063  
**关联资源：** ASSET-000109（REV-029）；ASSET-000110（Bundle manifest模板）

## 1. 目标与职责边界

本专题定义一份可确定性重建的证据Bundle，把RFC 3161原始请求/Token、TSA签名者证书、issuer证书、历史信任策略快照及CRL/OCSP证据绑定到同一份清单中，并提供独立读回（read-back）逐字节校验。

该模块位于TAI-04 RFC 3161结构/签名验证器与TAI-05 CRL/OCSP验证器之后。它只负责**原始证据封装与完整性绑定**，不重新判断Token签名、证书路径、CRL/OCSP状态或可信UTC，也不改变现有验证器的结论。输入必须来自上游验证流程保留的原始字节；禁止用解析后重新编码的对象替换原始DER/CMS。

本切片只实现纯Python内存对象和调用方提供的读回字节映射：不访问文件系统、对象存储、数据库、网络、外部TSA/Provider或PKI端点，不执行持久化、加密或生产隔离操作。函数返回成功只代表本地给定字节与给定读回字节相同。

## 2. Bundle内容与约束

必需Artifact：

| 文件名 | 内容 | 本地大小上限 |
|---|---|---:|
| timestamp_request.der | 原始RFC 3161 TimeStampReq DER | 64 KiB |
| timestamp_token.der | 原始TimeStampToken CMS/DER | 4 MiB |
| tsa_signer_certificate.der | TSA签名者证书DER | 1 MiB |
| issuer_certificate.der | 直接issuer/信任锚证书DER | 1 MiB |
| trust_policy_snapshot.json | 规范化历史TrustPolicySnapshot，包含信任锚DER的Base64及指纹 | 24 MiB |

撤销状态证据至少提供一种：

- crl.der：原始CRL DER；或
- ocsp_request.der 与 ocsp_response.der：必须成对提供的原始OCSP请求/响应DER。

允许CRL与完整OCSP请求/响应同时存在，以保留两种证据供后续一致性裁决；Bundle构建器不在本阶段判定二者是否一致。单项大小上限及40 MiB总上限在构建和验证时重复检查。Artifact名称固定、不能重复；清单按文件名ASCII字典序保存。

## 3. 摘要与确定性清单

每个Artifact记录固定的name、media_type、size_bytes、原始字节的SHA-256和不可变bytes对象。策略快照使用UTF-8 JSON、键排序、无多余空白的规范化序列化；除policy ID/revision和生效区间外，还写入实际信任锚DER的Base64、每个信任锚的SHA-256、允许的签名摘要算法、CRL大小上限及原快照摘要。

Bundle摘要按以下步骤计算：

1. 对每份原始Artifact字节计算 SHA256(raw_bytes)。
2. 建立版本化Manifest，包含Bundle ID、schema版本、policy ID/revision/digest，以及按名称排序的Artifact名称、媒体类型、字节数和SHA-256。
3. 对Manifest执行UTF-8、键排序、紧凑JSON序列化，再计算 SHA256(canonical_manifest_bytes)。

Bundle摘要不是数字签名，也不是独立信任锚。它只能帮助检测字节或清单相对于受保护期望值的变化；若攻击者能够同时替换证据、清单和摘要，仍可重新计算摘要。因此生产系统必须把Manifest摘要锚定到独立权限域、追加式审计链或经过批准的不可变存储中，不能只把摘要与证据放在同一个可改写位置。

## 4. 读回验证与失败处理

verify_revocation_evidence_bundle()接收Bundle、调用方从目标存储读回的 name -> bytes 映射，以及当前用于复验的不可变TrustPolicySnapshot。函数检查：

- schema版本、Bundle ID、policy ID/revision/digest及Artifact集合是否合法；
- Artifact名称无重复、顺序规范、媒体类型与文件名匹配；
- 每份内嵌原始字节的类型、大小、SHA-256与清单一致；
- policy快照Artifact与调用方提供的TrustPolicySnapshot规范化字节完全一致；
- read-back集合与Manifest名称集合完全相同，不多不少；
- 每个read-back对象的大小、SHA-256和原始字节均与内嵌对象逐字节一致；
- Bundle摘要可由当前Manifest确定性重算并匹配。

任何缺失、额外、错配、摘要不符、字节不符、策略快照漂移或结构异常均抛出TimeAuthorityIntegrityError。上层必须按QUARANTINE_REQUIRED处理，不得自动选取另一份证据、覆盖旧摘要或在校验失败后继续向调用方返回GOOD。当前纯函数不连接Time Authority账本，也不负责写入隔离状态；实际持久化隔离仍是后续集成工作。

## 5. 实现与测试

- 实现：scripts/spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle.py。
- 测试：tests/test_spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle.py。
- CSV：resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-evidence-bundle-manifest-template.csv。
- API：build_revocation_evidence_bundle()构建不可变内存Bundle；verify_revocation_evidence_bundle()校验Manifest、策略快照和调用方提供的读回字节。模块没有路径参数、网络客户端、存储驱动或写文件代码。
- 本地专项测试共21项，覆盖CRL-only、OCSP-only、双证据Bundle、确定性排序与摘要、撤销证据缺失、OCSP请求/响应不成对、空/可变字节、大小限制、policy错配、read-back缺失/额外/改写、内嵌字节篡改、Manifest摘要篡改、重复名称、非规范顺序和策略快照字节漂移。
- **仓库CI验收：** [Knowledge Quality Run 46364537301](https://github.com/rexyll/cnc-knowledge/actions/runs/46364537301)，对应代码提交`46863bc5a084870bc2e84fa1996fd3734e32ca5f`；两个必需Job成功，21项Bundle测试通过，全库1137 tests / 40 skipped，CH12 143 tests通过，strict knowledge lint 0 errors（22章、213 Markdown、701 links、262 entities、240 relationships、428 sources、837 chapter citations）。CH17离线模拟30/0失败、business_test_status=NOT_RUN、external_connections=NO、writes=NO。

这些是本地合成输入上的单元测试，不是持久化存储读回、真实DER解析、真实CA/TSA、真实CRL/OCSP签发、WORM或生产PKI验证。REV-029只在LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION范围内通过。

## 6. 未实现与后续门禁

1. **持久化归档：** 尚未实现目录/对象存储/数据库适配器、事务写入、fsync、原子rename、内容寻址对象、版本ID和容量/保留策略。
2. **独立防篡改：** 尚无WORM/Object Lock、独立密钥签名、外部透明日志、独立Anchor或跨故障域审计副本；单独SHA-256不提供真实性和不可否认性。
3. **冲突裁决：** REV-028未实现。CRL与OCSP对相同时段状态矛盾时，未来应保留两份原始证据、policy上下文和来源时间，输出QUARANTINE/INDETERMINATE，不在本模块中指定谁优先。
4. **Root key compromise：** REV-018未实现。需要带可信证据的失陷有效时间、授权事件来源、历史影响范围和追加式重评记录，不能由本地Bundle摘要推断。
5. **策略快照防回滚：** REV-030未实现。当前Bundle绑定TrustPolicySnapshot的内容摘要，但没有独立单调revision见证、历史快照外部存证、删除检测或回滚恢复流程。
6. **业务集成：** 尚未接入TimeAuthorityReferenceService、ProviderAdapter、Root/Continuity Anchor、生产密钥管理或真实TSA服务。

**当前结论：** 本地内存Bundle与逐字节read-back校验切片可用于验证证据清单构造和完整性检查路径；不代表已建立可靠的持久化证据保管链。TAI-05继续IN_PROGRESS，REV-018、REV-028和REV-030仍未执行；R111-11仍BLOCKING，ADR-111-002/003/004仍PROPOSED / NOT APPROVED。
