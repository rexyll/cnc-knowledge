# Time Authority历史TrustPolicySnapshot防篡改与防回滚（REV-030）

**任务：** Round111-TAI-05 / REV-030  
**日期：** 2026-11-30  
**状态：** LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**关联实体：** KNOW-000063  
**关联矩阵：** ASSET-000109 / REV-030

## 1. 问题与边界

TrustPolicySnapshot自身的SHA-256只能确认当前拿到的字节与当前计算摘要一致；REV-029 Evidence Bundle的read-back只能确认调用方提供的读回映射与内存Bundle一致。这两者都无法独立证明：

- 某个历史revision是否被删除或替换；
- 版本序号是否被回退、重复或跳过；
- 旧快照是否被重新包装为当前快照；
- 历史记录前缀是否被截断；
- 记录链头是否被回滚到较旧的已签名版本。

REV-030增加一个本地离线的签名历史模型。其安全性依赖两项由调用方独立固定的输入：Policy History Authority公钥快照，以及最新的签名head checkpoint。记录存储/read-back本身不可信，必须逐条核验。

**明确不声称生产WORM或可信存储已经部署。** 当前模块不访问对象存储、数据库、HSM、KMS、透明日志或外部Anchor；不管理私钥；不会自动保存checkpoint。生产系统必须将authority pin和最新checkpoint保存在与历史快照存储隔离、具有防回滚保障的控制域。

## 2. 信任域分离

TrustPolicySnapshot中的CA trust anchors负责历史证书/CRL/OCSP验证，不应同时充当策略历史签名者。REV-030引入单独的PolicyHistoryAuthoritySnapshot：

- authority ID与revision；
- 生效时间范围；
- 明确固定的签名证书DER、证书SHA-256与SPKI SHA-256；
- 允许的签名算法；
- 确定性snapshot digest。

当前本地profile支持RSA PKCS#1 v1.5 + SHA-256或ECDSA + SHA-256。签名证书必须具有digitalSignature KeyUsage，签名时点必须同时落在AuthoritySnapshot与证书有效期内。签名公钥不能与任一TrustPolicySnapshot中的Root/issuer trust anchor公钥相同。

这只是显式pin的本地验证，不是通用多级X.509路径构建器；也未实现authority key rotation、双人审批、HSM保护、撤销检查或外部防回滚。

## 3. 历史记录结构

每个TrustPolicySnapshotHistoryRecord包含：

- policy ID及revision；
- Snapshot完整规范化JSON原始字节。快照内保留每个trust anchor的DER Base64、DER SHA-256、证书指纹、策略有效期、允许算法和最大CRL长度；
- 原始snapshot SHA-256；
- 前一条record digest；
- 记录时间；
- PolicyHistoryAuthority ID/revision/digest；
- 签名算法与独立Authority签名。

record签名payload绑定上述所有元数据和snapshot SHA-256。record digest为规范化签名payload与签名字节拼接后的SHA-256。后一个revision必须严格等于前一个revision+1，且previous_record_digest必须指向前一条记录。历史记录保持调用方提供的顺序，不对列表排序或“自动修复”。

当前允许首个登记revision不是1，例如可以从已批准的历史baseline revision 7开始。但该first_revision也必须写入独立checkpoint，防止攻击者截断早期记录后以中间版本冒充历史起点。

## 4. 独立head checkpoint

TrustPolicyHistoryAnchorCheckpoint由同一个独立PolicyHistoryAuthority签名，至少固定：

- policy ID；
- history first_revision；
- 最新head_revision；
- 最新record digest；
- 最新snapshot原始字节SHA-256；
- checkpoint创建时间；
- Authority ID/revision/snapshot digest；
- 签名算法与签名。

调用方必须从独立防回滚位置提供当前可信checkpoint。验证器将read-back历史链的first/head边界和摘要与该checkpoint精确对照：

- 当前head revision小于checkpoint：REVISION_ROLLBACK；
- 当前head相同但record/snapshot digest不同：ANCHOR_HEAD_MISMATCH；
- 历史起始revision大于checkpoint的first_revision：HISTORY_PREFIX_MISSING；
- revision重复、跳号、倒退或previous digest断裂：相应链错误；
- checkpoint签名或Authority pin不一致：隔离。

如果攻击者能同时回滚历史数据和checkpoint，且调用方从同一不可信存储读取两者，本地验证无法发现协同回滚。因此checkpoint必须通过外部控制域、离线签名清单、硬件保护单调计数器或经审批的独立透明日志等途径固定。上述生产机制本轮均未接入。

## 5. Read-back与恢复判定

核验接口：

