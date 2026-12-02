# TrustPinBundle运行时operation context有效期强制门禁

**任务：** Round134-TAI-29  
**状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**实体：** KNOW-000073 / ASSET-000137 / REL-000245  
**依赖：** Round131 External Floor Authority coordinator；Round132 Offline Trust Root与TrustPinBundle；Round133 RuntimeTrustPinSnapshot。

## 1. 问题定义

Round133的RuntimeTrustPinSnapshot已绑定bundle、root-set、scope和validity interval，并提供\`assert_usable(trusted_now_utc)\`。但OperationContext仍公开\`coordinator\`，调用方必须自行记得先调用\`assert_usable\`。这意味着context可以在加载时有效、在之后过期，调用方仍可直接访问raw coordinator开始新的顶层协调操作。

仅仅文档提醒“不要缓存context”不足以构成API约束。Round134将有效期校验移到每个公共协调操作的入口，并停止公开raw coordinator。

## 2. 目标不变量

1. OperationContext不公开raw coordinator、root service或Authority client。
2. 仅允许经过显式operation facade发起协调操作。
3. 每个顶层操作必须显式传入canonical trusted UTC。
4. Facade在调用内部coordinator之前先校验snapshot的not-before/expiry。
5. 时间无效时，Root/Authority方法调用计数必须为0；不能触发网络或存储副作用。
6. 不使用系统时间、环境变量、上一次snapshot时间或服务响应作为隐式trusted UTC。
7. 每个顶层操作从context的同一个captured snapshot取得Root/Authority typed pins；操作中途不单独刷新任何一个pin。
8. 已过期的context不能开始新的顶层操作；bundle rotation后的新操作必须重新创建context。

## 3. Guarded facade API

OperationContext对外提供三个与Round131 coordinator对应的入口：

- \`advance_from_root_receipt(..., trusted_now_utc)\`
- \`recover_and_advance_from_root_request(..., trusted_now_utc)\`
- \`catch_up_from_root_service(..., trusted_now_utc)\`

每个入口按相同顺序工作：

1. 校验调用参数和trusted UTC。
2. 执行\`RuntimeTrustPinSnapshot.assert_usable(trusted_now_utc)\`。
3. 通过私有内部引用调用已绑定该snapshot双typed pins的Round131 coordinator。
4. 返回原coordinator结果，不重新读取Registry、不重新拼接service pins。

禁止OperationContext暴露\`coordinator\`公共属性或通用\`__getattr__\`把未知名称代理给内部coordinator。调用方不能通过缺少trusted UTC的旧调用形式隐式执行操作。

## 4. 时间与单次操作语义

- UTC必须是Round133已采用的canonical秒级\`YYYY-MM-DDTHH:MM:SSZ\`。
- 创建context时检查一次有效窗；每个顶层操作开始时再次检查一次。
- 如果调用时间早于not-before或大于等于expires，入口必须在内部coordinator调用前失败。
- 当一次顶层操作已经通过入口检查后，它使用开始时捕获的同一pair完成该顶层调用；bundle在操作中途轮换，不对正在执行的调用进行半途hot-swap。
- 下一次顶层操作必须显式提供新的trusted UTC并重新创建context，以观察新bundle及新的有效期。
- 本轮不承诺在Python恶意代码、进程内存篡改或调试器存在时仍形成安全边界；私有字段仅用于避免正常调用方误用公开API。

## 5. 测试策略

专项ETRG-001～ETRG-018覆盖：
- raw coordinator不可公开访问；
- 三种入口均要求trusted UTC；
- 有效时间正确转发给Round131 coordinator；
- context创建后到期，三种入口全部在调用内部coordinator前拒绝；
- 时间格式错误、not-before前、expiry边界拒绝；
- 不使用host wall clock作为fallback；
- 拒绝操作时Root/Authority零副作用；
- context固定captured pair，rotation之后旧context不自动换pin；
- 新context能够读取新pair；
- 任意属性/方法不允许透传至内部coordinator。

矩阵中的每项场景均绑定具体测试方法。最终验收：[Knowledge Quality Run 46888013779](https://github.com/rexyll/cnc-knowledge/actions/runs/46888013779)，head `8f6ec3a04c3568f31b6dc46ac49574d8c9c9fe6b`；两个必需Job success；全库1625 tests / 41 skipped；CH12数值资源Job success；知识结构/数据质量0 errors / 5 warnings；strict lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。ETRG-001～ETRG-018全部为LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

## 6. 生产边界

Python私有属性不是进程隔离或防恶意代码机制。本设计避免正常应用调用路径绕过有效期检查，但生产trusted UTC必须来自独立可信时间源；还需要独立OTR bootstrap、硬件密钥治理、部署级授权和审计。local-only测试不能认证生产PKI、HSM/KMS/WORM或独立管理员故障域。


## 7. 最终实现和验证

- **API：** OperationContext不再公开raw coordinator；内部coordinator保存在私有字段`_coordinator`。仅提供advance、recover、catch-up三个显式guarded入口。
- **强制时间：** 每个公共入口都将canonical `trusted_now_utc`列为required keyword-only参数。方法先执行captured snapshot的`assert_usable`，成功后才委派给内部coordinator。
- **零副作用：** expired、not-before或非法UTC在Root/Authority调用之前拒绝；没有系统时钟、snapshot装载时间或服务端响应fallback。
- **captured pair：** 一次顶层操作使用启动时captured snapshot；bundle rotation后不会在运行中间单侧更新pin。后续顶层操作须重新加载context。
- **专项测试：** runtime测试文件24项独立测试方法，ETRG-001～ETRG-018逐项映射；新增测试验证三入口过期零副作用、显式参数、有效时间一次委派、UTC格式及raw coordinator不暴露。
- **最终CI：** [Knowledge Quality Run 46888013779](https://github.com/rexyll/cnc-knowledge/actions/runs/46888013779)：全库1625 tests / 41 skipped；两个必需Job success；CH12 success；knowledge structure/data quality 0 errors / 5 warnings；strict lint 0 errors；CH17 offline 30/30。

## 8. 安全边界

本轮是正常Python应用路径的误用防护，私有字段不是抵御恶意Python代码、反射/调试器或进程内存篡改的安全隔离。系统调用方仍必须提供独立可信UTC；生产需部署可信时间源、OTR独立bootstrap root、硬件密钥治理、部署级权限与审计。不得将local-only验证描述为生产信任根认证。
