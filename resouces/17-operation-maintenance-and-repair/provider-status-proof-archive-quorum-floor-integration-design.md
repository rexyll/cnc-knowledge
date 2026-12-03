# Provider Status Proof Archive独立Quorum与External Floor集成设计

**阶段：** Round148-TAI-43 Phase D3D-B Design Gate  
**状态：** D3D-B1 IMPLEMENTED / LOCAL_SYNTHETIC_TEST_PASS；D3D-B2～B5 DESIGN / NOT_IMPLEMENTED  
**前置：** D3D-A Scoped Archive Head Witness；D3C signed content-addressed archive  
**范围：** CH17本地合成协议设计；不代表生产quorum、外部单调服务或WORM已部署。

## 1. 设计结论

D3D-B不能直接复用现有Root/Continuity quorum certificate和Root-of-Roots External Floor类型来证明archive head。检查现有实现后，确认：

1. RootContinuityQuorumMembership与verify_quorum_certificate验证的是固定Root/Continuity checkpoint schema；checkpoint必须包含Root commit与Continuity entry的对应位置、摘要和前驱。
2. build_root_continuity_checkpoint要求从实际Root与Continuity对象读取完整链、校验二者完全对齐，并拒绝Root backlog。
3. InMemoryRootOfRootsService._verify_request_certificate只接受上述RootContinuity quorum certificate，并要求namespace/generation与请求一致。
4. RootOfRootsExternalFloor由Root-of-Roots record派生，字段是external_sequence、record_digest、checkpoint_position、checkpoint_digest；RootOfRootsExternalFloorAuthority还要求有效Root-of-Roots签名来源receipt。
5. D3C archive manifest的内容是archive batch、generation、manifest predecessor、object predecessor、Provider/account/Authority/lookup contract scope、archive signer、PinSet history/checkpoint、retention policy和proof records；其语义不是Root commit或Continuity entry。

因此，禁止以下做法：把manifest digest伪装成root_commit_digest；把object SHA-256伪装成continuity_entry_digest；复用RootContinuity quorum member vote；将RootOfRootsExternalFloor四字段直接映射成archive head；在Root/Continuity namespace内存放archive head但不区分checkpoint kind。

**决定：** D3D-B引入archive专用typed checkpoint、domain-separated quorum certificate和archive专用External Floor类型；Root-of-Roots服务需要以向后兼容的typed-checkpoint扩展承载新checkpoint kind。旧Root/Continuity v1路径保持原样，不迁移、不改变既有签名域。

## 2. 目标信任链

D3C immutable manifest/object  
→ D3C StatusProofArchiveVerifier  
→ D3D-A StatusProofArchiveHeadWitness（local reference / candidate CAS）  
→ D3D-B ArchiveHeadCheckpoint（typed, scope-bound）  
→ Archive-specific 3-of-5 quorum certificate  
→ Root-of-Roots typed checkpoint record（new checkpoint_kind）  
→ Archive External Floor Authority（typed archive floor receipt）  
→ Caller out-of-band minimum archive floor

以上是目标契约顺序，不是当前已实现部署拓扑。D3D-A Witness不能因为本地CAS成功就宣称quorum提交成功；archive publisher只有在quorum record与External Floor均确认后才可报告externally witnessed。

## 3. Typed Archive Head Checkpoint

新增不可与Root/Continuity checkpoint混淆的独立类型：

- checkpoint_kind = STATUS_PROOF_ARCHIVE_HEAD
- format = status-proof-archive-head-checkpoint/v1
- provider_id、provider_account_id、authority_id、lookup_contract_id、archive_id
- generation
- manifest_digest、object_sha256
- previous_manifest_digest、previous_object_sha256
- pinset_checkpoint.sequence、pinset_checkpoint.digest
- archive_signer_id、archive_signer_public_key_sha256
- retention_policy_digest
- membership_id、membership_epoch
- previous_archive_checkpoint_digest

Checkpoint必须从D3C verifier已验证的manifest envelope派生，不能从调用方自由拼装。所有digest均为小写64位SHA-256 hex。canonicalization使用JCS；checkpoint digest使用独立domain separator。Provider scope和archive_id进入签名体，禁止跨archive重放。

