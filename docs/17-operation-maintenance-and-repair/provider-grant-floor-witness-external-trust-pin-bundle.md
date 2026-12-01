# Offline Trust Root与双服务TrustPinBundle引导、轮换及撤销协议

**任务：** Round132-TAI-27  
**状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**实体：** KNOW-000071 / ASSET-000135 / REL-000243  
**依赖：** Round128 Root-of-Roots service pin；Round130 SQLite Root service；Round131 External Floor Authority及双层签名验证。

## 1. 问题与安全目标

Round128～Round131的调用方已能分别固定Root-of-Roots service和External Floor Authority的service identity、epoch、cluster、key ID、trust revision和Ed25519公钥。但“out-of-band pin”仍然是部署输入，没有被标准化为可签发、审批、分发、验证、持久化和轮换的协议。

Round132定义Offline Trust Root（OTR）作为pin bundle的离线批准者。OTR只批准服务身份与信任材料，不取代Root quorum、External Floor Authority，也不直接替代业务数据的反回滚floor。

核心安全目标：
- 客户端只从预先配置的OTR root set开始建立信任；不从Root服务、External Floor Authority、它们的SQLite数据库或普通备份自动学习OTR公钥。
- Root-of-Roots和External Floor Authority两个服务pin作为同一个有序TrustPinBundle原子安装，避免只轮换一边造成混合信任状态。
- Bundle序列、前驱摘要和service trust revision单调推进；对旧bundle、同序列fork、跳跃、重复/未知签名成员、过期或未生效bundle fail-closed。
- 正常轮换、紧急撤销和OTR root-set本身的轮换使用不同的批准规则。
- 本地参考实现明确标记local-only；OTR成员私钥不进入仓库、SQLite、测试日志或应用配置。

## 2. 威胁模型与不提供的保证

本地参考实现需要检测：
- 未达到OTR签名阈值的bundle；
- 签名者不属于预置root set、重复签名者、未知成员或同一成员多次计票；
- bundle摘要、签名、字段或canonical encoding被改写；
- bundle sequence回退、跳跃、同序列不同摘要；
- Root/External Floor Authority的service role、ID、cluster、epoch、key ID、trust revision、公钥或fingerprint被未授权改写；
- 已撤销key/epoch在后续bundle中重新变为active；
- 未经OTR批准的root-set成员增删、公钥替换或阈值下降；
- 时间字段格式、有效窗或可信时间输入异常；
- registry文件的记录链、请求/安装记录和head元数据发生可检测篡改。

以下情形不能由此本地模型自行证明安全：
- 所有OTR成员私钥、客户端唯一bootstrap root set及其唯一备份/管理域共同失陷；
- SQLite registry和客户端唯一保存的last-known bundle共同回滚；
- 调用方提供的trusted UTC source本身错误或被攻击；
- 生产硬件、管理员身份、不同组织/地域故障域是否真实独立；
- 外部WORM、透明日志、TPM/HSM/KMS、远端共识、生产PKI和真实离线签名仪式是否有效运行。

若旧OTR quorum整体失陷或OTR私钥与唯一bootstrap root set共同回滚，必须使用更高层人工/独立介质恢复流程。任何TrustPinBundle都不能用自己的签名为已经失陷的唯一信任根自证安全。

## 3. 数据模型

### 3.1 TrustRootPinSet

