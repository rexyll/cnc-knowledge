# Archive External Floor typed Authority — B3-A参考实现说明

**状态：** B3-A实现切片；CI验收待完成。  
**代码：** scripts/spare_parts_provider_status_proof_archive_external_floor.py

## 已实现

- StatusProofArchiveExternalFloor 六字段类型：external_sequence、archive_generation、manifest_digest、object_sha256、archive_checkpoint_digest、root_record_digest。genesis必须严格全零；初始化后sequence与generation必须一致。
- StatusProofArchiveExternalFloorAuthorityTrustPin 固定Authority公钥/epoch/revision、Root-of-Roots typed service trust pin、archive membership ID/epoch/digest及Provider/archive/namespace scope。
- archive membership digest将成员ID、公钥指纹、epoch和threshold纳入pin，防止同ID/epoch成员集合替换。
- request采用独立format及JCS digest，绑定operation、完整expected floor、request ID、nonce与Root typed receipt。
- source adapter调用D3D-B2 verify_root_of_roots_typed_receipt，只接受Archive Head typed v2 COMMITTED receipt；并校验archive membership、scope、quorum certificate digest、generation及四类前驱。
- floor receipt采用独立签名域，绑定Authority trust revision、request digest/nonce、current/previous floor及source receipt/record digest。

## 未实现

SQLite durable CAS、append-only journal、GetFloor/GetRequest/GetRecord、unknown-outcome recovery、逐代catch-up、域外minimum floor比较、并发与快照回滚矩阵均在B3-B～B3-E。该参考实现不是生产分布式服务或anti-rollback部署。
