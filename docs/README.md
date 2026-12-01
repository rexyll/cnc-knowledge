# 知识正文目录

本目录存放数控机床各知识板块的正文、技术专题和结构化数据说明。当前初始化提交只建立章节入口；技术内容必须按根目录 `TaskPlan.md` 和对应章节任务计划逐项研究后补充。

## 章节导航

- [01. 行业概况与基础知识](./01-industry-and-fundamentals/README.md) — 数控机床行业边界、产业链、发展历程、基本原理、术语和知识分类。
- [02. 数控机床分类与产品](./02-machine-types-and-products/README.md) — 数控车床、铣床、加工中心、磨床、齿轮加工、特种加工、复合加工及专用机床的分类、结构和产品特征。
- [03. 整机架构与机械结构](./03-system-architecture-and-mechanics/README.md) — 整机功能架构、床身与基础件、运动部件、导轨丝杠、主轴、传动、润滑、冷却、防护和排屑等机械系统。
- [整机功能架构与子系统接口](03-system-architecture-and-mechanics/architecture.md)
- [数控机床主要机械结构、导向与进给传动](03-system-architecture-and-mechanics/major-mechanical-structures.md)
- [数控机床关键机械单元：主轴、换刀、转台与辅助系统](03-system-architecture-and-mechanics/key-mechanical-units.md)
- [数控机床机械接口、精度链与故障关联](03-system-architecture-and-mechanics/mechanical-interfaces-accuracy-and-faults.md)
- [04. 零部件、材料与制造工艺](./04-components-materials-and-manufacturing/README.md) — 机床零部件分类、PART主数据、材料牌号与性能、制造工艺及部件规格/替代关系。\n- [数控机床零部件分类与主数据规范](04-components-materials-and-manufacturing/part-classification-and-master-data.md)\n- [数控机床材料数据库：标准体系、牌号与性能数据规则](04-components-materials-and-manufacturing/materials-database.md)
- [05. 刀具、工装与工件装夹系统](./05-tooling-fixtures-and-workholding/README.md) — 刀具、刀柄、接口、刀库、自动换刀、夹具、卡盘、工作台、工件定位夹紧、测头和刀具/工件测量。
- [06. 电气与电子系统](./06-electrical-electronic-systems/README.md) — 电气柜、供配电、保护、电机与执行器接线、传感器、继电器、接触器、I/O、电路板、电气原理图和电气安全接口。
- [07. 数控系统、控制器与 PLC](./07-cnc-controller-and-plc/README.md) — CNC数控装置、插补控制、PLC逻辑、HMI控制接口、I/O、机床参数、宏程序、通道和数控系统配置。
- [08. 伺服、主轴与运动控制](./08-servo-spindle-and-motion-control/README.md) — 伺服驱动器、电机、主轴电机/驱动、编码器、反馈链、轴控制、同步控制和运动性能。
- [09. 操作系统与嵌入式平台](./09-os-embedded-platforms/README.md) — 数控系统所使用的实时/通用操作系统、嵌入式硬件平台、启动链、实时调度、驱动框架和系统维护。
- [10. 驱动、现场总线与工业通信](./10-drives-fieldbus-and-communications/README.md) — 驱动接口、工业以太网、现场总线、实时通信、设备配置、网络拓扑、诊断和互操作。
- [11. 软件架构与接口设计](./11-software-architecture-and-interfaces/README.md) — 数控软件总体架构、模块边界、进程/线程、API、数据模型、配置、日志、诊断、升级和软件工程实践。
- [12. 控制与加工算法](./12-control-and-machining-algorithms/README.md) — 插补、轨迹规划、加减速、前瞻、坐标变换、误差补偿、主轴/进给控制、加工优化和算法验证。
- [13. CAD/CAM、数控编程与加工工艺](./13-cad-cam-programming-and-process/README.md) — CAD/CAM/CAPP、NC程序、G/M代码、工艺规划、切削参数、后处理、仿真和加工应用。
- [14. 性能指标、计量检测与验收](./14-performance-metrology-and-acceptance/README.md) — 几何精度、定位精度、重复定位、动态特性、主轴性能、热特性、加工精度、可靠性及测试验收方法。
- [15. 行业标准、安全与合规](./15-standards-safety-and-compliance/README.md) — 数控机床相关国家/行业/国际标准、机械安全、电气安全、功能安全、EMC、环境要求和合规管理。
- [16. 制造、装配、安装与调试](./16-manufacturing-assembly-installation/README.md) — 机床制造流程、精密装配、安装基础、运输就位、精度恢复、电气接线、上电、调试和交付。
- [17. 操作、维护与维修](./17-operation-maintenance-and-repair/README.md) — 机床操作规范、开停机、加工准备、日常保养、计划维护、零部件拆装更换、备件策略和维修记录。
  - [维修工作流、工单与维修后复验](17-operation-maintenance-and-repair/repair-workflow-and-records.md)
  - [计划维护体系与维护任务管理](17-operation-maintenance-and-repair/maintenance-management-system.md)
  - [零部件更换工作包与复验框架](17-operation-maintenance-and-repair/component-replacement-work-package.md)
  - [关键部件更换影响分析与复验矩阵](17-operation-maintenance-and-repair/component-family-impact-assessment-and-verification.md)
  - [主轴、伺服与滚珠丝杠专项更换工作包](17-operation-maintenance-and-repair/spindle-servo-ballscrew-specialized-replacement-work-packages.md)
  - [刀库/换刀、卡盘夹持与液压气动专项更换工作包](17-operation-maintenance-and-repair/atc-chuck-hydraulic-specialized-replacement-work-packages.md)
  - [备件管理、替代审批与生命周期闭环](17-operation-maintenance-and-repair/spare-parts-management-and-lifecycle.md)
  - [备件系统集成、字段映射与数据治理](17-operation-maintenance-and-repair/spare-parts-system-integration-and-data-governance.md)
  - [备件实物流转、事务控制与责任矩阵](17-operation-maintenance-and-repair/spare-parts-physical-flow-and-transaction-controls.md)
  - [备件端到端验收场景与测试证据](17-operation-maintenance-and-repair/spare-parts-end-to-end-acceptance-testing.md)
  - [备件合成测试数据集与环境就绪规范](17-operation-maintenance-and-repair/spare-parts-synthetic-test-data-and-environment-readiness.md)
  - [备件合成测试夹具基线与30项用例映射](17-operation-maintenance-and-repair/spare-parts-synthetic-fixture-baseline-v1.md)
  - [备件合成夹具本地静态校验工具](../scripts/spare_parts_fixture_validator.py)
  - [备件合成场景本地包生成器](../scripts/spare_parts_fixture_loader.py)
  - [备件合成场景包离线校验与事件投影工具](../scripts/spare_parts_scenario_runner.py)
  - [备件系统 Unified Coordinator Aggregate 容量模型与观测边界](17-operation-maintenance-and-repair/spare-parts-inventory-backup-provider-coordinator-capacity-model.md)
