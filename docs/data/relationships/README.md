# 关系记录

每条关系保存为REL-xxxxxx.json，必须符合docs/data-model/relationship.schema.json。

记录方向为subject_id → predicate → object_id。谓词及主体/客体语义以docs/data-model/relation-types.csv为准。关键事实必须填写source_ids、核验状态及适用限定条件；不要使用含糊的自由文本谓词。



## 知识文章索引关系

`DERIVED_FROM`可用于表达知识条目对其他结构化实体的明确索引/内容派生关系。使用时应在qualifiers中写明article_path、article_version、reference_role和relationship_scope，并在notes中限定其仅表示内容导航与溯源。不得将该关系解释为制造、供货、组成、适用、兼容或标准符合性事实。

## Round144-TAI-39

新增`REL-000256`记录KNOW-000084与ASSET-000148的矩阵关联；新增`REL-000257`记录KNOW-000084基于KNOW-000083 provider-neutral signer契约扩展在线Root调用链。两条关系只表达知识条目、验证资源和接口实现来源，不表示真实HSM/KMS已经部署。


## Round145-TAI-40

新增REL-000258登记KNOW-000085与ASSET-000149验收矩阵的HAS_ASSET关系；新增REL-000259登记KNOW-000085对KNOW-000084在线Root HSM/KMS调用链的DERIVED_FROM关系。关系仅表达专题、验收资源和实现派生边界，不表示真实Provider或生产账本已经部署。Round145 Knowledge Quality Run 47061735380通过；此处验收仅为LOCAL_SYNTHETIC_TEST_PASS。


## Round146-TAI-41

新增REL-000260登记KNOW-000086与ASSET-000150的HAS_ASSET矩阵关系；新增REL-000261登记KNOW-000086对KNOW-000085的DERIVED_FROM知识扩展关系，qualifiers固定article_path、article_version、reference_role和relationship_scope。两条关系只表达Round146知识条目、资源与Round145实现规则的派生/索引关系，不表示真实Provider合同已认证或生产HSM/KMS已部署。


## Round147-TAI-42

新增REL-000262登记KNOW-000087与ASSET-000151的HAS_ASSET矩阵关系；新增REL-000263登记KNOW-000087对KNOW-000086的DERIVED_FROM知识扩展关系，qualifiers固定article_path、article_version、reference_role和relationship_scope。关系表达Round147专题、资源矩阵及Round146规则扩展，不表示真实Provider状态密钥或生产HSM/KMS已经部署。


## Round148-TAI-43 Phase D3A

新增REL-000264登记KNOW-000088与ASSET-000152的HAS_ASSET矩阵关系；新增REL-000265登记KNOW-000088对KNOW-000087的DERIVED_FROM扩展关系，qualifiers固定article_path、article_version、reference_role和relationship_scope。两条关系表达状态密钥生命周期、外部checkpoint与本地nonce账本参考实现，不表示Round147 Adapter已集成、跨主机共享强一致服务或生产HSM/KMS已部署。



## Round148-TAI-43 Phase D3B

新增REL-000266登记KNOW-000089与ASSET-000153的HAS_ASSET矩阵关系；新增REL-000267登记KNOW-000089对KNOW-000088的DERIVED_FROM集成关系，qualifiers固定article_path、article_version、reference_role和relationship_scope。两条关系表达动态Status Authority PinSet验签、Operation Journal v4 proof上下文与Coordinator nonce状态机的本地合成集成，不表示生产外部checkpoint或跨主机共享强一致nonce服务已经部署。


## Round148-TAI-43 Phase D3C

新增REL-000268登记KNOW-000090与ASSET-000154的HAS_ASSET矩阵关系；新增REL-000269登记KNOW-000090对KNOW-000089的DERIVED_FROM扩展关系，qualifiers固定article_path、article_version、reference_role和relationship_scope。两条关系涵盖PinSet history导出/恢复、schema v5 proof inventory、签名manifest链以及本地Filesystem content-addressed Store持久重开验证；不表示生产WORM、外部archive head或Proof Archive回写Operation Journal已部署。


## Round148-TAI-43 Phase D3D-A

新增REL-000270登记KNOW-000091与ASSET-000155的HAS_ASSET矩阵关系；新增REL-000271登记KNOW-000091对KNOW-000090的DERIVED_FROM扩展关系，qualifiers固定article_path、article_version、reference_role和relationship_scope。关系表达Head Witness API、完整archive scope pin、签名receipt、本地SQLite CAS/audit参考实现、Verifier-first发布和manifest predecessor分叉阻断；不表示Root-of-Roots/Quorum/External Floor typed adapter、远端LINEARIZABLE服务、WORM或生产anti-rollback已部署。


## Round148-TAI-43 Phase D3D-B1

新增REL-000272登记KNOW-000092与ASSET-000156的HAS_ASSET关系；新增REL-000273登记KNOW-000092对KNOW-000091的DERIVED_FROM关系。关系范围限定为archive-specific typed checkpoint、独立3-of-5 quorum、domain-separated vote/certificate和本地SQLite成员投票参考，不包含Root-of-Roots typed record v2或Archive External Floor Authority。


## Round148-TAI-43 Phase D3D-B2

新增REL-000274登记KNOW-000093与ASSET-000157的HAS_ASSET关系；新增REL-000275登记KNOW-000093对KNOW-000092的DERIVED_FROM关系。关系范围限定为Root-of-Roots typed request/record/receipt v2、checkpoint kind路由、Archive membership与namespace scope隔离、CAS/幂等及本地合成receipt验证；不表示生产持久服务、跨节点共识、Archive External Floor或anti-rollback已部署。
