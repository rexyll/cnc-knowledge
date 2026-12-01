# Offline Trust Root与双服务TrustPinBundle引导、轮换及撤销协议

**任务：** Round132-TAI-27  
**状态：** IN_PROGRESS（协议设计及验收矩阵已建立；实现尚未完成）  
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

每个service pin至少绑定\`service_role\`、service ID、cluster ID、epoch、key ID、trust revision、公钥、SHA-256 fingerprint和有效状态。两个service role必须分别且唯一出现；不允许用Root服务pin替代Authority pin，反之亦然。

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
- 历史bundle即使过期，也可用于历史签名/审计验证；过期不抹去其曾经有效的事实。
- \`issued_at <= not_before < expires_at\`，并限制最大bundle有效期，避免无限期pin。

## 8. SQLite registry与回滚边界

参考registry采用文件型SQLite、WAL、FULL synchronous、foreign keys、busy timeout和\`BEGIN IMMEDIATE\`事务CAS。保存：
- root-set bootstrap pin与transition chain；
- 完整TrustPinBundle canonical bytes、digest和签名集合；
- service pin状态/撤销集合；
- install request/idempotency ledger；
- current head及前驱摘要。

每次重启/读取重验完整bundle链、transition链、签名、scope、时间字段与head。两个进程同时安装同一expected floor时只能一个CAS赢家。SQLite触发器或append-only表不等于WORM；共同恢复registry与唯一bootstrap root set为旧快照时，本地服务不能独自识别回滚。

## 9. 当前交付与状态

验收矩阵为ETTB-001～ETTB-022，共22项。当前仅完成协议设计与场景规划，所有场景均NOT_RUN；实现和CI通过后才能更新为LOCAL_SYNTHETIC_TEST_PASS。设计覆盖bootstrap、阈值与成员唯一性、规范摘要、bundle sequence/fork、双service scope、UTC有效窗、正常轮换、epoch变化、紧急撤销、撤销防重激活、RootSet双阈值迁移、SQLite重启/篡改/并发及共同快照回滚盲区。

## 10. 生产边界

- Local-only SQLite registry不代表独立管理、存储或备份故障域。
- OTR成员公钥配置在客户端之外建立；OTR私钥需离线分持，不得放入业务数据库或本仓库。
- 生产要依赖真正独立的管理员/设备/备份域、硬件保护、双人/多方签名、独立UTC时间源、审计介质和恢复演练。
- 本轮不实现生产HSM/KMS/TPM、WORM、透明日志、远端OTR集群或生产PKI，不接入Production Unified schema-v2，不执行机床业务写操作。
- **当前状态：** IN_PROGRESS / NOT_PRODUCTION_VALIDATION。