-   - [备件库存备份 Coordinator Operation Ledger 生命周期与安全归档](17-operation-maintenance-and-repair/spare-parts-inventory-backup-provider-operation-ledger-archival.md)
  - [备件库存备份 Coordinator Operation Ledger 生命周期与安全归档](17-operation-maintenance-and-repair/spare-parts-inventory-backup-provider-operation-ledger-archival.md)
  - [备件库存备份 Coordinator etcd v3 Watch、Range恢复与多实例故障注入契约](17-operation-maintenance-and-repair/spare-parts-inventory-backup-provider-coordinator-etcd-watch-range-recovery-and-multi-client-fault-injection.md)
  - [备件库存备份 Coordinator Schema v3：分片准入、配额槽位与etcd分布式事务预算](17-operation-maintenance-and-repair/spare-parts-inventory-backup-provider-coordinator-v3-sharded-admission-and-transaction-budget.md)
  - [备件库存备份 Archive Index与Coordinator Schema v3迁移/回滚设计](17-operation-maintenance-and-repair/spare-parts-inventory-backup-provider-archive-index-and-schema-v3-migration.md)
[18. 故障诊断与可靠性](./18-fault-diagnosis-and-reliability/README.md) — 机械、电气、数控、伺服、通信、软件和加工质量故障，以及根因分析、可靠性、可维护性和故障统计。
- [19. 厂商、产品与供应链](./19-manufacturers-products-and-supply-chain/README.md) — 数控机床整机厂、数控系统、伺服驱动、主轴、导轨丝杠、轴承、刀具、传感器及备件供应商和产品目录。
- [20. BOM、图纸与工程技术文档](./20-bom-drawings-and-technical-documents/README.md) — 整机/子系统BOM、零件清单、电气BOM、图纸、规格书、手册、技术变更、文档版本和数据关联。
- [21. 数字化、联网与智能制造](./21-digitalization-and-smart-manufacturing/README.md) — 数控机床联网、数据采集、状态监测、工业信息模型、MES/ERP集成、能耗、预测性维护、数字孪生和网络安全。
- [22. 典型机床、工程案例与系统拆解](./22-case-studies-and-reference-machines/README.md) — 典型机床整机档案、系统拆解、配置分析、方案对比、制造/使用案例和经验证的工程实践。

## 零部件、材料与制造工艺