\`verify_trust_policy_snapshot_history(records, readback_snapshots, trusted_checkpoint, authority_snapshot)\`

对每条历史记录执行：

1. 校验policy ID、revision、authority pin、记录时间和签名；
2. 解析UTF-8 canonical JSON，严格核对schema字段、Base64 DER、每个DER摘要、trust anchor指纹及TrustPolicySnapshot自身snapshot digest；
3. 重新生成规范化快照字节并要求与嵌入原始字节完全一致；
4. 读取同revision的外部read-back bytes，比较字节及SHA-256；
5. 校验revision单调连续、前序record digest完整；
6. 校验read-back revision集合与签名记录集合完全一致；
7. 用独立签名checkpoint比较历史first/head revision、head record digest及head snapshot digest。

任何异常均返回\`QUARANTINE_REQUIRED\`及具体status，不得自动接受旧快照、自动补造丢失revision或回写“修复后的”digest。只有完整历史链、所有快照精确读回、Authority签名和独立head checkpoint全部通过才返回\`ACCEPT / VERIFIED\`。

## 6. 状态码

| 状态 | 含义 | 处理 |
|---|---|---|
| VERIFIED | 全历史、读回、链及独立checkpoint一致 | ACCEPT |
| SNAPSHOT_MISSING | 某revision无读回快照 | QUARANTINE_REQUIRED |
| SNAPSHOT_MUTATED | 快照原始字节或摘要不同 | QUARANTINE_REQUIRED |
| SNAPSHOT_INVALID | 快照Schema、DER、指纹或内部digest不成立 | QUARANTINE_REQUIRED |
| HISTORY_PREFIX_MISSING | 历史起点晚于checkpoint固定的first_revision | QUARANTINE_REQUIRED |
| REVISION_ROLLBACK | 当前head revision低于checkpoint或revision倒退 | QUARANTINE_REQUIRED |
| REVISION_GAP / REVISION_DUPLICATE | revision不连续或重复 | QUARANTINE_REQUIRED |
| CHAIN_BROKEN | previous digest或policy lineage断裂 | QUARANTINE_REQUIRED |
| RECORD_SIGNATURE_INVALID | 历史记录签名失效 | QUARANTINE_REQUIRED |
| ANCHOR_SIGNATURE_INVALID | 独立checkpoint签名失效 | QUARANTINE_REQUIRED |
| ANCHOR_HEAD_MISMATCH | head record/snapshot digest与固定checkpoint不符 | QUARANTINE_REQUIRED |
| AUTHORITY_MISMATCH / AUTHORITY_KEY_REUSED | Authority pin不匹配或复用策略Root key | QUARANTINE_REQUIRED |
| TIME_ORDER_INVALID | 记录时间倒退或checkpoint早于head记录时间 | QUARANTINE_REQUIRED |

## 7. 实现与本地测试

- 模块：\`scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history.py\`
- 测试：\`tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history.py\`
- 本地fixture使用独立临时CA根和不同的Policy History Authority签名证书，构造3代连续TrustPolicySnapshot、canonical DER Base64和签名checkpoint。
- 20项测试覆盖完整历史接受、读回丢失/篡改/多余、内部snapshot digest篡改、非canonical JSON、记录签名篡改、历史head回滚、历史前缀截断、空历史、revision跳号/重复、前序摘要断裂、checkpoint head不一致/签名篡改、Authority revision错配、Authority复用policy Root以及时间顺序错误。

本地fixture的通过不证明外部checkpoint已被独立保存，不证明存储不可篡改，也不代表真实PKI或生产密钥治理验收。

## 8. 生产化待办

1. 将Authority私钥放入审批过的HSM/KMS，建立双人审批与密钥轮换/撤销流程；
2. 将每次签名record和head checkpoint追加写入与业务数据库隔离的WORM/透明日志；
3. 将最新checkpoint pin与单调generation存放在独立恢复域，演练跨区域备份恢复和灾难恢复；
4. 建立revision发布审批、回退禁止策略、历史快照永久留存和证据导出/读回SOP；
5. 将QUARANTINE_REQUIRED接入持久化业务隔离、人工复核、解除审批和审计追加链；
6. 执行真实多级PKI、Root轮换和故障恢复HIL/生产验收。

**结论：** REV-030本地模型提供独立Authority签名、哈希链、first/head checkpoint、revision单调性和精确read-back验证；实际防回滚强度最终取决于调用方是否独立保护最新checkpoint和Authority pin。

## 9. REV-030最终验收

**最终CI验收：** [Knowledge Quality Run 46395950546](https://github.com/rexyll/cnc-knowledge/actions/runs/46395950546)，head SHA `fbbb9e3d19654551033e3ba5a386edd5aaff85a3`；REV-030专项20/20通过，全库1189 tests / 40 skipped，CH12 143 tests，strict knowledge lint 0 errors（22章、216 Markdown、709内部链接、262实体、240关系、428来源、837章节来源引用）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。仅本地合成验证，NOT_PRODUCTION_VALIDATION。

**失败透明：** 初始Run 46395541646的18项测试失败，原因为测试fixture对revision 8/9将max_crl_bytes设置超出profile上限；修复后Run 46395726108仍有14项测试因遗漏SPKI helper定义而失败，另外6项通过。随后补充fixture上限和helper，最终Run 46395950546通过。两个失败运行保留。



## 10. 后续域外单调Witness

REV-030的checkpoint必须由调用方从历史SQLite回滚域之外固定。Round113-TAI-07为此定义专用[Time Authority Policy History独立单调Checkpoint Witness契约](./provider-grant-floor-witness-time-authority-policy-history-independent-checkpoint-witness.md)。该契约保存完整签名checkpoint，并为其配置独立于policy revision的monotonic sequence、前序record digest、双字段CAS和request idempotency。它不复用Provider Grant Floor migration attestation schema，也不把另一份本地SQLite伪装成独立Witness。当前只计划本地volatile reference fake和测试；远端强一致服务、独立管理/备份域和生产防回滚仍未部署。
