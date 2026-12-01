# Root-of-Roots 外部单调高水位服务接口与签名回执

**任务：** Round128-TAI-23  
**状态：** LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**资产：** ASSET-000131 / KNOW-000067  
**依赖：** Round108 Monotonicity Witness Service Protocol、Round116 External Monotonic Anchor Contract、Round127 Root Continuity Quorum Certificate

## 1. 目的与安全边界

Round127形成了Root Commit + Continuity Entry的3-of-5成员签名checkpoint。它可证明配置成员签署过一个具体Root位置，但无法单靠证书判断该证书是否仍然是最新状态。因此Round128增加一个更高层的Root-of-Roots接口：接收Round127证书，验证证书严格延续当前checkpoint，然后在一个独立Root-of-Roots资源命名空间中记录外部单调高水位。

本Round的实现是transport-neutral service Protocol和`InMemoryRootOfRootsService`进程内conformance fake。它不是Remote Service、不是Raft/Paxos集群，也没有独立管理员或备份故障域。内存状态可丢失；本地签名回执只验证协议，不证明服务生产部署、共识线性一致或WORM能力。

Round128的验证目标是：服务自身的状态被恢复到旧快照、但合法服务签名密钥仍可用时，服务可能重新签出密码学有效的旧回执；客户端必须依据服务数据库/备份之外独立保存的external floor拒绝该回执。

## 2. 资源身份与命名空间绑定

外部高水位按以下资源三元组区分：

`(witness_id, namespace_id, namespace_generation)`

该三元组不由调用方URL单方面赋值。Round127 quorum checkpoint本身通过Ed25519 member votes绑定这三个字段；Round128请求同时携带同一三元组，服务逐字段比较证书claims与请求，拒绝有效但属于其他namespace或generation的证书。Namespace generation不可在本Round中重置或复用；generation变更需要独立恢复/双人审批协议，不允许普通AdvanceCAS完成。

本轮补强Round127 checkpoint envelope，在签名字段中显式加入`witness_id`、`namespace_id`和`namespace_generation`。Root/Continuity proof仍需完整链验证；checkpoint builder从已提交Root request context取得其身份，不依赖外部调用者传入标签。

## 3. Root-of-Roots 数据模型

每个已接受的Root checkpoint形成一条外部记录，包含：

- witness_id、namespace_id、namespace_generation；
- Root-of-Roots service ID、service epoch、cluster ID；
- external_sequence（本模型与Root checkpoint position一一对应）；
- checkpoint_position、checkpoint_digest、quorum_certificate_digest、membership_epoch；
- previous_checkpoint_digest、previous_record_digest；
- request_id、canonical request_digest和record_digest。

每个namespace从明确的零状态开始。Bootstrap仅可执行一次，且必须显式提供`expected_absent=true`，zero external sequence、zero record digest、zero checkpoint position和zero checkpoint digest。没有通用PUT、覆盖、删除、序列重置或force restore。

## 4. API契约

模块：`scripts/spare_parts_provider_grant_floor_witness_root_of_roots_service.py`

| 操作 | 语义 |
|---|---|
| `initialize(request)` | 仅允许expected-absent的显式首次初始化，certificate必须是position 1且previous digest为零 |
| `advance_cas(request)` | 比较external sequence + record digest + checkpoint position + checkpoint digest四个head字段；只接受证书中position精确+1的后继 |
| `get_head(witness, namespace, nonce)` | 返回带Ed25519签名和调用方nonce的当前head；没有状态时明确返回NOT_INITIALIZED |
| `get_request(witness, namespace, request_id, request_digest, nonce)` | 按原request ID/digest读取原始提交结果；查询回执使用新的挑战nonce |

AdvanceCAS请求包含固定字段、resource identity、request ID、256-bit nonce、expected external head、expected checkpoint head和完整Round127 quorum certificate。request_digest对RFC8785 canonical request整体计算，因此nonce也属于幂等请求字节的一部分。超时恢复时，写请求必须按原request ID和完全相同canonical bytes重试；GetRequest查询可使用新的nonce，但需绑定原request digest。

服务先根据当前checkpoint floor验Round127 certificate签名和position/predecessor，再在一个临界区中检查expected head、构造外部记录、创建签名receipt并保存request outcome。生产实现必须将record append与request-id outcome放进同一个quorum-linearizable consensus事务。此处Python lock仅是本地fake的线性化点。

## 5. 签名回执与外部Floor验证

服务回执绑定service ID/epoch/cluster、key ID、trust revision、operation、witness/namespace、request ID/digest、nonce、outcome、返回record和当前head。签名采用Ed25519与独立domain separation。receipt不携带可自举信任的公钥；调用方必须通过域外流程固定RootOfRootsTrustPin（service identity、epoch、cluster、key、trust revision、公钥）。

`verify_root_of_roots_receipt`还必须接收`RootOfRootsExternalFloor`，其中保存最近可信的external sequence/record digest/checkpoint position/checkpoint digest。Verifier只接受：

