# Provider Status Proof Archive — Archive External Floor typed Authority设计

> 状态：D3D-B3-A LOCAL SYNTHETIC TEST PASS（Run 47134917897）；D3D-B3-B LOCAL SYNTHETIC TEST PASS（Run 47141363819）；B3-C DESIGN GATE / IMPLEMENTATION NOT STARTED；B3-D/E NOT IMPLEMENTED  
> 目标：为D3D-B2 Root-of-Roots typed record v2增加archive专用外部单调floor；不得复用RootOfRootsExternalFloor四字段模型。

## 1. 背景与类型隔离

D3D-B2已提供STATUS_PROOF_ARCHIVE_HEAD typed checkpoint与Root-of-Roots v2 record/receipt。现有RootOfRootsExternalFloor仍绑定旧Root/Continuity record的external_sequence、record_digest、checkpoint_position、checkpoint_digest四字段，不足以表达Archive generation、manifest/object双链、Archive checkpoint digest及archive scope。

因此B3新增StatusProofArchiveExternalFloor及独立Authority协议。不得将manifest_digest或object_sha256填入Root/Continuity字段；不得把RootOfRootsExternalFloor直接映射或强制转换成archive floor；不得接受Root/Continuity v1 receipt作为Archive floor推进证据。

## 2. Floor类型

StatusProofArchiveExternalFloor固定以下字段：

- external_sequence：archive floor authority自身单调递增序号。
- archive_generation：D3C archive manifest generation。
- manifest_digest：已验签manifest body digest。
- object_sha256：immutable manifest object完整字节摘要。
- archive_checkpoint_digest：D3D-B1 ArchiveHeadCheckpoint digest。
- root_record_digest：D3D-B2 Root-of-Roots typed v2 record digest。

genesis必须所有序号为0、所有digest为全零；初始化必须expected-absent。非genesis每次推进必须external_sequence+1与archive_generation+1，并验证manifest predecessor、object predecessor、Archive checkpoint predecessor、Root-of-Roots record predecessor四者全部精确匹配当前floor。禁止跳代、同代分叉或仅以caller传入digest推进。

## 3. Authority trust pin

新增StatusProofArchiveExternalFloorAuthorityTrustPin，固定authority_id/epoch、cluster_id、key_id、trust_revision与Ed25519公钥，同时固定：

- Root-of-Roots typed service trust pin（service ID/epoch/cluster/key/trust revision/public key）。
- archive quorum membership ID/epoch及membership digest。
- provider_id、provider_account_id、authority_id、lookup_contract_id、archive_id。
- witness_id、namespace_id、namespace_generation及checkpoint_kind=STATUS_PROOF_ARCHIVE_HEAD。

任一scope或trust pin变化均fail-closed，只有独立签名更新协议允许轮换；不从floor服务响应自行学习新trust pin。

## 4. Mutation request与source proof

request format独立命名为status-proof-archive-external-floor-request/v1，操作仅INITIALIZE_FLOOR或ADVANCE_FLOOR_CAS。请求绑定operation、archive scope、namespace、request_id、nonce、完整expected floor六字段及root_typed_receipt。

Authority必须调用D3D-B2 verify_root_of_roots_typed_receipt，要求：
- operation为INITIALIZE或ADVANCE_CAS，outcome为COMMITTED；
- checkpoint_kind为STATUS_PROOF_ARCHIVE_HEAD，archive_id、witness、namespace和generation完全匹配；
- receipt的record/head均通过typed v2 record校验；
- record checkpoint body内Provider scope、archive_id、membership ID/epoch、generation、manifest/object摘要、PinSet、signer和retention digest均与Authority trust pin及floor successor一致；
- record quorum_certificate_digest非零，且certificate来源为B1 archive-specific quorum verifier已验证的typed v2提交路径。

Floor Authority不应只信任调用方提供的record mapping；必须验签Root typed receipt，并将source receipt digest和source record digest纳入自身签名receipt及持久journal。

## 5. Signed receipt与只读接口

