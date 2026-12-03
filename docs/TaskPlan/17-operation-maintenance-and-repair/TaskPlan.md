# 17. 操作、维护与维修 — 章节任务计划

**章节编号：** CH17  
**英文名称：** Operation, Maintenance and Repair  
**对应正文：** `docs/17-operation-maintenance-and-repair/`  
**资源归档：** `resouces/17-operation-maintenance-and-repair/`  
**章节范围：** 机床操作规范、开停机、加工准备、日常保养、计划维护、零部件拆装更换、备件策略和维修记录。

> 本文件只拆解本章知识建设任务，统一继承根目录 `TaskPlan.md` 的全部 Guide、Limit、质量标准、资源规则、版权要求和安全要求。

## 1. 章节目标

建立本章节系统化、可验证、可检索且能够与其他知识板块关联的技术资料。按“概念分类—原理结构—参数与型号—工程应用—测试/维护—案例”逐步完善，避免只堆积无上下文的链接或参数表。

## 2. 覆盖范围

- 操作面板、运行模式、程序装载、工件/刀具准备和状态监控
- 每日/每周/每月/年度维护、润滑、冷却液、过滤和清洁
- 部件拆卸、更换、复装、校准、参数备份和复验
- 备件管理、维修工单、保养记录、维护周期和寿命管理

## 3. 任务节点

### CH17-T001 — 建立操作知识框架

- **目标：** 按典型机床类型整理操作流程、状态模式、准备检查和常见操作风险。
- **工作范围：** 操作面板、运行模式、程序装载、工件/刀具准备和状态监控；每日/每周/每月/年度维护、润滑、冷却液、过滤和清洁；部件拆卸、更换、复装、校准、参数备份和复验；备件管理、维修工单、保养记录、维护周期和寿命管理。
- **交付物：** 操作说明目录、开停机/准备检查表。
- **验收标准：** 说明适用机型和控制系统，安全动作有制造商依据。
- **依赖：** CH02、CH07
- **状态：** `IN_PROGRESS`

### CH17-T002 — 建立计划维护体系

- **目标：** 整理维护项目、周期、耗材、检查方法和记录字段。
- **工作范围：** 操作面板、运行模式、程序装载、工件/刀具准备和状态监控；每日/每周/每月/年度维护、润滑、冷却液、过滤和清洁；部件拆卸、更换、复装、校准、参数备份和复验；备件管理、维修工单、保养记录、维护周期和寿命管理。
- **交付物：** 维护矩阵、保养卡、耗材清单。
- **验收标准：** 周期和限值以制造商资料为准，经验建议明确标识。
- **依赖：** CH03、CH04、CH06、CH08
- **状态：** `IN_PROGRESS`

### CH17-T003 — 编制零部件拆装更换专题

- **目标：** 针对可公开的关键部件整理拆装前提、工具、步骤、复装检查和校准。
- **工作范围：** 操作面板、运行模式、程序装载、工件/刀具准备和状态监控；每日/每周/每月/年度维护、润滑、冷却液、过滤和清洁；部件拆卸、更换、复装、校准、参数备份和复验；备件管理、维修工单、保养记录、维护周期和寿命管理。
- **交付物：** 更换指导文档、工具清单、检查点和资源附件。
- **验收标准：** 仅整理具备来源且适合授权人员执行的指导；危险作业明确资质、隔离和安全边界。
- **依赖：** CH04、CH16
- **状态：** `IN_PROGRESS`

### CH17-T004 — 建立维修和备件闭环

- **目标：** 设计维修记录、备件替换、复验、寿命和故障反馈流程。
- **工作范围：** 操作面板、运行模式、程序装载、工件/刀具准备和状态监控；每日/每周/每月/年度维护、润滑、冷却液、过滤和清洁；部件拆卸、更换、复装、校准、参数备份和复验；备件管理、维修工单、保养记录、维护周期和寿命管理。
- **交付物：** 备件主数据、关键度评估、库存/补货、替代件审批、生命周期/停产风险、维修消耗反馈模板；备件管理和跨系统追溯正文。
- **验收标准：** 更换件、参数和复验结果可追踪至设备实例、BOM/部件主数据、库存批次和工单；替代审批有明确适用范围、工程/质量证据及复验记录；库存和停产决策有可追溯数据来源。
- **依赖：** 本章任务1-3、CH18、CH19、CH20
- **状态：** `IN_PROGRESS`


## 4. 章节级交付物

- 章节分类树、术语和知识条目索引。
- 经过来源核验的专题文档及必要的参数/接口/型号数据。
- 与本章相关的图片、动图和完整资料资源，以及资源索引。
- 与机型、零部件、材料、厂商、标准、BOM、算法或故障的跨章节关联。
- 未解决问题、待核验数据和后续研究建议。

## 5. 章节完成验收

本章节只有在任务节点均完成或明确标记延后/不适用，并且至少完成以下检查后，才可整体标记完成：知识覆盖与边界清楚；关键结论有可追溯来源；参数具备单位、版本和适用条件；资源归档和引用正确；跨章节关联建立；安全、版权及保密检查通过；遗留问题有记录。


## 6. 已开展工作与当前状态（2026-11-26）

### CH17-T001 — 第一轮框架与操作准备检查

- 新增正文 docs/17-operation-maintenance-and-repair/overview.md，建立操作、操作者日常维护、计划/状态维护和专业维修边界；覆盖铣床/加工中心、车床/车削中心及特殊配置的资料检索入口。
- 新增资源模板 resouces/17-operation-maintenance-and-repair/operation-readiness-checklist.csv，包含25项设备识别、现场、防护、报警、润滑/冷却/压力系统、工装/程序、运行监视、停机、维护/维修及记录检查项；所有结果初始为NOT_ASSESSED，不包含通用数值限值或强制周期。
- 新建本章ASSET-INDEX.md，登记模板和SRC-000382～SRC-000388来源；更新章节README与资源目录README。
- 依据资料：美国OSHA 29 CFR 1910.147危险能量控制要求；ISO 16090-1:2022及其第三版工作草案目录；ISO 23125:2015目录；Haas官方手册索引、铣床安全说明和车床维护计划。法规/标准仅在其适用范围内引用；厂商资料只作对应产品族示例。
- **未完成项：** 当前没有指定目标机床型号、控制系统版本、配置和受控操作/维护手册，因此没有编写型号级开机步骤、维护周期、润滑剂/冷却液规格、压力/扭矩/温度限值，也未将模板标记为可直接执行的SOP。
- **状态：** CH17-T001保持IN_PROGRESS；下一步需选定至少一个具体机床系列并取得现行官方操作/维护手册，再将检查项映射到具体条款、周期和判定标准。CH17-T002～T004保持TODO。


## 6.2 CH17-T001 维修工作流与记录闭环扩展（2026-11-25）

- 新增正文 `docs/17-operation-maintenance-and-repair/repair-workflow-and-records.md`，明确维修边界、分类、报修证据、风险评估/危险能量控制、OEM文件和人员授权、诊断接口、维修变更追溯、维修后复验、放行与工单关闭。
- 新增 `repair-work-order-template.csv` 与 `post-repair-verification-matrix.csv` 两份原创空白模板；与既有25项开机准备表一起登记为CH17资源实体。
- 新增来源SRC-000389（ISO 17359:2018状态监测计划一般指南）和SRC-000390（ISO 230-2:2014/Amd 1:2016单个数控轴定位准确度与重复定位测试方法入口）。两项均只保存官方目录元数据与链接，不复制标准全文。
- 本文将具体报警/根因诊断交由CH18；不提供任何型号级拆装步骤、能量隔离操作步骤、参数、维护周期或统一验收阈值。维修后的测试范围需按维修影响分析、OEM文件和合同/适用标准确定。
- **未完成项：** 尚无目标机床型号、序列范围、CNC/PLC软件版本及受控OEM服务手册；未形成型号级维修SOP、部件兼容替换表、真实工单或实测复验报告。
- **CI验收：** [GitHub Actions Run 45546453542](https://github.com/rexyll/cnc-knowledge/actions/runs/45546453542) 两个Job均success；知识库单元测试5/5、strict lint 0 errors。CH12数值资源回归测试143/143通过，但不代表CH17现场或实机维修验证。
- **状态：** CH17-T001继续IN_PROGRESS；CH17-T002～T004保持TODO。此切片只完成通用维修管理框架和记录模板，不代表本章维修研究完成。


## 6.3 CH17-T002 计划维护框架与模板第一轮（2026-11-25）

- 新增正文 `docs/17-operation-maintenance-and-repair/maintenance-management-system.md`，建立维护策略分类、日历/运行小时/循环/状态/事件触发、周期来源优先级、到期/延期管理、子系统任务分类、状态监测、保养记录和耗材追溯方法。
- 新增三份原创空白CSV：维护任务矩阵、维护卡、维护耗材登记；另新增Haas车床RD0035（Revision A-04/2026）精选维护项目实例CSV。四份资源全部归档于本章 `resouces/` 并登记ASSET-000011～ASSET-000014。
- 更新SRC-000388的官方维护页URL、文档修订和章节定位；保留SRC-000389作为状态监测通用指南入口。
- **边界：** 通用矩阵的OEM周期/阈值/规格全部留空；Haas精选实例只用于说明制造商维护计划具有产品族/配置特异性，不得推广到其他品牌或未核对的Haas机型。无用户目标机床型号，因此尚未激活具体设备维护任务。
- **未完成项：** 未取得用户目标机型手册、未建立该机型运行小时/循环计数映射、未填写具体油液/滤芯料号和储存参数，也没有真实保养记录或现场执行证据。
- **实施提交：** `ecc70ca326fccacab6ed3036fdf5802309c7bb95`；CSV字段对齐修正提交：`97340c9dfa1f6c77a5120c85c40e772b29b16eca`。
- **CI验收：** 修正后的提交 `97340c9dfa1f6c77a5120c85c40e772b29b16eca` 对应 GitHub Actions [Run 45548286906](https://github.com/rexyll/cnc-knowledge/actions/runs/45548286906) completed/success。Knowledge structure and data quality：5/5单元测试通过、`knowledge_lint --strict` 为 PASS（0 errors），检查22章、138个Markdown、450条内部链接、152条实体、240条关系、387条来源、727处来源引用和22条覆盖记录；CH12 numerical resource tests：143/143通过。该CI不代表CH17现场保养或实机验证。
- **状态：** CH17-T002保持IN_PROGRESS；待目标机型和受控OEM维护手册确定后继续型号级映射与现场流程审查。


## 6.4 CH17-T003 部件更换工作包框架第一轮（2026-11-25）

- 新增正文 docs/17-operation-maintenance-and-repair/component-replacement-work-package.md（KNOW-000023），建立单次部件更换工作包、作业前置停工点、设备/部件身份、OEM文件映射、风险与授权、拆前基线、工具量具、替代兼容性、复装记录、校准、维修后验证和放行闭环。
- 新增三份原创空白CSV资源：component-replacement-work-package-template.csv（ASSET-000015）、component-tool-and-measurement-register-template.csv（ASSET-000016）、component-interface-and-replacement-compatibility-template.csv（ASSET-000017），均归档于本章 resouces 目录。
- 内容只定义记录和审核框架；拆卸/安装顺序、吊装方法、紧固/预紧数值、介质规格、参数和验收阈值均要求引用目标机型现行OEM文件或批准工程资料。缺少关键证据时保持BLOCKED。
- **未完成项：** 用户尚未指定机床型号、序列范围、选件、控制系统版本和受控OEM服务手册；未形成任何型号级拆装步骤、部件替代批准或真实维修/校准/实机验收记录。
- **状态：** CH17-T003保持IN_PROGRESS；本轮只完成通用框架和空白模板，不表示关键部件更换研究或现场维修指导完成。

- **实施提交：** 852bf193dffc7cc3dda31ae9de7da61961267e4c；计划、索引与覆盖度同步提交：200620804124e88a7adf97f78908aabb69f8e3ff。
- **CI验收：** 实施提交Run 45551283372、同步提交Run 45551345376均completed/success；两个Run的知识结构与数据质量、CH12数值资源回归Job全部通过。此CI不表示现场或实机维修验证。


## 6.5 CH17-T003 关键部件族影响分析与复验矩阵（2026-11-25）

- 新增正文 docs/17-operation-maintenance-and-repair/component-family-impact-assessment-and-verification.md（KNOW-000024），将关键部件更换审查细化为九类部件族：主轴、伺服/编码器/驱动、滚珠丝杠/支撑轴承、直线导轨、刀库/换刀/刀塔、卡盘/夹持、液压/气动、润滑/冷却/排屑、CNC/PLC/I/O/传感器。
- 新增原创资源 component-family-impact-verification-matrix-template.csv（ASSET-000018），共57条审查项目、20列；逐项预留拆前基线、兼容性证据、OEM程序、危险能量/风险审核、复验域、验证方法、接受准则、责任专业、停工点、适用性和结果字段。
- 矩阵仅为审查提示，初始适用性/结果为TO_BE_ASSESSED/NOT_TESTED；不表示全部行均适用，不给出机型级拆装动作、吊装/扭矩/预紧参数、润滑介质或验收限值。
- **未完成项：** 尚未指定目标机床和配置，也未取得现行OEM服务文件，故没有完成型号级映射、部件替代批准、实际测量或现场/实机验证。
- **状态：** CH17-T003保持IN_PROGRESS。

- **实施提交：** 698efeecde445e2f63fba7c561c28d7f686369d8；计划/索引/覆盖度同步提交：eb296e24f92a800ac89474da3e7eda9ac719ccb4。
- **CI验收：** 实施提交Run 45556482627和同步提交Run 45556547468均completed/success；两次运行的知识结构/数据质量、strict lint及CH12数值资源Job全部通过。该CI不代表CH17现场或实机维修验证。


## 6.6 CH17-T003 主轴、伺服与滚珠丝杠专项更换工作包（2026-11-25）

- 新增正文 docs/17-operation-maintenance-and-repair/spindle-servo-ballscrew-specialized-replacement-work-packages.md（KNOW-000025），分别细化主轴单元、伺服电机/编码器、滚珠丝杠/支撑轴承的基线、兼容性、风险控制、参数恢复和维修后复验边界。
- 新增三份原创专项CSV工作包：spindle-replacement-work-package-template.csv（ASSET-000019，18检查项/35列）；servo-motor-encoder-replacement-work-package-template.csv（ASSET-000020，17检查项/35列）；ballscrew-support-bearing-replacement-work-package-template.csv（ASSET-000021，17检查项/35列）。
- 三份表采用相同的35字段骨架，将工作包元数据、部件身份、旧/新件替代批准、OEM程序、关键值来源、验收判据、责任专业、危险能量停工点、实测结果与偏差记录分开；各专项检查内容不同。
- **安全与适用边界：** 未提供型号级拆装顺序、吊装/支撑方法、放电/隔离步骤、紧固扭矩、轴承/螺母预紧、润滑介质或验收阈值。必须映射到具体机床序列范围、OEM受控文件和现场风险评估。
- **状态：** CH17-T003保持IN_PROGRESS；本轮只完成三个部件族的通用专项工作包模板，尚无用户目标机型和现场更换证据。

- **实施提交：** a5c3829d4c8fc4cd63bf1b1dbd0a3a57a52a0fec；计划/索引/覆盖度同步提交：8c08cc78f3ccf0497a319b2f01669098e68910ba。
- **CI验收：** 实施提交Run 45557662316和同步提交Run 45557733024均completed/success；知识结构/数据质量、strict lint及CH12数值资源回归Job全部通过。该CI不代表CH17现场或实机维修验证。


## 6.7 CH17-T003 刀库/换刀、卡盘夹持与液压气动专项更换工作包（2026-11-25）

- 新增正文 `docs/17-operation-maintenance-and-repair/atc-chuck-hydraulic-specialized-replacement-work-packages.md`（KNOW-000026），将自动换刀/刀库/刀塔、卡盘/工件夹持、液压/气动动力单元细化为三个专项审查域，并定义G0–G7控制门。
- 新增三份原创35列CSV：`atc-tool-magazine-turret-replacement-work-package-template.csv`（ASSET-000022，20项）、`chuck-workholding-replacement-work-package-template.csv`（ASSET-000023，18项）、`hydraulic-pneumatic-unit-replacement-work-package-template.csv`（ASSET-000024，20项）。
- 模板仅为待评估/未测试审查入口；不提供刀库相位/换刀步骤、夹持力/压力/转速、液压设定、蓄能器处置、泄压/排气动作或通用验收限值。所有技术数据和现场步骤需绑定具体机床序列范围、OEM受控文件、批准工程变更与风险评估。
- **状态：** CH17-T003保持IN_PROGRESS；无目标机型和现行OEM服务文件，未形成型号级维修SOP、替代批准或现场/实机验证。


## 6.8 CH17-T004 备件管理与生命周期闭环第一轮（2026-11-25）

- 新增正文 `docs/17-operation-maintenance-and-repair/spare-parts-management-and-lifecycle.md`（KNOW-000027），建立备件主数据、关键度评估、库存补货、替代件审批、生命周期/停产风险和维修工单消耗反馈六类对象及端到端闭环。
- 新增六份原创空白CSV：备件主数据（ASSET-000025，38列）、关键度评估（ASSET-000026，32列）、库存与补货（ASSET-000027，40列）、替代审批（ASSET-000028，36列）、生命周期/停产风险（ASSET-000029，31列）、维修消耗反馈（ASSET-000030，34列）。
- **数据与安全边界：** 模板不创建真实PART/PRODUCT/MINST，不填备件料号、供应商、采购价格、交期、库存余额、关键度评分、补货参数或替代结论。安全相关部件的决策必须服从适用法规、OEM/合同与企业风险审批；替代件需限定机型/序列/配置/BOM范围并取得适用技术审批和验证。
- **未完成项：** 尚无目标机型受控BOM/OEM备件目录、企业库存/消耗历史、正式供应商交期、PCN/EOL通知和真实维修工单，尚未激活具体库存策略或替代批准。
- **状态：** CH17-T004保持IN_PROGRESS；后续需导入授权数据并由设备、工程、质量、采购和仓储角色完成审核与系统映射。



## 6.9 CH17-T004 备件系统集成、字段映射与数据治理第二轮（2026-11-25）

- 新增正文 `docs/17-operation-maintenance-and-repair/spare-parts-system-integration-and-data-governance.md`（KNOW-000028），补充ERP/CMMS/EAM/PLM/PDM系统职责候选、字段级SoR与外部键、静态知识对象和业务事务对象边界、库存事件对账、数据质量规则、库存策略输入及RACI/状态治理。
- 新增 `spare-parts-enterprise-system-field-mapping-template.csv`（ASSET-000031，27列表头空模板）、`spare-parts-data-quality-and-reconciliation-rules.csv`（ASSET-000032，16条/14列建议规则）、`spare-parts-stock-policy-decision-template.csv`（ASSET-000033，35列表头空模板）。
- **规则及参数边界：** 16条规则均为PROPOSED，需企业数据所有者确认适用性、阻断模式、检测频率、阈值/容差来源和处置责任；库存策略模板不填写安全库存、订货点、最小/最大量、MOQ或复核周期数值。字段权威系统、映射和RACI均未预先指定。
- **模型边界：** 复用当前已有MACHINE、MINST、BOM、PART、PRODUCT、VENDOR、DOC、ASSET及其支持的关系类型。采购单行、收货、库存移动、批次、预留、维修工单和审批实例仍属于源系统事务对象，不伪装成知识实体；本轮不修改全库Schema。
- **未完成项：** 尚未连接任何ERP/CMMS/EAM/PLM，不含真实企业记录、设备配置、供应商交期、库存、交易、工单或经批准的库存策略；企业级映射和对账需待授权数据输入后完成。
- **状态：** CH17-T004保持IN_PROGRESS。


## 6.10 CH17-T004 备件实物流转、事务控制与责任矩阵第三轮（2026-11-25）

- 新增正文 `docs/17-operation-maintenance-and-repair/spare-parts-physical-flow-and-transaction-controls.md`（KNOW-000029），定义备件从需求提出、配置确认、采购收货、质量放行、仓储预留/发料、现场安装、旧件回收/返修/报废、盘点对账至PCN/EOL评估的业务控制链。
- 新增 `spare-parts-transaction-lifecycle-control-matrix.csv`（ASSET-000034，16事件/23列）和 `spare-parts-raci-approval-matrix-template.csv`（ASSET-000035，16活动/16列）。RACI中的角色分配是项目建议，全部PROPOSED，须企业组织与授权制度批准。
- **流程控制：** 区分物理事件、系统过账和技术/质量状态；明确定义事件身份、业务时间、过账时间、数量/单位、库存状态桶、设备/BOM/工单关联、证据、幂等和冲销链。未检/隔离物料不可计为可用；未批准/超范围替代不可发放；旧件不得直接返可用库存。
- **边界：** 流程矩阵不代表已连接ERP/CMMS/EAM或创建真实事务；没有定义企业实际状态代码、盘点频率/容差、授权人员和例外SLA。机型级维修动作必须遵循OEM受控程序、现场风险评估和危险能量控制，不以模板替代SOP。
- **状态：** CH17-T004继续IN_PROGRESS，待真实系统事件样本、企业授权RACI、受控BOM/OEM及现场维修工单映射后继续。


## 6.11 CH17-T004 备件端到端验收场景与测试证据第四轮（2026-11-25）

- 新增正文 `docs/17-operation-maintenance-and-repair/spare-parts-end-to-end-acceptance-testing.md`（KNOW-000030），建立L0静态、L1规则、L2集成/SIT、L3业务/UAT及L4上线准备分层验收方法，定义合成数据集、隔离环境、结果状态、缺陷管理和发布门槛。
- 新增 `spare-parts-end-to-end-acceptance-test-matrix.csv`（ASSET-000036，30用例/24列）和 `spare-parts-acceptance-test-execution-record-template.csv`（ASSET-000037，30列表头空模板）。
- **场景覆盖：** 外部键/BOM适用性、采购/部分收货、检验放行、库存数量/在途、单位换算、幂等、替代边界、发料与安装消耗、批次追溯、返修报废、盘点差异、PCN/EOL、权限、SoR冲突、敏感字段和事件恢复。
- **边界：** 30个场景均为NOT_RUN，不代表已执行SIT/UAT或真实业务测试；执行记录模板为空。所有测试须使用获授权的非生产环境和合成/获准脱敏数据。现场维修仍须服从OEM受控程序、人员授权和危险能量控制，不能以测试矩阵替代机床SOP。
- **状态：** CH17-T004保持IN_PROGRESS；待企业授权系统环境、字段映射/SoR和合成数据集冻结后执行测试并补录证据。

## 6.12 CH17-T004 备件合成测试数据与环境就绪规范第五轮（2026-11-25）

- 新增正文 `docs/17-operation-maintenance-and-repair/spare-parts-synthetic-test-data-and-environment-readiness.md`（KNOW-000031），规定数据集标识/版本/生成器/冻结与校验、合成对象及依赖关系、业务时间/接收时间/重放顺序、L0～L4环境隔离、最小权限、秘密管理、备份恢复、重置和清理。
- 新增三份原创CSV：`spare-parts-synthetic-test-dataset-manifest-template.csv`（ASSET-000038，29列表头空模板）；`spare-parts-test-environment-readiness-checklist.csv`（ASSET-000039，22项/11列，全部NOT_ASSESSED）；`spare-parts-test-fixture-cross-reference-template.csv`（ASSET-000040，27列表头空模板）。
- **模型边界：** 复用现有MACHINE/MINST/BOM/PART/PRODUCT/VENDOR等静态概念；PO行、收货、检验、库存流水、预留、维修工单、审批和PCN/EOL事件只作为测试环境事务/夹具，不新增全库实体类型或关系谓词。
- **安全与环境边界：** 默认纯合成数据；脱敏数据需单独批准。L2/L3必须使用经批准的隔离非生产环境、专用身份、测试端点、秘密管理、非生产快照/恢复及清理证据；禁止生产写入、真实供应商/客户通知和生产机床动作。
- **未完成项：** 尚未取得企业非生产环境授权、正式角色及网络隔离证据；尚未生成/冻结企业专用合成数据集，也未执行备件30项SIT/UAT（仍全部NOT_RUN）。本轮模板不代表环境就绪或测试通过；CH17-T004保持IN_PROGRESS。

## 6.13 CH17-T004 备件合成测试夹具基线与30项用例映射第六轮（2026-11-25）

- 新增 `docs/17-operation-maintenance-and-repair/spare-parts-synthetic-fixture-baseline-v1.md`（KNOW-000032），建立数据集 `SPAREPARTS-SYN-BASE-001` v1.0.0 的固定静态合成夹具、隔离重置、使用限制和事件时间语义。
- 新增 `spare-parts-synthetic-fixture-baseline-v1-manifest.csv`（ASSET-000041，29列/1行，DRAFT）；`spare-parts-synthetic-fixture-baseline-v1.csv`（ASSET-000042，89条记录/27列，67对象+22事件）；`spare-parts-synthetic-fixture-test-case-coverage-v1.csv`（ASSET-000043，30用例/11列，SPAT-001～SPAT-030全部映射）。
- **数据与事务边界：** 所有ID均为虚构SYN-/FX-/EVT-标识，没有导入生产或脱敏源数据。采购、收货、库存、维修工单、审批和生命周期项目仅作为测试夹具/业务事件，不扩展全库静态知识实体Schema。数量和换算比例只用于测试逻辑，不是企业库存策略或机械技术参数。
- **版本和BOM边界：** 数据集版本1.0.0，当前DRAFT、未获批准、未冻结至环境。BOM R1在2026-01-01至2026-06-30（含）有效，R2自2026-07-01起有效，仅供日期边界测试。
- **未完成项：** 尚未开发/运行fixture validator，未批准企业非生产环境，未执行任何SPAT用例；30项状态保持NOT_RUN。CH17-T004继续IN_PROGRESS。

## 6.14 CH17-T004 备件合成夹具本地静态校验器第七轮（2026-11-25）

- 新增 `scripts/spare_parts_fixture_validator.py`，纯Python标准库、本地静态运行；验证四份输入CSV的列结构/字段、数据集ID与版本、合成标记、ID唯一、对象引用、30项用例覆盖和双向夹具引用、BOM有效期不重叠、事件时间戳/时区/接收顺序/序号及显式乱序标记。
- 新增 `tests/test_spare_parts_fixture_validator.py`，新增9项回归测试；CI现自动执行单元测试、夹具校验及JSON报告Artifact归档。
- 运行报告数据：89条夹具（67对象/22事件）、89个唯一ID、30项用例映射、2个BOM修订、17个重置组；10项校验PASS、0错误。发现5条延迟投递、1条显式乱序事件。
- **状态边界：** 校验器只证明夹具文件内部结构与映射一致；数据集仍DRAFT，企业环境和测试层级未批准，30项业务用例仍NOT_RUN。未连接企业系统、未执行SIT/UAT/HIL/实机测试。
- **CI：** [Run 45588285648](https://github.com/rexyll/cnc-knowledge/actions/runs/45588285648)两个Job均成功；报告Artifact [JSON验证报告](https://github.com/rexyll/cnc-knowledge/actions/runs/45588285648/artifacts/15009916943)。

## 6.15 CH17-T004 备件测试场景重置配置与本地包生成器第八轮（2026-11-25）

- 新增 `spare-parts-synthetic-fixture-reset-profiles-v1.csv`（ASSET-000044，30行/15列），逐SPAT用例明确直接夹具、依赖闭包、事件、reset group、幂等键和文件包清理范围；由场景映射和夹具关系确定性推导。
- 新增 `scripts/spare_parts_fixture_loader.py`，校验源数据集与重置配置一致后生成单用例或全部30个本地场景包；对象按父先子后排序，事件按接收时间/序号排序。
- 每个本地场景包包含scenario-manifest、fixtures/objects/events CSV、load-plan和PLAN_ONLY reset-plan；目标目录存在时拒绝覆盖。工具没有企业系统适配器，不访问数据库/API/队列，不执行任何企业重置/删除。
- 新增 `tests/test_spare_parts_fixture_loader.py`，验证单场景、全30场景、父子顺序、重置计划、未知用例、拒绝覆盖、配置篡改和源数据不变；CI全量打包和Artifact归档。
- **边界：** 30项业务测试仍NOT_RUN；数据集仍DRAFT；22项环境检查仍NOT_ASSESSED。CH17-T004保持IN_PROGRESS。

## 6.16 CH17-T004 备件场景包完整性校验与离线事件投影第九轮（2026-11-25）

- 新增 `scripts/spare_parts_scenario_runner.py`：独立重建场景包，逐文件验证内容与哈希，复核源夹具引用闭包、纯合成字段、对象/事件分区及事件接收顺序；缺失/额外文件、内容漂移或符号链接均失败关闭。
- 显式维护22类事件离线行为目录；重复消息必须保留原事件引用且零增量，迟到冲销不得删除原事件，乱序必须显式标记，非库存事件不得改变库存桶。
- 使用Decimal对夹具声明的期望数量变化做reset_group隔离投影；无企业初始库存快照和库存口径，不计算期末库存/可用量，也不跨组求和。
- 新增11项执行器专项测试；CI共33项单测通过，生成并检查30个场景包，离线模拟30/30、0失败，报告Artifact归档。
- **边界：** simulation PASS不是业务验收，business_rule_assertions=NOT_EVALUATED，30项业务测试NOT_RUN；无企业系统适配器、无数据库/API写入、无SIT/UAT/HIL/实机运行。CH17-T004保持IN_PROGRESS。

## 6.17 CH17-T004 独立库存状态机内核与双边转移契约第十轮（2026-11-25）

- 新增 `scripts/spare_parts_inventory_state_model.py`：通用双边库存账户转移内核，采用Decimal，检查账户完整性、正数数量、单位、来源余额非负、数量守恒及失败原子性；内核无企业系统适配器。
- 新增 `spare-parts-inventory-state-transition-contract-v1.csv`（ASSET-000045，22类事件）。来源账户、目标账户、单位字段、批准人和批准依据均未预填，状态全部NOT_APPROVED。
- 新增9项专项测试；CI校验22类事件契约唯一、审批门禁失败关闭，并上传就绪报告Artifact。
- **模型边界：** 现有单桶期望增量不具备双边分录信息；库存快照缺少完整物料/批次/库位期初余额。不得由模型自行推断业务规则或期末库存。CH17-T004保持IN_PROGRESS。

## 6.18 CH17-T004 期初状态与库存维度候选模型第十一轮（2026-11-25）

- 新增ASSET-000046候选账户字典：将实物数量账户、外部对方账户、非实物备忘/承诺账户和观察记录分开；所有13类候选均PROPOSED_NOT_APPROVED。
- 新增ASSET-000047候选维度字典：物料、批次、库位、所有权、质量状态、单位、工单和采购行等候选维度；适用性与必填性均待批准。
- 新增ASSET-000048期初余额空白模板：只有表头，无预填库存数量；要求源系统、源记录、截止时间/时区、提取时间、哈希、单位换算及批准依据。
- 新增ASSET-000049期初状态场景矩阵：针对9个代表性测试场景登记所需期初输入与守恒断言；全部PROPOSED_NOT_APPROVED、NOT_RUN。
- **边界：** 不把预留/分配/采购承诺混入实物数量；不假定企业账户字典或库存维度；无获批期初余额，禁止计算期末库存或启用22类转移契约。CH17-T004继续IN_PROGRESS。

## 6.19 CH17-T004 多维库存余额内核与事件回放第十二轮（2026-11-25）

- 新增 scripts/spare_parts_multidimensional_inventory.py：余额键包含账户/物料/批次/库位/所有权/状态/单位；使用Decimal；同物料/批次/库位/所有权/单位下执行双边转移；跨库位、物料、批次、所有权及单位变化失败关闭。
- 新增显式单位换算记录接口：仅APPROVED且包含批准人/批准依据的换算记录可计算；内核不自动套用换算。
- 新增纯合成期初快照装载器：仅接受synthetic_only=TRUE且snapshot_status=SYNTHETIC_TEST_ONLY的行，要求reset_group，拒绝企业快照。
- 新增事件顺序与ID检查、整批回放原子性；新增14个专项unittest方法，覆盖ASSET-000050中的17个断言场景。
- CI运行模型自检并归档报告；自检状态BLOCKED_PENDING_ENTERPRISE_APPROVAL，business_rule_assertions=NOT_EVALUATED。
- **边界：** 不执行企业业务规则、不计算企业期末库存、不连接外部系统。CH17-T004继续IN_PROGRESS。

## 6.20 CH17-T004 不可变库存事件账本与时点重建第十三轮（2026-11-25）

- 新增 `scripts/spare_parts_inventory_event_ledger.py`：内存追加式账本，记录event_id、business_event_id、source_system_id、idempotency_key、business_time、ingestion_time、事件类型、双边余额键、Decimal数量及冲销引用。
- 同幂等键同载荷重复投递为NO_OP；幂等键载荷冲突、跨幂等键重复event_id拒绝。迟到/乱序事件按接收顺序留档，余额重建按业务时间与账本序号排序；可选known_at_cutoff还原某知识时点。
- 冲销只能新增REVERSAL事件，必须引用已存在TRANSFER、精确反向键和相同数量；原事件不可修改。当前模型仅支持一次完整冲销，不定义部分冲销/多次补偿政策。
- 从显式合成期初余额重建截止时点投影，提供账本记录与余额投影核对；禁止跨单位、跨reset group或全局总额汇总。
- 新增18个断言场景及专项测试，CI运行self-check并上传JSON报告；报告保持BLOCKED_PENDING_ENTERPRISE_APPROVAL、business_rule_assertions=NOT_EVALUATED。
- **边界：** 仅内存、非持久化WORM账本；不连接消息队列/ERP/WMS/CMMS，不提供企业审计留存、并发/权限或签名能力。CH17-T004继续IN_PROGRESS。


## 6.21 CH17-T004 库存事件账本完整性链与快照恢复第十四轮（2026-11-25）

- 新增 scripts/spare_parts_inventory_ledger_integrity.py：规范化JSON序列化；时间统一UTC微秒ISO-8601，Decimal统一定点字符串，维度键字段显式编码。
- 每条事件计算SHA-256内容摘要，并将前序链头与当前摘要组合为链哈希；校验ledger_sequence连续性、事件ID/幂等键唯一性、事件内容、前序链和最终链头。
- 快照记录schema_version、ledger_sequence、链头、业务/知识截止时点、合成期初余额、余额投影及snapshot_hash。恢复先验证快照和账本前缀，再回放后续事件，并与全量重放结果比较。
- 若后续到达事件的business_time不晚于快照截止时点，恢复失败并要求从期初余额全量重建；业务截止时点不得倒退。未知版本、链头不匹配、摘要损坏和序号缺口均失败关闭。
- 新增ASSET-000052及15个纯合成测试场景，13个专项unittest方法；CI运行自检并归档报告。
- **限制：** 哈希链不是数字签名、WORM或法律意义防篡改；不具备外部信任根、生产持久化、访问控制、职责分离和并发保护。业务规则仍NOT_EVALUATED，审批门禁保持BLOCKED_PENDING_ENTERPRISE_APPROVAL，CH17-T004继续IN_PROGRESS。

- **CI验收：** GitHub Actions Run 45629680465 completed/success；Knowledge structure and data quality与CH12 numerical resource tests两个Job均成功；全库87个unittest方法通过，完整性/快照专项13项通过。自检报告显示2条事件封链、快照后增量回放1条、与全量重放一致。Artifact ch17-inventory-ledger-integrity-45629680465。


## 6.22 CH17-T004 库存事件账本本地持久化与故障恢复第十五轮（2026-11-25）

- 新增 scripts/spare_parts_inventory_ledger_persistence.py：代际目录写入ledger.json、snapshot.json和COMMIT.json；对文件执行flush/fsync并同步目录，最后通过同目录临时CURRENT指针+os.replace原子发布已提交代际。
- 恢复只读取CURRENT指定代际，验证指针版本、generation标识、COMMIT状态、账本/快照文件SHA-256、事件链、快照摘要和提交元数据，再重建AppendOnlyEventLedger。
- 故障注入覆盖账本写后、快照写后、代际目录rename后、CURRENT替换前；证明未发布代际不会成为当前版本，旧CURRENT在下一代发布失败时仍可恢复。增加损坏文件、缺失提交标记、未知版本、路径穿越和重复代际测试。
- 新增ASSET-000053及11个纯合成故障场景，11个专项unittest方法；CI自检只在临时目录完成，不写生产数据。
- **边界：** 原子rename/fsync耐久性依赖OS/文件系统/挂载/设备；无多进程锁、数据库事务、分布式共识、WORM、签名、外部信任根、异机复制和密钥管理。CH17-T004继续IN_PROGRESS，业务规则NOT_EVALUATED，审批门禁BLOCKED_PENDING_ENTERPRISE_APPROVAL。

## 6.23 CH17-T004 库存账本并发写入控制与多进程恢复一致性第十六轮（2026-11-25）

- 在本地代际持久化中引入POSIX fcntl.flock跨进程排他锁；锁超时失败关闭，进程退出/崩溃由内核释放锁。锁文件保留不等于锁占用。
- 增加expected_current_generation compare-and-swap：持锁后读取CURRENT并与调用者预期比较；过期写入者拒绝提交。默认*不启用CAS，None要求当前无提交代际。
- 新增并发两个进程竞争、CAS唯一胜者、陈旧写入冲突、锁超时、进程崩溃自动释放和中断后再提交测试；新增5个专项unittest方法。
- CI多进程自检：2个独立写入者、1个COMMITTED、1个CONFLICT，恢复CURRENT成功。Run 45635237388两个Job均success，全库103个unittest方法通过；Artifact ch17-inventory-ledger-concurrency-45635237388。
- **平台限制：** 当前使用POSIX flock，Windows原生锁未实现；advisory lock要求写入者遵守协议，网络文件系统锁语义需单独验证；不是分布式锁，不保护绕过模块的外部写入。
- CH17-T004保持IN_PROGRESS；业务断言NOT_EVALUATED；审批门禁BLOCKED_PENDING_ENTERPRISE_APPROVAL。


## 6.24 CH17-T004 库存账本读取一致性、并发读取与代际生命周期管理第十七轮（2026-11-25）

- **状态：** IN_PROGRESS；仅完成本地POSIX合成模型和静态测试矩阵，不提升CH17-T004整体状态。
- **实现：** scripts/spare_parts_inventory_ledger_persistence.py 的 recover_current() 在完整读取/验证CURRENT所指代际期间持有 .gc.lock 共享锁；garbage_collect_generations() 先取 .writer.lock 排他锁，再取 .gc.lock 排他锁，避免读取中删除及清理已rename但尚未切换CURRENT的在途代际。
- **保留策略：** CURRENT始终保留；至少保留最近 keep_last 个已验证代际（最小1）；不删除年龄小于 minimum_age_seconds 的代际。只有COMMIT身份正确且ledger/snapshot摘要一致的目录可被回收；未验证条目跳过。
- **删除门禁：** 默认 apply=False，CLI默认输出dry-run计划；仅显式 --gc-apply 执行删除。先rename至 .gc-trash-* 再递归删除，后续apply可处理异常退出留下的trash；不自动清理 .staging-*。
- **测试：** 新增ASSET-000055，10个纯合成测试场景；新增6个unittest方法，全库109项通过。含读写/回收多进程压力和活动读锁阻止GC用例。
- **CI：** 代码实现与测试修复提交 a9d5b094dddb15b476d9b2e5f9e02f85163b52e8 对应Run 45641575977，Knowledge structure and data quality及CH12 numerical resource tests两个Job均completed/success；持久化self-check报告reader GC exclusion、dry-run、retention/recovery均PASS。
- **限制：** POSIX advisory flock协作模型；Windows原生文件锁、NFS/SMB、跨主机分布式锁、企业备份/留存期限/删除审批均未验证。纯临时目录、无企业连接/生产写入；业务断言NOT_EVALUATED，execution_status=BLOCKED_PENDING_ENTERPRISE_APPROVAL。


## 6.25 CH17-T004 库存账本备份完整性与隔离恢复演练第十八轮（2026-11-25）

- **状态：** IN_PROGRESS；新增本地纯合成备份/校验/恢复机制，不改变企业审批门禁。
- **实现：** create_backup() 从CURRENT指向的已提交代际创建独立备份目录；BACKUP.json清单包含backup ID、源代际、UTC时间、文件大小/SHA-256、账本记录数、链头及清单自身摘要。创建过程持有源存储.gc.lock共享锁，备份暂存目录fsync后原子发布。
- **验证：** verify_backup() 检查目录精确文件集合、普通文件/非符号链接、清单摘要、文件大小和SHA-256、COMMIT身份、事件哈希链、快照和对应账本前缀以及事件重建。
- **恢复：** restore_backup() 只接受新建或空白隔离目标目录；验证后恢复原代际文件，先发布代际目录，最后原子切换CURRENT；不覆盖非空目录。中断在CURRENT之前时只留下孤立代际。
- **资源与测试：** 新增ASSET-000056，10个纯合成测试场景；新增6个专项unittest，全库CI共116项测试通过。覆盖备份篡改、清单篡改、创建中断、源代际被GC后恢复、非空目标拒绝覆盖、恢复中断和路径隔离。
- **CI：** 实现提交 0fdef80a2da217c0fbd622f3185fb820287be8f5 对应Run 45643219363，两个Job均completed/success，全库116个unittest通过，备份验证/隔离恢复self-check均PASS；文档同步提交 2f6cdb72418582c94035e4359a9171b1fcd4f1b8 对应Run 45643684590，Knowledge structure and data quality与CH12 numerical resource tests两个Job均completed/success。
- **限制：** 未实现备份加密、数字签名/外部信任根、异地副本、对象存储/WORM、介质恢复、企业RPO/RTO或真实灾备演练。仅POSIX本地临时目录合成数据，无企业连接/生产写入；30项企业业务测试仍NOT_RUN，业务断言NOT_EVALUATED，审批门禁BLOCKED_PENDING_ENTERPRISE_APPROVAL。


## 6.26 CH17-T004 库存备份保留、RPO/RTO、安全与灾备治理第十九轮（2026-11-26）

- **状态：** IN_PROGRESS；交付供应商中立的治理模板和结构校验，不代表企业备份政策已获批准。
- **知识条目：** 新增KNOW-000033《数控机床备件库存账本备份治理、RPO/RTO与灾备验收》。
- **资源：** ASSET-000057备份保留策略、ASSET-000058 RPO/RTO目标、ASSET-000059加密/密钥管理、ASSET-000060异地存储评估、ASSET-000061恢复演练验收矩阵（10个场景）。
- **门禁字段：** 明确保留范围/期限/法律保全/删除角色、RPO/RTO测量边界、静态/传输加密、KMS/HSM/密钥恢复、区域/司法辖区/数据驻留、不可变保护、访问隔离、恢复吞吐及退出方案。
- **自动校验：** scripts/spare_parts_backup_governance_validator.py 检查五个CSV的schema/行宽/唯一ID、审批状态和APPROVED记录的证据/数值字段；所有恢复演练场景初始PROPOSED_NOT_APPROVED、NOT_RUN。
- **生产启用门禁：** 企业BIA、保留/法律保全、RPO/RTO、安全评审、供应商/异地副本验证、隔离恢复与业务对账签核全部齐全前，production_backup_enabled=false、governance_readiness=BLOCKED_PENDING_ENTERPRISE_APPROVAL。
- **严格边界：** 未选择供应商/区域、未设默认保留期限或RPO/RTO、未实现KMS/HSM/加密适配器/远端复制；不连接企业系统或生产账户、不保存密钥、不实施真实删除/备份；所有恢复演练矩阵项保持NOT_RUN。

- **最终实现/矩阵修正CI验收：** 提交 9e8e3e0b19d7052b2899515575747f1c0b100834 对应Run 45732010499，Knowledge structure and data quality与CH12 numerical resource tests两个Job均completed/success；全库127个unittest方法通过。新增校验器检查5个CSV schema、10条DRB用例状态和验收定义字段，报告0 errors；strict knowledge lint 0 errors。
- **治理报告Artifact：** ch17-backup-governance-readiness-45732010499，Artifact ID 15076713318；报告模板文件5个、策略记录0条、批准策略0条、恢复演练10条；governance_readiness=BLOCKED_PENDING_ENTERPRISE_APPROVAL，production_backup_enabled=false，enterprise_backup_test_status=NOT_RUN。
- **实施与文档CI：** 实现/初版模板提交 095deffdbf173c70f973d15844033b7a0deeaa7b 对应Run 45731635763两个Job均success；文档/实体同步提交 32fa8aa889350398539945620df7ad418e9e46a5 对应Run 45731937638两个Job均success。

## 6.27 CH17-T004 供应商中立备份存储适配器与Mock验证第二十轮（2026-11-26）

- **状态：** IN_PROGRESS；仅完成本地文件和进程内Mock Provider契约，不接真实对象存储。
- **知识条目：** 新增KNOW-000034《数控机床备件库存账本备份存储适配器契约》。
- **实现：** `scripts/spare_parts_backup_storage_adapter.py` 定义ObjectStorageProvider的capabilities、put_if_absent、get_object；实现FileSystemStorageProvider和MockObjectStorageProvider；BackupStorageAdapter提供publish_backup、verify_stored_backup、restore_from_provider。
- **提交协议：** 四个负载对象先写，BACKUP-RECEIPT.json最后发布作为提交标记。失败留下未提交孤儿对象，无回执不视为完整备份；同字节重试幂等，不同内容冲突；无delete/list API。
- **安全边界：** 能力声明附带evidence_scope；Mock的版本/对象锁/加密/TLS仅为模拟声明。无真实网络、凭据、KMS/HSM、加密、对象锁、云区域或远端副本。
- **测试：** 新增13项Provider/适配器专项unittest；ASSET-000063包含12个测试场景，覆盖幂等、冲突、中断续传、回执最后提交、篡改/缺失、版本ID、路径安全和隔离恢复；CI增加Mock self-check与Artifact。
- **生产门禁：** 真实Provider接入前须评审条件创建/读后写语义、身份权限、加密与密钥、对象锁/保留、数据驻留、恢复吞吐、RPO/RTO与供应商退出证据；production_backup_enabled=false，governance_readiness=BLOCKED_PENDING_ENTERPRISE_APPROVAL。

- **CI验收：** 最终代码提交 2b95bca7741efa359bd287ffec16dc9c98f131c7 对应Run 45732798249，两个Job均completed/success；全库140个unittest通过。Provider self-check与strict knowledge lint均PASS（0 errors）；Artifact `ch17-backup-storage-adapter-45732798249`，ID 15076314703。
- **CI修复记录：** 初始Run 45732501248发现对象版本读取/测试篡改样本问题；Run 45732585785修正后140个单测通过，但CI直接执行脚本发现repo import path问题；提交2b95bca7741efa359bd287ffec16dc9c98f131c7补齐ROOT/sys.path后最终CI通过。


## 6.28 CH17-T004 备份Provider身份权限、分块续传与孤儿对象治理第二十一轮（2026-11-26）

- **状态：** IN_PROGRESS；仅本地/Mock验证，未接真实对象存储。
- **知识条目：** KNOW-000035《库存账本备份 Provider 身份权限、分块续传与孤儿回收治理》。
- **实现扩展：** ProviderCapabilities新增身份认证、授权模型、租户隔离、审计记录、multipart和prefix-scoped inventory能力声明。Mock Provider加入principal/action/prefix ACL、tenant隔离声明和元数据审计轨迹。
- **分块传输：** 新增MultipartObjectStorageProvider，支持确定性会话ID、分块SHA-256、分块序号验证、同块幂等/冲突、缺块拒绝、汇总长度与摘要校验、断点续传。abort仅作用于未完成上传会话，不删除最终对象。
- **孤儿盘点：** 新增ScopedInventoryProvider，只在指定前缀返回对象元数据/未完成分块会话。区分未提交对象、已验证包、缺失/异常已发布包和未完成分块会话。回收状态仅PROPOSED_NOT_APPROVED，不提供完成对象delete API或自动回收。
- **测试：** 新增10个unittest方法；覆盖权限拒绝、审计元数据、租户隔离、multipart续传、分块完整性、abort边界、孤儿分类和prefix权限。
- **资源：** 新增ASSET-000064～000066，分别为身份权限评估、孤儿回收审批、14条Provider可靠性合成测试矩阵。
- **生产门禁：** 真实身份系统、MFA/工作负载身份、凭据托管、云审计、服务端版本/一致性、分块限制、保留/法律保全与清理审批均未验证；不执行实际回收。

- **最终资源同步CI：** 资源列宽修正提交 `540ab361a59dd54a2eb078e58257da4d4d8238dd` 对应Run 45738063901，Knowledge structure and data quality与CH12 numerical resource tests两个Job均success；全库150个unittest通过、知识校验0 errors；Provider Artifact ID 15080002233。
- **最终资源结构：** ASSET-000064空白身份/权限评估模板26列；ASSET-000065空白孤儿盘点/回收审批模板30列；ASSET-000066测试矩阵14条、11列，均PROPOSED_NOT_APPROVED / NOT_RUN。


## 6.29 CH17-T004 备份Provider瞬态故障、重试与一致性恢复第二十二轮（2026-11-26）

- **状态：** IN_PROGRESS；本地/Mock测试，不接真实云Provider。
- **知识条目：** KNOW-000036《备份Provider重试、一致性与模糊提交恢复》。
- **错误分类：** 新增ProviderTransientError，可附Retry-After和outcome_unknown。只捕获该异常进行重试；权限拒绝、摘要冲突、版本缺失和永久校验错误不重试。
- **退避：** retry_max_attempts默认4（含首调），base delay默认0.1秒，max delay默认2秒；指数增长并受上限约束，Provider Retry-After提示合并进等待时间；sleep函数可注入。当前Mock为确定性无jitter，生产参数/抖动待供应商限流证据。
- **模糊提交恢复：** Mock能在对象/分块/完成对象已实际写入后丢失响应并返回outcome_unknown；相同key/session/part/content重试必须幂等。
- **读后写一致性：** Mock可以延迟若干次读取才显示对象；预算内可重试，预算耗尽不返回成功，后续以原backup ID重新盘点/验证。
- **版本切换：** 模拟对象最新版本变化及历史版本不可用；验证按receipt固定历史version ID，版本缺失则失败关闭。
- **测试：** 新增10项专项unittest，覆盖退避、限流、写响应丢失、延迟可见/重试耗尽、版本固定/缺失、multipart part/complete响应丢失、永久错误不重试。实现提交全库150个unittest通过；故障测试提交全库160个unittest通过，CI Run 45738812474两个Job均success。扩展self-check CI待最终确认。
- **资源：** 新增ASSET-000067，12条Provider瞬态故障与一致性测试场景，全部PROPOSED_NOT_APPROVED / NOT_RUN。
- **生产门禁：** 无真实429/5xx/SDK超时/云端延迟可见性/版本生命周期/跨区一致性实测；无真实账户/凭据/网络/KMS/HSM/加密/对象锁/删除。生产备份继续关闭。

- **代码/自检CI：** 代码及新增故障测试Run 45739249726两个Job均completed/success，全库160个unittest通过；扩展Mock自检Run 45738938023两个Job均completed/success，Artifact `ch17-backup-storage-adapter-45738938023`（ID 15079098689），自检结果PASS且无网络/凭据/删除。
- **资源列顺序修复：** 三份Provider适配器矩阵（ASSET-000063、000066、000067）统一为 `synthetic_only=TRUE`、`approval_status=PROPOSED_NOT_APPROVED`、`execution_status=NOT_RUN`、`notes`最后列；修复CI Run 45739179773两个Job均success。


## 6.30 CH17-T004 备份Provider熔断、舱壁和任务重试预算第二十三轮（2026-11-26）

- **状态：** IN_PROGRESS；仅本地/Mock验证。
- **知识条目：** KNOW-000037《备份Provider熔断、半开探测、舱壁与总重试预算》。
- **熔断：** read/write/multipart/inventory四域独立CircuitBreaker；CLOSED/OPEN/HALF_OPEN；默认failure threshold=3、reset timeout=30s、half-open probe=1；仅ProviderTransientError累加失败，OPEN快速拒绝。
- **舱壁：** 四域独立BoundedSemaphore；默认并发read=4/write=2/multipart=2/inventory=1；bulkhead等待默认0秒，满载返回ProviderBulkheadFullError；每次Provider调用结束或异常后释放。
- **任务级总预算：** ContextVar与RetryBudget按顶层备份/验证/恢复/盘点操作作用域累计嵌套调用的重试次数；默认20次。并发线程/任务有独立上下文预算；耗尽抛RetryBudgetExceededError，不报告成功。
- **测试：** 新增9项专项unittest；代码测试CI Run 45740068529两个Job均success，全库169个unittest通过。自检扩展Run 45740213445待最终确认。
- **资源：** 新增KNOW-000037、ASSET-000068；14条故障/并发场景，均PROPOSED_NOT_APPROVED / NOT_RUN。
- **限制：** 状态和舱壁仅单Adapter实例/进程内，不支持分布式协调；默认值不是生产推荐；没有真实云网络、跨进程/跨容器/集群容量与RTO验收。

- **最终CI验收：** 代码与新增测试Run 45740068529两个Job均completed/success，全库169个unittest通过；增强自检Run 45740213445两个Job均success，熔断OPEN/快速拒绝/HALF_OPEN恢复与零预算失败关闭均PASS，Artifact `ch17-backup-storage-adapter-45740213445`（ID 15081155445）；文档/资源/历史最终同步Run 45740530720两个Job均success，Knowledge lint 0 errors，全库169个unittest通过，Artifact `ch17-backup-storage-adapter-45740530720`（ID 15080399203）。


## CH17-T004 第二十四轮：备份Provider公平调度、租户配额与取消/截止时间

- 新增 `ProviderTaskContext`：调用方显式携带任务ID、租户ID、整数优先级、deadline和线程安全取消事件；嵌套Provider调用自动继承同一上下文。
- 新增按read/write/multipart/inventory域独立的公平舱壁等待队列：较大priority值优先，同分FIFO，等待时间aging增加effective priority以抑制饥饿；可配置每租户域内并发上限。
- 排队、Provider调用边界和重试退避检查取消/截止时间；等待中的取消移除队列项，任务控制异常不计入Provider瞬态失败、不继续重试。
- 新增5项专项unittest和15项公平调度测试规格（ASSET-000069）；默认优先级老化间隔1s、租户限额未配置、bulkhead等待仍默认0s，全部只是实现基线而非生产推荐。
- **限制：** 调度与配额只在一个Adapter/进程/操作域内；同步Provider调用没有强制中断接口，底层连接/读写超时需由真实Provider适配器实现。未执行跨进程/跨容器/真实Provider/生产负载测试。
- **状态：** CH17-T004继续IN_PROGRESS；生产备份仍关闭，治理门禁待企业审批，业务断言未评估。


### 第二十四轮最终验收补记（2026-11-26）

- 首次Run 45741995037因测试模块缺少两个新增异常类型的import而失败；修复提交 `dc2deced6db5138a6880f71df190dd9a6549d45b`。
- 修复后Run 45742134721：Knowledge structure and data quality、CH12 numerical resource tests两个Job均completed/success；全库174个unittest通过，strict knowledge lint 0 errors。
- Provider Mock自检PASS，Artifact ID 15081747151；Provider专项目标46个测试。CH17当前18篇KNOW、68个登记实体、62项资源、9条去重来源。
- 该验收仅覆盖CI与合成/Mock测试，不代表真实Provider、跨进程/跨容器配额、企业业务测试或生产灾备验收。


## CH17-T004 第二十五轮：备份Provider共享协调器、多实例配额和租约恢复

- 新增 `ProviderAdmissionCoordinator` 契约和 `InMemoryProviderAdmissionCoordinator` 合成实现；多个Adapter共享同一对象时，跨实例应用操作域全局并发限额与每租户并发限额。
- 增加共享优先级aging队列、按域令牌桶速率/burst、租约续期/释放/校验、到期回收和单调fencing token；Adapter启用共享协调器后，先拿本地公平舱壁槽位，再获取共享租约。
- 若Provider调用返回时共享租约已过期，返回 `ProviderAdmissionLeaseLostError` 且标明 `outcome_unknown=True`，不报告成功、不自动重试。调用方必须保留原对象键/backup ID进行盘点或幂等验证。
- 新增8项专项unittest，新增ASSET-000070：17个合成跨实例配额、限流、租约、fencing与故障场景。
- **限制：** 当前协调器只共享于同一进程内的多个Adapter对象；无跨进程/主机共享、持久化、自动心跳、quorum、时钟漂移治理或下游fencing验证。lease TTL必须大于Provider硬超时，但当前同步Provider接口不强制实施此超时。
- **状态：** CH17-T004继续IN_PROGRESS；无真实Provider/集群负载测试，生产备份仍关闭，企业治理审批门禁仍阻断。


### 第二十五轮最终CI验收补记（2026-11-26）

- 首次Run 45743739362暴露测试模块遗漏导入 `ProviderTaskContext` 的两处NameError；修复提交 `a77a4b51723fe9f2e01109cca0496cd00d843a37`。
- 同一修复加固租约失效的异常出口检查，新增测试确保租约过期时Provider永久/瞬态错误都不再触发第二次调用。
- 最终Run 45743927996：两个Job completed/success，全库182个unittest通过（Provider专项54个），strict knowledge lint 0 errors，Mock adapter self-check PASS；Artifact ID 15081984380。
- CH17统计19篇KNOW、69个登记实体、63项资源；共享协调仍仅为同进程Mock，不能作为跨进程或生产分布式一致性证据。


### 第二十六轮：共享协调器故障注入与 fail-closed 恢复策略（2026-11-26）

- **交付：** 扩展 KNOW-000039，新增 KNOW-000040；实现协调器可用状态切换和 acquire/acquire_response/renew/release/validate/snapshot 六阶段故障注入；新增 ProviderCoordinatorUnavailableError 与 ProviderCoordinatorStateUnknownError。
- **失败策略：** 当前只实现fail-closed，不支持fail-open。协调器在Provider调用前不可用时不调用Provider；acquire响应丢失时保留TTL租约但不执行Provider；Provider已执行后若无法验证或释放租约，则按outcome-unknown处理并禁止自动重试。
- **资源：** 扩展ASSET-000070测试矩阵至24条。24条全部合成规格，PROPOSED_NOT_APPROVED / NOT_RUN。
- **测试与验收：** 新增6项Provider专项unittest；CI Run 45745399203两个Job均completed/success，全库188项unittest通过，Provider专项共60项；knowledge_lint.py --strict为PASS（0 errors），Provider Mock self-check PASS（Artifact 15083022622）。
- **未实现：** 跨进程协调后端、真实网络分区/主备/quorum、自动租约心跳、下游fencing、最大等待队列、恢复抖动/限速、生产容量与故障演练。
- **状态：** CH17-T004继续IN_PROGRESS；生产备份仍关闭，governance_readiness=BLOCKED_PENDING_ENTERPRISE_APPROVAL，business_rule_assertions=NOT_EVALUATED。

- **CI失败修复记录：** 首轮提交fdac7308f23f4e4ab656174be92f57b987d559fc触发Run 45745264278失败，原因是acquire故障检查错误插入本地ProviderFairBulkhead；修复提交1a9a623e52475059872d8662fb64ee8956b973c2将检查移至共享协调器。最终Run 45745399203通过。
- **治理边界：** 24条故障矩阵全部PROPOSED_NOT_APPROVED / NOT_RUN；生产备份仍关闭，governance_readiness=BLOCKED_PENDING_ENTERPRISE_APPROVAL，business_rule_assertions=NOT_EVALUATED。


## CH17-T004 第二十七轮：Provider准入队列容量保护与恢复期背压

- **实现：** ProviderFairBulkhead与InMemoryProviderAdmissionCoordinator分别新增max_waiters；BackupStorageAdapter暴露bulkhead_max_waiters。默认256仅是实现基线，非生产容量建议；0表示禁止等待但允许立即准入。
- **失败语义：** 队列满抛ProviderAdmissionQueueFullError，并区分local_bulkhead/shared_coordinator；不驱逐既有等待者。协调器在每次等待循环醒来后重新检查可用性，排队期间故障则清理等待者并fail-closed。
- **恢复语义：** 旧等待任务不会自动重放；协调器恢复后需按原任务身份重新查询/提交。令牌桶burst可作为限速边界，但未实现随机jitter、恢复预热/速率斜坡或持久队列。
- **交付：** 新增KNOW-000041和ASSET-000071（7条合成场景）；新增3项Provider专项unittest，并补充配置边界检查。
- **最终验收：** CI Run 45746342659两个必需Job均completed/success；全库191个unittest通过，CH12数控资源测试143项通过；`knowledge_lint.py --strict` 为PASS（0 errors）。Provider适配器测试文件共有64个测试方法定义（含本轮新增3项）。Provider Mock self-check PASS，Artifact ID 15083925258。
- **限制：** 仍仅同进程Mock；无跨进程/主机协调、真实网络故障、生产容量和恢复风暴证据。生产备份保持关闭，CH17-T004继续IN_PROGRESS。


## CH17-T004 第二十八轮：Provider持久化准入协调器与幂等租约

- **实现：** 新增 `SQLiteProviderAdmissionCoordinator`，SQLite WAL + synchronous FULL + `BEGIN IMMEDIATE`；将活动租约、等待者、终态request ID和fencing token序列持久化。
- **准入：** 支持read/write/multipart/inventory域全局容量、租户配额、优先级aging/FIFO和有界共享等待队列；数据库策略哈希不一致时拒绝连接。
- **幂等：** Protocol及InMemory/SQLite实现增加request_id。相同请求身份重放返回原租约；身份冲突和已释放/过期请求键分别拒绝。Adapter每次Provider准入尝试生成request ID；响应丢失时在异常中暴露request_id，调用方可用相同key重放准入。
- **持久化语义：** SQLite租约期限使用Unix wall-clock秒数，支持进程重启后验证；fencing token在事务中持久化单调递增。InMemory依旧使用单调时钟，两个后端的expires_at不可跨实现比较。
- **测试：** 新增11项Provider协调器unittest，含`multiprocessing.spawn`两个子进程同时争抢同一数据库的容量竞争测试、响应丢失后重放、策略冲突、续租、过期回收、独立实例队列可见性。
- **资源：** 新增KNOW-000042与ASSET-000072，10条测试场景全部PROPOSED_NOT_APPROVED / NOT_RUN。
- **边界：** SQLite仅同主机本地文件系统多进程；不支持多主机、NFS/SMB、HA/复制/quorum；无自动心跳、持久QPS令牌桶、下游fencing、文件静态加密/备份恢复、tombstone清理和生产容量测量。墙钟跳变是租约恢复依赖。
- **状态：** CH17-T004继续IN_PROGRESS；生产备份保持关闭，`governance_readiness=BLOCKED_PENDING_ENTERPRISE_APPROVAL`，`business_rule_assertions=NOT_EVALUATED`。


### 第二十八轮最终CI验收与SQLite CLI导入路径修复

- 代码提交 3867b6c2ad3a3ab8832cf518b1c3b27db056bd6f 对应Run 45748405672通过：全库201项unittest、CH12资源测试143项，两个Job success。
- 文档同步提交 8f7211c213131f4ceb972fcbb3228daa2b6b21f4 增加续租测试与SQLite CLI自检。其Run 45748616308中全库202项unittest通过，但SQLite CLI因脚本直接运行时仓库根目录没有加入sys.path而失败。
- 修复提交 8d2a36b6240f20b1968a7e2ef148dcc02e745f88 在CLI入口补充仓库根目录sys.path；最终Run 45748707053两个必需Job均completed/success，全库202项unittest通过，CH12数值资源测试143项通过，strict lint 0 errors。
- SQLite本地持久化自检PASS，Artifact ID 15084821221；Provider Mock adapter self-check PASS，Artifact ID 15084277008。
- ASSET-000072的10项场景仍PROPOSED_NOT_APPROVED / NOT_RUN；本轮没有真实多主机、NFS/SMB、HA、数据库灾备或下游fencing验证。


### 第二十八轮附加诊断回归

- 修复SQLite队列满异常回滚时rejected_queue诊断计数也被回滚的问题；改为准入事务回滚后单独提交计数。
- 新增1项SQLite unittest，验证拒绝新请求、保留活动租约、清理等待者并持久增加rejected_queue。
- ASSET-000072新增SACQ-011；11条场景全部保持PROPOSED_NOT_APPROVED / NOT_RUN。


### 第二十八轮附加队列拒绝计数回归最终验收

- 首轮补充提交 331fe25d4dd966e0e2c97b51d12f9db05c935696 的Run 45749038281仅因新测试遗漏导入ProviderAdmissionQueueFullError发生NameError；队列计数逻辑的回归断言尚未执行。提交 b4dcebb5249546954090a50a1c7dff809796345c补齐import。
- 最终Run 45749107843两个Job均completed/success，全库203项unittest通过，CH12资源143项通过，strict lint 0 errors。
- 队列满诊断回归通过：活动租约保持、没有残留等待者、rejected_queue增加1。SQLite self-check Artifact ID 15083979275。
- ASSET-000072扩展至11条合成场景；全部仍PROPOSED_NOT_APPROVED / NOT_RUN。


## CH17-T004 第二十九轮：Provider fencing 契约与 SQLite 安全恢复

- **目标：** 明确存储端陈旧写入隔离必须由下游原子校验 fencing token，补齐SQLite协调器在线快照和安全恢复准备。
- **交付：** scripts/spare_parts_provider_fencing_contract.py、tests/test_spare_parts_provider_fencing_contract.py、SQLite协调器新增在线备份/验证/新库恢复API及6项专项测试；KNOW-000043；ASSET-000073/000074。
- **验收边界：** 合成存储端只证明合同测试，不代表真实Provider支持；当前BackupStorageAdapter尚未把lease token传递给远端PUT/multipart/receipt。SQLite恢复必须给出独立可信的下游fencing高水位和证据引用，只准备新库，不覆盖原库、不自动cutover。
- **代码验收：** Run 45751336613两个必需Job均success；全库217项unittest、CH12 143项资源测试通过，strict lint 0 errors（5 warnings）。
- **状态：** CH17-T004继续IN_PROGRESS；生产备份仍关闭，治理门禁BLOCKED_PENDING_ENTERPRISE_APPROVAL，业务规则断言NOT_EVALUATED；ASSET-000073/074共16条情景全部PROPOSED_NOT_APPROVED / NOT_RUN。
- **后续：** 完成真实Provider能力合同审查、资源级高水位完整性证明和企业受控恢复演练后，才能评估是否集成真实fencing。不得以Mock测试替代供应商或生产验收。


## CH17-T004 第三十轮：Provider 适配器 fencing token 贯穿

- **目标：** 将 admission lease token 贯穿实际Provider对象写入、multipart和receipt最后提交，阻止同一备份包内的陈旧写入者。
- **实现：** 新增显式 require_provider_fencing=True 严格模式；_bulkhead_slot()向Provider调用提供当前租约；fenced Provider方法接收token和稳定幂等键。以备份 object_prefix 作为统一 fencing_scope，而非每个object key单独计数。
- **交付：** 更新 scripts/spare_parts_backup_storage_adapter.py 与Provider专项测试；新增KNOW-000044和ASSET-000075（12条场景）。
- **测试：** 适配器新增4项unittest，覆盖strict mode门禁、payload/multipart/receipt token传递、同scope跨key旧token拒绝、complete响应丢失重放。默认兼容模式保持非fenced，不能宣称安全模式已启用。
- **验收：** Run 45753519142两个必需Job均success；全库221项unittest、CH12 143项资源测试通过；strict lint 0 errors（5 warnings），Provider self-check token propagation PASS。
- **边界：** FencedMock仅单进程内存模拟，真实云Provider/本地生产Provider仍未接入。真实实现需认证/授权绑定、持久scope高水位和对象/分块/完成/回执原子提交。ASSET-000075全部12条场景PROPOSED_NOT_APPROVED / NOT_RUN；生产备份继续关闭，CH17-T004仍IN_PROGRESS。


## CH17-T004 第三十一轮：SQLite fenced Provider 服务端原子参考实现

- **目标：** 把严格 fencing 从内存Mock提升为同主机可持久化的Provider端事务参考实现；实现主体认证/tenant-action-prefix授权、备份包scope高水位、对象/multipart/幂等和审计原子提交。
- **实现：** 新增 scripts/spare_parts_provider_sqlite_fenced.py。Provider以SQLite WAL、synchronous=FULL、BEGIN IMMEDIATE写事务，把权限校验、旧token比较、对象/分块写入、fence high-water和幂等回执放在同一事务。
- **主体模型：** provisioning时存PBKDF2-HMAC-SHA256 verifier，不存明文secret；每次操作复查主体启用状态和tenant/action/prefix ACL。此为本机可信服务进程凭据，不是TLS/IAM网络认证。
- **恢复：** 支持SQLite online backup、integrity_check/foreign_key_check和新库恢复准备。必须提供独立external_fencing_floor与reconciliation reference；恢复清理未完成multipart会话、提升全部已知scope和全局floor，只准备新库、不cutover。
- **测试：** 新增20项Provider专项unittest，覆盖错误凭据、ACL、租户隔离、scope路径、陈旧token、幂等/冲突、事务rollback、响应丢失、multipart、多进程竞争、备份恢复及严格适配器端到端发布。ASSET-000076定义22条形式化参考验收场景，全部PROPOSED_NOT_APPROVED / NOT_RUN。
- **验收：** [Run 45755448153](https://github.com/rexyll/cnc-knowledge/actions/runs/45755448153)两个必需Job均success；全库241项unittest、CH12 143项通过；strict lint 0 errors（5 warnings）；SQLite fenced Provider self-check PASS（Artifact 15087184041）。
- **剩余安全门禁：** Provider目前不验证token由可信Coordinator签发，持有效本地主体凭据的调用者仍能构造异常大token；生产化前必须增加tenant+scope+token+lease绑定的HMAC/签名attestation。SQLite仅同主机本地文件，不支持NFS/SMB/多主机；真实云/生产Provider未集成；生产备份继续关闭，CH17-T004仍IN_PROGRESS。


## CH17-T004 第三十二轮：Coordinator签名证明、Provider强制验签与密钥轮换

- **目标：** 让Provider验证fencing token确实由可信Coordinator在活动lease下签发，并绑定租户、scope、resource、operation和幂等请求。
- **签发：** 新增scripts/spare_parts_fencing_attestation.py。SQLite Coordinator签发前在BEGIN IMMEDIATE事务中复查lease ACTIVE、过期时间和owner/tenant/domain/token/lease ID；默认证明TTL 15秒，Coordinator配置上限60秒。
- **Claims：** 固定15项claims：v、iss、kid、lease_id、owner_id、tenant_id、domain、fencing_token、issued_at、expires_at、lease_expires_at、fencing_scope、resource_key、operation、idempotency_key；使用规范化JSON和HMAC-SHA256。
- **适配器：** BackupStorageAdapter对每次payload、multipart begin/part/complete和receipt-last写入获取当前lease proof并传入Provider；每次重试获取新lease/proof，保持逻辑idempotency key不变。
- **Provider：** SQLite Provider强制fencing_attestation，校验签名和全部claims，并在写事务内复查trusted_fencing_keys。新增本地admin key registry API，支持ACTIVE/RETIRING/REVOKED，REVOKED不可逆；secret只在运行时注入，不写入SQLite。
- **测试/资产：** Coordinator及Provider增加签名、lease释放、scope、tenant、resource、operation、idempotency、过期proof、key rotation覆盖。新增KNOW-000046和ASSET-000077，20条正式参考验收场景全部PROPOSED_NOT_APPROVED / NOT_RUN。
- **验收：** [CI Run 45758028329](https://github.com/rexyll/cnc-knowledge/actions/runs/45758028329)两个必需Job completed/success；全库248项unittest、CH12 143项通过；strict lint 0 errors（5 warnings）；Provider fenced self-check PASS（Artifact 15087973420），Admission Artifact 15087604559，Adapter Artifact 15087868629。
- **限制：** 当前是本机HMAC共享secret参考方案，Provider进程持有verify secret，不是公钥验签；已签proof在lease release后仍可生存至expires_at，默认最大15秒。admin key API依赖本地数据库文件owner权限。生产远端Provider应改为Coordinator/KMS私钥、Provider公钥的非对称签名，并实现在线撤销、时钟同步、TLS/KMS/HSM；真实网络/多主机Provider未接入。生产备份继续关闭，CH17-T004仍IN_PROGRESS。


## CH17-T004 第三十三轮：Ed25519 v2、公钥验签与在线lease状态查询

- **目标：** 将Coordinator签名证明从HMAC-only参考实现升级到非对称签名；Provider只持公钥，支持在线检查当前lease状态。
- **签名协议：** 保留v1 HMAC-SHA256作为迁移兼容；新增v2.ed25519.kid.payload.signature。新增FencingAttestationSigner协议、Ed25519PrivateKeySigner本地参考实现和CallbackEd25519Signer回调适配接口。Coordinator配置attestation_signer，私钥只在Signer/KMS边界，Coordinator SQLite不保存私钥。
- **KMS边界：** CallbackEd25519Signer可对接外部KMS/HSM的签名回调，但当前没有任何云KMS SDK、凭据、网络调用或真实服务集成。实际KMS Provider/算法策略/密钥IAM仍待后续部署项目。
- **Provider：** 新增trusted_ed25519_keys注册表，保存issuer/key ID、算法、公钥SHA-256指纹、状态与有效时间；Provider只注入公钥。新增admin_register_trusted_ed25519_key、admin_set_trusted_ed25519_key_status，支持ACTIVE/RETIRING/REVOKED。
- **在线状态：** Coordinator新增is_attestation_active(claims)；Provider可开启require_online_attestation_status=True并配置attestation_status_checker。检查发现lease RELEASED/EXPIRED/unknown则拒绝；状态接口不可用时抛FencingAttestationStatusUnavailableError并回滚Provider写事务。
- **竞态限制：** Coordinator和Provider是两个SQLite数据库及事务；lease状态检查成功到Provider commit之间仍有TOCTOU。当前不是线性一致的即时撤销，也无远程HTTP/gRPC checker。真正严格顺序需要同一个线性化事务服务或Provider原生条件写/单调high-water保障。
- **依赖：** requirements-ch17-security.txt锁定cryptography==50.0.2；Knowledge Quality workflow在单测前安装。
- **测试：** 新增Ed25519 callback签发、公钥-only Provider验签、ACTIVE/RELEASED在线检查、Coordinator不可用fail-closed；全库252项unittest通过，CH12 143项通过。
- **资产：** 新增KNOW-000047和ASSET-000078（22条Ed25519/online status参考场景，全部PROPOSED_NOT_APPROVED / NOT_RUN）。本轮真实KMS/HSM和远程多主机场景不具备凭据/环境，不宣称已测试。
- **验收：** 代码提交0912a955通过[CI Run 45760844653](https://github.com/rexyll/cnc-knowledge/actions/runs/45760844653)两个必需Job；252项全库、143项CH12通过，strict lint 0 errors/5 warnings；Provider self-check PASS。
- **安全状态：** HMAC v1仍可用于迁移；生产远端应启用Ed25519/KMS签名、公钥验签、require_online_attestation_status fail-closed，并解决跨事务TOCTOU。真实云Provider/多主机网络仍未接入；生产备份继续关闭，CH17-T004仍IN_PROGRESS。


- 第三十三轮文档同步CI：[Run 45761309007](https://github.com/rexyll/cnc-knowledge/actions/runs/45761309007)两个必需Job success；全库252、CH12 143测试通过，strict lint 0 errors/5 warnings；新增KNOW-000047、ASSET-000078并将CH17统计更新为27/77/71。Provider artifact 15089229555，Coordinator 15089968457。

## CH17-T004 第三十四轮：SQLite 同库原子 lease 撤销与 Provider 写入顺序

- **目标：** 解决第三十三轮独立 Coordinator/Provider SQLite 状态查询与对象提交之间的 TOCTOU 窗口；实现一个显式 opt-in 的本机同库原子参考模式，不将其泛化为远程分布式保证。
- **Coordinator：** 新增 is_attestation_active_in_transaction(connection, claims)，要求传入已打开的 SQLite 写事务连接；检查 connection.in_transaction 和 PRAGMA database_list 的 main 路径，确认与 Coordinator database_path 相同；复用当前 connection 查询活动lease。
- **Provider：** 新增 require_atomic_online_attestation_status=True；该选项要求 require_online_attestation_status=True、checker实现同事务接口且Coordinator/Provider解析后的数据库路径一致，否则Provider启动失败。原有分库在线状态检查保持兼容但仍明确有TOCTOU风险。
- **事务顺序：** Provider通过BEGIN IMMEDIATE先取得数据库写锁，在该连接内核验lease，再执行对象PUT或multipart begin/part/complete，并把对象、scope high-water、幂等receipt和audit放在同一事务。Coordinator release也使用相同数据库的写事务，因此release与Provider mutation只能串行提交：Provider先获得锁则写入先于release，release先获得锁则Provider看到RELEASED并拒绝。
- **测试：** 在Provider专项测试新增配置依赖/路径不一致拒绝，以及并发顺序测试：Provider在事务内完成正向状态检查并暂停时，Coordinator release被同库写锁阻塞；Provider提交后release完成；旧proof再次使用被拒绝。测试使用合成本地SQLite，不构成企业验收。
- **外部依据：** 新增SRC-000391（SQLite Transaction）和SRC-000392（SQLite WAL）；后者明确WAL依赖同机共享内存，不适用于网络文件系统。
- **新增知识与资源：** KNOW-000048；ASSET-000079（12条同库原子撤销场景，均PROPOSED_NOT_APPROVED / NOT_RUN）；补齐既有ASSET-000078结构化实体记录。新增文章 spare-parts-inventory-backup-provider-atomic-lease-revocation.md。
- **代码提交：** Coordinator 1504a0d8；Provider 3bed9959；Provider专项测试 1efa13ad。最终CI以本节后续补录为准。
- **限制：** 仅支持同一主机、同一真实SQLite文件和受支持本地文件系统；WAL/NFS/SMB/多主机不支持；没有真实KMS/HSM、远程Coordinator、真实对象存储或生产Provider接入。数据库共置扩大安全/备份边界，SQLite单写事务限制吞吐。生产备份继续关闭，治理门禁 BLOCKED_PENDING_ENTERPRISE_APPROVAL，CH17-T004保持IN_PROGRESS。

### 第三十四轮最终代码与文档CI验收补记

- **代码与资源验收：** [GitHub Actions Run 45762883991](https://github.com/rexyll/cnc-knowledge/actions/runs/45762883991)两个必需Job均completed/success；全库254项unittest通过（约6.2秒），CH12数值资源143项通过；strict knowledge lint PASS（0 errors，5 warnings）；Provider/Coordinator相关自检所在Job success。
- **最终文档同步验收：** [GitHub Actions Run 45762994591](https://github.com/rexyll/cnc-knowledge/actions/runs/45762994591)两个必需Job均completed/success；全库254项unittest、CH12 143项均通过；strict lint 0 errors/5 warnings；知识结构与数据质量Job结果PASS（0 errors）。
- **Artifacts：** Provider fenced self-check 15091340011；Admission Coordinator self-check 15090661225；BackupStorageAdapter self-check 15090885721；Backup governance readiness 15089609979；CH12 S-curve资源 15090308493。
- **登记：** CH17更新为28篇KNOW、79个登记实体、72项资源、11条去重来源。ASSET-000079的12条形式化场景仍全部PROPOSED_NOT_APPROVED / NOT_RUN；CI单测通过不等于矩阵场景获批或执行。
- **安全边界：** 同库原子模式仅同一主机、同一SQLite文件及受支持的本地文件系统；分库在线检查仍有TOCTOU；WAL不支持网络文件系统/多主机。真实KMS/HSM、远程Provider、企业灾备和生产备份启用仍未完成。

## CH17-T004 第三十五轮：远程 Coordinator 与对象存储 Provider 分布式 fencing 提交协议

- **目标：** 将第三十四轮同机SQLite原子租约检查提升为厂商中立的远程对象存储协议参考；明确多对象payload与单对象提交指针之间的事务边界。
- **关键设计：** 每个tenant+fencing scope维护唯一control object，包含monotonic high-water token、活动lease状态、latest operation sequence、近期receipt和current manifest pointer。大型payload先写入token/operation专属immutable staging key；只有control object使用ETag/generation条件替换成功，manifest才成为可见已提交备份。
- **激活/撤销：** Coordinator先分配高于历史值的token并签发Ed25519 activation proof；Provider对control object执行CAS，将lease推进ACTIVE。撤销同样通过该对象CAS从ACTIVE改REVOKED；只有撤销CAS确认后，Coordinator才能报告release成功。control object CAS分别构成lease激活/撤销/manifest发布的线性化点。
- **写入和恢复：** publish proof额外绑定manifest key、manifest SHA-256和Coordinator分配的operation_sequence；相同sequence/idempotency和operation hash返回原receipt；回执超窗时OUTCOME_UNKNOWN，绝不盲目重放。CAS响应丢失后要求强一致重读并按幂等状态收敛。
- **参考实现：** 新增scripts/spare_parts_provider_distributed_fencing.py，定义ConditionalObjectControlStore、单对象CAS控制面、Ed25519 claims校验、activate/revoke/publish状态机、有限receipt和单进程InMemoryConditionalObjectControlStore合成模型；新增tests/test_spare_parts_provider_distributed_fencing.py（14项测试）。
- **厂商映射：** 新增SRC-000393 S3 Conditional Writes、SRC-000394 GCS Request Preconditions、SRC-000395 Azure Blob ETag/Lease并发控制、SRC-000396 Azure Blob无跨Blob事务说明。未创建AWS/GCS/Azure SDK或网络适配器。
- **新增知识和资源：** KNOW-000049；ASSET-000080（20条参考场景，均PROPOSED_NOT_APPROVED / NOT_RUN）；新增分布式fencing技术正文和资源索引。
- **代码验收：** Commit 430816f0b466a6040cd0a48e4bf1730c7f4afb4c；[Run 45767324560](https://github.com/rexyll/cnc-knowledge/actions/runs/45767324560)两个必需Job均completed/success；全库268项unittest、CH12数值资源143项通过；strict lint 0 errors / 5 warnings；知识结构与数据质量0 errors。
- **生产边界：** InMemoryConditionalObjectControlStore只模拟单进程CAS，不是多主机服务。现有Coordinator尚未实现fencing:activate/revoke/publish操作proof远程端点，也尚未分配持久operation_sequence；无真实KMS/HSM、IAM/RBAC策略、远程HTTP/gRPC、S3/GCS/Azure SDK和对象存储集成。生产备份继续关闭，治理门禁 BLOCKED_PENDING_ENTERPRISE_APPROVAL。

### 第三十五轮最终文档同步验收补记

- **最终文档提交：** 52bab72e401c39254b5c9aff2339e51ca5d36560。
- **最终文档同步CI：** [Run 45767658789](https://github.com/rexyll/cnc-knowledge/actions/runs/45767658789)两个必需Job均completed/success；全库268项unittest、CH12数值资源143项均通过；strict knowledge lint PASS（0 errors，5 warnings）；知识结构与数据质量PASS（0 errors）。
- **Artifact：** CH12 S-curve synthetic 15091879973；BackupStorageAdapter self-check 15093210029；Provider admission 15092029877；SQLite fenced Provider 15092204228；Backup governance readiness 15092980848。
- **登记：** CH17更新为29篇KNOW、81个登记实体、73项资源、15条去重来源。ASSET-000080的20条分布式fencing场景全部PROPOSED_NOT_APPROVED / NOT_RUN。
- **边界：** 本轮验证只覆盖单进程内存CAS参考模型；无远程Coordinator、云对象存储SDK、真实KMS/HSM、IAM/RBAC配置或多主机故障演练。生产备份继续关闭，CH17-T004仍IN_PROGRESS。


## CH17-T004 第三十六轮：Coordinator 持久权威、Leader epoch 与两阶段恢复

- **目标：** 在KNOW-000049单对象分布式fencing协议之上，增加Coordinator本地持久权威参考层，保证tenant-qualified scope token、publish operation sequence、Leader epoch、幂等操作和Provider结果确认可在进程重启后追溯。
- **代码：** 新增 `scripts/spare_parts_provider_coordinator_authority.py` 与 `tests/test_spare_parts_provider_coordinator_authority.py`。使用同一Admission SQLite文件及WAL/BEGIN IMMEDIATE，新增leader、scope authority、operation ledger和schema版本表。
- **租户与序列：** scope强制 `tenants/<tenant_id>/...` 命名空间；每scope单调token及operation sequence独立持久化；idempotency key绑定规范化request SHA-256，冲突内容拒绝。
- **两阶段状态：** activation为PENDING_ACTIVATION→Provider control object CAS/强一致读回→ACTIVE；revoke为ACTIVE→REVOKING→Provider CAS/读回→REVOKED；publish先分配sequence、签署绑定manifest key/SHA-256 proof，再以完整Provider receipt确认COMMITTED。
- **Leader隔离：** 全局Leader lease持久化leader_id/epoch/expires_at；prepare/confirm/renew和proof签发均核验当前Leader，proof签发前还重新核对operation ledger仍处于pending。新Leader可恢复并重新签署仍pending的原operation；旧Leader缓存对象不得签新proof或确认。
- **恢复：** `list_pending_operations()`不自动补成功；须强一致读取Provider control object与receipt后精确确认。数据库从旧备份恢复时要求独立token/sequence/Leader epoch floors；`reconcile_after_restore()`提升高水位、置RECOVERY_REQUIRED及RECOVERY_REVIEW，不自动cutover。
- **测试：** 新增15项本地合成Coordinator authority unittest，覆盖端到端activation/publish/revoke、重启持久化、幂等与冲突、并发sequence分配、Leader TTL接管、proof签发旧Leader拒绝、新Leader恢复pending和外部高水位恢复门禁。
- **新增知识/资源：** KNOW-000050；ASSET-000081为16条场景矩阵，全部PROPOSED_NOT_APPROVED / NOT_RUN；复用SRC-000391/392（SQLite Transaction/WAL）。
- **限制：** 同机本地SQLite参考，不支持NFS/SMB或多主机；没有远程共识服务/Coordinator API、KMS/HSM、真实云Provider/IAM/Gateway或生产灾备环境。已签发且未过期的旧短时proof不能仅由本地Leader epoch变化撤销，仍依赖Provider token high-water、TTL和CAS防线。生产备份关闭，治理门禁不变。


### 第三十六轮最终代码与文档同步CI验收补记

- **代码提交：** `abb73ebd6e3268d15f149333d904369c5cc1a42d`；[Run 45769331991](https://github.com/rexyll/cnc-knowledge/actions/runs/45769331991)两个必需Job均completed/success。
- **文档同步提交：** `262c7fe71f0a436ec1b95686cbb1c6c7448b2575`；[Run 45769584662](https://github.com/rexyll/cnc-knowledge/actions/runs/45769584662)两个必需Job均completed/success。
- **验证：** 两次最终CI均全库283项unittest、CH12 143项数值资源测试通过；strict knowledge lint PASS（0 errors，5 warnings）；知识结构与数据质量PASS（0 errors）。
- **资源/覆盖：** 新增KNOW-000050、ASSET-000081（16条参考场景，全部PROPOSED_NOT_APPROVED / NOT_RUN）；CH17更新为30篇KNOW、83个登记实体、74项资源、15条去重来源。
- **边界：** 代码只支持同一主机本地SQLite WAL；无多主机分布式共识、远程Coordinator、KMS/HSM、真实云Provider/IAM Gateway或企业灾备验收。生产备份仍关闭，CH17-T004为IN_PROGRESS。


## CH17-T004 第三十七轮：Coordinator 后端契约与 etcd v3 一致性适配设计

- **目标：** 在第三十六轮持久Coordinator领域状态机基础上，将应用服务端口与低层原子KV/Txn/Lease端口分离，为多主机强一致后端预留可验证契约。
- **应用端口：** 新增 `DurableCoordinatorAuthorityBackend` Protocol，描述Leader、activation/revoke、sequence、publish确认、proof签发门禁及恢复接口；现有`SQLiteDurableCoordinatorAuthority`通过结构化Protocol测试。
- **存储端口：** 新增 `CoordinatorAuthorityStore` Protocol，要求线性一致Get、Compare/Success/Failure原子Txn、多key同一修订写入，以及Lease Grant/KeepAlive/Revoke。
- **适配器：** 新增`SQLiteCoordinatorAuthorityStore`本地WAL参考适配器；新增`EtcdV3CoordinatorAuthorityStore`，将线性一致Range(serializable=false)、KV Txn Compare与Lease API映射到注入式`EtcdV3Client` driver；新增`InMemoryEtcdV3Client`仅用于单进程合成测试。
- **关键安全要求：** 每次关键Txn对LeaderKey revision/epoch、scope mod_revision和幂等记录做条件比较；Lease/Lock本身不保证旧进程停止，也不保护外部Provider；Watch只用于通知，权威判断重新线性一致读取；Txn响应丢失必须OUTCOME_UNKNOWN并按原幂等键读回。
- **测试：** 新增底层跨适配器一致性测试，覆盖KV线性一致读、事务CAS、多key revision、失败分支、并发单赢家、Lease过期/撤销、旧Leader revision compare和Txn响应丢失。
- **外部依据：** 新增SRC-000397～SRC-000401（etcd官方API guarantees、KV Txn/Lease、Election LeaderKey、Lease/Lock边界、failure modes）。
- **知识与资源：** KNOW-000051；ASSET-000082（20条多主机/etcd要求场景，全部PROPOSED_NOT_APPROVED / NOT_RUN）。
- **集成边界：** EtcdV3Client是注入式API driver接口，不是已安装/连接的gRPC或JSON Gateway客户端。SQLite领域状态机仍直接使用SQL，尚未重构为通过低层store port执行；etcd层也未做真实服务集成。无mTLS/RBAC、真实quorum/网络分区/多主机及Provider故障演练。


### 第三十七轮最终代码与文档同步CI验收补记

- **最终代码提交：** `e274067e7e601c026252ddf3dacb87db5971bd63`；[Run 45770717942](https://github.com/rexyll/cnc-knowledge/actions/runs/45770717942)两个必需Job均completed/success。
- **最终文档提交：** `3a83763239ec2ecda8607eca0977139c41dd6df9`；[Run 45770955018](https://github.com/rexyll/cnc-knowledge/actions/runs/45770955018)两个必需Job均completed/success。
- **测试与质量：** 两次最终CI均全库300项unittest、CH12数值资源143项通过；strict lint 0 errors/5 warnings；知识结构与数据质量0 errors。
- **覆盖：** 新增KNOW-000051、ASSET-000082及SRC-000397～SRC-000401；CH17为31篇KNOW、85个登记实体、76项资源、20条去重来源。ASSET-000082的20条场景全部PROPOSED_NOT_APPROVED / NOT_RUN。
- **集成边界：** SQLite业务服务仍SQL专用；etcd v3仅底层注入式客户端适配器设计，未连接真实etcd server、mTLS/RBAC或多主机集群。未做quorum、网络分区、Leader failover或云Provider故障演练。


## 6.10 CH17-T004 第三十八轮：Coordinator事务内有序读取基础（2026-11-26）

- **目标：** 为Coordinator状态机向通用KV/Txn端口迁移补齐事务分支内读取能力，避免读取与CAS写被拆成不同一致性时点。
- **实现：** `CoordinatorAuthorityStore.transact` 的Success/Failure分支现在支持 `AuthorityStoreGet`、Put和Delete按列表顺序执行；结果增加按Get顺序排列的 `reads` 元组。SQLite在同一个 `BEGIN IMMEDIATE` 中完成；etcd将Get映射为同一个Txn分支内的 `request_range`。
- **测试：** 新增分支内写前/写后读取及Compare失败后Failure分支快照测试。SQLite与InMemoryEtcdV3Client两种适配器各运行两项新增测试，共4次执行。代码CI Run 45772420144通过：全库304项unittest、CH12 143项测试，strict lint 0 errors/5 warnings，结构质量0 errors。
- **知识与资源：** KNOW-000052；ASSET-000083定义16条场景，均 `PROPOSED_NOT_APPROVED / NOT_RUN`；复用SRC-000397/398与SRC-000391/392。
- **未完成边界：** `SQLiteDurableCoordinatorAuthority` 仍直接使用SQL领域表；Admission lease仍通过同库 `admission_requests` 表事务校验，未迁移到通用Store。etcd仍是注入式API driver，无真实集群、gRPC/JSON Gateway、mTLS/RBAC、quorum或多主机证据。后续必须先把Admission lease权威记录及续租/释放迁移到同一强一致Txn后端，再迁移Leader、scope和operation ledger；禁止将独立Admission Range与后续authority Txn组合成存在TOCTOU的流程。
- **状态：** CH17-T004保持IN_PROGRESS；生产备份关闭、治理门禁和业务断言状态不变。


### 第三十八轮文档同步CI验收补记

- **文档提交：** `a1548dad6ad1c47d4645600a162a866076de6993`；[Run 45772844275](https://github.com/rexyll/cnc-knowledge/actions/runs/45772844275)两个必需Job均completed/success。
- **质量结果：** 全库304项unittest、CH12 143项数值资源测试通过；strict knowledge lint 0 errors/5 warnings；知识结构与数据质量0 errors。
- **状态：** ASSET-000083的16条场景仍全部PROPOSED_NOT_APPROVED / NOT_RUN；领域状态机和Admission lease尚未迁移到CoordinatorAuthorityStore；生产备份关闭，治理门禁不变。


## 6.11 CH17-T004 第三十九轮：Admission Lease Authority统一事务参考组件（2026-11-26）

- **目标：** 在KNOW-000051/052定义的CoordinatorAuthorityStore与事务内读写契约上，建立后端无关Admission lease生命周期与authority事务保护比较。
- **实现：** 新增 `scripts/spare_parts_provider_admission_authority_store.py` / `StoreBackedAdmissionLeaseAuthority`。活动lease键附着backend TTL Lease；request_id索引为持久幂等/终态tombstone；全局fencing token通过counter revision CAS递增。Acquire原子写counter/lease/request，renew同Txn切换backend lease并更新两条记录，release同Txn删除活动键并写RELEASED。新增 `active_lease_compares()` 与 `transact_with_active_lease()`，让调用方把Admission lease检查与Leader/scope/operation写入置于同一Txn。
- **测试：** 新增5个契约测试方法，SQLite与InMemoryEtcdV3Client分别执行，共10次适配器测试执行；覆盖幂等、身份冲突、终态request ID、token单调、renew/release、TTL失效、Txn guard竞争和提交响应丢失恢复。代码CI Run 45775642132通过：全库314项unittest、CH12 143项测试、strict lint 0 errors/5 warnings、结构质量0 errors。
- **知识/资源：** 新增KNOW-000053和ASSET-000084；20条场景均 `PROPOSED_NOT_APPROVED / NOT_RUN`；复用SRC-000391/392/397/398。
- **未完成边界：** 这不是完整Admission scheduler迁移。旧SQLite代码仍持有等待队列、fair scheduling、global/tenant capacity quota、policy hash与Admission lease表；不能把其中一部分单独迁移并双写。SQLiteDurableCoordinatorAuthority也尚未通过store port执行。下一步需把队列/配额/lease/counter/idempotency和Coordinator Leader/scope/operation状态共同迁移，且保护写必须在同一Txn带入lease guard。真实etcd、mTLS/RBAC、quorum、多主机和Provider故障演练未完成。
- **状态：** CH17-T004保持IN_PROGRESS；生产备份关闭，治理门禁BLOCKED_PENDING_ENTERPRISE_APPROVAL，business_rule_assertions=NOT_EVALUATED。


### 第三十九轮文档同步CI验收补记

- **文档提交：** `b79aede8a06cc55ac60681cbfc9acf03b1f44a55`；[Run 45776156101](https://github.com/rexyll/cnc-knowledge/actions/runs/45776156101)两个必需Job均completed/success。
- **质量结果：** 全库314项unittest、CH12 143项数值资源测试通过；strict knowledge lint 0 errors/5 warnings；知识结构与数据质量0 errors。
- **状态：** ASSET-000084的20条场景仍全部PROPOSED_NOT_APPROVED / NOT_RUN；旧SQLite Admission排队/配额调度与SQLite Coordinator领域状态机未迁移；生产备份关闭，治理门禁不变。


### 第三十九轮最终元数据CI验收

- 最终元数据提交 `7209c094079830eb0789fbbe041757ee764e611c`；[Run 45776292616](https://github.com/rexyll/cnc-knowledge/actions/runs/45776292616)两个必需Job均completed/success。
- 全库314项unittest、CH12 143项数值资源测试通过；strict lint 0 errors/5 warnings；知识结构质量0 errors。
- ASSET-000084的20条场景仍全部PROPOSED_NOT_APPROVED / NOT_RUN；生产备份关闭，业务断言NOT_EVALUATED。


## 6.12 CH17-T004 第四十轮：Unified Admission Scheduler与配额状态统一事务模型（2026-11-26）

- **目标：** 将Admission全局/租户配额、跨domain等待队列、公平调度、fencing token、活动Lease和request_id幂等收敛到同一个强一致Txn权威快照，避免lease与容量计数分开提交。
- **实现：** 新增 `scripts/spare_parts_provider_unified_admission_store.py` / `StoreBackedProviderAdmissionCoordinator`。单一revisioned aggregate保存policy hash、global/tenant limits、活动集合、waiters、fencing/waiter序号和统计；活动Lease键附着backend TTL，request索引持久保留。Acquire在同一个Txn比较aggregate revision、当前所有活动Lease/request精确值、目标键不存在，并一次写入aggregate/token/活动Lease/request；renew与release同步更新aggregate和两个索引。Waiter按priority + age/aging interval排序，sequence用于同分平局，全局max_waiters跨domain生效。
- **并发与过期：** 事务根据线性一致读到的活动键构建精确Compare；backend TTL删除或lease变化会令原Txn比较失败。expired lease在成功CAS中从active map清理并把request记录标记EXPIRED。CAS失败重新读取最新状态，不使用陈旧容量计数。
- **Namespace：** 使用 `/cnc/admission/unified/v2/` 与第三十九轮独立Lease Authority键空间隔离；禁止两套Authority对同一业务范围并行写入或双写。
- **测试：** 新增6个测试方法，SQLite与InMemoryEtcdV3Client分别执行，共12次适配器测试执行，覆盖global/tenant quota、跨实例不超卖、公平队列/aging、waiter上限与清理、TTL回收、renew/release与同Txn authority guard、request幂等与竞争。最终代码CI Run 45778008494两个必需Job通过：全库328项unittest、CH12 143项数值资源测试通过；strict knowledge lint 0 errors；知识结构与数据质量0 errors。
- **知识/资源：** 新增KNOW-000054、ASSET-000085；24条正式验收场景均 `PROPOSED_NOT_APPROVED / NOT_RUN`；复用SRC-000391/392/397/398。
- **限制：** 单aggregate状态键让所有domain更新全局串行化，且每次事务需比较活动集合；这是正确性参考基线，不是高吞吐/生产规模设计。旧 `SQLiteProviderAdmissionCoordinator` 的数据、队列、策略及旧 `SQLiteDurableCoordinatorAuthority` 仍未迁移；真实etcd、gRPC/JSON Gateway、mTLS/RBAC、quorum、多主机、Provider端到端和分片吞吐尚未验证。禁止与旧scheduler双写。
- **状态：** CH17-T004保持IN_PROGRESS；生产备份关闭，治理门禁BLOCKED_PENDING_ENTERPRISE_APPROVAL，business_rule_assertions=NOT_EVALUATED。


### 第四十轮文档同步CI验收补记

- **文档提交：** `87d749147d2c32da547ce23ed56db69725271a00`；[Run 45778328441](https://github.com/rexyll/cnc-knowledge/actions/runs/45778328441)两个必需Job均completed/success。
- **质量结果：** 全库328项unittest、CH12 143项数值资源测试通过；strict knowledge lint 0 errors；知识结构与数据质量0 errors（报告5条非阻断warning）。
- **状态：** ASSET-000085的24条场景仍全部PROPOSED_NOT_APPROVED / NOT_RUN；旧SQLite Admission及Coordinator领域服务未迁移；生产备份关闭，治理门禁不变。


### 第四十轮文档同步CI验收补记

- **文档提交：** `87d749147d2c32da547ce23ed56db69725271a00`；[Run 45778328441](https://github.com/rexyll/cnc-knowledge/actions/runs/45778328441)两个必需Job均completed/success。
- **质量结果：** 全库328项unittest、CH12 143项数值资源测试通过；strict knowledge lint 0 errors；知识结构与数据质量0 errors（报告5条非阻断warning）。
- **状态：** ASSET-000085的24条场景仍全部PROPOSED_NOT_APPROVED / NOT_RUN；旧SQLite Admission与Coordinator领域服务尚未迁移；生产备份关闭，治理门禁不变。


## 6.13 CH17-T004 第四十一轮：Coordinator Leader / Scope / Operation统一事务（2026-11-26）

- **目标：** 将旧 `SQLiteDurableCoordinatorAuthority` 的Leader epoch、每个tenant scope的high-water fencing token、ACTIVATE/REVOKE/PUBLISH两阶段操作、publish sequence与恢复审查状态，纳入第四十轮统一Admission scheduler的同一个存储aggregate。
- **实现：** 新增 `scripts/spare_parts_provider_unified_coordinator_authority.py` / `StoreBackedCoordinatorAuthority`。统一Admission aggregate schema升级为v2，namespace为 `/cnc/admission/unified/v2/`；`aggregate.coordinator` 保存Leader镜像、scope map和operation map。Leader KV key附着backend TTL Lease，与aggregate Leader状态同Txn更新。Coordinator状态转换比较aggregate revision、Leader TTL key精确值，并在操作关联Admission Lease时追加活动Lease与request index精确值Compare。
- **Leader：** claim单调递增epoch、拒绝有效TTL key重复claim；恢复claim需要严格更高外部epoch floor与reconciliation reference；renew更换TTL Lease但不改变epoch。Leader TTL过期/新epoch takeover后，旧epoch不能继续授权operation/signing。
- **Scope/Operation：** tenant scope规范化；ACTIVATE prepare提升scope high-water token并进入PENDING_ACTIVATION，只有Provider read-back才能confirm ACTIVE；REVOKE需精确ACTIVE lease/token并read-back confirm；PUBLISH仅对ACTIVE scope lease分配每scope单调sequence，receipt匹配token/sequence/manifest后才COMMITTED；operation idempotency key绑定canonical request digest。
- **签名授权：** `sign_distributed_fencing_proof()`改成backend-neutral authority port，要求`authorize_operation_signing()`，持久比对operation身份字段（含owner/tenant/domain/lease expiry），可由SQLite与Unified Coordinator共用。测试用Ed25519 signer及InMemoryConditionalObjectControlStore完成合成Provider端到端流程。
- **恢复：** external high-water与sequence floors不得低于持久状态；pending operations降为RECOVERY_REVIEW，scope进入RECOVERY_REQUIRED，返回automatic_cutover=false，不自动提升为ACTIVE/COMMITTED。
- **测试：** 新增8个契约测试方法，SQLite与InMemoryEtcdV3Client各运行一次，共16次适配器测试执行。覆盖端到端ACTIVATE/PUBLISH/REVOKE、Leader expiry/takeover、epoch recovery floor、scope tenant boundary、idempotency、并发sequence唯一、restore review、同aggregate及Admission release guard、签名身份篡改拒绝。最终代码提交 `3d79149c1112550b4fb25efbe02b5f536b08cacd`；[CI Run 45810737444](https://github.com/rexyll/cnc-knowledge/actions/runs/45810737444)两个必需Job通过，全库344项unittest、CH12 143项测试通过，strict lint 0 errors，结构质量0 errors。
- **知识/资源：** 新增KNOW-000055、ASSET-000086；35条场景均 `PROPOSED_NOT_APPROVED / NOT_RUN`；复用SRC-000391/392/397/398。
- **限制：** 旧 `SQLiteDurableCoordinatorAuthority` 与 `SQLiteProviderAdmissionCoordinator` 未替换；v1→v2生产导入/回滚cutover未实现；真实etcd、mTLS/RBAC/quorum、多主机和外部Provider未验证。单aggregate仍是全局写热点，operation map会增长，必须有受控归档/分片方案和容量证明。
- **状态：** CH17-T004仍为IN_PROGRESS；生产备份关闭，治理门禁BLOCKED_PENDING_ENTERPRISE_APPROVAL，business_rule_assertions=NOT_EVALUATED。


### 第四十一轮文档同步CI验收补记

- **文档提交：** `706cfcf36204c1bfe996501e65031a21e8536783`；[Run 45811108498](https://github.com/rexyll/cnc-knowledge/actions/runs/45811108498)两个必需Job均completed/success。
- **质量结果：** 全库344项unittest、CH12 143项数值资源测试通过；strict knowledge lint 0 errors；知识结构与数据质量0 errors（5条非阻断warning）。
- **状态：** ASSET-000086的35条场景仍全部PROPOSED_NOT_APPROVED / NOT_RUN；旧SQLite Coordinator和Admission服务仍未迁移；生产备份关闭，治理门禁不变。


### 第四十一轮文档同步CI验收补记

- **文档提交：** `706cfcf36204c1bfe996501e65031a21e8536783`；[Run 45811108498](https://github.com/rexyll/cnc-knowledge/actions/runs/45811108498)两个必需Job均completed/success。
- **质量结果：** 全库344项unittest、CH12 143项数值资源测试通过；strict knowledge lint 0 errors；知识结构与数据质量0 errors（5条非阻断warning）。
- **状态：** ASSET-000086的35条场景仍全部PROPOSED_NOT_APPROVED / NOT_RUN；旧SQLite Coordinator / Admission仍未迁移；生产备份关闭，治理门禁不变。


### 第四十一轮文档同步CI验收补记

- **文档提交：** `706cfcf36204c1bfe996501e65031a21e8536783`；[Run 45811108498](https://github.com/rexyll/cnc-knowledge/actions/runs/45811108498)两个必需Job均completed/success。
- **质量结果：** 全库344项unittest、CH12 143项数值资源测试通过；strict knowledge lint 0 errors；知识结构与数据质量0 errors（5条非阻断warning）。
- **状态：** ASSET-000086的35条场景仍PROPOSED_NOT_APPROVED / NOT_RUN；旧SQLite Coordinator及Admission服务尚未迁移；生产备份保持关闭。


## 6.14 CH17-T004 Unified Coordinator Aggregate容量画像（第四十二轮，2026-11-26）

- **目标：** 在不改变schema-v2状态机、不接入真实存储的前提下，量化单aggregate内scope、operation ledger、活动Admission lease和waiter的合成数据增长。
- **代码：** 新增 scripts/spare_parts_coordinator_capacity_probe.py；使用现有Admission/Coordinator记录构造器与canonical JSON编码，支持14条CSV profile执行和JSON stdout报告。
- **测试：** 新增 tests/test_spare_parts_coordinator_capacity_probe.py，共12个测试方法，覆盖canonical字节对齐、scope/operation增长、活动lease比较项模型、只读性、阈值参数、异常输入和矩阵唯一性。
- **资料：** 新增 KNOW-000056、ASSET-000087、SRC-000402；正文为 docs/17-operation-maintenance-and-repair/spare-parts-inventory-backup-provider-coordinator-capacity-model.md，场景矩阵归档于 resouces/17-operation-maintenance-and-repair/spare-parts-coordinator-capacity-profile-v1.csv。
- **测量边界：** JSON aggregate value字节数为精确值；完整etcd请求大小只得到下界，协议封装和传输请求未测。比较项数为基于当前实现的结构模型，不是RPC延迟/吞吐测量。
- **安全边界：** 50%仅为画像展示预算，不设生产硬限制、不修改运行写入行为。所有数据均为合成数据；未连接真实etcd、SQLite生产库或对象存储Provider。
- **状态：** 该切片交付后，CH17-T004仍保持 IN_PROGRESS；真实etcd容量与性能、operation ledger归档/分片、迁移与cutover仍未完成。


### 第四十二轮CI验收补记（2026-11-26）

- **实现提交：** `f52937e1af7b622c11801e2ca502661365e75d05`；[GitHub Actions Run 45814052446](https://github.com/rexyll/cnc-knowledge/actions/runs/45814052446)两个必需Job均completed/success。
- **质量结果：** 全库356项unittest（包括新增12个容量探针测试）、CH12 143项数值资源测试通过；strict knowledge lint 0 errors；知识结构与数据质量0 errors（5项非阻断warning）。
- **范围说明：** 14个容量profile通过CI中的合成构造/统计测试。真实etcd集群、实际gRPC/protobuf请求大小、Txn latency/throughput及多主机故障未测；生产容量门禁尚未建立。
- **状态：** KNOW-000056 / ASSET-000087已登记；ASSET-000087仍为PROPOSED_NOT_APPROVED，真实容量验收NOT_RUN。CH17-T004继续IN_PROGRESS。


## 6.15 CH17-T004 Coordinator Operation Ledger生命周期与安全归档（第四十三轮，2026-11-26）

- **目标：** 定义历史Operation Ledger从hot aggregate向不可变归档介质迁移的安全协议，避免归档破坏幂等、fencing和恢复审查。
- **核心协议：** 只选择COMMITTED/REVOKED及已被明确取代的旧ACTIVE ACTIVATE；任何PENDING_ACTIVATION、REVOKING、PENDING_PUBLISH、RECOVERY_REVIEW都会阻断该scope归档。归档对象先写入并读回校验，再由Coordinator权威scope pointer执行CAS切换；CAS冲突保留hot records，可能产生的orphan对象不在本事务删除。
- **幂等和恢复：** 精确idempotency index跨manifest链查找；archive outage/corruption时fail-closed。high_water_token与latest_operation_sequence不得下降；归档不自动完成恢复、重新绑定Lease或改变Provider状态。
- **新增参考模型：** scripts/spare_parts_operation_ledger_archive.py；新增tests/test_spare_parts_operation_ledger_archive.py，共24个测试方法；新增25项正式待批准场景矩阵ASSET-000088及来源SRC-000403～SRC-000405。
- **范围边界：** 参考模型仅用内存archive adapter，不修改StoreBackedCoordinatorAuthority schema-v2，不连接SQLite/真实etcd/对象存储。生产归档、schema v3迁移、保留期、法律保留、WORM/密钥和物理删除策略均未批准。
- **状态：** CH17-T004继续IN_PROGRESS；本轮只完成协议设计与参考模型，不能视为生产归档功能或企业验收完成。


### 第四十三轮CI验收补记（2026-11-26）

- **最终代码/测试head：** 4ed91a04138e30ecf2275c07bb947ecc872fadd2；[GitHub Actions Run 45817146500](https://github.com/rexyll/cnc-knowledge/actions/runs/45817146500)两个必需Job均completed/success。
- **质量结果：** 全库380项unittest通过（新增24项归档参考模型测试）；CH12 143项数值资源测试通过；strict knowledge lint 0 errors；知识结构与数据质量0 errors。5项warning来自既有合成夹具治理检查。
- **修正记录：** 首次CI发现未知提交响应测试的故障注入发生在归档准备前；提交 f8e373411c3612b733d525b475cf64dcd79ed699 修正。第二次CI发现测试断言字段名不一致；提交 4ed91a04138e30ecf2275c07bb947ecc872fadd2 修正，最终Run通过。
- **状态：** KNOW-000057 / ASSET-000088已同步CI证据；25项正式归档场景依旧PROPOSED_NOT_APPROVED / NOT_RUN。参考模型没有连接真实etcd、SQLite生产库或对象存储，CH17-T004继续IN_PROGRESS。


## 6.16 CH17-T004 Archive Index与Schema v3迁移/回滚（第四十四轮，2026-11-26）

- **目标：** 将历史幂等查询从全manifest链线性扫描优化为可验证的精确分片索引，并定义单权威、冻结写入、对象先建后切换的schema-v2到v3迁移协议。
- **Archive Index：** 新增 scripts/spare_parts_operation_archive_index.py，支持16/256/4096桶，提供manifest链全量回填、按触及bucket增量更新、root/shard/batch三层摘要验证、精确hit/miss和full-chain audit。查询必须带入从Coordinator scope独立读取的archived_operation_count；不能用Bloom Filter代替精确negative判定。
- **Schema Migration：** 新增 scripts/spare_parts_coordinator_schema_migration.py；冻结v2写入，捕获source revision/digest，构造分离scheduler、Leader、scope、hot-operation与archive-index-pointer对象，校验operation数量/键集合/fencing和sequence floors，再通过单控制指针CAS切换。
- **Rollback：** V3尚未接受mutation时可在冻结窗口切回未变化的v2快照；V3接受第一笔mutation后禁止直接回指旧快照。若需反向迁移，必须冻结V3、完整重建archive历史和v2 shadow、验证所有操作/外部floor及v2容量后再切换，否则向前修复。
- **测试/资源：** 新增2个实现文件与2个测试文件，共46个自动化测试方法；新增KNOW-000058、ASSET-000089和47项企业正式场景矩阵；来源沿用SRC-000403～SRC-000405。
- **范围：** 两个脚本均为纯内存参考模型；不修改StoreBackedCoordinatorAuthority生产schema-v2，不接入真实etcd/对象存储，不执行迁移/cutover/回滚。ASSET-000089保持PROPOSED_NOT_APPROVED / NOT_RUN。
- **状态：** CH17-T004继续IN_PROGRESS；schema-v2仍是唯一生产权威，生产归档与Schema v3均未启用。


### 第四十四轮CI验收补记（2026-11-26）

- **最终代码/测试head：** `2b66224909d2bcd9b326c1cffcf220bef5d14b7f`；[GitHub Actions Run 45819520749](https://github.com/rexyll/cnc-knowledge/actions/runs/45819520749)两个必需Job均completed/success。
- **质量结果：** 全库426项unittest通过（本轮新增21项索引测试+25项迁移测试，共46项）；CH12 143项数值资源测试通过；strict knowledge lint 0 errors；知识结构与数据质量0 errors。另有5项既有合成fixture的非阻断warning。
- **修正记录：** 首轮CI发现两个测试夹具前置条件不正确：历史指针测试使用了当前archived count，reverse-migration size测试未进入V3冻结反向迁移状态。最终修正提交为 `2b66224909d2bcd9b326c1cffcf220bef5d14b7f`，Run 45819520749通过。
- **状态：** KNOW-000058 / ASSET-000089已同步；47项正式场景仍PROPOSED_NOT_APPROVED / NOT_RUN。参考模型没有连接真实etcd/对象存储，没有执行生产Schema v3迁移或回滚；CH17-T004继续IN_PROGRESS。


## 6.17 CH17-T004 Coordinator Schema v3分片准入与分布式事务预算（第四十五轮，2026-11-26）

- **目标：** 在不替换schema-v2生产权威的情况下，建立Tenant分区Admission模型，避免全局aggregate revision与活动Lease逐项Compare造成的跨Tenant写冲突。
- **双槽容量：** 新增 scripts/spare_parts_provider_admission_partition_model.py。每次Admission必须在同一Txn原子占用一个global/domain permit slot和一个tenant/domain permit slot；活动lease record与两个slot附着同一native TTL Lease，request idempotency tombstone保持持久。槽池长度直接约束global与tenant最大并发，不通过每次Acquire更新单一全局计数器。
- **队列与公平：** waiter按tenant hash路由；跨Tenant采用round-robin，Tenant内部使用priority+aging及local FIFO。该策略与V2全局priority+aging排序不完全等价，列为显式业务策略变更，未经批准不切换。dispatch使用有界batch及queue-head/dispatcher epoch保护。
- **Fencing：** 每个partition单Leader；Leader在token block耗尽时从全局high-water预留非重叠区间。Leader故障时丢弃未使用尾部区间，新Leader以更高epoch和外部floor预留新range；允许token空洞，不允许复用。不同partition token数值不代表跨partition时间顺序。
- **事务预算：** 新增EtcdTransactionBudget，估算Compare + max(success, failure)和canonical JSON模型字节；默认分析目标70%仅是本项目安全余量，不是服务端限制。16分区/4grant dispatch模型计58操作，64分区/4grant模型计106，超出70%参考预算。
- **测试/资源：** 新增36项纯内存参考模型测试，KNOW-000059、ASSET-000090和54项正式验收场景矩阵；新增SRC-000406记录etcd v3.7 Lease TTL key删除语义。
- **边界：** 没有连接真实etcd、没有真实多主机Dispatcher/Leader测试、没有实测protobuf/gRPC请求字节或p95/p99；slot与queue模型不代表生产适配器。逻辑partition仍位于同一etcd集群，Raft提交路径并未被拆分。
- **状态：** schema-v2仍是唯一生产权威；V3分片准入和V2→V3切换均未启用；公平策略变化待业务批准；CH17-T004继续IN_PROGRESS。


### 第四十五轮CI验收补记（2026-11-26）

- **最终代码head：** `a035cdf1f82e6ea9274195b2872953e9f12e83ba`；[GitHub Actions Run 45823628905](https://github.com/rexyll/cnc-knowledge/actions/runs/45823628905)两个必需Job均completed/success。
- **质量结果：** 全库462项unittest通过（本轮新增36项分片准入/事务预算参考模型测试）；CH12 143项数值资源测试通过；strict knowledge lint 0 errors；知识结构与数据质量0 errors，5项既有非阻断warning。
- **验收边界：** 纯内存模型，不接真实etcd/native Lease/多主机Dispatcher，不测真实protobuf/gRPC请求字节、quorum或p95/p99。ASSET-000090的54项正式场景仍PROPOSED_NOT_APPROVED / NOT_RUN；V3公平策略变更待企业批准。
- **状态：** schema-v2仍是唯一生产权威；无生产分片/切换；CH17-T004继续IN_PROGRESS。


### 第四十五轮最终 Fencing floor 补强（2026-11-26）

- **补强提交：** e8a4fb4c91bac3b279c5a0f8a06d3ae121da75a1；当同一有效Partition Leader观察到更高external high-water，且floor到达当前Token range的下一个未发Token时，立即丢弃未使用range，确保新Token在global reserved high-water以上重新分配。
- **新增测试：** 1项“same leader discards unconsumed range when external floor advances”，本轮测试总数37项。
- **最终CI：** [Run 45824510175](https://github.com/rexyll/cnc-knowledge/actions/runs/45824510175)两个必需Job均completed/success：全库463项unittest、CH12 143项测试通过；strict lint 0 errors；知识结构与数据质量0 errors（5项既有warning）。
- **状态：** ASSET-000090的54项正式场景仍PROPOSED_NOT_APPROVED / NOT_RUN；不接入真实etcd或多主机Dispatcher，不执行生产schema-v3切换；CH17-T004继续IN_PROGRESS。


## 6.18 CH17-T004 etcd v3 Watch、Range恢复与多实例故障注入（第四十六轮，2026-11-26）

- **现状复用：** 本轮复用既有CoordinatorAuthorityStore、EtcdV3CoordinatorAuthorityStore、EtcdV3Client、InMemoryEtcdV3Client和Txn/Lease契约，不重复创建KV/Txn/Lease层。
- **可选Watch：** 在scripts/spare_parts_provider_authority_store.py增加AuthorityStoreWatchResponse/Event、CoordinatorAuthorityWatchStore/EtcdV3WatchClient可选extension，ETCD Adapter提供watch/watch_progress，并增加linearizable_range(prefix)。SQLite不被强制实现Watch。
- **Cursor语义：** start_revision包含式；created不推进业务cursor；完整event/progress response可按header_revision+1恢复；fragment未完成不能推进；compact cancellation必须Range重建后R+1重订阅；Watch永远不作为授权判据。
- **多客户端故障注入：** 新增InMemoryEtcdV3WatchClient共享后端测试替身，多个独立EtcdV3CoordinatorAuthorityStore实例共享revision/KV/Lease/watch history；注入Txn提交前/后超时、LeaseGrant/KeepAlive/Revoke响应丢失、Watcher断线/compact/cancel。
- **测试/资源：** 新增tests/test_spare_parts_provider_authority_store_watch.py，共21项测试方法；新增KNOW-000060、SRC-000407、ASSET-000091和30项正式场景矩阵，全部PROPOSED_NOT_APPROVED / NOT_RUN。
- **范围：** 共享Python fake不是多etcd成员/多主机共识，不模拟真实gRPC Watch stream、Raft quorum、mTLS/RBAC或网络分区。真实etcd driver和Coordinator领域服务从SQLite SQL迁移仍未完成。
- **状态：** schema-v2仍为唯一生产权威；没有真实etcd接入/迁移；CH17-T004继续IN_PROGRESS。


### 第四十六轮CI验收补记（2026-11-26）

- **最终代码head：** `cdaff0dc43834b3250d8803efb0591a8656c363d`；[GitHub Actions Run 45826709629](https://github.com/rexyll/cnc-knowledge/actions/runs/45826709629)两个必需Job均completed/success。
- **质量结果：** 全库484项unittest通过（本轮新增21项Watch/多客户端故障注入测试）；CH12 143项数值资源测试通过；strict knowledge lint 0 errors；知识结构与数据质量0 errors，5项既有非阻断warning。
- **边界：** 多客户端测试为两个adapter共享单进程fake backend；没有真实etcd server、Raft quorum、多主机gRPC Watch、mTLS/RBAC或网络分区验证。30条ASSET-000091正式场景保持PROPOSED_NOT_APPROVED / NOT_RUN。
- **状态：** schema-v2仍为唯一生产权威；真实etcd driver和Coordinator领域服务迁移未完成；CH17-T004继续IN_PROGRESS。


## 6.19 CH17-T004 第二十四轮：真实 etcd v3 Gateway 驱动与三节点集成框架（全局第四十七轮，2026-11-26）

- **客户端选型：** 固定OpenStack维护的第三方Python etcd v3 gRPC-gateway客户端 `etcd3gw==2.7.0`，作为可选依赖，不增加普通知识库CI环境依赖。
- **网络驱动：** 新增 `scripts/spare_parts_provider_etcd3gw_driver.py`，实现KV Range、Txn Compare/Success/Failure和Lease Grant/KeepAlive/Revoke；Base64二进制编解码、revision解码；只读Range/status/member-list在连接失败时尝试其他endpoint并保持serializable=false；Txn/Lease写请求仅发送一次，继续使用OUTCOME_UNKNOWN，不盲目重试。
- **Watch能力门禁：** etcd3gw高层Watch helper跳过created握手并只向回调交付event，未保留完整header/canceled/compact_revision/cancel_reason/fragment；驱动故意不声明Watch/WatchProgress能力。后续需原生gRPC或完整stream-envelope适配器。
- **集成环境：** 新增etcd v3.7.0三成员Compose、独立named volume、健康检查、显式runner和说明文档。普通CI不启动Docker/etcd服务。
- **测试/资源：** 新增10项fake gateway契约测试和5项opt-in live integration tests；新增KNOW-000061、SRC-000408/409、ASSET-000092（30项正式场景，全部PROPOSED_NOT_APPROVED / NOT_RUN）。
- **CI：** `871fe0d2673fb1b39502236568dc7dd57ad3bef0`；[Run 45832644686](https://github.com/rexyll/cnc-knowledge/actions/runs/45832644686)两个必需Job成功。全库499项测试完成，494通过、5项live etcd测试skip；CH12 143项通过；strict knowledge lint 0 errors；独立的CH17合成夹具校验为0 errors、5 warnings。5项均为既有治理门禁提示：数据集仍为DRAFT、未批准企业测试环境、未批准企业测试级别、30项SPAT源测试案例仍NOT_RUN、manifest checksum pending；并非etcd驱动测试失败。
- **边界：** 未启动真实三节点、未执行5项live集成测试；未验证mTLS/RBAC、Raft/quorum、多主机或生产吞吐；SQLite Coordinator业务服务未迁移，schema-v2仍是唯一生产权威；CH17-T004保持IN_PROGRESS。

## 6.20 CH17-T004 真实 etcd 单成员故障与多数派读写验证（第四十八轮，2026-11-26）

- **依赖：** 复用第四十七轮etcd3gw 2.7.0、`Etcd3gwV3Client`、三成员etcd v3.7.0 Compose；不重建KV/Txn/Lease适配层。
- **新增文件：** `tests/test_spare_parts_provider_authority_store_member_outage_etcd_integration.py`，增加第6项 opt-in live integration test；runner及工作流path过滤已扩展，可自动纳入所有`test_*etcd_integration.py`。
- **故障步骤：** 停止etcd1；让linearizable Range从失效首endpoint切换至etcd2；等待存活成员选出Leader；在剩余2/3多数派上完成Txn Compare/Put和线性一致读回；最后启动etcd1并确认三成员恢复。
- **最终实测：** [Run 45839556952](https://github.com/rexyll/cnc-knowledge/actions/runs/45839556952)真实etcd v3.7.0三成员一次性集群，6/6 PASS、0失败、0跳过；清理成功。诊断Artifact 15127610627，SHA-256 `74b04904535cce72b7a08fdf6265020bcb9086b43003106ab4eb4271847869f2`。
- **默认CI回归：** [Run 45839557095](https://github.com/rexyll/cnc-knowledge/actions/runs/45839557095)两个Job成功；全库500项unittest（494通过，6项opt-in live测试按设计skip），CH12 143项数值测试通过；strict lint 0 errors；fixture validator 0 errors/5项既有DRAFT与审批warning。
- **边界：** 这是一组Disposable CI smoke/integration test，不等于企业正式验收；ASSET-000092的30条正式场景全部继续PROPOSED_NOT_APPROVED / NOT_RUN。没有测试2成员失去quorum、网络分区、数据损坏、性能、mTLS/RBAC或真实多主机Coordinator；SQLite业务状态机没有迁移，schema-v2仍是生产唯一权威。CH17-T004保持IN_PROGRESS。

## 6.21 CH17-T004 etcd 双成员故障、失去多数派与恢复验证（第四十九轮，2026-11-26）

- **新增文件：** `tests/test_spare_parts_provider_authority_store_quorum_loss_etcd_integration.py`，新增第7项opt-in live integration test。
- **测试步骤：** 在初始3成员集群停止etcd1、etcd2；通过etcd3验证linearizable_get失败关闭；再对etcd3发送一次Txn，接受明确不可用或OUTCOME_UNKNOWN，但不允许返回成功；重新启动两个成员、等待quorum leader恢复；确认原key不存在，再对同一key执行VERSION=0 CAS写入和线性一致读回。
- **关键语义：** 没有多数派时不允许把单节点可达视为线性一致读写可用；写操作不自动重试；未知结果需在quorum恢复后进行线性一致读回确认。
- **真实集成结果：** [Run 45840903997](https://github.com/rexyll/cnc-knowledge/actions/runs/45840903997)在一次性etcd v3.7.0三成员集群7/7 PASS，0失败、0跳过；节点清理成功；Artifact 15128755397，SHA-256 `d326119ddda7cc64a1cf3e14fbefc83e21d4693b25d2b9d870604bbee28747b8`。
- **默认CI：** [Run 45840904137](https://github.com/rexyll/cnc-knowledge/actions/runs/45840904137)全库501项unittest（494通过、7项live测试按默认策略skip）、CH12 143项测试通过、strict lint 0 errors、fixture validator 0 errors/5项既有warning；两个Job全部成功。
- **限制：** 这是单次、受控、可丢弃环境验证，不是网络分区、磁盘损坏、性能、mTLS/RBAC或企业生产验收。ASSET-000092的30项正式场景均保持PROPOSED_NOT_APPROVED / NOT_RUN；schema-v2仍为唯一生产权威；CH17-T004继续IN_PROGRESS。

## 6.22 CH17-T004 etcd Watch Gateway 流式包络保真（第五十轮，2026-11-26）

- **目标：** 基于etcd3gw使用的HTTP Gateway server-streaming传输形式，补充低层Watch响应包络适配，避免高层事件迭代器丢失WatchResponse控制字段。
- **交付：** `Etcd3gwV3Client.watch()`可选流式接口；逐JSON响应帧解码；规范化WatchResponse header、watch_id、created/canceled/compact_revision/cancel_reason/fragment/events；KV和prev_kv二进制解码；HTTP响应关闭与断线异常传播。
- **能力门禁：** 只有真实服务端测试覆盖完整响应后才在Etcd driver上暴露Watch；若HTTP server-streaming不支持发送后续WatchProgress/Cancel请求，则不声明WatchProgress，取消只关闭流，不伪造服务端确认。
- **测试：** 默认Fake gateway contract覆盖任意chunk边界、完整字段、PUT/DELETE/prev_kv、fragment/compaction与断线；opt-in真实etcd集成覆盖created、变更事件和连接关闭。
- **安全和一致性：** Watch仅提供通知；安全状态仍来自linearizable Range/Txn；created/fragment不能错误推进cursor；流断线/compaction由上层Range snapshot + R+1恢复；写Txn仍一次发送并保留OUTCOME_UNKNOWN。
- **状态：** CH17-T004保持IN_PROGRESS；ASSET-000092正式矩阵未批准前不改写执行状态；schema-v2仍为唯一生产权威。

### 第五十轮 CI 验收补记（2026-11-26）

- 驱动 `scripts/spare_parts_provider_etcd3gw_driver.py` 新增可关闭的 `_Etcd3gwWatchStream`，使用已配置的 HTTP session 发送 `/v3/watch` create_request，并以增量 UTF-8/JSON 解析器恢复完整 server-streaming 响应帧。
- 规范化 header revision、watch_id、created、canceled、compact_revision、cancel_reason、fragment、events 及 KV/prev_kv；处理 proto3 默认 PUT 枚举省略时的默认值。WatchCreate 支持 start_revision、progress_notify、filters、prev_kv、range_end、watch_id 和 fragment。
- HTTP 接口未实现后续双向 WatchProgress/WatchCancel 请求；本驱动不暴露 watch_progress，close 只关闭底层响应流，不声称服务端 cancel ack。已建立流断线显式传播，上层通过线性一致 Range 和 R+1 恢复。
- Fake Gateway 新增任意 chunk 边界、完整包络、PUT/DELETE/prev_kv、流建立 failover、断线传播和 close 资源释放测试；driver 契约测试现 13 项。
- 真实服务端测试：[Run 45842517310](https://github.com/rexyll/cnc-knowledge/actions/runs/45842517310)在三成员 etcd v3.7.0 临时集群执行 8/8 live 测试全通过；诊断 Artifact 15128407498，SHA-256 `9c45a263c409f9f7eb808670df14c5a7f7455f8cea85ad0cadec5d053699ccb9`。
- 完整回归：[Run 45842517156](https://github.com/rexyll/cnc-knowledge/actions/runs/45842517156)两个 Job 成功；全库 505 项（497 passed、8 live opt-in skipped）；CH12 143 项通过；strict knowledge lint 0 errors；fixture validator 0 errors、5 项既有治理 warning。
- 限制：这证明指定版本/临时 Compose 环境的 server-streaming 字段解析和简单 PUT/DELETE 事件链路，不证明双向 WatchProgress/Cancel、生产断线压测、TLS/mTLS、RBAC 或多主机 Coordinator；30 项正式 ASSET-000092 场景仍未批准/未执行。CH17-T004 继续 IN_PROGRESS。

## 6.23 CH17-T004 etcd v3 Gateway mTLS 双向证书与信任链验证（第五十一轮，2026-11-26）

- **目标：** 在可丢弃三成员etcd v3.7.0 TLS集群中真实验证HTTPS服务端证书校验、强制客户端证书认证及失败关闭。
- **交付：** 临时CA/服务器证书/客户端证书生成脚本或runner；独立TLS Compose拓扑；opt-in live tests覆盖有效mTLS Range/Txn、缺失client certificate、错误CA；所有敏感材料仅存runner临时目录。
- **验证边界：** 不提交私钥/证书，不使用真实企业PKI，不把禁用verify或回退HTTP作为测试成功条件；明确区分证书链验证、客户端认证和etcd RBAC授权。
- **状态：** CH17-T004保持IN_PROGRESS；ASSET-000092的30项正式场景仍须企业批准；schema-v2仍是唯一生产权威。


### 第五十一轮执行结果（2026-11-27）

- mTLS runner、独立三成员 TLS Compose 拓扑和三个 live tests 已执行；[Run 45918152363](https://github.com/rexyll/cnc-knowledge/actions/runs/45918152363)成功，mTLS 3/3通过（有效证书读写、缺失客户端证书拒绝、错误CA拒绝）。Artifact 15163390323，SHA-256 `91014d3f47cf09152dd81488231494fdc04afc675b428cdad3e0556cf00aac74`。
- 默认 CI [Run 45918152436](https://github.com/rexyll/cnc-knowledge/actions/runs/45918152436)成功：508项unittest、CH12 143项、strict lint 0 errors、结构/数据0 errors/5项既有warning。
- mTLS 测试证书/私钥只在runner临时目录生成，退出清理；不作为企业PKI验收。ASSET-000092正式30项仍PROPOSED_NOT_APPROVED / NOT_RUN；CH17-T004仍IN_PROGRESS。

## 6.24 CH17-T004 etcd v3 Gateway RBAC 与最小权限账户验证（第五十二轮，2026-11-27）

- **目标：** 在mTLS三节点集成拓扑上启用etcd原生Authentication/RBAC，验证Coordinator etcd Gateway adapter能以认证用户执行受限KV操作，并严格遵守key prefix授权范围。
- **依赖：** 第五十一轮 compose-mtls.yaml、临时CA/client certificate runner、Etcd3gwV3Client和etcd v3.7.0三成员环境；不修改schema-v2生产权威，不迁移SQLite业务状态机。
- **场景：** root管理员临时配置reader/writer角色；reader仅可读 /cnc-knowledge-it/authorized/，不得写入；writer仅可读写 /cnc-knowledge-it/writable/，不得访问相邻未授权前缀；无token/错误凭证失败；mTLS仍保持强制。
- **驱动研究：** 核查etcd3gw 2.7.0的session/header扩展点；必要时增加显式token provider/Authorization header注入。token仅内存保存，密码/token不进入URL、日志和仓库；认证/授权失败不得被误判为transport failure而跨endpoint重试，不允许匿名或HTTP降级。token自动刷新/过期若本轮未实现须明确记录。
- **测试：** Fake transport验证Authorization header注入和fail-closed；独立live suite通过 /v3/auth/authenticate 取得临时token，再对真实etcd三成员集群执行Range/Txn正反向权限断言。所有CA、证书、密码和token均由CI临时生成/注入并清理。
- **验收：** 合法角色在授权范围内成功；读写和前缀越权均由etcd返回拒绝；无凭证/错误密码认证失败；TLS验证仍有效；权限拒绝不触发网络failover、不吞错、不降级。
- **状态边界：** 这是一次性集成验证，不代表企业IAM/密码管理/token轮换撤销/审计/生产RBAC验收。ASSET-000092正式30项仍PROPOSED_NOT_APPROVED / NOT_RUN；CH17-T004保持IN_PROGRESS。

### 第五十二轮执行结果（2026-11-27）

- Etcd3gwV3Client增加可选auth_token，给每个endpoint session注入Authorization header；Fake Gateway验证token传播和空token拒绝。
- Live [Run 45919206834](https://github.com/rexyll/cnc-knowledge/actions/runs/45919206834)成功：mTLS suite 8/8（原mTLS 3项 + RBAC 5项），普通三节点suite 8项全部通过。RBAC实测reader只读授权prefix、writer只读写授权prefix、跨prefix越权拒绝、无token/错误密码失败。Artifact 15163741056，SHA-256 `b7e7476a08e1e9c4a77e4bb02e2b80727dd09e1baadc1b66866b6a54b72c8ee0`。
- etcd gRPC-Gateway不接受通过非空客户端证书CN映射用户；最终使用无CN的CA签名client cert继续强制mTLS，RBAC身份通过用户名/密码换token和Authorization header实现。
- 默认CI [Run 45919206886](https://github.com/rexyll/cnc-knowledge/actions/runs/45919206886)成功：515项unittest（499通过、16项opt-in live skip）、CH12 143项、strict lint 0 errors、结构/数据0 errors/5项既有warning。
- token只显式注入并保存在内存，本轮不实现自动刷新/续期；企业IAM、凭据轮换、审计及生产密钥托管仍未验证。ASSET-000092正式30项继续PROPOSED_NOT_APPROVED / NOT_RUN；CH17-T004仍IN_PROGRESS。


## 6.25 CH17-T004 etcd Gateway Token 生命周期与认证故障语义（第五十三轮，2026-11-27）

- **目标：** 研究etcd v3.7.0 token TTL/类型及Gateway认证错误语义，在mTLS+RBAC三成员临时集群验证过期、重新认证、跨endpoint传递和认证服务暂时不可用行为。
- **任务拆解：** 核验v3.7.0 token TTL配置及默认值；实现短TTL隔离测试；捕获过期token、无效密码、权限拒绝、TLS失败、连接中断和服务端不可用的HTTP/gRPC错误细节；验证重新认证后新token可用及旧token行为；验证多个endpoint和Watch stream使用一致Authorization token；验证一成员停机时已有token数据请求与认证请求的区别。
- **安全要求：** token/密码/证书只在runner临时目录或进程内存；错误信息不得泄露凭据；权限拒绝/认证失败不得作为网络错误进行endpoint failover，不得匿名或明文降级。
- **实现决策门：** 不预设必须自动刷新。只有在真实协议、token TTL、并发刷新锁、时钟偏差、凭据来源/托管和故障语义可验证后，才引入自动token provider；否则保留显式token更新接口并将生命周期责任交给外部安全凭据提供方。
- **交付物：** etcd版本/配置与token生命周期说明、Fake Gateway错误分类/多endpoint测试、mTLS+RBAC live集成测试、更新后的CH17知识文章/实体/资源索引及CI证据。
- **验收边界：** 不声称企业IAM/生产轮换撤销/审计已完成；ASSET-000092仍由企业正式审批控制，schema-v2仍是唯一生产权威，SQLite Coordinator未迁移，CH17-T004保持IN_PROGRESS。


### 第五十三轮执行进展（2026-11-27）

- 新增SRC-000410～SRC-000412，核实etcd v3.7 simple token默认TTL为300秒、JWT TTL独立配置及simple/JWT设计差异。
- 驱动增加显式set_auth_token(token|None)更新全部endpoint session；新增Fake Gateway更新/清除和认证异常不触发failover测试。
- 新增独立10秒simple token mTLS集成阶段，覆盖token过期拒绝、重新认证、全部endpoint token更新、KV Range与Watch created握手；默认RBAC套件仍使用300秒TTL。
- 正文/实体/README/资源索引已同步。**验收结果：** Live [Run 45920726761](https://github.com/rexyll/cnc-knowledge/actions/runs/45920726761)成功：基础三节点6项、mTLS/RBAC 8项、10秒simple-token生命周期1项通过；Artifact 15164208273，SHA-256 `0b66c69eb7f1ecc12e0d8bfbbf80ab0bf51de739ec31d8d2e9f3db878619e476`。默认质量[Run 45920726730](https://github.com/rexyll/cnc-knowledge/actions/runs/45920726730)两个Job成功：518项unittest（501通过、17项opt-in skip）、CH12 143项、strict lint 0 errors。第五十三轮任务验收通过；未完成项：自动刷新、企业IAM/JWT密钥管理、生产撤销/轮换/审计；etcd3gw 2.7.0的通用Etcd3Exception尚未区分Unauthenticated与PermissionDenied，认证服务不可用与有效token存续的隔离故障场景未覆盖，列为后续任务。最终文档头质量CI Run 45920942863通过：518项unittest（501通过、17项opt-in skip）、CH12 143项、strict lint 0 errors、fixture validator 0 errors/5项既有warning。正式ASSET-000092状态不变。


## 6.24 CH17-T004 第五十四轮：Gateway认证错误分类与故障隔离（2026-11-27）

- **目标：** 明确区分HTTP Gateway认证失败（Unauthenticated）、权限拒绝（PermissionDenied）、其他客户端请求错误及传输/集群不可用，避免权限错误触发endpoint failover；补充单成员故障与quorum loss期间有效token请求和重新认证请求的分离验证。
- **驱动范围：** 增加结构化Gateway错误解析与稳定异常类型；兼容etcd3gw 2.7.0的通用Etcd3Exception文本载体及etcd v3.6+ google.rpc.Status响应；保留原始cause，未识别错误不猜测。只有连接/超时才触发只读failover，权限/认证/请求错误不重试。
- **测试范围：** Fake覆盖401/code16、403/code7、400认证失败、普通400参数错误、503/timeout、畸形JSON和第二endpoint未被触达；live mTLS/RBAC覆盖invalid token、越权读写及错误密码；故障集成实测已有token与重新认证在单节点故障/多数派丢失时的实际行为。
- **安全边界：** 不打印token/密码、不匿名降级、不将mTLS CN当作HTTP Gateway RBAC身份；写事务不跨endpoint自动重试；临时凭据和证书仅在runner内存/临时目录并清理。
- **验收：** Fake和live CI、默认全库质量CI均通过；本轮不等于企业IAM或生产HA认证服务验收。
- **治理：** ASSET-000092正式30项保持PROPOSED_NOT_APPROVED / NOT_RUN；schema-v2唯一生产权威，SQLite Coordinator未迁移，CH17-T004保持IN_PROGRESS。


### 6.24.1 第五十四轮执行结果（2026-11-27）

- 新增SRC-000413～SRC-000415，记录Gateway错误JSON、etcd rpctypes code 16/7和etcd3gw 2.7.0错误映射。
- 驱动错误规范化：401/code16为AuthenticationError，403/code7为PermissionDeniedError，明确错误密码消息识别为AuthenticationError，其他客户端请求错误为RequestError；只读failover仅限连接/超时。Fake driver测试20项。
- Live [Run 45922792420](https://github.com/rexyll/cnc-knowledge/actions/runs/45922792420)成功：普通三节点/成员故障/quorum suite 8项、mTLS/RBAC 12项、短TTL token 1项、认证/quorum隔离1项通过；Artifact 15165755534，SHA-256 `c3b8d8e25e91cc7bff7e3d2893a55688de0b2567836052a20cb887fd2bcc7608`。
- quorum loss时已有token Range和重新认证均超时；恢复quorum后旧token成功。此结果没有证明认证API在无quorum时独立可用。
- 默认质量[Run 45922792429](https://github.com/rexyll/cnc-knowledge/actions/runs/45922792429)成功：526项unittest（504通过、22项opt-in skip），CH12 143项、strict lint 0 errors、fixture validator 0 errors/5项既有warning。
- **未完成项：** 自动刷新、企业IAM/JWT密钥管理、生产凭据轮换/撤销/审计、网络分区、认证服务HA及多节点simple token长期传播未验证。正式ASSET-000092状态不变；CH17-T004保持IN_PROGRESS。


## 6.25 CH17-T004 etcd mTLS + RBAC 单成员故障与跨成员 Token 传播（第五十五轮，2026-11-27）

- **目标：** 补齐真实单成员停机时有效RBAC token的只读failover，以及同一simple token在健康成员之间的接受/传播验证。
- **依赖：** 第五十一至第五十四轮的mTLS Compose、临时CA/client cert runner、RBAC reader/writer fixture、Etcd3gwV3Client错误分类与只读failover契约。
- **测试设计：** 以临时root创建最小权限reader；认证后停止etcd1，保留etcd2/etcd3形成quorum；先通过driver的首个endpoint为etcd1、后续endpoint为etcd2和etcd3的顺序验证故障endpoint transport failover，再直接访问健康成员区分跨成员token接受；记录立即访问和短暂等待后访问结果；恢复etcd1并记录旧token状态；若旧simple token返回401，则从健康成员显式重新认证，验证新token在三个成员的接受状态及driver恢复读取。
- **错误边界：** 仅连接/超时可触发只读failover；401/403/请求错误不重试；写事务不跨endpoint重放。token传播失败必须与transport错误分开记录，禁止匿名回退和无界重试。
- **安全边界：** 临时密码/token/CA/证书私钥只存内存或runner临时目录；不输出秘密；Compose成员在finally中恢复，runner结束销毁volume。只对本测试Compose集群执行stop/start。
- **验收：** 实际2/3成员quorum持续可用；有效reader token对健康成员的实际结果被独立观测；driver failover成功/失败有准确证据；越权仍拒绝且不触发错误重试；节点恢复后三成员重新健康；live和默认质量CI通过。
- **任务状态：** COMPLETED。Live Run 45927091505与默认质量Run 45927138505均通过；实测停止单成员期间有效Token的只读failover成功，节点重启后旧simple Token返回HTTP 401，显式重新认证的新Token在3/3成员接受。该任务仅增加supporting engineering evidence；ASSET-000092仍PROPOSED_NOT_APPROVED / NOT_RUN；schema-v2唯一生产权威，SQLite Coordinator未迁移，CH17-T004保持IN_PROGRESS。


### 第五十五轮验收补充：重启后的 simple Token 语义

首次 live 运行结果显示，停止 etcd1 前后，reader Token 在三个成员均可用；停止 etcd1 后 Driver 的只读 Range 从健康成员成功；但重启 etcd1 后，原 Token 返回 HTTP 401。新增验证步骤：记录旧 Token 的确定性 401，随后从健康成员显式重新认证，检查新 Token 在三个成员是否均被接受，并验证 driver 使用新 Token 恢复读取。该实验只描述 etcd v3.7.0 本次实测行为，不外推为其他 token provider、etcd 版本或生产集群的通用结论。


### 第五十五轮执行结果（2026-11-27）

- Live [Run 45927091505](https://github.com/rexyll/cnc-knowledge/actions/runs/45927091505)成功：基础etcd 6项、mTLS/RBAC 12项、10秒Token生命周期1项、auth/quorum隔离1项、member-outage/token传播1项全部通过。专项测试观测到Token即时/收敛传播均3/3接受，停止etcd1后只读Range failover成功，重启后旧Token HTTP 401，从健康成员重新认证的新Token在3/3成员接受。
- 诊断Artifact [15167295428](https://github.com/rexyll/cnc-knowledge/actions/runs/45927091505/artifacts/15167295428)，SHA-256 `2f06dbcea1b1e69bf9dfcf2666bfedff3811321aa8a8dd1474181c88b75e7aff`。
- 默认质量[Run 45927138505](https://github.com/rexyll/cnc-knowledge/actions/runs/45927138505)成功：527项unittest（504 passed、23 skipped），CH12 143项，strict knowledge lint 0 errors，fixture validator 0 errors/5项既有warning。
- 已同步技术正文、README、资源索引、KNOW-000061和ASSET-000092 supporting evidence。正式30项场景审批/执行字段未改变。


## CH17-T004 第五十六轮：etcd 多数派网络分区与隔离成员恢复（2026-11-27）

- **目标：** 以Docker网络隔离模拟三成员etcd集群的真实少数派/多数派分区，验证多数派线性一致读写、少数派失败关闭及分区恢复后的数据收敛。
- **场景：** 在独立CI Compose网络中断开etcd1网络连接，保留其客户端映射端口；etcd2/etcd3保持互通。分别从多数派和隔离成员发起linearizable Range及Txn CAS，验证只有多数派能确认提交；多数派提交后重连etcd1并检查三成员一致可读。
- **实现要求：** 仅通过Docker Compose project/service标签定位测试容器；网络名称限定为本测试项目的默认网络；不修改宿主机iptables，不操作其他容器/网络。分区操作须有finally恢复；写请求仅发送一次，OUTCOME_UNKNOWN通过恢复后的Range核实。
- **验收：** 多数派读写成功；少数派线性一致读写失败关闭或结果未知，不返回成功；网络恢复后三成员健康且数据收敛；opt-in live suite与默认质量CI通过。
- **治理边界：** 仅为一次性etcd v3.7.0/Compose工程验证，不代表多机房或生产网络分区验收；ASSET-000092正式30项仍PROPOSED_NOT_APPROVED / NOT_RUN；schema-v2仍唯一生产权威，SQLite Coordinator未迁移；CH17-T004保持IN_PROGRESS。


## CH17-T004 第五十七轮：Coordinator Driver在少数派网络分区下的读取故障转移与写入未知结果核验（2026-11-27）

- **目标：** 将第五十六轮已通过的网络分区测试推进到Etcd3gwV3Client和EtcdV3CoordinatorAuthorityStore调用层，验证只读endpoint failover、事务单次发送及结果未知语义。
- **只读场景：** 让客户端endpoint集合包含隔离etcd1和健康多数派节点；用单endpoint请求先记录少数派Gateway的真实HTTP/gRPC/transport行为，再用多endpoint客户端验证只有连接/超时类异常触发只读failover。不得预设隔离节点必然TCP断开；认证、权限、请求及协议错误不得触发切换。
- **写入场景：** 通过Coordinator Store向隔离少数派发送一次CAS Txn，记录调用次数、响应类别与存储层结果。校验Txn/Lease写请求不跨endpoint重试；仅当适配器将传输不确定性映射为结果未知时断言 `OUTCOME_UNKNOWN`，不得将Gateway明确拒绝混同为未知提交。
- **恢复场景：** finally恢复专用Compose网络并等候三成员恢复；不重放首次写请求；通过线性一致读取及幂等key核实首次事务究竟未提交、已提交但响应丢失或明确失败，确认没有重复写入。
- **Fake契约：** 验证read-only真实transport异常可failover、401/403/其他请求错误不failover、Txn只发送一次、响应丢失保持既有 `OUTCOME_UNKNOWN` 契约。Fake结果不得替代live Raft证据。
- **资源/安全边界：** 仅允许操作本CI一次性Compose project/network，继续校验Compose project/service标签；禁止修改宿主机iptables或触碰其他容器/网络；临时key唯一，日志不得包含凭据，网络恢复置于finally。
- **验收：** 同时取得Fake契约、三成员live测试和最新默认质量CI证据；准确记录少数派Gateway实际返回类别、endpoint尝试路径、Txn发送次数及恢复后数据状态。仍不构成企业生产故障演练，也不改变ASSET-000092正式30项的审批/执行状态。

### 第五十六轮最终验收结果（2026-11-27）

- Live [Run 45929955634](https://github.com/rexyll/cnc-knowledge/actions/runs/45929955634)成功；网络分区专项 `test_minority_partition_fails_closed_and_majority_recovers` 1/1 PASS（8.248秒）。etcd1从专用Compose网络断开后，其本地线性一致Range/Put失败；etcd2/etcd3多数派CAS写入及读回成功；finally恢复网络并确认etcd1线性一致读回多数派提交值。Artifact [15168271744](https://github.com/rexyll/cnc-knowledge/actions/runs/45929955634/artifacts/15168271744)。
- Runner行续接缺陷已由 `ca2ce5f115193a51f974e7cb18ab240e6a27e8a7` 修复。修复前两次失败日志为Bash line 63语法错误；修复后live workflow全部步骤成功。
- 最新文档head之前的默认质量 [Run 45930090004](https://github.com/rexyll/cnc-knowledge/actions/runs/45930090004)：528项unittest（504 passed、24 skipped），CH12 143项通过，strict knowledge lint 0 errors/5项既有治理warning，结构和最终自检0 errors。SPAT夹具30包模拟通过但business_test_status仍NOT_RUN。
- 第五十六轮专项任务：`COMPLETED`；CH17-T004总状态仍`IN_PROGRESS`。ASSET-000092正式30项继续`PROPOSED_NOT_APPROVED / NOT_RUN`；schema-v2仍唯一生产权威，SQLite Coordinator业务状态机未迁移。


### 第五十七轮最终验收结果（2026-11-27）

- Live [Run 45931474359](https://github.com/rexyll/cnc-knowledge/actions/runs/45931474359)整个Job success；基础网络分区测试和新增Driver层测试均通过，网络分区文件2项测试耗时8.670秒。
- 真实只读Range从隔离首endpoint `127.0.0.1:23791` 切换至健康多数派 `127.0.0.1:23792` 后成功；隔离etcd1的CAS Txn只发送一次，适配层返回 `OUTCOME_UNKNOWN/ConnectionError`；恢复后线性一致读回为 `not-committed`，未重放事务。
- mTLS、短TTL Token、auth/quorum隔离、RBAC成员故障/Token传播、诊断上传和Compose清理均成功。Artifact [15168243294](https://github.com/rexyll/cnc-knowledge/actions/runs/45931474359/artifacts/15168243294)。
- 默认质量[Run 45931474322](https://github.com/rexyll/cnc-knowledge/actions/runs/45931474322)成功：529项unittest（504 passed、25 skipped），CH12 143项，strict lint 0 errors/5项既有warning，结构自检0 errors；SPAT 30包仅模拟，business_test_status仍NOT_RUN。
- 第五十七轮工程任务：`COMPLETED`；未覆盖Txn已提交但响应丢失的精确时间窗，不外推etcd v3.7.0之外的Gateway语义。CH17-T004总任务仍`IN_PROGRESS`；ASSET-000092正式30项仍`PROPOSED_NOT_APPROVED / NOT_RUN`；schema-v2仍唯一生产权威，SQLite Coordinator业务状态机未迁移。



### 第五十八轮任务计划：Lease续租失败、租约到期与Leader Fencing的网络分区验证

- **目标：** 基于第五十六/五十七轮三成员网络分区夹具，验证当持有Lease的协调器只能访问少数派时，KeepAlive不能被误认为成功；在多数派上观察租约到期、authority key删除及新Leader fencing epoch推进。
- **初始状态：** 在多数派建立唯一短TTL Lease，将Leader/authority记录绑定Lease，并记录初始epoch、key和revision；所有key均用唯一临时前缀，测试开始前线性一致读回确认初始状态。
- **分区操作：** 按Compose project/service labels确认etcd1身份，仅从专用测试网络断开etcd1。把Etcd3gwV3Client固定到隔离成员，执行LeaseKeepAlive；记录真实HTTP/Gateway/transport错误和调用结果。不得因请求未抛异常或本地定时器尚未到期而推断续租成功；Store报告Unavailable时，协调器必须按fail-closed语义停止依赖该Lease的leader授权。
- **多数派观察：** 从etcd2/etcd3使用线性一致读取/LeaseTimeToLive观察TTL；不对少数派重复KeepAlive，不以健康endpoint替少数派客户端代发。等候租约自然到期，确认lease-bound authority key消失；用CAS建立更高epoch的新Leader记录，并验证旧epoch的授权写入被拒绝。
- **恢复核对：** finally重新连接etcd1并等待三成员恢复；线性一致确认旧Lease/key不会复活，旧epoch CAS仍失败，新epoch值一致。测试不重放第一次KeepAlive或Leadership Txn。
- **契约测试：** Fake覆盖KeepAlive transport timeout、Gateway明确拒绝、Lease状态到期、authority fail-closed及fencing CAS拒绝；写入/续租请求保持单次发送。准确区分已确认续租、明确失败和结果未知。
- **安全边界：** 仅操作本CI一次性Compose项目/网络/容器；不修改宿主机iptables，不触碰其他容器/网络；所有恢复置于finally；临时凭据和key不得输出；不将本轮工程冒烟测试视作生产Leader HA验收。
- **验收：** live三成员Lease分区场景、Fake契约、全库质量CI、CH12、strict lint和结构校验通过；日志包含隔离endpoint结果、quorum侧TTL/删除时序、新epoch与旧epoch fencing结果。ASSET-000092正式30项仍不得自动批准或标记执行。


### 第五十八轮最终验收（2026-11-27）

- Live [Run 45933111643](https://github.com/rexyll/cnc-knowledge/actions/runs/45933111643)成功；新增Lease partition/fencing测试1/1 PASS（14.526秒）。KeepAlive客户端配置3个endpoint，实际只触达隔离etcd1的`127.0.0.1:23791`一次，Store返回`AuthorityStoreUnavailableError`；健康多数派TTL从7秒降至5秒。
- Lease自然过期后TTL报告`-1`，随后多数派线性一致Range确认旧leader key被删除；新Lease-bound leader以epoch 2建立。旧owner/epoch=1 fencing CAS失败，新epoch=2写入成功；网络恢复后原隔离成员观察到新Leader及epoch 2。Artifact [15169352034](https://github.com/rexyll/cnc-knowledge/actions/runs/45933111643/artifacts/15169352034)。
- 默认质量[Run 45933111606](https://github.com/rexyll/cnc-knowledge/actions/runs/45933111606)成功：530项unittest（504 passed、26 skipped），CH12 143项，strict lint 0 errors/5项既有warning，结构/最终自检0 errors；SPAT 30包仅离线模拟，business_test_status仍NOT_RUN。
- 第五十八轮工程任务：`COMPLETED`；正式ASSET-000092 30项仍`PROPOSED_NOT_APPROVED / NOT_RUN`，CH17-T004总任务`IN_PROGRESS`，schema-v2仍唯一生产权威，SQLite Coordinator业务状态机未迁移。



### 第五十九轮任务计划：少数派分区下LeaseRevoke未知结果与恢复后核对

- **目标：** 验证变更型LeaseRevoke在隔离首endpoint上的单次发送和结果未知语义，确认恢复后通过LeaseTimeToLive与lease-bound authority key状态核对结果；禁止自动跨endpoint重试。
- **初始状态：** 在健康多数派创建唯一短TTL Lease，并将唯一authority key绑定该Lease；记录lease ID、TTL、key revision及三成员状态。
- **分区操作：** 仅从专用CI Compose网络断开etcd1，客户端配置全部三个endpoint且将etcd1置于首位；通过记录型HTTP post捕捉LeaseRevoke真实调用路径。验证请求只触达首endpoint，不会自动转向健康多数派；记录Store返回的OutcomeUnknown/Unavailable或其他实际Gateway分类，不预设错误类型。
- **恢复核对：** finally恢复网络并确认三成员quorum；不重放首次Revoke。通过健康多数派的LeaseTimeToLive和线性一致Range判断原Lease是否仍存在、authority key是否仍绑定；区分“撤销已完成但响应丢失”与“撤销未提交”。如仍存在，只有完成首次结果读取记录后，才由测试显式发起一次新的多数派Revoke清理并验证key删除。
- **契约测试：** 对LeaseGrant/KeepAlive/Revoke增加记录型Fake Gateway断言：每个变更RPC至多一次endpoint dispatch；连接响应丢失映射遵循Store端口的OUTCOME_UNKNOWN/Unavailable定义；HTTP认证、权限与请求错误不伪装为传输超时。
- **安全边界：** 仅操作本CI一次性Compose项目/网络及通过标签校验的容器；不修改宿主机iptables，不接触其他容器；所有网络恢复在finally路径，临时key唯一，日志不得包含凭据。
- **验收：** Live三节点分区测试、Fake契约、全库质量CI、CH12、strict lint与结构校验通过；报告需记录endpoint attempts、首次Revoke结果分类、恢复后Lease/key状态及显式清理动作。ASSET-000092正式30项仍不得自动批准或标记执行。



### 第五十九轮最终验收结果（2026-11-27）

- **实现提交：** `c8c4d404004ed23eee12feabd31294e53b49ac81`；新增 `tests/test_spare_parts_provider_authority_store_lease_revoke_partition_etcd_integration.py`，并扩展 `tests/test_spare_parts_provider_etcd3gw_driver.py` 中的Fake契约测试。集成Runner续行修复提交：`9c1a91a6c73cb6acb8f9278296667f0c07fa2d44`。
- **Fake契约：** 新增两项测试，分别验证LeaseGrant/KeepAlive/Revoke的传输失败至多派发到一个endpoint，以及Gateway认证、权限和普通请求错误保持其明确类型、不作为传输错误处理。驱动测试方法总数更新为22。
- **Live结果：** [Run 45936468822](https://github.com/rexyll/cnc-knowledge/actions/runs/45936468822)整体Job success。新增 `test_minority_lease_revoke_is_single_dispatch_and_reconciled_after_recovery` 1/1 PASS。测试在健康多数派创建TTL=60秒Lease，将唯一authority key绑定Lease并记录key revision=16；隔离etcd1后，三endpoint客户端的首次Revoke只向 `http://127.0.0.1:23791` 派发一次，Store返回 `AuthorityStoreOutcomeUnknownError`，没有自动failover或重放。
- **恢复核对：** 网络恢复并确认三成员quorum后，测试在线性一致读回中首先确认原authority key仍存在、value/lease ID/revision未变化且Lease TTL仍为正，因此本次首次Revoke被判定为 `revoke-not-committed`。只有记录该结果后，测试才向健康多数派显式发送一次新的Revoke清理；authority key随后删除，revision从16变为17，LeaseTimeToLive最终报告 `ttl=-1`。结构化日志的 `cleanup_action` 为 `one-explicit-revoke-through-healthy-majority`。
- **整体Live阶段：** 普通etcd集成、mTLS、短TTL Token生命周期、auth/quorum隔离、mTLS/RBAC成员故障与Token传播全部成功；诊断采集、Compose容器/volumes清理和Artifact上传全部成功。诊断Artifact [15170653184](https://github.com/rexyll/cnc-knowledge/actions/runs/45936468822/artifacts/15170653184)。
- **默认质量：** [Run 45936468828](https://github.com/rexyll/cnc-knowledge/actions/runs/45936468828)两个Job均success：全库533项unittest（506 passed、27 skipped）；CH12 143项通过；strict knowledge lint 0 errors、5项既有warning；结构校验0 errors。SPAT 30包仅离线模拟校验，`business_test_status=NOT_RUN`、`external_connections=NO`、`writes=NO`。
- **失败修复记录：** 初始代码提交触发的Live Run 45936376325在测试启动前因Runner测试文件列表缺少Bash续行符而失败，未执行场景；CI已清理一次性容器/volumes。修复Runner后重新执行的Run 45936468822成功。该首次语法失败不计作场景测试失败。
- **解释边界：** 本轮验证的是隔离首endpoint下Revoke只发送一次、结果未知时不重试、恢复后能区分本次未提交并显式清理。没有精确注入“etcd已提交Revoke但Gateway响应在返回前丢失”的窗口；该实验不是生产HA或正式业务验收。ASSET-000092仍30项、`PROPOSED_NOT_APPROVED / NOT_RUN`；schema-v2仍是唯一生产权威，SQLite Coordinator业务状态机未迁移，CH17-T004总体保持`IN_PROGRESS`。


### 第六十轮任务计划：Lease-bound authority key Watch删除事件与断流恢复核对

- **目标：** 验证Lease Revoke触发的authority key DELETE事件是否携带完整Watch响应包络和`prev_kv`租约信息，并验证Watch中途断流后通过线性一致快照与`R+1`重建不会遗漏或重复业务删除。
- **正常事件路径：** 在三成员一次性CI集群创建唯一Lease并绑定leader authority key；先执行线性一致Range取得revision R，再从R+1建立Watch，验证created握手、LeaseRevoke后唯一DELETE事件、`prev_kv`中的原value/lease ID/mod_revision，以及事件header revision严格大于R。
- **断流与恢复路径：** 单独覆盖Watch连接建立后stream断开；确认已建立的Watch不会被驱动静默自动重放或切换。恢复quorum后执行线性一致Range快照，记录新revision及key实际存在/不存在，再从快照revision+1恢复Watch；对断流期间已发生的删除以快照结果为准，不重复执行Revoke。
- **边界与契约：** 保持当前HTTP Gateway单向server-stream能力边界；不声称支持双向WatchProgress/WatchCancel。验证Watch iterator关闭、恢复游标、DELETE/prev_kv解码和不自动重放；不将观察到的Watch事件作为独立于KV线性一致状态的权威。
- **安全边界：** 只操作一次性Compose项目/网络及标签验证后的容器；不修改宿主机iptables、不触碰其他容器；finally恢复网络并等待三成员quorum；使用唯一临时key，不输出token/凭据。
- **验收：** Fake Watch契约、三成员Live正常删除事件与断流恢复、全库质量CI、CH12、strict lint及结构校验通过。该测试仍属engineering supporting evidence，不改变ASSET-000092正式30项矩阵审批/执行状态。



### 第六十轮最终验收结果（2026-11-27）

- **实现提交：** `112119448212636698280af5a63313a50a4a3a71`，新增 `tests/test_spare_parts_provider_authority_store_lease_watch_recovery_etcd_integration.py`，包含2项真实集成测试，并注册到 `scripts/etcd-integration/run.sh`。Runner续行修复提交为 `ac1d296e45e19715850c5aee5258ddd6b3a7e617`。
- **Lease Revoke DELETE事件：** [Live Run 45938253313](https://github.com/rexyll/cnc-knowledge/actions/runs/45938253313) 中 `test_lease_revoke_emits_delete_with_previous_lease_bound_kv` 1/1 PASS。线性一致Range基线revision=18，Watch从revision=19建立；Revoke后收到唯一DELETE事件，event/header revision均为19。`prev_kv.mod_revision=18`，`prev_kv.lease_id`与原Lease一致；DELETE当前KV无entry，后续线性一致Range在revision 19确认key不存在。
- **已建立Watch断流与快照重建：** 同一Live Run中 `test_watch_disconnect_rebuilds_from_linearizable_snapshot_plus_one` 1/1 PASS。Watch首次只向etcd1 `http://127.0.0.1:23791`发送建立请求；停止通过Compose project/service标签验证的etcd1容器后，已建立流显式返回 `AuthorityStoreUnavailableError`，未自动切换或重放。随后经etcd2/etcd3多数派撤销Lease，删除revision=21。重启etcd1并确认三成员恢复后，线性一致快照revision=21、key不存在；从revision=22恢复Watch，随后提交的首个新事件为PUT、revision=22，证明旧DELETE没有被重放，恢复后的新Watch正常工作。
- **Live全流程：** Run 45938253313整体success；普通etcd集成（含本轮2项Watch测试）、mTLS、短TTL Token、auth/quorum隔离、mTLS/RBAC成员故障和Token传播阶段全部success；诊断采集、Compose容器/volumes清理及Artifact上传均success。诊断Artifact [15171088378](https://github.com/rexyll/cnc-knowledge/actions/runs/45938253313/artifacts/15171088378)。
- **默认质量门禁：** [Quality Run 45938253249](https://github.com/rexyll/cnc-knowledge/actions/runs/45938253249)两个Job success：全库535项unittest（506 passed、29 skipped）；CH12 143项通过；strict knowledge lint 0 errors、5项既有warning；结构校验0 errors。SPAT 30包仅离线模拟，`business_test_status=NOT_RUN`、`external_connections=NO`、`writes=NO`。
- **失败修复记录：** 初始实现提交触发的Live Run 45938226096因Runner测试文件列表缺少Bash续行符在启动测试前失败，未产生测试场景结论。修复提交 `ac1d296e45e19715850c5aee5258ddd6b3a7e617` 后的Run 45938253313完整通过。
- **解释边界：** 证据仅代表一次性etcd v3.7.0 / etcd3gw 2.7.0三节点CI环境。Watch只提供单向HTTP server-streaming能力，不包含双向WatchProgress/WatchCancel；Watch不是权威状态源，断流后仍必须线性一致Range快照并从R+1恢复。该工程测试不等于生产HA或正式矩阵验收。ASSET-000092仍30项、`PROPOSED_NOT_APPROVED / NOT_RUN`；schema-v2仍是唯一生产权威，SQLite Coordinator业务状态机未迁移，CH17-T004总体保持`IN_PROGRESS`。

### 第六十一轮任务计划：Watch compaction取消、游标失效与快照恢复

- **目标：** 在一次性三节点集群验证Watch请求的起始revision已被etcd compaction覆盖时，服务端返回canceled/compact_revision；上层不得沿失效游标继续消费，必须通过线性一致Range重建快照，再以快照revision+1开启新Watch。
- **压缩路径：** 创建唯一测试key并记录早期revision R；产生后续修订，使用项目标签验证后的etcd容器内etcdctl仅对本次一次性集群执行指定revision的compact；然后尝试从被压缩的旧revision建立Watch，检查created/canceled、compact_revision和cancel_reason字段，并确认没有返回伪造的历史事件。
- **恢复路径：** 读取取消Watch后的线性一致快照，记录snapshot revision、key value/mod_revision；从snapshot revision+1重新Watch；提交唯一新PUT/DELETE marker，验证恢复后仅收到新修订事件，不重放快照之前的事件。
- **契约及安全边界：** 延续Fake Watch对canceled/compact_revision/resume_revision语义的检查；不实现或声称支持双向WatchProgress/WatchCancel。etcdctl只在一次性Compose项目和标签确认的服务容器内执行，不修改宿主机iptables、不接触其他容器；唯一临时key，finally关闭流、清理key/Lease，Runner最后销毁容器和volumes。
- **验收：** Live compaction/canceled响应、线性一致快照和R+1恢复通过；全库质量CI、CH12、strict lint与结构校验通过。仍是supporting engineering evidence，不改变ASSET-000092正式30项矩阵审批/执行状态。


### 第六十一轮最终验收结果（2026-11-27）

- **实现与修复提交：** `ffc3421c599720fdf3e1312ed5060fb1fa6d301b`（新增Live用例、Fake契约及Runner注册）、`10b0b6f8ed5cbb174afc5e8a2e5bb42cc37a2aca`（处理created握手帧）、`6757927ec90ef8e1d060af07e5da41bf9c7d8af4`（将compaction推进到R+1）、`ce04581989f1b703a2cbb05445d0b3db114e451d`（兼容无Header的canceled终止帧并增加Fake测试）、`1afc40393fc9cfa0d901ab385882d0807a657b0f`（允许Gateway省略可选cancel_reason文本）。
- **Live验证：** [Run 45940105118](https://github.com/rexyll/cnc-knowledge/actions/runs/45940105118)整体success。新增 `test_compacted_watch_is_canceled_then_snapshot_plus_one_resumes` 1/1 PASS；原有三节点、成员故障、quorum、分区、Lease、Watch恢复、mTLS、短TTL Token、auth/quorum和RBAC成员故障阶段均成功。诊断Artifact [15172995164](https://github.com/rexyll/cnc-knowledge/actions/runs/45940105118/artifacts/15172995164)，SHA-256 `01ee63687fc67194471e55246412854604314700c2d160870bbff17ca77bed76`。
- **Compaction与恢复实测：** 旧Watch start_revision=24；一次性三成员etcd v3.7.0执行compaction至revision=25。服务端先返回created握手，再返回canceled=true、compact_revision=25；取消帧无事件，`resume_revision=None`。Gateway未提供cancel_reason文本（保留为空字符串）。线性一致Range快照revision=25，snapshot mod_revision=25且value与最新值一致；新Watch从revision=26开始，首个事件为PUT revision=26，prev_kv与快照值一致；未重放压缩前事件。
- **默认质量门禁：** [Quality Run 45940105074](https://github.com/rexyll/cnc-knowledge/actions/runs/45940105074)两个Job success：537 unittest（507 passed、30 skipped）；CH12数值测试143项通过；strict knowledge lint 0 errors、5项既有warning；结构/data校验0 errors。SPAT 30包仅离线模拟，`business_test_status=NOT_RUN`、`external_connections=NO`、`writes=NO`。
- **协议兼容修正：** etcd v3.7.0 Gateway的compaction取消帧可能省略ResponseHeader和可选cancel_reason。驱动仅对`canceled=true`终止帧允许缺失Header，并将未提供的header revision规范化为0；非取消数据帧仍严格要求Header。取消游标不可恢复，业务层必须丢弃旧游标并以线性一致快照+1重建。
- **安全及治理边界：** etcdctl仅在Compose project/service标签核验后的本项目etcd1容器中执行；Live结束后诊断采集、一次性Compose容器、volumes和网络清理均success。该实验是一次性CI supporting evidence，不是生产HA或正式矩阵验收；ASSET-000092仍30项、`PROPOSED_NOT_APPROVED / NOT_RUN`；schema-v2仍是唯一生产权威，SQLite Coordinator业务状态机尚未迁移，CH17-T004保持`IN_PROGRESS`。

### 第六十二轮任务计划：Watch progress notification与无事件响应游标语义

- **目标：** 在一次性三节点etcd集群中验证WatchCreate的`progress_notify=true`是否产生无事件进度响应，解析并记录response header revision、watch_id、created/canceled和events为空等字段。
- **恢复与权威边界：** 比较进度通知revision与线性一致Range快照revision；明确progress notification只能辅助推进观察游标，不能替代Range确定KV状态。连接中断后仍以线性一致Range快照及snapshot revision+1恢复。
- **验证：** 覆盖有/无事件响应顺序、progress header revision单调性、关闭stream后的资源释放和Fake Gateway契约；不得声称实现双向WatchProgress/WatchCancel。
- **安全及治理：** 仅使用一次性Compose集群和标签核验容器；不改宿主机网络、不触碰其他容器。所有结果仍为supporting engineering evidence，不改变ASSET-000092正式矩阵状态。

## 第六十二轮：Watch progress notification与无事件响应游标语义（2026-11-27）

- **任务目标：** 验证WatchCreate的`progress_notify=true`是否会返回无事件的进度响应，并明确进度revision与线性一致Range快照的职责边界。
- **实现提交：** `7e288e8af31207d32d872b4e3a1d58471611b809`（新增Fake Gateway与Live进度通知测试，并将一次性Compose etcd1的`--watch-progress-notify-interval`设为1s）；`869c38d03c0755458fb52cdbcdb4bac08a708c83`（允许Gateway返回零值watch_id，不假设ID必须大于0）。均快进提交至`main`。
- **Live：** [Run 45944091683](https://github.com/rexyll/cnc-knowledge/actions/runs/45944091683)整体success。compaction/快照恢复和progress通知两个Watch专项均通过；后续mTLS、短TTL Token、auth/quorum、RBAC成员故障、诊断采集、Compose清理及Artifact上传均success。诊断Artifact [15174705258](https://github.com/rexyll/cnc-knowledge/actions/runs/45944091683/artifacts/15174705258)，SHA-256 `52fd565b6eeb804b4ad07e9071c588acf4368ed098e36de6f1d20ca9f1d2f88a`。
- **进度帧实测：** Watch连接一次性集群etcd1 `http://127.0.0.1:23791`。created响应header revision=28、watch_id=0；对被Watch key以外的marker执行写入，marker revision=29。随后收到`is_progress=true`的空响应：watch_id=0、header revision=29、events数量=0、resume_revision=30。created与progress两个响应的watch_id一致；本次HTTP Gateway将该默认ID呈现为0，因此测试不再假设watch_id必须为正数。
- **Range对照：** 随后的线性一致Range快照revision=29，确认被Watch key仍存在且值/mod_revision未变化；本次snapshot revision与progress header revision相等。空进度帧本身不携带KV内容，不能用它判断key值或存在性。该实测仅在健康三节点场景；官方etcd说明progress header revision来自Watch所连接的本地节点，在网络分区时可能低于quorum读revision，故不能将进度帧当作权威快照。参考[etcd v3.7 Watch API](https://etcd.io/docs/v3.7/learning/api/)、[etcd v3.7交互指南的Watch progress说明](https://etcd.io/docs/v3.7/dev-guide/interacting_v3/)及[配置选项](https://etcd.io/docs/v3.7/op-guide/configuration/)。
- **默认质量门禁：** [Quality Run 45944091695](https://github.com/rexyll/cnc-knowledge/actions/runs/45944091695)两个Job success：539 unittest（508 passed、31 skipped）；CH12数值测试143项通过；strict knowledge lint 0 errors、5项既有warning；结构/data检查0 errors。SPAT 30包仅离线模拟，`business_test_status=NOT_RUN`、`external_connections=NO`、`writes=NO`。
- **失败修复记录：** 首次Live Run 45943942778因测试误假设服务端`watch_id>0`而在新用例断言失败，其他既有阶段在该断言前均通过，诊断Artifact上传和一次性Compose清理成功。修复后Run 45944091683完整通过。该初始断言失败不计作Watch行为通过。
- **能力边界：** 本轮验证的是WatchCreate `progress_notify=true`产生的周期性通知；不代表驱动实现双向`WatchProgress`请求或`WatchCancel`。显式双向请求仍不支持；Watch仍是变更提示，权威状态须由线性一致Range确认。以上仅为一次性etcd v3.7.0 / etcd3gw 2.7.0 CI supporting evidence，不是生产HA或业务Coordinator迁移验收。
- **治理状态：** ASSET-000092仍30项、`PROPOSED_NOT_APPROVED / NOT_RUN`；schema-v2仍为唯一生产权威，SQLite Coordinator业务状态机尚未迁移，CH17-T004保持`IN_PROGRESS`。

### 第六十三轮任务计划：少数派成员上的Watch progress revision滞后

- **目标：** 在一次性三节点集群中，让Watch流保持连接在隔离的单个成员，利用`progress_notify=true`观察该成员本地progress header revision；同时由剩余多数派提交新revision，并进行线性一致Range对照。
- **验证：** 记录本地progress header revision、多数派marker提交revision与quorum Range snapshot revision，验证progress watermark可能落后且不携带KV值；恢复网络后先执行线性一致Range快照，再从snapshot revision+1恢复Watch，确认无事件遗漏/重放。
- **边界：** 只操作一次性Compose网络和标签核验的容器；不修改宿主机iptables，不接触其他容器。WatchProgress双向API仍未实现；此任务仍为supporting evidence，不改变ASSET-000092正式矩阵审批/执行状态。

## 第六十三轮结果记录：少数派成员上的Watch progress revision滞后（2026-11-27）

- **任务状态：** 第六十三轮分区、progress watermark对照、网络恢复、线性一致快照及R+1 Watch续接均已通过；Live与Quality两条GitHub Actions均整体success。
- **实现提交：** `c3d3fb6e91e5067da7391ea0274ba51b73bd1d4a`新增少数派Watch Live测试；`6fb4d77e269a01a23f542caf505259d9a362c34c`注册到etcd集成Runner；`b4f23d87619bb4046a3cf2ce37a049d71e175816`修复Runner测试列表续行；`6109e50d4657e711311179178061abb5b4868858`以已应用的本地基线revision建立Watch；`ed191dca2157e536a585036f28b60dcdb53c2a1d`为成员重加入后的线性一致Range探测增加有界只读重试。全部提交到`main`，没有创建分支。
- **隔离拓扑与安全边界：** 一次性三节点etcd v3.7.0集群中，仅给经Compose project/service标签核验的etcd1连接专用临时Docker bridge网络，再从Compose peer网络断开etcd1；Watch HTTP流继续通过专用网络连接etcd1，etcd2/etcd3保持多数派。清理前重新接回Compose网络，最后移除专用网络、容器与数据卷。未修改宿主机iptables或其他容器。
- **基线与Watch建立：** 被监视key的初始PUT revision=31；写入一个不属于Watch key的baseline marker revision=32，并分别通过多数派和etcd1线性一致读取确认revision=32已应用。Watch从包含式`start_revision=32`建立，created watch_id=0；采用该基线是为了保证本地watcher已同步，同时避免重放revision=31的初始PUT。
- **少数派revision对照：** etcd1与多数派隔离后，多数派连续提交三个被监视key更新，revision依次为33、34、35；多数派线性一致Range revision=35，值为第三次更新。隔离etcd1上的两次空Progress Notification header revision均为32，events=0，且没有观察到多数派写入事件。由此验证本地progress watermark可低于quorum线性一致读取revision；不能据此证明多数派最新状态。
- **恢复与续接：** 将etcd1接回Compose peer网络并等待三成员恢复；多数派线性一致快照revision=35，etcd1随后提供revision=35的线性一致读。丢弃隔离期间旧Watch游标，从`snapshot_revision+1=36`重新建立Watch；随后提交revision=36的新PUT，恢复Watch只返回该事件一次，prev_kv与快照中的最后一个多数派值一致；下一响应是空Progress帧。记录`no_partition_write_replayed=true`，没有重放revision 33–35，也没有遗漏恢复后的revision 36。
- **Live证据：** [Run 45946092810](https://github.com/rexyll/cnc-knowledge/actions/runs/45946092810)整体success；Watch分区及恢复专项1/1 PASS（6.213s），既有普通etcd、mTLS、短TTL Token、auth/quorum隔离、mTLS RBAC成员故障/Token传播阶段均success；诊断采集、Compose容器/volumes清理和Artifact上传均success。诊断Artifact [15174961822](https://github.com/rexyll/cnc-knowledge/actions/runs/45946092810/artifacts/15174961822)，SHA-256 `5d72bea9eeb46ea6d9a26b90204f5c350797a393c774852b64792520af6a5364`。
- **质量门禁：** [Quality Run 45946092822](https://github.com/rexyll/cnc-knowledge/actions/runs/45946092822)两个Job均success：全库540项unittest（32项按条件跳过）；CH12数值资源测试143项通过；strict knowledge lint通过；知识结构/data检查0 errors（178个Markdown文件、22个章节、260条实体记录、240条关系记录、412条来源记录）。
- **失败修复与测试推理：** 第一版因`start_revision`高于隔离成员本地已应用revision，服务端没有向未同步watcher发送progress；修正为先应用revision=32的独立marker再从32建立Watch。恢复网络后立即Range可能暂时失败，因此只对只读线性一致Range执行最多30秒重试，不重放写操作。最终通过运行证明的是上述修正路径，而不是前两版失败结果。
- **协议与能力边界：** 参考[etcd v3.7 Watch交互指南](https://etcd.io/docs/v3.7/dev-guide/interacting_v3/)：Progress Notification header revision属于Watch所连接的本地成员；成员失去quorum时可能落后于多数派读。Range默认线性一致，仍是确认KV状态的权威途径。当前工程只验证WatchCreate的周期性`progress_notify=true`通知，未实现或声称支持双向`WatchProgress`/`WatchCancel`。
- **治理状态不变：** 本轮是一次性etcd v3.7.0 / etcd3gw 2.7.0 CI supporting engineering evidence，不等于生产HA或业务Coordinator迁移验收；ASSET-000092仍30项、`PROPOSED_NOT_APPROVED / NOT_RUN`；schema-v2仍为唯一生产权威；SQLite Coordinator业务状态机尚未迁移；CH17-T004总体保持`IN_PROGRESS`。


### 第六十四轮任务计划：少数派Watch期间多数派Compaction与恢复边界

- **目标：** 在一次性三节点etcd集群中，让Watch持续连接在被隔离的少数派成员；多数派继续写入并执行Compaction；网络恢复后观察旧Watch是否收到追赶事件、何时返回canceled/compact_revision，以及客户端必须如何重建状态。
- **验证：** 让旧Watch start_revision严格低于多数派compact_revision；记录分区期间多数派写入revision和compact目标revision。网络恢复后先丢弃分区期间的旧HTTP Watch流，以健康多数派的线性一致Range取得权威快照；再在健康多数派端以旧start_revision重建Watch，要求服务端返回无事件的canceled/compact_revision终止帧、无可续用resume_revision；最后从snapshot revision+1建立新Watch，确认压缩覆盖的历史事件不重放、快照之后的新事件只投递一次。
- **时序边界：** 重连成员上的ReadIndex在选举/追赶期间可能暂时不可用；不能把成员网络重新连通等同于本地线性一致读已恢复。本轮不要求原HTTP Watch流自行返回取消帧：客户端关闭旧流后，从多数派取得权威快照，再在健康成员上用旧游标显式探测过期订阅，随后以snapshot+1恢复。收到取消帧后必须丢弃旧cursor，不能以cancel_reason是否有文本代替canceled/compact_revision判断。
- **安全及清理：** 访问网络仅附加到经Compose project/service标签核验的etcd1；peer隔离前核验Compose network标签；Compaction命令只在经标签核验的本次Compose etcd2容器内执行；恢复后先重连peer网络、等待三成员可读，再清理唯一测试key/marker和专用网络。不得修改宿主机iptables或其他容器/网络。
- **验收边界：** 使用etcd v3.7.0 / etcd3gw 2.7.0一次性Live集群；保留取消帧header/optional cancel_reason兼容约束；仅为supporting engineering evidence，不代表生产HA、业务Coordinator迁移或ASSET-000092正式矩阵验收；双向WatchProgress/WatchCancel不在本轮实现范围。

## 第六十四轮结果记录：少数派Watch、Quorum Compaction与快照恢复（2026-11-27）

- **任务状态：** 第六十四轮Live专项通过，原Watch分区连接、Quorum写入与Compaction、网络恢复、过期游标拒绝、快照及snapshot+1续接均完成；Live和Knowledge Quality两条CI整体success。
- **实现提交：** `cd8730a0ec557722eb55b5c594255dafb209d074`新增Compaction与少数派Watch场景；`8bf193dd2b95daa153a9244895fac92067be4eee`使多数派写入落到Watch范围之外的marker key，保持旧游标不被事件推进；`3eaff31fe24f9286bb57deda7116924ee60fb577`为一次性三节点Compose集群配置固定Raft peer IP；`83d3a9f0b8ffecd1f3e7281341542e392d3a48cc`、`4949c7cc22480afda07989bee0ecf94e3cc60fa8`、`abca3f827535d0e8c2b5cf8651bb21ff79f67362`和`3380e204849ddd8cdb760afd4866e67cd51c63b6`修正各类分区恢复时的静态IP重连；`bda3f122c407475b02d2e7980f7f98e6f1679004`补齐Watch恢复清理路径；最终`3007cf17576eb82d033c2c018e33ea9d3b549520`在Compaction后显式重连etcd1，并将快照、旧游标探测和恢复Watch放到健康多数派端点。全部提交至`main`，没有创建分支。
- **隔离拓扑：** 一次性etcd v3.7.0三节点Compose集群采用项目私有`172.29.64.0/24`子网；etcd1/2/3 Raft peer IP固定为`172.29.64.11/.12/.13`。为etcd1额外连接有项目/用途标签的临时bridge网络，保持其Watch HTTP流可达；随后只断开etcd1的Compose peer网络，etcd2/etcd3维持quorum。恢复时显式以`--ip 172.29.64.11`重新连接，检查地址与Raft配置一致。整个过程不修改宿主机iptables，不操作其他容器/网络。
- **分区与Compaction：** 旧Watch在etcd1上从`start_revision=39`创建。隔离期间多数派对Watch范围之外的独立compaction-marker key提交revision=40、41；被监视的leader key保持初始值，避免KV追赶事件推进旧Watch游标。通过经Compose project/service标签核验的etcd2容器执行`etcdctl compact 41`，命令返回`compacted revision 41`。
- **网络恢复与旧游标失效：** 将etcd1重连到peer网络并检查实际静态地址`172.29.64.11`。本轮不假设隔离期间已打开的原HTTP Watch流一定会自行产生Compaction取消帧；关闭旧流后，以健康多数派线性一致Range取得权威快照revision=41。再在健康多数派端用旧游标`start_revision=39`重建Watch，服务端返回`canceled=true`、`compact_revision=41`、events=0、`resume_revision=None`。Gateway的`cancel_reason`为空字符串，因此恢复逻辑必须依据canceled与compact_revision，不依赖该可选文本字段。
- **快照与R+1续接：** 快照revision=41后，新Watch从`start_revision=42`在健康多数派建立，created响应无事件且未取消。随后提交被监视leader key的新PUT，revision=42；恢复Watch只收到这一条revision=42事件，`prev_kv`与快照中的初始值一致，`resume_revision=43`。观测值`no_compacted_event_replayed_after_snapshot=true`、`post_snapshot_event_delivered_once=true`，证明快照覆盖的revision 40–41没有被重放，snapshot之后的revision 42只投递一次。
- **Live证据：** [Run 45949089875](https://github.com/rexyll/cnc-knowledge/actions/runs/45949089875)整体success。Disposable three-member etcd integration、mTLS、短TTL Token、auth/quorum隔离、mTLS RBAC成员故障/Token传播、诊断采集、容器和volumes清理、Artifact上传及post-job cleanup全部success。Watch少数派测试文件2项测试通过（7.292s）；本轮观测JSON记录compact revision=41、snapshot revision=41、resume start=42、post-snapshot event revision=42。诊断Artifact [15176311979](https://github.com/rexyll/cnc-knowledge/actions/runs/45949089875/artifacts/15176311979)，SHA-256 `617e83d2321f82be8396e80bf362638100672d4a32f80ceea4e96b1ddd94ad69`。
- **Quality证据：** [Run 45949089930](https://github.com/rexyll/cnc-knowledge/actions/runs/45949089930)两个Job均success：Knowledge structure and data quality、CH12 numerical resource tests。全库知识结构/数据质量与CH12数值资源门禁均通过。
- **失败修复及实验边界：** 中间版本曾暴露两个测试环境问题：Docker网络重连未恢复静态peer IP，以及第六十四轮首次实现漏掉正常路径的etcd1重连；二者已根据Live日志修正。最终通过结果证明的是已显式恢复peer网络、由quorum快照重建应用Watch的路径；不证明etcd1在Compaction后立即恢复ReadIndex，也不要求原HTTP流自行发出取消帧。该区分避免把成员重新选举的暂态与Watch旧游标的Compaction语义混为一谈。
- **协议与治理边界：** 本轮仅是一次性etcd v3.7.0 / etcd3gw 2.7.0 CI supporting engineering evidence，不构成生产HA、真实多主机网络演练或业务Coordinator迁移验收。Watch仍是单向HTTP server-streaming；本轮不实现或声称支持双向`WatchProgress`/`WatchCancel`。ASSET-000092仍30项、`PROPOSED_NOT_APPROVED / NOT_RUN`；schema-v2仍是唯一生产权威；SQLite Coordinator业务状态机尚未迁移；CH17-T004总体保持`IN_PROGRESS`。

### 第六十五轮任务计划：Watch长时间运行、周期性Compaction与客户端状态重建

- **目标：** 将Watch恢复验证从单次Compaction扩展为多轮长时间运行模型，验证完整前缀缓存如何在连续事件消费、并发写入、周期性Compaction与快照重建之间保持一致。
- **基线与事件消费：** 先用健康多数派的线性一致前缀Range建立客户端缓存，记录snapshot revision R，并从R+1建立Watch。并发写入者分别通过独立客户端提交不同key的PUT/DELETE；消费端必须按响应和事件revision顺序应用完整事件，拒绝重复事件，不将created、fragment或Progress空帧误作KV变更。
- **周期性压缩与重建：** 至少执行两轮Compaction。每轮关闭旧流后，在一次性Compose etcd2容器中对已观察到的revision执行Compaction；以旧cursor建立探测Watch并验证canceled/compact_revision；随后从健康多数派取得线性一致前缀快照，整体替换缓存，并仅从snapshot revision+1开启新Watch。旧cursor及取消帧不得作为恢复游标。
- **并发窗口：** 在一轮恢复中，让后台写入线程先提交一个可被快照覆盖的更新并暂停；主线程完成快照后，再放行后台线程提交快照之后的更新；新Watch建立前完成写入，以验证从R+1仍能完整回放快照之后的事件。随后并发写入者在活动Watch期间继续提交多个key更新/删除，并逐事件更新缓存。
- **一致性断言：** 记录每轮snapshot/compact/resume revision；事件唯一键使用(revision,key,event_type)；缓存每轮与线性一致Range结果按key/value完全一致；snapshot之后的每个事件只应用一次；恢复后不得重放快照已覆盖的历史事件。仅将客户端缓存投影作为测试模型，不宣称已有生产Watch缓存服务。
- **安全与清理：** 使用唯一前缀及临时key；所有并发写入使用独立Etcd客户端；Compaction仅在通过Compose project/service标签校验的本次etcd2容器执行；finally关闭所有Watch/Session并删除该前缀key；不操作宿主机iptables、外部容器或非本项目网络。
- **验收边界：** 将Live测试纳入现有run.sh，与Fake/单元测试及知识质量CI分开记录。Live仅证明一次性etcd v3.7.0 / etcd3gw 2.7.0 Compose环境中的协议与恢复行为，不代表生产HA、无限期运行稳定性、背压/内存上限或业务Coordinator迁移验收；Watch仍为单向HTTP server-streaming，不支持双向WatchProgress/WatchCancel。

## 第六十五轮结果记录：Watch长期运行、周期性Compaction与客户端状态重建（2026-11-27）

- **任务状态：** DONE（一次性CI supporting engineering evidence）。新增`test_long_running_watch_rebuilds_client_cache_across_periodic_compactions`，复用既有Watch minority partition集成测试模块及etcd Live Runner，无新增生产缓存API。
- **实现提交：** `8f261fa4fba33644a1de8a1a42129272a430ef31`新增长运行测试；`391323ec1a9892d027ad71caeea4aaddea3bc2af`补齐提前失败时的清理初始化；`0afd91fb1cbec35a2e592ac568201ce969239203`将Watch流绑定到Compose中配置了1秒Progress间隔的etcd1，并在创建Watch前确认其线性一致Range已应用快照revision；`5eb821aa9c15aa20cac9b59a778d0c1fa41f142e`使用Watch前缀外的独立marker触发空Progress响应，并在finally单独清理marker。所有实现及修正均在`main`提交，没有创建分支。
- **基线与Progress：** 以健康多数派的前缀线性一致Range建立初始快照revision=38，从revision=39创建Watch。长流连接etcd1（Compose中唯一配置`--watch-progress-notify-interval=1s`的成员）；等待通知间隔后由多数派提交不属于Watch范围的marker revision=39，Watch返回空Progress帧revision=39、events=0。Progress帧不改变客户端cache；marker不进入Watch前缀。
- **第一轮并发更新与Compaction：** 两个独立客户端并发提交4次PUT，事务revision为`[40,41,42,43]`（客户端观测顺序`[40,42,41,43]`）。Watch事件消费后，quorum前缀Range snapshot revision=43，与客户端cache逐key/value完全一致。关闭旧流后，对revision=43执行Compaction；原cursor=39重新Watch得到`canceled=true`、无事件、无可续用resume_revision。第一轮compact目标revision=43。
- **快照边界并发窗口：** 后台写入者先提交key0更新revision=44，随后暂停；quorum快照revision=44包含该更新。完成快照cache整体替换后放行后台写入者，随后在新Watch建立前提交revision=45、46。新Watch从snapshot+1=45创建，准确回放revision=45、46两个事件；revision=44已经由快照覆盖，没有重复应用。
- **第二轮活动Watch与Compaction：** 两个独立客户端在活动Watch期间并发提交4个PUT/DELETE，revision为`[47,48,49,50]`（客户端结果顺序`[48,49,47,50]`）；消费端唯一应用事件后，quorum Range snapshot revision=50与cache一致。关闭旧流并`compact 50`，以旧cursor=45重建Watch收到取消帧，无事件且`resume_revision=None`。第二轮compact目标revision=50。
- **最终恢复：** 以quorum revision=50快照整体替换cache，从snapshot+1=51建立第三条Watch；随后PUT revision=51只收到一次。最终线性一致Range revision=51与客户端cache完全一致。
- **Live观察：** [Live Run 45975852325](https://github.com/rexyll/cnc-knowledge/actions/runs/45975852325)整体success。第65轮Live方法在watch minority测试文件3项测试中通过，文件共运行9.443秒。观测`compaction_revisions=[43,50]`、`resume_cursors=[39,45,51]`、`snapshot_revisions=[38,43,44,46,50,50,51]`、`unique_watch_event_count=11`、`duplicate_watch_events=0`；事件revision为`[40,41,42,43,45,46,47,48,49,50,51]`。快照边界窗口revision 45、46均由新Watch补齐，未重复投递revision 44；最终`final_cache_matches_linearizable_range=true`。诊断Artifact [15187805125](https://github.com/rexyll/cnc-knowledge/actions/runs/45975852325/artifacts/15187805125)，SHA-256 `6bd9f0f1f2ed97ccefc9a819b6230d734ac7eef4be8bc1a64954d5c0057a27a2`。
- **Live全流程：** 同一Run的三节点etcd普通集成、Watch/Compaction/分区与Lease场景、mTLS、短TTL Token生命周期、Auth/Quorum隔离、mTLS RBAC成员故障和Token传播、诊断采集、临时Compose容器/volumes清理、Artifact上传及post-job cleanup全部success。
- **质量门禁：** [Quality Run 45975852368](https://github.com/rexyll/cnc-knowledge/actions/runs/45975852368)两个必需Job均success：全库542项unittest（34 skipped，即508项通过）；CH12数值资源测试143项通过；strict knowledge lint 0 errors、5项既有warnings；结构/data校验0 errors，Markdown文件178个、关系记录240条。
- **试验修正：** 前两次Live失败分别来自测试错误地在未配置Progress间隔的多数派端点等待空Progress，以及只等待空闲Watch而没有使用既有成功用例的范围外marker触发通知。最终测试按Compose真实配置将Watch连接到etcd1、先线性一致Range同步本地revision，再通过前缀外marker触发空Progress；两次中间失败均不作为通过证据。最终Live Run 45975852325通过。
- **证据边界：** 本轮的“长运行”指一次Live测试内跨越两轮Compaction、多个Watch重建和并发事件序列，不等于无限期耐久运行、背压/内存上限或生产运行SLO验证。客户端cache是测试中构造的投影模型，不代表仓库已交付生产Watch缓存服务。Watch仍为单向HTTP server-streaming，双向`WatchProgress`/`WatchCancel`未实现；Compaction/断流/旧cursor失效时仍必须通过健康多数派线性一致Range重建快照并从R+1恢复。
- **治理状态不变：** ASSET-000092正式30项仍`PROPOSED_NOT_APPROVED / NOT_RUN`；schema-v2仍为唯一生产权威；SQLite Coordinator业务状态机尚未迁移；CH17-T004整体保持`IN_PROGRESS`。

### 第六十六轮任务计划：慢消费者、Watch积压与Compaction竞争

- **目标：** 验证应用层暂停读取Watch流、后续缓慢恢复消费时的事件积压完整性；并将积压流与Compaction并置，明确服务端继续排空已有事件与取消过期Watch两种可能路径下的安全客户端行为。
- **受控慢消费：** 先用健康多数派线性一致Range建立前缀snapshot/cache，从R+1创建Watch；写入一批唯一key事件，但在写入阶段不调用`next(stream)`，形成有界应用读取停顿；随后逐响应/逐事件加入可控消费延迟，验证revision顺序、PUT/DELETE previous KV、事件唯一身份及无缺失/无重复，并与quorum Range快照逐key/value核对。
- **Compaction竞争：** 建立第二条Watch并读取created握手帧后暂停消费；多数派在Watch前缀内提交第二批有限事件，随后对最新已提交revision执行Compaction。恢复读取时不预设活动HTTP流一定立即取消：若流完整排空积压，则验证所有事件只应用一次；若收到canceled/compact_revision，则立即关闭旧流、丢弃旧cursor及部分投影。任何超时、非单调revision、未知事件或不能由完整事件/Progress解释的提前结束均应失败。
- **权威恢复：** 不论活动流已排空还是取消，都从健康多数派取得线性一致前缀快照，整体替换缓存，并显式用旧start_revision探测服务端取消过期cursor；从snapshot+1开启新Watch，提交后续事件并核实只投递一次，最终缓存与线性一致Range完全一致。
- **范围与负载限制：** 使用固定数量的唯一KV、小型定长value和有限写入线程；记录停读时长、写入事件数、消费响应数/最大单响应事件数、压缩revision、活动流完成模式和恢复cursor。不把该测试解释为无界压力、网络带宽上限、RSS/堆内存上限、真实自动背压或无限期运行测试。
- **协议与安全：** 复用etcd1配置的1秒Progress通知端点；由etcd2/etcd3多数派负责写、快照、Compaction和旧cursor探测；Compaction仅在Compose project/service标签核验后的本次etcd2容器执行。唯一测试前缀，finally关闭所有流/客户端并删除该前缀全部KV；不改宿主机iptables、不触碰其他容器/网络。
- **验收：** Fake/单元契约与三节点Live分别记录；Live测试接入现有`run.sh`。只将其作为etcd v3.7.0 / etcd3gw 2.7.0一次性Compose supporting evidence；不宣称已交付生产消费者队列、最大缓存容量、背压策略或业务Coordinator迁移。Watch仍为单向HTTP server-streaming，不实现双向WatchProgress/WatchCancel。

## 第六十六轮结果记录：慢消费者、Watch积压与Compaction竞争（2026-11-27）

- **任务状态：** DONE（一次性CI supporting engineering evidence）。新增`test_slow_watch_consumer_drains_backlog_or_rebuilds_after_compaction`，接入现有三节点Live测试文件与`run.sh`，没有增加生产消费者队列或缓存API。
- **实现提交：** `4413098c1da320108ca6b744d04a728e517c69b8`新增Live测试；`1f0adfdb1911df4b98323b067c951c4d71bc17b8`收紧writer、取消帧和零事件竞态断言。全部提交到`main`，没有创建分支。
- **测试基线：** 健康多数派线性一致Range初始snapshot revision=59；etcd1（唯一设置`--watch-progress-notify-interval=1s`的成员）上的Watch从revision=60建立。多数派后台writer提交64个唯一PUT，应用层暂停调用`next(stream)` 0.8秒后再按每响应8ms延迟恢复消费；64个事件全部按序收到，Watch响应64个、最大单响应事件数1，revision集合与写入事务一致。随后quorum snapshot revision=123与客户端投影cache完全一致。
- **Compaction竞争：** 第二条Watch从cursor=124建立后，应用暂停读取，多数派连续提交96个唯一PUT，最高revision=219；经Compose project/service标签核验的etcd2容器执行`etcdctl compact 219`。恢复读取旧活动HTTP Watch后，实际观测其完整排空96条积压事件（96个响应、每响应1个事件），没有在该活动流内收到取消帧。该行为是本次etcd v3.7.0/etcd3gw 2.7.0运行的实际结果，不推广为所有网络/负载时序下活动Watch都能排空积压。
- **旧cursor拒绝与重建：** 活动流完整排空后主动关闭；在健康多数派重新使用旧cursor=124建立Watch，服务端取消该过期cursor（测试核验`canceled=true`、`compact_revision>=219`、0 events且`resume_revision=None`）。随后quorum线性一致snapshot revision=219整体替换客户端cache，从snapshot+1=220建立新Watch；revision=220的新PUT只投递一次。最终线性一致Range revision=220与cache完全一致。
- **完整性与积压观察：** `slow_burst_event_count=64`、`compaction_burst_event_count=96`、`compaction_revision=219`、`compaction_race_mode=drained`、`compaction_race_events_before_cancel_or_drain=96`、`recovery_cursor=220`、`final_write_revision=220`、`unique_applied_event_count=161`、`duplicate_applied_events=0`、`max_events_per_response=1`、`final_cache_matches_linearizable_range=true`。本次有限负载内没有观察到Progress帧（`progress_revisions_seen=[]`）。
- **Live证据：** [Live Run 45980665924](https://github.com/rexyll/cnc-knowledge/actions/runs/45980665924)整体success。Watch minority专项测试文件4项测试通过（13.524秒），包括少数派Progress滞后、第64轮Compaction恢复、第65轮多轮Compaction客户端缓存重建和第66轮慢消费者积压竞争。普通三节点集成、mTLS、短TTL Token、Auth/Quorum隔离、mTLS RBAC成员故障/Token传播、诊断采集、Compose容器与volumes清理、Artifact上传及post-job cleanup全部success。诊断Artifact [15189731260](https://github.com/rexyll/cnc-knowledge/actions/runs/45980665924/artifacts/15189731260)，SHA-256 `5b7b2a925a27fad24bdf15cf401aecc22691a1c3f75cb84c918f6c7fb29061d5`。
- **质量门禁：** [Quality Run 45980665958](https://github.com/rexyll/cnc-knowledge/actions/runs/45980665958)两个必需Job均success：全库543项unittest（35 skipped，508项通过）；CH12数值资源测试143项通过；strict knowledge lint 0 errors / 5 warnings；知识结构/data检查0 errors（260实体、240关系、412来源记录、178 Markdown文件）。
- **协议结论：** 本轮没有观察到应用层无界队列；测试验证的是应用暂停拉取后有限数量事件仍可通过已建立的流排空。Compaction在本次活动流仍排空事件时没有中断它，但旧cursor在重新建立Watch时已失效并被取消。因此恢复逻辑仍不能复用旧cursor：无论活动流排空与否，若需要重建状态，必须以健康多数派线性一致Range快照作为权威并从R+1恢复。
- **失败/范围边界：** 本轮未模拟无限写入、超大KV、TCP窗口耗尽、慢网络、RSS/堆内存上限、自动背压策略或无限期耐久性；有限64/96事件的暂停读取不能作为这些指标的证明。实现仍为同步pull迭代器，不新增后台消费线程、可配置队列容量、磁盘spill或自动切换策略。Watch仍为单向HTTP server-streaming，不支持双向`WatchProgress`/`WatchCancel`。
- **治理状态：** ASSET-000092正式30项继续`PROPOSED_NOT_APPROVED / NOT_RUN`；schema-v2仍唯一生产权威；SQLite Coordinator业务状态机尚未迁移；CH17-T004总体保持`IN_PROGRESS`。

### 第六十七轮任务计划：Watch连接中断后的部分投影恢复与EOF语义

- **目标：** 明确区分etcd Watch服务端取消与HTTP流意外结束；验证已有部分事件已应用、随后Watch连接丢失且多数派继续提交变化时，客户端必须废弃不完整投影，通过健康多数派线性一致Range整体重建，再从snapshot revision+1续接。
- **驱动EOF契约：** 收到canceled=true的WatchResponse后，后续迭代结束属于正常终止；若HTTP响应流在未收到任何取消控制帧时EOF，即使底层HTTP以干净关闭结束，也必须转换为连接中断错误。不得让上层把无终止帧EOF当作正常Watch完成。
- **部分消费与故障窗口：** 建立prefix snapshot和R+1 Watch；先消费并应用至少一条PUT事件。随后停止通过Compose project/service标签核验的etcd1容器；在etcd2/3多数派继续提交覆盖更新、DELETE和新PUT。已建立的原Watch必须显式失败，不跨endpoint静默切换，不从旧cursor自动重放。
- **权威恢复与续接：** 恢复同一etcd1容器并等待三成员quorum；从健康多数派获取prefix线性一致snapshot，整体替换之前部分应用的缓存投影。验证snapshot包含全部断流期间提交的最终状态；从R+1创建新Watch，提交后续新事件并验证只投递一次，最终投影与线性一致Range逐key/value相同。
- **契约和清理：** Fake响应测试覆盖“created后无取消帧EOF”必须抛出AuthorityStoreUnavailableError；显式canceled帧后的StopIteration仍为正常结束。所有Watch/客户端在finally中关闭，停止的Compose成员必须恢复；临时prefix全部清理，不修改宿主机iptables、非本项目容器或外部网络。
- **边界：** 本轮验证的是一次性etcd v3.7.0 / etcd3gw 2.7.0 Compose环境中的受控成员停止和恢复；不是生产网络故障、真实代理空闲超时、长尾时延分布、无限期连接耐久性或服务端背压/容量测试。Watch保持单向HTTP server-streaming，不新增自动重连或双向WatchProgress/WatchCancel。
- **验收：** 驱动Fake契约、原Lease Watch断流用例、新增部分投影恢复Live用例、全库Quality、CH12、strict lint和结构/data校验均通过；观察记录包含已应用事件revision、断流期间写入revision、快照revision、恢复cursor和最终Range一致性。

## 第六十七轮结果记录：Watch连接中断后的部分投影恢复与EOF语义（2026-11-27）

- **任务状态：** DONE（一次性CI supporting engineering evidence）。驱动EOF契约、Fake测试、Lease断流场景收紧及部分投影恢复Live测试完成。
- **实现提交：** `bdcf7b385ef42a02e56ea74db83e14b38225d9c7`（无取消终止帧的EOF分类）；`13f393f53bdab3f752b32b16765c0a68014ae805`（Fake EOF契约）；`00e99b649e04735099ea63535a5018d038b138df`（部分投影恢复Live场景及既有断流测试收紧）；`91e80622ead2f964065c6b759161fa738019ae2d`（第六十七轮计划）。全部位于`main`，没有创建分支。
- **Live结果：** [Run 45982644017](https://github.com/rexyll/cnc-knowledge/actions/runs/45982644017)整体success。新增测试基线24、先应用事件25；etcd1停止期间多数派写入revision 26/27/28；恢复snapshot=28、Watch从29续接并收到revision 29新事件；最终Range=29与projection一致。原Watch只有etcd1 endpoint尝试，未自动failover。Lease Watch recovery文件3项通过（3.930s），Watch minority文件4项通过（13.314s）。
- **Quality结果：** [Run 45982644355](https://github.com/rexyll/cnc-knowledge/actions/runs/45982644355)两个Job success：545 unittest（36 skipped）、CH12 143项、strict lint 0 errors/5 warnings、结构/data 0 errors（260实体、240关系、412来源、178 Markdown）。SPAT 30包仅离线模拟、failed=0，`business_test_status=NOT_RUN`。
- **诊断Artifact：** [15190500314](https://github.com/rexyll/cnc-knowledge/actions/runs/45982644017/artifacts/15190500314)，SHA-256 `364c70b27a0ac0cca5da2d2c1930513885cefe2706a09ddcdfc2e41adce2e04e`。
- **能力边界：** 没有验证生产代理空闲超时、真实长尾延迟分布、无限期连接耐久性、自动背压或内存/队列容量；Watch不自动重连或跨endpoint切换，仍为单向HTTP server-streaming。ASSET-000092正式30项仍`PROPOSED_NOT_APPROVED / NOT_RUN`，schema-v2仍唯一生产权威，SQLite Coordinator业务状态机未迁移，CH17-T004总体`IN_PROGRESS`。

### 第六十八轮任务计划：Watch空闲Progress与连接路径半开检测

- **目标：** 验证Watch所监视前缀长时间没有KV事件时，etcd Progress通知是否能维持流活动；为HTTP Watch增加可选的read-inactivity timeout，验证客户端访问路径消失而etcd成员仍存活时，流不会永久阻塞。
- **驱动配置：** 新增`watch_read_timeout: float | None`构造参数，默认`None`保持兼容；指定时必须为正数，作为HTTP流式POST的read timeout，与建连timeout分开。超时/断连由Store层转换为`AuthorityStoreUnavailableError`，不得自动重连、复用旧cursor或跨endpoint切换。普通KV Range/Txn/Lease timeout语义保持不变。
- **空闲窗口：** 使用Compose中配置`--watch-progress-notify-interval=1s`的etcd1建立`progress_notify=true` Watch。先在整个KV无新revision期间保持流静默，验证可选read-inactivity timeout会在健康etcd节点仍running、quorum仍健康且目标prefix不变时触发；这证明该超时衡量的是“无响应间隔”，不是成员故障。随后通过目标prefix之外的marker写入推进全局revision，验证Watch收到空Progress响应且不产生目标prefix事件。Progress只作为响应/进度信号，不得当作KV快照或quorum最新revision。
- **客户端路径失联：** 给etcd1额外连接带项目/用途标签的专用Docker bridge作为唯一测试Watch访问路径，使用容器该网络IP建流。Watch建流并收到Progress后，从运行中的etcd1容器断开该专用网络，但保留其Compose Raft网络；验证容器仍running、三成员quorum仍健康，而既有HTTP流最终在配置的read timeout内或更早的明确传输错误下向应用报告`AuthorityStoreUnavailableError`。
- **恢复与安全：** finally关闭流和HTTP Session、将专用网络从容器清理并删除经标签核验的临时网络；prefix KV只由多数派测试客户端清理。不修改宿主机iptables、不停止etcd成员、不触碰其他容器/网络。测试仅对本次Compose项目资源操作。
- **边界：** Docker bridge断开模拟的是客户端访问路径中断/可能半开，不等于真实WAN路由器静默丢包、NAT超时或生产代理行为；如果内核立即返回RST，则只证明快速传输错误检测，不声称触发read timeout。测试记录实际检测时长与错误类别。可选timeout只有在Watch Progress频率足够、且timeout大于心跳间隔与调度抖动时才适用；未配置时仍可能无限等待。
- **验收：** Fake验证timeout参数传播、正值校验和读超时错误分类；Live验证空闲Progress与专用客户端路径断开；全库Quality、CH12、strict lint和结构/data检查通过。Watch仍为单向HTTP server-streaming，不实现双向WatchProgress/WatchCancel。

## 第六十八轮结果记录：Watch空闲Progress与连接路径存活检测（2026-11-27）

- **任务状态：** DONE（一次性CI supporting engineering evidence）。完成可选Watch read inactivity timeout、Fake契约与三节点Live空闲/Progress/访问路径失联验证。
- **实现提交：** `77931fa8545c556ab26464941c4d162e24c9d97b`新增`watch_read_timeout`，默认None；`c1580eea7ab8c6da64eb40c13febfee059f71b24`补充驱动契约测试；`08e9fb8ceba2054ebf559dd37d42b72401b59bfb`首版Live测试；`3cefff70dd27189d46754c1969f1933e848c2e30`修正完全静默无Progress和外部marker预期；`d4039e47a86c68066336e9f96e87e85c2614ea94`完成最后断言修正。所有提交均在`main`，未创建分支。
- **完全静默观察：** snapshot=38，Watch cursor=39，read timeout=4秒。全局无写入时没有Progress帧，流在4.0045秒后产生ConnectionError/Unavailable；etcd1仍running、Raft网络仍连接、Quorum健康、prefix不变。
- **Progress观察：** prefix外marker revisions=[39,40]，目标prefix事件数0；空Progress header=[39,39]，间隔约[2.1347s,1.1550s]。最新marker=40但Progress header仍为39，需保持Progress不等价于quorum最新revision的解释。
- **路径失联观察：** 仅断开etcd1专用客户端bridge，保留etcd1进程和Raft网络；既有Watch约4.0045秒后ConnectionError/Unavailable，随后Quorum恢复健康。
- **Live验收：** [Run 45987534125](https://github.com/rexyll/cnc-knowledge/actions/runs/45987534125)整体success；Watch minority文件5项测试通过（24.605s），其余mTLS、Token、auth/quorum、RBAC及清理/Artifact步骤全success。Artifact [15192246652](https://github.com/rexyll/cnc-knowledge/actions/runs/45987534125/artifacts/15192246652)，SHA-256 `e9f2dbb141dc55a60f3988876df8eaa86eb02b4b26dda3f43c76f0a4a0b30663`。
- **Quality验收：** [Run 45987533954](https://github.com/rexyll/cnc-knowledge/actions/runs/45987533954)两个Job success：548 unittest（37 skipped）、CH12 143项、strict lint 0 errors / 5 warnings、结构/data 0 errors（260实体、240关系、412来源、178 Markdown）。
- **解释边界：** `watch_read_timeout`只限制流无字节间隔，不是成员健康检测。全局完全静默时即使节点健康也会超时；默认None保持兼容。没有实现后台心跳、TCP keepalive、独立探针、自动重连或双向Watch。ASSET-000092正式30项仍`PROPOSED_NOT_APPROVED / NOT_RUN`；schema-v2仍唯一生产权威，SQLite Coordinator业务状态机未迁移，CH17-T004总体`IN_PROGRESS`。

### 第六十九轮任务计划：Watch健康分层与连接存活检测策略决策

- **目标：** 基于第六十八轮实测，形成生产Watch健康判定策略，明确Watch stream transport、etcd节点本地进度、Quorum线性一致读、应用业务心跳四个不同维度，避免把静默、Progress滞后或单端口可达误判为集群故障。
- **机制比较：** 分析etcd `progress_notify`/`WatchProgressRequest`、TCP SO_KEEPALIVE、HTTP/2 gRPC PING、独立linearizable Range/endpoint health和Lease-backed应用心跳的覆盖层、盲区、写入成本、协议依赖与本仓库当前客户端适用性。分清HTTP连接复用与内核TCP keepalive。
- **代码事实：** 当前驱动经`requests.Session.post('/v3/watch', stream=True)`在HTTP gRPC-gateway路径建立server-streaming请求；流建立后固定一个endpoint；当前没有对既有Watch流发送后续WatchProgressRequest/WatchCancelRequest的双向写入能力；`status()`走`/maintenance/status`，而`linearizable_range()`发送`serializable=false`的Range并具备只读endpoint failover。`watch_read_timeout`默认None，启用后限制response无字节间隔。
- **决策输出：** 提供检测能力矩阵、Watch/Quorum组合状态表、建议的状态机与分层观测指标；给出保守默认值和阈值确定方法，不臆造生产秒数。明确read timeout不是健康检测，Progress不是Quorum最新revision，TCP/gRPC Keepalive不是业务读写健康证明，Lease-backed心跳会增加revision/事件/compaction负担。
- **推荐策略：** 将Watch事件/Progress/EOF作为流维度；以独立、小型、限时linearizable Range作为Quorum读能力探针；必要时由共享监控器复用探测而不是每条Watch各自高频Range。transport timeout只在确认存在有界、可靠流量或业务接受空闲Watch重建时启用；无心跳的长时间静默Watch默认不配置read timeout。断流/失效后仍按quorum snapshot R整体替换并从R+1重建。
- **范围限制：** 本轮只产出架构/运行策略决策，不实现TCP socket配置、gRPC PING、应用heartbeat写入、后台探针、自动重连或健康状态机；因为当前运行时消费循环/调度器、部署网络路径和生产SLO尚未定义。任何后续实现先单独验证连接类型、服务器keepalive策略、额外revision负载和超时预算。
- **证据来源：** 参考etcd v3.7 API/Progress说明、etcd节点健康命令、gRPC Keepalive指导和Python Requests流式read timeout语义；在决策记录中保留可访问的上游文档链接与本仓库第63/68轮实测证据。
- **验收：** 新增独立决策记录，章节README和TaskHistory可导航；根/章节TaskPlan同步；全库Quality、CH12、strict lint和结构/data检查通过。该轮为设计决策，不以新增Live测试或生产行为改动作为验收。

## 第六十九轮结果记录：Watch连接健康分层与生产存活检测策略决策（2026-11-27）

- **任务状态：** DONE（设计决策记录）。新增独立文档`docs/17-operation-maintenance-and-repair/watch-connection-health-and-liveness-decision-record.md`，并同步CH17技术正文第30节、章节README、根TaskPlan和当日TaskHistory。
- **决策提交：** `9ddcd9af2b42fb2ec9be0ad3b4ed2ead27dca017`创建独立决策记录；`93fa9a54d8c1032badd157b08d96621272033dbf`、`20d185945e599119e9f46505fc9500f4cdca4dbc`写入本轮计划；`f8be577dc12194a7b4022a438e0c3f3d2b30f214`、`077c07a82cafcf1a802735036257dca80da895dc`、`e82fd1a09e369ae871348e2fce8001996451a933`同步正文/README/历史。全部在`main`，未创建分支。
- **决策结论：** 采用Watch流状态 + 进程级共享Quorum线性一致Range + 可选端到端应用心跳的分层模型。Progress仅表示流所在成员本地revision；TCP Keepalive仅是传输路径检测；gRPC HTTP/2 PING不适用于当前Requests/gRPC-gateway客户端；独立Range验证Quorum读能力但不证明原Watch流活着；Lease心跳只在业务SLO明确要求端到端交付证明时考虑。
- **默认策略：** `watch_read_timeout`继续为None；没有证明最大Progress/控制流响应间隔前，不给长时间静默Watch配置有限read timeout。Quorum探测应共享调度而非每条Watch独立高频Range；Watch恢复仍从线性一致snapshot R整体替换并从R+1恢复。
- **实现范围：** 本轮只交付架构决策，没有增加TCP socket选项、gRPC channel/PING、Lease心跳写入、后台健康探针、Supervisor或自动重连/failover。当前Requests Watch消费循环为同步pull，未来探测调度须与可能阻塞的`next(stream)`解耦。
- **上游依据：** 决策记录引用etcd v3.7 API/Progress/endpoint health、gRPC Keepalive及Requests timeout官方文档；第六十八轮Compose实测只作为局部Supporting evidence，不推导生产网络SLO。


### 第七十轮任务计划：Watch Supervisor 与 Quorum Probe 生产接入边界审查

- **目标：** 在实施后台Watch Supervisor/Quorum探测前，核对业务服务、KV存储端口、可选Watch端口及HTTP Gateway驱动之间的真实调用关系，确定当前阻塞项和可进入实现阶段的门禁。
- **范围：** 只审查仓库代码、接口、测试及现有技术决策；不新增运行时代码、线程、探测请求、指标或自动恢复逻辑。
- **重点核查：** `DurableCoordinatorAuthorityBackend`是否已有etcd业务服务实现；`EtcdV3CoordinatorAuthorityStore`与`CoordinatorAuthorityWatchStore`的契约边界；同步Watch迭代器的阻塞/关闭语义；线性一致Range探测的权限、deadline、频率和共享调度前置条件。
- **交付物：** 独立接入就绪审查文档；技术正文第31节、章节README、章节TaskPlan、根TaskPlan和每日TaskHistory同步。
- **决策约束：** 在业务服务迁移、owner生命周期、消费并发模型、探测身份/权限和SLO未明确前，不实现后台Supervisor/探测器；`watch_read_timeout`继续默认`None`，不新增自动重连/failover。
- **验收标准：** 每个接口层均有仓库代码路径作证；明确区分已实现/仅测试/未实现；列出BLOCKED前置条件和有序实施路线；不把Fake或一次性Compose Live证据夸大为生产验收。

## 第七十轮结果记录：Watch Supervisor 与 Quorum Probe 生产接入边界审查（2026-11-27）

- **任务状态：** DONE（代码路径审查与接入门禁设计；没有生产行为变更）。
- **更正后的核心发现：** 第四十一轮已经交付`StoreBackedCoordinatorAuthority`与`StoreBackedProviderAdmissionCoordinator`，其统一schema-v2 aggregate通过同一`CoordinatorAuthorityStore`事务保护Coordinator和Admission状态；第七十轮初版审查漏看该实现，已在第七十一轮更正。
- **仍存缺口：** 旧SQLite数据迁移/冻结/回滚/cutover未完成；store-backed业务实现没有Watch生命周期owner，Watch仍是可能阻塞的同步pull迭代器；Supervisor、共享Quorum调度、deadline/频率预算和指标出口未实现。
- **决策：** 不加后台线程/探测器、不添加TCP keepalive/gRPC PING/Lease心跳、不启用自动恢复、不改变`watch_read_timeout=None`。先完成真实etcd业务契约验证并规划旧数据cutover，再定义Watch owner和共享探测运行时。
- **后续门禁：** 业务服务迁移与生命周期定义是下一阶段前置工作；正式场景矩阵ASSET-000092仍`PROPOSED_NOT_APPROVED / NOT_RUN`，schema-v2仍为唯一生产权威。
- **核心交付提交：** `1de73f780904d090f16f2d298a877fc18b4e8828`（审查文档及根/章节计划、README、技术正文同步）。


### 第七十一轮任务计划：Unified Coordinator 真实 etcd 适配器与业务契约验证

- **目标：** 基于仓库已有的`StoreBackedCoordinatorAuthority`与`StoreBackedProviderAdmissionCoordinator`统一schema-v2实现，补齐业务服务Protocol符合性断言，并通过一次性三节点etcd v3.7.0集群验证真实HTTP Gateway/Txn/Lease路径。
- **先决事实：** 第四十一轮已交付store-backed Coordinator业务参考实现；当前测试在SQLite与`InMemoryEtcdV3Client`上执行，不代表真实etcd在线验证。第七十轮审查中的“缺少etcd-backed业务状态机”表述须更正为“已有参考实现，旧SQLite数据cutover与真实集群验证尚未完成”。
- **实现任务：** (1) 在现有契约测试中显式断言`StoreBackedCoordinatorAuthority`符合`DurableCoordinatorAuthorityBackend` runtime Protocol；(2) 新增opt-in三节点Live测试，覆盖ACTIVATE→PUBLISH→REVOKE完整状态链、Admission Lease与Coordinator同Txn状态、多个独立HTTP客户端的并发operation sequence唯一分配/幂等、Leader TTL到期后的epoch takeover与旧Leader fencing；(3) 使用每测试独立namespace，所有测试只接触本次Compose专用etcd集群；(4) 接入`scripts/etcd-integration/run.sh`与其README。
- **范围限制：** 不切换生产authority，不双写旧SQLite和Unified schema-v2，不执行旧表迁移，不接真实Provider/云对象存储；合成Provider仅作为业务状态机的测试边界。Unified schema-v2单aggregate全局串行写入热点和operation增长问题继续保留。
- **文档同步：** 更正第七十轮审查报告、追加统一Coordinator技术正文与章节README、更新根/章节TaskPlan和每日TaskHistory；如新增完整资源文件，仍按Guide归档到`resouces/17-operation-maintenance-and-repair/`。
- **验收标准：** 协议测试、普通全库Quality、CH12与strict lint通过；三节点etcd Live suite通过；明确标记正式矩阵仍未批准/未执行、生产cutover仍未完成，不将CI Live supporting evidence描述为生产HA验收。

### 第七十一轮完成状态：Unified Coordinator 真实 etcd 业务契约验证（2026-11-27）

- **实现：** 增加store-backed Coordinator的`DurableCoordinatorAuthorityBackend` runtime Protocol一致性断言，并新增三节点etcd v3.7.0 Live测试文件。测试按UUID隔离namespace，建立两个独立HTTP Gateway客户端。
- **Live覆盖：** ACTIVATE→PUBLISH→REVOKE全链路、Admission Lease释放后阻断operation allocation、双客户端8路并发分配唯一operation sequence与幂等重放、Leader TTL原生到期后的epoch接管和旧Leader fencing；新测试3/3 PASS（2.746秒）。
- **修正：** Coordinator Leader claim/renew现在以Store返回的实际Granted TTL计算`expires_at`；新增最小Granted TTL回归测试。`run.sh`安装固定版本CH17 security dependency，保证Ed25519 synthetic fencing fixture可导入。
- **CI：** [Live Run 45993192615](https://github.com/rexyll/cnc-knowledge/actions/runs/45993192615)与[Quality Run 45993192694](https://github.com/rexyll/cnc-knowledge/actions/runs/45993192694)均success。Live总计40项测试、14次调用；Quality为554 unittest（40 skipped/514通过）、CH12 143项、strict lint 0 errors/5 warnings、结构/data 0 errors（180 Markdown、240关系）。
- **不变边界：** 仅为一次性etcd v3.7.0三成员Compose supporting evidence；synthetic Provider仍在进程内。没有执行旧SQLite迁移/rollback/cutover或生产Authority切换；ASSET-000092仍`PROPOSED_NOT_APPROVED / NOT_RUN`，schema-v2仍唯一生产权威。Watch Supervisor/Quorum Probe运行时仍未实现。
- **主要提交：** `433068fd52eb4bbfbe3af0bf69697a6cbaedcb83`、`f34804c449f8f07999b4f545c0bb9c5c7d0826b7`；文档及历史同步提交见根计划第七十一轮记录。

### 第七十二轮任务计划：旧 SQLite → Unified schema-v2 迁移设计

- **目标：** 形成旧SQLite Admission/Coordinator状态迁移前置设计，保护租约、幂等历史、fencing floor与Provider状态。
- **来源对象：** Admission的coordinator_meta、admission_requests、admission_waiters；Coordinator的coordinator_authority_meta、coordinator_authority_leader、coordinator_authority_scopes、coordinator_authority_operations。
- **必须保留：** 全局及scope fencing/sequence floor、Leader epoch、request/operation幂等与终态、waiter顺序、Provider generation/manifest、policy和计数器。
- **安全约束：** 先只读盘点与隔离演练；迁移时停止旧写入并冻结快照；活动TTL按冻结时剩余时间创建，不得重置；禁止双写。Unified开始业务写入后禁止直接回指旧快照。
- **交付与验收：** 独立迁移设计文档；明确单权威cutover和写入后的反向迁移规则。
- **状态：** MIG-01/02 DONE（代码审计/设计）；MIG-03～06 TODO；MIG-07 BLOCKED。生产数据未访问，未执行生产变更。

### 第七十二轮完成状态（2026-11-27）

- **状态：** DONE（代码结构审计与迁移设计，不含现场数据盘点或执行）。
- **交付：** [SQLite→Unified schema-v2迁移设计](../../17-operation-maintenance-and-repair/sqlite-to-unified-coordinator-migration-design.md)。
- **主要结论：** Admission与Coordinator两组SQLite状态必须作为一个逻辑整体导入同一Unified aggregate；活动Lease按冻结时剩余TTL导入；必须保护终态幂等记录、waiter顺序、fencing/sequence/Leader epoch floors、Provider generation及manifest。
- **边界：** 未访问生产SQLite、未实现导入器、未冻结或切换生产authority；ASSET-000092仍PROPOSED_NOT_APPROVED / NOT_RUN。


### 第七十三轮：MIG-03 只读 SQLite Inventory / Export

- **目标：** 以只读连接盘点Admission/Coordinator来源数据库，并生成可复核的逻辑记录摘要。
- **工具：** `scripts/spare_parts_sqlite_migration_inventory.py`；默认manifest，显式`--records-output`时输出0600权限的完整逻辑行JSON。
- **安全：** SQLite URI `mode=ro` + `PRAGMA query_only=ON`；不实例化业务Coordinator、不触发expiry cleanup、不修改WAL、不访问Provider/etcd。
- **覆盖：** 来源表/列和版本、integrity/foreign-key检查、行数/状态/摘要、Admission fencing floor、Coordinator scope token/sequence floor、孤儿operation、pending operation及DB/WAL前后指纹。
- **验收：** unittest及main Quality CI成功后标记DONE；若扫描期间源DB/WAL变化，inventory发出warning并要求写冻结后重跑。
- **状态：** DONE；实现与专用测试已通过main Quality CI（Run 46000363197）。不代表生产数据已盘点或已迁移。



### 第七十四轮：MIG-04 Unified schema-v2 Candidate Importer（首阶段）

- **目标：** 从MIG-03的inventory/records构建可校验、可审计的候选Unified schema-v2状态包。
- **输入验证：** 重算所有表的row_count与records SHA-256，重新计算snapshot digest；策略JSON必须显式提供且policy_hash完全匹配；拒绝源扫描期间DB/WAL变化或完整性非PASS。
- **映射：** 保留终态request索引、scope/operation历史、全局和scope fencing/sequence floors、Provider generation/manifest及可映射计数器；旧Leader不恢复，只输出epoch floor。
- **排空门禁：** ACTIVE request、waiter、pending operation或expired-but-ACTIVE行均拒绝；非IDLE/REVOKED scope标记RECOVERY_REQUIRED；外部Provider fencing floor未知时不得激活。
- **实现边界：** 本阶段只生成candidate bundle，不写etcd。当前Store namespace前缀固定，目标隔离namespace、Lease分配、Txn/checkpoint和unknown-outcome恢复仍需实现；不能把candidate bundle直接用于生产。
- **交付：** candidate importer脚本及专用unittest，迁移设计第11节、章节README、根TaskPlan和TaskHistory。
- **状态：** IN_PROGRESS（首阶段候选包生成器完成；目标写入器及完整迁移验证未完成）。

### 第七十五轮：MIG-04 隔离命名空间注入

- **目标：** 允许迁移演练将Unified schema-v2完整键空间写入显式隔离namespace。
- **实现边界：** Scheduler支持可选namespace_prefix；默认仍为`/cnc/admission/unified/v2/`。自定义值只接受`/cnc/migration/isolated/{id}/`单段标识；Coordinator Leader TTL key随Scheduler namespace派生。
- **测试：** 不同隔离namespace键空间不相交；默认前缀兼容；拒绝生产前缀、空/多段标识、路径穿越和非ASCII标识；Leader key不得泄漏至生产前缀。
- **状态：** 代码与测试已提交，等待Quality CI。此项不实现候选包导入、Lease创建、事务分批/checkpoint或未知结果恢复；不允许生产写入。

### 第七十六轮：MIG-04 隔离namespace空空间预检

- 新增只读helper校验隔离namespace，并对完整prefix执行线性一致Range。
- 任何已存在键都会阻断预检；后端异常、不可用或响应异常均不得降级为“空”。
- 返回revision用于审计记录；它不是写入锁，不构成并发排他保证。
- 修正InMemoryEtcdV3Client以支持etcd Range `range_end`语义，测试prefix命中与相邻prefix边界。
- 只有临时隔离集群/服务端RBAC才能封闭预检后的竞态窗口；生产集群不得作为演练目标。

### 第七十七轮：MIG-04 候选导入单 Txn 映射与容量规划

- 新增只读导入规划器，验证候选bundle digest、schema-v2 aggregate、终态request record/key派生、scope fencing/sequence floors、计数和恢复门禁。
- 明确隔离namespace键映射：`scheduler/state`与全部终态`requests/{SHA256(request_id)}`为Put目标；`coordinator/leader`只比较不存在，不恢复旧Leader。
- 生成单Txn比较/Put计数、Base64 HTTP Gateway JSON请求字节估算和operator-supplied budget判断；超限fail closed，不自动拆批。
- 测试候选摘要篡改、request key错配、活动/非终态记录、scope残留lease identity、操作预算和字节预算超限。
- 不连接etcd、不写KV、不Grant Lease、不创建RBAC；写入仍须专用临时集群/服务端RBAC、预检竞态屏障、应用访问隔离、写后读回和Provider外部fencing核验。

### 第七十七轮完成记录：候选导入单 Txn 规划

- **状态：** DONE（只读规划器与自动化测试）。
- 新增planner校验candidate digest、Unified aggregate、terminal request indexes/key derivation、scope high-water与recovery contract；输出单Txn compare/put计数、compact Gateway JSON字节估算及operator budget结果。
- 单Txn内比较state、所有request keys和Leader key均不存在，再同时写入aggregate和所有终态索引；旧Leader不恢复，不创建Admission Lease。
- **CI：** [46027837959](https://github.com/rexyll/cnc-knowledge/actions/runs/46027837959) success：582 unittest（40 skipped），CH12 143项，lint 0 errors/5 warnings，结构0 errors。
- **边界：** 未连接或写入etcd；没有实现超限批次/checkpoint、unknown-outcome恢复或应用访问屏障。MIG-04仍IN_PROGRESS。

### 第七十八轮：MIG-04 分阶段索引导入与checkpoint恢复协议

- 将终态request indexes按稳定hash key顺序拆为满足compare+put操作预算和Gateway JSON字节预算的批次。
- 初始checkpoint、每批request数据+checkpoint CAS、最终Scheduler state发布分别建模为独立Txn；任何批次在state key存在或Leader key存在时拒绝继续。
- checkpoint包含candidate/namespace/state/request-set绑定的plan digest、batch游标、已完成记录数、last batch digest和累积progress SHA-256。
- 实现初始化、batch、publish未知结果的读回分类；明确未提交可重试、已提交不可重复写、矛盾/部分值必须QUARANTINE。
- 应用principal staging期间拒绝访问；发布验证完成后撤销migration principal，只开放业务精确键范围并排除staging路径。
- Scheduler aggregate单key不可拆分；最终发布预算不满足时提前拒绝，要求先做runtime/schema sharding设计。
- 当前只提交只读协议模型与测试；真实writer、自动resume、etcd故障注入与生产切换均不在本轮授权范围。

### 第七十八轮完成记录：分阶段索引导入与checkpoint恢复协议

- **状态：** DONE（只读协议计划与恢复判定）。
- request indexes可按事务预算分批；每个batch在同Txn内写records并推进checkpoint，最终Txn才发布scheduler/state。
- checkpoint progress digest绑定candidate、namespace、state及全量request write set；未知Txn响应必须读回，不能盲目重放。
- staging期间应用身份拒绝访问；publish读回验证后撤销migration身份，只开放业务键范围并排除staging。
- **CI：** [46029534619](https://github.com/rexyll/cnc-knowledge/actions/runs/46029534619) success：594 unittest（40 skipped）、CH12 143项、lint 0 errors/5 warnings、结构0 errors。
- **边界：** 没有真实etcd写入器、自动checkpoint续跑或临时集群故障注入；MIG-04继续IN_PROGRESS。

### 第七十九轮：MIG-05 分阶段导入执行契约与故障注入模拟

- 使用 `EtcdV3CoordinatorAuthorityStore` 与 `InMemoryEtcdV3Client` 执行协议中的checkpoint初始化、request批次Txn和最终scheduler/state发布Txn。
- 收紧batch未知结果恢复：只接受不可变计划中当前batch或后续batch的精确checkpoint字节值；伪造progress digest、跳跃游标或计划外checkpoint必须QUARANTINE。
- 模拟提交前中断、提交后响应丢失、重启后依据checkpoint继续、竞争writer抢占request key，以及最终发布响应丢失。
- 验证compare失败时没有部分request写入、checkpoint不推进、scheduler/state未提前出现；成功路径每个request记录只创建一次，最终发布后Leader key仍必须为空，等待新Leader claim。
- 本轮测试不替代真实三节点etcd Live，不证明共识、耐久性、跨进程网络竞态或生产RBAC；不连接生产集群、不导入候选数据、不执行cutover。

### 第七十九轮完成记录：分阶段导入执行契约模拟

- **状态：** DONE（内存adapter事务执行与恢复分类的一部分；不是真实etcd演练）。
- `classify_batch_unknown()`增加精确checkpoint链约束：必须命中本计划当前批或后续批的完整预期checkpoint；仅plan digest、完成数量和request值相符仍不足以判定提交。
- 新增执行级测试，通过`EtcdV3CoordinatorAuthorityStore`调用`InMemoryEtcdV3Client`，覆盖提交前中断/相同Txn重试、提交后响应丢失、对象重建后checkpoint续跑、竞争writer导致CAS整批拒绝，以及publish未知结果读回。
- **CI：** [Knowledge Quality Run 46092128612](https://github.com/rexyll/cnc-knowledge/actions/runs/46092128612) success：600 unittest（40 skipped），CH12 143项通过，lint 0 errors/5 warnings，结构/data检查0 errors。
- **限制：** fake仅证明adapter事务契约，不证明etcd集群共识、磁盘耐久性、真实多主机并发或RBAC；没有真实writer、Lease/RBAC操作、生产namespace访问或cutover。MIG-04仍IN_PROGRESS；MIG-05部分验证进行中；MIG-06未开始。

### 第八十轮：MIG-05 Unified schema-v2 运行时兼容与Leader epoch floor保真

- 对候选包格式升级至`ch17-sqlite-unified-candidate-v2`；旧v1因Leader epoch floor语义变化而被显式拒绝。
- 旧Leader的identity和TTL key不恢复，但旧epoch必须在aggregate中持久：epoch>0时用固定marker（`migration-epoch-floor / epoch / expires_at=0.0 / backend_lease_id=0`）；epoch=0时保持leader=None。
- Planner严格限定marker字段，不放宽为任意非空Leader。运行时只允许该marker的backend_lease_id=0，所有真实Leader仍需正Lease ID。
- 完成runtime互操作测试：从已发布aggregate构造标准Admission/Coordinator runtime；验证已完成request重放拒绝、scope高水位和operation ledger保持、且不创建Admission Lease；正常claim路径自动将epoch提升至floor+1。
- 本轮全部只在InMemory etcd fake上执行，真实三节点etcd故障演练留待MIG-06。


### 第八十一轮：MIG-05 外部 Provider fencing floor只读对账门禁

- 新增 Provider fencing reconciliation validator，验证候选scope集合与外部Provider只读证据集合完全一致。
- 精确核对provider_generation；检查Provider high-water token及operation sequence均不高于候选floor。任何更高值均阻断并要求重建候选，不能自动抬高或覆盖历史数据。
- 证据限定Provider ID、采样时间和固定schema；拒绝超过300秒的陈旧证据、未来时间、缺失/多余scope和未知字段。
- 输出证据摘要与逐scope对账结果，但明确不授予应用访问或Provider写操作权限。
- 全部通过内存构造数据进行测试；真实Provider对账、签名来源认证及MIG-06真实etcd演练仍未完成。



### 第八十二轮：MIG-05 Provider fencing 证据 Ed25519 验签

- 新增 `scripts/spare_parts_sqlite_provider_fencing_signed_evidence.py`，定义严格签名信封与调用方提供的Ed25519公钥信任库。
- 使用域分离前缀签署规范化完整证据JSON；验签成功后才调用第八十一轮只读reconciliation validator，原有freshness、scope、generation、token和operation sequence门禁全部保留。
- 输出包含签名验证标志、signer key ID及trust-store SHA-256；不改变两个授权字段恒为false的约束。
- 测试覆盖合法签名、证据篡改、未知key、错误签名/算法、非法Base64、未知schema、过期证据及Provider floor超限。
- 信任库必须通过独立可信渠道配置；本工具不验证信任库来源、不执行密钥轮换，也不提供持久化nonce/replay ledger。有效签名仅认证快照，不能证明采样后Provider持续冻结。
- 本轮不连接真实Provider、不调用KMS、不写控制记录、不修改RBAC、不执行生产导入或cutover；MIG-05继续IN_PROGRESS，MIG-06仍需真实隔离etcd演练。



### 第八十三轮：MIG-05 Provider freeze attestation 与一次性防重放

- 新增 `scripts/spare_parts_sqlite_provider_freeze_attestation.py`，验证Provider Ed25519签名冻结声明，并将其绑定到一次性challenge nonce、evidence UUID、freeze ID/generation、Coordinator Leader ID/epoch/native Lease ID和scope floors。
- 必须提供近期Coordinator Leader快照（默认不超过5秒）；签名声明中的Leader/Lease字段与快照精确一致，scope generation/token/operation sequence与Coordinator状态及Provider证据精确一致。
- 保留第八十一轮Provider证据300秒新鲜度和候选floor校验；冻结窗口、签名窗口和Coordinator Lease期限必须满足严格先后约束。
- 新增 `SQLiteProviderFreezeEvidenceReplayLedger`：SQLite本机参考实现，0600数据库文件、FULL同步、BEGIN IMMEDIATE和唯一约束；分别阻止同provider evidence ID、challenge nonce以及freeze ID/generation再次消费。完整校验成功后才消费，数据库错误必须fail closed。
- 输出仅表示冻结声明签名通过、绑定关系匹配且防重放记录已消费；`provider_write_freeze_enforced`、`application_activation_authorized`、`provider_operations_authorized`均保持false。
- 明确该ledger不支持跨主机/多实例共识，数据库备份回滚可能重置消费历史；生产必须使用共享线性一致的防重放账本（例如隔离etcd CAS/Txn），且Coordinator快照必须来自认证的线性一致读取。
- 单元测试覆盖验签、重放、nonce、freeze generation、Leader/Lease、scope floor、时间窗、校验失败不消费、文件权限和fail-closed错误。
- 本轮不连接真实Provider、KMS或etcd，不写Provider控制面，不调整RBAC，不执行迁移/cutover。



### 第八十四轮：MIG-05 共享 etcd Provider freeze replay ledger

- 新增 `scripts/spare_parts_provider_freeze_etcd_replay_ledger.py`，以CoordinatorAuthorityStore为端口实现共享防重放消费。
- namespace严格限定 `/cnc/migration/isolated/{single-id}/`；生产Unified schema-v2 namespace和多段/空namespace均拒绝。
- 四个唯一键（Provider evidence UUID、challenge nonce digest、freeze generation、freeze ID）必须在同一Txn中执行VERSION=0比较及Put，永久键不附着Leader Lease。
- 写入Txn还必须比较同一隔离namespace下 `scheduler/state` 与 `coordinator/leader` 的精确VALUE及MOD revision；预读校验Leader ID/epoch、native Lease ID/attachment/expiry、以及完整scope floors与签名快照一致。
- 将新ledger接入 `validate_provider_freeze_attestation()`；SQLite ledger继续兼容单机参考调用。
- 未知Txn响应采用严格恢复：四键全部精确匹配才确认提交；全部不存在且Leader/aggregate仍一致时仅重试相同Txn；部分或冲突状态QUARANTINE；持续未知不得激活。
- 执行级测试基于EtcdV3CoordinatorAuthorityStore + InMemoryEtcdV3Client，覆盖一次成功、双线程竞争、未知提交/未提交、CAS过期、scope不一致、部分账本和端到端签名声明消费。
- 不将内存fake测试描述为真实etcd共识/耐久性证据；真实集群、RBAC排他、Provider write-path冻结和生产切换仍未完成。


## CH17-T006 第八十五轮：Provider-native持久化写冻结门

- 新增 `scripts/spare_parts_provider_write_freeze_gate.py`：定义独立域分离的Ed25519签名控制命令，严格验证Provider/tenant/scope/action/freeze ID/generation/有效期和签名。
- 扩展 `SQLiteFencedObjectStorageProvider`：可配置Provider identity；在Provider数据库中持久化每个tenant+scope的freeze generation、freeze ID、FROZEN/OPEN状态及command digest。
- Schema升级v2→v3；已有v2数据库在启动时加法创建冻结表并更新schema_version。v3备份验证必须包含冻结表，禁止恢复缺少冻结状态的旧schema备份。
- 增加 `apply_write_freeze_command()` 与 `write_freeze_state()`。签名命令需同时匹配运行时公钥和Provider DB中的可信Ed25519 key registry；FREEZE/UNFREEZE严格按+1代次推进，UNFREEZE须匹配当前freeze ID，精确命令重放幂等。
- Provider四个fenced写入口（object PUT、multipart begin、part、complete）在同一 `BEGIN IMMEDIATE` 事务内检查冻结状态；FROZEN拒绝所有写入，OPEN时要求proof的 `provider_freeze_generation` 与当前代次一致，旧proof拒绝。
- 保持只读查询可用；legacy unfenced写和unfenced multipart abort继续拒绝。
- 测试覆盖签名和命令重放、generation skip/stale、错误Provider/freeze ID、四种mutation拒绝、解除冻结后旧proof拒绝、SQLite写事务与freeze命令竞态排序、重启和备份/恢复持久化。
- 参考实现限定为本地SQLite同库事务；Provider Freeze attestation验证器不会因此自动报告真实Provider已冻结，生产授权字段仍false。远程Provider Gateway、KMS/HSM、服务端IAM/RBAC及多主机一致性仍待MIG-06/后续真实集成。


### 第八十六轮任务计划：Provider Freeze命令收据与未知响应恢复

- 新增持久化命令收据账本，以完整签名envelope digest作为主键，绑定issuer/key、Provider/tenant/scope、action、freeze ID、generation、历史结果状态和提交时间。
- 命令收据与scope freeze generation/state推进必须处于同一个Provider BEGIN IMMEDIATE事务；禁止先更新scope后单独写收据。
- 命令处理先验签并检查trusted key registry，再查历史收据。精确历史命令无论当前scope已推进多少代都只能返回ALREADY_APPLIED及历史结果，不得重新执行状态迁移。
- 不同签名envelope不得借用历史receipt；同claims重新签名属于不同命令封装，仍须通过当前generation规则。
- 增加只读receipt状态查询，区分命令历史result_state和当前scope状态；未知digest返回None，非法digest拒绝。
- backup/restore必须保留命令收据；测试覆盖FREEZE→UNFREEZE→旧FREEZE重放、历史/当前状态区分、未知/非法digest、重启和backup/restore。
- 远程Coordinator恢复必须使用原始envelope digest查receipt；receipt缺失不能单独证明未知网络请求未提交，不得擅自创建新generation或改写原命令。
- 本轮仅同机SQLite参考实现，不连接真实Provider/etcd/KMS，不开放应用访问，不执行迁移或cutover。

### 第八十七轮任务计划：Coordinator Leader Epoch / Native Lease 绑定 Provider Freeze

- Freeze命令协议升级v2，严格绑定Coordinator namespace、Leader ID、正整数epoch、正整数native Lease ID及Lease expiry；签名覆盖全部字段。
- 命令expiry必须不晚于声明的Leader Lease expiry；Provider校验时命令和Lease均须未到期。
- Provider schema升级v4，新增per-scope Leader epoch floor及per-command Leader审计记录；v3→v4采用加法迁移，不丢弃freeze scope和receipt历史。
- Provider拒绝低于已观察epoch的任何新命令；相同epoch禁止Leader ID/Lease ID变化；scope的Coordinator namespace不可改变。只有更高epoch可接管。
- freeze generation、receipt、Leader floor、命令Leader审计必须同一BEGIN IMMEDIATE事务提交；校验失败不推进任何floor。
- 精确历史receipt重放先于epoch检查，只返回历史结果，不重新执行。新Leader可用更高epoch按下一freeze generation接管当前freeze，UNFREEZE仍匹配原freeze ID。
- 测试覆盖过期Lease、命令期限超过Lease、epoch回退、相同epoch身份/Lease变更、namespace漂移、v3→v4迁移、历史receipt优先级及持久化。
- 安全边界：签名的Lease expiry声明不等于实时Lease存在性/附着性证明。Provider尚未观察更高epoch时，旧Leader在声明窗口内仍可能被接受。生产需要线性一致在线Leader/Lease状态检查或等价的可撤销授权。仅做本地SQLite参考，不连接真实etcd/KMS，不执行生产切换。

- 追加测试：拒绝非规范Coordinator namespace及同一epoch/native Lease ID下Lease expiry回退。

- 备份校验/恢复需强制保留Leader floor和每命令Leader绑定；测试验证恢复后的epoch与Lease ID。


## CH17-T004 第八十八轮：Provider Freeze 在线 Coordinator Leader / Native Lease 校验

- **目标：** 在线确认签名Freeze命令中的Leader身份和Lease绑定仍与Coordinator当前权威状态一致。
- **实现：** 新增 `scripts/spare_parts_provider_live_leader_status.py`。每次检查通过单次 `linearizable_range(namespace_prefix)` 读取同一revision的Scheduler aggregate和Leader TTL key；校验aggregate Leader与TTL key值一致、Leader ID/epoch/native Lease ID一致、KV lease attachment一致、expiry一致且未到期。
- **Provider：** 增加 `leader_status_checker` 和 `require_online_leader_status` opt-in配置。开启后，在线检查false或异常均拒绝新的FREEZE/UNFREEZE；缺少checker时Provider初始化失败。历史精确命令receipt仍先于在线检查，只返回ALREADY_APPLIED，不重做状态变更。
- **测试：** 新增 `tests/test_spare_parts_provider_live_leader_status.py`；Provider专项测试增加checker缺失、状态失效、连接异常fail-closed和历史receipt优先级用例。
- **TOCTOU限制：** 在线Range和Provider SQLite提交没有共同事务；即使在SQLite BEGIN IMMEDIATE期间执行检查，etcd Lease仍可能在Range后、SQLite commit前撤销。本轮只拒绝检查时已经失效的Leader，不构成跨系统原子fencing。后续必须设计Provider参与的可撤销授权/屏障协议。
- **验证：** [最终主分支CI Run 46139767853](https://github.com/rexyll/cnc-knowledge/actions/runs/46139767853) 两个必需Job均success；全库663项测试运行、40项跳过、623项通过；CH12数值资源143项通过；知识lint 0 errors/5 warnings，结构与数据检查0 errors。该CI为合成测试，不是实时Provider/etcd运行证明。
- **安全边界：** 未连接真实etcd、Provider、KMS/HSM、对象存储或IAM/RBAC；未触碰生产namespace、未导入候选数据、未激活应用或执行cutover。ASSET-000092仍为PROPOSED_NOT_APPROVED / NOT_RUN。


### 第八十九轮：Provider 可撤销授权与撤销屏障架构决策

- 明确在线Coordinator Leader检查与Provider mutation提交之间的TOCTOU不可由“把Range移入SQLite事务”消除。
- 比较单一事务权威、Provider原生条件写、Provider参与的撤销屏障及单纯在线Range；拒绝将最后一种描述为完整fencing。
- 设计Provider-native grant状态、单调epoch/generation、FENCE命令、持久化receipt和新grant激活顺序。
- 定义Provider侧撤销的线性化点：FENCE与实际mutation必须共享Provider事务/原生条件写域；FENCE提交后旧epoch mutation必须失败。
- 明确Coordinator handoff必须等待Provider FENCE receipt；Provider不可达时阻断新grant，不允许降级绕过。
- 记录边界：Provider侧屏障不等于etcd Lease物理过期瞬间同步撤销；若要求跨独立系统零窗口，必须有共享事务权威或Provider原生原子条件写。
- **交付：** `docs/17-operation-maintenance-and-repair/provider-revocation-barrier-architecture.md`。
- **状态：** 设计文档、根计划、章节计划、README、迁移设计和TaskHistory均已同步；CI状态尚未取得，不标记本轮DONE。本轮不实现代码，不连接真实基础设施，不进行生产变更。


### 第九十轮：MIG-05 Provider-native Revocable Grant / FENCE Barrier 本地参考实现

- 新增独立Ed25519 Provider grant命令协议，严格签署FENCE/ACTIVATE命令，绑定Provider、tenant、scope、grant ID、代次、Coordinator namespace、Leader epoch/native Lease及期限。
- FENCE将scope状态推进为FENCED；不同Leader/Lease身份要求Leader epoch严格高于已观察epoch，同epoch仅允许完全相同Leader/Lease撤销当前ACTIVE grant，已FENCED状态拒绝重复推进。ACTIVATE只有在当前scope处于FENCED、完整Leader/Lease/grant身份一致，且command digest精确引用已持久化FENCE receipt时才可执行。
- Provider schema升级至v6，新增`provider_scope_grants`、`provider_grant_commands`，并在命令回执中持久化规范化完整envelope与Ed25519签名公钥。v2/v3/v4/v5升级采用加法迁移；旧v5回执没有原始envelope，继续fail-closed。
- 新增可选`require_revocable_grant` mutation gate。启用时必须配置Provider ID、Ed25519命令信任公钥和在线Coordinator Leader checker；四个实际写入口必须通过签名proof绑定grant ID和generation，并在同一Provider BEGIN IMMEDIATE事务中检查ACTIVE、未过期及代次匹配，且当前FENCE receipt的Provider ID必须一致。Freeze/Unfreeze与Grant命令应用API均禁止调用方传入时钟；命令在获取写锁后、在线Leader读取后重新验证expiry和签名Key有效时间窗。在线Leader校验是FENCE/ACTIVATE命令的前置条件，但不消除跨系统TOCTOU。
- FENCE与mutation竞争同一SQLite写事务域：旧mutation若先取得并提交事务，则在线性化顺序上先于FENCE；FENCE先提交后，旧grant写入被拒绝。
- FENCE/ACTIVATE精确命令digest提供历史receipt读回；提交后响应丢失按原digest恢复，不重复推进generation。
- 测试覆盖Grant模式缺失配置拒绝、在线Leader inactive fail-closed、FENCE receipt前置及ACTIVATE签发时间不早于FENCE持久回执、新epoch撤销旧grant、同Leader/Lease主动轮换、跨Provider身份拒绝、对象与multipart四类mutation、Freeze/Grant调用方时钟注入拒绝、SQLite锁等待期间命令过期拒绝、Grant expiry及5分钟最大有效期、整数溢出拒绝、提交后响应丢失、backup回执链与Ed25519签名复验、运行时篡改receipt拒绝、旧v5回执fail-closed、无独立Grant floor时Restore fail-closed及schema v2/v3/v4/v5迁移。
- **安全边界：** 当前仅同机SQLite参考实现。在线Coordinator检查与Provider commit仍不构成跨系统原子事务；不代表真实Provider或云对象存储已具备强fencing。真实三节点etcd、远程Provider、IAM/RBAC与生产写路径验收留待后续MIG-06。
- **状态：** 代码/测试初版已提交；CI与文档最终质量验收待完成。本轮不触达生产基础设施。


### 第九十一轮：Provider Grant 外部单调 Floor 与专用 Restore 对账

- 基于第九十轮新增设计文档，定义独立的 ProviderGrantFloorAuthority 端口；外部数据按Provider/tenant/scope保存generation floor、Leader epoch floor、pending command digest、FENCE/ACTIVATE receipt digest及revision。
- 定义FENCE/ACTIVATE外部预留→Provider提交→精确receipt确认的双边协议，未知结果禁止生成新operation identity猜测重试。
- 设计Grant-aware Restore：读取外部线性一致floor并逐scope对账；缺失floor、revision回退、pending未决或receipt不一致一律中止；恢复目标在新FENCE receipt确认前保持不可写。
- 保持当前通用Restore限制：任何含Grant scope或command history的备份，在独立Grant floor authority实现前继续fail-closed。
- **交付：** provider-grant-external-floor-and-restore-reconciliation-design.md。
- **状态：** 架构设计初稿已创建；本轮不改生产authority、不连接真实外部服务、不执行Restore/Cutover。


## 7. 第九十二轮：Provider Grant 外部 Floor 本地参考适配器

- **目标：** 将第九十一轮抽象端口和双边状态机协议推进为可执行的独立文件参考模型，不连接生产Unified Coordinator authority。
- **数据模型：** 按Provider/tenant/scope保存generation floor、Coordinator Leader epoch floor、namespace/Leader/native Lease绑定、pending operation、FENCE/ACTIVATE command digest、Provider receipt digest和scope revision；单独保留operation状态以支持进程重启后的精确未知结果查询。
- **状态机：** FENCE reserve→Provider commit→receipt confirm；ACTIVATE reserve→Provider commit→receipt confirm。每个状态推进必须通过scope revision CAS和BEGIN IMMEDIATE事务；同operation ID只能绑定相同scope/action/grant/generation/command claims，重复确认只允许同一Provider receipt digest。
- **单调约束：** Leader epoch不得降低；同epoch禁止替换Leader/native Lease；Coordinator namespace固定；同一native Lease expiry不得回退；ACTIVATE必须关联最近一次已确认FENCE；pending或RECOVERY_REQUIRED状态不得分配新代次。
- **测试：** 覆盖FENCE/ACTIVATE正常链、CAS/并发竞争、operation精确重试/冲突、Provider回执digest与command绑定、响应未知后的重启查询、pending阻断、epoch/namespace/Lease expiry回退、Provider/tenant/scope隔离及trusted minimum revision。
- **验收边界：** 只证明本地SQLite参考事务语义，不证明etcd线性一致、Raft quorum、多主机可用性或自身防回滚；Provider回执真实性仍由未来认证的Provider状态接口证明。FENCE_PENDING只是外部预留，不是Provider撤销；旧Grant直到Provider FENCE提交前仍可能被接受。没有接入Provider命令执行或Unified schema-v2 authority，不能执行Grant-aware Restore。
- **状态：** 代码与测试初版提交；测试尚未在本地或CI验证。通用Restore对Grant历史备份继续fail-closed；MIG-04/MIG-05保持IN_PROGRESS，MIG-06 TODO，MIG-07 BLOCKED。

### 第九十三轮：Provider Grant Floor Coordinator Namespace 严格隔离校验

- 将 `Coordinator namespace` 从“任意规范绝对前缀”收敛为严格的 `/cnc/migration/isolated/{single-id}/`，single-id仅允许一个标识段；禁止Unified/生产前缀、根前缀、额外层级、重复分隔符、点段、路径穿越及反斜杠/编码绕过形式。
- 在任何数据库状态变更前完成namespace校验；非法namespace应在事务开始前失败，且不得创建scope记录或推进authority revision。
- 增加有效隔离namespace正向验证，以及生产namespace、多层/空/穿越路径负向测试；覆盖拒绝后scope snapshot仍为IDLE、revision与authority_revision保持不变。
- 更新外部Floor设计文档与CH17 README，明确本地SQLite适配器只接受隔离演练namespace，不是通用Coordinator namespace解析器。
- 只做本地参考实现和CI验证，不接入真实Unified authority/etcd/Provider，不修改RBAC，不执行Restore/Cutover。通用Restore对Grant历史备份继续fail-closed。
- **状态：** DONE（2026-11-28；Knowledge Quality Run 46152883043 两个必需 Job 均 success）。

### 第九十四轮：Provider Grant Floor 回执来源认证与签名证据设计

- **背景：** 当前 Floor adapter 的 `confirm_provider_receipt()` 仅接收调用方提供的 SHA-256 digest；它能检查 digest 与 operation/command 的绑定，但不能证明该回执确实由目标 Provider 生成。错误或被攻陷的 Coordinator 调用方可以提交任意摘要并错误推进外部 floor 状态。
- **目标：** 冻结 Provider Grant FENCE/ACTIVATE 回执的可认证证据格式与信任模型，明确 Provider 身份、tenant、scope、action、Grant ID/generation、command digest、result state、Provider applied time、Coordinator Leader/native Lease 绑定以及签名者 key ID 的绑定关系。
- **设计内容：** 评估由 Provider 持有独立 Ed25519 receipt signing key 对规范化 receipt envelope 做 domain-separated 签名；定义 canonical serialization、签名输入、Provider public-key trust registry、密钥轮换/撤销、历史 receipt 验证及时间偏差策略；明确回执摘要必须由验签后的 canonical envelope 计算，不能由调用方任意填写。
- **Floor API：** 设计从裸 `provider_receipt_digest` 到强类型已验证 Receipt Evidence 的接口迁移；定义验证失败、密钥未知/撤销、Provider/tenant/scope/command mismatch、重复 operation、响应丢失查询以及历史回执重放的 fail-closed 行为。
- **验收规格：** 提供正常 FENCE/ACTIVATE 回执、篡改字段/签名、跨 Provider/tenant/scope、错 command/generation/action、过期/撤销密钥、同一回执幂等和不同回执替换等测试矩阵；确保未经认证回执不能将 PENDING 推进为 FENCED/ACTIVE。
- **边界：** 本轮先设计协议和测试规格，不连接生产 Provider/KMS/HSM/etcd，不修改 Unified schema-v2 authority、IAM/RBAC，不实现 Grant-aware Restore，不解除通用 Restore 对 Grant 历史备份的 fail-closed 门禁，不执行候选导入、应用激活或 Cutover。
- **设计文档：** [Provider Grant Floor 回执来源认证与签名证据设计](../../17-operation-maintenance-and-repair/provider-grant-receipt-authentication-design.md)。
- **交付：** 新增 Provider Grant receipt 认证设计文档；同步根 TaskPlan、CH17 TaskPlan、README 和 TaskHistory。设计评审完成后再决定独立实现轮次。
- **状态：** DONE（2026-11-28；Knowledge Quality Run 46153427280 两个必需 Job 均 success）。

### 第九十五轮：Provider Grant Receipt 签名协议模块与 Floor 验签门禁

- 新增 `scripts/spare_parts_provider_grant_receipt.py` 和 `tests/test_spare_parts_provider_grant_receipt.py`：使用 RFC 8785 JCS 与独立 domain-separated Ed25519 Provider key；严格解析 envelope、拒绝重复 JSON key/未知字段/非法类型/时间/digest/namespace/action-result组合；完整摘要从 canonical envelope（含签名）重算。
- 外部 Floor schema 升级到 v4，按 Provider ID + key ID 保存公钥、SHA-256 fingerprint、ACTIVE/RETIRING/REVOKED、not_before/not_after、retiring_effective_at、revocation_effective_at/reason 和 trust revision。只允许显式本地数据库 owner API 注册/退役/撤销，不从 receipt 自身自动信任公钥。
- Reservation 增加 Coordinator command issued_at/expires_at。reserve 时限制命令窗口为正且 expiry 不晚于 native Lease expiry；operation ID 重放还必须匹配命令时间。
- Floor `confirm_provider_receipt()` 从裸 digest 改为 signed envelope；在同一 `BEGIN IMMEDIATE` + revision CAS 事务中验证签名者与 trust lifecycle、全部 reservation claims、FENCE/ACTIVATE结果、ACTIVATE应用时间不得早于已确认FENCE回执等条件；成功后记录 Floor 自算摘要、key ID/fingerprint、trust revision 和 applied_at。
- SQLite Floor schema v1 顺序迁移到 v4。既有裸 digest 与 operation history 保留为未认证历史；新 signer/fingerprint/trust/applied-time/command-time 字段不补造，旧历史不会自动升级为可信回执。无可信 command-time 的旧 PENDING 操作不能通过新确认路径。
- 专项测试覆盖 JCS、合法 FENCE/ACTIVATE、签名/字段篡改、所有 Reservation 身份字段错配、未知 key/fingerprint、key有效期/退休/撤销、命令时窗/native Lease、ACTIVATE/FENCE时间顺序、裸digest拒绝、v1→v4迁移、旧记录不提升、幂等与替换、失败后revision不前进和并发CAS。
- 目前仅使用合成 Ed25519 Provider key 和独立本地 SQLite；Floor 不独立验证 Coordinator command signature，Reservation command digest/claims 的可信来源仍由上游调用方与 Coordinator authority 提供。Provider SQLite 的 FENCE/ACTIVATE mutation 事务尚未实际生成/持久化 signed Receipt，也没有 durable receipt lookup API；本轮不是端到端 Provider 签名回执集成。
- 不连接真实 Provider/KMS/HSM/etcd/IAM/RBAC，不执行候选导入、Restore、应用激活或 Cutover；Grant-aware Restore 仍未实现，含 Grant 历史备份的通用 Restore 继续 fail-closed。
- **状态：** DONE（2026-11-28；代码验证 Run 46155354641 和完整文档同步 Run 46155719334 的两个必需 Job 均 success）。

### 第九十六轮：Provider SQLite FENCE/ACTIVATE durable signed Receipt 集成

- Provider SQLite schema从v6升级为v7；`provider_grant_commands`增加Provider signed Receipt envelope、完整digest、key ID和public key副本字段，保持原 `envelope_json` / `signer_public_key_base64` 仍专门表示Coordinator签名命令。
- Provider构造器增加 `provider_receipt_signing_key`、`provider_receipt_key_id`、`require_provider_signed_grant_receipts`；仅接受独立Ed25519 private key，拒绝与Coordinator命令key重复的key ID或相同公钥。private key只在进程内注入，不存入SQLite/备份。
- 持久化 `provider_grant_receipt_signing_required` policy。strict模式启用后不能由后续Provider实例静默降级；升级数据库内既有的裸命令/无Provider Receipt历史仍保留为legacy-unverified，严格写门禁不会将其自动升级为ACTIVE可信链。
- FENCE/ACTIVATE写入在同一Provider `BEGIN IMMEDIATE`事务中完成Grant state、Coordinator command receipt和Provider signed Receipt；Receipt claims绑定Provider/tenant/scope/action/Grant/generation/command digest/FENCE digest/namespace/Leader/native Lease/command issue-expiry/Provider applied time。任何签名或提交前故障均回滚全部状态。
- 新增 `get_provider_grant_receipt(provider_id, tenant_id, command_sha256)` 精确查询；会重验Provider签名及command绑定，只返回同一immutable Envelope/digest。同一command幂等重放前也会再次验证已存Receipt，响应丢失后可按原digest查回。
- strict模式下每个当前ACTIVE Grant的FENCE与ACTIVATE Receipt均需完整存在且签名/claims验证通过，object/multipart受保护mutation才允许继续。Provider备份验证逐条检查canonical完整digest、Provider Receipt独立签名、Coordinator command claims与Provider数据库字段、FENCE/ACTIVATE链；当前Grant链若缺少Receipt或signature错误则拒绝备份。历史未签名旧命令可作为历史保留，但不能作为当前strict ACTIVE授权链。
- 使用Provider真实本地签名输出驱动Round95 Floor：FENCE/ACTIVATE Receipt均经独立Floor Provider key registry验签并推进到FENCED/ACTIVE；测试另覆盖签名和digest篡改、重算digest后的伪签名拒绝、提交前回滚、commit后响应丢失、重启查询、Provider/Tenant精确匹配、strict policy不可降级、schema v6→v7。
- **实现边界：** 只证明同机SQLite与合成内存Ed25519 key；Provider内Receipt公钥副本仅用于本地自洽核验，独立外部Floor trust registry才提供Signer信任锚。Floor仍未在reserve端独立验证Coordinator命令签名，reservation claims可信来源依赖上游Coordinator调用链；Provider数据/签名及Floor本身也仍不能防自身数据库快照回滚。未接入真实Provider/KMS/HSM/etcd/object storage/IAM/RBAC，不实现Grant-aware Restore；Grant历史备份通用Restore继续fail-closed。
- **CI：** [Knowledge Quality Run 46157250066](https://github.com/rexyll/cnc-knowledge/actions/runs/46157250066) 两个必需Job成功；全库745项unittest运行、40项按环境跳过；CH12数值资源143项通过；knowledge lint 0 errors / 5 warnings，结构/数据检查0 errors。
- **状态：** DONE（2026-11-28；代码、专项测试和现有文档范围由Run 46157250066验证）。


### 第九十七轮：外部 Floor Coordinator Grant Command 来源认证

- 外部 Floor schema 由 v4 升级至 v5，新增 Coordinator Ed25519 key registry（issuer/key ID/public key/fingerprint、ACTIVE/RETIRING/REVOKED、有效期、退役/撤销 effective time 与 reason、trust revision），并在 Floor metadata 保存 `coordinator_command_auth_required`。
- 新建 Floor 默认启用严格 Coordinator command authentication；v1–v4 历史数据库迁移到 v5 后同样默认 strict。原 `reserve_fence()` / `reserve_activate()` 只保留为显式 `allow_legacy_unsigned_reservations=True` 的本地兼容/测试路径，strict DB 不能降级。
- 新增 `admin_register_coordinator_command_key()` 与 `admin_set_coordinator_command_key_status()`，通过显式本地 owner 控制入口管理 key；command envelope 不得自带公钥建立信任。ACTIVE key 可签发新 reservation；RETIRING/REVOKED key 不能建立新的 reservation；已接受 operation 保留 signer ID/fingerprint/trust revision 作为历史审计材料。
- 新增 `reserve_fence_from_command(operation_id, key, command_envelope, expected_revision)` 与 `reserve_activate_from_command(...)`。`key` 是调用方明确选择的 Provider/Tenant/scope 目标上下文；Floor 对 signed claims 做精确身份绑定，不允许 signed command 自行切换目标 scope。
- Floor 在同一 `BEGIN IMMEDIATE` 事务内解析/验签 Coordinator Ed25519 signed envelope，拒绝重复 JSON key，重算完整 canonical command SHA-256，检查 issuer/key fingerprint/lifecycle/time window、Provider/Tenant/scope、FENCE/ACTIVATE、Grant ID、generation、namespace、Leader epoch/native Lease、command issued/expiry 和 FENCE digest。命令 generation 必须正好等于下一 Floor generation，ACTIVATE 必须引用最近一次已确认 FENCE。
- operation 持久化 Coordinator signer key ID/fingerprint/trust revision。签名未知/撤销/篡改、身份不匹配、generation/Lease/window/CAS冲突均 fail-closed；签名验证及全部 claims 匹配完成前不会推进 scope revision 或 authority revision。
- strict 模式下历史 v1–v4 的 PENDING operation 若无 Coordinator signer audit metadata，不允许仅凭 Provider Receipt 被追认；已确认历史记录继续保留原值，不自动补造认证来源。
- Provider Receipt confirm 仍必须验证 Round95 独立 Provider signed Receipt；Provider→Floor 端到端测试现已先注册两套独立 Coordinator/Provider 公钥，再使用 Provider 真实 FENCE/ACTIVATE signed Receipt 推进 Floor。
- 测试覆盖 Coordinator 签名、未知/撤销 key、key rotation、重复 JSON key、跨 Provider/Tenant/scope、wrong generation、命令时间/native Lease、裸 claims 拒绝、strict no-downgrade、v1→v5 migration、legacy PENDING fail-closed、CAS/revision 不前进及 Provider→Floor E2E。
- 仅本地 SQLite 和合成 Ed25519 key；没有生产 Coordinator/etcd/Provider/KMS/HSM/IAM/RBAC 或多节点 trust plane。Grant-aware Restore 仍未实现，通用 Restore 含 Grant 历史继续 fail-closed。
- **状态：** DONE（2026-11-28；代码/测试验证 [Knowledge Quality Run 46159590900](https://github.com/rexyll/cnc-knowledge/actions/runs/46159590900) 两个必需 Job 均 success；完整文档同步由当前主分支 CI 再次复核）。


### 第九十八轮：Provider Grant Floor 外部单调检查点与快照回滚检测

- 在现有 SQLite Floor 的数据库外部建立独立 checkpoint port；checkpoint 至少绑定单调 checkpoint sequence、Floor authority revision 与涵盖完整逻辑表状态的 deterministic SHA-256 digest。
- 用严格 wrapper 保护公开 read/write API：先核对数据库当前摘要与已锚定 checkpoint；修改成功后通过外部 CAS 推进 checkpoint。任何前后状态不一致、数据库回退/领先、checkpoint丢失或CAS结果未知均拒绝后续读写。
- 首次bootstrap必须显式执行，且只接受无任何scope、operation、Provider receipt key和Coordinator command key的空白Floor。禁止为已有未锚定历史自动生成checkpoint。
- 测试使用独立于Floor文件的in-memory CAS fake，并通过SQLite backup/restore模拟旧快照覆盖；同时验证同revision内容变化、trust registry变化、幂等重放、并发CAS及失败时不推进checkpoint。
- **限制：** in-memory fake只验证协议与本地故障语义，不是生产持久化锚。wrapper只覆盖单进程单实例；跨进程/多节点仍需要共享线性一致的外部authority，最好把Floor记录和checkpoint放在同一Txn。checkpoint推进失败时不自动恢复；含Grant历史的通用Restore仍保持fail-closed。
- **实现：** 已实现完整逻辑摘要、独立CAS端口、测试专用内存CAS fake、单进程保护wrapper、严格空库bootstrap、公开读写前后检查和未知结果fail-closed。对CAS返回值异常新增精确read-back恢复确认。专项测试共14项。
- **验证：** [Knowledge Quality Run 46162907743](https://github.com/rexyll/cnc-knowledge/actions/runs/46162907743) 两个必需Job均success；全库776项unittest运行、40项环境跳过；CH12数值资源143项通过；knowledge lint 0 errors / 5 warnings。
- **边界：** 仅证明本地单进程SQLite wrapper和内存CAS fake，不是生产checkpoint持久化服务、跨进程锁或分布式原子事务；生产external checkpoint authority、Grant-aware Restore及Cutover仍未实现。
- **状态：** DONE（2026-11-29；最终主分支CI通过）。

### 第九十九轮：Provider Grant Floor Etcd-native 单事务权威设计

- 先审计现有 CoordinatorAuthorityStore、EtcdV3CoordinatorAuthorityStore、Etcd3gwV3Client 和 DurableCoordinatorAuthorityBackend 的真实职责；不得将KV primitive adapter误称为Floor业务状态机。
- 设计直接基于Etcd Txn的Grant Floor服务：FENCE/ACTIVATE reserve、Provider Receipt confirm、Coordinator/Provider trust key lifecycle、scope/operation/meta revision、append-only event和state-root checkpoint必须在一个Txn内Compare+Put。
- 所有验签前读取到的Coordinator/Provider trust row必须被Txn Compare精确固定；command/receipt签名验证后若trust key或scope/operation revision发生变化，则Txn失败并重新读取完整状态，不能沿用旧验签结论。
- 统一未知结果处理：Etcd Txn timeout为OUTCOME_UNKNOWN；精确读回所有预期键和值及meta root完全匹配才确认；无写入时只能以原operation ID/原signed envelope重试；部分或冲突结果进入隔离。
- 单独说明Etcd snapshot整体回滚无法靠Etcd内部revision/root自证；定义域外witness checkpoint、RPO与恢复前门禁，不制造零丢失或零窗口假设。
- 明确隔离演练namespace、键命名、事务容量预算、不可拆分写集合、bootstrap迁移以及未来测试矩阵。
- **交付：** provider-grant-floor-etcd-native-atomicity-design.md；本轮只冻结设计，不连真实Etcd、不改生产Unified authority / RBAC，不运行Restore或Cutover。
- **设计进展（2026-11-29）：** 已审计现有Etcd KV/Txn primitive与SQLite业务服务边界，新增 Etcd-native Floor 原子权威设计文档及逐笔域外Witness严格耐久模式。明确Etcd Txn内状态/operation/trust/event/state-root原子推进、验签trust row Compare、unknown-outcome exact readback，以及Etcd整群snapshot rollback必须由域外witness检测。
- **审查补强：** 已补充Witness PREPARE/Etcd PREPARE超时后不得仅凭一次空Range就ABORT、Etcd COMMIT与ABORT的同intent Compare竞争、COMMIT后只能完成Witness COMMIT/Etcd FINALIZE；也明确域外root witness只能检测整体回滚，不能凭摘要重建数据，必须有可信事件正文/备份或进入人工逐scope重建。v1全局meta序列化会形成吞吐热点。
- **限制：** 本轮仅架构设计；Etcd-native Provider Grant Floor业务服务、生产witness adapter、Etcd实际多节点/RBAC/快照恢复演练均未实现或验证。
- **最终设计审查：** 补充未知Etcd PREPARE的intent取消保护、COMMIT/ABORT同intent compare竞争、COMMIT后禁止ABORT、snapshot rollback后的数据重建材料要求，以及单一全局meta序列化的吞吐限制。
- **最终验证：** [Knowledge Quality Run 46163880663](https://github.com/rexyll/cnc-knowledge/actions/runs/46163880663) 两个必需Job均success；全库776项unittest运行、40项环境跳过；CH12数值资源143项通过；knowledge lint 0 errors / 5 warnings；结构/data检查0 errors。
- **状态：** DONE（2026-11-29；本轮设计任务通过主分支CI；Etcd-native服务和生产witness仍待后续实现）。
- **最终文档同步CI：** [Knowledge Quality Run 46164006077](https://github.com/rexyll/cnc-knowledge/actions/runs/46164006077) 两个必需Job均success，覆盖最终TaskPlan/README/TaskHistory同步。

- **最新文档复核：** [Knowledge Quality Run 46164190439](https://github.com/rexyll/cnc-knowledge/actions/runs/46164190439) 两个必需Job均success，覆盖更新后的TaskHistory与CH17结项文档。


### 第一百轮：Etcd-native Provider Grant Floor 本地参考状态机

- 新增独立Etcd-native参考服务，基于 `CoordinatorAuthorityStore` KV/Txn端口，不依赖SQLite Floor业务事务；scope、operation、meta、trust metadata、append-only event与state-root在单个Txn中原子推进。
- 限定namespace为 `/cnc/migration/isolated/{single-id}/provider-grant-floor/v1/`；scope、operation、Provider key、Coordinator key path只采用规范化身份的SHA-256摘要，value保留并核验完整原始identity。
- 实现显式空namespace bootstrap、Coordinator command signer与Provider Receipt signer的owner注册/单向生命周期、signed FENCE/ACTIVATE reservation和signed Receipt confirmation；验签所使用的trust record在最终Txn中执行exact VALUE Compare，避免trust revoke race。
- 对所有业务写入采用单Txn Compare+Put，包含meta authority/trust revision、event sequence、state-root和append-only event；Txn提交响应未知时仅在scope/operation/trust/event/meta所有预期值完整匹配时确认，不自动换operation ID或generation。
- 专项测试覆盖正常FENCE/ACTIVATE链、同scope CAS竞争、trust key撤销并发、operation exact replay、unknown outcome精确读回、event hash-chain和identity/path tamper。
- **验证边界：** 只使用仓库内EtcdV3CoordinatorAuthorityStore + InMemoryEtcdV3Client单进程契约fake。无真实Etcd server/quorum、多主机、生产RBAC/KMS/HSM或域外witness验证；Etcd整群旧snapshot rollback仍不可由自身meta/root检测。
- **实现：** 新增 `scripts/spare_parts_provider_grant_floor_etcd.py`：严格隔离namespace与显式空前缀bootstrap、hashed key/value identity校验、canonical JSON、signed Coordinator FENCE/ACTIVATE reservation、signed Provider Receipt confirmation、Provider/Coordinator trust lifecycle、single-Txn Compare+Put、meta/event root、未知结果完整写集读回、单Txn snapshot读取和写前完整event-chain校验。
- **测试：** 新增 `tests/test_spare_parts_provider_grant_floor_etcd.py` 共14项，覆盖完整FENCE/ACTIVATE签收据生命周期、exact replay、operation ID冲突、同scope CAS、Coordinator/Provider trust revoke race、提交后响应丢失、readback不可用、event tamper/identity tamper、bootstrap/namespace与txn budget。
- **验证：** [Knowledge Quality Run 46166245575](https://github.com/rexyll/cnc-knowledge/actions/runs/46166245575) 两个必需Job均success；全库790项unittest运行、40项环境跳过；CH12 143项通过；lint 0 errors / 5 warnings；结构/data检查0 errors；CH17离线模拟30项、failed=0，且business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **限制：** 仅 `EtcdV3CoordinatorAuthorityStore + InMemoryEtcdV3Client` 单进程契约fake；不证明真实Etcd/Raft/quorum、多主机、生产RBAC/KMS/HSM或域外Witness。Etcd整体旧snapshot rollback仍须域外witness；本轮未实现witness adapter、SQLite迁移、Grant-aware Restore、业务激活或Cutover。Production Unified schema-v2仍是唯一生产authority，Grant history通用Restore继续fail-closed。
- **状态：** DONE（2026-11-29；本地Etcd-native参考状态机和契约测试通过main Quality CI）。


### 第一百零一轮：Etcd Floor 域外 Witness 持久化与逐笔提交协议

- 新增独立Witness持久化参考Authority，显式namespace bootstrap、唯一pending intent、PREPARE/COMMIT/ABORT/FINALIZED、exact replay、头部读取和intent审计；绑定previous/next sequence/root、operation ID、command digest、canonical event digest和协议版本。
- SQLite Witness backend使用独立文件、事务CAS、WAL及FULL同步，支持进程重启恢复；它只是本地durability参考，不证明和Etcd处于独立主机/备份回滚域。
- 将strict-witness协议接入Etcd-native Floor：Witness PREPARE→Etcd PREPARE→Etcd业务COMMIT→Witness COMMIT→Etcd FINALIZE→Witness完成清理。Etcd业务COMMIT必须保留pending intent，并在同Txn写scope/operation/trust/event/meta。
- Etcd COMMIT/ABORT必须以同intent及previous meta状态Compare竞争；Etcd PREPARE结果未知时不允许仅凭一次Range空读ABORT。只有明确Etcd Compare失败证据或精确完成Etcd ABORT后，Witness才可ABORT。
- 所有Unknown Outcome使用同intent精确读回；readback不可用时保持pending并fail-closed。Etcd COMMIT确定后禁止Witness ABORT。
- 测试覆盖Witness持久化/重启、单namespace pending独占、exact replay、Etcd PREPARE/COMMIT/ABORT/FINALIZE未知结果、Witness PREPARE/COMMIT/FINALIZE未知、同intent COMMIT/ABORT仲裁、pending阻断普通Floor写和最终恢复/cleanup。
- **限制：** 仅本地Etcd契约fake与独立SQLite文件验证；不证明真实Etcd quorum或Witness处于独立物理/备份故障域。生产独立Witness、KMS/HSM、RBAC、真实回滚恢复演练仍未完成；Production Unified schema-v2仍为唯一生产authority。
- **实现：** 新增 `scripts/spare_parts_provider_grant_floor_witness.py`，用独立SQLite文件保存Witness namespace head/immutable intent，支持显式bootstrap、单pending、PREPARE/COMMIT/ABORT/FINALIZED、WAL+FULL同步、exact replay和重启读回。
- **Etcd接入：** Round100 Etcd Floor构造器新增 `witness_store` / `require_witness` / `bootstrap_witness`；strict模式通过Witness PREPARE、Etcd PREPARE、业务单Txn COMMIT、Witness COMMIT、Etcd FINALIZE、Witness FINALIZED收敛。pending intent存在时普通写和snapshot拒绝绕过。
- **ABORT与未知结果：** Etcd COMMIT/ABORT共享intent和prepared meta Compare；新增PREPARE compare-failed和Etcd ABORT exact marker，重启后只有marker、intent、previous head、meta digest全部一致才允许Witness ABORT。marker缺失或readback不可用保持OUTCOME_UNKNOWN。Etcd COMMIT后禁止ABORT。
- **重启恢复：** 支持Etcd PREPARE/COMMIT/FINALIZE、Witness PREPARE/COMMIT以及ABORT marker提交后中断的状态检查与恢复；已ABORTED intent不得复用。对不一致或无证明的历史状态不自动adopt。
- **测试：** 新增 `tests/test_spare_parts_provider_grant_floor_witness.py`；覆盖完整FENCE/Receipt/ACTIVATE/Receipt、各阶段lost response、SQLite witness重启、Etcd/Witness中间态恢复、同namespace pending竞争、跨namespace隔离、ABORT proof和pending普通写门禁。
- **最终验证：** [Knowledge Quality Run 46241436503](https://github.com/rexyll/cnc-knowledge/actions/runs/46241436503) 两个必需Job均success；全库813项测试运行、40项环境跳过；CH12 143项通过；lint 0 errors / 5 warnings；结构/data检查0 errors；CH17离线模拟30项、failed=0，且business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **限制：** SQLite Witness仅是本地持久化参考，不是生产独立故障域或本机rollback防护；proof未使用KMS/HSM签名。Etcd只由InMemory契约fake验证，无真实Raft/quorum、多主机/RBAC/恢复演练；Production Unified schema-v2仍是唯一生产authority。未实现Grant-aware Restore/Cutover，通用Restore对Grant history继续fail-closed。
- **状态：** DONE（2026-11-29；strict-witness本地逐笔协议及恢复测试通过main CI）。


### 第一百零二轮任务计划：Provider Grant Floor Witness Ed25519 状态证明协议

- **背景：** Round101已实现SQLite Witness持久化参考状态机及Etcd逐笔严格提交协议；但Etcd abort/finalize proof主要是结构化digest，缺少可由验证方独立认证的Witness signer证据。SQLite Witness与Etcd仍未部署在独立生产故障域。
- **目标：** 定义并实现独立Witness状态证明Envelope v1，使用Ed25519对Witness phase/head/intent/operation/event身份绑定签名，使验证方能通过预先固定的Witness public key验证来源和完整性。
- **Claims：** 绑定witness_id、namespace、intent ID/SHA-256、phase、previous/next sequence/root、operation ID、Coordinator command digest、canonical event digest、witness revision、attested head及pending intent。phase限定PREPARED/COMMITTED/ABORTED/FINALIZED，并定义各phase与head/pending的一致性矩阵。
- **签名与信任：** 使用独立Witness Ed25519 key、RFC 8785 JCS和domain-separated signing input；signature为规范Base64。验证公钥必须由调用方域外配置/信任注册表提供，不接受Envelope自带公钥建立信任；校验key fingerprint及trust revision。
- **严格输入：** 拒绝重复JSON key、未知/缺失字段、非法隔离namespace、bool/float伪装整数、超界序号、非规范摘要、phase/head/pending不一致、签名篡改及expected identity mismatch。
- **交付：** 新增scripts/spare_parts_provider_grant_floor_witness_attestation.py、独立专项测试及provider-grant-floor-witness-attestation-protocol.md；同步Etcd-native设计文档、CH17 README、根/章节TaskPlan及当日TaskHistory。
- **限制：** 本轮只实现独立协议模块，不修改Round101 SQLite Witness schema或Etcd strict-witness成功门禁，不注入/存储生产私钥，不建立生产Witness trust registry，不连接真实Etcd/KMS/HSM，不执行Restore/Cutover。必须明确签名不能防止Witness数据库及其签名记录整体恢复旧快照；最低可信revision/root仍需存放在域外。
- **验收：** 独立测试覆盖四种phase、claims/signature tamper、未知/错配key、fingerprint、expected identity、minimum revision、重复JSON key、字段拒绝、整数/namespace/sequence/phase约束和canonical digest；全库Knowledge Quality CI通过后方可结项。


### 第一百零二轮完成状态（2026-11-29）

- **状态：** DONE（Witness Ed25519状态证明协议模块、16项专项测试及文档同步通过main Knowledge Quality CI）。
- **实现：** 新增scripts/spare_parts_provider_grant_floor_witness_attestation.py，使用RFC 8785 canonical JSON与domain-separated Ed25519签名；签名输入同时绑定ASCII key_id和canonical claims，防止只替换Envelope中的key ID。验签结果为不可变数据结构。
- **验证范围：** 绑定witness_id、namespace、intent、operation、Coordinator command digest、event digest、previous/next sequence/root、witness revision、phase/head/pending；phase覆盖PREPARED、COMMITTED、ABORTED、FINALIZED。严格拒绝重复JSON key、未知/缺失字段、非法namespace、非整数序号、sequence非+1、phase/head不一致、未知trust key、fingerprint不符和篡改签名。
- **专项测试：** 16项全部通过；含同一公钥改标为另一个key ID时签名验证失败的替换攻击测试。
- **最终代码CI：** [Knowledge Quality Run 46242883695](https://github.com/rexyll/cnc-knowledge/actions/runs/46242883695)，代码提交329a7e4b799fbc156a88d834d0fadcb73ae035e9。两个必需Job均completed/success；全库829项unittest运行、40项环境跳过、789项通过；CH12数值资源143项通过；knowledge lint 0 errors / 5 warnings；结构/data检查0 errors；CH17离线模拟30项、failed=0，business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **主要限制：** 本轮只实现独立Attestation协议模块，尚未集成Round101 SQLite Witness状态转换与Etcd Floor写入成功门禁；不提供生产私钥KMS/HSM、信任注册表持久化/轮换/撤销、域外minimum revision/root anchor、独立物理/备份故障域或真实Etcd/Raft/quorum验证。签名不能防止Witness数据库及签名记录整体恢复旧快照。Production Unified schema-v2仍为唯一生产authority；Grant-aware Restore/Cutover未实现，含Grant历史的通用Restore继续fail-closed。



### 第一百零三轮任务计划：Witness Ed25519 Attestation 接入 Etcd Strict-Witness

- 背景：Round102已定义独立Witness Attestation协议，但尚未接入SQLite Witness状态转换和Etcd Floor成功门禁。
- 目标：将PREPARED、COMMITTED、ABORTED、FINALIZED四阶段签名证明与SQLite Witness状态变更置于同一事务；Etcd strict-witness逐阶段验签并在启动恢复前审核完整签名历史。
- Signer：构造器接收witness_id、attestation_key_id和进程内Ed25519 private key；三者必须同时提供。数据库只保存Signer身份、公钥SHA-256 fingerprint及trust revision，不保存private key；Signer身份固定。
- 原子性：PREPARE、COMMIT、ABORT、FINALIZE更新head/intent及其签名Envelope必须在同一BEGIN IMMEDIATE事务中提交；签名失败回滚状态。签名记录按namespace、intent、phase唯一且只追加。
- Etcd门禁：新增require_signed_witness_attestations和witness_attestation_trust_key；强制模式要求strict Witness、Signer已启用，且域外TrustKey与SQLite pinned identity完全匹配。
- 阶段验签：成功或unknown-outcome精确读回后，验证签名及intent、operation、nullable command digest、event digest、前后sequence/root、namespace和phase绑定。
- 启动审核：审核所有intent的phase序列、签名、单调witness revision，以及当前Witness head revision与最后一条Attestation revision相等；缺失、额外、乱序或不一致均fail-closed。
- 管理事件：没有Coordinator命令的信任密钥注册事件允许operation_id和command_digest_sha256为null，其余关键claims仍必须签名。
- 限制：仅本地SQLite和Etcd InMemory契约Fake；不提供KMS/HSM、生产TrustKey轮换/撤销、域外anti-rollback anchor或独立物理/备份故障域，不连接真实Etcd/Raft，不执行Restore/Cutover。
- 验收：全库Knowledge Quality CI两个必需Job通过；覆盖四阶段签名、历史审核、缺失/错误TrustKey、unsigned Witness拒绝、签名tamper和Signer不可替换。


### 第一百零三轮完成状态（2026-11-29）

- 状态：DONE；SQLite Witness四阶段签名原子持久化、Etcd逐阶段验签及启动历史审核已实现。
- 最终代码提交：feafa4ab4421cb542e67bacaffa85a8ea415bf6c。
- 最终CI：[Knowledge Quality Run 46244437063](https://github.com/rexyll/cnc-knowledge/actions/runs/46244437063)，两个必需Job均success。
- 全库834项unittest运行、40项环境跳过、794项通过；CH12数值资源143项通过；knowledge lint 0 errors / 5 warnings；结构/data检查0 errors；CH17离线模拟30项、failed=0、external_connections=NO、writes=NO。
- 安全边界：private key仅进程内注入；外部TrustKey由调用方提供；无KMS/HSM、生产TrustKey注册表轮换/撤销、域外revision/root anchor或独立物理/备份故障域。Witness数据库与签名表整体恢复旧快照时，签名不能自行检测整体回滚。
- Etcd仍为InMemory契约Fake，不代表真实Raft/quorum；Production Unified schema-v2仍为唯一生产authority；Grant-aware Restore/Cutover未实现，含Grant history的通用Restore继续fail-closed。
### 第一百零四轮任务计划：Witness 域外 Anti-Rollback Authority

- 背景：Round103签名Witness仍无法识别整个SQLite文件及签名表一起恢复旧快照。
- 目标：设计独立External Witness Anchor（EWA）和External Trust Registry，提供域外minimum checkpoint、单调anchor revision、CAS、pending transition、可信key lifecycle与启动/逐笔核对协议。
- checkpoint字段：witness/namespace identity、anchor_revision、witness_revision、head sequence/root、last attestation digest、trust revision/key fingerprint、previous checkpoint digest、pending transition。
- phase锚定：EWA Prepare → SQLite Witness phase+signature单事务 → EWA Commit → 线性一致read-back；跨库无原子事务，不得宣称原子提交。未知结果必须用同一transition ID恢复，pending不得TTL自动释放。
- 整体回滚检测：Witness revision/root/digest低于EWA即拒绝启动；Witness高于EWA视为未锚定历史并隔离；EWA pending只有与Witness目标签名Envelope精确匹配才可完成Commit。
- Trust Registry：域外初始化、双人审批、trust revision单调、旧/新key双签轮换、单向撤销；Anchor绑定适用trust revision与fingerprint。
- 故障矩阵：Witness整库旧snapshot、Etcd旧snapshot、各prepare/commit响应丢失、CAS竞争、EWA不可用/陈旧副本、key alias/rotation/revoke竞态。
- 本轮只交付架构设计；不实现生产服务、KMS/HSM或Etcd adapter，不执行Restore/Cutover。Round105再实现本地参考模型并明确其不具备物理anti-rollback保证。
- 验收：文档、根/章节计划、README、TaskHistory同步；全库Knowledge Quality CI通过；Production Unified schema-v2仍为唯一生产authority。


### 第一百零四轮完成状态（2026-11-29）

- 状态：DONE；External Witness Anchor与External Trust Registry设计冻结。
- 交付文档：provider-grant-floor-witness-external-anchor-design.md；Etcd-native atomicity design §18；CH17 README同步。
- 最终CI：[Knowledge Quality Run 46247132914](https://github.com/rexyll/cnc-knowledge/actions/runs/46247132914)，两个必需Job均success；全库834项运行、40项跳过、794项通过；CH12 143项通过；lint 0 errors / 5 warnings；结构/data 0 errors；CH17离线模拟30项、failed=0、external_connections=NO、writes=NO。
- 本轮只交付架构，不实现生产EWA/Trust Registry/KMS/HSM/Etcd adapter；生产独立故障域和RPO/RTO仍未验证。
- Production Unified schema-v2仍为唯一生产authority；未授权迁移、Grant-aware Restore、业务激活或Cutover；含Grant history的通用Restore继续fail-closed。



### 第一百零五轮任务计划：External Witness Anchor / Trust Registry 本地参考模型

- 实现scripts/spare_parts_provider_grant_floor_witness_external_anchor.py及专项测试，复用Round102签名attestation verifier。
- InMemoryExternalTrustRegistry：双审批标记的初始注册、trust revision CAS、旧/新Ed25519双签轮换、key_id不可复用、effective_anchor_revision绑定、单向撤销。
- InMemoryExternalWitnessAnchor：显式bootstrap、checkpoint digest链、anchor revision CAS、namespace pending锁、同transition精确重放、commit readback、Witness head/revision/digest/pending对账。
- phase严格顺序：PREPARED→COMMITTED→FINALIZED或PREPARED→ABORTED；拒绝乱序、跳相、同ID不同digest、旧快照、超前head和root分叉。
- 专项覆盖并发CAS、prepare/commit未知结果恢复、整库旧snapshot、rotation/revocation及审批/版本冲突。
- 明确仅为进程内volatile模型，不提供持久化、重启恢复、跨进程线性一致、生产信任身份认证或物理独立故障域；不接入真实SQLite/Etcd/Production Unified。
- 验收：专项测试和全库Knowledge Quality CI通过；不改变Restore/Cutover fail-closed边界。



### 第一百零五轮完成状态（2026-11-29）

- **状态：** DONE；External Witness Anchor / Trust Registry进程内参考模型及16项专项测试完成。
- **实现文件：** scripts/spare_parts_provider_grant_floor_witness_external_anchor.py；tests/test_spare_parts_provider_grant_floor_witness_external_anchor.py。
- **CI：** [Knowledge Quality Run 46251056949](https://github.com/rexyll/cnc-knowledge/actions/runs/46251056949)，代码head c11283b7b9482b1f518d8db7d793df465dc3eb8b，两个必需Job均success；全库850项运行、40项跳过、810项通过；CH12 143项通过；lint 0 errors / 5 warnings；结构/data 0 errors；CH17离线模拟30项、failed=0、external_connections=NO、writes=NO。
- **实现边界：** 模型为进程内volatile状态，无持久化/重启恢复、跨进程/跨主机线性一致、mTLS/RBAC或真实审批身份认证；未接入SQLite Witness、Etcd或Production Unified，不构成生产anti-rollback能力。
- **安全边界：** Production Unified schema-v2仍为唯一生产authority；不执行迁移、Restore、业务激活或Cutover；含Grant history的通用Restore继续fail-closed。


### 第一百零六轮任务计划：SQLite External Witness Anchor 持久化适配器

- 交付独立SQLite Anchor Adapter，持久化checkpoint、pending attestation envelope和transition-ID历史；不保存签名私钥。
- 每个写操作在`BEGIN IMMEDIATE`事务内重新加载状态、执行Round105状态机并提交；启用WAL与`synchronous=FULL`；启动/重开时校验checkpoint digest并重验pending签名。
- 专项测试覆盖checkpoint重启、pending重启后继续commit、commit exact replay、checkpoint载荷篡改拒绝。
- Trust Registry仍是外部注入依赖，InMemory实现不具备持久化；不宣称跨库原子性或Anchor数据库自身不可回滚。
- **状态：** IN_PROGRESS；待CI验证。生产门槛包括WAL/进程崩溃、备份恢复、独立Anchor rollback witness、多进程、磁盘/IO故障与跨存储unknown-outcome演练。


### 第一百零六轮完成状态（2026-11-29）

- **状态：** DONE（单机SQLite持久化参考实现，不是生产EWA）。6项专项测试全部通过：checkpoint重开、pending重启恢复/继续Commit、commit exact replay、checkpoint载荷篡改拒绝、SQLite backup/restore、两个Adapter实例并发Prepare精确重放。
- **CI：** [Knowledge Quality Run 46253164725](https://github.com/rexyll/cnc-knowledge/actions/runs/46253164725)，head `08a6f02a76615ecda6d85ada1cc8b31d1fa62231`，两个必需Job均success；全库856项运行、40项跳过；CH12 143项通过；lint 0 errors / 5 warnings；结构/data 0 errors；CH17离线模拟30项、failed=0、external_connections=NO、writes=NO。
- **未完成的生产资格验证：** 断电/WAL崩溃、进程kill故障注入、真实跨进程/跨主机线性一致、Anchor自身rollback的独立外部检测、磁盘满/IO故障、Trust Registry持久化与认证、KMS/HSM、mTLS/RBAC及物理独立故障域。


### 第一百零七轮任务计划：Anchor 独立单调性见证

- 新增外部Monotonicity Witness契约和Guard Wrapper，记录Anchor checkpoint及pending transition完整状态摘要。
- 每次受保护操作前比对外部单调记录；Anchor状态变化后CAS推进外部记录。Anchor提交成功但外部CAS失败/未知时，后续访问必须fail-closed，不自动猜测或回滚。
- 专项测试覆盖Anchor旧快照回滚、prepare前快照回滚、外部见证记录缺失和外部CAS故障未知结果。
- InMemory见证仅为volatile test fake；生产部署必须使用独立回滚/故障域中的持久、线性化、受认证单调CAS服务。
- **状态：** IN_PROGRESS，待CI验证。


### 第一百零七轮完成状态（2026-11-29）

- **状态：** DONE（协议参考实现与CI通过；非生产部署）。新增MonotonicityWitness契约、MonotonicityGuardedAnchor和InMemory测试fake，见证记录绑定checkpoint与pending transition状态摘要。
- **回滚验证：** Anchor commit后恢复旧快照被拒绝；恢复到prepare前的快照（checkpoint digest未变化但pending丢失）被拒绝；外部见证记录缺失被拒绝；Anchor提交后外部CAS故障导致未知结果，后续访问fail-closed。
- **CI：** [Knowledge Quality Run 46254273077](https://github.com/rexyll/cnc-knowledge/actions/runs/46254273077)，最终head `2d01333aa78105253a3bcb859f2149af5107756d`，两个必需Job均success；全库872项运行、40项跳过；lint 0 errors / 5 warnings；结构/data 0 errors；CH17离线模拟30项、failed=0。
- **限制：** InMemory见证不持久且不是生产独立故障域；生产服务的durable linearizable CAS、防回滚、防删除、鉴权审计尚未实现；跨Anchor/见证无原子事务，未知结果保持fail-closed。



### 第一百零八轮：独立单调见证远程服务生产级协议

- **背景：** Round107的MonotonicityWitness仅有接口和volatile内存fake；生产需要一个位于Anchor/Witness之外、独立管理和恢复的远程单调CAS服务。
- **协议：** 新增provider-grant-floor-witness-monotonicity-service-protocol.md，定义按(witness_id, namespace_id)分区的不可变记录链、RFC8785 JCS与domain-separated digest、线性一致GetHead/Initialize/AdvanceCAS/GetRequest/Audit API、quorum事务、幂等request_id及lost-response恢复。
- **身份与权限：** 定义mTLS workload身份、SAN/EKU/证书撤销校验、deny-by-default RBAC/ABAC、namespace级授权、双人审批、break-glass审计，以及服务签名密钥KMS/HSM和双签轮换要求。
- **HA/灾备：** 定义3/5节点多数派边界、无quorum fail-closed、隔离恢复、不可变备份、外部高水位根和服务epoch防回滚；RPO/RTO保持UNKNOWN，不能将本地备份视为单调根。
- **选型：** 对Etcd、独立云托管服务、硬件信任根进行条件式比较；建议Etcd作为首个参考候选，但必须独立账号/运维/备份域，并另设外部高水位根。
- **故障矩阵：** 定义MW-01至MW-35，覆盖quorum、分区、CAS竞争、幂等、响应丢失、Anchor回滚、服务备份回滚、mTLS/RBAC、密钥轮换、审计、磁盘故障和恢复。
- **限制：** 本轮只有协议设计，未实现远程服务、客户端adapter、真实PKI/RBAC、KMS/HSM、硬件根、多区集群或故障注入；未声明生产可用性/RPO/RTO。Production Unified schema-v2仍为唯一生产authority，不执行迁移、Restore、激活或Cutover。
- **最终验证：** [Knowledge Quality Run 46255927941](https://github.com/rexyll/cnc-knowledge/actions/runs/46255927941) 两个必需Job均success；全库872项unittest运行、40项环境跳过；CH12数值资源测试通过；CH17离线模拟30项、failed=0、external_connections=NO、writes=NO；knowledge lint 0 errors；结构/data检查0 errors。
- **状态：** DONE（2026-11-29；协议设计文档及main Knowledge Quality CI通过；远程服务与生产认证尚未实现）。


### 第一百零九轮任务计划：独立单调见证服务本地契约参考实现

- 基于Round108远程服务协议，新增仅供测试的进程内服务端模型，补齐Round107最小Witness接口未覆盖的request_id、GetRequest、签名receipt、append-only audit及服务epoch。
- 服务API：显式Initialize(expected_absent)、线性化GetHead、AdvanceCAS(expected_sequence, expected_record_digest, next_state, request_id)、GetRequest、AuditRange。CAS必须在单个临界区内原子追加记录、幂等结果和receipt；sequence由服务端生成。
- 数据模型：按(witness_id, namespace_id)分区；JCS + domain-separated digest；record链、完整pending tuple、service epoch、policy/trust revision及签名key ID。严格拒绝重复JSON key、未知字段、非法identity、bool/float整数、非规范digest和partial pending tuple。
- 幂等：相同request_id及相同canonical request返回原receipt；相同request_id不同内容返回IDEMPOTENCY_KEY_REUSE且不修改head。提交后响应丢失通过GetRequest精确恢复；未提交则只允许原请求原ID重试。
- Receipt：Ed25519内存测试签名；绑定service/epoch/namespace/request digest、前后sequence与record digest、commit index、policy/trust revision及key_id。验签公钥必须由调用方固定配置。
- 故障注入：提交前拒绝、提交后丢失响应、服务不可用；测试不得模拟为生产quorum或真实网络。
- 并发：同一expected head的N路AdvanceCAS最多一个成功；GetHead/GetRequest/AuditRange受一致性锁保护；跨namespace独立。
- **限制：** 进程内volatile test fake；不提供远程API、真实PKI/mTLS/RBAC、KMS/HSM、Etcd/Raft/quorum、持久化、独立高水位根或生产资格。不得连接Production Unified/真实业务。
- **安全边界：** Production Unified schema-v2仍为唯一生产authority；不执行迁移、Restore、激活或Cutover；含Grant history的通用Restore保持fail-closed。
- **状态：** PLANNED（Round109；待实现和Knowledge Quality CI验证）。


**Round109实施进度：** 已创建本地服务参考模型、专项测试和实现边界文档。当前已实现Initialize/GetHead/AdvanceCAS/GetRequest/AuditRange、Ed25519签名回执、请求幂等、故障注入和审计验证；待最新CI确认并继续加强严格输入/receipt校验。仅进程内volatile fake，不是生产服务。**状态：IN PROGRESS。**


**CI验收更新：** 最新提交 `5cf26ab0910dc6a17206b6de37f2fcf74db0a5cf` 的Knowledge Quality run `46258604499` 两个必需Job通过；888项unit tests运行、40项环境跳过。模型覆盖完整pending tuple、固定服务key身份、记录链/审计链完整性和并发单赢家。**状态仍为IN PROGRESS**，后续需完成Round107接口适配和Guarded Anchor故障语义联测。


**Round109接口适配验收：** 已新增服务到Round107 `MonotonicityWitness` 的适配器，显式维护服务记录摘要与旧协议摘要映射，服务端CAS比较仍使用服务摘要。Guarded Anchor联测覆盖prepare/commit、提交前失败后原request_id重试、提交后响应丢失精确恢复、服务不可用fail-closed。最新CI run `46259289180` 两个必需Job成功；全库905项运行、40项环境跳过；CH12资源测试143项通过。**状态：IN PROGRESS**；后续审查跨适配器实例、重启与并发CAS边界。


**多适配器验证：** 已覆盖两个独立适配器实例共享服务、无本地映射时从service head重建摘要映射，以及同一旧head并发CAS单赢家。适配器在进程内缓存未知请求的原request_id；GetRequest确认未提交时使用原ID和原请求重试。该缓存不跨进程重启。最新CI run `46259766192` 两个必需Job通过；全库908项运行、40项环境跳过。**状态：IN PROGRESS。** 后续重点是把客户端请求journal持久化设计与服务端volatile限制分离说明，并完成最终边界审查。


### Round109结项

**状态：DONE。** 本地服务模型、Round107接口适配器、签名receipt、严格checkpoint/pending状态、append-only record/audit链、CAS并发单赢家、提交前精确重试、提交后未知结果恢复及多适配器digest映射均已实现。最终 [Knowledge Quality run 46259935065](https://github.com/rexyll/cnc-knowledge/actions/runs/46259935065) 两个必需Job通过；全库908项运行、40项环境跳过。生产差距仍明确：服务无持久化/真实quorum，客户端未决request_id缓存不跨进程重启。

### Round110计划：客户端Durable Request Journal本地参考模型

- 以独立SQLite journal保存发送前的canonical request、request_id、request digest、expected head和请求状态；先落盘再发送。
- 重启后扫描PENDING/OUTCOME_UNKNOWN，使用原request_id查询GetRequest；若服务明确未提交，仅重发原request；未知或不可用则保持fail-closed。
- 覆盖进程崩溃、响应丢失、journal篡改、request_id复用、签名/epoch变化、并发恢复。
- 仅本地测试模型，不保存密钥，不连接生产服务，不把普通本地SQLite称为独立防回滚authority。
- **状态：PLANNED。**


**Round110实施进度：** 已新增SQLite客户端请求journal模块、专项测试和实现边界文档。支持canonical request持久化、request digest兼容、append-only事件状态、OUTCOME_UNKNOWN、服务明确未提交后的原ID重试授权、重启恢复和完整性校验。最新代码提交 `8b8700dbe6fd878d54086691dbe90b12d2438cb2` 两个必需CI Job均通过；全库919项运行、40项环境跳过；CH12资源Job成功。当前尚未集成到Round109 adapter发送流程；不将本地SQLite描述为独立防回滚authority。**状态：IN PROGRESS。**


**Round110实施进度：** 已新增SQLite durable request journal模块及专项测试，具备发送前持久化、canonical request digest、request_id幂等/复用拒绝、PENDING/OUTCOME_UNKNOWN/COMMITTED/REJECTED状态、append-only事件hash chain、精确重试授权、重启后恢复、不可变触发器及篡改检测。Round109 adapter request-id惰性分配已修复并有回归断言。参考模型文档已新增。最新CI `46260863461` 两个必需Job成功；全库918项运行、40项环境跳过；CH12 143项通过。**状态：IN PROGRESS**；下一步实现journal-service coordinator，完成GetRequest恢复、固定trust receipt验签、原request_id重试与进程崩溃联测。


**Round110端到端集成更新：** 新增DurableWitnessClient coordinator，连接SQLite journal与Round109服务fake；流程先落盘、再发送，未知结果先GetRequest，明确未提交才原ID原payload重试；回执验签绑定service ID/epoch/key ID/public key及trust/policy revision。信任校验失败时状态保持OUTCOME_UNKNOWN。Round109 MonotonicityWitness适配器同时支持可选journal。最新CI `46261609378` 两个必需Job成功，全库925项运行、40项环境跳过，CH12 143项通过。**状态：IN PROGRESS**，下一步做journal损坏、trust/key轮换和适配器重启一致性测试。


**Round110 adapter重启恢复：** 可选journal adapter现执行GetRequest-first，服务查明原请求已提交时先验签并恢复，不会盲目重新发送；只有GetRequest明确未找到才使用journal内原ID和原payload调用。新增journal reopen + commit-response-lost + original-ID reuse测试。最新CI `46262085892` 两个必需Job成功，全库926项运行、40项环境跳过，CH12 143项通过。**状态：IN PROGRESS**，下一步覆盖journal事件链删除/重排、trust/key轮换及并发恢复。


**Round110并发恢复修复：** 两个独立客户端连接并发恢复同一OUTCOME_UNKNOWN请求时，若另一客户端已提交，当前客户端重新读取journal并接受已验证的COMMITTED/REJECTED终态，不再重复授权或发送。新增初始事件删除检测和trust_revision mismatch fail-closed测试；adapter journal在重启后可通过请求意图定位原request_id并恢复Initialize/AdvanceCAS。最新CI `46262626337` 两个必需Job通过，全库934项运行、40项环境跳过，CH12资源Job成功。**状态：IN PROGRESS**，继续进行最终安全边界和跨实例测试。


**Round110恢复与信任边界测试更新：** 已覆盖AdvanceCAS提交后响应丢失的journal重启恢复、签名key轮换后的旧trust拒绝/新trust恢复；Round109 adapter的journal模式也可在重启后定位原AdvanceCAS，校验历史协议digest并GetRequest-first恢复。最新CI run `46263008402` 两个必需Job通过；全库936项运行、40项环境跳过；CH12资源测试143项通过。**状态仍为IN PROGRESS**，待最终状态机和生产边界审查。


### Round110结项与Round111计划

**Round110：DONE（2026-11-29）。** Durable Request Journal、DurableWitnessClient、Round109 adapter journal集成、GetRequest-first恢复、Initialize/AdvanceCAS跨重启恢复、固定trust验签、key rotation、trust/policy revision校验、并发恢复、journal篡改检测及service-epoch-fenced recovery均已完成。服务身份/epoch作为原子前置条件覆盖GetRequest、Initialize、AdvanceCAS、GetHead和GetRecord，避免新epoch的空请求缓存被误判为旧epoch未提交。最终 [Knowledge Quality run 46263869417](https://github.com/rexyll/cnc-knowledge/actions/runs/46263869417) 两个必需Job通过；938项运行、40项环境跳过；CH12数值资源测试143项通过；knowledge lint 0 errors。

**Round111计划：独立单调见证服务生产就绪架构与威胁模型。** 对比Etcd/Raft/托管一致性存储；设计独立故障域、quorum、PKI/mTLS、RBAC/ABAC、KMS/HSM、独立高水位、审计、备份灾备、SLO/RPO/RTO；交付ADR、威胁模型、故障矩阵和生产验收标准。只做设计与离线验证，不部署或接入生产。


**Round110服务epoch边界加固验收：** DurableWitnessClient与Round107 adapter对GetRequest及Initialize/AdvanceCAS重放显式携带固定service ID/epoch；参考服务在同一锁区间内、幂等结果查询/重放/写入之前检查服务身份与epoch precondition，GetHead/GetRecord也受相同代际约束。新增测试覆盖旧epoch已提交但响应丢失后替换成空状态新epoch实例，旧客户端仍保持OUTCOME_UNKNOWN且不跨epoch重放；错误固定epoch在首发前被拒绝且无服务端写入。最终 [Knowledge Quality run 46263869417](https://github.com/rexyll/cnc-knowledge/actions/runs/46263869417) 两个必需Job通过；938项运行、40项环境跳过；CH12 143项通过。**状态：DONE（作为Round110最后一项验收）。** fake epoch不是持久单调信任根；生产远程服务必须在认证API和服务端原子操作内强制epoch precondition。


**Round110 service epoch fence：** 对所有客户端读/写/重试传入固定service_id和service_epoch；服务端在同一锁区间、查询幂等结果和写入前校验，防止将新服务代际的空request cache误当成旧代际未提交证明。旧epoch提交后响应丢失、替换新epoch后的恢复和错误epoch首发均有测试。最新CI run `46263869417` 两个必需Job通过；938项运行、40项环境跳过；CH12 143项通过。Round110结项保持DONE，生产epoch仍需独立防回滚信任根。


## Round111：独立单调见证服务生产就绪架构与威胁模型

- **目标：** 整合Round104 EWA、Round107 Guarded Anchor、Round108服务协议、Round109服务参考模型和Round110 durable client，形成生产部署前可审查架构。
- **ADR：** 对比etcd/Raft、Spanner、DynamoDB和Azure Cosmos DB；明确线性化读、事务CAS、请求幂等、独立故障域、service epoch/high-water、receipt/HSM事务边界。独立etcd/Raft仍只是第一参考适配候选，不构成生产选型或部署授权。
- **信任边界：** 分离Business/Anchor/Witness API/Root quorum/immutable archive/Root Continuity Anchor/client/offline recovery；明确独立管理员、凭据、备份、KMS/HSM和Root-of-roots终端信任边界。
- **严格提交协议：** 生产严格模式由独立Root决定namespace commit顺序与request终态。客户端先持久化请求，再执行Root PrepareRequest、归档PutIfAbsent及精确版本/摘要读回、Root BindEnvelope、Root CommitCAS。Root提交后必须同步写入独立Root Continuity Anchor；只有Root commit与连续性锚定均可权威读回，才允许返回COMMITTED。Witness DB仅是按Root提交envelope重建的projection。
- **恢复语义：** PREPARED/ENVELOPE_BOUND只允许同一request_id和原canonical payload继续；ROOT_COMMITTED_PENDING_CONTINUITY保持OUTCOME_UNKNOWN、不确认成功；COMMITTED按原envelope幂等重建projection；新epoch的NOT_FOUND绝不能证明旧epoch未提交。签名candidate、归档对象存在和projection写入均不单独等于提交。
- **本地参考模型进展：** 新增`scripts/spare_parts_provider_grant_floor_witness_root_commit_reference.py`，使用本地SQLite Root authority、独立SQLite Continuity fake、内容寻址文件归档及可重建projection；实现PrepareRequest、BindEnvelope、CommitCAS、连续性按Root位置连续追加、epoch fencing、Root/anchor链验证、预提交ABORTED tombstone及6个可注入崩溃点。新增`tests/test_spare_parts_provider_grant_floor_witness_root_commit_reference.py`，覆盖重启恢复、幂等、ID复用、同head CAS单赢家、归档篡改、continuity gap、投影滞后、epoch替换、Root回滚及abort等14项专项测试（以CI最终结果为准）。
- **实现边界文档：** `provider-grant-floor-witness-root-commit-reference-model.md`。明确本地文件仍在同一主机/权限/备份域，SQLite锁不是分布式共识，continuity fake不是WORM，candidate receipt未签名，未集成Round110远程client journal；因此不构成生产Root/Root-of-roots。
- **资源：** ASSET-000093（32项威胁/故障矩阵）、ASSET-000094（33项生产验收门禁）、ASSET-000095（32项同步Root提交崩溃窗口矩阵）、ASSET-000096（本地参考模型边界文档）。前三份矩阵全部保持PROPOSED_NOT_APPROVED / NOT_RUN。
- **风险：** R111-09跨故障域Root提交/崩溃恢复为BLOCKING；R111-10 Root-of-roots连续性与终端信任锚为BLOCKING。G1-03覆盖Prepare/Archive/Bind/Root CAS全窗口，G1-04覆盖Root自身回滚与终端连续性锚定。
- **验证：** 最终 [Knowledge Quality run 46268102235](https://github.com/rexyll/cnc-knowledge/actions/runs/46268102235) 两个必需Job均success；全库952项unit tests运行（40项环境skip）；CH12数值资源测试143项通过；knowledge lint 0 errors / 5 warnings；CH17离线模拟30项、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。POC本地测试通过不改变ASSET-000093/094/095正式场景的PROPOSED_NOT_APPROVED / NOT_RUN状态。
- **限制：** 不创建云资源、不配置PKI/KMS/HSM、不部署etcd或其他服务、不接生产、不执行迁移/Restore/激活/Cutover。本地Root/Continuity仍共享同机/用户/备份权限，不是独立故障域或分布式共识。
- **状态：** IN PROGRESS（本地协议参考模型与全库CI验证完成；下一步继续与Round110 durable client接口集成、设计Root日志/continuity异步积压恢复并完成Root Continuity真实独立性设计评审）。


### Round111 durable client adapter integration

- **Implementation:** added `scripts/spare_parts_provider_grant_floor_witness_root_durable_client.py` and `tests/test_spare_parts_provider_grant_floor_witness_root_durable_client.py`.
- **Protocol compatibility:** Round110 journal remains Witness Service v1. Round111 uses a separate Root request format/digest because Root additionally binds service ID/epoch/cluster, namespace generation, expected head and key/trust/policy revisions. The shared Root helper constructs the exact canonical bytes consumed by both Root and its client journal.
- **Recovery:** persist-before-send; GetRequest-first; existing requests resume by original ID; only same-generation authoritative absence enables exact same-ID retry; COMMITTED requires Root/Continuity evidence read-back and verified chain.
- **Coverage:** six Root crash points, client journal reopen, generation fencing, transport unknown, terminal CAS conflict, concurrent clients and event-chain tamper detection.
- **Resources:** ASSET-000097, `resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-durable-client-integration.md`.
- **Status:** implementation added; Knowledge Quality CI for the latest main head is pending. No production endpoint or external network was contacted. R111-09 / R111-10 remain BLOCKING and formal matrix assets remain PROPOSED_NOT_APPROVED / NOT_RUN.


### Round111 durable client adapter integration — CI accepted (2026-11-29)

- **Implementation:** `scripts/spare_parts_provider_grant_floor_witness_root_durable_client.py` and `tests/test_spare_parts_provider_grant_floor_witness_root_durable_client.py`; shared canonical Root request builder/digest in `spare_parts_provider_grant_floor_witness_root_commit_reference.py`.
- **Protocol compatibility:** Round110 Witness Service v1 journal is unchanged. Round111 has a dedicated journal format and Root digest binding service ID/epoch/cluster, namespace generation, expected head, key ID, trust and policy revisions. Client bytes are compared exactly with the Root's immutable request.
- **Recovery:** persist-before-send; GetRequest-first; existing request resumes with original request ID; only authoritative same-generation absence allows exact same-ID retry; COMMITTED requires Root and exact Continuity evidence verification.
- **Concurrency:** duplicate clients, Root CAS, archive binding, continuity append, projection replay and client terminal transitions are idempotent only for the same immutable request/evidence. A different envelope reference is rejected; ABORTED tombstones do not revert.
- **Tests:** final [Knowledge Quality run 46269488349](https://github.com/rexyll/cnc-knowledge/actions/runs/46269488349) — both required jobs success; 962 repository tests passed (40 environment skips), CH12 143 passed, lint/structure 0 errors; CH17 offline fixture simulation 30 scenarios / 0 failures, no external connections and no business writes.
- **Resources:** ASSET-000097, `resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-durable-client-integration.md`.
- **Next:** ordered Root commit / Continuity backlog reconciliation with bounded batches and interruption recovery.
- **Status:** local client integration complete for the reference-model contract; Round111 remains IN PROGRESS. R111-09/R111-10 remain BLOCKING; formal matrices remain PROPOSED_NOT_APPROVED / NOT_RUN. No production network or external service was contacted.


### Round111 Root Continuity backlog reconciliation

- **Implementation:** added `RootContinuityReconciler` and `RootContinuityBatchResult` in `scripts/spare_parts_provider_grant_floor_witness_root_commit_reference.py`; Root exposes bounded `list_commit_proofs(after_position, limit)`.
- **Cursor:** the Anchor's durable `head_position` is the sole resume cursor; no second work queue/cursor is introduced. Each run verifies Root and Anchor chains before and after a bounded batch.
- **Ordering/idempotency:** process strictly increasing Root positions. Anchor append replay requires exact position, commit ID, commit digest and Root predecessor digest; an occupied position with different evidence is an integrity failure. Concurrent local workers may confirm only an exact pre-existing entry.
- **Recovery:** each Anchor append is durable. A mid-batch process interruption resumes after the current Anchor head; missing predecessor, tamper and stale Root restore remain fail-closed.
- **Coverage:** added `tests/test_spare_parts_provider_grant_floor_witness_root_continuity_reconciler.py` for 2/2/1 bounded drain, empty backlog, interruption/restart, limits, out-of-order append, exact replay, two workers, Root/Anchor tamper and stale Root snapshot.
- **Resource:** ASSET-000098, `resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-continuity-reconciler.md`.
- **Status:** implementation/tests added; latest main-head CI pending. Local fake only. R111-09 / R111-10 remain BLOCKING; formal matrices remain PROPOSED_NOT_APPROVED / NOT_RUN.


### Round111 Root Continuity backlog reconciler — CI accepted (2026-11-29)

- **Implementation:** bounded `RootContinuityReconciler.run_once(batch_size)`, `RootContinuityBatchResult`, and Root proof slicing API `list_commit_proofs(after_position, limit)`.
- **Resume cursor:** the durable Anchor `head_position` is the only cursor. Every committed append remains durable; a restarted worker resumes after the current Anchor head.
- **Safety:** strict increasing Root position; exact replay requires matching position, commit ID, commit digest and Root predecessor digest. Missing predecessor, different evidence, tampered Root/Anchor chain or stale Root restore fail closed.
- **Concurrency:** two independently opened local workers converge through transactional Anchor appends and exact-entry confirmation.
- **Tests:** 11 dedicated test methods; includes 2/2/1 bounded drain, empty backlog, interrupted batch restart, bounds, out-of-order rejection, exact replay, concurrent workers and tamper/restore checks.
- **Final CI:** [Knowledge Quality run 46274596897](https://github.com/rexyll/cnc-knowledge/actions/runs/46274596897) — both required jobs success; 973 repository tests passed (40 environment skips), CH12 143 passed, lint/structure 0 errors, CH17 30 offline scenarios / 0 failed / no external connections / no writes.
- **Resource:** ASSET-000098, `resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-continuity-reconciler.md`.
- **Boundary:** local synthetic model only; no distributed lock, scheduler, remote service, WORM, KMS/HSM or Root-of-roots. R111-09/R111-10 remain BLOCKING; formal matrices remain PROPOSED_NOT_APPROVED / NOT_RUN.


### Round111 Root Continuity 运维观测与失败分类（本轮）

- **目标：** 为有界reconciler补齐只读积压预检、明确失败分级与安全暂停/恢复行为；不引入后台调度、自动重试或未批准阈值。
- **实现：** RootContinuityReconciler.inspect_backlog()返回经完整Root/Anchor链验证的Root/Anchor high-water、pending count、首个未锚定position和VERIFIED_DRAINED/VERIFIED_BACKLOG状态；批次结果增加状态和下一待处理position。新增typed integrity exceptions与classify_root_continuity_failure()，所有类别均禁止自动重试并给出操作动作。
- **约束：** Root当前没有可信commit timestamp，不能从文件时间/客户端时间推算backlog age；仅暴露position backlog。生产batch阈值、并发、告警、SLO需在独立运维评审后确定。
- **测试：** 专项测试扩展至14个方法，覆盖只读检查不写Anchor、pending→drained状态、失败类型与自动重试禁用、具体Root/Anchor错误类型。
- **资源：** ASSET-000099，resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-continuity-operations-observability.md。
- **状态：** 实现与测试已准备，等待最新main-head Knowledge Quality CI；R111-09/R111-10继续BLOCKING，ASSET-000093～000095保持PROPOSED_NOT_APPROVED / NOT_RUN。


### Round111 Root Continuity 运维观测与失败分类 — 最终CI验收（2026-11-29）

- **修复记录：** 首轮Knowledge Quality run 46275862593发现分类测试漏导入RootGenerationMismatch；保留失败记录，已由commit 1a0aad2e补齐import。
- **最终提交：** `1a0aad2e2e28f594bc5202706e74d8bc2881c785`；[Knowledge Quality run 46276043088](https://github.com/rexyll/cnc-knowledge/actions/runs/46276043088)两个必需Job均success。
- **验收：** 全库976项测试通过、40项环境skip；CH12 143项通过；知识库strict lint 0 errors（202 Markdown files、661 internal links）；CH17离线模拟30项、0失败、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **交付：** 只读backlog inspection、verified state/position telemetry、typed failure classification、无自动重试、14项专项测试；ASSET-000099。
- **边界：** 本地参考模型CI通过不等于跨主机/分布式生产验收。R111-09/R111-10继续BLOCKING，ASSET-000093/000094/000095继续PROPOSED_NOT_APPROVED / NOT_RUN。


### Round111 Root Commit可信时间证明协议（ADR-111-002，本轮）

- **目标：** 为Root commit提供可独立验签、可保留并可计算误差区间的时间证据；不让TSA墙钟取代Root单调提交顺序。
- **拟定协议：** 两阶段RFC 3161证据。Root CommitCAS前，对精确canonical request + envelope digest做intent timestamp；Root CommitCAS后，对最终root_position + commit_id + predecessor digest + commit_digest做post-commit timestamp。Root commit core绑定intent proof digest；post token不回写已计算commit_digest，改由time-evidence bundle digest进入Continuity Anchor entry。
- **恢复与ACK：** Time Authority须实现持久GetTimestampRequest，原request ID/nonce返回原始token字节；unknown response不可另造nonce。post token不可得时保持ROOT_COMMITTED_PENDING_TIME_PROOF，不追加Anchor、不重复Root CommitCAS、不确认COMMITTED。
- **时间区间：** commit time只报告`[intent.genTime - intent.accuracy, commit.genTime + commit.accuracy]`。只有当前监控时钟也有有界不确定度时才计算age interval；重叠阈值状态为INDETERMINATE。
- **资源：** ADR/正文见`provider-grant-floor-witness-root-commit-time-attestation-adr.md`；资源说明ASSET-000100；16项故障矩阵ASSET-000101。
- **状态：** PROPOSED / NOT_APPROVED；TSA vendor/UTC source/accuracy policy/多TSA门槛/serial防回滚/独立管理域均未选定；无本地实现或实时TSA调用。R111-11为strict time-attested profile与age-SLO的BLOCKING风险，R111-03/09/10保持BLOCKING。


### Round111 Root Commit可信时间证明 ADR-111-002 — 文档CI验收（2026-11-29）

- **提交：** `d868ee655c02c31de97e205ef97037b87f35a42e`；[Knowledge Quality run 46277392974](https://github.com/rexyll/cnc-knowledge/actions/runs/46277392974)两个必需Job success。
- **验证：** 全库976项测试通过、40项环境skip；CH12 143项通过；strict knowledge validation 0 errors（204 Markdown、665内部链接）；CH17离线模拟30项、0失败、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **范围：** CI验证ADR、资源矩阵、任务计划、索引和README的仓库结构/链接质量，不验证TSA真实时钟、证书链、Token生成或分布式Root/Anchor。
- **状态：** ADR-111-002与ASSET-000100/000101仍PROPOSED / NOT_APPROVED；16项故障矩阵仍PROPOSED_NOT_APPROVED / NOT_RUN。R111-11对strict time-attested profile和age-based SLO继续BLOCKING。


### Round111 Time Authority接口契约与耐久恢复语义（ADR-111-003）

- **目标：** 将ADR-111-002的时间证明要求拆解为供应商无关的TA API和可验证恢复契约，识别RFC 3161原生能力与项目额外要求的边界。
- **范围：** 定义ReserveTimeRequest、BeginSubmission、GetTimeRequest、GetTimeEvidence；绑定authority ID/epoch、Root service generation、phase、原始DER、nonce、request digest及固定policy/provider profile。
- **能力分级：** C1上游原生幂等键；C2按客户端预选稳定ID的耐久操作查询；C3普通RFC 3161 request/response。C3在SUBMISSION_UNKNOWN后不得自动重发；初次响应里一次性返回的poll handle若不能按稳定ID恢复，不满足C2。
- **状态/恢复：** RESERVED必须先持久化；BeginSubmission在发送前持久化SUBMISSION_UNKNOWN；只有权威同代NotAccepted可支持首次/精确重试；TOKEN_DURABLE必须先保存和精确读回原DER；post-token未知时保持ROOT_COMMITTED_PENDING_TIME_PROOF。
- **标准边界：** RFC 3161要求serial对每个token唯一且跨崩溃保持，但不要求数值单调；nonce只用于请求/响应匹配；Accuracy是可选字段，缺失时可由版本化TSA policy等其他渠道限定。RFC 5816补充ESSCertIDv2，RFC 8915不是commit专属时间戳。
- **交付：** provider-grant-floor-witness-time-authority-interface-contract.md；ASSET-000102及provider-grant-floor-witness-time-authority-interface-contract-v1.csv（27项提案场景）。
- **验收标准：** 不将本地journal幂等冒充上游签发幂等；未知结果不产生第二个token；NotFound必须同代、权威、一致；原DER可精确恢复；签名/nonce/imprint/policy/accuracy/serial/归档和Root/Anchor绑定均有验收证据。
- **边界：** 不选TSA/UTC来源/精度阈值或多TSA门槛；不实现TA，不连接网络或生产服务；所有矩阵保持PROPOSED_NOT_APPROVED / NOT_RUN。
- **状态：** DONE（设计文档与矩阵已完成；不表示接口实现或生产批准）。R111-11仍BLOCKING，ADR-111-002/003仍PROPOSED / NOT APPROVED。


### Round111 Time Authority接口契约与耐久恢复语义 — 仓库CI最终验收（2026-11-29）

- **提交：** `b137b6825544053584abb7dbdd4b1253805103d9`；[Knowledge Quality run 46279076967](https://github.com/rexyll/cnc-knowledge/actions/runs/46279076967)两个必需Job均completed/success。
- **验收：** 全库976项测试运行、40项环境skip；CH12数值资源143项通过；strict knowledge lint 0 errors（205 Markdown、673 internal links）；CH17离线模拟30项/0失败，无外部连接、无业务写入。
- **边界：** 仅仓库质量与本地合成检查；未调用真实TSA、未验证provider C1/C2能力、远端原token恢复、可信UTC或生产Root/Anchor。ASSET-000102仍PROPOSED_NOT_APPROVED / NOT_RUN；ADR-111-003仍PROPOSED / NOT APPROVED；R111-11继续BLOCKING。


### Round111-TAI-01 — Time Authority本地耐久状态机与Provider能力参考模型（计划）

- **目标：** 将ADR-111-003的TA接口与C1/C2/C3恢复语义转化为可崩溃注入、可并发测试的离线参考模型，验证状态机没有重复签发假设、错误NotFound授权或丢失原始Token字节的恢复漏洞。
- **工作范围：** SQLite本地Time Authority ledger；固定authority ID/epoch/cluster、Root generation、phase、policy/provider profile revision、provider epoch和provider capability；ReserveTimeRequest、BeginSubmission、GetTimeRequest、GetTimeEvidence；append-only事件链和request摘要检查；原始TSQ/token bytes内容寻址本地归档及精确读回；合成C1原生幂等provider、C2稳定ID查询provider、C3 raw RFC3161能力provider；注入响应丢失、提交前后崩溃、Token归档失败、并发调用、Provider能力降级、provider epoch变化、账本回滚/篡改和authority epoch变化。
- **关键约束：** C1/C2 fake只能证明被模拟的接口契约；C3在SUBMISSION_UNKNOWN后必须保持OUTCOME_UNKNOWN，禁止自动重发；相同nonce不构成幂等；provider/authority/policy变化不得用于恢复旧请求；只有精确原始token bytes落盘并读回后才能进入TOKEN_DURABLE。
- **交付物：** `scripts/spare_parts_provider_grant_floor_witness_time_authority_reference.py`、专项测试、`provider-grant-floor-witness-time-authority-reference-model.md`、ASSET-000103及对应资源索引。
- **验收标准：** 覆盖并发唯一提交、同ID同摘要幂等、同ID异摘要冲突、C1/C2 exact recovery、C3 lost response fail-closed、RESERVED与SUBMISSION_UNKNOWN崩溃窗口、token归档原字节验证、epoch/policy/provider capability fencing、Token行元数据与事件链head绑定、事件链完整性/删除检测；全库Knowledge Quality两必需Job通过。
- **限制：** 仅本机SQLite/文件/合成provider，不生成可被误认为真实TSA签发的RFC 3161 Token，不实现真实ASN.1/CMS/X.509密码学验证，不接互联网/外部TSA，不部署服务，不创建密钥/证书/HSM/KMS，不接生产Root/Anchor。不得将本地fake描述为远端C1/C2能力已被证明。
- **状态：** DONE（本地参考模型与合成测试范围）；[Knowledge Quality run 46280507605](https://github.com/rexyll/cnc-knowledge/actions/runs/46280507605)通过，32项专项测试全部通过。此DONE不代表真实TSA供应商、PKI/UTC、跨主机或生产Root/Anchor验收；ADR-111-002/003仍PROPOSED / NOT APPROVED，R111-11仍BLOCKING。

- **第二轮安全加固：** provider capability与provider epoch进入不可变request digest；C1未决请求不得切换为C2/C3，provider epoch/profile revision不匹配时fail-closed；C3无稳定远端操作句柄时不得填充虚构operation ref；TOKEN_DURABLE行的token digest/archive ref/provider operation ref必须与事件链head绑定。


### Round111-TAI-01 本地合成测试最终验收（2026-11-29）

- 实现提交 `cdec7fd506df57de0bbc76f9d4a992c174771ecc`；CI [Run 46280507605](https://github.com/rexyll/cnc-knowledge/actions/runs/46280507605)两个必需Job均success。
- 全库1008项测试运行、40项环境skip；32项TAI专项测试全部通过；CH12 143项通过；strict lint 0 errors，CH17离线模拟30项/0失败。
- ASSET-000103全部32项标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **边界：** 只验收本地合成参考模型；不验证真实TSA、C1/C2远端承诺、RFC3161密码学、可信UTC、独立故障域或生产Root/Anchor。R111-11继续BLOCKING。


### Round111-TAI-02 — Time Authority生产部署架构与Provider准入

- **目标：** 将ADR-111-003和TAI-01本地模型转化为可供安全、法务、架构、运维和采购共同审查的生产部署蓝图与Provider准入框架。
- **范围：** 定义Root/Continuity、TA Orchestration、TSA/TSU、Evidence Archive、Independent Epoch Witness、Security/Audit六个独立职责域；对比外部托管TSA/QTSP、自建TSA/TSU和云KMS/HSM签名服务；规定C1/C2/C3准入、NotAccepted证明、UTC/Accuracy、serial、签名密钥/HSM、证书/撤销、Trusted List、证据归档、HA/DR、split-brain和运营监控。
- **标准/法域：** RFC 3161协议、ETSI TSP运营政策/Token profile、eIDAS EU-qualified可选profile、NIST密钥管理和CMVP证书状态分开审查；不得把草案、模块In-Process状态或厂商品牌宣传视为已批准标准/已验证模块/qualified服务。
- **交付物：** ADR-111-004正文；PA-001～PA-035供应商尽调问卷（ASSET-000104）；ARCH-001～ARCH-040生产验收矩阵（ASSET-000105）；来源SRC-000416～SRC-000428；知识实体KNOW-000062。
- **验收标准：** 架构明确provider、Root、TA、Archive、epoch witness的权限与故障域；strict profile只接受经真实供应商故障注入验证的C1/C2；C3未知结果不重发；合规/密码模块/法律资格声明按具体服务、模块版本、法域和时间点核验；未批准项保持PROPOSED_NOT_APPROVED / NOT_RUN。
- **限制：** 不选TSA供应商、法域、算法套件、HSM型号、Accuracy阈值、SLA、QPS、RPO/RTO或保留期限；不采购、创建云资源、证书或密钥，不调用真实TSA，不部署服务，不接生产Root/Anchor。
- **状态：** DONE（仅provider-neutral生产架构与准入设计）；Provider评估/选型、采购、真实POC和生产部署由后续TAI-03/独立批准任务完成。ADR-111-002/003/004仍PROPOSED / NOT APPROVED，R111-11继续BLOCKING。


### Round111-TAI-02 文档与知识库质量CI最终验收（2026-11-29）

- **实现提交：** `faacada4a1e001d611252d768a13577e68c33b0a`。
- **CI：** [Knowledge Quality run 46282207458](https://github.com/rexyll/cnc-knowledge/actions/runs/46282207458) completed/success；Knowledge structure and data quality与CH12 numerical resource tests两个必需Job均success。
- **验收：** 全库1008项测试运行、40项环境skip；CH12数值资源143项通过；strict knowledge lint 0 errors、5项既有非阻断warning；知识结构检查207 Markdown files、683 internal links、0 errors；CH17离线模拟30项、0失败、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **资源登记：** KNOW-000062、SRC-000416～SRC-000428、ASSET-000104（PA-001～PA-035）、ASSET-000105（ARCH-001～ARCH-040）。
- **状态边界：** 该CI只验证仓库文档/来源/索引/CSV结构和已有自动化测试。供应商问卷尚未发给供应商，矩阵40项均PROPOSED_NOT_APPROVED / NOT_RUN；未调用真实TSA、未验证真实C1/C2、未评估QTSP/Trusted List、未创建HSM/证书或部署生产服务。ADR-111-002/003/004仍PROPOSED / NOT APPROVED；R111-11仍BLOCKING。


### Round111-TAI-03 — Provider候选筛选与C1/C2技术PoC协议（2026-11-30）

- **目标：** 将ADR-111-004的Provider尽调和生产验收要求转化为候选筛选阶段、C1/C2接口语义、可注入故障的PoC执行协议和独立证据包规范。
- **交付物：** `provider-grant-floor-witness-time-authority-provider-poc-and-candidate-screening-protocol.md`；ASSET-000106 / POC-001～POC-042技术PoC矩阵。
- **关键规则：** 先完成业务/法务profile基线，再核验具体服务身份和合同；strict profile仅允许经真实故障注入验证的C1/C2。C1同ID同字节必须返回同一operation/原始Token；C2必须允许客户端预选ID并在首次响应丢失后查询。NOT_ACCEPTED必须是同namespace/epoch的权威强一致证明；普通404、缓存未命中、超时、认证失败和跨epoch NotFound均为UNKNOWN。响应结果未知时禁止换ID或静默切换Provider。
- **验证边界：** 本轮只完成供应商中立的筛选与PoC设计。42项全部PROPOSED_NOT_APPROVED / NOT_RUN；未选候选、未联系供应商、未调用真实TSA、未创建测试凭据/证书/密钥或生产资源。
- **下一步：** 业务/法务批准S0用途、法域、数据驻留、SLO、RPO/RTO、保留期与预算后，才能形成候选名单、发出PA问卷并约定真实故障注入。R111-11继续BLOCKING；ADR-111-002/003/004均PROPOSED / NOT APPROVED。
- **状态：** IN_PROGRESS（筛选及PoC协议草案完成；候选筛选和真实PoC未执行）。


### Round111-TAI-03（Adapter实施切片）— Provider Adapter契约模块与离线测试（2026-11-30）

- **目标：** 为现有本地Time Authority参考模型定义Provider无关的适配器类型、操作身份、Lookup状态归一和fail-closed恢复动作。
- **交付物：** `scripts/spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_contract.py`、对应22项测试场景ASSET-000107、Provider Adapter契约说明。
- **实现范围：** ProviderOperationKey固定service/namespace/tenant/epoch/operation ID/digest/profile；ProviderSubmission校验原始请求字节摘要；ProviderAdapter Protocol统一submit/lookup；NotAccepted proof要求同key、LINEARIZABLE和独立verifier；非操作状态码/404默认为UNKNOWN；C1/C2/C3恢复动作显式区分。
- **限制：** 新Protocol尚未替换TimeAuthorityReferenceService中对SyntheticTimeStampProvider的直接依赖；测试fixture为进程内fake，非SQLite远端账本、非网络适配器；无RFC 3161 DER/CMS、无签名/UTC验证、无真实Provider连接。
- **状态：** IN_PROGRESS（契约模块与本地测试已建立；待CI验收及后续ReferenceService Protocol注入）。


### Round111-TAI-03 Adapter契约模块 — 本地CI验收（2026-11-30）

- **修复提交：** `2806040d5fcf61acc6726bb94694148ccdc294ac`；首轮失败Run `46345491028` 已保留，根因是身份/Digest正则结束锚点双重转义，以及测试错误期待ValueError；修复后Run `46345651389` completed/success，两个必需Job均成功。
- **测试：** 全库1030项测试运行、40项环境skip；新增Provider Adapter 22项测试全部通过；CH12数值资源143项通过；strict knowledge lint 0 errors；210 Markdown文件、690内部链接。CH17离线模拟30项、0失败、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **矩阵：** ASSET-000107扩展为ADP-001～ADP-022共22项，全部标记`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。
- **边界：** 测试只验证本地Provider Adapter Protocol、封套绑定、状态归一、独立proof-verifier调用边界和恢复动作；fixture为进程内fake，没有真实网络、持久远端账本、RFC 3161 DER/CMS、真实签名/UTC或供应商服务。Protocol仍未注入现有TimeAuthorityReferenceService。R111-11继续BLOCKING；ADR-111-002/003/004仍PROPOSED / NOT APPROVED。


### Round111-TAI-03 Adapter实施切片二 — ReferenceService Protocol注入验收（2026-11-30）

- **实现：** 新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_provider_adapter_local.py`，以`SyntheticSQLiteProviderAdapter`桥接原SQLite合成Provider；ReferenceService的advance/_send/recover现通过ProviderAdapter Protocol执行。旧SyntheticTimeStampProvider入口由服务自动包装，journal格式不变。
- **关键语义：** C1 ISSUED回取原Token，UNKNOWN只重放同key/原字节；C2无完整、可验证NotAccepted proof时保持SUBMISSION_UNKNOWN；C3不执行lookup、不自动重发。ProviderOperationKey新增本地client_request_id用于定位并核验journal请求。
- **本地proof限制：** NotAccepted proof携带固定`LOCAL-SYNTHETIC-PROOF-NOT-CRYPTOGRAPHIC`标记，仅用于覆盖代码分支；不是签名/远端强一致或生产可信证据。
- **测试：** 新增4项ReferenceService Adapter边界/恢复测试；既有状态机恢复/并发/重启测试也经Adapter桥接；ASSET-000107扩展ADP-001～ADP-027共27项。
- **CI：** [Knowledge Quality Run 46346792653](https://github.com/rexyll/cnc-knowledge/actions/runs/46346792653)两个必需Job completed/success：全库1034测试/40环境skip，CH12 143，通过；strict lint 0 errors，210 Markdown/690 links；CH17离线模拟30/0失败，无外部连接/写入。
- **状态：** IN_PROGRESS（本地Protocol接入通过CI；真实Provider Adapter、供应商故障注入和生产验收尚未开始）。R111-11继续BLOCKING。

### Round111-TAI-03 Adapter实施切片三 — Token Evidence Verifier边界与本地验证器隔离

- **目标：** 消除TimeAuthorityReferenceService对本地合成JSON Token格式的硬编码依赖，将Token证据验证抽象为独立、可注入的Verifier契约，并防止非本地Provider误用本地Synthetic verifier。
- **范围：**
  1. 定义TimeEvidenceVerifier Protocol，输入完整的TimeAuthorityRequestRecord及Provider返回的原始Token bytes；验证成功才允许进入归档流程。
  2. 将现有`_verify_synthetic_token()`封装为显式`SyntheticTimeEvidenceVerifier`，标注local-only，不将其描述为RFC 3161、ASN.1/CMS、签名、证书链或可信UTC验证。
  3. TimeAuthorityReferenceService支持构造时注入Verifier；默认仅为保持既有离线测试兼容而使用Synthetic verifier。
  4. ProviderAdapter显式声明local_only。非本地Adapter不得在本地Synthetic verifier配置下开始提交、查询或改变请求状态；该检查必须发生在打开SUBMISSION_UNKNOWN窗口或任何Provider I/O之前。
  5. 验证失败时fail-closed并隔离请求；Verifier未成功前不得归档、不得标记TOKEN_DURABLE。归档后仍需逐字节read-back。
- **交付物：** Verifier Protocol与Synthetic实现；ProviderAdapter local-only声明及兼容性门禁；专项单元测试；CH17 Adapter契约文档更新；ASSET-000107扩展ADP-028及后续场景；同步根/章节任务计划与TaskHistory。
- **验收标准：**
  - 默认Synthetic verifier完整保留既有C1/C2/C3回归语义；
  - Verifier必须显式返回布尔单例True才算验证通过；False、None和异常均不得归档。
  - `get_time_evidence()`必须通过同一注入Verifier复验原始归档字节后才向调用方返回。
  - 非本地Adapter + local-only verifier在任何状态变更/Provider调用前被拒绝，原请求保持RESERVED；
  - 验证失败时请求进入QUARANTINED，不产生Token归档文件、不进入TOKEN_DURABLE；
  - Verifier接收的Token bytes与最终归档/read-back字节完全一致，不得被重新序列化；
  - Adapter或Verifier接口缺失/抛出异常时fail-closed；
  - Knowledge Quality两个必需Job通过，严格知识库lint无新增error。
  - 既有Protocol结构测试夹具显式声明local_only；ADP-032覆盖Verifier返回False时的隔离路径。
- **依赖：** Round111-TAI-01本地Time Authority参考模型；Round111-TAI-03 Adapter Protocol及ReferenceService Protocol注入切片。
- **限制：** 本任务只建立抽象接口与本地测试隔离，不实现真实RFC 3161 DER/CMS解析、签名/证书/撤销验证、可信UTC/Accuracy判断，不连接TSA/Provider，不证明任何供应商C1/C2能力，不解除R111-11。
- **状态：** DONE（仅本地Verifier接口、local-only隔离、原始Token字节归档/读取复验及ADP-001～ADP-032合成测试；Knowledge Quality Run 46348282179两个必需Job通过）。


**验收边界：** 本子任务DONE不代表真实RFC 3161密码学验证、TSA/Provider C1/C2能力、可信UTC、供应商PoC或生产批准；Round111-TAI-03整体继续IN_PROGRESS，R111-11继续BLOCKING。

### Round111-TAI-04 — RFC 3161 DER/CMS结构解析与OpenSSL离线验证器参考实现

- **目标：** 在已建立的`TimeEvidenceVerifier`注入边界上，增加能够处理真实RFC 3161格式请求/Token的离线验证器原型；用本地临时CA/TSA签名证书产生DER/CMS测试向量，验证结构、请求绑定和签名/证书路径，不连接外部TSA。
- **设计选型：**
  - 使用固定版本`asn1crypto`解析TimeStampReq、CMS ContentInfo/SignedData、TSTInfo及ESS签名者证书标识；解析仅用于结构和语义检查，不自行实现签名算法。
  - 使用系统OpenSSL `ts -verify`执行原始Token DER的签名、请求匹配及信任链验证；通过参数数组调用，不使用shell；设置超时、尺寸上限和固定CA bundle。
  - OpenSSL验证时使用Token genTime作为证书路径验证时点；不得把Token中的自述字段或本地系统当前时间当作可信UTC证据。
  - 显式绑定原始TimeStampReq DER与TimeStampToken的messageImprint、算法OID、nonce及TSA policy；nonce必须以RFC 3161 INTEGER编码并与不可变请求上下文一致。
  - Accuracy按seconds/millis/micros解析；毫秒/微秒必须在1..999范围。缺失Accuracy只能采用显式配置、版本化profile提供的非零/有限上界；没有上界则拒绝。
  - 只接受Version 1、CMS SignedData、id-ct-TSTInfo、单一TSA signer和ESSCertID/ESSCertIDv2证书标识；未知/冲突profile字段fail-closed。Token原始DER不重编码、不修改。
- **范围与隔离：**
  1. 新增RFC 3161请求/Token解析模型和`OpenSSLTimeStampTokenVerifier`。
  2. 验证证书链必须使用调用方显式提供的固定信任根CA文件；可选untrusted中间证书只用于路径构建，不得提升为信任锚。
  3. 验证器暂时保持`local_only=True`，不得用于真实非本地Provider Adapter；本轮不提供生产准入。
  4. 不实现在线TSA客户端、Provider C1/C2、权威NOT_ACCEPTED、CRL/OCSP/长期撤销证据、可信UTC溯源/holdover、多TSA quorum、HSM、SLO或Root/Anchor接入；上述仍独立阻塞。
- **交付物：** RFC 3161 verifier模块；`asn1crypto`锁定依赖；OpenSSL离线测试fixture生成器/专项unittest；ASSET-000108 / TST-001起的本地验证矩阵；CH17技术文档、README、ASSET-INDEX、根/章节计划与TaskHistory同步。
- **验收标准：**
  - 在CI Ubuntu环境确认OpenSSL可执行且`ts -verify`功能可用；缺少二进制、执行超时或命令异常时fail-closed，不静默绕过。
  - 使用临时CA与具备critical timestamping EKU的TSA测试证书，能生成真实DER request/token；合法请求/Token/证书路径验证通过。
  - 篡改签名、错误CA/链、错误imprint、算法OID不允许、nonce不匹配、policy不匹配、错误TSTInfo contentType、额外SignerInfo、无ESS证书标识、无效Accuracy、非DER/尾随数据均拒绝。
  - Request与Token的原始字节摘要在验证器外层不发生重写；验证器不输出重签或规范化Token。
  - 验证结果包含可审计元数据：policy、imprint OID/digest、nonce、serial、genTime、accuracy及签名者证书标识；不宣称这些元数据证明可信UTC或长期撤销状态。
  - OpenSSL信任根由调用者显式固定；不使用系统默认根集合，不允许响应携带证书自行成为信任根。
  - 本地验证器`local_only=True`；非本地Adapter与此验证器组合仍被现有门禁拒绝。
  - Knowledge Quality两个必需Job通过，严格知识库lint无新增error。
- **官方协议依据：** RFC 3161（TimeStampReq、TimeStampToken、TSTInfo、nonce、policy、genTime、Accuracy）；RFC 5816（ESSCertIDv2）；RFC 5652（CMS SignedData）；OpenSSL官方`openssl-ts`命令的`-verify/-token_in/-queryfile/-CAfile/-untrusted/-attime`语义。
- **限制：** 即使本地签名测试通过，也只说明离线测试证书下的结构/签名/路径验证原型可执行；不证明真实TSA时钟可信、证书状态在历史时刻有效、服务C1/C2或生产Root/Anchor安全。R111-11继续BLOCKING，ADR-111-002/003/004继续PROPOSED / NOT APPROVED。
- **状态：** DONE（仅本地真实DER/CMS测试向量、TimeStampReq/TSTInfo绑定、OpenSSL签名/显式CA路径验证及15项离线测试；Knowledge Quality Run 46350378435两个必需Job通过）。

**验收边界：** 本子任务DONE不代表真实TSA、可信UTC、历史CRL/OCSP、serial全局唯一、Provider C1/C2或生产PKI/Root/Anchor通过。验证器保持`local_only=True`，R111-11继续BLOCKING；ADR-111-002/003/004仍PROPOSED / NOT APPROVED。

## Round111-TAI-05 — TSA证书撤销证据与历史信任策略

- **目标：** 对TAI-04已验证的RFC 3161 Token signer证书，建立可重现的签发时历史撤销状态和历史信任判断；结果绑定原始Token、请求、证书、CRL/OCSP原始DER及版本化信任快照。
- **依赖：** Round111-TAI-04；KNOW-000062；SRC-000429（RFC 5280）；SRC-000430（RFC 6960）。
- **任务拆分：**
  1. 定义genTime±Accuracy区间、证书notBefore/notAfter、CRL thisUpdate/nextUpdate/revocationDate/invalidityDate与OCSP thisUpdate/nextUpdate/producedAt/revocationTime的时间判定。
  2. 实现本地完整CRL profile：签名、issuer/AKI、cRLSign、历史路径、CRL时间覆盖、serial/reason/invalidityDate；拒绝delta/indirect/部分scope和未知critical扩展。
  3. 实现本地OCSP profile：原始request/response、CertID、nonce、签名、ResponderID、直接issuer或直接委派OCSPSigning EKU、producedAt路径和完整时间覆盖。
  4. 定义不可变TrustPolicySnapshot及根轮换/撤销/算法策略的历史适用范围；后续key compromise按effective time重评，不静默覆盖既有验证结论。
  5. 定义证据bundle摘要、原始字节归档/read-back与冲突隔离；所有验证器保持local_only。
- **交付物：** 专题说明；CRL/OCSP本地验证器和临时测试PKI fixture；30项测试矩阵ASSET-000109；KNOW-000063、SRC-000429/430；章节/资源README、索引和TaskHistory同步。
- **验收标准：** 不使用系统默认信任根；时间覆盖必须覆盖整个genTime±Accuracy区间；UNKNOWN、冲突、缺失/不可信历史快照一律fail-closed；原始DER字节保持不变；真实网络/外部TSA/Provider不可被测试触达；Knowledge Quality两个必需Job全部通过。
- **状态：** IN_PROGRESS（计划已登记，代码/CI待执行）；30项场景全部PROPOSED_NOT_APPROVED / NOT_RUN。


### Round111-TAI-05实施切片一 — Direct Complete CRL与历史TrustPolicySnapshot（2026-11-30）

- 新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_revocation.py`和专项测试`tests/test_spare_parts_provider_grant_floor_witness_time_authority_revocation.py`。使用cryptography离线解析DER证书/CRL；信任快照显式固定CA证书DER和SHA-256指纹、policy revision、生效区间、允许摘要算法及CRL尺寸上限。
- 首轮只实现direct issuer窄profile：TSA signer leaf与CRL均由同一个、直接固定的CA签发；检查TSA签名、critical独占timestamping EKU、KeyUsage、AKI/SKI、issuer/CRL签名、CRL Number、cRLSign、thisUpdate/nextUpdate全区间覆盖、delta/indirect/partial scope拒绝、未知critical扩展和serial/revocationDate/invalidityDate处理。该模块不是多级X.509路径构建器。
- 通过[Knowledge Quality Run 46360481223](https://github.com/rexyll/cnc-knowledge/actions/runs/46360481223)：全库1088 tests/40 skipped；CRL专项33项通过；CH12数值资源143项通过；strict knowledge lint 0 errors；CH17离线模拟30/0失败、无外部连接和业务写入。REV-001～REV-017标记本地合成通过，REV-018～REV-030保持PROPOSED_NOT_APPROVED / NOT_RUN。
- **CI失败与修复记录：** 前一提交Run 46360217310只有既有C2并发恢复测试失败，原因是SQLite `get_request()`用多条独立SELECT读取request row及append-only audit chain，查询间的并发提交可能导致混合快照。修复提交`9ed4cc18d95c1da8617a6c74911ee8ce5f38aecc`在同一只读事务快照执行完整读取，并增加回归测试；最终Run 46360481223通过。失败运行保留，不覆盖。
- **边界：** 目前不包含OCSP、Root key compromise事件重评、多级CA链、历史撤销事件治理、Token/request/CRL原始证据bundle归档、冲突裁决和Provider Adapter接入。CRL GOOD只是给定直接CA、CRL scope与时间窗口下的局部结论；不代表生产PKI或真实TSA验证。TAI-05整体继续IN_PROGRESS。


### Round111-TAI-05实施切片二 — Strict Offline OCSP verifier（2026-11-30）

- 新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_ocsp_verifier.py`与28项专项测试`tests/test_spare_parts_provider_grant_floor_witness_time_authority_ocsp_verifier.py`；本地生成issuer/TSA/delegated responder证书、OCSP request/response DER，不使用网络。
- profile固定单SHA-256 CertID、单Request/SingleResponse、nonce 32..128字节并精确回显、SUCCESSFUL状态、`[thisUpdate,nextUpdate)`覆盖完整genTime±Accuracy，producedAt在状态窗口与历史TrustPolicySnapshot覆盖范围内；直接CA签名需要digitalSignature KeyUsage。
- delegated responder只接受issuer直接签发且嵌入一次、producedAt时有效、OCSPSigning EKU/digitalSignature/AKI-SKI匹配，并强制非关键OCSPNoCheck。当前不输入Responder独立撤销证据；OCSPNoCheck是CA的“不单独检查Responder撤销”声明，不等于本系统完成了撤销查询。
- RFC 9654 nonce要求与本地profile边界已记录于SRC-000431：本地profile采用32..128字节和精确回显；部分长nonce响应可不回显，因此该profile intentionally stricter，不承诺兼容所有合规Responder。
- **CI验收：** [Knowledge Quality Run 46361927789](https://github.com/rexyll/cnc-knowledge/actions/runs/46361927789)，对应提交`2701fef58d5d1b355acacbde21d1e36abe00a741`，两个必需Job均success；全库1116 tests / 40 skipped；CRL/OCSP专项61 tests（33+28）均通过；CH12数值资源143项通过；strict lint 0 errors；CH17离线模拟30/0失败，无外部连接、无业务写入。
- **矩阵状态：** REV-019～REV-027共9类OCSP场景通过；结合REV-001～REV-017，ASSET-000109的30类验收场景累计26类本地合成通过。REV-018及REV-028～REV-030继续PROPOSED_NOT_APPROVED / NOT_RUN。
- **失败透明：** Run 46361262539的5项失败来自nextUpdate fixture默认值、共享Responder fixture状态污染和扩展错误分类；Run 46361457730的2项失败是classmethod构造器未使用实例属性。已修复fixture哨兵和显式Responder cert/key传参；Run 46361588985通过第一轮修复。之后加入issuer digitalSignature和delegated OCSPNoCheck门禁，由Run 46361927789最终通过；失败运行保留。
- **边界：** 仍为直接固定CA窄profile，不是多级X.509路径构建器；无Responder独立撤销查询、Root key compromise历史重评、CRL/OCSP冲突处理、原始证据bundle/read-back和Provider Adapter接入。TAI-05整体继续IN_PROGRESS。

### Round111-TAI-05实施切片三 — 原始证据Bundle与read-back完整性（REV-029）

- **目标：** 将TAI-04 RFC 3161请求/Token、TSA/issuer证书、TAI-05 TrustPolicySnapshot与撤销证据作为原始字节绑定到同一确定性Bundle；提供Manifest摘要核对和独立read-back逐字节确认。
- **实现：** `scripts/spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle.py`；**测试：** `tests/test_spare_parts_provider_grant_floor_witness_time_authority_evidence_bundle.py`（21项）；**资源：** ASSET-000110 manifest模板。
- **最终CI验收：** [Knowledge Quality Run 46364537301](https://github.com/rexyll/cnc-knowledge/actions/runs/46364537301)，对应代码提交`46863bc5a084870bc2e84fa1996fd3734e32ca5f`；两个必需Job success，Evidence Bundle专项21/21通过，全库1137 tests / 40 skipped，CH12 143 tests通过，strict knowledge lint 0 errors（22章、213 Markdown、701 internal links、262 entities、240 relationships、428 sources、837 chapter source citations）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **约束：** Artifact名称/媒体类型固定；原始bytes仅接受不可变`bytes`；至少需要CRL或完整OCSP request/response pair；Bundle总量与各Artifact有界；policy snapshot包含实际信任锚DER Base64、指纹和digest；Manifest与每个Artifact的SHA-256均确定性计算。
- **read-back：** 要求读回Artifact集合完全相同，逐项校验大小、SHA-256、原始字节和TrustPolicySnapshot序列化内容；失败抛出`TimeAuthorityIntegrityError`，上层应隔离。此模块无文件系统或持久化后端，读回映射由调用方提供。
- **未完成：** 持久化存储/WORM/独立Anchor或签名、真实restore drill、CRL/OCSP冲突裁决、Root key compromise事件回溯、历史policy防回滚均未实现。REV-029已标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；REV-018、REV-028、REV-030仍未执行，TAI-05整体继续IN_PROGRESS。

### Round111-TAI-05实施切片五 — CRL/OCSP冲突裁决与隔离（REV-028）

- **实现：** 新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_conflict_adjudicator.py`，只组合CRL/OCSP离线Verifier结果与已read-back Bundle，不重新解释签名和DER。
- **规则：** 双GOOD且上下文完全相同才GOOD；双REVOKED且撤销时间/原因严格一致才REVOKED；CRL/OCSP状态冲突、任一INDETERMINATE、撤销元数据不一致、原始证据Bundle不全/未read-back或Token/证书/issuer/TrustPolicySnapshot上下文漂移一律QUARANTINE_REQUIRED。
- **测试：** 新增`tests/test_spare_parts_provider_grant_floor_witness_time_authority_conflict_adjudicator.py`共15项，使用本地临时CA/TSA、真实DER格式签名CRL和nonce-bound OCSP响应及内存Bundle。
- **保守边界：** 双REVOKED元数据严格比较可能对CRL invalidityDate与OCSP revocationTime的合法语义差异触发隔离；不实施优先级或自动覆盖。当前仅返回QUARANTINE_REQUIRED，不持久化隔离业务状态，不接ReferenceService/Root/Anchor/Provider。
- **最终CI：** [Knowledge Quality Run 46365709288](https://github.com/rexyll/cnc-knowledge/actions/runs/46365709288)两个必需Job success，REV-028专项15/15通过，全库1152 tests / 40 skipped、CH12 143 tests、strict knowledge lint 0 errors（22章、214 Markdown、704 links、262 entities、240 relationships、428 sources、837 chapter citations）。REV-028标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；剩余未执行项为REV-018与REV-030。

### REV-028最终验收状态

**最终CI：** [Knowledge Quality Run 46365709288](https://github.com/rexyll/cnc-knowledge/actions/runs/46365709288)两个必需Job success，REV-028专项15/15通过，全库1152 tests / 40 skipped、CH12 143 tests、strict knowledge lint 0 errors（22章、214 Markdown、704 internal links、262 entities、240 relationships、428 sources、837 chapter source citations）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。

### Round111-TAI-05实施切片六 — Root CA密钥失陷事件与历史Token重评（REV-018）

- **实现：** 新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_root_compromise_replay.py`。原始事件在每次重评时由独立Incident Authority pin重新验签；事件签名覆盖Root SPKI SHA-256、疑似/确认时间、authority snapshot、登记时间及原始事故证据SHA-256。
- **模型：** 事件使用`[suspected_compromise_from, confirmed_compromise_by]`有界不确定窗口；Token完整genTime±Accuracy上界严格早于疑似时间才NO_CHANGE；区间接触/跨越窗口为POSSIBLY_AFFECTED并隔离；Token区间下界严格晚于确认时间为DEFINITELY_AFFECTED并隔离。
- **测试：** 新增`tests/test_spare_parts_provider_grant_floor_witness_time_authority_root_compromise_replay.py`共17项；覆盖独立签名、源证据篡改、authority revision/有效期、时间窗反转、禁止同Root自证、Token早于/相交/晚于失陷窗、无关Root、Bundle未read-back/摘要或策略错配、prior quarantine保留。
- **资源：** 新增ASSET-000111 CSV重评登记模板；模板为空，不代表有真实事故或实际重评记录。
- **边界：** 当前只生成单Token本地重评建议；不连接真实Incident Authority/HSM/SIEM，不存储事故/重评账本，不批量扫描历史Bundle，不持久化QUARANTINE或人工审批，不覆盖多级CA链。**最终CI验收：** [Knowledge Quality Run 46367410069](https://github.com/rexyll/cnc-knowledge/actions/runs/46367410069)，对应fixture修复提交`235375eb1711ddd6be42f3cb56ba570558d25c62`（实现提交`9a0345c68340e66b900a4feba5a7a801029bbeb3`）；两个必需Job success，REV-018专项17/17通过，全库1169 tests / 40 skipped，CH12 143 tests，strict knowledge lint 0 errors（22章、215 Markdown、706 links、262 entities、240 relationships、428 sources、837 citations）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。只代表本地合成验证，不是生产验证。

### REV-018最终状态

REV-018标记`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`；REV-001～REV-029累计29/30类本地合成场景通过，唯一未执行项为REV-030。**最终CI验收：** [Knowledge Quality Run 46367410069](https://github.com/rexyll/cnc-knowledge/actions/runs/46367410069)，对应fixture修复提交`235375eb1711ddd6be42f3cb56ba570558d25c62`（实现提交`9a0345c68340e66b900a4feba5a7a801029bbeb3`）；两个必需Job success，REV-018专项17/17通过，全库1169 tests / 40 skipped，CH12 143 tests，strict knowledge lint 0 errors（22章、215 Markdown、706 links、262 entities、240 relationships、428 sources、837 citations）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。只代表本地合成验证，不是生产验证。

### Round111-TAI-05实施切片七 — TrustPolicySnapshot历史链与防回滚（REV-030）

- **实现：** 新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history.py`，对TrustPolicySnapshot canonical原始字节、快照内部digest、trust anchor DER指纹、记录签名、revision顺序、previous record digest、read-back字节和独立签名head checkpoint执行完整核验。
- **防回滚边界：** PolicyHistoryAuthority与TrustPolicySnapshot中的CA trust anchors必须分离；checkpoint固定history first_revision和head revision/record/snapshot摘要。若攻击者能同步回滚历史库与checkpoint且调用方未从独立域固定checkpoint，本地验证无法识别；生产需外部WORM/透明日志/硬件单调计数器/独立恢复域。
- **测试：** 新增`tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history.py`共20项，覆盖正常连续历史、read-back缺失/篡改/额外记录、canonical JSON与内部digest篡改、记录/checkpoint签名篡改、尾部回滚、前缀截断、空历史、revision跳号/重复、链断裂、head mismatch、Authority revision错配/Root key复用和时间顺序。
- **资源：** 新增ASSET-000112历史策略checkpoint登记模板；当前仅空模板，外部Anchor/WORM未配置。
- **验收标准：** 只有完整revision链、精确read-back、有效独立签名和当前first/head checkpoint全部一致才ACCEPT/VERIFIED；任一异常QUARANTINE_REQUIRED。
- **最终验收：** REV-030 20/20专项通过；[Knowledge Quality Run 46395950546](https://github.com/rexyll/cnc-knowledge/actions/runs/46395950546)：head SHA `fbbb9e3d19654551033e3ba5a386edd5aaff85a3`，REV-030专项20/20，全库1189 tests / 40 skipped，CH12 143 tests，strict knowledge lint 0 errors（22章、216 Markdown、709 links、262 entities、240 relations、428 sources、837 citations）；CH17离线模拟30/30、0失败、无外部连接/业务写入。仅本地合成验证，不是生产验证。


## Round112-TAI-06 — Time Authority TrustPolicySnapshot历史SQLite持久化适配器

- **目标：** 为Round111-TAI-05已通过本地合成验证的签名策略历史链建立专用SQLite持久化适配器，支持精确字节保存、顺序追加、进程重启后恢复与外部checkpoint核验。
- **开始基线：** main HEAD `9306f34efae63ecd2769ee267de74e07767be2ec`；仅在main分支工作，不创建分支。
- **实现范围：** 新增独立存储模块和专项单测；每条记录保存原始canonical snapshot bytes、签名字段和record digest；使用SQLite事务串行化追加；拒绝更新/删除、revision回退/跳号/重复、previous digest断裂和同revision异内容；重启后逐条读取并调用现有`verify_trust_policy_snapshot_history()`复核。
- **信任边界：** `trusted_checkpoint`与`PolicyHistoryAuthoritySnapshot`必须由调用方从数据库之外的独立可信位置注入；本适配器不存储checkpoint作为可信根、不保存任何私钥、不提供独立故障域。若攻击者能回滚SQLite文件且调用方也同步回滚域外checkpoint，本地方案不能检测协同回滚。
- **非目标：** 不接WORM、透明日志、外部Witness、HSM/KMS、云对象存储、真实TSA/PKI或生产Provider；不改变R111-11及ADR审批状态；不声称生产防回滚或断电认证。
- **交付物：** `scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_sqlite.py`、专项测试、CH17专题文档、ASSET-000113测试矩阵及章节索引/历史记录更新。
- **验收：** 覆盖重启恢复、精确重复幂等、revision/链完整性、并发追加、行篡改、SQL更新/删除阻断、旧备份相对域外checkpoint的回滚检测；执行专项测试、全库Knowledge Quality、CH12和strict lint。状态只可记为`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。
- **状态：** DONE（LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）；生产化待办仍保留。


## Round112-TAI-06实施切片一进展（2026-11-30T18:50:49+08:00）

- **基线：** 本轮从已核验的main HEAD `2c96418512bb5b321855b26933b9cc9b52047c06`继续；仅main，不创建分支。
- **实现：** 新增SQLite专用适配器，将REV-030签名记录字段与原始canonical snapshot bytes以BLOB保存；每次追加使用BEGIN IMMEDIATE；exact duplicate幂等；严格拒绝revision冲突/回退/跳号、previous digest断裂和时间倒退。
- **防误用：** UPDATE/DELETE触发器拒绝常规DML；读取时重算snapshot SHA-256和record digest并解析canonical snapshot；外部checkpoint与Authority pin由调用方传入，不落库；不支持:memory:以避免跨连接内存库错配。
- **交付：** SQLite模块、18项专项测试、CH17专题文档、ASSET-000113矩阵、资源索引和章节入口更新。
- **状态：** IN_PROGRESS；等待Knowledge Quality CI。矩阵场景尚未标记通过，失败或生产边界不得省略。


### Round112-TAI-06本地合成验收结果

- **提交：** `94cc475d321ebbc839f0bd6d30f57b8bea6c7835`，main；Knowledge Quality Run [46404138116](https://github.com/rexyll/cnc-knowledge/actions/runs/46404138116)对应head SHA一致，两个必需Job均completed/success。
- **专项测试：** SQLite适配器18/18通过，包含重启恢复、exact duplicate幂等、revision与前序摘要校验、并发追加、SQL UPDATE/DELETE触发器、行篡改和旧备份相对外部checkpoint的回滚检测。
- **全库验证：** 1207 tests / 40 skipped；CH12 143 tests；strict knowledge lint 0 errors（217 Markdown、713内部链接、837章节来源引用）。CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **矩阵：** ASSET-000113的TAISQL-001～TAISQL-018全部标记`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。
- **限制：** 本地SQLite adapter，不是WORM或独立故障域；域外checkpoint和Authority pin必须由调用方独立持有。无外部Anchor、HSM/KMS、真实TSA/PKI、生产隔离账本、断电认证或灾备证明。


## Round113-TAI-07 — Time Authority Policy History独立单调Checkpoint Witness契约

- **目标：** 为SQLite历史适配器新增域外单调checkpoint见证接口，防止调用方与SQLite共同回滚旧checkpoint；每个policy记录完整checkpoint签名、独立Witness sequence与前序record digest。
- **基线：** main `d67f4e418b631a1b9966358a0bda962a2bb82f9b`；仅main，不创建分支。
- **协议：** explicit Initialize(expected_absent)、linearizable GetHead、AdvanceCAS(expected_sequence, expected_record_digest)、GetRequest(request_id)和审计导出；精确request重放幂等、不同payload重用ID拒绝。
- **实现：** 新增`scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness.py`，Protocol + volatile fake + SQLite store组合验证/发布入口；新增17项专项单测。
- **安全边界：** 不复用Provider Grant Floor Witness migration attestation schema；本地fake非生产、非持久化、非独立故障域；生产服务应独立部署、强一致CAS并验证Authority pin与Checkpoint签名；Authority rotation另行审批。
- **验收：** ASSET-000114 / TAIWIT-001～TAIWIT-017；CI通过前均PROPOSED_NOT_APPROVED / NOT_RUN。
- **状态：** DONE（LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）；远端生产Witness仍为后续工作。


### Round113-TAI-07实施切片一进展（2026-11-30T19:18:00+08:00）

- **实现模块：** scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness.py；定义PolicyHistoryCheckpointWitness Protocol、PolicyHistoryCheckpointWitnessRecord和InMemoryPolicyHistoryCheckpointWitness。
- **组合入口：** initialize_policy_history_witness先验证本地完整历史再显式bootstrap；publish_policy_history_checkpoint先验证候选签名checkpoint，再以当前sequence + record digest CAS发布；verify_policy_history_with_witness从Witness读取完整checkpoint并调用Round112 SQLite store执行REV-030验证。
- **语义：** Witness sequence从0开始且独立于策略revision；完整checkpoint摘要、request ID、previous record digest和record digest被绑定；支持GetRequest式精确结果恢复，ID重用不同checkpoint拒绝；拒绝first_revision变更、策略head回退/跳号及未批准的Authority pin轮换。
- **测试：** 新增17项本地合成测试，覆盖bootstrap、signature/Authority pin、CAS、精确lost-response恢复、SQLite ahead/old backup、并发CAS等。
- **状态：** IN_PROGRESS；等待Knowledge Quality CI。TAIWIT-001～TAIWIT-017暂不标记PASS。
- **边界：** InMemory fake仅单进程易失；无远端service、mTLS/RBAC、服务端签名receipt、跨主机线性一致、WORM或独立生产故障域。


### Round113-TAI-07本地合成验收结果

- **实现提交：** `1d7c1a63a543fe81d68927605ca97fc61e99f1a3`，main；Knowledge Quality Run [46407034744](https://github.com/rexyll/cnc-knowledge/actions/runs/46407034744)对应head SHA一致，两个必需Job completed/success。
- **专项测试：** TAIWIT-001～TAIWIT-017共17/17通过，涵盖显式bootstrap、checkpoint签名与Authority pin、独立Witness sequence、双字段CAS、精确request lost-response恢复、ID payload冲突、旧SQLite备份回滚、Authority rotation拒绝和并发CAS单赢家。
- **全库验证：** 1224 tests / 40 skipped；CH12 143 tests；strict knowledge lint 0 errors（218 Markdown、717内部链接、837章节来源引用）。CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **矩阵：** ASSET-000114的TAIWIT-001～TAIWIT-017全部标记`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`，逐行附CI run与实现SHA。
- **安全边界：** 本地InMemory fake仅单进程易失；没有远端服务、跨主机线性一致、mTLS/RBAC、服务端签名receipt、WORM或独立生产故障域；不构成生产防回滚验收。

## Round114-TAI-08 — Policy History Witness签名服务回执与客户端验签

- **目标：** 为INITIALIZE/ADVANCE/READ/GET_REQUEST响应签发Witness服务Ed25519 receipt，固定service ID/key/epoch，以fresh nonce验证响应身份和请求上下文。
- **范围：** 独立签名Envelope、canonical claims、strict parser、in-process合成签发封装、客户端验签、16项专项测试。
- **回执绑定：** Witness ID、service epoch、key ID、operation、policy/request ID、canonical request digest、256-bit challenge nonce、结果与record sequence/checkpoint/previous/record digest。
- **信任：** 服务trust pin由库外配置固定witness ID、key ID、公钥指纹、service epoch与trust revision；不得从待验签响应自动更新。服务key与PolicyHistoryAuthority key分离。
- **限制：** 无remote service、mTLS、client AuthN/RBAC、linearizable storage、durable request journal、KMS/HSM、WORM、独立故障域或服务自身anti-rollback。持钥服务回滚后仍能签发旧状态的新nonce回执。
- **交付/资产：** 专题文档、receipt模块、16项测试、ASSET-000115矩阵。
- **验收：** 签名、pin/epoch、请求摘要、nonce和record绑定，篡改/重放拒绝，GetRequest恢复；仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **状态：** IN_PROGRESS；协议与场景矩阵登记，代码待实现。

## Round114-TAI-08最终验收记录

- 新增Time Authority policy-history专用Ed25519签名回执模块及18项专项单测；16项TAIWR矩阵场景全部覆盖。
- 签名服务身份key与PolicyHistoryAuthority策略checkpoint key分离；客户端域外固定Witness ID/key ID/public-key fingerprint/service epoch/trust revision；receipt claims绑定operation、policy/request ID、canonical request digest、fresh challenge nonce及返回record digest。
- CI [Run 46411915983](https://github.com/rexyll/cnc-knowledge/actions/runs/46411915983) head `470a5ac6f586586ad11aedaac533e23ab6a44613`：18/18专项测试通过；全库1242 tests / 40 skipped；CH12 143；strict lint 0 errors；结构检查0 errors/5 warnings；CH17离线模拟30/30、无外部连接/业务写入。
- ASSET-000115 TAIWR-001～016全部`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。
- 仅本地合成封装验收；无remote service、mTLS/RBAC、linearizable store、durable journal、WORM、独立故障域或service anti-rollback。签名回执不是状态最新性证明。

**Round114状态：DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；生产服务门禁保持未完成。**


## Round115-TAI-09 — Policy History Witness SQLite持久化适配器（2026-11-30）

- **目标：** 在Round113 typed Witness Protocol与Round114签名回执封装之下加入单机SQLite持久化；保持现有接口兼容，使服务重启后可通过原request ID恢复原始record。
- **数据模型：** metadata固定Witness ID/schema；records表保存完整checkpoint canonical bytes、sequence、request ID、previous/record/checkpoint digest；requests表保存逻辑payload digest与目标record映射；service private key、service trust pin和PolicyHistoryAuthority pin不落库。
- **事务：** initialize/advance均使用BEGIN IMMEDIATE；初始化显式expected_absent；advance同时比较expected_sequence和expected_record_digest；record与request journal在同一事务写入；精确重复返回既有record。
- **恢复/校验：** read/GetRequest在一致只读事务内解析checkpoint、重算record digest、核对完整sequence链、checkpoint单调性、request payload digest和record映射；非法或缺失状态fail-closed。
- **测试矩阵：** ASSET-000116 / TAIWSQL-001～TAIWSQL-018；覆盖重启、幂等、CAS、并发单赢家、篡改/断链、request journal完整性、SQL触发器、错误Witness身份及Round114签名GetRequest恢复。
- **限制：** 仅本机SQLite参考实现，不是WORM或独立回滚域；不实现远端服务、跨主机线性一致、mTLS/RBAC、KMS/HSM或生产灾备。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

## Round115-TAI-09最终本地合成验收（2026-11-30）

- 实现提交：5ecafbc416772ce753c5a10647c203e0da85ba97；新增SQLitePolicyHistoryCheckpointWitness单机持久化适配器，实现既有PolicyHistoryCheckpointWitness Protocol。
- 专项测试：TAIWSQL-001～TAIWSQL-018，18/18通过；覆盖bootstrap/advance重启恢复、request-id幂等和GetRequest、双字段CAS、两个adapter实例并发单赢家、错误Witness ID、内存数据库路径拒绝、触发器、record/checkpoint/request journal篡改与链缺口拒绝。
- CI：[Knowledge Quality Run 46414720041](https://github.com/rexyll/cnc-knowledge/actions/runs/46414720041)，head SHA与实现提交一致；两个必需Job均success。
- 全库结果：1260 tests / 40 skipped；CH12数值资源测试143通过；strict knowledge lint 0 errors（220 Markdown、721内部链接、262 entities、240 relationships、428 sources、837章节来源引用）；结构/数据质量0 errors、5 warnings。
- CH17离线模拟：30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- ASSET-000116 / TAIWSQL-001～TAIWSQL-018全部标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- 安全边界：本地单机SQLite与追加触发器不是WORM；数据库文件/备份整体回滚不可由数据库自身检测。无远端服务、mTLS/RBAC、跨主机线性一致、KMS/HSM、独立故障域或Witness自身anti-rollback。

## Round116-TAI-10 — Time Authority Policy History外部单调锚定

- **目标：** 定义独立Root + Root Continuity Anchor，解决Round115 SQLite Witness及本地备份整体回滚无法自检的问题。
- **正文：** [外部单调锚定协议与威胁模型](../../17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-external-monotonic-anchor-contract.md)。
- **矩阵：** [TAIEA-001～TAIEA-020](../../../resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-external-anchor-v1.csv)，ASSET-000117。
- **门禁：** Root与Continuity Anchor必须分属独立管理/备份/恢复域；Root线性一致事务、连续性证明、不可变payload archive、mTLS/RBAC、双人恢复和灾备回放均需真实PoC证据。
- **当前状态：** DESIGN_IN_PROGRESS；20项均PROPOSED_NOT_APPROVED / NOT_RUN。没有生产服务或外部Anchor部署。


## Round116-TAI-10 implementation slice 1 — deterministic external-anchor reference model

- Added `scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_reference.py` and ten focused unit tests.
- Model flow: canonical request digest -> exact envelope archive/read-back -> Root CAS and request outcome -> Continuity proof -> success return. A Root commit without Continuity proof raises `COMMIT_UNACKNOWLEDGED`; retry resolves using the original request ID and payload.
- Includes domain-separated SHA-256, generation/epoch checks, exact request idempotency, local-head rollback/unanchored/fork classification and archive tamper detection.
- Added a dedicated ASSET-000118 local-model test matrix. All results are pending CI at this point; TAIEA-001..020 remain PROPOSED_NOT_APPROVED / NOT_RUN.
- Critical boundary: Root, Continuity and archive are in-process fakes in one rollback domain. No quorum consensus, independent administrators/backups, WORM, network, mTLS, RBAC, HSM/KMS, dual-control or production service is implemented.
- Status: IMPLEMENTATION_IN_PROGRESS; local model only, NOT_PRODUCTION_VALIDATION.


### Round116-TAI-10 local reference model — CI验收结果

- **修复提交：** `cef69166f4403645fe1a75eb3605e55202877a40`，main；修复Continuity对已提交但未确认Root position的幂等补写，使原request ID恢复可完成连续性确认。
- **CI：** [Knowledge Quality Run 46419016168](https://github.com/rexyll/cnc-knowledge/actions/runs/46419016168)，head SHA与修复提交一致；两个必需Job均completed/success。
- **专项测试：** TAIEM-001～TAIEM-010共10/10通过；覆盖archive read-back、Root/Continuity顺序、幂等与ID冲突、local rollback/unanchored/fork、Continuity outage、unknown outcome恢复、archive tamper和canonical JSON拒绝。
- **全库：** 1270 tests；CH12数值资源Job success；strict knowledge lint PASS（22 chapters、222 Markdown、728 internal links、262 entities、240 relationships、428 sources、837 chapter source citations，0 errors）。
- **矩阵：** ASSET-000118 / TAIEM-001～TAIEM-010标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，并关联CI run与commit。
- **边界：** 所有组件仍是同进程fakes；没有远端quorum、独立Root/Continuity管理与备份域、WORM、mTLS/RBAC、HSM/KMS或真实灾备。TAIEA-001～TAIEA-020仍PROPOSED_NOT_APPROVED / NOT_RUN。仅协议逻辑本地合成验收，不是生产防回滚证明。


## Round117-TAI-11 — Durable Root / Continuity / Client Request Journal Reference Adapters

- **目标：** 在Round116内存参考模型基础上实现跨进程重启可恢复的本地持久化协议切片，分离Root高水位、Continuity证明和客户端精确请求日志。
- **实现：** `scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_sqlite.py`；包含SQLiteExternalMonotonicRoot、SQLiteRootContinuityAnchor、SQLiteClientRequestJournal。
- **Root：** 固定root_id/generation/epoch；BEGIN IMMEDIATE事务执行sequence + previous digest CAS；commit与request outcome同事务写入；原request ID精确恢复，payload重用冲突拒绝。
- **Continuity：** 独立SQLite文件保存连续Root position及commit digest；幂等补写、重启后verify、缺口与分叉拒绝。
- **客户端日志：** 先保存canonical request bytes及digest，再推进PREPARED → ROOT_COMMITTED → ACKNOWLEDGED；重启后按request ID查询Root并恢复Continuity确认。
- **测试：** ASSET-000119 / TAIDB-001～TAIDB-010；覆盖重启、identity/epoch pin、CAS、幂等、冲突、continuity gap/fork、journal状态顺序及持久化路径。
- **限制：** Root、Continuity、Client Journal虽然使用不同SQLite文件，但仍在同一主机/管理/备份域；不构成独立故障域、WORM或生产anti-rollback。远端quorum、mTLS/RBAC、HSM/KMS、双人审批、独立备份和灾备未实现。
- **状态：** 实现已提交；CI待验收。仅本地持久化参考模型，NOT_PRODUCTION_VALIDATION。


### Round117-TAI-11 本地持久化参考实现 — CI验收结果

- **提交：** `3c27bfc402de268163ee6b8abcdb9b4e39cbdcf9`（SQLite schema初始化事务修复）及 `741c5e1c696ca2c13ab328c6b077d5d98e89063f`（文档、矩阵与实体同步），均在main。
- **CI：** [Knowledge Quality Run 46422074635](https://github.com/rexyll/cnc-knowledge/actions/runs/46422074635)，head SHA为741c5e1c...，两个必需Job均completed/success。
- **专项测试：** TAIDB-001～TAIDB-010共10项通过；全库1281 tests / 40 skipped。
- **结构/数据质量：** PASS，0 errors、5 warnings；严格知识校验PASS，0 errors。CH12数值资源Job success。
- **矩阵：** ASSET-000119 / TAIDB-001～TAIDB-010标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，并关联Run 46422074635与commit。
- **边界：** 三个SQLite文件虽分离，但仍处于同主机、同管理和潜在同备份/恢复域；不能证明Root与Continuity独立，也不能检测三个文件被一起回滚。无远端quorum、WORM、mTLS/RBAC、HSM/KMS、独立管理员/备份/灾备或生产部署。TAIEA-001～020继续保持PROPOSED_NOT_APPROVED / NOT_RUN。


### Round117-TAI-12 — Durable anchor recovery coordinator

- 新增 `scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_recovery.py`，协调Root、Continuity和Client Journal的重启恢复；Root/Continuity适配器新增完整有序日志只读接口。
- 恢复前校验Root从position/sequence 1开始的完整链、previous_record_digest连续性，以及Continuity是否为Root日志的精确前缀；Root高于Continuity时逐条补写缺失证明，不跳过中间position。
- PREPARED且Root无request outcome时返回可重试状态，不伪造提交；Root已提交时按request_id与request_digest定位原commit，恢复ROOT_COMMITTED、Continuity证明及ACKNOWLEDGED。
- 对Continuity超前、proof fork、Root链损坏、Journal位置冲突、ACK后Root/Continuity缺失等情况fail closed；已ACK的请求只允许核验原始证据，不重新签发成功。
- 新增TAIRC-001～TAIRC-012，覆盖未提交重试、Root已提交未知结果、Continuity补写、幂等、超前/分叉、Root链损坏、已ACK后回滚、身份epoch pin及重启恢复。
- **限制：** 这仍是同一主机SQLite参考实现。协调器只能检测可观察到的单侧丢失/不一致；Root、Continuity与Journal若被共同回滚到相互一致的旧快照，仍无法识别。无远端quorum、WORM、独立管理员/备份域或生产服务。
- **状态：** 本地实现切片，TAIRC-001～012经Run 46424610717验收通过；NOT_PRODUCTION_VALIDATION。TAIEA-001～TAIEA-020仍为PROPOSED_NOT_APPROVED / NOT_RUN。


### Round118-TAI-13 — Recovery fault injection and hash-chained audit

- 扩展 SQLiteClientRequestJournal：新增本地恢复审计表，按单调审计位置、前序摘要和事件摘要构建哈希链；提供完整读取与链完整性校验接口。
- 扩展恢复协调器：记录恢复开始、Root提交发现、客户端状态推进、Continuity证明补写、ACK前后及拒绝/可重试事件；审计记录随客户端Journal持久化。
- 新增可注入故障检查点：Root结果读取后、Journal推进后、每条Continuity证明写入后、ACK之前和ACK之后。故障注入仅供测试，生产默认不配置。
- 新增重启恢复测试：覆盖多个连续请求的顺序补证、各关键持久化边界中断后重启重入、ACK后崩溃幂等，以及审计日志重启读取与摘要链篡改检测。
- 新增共同快照回滚边界测试：同时恢复Root、Continuity、Journal旧快照后，系统仍能将旧请求判定为一致状态，却看不到快照之后的新请求；这明确证明本地三库无法独立检测协同回滚。
- 新增TAIRF-001～TAIRF-012故障注入/审计矩阵，关联ASSET-000121。
- **安全边界：** 审计链与业务数据库位于同一Journal文件、同一主机和备份域。无外部签名检查点/WORM/独立管理域时，具备局部篡改检测能力，但攻击者可重写或共同回滚整条审计链；不得称为不可篡改审计或生产防回滚。
- **状态：** TAIRF-001～TAIRF-012共12项矩阵场景通过；恢复协调器测试22/22通过；全库1303 tests / 40 skipped；知识结构/数据质量0 errors、5 warnings；strict validation 0 errors；CH17离线模拟30/30、failed=0；CH12数值资源测试143/143通过。证据：Knowledge Quality Run 46427722849 / commit ecb581f5cae985b63545ccf5a770670e83b13e8c。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。 NOT_PRODUCTION_VALIDATION。TAIEA-001～TAIEA-020仍为PROPOSED_NOT_APPROVED / NOT_RUN。


## Round119-TAI-14 — 独立审计签名检查点（本地参考切片）

- **目标：** 将Round118本地恢复审计哈希链提升为可离线导出、独立验签和跨域比对的签名检查点协议。
- **协议：** RFC8785 canonical JSON；Ed25519签名；域分离；绑定signer/key/epoch/trust revision、checkpoint sequence/previous digest，以及Root、Continuity、Journal审计链高水位和摘要。
- **实现：** 新增 `scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_audit_checkpoint.py`，提供检查点签发、离线验签、精确导入、快照采集/比对和本地单调存储参考fake。
- **失败关闭：** 签名/身份/epoch/key pin错误、撤销密钥、检查点序列/链错误、检查点存储回滚/分叉、Root/Continuity/Audit位置回退或同位置摘要重写均拒绝；本地状态领先检查点返回LOCAL_AHEAD_OF_CHECKPOINT，要求重新锚定，不误报回滚。
- **测试矩阵：** ASSET-000122 / TAISC-001～TAISC-012；覆盖签名与离线验签、导出导入、篡改、错误pin/epoch、密钥撤销、单调CAS/链、检查点旧版本回滚、审计回滚/重写、Root回滚、本地领先状态。
- **关键边界：** 本地store为同进程内存fake；签名私钥与trust pin在测试中由同一运行环境构造。没有独立管理员/备份域、WORM、远程线性一致服务、HSM/KMS、mTLS/RBAC或外部可信时间。签名证明被pin私钥签署了某个快照，不证明该快照是全局最新，也不能阻止私钥持有者为回滚状态重新签名。
- **状态：** 实现与专项测试已登记，等待Knowledge Quality CI；NOT_PRODUCTION_VALIDATION。


## Round119-TAI-14 — CI验收结果

- **实现提交：** `9d3347f4a114c769adf7914adc0a77faf20a922c`（main；修复撤销key的验签时机）。
- **CI：** [Knowledge Quality Run 46437079901](https://github.com/rexyll/cnc-knowledge/actions/runs/46437079901)，head SHA与修复提交一致；Knowledge structure and data quality、CH12 numerical resource tests两个Job均completed/success。
- **专项测试：** TAISC-001～TAISC-012共12项通过；覆盖签名/离线验签、导出导入、签名篡改、错误signer/key/epoch pin、key撤销、检查点单调CAS/链、旧检查点回滚、audit回滚/重写、Root回滚及本地领先状态。
- **全库测试：** 1316 tests / 40 skipped；CH12数值资源测试143 tests通过。
- **质量检查：** Knowledge structure/data quality PASS（0 errors、5 warnings）；strict knowledge lint PASS（0 errors）；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **安全边界：** 结果仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。Ed25519签名验证了被pin私钥对特定快照的签署，不证明快照最新；InMemory checkpoint store仍是同进程fake。无独立管理/备份域、WORM、远端线性一致存储、HSM/KMS或生产签名服务。

## 6.11 Round125-TAI-20 — Durable mTLS HTTP Gateway 服务端适配层（计划）

- **目标：** 将Round122 HTTP wire contract、Round123 mTLS peer identity mapping和Round124 SQLite Durable Trust Registry串接为可执行的本地HTTPS服务端参考切片；每个HTTP请求都从已完成TLS握手的peer leaf DER重新读取当前持久化Trust Registry状态，并在业务服务调用前完成身份认证与Witness/namespace/operation授权。
- **实现范围：** 新增独立HTTP Gateway模块，复用现有RemoteWitnessNamespace、RemoteWitness service协议、SQLiteRemoteWitnessTrustRegistry和CERT_REQUIRED TLS server context；实现GET /head、GET /requests/{request_id}、POST /advance-cas三条既有v1路由；严格解析path/query/body、拒绝principal header/body、限制请求体大小、映射认证/授权/冲突/未知结果/存储完整性错误；仅提供HTTPS服务，不增加明文网络模式或Trust Registry管理HTTP端点。
- **验证范围：** 以临时本地CA签发server/client leaf证书并进行真实TLS握手；验证已登记客户端成功调用、未登记/撤销/禁用证书拒绝、scope越权拒绝、证书轮换/注册变更在下一请求动态生效、身份伪造字段拒绝、错误路径/重复query/畸形JSON/超限body拒绝、POST未知结果由原request_id查询恢复、注册表完整性异常fail-closed。
- **交付物：** `scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_mtls_http_gateway.py`、配套专项测试、`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-remote-witness-mtls-http-gateway-v1.csv`（12项场景）、专题文档及CH17/资源README、ASSET-INDEX、TaskPlan和TaskHistory同步。
- **验收标准：** 全部专项测试在真实本地TLS socket上通过；peer principal只来源于TLS peer certificate；任何鉴权/授权失败均不得触发Witness service方法；每个请求均读取最新trust revision；默认拒绝未登记、证书过期、撤销、禁用及错误scope；若显式注入CRL/OCSP Provider，则UNKNOWN、REVOKED、过期证据和Provider异常均拒绝；本轮不配置真实Provider；执行Knowledge Quality、CH12数值资源、strict lint及全库回归。
- **依赖：** Round121协议客户端/服务fake；Round122 HTTP v1 wire contract；Round123 mTLS身份/授权模型；Round124 SQLite Trust Registry。
- **安全与生产边界：** 本轮只构建本地可重复测试的HTTPS Gateway适配切片，不部署服务、不开放公网、不接真实PKI/CA运营、CRL/OCSP responder、HSM/KMS、Root quorum、独立Continuity/WORM或生产Root/Trust Registry；临时证书与私钥仅在测试临时目录；CI成功只能标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **状态：** IN_PROGRESS；先建立本计划，再实现服务端适配与真实TLS集成测试。

### Round125-TAI-20实施切片一 — HTTPS服务端与持久化mTLS授权接合

- 新增 `scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_mtls_http_gateway.py`：HTTPS listener要求TLS 1.2+与CERT_REQUIRED；每个请求从SSL socket读取peer leaf DER，并通过Round124 SQLite Registry重新加载最新revision执行认证与Witness/namespace/operation scope授权；只实现GET head、GET request与POST advance-cas。
- 新增 `tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history_remote_witness_mtls_http_gateway.py`：使用临时本地CA/服务端/客户端证书，通过loopback真实TLS连接验证端到端路径。专项场景关联ASSET-000128 / TAIMHG-001～012，矩阵暂未标记通过。
- Gateway拒绝principal类伪造header/body、重复query/JSON key、未知字段、超限body和非HTTPS listener；认证/授权及Registry完整性异常均在调用Witness service前失败。无Trust Registry管理HTTP接口。
- 本地Registry仍是SQLite单管理/备份域；CRL/OCSP Provider仅在显式注入时调用，本轮没有真实Responder/证据Provider；注入的Witness service仍是Round121单进程Fake。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不可因本地TLS连接成功而称为生产mTLS Gateway。


### Round125-TAI-20 — 最终验收

- **CI：** [Knowledge Quality Run 46623958320](https://github.com/rexyll/cnc-knowledge/actions/runs/46623958320)，head `a0c35924b3dc0505d02ea0aedfa1795bbd1cdd79`；两个必需Job均completed/success。
- **Gateway专项测试：** 18/18测试方法通过，覆盖TAIMHG-001～TAIMHG-012共12项场景，包括真实TLS/CERT_REQUIRED、未知/撤销/禁用及动态新增证书、Witness/namespace/operation scope、header/body身份伪造、path/query/JSON严格解析、body/Transfer-Encoding限制、unknown POST恢复和Registry完整性失败关闭。
- **全库与质量门禁：** 1400 tests passed / 40 skipped；CH12数值资源143/143；知识结构/数据质量0 errors、5 warnings；strict knowledge lint 0 errors；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。
- **资源状态：** ASSET-000128 / TAIMHG-001～012全数标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；已归档专题、CSV、README、ASSET-INDEX、实体登记与TaskHistory。
- **安全边界：** 只验证本地TLS和SQLite参考注册表；注入Witness service仍是单进程Fake。没有真实CRL/OCSP responder、域外Trust Registry、生产Gateway、WORM、Root quorum、独立Continuity故障域或HSM/KMS。

## 6.12 Round126-TAI-21 — Durable External Trust Registry 与签名快照同步（计划）

- **问题：** Round105 ExternalTrustRegistry仍是InMemory实现；Round106 SQLite Anchor adapter依赖调用方注入该volatile registry，重启时需外部重建完全相同的信任状态。Round124 SQLite mTLS Client Trust Registry管理的是客户端证书principal，不等价于Witness Ed25519 attestation signer Trust Registry；两者职责不可混淆。
- **目标：** 为Round105 Witness signer Trust Registry提供独立于Witness/Anchor数据库的持久化参考适配器；支持完整审计状态恢复、受信发布者签名的snapshot导出/导入、严格revision单调与分叉检测，并将导入后的trust revision通过既有Anchor CAS显式同步后再接受新key。
- **实现范围：** 新增SQLiteExternalTrustRegistry，保持InMemoryExternalTrustRegistry兼容接口（revision/get_active/get_record/register_initial/rotate/revoke/verify_new_attestation）；持久化public key/fingerprint、key lifecycle、active key、trust revision及hash-linked audit；私钥不落库。新增签名snapshot envelope，使用独立publisher key签名；导入时必须通过域外pin的publisher key验证，拒绝旧revision、同revision不同digest、审计链断裂、状态摘要不符和非前缀历史；安装过程使用BEGIN IMMEDIATE事务。
- **跨域同步：** snapshot复制只传输完整公开信任状态及审计历史，不自动激活Anchor trust。目标SQLite Anchor必须按namespace使用expected anchor revision/digest调用synchronize_trust，并验证key的activation_anchor_revision正好绑定下一Anchor revision；所有待同步namespace完成之前不得宣称全局切换完成。任何Root/Anchor不可用或revision不一致时继续拒绝新key。
- **验证范围：** 初始注册/重启恢复、双签轮换、签名错误、key ID不可复用、单向撤销、revision CAS并发单赢家、审计/公钥状态篡改、签名snapshot验签、publisher pin错误、旧snapshot回滚、同revision分叉、合法前缀增量同步、非前缀导入拒绝、复制后Anchor trust CAS同步、同步前后旧/新key授权边界。
- **交付物：** `scripts/spare_parts_provider_grant_floor_witness_external_trust_registry_sqlite.py`、专项unittest、`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-external-trust-registry-snapshot-v1.csv`（14项场景）、专题文档、CH17/资源README、ASSET-INDEX、TaskPlan与TaskHistory更新。
- **验收标准：** registry重开后完整恢复；审计链和state digest每次读取/写入均验证；snapshot只能由独立pin的发布者公钥验签；导入只能推进revision且历史必须为本地可信前缀；同revision必须精确同digest；Anchor仅在显式CAS同步后更新trust revision/key；全部专项、全库Knowledge Quality、CH12 143项和strict lint通过。
- **生产与隔离边界：** 这是单机SQLite + 文件/字节snapshot的持久化/复制参考模型。多个本地数据库文件不构成独立管理域、物理故障域、quorum或跨主机linearizability；publisher签名私钥由测试/部署调用方外置传入，本轮不实现HSM/KMS/发布者认证、mTLS snapshot transport、双人身份验证、在线多副本共识或灾备演练。externally pinned minimum trust revision必须来自独立控制面；与snapshot/数据库共同回滚时不可检测。
- **依赖：** Round105 InMemoryExternalTrustRegistry/ExternalWitnessAnchor；Round106 SQLite Anchor persistence；Round116 External Monotonic Anchor Contract；Round124 Client Certificate Trust Registry职责边界。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；本地snapshot同步不等于生产跨故障域复制。


### Round126-TAI-21 — 最终验收

- **实现：** 新增 `SQLiteExternalTrustRegistry` 持久化Round105 Witness signer public-key trust state；支持完整审计链、状态摘要校验、双签轮换、单向撤销和多实例SQLite revision CAS。私钥未落库。
- **快照同步：** 新增Ed25519 publisher-signed RFC8785 snapshot；导入端要求外部publisher key pin及minimum trust revision，并拒绝回滚、同revision分叉、非前缀历史和审计/状态摘要不一致。复制后仍须按namespace调用Anchor trust synchronization，快照安装本身不激活新key。
- **版本语义修复：** 区分Registry全局trust revision与单个signer key enrollment revision；撤销RETIRING key推进全局revision但不使仍ACTIVE signer错误过期，Anchor必须先同步新全局高水位。
- **专项测试：** 18/18个新测试方法通过，覆盖ETTR-001～ETTR-014共14项矩阵场景。
- **CI：** [Knowledge Quality Run 46646825304](https://github.com/rexyll/cnc-knowledge/actions/runs/46646825304)，head `ef7328f4e1eb32d8b2943c46f4a7fce270936d87`，两个必需Job均completed/success；全库1418 tests / 40 skipped；CH12 143/143；结构/数据质量0 errors、5 warnings；strict knowledge lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **资源：** ASSET-000129 / ETTR-001～014全部标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；专题、CSV、CH17/资源README、ASSET-INDEX、ENTITY-REGISTRY与TaskHistory完成归档。
- **安全边界：** SQLite和本地snapshot副本不构成独立故障域、独立管理员、WORM或quorum；没有真实mTLS snapshot transport、HSM/KMS、生产publisher认证或跨主机linearizability。minimum trust revision必须由独立保护控制面提供。

## 6.13 Round127-TAI-22 — Root Continuity 3-of-5 Quorum Certificate 与域外高水位验证（计划）

- **问题：** Round117的Root/Continuity/client journal与Round111 backlog reconciler能发现单侧回滚、链损坏、position gap和fork；但当Root、Continuity、client journal连同各自本地备份被整体恢复到彼此一致的旧快照时，它们没有任何内部信息可以证明自己已过期。Round126的签名Trust Registry snapshot同样只能复制公开信任状态，尚未形成对Root/Continuity高水位的独立多成员见证。
- **目标：** 为已经完整验证的Root commit + Continuity entry连续前缀建立可验证的3-of-5成员签名高水位证书；每个成员以自己的文件型SQLite投票日志，对checkpoint位置/前驱摘要执行单步CAS并拒绝同位置双签；证书验证必须结合域外注入的minimum position/checkpoint digest，才能拒绝证书、快照和多数派存储同时回滚的旧状态。
- **实现范围：**
  1. 新增`scripts/spare_parts_provider_grant_floor_witness_root_continuity_quorum.py`，定义固定membership epoch、奇数成员集合、严格多数阈值、规范化checkpoint、成员签名投票、quorum certificate聚合和验证。
  2. Checkpoint逐项绑定service ID/epoch/cluster、Root position/commit ID/digest/previous digest、Continuity position/entry digest/previous digest、membership epoch及previous checkpoint digest；生成函数必须先通过现有Root完整日志与Continuity完整链验证，且只允许Root与Continuity共有的已确认位置。
  3. 新增`SQLiteRootContinuityQuorumReplica`：每成员单独SQLite文件；私钥由外部调用方注入，不落库；事务内验证本地历史、expected position/predecessor CAS、写入一个vote、推进本地单调高水位；相同位置/相同checkpoint精确重放幂等，相同位置不同checkpoint拒绝。
  4. Quorum certificate要求固定membership epoch内互不重复的成员签名，成员数不少于严格多数（5成员默认3）；任何成员未知、重复、签名无效、checkpoint不一致、certificate digest不匹配均拒绝。
  5. Verifier要求外部提供minimum checkpoint position及digest：允许精确同高水位read-back，或只接受其直接后继且previous digest精确匹配；低于floor、同位置分叉、跳过位置或错误前驱全部拒绝。该pin不得从被验证的证书或可回滚SQLite中自举。
- **不在本轮范围：** 不实现网络协议、成员发现、自动leader选举、动态membership变更、故障域/区域拓扑、真实Raft/Paxos、mTLS服务、WORM、HSM/KMS、远端控制面pin服务或生产部署。3-of-5只在本地独立SQLite文件和测试注入密钥上模拟多数派签名，不构成真实跨节点共识或独立管理员证明。
- **验证范围：** Root/Continuity对齐checkpoint生成；每成员vote重启恢复和exact replay；per-member CAS冲突/同位置equivocation拒绝；3-of-5通过与2-of-5失败；重复/未知/无效签名拒绝；多数派交集阻断同一前驱下的竞争后继certificate；外部floor拒绝低版本/同位置fork/跳号/错误前驱；成员日志篡改失败关闭；Root/Continuity backlog未对齐时禁止生成checkpoint。
- **交付物：** 新quorum reference模块、专项unittest、`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-continuity-quorum-v1.csv`（16项场景）、专题文档、CH17/资源README、ASSET-INDEX、TaskPlan、TaskHistory和实体登记。
- **验收标准：** 全部专项测试通过；每份certificate至少3个不同成员签名且所有签名绑定相同checkpoint；单成员对一个position最多接受一个checkpoint；Verifier严格执行外部floor；Root/Continuity完整链不匹配或存在未锚定backlog时不签发；全库Knowledge Quality、CH12 143项和strict lint全部通过。
- **安全与生产边界：** 本地SQLite投票日志可被整库回滚；若至少达到阈值的成员存储/密钥整体回滚或被控制，攻击者可能重建竞争证书。Quorum证书本身只能证明指定成员曾签署某checkpoint，不证明其后未发生更高commit。抗协同回滚仍依赖独立管理的minimum position/digest、透明日志/WORM或更高层Root-of-Roots；生产部署需真实跨区域节点、独立管理员/凭据/备份、远端共识和恢复演练。本轮所有测试只标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **依赖：** Round111 SQLiteRootAuthority / SQLiteRootContinuityAnchor / RootContinuityReconciler；Round116 External Monotonic Anchor Contract；Round117 Durable Root/Continuity/Client Journal；Round126 External Trust Registry snapshot与publisher pin模型。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；本地3-of-5签名模型不等于生产quorum或独立故障域。


### Round127-TAI-22 — 最终验收

- **实现：** 新增 `SQLiteRootContinuityQuorumReplica`、固定membership epoch、3-of-5严格多数证书及Ed25519 member vote；checkpoint逐字段绑定Root commit与Continuity entry并验证两条完整链。
- **单成员安全：** 每成员SQLite日志持久化唯一位置投票；exact replay返回原签名；同位置不同checkpoint、跳号、错误前驱均拒绝。成员每次签名前重新核验当前Root/Continuity head。
- **Quorum/rollback：** 3-of-5证书聚合和离线验签通过；外部minimum position/digest只接受精确read-back或直接后继；低版本、同位置fork、跳号和错误前驱拒绝。双分支测试验证共享position-1前缀后，3个已签分支A的成员拒绝分支B，分支B只获得2票，不能形成第二份quorum。
- **专项测试：** 16/16个专项测试方法通过，覆盖ETQ-001～ETQ-016共16项矩阵场景。
- **CI：** [Knowledge Quality Run 46650290707](https://github.com/rexyll/cnc-knowledge/actions/runs/46650290707)，head `b42fd90125dffffa519354cd6de09b0af0109182`，两个必需Job均completed/success；全库1434 tests / 40 skipped；CH12 143/143；知识结构/数据质量0 errors、5 warnings；strict knowledge lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **资源：** ASSET-000130 / ETQ-001～ETQ-016全部标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；专题、CSV、CH17/资源README、ASSET-INDEX、ENTITY-REGISTRY和TaskHistory已同步。
- **安全边界：** 本地SQLite投票日志、测试密钥不是生产独立信任域；没有真实Raft/Paxos、网络成员通信、跨区域节点、独立管理员/备份域、WORM、HSM/KMS或独立floor服务。成员数据库/密钥达阈值共同回滚仍可能产生竞争证书；抗协同回滚仍依赖更高层独立Root-of-Roots或可信floor。

## 6.14 Round128-TAI-23 — Root-of-Roots 外部高水位服务接口与签名回执（计划）

- **问题：** Round127已提供Root/Continuity双链checkpoint及3-of-5 quorum certificate，但minimum checkpoint position/digest仍由调用方带外注入；Round108虽定义独立Monotonicity Witness远端服务，Round116仍为本地Root/Continuity参考模型，两者尚未形成清晰的Root-of-Roots API切片。仅验证Root quorum certificate不能证明证书是最新的；一个保留合法签名密钥、却把服务自身状态回滚的Root-of-Roots仍可能签署旧head。
- **目标：** 定义一个独立服务的Root-of-Roots Monotonic High-Water接口，专门持久化Round127 quorum-certified checkpoint head。接口使用独立服务身份/epoch/cluster与Ed25519签名回执，提供显式Initialize、AdvanceCAS、GetHead、GetRequest；每个资源命名空间单调推进外部服务序列，并保存checkpoint position/digest、quorum certificate digest、前驱记录digest及request-id outcome。
- **实现范围：**
  1. 新增`scripts/spare_parts_provider_grant_floor_witness_root_of_roots_service.py`，定义RootOfRootsTrustPin、RootOfRootsExternalFloor、typed errors、transport-neutral Protocol、canonical request/record/receipt和离线receipt verifier。
  2. `InMemoryRootOfRootsService`仅作为本地conformance fake；固定service ID/epoch/cluster/key ID/trust revision/membership pin。该fake不能被描述为remote service或独立故障域。
  3. Initialize必须显式expected-absent，仅接受checkpoint position 1及zero predecessor；AdvanceCAS要求expected external sequence + record digest双字段CAS，且Root checkpoint position必须恰好+1，previous checkpoint digest必须等于当前外部floor。
  4. 每次写入先验Round127 quorum certificate，再原子记录外部sequence、Root checkpoint position/digest、certificate digest、membership epoch、previous record digest及request-id outcome；同request ID+同canonical request精确重放，payload/nonce变化则拒绝ID复用。
  5. Ed25519签名回执绑定service identity/epoch/cluster/key/trust revision、resource namespace、operation、request ID/digest、caller nonce、expected head、new external record/head及checkpoint certificate digest。GetHead/GetRequest读取响应也必须nonce绑定和签名。
  6. `verify_root_of_roots_receipt`从带外RootOfRootsTrustPin和RootOfRootsExternalFloor验证服务签名、nonce、request、record链、epoch和高水位；只接受floor精确read-back或直接后继。若同一服务数据库与密钥一起回滚，旧响应即使签名正确也因其sequence/record digest低于带外floor而拒绝。
  7. 为服务本身的共同回滚建立明确终端边界：真正的minimum Root-of-Roots floor必须由服务数据库/备份之外的HSM单调计数器、独立透明日志witness或独立治理服务保存；本轮只定义和测试消费该pin的接口，不实现物理硬件/外部生产服务。
- **不在本轮范围：** 不部署网络服务、不实现Raft/Paxos、不连接HSM/KMS/WORM/透明日志、不建立真实管理员/备份隔离域、不变更Production Unified schema-v2、不接入业务Restore/Cutover、不声明RPO/RTO。
- **验证范围：** 显式bootstrap/expected-absent；quorum certificate缺失/无效/旧证书拒绝；服务序列CAS单赢家；checkpoint跳号/同位置fork/错误前驱拒绝；request-id exact replay与payload/nonce冲突；签名回执服务身份/key/epoch/trust revision/nonce绑定；GetHead/GetRequest签名查询；服务状态恢复到旧快照但保留原签名key时，带外external floor拒绝旧回执；floor缺失或服务身份/epoch不匹配时fail-closed；未知提交结果按原request-id读取恢复。
- **交付物：** Root-of-Roots服务协议/本地reference fake模块、专项unittest、`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-of-roots-service-v1.csv`（19项场景）、专题文档、CH17/资源README、ASSET-INDEX、ENTITY-REGISTRY、TaskPlan与TaskHistory。
- **验收标准：** 19项场景均通过；所有变更响应的Ed25519签名可在固定带外pin下验证且绑定请求nonce；双字段CAS对并发单赢家；证书序列严格单调；恢复后的旧签名响应在带外floor下被拒绝；全库Knowledge Quality、CH12 143项和strict lint通过。
- **安全与生产边界：** 本地fake以进程内字典存储状态，重启会丢失；其功能只验证协议契约。即使未来服务使用共识集群，其签名也不自动证明新鲜度；如果Root-of-Roots及其唯一高水位证据共同回滚，仍无法检测。生产部署必须将service quorum、服务签名key、trust metadata、backup/restore operator和ultimate floor分域，终端floor保存在独立WORM/透明日志多witness或硬件单调根中，并完成真实网络分区、共同回滚、密钥失陷和恢复演练。
- **依赖：** Round108 Monotonicity Witness Service Protocol；Round116 External Monotonic Anchor Contract / 本地Root-Continuity Reference Model；Round127 Root Continuity Quorum Certificate。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；本地fake与独立服务生产部署严格区分。


### Round128-TAI-23 — 最终验收

- **实现：** 新增 `RootOfRootsService` transport-neutral Protocol 与 `InMemoryRootOfRootsService` conformance fake；提供显式expected-absent Initialize、AdvanceCAS、签名GetHead/GetRequest、request-id幂等记录、外部sequence/record/checkpoint双字段CAS、Ed25519 nonce-bound receipt与离线验签器。
- **身份绑定修正：** Round127 quorum checkpoint已扩展为成员签名覆盖 `witness_id`、`namespace_id`、`namespace_generation`；Root-of-Roots request/record/head及回执验签也绑定同一三元组。服务拒绝有效但属于其他namespace/generation的证书。
- **防回滚：** 测试将服务状态恢复到position 1而保留相同合法服务签名密钥，证明旧GetHead回执仍可密码学验签，但当调用方带外floor已推进到position 2时必须拒绝该响应。签名真实性不等于状态新鲜度。
- **专项测试：** 19/19专项测试方法通过，覆盖ETRO-001～ETRO-019共19项矩阵场景。
- **CI：** [Knowledge Quality Run 46655512524](https://github.com/rexyll/cnc-knowledge/actions/runs/46655512524)，head `294b6179988bd712e238d498bbef6af0e4e6eef4`，两个必需Job均completed/success；全库1453 tests / 40 skipped；CH12 143/143；知识结构/数据质量0 errors、5 warnings；strict knowledge lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **资源：** ASSET-000131 / ETRO-001～ETRO-019全部标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；专题、CSV、CH17/资源README、ASSET-INDEX、ENTITY-REGISTRY和TaskHistory已同步。
- **生产边界：** `InMemoryRootOfRootsService`只在当前进程内存持有状态，并非remote service、consensus cluster或独立备份域。没有mTLS transport、真实Root quorum部署、HSM/KMS、WORM/透明日志、独立管理/恢复凭据或物理单调计数器；若服务及唯一ultimate floor共同回滚，仍不可检测。Production Unified schema-v2未接入，本轮不授权Restore/Cutover或任何业务状态变更。

## 6.15 Round129-TAI-24 — Root-of-Roots mTLS HTTPS Transport Adapter与动态证书授权（计划）

- **问题：** Round128提供transport-neutral Root-of-Roots Protocol及本地内存fake，但没有网络传输、客户端工作负载认证或可复用的服务端请求入口。Round125的mTLS Gateway已有真实TLS socket peer identity、SQLite durable certificate registry、逐请求scope授权和fail-closed HTTP解析，但其协议是旧Remote Witness record API，不能直接承载Root-of-Roots签名receipt和Quorum checkpoint schema。
- **目标：** 新增Root-of-Roots专用mTLS HTTPS服务端与HTTP client transport。服务端在解析业务body之前读取真实TLS peer leaf并验证当前Trust Registry；每个请求对witness、registry namespace scope和operation执行授权。路由目标固定绑定一个Root-of-Roots业务namespace/generation，POST body中的resource三元组必须与配置完全匹配。客户端只传输规范JSON与原始签名receipt，不替代Round128的离线签名/外部floor verifier；unknown outcome必须GetRequest原ID恢复，禁止自动重放mutation。
- **实现范围：**
  1. 新增`scripts/spare_parts_provider_grant_floor_witness_root_of_roots_mtls_http.py`，定义RootOfRootsHTTPNamespace：witness ID、真实业务namespace路径、namespace generation，以及Trust Registry可表示的route namespace scope。
  2. 新增`create_root_of_roots_mtls_http_server`：只接受TLS server SSLContext、CERT_REQUIRED、TLS 1.2+；只开放Initialize、AdvanceCAS、GetHead、GetRequest四个路由；GET query精确字段、POST strict JSON、重复key/non-finite/body size/Transfer-Encoding/伪造principal header拒绝；peer认证和授权必须先于读取POST body。
  3. 复用Round124/125的`SQLiteRemoteWitnessTrustRegistry.authenticate_tls_socket`，每请求实时读取状态；支持动态证书注册、轮换、撤销/disabled和逐Witness/route namespace/operation scope；Registry损坏或不可用必须fail-closed。
  4. 新增`HTTPSRootOfRootsTransport`：使用标准证书链校验的TLS client context、受信CA和显式client certificate；提供initialize/advance_cas/get_head/get_request；不自动重试POST、不自行更新external floor、不代替上层验签。
  5. HTTP body中的业务resource身份(witness_id、namespace_id、namespace_generation)必须匹配固定HTTP route target；registry route namespace scope是独立授权别名，仅用于将短scope映射到目标业务namespace，不能取代Round128 resource三元组。
  6. 定义最小错误映射与超时语义：400非法输入、401 peer证书不可接受、403 scope拒绝、404未知路径、405不支持method、409 CAS/idempotency conflict、503 Registry或Root-of-Roots不可用、504 unknown outcome；响应不泄露证书/密钥/请求数据。
  7. 添加真实loopback TLS socket conformance tests：有效证书round trip、未注册peer在service调用前拒绝、动态撤销/注册、operation scope deny、principal header spoof、body/route namespace mismatch、重复JSON key、query重复字段、body过大、无客户端证书握手拒绝、lost POST response按原request ID GetRequest恢复。
- **不在本轮范围：** 不部署公网服务、不宣称HTTP/2（本轮仅HTTP/1.1 over TLS）、不实现Raft/Paxos或真实Root-of-Roots远端后端、不引入容器/Kubernetes、SPIFFE、生产PKI/CA、真实CRL/OCSP responder、HSM/KMS/WORM、mTLS跨区域运营或生产独立管理域；不接入Production Unified schema-v2。
- **验证范围：** 14项HTTP/mTLS专项测试；服务端确实由SSLSocket peer cert取身份而非header；Registry动态状态逐请求生效；未授权/无效身份不会调用Root-of-Roots service；transport对成功返回保持原始receipt并正确处理409/503/504；全库Knowledge Quality、CH12 143项和strict lint通过。
- **交付物：** Root-of-Roots mTLS HTTPS server/client transport reference module、专项unittest、`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-of-roots-mtls-http-v1.csv`（15项场景）、专题文档、CH17/资源README、ASSET-INDEX、ENTITY-REGISTRY、TaskPlan与TaskHistory。
- **安全与生产边界：** Round124 SQLite trust registry仍是本地数据库和同一管理/备份域；本轮TLS CA/leaf为临时测试证书，服务端Root-of-Roots依然是注入的Round128 fake。TLS peer authentication不代表生产证书生命周期治理；mTLS不能补足独立共识、WORM、HSM、ultimate floor或管理员/备份隔离。HTTP/1.1 server本地运行通过不等于公网部署安全评估或生产容量/DoS证明。
- **依赖：** Round124 Durable Remote Witness Trust Registry；Round125 Remote Witness mTLS HTTP Gateway；Round128 Root-of-Roots Service Protocol与signature receipt verifier。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；本地HTTPS集成不代表生产PKI或独立信任域。


### Round129-TAI-24 — 最终验收

- **实现：** 新增 `create_root_of_roots_mtls_http_server` 与 `HTTPSRootOfRootsTransport`，只提供HTTP/1.1 over TLS的Initialize、AdvanceCAS、GetHead和GetRequest四类操作；未宣称HTTP/2。
- **身份和授权：** 服务端使用真实TLS SSLSocket peer leaf DER调用Round124 SQLite Trust Registry；每请求重新校验当前注册表并按witness、registry route namespace和operation授权；拒绝伪造principal header。route namespace alias与业务namespace路径/generation分离，POST body resource三元组必须匹配固定配置。
- **HTTP安全：** POST先认证/授权再读取body；拒绝无client certificate、重复JSON key、重复query、非JSON content-type、Transfer-Encoding、超限body、principal body/header、未知route和不支持method；错误映射包含401/403/400/404/405/409/503/504；mutation transport不自动重试。
- **专项测试：** 15/15专项测试方法通过，覆盖ETRM-001～ETRM-015共14项矩阵场景：真实TLS四操作、未知证书、动态撤销/注册、scope拒绝、namespace/generation绑定、strict JSON/query、body limit、无客户端证书、method/route allowlist、409 no-retry，以及POST提交成功但HTTP响应丢失后以504/GetRequest原ID恢复、不自动重发。
- **CI：** [Knowledge Quality Run 46659881443](https://github.com/rexyll/cnc-knowledge/actions/runs/46659881443)，head `393bf2cab0548c4cd36ceb41d26e1feebb007a89`，两个必需Job均completed/success；全库1468 tests / 40 skipped；CH12 143/143；知识结构/数据质量0 errors、5 warnings；strict knowledge lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **资源：** ASSET-000132 / ETRM-001～ETRM-014全部标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；专题、CSV、CH17/资源README、ASSET-INDEX、ENTITY-REGISTRY和TaskHistory已同步。
- **生产差距：** 测试CA/leaf为临时证书；Trust Registry为本机SQLite；Root-of-Roots后端为测试double。未实现公网部署、HTTP/2、真实生产PKI/CRL/OCSP、SPIFFE、HSM/KMS/WORM、独立备份/管理员域、真实共识或ultimate floor；未接入Production Unified schema-v2。


- **Unknown outcome补充验收：** ETRM-015模拟服务先记录AdvanceCAS请求，再丢失HTTP响应；Gateway返回504；HTTP transport不自动重试；客户端以同一request_id/request_digest和新challenge nonce调用GetRequest，成功读取原始COMMITTED结果。

## 6.16 Round130-TAI-25 — SQLite Durable Root-of-Roots Service Reference Adapter

- **问题与背景：** Round128的`InMemoryRootOfRootsService`和Round129的mTLS HTTPS Gateway已覆盖协议与本机网络入口，但服务状态仍只保存在进程内存。进程退出会丢失external sequence、record history和request idempotency结果；当前Gateway测试double不是可重启的持久化服务后端。
- **目标：** 在不改变Round128请求、record、receipt和离线验签协议的前提下，实现一个本机SQLite持久化Root-of-Roots参考适配器，继续实现`RootOfRootsService` Protocol，可直接注入Round129 HTTPS Gateway。明确证明“事务持久化/重启恢复”不等于“独立远端单调锚”。
- **基线：** Round129最终归档后main HEAD；本任务只在`main`实施，不创建分支。实现前再次确认远端HEAD，提交时采用非强制fast-forward更新。
- **实现范围：**
  1. 新增`SQLiteRootOfRootsService`，兼容`initialize`、`advance_cas`、`get_head`、`get_request`接口；复用Round128规范化、证书验证、record构造和Ed25519 receipt签名逻辑，不复制或改变协议字段。
  2. 使用持久文件型SQLite数据库；拒绝`:memory:`和URI/shared-cache模式；启用WAL、foreign keys、busy timeout与适当同步级别；数据库不可访问、损坏或schema不兼容时fail-closed。
  3. 首次建库时固定service_id、service_epoch、cluster_id、key_id、trust_revision、服务公钥指纹及quorum membership epoch/成员公钥集合摘要。后续启动若任一配置不一致必须拒绝，不允许静默更换身份/成员集合。
  4. 持久化按(witness_id, namespace_id)隔离的record链、namespace_generation、head元数据，以及(request_id, request_digest, 原始规范request、原始签名receipt)幂等结果；历史record与request结果必须在同一个事务内落盘。
  5. Initialize/AdvanceCAS采用`BEGIN IMMEDIATE`作为SQLite单写线性化点；事务内重新读取并完整验证当前链，比较external sequence、record digest、checkpoint position和checkpoint digest四字段CAS，验证quorum certificate，生成record和nonce-bound receipt，并原子写入record、head与request结果。多实例竞争时只能有一个CAS赢家。
  6. 所有读操作从数据库事务读取当前状态，不依赖构造时缓存；读取前验证完整连续record链、record digest、前驱record/checkpoint digest、namespace generation稳定性、request/record一一对应、规范request digest、已存receipt签名和meta head一致性。
  7. 精确重放相同request返回完全相同的已持久化签名receipt；request ID被不同nonce或payload复用时拒绝；GetRequest在服务重启后可恢复原COMMITTED receipt/record，并使用新nonce签发当前head绑定的查询receipt。
  8. 通过Round129 HTTPS Gateway进行端到端注入测试，证明TLS peer授权、SQLite事务和Root-of-Roots协议组合不改变现有HTTP wire contract。
- **专项验证矩阵：** ASSET-000133 / ETROS-001～ETROS-019，至少覆盖：文件重启恢复、精确receipt重放、请求ID payload/nonce冲突、跨实例并发CAS、初始化唯一性、四字段CAS、generation固定、membership/service trust pin漂移拒绝、record/receipt/request行篡改、链缺口/重排/分叉、meta head篡改、旧数据库快照恢复的已知盲区、GetRequest重启恢复、SQLite锁/不可用失败关闭、HTTPS Gateway真实TLS端到端。
- **交付物：** `scripts/spare_parts_provider_grant_floor_witness_root_of_roots_service_sqlite.py`；对应unittest；`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-of-roots-sqlite-v1.csv`；专题设计文档；CH17 README、资源README、ASSET-INDEX、ENTITY-REGISTRY、TaskPlan与当日TaskHistory同步。
- **验收标准：** 19项矩阵均有实际测试证据；单库重启与多实例CAS通过；所有持久化签名结果可以按原pin重新验签；数据库局部篡改、链缺口和trust drift均fail-closed；Round129 HTTPS Gateway的Initialize/AdvanceCAS/GetHead/GetRequest集成测试通过；全库Knowledge Quality、CH12数值资源测试和strict lint全部通过后才标记DONE。
- **安全、运行与生产边界：** 本适配器仍是单机SQLite参考实现，不是远端服务、Raft/Paxos共识集群、WORM、独立备份域或生产防回滚根。SQLite数据库、WAL、文件系统快照和备份仍可被同一管理员/恢复域共同回滚；共同恢复到内部一致的旧快照无法由本适配器自身发现。真正anti-rollback仍依赖服务数据库/备份之外独立保存的Root-of-RootsExternalFloor，以及经独立管理和故障域部署的服务quorum、密钥、审计归档与恢复控制。
- **验收结果：** Final: both required CI jobs completed/success; repository unit suite 1503 tests / 41 skipped (1462 passed); CH12 numerical resource job success; CH17 offline simulation 30/30 with 0 failures, external_connections=NO and writes=NO; knowledge structure/data quality 0 errors / 5 warnings; strict knowledge lint 0 errors. ETROS-001～ETROS-019 all covered and passed. Status LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION.
- **失败修正记录：** 首次补强覆盖的Run 46665481832仅因链缺口测试期望错误码与实际fail-closed错误码不一致而失败；修正为断言实际错误码，并将GetRequest恢复验证放到服务重启之后。最终Run 46665910561通过。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## 6.17 Round131-TAI-26 — Independently Custodied Root-of-Roots External Floor Authority

- **问题与背景：** Round128～Round130已形成Root-of-Roots quorum checkpoint、签名receipt、mTLS HTTPS transport和可重启SQLite服务。客户端反回滚验证仍由调用方传入普通\`RootOfRootsExternalFloor\`四字段对象；该对象的来源、独立持久化、恢复与幂等更新协议尚未形成可测试的服务边界。若该floor只保存在Root-of-Roots数据库、同机配置或同一备份域，服务与floor共同回滚时，旧状态仍可能被接受。
- **目标：** 定义一个独立于Root-of-Roots业务服务的External Floor Authority协议，并提供明确标记为\`local_only\`的SQLite参考实现和客户端协调器。Root-of-Roots写成功后，客户端必须先验签并对照当前floor，再以CAS将新record推进到External Floor Authority；服务提交结果未知时用同一request identity恢复，禁止盲目重放。
- **基线：** main HEAD在Round130最终验证之后；只在\`main\`操作，不创建新分支。
- **协议与数据模型：**
  1. 新增\`RootOfRootsExternalFloorAuthority\` Protocol，至少提供\`initialize_floor\`、\`advance_floor_cas\`、\`get_floor\`、\`get_request\`四操作；scope固定绑定witness ID、业务namespace和namespace generation。
  2. External Floor Authority独立拥有service ID/epoch、cluster ID、signing key ID、trust revision和Ed25519 receipt signing key；客户端另行持有该Authority trust pin。该pin不得从Authority数据库、Root-of-Roots数据库或普通备份中自动学习。
  3. Authority配置同时固定Root-of-Roots service trust pin。推进floor时必须验证来源receipt的签名、service identity、operation、nonce、request ID/digest、业务namespace/generation、record与当前head绑定；拒绝未签名record或仅由调用者声称的digest。
  4. Floor状态保存external sequence、record digest、checkpoint position和checkpoint digest四字段。Bootstrap必须显式expected-absent且四字段为zero；后续推进必须从当前四字段恰好前进一步，前驱record/checkpoint digest必须一致，不允许跳跃、分叉或倒退。
  5. Authority为每个推进请求保存规范请求、request digest和原始签名receipt；相同request exact replay返回同一receipt，不同payload/nonce复用request ID拒绝。提供GetRequest以恢复floor更新响应丢失后的提交结果。
  6. Authority每次响应签发nonce-bound Ed25519 receipt，绑定Authority身份/epoch/cluster/key/trust revision、namespace/generation、请求身份以及floor四字段；客户端必须使用out-of-band pin验签。
  7. 客户端协调器执行：读取并验Authority当前floor → 使用该floor验证Root-of-Roots签名receipt → 将可验证的record推进Authority → 校验Authority签名推进receipt → 返回已确认的双层提交结果。unknown outcome只用原request ID/digest查询恢复；不自动重放任何mutation。
  8. 定义恢复顺序：Root-of-Roots服务先提交但floor未更新时，允许通过原request identity/GetRequest恢复证据后补推进floor；floor已更新而Root-of-Roots服务回滚时必须拒绝旧head；同一主机的双数据库共同回滚仍不能被本地参考实现自证。
  9. 明确处理floor滞后多个已提交record的情况：例如服务head已到n+1而floor仍为n-1时，Authority不能一次性跳到head；必须通过服务签名的目标request evidence逐条验证并推进n，再验证并推进n+1。专用record-evidence verifier必须将查询结果record与当前service head分开处理：目标record必须恰好是floor的下一条且previous digest匹配；head可以高于目标record，但必须身份/namespace一致且不得低于目标record。不得因head ahead把可逐条验证的历史record误判为fork，也不得绕过中间record。
  10. 增加Root-of-Roots签名`GetRecord(external_sequence)`查询及mTLS GET路由/GET_RECORD权限；它按sequence返回指定历史record和当前head，客户端使用独立record-evidence verifier验证目标record，而不要求当前head必须等于目标record。
  11. GetRequest响应未知、GetRecord历史record查询、连续多次提交和并发写入测试必须覆盖“floor catch-up”；原始request ID/digest在整个恢复中保持不变，mutation不自动重放。
- **实现范围：** 新增\`scripts/spare_parts_provider_grant_floor_witness_external_floor_authority.py\`与客户端协调器；使用文件型SQLite参考存储，启用WAL/FULL synchronous/foreign keys/busy timeout/事务CAS，固定Authority和Root-of-Roots trust pin；本轮不实现生产云KMS/HSM、远端共识或公网mTLS服务端。
- **专项验证矩阵：** ASSET-000134 / ETFA-001～ETFA-022，覆盖expected-absent bootstrap、Root service receipt验签、Authority receipt验签、四字段CAS、namespace/generation隔离、服务/Authority trust pin漂移、精确幂等、request ID冲突、unknown outcome GetRequest、Root commit后floor补推进、Root数据库旧快照回滚被新floor拒绝、两Authority实例竞争单赢家、receipt/request/floor链篡改、缺口/分叉/跳跃/旧值、Authority自身共同快照回滚盲区及客户端fail-closed协调。
- **交付物：** External Floor Authority Protocol/SQLite参考模块、客户端协调器、专项unittest、\`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-external-floor-authority-v1.csv\`、专题设计文档、KNOW/ASSET/REL结构化记录，并同步本章README、资源README/ASSET-INDEX、ENTITY-REGISTRY和当日TaskHistory。
- **验收标准：** ETFA-001～ETFA-022全部有可重复测试证据；floor落后多个已提交record时必须逐条catch-up、不得跳跃；Root-of-Roots receipt未验签或namespace/generation不匹配不得推进floor；CAS必须恰好前进一步；重启和unknown outcome可恢复且不重复提交；独立floor保持较新时能够拒绝Root服务旧快照；Authority自身共同回滚限制被测试并明确标注；全库Knowledge Quality、CH12数值资源与strict lint全部通过。
- **安全与生产边界：** 两个SQLite文件、两个本地进程或两把不同软件密钥不构成真正独立故障域。此轮只验证接口契约、CAS、验签与恢复路径；真正独立防回滚仍要求Authority部署在不同管理/存储/备份故障域，Authority trust pin由独立渠道配置，必要时由TPM/HSM/KMS/WORM/透明日志及独立管理员/恢复流程保护。Authority若与其唯一trust pin共同回滚，仍需要更高层可信根；不得将local-only参考测试标为生产认证。
- **实现与测试：** 新增`scripts/spare_parts_provider_grant_floor_witness_external_floor_authority.py`，实现独立Authority trust pin、Root service trust pin绑定、Ed25519 nonce-bound receipts、SQLite WAL/FULL事务CAS、request/receipt持久化、完整链重验、unknown-outcome GetRequest恢复和`RootOfRootsExternalFloorCoordinator.catch_up_from_root_service`。Root-of-Roots增加签名GetRecord历史查询、record-evidence verifier与mTLS GET_RECORD scope；Authority按floor+1逐条获取和推进历史record，目标record与当前head分离。
- **专项测试：** 新增27项External Floor Authority单元测试；覆盖bootstrap、双trust pin、四字段CAS、精确幂等、unknown outcome、重启恢复、锁超时、双实例单赢家、存储篡改、Root service rollback、Authority/common snapshot rollback盲区、多条GetRecord逐条catch-up及服务head回退；另有Root GetRecord签名验证和mTLS route/transport scope测试。
- **最终CI：** [Knowledge Quality Run 46675469645](https://github.com/rexyll/cnc-knowledge/actions/runs/46675469645)，head `b36c7e2d3a8a66391abb2f110a4af27c5aede9de`；两个必需Job均completed/success；全库1559 tests / 41 skipped；CH12数值资源Job success；知识结构/数据质量0 errors / 5 warnings；strict knowledge lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。ETFA-001～ETFA-022均有自动化证据。
- **中间失败修正：** 早期运行暴露Root GetRecord错误类型映射、GET_REQUEST期间head ahead校验及历史record验证边界问题；已修正为签名验证/范围错误统一fail-closed，并在最终Run通过。早期失败运行未计为验收通过。
- **生产差距：** External Floor Authority目前是独立软件身份和独立本地SQLite文件的参考服务；两个SQLite/进程/软件密钥并不构成独立管理、存储或备份故障域。Authority与其trust pin/签名key共同回滚时仍需更高层out-of-band root。未部署远端共识、WORM、TPM/HSM/KMS、生产PKI或跨管理员故障域，不是生产防回滚认证。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## 6.18 Round132-TAI-27 — Offline Trust Root and Dual-Service TrustPin Bundle Bootstrap/Rotation

- **问题与背景：** Round128～Round131已建立Root-of-Roots和External Floor Authority两个独立服务身份、out-of-band trust pin消费接口及双层签名验证。当前pin仍由部署者以外部输入提供；缺少统一的签发、分发、轮换、撤销、恢复和防回滚协议。若运维直接从当前服务或服务数据库学习新公钥，攻击者可能用被替换的服务身份覆盖客户端pin。
- **目标：** 设计并实现一个独立Offline Trust Root（OTR）及双服务TrustPinBundle机制。OTR成员阈值签名批准Root-of-Roots和External Floor Authority公钥/epoch/trust revision；客户端仅信任独立预置的OTR根成员集合及其阈值，不得从两个业务服务或普通SQLite数据库自动学习OTR根。
- **协议与数据模型：**
  1. 新增\`TrustRootPinSet\`：绑定OTR authority ID、root-set revision、成员ID/Ed25519公钥、奇数成员集合及严格多数阈值。OTR成员私钥不得进入仓库、数据库、CI日志或应用环境配置。
  2. 新增规范化\`TrustPinBundle\`：包含bundle sequence、previous bundle digest、root-set revision、issued/not-before/expiry UTC时间、scope、Root-of-Roots service pin、External Floor Authority pin、rotation/revocation reason和签名集合；签名采用RFC8785 canonical JSON及独立domain separator。
  3. Bootstrap必须显式expected-absent、sequence=1和zero previous digest；客户端必须使用预置OTR root set验证阈值签名后才可安装。
  4. 正常服务key轮换必须严格增加service trust revision，并保留旧bundle作为可验证历史；服务epoch变化、key ID变化、公钥指纹变化均须由新bundle显式授权。
  5. 紧急撤销/疑似key compromise允许跳过旧service key的交叉签名，但仍必须获得OTR阈值批准；被撤销key/epoch不得从旧bundle重放恢复。
  6. OTR root成员集合本身的轮换必须由旧root threshold和新root threshold双重签名的RootSetTransition批准，且sequence/previous digest连续。若旧root quorum整体失陷或共同回滚，不能靠同一bundle自证修复，必须有更高层人工/out-of-band recovery ceremony。
  7. Bundle安装只接受恰好下一个sequence并匹配previous bundle digest；同序列不同digest视为fork，低序列或跳跃拒绝；安装成功后持久化完整bundle与digest。
  8. Bundle的service scope固定绑定service role、service ID、cluster ID、epoch、key ID、trust revision、公钥与fingerprint；客户端业务namespace/generation白名单不得由服务响应放宽。
  9. Bundle有效期检查使用明确注入的可信UTC时间源；本地wall clock不可信或时间不在有效窗内时fail-closed。过期bundle不可用于新安装，但已安装bundle仍可用于历史审计验证。
  10. 设计离线文件/签名介质分发流程与审计清单；本轮不提供生产云HSM/KMS、TPM quote、WORM、远端OTR API或真实多管理员设备。
- **实现范围：** 新增\`scripts/spare_parts_provider_grant_floor_witness_external_trust_pin_bundle.py\`，实现OTR pin set、阈值签名bundle verifier、RootSetTransition verifier和local-only SQLite append-only bundle registry；提供明确调用方输入的UTC时间与当前bundle floor；不保存OTR成员私钥。
- **专项验收矩阵：** ASSET-000135 / ETTB-001～ETTB-022，覆盖bootstrap、阈值签名、未知/重复成员、canonical digest、sequence/previous digest、scope、UTC有效窗、正常key rotation、epoch升级、紧急撤销、旧bundle重放、同序列fork、缺失签名、root-set双阈值轮换、旧root compromise recovery boundary、SQLite重启/篡改/多实例CAS、共同快照回滚盲区、无可信时间时fail-closed。
- **交付物：** OTR/TrustPinBundle protocol与SQLite参考实现、专项unittest、\`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-external-trust-pin-bundle-v1.csv\`、专题设计文档、KNOW-000071/ASSET-000135/REL-000243，并更新CH17 README、资源README/ASSET-INDEX、ENTITY-REGISTRY与当日TaskHistory。
- **验收标准：** ETTB-001～ETTB-022逐项具有可重复测试证据；非OTR阈值签名、scope错配、过期/未生效bundle、旧sequence、fork、跳跃、被撤销service key均拒绝；普通轮换与紧急撤销只接受显式OTR批准；root-set轮换验证双阈值；SQLite恢复和并发安装严格单赢家；全库Knowledge Quality、CH12数值资源和strict lint全部通过。
- **安全与生产边界：** 本地签名成员和SQLite registry只是协议conformance模型，不证明不同组织/管理员/硬件故障域真实存在。生产必须把OTR私钥分持于独立管理员/设备，使用硬件保护、离线签名、双人/多方审批、独立审计和恢复介质；root key与其唯一bootstrap pin共同失陷/回滚仍需更高层恢复根。不得将local-only验证标成生产PKI或抗国家级攻击认证。
- **实现结果：** 新增`scripts/spare_parts_provider_grant_floor_witness_external_trust_pin_bundle.py`，实现仅接受OTR公钥TrustRootPinSet的阈值签名验证、RFC8785 bundle digest、双service pin scope校验、正常轮换/紧急撤销、永久retired/revoked key拒绝、可信UTC和最大有效期、旧/新root set双阈值RootSetTransition，以及local-only SQLite WAL/FULL事件registry。OTR私钥不被模块接受或持久化。
- **Registry强化：** 安装同时要求expected event sequence/digest CAS；exact bundle/transition replay返回REPLAYED；registry以digest链重验历史事件；bootstrap root/scope配置行不可更新/删除；配置缺失但存在历史事件时拒绝重建。root-set transition禁止revision复用和threshold降低。
- **专项测试：** `tests/test_spare_parts_provider_grant_floor_witness_external_trust_pin_bundle.py`共42项测试，覆盖ETTB-001～ETTB-022全部场景，包括OTR quorum失陷边界、bootstrap配置丢失、exact replay、并发单赢家、共同快照回滚盲区。
- **最终CI：** [Knowledge Quality Run 46682301487](https://github.com/rexyll/cnc-knowledge/actions/runs/46682301487)，head `24348192afdfa1d4f0b959996b798030105efdc8`；两个必需Job均completed/success；全库1601 tests / 41 skipped；CH12数值资源Job success；知识结构/数据质量0 errors / 5 warnings；strict knowledge lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **生产差距：** OTR仍是协议conformance模型，私钥离线分持、独立管理员/硬件故障域、独立时间源和恢复介质未部署。SQLite registry与客户端唯一bootstrap root set共同回滚仍需要更高层可信根；本轮不是生产PKI/HSM/KMS/TPM/WORM或国家级抗攻击认证。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## 6.19 Round133-TAI-28 — Atomic TrustPinBundle Runtime Consumer and Dual-Service Typed Pin Snapshot

- **问题与背景：** Round132已提供Offline Trust Root、TrustPinBundle和local-only SQLite registry；Registry的\`get_active_service_pins(trusted_now_utc)\`返回双服务原始字典。Round128 Root-of-Roots客户端和Round131 External Floor Authority协调器则分别要求不同的强类型trust pin。当前缺少正式的runtime adapter把同一个已验证bundle的两个pin原子转换为typed pair，并携带bundle digest、sequence、root-set revision、scope和有效期元数据。若调用方分开读取两类pin、缓存过期对象或自行拼接字典，可能形成跨bundle混合信任状态。
- **目标：** 新增TrustPinBundle Runtime Consumer，提供同一SQLite读事务获取的不可变双服务RuntimeTrustPinSnapshot，将两个service pin强类型转换，并在同一个snapshot中创建Round131协调器。每个顶层操作必须显式注入trusted UTC并获取一次新snapshot；两个pin必须来自同一bundle，不从服务响应、普通配置或服务数据库补齐。
- **协议与数据模型：**
  1. 扩展SQLiteTrustPinBundleRegistry，增加\`get_active_service_pin_snapshot(trusted_now_utc)\`；在一个只读事务中校验bootstrap config、重放/验签完整event链、取current bundle及两个service pins、校验not-before/expiry，并返回bundle sequence/digest、root-set revision/digest、scope、有效窗和双服务原始pin。不得先调用get_active_service_pins再调用get_state分两次读取。
  2. 新增不可变\`RuntimeTrustPinSnapshot\`：包含RootOfRootsTrustPin、RootOfRootsExternalFloorAuthorityTrustPin、bundle sequence/digest、root-set revision/digest、scope、issued/not-before/expiry及本次装载trusted UTC；snapshot digest绑定所有元数据及两个typed pin身份/公钥指纹。
  3. Root-of-Roots pin转换绑定service ID、service epoch、cluster ID、key ID、trust revision和32-byte raw Ed25519 public key；External Floor Authority pin转换绑定对应authority ID/epoch/cluster/key/revision与32-byte raw key。
  4. 转换时严格base64解码、规范重编码、SHA-256 fingerprint复核；service role必须恰好各一个；双服务service ID及public-key fingerprint不得相同；字段缺失、未知字段、scope mismatch或fingerprint mismatch fail-closed。
  5. 新增TrustPinBundleRuntimeConsumer，固定expected scope；\`load_snapshot(trusted_now_utc)\`每次从Registry的一次原子snapshot读取构造typed pair；\`build_operation_context(..., trusted_now_utc)\`使用同一个RuntimeTrustPinSnapshot同时构建RootOfRootsExternalFloorCoordinator。禁止传入一新一旧两个独立pin。
  6. RuntimeTrustPinSnapshot必须为冻结/不可变结构；保存bundle sequence/digest和expires_at，提供显式时间检查。运行时调用方在每个新的顶层操作开始时重新构造context，不得跨bundle rotation或expiry长期缓存context。
  7. bundle轮换时两个service pins必须整体切换：新context要么看到旧bundle完整pair，要么看到新bundle完整pair，不得出现一半新pin、一半旧pin；正在执行的单个顶层操作使用其启动时captured snapshot，不在操作中途分别刷新某一pin。
  8. 本轮不提供后台轮询或自动替换正在运行的RPC对象；不从Root/Authority服务失败响应中学习新key，不自动降级到registry audit get_state或host配置。
- **实现范围：** 修改\`scripts/spare_parts_provider_grant_floor_witness_external_trust_pin_bundle.py\`，增加单事务runtime snapshot；新增typed runtime consumer/snapshot模块\`scripts/spare_parts_provider_grant_floor_witness_trust_pin_runtime.py\`，复用RootOfRootsTrustPin与RootOfRootsExternalFloorAuthorityTrustPin以及Round131 coordinator；实现仅local-only。
- **专项验收矩阵：** ASSET-000136 / ETRC-001～ETRC-018，覆盖单事务双pin snapshot、强类型字段转换、Base64/fingerprint、role/identity/key分离、scope绑定、trusted UTC、not-before/expiry、bundle/root revision摘要绑定、同bundle coordinator构造、bundle rotation原子切换、无bundle/registry不可用、历史get_state禁止runtime fallback、snapshot不可变、context重新装载、SQLite restart/tamper/并发rotation及无半更新观察。
- **交付物：** runtime consumer模块、Registry原子snapshot API、18项专项unittest、ETRC CSV矩阵、KNOW-000072/ASSET-000136/REL-000244，Round133专题文档及本章README/资源README/ASSET-INDEX/ENTITY-REGISTRY/TaskHistory同步。
- **验收标准：** ETRC-001～ETRC-018全部映射可重复测试；每个snapshot只能含来自同一bundle的两个typed pins；强类型字段、公钥字节和fingerprint完全匹配；过期/未生效、scope错配、registry不可信或部分pin均拒绝；bundle rotation并发观察不能形成混合pair；全库Knowledge Quality、CH12数值资源及strict lint通过。
- **生产与部署边界：** SQLite读事务只能保证本地Registry内部一致性，不提供跨主机共识或WORM；typed snapshot不是远端管理员/硬件故障域证据。生产仍需OTR私钥离线分持、独立客户端bootstrap root set、独立时间源和管理员/备份域；OTR quorum与唯一bootstrap root共同回滚需要更高层恢复根。不得将local-only测试标记生产PKI认证。
- **实现与测试：** `SQLiteTrustPinBundleRegistry.get_active_service_pin_snapshot(trusted_now_utc)`在单一只读事务中完成bootstrap配置校验、完整事件链重放/验签、当前bundle读取、有效期检查和双service pin成对返回。新增`scripts/spare_parts_provider_grant_floor_witness_trust_pin_runtime.py`，将同一snapshot转换成不可变`RuntimeTrustPinSnapshot`，严格解码32-byte Ed25519公钥、重算fingerprint，并在同一snapshot中构造Round131 coordinator context。
- **安全边界：** runtime consumer不调用第二次`get_state`来拼接metadata，不从服务响应/普通配置学习新key；过期/未生效bundle、scope不匹配、缺失role、重复service identity/key、Base64/fingerprint错误和snapshot元数据篡改均fail-closed。旧operation context保持captured pair；新顶层操作必须重新load snapshot。底层registry仍是local-only SQLite，不是生产独立故障域。
- **专项测试：** `tests/test_spare_parts_provider_grant_floor_witness_trust_pin_runtime.py`共18项独立测试方法，ETRC-001～ETRC-018逐项映射。覆盖原子读取/无第二次audit read、typed pair/coordinator、Base64/fingerprint、scope、snapshot digest tamper、not-before/expiry、双service ID/key唯一性、role completeness、rotation原子观察、旧context保持、emergency revocation、restart重放、registry篡改/不可用、双bundle writer CAS与并发reader完整pair。
- **最终CI：** [Knowledge Quality Run 46885637763](https://github.com/rexyll/cnc-knowledge/actions/runs/46885637763)，head `40b5fd1e57094d77f84a18aa38b063a00f3e79e1`；两个必需Job均completed/success；全库1619 tests / 41 skipped；CH12数值资源Job success；知识结构/数据质量0 errors / 5 warnings；strict knowledge lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **验收矩阵：** ASSET-000136 / ETRC-001～ETRC-018共18项均有逐项测试映射，状态LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **生产差距：** 本轮只验证local-only SQLite runtime consumer及本地原子读/写语义；没有部署独立OTR管理员/硬件/备份故障域、独立可信时间源、WORM或生产PKI/HSM/KMS。不得将本地测试当作生产信任根认证。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## 6.20 Round134-TAI-29 — Expiry-Enforced Runtime Operation Context and Guarded Coordinator Facade

- **问题与背景：** Round133已提供不可变\`RuntimeTrustPinSnapshot\`，并在\`TrustPinBundleRuntimeOperationContext\`中提供\`assert_usable(trusted_now_utc)\`。但当前context仍将原始Round131 coordinator作为公共属性暴露，且\`assert_usable\`由调用方可选调用。调用方可以在bundle expiry之后直接使用缓存context.coordinator，绕过有效期检查；当前类型边界不能保证每个新的顶层操作都经过snapshot时效验证。
- **目标：** 删除公开raw coordinator出口，将context改为显式guarded operation facade。所有顶层协调入口必须要求调用方显式传入canonical trusted UTC，并在任何Root/Authority side effect之前自动调用snapshot validity guard。未提供可信时间、时间格式错误、未生效或过期snapshot必须fail-closed。
- **API范围：**
  1. \`TrustPinBundleRuntimeOperationContext\`只保留公开的immutable snapshot与受guard保护的操作方法；原始coordinator保存在私有字段，不提供\`coordinator\`属性、通用\`__getattr__\`或raw client accessor。
  2. 显式提供\`advance_from_root_receipt(..., trusted_now_utc)\`、\`recover_and_advance_from_root_request(..., trusted_now_utc)\`和\`catch_up_from_root_service(..., trusted_now_utc)\`三个顶层入口，参数和返回值保持与Round131 coordinator一致。
  3. 每个入口必须先执行\`snapshot.assert_usable(trusted_now_utc)\`，再且仅再调用对应的内部coordinator方法。trusted UTC不得使用系统时钟、环境变量、服务响应或上一次snapshot装载值自动代替。
  4. 任何时间检查失败必须在调用Root/Authority之前返回；不触发HTTP、SQLite mutation、GetRequest、GetRecord或其他副作用。
  5. 顶层操作开始时捕获的RuntimeTrustPinSnapshot保持不可变；bundle轮换不在操作中途hot-swap一侧pin。操作开始时有效即可使用同一captured pair完成该顶层协调调用；下一次新操作必须重新load context。
  6. 公开context不允许绕过guard直接访问raw coordinator；兼容性如果需要，只能提供显式deprecated/unsafe内部测试接口，不得出现在公开导出API。
- **时间语义：** trusted UTC使用Round133 canonical秒级\`YYYY-MM-DDTHH:MM:SSZ\`；每个新顶层方法调用均重新检查not-before/expiry。context创建时有效但到期后调用，必须拒绝。context在有效期内建立的单次操作保留其启动时captured pin pair，不跨bundle rotation动态拼接。
- **专项验证矩阵：** ASSET-000137 / ETRG-001～ETRG-018，覆盖raw coordinator不暴露、三个入口显式时间参数、三入口有效时间转发、三入口过期前置拒绝、时间格式和边界、无系统时间fallback、无Root/Authority副作用、snapshot pair不可变、bundle轮换时旧context固定pair、新context获得新pair、context复用到期拒绝、guarded facade不提供任意属性转发。
- **交付物：** 更新\`scripts/spare_parts_provider_grant_floor_witness_trust_pin_runtime.py\`；扩展runtime unittest；新增ETRG CSV矩阵与专题文档；新增KNOW-000073/ASSET-000137/REL-000245；更新CH17 README、资源README、ASSET-INDEX、ENTITY-REGISTRY、TaskPlan和TaskHistory。
- **验收标准：** ETRG-001～ETRG-018全部具有自动化测试映射；所有协调入口均无法省略trusted UTC；过期/未生效context在任何服务调用前拒绝；无公开raw coordinator出口；旧context不能跨过期继续开启新顶层操作；单次进行中的操作仍使用原captured pair；全库Knowledge Quality、CH12数值资源和strict lint通过。
- **生产与安全边界：** 本轮只验证Python API生命周期与local synthetic guard，不提供不可绕过的进程内安全边界。调用方仍须从独立可信时间源注入trusted UTC；进程内私有属性不是抵御恶意Python代码/调试器的硬件隔离。生产仍需独立OTR bootstrap root、硬件密钥保护、可信时间、独立管理员/备份域与部署级审计。
- **实现与测试：** `TrustPinBundleRuntimeOperationContext`不再公开raw coordinator；内部coordinator仅保存在私有`_coordinator`字段。公开提供`advance_from_root_receipt`、`recover_and_advance_from_root_request`、`catch_up_from_root_service`三个guarded方法，均要求调用方显式传入trusted UTC，并在内部coordinator dispatch之前执行`snapshot.assert_usable`。
- **拒绝语义：** expired/not-before/非canonical UTC在Root/Authority调用前fail-closed；没有系统时钟或缓存时间fallback。每种拒绝路径用spy/mock验证内部coordinator零调用。有效操作只委派一次，参数保持原样；captured snapshot与typed pin pair不可变，bundle rotation不会半途替换pin，新context获取新pair。
- **专项测试：** runtime测试文件共24项独立测试方法，其中Round134新增6项；覆盖三入口显式时间、三入口过期零副作用、有效参数一次委派、非规范时间拒绝、旧context轮换后保持原pair但不得过期继续开启新操作、raw coordinator/任意属性不公开。ETRG-001～ETRG-018全部有逐项测试映射。
- **最终CI：** [Knowledge Quality Run 46888013779](https://github.com/rexyll/cnc-knowledge/actions/runs/46888013779)，head `8f6ec3a04c3568f31b6dc46ac49574d8c9c9fe6b`；两个必需Job均completed/success；全库1625 tests / 41 skipped；CH12数值资源Job success；知识结构/数据质量0 errors / 5 warnings；strict knowledge lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **中间失败透明记录：** 第一轮Round134 CI发现两个测试fixture错误：测试未导入`TrustPinBundleRuntimeOperationContext`，以及旧context测试使用未定义的`NAMESPACE`常量。已修正导入和fixture scope；最终Run 46888013779全库测试通过。先前代码-only run因旧测试仍引用已删除的公开`.coordinator`属性而失败，该运行没有作为通过证据。
- **生产边界：** 本轮强化的是Python正常应用API调用路径，不是抵御恶意Python、反射/调试器或进程内存篡改的安全隔离。trusted UTC仍由调用方从独立可信来源提供；local-only测试不证明生产时间源、PKI、HSM/KMS或独立故障域。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## 6.21 Round135-TAI-30 — Challenge-Bound Signed Trusted Time Evidence for Runtime Trust

- **问题与背景：** Round134的expiry guard仍依赖普通UTC输入，无法证明其来源、新鲜度或scope。Round135将其升级为受独立pin保护、nonce/request/scope/audience绑定的签名时间证据。
- **目标：** 将RuntimeTrustPinSnapshot装载和Round134三个guarded coordinator入口的时间输入升级为challenge-bound签名TrustedTimeEvidence。每次新context和每次顶层操作均请求一份新的、nonce绑定的时间回执；使用独立预置的TrustedTimeAuthorityTrustPin验签，获得VerifiedTrustedTimeEvidence后才执行not-before/expiry检查。
- **独立信任前提：** Trusted Time Authority的Ed25519公钥由部署/OTR之外的显式bootstrap配置或独立签名pin record预置；不得从Root-of-Roots、External Floor Authority、registry当前service pin或时间回执本身自动学习。Round135不把时间权威私钥写入仓库，也不把其公钥TOFU。
- **证据协议：**
  1. 新增\`TrustedTimeAuthorityTrustPin\`冻结结构，绑定authority ID/epoch/cluster/key ID/trust revision和32-byte Ed25519公钥。
  2. 新增\`TrustedTimeChallenge\`，由客户端为每次操作生成至少256-bit随机nonce与唯一request ID；绑定system_id、environment、operation/audience、protocol version和requested maximum evidence lifetime。
  3. 新增\`TrustedTimeEvidenceProvider\` Protocol，提供\`get_time_evidence(challenge)\`。服务响应必须签名绑定challenge nonce、request ID、scope、operation、authority identity、sequence、canonical UTC timestamp和valid_until UTC。
  4. 新增\`verify_trusted_time_evidence\`：严格字段集合、Base64 canonical encoding、Ed25519签名、pin identity/revision、nonce/request/scope/audience匹配、canonical UTC、valid_until晚于trusted time且证据窗口不超过配置上限；验证结果为不可变\`VerifiedTrustedTimeEvidence\`，包含trusted_now_utc、expires_at、sequence和evidence digest。
  5. 一份证据只允许用于它绑定的一个顶层operation，不得跨operation复用；重放旧nonce/旧request、错误scope/operation、签名篡改或超时窗口均fail-closed。
  6. 同一RuntimeOperationContext内，时间authority sequence必须严格单调增加；进程重启后通过新nonce阻止旧response重放。必须明确：若time authority及其私钥本身回滚/被攻陷，仅客户端nonce不能证明其系统时钟正确。
  7. \`TrustPinBundleRuntimeConsumer\`不再接受任意\`trusted_now_utc\`装载runtime snapshot；它请求并验证新time evidence，再用其中签名UTC读取Registry atomic snapshot。旧的纯字符串load路径如保留，只能标记为明确的offline/test-only API，不能参与guarded operation。
  8. Round134三个guarded入口不再接收普通UTC字符串；每次调用先同步获取新的time challenge/evidence并验签，再执行snapshot validity guard，最后才调用内部coordinator。time provider不可用、签名/nonce/scope/audience错误、sequence回退或evidence过期窗口异常时，Root/Authority零调用。
- **本轮限制：** 不实现真实NTP/PTP grandmaster、GPS receiver、TPM/HSM时间签名服务、公网时间服务、多机共识或生产HA time cluster。仅实现protocol、provider adapter interface、local-only deterministic signed fixture/provider和client verifier。
- **专项矩阵：** ASSET-000138 / ETTA-001～ETTA-020，覆盖pin bootstrap/identity、challenge随机性、nonce/request/audience/scope绑定、签名正确/错误、Base64/公钥长度、canonical UTC、短有效窗/最大TTL、重放拒绝、同context sequence单调、每operation独立challenge、time provider不可用、无host wall-clock fallback、Runtime Snapshot使用已验证证据、context build获取新证据、三guarded入口每次fresh evidence及过期零Root/Authority副作用、authority key rotation拒绝旧key、共同回滚/时间权威失陷边界和failure audit。
- **交付物：** \`scripts/spare_parts_provider_grant_floor_witness_trusted_time.py\`；更新\`scripts/spare_parts_provider_grant_floor_witness_trust_pin_runtime.py\`；专项unittest；\`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-trusted-time-evidence-v1.csv\`；专题文档；KNOW-000074/ASSET-000138/REL-000246；同步CH17 README、资源README、ASSET-INDEX、ENTITY-REGISTRY、TaskPlan和TaskHistory。
- **验收标准：** ETTA-001～ETTA-020每项具有可重复测试；三guarded入口和snapshot装载均只消费nonce/scope/audience匹配的签名证据；无系统时间和缓存字符串回退；每次顶层操作取得新nonce/新request；time authority失败时Root/Authority副作用为0；sequence回退与过期/超窗口证据拒绝；全库Knowledge Quality、CH12数值资源和strict lint通过。
- **生产与时间根边界：** 签名回执证明“该时间authority对本次challenge声明了这个时间”，不独立证明authority时钟真实正确。若authority、私钥、其自身时源或唯一trust pin被攻陷/回滚，需要更高层独立时间根与人工恢复。生产须部署真正独立时间源、硬件保护签名key、独立网络/管理/备份故障域、时间漂移监测、审计和故障切换；local-only测试不代表生产时间可信认证。
- **实现与集成：** 新增`scripts/spare_parts_provider_grant_floor_witness_trusted_time.py`中的`TrustedTimeAuthorityTrustPin`、`TrustedTimeChallenge`、`TrustedTimeEvidenceProvider`、`TrustedTimeEvidenceVerifier`和`TrustedTimeEvidenceClient`。更新`scripts/spare_parts_provider_grant_floor_witness_trust_pin_runtime.py`：snapshot load和advance/recover/catch-up三个guarded入口均必须取得fresh signed evidence；不接收raw UTC，不访问host wall clock，不使用旧证据fallback。
- **专项测试：** 新增20项协议测试`tests/test_spare_parts_provider_grant_floor_witness_trusted_time.py`；Runtime Context测试文件现有25项测试。ETTA-001～ETTA-020逐项映射方法全部通过。
- **最终代码CI：** [Knowledge Quality Run 46894746608](https://github.com/rexyll/cnc-knowledge/actions/runs/46894746608)，head `630b71ed790e4d8e4de057f6dff9235fcd117895`；两个必需Job completed/success；全库1646 tests / 41 skipped；CH12数值资源Job success；知识结构/数据质量0 errors / 5 warnings；strict knowledge lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO。
- **中间失败透明记录：** 初次协议测试中一项断言将scope检查错误地期待为签名检查；修正为按实际fail-closed顺序先检查challenge scope，再检查签名tamper。Runtime fixture已迁移到签名time client，并新增provider unavailable时三入口零coordinator副作用测试。失败运行不计入通过证据。
- **生产与时间根边界：** 本轮不证明真实time authority物理时钟正确。Sequence high-water仅为verifier实例内状态，不构成持久化anti-rollback；生产仍需独立时间源、硬件保护密钥、独立管理/网络/备份域、漂移监测和更高层out-of-band time root。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## 6.22 Round136-TAI-31 — Durable mTLS Trusted Time Evidence Issuer and Persistent Sequence Registry

- **问题与背景：** Round135已实现客户端challenge、Ed25519回执验证和fresh evidence guard，但当前只有Provider Protocol与测试fixture。尚无具备mTLS客户端身份授权、持久化sequence、防nonce重放和trusted UTC source适配边界的Issuer参考服务。
- **目标：** 新增明确标记为\`local_only\`的Trusted Time Evidence Issuer参考服务和mTLS transport adapter。Issuer必须从显式注入的\`TrustedUtcSource\`读取时间；不允许调用系统墙上时钟生成trusted time。
- **协议与实现范围：**
  1. 新增\`TrustedUtcSource\` Protocol，返回canonical UTC和来源质量metadata；source outage、格式错误、过期或质量等级不满足policy时fail-closed。
  2. 新增\`SQLiteTrustedTimeEvidenceIssuer\`，固定issuer identity/epoch/cluster/key ID/trust revision/public-key fingerprint；私钥只通过注入对象使用，不写入数据库或仓库。
  3. 使用SQLite WAL、FULL synchronous、foreign keys、busy timeout与\`BEGIN IMMEDIATE\`原子分配sequence、保存challenge request/nonce digest与签名response；启动和读取时验证event chain/head。
  4. 明确request/nonce幂等：相同challenge exact replay返回相同原始签名response；request ID改nonce或nonce跨request ID复用则拒绝。
  5. mTLS HTTPS Adapter要求TLS服务端验证客户端证书链，并将叶证书SHA-256 fingerprint精确映射到预配置client identity；随后校验system/environment/audience与唯一POST operation scope；不信任header/body自报身份。
  6. Runtime Client通过HTTP Provider实现\`TrustedTimeEvidenceProvider\`；服务不可用或证书scope错误时不调用Root/Authority。
  7. 时间只能来自注入TrustedUtcSource；不得用datetime.now/time.time、未经认证NTP响应或调用方提交timestamp作为fallback。
  8. 明确数据库/WAL/普通备份共同回滚时，本机Issuer无法自证sequence未回退；仍需域外sequence floor或hardware monotonic root。
- **专项矩阵：** ASSET-000139 / ETTI-001～ETTI-020，覆盖source injection、no wall clock、canonical UTC、source freshness/quality、issuer pin、request/nonce replay、persistent sequence、multi-instance CAS、SQLite restart/tamper/lock、mTLS client identity、certificate rotation/revocation、scope/audience授权、TLS peer validation、HTTP error mapping、unknown outcome、共同快照回滚盲区与client zero-side-effect。
- **交付物：** \`scripts/spare_parts_provider_grant_floor_witness_trusted_time_issuer.py\`、mTLS Provider Adapter、unittest、\`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-trusted-time-issuer-v1.csv\`、专题文档、KNOW-000075/ASSET-000139/REL-000247；同步CH17 README、资源README、ASSET-INDEX、ENTITY-REGISTRY和TaskHistory。
- **验收标准：** ETTI-001～ETTI-020逐项有测试方法；所有签名时间来自TrustedUtcSource；无host wall clock fallback；sequence重启后单调；request/nonce replay精确恢复或拒绝；TLS客户端未授权、证书撤销、scope错配和issuer不可用均fail-closed；全库Knowledge Quality、CH12数值资源与strict lint通过。
- **安全与生产边界：** 本轮仍是local-only issuer与loopback mTLS参考实现，不声称真实PTP/GPS/认证NTP、HSM/KMS、生产CA、跨机HA或独立故障域已部署。时间source物理正确性、Issuer DB共同快照回滚和issuer key compromise仍依赖更高层独立可信根。
- **实现与测试：** 新增`scripts/spare_parts_provider_grant_floor_witness_trusted_time_issuer.py`中的`TrustedUtcSource` Protocol与`SQLiteTrustedTimeEvidenceIssuer`；新增`scripts/spare_parts_provider_grant_floor_witness_trusted_time_mtls_http.py`中的`create_trusted_time_mtls_http_server`与`HTTPSTrustedTimeEvidenceProvider`。Issuer固定identity/public-key fingerprint/source allowlist/quality policy，所有时间仅取自注入source；SQLite采用WAL/FULL/foreign keys/busy timeout，使用BEGIN IMMEDIATE分配持久sequence并原子保存challenge、nonce、source evidence、签名response、event chain与head。相同challenge精确重放返回原始签名response，request/nonce冲突拒绝；启动、读与写前重验完整事件链。
- **mTLS与Runtime集成：** TLS server端强制客户端证书；CA链验证后再用叶证书SHA-256 fingerprint做client identity映射，并执行system/environment/audience授权。客户端强制验证server CA与hostname；只开放POST `/v1/time/evidence`，禁止身份header、无自动重试。HTTP Provider直接实现`TrustedTimeEvidenceProvider`，已与`TrustedTimeEvidenceClient`及Runtime Consumer集成；source/provider outage发生时Runtime context构建失败，Root/Authority零调用。
- **专项测试：** Issuer 21项单元测试 + mTLS/Runtime 14项单元测试，共35项。ETTI-001～ETTI-020逐项映射到测试方法；覆盖source injection/no wall clock、UTC/quality/TTL、issuer pin、request/nonce replay、restart/sequence、multi-instance CAS、DB path/config/tamper/lock/common rollback、mTLS identity/scope/audience/certificate rotation/revocation、TLS peer verification、HTTP error mapping、Runtime成功装载与故障零副作用。
- **最终CI：** [Knowledge Quality Run 46900821498](https://github.com/rexyll/cnc-knowledge/actions/runs/46900821498)，head `c523e1853b0d29600f69771c77c517f737765166`；两个必需Job均completed/success；全库1681 tests / 41 skipped；CH12 numerical resource job success；knowledge structure/data quality 0 errors / 5 warnings；strict knowledge lint 0 errors；CH17 offline simulation 30/30、failed=0、external_connections=NO、writes=NO。ETTI-001～ETTI-020均有自动化测试映射。
- **中间失败透明记录：** Run 46898873677暴露mTLS测试导入类名多一个`S`；Run 46900294952在修正类名后暴露fixture缺少`Ed25519PrivateKey` import；Run 46900723332使用了该import提交前的checkout，仍报告同一NameError。已修正类名与import，最终Run 46900821498完整通过；这些失败运行不作为通过证据。
- **生产与安全边界：** 这是local-only SQLite Issuer、loopback临时CA/leaf mTLS和deterministic TrustedUtcSource合成测试。它不验证真实PTP/GPS/认证NTP的物理正确性、生产CA/HSM/KMS、跨机HA、独立管理/存储/备份故障域或WORM。Issuer数据库/WAL/普通备份共同快照回滚时，本机无法自证sequence未回退；Issuer私钥/来源质量仍需更高层独立可信根。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## 6.23 Round137-TAI-32 — Signed TrustedUtcSource Attestation and Persistent Source Sequence Guard

- **问题与背景：** Round136 Issuer从注入式\`TrustedUtcSource\`取得source ID、quality、trusted UTC与valid-until mapping，并按allowlist/格式检查后由Issuer自身Ed25519 key签名。外层Issuer签名只证明Issuer签署了收到的数据，不能独立证明上游source确实对本次client challenge声明该时间；目前也没有source public-key pin或source sequence anti-replay。
- **目标：** 将TrustedUtcSource升级为challenge-bound、独立公钥pin保护的Ed25519 source attestation。Issuer必须先验证source签名、source identity、challenge绑定与source sequence，再验证quality/UTC/TTL，最后才分配Issuer sequence和签发外层TrustedTimeEvidence。
- **基线与分支：** Round136最终HEAD \`0ad5ad0628b9a75eaad4974fbc4ccdaa287b6403\`，见[Knowledge Quality Run 46902174636](https://github.com/rexyll/cnc-knowledge/actions/runs/46902174636)。只在\`main\`操作，不创建分支。
- **信任与协议：**
  1. 新增冻结的\`TrustedUtcSourceTrustPin\`，绑定source ID、authority ID、epoch、cluster ID、key ID、trust revision、32-byte Ed25519 public key及fingerprint。Pin由部署/OTR/独立bootstrap渠道显式注入，禁止TOFU，禁止从source response或Issuer DB自动学习。
  2. 新增\`TrustedUtcSourceChallenge\`，由Issuer为每次新source读取生成fresh request ID与至少256-bit nonce，并绑定原始TrustedTimeChallenge的request ID、nonce、system ID、environment、audience和maximum validity window；source attestation还必须绑定独立source challenge nonce。
  3. 新增规范source evidence：format、source/authority identity/epoch/cluster/key/trust revision、Issuer request identity、client request ID/nonce、source challenge nonce、system/environment/audience、source sequence、quality level、canonical UTC、valid-until UTC和signature_base64；使用独立domain separator及RFC8785 canonical JSON签名。
  4. 新增\`verify_trusted_utc_source_attestation\`：严格字段集合、canonical Base64、Ed25519签名、pin identity/revision/fingerprint、source ID、issuer/client challenge request/nonce、scope/audience、canonical UTC、validity window和最大TTL全部匹配后，才返回不可变\`VerifiedTrustedUtcSourceEvidence\`。
  5. source sequence对本轮单一pinned source必须严格大于已持久化的source sequence floor；允许因其他consumer使用而跳号，但重复/倒退一律拒绝。Source sequence和Issuer自身evidence sequence是两个独立计数域，不得互相替代。
  6. \`SQLiteTrustedTimeEvidenceIssuer\`将source trust pin固定进issuer config；每个事件保存原始签名source attestation及source sequence。验证成功后，source sequence floor、Issuer sequence、source evidence、外层signed response、event chain和head在同一个BEGIN IMMEDIATE事务中原子提交。
  7. 精确重放相同client challenge时返回原始Issuer签名response与原始source attestation，不再次消费source或sequence；相同request ID不同challenge、nonce重用、相同/更低source sequence或source attestation跨scope复用均拒绝。
  8. source outage、pin mismatch、签名无效、challenge mismatch、source sequence重复/回退、quality不合格、UTC非canonical/过期/TTL超限时，必须在Issuer sequence分配和event写入前fail-closed。
  9. 启动和每次读写都重新验证历史事件中的source pin、source签名、challenge binding、source sequence严格递增、source/Issuer evidence binding、Issuer response签名、event chain与head。
  10. **兼容与迁移：** Round136 v1数据库的source_evidence没有上游签名，不得静默升级为source-authenticated。新版本必须提升schema version并拒绝直接打开v1数据库；提供显式legacy archive/rebootstrap：历史v1事件只能归档为legacy-unattested，不得伪造补签；新v2数据库需用新的service epoch/trust revision或service identity重新pin，source sequence floor由独立控制面明确初始化。
  11. mTLS只证明transport peer证书身份；source attestation签名仍由独立source pin验证，两者不能混为同一种信任证明。
- **实现范围：** 新增\`scripts/spare_parts_provider_grant_floor_witness_trusted_utc_source_attestation.py\`，实现TrustPin、Challenge、Verifier、Verified Evidence与local-only deterministic signed source fixture；升级\`scripts/spare_parts_provider_grant_floor_witness_trusted_time_issuer.py\`使其要求签名source attestation并持久化source sequence floor；新增专项unittest。Round137不实现真实PTP/GPS/认证NTP硬件、HSM/KMS、远端source quorum或生产HA。
- **专项矩阵：** ASSET-000140 / ETSA-001～ETSA-020，覆盖source trust pin bootstrap/identity、challenge新鲜度、nonce/request/scope/audience绑定、签名与Base64、canonical UTC/quality/TTL、source sequence increase/duplicate/regression/restart、exact client challenge replay、request/nonce reuse、multi-instance CAS、source outage零Issuer副作用、persisted source signature tamper、pin/config drift、v1 legacy DB fail-closed、source→Issuer双层签名绑定及common snapshot rollback盲区。
- **交付物：** source attestation protocol/Verifier、Round136 Issuer v2 integration、source sequence persistence、专项unittest、\`resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-trusted-utc-source-attestation-v1.csv\`、专题文档、KNOW-000076/ASSET-000140/REL-000248，并同步CH17 README、资源README、ASSET-INDEX、ENTITY-REGISTRY和当日TaskHistory。
- **验收标准：** ETSA-001～ETSA-020逐项有可重复测试映射；Issuer不得仅凭plain Mapping推进；无source签名或challenge mismatch不得分配Issuer sequence；source sequence重启后严格防重放；精确replay返回原始Issuer响应；v1旧库不得静默升级；source outage/pin mismatch/签名错误/序列回退时Issuer sequence与event count均不变化；全库Knowledge Quality、CH12数值资源和strict lint通过。
- **安全与生产边界：** 本地source fixture及软件Ed25519 key只验证协议和持久化行为；签名证明受信key对challenge作出UTC声明，不证明source物理时钟真实。若source key、source clock、Issuer DB及唯一trust pin在同一管理/备份域共同失陷或回滚，仍需更高层独立时间根、硬件monotonic counter、OTR/多方签名和独立管理员恢复。不得宣称生产UTC认证。
- **实现与交付：** 新增 scripts/spare_parts_provider_grant_floor_witness_trusted_utc_source_attestation.py，提供冻结的TrustedUtcSourceTrustPin、fresh TrustedUtcSourceChallenge、RFC8785/Ed25519 source attestation verifier与local-only deterministic signed source fixture。升级 scripts/spare_parts_provider_grant_floor_witness_trusted_time_issuer.py：固定source trust pin，要求签名source evidence，持久化独立source sequence high-water，并在同一SQLite BEGIN IMMEDIATE事务内推进source/Issuer sequence、event、outer signed response与head；严格拒绝Round136 v1数据库静默升级。
- **测试覆盖：** tests/test_spare_parts_provider_grant_floor_witness_trusted_utc_source_attestation.py（14项直接verifier测试）；tests/test_spare_parts_provider_grant_floor_witness_trusted_time_issuer.py（29项Issuer测试）；tests/test_spare_parts_provider_grant_floor_witness_trusted_time_mtls_http.py（14项mTLS/Runtime测试），合计57个测试方法。覆盖source identity/key/epoch/cluster/revision pin、issuer challenge identity、client request/nonce/scope/audience、canonical Base64/UTC、quality/TTL、source sequence前跳/重复/回退/restart、精确replay、多实例CAS、历史证据及high-water篡改、v1 legacy DB fail-closed和mTLS/Runtime零副作用。
- **矩阵验收：** ASSET-000140 / ETSA-001～ETSA-020每项均绑定具体自动化测试方法，20/20通过；状态LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **最终CI：** [Knowledge Quality Run 46909624193](https://github.com/rexyll/cnc-knowledge/actions/runs/46909624193)，HEAD `d695edafb1b2c0326652efbba9a2881b671e4e24`；两个必需Job均completed/success；全库1703 tests / 41 skipped；CH12 numerical resource job success；knowledge structure/data quality 0 errors / 5 warnings；strict knowledge lint 0 errors；CH17 offline simulation 30/30、failed=0、external_connections=NO、writes=NO。
- **中间失败透明记录：** Runs 46905555362与46905763892暴露旧Issuer/mTLS fixture未注入required source trust pin、source private key和serialization import；Run 46908070484仍使用plain mapping mTLS fixture/缺少source pin；Runs 46908295536与46908710204来自较早checkout，出现旧错误码断言及noncanonical UTC fixture在签名阶段提前失败。已将fixture迁移至签名source，修复serialization import、保留底层verifier错误码，并用篡改签名后的source evidence验证noncanonical UTC拒绝。中间失败/取消run不作为验收证据，最终以Run 46909624193为准。
- **生产与时间根边界：** 本地deterministic source fixture、SQLite Issuer和loopback mTLS仅为合成验证。Source signature证明受信key对本次challenge声明了时间/质量，不证明source物理时钟真实；未部署真实PTP/GPS/认证NTP、生产CA、HSM/KMS、WORM、远端HA或独立管理员/网络/备份故障域。Round136 v1未签名历史不能补签或自动转换；生产需要独立运营的可信时间源、硬件保护密钥、独立source sequence root和正式迁移流程。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


## 6.24 Round138-TAI-33 — TrustedUtcSource Sequence External Checkpoint Witness

- **问题与背景：** Round137已将source attestation及source sequence high-water与Issuer事件链写入单一SQLite事务，但数据库/WAL/普通备份共同回滚后，本地仍可能呈现内部一致的旧历史。仅靠同一恢复域无法证明其仍是最新状态。
- **目标：** 定义独立注入的TrustedUtcSourceSequenceCheckpointWitness契约，将Issuer/source身份pin、Issuer sequence/event摘要、source sequence/attestation摘要及两条前驱digest锚定到Witness自己的单调记录链；只有Witness确认最新checkpoint后才向调用方返回Trusted Time Evidence。
- **基线与分支：** 从Round137文档归档提交 659c46e090b85c59443815638b3a3c54e909d271 的main继续；只在main工作，不创建分支。
- **检查点：** 新增冻结的TrustedUtcSourceSequenceCheckpoint，包含Witness ID/namespace、Issuer identity/key/trust revision、公钥fingerprint、source identity/key/trust revision/public-key fingerprint/source pin digest、Issuer sequence/event digest/predecessor和source sequence/attestation digest/predecessor。Genesis必须明确为双sequence=0及全零digest。
- **Witness契约：** read、显式Genesis-only initialize、以expected witness sequence + record digest进行CAS的advance。Witness记录使用独立domain separator/RFC8785摘要、独立sequence/previous record digest及稳定request ID；同ID同payload幂等，冲突payload拒绝。
- **Issuer集成：** 新增只读get_authenticated_checkpoint()，每次导出前完整重验Issuer事件、source attestation、配置pin和head；不暴露签名私钥。新增AnchoredTrustedTimeEvidenceIssuer，执行preflight → existing issuer operation → postflight witness CAS；未bootstrap/不可用/回滚/fork/多事件pending均fail-closed。
- **恢复语义：** 允许自动补齐恰好一个、前驱digest完全匹配的本地pending event；若Witness advance响应丢失，按稳定request ID恢复；精确client replay返回原Issuer response，不重复source读取。多个未锚事件、fork、身份变化不得自动推断或修复，转人工reconciliation。
- **实现范围：** 新增scripts/spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness.py和专项unittest；Round138仅提供InMemoryTrustedUtcSourceSequenceCheckpointWitness local-only fake与transport-neutral Protocol，不实现真正远端HTTPS/mTLS服务。
- **矩阵：** ASSET-000141 / ETSW-001～ETSW-018，覆盖显式bootstrap、禁止TOFU、身份pin、双前驱digest、CAS、source sequence单调、ack-before-return、exact replay、提交前/后unknown outcome、单事件pending recovery、Witness outage零副作用、共同快照回滚、多事件gap、篡改、request id幂等和schema fail-closed。
- **交付物：** 新增Round138专题、resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-trusted-utc-source-sequence-witness-v1.csv、KNOW-000077/ASSET-000141/REL-000249；更新Issuer只读checkpoint API、CH17 TaskPlan、章README、资源README/ASSET-INDEX、ENTITY-REGISTRY和当日TaskHistory。
- **验收标准：** 18项ETSW场景逐项映射自动化测试；Witness未bootstrap/不可用时source调用数与Issuer sequence不变；本地回滚到Witness旧checkpoint之前必须拒绝；一事件pending可按原请求/稳定Witness request恢复；Witness响应丢失后exact retry不重复发起source；多事件gap/fork/身份变化拒绝自动修复；全库Knowledge Quality、CH12数值资源和strict lint通过。
- **安全与生产边界：** 本地InMemory fake不持久、不独立、不具备跨进程/跨主机线性一致性；本轮不构成生产anti-rollback。生产需另外部署在独立管理、网络、存储和备份域的durable linearizable Witness，并提供服务端认证receipt、最小权限、WORM/审计、HSM/KMS/独立恢复根及故障演练。Source signature仍不证明物理时钟正确。
- **Round138专项测试：** 22个测试方法覆盖ETSW-001～ETSW-018全部场景映射；全库1725 tests / 41 skipped。
- **最终CI：** [Knowledge Quality Run 46917820298](https://github.com/rexyll/cnc-knowledge/actions/runs/46917820298)，验证head `83ec967c10e74d7b5627f58fe8fa49c9280117b9`；两个必需Job completed/success；CH12 numerical resource job success；knowledge structure/data quality 0 errors / 5 warnings；strict knowledge lint 0 errors；CH17 offline 30/30、failed=0、external_connections=NO、writes=NO。
- **结项状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。InMemory fake不代表远端Witness独立性、持久化或生产anti-rollback。


## 6.25 Round139-TAI-34 — Durable SQLite and mTLS Remote TrustedUtcSource Sequence Witness

- **问题与背景：** Round138已实现Witness Protocol、Anchored Issuer和InMemory fake，但内存记录/sequence/request-id表随进程退出或对象重建而消失，不能作为独立持久化服务。
- **目标：** 增加持久化SQLite Witness、HTTPS/mTLS服务端与客户端，使Round138 AnchoredTrustedTimeEvidenceIssuer可通过远程Protocol对象读写Witness；客户端必须验证out-of-band pinned Witness signing key签发的nonce-bound receipt。
- **基线与分支：** 从Round138最终元数据HEAD 473eaa53d2f69ccb0371cccb8f34b5c8bb3337e2、最终复核Run 46919074846（两个必需Job success）继续；只在main操作，不创建分支。
- **持久化存储：** 新增SQLiteTrustedUtcSourceSequenceCheckpointWitness：schema/application ID、Witness ID、attestation key ID/public-key fingerprint pin；WAL/FULL/foreign keys/busy timeout；BEGIN IMMEDIATE；append-only record/request索引；完整链/前驱/head验证；多namespace隔离；exact request replay与payload conflict；未知commit响应按同request恢复；未知schema/key drift/tamper fail-closed。
- **远程服务：** 新增create_trusted_utc_source_sequence_witness_mtls_http_server，只开放POST /v1/witness/sequence的read/initialize/advance操作；TLS CERT_REQUIRED；peer leaf SHA-256 fingerprint映射client ID、Witness ID、namespace allowlist和operation allowlist；不信任身份Header；canonical JSON/严格schema/size limit/HTTP方法限制。
- **签名receipt：** 响应包含Witness ID、key ID、namespace、operation、request nonce和Witness record；由注入Ed25519 signing key签名。远端客户端必须校验TLS server chain/hostname、receipt nonce、字段集合、canonical Base64、record/checkpoint digest及经out-of-band配置的Witness public-key pin。服务不自动重试。
- **Protocol兼容：** 新增HTTPSTrustedUtcSourceSequenceCheckpointWitness实现Round138 Protocol的read/initialize/advance；AnchoredTrustedTimeEvidenceIssuer保持原接口，调用端可将InMemory fake替换为远程client。
- **专项矩阵：** ASSET-000142 / ETSR-001～ETSR-020，覆盖durable WAL/FULL/schema、config/key pin、restart、append-only/tamper、namespace isolation、idempotency/request conflicts、CAS/concurrency、unknown commit response、mTLS peer身份/namespace/operation、身份Header拒绝、POST-only、Ed25519 nonce-bound receipt、nonce binding、TLS server-chain验证和Anchored remote integration。
- **交付物：** 新增scripts/spare_parts_provider_grant_floor_witness_trusted_utc_source_sequence_witness_service.py与专项unittest；专题文档、ETSR matrix、KNOW-000078/ASSET-000142/REL-000250；更新CH17 TaskPlan、README、资源README/ASSET-INDEX、ENTITY-REGISTRY和当日TaskHistory。
- **验收标准：** 20项ETSR场景全部逐项映射可重复测试；数据库重启后sequence/head/request receipt连续；cross-instance CAS恰好一个winner；commit-after-response-loss可按原request重放；记录/索引/head篡改fail-closed；未授权mTLS身份、namespace或operation在任何state mutation前拒绝；错误Witness key pin/response nonce/receipt signature拒绝；Round138 wrapper通过远程client成功完成bootstrap+issue+Witness CAS；全库Knowledge Quality、CH12资源和strict lint通过。
- **生产边界：** 本轮验证local SQLite与loopback mTLS，不代表真实独立主机/管理/存储/备份故障域。SQLite只支持单文件的本地锁/CAS语义；禁止假设共享网络文件系统等价于分布式共识。生产部署仍需要独立主机、独立管理员/网络/备份、服务端安全存储、HSM/KMS、WORM、监控、恢复演练和Witness自身更高层回滚根；source signature仍不证明物理UTC正确。
- **专项测试：** 37个Round139测试方法覆盖ETSR-001～ETSR-020全部场景映射；全库1762 tests / 41 skipped。
- **最终CI：** [Knowledge Quality Run 46922825096](https://github.com/rexyll/cnc-knowledge/actions/runs/46922825096)，代码head f3d8b74ca605236544705f147db80b63725c138f；两个必需Job completed/success；CH12 numerical resource job success；knowledge structure/data quality 0 errors / 5 warnings；strict knowledge lint 0 errors；CH17 offline 30/30、failed=0、external_connections=NO、writes=NO。
- **结项状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。SQLite + loopback mTLS未验证生产独立故障域或Witness自身anti-rollback。


## 6.26 Round140-TAI-35 — Witness自身防回滚与第二层恢复根

- **问题与背景：** Round139已把Witness记录链持久化到SQLite并通过mTLS提供远程访问，但Witness数据库/WAL/普通备份自身若恢复到内部一致的旧快照，Round139的本地链、签名receipt和mTLS身份仍可能无法单独证明其高水位没有回退。
- **目标：** 为Round139 Witness增加第二层显式引导、独立持久化的Recovery Root；Recovery Root记录Witness自己的sequence、record digest及双前驱链，所有Witness读写均先比对恢复根，且仅在恢复根确认后对上层返回成功。
- **新增实现：** scripts/spare_parts_provider_grant_floor_witness_recovery_root.py，提供SQLiteWitnessRecoveryRoot及RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness。恢复根使用独立root ID/key pin、WAL/FULL、append-only签名记录、root sequence CAS和完整历史/签名重验；恢复根namespace须先显式bootstrap为零高水位，禁止TOFU。
- **跨轮次并发修正：** Round140复核Round137发现TrustedUtcSource取证位于SQLite写事务外时，两个Issuer实例可能先取到source sequence 1/2、却以2/1顺序提交。现将source attestation调用置于同一BEGIN IMMEDIATE事务内，以数据库writer reservation串行化source取证与event/head提交；source adapter必须配置有限I/O deadline，锁等待超时fail-closed。专项回归沿用test_two_issuer_instances_allocate_unique_monotonic_sequences。
- **安全状态机：** 1）本地Witness与恢复根sequence/digest一致，允许读取/推进；2）本地恰好多一条且previous digest等于恢复根已锚digest时，允许用稳定request ID补锚以覆盖Witness提交后响应丢失窗口；3）本地落后、同序列不同digest、前驱不符或多条未锚定记录均fail-closed；4）恢复根不可用时不得先修改Witness；5）恢复根未显式bootstrap时不得自动创建信任。
- **一致性边界：** Witness与Recovery Root是两个独立SQLite文件，adapter拒绝相同数据库路径；SQLite BEGIN IMMEDIATE只在单个数据库文件内提供本机CAS语义，不是跨主机共识。两个文件同机、同管理员、同存储阵列或同备份域，仍可同时回滚；恢复根自身还必须由更高层离线OTR/多方签名/WORM/独立外部高水位保护。
- **验收矩阵：** ASSET-000143 / ERRT-001～ERRT-023，覆盖显式恢复根bootstrap、零高水位、文件持久化、数据库路径隔离、Witness Genesis/advance ack-before-return、重启、旧快照回滚、Witness文件丢失/重建、同序列fork、单条pending恢复、多条gap拒绝、恢复根outage零变更、root request幂等/冲突、并发CAS、签名/规范化JSON/Head篡改、key drift、schema fail-closed、内存数据库拒绝及namespace绑定。
- **交付物：** 新增恢复根实现与22项unittest；专题文档docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-recovery-root-anti-rollback.md；矩阵resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-recovery-root-anti-rollback-v1.csv；登记KNOW-000079 / ASSET-000143 / REL-000251；更新章节README、资源README、ASSET-INDEX、ENTITY-REGISTRY和TaskHistory。
- **生产边界：** 本轮只做本地synthetic reference验证，不部署第二台独立主机、生产mTLS Recovery Root transport、HSM/KMS、WORM、OTR恢复根或独立备份域；不得将“两个文件路径不同”写成“生产独立故障域已成立”。机床现场连接、真实时间源验证及生产业务写入均不在本轮范围。
- **验收标准：** 23项ERRT场景逐项映射自动化测试；Witness本地快照回滚/删除/分叉可被仍然存在的Recovery Root检测；单事件commit-response-loss可恢复且exact retry不重复推进；多事件gap、根不可用和根未bootstrap均fail-closed；全库Knowledge Quality、CH12数值资源和strict lint通过。
- **专项测试结果：** Round140新增22个专项测试方法，另复用Round137跨Issuer并发source sequence回归测试1项；ERRT-001～ERRT-023全部映射到自动化测试并通过。全库1784 tests / 41 skipped。
- **最终CI：** [Knowledge Quality Run 47020711249](https://github.com/rexyll/cnc-knowledge/actions/runs/47020711249)，测试head 3e6302a701d17643f863ddc038bb076b1b1a5962；Knowledge structure and data quality、CH12 numerical resource tests两个必需job均completed/success；strict knowledge lint 0 errors；CH17离线30/30，failed=0、external_connections=NO、writes=NO；business_test_status=NOT_RUN。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。本地双SQLite文件仅为synthetic reference，未证明生产独立主机/管理员/存储/备份故障域、Recovery Root自身更高层防回滚或真实机床/时间源运行。


## 6.27 Round141-TAI-36 — Recovery Root生产独立故障域、离线信任根与灾难恢复

- **问题与背景：** Round139/140已具备本地SQLite Witness、mTLS Witness transport和第二层Recovery Root reference adapter，但仍未形成可部署的生产信任拓扑。仅分离数据库文件路径无法抵抗同主机、同管理员、同存储、同备份账号或同云控制面的共同失陷；Recovery Root自身也存在密钥丢失、旧备份恢复、误操作和站点灾难风险。
- **目标：** 定义可执行的生产部署基线与恢复操作流程，明确独立故障域、离线Root of Trust（OTR）、签名备份、恢复授权、多方审批、RPO/RTO和定期演练的边界；把软件检测能力与组织/基础设施控制分开验收。
- **本轮阶段A交付：** 新增专题文档 \`provider-grant-floor-witness-recovery-root-production-deployment-and-dr.md\`，给出至少三个安全域：在线Witness域、独立在线Recovery Root域、离线OTR/备份恢复域；分别定义身份/网络/管理员/密钥/存储/备份隔离；明确Recovery Root不与Witness共用管理员、KMS权限、备份凭据、云账户或可写管理面。
- **信任与密钥：** Recovery Root服务身份、签名key、客户端mTLS身份和OTR审批密钥分离；在线签名私钥优先HSM/KMS不可导出密钥；OTR采用离线多方阈值/多签授权，至少双人控制；轮换/吊销须有旧key与新key交叉签名、独立审批和单调key epoch；密钥遗失或疑似泄漏时禁止静默重建信任。
- **备份与恢复：** 定义加密、签名、不可变/对象锁定的WORM备份；备份元数据包含root ID、namespace、root sequence、root head digest、schema version、signing key ID/epoch、备份时间声明、manifest digest与签名；备份本身不得成为新的信任来源，恢复前必须由在线Recovery Root或离线OTR认可其高水位。恢复必须先隔离网络和写入，再验证签名/manifest/schema/key epoch/high-water，执行恢复后只读对账，最后经双人审批解封。
- **故障与灾难场景：** 至少覆盖Witness主机丢失、Recovery Root主机丢失、区域/账户级灾难、备份损坏或回滚、签名密钥泄漏/丢失、mTLS CA失陷、OTR审批材料不可用、Root与Witness状态不一致、网络分区与恢复过程二次中断。每个场景须定义检测信号、禁止操作、恢复决策、授权角色、恢复后验证和回滚路径。
- **一致性与可用性：** 在线Recovery Root仍需单写者线性一致CAS；不得把异步复制或共享文件系统称为强一致。跨区域双活不是默认方案；如无经过验证的共识/quorum，不允许两个站点同时签发推进。主备切换必须由OTR授权新的active epoch/leader fencing token，旧站点恢复连接后必须被隔离并拒绝写入。
- **运行控制：** 定义RPO=0（已向Issuer确认成功的Root推进不得丢失）作为目标，RTO需由业务方明确；在无法证明RPO=0时必须停写，不允许静默回退到本地Witness。监控Root高水位滞后、签名失败、key epoch漂移、备份年龄、复制延迟、CAS冲突、时间源异常和恢复演练逾期。
- **演练矩阵：** 新增DR场景矩阵，至少覆盖备份manifest篡改、旧快照恢复、key epoch过期、双站点split-brain fencing、单事件commit-response-loss、Root不可达、Witness重建、OTR双人审批和恢复后高水位对账。所有自动化测试必须标注LOCAL_SYNTHETIC_TEST；真实故障域/组织审批/硬件安全模块验收必须留作PRODUCTION_OPERATIONAL_EVIDENCE，不得由单元测试替代。
- **生产边界：** 当前只有文档与本地代码参考，不连接真实云、机房、HSM/KMS、WORM或生产PKI；不执行任何外部写入，不生成可用于生产的密钥或证书，不声称RPO/RTO达标。
- **验收标准：** 威胁模型覆盖管理面、控制面、数据面和备份面；每个灾难场景具备检测/隔离/授权/恢复/验证步骤；备份manifest字段与签名/高水位校验规则无歧义；明确双活禁用与leader fencing；所有生产前置条件可追踪到责任角色和证据，不把架构建议写成已部署能力。
- **当前状态：** IN_PROGRESS / DESIGN_ONLY / NOT_PRODUCTION_VALIDATION。阶段A只完成生产架构、DR runbook和验收门禁；后续阶段再实现远程Recovery Root mTLS服务与可验证备份工具。


### Phase B1 — Recovery Root远程mTLS服务与客户端适配器（2026-12-03）

- **实现目标：** 在Round140本地Recovery Root之上建立远程HTTPS/mTLS访问层，允许Round140 wrapper接入另一个主机上的Root adapter，不把本地SQLite文件误作生产故障域。
- **新增模块：** `scripts/spare_parts_provider_grant_floor_witness_recovery_root_service.py`，新增Root-scoped客户端证书指纹授权、Root/Witness/namespace/operation四层白名单、POST-only服务、strict canonical JSON与请求体上限、nonce-bound Ed25519 receipt（回执显式签署Witness ID，包括空head读取）和HTTPS client。
- **接口：** `read/bootstrap/advance`；`advance`携带Witness record、expected Root sequence/digest及稳定request ID。客户端验证TLS CA/hostname和带外Recovery Root公钥pin；传输结果未知时不自动重试。
- **兼容修正：** `RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness`从SQLite具体类型检查改为固定的root身份/公钥/read/bootstrap/advance接口契约；本地同路径防误配检查仍保留。
- **专项测试：** 新增`tests/test_spare_parts_provider_grant_floor_witness_recovery_root_service.py`，12项测试方法；新增ERRM-001～ERRM-018矩阵（18项场景，部分由同一测试覆盖）。
- **文档：** `provider-grant-floor-witness-recovery-root-mtls-service.md`，与`resouces/17-operation-maintenance-and-repair/`同步归档。
- **最终验收：** Knowledge Quality Run 47028924629 / head b12700316f632464c633ae40b1eb3c6c45bb7bc7通过；全库1797 tests / 41 skipped，12项专项方法通过，两个必需Job success，strict lint 0 errors，CH17离线30/30。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。Loopback mTLS不构成生产PKI或独立故障域证明。


### Phase B2 — Recovery Root离线OTR签名备份与只读恢复验证器（2026-12-03）

- **实现目标：** 为Recovery Root增加一致性数据库快照、独立OTR签名Manifest和只读恢复前验证；明确签名有效不等于备份最新，备份内容不能成为自己的信任根。
- **新增模块：** `scripts/spare_parts_provider_grant_floor_witness_recovery_root_backup.py`，使用SQLite Online Backup API生成快照包；Manifest绑定backup ID、previous manifest digest、Root identity/key fingerprint、OTR key ID/fingerprint、schema/application ID、snapshot size/SHA-256和每个namespace的Root/Witness双层高水位。
- **双层签名：** Root记录链保持在线Root Ed25519 signer；Manifest由调用方显式注入的独立OTR Ed25519 signer签名，代码拒绝Root signer与OTR signer使用相同公钥。Manifest签名域与Root record签名域隔离。
- **只读验证：** `verify_recovery_root_backup()`要求调用方从备份包外提供OTR public-key pin、准确的Manifest digest、previous manifest digest、Root identity/key pin和完整namespace精确高水位。只执行只读文件/SQLite验证，不恢复、不启动服务、不改写高水位。
- **安全语义：** Manifest签名/摘要、SQLite完整性、schema/application ID、append-only trigger、Root record签名/前驱/request index/head以及namespace集合均重新核验。旧快照低于外部OTR high-water、超前于授权head、分叉或缺少namespace均fail-closed；不自动取最大值/重置为零。
- **明确限制：** 当前工具不做加密，不提供WORM/对象锁，不实现离线OTR custody或双人审批系统，不执行写入式restore；encryption key ID只是外部引用，不能作为加密证据。
- **专项测试：** 新增 `tests/test_spare_parts_provider_grant_floor_witness_recovery_root_backup.py`，ERRB-001～ERRB-020矩阵，覆盖双层签名、key分离、Manifest链、SQLite snapshot、内部Root链、外部high-water、no-overwrite和只读行为。
- **文档/登记：** KNOW-000081、ASSET-000145、REL-000253；专题文档与资源副本、CSV矩阵、章节README、资源README、ASSET-INDEX和ENTITY-REGISTRY同步。
- **最终验收：** Knowledge Quality Run 47029828453 / head 88b46a7bac6bdb3f87c88d33f6f2ed584369c3db通过；全库1818 tests / 41 skipped，21项Recovery Root backup专项测试方法通过，ERRB-001～ERRB-020全部完成测试映射；两个必需Job success，fixture validator 0 errors / 5 warnings，strict lint 0 errors，CH17离线30/30。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。此结果不代表生产加密/WORM、离线OTR custody、写入式restore或独立故障域已完成。


### Phase C1 — Recovery Root备份OTR多方审批声明与签名验证（2026-12-03）

- **目标：** 在Phase B2已验证备份之上增加独立OTR阈值审批声明，复用Round132既有`TrustRootPinSet`，不创建平行OTR根。
- **新增模块：** `scripts/spare_parts_provider_grant_floor_witness_recovery_root_backup_otr_approval.py`；基于已只读验证的backup report生成审批body，提供domain-separated signing bytes/digest和阈值签名验证。OTR私钥不进入模块。
- **审批绑定：** 精确绑定Manifest/previous digest、snapshot SHA-256、Root身份/key fingerprint、全namespace双层high-water digest、approval policy ID/revision/digest、OTR root-set authority/cluster/revision/digest、approval sequence/predecessor、requester/change ticket及可信UTC时间窗口。
- **阈值与职责分离：** 策略threshold不得低于TrustRootPinSet既有strict-majority阈值；签名成员必须唯一、已pin且签名有效。默认requester不得同时计入approver。
- **防重放：** verifier必须从备份包/审批封套外接收Root Set digest、policy digest、approval digest、expected sequence、previous approval digest及trusted UTC。审批封套不能建立自己的latest high-water。
- **用途隔离：** purpose固定`BACKUP_ARCHIVE`；报告`restore_authorized=false`。不允许将归档审批解释为数据库restore、Root推进或站点解封许可。
- **新增测试/资源：** 新增`tests/test_spare_parts_provider_grant_floor_witness_recovery_root_backup_otr_approval.py`；ASSET-000146 / OTRA-001～OTRA-027；KNOW-000082、REL-000254及docs/resouces文档副本。
- **最终验收：** Knowledge Quality Run 47035664045 / head 77eb79e72368aaccbd31b01ded28163f25410714 completed/success；两个必需Job均成功；全库1845 tests / 41 skipped，27项新增OTR审批专项测试方法全部通过并映射OTRA-001～027；CH12 numerical resource tests success；fixture validator 0 errors / 5 warnings；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO；strict knowledge lint 0 errors。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


### Phase C2 — Recovery Root HSM/KMS不可导出Ed25519签名Provider接口（2026-12-03）

- **目标：** 建立不接收私钥bytes的provider-neutral HSM/KMS签名契约、独立key attestation验证和本地公钥验签；本阶段不连接真实云/HSM/KMS。
- **新增模块：** `scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_signer.py`，定义`HsmKmsSigningProvider`、`SigningKeyPin`、`AttestationAuthorityPin`、`ProviderKeyMetadata`、`ProviderSignature`及`NonExportableEd25519HsmKmsSigningAdapter`。
- **安全规则：** 每次签名重新读取Provider metadata；精确校验provider/account/key/version/algorithm/public key fingerprint/key epoch/protection class；通过独立attestation authority pin验证签名证明、non-exportable声明、SIGN-only用途及有效期；调用Provider签署原始bytes后本地Ed25519验签。
- **失败语义：** Provider unavailable时不回退软件key；unknown outcome不自动重试；message字节/大小、operation ID、trusted UTC均校验；key和attestation authority公钥必须不同。
- **测试/资源：** 新增`tests/test_spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_signer.py`；37项专项测试方法全部通过，映射ASSET-000147 / HKMS-001～HKMS-037；KNOW-000083、REL-000255及docs/resouces专题文档。
- **最终验收：** Knowledge Quality Run 47049476930 / head 331fef56ee3aa0adafb736edc390ab136576f37d; 37/37 HSM/KMS signer dedicated test methods passed; full suite 1882 tests / 41 skipped; both required jobs success; CH12 numerical resource tests success; CH17 offline 30/30, failed=0, business_test_status=NOT_RUN, external_connections=NO, writes=NO; fixture validator 0 errors / 5 warnings; strict knowledge lint 0 errors; LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **生产边界：** Synthetic provider/attestation issuer使用测试软件密钥，仅验证协议与验签路径，不证明硬件不可导出。当前SQLite Recovery Root和Round141 Manifest signer仍直接接收Ed25519PrivateKey；调用链集成留待后续。未部署云SDK、HSM/KMS、生产attestation、持久operation journal、rotation/revoke或真实故障域。

### Phase C3 — Recovery Root在线HSM/KMS签名调用链集成（2026-12-03）

- **目标：** 将Phase C2 provider-neutral non-exportable signer接入Recovery Root在线记录签名与mTLS receipt签名，确保现有Root记录格式、签名域、公钥pin、nonce绑定与wire schema不变。
- **范围：** 修改`SQLiteWitnessRecoveryRoot`，增加provider-neutral signer与可信UTC回调注入；HSM模式不得同时提供software private key；启动时固定signer key ID与32字节Ed25519公钥；历史Root record使用公钥重验；Root record与receipt都通过单一签名适配函数执行。
- **Trusted UTC：** 调用方必须注入可信时间回调，提供最新、可验证的UTC RFC3339值；禁止从Witness checkpoint推断时间，禁止使用系统时钟替代TrustedUtcSource。
- **失败语义：** Provider metadata/attestation/key epoch/公钥pin/签名验证或trusted UTC失败时fail-closed；不自动重试、不fallback软件key；provider签名失败时Root SQLite事务回滚，Root head不得前移。
- **验收矩阵：** ASSET-000148 / RHKI-001～RHKI-010，覆盖provider key pin、Root record签名、重启后公钥重验、mTLS receipt签名、可信UTC缺失/不可用、provider unavailable、无软件fallback、事务回滚及Legacy software reference兼容。
- **交付物：** HSM/KMS adapter新增只读key_id/public_key/key_epoch；Recovery Root签名路径集成；4项Root-HSM专项测试；专题文档及resouces副本；CSV矩阵；KNOW-000084 / ASSET-000148 / REL-000256/000257；章节README、资源README、ASSET-INDEX、ENTITY-REGISTRY和当日TaskHistory更新。
- **明确限制：** 不连接真实HSM/KMS或生产attestation；不实现provider operation journal、unknown outcome查询/恢复、key rotation/revoke或生产PKI；HSM网络签名当前发生在SQLite写事务内，真实Provider有界I/O与持久幂等协调设计是生产前置条件；离线OTR Manifest仍使用独立离线密钥，不可与在线Root signer混用。
- **验收状态：** CI_PENDING；只可标记为LOCAL_SYNTHETIC_TEST / NOT_PRODUCTION_VALIDATION，待GitHub Actions全库与质量门禁完成后更新实际结果。


### Round145-TAI-40 Phase C4 — Recovery Root HSM/KMS签名操作journal与unknown-outcome恢复（2026-12-03）

- **目标：** 为Round144在线Recovery Root HSM/KMS签名路径增加持久化签名意图、Provider operation status查询、unknown-outcome对账与人工rearm门禁；保持Root record canonical body、签名域、mTLS receipt wire schema和在线/离线OTR key域隔离。
- **持久化journal：** 新增`scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_operation_journal.py`，使用与Root数据库不同的SQLite文件，绑定root ID、key ID/version/epoch、公钥fingerprint、purpose、operation ID和精确message bytes。状态为PREPARED、DISPATCHING、UNKNOWN、SIGNED、COMMITTED、FAILED_FINAL，并保存追加式状态事件。
- **Provider查询契约：** 扩展HsmKmsSigningProvider，增加按稳定operation ID查询操作结果；状态包含SUCCEEDED/PENDING/FAILED/NOT_FOUND。SUCCEEDED签名取回后必须由固定公钥重新验证；PENDING保持UNKNOWN；NOT_FOUND只有真实Provider保证强一致终态时才有效，且仍需显式operator confirmation与approval reference才能rearm。不得因timeout或unavailable自动重签。
- **Root两阶段/三阶段调整：** advance先在只读快照中验证并构造签名message、结束该事务；之后将journal intent/dispatch claim持久化并执行Provider网络签名；最后重新开启Root BEGIN IMMEDIATE，复核预检head与CAS条件后追加record并更新Root head。Provider网络I/O不再持有Root SQLite写事务。
- **恢复语义：** Provider已签名而response loss时按operation ID取回原签名；SIGNED但Root事务未提交时复用journal签名；Root已提交但COMMITTED状态未落盘时，利用Root request replay发现已存在记录并补标journal；相同receipt nonce/body重放时返回原签名。
- **专项测试：** 新增9项Root/journal集成测试，覆盖response lost、Provider PENDING、非终态NOT_FOUND拒绝、显式rearm、operation ID payload reuse、Root write transaction lock隔离、Root commit-response-loss replay、receipt replay和journal/Root DB路径隔离；Round144既有HSM/Trusted UTC失败回归继续保留。
- **测试资源：** ASSET-000149 / RHOJ-001～RHOJ-012；KNOW-000085；专题文档及资源副本、CSV矩阵、章节README、资源README、ASSET-INDEX、ENTITY-REGISTRY、TaskHistory同步更新。
- **生产限制：** 当前journal是本地独立SQLite文件，不代表独立主机/磁盘/管理员故障域，亦不具备WORM/外部防回滚/加密或生产高可用；Synthetic Provider的操作状态为内存Fake，不证明供应商侧持久幂等或强一致NOT_FOUND语义。journal audit timestamp仅供审计，不是TrustedUtcSource。未连接真实HSM/KMS SDK或生产账本。
- **最终验收：** [Knowledge Quality Run 47061735380](https://github.com/rexyll/cnc-knowledge/actions/runs/47061735380) / tested head `50de023cb7688258d43749326ef6684722fd56c1` completed/success；两个必需Job均completed/success；全库1895 tests / 41 skipped；CH12 numerical resource tests success；CH17 fixture validator 0 errors / 5 warnings；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO；strict knowledge lint 0 errors。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


### Round146-TAI-41 Phase D1 — Provider Operation Lookup资格合同与状态响应绑定（2026-12-03）

- **目标：** 补强Round145 operation journal的Provider状态查询信任边界，阻止未绑定provider/account/key/epoch/message上下文的PENDING/FAILED/NOT_FOUND响应被错误解释；仅允许经过域外资格pin确认的线性一致终态NOT_FOUND进入人工rearm流程。
- **新增资格pin：** 在`scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_signer.py`新增`ProviderOperationLookupContractPin`，固定provider/account、contract ID、persistent operation-ID idempotency、LINEARIZABLE/EVENTUAL一致性、terminal NOT_FOUND策略，以及idempotency/status保留窗口。终态NOT_FOUND必须LINEARIZABLE；idempotency retention不得短于status retention。
- **状态响应绑定：** `ProviderOperationStatus`要求返回operation ID、provider/account、lookup contract ID、key ID/version/epoch及message SHA-256。adapter逐字段与immutable key pin/lookup contract/本次message比较；SUCCEEDED签名重新使用固定Ed25519公钥验证；非终态NOT_FOUND保持UNKNOWN，Provider未经pin授权声明terminal NOT_FOUND时拒绝。
- **Journal schema v2：** journal_config和每条signing_operations记录均持久化operation_lookup_contract_id；Coordinator reopen时检查合同ID一致，合同漂移fail-closed。旧schema v1缺少合同固定信息，明确拒绝自动升级并返回`LEGACY_JOURNAL_V1_REQUIRES_LOOKUP_CONTRACT_RECONCILIATION`，须人工对账后另行处理。
- **专项测试/矩阵：** 新增8项专门测试方法；ASSET-000150 / ROLC-001～ROLC-010共10项场景，覆盖provider/account pin、持久幂等、linearizable NOT_FOUND、保留窗口关系、响应逐字段错配、未授权finality、旧journal v1与合同重启漂移。
- **文档/登记：** KNOW-000086、ASSET-000150、REL-000260/000261；专题文档及resouces副本、CSV矩阵、章节README、资源README、ASSET-INDEX、ENTITY-REGISTRY、关系README和TaskHistory同步。
- **生产限制：** 当前Provider状态对象不是Provider签名的状态票据；响应真实性仍依赖真实SDK/API认证传输、端点身份校验和已资格化的供应商一致性合同。Synthetic Provider不证明供应商幂等、查询线性一致或保留窗口；未连接真实HSM/KMS/生产服务。journal本地SQLite亦不是WORM或独立故障域。
- **最终验收：** [Knowledge Quality Run 47063874149](https://github.com/rexyll/cnc-knowledge/actions/runs/47063874149) / tested head `428752d7d3ce75b4a4c81229f4822c4477fb2a96` completed/success；两个必需Job success；全库1903 tests / 41 skipped；CH12成功；CH17 fixture validator 0 errors / 5 warnings；离线模拟30/30、failed=0、external_connections=NO、writes=NO；strict knowledge lint 0 errors。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


### Round147-TAI-42 Phase D2 — Provider Operation Status签名证明与Nonce防重放（2026-12-03）

- **目标：** 在Round146 out-of-band lookup contract和响应字段绑定基础上，为Provider操作状态查询增加独立Ed25519签名证明；每次查询生成256-bit随机nonce，绑定状态正文、查询合同、Provider账户、业务key epoch、原始message摘要和成功签名摘要，并将证明持久保存到append-only journal。
- **状态密钥：** 新增`ProviderOperationStatusAuthorityPin`，域外固定Provider/account、authority ID、status key ID/version/epoch、公钥和max validity；状态签名密钥必须独立于Root业务签名key与attestation authority key，算法限定Ed25519，证明有效期配置上限3600秒（默认300秒）。
- **证明格式：** 新增JCS canonical status proof格式`cnc-hsm-kms-provider-operation-status-proof-v1`，使用独立签名domain和digest domain；proof body绑定proof ID、status authority身份、provider/account、lookup contract、operation ID、业务key ID/version/epoch、message SHA-256、status/failure/finality、result signature SHA-256、request nonce及issued/expires时间。Adapter以可信UTC校验时效，以status pin验签，再逐字段核对归一化对象；SUCCEEDED还需对业务原始message重新验签。
- **持久化：** HSM/KMS operation journal升级schema v3；journal_config与每笔operation固定Provider ID/account、Root/key/lookup contract和Status Authority身份/公钥指纹；新增`operation_status_proofs`表保存proof ID、nonce、digest、status、authority、canonical body、signature和时间，nonce全局唯一，proof表UPDATE/DELETE拒绝。journal写入入口再次用固定Status Authority公钥验签，并核对对象字段与签名正文一致；证明入账生成同状态审计事件。
- **迁移边界：** schema v1/v2均拒绝自动升级，分别返回`LEGACY_JOURNAL_V1_REQUIRES_STATUS_PROOF_RECONCILIATION`与`LEGACY_JOURNAL_V2_REQUIRES_STATUS_PROOF_RECONCILIATION`；须保留旧文件并对账UNKNOWN/DISPATCHING操作。
- **专项测试/矩阵：** 新增8项专项测试方法；ASSET-000151 / RSP-001～RSP-012共12项场景，覆盖独立状态key、proof签名/nonce/时效/身份绑定、结果摘要、journal二次验签、对象字段篡改及v1/v2 fail-closed。
- **文档/登记：** KNOW-000087、ASSET-000151、REL-000262/000263；专题文档及resouces副本、CSV矩阵、章节README、资源README、ASSET-INDEX、ENTITY-REGISTRY、关系README和TaskHistory同步。
- **生产限制：** 当前使用软件Synthetic Provider与本地SQLite，不连接真实HSM/KMS或状态服务。Status Authority Pin只是域外公钥配置；真实Provider状态key托管、密钥轮换/吊销、状态签名服务与真实查询后端的绑定仍需供应商证据。状态签名证明本身不证明供应商数据库语义；LINEARIZABLE NOT_FOUND仍依赖Round146的合同资格。journal不是WORM/防回滚/跨故障域账本。
- **最终验收：** [Knowledge Quality Run 47069051898](https://github.com/rexyll/cnc-knowledge/actions/runs/47069051898) / tested head `fc4845b8bec85d4143c8ab5c3548be4d1f5bea2e` completed/success；两个必需Job success；全库1911 tests / 41 skipped；CH12成功；CH17 fixture 0 errors / 5 warnings；离线30/30、failed=0、external_connections=NO、writes=NO；strict lint 0 errors。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


### Round148-TAI-43 Phase D3A — Provider Status Authority密钥生命周期与Nonce共享账本基础组件（2026-12-03）

- **目标：** 扩展Round147独立Status Authority key pin与per-query nonce机制，建立key rotation/version/epoch lineage、overlap windows、suspension/revocation、pin-set anti-rollback checkpoint和事务化nonce防重放ledger的可测试基础组件。
- **生命周期模型：** 新增`scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_lifecycle.py`；StatusAuthorityKeyLifecyclePin固定Provider/account/authority、key ID/version/epoch、Ed25519公钥/fingerprint、max proof validity及ACTIVE/OVERLAP/SUSPENDED/REVOKED状态。状态单向迁移、历史key不删除、epoch严格递增；旧key轮换采用signing/verification双截止时间，且verification窗口必须覆盖signing截止后最大proof有效期。
- **PinSet更新链：** StatusAuthorityPinSet使用sequence/previous digest/full key set；独立Ed25519 update signer签署JCS canonical body及domain-separated digest/signature。校验update signer独立、历史key材料不可变、状态不可回滚、active key唯一和新epoch单调。
- **Checkpoint与恢复边界：** StatusAuthorityPinSetJournal本地SQLite追加式保存完整更新链，重开时从genesis重新验签，并要求独立外部StatusAuthorityPinSetCheckpoint与head精确匹配；本地journal明确`rollback_resistant=False`。数据库和外部checkpoint若同故障域共同回滚，本地模型无法检测；checkpoint服务尚未接入既有Root-of-Roots/Quorum/External Floor。
- **Nonce ledger：** SQLiteStatusProofNonceLedger将nonce（64 lower-hex）、request ID、operation ID、node ID固定写入唯一reservation；事件状态RESERVED→DISPATCHED→VERIFIED或REJECTED；查询timeout保持DISPATCHED且不回收nonce。SQLite事务只保证同一事务数据库域的跨连接/进程唯一性，不是跨主机全局共识或多节点强一致存储。
- **测试/矩阵：** 新增17项专项unittest方法；ASSET-000152 / SAL-001～SAL-016映射16项场景，覆盖签名更新、错误签名/sequence、epoch/key material复用、状态回滚、overlap窗口、暂停/撤销、外部checkpoint和nonce竞争/timeout。
- **文档/登记：** KNOW-000088、ASSET-000152、REL-000264/000265；专题文档与resouces副本、CSV矩阵、章节README、资源README、ASSET-INDEX、ENTITY-REGISTRY、关系README和TaskHistory同步。
- **最终验收：** [Knowledge Quality Run 47072911879](https://github.com/rexyll/cnc-knowledge/actions/runs/47072911879) / tested head `dd92841b5eff188d90b5898e990984fe9bf336bb` completed/success；两个必需Job success；全库1928 tests / 41 skipped；CH12 numerical resource tests success；CH17 fixture 0 errors / 5 warnings；CH17离线模拟30/30、failed=0、external_connections=NO、writes=NO；strict knowledge lint 0 errors。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。



### Round148-TAI-43 Phase D3B — Provider Status Authority PinSet与Nonce账本端到端集成（2026-12-03）

- **目标：** 将D3A的Status Authority签名PinSet生命周期与nonce账本接入Round147 Provider Operation Status proof Adapter、持久Operation Journal和Durable Coordinator，确保轮换/撤销策略在真实状态查询路径中生效，nonce只能在proof持久化后进入VERIFIED。
- **Adapter集成：** 新增`status_authority_pinset_journal`和`status_authority_pinset_checkpoint_provider`注入项。每次status proof核验按外部checkpoint刷新并从genesis重验签名PinSet链；依proof的status key ID/version/epoch定位唯一key，执行ACTIVE/OVERLAP/SUSPENDED/REVOKED授权、Trusted UTC与proof有效期检查；状态key与业务key、Attestation Authority、PinSet Update Signer密钥域隔离。
- **Journal schema v4：** 生命周期模式下固定PinSet genesis digest和Update Signer fingerprint；每条proof记录status key identity和PinSet sequence/digest；Journal写入边界再次读取外部checkpoint、重验PinSet链、授权key并二次验签，PinSet head变化时拒绝写入。schema v1/v2/v3不自动迁移；v3错误码为`LEGACY_JOURNAL_V3_REQUIRES_STATUS_PINSET_RECONCILIATION`，须保留旧日志并人工对账后新建v4。
- **Coordinator nonce流程：** 新增可选nonce ledger与node_id；每次status lookup生成新的256-bit nonce和派生request ID；先RESERVED、再DISPATCHED、获取并验真proof、Journal durable insert后才VERIFIED并保存proof digest。异常/超时/未知结果保持RESERVED或DISPATCHED，不回收旧nonce，恢复使用新nonce。
- **测试/矩阵：** 新增6项专项测试方法；ASSET-000153 / SLI-001～SLI-006覆盖新key轮换、旧keyoverlap、撤销拒绝、Coordinator nonce顺序、v3→v4显式reconciliation与Update Signer key-domain collision。
- **文档/登记：** 新增KNOW-000089、ASSET-000153、REL-000266/000267；新增专题文档、resouces副本及CSV矩阵，更新章节README、资源README、ASSET-INDEX、ENTITY-REGISTRY、关系README和TaskHistory。
- **生产限制：** 当前checkpoint provider和nonce ledger均通过接口接入，但具体测试使用同进程PinSet checkpoint callback和SQLite ledger。未连接生产Root-of-Roots/Quorum/External Floor、跨主机共享强一致nonce服务、真实Provider PKI/HSM/KMS、WORM、跨故障域归档或灾备。SQLite参考实现不能作为多主机全局防重放服务。
- **最终验收：** [Knowledge Quality Run 47077236247](https://github.com/rexyll/cnc-knowledge/actions/runs/47077236247) / tested head `9cca69c90f0e4f8ac19223dbf08f82a8efb73a62` completed/success；两个必需Job success；全库1934 tests / 41 skipped；CH12 numerical resource tests success；CH17 fixture 0 errors / 5 warnings；离线模拟30/30、failed=0、external_connections=NO、writes=NO；strict knowledge lint 0 errors。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


### Round148-TAI-43 Phase D3C — Provider Status Proof归档与PinSet历史恢复（2026-12-03）

- **目标：** 在D3B生命周期PinSet/nonce coordinator集成基础上，完成PinSet历史导出/恢复、schema v5签名status proof archive、归档链只读验证和本地持久归档对象的进程重启验证。
- **PinSet历史：** 导出genesis与每条签名update、predecessor/digest和Trust Anchor身份；独立验证时不得信任导出包自带公钥。restore_history仅在目标路径不存在、导出包签名链有效且外部checkpoint精确匹配时重建新空PinSet Journal。
- **Operation Journal v5：** 保存proof key身份、PinSet sequence/digest、proof issued/expires/recorded时间和trusted verified_at_utc；all_status_proofs为只读inventory。v4缺少历史可信验证时间，不自动补造，必须显式reconciliation。
- **Signed Proof Archive：** Writer对schema v5 journal snapshot逐条复验canonical proof body、status proof signature、历史PinSet授权、nonce唯一性和checkpoint；创建JCS canonical、domain-separated、独立Ed25519签名content-addressed manifest chain；Verifier只读核验完整链、历史前缀、签名、PinSet checkpoint和跨代proof/nonce唯一。
- **Filesystem Store：** 新增`FileSystemImmutableStatusProofArchiveStore`，提供本地SHA-256 content-addressed create-only object，0700目录/0600文件、O_EXCL、fsync/read-back，拒绝最终目录/对象symlink；新实例重开后验证对象摘要并复验完整签名manifest链。InMemory Store保留为测试替身。
- **测试/矩阵：** 新增2项filesystem专项测试方法，FS-001/FS-002；D3C总计22项场景、22项专项测试方法，ASSET-000154。
- **文档/登记：** KNOW-000090、ASSET-000154、REL-000268/000269；docs/resouces正文、CSV、章节README、资源README、ASSET-INDEX、ENTITY-REGISTRY、关系README和当日TaskHistory同步。
- **最终验收：** [Knowledge Quality Run 47084936051](https://github.com/rexyll/cnc-knowledge/actions/runs/47084936051) / tested head `34e4cc21f8c48193874c230fb9f8e2b7fadd15fd` completed/success；两个必需Job success；全库1956 tests / 41 skipped；CH12 numerical resource tests success；fixture 0 errors / 5 warnings；离线30/30、failed=0、external_connections=NO、writes=NO；strict knowledge lint 0 errors。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **生产限制：** Filesystem Store仅提供本地进程重启持久性和SHA-256篡改检测，不是WORM/Object Lock、rollback-resistant或跨节点服务；高权限文件系统管理员仍能替换/删除/回滚目录、卷和快照。未实现独立archive-head CAS/Quorum服务、生产远程对象存储、retention scheduler/legal hold/GC/compaction、Proof Archive回写Operation Journal、跨故障域归档或生产灾备。源proof journal不删除。


## Round148-TAI-43 Phase D3D — Provider Status Proof Archive外部Head Authority协议（计划）

- 目标：为D3C manifest chain引入独立单调archive head发布协议，分离content-addressed object store与head authority。
- 先定义transport-neutral `StatusProofArchiveHeadAuthority`、LINEARIZABLE GetHead、PublishHeadCAS、GetRequest、GetAudit、GetTrustStatus、签名receipt、精确请求journal及unknown-outcome恢复；随后以typed adapter集成Root-of-Roots/Quorum/External Floor，禁止跨namespace混用Root/Continuity记录。
- Head必须绑定archive scope、generation、manifest/object digest、predecessor、PinSet checkpoint、signer trust、retention policy和publication request；发布前先验证对象及整条manifest/proof链。
- 实施测试覆盖并发CAS、fork/rollback、request幂等、响应丢失/重启恢复、external floor回退、namespace隔离、receipt验签、对象写入与head提交之间的崩溃窗口。
- 本地fake/SQLite只可标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不声称生产quorum/WORM/跨主机linearizability。不得删除源proof rows或自动GC。
- 设计文档：`provider-status-proof-archive-external-head-authority.md`；资源副本：`resouces/17-operation-maintenance-and-repair/provider-status-proof-archive-external-head-authority.md`。
- 当前状态：D3D-A SQLite Head Witness参考实现已提交并通过Knowledge Quality Run 47114916898；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。Root-of-Roots/Quorum/External Floor typed adapter仍待后续实施。


### Round148-TAI-43 Phase D3D-A — Scoped Archive Head Witness本地参考实现

- **实现：** 新增 scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_head.py，定义transport-neutral protocol、固定service/scope trust pin、Ed25519 nonce-bound receipt、SQLite reference adapter和Verifier-first publication Coordinator。
- **Scope：** 固定Provider/account/Status Authority/lookup contract/archive_id；请求及签名receipt均绑定scope与service epoch/key/trust revision。
- **持久状态：** BEGIN IMMEDIATE head CAS，generation严格+1；request ID绑定canonical request digest；append-only audit hash chain；重启后重验配置、audit和head一致性。
- **接口：** GetHead、PublishHeadCAS、GetRequest、GetAudit、GetTrustStatus；lost response按原request ID/digest和新recovery nonce查回。
- **防分叉：** 扩展D3C VerificationReport.previous_head；Coordinator先验证完整archive chain，再要求候选manifest直接前驱精确匹配当前head；验证器scope必须等于Witness pin。
- **测试/资源：** tests/test_spare_parts_provider_status_proof_archive_head.py，16项专项测试方法；ASSET-000155 / WHA-001～WHA-018共18项场景。
- **登记：** KNOW-000091、REL-000270/000271；同步docs/resouces专题、矩阵、README、ASSET-INDEX与TaskHistory。
- **边界：** 当前SQLite仅单机reference，rollback_resistant=false、cross_node_supported=false；minimum_head由调用方域外提供；尚无Root-of-Roots/Quorum/External Floor typed adapter、remote LINEARIZABLE/mTLS/RBAC/WORM或独立灾备。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **CI：** Run 47114916898 / head b6652ea449b6aa5fa368175f1aa394bea5afe359 completed/success；全库1972 tests / 41 skipped；两个必需Job success；CH12 success；fixture 0 errors / 5 warnings；离线30/30、failed=0、external_connections=NO、writes=NO；strict lint 0 errors。


### Round148-TAI-43 Phase D3D-B — Archive Head Quorum / External Floor typed integration（设计门禁）

- **设计结论：** 现有Root/Continuity quorum certificate绑定Root commit和Continuity entry双链，现有Root-of-Roots service只接受该certificate；RootOfRootsExternalFloor只保存Root-of-Roots四字段record floor。D3C archive manifest不是Root/Continuity checkpoint，禁止直接复用旧certificate/floor类型或将manifest/object digest填入root/continuity字段。
- **新类型：** ArchiveHeadCheckpoint（固定Provider/account/Authority/lookup contract/archive_id、generation、manifest/object digest、双predecessor、PinSet checkpoint、archive signer、retention policy）；独立archive quorum membership/vote domain；typed Root-of-Roots checkpoint kind与record v2；StatusProofArchiveExternalFloor。
- **兼容策略：** Root/Continuity v1 schema、signature domain、wire format和现有API保持不变；新增typed checkpoint registry，未知kind、namespace-kind错配和跨archive replay fail-closed。
- **协调顺序：** D3C verifier → D3D-A local head → archive quorum → Root-of-Roots typed record → archive external floor → caller out-of-band minimum floor；unknown outcome用原request ID/digest恢复，catch-up逐条推进。
- **文档：** provider-status-proof-archive-quorum-floor-integration-design.md（docs/resouces双份）。
- **实施计划：** B1 checkpoint/quorum；B2 Root-of-Roots typed record v2；B3 archive floor typed authority；B4 coordinator；B5 namespace/fork/rollback/concurrency/restart/unknown-outcome tests。
- **状态：** DESIGN / NOT_IMPLEMENTED。禁止把本地SQLite/成员replica描述成生产quorum、独立故障域或防回滚服务。


### Round148-TAI-43 Phase D3D-B1 — ArchiveHeadCheckpoint与独立3-of-5 Quorum参考实现

- **实现：** scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_status_proof_archive_quorum.py，新增ArchiveHeadCheckpoint、StatusProofArchiveHeadQuorumMembership、domain-separated Ed25519 vote/certificate与SQLiteStatusProofArchiveHeadQuorumReplica。
- **Checkpoint：** 由D3C StatusProofArchiveVerifier.verify_chain和immutable store read-back派生，绑定Provider/account/Authority/lookup contract/archive_id、generation、manifest/object digest及双前驱、PinSet checkpoint、archive signer fingerprint、retention policy digest、membership ID/epoch。
- **Quorum：** 固定5成员/3票；独立checkpoint kind、digest/vote/certificate domain；拒绝RootContinuityQuorumMembership类型混用、重复key/voter、非成员、坏签名、旧epoch、错误前驱与archive scope错配。
- **成员账本：** SQLite单成员WAL vote log，配置pin固定member/membership/epoch/key fingerprint；相同archive generation精确重放幂等，同代不同checkpoint拒绝equivocation；并发竞争单一赢家。
- **测试/资源：** 18项专项测试方法；ASSET-000156 / BQF-001～BQF-018。
- **CI：** Run 47122990774 / head db1faa4d362010d8c03ff3799397a8feddb16bd5 completed/success；全库1990 tests / 41 skipped，两个必需Job success，CH12 success，fixture 0 errors / 5 warnings，离线30/30、failed=0、external_connections=NO、writes=NO，strict lint 0 errors。
- **边界：** SQLite成员文件只模拟持久投票，不构成独立主机/管理员/备份故障域；Root-of-Roots typed record v2、Archive External Floor typed Authority及端到端Coordinator仍未实现。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。


### Round148-TAI-43 Phase D3D-B1 — 最终安全强化复验（2026-12-03）

- **修复：** Checkpoint factory改为接收类型化previous ArchiveHeadCheckpoint；非genesis验证要求minimum checkpoint对象与digest一致，并同时匹配manifest/object前驱、archive scope及membership；成员SQLite配置固定完整membership digest；JSON解析拒绝重复键与非JCS编码；PinSet genesis sequence=0纳入支持。
- **负向测试修正：** 分叉证书验证使用隔离的重置投票日志构造有效签名分叉，确保测试覆盖quorum verifier的域外minimum checkpoint拒绝，而不与replica自身的equivocation防护冲突。
- **新增测试：** PinSet genesis sequence=0、类型化minimum checkpoint双前驱验证；专项方法总数18，矩阵扩展BQF-001～BQF-018。
- **最终CI：** [Knowledge Quality Run 47122990774](https://github.com/rexyll/cnc-knowledge/actions/runs/47122990774) tested head `db1faa4d362010d8c03ff3799397a8feddb16bd5` completed/success；全库1990 tests / 41 skipped；CH12 success；CH17 fixture 0 errors / 5 warnings；离线30/30、failed=0、external_connections=NO、writes=NO；strict lint 0 errors。
- **最终状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；Root-of-Roots typed record v2、Archive External Floor和publisher coordinator仍待B2-B4。


### Round148-TAI-43 Phase D3D-B2 — Root-of-Roots Typed Checkpoint / Record v2

- **实现文件：** scripts/spare_parts_provider_grant_floor_witness_root_of_roots_typed.py；测试 tests/test_spare_parts_provider_root_of_roots_typed.py。
- **协议：** 新增typed request/record/receipt v2与显式checkpoint_kind路由；ROOT_CONTINUITY复用既有v1 quorum verifier，STATUS_PROOF_ARCHIVE_HEAD只接受独立Archive 3-of-5 certificate。
- **隔离：** archive membership registry、namespace kind/archive_id pin、request ID/digest幂等、CAS、nonce-bound GetHead/GetRequest/GetRecord；拒绝未知kind、跨kind证书、跨archive scope与v1 receipt伪装。
- **强化：** typed record非genesis双前驱非零；Archive checkpoint previous_archive_checkpoint_digest必须等于record previous_checkpoint_digest；receipt outcome与operation精确匹配。
- **测试/资源：** 15项专项测试方法；ASSET-000157 / BTR-001～BTR-015；专题docs/resouces双份。
- **状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；Run 47129071534 completed/success，2005 tests / 41 skipped，CH12 143 tests success，fixture 0 errors / 5 warnings，offline 30/30，strict lint 0 errors。InMemoryRootOfRootsTypedService仅本地合成参考，非持久化、非跨节点、非rollback-resistant。
- **下一步：** D3D-B3 StatusProofArchiveExternalFloor typed authority；B4 publisher coordinator/catch-up；B5故障、并发、恢复及namespace/membership矩阵。


### Round148-TAI-43 Phase D3D-B3 — Archive External Floor typed Authority（设计门禁）

- 新增StatusProofArchiveExternalFloor六字段：external_sequence、archive_generation、manifest_digest、object_sha256、archive_checkpoint_digest、root_record_digest；明确与旧RootOfRootsExternalFloor四字段完全隔离。
- Authority trust pin固定Root-of-Roots typed service pin、archive quorum membership ID/epoch/digest、Provider/account/authority/lookup contract/archive scope及namespace。
- 仅接受D3D-B2 STATUS_PROOF_ARCHIVE_HEAD typed v2 COMMITTED receipt；校验manifest/object/Archive checkpoint/Root record四类前驱，signed receipt绑定source receipt/record digest、request ID/digest和nonce。
- 实施切片B3-A schema/receipt verifier；B3-B SQLite本地reference与CAS/journal；B3-C GetFloor/GetRequest/GetRecord及逐代catch-up；B3-D故障/并发/回滚测试；B3-E矩阵登记与CI。
- **状态：** DESIGN / NOT_IMPLEMENTED。生产远端线性一致服务、独立故障域、HSM/KMS和WORM不在本地reference承诺范围。


## Round148-TAI-43 Phase D3D-B3-A — Archive External Floor typed schema与receipt verifier

- 新增 scripts/spare_parts_provider_status_proof_archive_external_floor.py：六字段StatusProofArchiveExternalFloor、独立Authority trust pin、archive membership digest、JCS request/receipt、独立Ed25519 receipt domain。
- 新增Root-of-Roots typed receipt adapter：只接受STATUS_PROOF_ARCHIVE_HEAD + COMMITTED，验证Root service trust pin、witness/namespace/archive scope、archive quorum membership pin、Provider/account/authority/lookup contract、manifest/object/Archive checkpoint/Root record前驱。
- request固定operation、authority/archive/provider scope、namespace、request ID、nonce、完整expected floor及Root typed receipt；拒绝旧RootOfRootsExternalFloor四字段映射。
- receipt绑定Authority trust revision、request digest/nonce、完整current/previous floor、source Root receipt digest与source record digest。
- 测试：tests/test_spare_parts_provider_status_proof_archive_external_floor.py，9项schema、scope pin、JCS digest、nonce replay及signature tamper场景；矩阵ASSET-000158 / BFA-001～BFA-009。
- **边界：** 本切片不含SQLite持久化/CAS/read API/catch-up；尚待CI验证。不是生产远端floor服务或anti-rollback部署。

## Round148-TAI-43 Phase D3D-B3-B — Archive External Floor SQLite持久化参考服务

- 新增 scripts/spare_parts_provider_status_proof_archive_external_floor_sqlite.py：SQLite单Authority持久化适配器；文件型数据库、WAL、synchronous=FULL、busy_timeout、BEGIN IMMEDIATE。
- 初始化：仅接受expected genesis floor；同一事务内校验配置pin、读取并验证现有记录链、执行Root typed receipt验证、签发Floor Authority Ed25519 receipt、写入floor record/request/journal/head。
- CAS：expected_floor六字段必须与当前floor完全一致；external_sequence/archive_generation逐代+1；stale expected floor拒绝。
- 持久化：append-only floor record、request idempotency table、hash-linked journal；exact request replay返回原receipt；同request_id不同canonical request拒绝。
- 重启：重新验证Authority/Root/membership配置pin、每条request canonical bytes及digest、Root typed source receipt、Floor receipt签名与source digest、record digest chain、journal hash chain及head projection。
- 测试：tests/test_spare_parts_provider_status_proof_archive_external_floor_sqlite.py，14项专项测试；矩阵ASSET-000159 / BFB-001～BFB-014。
- 边界：仅单机SQLite reference；rollback_resistant=false、cross_node_supported=false。GetFloor/GetRequest/GetRecord、unknown-outcome recovery、逐代catch-up和minimum floor比较留给B3-C；本轮CI待验收。


### Round148-TAI-43 Phase D3D-B3-C — Archive External Floor recovery/read API/catch-up（设计门禁）

- **前置完成：** B3-A/B在Run 47141363819通过Knowledge Quality CI；全仓2028 tests passed / 41 skipped，CH12 143 tests success。标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。
- **设计：** 独立read-receipt v1签名域，不改变B3-A mutation receipt v1；GetFloor/GetRequest/GetRecord；unknown-outcome使用原request_id+原request_digest+新nonce查询，只有NOT_FOUND才重放完全相同request。
- **追赶：** Root typed GET_HEAD后按external_sequence+1逐条GET_RECORD验签，逐条检查Archive manifest/object/checkpoint/Root record双链并执行单步Floor CAS；禁止直接复制head、跳代或越过缺失记录。
- **minimum floor：** 仅接受调用方提供的域外独立minimum；本地低于minimum报ROLLBACK，同序号不同digest报FORK_OR_ROLLBACK；本地领先时读取历史对应record比较；未提供则显式minimum_floor_checked=false。
- **矩阵：** BFC-001～BFC-018；DESIGN GATE / IMPLEMENTATION NOT STARTED。生产rollback resistance与cross-node支持仍false。