\`TrustRootPinSet\`是客户端独立预置的OTR信任材料，至少包含：
- \`authority_id\`、\`root_set_revision\`、\`cluster_id\`；
- 奇数个唯一member ID及各自32-byte Ed25519 raw public key；
- \`threshold\`，满足严格多数且不超过成员数；
- root-set digest及明确的签名算法/格式版本。

root-set公钥通过独立bootstrap介质进入客户端。成员私钥不进入本仓库和registry数据库。fixture私钥仅可在测试进程内临时生成。

### 3.2 TrustPinBundle

Bundle主体采用RFC8785 canonical JSON，至少包含：
- \`format\`、\`bundle_sequence\`、\`previous_bundle_digest\`；
- \`root_set_revision\`、\`scope\`、\`issued_at_utc\`、\`not_before_utc\`、\`expires_at_utc\`；
- Root-of-Roots service pin；
- External Floor Authority service pin；
- \`rotation_kind\`（BOOTSTRAP / NORMAL_ROTATION / EMERGENCY_REVOCATION）；
- 变更原因、审批单/离线仪式审计引用、被替换/撤销的旧service identity/key/epoch清单；
- OTR member signatures。

每个service pin至少绑定\`service_role\`、service ID、cluster ID、epoch、key ID、trust revision、公钥、SHA-256 fingerprint和有效状态。两个service role必须分别且唯一出现；Root-of-Roots与External Floor Authority的service ID和Ed25519公钥指纹必须彼此不同；不允许用Root服务pin替代Authority pin，反之亦然。

Bundle digest对不含signature集合的canonical主体计算，并使用独立domain separator；每个OTR成员对同一主体摘要签名。验签按member ID去重，只计算当前root set内的有效签名。未知、重复、格式错误或无效签名不能增加计票。

### 3.3 RootSetTransition

OTR成员集合自身的变更必须使用独立RootSetTransition：
- 绑定旧root-set digest/revision、新root-set digest/revision；
- 绑定transition sequence及前一bundle/transition digest；
- 旧root set达到旧阈值，新root set达到新阈值，两个签名集合均独立验签；
- revision必须严格增加，不得降低阈值或通过成员重复计票达到阈值；
- transition生效后，旧root set不再批准后续bundle，除非存在显式、经新root批准的回滚/恢复协议；本轮默认拒绝回滚。

## 4. Bootstrap与Bundle安装

Bootstrap：
1. 客户端已有经过独立配置的TrustRootPinSet。
2. 接收bundle时，要求\`expected_absent=true\`、sequence=1、previous digest为全零。
3. 校验格式、scope、UTC有效窗、双服务pin字段和OTR阈值签名。
4. 在SQLite一个事务内写入bundle、digest、签名证据和current head。
5. 任何失败都不留下部分状态。

后续安装：
1. 读取并重验registry完整bundle历史、root-set transition和current head。
2. 要求新bundle sequence恰为current+1，previous digest恰好等于current digest。
3. 校验root-set revision是当前有效root set，且bundle达到其阈值。
4. 校验两个service role均存在且scope、epoch、key ID、trust revision、公钥指纹自洽。
5. 对NORMAL_ROTATION要求两个服务trust revision严格增加；已撤销identity/key不得重新激活。
6. 在\`BEGIN IMMEDIATE\`事务中执行expected sequence+digest CAS，原子写入完整bundle及新head。
7. exact replay可返回原安装receipt/结果；相同sequence不同digest视为fork，低sequence/跳跃拒绝。

## 5. 正常轮换、紧急撤销与epoch变化

NORMAL_ROTATION：
- Root和External Floor Authority的新pin必须作为同一个bundle批准。
- 对每个变更的service role，trust revision严格递增；key ID或公钥变化必须显式列出旧、新指纹。
- epoch变化必须明确绑定service identity和cluster，不允许只改epoch而隐式更换key。
- 新bundle必须由当前有效OTR root set达到阈值批准；服务自身签名只能作为可选补充证据，不代替OTR批准。

EMERGENCY_REVOCATION：
- 允许在旧service key疑似失陷时不要求旧service key交叉签名。
- 仍须当前OTR root set达到阈值批准，明确撤销对象、原因、时间和替代pin。
- 被撤销的service identity/key/epoch写入永久拒绝集合；后续bundle不得重新激活相同三元组。
- 客户端收到撤销bundle前不能假定撤销已经生效；紧急离线分发流程与生效窗口必须显式记录。

## 6. OTR root-set轮换和失陷恢复

正常root-set轮换：
1. 新root set由独立仪式产生，私钥分持给新的独立成员。
2. RootSetTransition同时由旧root set和新root set各自达到其阈值签名。
3. 客户端验证旧、新两套签名、revision单调增加、成员无重复、阈值合法和链式前驱。
4. 后续TrustPinBundle必须使用新root set批准。

失陷恢复：
- 若旧root set达到阈值的成员可能失陷，双阈值transition不能单独证明新root set可信。
- 必须依靠更高层独立恢复根、人工多方身份核验、离线介质/恢复密钥或重新部署客户端bootstrap pin。
- 此过程需要不可伪造的外部审计记录和明确的恢复审批；本轮只测试边界/拒绝策略，不声称代码可自动解决root quorum整体失陷。

## 7. 时间语义

Bundle时间采用严格RFC3339 UTC格式，禁止无时区、模糊本地时间或非规范等价表示。安装函数必须接收调用方提供的\`trusted_now_utc\`，不能隐式调用本地系统wall clock。

- 若可信时间源不可用、格式错误或无法证明可信，拒绝安装。
- \`trusted_now < not_before\`时拒绝提前生效。
- \`trusted_now >= expires_at\`时拒绝用于新的安装。
- 历史bundle即使过期，也可用于历史签名/审计验证；过期不抹去其曾经有效的事实。运行时必须使用get_active_service_pins(trusted_now_utc)，显式检查not-before/expiry；过期或未生效bundle不会作为active pins返回。get_state仅用于历史状态审计。
- \`issued_at <= not_before < expires_at\`，并限制最大bundle有效期，避免无限期pin。

## 8. SQLite registry与回滚边界

参考registry采用文件型SQLite、WAL、FULL synchronous、foreign keys、busy timeout和\`BEGIN IMMEDIATE\`事务CAS。保存：
- root-set bootstrap pin与transition chain；
- 完整TrustPinBundle canonical bytes、digest和签名集合；
- service pin状态/撤销集合；
- install request/idempotency ledger；
- current head及前驱摘要。

每次重启/读取重验完整bundle事件链、root-set transition链、签名、scope、时间字段与head。Registry使用一个全局event sequence/digest串联Bundle和RootSetTransition，同时分别维护bundle sequence与transition sequence；BEGIN IMMEDIATE下按expected event sequence/digest CAS。精确Bundle/transition重放返回REPLAYED且不增加event。config与event表设置不可变触发器，删除触发器/篡改事件仍由digest与签名重验拒绝。两个进程同时安装不同候选bundle时只能一个CAS赢家。SQLite触发器或append-only表不等于WORM；共同恢复registry与唯一bootstrap root set为旧快照时，本地服务不能独自识别回滚。

## 9. 实现与验收结果

验收矩阵ETTB-001～ETTB-022共22项均有自动化测试映射并通过本地合成CI。专项unittest共42项。最终验收：[Knowledge Quality Run 46682301487](https://github.com/rexyll/cnc-knowledge/actions/runs/46682301487)，head `24348192afdfa1d4f0b959996b798030105efdc8`；两个必需Job均completed/success；全库1601 tests / 41 skipped；知识结构/数据质量0 errors / 5 warnings；strict lint 0 errors；CH12数值资源Job success；CH17离线30/30、failed=0、external_connections=NO、writes=NO。

实现模块：`scripts/spare_parts_provider_grant_floor_witness_external_trust_pin_bundle.py`。提供TrustRootPinSet、阈值签名TrustPinBundle verifier、RootSetTransition双阈值verifier和SQLiteTrustPinBundleRegistry。OTR私钥不进入模块或registry；registry只存预置bootstrap root的公钥、scope、完整签名bundle/transition事件与digest。

Bundle exact replay及RootSetTransition exact replay都返回REPLAYED，不新建事件；OTR bootstrap root/scope配置不可被普通SQL UPDATE/DELETE修改，若配置缺失但事件历史还在则启动fail-closed。RootSetTransition必须递增revision，不得降低threshold，并由旧、新root set各自达到阈值签名。Bundle安装要求明确注入trusted UTC，校验not-before、expiry和最大有效期。

**状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

## 10. 生产边界

- Local-only SQLite registry不代表独立管理、存储或备份故障域。
- OTR成员公钥配置在客户端之外建立；OTR私钥需离线分持，不得放入业务数据库或本仓库。
- 生产要依赖真正独立的管理员/设备/备份域、硬件保护、双人/多方签名、独立UTC时间源、审计介质和恢复演练。
- 本轮不实现生产HSM/KMS/TPM、WORM、透明日志、远端OTR集群或生产PKI，不接入Production Unified schema-v2，不执行机床业务写操作。
- **当前状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## 11. 专项测试与生产边界核验

- **42项专项测试：** OTR bootstrap阈值、重复/未知签名者、签名与canonical body篡改、双服务role/scope、服务key和epoch轮换、trust revision单调性、紧急撤销与旧key防重激活、UTC有效窗、旧/新root双阈值迁移、root threshold禁止降低、配置缺失/篡改、exact replay、SQLite多实例CAS和共同快照回滚盲区。
- **矩阵：** ETTB-001～ETTB-022全22项均标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，逐项列出测试方法名。
- **最终CI：** [Knowledge Quality Run 46682301487](https://github.com/rexyll/cnc-knowledge/actions/runs/46682301487)，1601 tests / 41 skipped；CH12成功；知识质量0 errors / 5 warnings；strict lint 0 errors；CH17离线30/30。
- **生产限制：** 未部署OTR私钥硬件分持、实际离线签名人员/设备、WORM、透明日志、TPM/HSM/KMS、生产PKI、远端OTR quorum或独立管理员/备份域。共同恢复registry和唯一bootstrap root set仍无法由本地模型自行检测。


## 12. 最终安全补强与复验

- Bootstrap verifier要求sequence=1、previous bundle digest为全零且无revocation。
- Root-of-Roots与External Floor Authority的service ID和Ed25519 public-key fingerprint不得相同。
- 运行时仅使用get_active_service_pins(trusted_now_utc)取得双服务pins；过期/未生效bundle fail-closed，get_state保留作历史审计。
- 新增3项专项测试后，OTR专项总数42项；ETTB-001～ETTB-022全部有测试映射。
- 最终验收：[Knowledge Quality Run 46682301487](https://github.com/rexyll/cnc-knowledge/actions/runs/46682301487)，head 24348192afdfa1d4f0b959996b798030105efdc8；全库1601 tests / 41 skipped；两个必需Job success；CH12成功；知识质量0 errors / 5 warnings；strict lint 0 errors；CH17离线30/30。