## 4. Archive专用Quorum

新增独立的StatusProofArchiveHeadQuorumMembership，不接受RootContinuityQuorumMembership实例：

- 固定membership_id、membership_epoch、成员ID、成员Ed25519公钥指纹和threshold。
- 首版参考策略为3-of-5；threshold必须满足多数交集要求，成员集合至少5个，成员ID唯一且公钥指纹唯一。
- vote签名域固定为MCA/CH17/STATUS-PROOF-ARCHIVE-HEAD/VOTE/v1，签名内容绑定membership、epoch、checkpoint kind、checkpoint digest和member ID。
- quorum certificate验证重复成员、非成员、错误epoch、签名错误、投票排序、threshold不足和checkpoint digest不匹配。
- 成员投票日志使用独立namespace和独立数据库文件；不得与Root/Continuity投票日志、request ID、nonce或membership epoch共享。
- 参考实现的多份SQLite文件只模拟成员隔离，不构成真正独立主机、管理员或故障域。

## 5. Root-of-Roots typed checkpoint扩展

现有Root-of-Roots v1继续只接受Root/Continuity quorum certificate。新增显式typed接口与record format v2：

- 请求必须显式携带checkpoint_kind，只允许已注册的typed verifier处理。
- ROOT_CONTINUITY仍路由至现有verify_quorum_certificate；其规范化字段、签名域和wire format不得改变。
- STATUS_PROOF_ARCHIVE_HEAD路由至archive专用quorum verifier，并要求archive namespace、archive_id和Provider scope全部匹配。
- v2 record将checkpoint kind、typed checkpoint digest、membership ID/epoch、前驱record digest、request ID/digest绑定在Root-of-Roots签名receipt内。
- unknown checkpoint kind、namespace-kind冲突、旧v1 receipt伪装v2、不同archive scope复用同一request ID均fail-closed。
- typed checkpoint API不允许通过通用Mapping绕过具体类型校验；每个kind注册独立schema、digest domain和certificate verifier。

## 6. Archive External Floor类型

不复用RootOfRootsExternalFloor。新增StatusProofArchiveExternalFloor：

- external_sequence
- archive_generation
- manifest_digest
- object_sha256
- archive_checkpoint_digest
- root_record_digest

Floor Authority固定自己的service ID/epoch/cluster/key/trust revision，并固定Root-of-Roots typed service trust pin及archive quorum membership pin。receipt绑定archive scope、checkpoint kind、nonce、request ID/digest、floor完整字段和Root-of-Roots来源receipt digest。

初始化只能使用expected-absent和全零floor；推进必须同时满足external_sequence+1、archive_generation+1、manifest predecessor精确匹配、object predecessor精确匹配及archive checkpoint前驱匹配。Floor只能由已验签的Root-of-Roots typed record推进，不能仅凭调用方传入manifest/object digest推进。

调用方仍须提供独立保存的minimum_archive_floor。从同一SQLite数据库、同一备份、同一主机snapshot或同一服务response临时学习的floor不具备域外防回滚效力。

## 7. Publication Coordinator顺序

1. 读取并验签archive External Floor，校验调用方out-of-band minimum floor。
2. 执行D3C完整manifest/proof/PinSet链验证，读取当前D3D-A head，并校验archive scope。
3. 从manifest派生typed Archive Head Checkpoint，确认generation严格+1及两个predecessor均精确匹配。
4. 获取独立archive membership的quorum votes，构造并本地完整验签certificate。
5. 使用稳定request ID/digest向Root-of-Roots typed API提交checkpoint；禁止使用Root/Continuity namespace或request ID。
6. 验证Root-of-Roots v2 typed signed receipt及quorum certificate。
7. 使用Root-of-Roots typed receipt向archive External Floor Authority执行CAS。
8. 验证External Floor签名receipt与新floor；只有此时才报告EXTERNALLY_WITNESSED。
9. Root-of-Roots或Floor响应丢失时，按原request ID/digest调用GetRequest；不生成新mutation ID、不盲目重发。
10. Root service已前进但External Floor滞后时，按sequence读取每个typed record逐条验证并catch-up；禁止跳跃。
11. 若D3D-A local head领先于external floor，标记LOCAL_HEAD_AHEAD并进入受控恢复/重建流程；不得自动将本地head提升为外部可信floor。
12. 对象已写入但quorum/floor提交失败时允许留下不可引用orphan object；不得自动删除或GC。