新增独立domain separator及JCS canonical格式。Signed receipt至少绑定：
- Authority identity/trust revision；
- operation、outcome、archive scope、witness/namespace/generation；
- checkpoint_kind、archive_id；
- request_id/request_digest/nonce；
- current floor完整六字段；
- source Root typed record、source Root typed receipt及previous floor；
- target record和previous record proof（GetRecord时）。

operation/outcome固定映射：INITIALIZE_FLOOR/ADVANCE_FLOOR_CAS仅COMMITTED；GET_FLOOR仅FLOOR/NOT_INITIALIZED；GET_REQUEST仅COMMITTED/NOT_FOUND；GET_RECORD仅RECORD。GetRequest unknown outcome必须用原request_id/request_digest及新recovery nonce查询，不得重发mutation。

## 6. Catch-up与rollback检测

Root-of-Roots typed service领先于Archive External Floor时，Authority/Coordinator必须按external_sequence+1调用GetRecord；每条typed receipt单独验签，验证record previous_record_digest、previous_checkpoint_digest及Archive checkpoint双前驱，再执行一次floor CAS。不能直接把typed Root head复制成floor，也不能跳过中间record。

调用方必须提供独立保存的minimum StatusProofArchiveExternalFloor。来自同一SQLite文件、同一卷快照、同一备份或同一Authority响应的floor不能作为独立防回滚基准。Root service与Floor Authority共同回滚时，没有域外minimum floor就无法声称检测成功。

## 7. 实施切片

- B3-A：StatusProofArchiveExternalFloor schema、trust pin、request/receipt JCS与signature domain、typed Root receipt verifier adapter。
- B3-B：SQLite单Authority本地reference；expected-absent genesis、六字段CAS、append-only record/request journal、重启完整性验证。
- B3-C：GetFloor/GetRequest/GetRecord、unknown-outcome恢复、逐代catch-up、minimum floor比较。
- B3-D：scope/trust pin/membership digest锁定、错误Root kind、v1 receipt、跨archive replay、双前驱fork、跳代、并发、重启和快照回滚负向测试。
- B3-E：矩阵、实体关系、专题文档与完整Knowledge Quality CI。

## 8. 安全与生产边界

本地SQLite只证明单机事务、幂等和重启校验；rollback_resistant=false、cross_node_supported=false。生产能力仍需远端线性一致CAS、独立主机/管理员/备份故障域、mTLS/RBAC、HSM/KMS、PKI轮换、WORM/Object Lock及真实灾备演练。B3任何本地reference通过均标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，不得声称生产anti-rollback已部署。

## 9. B3-A实现边界与文件

- scripts/spare_parts_provider_status_proof_archive_external_floor.py：六字段floor、Authority trust pin、membership digest、request/receipt canonicalization、独立Ed25519签名域及Root typed receipt adapter。
- tests/test_spare_parts_provider_status_proof_archive_external_floor.py：9项schema、floor类型隔离、membership epoch、nonce replay和签名篡改测试；矩阵ASSET-000158 / BFA-001～BFA-009。
- 当前仅协议/schema/receipt verifier切片。SQLite事务CAS、append-only journal已由B3-B实现并通过本地合成CI；只读恢复接口、catch-up和rollback测试由B3-C/D继续实现；不能声称生产anti-rollback已部署。

## 10. B3-B SQLite持久化参考服务

实现文件 `scripts/spare_parts_provider_status_proof_archive_external_floor_sqlite.py`。单Authority文件型SQLite WAL，使用synchronous=FULL和BEGIN IMMEDIATE。expected-genesis初始化与六字段CAS在同一事务中完成，事务写入floor record、exact request/idempotency result、hash-linked append-only journal及head projection。exact request replay返回原签名receipt；request ID重用但digest变化、stale expected floor、scope/pin不匹配均fail-closed。重启逐条重验Root typed source receipt、Floor Authority签名receipt、request digest、record digest chain、journal chain和head。14项专项测试映射ASSET-000159 / BFB-001～BFB-014。

**严格边界：** 仅单机SQLite reference；`rollback_resistant=false`、`cross_node_supported=false`。数据库、WAL、卷快照及备份仍属于同一回滚故障域。B3-C的GetFloor/GetRequest/GetRecord、unknown-outcome恢复、逐代catch-up及域外minimum floor比较尚未实现。CI通过不等于生产部署验证。