- 与外部floor同sequence且record/checkpoint摘要完全相同的精确读取；或
- 外部sequence、checkpoint position都正好+1，且record predecessor与checkpoint predecessor分别匹配外部floor的直接后继。

低于floor、同序列分叉、跳过位置、错误前驱、服务身份/epoch/key/trust revision错配、nonce不匹配或request binding错误全部拒绝。空namespace读只有在external floor也为显式zero状态时才可接受。

GetRequest允许返回较早的原始request结果，但回执同时携带当前service head；Verifier对当前head执行external floor检查，再检查历史结果是否对应查询的原request ID/digest，避免将历史结果误认为当前head。

## 6. 同服务共同回滚场景

测试先保存Root-of-Roots position 1快照，然后正常提交position 2。随后用同一service ID/epoch/cluster和同一合法Ed25519 key实例恢复position 1快照并发出新的GET_HEAD回执。

该回执签名本身有效，能通过使用position 1作为floor的验签；但调用方若保有独立保存的position 2 external floor，则Verifier拒绝旧回执。该测试说明：

- service signature = 指定key对特定响应签名；
- service signature ≠ freshness proof；
- freshness来自不与该service state/backup共同回滚的external floor。

若Root-of-Roots服务、签名密钥、trust metadata和它唯一的external floor一起回滚，仍然无法检测。生产最终floor需要独立HSM单调计数器、独立透明日志witness、WORM/离线多副本或独立治理服务；其管理者、备份恢复密钥和凭证不得与Root-of-Roots服务共用。

## 7. 生产接口尚缺的强制项

本地fake不模拟真实网络或consensus proof。生产adapter必须补足：mTLS workload identity、namespace/operation RBAC/ABAC、quorum-linearizable GetHead/GetRequest和AdvanceCAS、服务端consensus commit index/read-index或等效线性读证据、durable idempotency、独立service epoch/cluster identity、HSM/KMS服务签名key、成员reconfiguration安全协议、独立备份和restore admission、WORM/透明日志export、双人bootstrap/恢复审批、真实partition/失响应/共同回滚/密钥失陷演练。不得从签名receipt本身推断真实consensus read semantics。

## 8. 测试矩阵

资源矩阵：`ETRO-001～ETRO-019`，ASSET-000131。专项测试验证bootstrap、quorum校验、namespace/generation绑定、CAS race、idempotency、service pin/nonce、GetHead/GetRequest、服务同密钥旧快照恢复和external floor拒回滚。

## 9. 验收状态

本地Conformance fake仅用于本轮protocol unit tests。所有测试结果保持`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`；没有部署真实Root-of-Roots、多副本共识、HSM/KMS、WORM、透明日志或独立终端floor。


## 10. 最终验收

Knowledge Quality Run [46655512524](https://github.com/rexyll/cnc-knowledge/actions/runs/46655512524)两个必需Job均completed/success；19/19专项测试方法通过，ETRO-001～ETRO-019共19项矩阵场景覆盖；全库1453 tests / 40 skipped；CH12 143/143；知识结构/数据质量0 errors、5 warnings；strict knowledge lint 0 errors；CH17离线模拟30/30、failed=0、external_connections=NO、writes=NO。

实现的核心行为：Root checkpoint由Round127 3-of-5成员签名；checkpoint签名显式覆盖witness_id、namespace_id与namespace_generation；Root-of-Roots检查证书与请求身份相同；外部记录采用双字段CAS并绑定request ID、certificate digest及前驱；服务响应签名绑定service ID/epoch/cluster/key/trust revision、operation、namespace/generation、request digest与caller nonce。

回滚测试把服务内部history/request状态恢复到position 1但保留同一服务签名私钥。旧GetHead响应签名仍然有效；当调用方保存的域外floor已到position 2时，Verifier因外部sequence/record/checkpoint低于floor而拒绝。该实验展示签名和新鲜度的边界。

以上结果仅验证本地进程内存conformance fake。未部署真实remote consensus、mTLS、HSM/KMS、WORM、透明日志、独立管理员/备份域或真正external floor；服务与ultimate floor若共同回滚仍不可检测。Production Unified schema-v2未接入，未授权Restore/Cutover，也没有业务写入。


## Round129 mTLS transport extension

Round129增加Root-of-Roots专用HTTP/1.1 over TLS transport adapter。它复用Round124/125 durable client certificate Trust Registry，在TLS socket peer identity上执行逐请求witness/route-scope/operation授权，并将业务namespace/generation与固定route target绑定。参考专题：[Root-of-Roots mTLS HTTPS Transport Adapter](./provider-grant-floor-witness-root-of-roots-mtls-http.md)。该扩展只证明本地临时CA、SQLite Trust Registry和注入service test double的loopback transport conformance，不代表生产PKI、生产Root-of-Roots、独立故障域或远端共识。