## 8. 故障与恢复矩阵草案

| 场景 | 预期行为 |
|---|---|
| Root/Continuity quorum certificate误用于archive kind | 拒绝，checkpoint kind/domain mismatch |
| Archive certificate被Root/Continuity namespace提交 | 拒绝，namespace-kind mismatch |
| 3-of-5票数不足、重复成员或成员epoch过期 | 拒绝，floor不变 |
| 同generation不同manifest/object digest | 拒绝分叉 |
| generation跳跃或前驱不匹配 | 拒绝，不允许catch-up跳步 |
| Root-of-Roots typed receipt响应丢失 | 原request ID/digest GetRequest恢复 |
| External Floor CAS响应丢失 | 原request ID/digest GetRequest恢复 |
| Root-of-Roots领先External Floor多代 | 逐条GetRecord、验签、验证archive chain并逐代推进 |
| D3D-A本地SQLite与外部floor共同回滚 | 必须由调用方域外minimum floor检测；若无域外floor则无法声称检测成功 |
| trust pin或membership epoch改变 | 仅接受显式签名更新链；否则fail-closed |
| 对象写入成功但quorum失败 | 留存orphan object；不GC、不删除源proof |

## 9. 实施切片与门禁

- D3D-B1：ArchiveHeadCheckpoint与独立3-of-5 quorum certificate；不改动Root/Continuity v1。
- D3D-B2：Root-of-Roots typed checkpoint kind/record v2，保留v1兼容回归。
- D3D-B3：StatusProofArchiveExternalFloor typed protocol、签名receipt、CAS、GetRequest和逐代catch-up。
- D3D-B4：D3D-A/D3C Coordinator集成；unknown-outcome恢复、local-head-ahead、orphan object处理。
- D3D-B5：负向namespace隔离、错误证书类型、分叉/回滚、并发、重启、响应丢失、membership轮换和floor rollback测试。

所有切片先实现本地合成reference，再执行完整Knowledge Quality CI。只有全部必需Job、CH12、CH17 fixture/offline、strict lint通过后标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。任何阶段均不得标记为生产防回滚或生产quorum已部署。

## 10. 不在本阶段承诺

真正跨主机线性一致性、独立管理员与签名/备份故障域、生产HSM/KMS、远程PKI/mTLS/RBAC、WORM/Object Lock、法律保留、灾备演练、生产容量/故障注入和外部minimum floor运营流程均需独立设计、审批与实测。SQLite/member replica和本地fake只证明合成契约与单机事务行为。


## 11. D3D-B1实施记录

已实现独立ArchiveHeadCheckpoint、固定5成员/3票StatusProofArchiveHeadQuorumMembership、domain-separated Ed25519 vote/certificate及SQLite单成员持久投票参考。实现由D3C verifier调用verify_chain并读取immutable store对象派生checkpoint，绑定archive_id和Provider scope；RootContinuityQuorumMembership不能传入archive quorum API。16项专项测试通过Knowledge Quality Run 47120352615（head 843349426899be2b02f876441ec9a6c41ceb05b9）：1988 tests / 41 skipped，两个必需Job success，CH12 success，fixture 0 errors / 5 warnings，offline 30/30，strict lint 0 errors。

D3D-B2 Root-of-Roots typed checkpoint kind/record v2、B3 Archive External Floor typed Authority、B4 publication coordinator/catch-up、B5故障/并发/恢复扩展仍未实施。


## 12. D3D-B2 Root-of-Roots Typed Checkpoint / Record v2实现记录

