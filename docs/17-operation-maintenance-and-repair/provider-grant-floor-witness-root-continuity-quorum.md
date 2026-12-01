# Root Continuity 3-of-5 Quorum Certificate 与域外高水位验证

**任务：** Round127-TAI-22  
**状态：** LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**资产：** ASSET-000130 / KNOW-000066

## 1. 目标和边界

Round111/117已经提供Root提交日志、Continuity append链、有界backlog reconciler和跨重启本地SQLite适配器。它们能检测Root与Continuity一侧回滚、单侧链损坏、位置缺口和证据分叉；但当Root、Continuity、client journal及备份一起恢复到一个彼此一致的旧快照时，本地证据无法证明自己已过期。

本轮新增一个本地可测试的**3-of-5签名高水位证书模型**。五个固定成员分别使用独立SQLite文件持久化单成员投票日志，并用注入的Ed25519私钥对Root/Continuity checkpoint签名。验证者需要配置固定membership及域外minimum position/checkpoint digest，再验证quorum certificate。它让多数派交集、每成员单位置单签和外部高水位拒旧证书等规则可以在CI中重复验证。

**重要：** 这不是Raft/Paxos，也不是已经部署的多节点Root-of-Roots。多个测试SQLite文件、五把测试私钥和本地进程并不构成独立故障域、独立管理员、WORM或真实网络quorum。全部结果仅可标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

## 2. Checkpoint内容

模块：`scripts/spare_parts_provider_grant_floor_witness_root_continuity_quorum.py`

每个checkpoint使用RFC 8785 canonical JSON与独立domain，绑定：

- 固定membership epoch和checkpoint position；
- Root service ID、service epoch、cluster ID；
- 精确Root position、commit ID、commit digest和Root predecessor digest；
- 精确Continuity position、entry digest和Anchor predecessor digest；
- 前一个已经quorum-certified checkpoint digest。

生成checkpoint时，工厂先调用既有Root完整日志校验和Continuity完整链校验，要求Root与Continuity高水位完全一致，再读取当前位置的Root proof和Continuity entry逐字段匹配。存在ROOT_COMMITTED_PENDING_CONTINUITY backlog、Root/Anchor缺口或分叉时，不生成checkpoint。

本Round采用每个已对齐Root位置逐个certify的步进模型：position从1开始严格递增，不能跳过未完成的前一位置。

## 3. 成员投票与本地CAS

`SQLiteRootContinuityQuorumReplica`是单成员参考投票器。每个成员数据库保存：

- member ID及membership epoch；
- 已投票checkpoint position和checkpoint digest；
- 完整checkpoint规范字节；
- Ed25519 vote signature。

私钥只从构造参数传入，不能写入数据库。每次投票均重新核验当前Root/Continuity完整链，并在SQLite `BEGIN IMMEDIATE`内验证本地投票历史。

投票规则：

1. 首票必须为position 1，前驱digest为全零。
2. 后续票必须恰好为上一个position + 1，且previous checkpoint digest与本地已存高水位完全一致。
3. 相同position、相同checkpoint digest是精确幂等重放，返回原signature。
4. 相同position、不同checkpoint属于equivocation，拒绝且不覆盖原投票。
5. 跳号、错误前驱、成员/epoch不匹配、Root/Continuity证据不匹配均失败关闭。

每个成员的SQLite文件可检测单行篡改、签名损坏和链缺口；它不能检测自身数据库及WAL被一并回滚到过去的完整有效快照。

## 4. 3-of-5 Quorum Certificate

`RootContinuityQuorumMembership`固定成员ID、公钥与membership epoch；本Round要求奇数且至少三个成员，阈值必须为严格多数。默认五成员时为3-of-5。

成员对以下内容签名：domain、member ID、membership epoch、checkpoint digest。Certificate包含完整checkpoint、checkpoint digest、按member ID排序的vote列表及certificate digest。

Verifier检查：

- 所有投票成员都属于外部pin的membership；
- member ID互不重复；
- 所有签名绑定同一个checkpoint digest和membership epoch；
- 每个Ed25519签名有效；
- 有效签名数量达到严格多数；
- checkpoint和certificate digest均精确匹配。

超过阈值的签名可以一并包含；重复成员、未知成员或无效签名不会被计入阈值。

## 5. 域外minimum high-water