- [数控机床零部件分类与主数据规范](04-components-materials-and-manufacturing/part-classification-and-master-data.md)

## 全库知识模型与公共资料

- [统一知识实体模型](KNOWLEDGE-MODEL.md)
- [跨章节实体关系模型](RELATIONSHIP-MODEL.md)
- [数据模型与JSON Schema目录](data-model/README.md)

## 行业地图与代表性厂商

- [数控机床行业全景图](01-industry-and-fundamentals/industry-map.md)
- [数控机床基本原理、坐标系与运动链](01-industry-and-fundamentals/cnc-machine-fundamentals.md)
- [行业实体与关系索引](01-industry-and-fundamentals/entity-relationship-index.md)
- [数控机床分类体系](02-machine-types-and-products/machine-tool-classification.md)
- [主要数控机床类型技术档案](02-machine-types-and-products/machine-type-technical-archives.md)
- [典型数控机床产品与型号规格目录](02-machine-types-and-products/representative-model-catalog.md)
- [数控机床选型方法与工程比较矩阵](02-machine-types-and-products/machine-tool-selection-methodology.md)
- [代表性厂商与系统生态图](19-manufacturers-products-and-supply-chain/representative-ecosystem.md)
- [整机与数控系统厂商档案](19-manufacturers-products-and-supply-chain/machine-tool-oem-and-system-vendor-profiles.md)
- [关键部件供应商与产品目录](19-manufacturers-products-and-supply-chain/key-component-suppliers-and-products.md)
- [供应链比较、替代验证与风险管理](19-manufacturers-products-and-supply-chain/supply-chain-comparison-and-risk-management.md)

## 质量门禁与覆盖度

- [质量门禁与章节覆盖度规范](QUALITY-GATES.md)
- [22章覆盖度矩阵](coverage/CHAPTER-COVERAGE.csv)

## 写作、引用与资源模板

- [统一知识文章模板](templates/KNOWLEDGE-ARTICLE-TEMPLATE.md)
- [资源索引模板](templates/ASSET-INDEX-TEMPLATE.md)
- [章节数据字段字典模板](templates/CHAPTER-DATA-DICTIONARY-TEMPLATE.csv)
- [来源与引用规范](REFERENCE-GUIDE.md)
- [结构化数据记录路径](data/README.md)

## 全库公共资料

- [术语表](./GLOSSARY.md)
- [核心实体登记表](./ENTITY-REGISTRY.md)
- [章节任务计划索引](./TaskPlan/README.md)

## 正文组织约定

章节内容尽量按“基础概念 / 结构与原理 / 参数与规格 / 设计与选型 / 操作与维护 / 故障与案例 / 来源与参考”组织。大篇幅资料拆分为主题文档；结构化数据使用可审查的CSV/JSON/表格格式，并记录字段含义和数据来源。任何图片、动图或完整资料文件均存放在对应的 `resouces/<章节目录>/`，正文通过相对路径引用。
  - [库存备份治理、RPO/RTO与灾备验收](17-operation-maintenance-and-repair/spare-parts-inventory-backup-governance.md)
  - [库存账本备份存储适配器契约与Mock验证](17-operation-maintenance-and-repair/spare-parts-inventory-backup-storage-adapter.md)
  - [备份 Provider 身份权限、分块续传与孤儿回收治理](17-operation-maintenance-and-repair/spare-parts-inventory-backup-provider-security-and-resilience.md)
  - [备份 Provider 重试、一致性与模糊提交恢复](17-operation-maintenance-and-repair/spare-parts-inventory-backup-provider-retry-consistency-and-recovery.md)
  - [备份 Provider 熔断、半开探测、舱壁与总重试预算](17-operation-maintenance-and-repair/spare-parts-inventory-backup-provider-circuit-breaker-bulkhead-and-budget.md)
  - [备件库存备份 Coordinator 真实 etcd v3 Gateway 驱动与三节点集成环境](17-operation-maintenance-and-repair/spare-parts-inventory-backup-provider-coordinator-etcd3gw-driver-and-three-node-integration.md)
- [Time Authority证据Bundle：原始DER绑定与读回完整性](17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-evidence-bundle.md)

- [CRL/OCSP冲突裁决与隔离规则](17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-crl-ocsp-conflict-adjudication.md)
- [Root CA密钥失陷事件与历史Token追溯重评](17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-root-compromise-historical-replay.md)
- [Time Authority历史TrustPolicySnapshot防篡改与防回滚](17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-snapshot-history-and-anti-rollback.md)
- [Root-of-Roots SQLite持久化服务参考适配器](17-operation-maintenance-and-repair/provider-grant-floor-witness-root-of-roots-sqlite.md)