已在 scripts/spare_parts_provider_grant_floor_witness_root_of_roots_typed.py 提供本地typed v2参考服务，独立定义ROOT_CONTINUITY与STATUS_PROOF_ARCHIVE_HEAD路由、request/record/receipt v2、checkpoint-kind registry、archive membership registry、namespace kind/archive scope pin、request ID/digest幂等、CAS、GetHead/GetRequest/GetRecord nonce-bound签名receipt。Root/Continuity路径仍调用既有verify_quorum_certificate；Archive路径只调用D3D-B1 verify_archive_head_quorum_certificate，拒绝跨类型复用。

本轮额外强化typed record chain：非genesis记录必须同时具有非零previous checkpoint/record digest，且Archive checkpoint内的previous_archive_checkpoint_digest必须与typed record previous_checkpoint_digest一致；receipt outcome按operation精确约束，避免有效签名也可表达非法操作结果。

- **代码：** scripts/spare_parts_provider_grant_floor_witness_root_of_roots_typed.py
- **测试：** tests/test_spare_parts_provider_root_of_roots_typed.py；本轮新增3项前驱/receipt语义测试，专项方法共15项；Knowledge Quality Run 47129071534 completed/success，2005 tests / 41 skipped，CH12 143 tests success，CH17 fixture 0 errors / 5 warnings，离线模拟30/30、failed=0，strict lint 0 errors。
- **矩阵：** resouces/17-operation-maintenance-and-repair/provider-status-proof-archive-root-of-roots-typed-v2-v1.csv；ASSET-000157；BTR-001～BTR-015。
- **限制：** 当前仅InMemoryRootOfRootsTypedService，local_reference_only=true、cross_node_supported=false、rollback_resistant=false；没有持久化服务端journal、远端线性一致CAS或生产服务身份故障域。
- **下一阶段：** D3D-B3 StatusProofArchiveExternalFloor typed authority与独立floor receipt/CAS/GetRequest/逐代catch-up；之后再做B4 coordinator与B5恢复矩阵。


## 13. D3D-B3 Archive External Floor typed Authority设计门禁

B3独立新增StatusProofArchiveExternalFloor，不复用RootOfRootsExternalFloor四字段。archive floor固定external_sequence、archive_generation、manifest_digest、object_sha256、archive_checkpoint_digest、root_record_digest六字段；推进必须同时验证external sequence、archive generation、manifest/object双前驱、Archive checkpoint前驱及Root typed record前驱。Authority trust pin同时固定Root-of-Roots typed service、archive quorum membership ID/epoch/digest、Provider/account/authority/lookup contract/archive scope与namespace。

Mutation只接受D3D-B2 STATUS_PROOF_ARCHIVE_HEAD typed v2 COMMITTED receipt；拒绝Root/Continuity v1 receipt、错误kind、跨archive scope、membership drift和伪造record mapping。签名receipt绑定source typed receipt/record digest、request ID/digest、nonce、完整六字段floor。GetRequest使用原request ID/digest与新nonce恢复；catch-up逐条GetRecord并逐代推进；caller仍须提供域外minimum archive floor。

B3实施切片：A schema/trust pin/typed receipt verifier；B SQLite本地reference与六字段CAS/journal；C GetFloor/GetRequest/GetRecord与catch-up；D安全负向/并发/回滚测试；E资源登记和CI。当前仅设计门禁，NOT IMPLEMENTED。

## 14. B3-C2 catch-up recovery and B3-C3 independent minimum comparison

B3-C2在逐代catch-up验证器基础上补充断点续追语义：调用方只有在前一轮catch-up完整验证成功并持久化floor后，才能以该中间floor作为下一轮starting floor；后续请求必须从下一external_sequence开始，不能重复应用已完成记录或跳过剩余记录。新增测试覆盖从中间floor恢复、head nonce错误、record nonce错误及head低于starting floor。验证器仍为纯验证逻辑，不负责持久化或CAS。