Quorum certificate证明配置成员对一个具体checkpoint签过名；单凭它不能证明之后没有更高checkpoint。验证函数因此要求调用方额外提供：

- `minimum_checkpoint_position`
- `minimum_checkpoint_digest`

这两个值必须由证书、成员SQLite、Root/Continuity数据库和普通备份之外的可信控制面提供。Verifier只接受：

- 与外部floor完全相同位置和digest的精确read-back；或
- 正好高一个位置、且previous checkpoint digest精确等于外部floor digest的直接后继。

低于floor、同位置不同digest、跨过一个或多个未验证位置、错误前驱一律拒绝。不能从被验证的证书本身学习minimum floor，也不能通过复制一份与数据库一起回滚的配置获得防回滚能力。

这是一种严格的本地验证契约，尚未提供可信floor的在线分发、持久化、硬件保护或真正的Root-of-Roots服务。

## 6. 多数派交集说明

对固定五成员、阈值三的两个quorum，任意两个3成员集合至少相交一个成员。如果每个成员对每个position持久化只签一个checkpoint，则在没有成员状态/密钥回滚或密钥失陷的前提下，同一前驱上的两个不同后继不可能各自取得3份诚实签名。

本轮测试通过两个彼此内部一致、但在position 2发生分叉的Root/Continuity本地fixture，验证已为分支A投票的三个成员不会再为分支B投票，分支B仅能得到另外两个签名，不能形成第二张3-of-5证书。

这个结果**不证明真实分布式共识**。若达到阈值的多个成员数据库和签名密钥被一并恢复/控制，攻击者仍可能重建竞争证书；外部minimum floor是检测这类共同回滚的必要控制。

## 7. 测试矩阵和交付

资源矩阵：`ETQ-001～ETQ-016`，ASSET-000130。

专项测试覆盖Root/Continuity精确绑定、backlog拒签、成员票据持久化、每位置CAS、幂等重放、equivocation拒绝、3-of-5与2-of-5、重复/未知/无效签名、多数派交集、外部floor拒旧证书、成员历史篡改、并发相同投票和membership配置约束。

## 8. 生产差距

生产部署还需要：跨区域真实节点和独立管理域；Raft/Paxos或等效线性一致共识实现；成员准入/移除和membership epoch轮换；mTLS身份与最小权限；独立管理员、密钥、备份及恢复权限；HSM/KMS；WORM或透明日志；外部floor的独立单调存储；真实网络分区、节点替换、灾备恢复与密钥失陷演练。

在这些证据出现以前，不能声称已经具备生产quorum、Root-of-Roots、跨故障域防回滚或零RPO。


## 9. 最终验收

Knowledge Quality Run [46650290707](https://github.com/rexyll/cnc-knowledge/actions/runs/46650290707)的两个必需Job均completed/success。16/16专项测试方法通过，ETQ-001～ETQ-016共16项矩阵场景覆盖；全库1434 tests / 40 skipped；CH12 143/143；知识结构/数据质量0 errors、5 warnings；strict knowledge lint 0 errors；CH17离线模拟30/30、failed=0、external_connections=NO、writes=NO。

专项分叉测试将同一已提交Root/Continuity position-1前缀通过SQLite在线backup复制为两个本地分支，再写入不同position-2 successor。分支A的三个成员持久签名后，分支B只有另外两个成员可以签名，不能形成第二张3-of-5证书。另以独立有效签名的同位置fork证书验证external floor拒绝。

以上结果仅验证本地合成模型：没有真实Raft/Paxos、跨节点网络通信、跨区域/独立管理域、WORM、HSM/KMS或外部floor服务。多成员数据库与密钥达到阈值后共同回滚/失陷仍可能重建竞争证书，生产防协同回滚需更高层独立Root-of-Roots或透明日志/WORM等控制。


## 10. Round128 namespace binding extension

Round128将checkpoint签名claims扩展为显式绑定 `witness_id`、`namespace_id` 和 `namespace_generation`。Checkpoint builder从已提交Root request context中读取这三个字段，成员签名覆盖它们；Root-of-Roots接入层必须将其与请求资源标识逐字段比对，不能只依据URL或调用者提供的标签。扩展后的Round127 schema与Root-of-Roots接口在Knowledge Quality Run [46655512524](https://github.com/rexyll/cnc-knowledge/actions/runs/46655512524)中一同通过全库1453 tests / 40 skipped与CH12 143/143。此扩展的验证结果仍属LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