B3-C3新增`compare_archive_external_floor_to_minimum(observed_floor, minimum_floor)`，minimum_floor必须由调用方从独立信任域提供，不能从被检查的SQLite数据库、同一备份/快照或当前Authority响应中学习。比较结果严格区分：
- `OBSERVED_FLOOR_BELOW_OUT_OF_BAND_MINIMUM`：观察值低于域外minimum，拒绝回滚。
- `FLOOR_FORK_AT_OUT_OF_BAND_MINIMUM`：sequence相同但六字段不完全相同，拒绝分叉。
- `EQUAL_TO_OUT_OF_BAND_MINIMUM`：六字段完全一致。
- `ABOVE_MINIMUM_REQUIRES_SEQUENTIAL_CHAIN_VERIFICATION`：观察值更高，但比较器不把更高sequence视为连续性证明；调用方仍必须从minimum逐条验证每个Root typed record直至head。

**安全边界：** 比较器不能证明minimum_floor来源确实独立；这是调用方部署/信任配置责任。高于minimum的floor也不能仅凭sequence通过，必须执行逐代typed record验证。SQLite Authority仍明确`rollback_resistant=false`、`cross_node_supported=false`；该代码不构成生产anti-rollback根。

## 15. B3-C3 minimum-bound observed-floor chain entrypoint

新增`verify_archive_floor_minimum_and_catch_up(...)`作为组合安全入口：
1. 比较调用方提供的observed floor与域外minimum，先拒绝minimum以下回滚及同序号分叉。
2. 从域外minimum开始，验证签名Root typed GET_HEAD与每一代GET_RECORD，确保无缺失、乱序、错误nonce、错误前驱或head不一致。
3. 若observed floor高于minimum，要求其六字段与已验签记录链中对应sequence的重建floor完全相等；仅sequence匹配不够。
4. 只有完整追赶到签名head且observed floor确实位于该链上，才返回head floor供调用方后续CAS。

新增正向测试验证observed中间floor位于完整链上，负向测试验证相同sequence但manifest digest被替换的observed floor被拒绝。此入口仍是纯验证函数：不读取SQLite、不持久化、不执行CAS，也不能证明minimum来源独立；部署方必须从独立保护域提供minimum。

## 16. B3-C3 signed local floor read integration and SQLite CAS boundary

新增SQLite侧组合入口 **verify_signed_local_floor_and_minimum_catch_up(...)**，把本地Authority读回执与前述minimum-bound Root typed chain verifier连接起来：

1. 先使用Authority trust pin、GET_FLOOR operation和调用方nonce验证独立签名的read receipt；不直接信任SQLite裸行或未签名floor。
2. 对NOT_INITIALIZED结果严格要求genesis六字段、零digest及空mutation/request/source evidence；对FLOOR结果重新规范化原始request，重算request digest，并核对request ID、sequence、source typed receipt、mutation receipt及六字段floor。
3. 重新验证Authority mutation receipt的签名、nonce、operation、request ID/digest，并检查floor、previous_floor、source receipt digest和source record digest之间的绑定。
4. 将经验证的observed floor交给 **verify_archive_floor_minimum_and_catch_up(...)**，从调用方独立提供的minimum开始逐代验证Root typed GET_HEAD/GET_RECORD，只有observed floor确实位于已验签链上才返回签名head floor。
5. 此入口只负责验证与组合，不持久化catch-up结果、不自动生成Root mutation request、不执行CAS。调用方必须基于验证结果构造带有准确expected_floor和稳定request ID/digest的CAS请求。

**SQLite CAS边界：** Authority的 _mutate 在 BEGIN IMMEDIATE 事务内重新读取并验证当前floor，再比较request.expected_floor与事务内current floor；检查、追加record/request/journal和更新head在同一SQLite事务内提交。并发请求若基于同一expected floor，单机SQLite参考实现应只允许一个请求提交，另一个以CAS conflict失败。该保证仅覆盖同一SQLite数据库/主机的事务竞争，不覆盖多节点、独立故障域或数据库快照回滚。

新增测试覆盖：有效签名本地floor读回执进入minimum-bound链验证；读回执字段篡改时在调用Root链验证器前拒绝；以及两个advance请求竞争同一expected floor时只有一个COMMITTED、另一个CONFLICT，record/journal/head保持一致。

**能力声明保持不变：** rollback_resistant=false、cross_node_supported=false。不得将本地CAS原子性描述为生产级防回滚或跨节点线性一致性。
