# CH17 资源索引 — 操作、维护与维修

| 文件 | 类型 | 来源/作者 | 日期 | 权利状态 | 关联内容 | 说明 |
|---|---|---|---|---|---|---|
| operation-readiness-checklist.csv | CSV模板 / ASSET-000008 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T001 / overview.md / KNOW-000021 | 25项设备识别、开机准备、运行监视和维护维修边界检查项；结果初始为NOT_ASSESSED，不含型号级阈值或周期 |
| repair-work-order-template.csv | CSV模板 / ASSET-000009 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T001 / repair-workflow-and-records.md / KNOW-000021 | 维修工单身份、风险、授权、诊断、维修、备件、参数变更、复验和放行记录字段 |
| post-repair-verification-matrix.csv | CSV模板 / ASSET-000010 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T001 / repair-workflow-and-records.md / KNOW-000021 | 维修影响驱动的系统复验覆盖矩阵；无通用阈值，判据必须绑定OEM/合同/标准 |
| maintenance-task-matrix-template.csv | CSV模板 / ASSET-000011 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T002 / maintenance-management-system.md / KNOW-000022 | 维护任务、触发机制、OEM条款、责任角色和结果字段；周期及阈值留空 |
| maintenance-card-template.csv | CSV模板 / ASSET-000012 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T002 / maintenance-management-system.md / KNOW-000022 | 单项维护执行、测量、耗材和复核记录 |
| maintenance-consumables-register-template.csv | CSV模板 / ASSET-000013 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T002 / maintenance-management-system.md / KNOW-000022 | 润滑剂、冷却液、滤芯等规格、批次、有效期、库存和替代审批追溯 |
| haas-lathe-rd0035-selected-maintenance-examples.csv | 维护计划示例CSV / ASSET-000014 | Haas Automation官方手册摘要 | 2026-11-25 | 事实性有限摘要+官方链接；非手册副本 | CH17-T002 / maintenance-management-system.md / KNOW-000022 | RD0035 Revision A-04/2026精选任务/周期，仅限匹配的Haas车床配置，不得泛化 |
| component-replacement-work-package-template.csv | CSV模板 / ASSET-000015 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T003 / component-replacement-work-package.md / KNOW-000023 | 单次零部件更换的设备身份、OEM依据、作业授权、前置停工点、拆前基线、复装与放行字段 |
| component-tool-and-measurement-register-template.csv | CSV模板 / ASSET-000016 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T003 / component-replacement-work-package.md / KNOW-000023 | 工具、吊装器具、测量和诊断设备身份、能力、检验/校准状态追溯 |
| component-interface-and-replacement-compatibility-template.csv | CSV模板 / ASSET-000017 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T003 / component-replacement-work-package.md / KNOW-000023 | 机械、电气、流体、控制、软件、热/润滑和安全接口的替代兼容性审查 |
| component-family-impact-verification-matrix-template.csv | CSV矩阵模板 / ASSET-000018 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T003 / component-family-impact-assessment-and-verification.md / KNOW-000024 | 九类关键部件共57条影响审查与复验项目；初始待评估/未测试，不是型号级执行SOP |
| spindle-replacement-work-package-template.csv | CSV模板 / ASSET-000019 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T003 / spindle-servo-ballscrew-specialized-replacement-work-packages.md / KNOW-000025 | 主轴单元专项更换工作包，18项检查/35列；OEM值与步骤待机型映射 |
| servo-motor-encoder-replacement-work-package-template.csv | CSV模板 / ASSET-000020 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T003 / spindle-servo-ballscrew-specialized-replacement-work-packages.md / KNOW-000025 | 伺服电机/编码器专项更换工作包，17项检查/35列；无通用换相或参数值 |
| ballscrew-support-bearing-replacement-work-package-template.csv | CSV模板 / ASSET-000021 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T003 / spindle-servo-ballscrew-specialized-replacement-work-packages.md / KNOW-000025 | 滚珠丝杠/支撑轴承专项更换工作包，17项检查/35列；无通用预紧/扭矩值 |
| atc-tool-magazine-turret-replacement-work-package-template.csv | CSV模板 / ASSET-000022 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T003 / atc-chuck-hydraulic-specialized-replacement-work-packages.md / KNOW-000026 | ATC刀库/换刀机械手/刀塔专项工作包，20项检查/35列；OEM步骤与关键值待机型映射 |
| chuck-workholding-replacement-work-package-template.csv | CSV模板 / ASSET-000023 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T003 / atc-chuck-hydraulic-specialized-replacement-work-packages.md / KNOW-000026 | 卡盘/夹持专项工作包，18项检查/35列；夹持力、压力、转速及工件边界无通用值 |
| hydraulic-pneumatic-unit-replacement-work-package-template.csv | CSV模板 / ASSET-000024 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T003 / atc-chuck-hydraulic-specialized-replacement-work-packages.md / KNOW-000026 | 液压/气动动力单元专项工作包，20项检查/35列；介质、压力、蓄能器和设定值待OEM映射 |
| spare-part-master-data-template.csv | CSV模板 / ASSET-000025 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-management-and-lifecycle.md / KNOW-000027 | 备件身份、OEM料号/修订、BOM位号、机型/序列适用性、供应与储存来源字段 |
| spare-part-criticality-assessment-template.csv | CSV模板 / ASSET-000026 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-management-and-lifecycle.md / KNOW-000027 | 安全、生产、质量、冗余、可检测性、修复能力及供应风险评估字段；评分方法由企业批准 |
| spare-part-inventory-and-replenishment-template.csv | CSV模板 / ASSET-000027 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-management-and-lifecycle.md / KNOW-000027 | 库存分桶、需求窗口、交期证据、补货点/安全库存/最小最大量及盘点字段；不预填数值 |
| spare-part-substitution-approval-template.csv | CSV模板 / ASSET-000028 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-management-and-lifecycle.md / KNOW-000027 | 原件/候选件适用范围、机械电气流体软件安全兼容、工程批准和验证记录 |
| spare-part-lifecycle-and-obsolescence-template.csv | CSV模板 / ASSET-000029 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-management-and-lifecycle.md / KNOW-000027 | PCN/EOL、last-time-buy、服务支持、安装基数、替代迁移和缓解计划追踪 |
| repair-spare-consumption-feedback-template.csv | CSV模板 / ASSET-000030 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-management-and-lifecycle.md / KNOW-000027 | 工单、设备实例、拆下/安装件批次、领用/返修、补货和故障反馈关联 |
| spare-parts-enterprise-system-field-mapping-template.csv | CSV模板 / ASSET-000031 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-system-integration-and-data-governance.md / KNOW-000028 | ERP/CMMS/EAM/PLM字段映射、SoR、外部键、单位/代码集、同步、有效期、数据责任和审批字段 |
| spare-parts-data-quality-and-reconciliation-rules.csv | CSV规则目录 / ASSET-000032 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-system-integration-and-data-governance.md / KNOW-000028 | 16条建议数据质量与对账规则；初始PROPOSED，阈值、阻断方式、频率和责任人待企业批准 |
| spare-parts-stock-policy-decision-template.csv | CSV模板 / ASSET-000033 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-system-integration-and-data-governance.md / KNOW-000028 | 按备件/地点/机型配置记录需求、交期、供应风险、策略版本、库存参数审批及复核依据；数值留空 |
| spare-parts-transaction-lifecycle-control-matrix.csv | CSV控制矩阵 / ASSET-000034 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-physical-flow-and-transaction-controls.md / KNOW-000029 | 16个备件生命周期事务控制节点，覆盖触发、前置、证据、审批、状态、库存桶、异常、幂等与冲销字段 |
| spare-parts-raci-approval-matrix-template.csv | CSV矩阵模板 / ASSET-000035 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-physical-flow-and-transaction-controls.md / KNOW-000029 | 16项备件业务活动的建议RACI；角色分配初始PROPOSED，须企业授权制度批准 |
| spare-parts-end-to-end-acceptance-test-matrix.csv | CSV测试场景矩阵 / ASSET-000036 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-end-to-end-acceptance-testing.md / KNOW-000030 | 30个端到端测试用例/24列，覆盖主数据、BOM、采购收货、库存事务、替代、维修消耗、对账、生命周期与数据权限；初始NOT_RUN |
| spare-parts-acceptance-test-execution-record-template.csv | CSV测试执行模板 / ASSET-000037 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-end-to-end-acceptance-testing.md / KNOW-000030 | 30列表头空模板，记录环境/数据版本、预期与实际结果、数量影响、追溯/审计证据、缺陷和复测关联 |
| spare-parts-synthetic-test-dataset-manifest-template.csv | CSV模板 / ASSET-000038 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-synthetic-test-data-and-environment-readiness.md / KNOW-000031 | 29列表头空模板，登记数据集身份/版本、生成器、种子引用、对象域、覆盖用例、冻结、批准、敏感数据扫描与校验值 |
| spare-parts-test-environment-readiness-checklist.csv | CSV检查表 / ASSET-000039 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-synthetic-test-data-and-environment-readiness.md / KNOW-000031 | 22项/11列非生产环境就绪检查，覆盖隔离、权限、秘密管理、备份恢复、mock、事件、日志、安全和清理；全部NOT_ASSESSED |
| spare-parts-test-fixture-cross-reference-template.csv | CSV模板 / ASSET-000040 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-synthetic-test-data-and-environment-readiness.md / KNOW-000031 | 27列表头空模板，以合成ID关联主数据、BOM、采购收货、质量、库存、维修、审批和生命周期事件及其时序 |
| spare-parts-synthetic-fixture-baseline-v1-manifest.csv | CSV数据集清单 / ASSET-000041 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-synthetic-fixture-baseline-v1.md / KNOW-000032 | SPAREPARTS-SYN-BASE-001 v1.0.0元数据；单行清单，当前DRAFT，环境/测试层级未获批准 |
| spare-parts-synthetic-fixture-baseline-v1.csv | CSV合成夹具 / ASSET-000042 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-synthetic-fixture-baseline-v1.md / KNOW-000032 | 89条固定合成记录（67对象+22事件），27列；SYN-/FX-/EVT-虚构标识，测试重置组隔离 |
| spare-parts-synthetic-fixture-test-case-coverage-v1.csv | CSV用例映射 / ASSET-000043 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-synthetic-fixture-baseline-v1.md / KNOW-000032 | SPAT-001～SPAT-030共30行/11列，逐项关联正负夹具和事件；执行状态均NOT_RUN |
| spare-parts-inventory-state-transition-contract-v1.csv | CSV状态转移契约 / ASSET-000045 | 项目原创 | 2026-11-25 | 原创，待企业库存数据所有者批准映射 | CH17-T004 / spare-parts-synthetic-fixture-baseline-v1.md / KNOW-000032 | 22类事件的双边账户转移契约；来源/目标账户和审批证据均留空，状态NOT_APPROVED，不可用于业务过账 |
| spare-parts-synthetic-fixture-reset-profiles-v1.csv | CSV场景重置配置 / ASSET-000044 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-synthetic-fixture-baseline-v1.md / KNOW-000032 | 30行/15列，逐用例登记直接夹具、依赖闭包、reset group、父先子后装载、反向本地包清理、幂等键和NOT_RUN状态；FILESYSTEM_STAGING_ONLY |
| README.md | 资源目录说明 | 项目原创 | 2026-11-25 | 原创 | CH17资源归档规则 | 目录用途、归档和来源登记要求 |

| provider-grant-floor-witness-time-authority-policy-history-witness-sqlite-v1.csv | Time Authority策略历史Witness SQLite持久化测试矩阵 / ASSET-000116 | 项目原创本地合成测试场景 | 2026-11-30 | 本地SQLite参考实现，非生产Witness证明 | CH17 / Round115-TAI-09 / KNOW-000063 | TAIWSQL-001～TAIWSQL-018共18/18由Knowledge Quality Run 46414720041验收，标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；head 5ecafbc416772ce753c5a10647c203e0da85ba97。SQLite触发器不是WORM，不提供独立防回滚。 |

## 外部来源（只登记元数据与官方链接）

| 来源ID | 发布机构 | 文件/页面 | 本章用途 | 使用边界 |
|---|---|---|---|---|
| SRC-000382 | OSHA / U.S. Department of Labor | 29 CFR 1910.147 | 适用场景下危险能量控制/LOTO法规框架 | 美国法规；仅在法定范围内使用 |
| SRC-000383 | ISO | ISO 16090-1:2022 | 铣床/加工中心安全标准范围与版本 | 不复制标准全文；目录显示正在修订 |
| SRC-000384 | ISO | ISO/WD 16090-1 | 第三版工作草案状态 | 工作草案不是已发布标准 |
| SRC-000385 | ISO | ISO 23125:2015 | 车床/车削中心安全标准范围与版本 | 不复制标准全文；目录显示正在修订 |
| SRC-000386 | Haas Automation | Operators Manuals官方索引 | 按产品族检索操作和服务手册 | Haas资料示例，不泛化 |
| SRC-000387 | Haas Automation | Mill Operators Manual — Safety | 操作者维护与专业服务边界示例 | 仅适用对应Haas铣床资料 |
| SRC-000388 | Haas Automation | Lathe Maintenance | 型号/产品族专属维护计划示例 | 仅适用对应Haas车床配置 |

所有外部来源于2026-11-25核验。原始法规、标准和制造商手册未复制到本目录；保存全文需另行核验授权及再分发许可。
| spare-parts-inventory-account-catalog-candidates-v1.csv | CSV候选账户字典 / ASSET-000046 | 项目原创 | 2026-11-25 | 原创，候选分类待企业批准 | CH17-T004 / KNOW-000032 | 13类实物、外部对方、备忘承诺及观察账户候选；全部PROPOSED_NOT_APPROVED，不构成生产账户定义 |
| spare-parts-inventory-dimension-dictionary-candidates-v1.csv | CSV候选维度字典 / ASSET-000047 | 项目原创 | 2026-11-25 | 原创，候选维度待企业批准 | CH17-T004 / KNOW-000032 | 物料、批次、库位、所有权、状态、单位、工单、采购行维度候选；全部PROPOSED_NOT_APPROVED |
| spare-parts-inventory-opening-balance-template-v1.csv | CSV空白模板 / ASSET-000048 | 项目原创 | 2026-11-25 | 原创空白模板 | CH17-T004 / KNOW-000032 | 期初余额模板仅含表头，不含任何预填数量或库存快照 |
| spare-parts-inventory-opening-state-scenario-matrix-v1.csv | CSV场景矩阵 / ASSET-000049 | 项目原创 | 2026-11-25 | 原创，场景预期待批准 | CH17-T004 / KNOW-000032 | 9个场景的期初输入需求、账户候选和守恒断言；全部PROPOSED_NOT_APPROVED/NOT_RUN |
| spare-parts-multidimensional-inventory-model-test-cases-v1.csv | CSV模型测试矩阵 / ASSET-000050 | 项目原创 | 2026-11-25 | 原创纯合成测试定义 | CH17-T004 / KNOW-000032 | 17项多维库存余额模型数学性质测试；不构成企业业务验收证据 |
| spare-parts-inventory-event-ledger-test-cases-v1.csv | CSV事件账本测试矩阵 / ASSET-000051 | 项目原创 | 2026-11-25 | 原创纯合成测试定义 | CH17-T004 / KNOW-000032 | 17个事件账本断言场景；不构成企业业务验收证据 |
| spare-parts-inventory-ledger-integrity-test-cases-v1.csv | CSV完整性/快照测试矩阵 / ASSET-000052 | 项目原创 | 2026-11-25 | 原创纯合成测试定义 | CH17-T004 / KNOW-000032 | 15个断言场景，覆盖规范化序列化、事件SHA-256链、篡改/缺失/乱序检测、版本化快照、前缀校验、增量恢复与全量重放对比；不构成生产审计证据 |
| spare-parts-inventory-ledger-persistence-test-cases-v1.csv | CSV本地持久化/故障恢复测试矩阵 / ASSET-000053 | 项目原创 | 2026-11-25 | 原创纯合成测试定义 | CH17-T004 / KNOW-000032 | 11个故障场景，覆盖代际目录、原子CURRENT发布、崩溃中断、旧代际恢复、文件损坏、COMMIT缺失、版本与路径安全；不构成生产持久化验收证据 |
| spare-parts-inventory-ledger-concurrency-test-cases-v1.csv | CSV并发写入/多进程恢复测试矩阵 / ASSET-000054 | 项目原创 | 2026-11-25 | 原创纯合成测试定义 | CH17-T004 / KNOW-000032 | 10个场景，覆盖POSIX跨进程锁、锁超时、CAS冲突、并发唯一胜者、进程崩溃释放锁和恢复；不构成跨主机/生产并发验收证据 |

| spare-parts-inventory-ledger-read-gc-test-cases-v1.csv | CSV读取一致性与代际回收测试矩阵 / ASSET-000055 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-synthetic-fixture-baseline-v1.md / KNOW-000032 | 10个纯合成场景，覆盖共享读锁、writer/GC协调、CURRENT保护、dry-run、最近N代与最短年龄保留、异常清理恢复和读写回收压力；不构成跨平台/生产删除验收证据 |

| spare-parts-inventory-ledger-backup-restore-test-cases-v1.csv | CSV备份完整性与隔离恢复测试矩阵 / ASSET-000056 | 项目原创 | 2026-11-25 | 原创，可在项目内使用 | CH17-T004 / spare-parts-synthetic-fixture-baseline-v1.md / KNOW-000032 | 10个纯合成场景，覆盖版本化备份清单、负载SHA-256/长度校验、账本链与快照验证、篡改拒绝、源代际回收后的独立恢复及中断恢复；不构成异地/生产灾备验收 |

| spare-parts-inventory-backup-retention-policy-template.csv | CSV空白模板 / ASSET-000057 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-governance.md / KNOW-000033 | 备份保留策略空白模板；所有期限、法律/合同依据及审批字段留空。 |
| spare-parts-inventory-backup-rpo-rto-requirements-template.csv | CSV空白模板 / ASSET-000058 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-governance.md / KNOW-000033 | RPO/RTO目标空白模板；数值、时钟边界、测量方法和审批待企业BIA与责任人确定。 |
| spare-parts-inventory-backup-security-key-management-template.csv | CSV空白模板 / ASSET-000059 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-governance.md / KNOW-000033 | 安全/密钥管理空白评估模板；禁止录入任何密钥或秘密，控制值及审批待安全责任方确认。 |
| spare-parts-inventory-backup-offsite-storage-assessment-template.csv | CSV空白模板 / ASSET-000060 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-governance.md / KNOW-000033 | 异地存储供应商评估空白模板；不指定厂商、区域、合同条款或服务等级。 |
| spare-parts-inventory-backup-restore-drill-acceptance-matrix-v1.csv | CSV测试矩阵 / ASSET-000061 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-governance.md / KNOW-000033 | 10个恢复演练场景；全部PROPOSED_NOT_APPROVED / NOT_RUN，不构成真实灾备测试结果。 |

| spare-parts-inventory-backup-storage-provider-capability-matrix-template.csv | CSV能力评估模板 / ASSET-000062 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-storage-adapter.md / KNOW-000034 | 供应商中立的对象存储能力评估空白表；条件创建、版本控制、对象锁、加密、TLS、读后写一致性、区域、SLA和证据均待实测/批准。 |
| spare-parts-inventory-backup-storage-adapter-test-cases-v1.csv | CSV测试矩阵 / ASSET-000063 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-storage-adapter.md / KNOW-000034 | 12个纯合成场景覆盖Provider条件创建、回执最后提交、失败续传、内容篡改、版本固定、路径安全和隔离恢复；不代表真实云Provider验收。 |

| spare-parts-inventory-backup-provider-identity-access-review-template.csv | CSV空白模板 / ASSET-000064 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-security-and-resilience.md / KNOW-000035 | Provider主体身份、动作与前缀授权、租户隔离、凭据托管、审计和审批评估模板；无默认权限方案。 |
| spare-parts-inventory-backup-orphan-inventory-reclamation-review-template.csv | CSV空白模板 / ASSET-000065 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-security-and-resilience.md / KNOW-000035 | 未提交对象/分块会话只读盘点和回收审批记录模板；不执行删除，不预设保留期。 |
| spare-parts-inventory-backup-provider-resilience-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000066 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-security-and-resilience.md / KNOW-000035 | 14项Mock合成测试场景，覆盖最小权限、租户隔离、分块续传、故障恢复和孤儿对象审查；不代表真实云验收。 |

| spare-parts-inventory-backup-provider-retry-consistency-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000067 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-retry-consistency-and-recovery.md / KNOW-000036 | 13条合成场景，覆盖限流退避、写成功响应丢失、延迟可见、重试耗尽、版本切换/缺失、分块响应丢失及永久错误不重试；不代表真实云Provider验收。 |

| spare-parts-inventory-backup-provider-circuit-breaker-bulkhead-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000068 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-circuit-breaker-bulkhead-and-budget.md / KNOW-000037 | 14条合成场景，覆盖熔断打开/半开/恢复、探测配额、读写域隔离、舱壁容量/释放、任务级总重试预算与并发任务隔离；不代表分布式/生产Provider验收。 |

| spare-parts-inventory-backup-provider-fair-scheduling-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000069 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-fair-scheduling-and-tenant-isolation.md / KNOW-000038 | 15项纯合成场景覆盖优先级、aging防饥饿、租户配额、排队取消、任务deadline和公平舱壁观测；不代表分布式/生产Provider验收。 |

| spare-parts-inventory-backup-provider-shared-coordination-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000070 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-shared-coordination-and-lease-recovery.md / KNOW-000039 | 24项同进程多Adapter共享并发、租户配额、令牌桶、租约过期/续期/fencing、异常路径outcome_unknown及协调服务故障注入模拟场景；不代表跨进程/生产协调验收。 |
| spare-parts-inventory-backup-provider-admission-queue-bound-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000071 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-admission-queue-bounds-and-recovery.md / KNOW-000041 | 7条合成场景覆盖本地/共享等待队列上限、超额拒绝、零等待配置、协调器等待中故障清理与恢复后重新准入；不代表跨进程/生产容量验收。 |
| spare-parts-inventory-backup-provider-sqlite-coordinator-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000072 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-sqlite-persistent-admission-coordinator.md / KNOW-000042 | 10条合成场景覆盖本地SQLite多进程原子准入、重启租约恢复、持久fencing、request_id幂等、响应丢失、续租、策略绑定和等待队列共享；不代表多主机/生产协调器验收。 |

| spare-parts-inventory-backup-provider-fencing-contract-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000073 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-fencing-and-sqlite-recovery.md / KNOW-000043 | 8条合成fencing场景，覆盖新token、陈旧写拒绝、同token幂等/冲突和能力缺失fail-closed；不代表真实Provider支持fencing。 |
| spare-parts-inventory-backup-provider-sqlite-backup-restore-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000074 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-fencing-and-sqlite-recovery.md / KNOW-000043 | 8条SQLite在线备份/恢复场景，覆盖一致性快照、损坏拒绝、fencing计数器回退、租约失效、等待者清理、外部高水位门禁和禁止覆盖；不构成灾备演练。 |

| spare-parts-inventory-backup-provider-adapter-fencing-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000075 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-adapter-fencing-integration.md / KNOW-000044 | 12条适配器严格fencing合成场景，覆盖coordinator/Provider能力门禁、payload、multipart、跨object key统一scope、receipt-last、模糊完成响应重放和旧token拒绝；不代表真实Provider验收。 |

| spare-parts-inventory-backup-provider-sqlite-fenced-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000076 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-sqlite-fenced-reference.md / KNOW-000045 | 22条SQLite fenced Provider参考实现验收场景，覆盖主体凭据、tenant/action/prefix ACL、包级原子高水位、幂等、rollback、multipart、多进程、online backup及external fencing floor新库恢复；形式化验收均未批准/未执行。 |

| spare-parts-inventory-backup-provider-fencing-attestation-rotation-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000077 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-fencing-attestation-and-key-rotation.md / KNOW-000046 | 20条Coordinator签名证明验收场景，覆盖活动lease签发、释放/过期、scope/resource/tenant/operation/idempotency绑定、proof篡改/重放、TTL边界、ACTIVE/RETIRING/REVOKED密钥轮换和Adapter端到端透传；形式化验收均未批准/未执行。 |

| spare-parts-inventory-backup-provider-ed25519-online-revocation-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000078 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-ed25519-and-online-revocation.md / KNOW-000047 | 22条Ed25519 v2和在线lease撤销验收场景，覆盖Coordinator回调签名、Provider公钥验签、公钥指纹登记、HMAC v1迁移兼容、lease ACTIVE/RELEASED状态检查、Coordinator不可用fail-closed、两库事务TOCTOU边界和多主机生产限制；形式化验收均未批准/未执行。 |
| spare-parts-inventory-backup-provider-atomic-lease-revocation-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000079 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-atomic-lease-revocation.md / KNOW-000048 | 12条同库原子lease撤销参考场景，覆盖配置门禁、Coordinator/Provider路径一致、事务内lease检查、release与Provider写入顺序、回滚和multipart；均PROPOSED_NOT_APPROVED / NOT_RUN。 |
| spare-parts-inventory-backup-provider-distributed-fencing-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000080 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-distributed-fencing.md / KNOW-000049 | 20条分布式fencing参考场景，覆盖单control object CAS、token单调激活、staging隔离、manifest发布、revoke竞争、operation sequence、幂等/超时恢复、receipt超窗、权限绕过和厂商条件写核验；均PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-inventory-backup-provider-coordinator-authority-test-matrix-v1.csv | CSV测试矩阵 / ASSET-000081 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-coordinator-durable-authority-and-recovery.md / KNOW-000050 | 16条Coordinator持久权威与故障恢复合成场景，覆盖tenant-qualified scope、单调token/sequence、幂等、两阶段Provider确认、完整receipt、Leader epoch接管、旧Leader proof签发拒绝与外部恢复高水位；TAIWIT-001～TAIWIT-017共17/17由Knowledge Quality Run 46407034744通过并标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；仅本地合成，不代表远端生产Witness或独立防回滚服务。 |

| spare-parts-inventory-backup-provider-coordinator-backend-conformance-matrix-v1.csv | CSV测试矩阵 / ASSET-000082 | 项目原创 | 2026-11-26 | 原创，可在项目内使用 | CH17-T004 / spare-parts-inventory-backup-provider-coordinator-backend-contract-and-etcd-v3.md / KNOW-000051 | 20条后端一致性参考场景，覆盖linearizable Range、Txn CAS与多键原子更新、Lease/LeaderKey revision fencing、quorum/Watch/响应丢失、RBAC及Provider CAS；全部PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-inventory-backup-provider-coordinator-transactional-read-matrix-v1.csv | CSV存储Txn有序读取场景矩阵 / ASSET-000083 | 项目原创 | 2026-11-26 | 原创合成参考场景，待企业批准 | CH17-T004 / KNOW-000052 | 16条场景，覆盖Txn分支内Get/Put/Delete顺序、Failure分支快照、etcd响应对齐、revision、Lease及OUTCOME_UNKNOWN；全部PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-inventory-backup-provider-admission-lease-authority-matrix-v1.csv | CSV Admission Lease Authority统一事务场景矩阵 / ASSET-000084 | 项目原创 | 2026-11-26 | 原创合成参考场景，待企业批准 | CH17-T004 / KNOW-000053 | 20条场景，覆盖全局单调token、request_id幂等、backend TTL、renew/release CAS、持久终态索引、authority双键Txn guard与OUTCOME_UNKNOWN；全部PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-inventory-backup-provider-unified-admission-scheduler-matrix-v1.csv | CSV Unified Admission Scheduler与配额统一事务场景矩阵 / ASSET-000085 | 项目原创 | 2026-11-26 | 原创合成参考场景，待企业批准 | CH17-T004 / KNOW-000054 | 24条场景，覆盖aggregate CAS、global/tenant quota、跨domain waiter公平调度、TTL与lease生命周期、幂等、authority guard、namespace隔离及迁移边界；全部PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-inventory-backup-provider-unified-coordinator-authority-matrix-v1.csv | CSV Unified Coordinator Authority统一事务场景矩阵 / ASSET-000086 | 项目原创 | 2026-11-26 | 原创合成参考场景，待企业批准 | CH17-T004 / KNOW-000055 | 35条场景，覆盖Leader TTL/epoch、恢复floor、tenant scope fencing、ACTIVATE/REVOKE/PUBLISH、publish sequence、持久operation idempotency、proof签名授权和Admission同Txn边界；全部PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-coordinator-capacity-profile-v1.csv | CSV Unified Coordinator Aggregate容量画像场景矩阵 / ASSET-000087 | 项目原创合成负载定义 | 2026-11-26 | 原创合成参考场景，待企业批准 | CH17-T004 / KNOW-000056 | 14条场景，隔离scope/operation/活动Admission lease/waiter及混合负载增长；由离线容量探针统计canonical JSON字节数与比较项模型；不是实测性能报告。 |

| spare-parts-coordinator-operation-ledger-archive-test-matrix-v1.csv | CSV Coordinator Operation Ledger安全归档测试矩阵 / ASSET-000088 | 项目原创合成参考场景 | 2026-11-26 | 原创合成参考场景，待企业批准 | CH17-T004 / KNOW-000057 | 25条场景，覆盖终态准入、未决操作保护、immutable archive put/read-back、scope pointer CAS、跨归档幂等、manifest链完整性、恢复和物理删除审批；全部PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-coordinator-operation-ledger-archive-test-matrix-v1.csv | CSV Coordinator Operation Ledger安全归档测试矩阵 / ASSET-000088 | 项目原创合成参考场景 | 2026-11-26 | 原创合成参考场景，待企业批准 | CH17-T004 / KNOW-000057 | 25条场景覆盖终态准入、pending保护、immutable put/read-back、scope pointer CAS、幂等、manifest链、恢复和物理删除审批；CI Run 45817146500中24项内存参考模型unittest通过，但25项正式场景仍PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-coordinator-archive-index-schema-v3-migration-matrix-v1.csv | CSV Coordinator Archive Index与Schema v3迁移/回滚正式验证矩阵 / ASSET-000089 | 项目原创合成验证场景 | 2026-11-26 | 项目原创，待企业批准 | CH17-T004 / KNOW-000058 | 47条场景覆盖索引回填、精确hit/miss、分片完整性、manifest追加、迁移冻结、candidate digest/floor parity、cutover和v3写入前后回滚；全部PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-coordinator-archive-index-schema-v3-migration-matrix-v1.csv | CSV Coordinator Archive Index与Schema v3迁移/回滚正式验证矩阵 / ASSET-000089 | 项目原创合成场景 | 2026-11-26 | 项目原创，待企业批准 | CH17-T004 / KNOW-000058 | 47条场景覆盖索引回填、精确hit/miss、分片完整性、manifest追加、迁移冻结、candidate digest/floor parity、cutover和v3写入前后回滚；CI Run 45819520749中全库426项unittest（含46项本轮测试）通过，但正式场景仍PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-coordinator-v3-sharded-admission-transaction-matrix-v1.csv | CSV Coordinator Schema v3分片准入与etcd事务预算正式验证矩阵 / ASSET-000090 | 项目原创合成场景 | 2026-11-26 | 项目原创，待企业批准 | CH17-T004 / KNOW-000059 | 54条场景覆盖global/tenant双slot、Lease TTL、Tenant轮转、fencing token block、Txn操作数/字节预算及partition migration；全部PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-coordinator-v3-sharded-admission-transaction-matrix-v1.csv | CSV Coordinator Schema v3分片准入与etcd事务预算正式验证矩阵 / ASSET-000090 | 项目原创合成场景 | 2026-11-26 | 项目原创，待企业批准 | CH17-T004 / KNOW-000059 | 54条场景覆盖global/tenant双slot、Lease TTL、Tenant轮转、fencing token block、Txn操作数/字节预算及partition migration；CI Run 45823628905中全库462项unittest（含36项本轮测试）通过，但正式场景仍PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-coordinator-v3-sharded-admission-transaction-matrix-v1.csv | CSV Coordinator Schema v3分片准入与etcd事务预算正式验证矩阵 / ASSET-000090 | 项目原创合成场景 | 2026-11-26 | 项目原创，待企业批准 | CH17-T004 / KNOW-000059 | 最终代码head e8a4fb4c91bac3b279c5a0f8a06d3ae121da75a1通过CI Run 45824510175：全库463项unittest、CH12 143项资源测试、strict lint 0 errors、结构质量0 errors；37项本轮测试已通过。54项正式场景仍PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-coordinator-etcd-watch-multi-client-fault-injection-matrix-v1.csv | CSV Coordinator etcd Watch、Range恢复与多客户端故障注入正式验证矩阵 / ASSET-000091 | 项目原创合成场景 | 2026-11-26 | 项目原创，待企业批准 | CH17-T004 / KNOW-000060 | 30条场景覆盖linearizable prefix Range、Watch created/event/progress/fragment/compaction、Range+R+1恢复、Lease事件、多adapter共享后端CAS和unknown outcome；全部PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-coordinator-etcd-watch-multi-client-fault-injection-matrix-v1.csv | CSV Coordinator etcd Watch、Range恢复与多客户端故障注入正式验证矩阵 / ASSET-000091 | 项目原创合成场景 | 2026-11-26 | 项目原创，待企业批准 | CH17-T004 / KNOW-000060 | 30条场景覆盖线性一致Range、Watch生命周期与compaction恢复、Lease事件、多客户端CAS和unknown outcome；CI Run 45826709629中全库484项unittest（含21项本轮测试）与CH12 143项测试通过，但正式场景仍PROPOSED_NOT_APPROVED / NOT_RUN。 |

| spare-parts-coordinator-etcd-driver-integration-matrix-v1.csv | CSV Coordinator etcd3gw 驱动与三节点 etcd 集成正式验证矩阵 / ASSET-000092 | 项目原创合成场景 | 2026-11-27 | 项目原创，待企业批准 | CH17-T004 / KNOW-000061 | 30项正式场景仍PROPOSED_NOT_APPROVED / NOT_RUN。Supporting live evidence：Run 45842517310 Watch/故障集成8/8 PASS（Artifact 15128407498）；Run 45918152363 mTLS 3/3 PASS（Artifact 15163390323）；Run 45919206834普通三节点suite 8项、mTLS/RBAC suite 8/8 PASS（Artifact 15163741056）。第五十三轮新增显式token替换接口、Fake Gateway轮换/清除与认证错误不failover测试，以及独立短TTL mTLS live suite（TTL=10秒）：Run 45920726761成功，基础三节点6项、mTLS/RBAC 8项、token生命周期1项全部通过（Artifact 15164208273，SHA-256 0b66c69eb7f1ecc12e0d8bfbbf80ab0bf51de739ec31d8d2e9f3db878619e476）。默认质量CI Run 45920726730成功：518项unittest（501通过、17项opt-in skip）、CH12 143项、strict lint 0 errors。第五十四轮：Live Run 45922792420成功，基础/故障suite 8项、mTLS/RBAC 12项、token生命周期1项、认证/quorum隔离1项全部通过（Artifact 15165755534，SHA-256 c3b8d8e25e91cc7bff7e3d2893a55688de0b2567836052a20cb887fd2bcc7608）。覆盖HTTP 401/code16认证失败、403/code7权限拒绝、错误密码分类、transport failover；quorum loss时Range和重新认证均超时，恢复后旧token可用。默认质量Run 45922792429：526项unittest（504通过、22项opt-in skip）、CH12 143项、strict lint 0 errors。工程冒烟证据不改变正式场景审批/执行状态。 |
| provider-grant-floor-witness-round111-threat-failure-matrix-v1.csv | CSV威胁/故障矩阵 / ASSET-000093 | 项目原创 | 2026-11-29 | 原创设计场景，待企业批准和执行 | CH17-T004 / provider-grant-floor-witness-production-readiness-architecture-and-threat-model.md / KNOW-000062 | 32项独立单调见证服务威胁与故障场景，包含检测/阻断、fail-closed预期、恢复、证据和责任角色；全部PROPOSED_NOT_APPROVED / NOT_RUN。 |
| provider-grant-floor-witness-round111-production-acceptance-checklist-v1.csv | CSV生产验收清单 / ASSET-000094 | 项目原创 | 2026-11-29 | 原创验收门禁草案，待企业批准和执行 | CH17-T004 / provider-grant-floor-witness-production-readiness-architecture-and-threat-model.md / KNOW-000062 | 33项生产门禁，覆盖独立信任域、Root提交与Root连续性锚定、一致性/事务、幂等、epoch fencing、receipt/HSM、mTLS/RBAC、审计、DR和独立安全评审；全部PROPOSED_NOT_APPROVED / NOT_RUN。 |
| provider-grant-floor-witness-round111-synchronous-root-commit-crash-matrix-v1.csv | CSV同步Root提交崩溃窗口矩阵 / ASSET-000095 | 项目原创 | 2026-11-29 | 原创设计测试规格，待企业批准和执行 | CH17-T004 / provider-grant-floor-witness-production-readiness-architecture-and-threat-model.md / KNOW-000062 | 32项PrepareRequest、PutIfAbsent、BindEnvelope、Root CommitCAS、Root Continuity Anchor、projection、未知结果恢复和Root回滚场景；全部PROPOSED_NOT_APPROVED / NOT_RUN，不构成已执行测试。 |
| provider-grant-floor-witness-root-commit-reference-model.md | Markdown参考实现边界文档 / ASSET-000096 | 项目原创 | 2026-11-29 | 本地测试参考模型说明，非生产实现 | CH17-T004 / provider-grant-floor-witness-production-readiness-architecture-and-threat-model.md / KNOW-000062 | 说明Root请求预留、不可变envelope、Root CommitCAS、连续性锚定、读模型重放、崩溃注入测试和明确的本地fake限制；不改变ASSET-000093～000095的正式审批/执行状态。 |





| provider-grant-floor-witness-recovery-root-anti-rollback-v1.csv | Witness第二层Recovery Root自身防回滚验收矩阵 / ASSET-000143 | 项目原创本地合成测试场景 | 2026-12-03 | 独立Root ID/key pin、signed append-only high-water、旧Witness快照回滚/分叉检测、single-pending catch-up和multi-gap fail-closed；ERRT-001～ERRT-023全部通过 | CH17 / Round140-TAI-35 / KNOW-000079 | ERRT-001～ERRT-023共23项映射场景（22项Round140专项方法+1项Round137并发Issuer回归）；通过Knowledge Quality Run 47020711249 / head 3e6302a701d17643f863ddc038bb076b1b1a5962；1784 tests / 41 skipped；CH12 success；strict lint 0 errors；CH17 offline 30/30、failed=0、external_connections=NO、writes=NO；business_test_status=NOT_RUN。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；本地双文件不证明独立故障域或Recovery Root自防回滚。 |

### ASSET-000092 supporting evidence — 第五十五轮

- Live [Run 45927091505](https://github.com/rexyll/cnc-knowledge/actions/runs/45927091505)通过：基础三成员6项、mTLS/RBAC 12项、短TTL生命周期1项、auth/quorum隔离1项、单成员故障/Token传播1项；单成员专项1/1 PASS。
- Artifact [15167295428](https://github.com/rexyll/cnc-knowledge/actions/runs/45927091505/artifacts/15167295428)，SHA-256 `2f06dbcea1b1e69bf9dfcf2666bfedff3811321aa8a8dd1474181c88b75e7aff`。
- 证据：Token签发后即时和收敛后3/3成员接受；单成员停止期间driver只读failover成功；重启成员后旧simple Token HTTP 401；从健康成员显式重新认证的新Token在3/3成员接受。
- 默认质量Run 45927138505：527 unittest total（504 passed、23 skipped）、CH12 143、strict lint 0 errors、fixture validator 0 errors/5 warnings。
- 此处仅登记supporting evidence；正式矩阵仍30项，`PROPOSED_NOT_APPROVED / NOT_RUN`，不得更改审批或执行状态。

### ASSET-000092 supporting evidence — 第五十六轮

- [Live Run 45929955634](https://github.com/rexyll/cnc-knowledge/actions/runs/45929955634)：网络分区专项 `test_minority_partition_fails_closed_and_majority_recovers` 1/1 PASS（8.248秒）；少数派本地线性一致读写失败，多数派CAS写入/读回成功，恢复后etcd1读到多数派提交值。
- 诊断Artifact [15168271744](https://github.com/rexyll/cnc-knowledge/actions/runs/45929955634/artifacts/15168271744)。
- [Knowledge Quality Run 45930090004](https://github.com/rexyll/cnc-knowledge/actions/runs/45930090004)：528项unittest（504 passed、24 skipped），CH12 143项，strict lint 0 errors/5项既有warning，结构与最终自检0 errors。
- 该次CI是supporting engineering evidence，不是正式矩阵场景执行；ASSET-000092仍30项，`PROPOSED_NOT_APPROVED / NOT_RUN`。

### ASSET-000092 supporting evidence — 第五十七轮

- Live [Run 45931474359](https://github.com/rexyll/cnc-knowledge/actions/runs/45931474359)整体成功；网络分区文件2项测试通过（8.670秒）。只读Range触达隔离etcd1 `127.0.0.1:23791`后切换健康多数派`127.0.0.1:23792`成功。
- 少数派CAS Txn仅发起1次，Store报告`OUTCOME_UNKNOWN/ConnectionError`；恢复后线性一致读回为`not-committed`，没有重试或重复写入。
- Diagnostics Artifact [15168243294](https://github.com/rexyll/cnc-knowledge/actions/runs/45931474359)。
- Quality [Run 45931474322](https://github.com/rexyll/cnc-knowledge/actions/runs/45931474322)：529 unittest（504 passed、25 skipped），CH12 143，strict lint 0 errors/5既有warning，结构自检0 errors。
- 该证据仅为engineering support，不等于正式30场景执行；ASSET-000092仍`PROPOSED_NOT_APPROVED / NOT_RUN`。

### ASSET-000092 supporting evidence — 第五十八轮

- Live [Run 45933111643](https://github.com/rexyll/cnc-knowledge/actions/runs/45933111643)成功：新增Lease partition/fencing测试1/1 PASS（14.526秒）。客户端配置3个endpoint，KeepAlive只向隔离etcd1 `127.0.0.1:23791`发送一次，Store返回`AuthorityStoreUnavailableError`。
- 多数派TTL由7秒下降至5秒；Lease自然过期后TTL=-1，并通过线性一致Range确认旧leader key删除。新epoch=2；旧epoch=1 fencing写入被拒绝，新epoch写入成功；恢复成员观察到epoch=2。
- Artifact [15169352034](https://github.com/rexyll/cnc-knowledge/actions/runs/45933111643/artifacts/15169352034)。
- Quality [Run 45933111606](https://github.com/rexyll/cnc-knowledge/actions/runs/45933111606)：530 unittest（504 passed、26 skipped），CH12 143，strict lint 0 errors/5 warning，结构自检0 errors。
- 仅supporting engineering evidence；ASSET-000092正式30项仍`PROPOSED_NOT_APPROVED / NOT_RUN`。


## CH17-T004 LeaseRevoke少数派分区与恢复核对（第五十九轮）

- [Live Run 45936468822](https://github.com/rexyll/cnc-knowledge/actions/runs/45936468822)成功；新增LeaseRevoke分区测试1/1 PASS。首个Revoke请求只触达隔离的etcd1 `127.0.0.1:23791`一次，Store返回`AuthorityStoreOutcomeUnknownError`，没有failover或重放。
- 恢复网络后，多数派首次核对发现原Lease和authority key仍存在、key revision仍为16，判定首次请求未提交；记录结果后显式通过健康多数派Revoke清理，key删除revision推进至17，TTL最终为-1。Artifact [15170653184](https://github.com/rexyll/cnc-knowledge/actions/runs/45936468822/artifacts/15170653184)。
- [Quality Run 45936468828](https://github.com/rexyll/cnc-knowledge/actions/runs/45936468828)：533 unittest（506 passed、27 skipped），CH12 143项，strict lint 0 errors/5既有warning，结构校验0 errors。SPAT 30项仅离线模拟、business_test_status仍NOT_RUN。
- supporting evidence不代表精确的“撤销已提交但响应丢失”窗口或生产HA验收；ASSET-000092正式30项仍`PROPOSED_NOT_APPROVED / NOT_RUN`。


### ASSET-000092 supporting evidence — 第六十轮

- Live [Run 45938253313](https://github.com/rexyll/cnc-knowledge/actions/runs/45938253313)通过两项Lease-bound Watch测试：Revoke产生DELETE事件，header/event revision=19，prev_kv Lease ID与mod_revision=18匹配；线性一致Range确认key消失。
- 已建立Watch在etcd1停止后返回AuthorityStoreUnavailableError，未自动切换endpoint；多数派删除revision=21。恢复后snapshot revision=21/key absent，Watch从22恢复并首先收到新PUT revision=22，未重放旧DELETE。Artifact [15171088378](https://github.com/rexyll/cnc-knowledge/actions/runs/45938253313/artifacts/15171088378)。
- Quality [Run 45938253249](https://github.com/rexyll/cnc-knowledge/actions/runs/45938253249)：535 unittest（506 passed、29 skipped），CH12 143，strict lint 0 errors/5 warning，结构自检0 errors。SPAT 30项仅模拟，business_test_status=NOT_RUN。
- supporting evidence不代表正式30场景执行；ASSET-000092仍30项、`PROPOSED_NOT_APPROVED / NOT_RUN`。

### ASSET-000092 supporting evidence — 第六十一轮 Watch compaction

- [Live Run 45940105118](https://github.com/rexyll/cnc-knowledge/actions/runs/45940105118)通过新compaction Live测试1/1：旧Watch cursor revision=24，etcdctl compact至25，收到created后收到canceled=true/compact_revision=25终止帧，0 events且resume_revision=None；cancel_reason由Gateway留空。
- 线性一致snapshot revision=25/mod_revision=25，value匹配；新Watch从revision=26建立，首个PUT revision=26，prev_kv与快照一致，旧事件未重放。
- 诊断Artifact [15172995164](https://github.com/rexyll/cnc-knowledge/actions/runs/45940105118/artifacts/15172995164)，SHA-256 `01ee63687fc67194471e55246412854604314700c2d160870bbff17ca77bed76`。
- [Quality Run 45940105074](https://github.com/rexyll/cnc-knowledge/actions/runs/45940105074)：537 unittest（507 passed、30 skipped），CH12 143，strict lint 0 errors/5既有warnings，结构检查0 errors。
- 仅一次性CI supporting evidence；正式CSV仍30项、`PROPOSED_NOT_APPROVED / NOT_RUN`。


### ASSET-000092 supporting evidence — 第六十二轮 Watch progress notification

- [Live Run 45944091683](https://github.com/rexyll/cnc-knowledge/actions/runs/45944091683)通过进度通知专项：created revision=28/watch_id=0；无关写入revision=29后收到progress revision=29/watch_id=0/events=0/resume_revision=30。
- 线性一致Range snapshot revision=29，确认key/value有效。此处progress revision等于Range revision仅是健康集群观察值，不代表partition期间具有quorum权威性；Watch progress不携带KV内容。
- Artifact [15174705258](https://github.com/rexyll/cnc-knowledge/actions/runs/45944091683/artifacts/15174705258)，SHA-256 `52fd565b6eeb804b4ad07e9071c588acf4368ed098e36de6f1d20ca9f1d2f88a`。
- [Quality Run 45944091695](https://github.com/rexyll/cnc-knowledge/actions/runs/45944091695)：539 unittest（508 passed、31 skipped），CH12 143，strict lint 0 errors/5 existing warnings，结构0 errors。
- 工程supporting evidence；ASSET-000092正式30项仍`PROPOSED_NOT_APPROVED / NOT_RUN`。


| provider-grant-floor-witness-root-durable-client-integration.md | 本地参考模型边界文档 / ASSET-000097 | 项目原创 | 2026-11-29 | 原创，可在项目内使用 | CH17 / Round111 / Root commit + Durable client | 记录Root专用canonical request、Round110/111 journal格式隔离、GetRequest-first、精确重试、连续性确认、六崩溃点和并发恢复；Knowledge Quality run 46269488349已通过（962测试/40环境skip，CH12 143，0 lint errors）；非生产实现 |

| provider-grant-floor-witness-root-continuity-reconciler.md | 本地参考模型设计/实现边界文档 / ASSET-000098 | 项目原创 | 2026-11-29 | 原创，可在项目内使用 | CH17 / Round111 / Root commit continuity reconciliation | 说明有界Root proof读取、按position连续追加、Anchor head恢复游标、批次中断恢复、精确幂等和并发协调测试；本地参考模型；Knowledge Quality run 46274596897通过（973测试/40环境skip，CH12 143，0 errors，CH17模拟30/0失败）；非生产 |

| provider-grant-floor-witness-root-continuity-operations-observability.md | 运维观测/失败分类设计说明 / ASSET-000099 | 项目原创 | 2026-11-29 | 原创，可在项目内使用 | CH17 / Round111 / Root Continuity operations | 只读backlog预检、verified状态/position指标、typed失败分类、人工暂停/恢复约束及backlog age限制；Knowledge Quality run 46276043088通过（976测试/40环境skip，CH12 143，0 lint errors）；非生产控制面 |

| provider-grant-floor-witness-root-commit-time-attestation.md | Root commit可信时间证明资源说明 / ASSET-000100 | 项目原创设计 | 2026-11-29 | 原创协议设计，待评审批准 | CH17 / Round111 / ADR-111-002 | RFC 3161两阶段intent/post-commit证据、误差区间、Time Authority耐久幂等、Root/Continuity证据绑定和NTS边界；Knowledge Quality run 46277392974两个必需Job通过（976测试/40环境skip，CH12 143，lint 0 errors）；未选TSA、未实现或生产验收 |
| provider-grant-floor-witness-root-commit-time-attestation-failure-matrix-v1.csv | Root commit可信时间证明故障矩阵 / ASSET-000101 | 项目原创设计场景 | 2026-11-29 | 原创场景，待批准和执行 | CH17 / Round111 / ADR-111-002 | 16项覆盖时间请求响应丢失、TSA outage、nonce/imprint/signature/policy/accuracy、serial回滚、证书撤销、证据归档、Anchor digest和监控时钟不确定；全部PROPOSED_NOT_APPROVED / NOT_RUN |

| provider-grant-floor-witness-time-authority-interface-contract-v1.csv | Time Authority接口/恢复契约验收矩阵 / ASSET-000102 | 项目原创设计场景 | 2026-11-29 | 原创设计场景，待审批和执行 | CH17-T004 / Round111 / ADR-111-003 | 27项覆盖TA durable ledger、C1/C2/C3上游能力、响应丢失、nonce与idempotency边界、NotFound、authority rollback、token验证、accuracy/serial语义和Anchor绑定；全部PROPOSED_NOT_APPROVED / NOT_RUN |

| provider-grant-floor-witness-time-authority-reference-model-v1.csv | Time Authority本地参考模型测试矩阵 / ASSET-000103 | 项目原创测试场景 | 2026-11-29 | 本地合成参考模型测试用例，非生产验证 | CH17 / Round111-TAI-01 / ADR-111-003 | 32项C1/C2/C3、能力/epoch fencing、崩溃恢复、并发、幂等、原始Token字节归档与事件链元数据完整性场景；32项本地synthetic unittest已通过CI Run 46280507605；不是真实TSA验证。 |



| provider-grant-floor-witness-time-authority-provider-due-diligence-questionnaire-v1.csv | Provider供应商尽调问卷 / ASSET-000104 | 项目原创 | 2026-11-29 | 原创问卷，可在项目内使用；答案和证据待供应商提供 | CH17 / Round111-TAI-02 / ADR-111-004 / KNOW-000062 | PA-001～PA-035共35项，覆盖法定服务身份、标准profile、C1/C2、UTC/Accuracy、serial唯一性、HSM/PKI、DR、审计、合同与退出；未选供应商、未评价。 |
| provider-grant-floor-witness-time-authority-production-acceptance-matrix-v1.csv | Time Authority生产部署验收矩阵 / ASSET-000105 | 项目原创设计场景 | 2026-11-29 | 原创验收门禁草案，待批准和执行 | CH17 / Round111-TAI-02 / ADR-111-004 / KNOW-000062 | ARCH-001～ARCH-040共40项，覆盖六个信任域、C1/C2恢复、evidence archive、UTC/Accuracy、HSM/证书、HA/DR、独立评估和Go-live；全部PROPOSED_NOT_APPROVED / NOT_RUN。 |


| provider-grant-floor-witness-time-authority-provider-poc-matrix-v1.csv | Provider候选筛选与C1/C2技术PoC矩阵 / ASSET-000106 | 项目原创测试场景 | 2026-11-30 | 原创PoC验收草案，待批准和真实供应商执行 | CH17 / Round111-TAI-03 / ADR-111-003/004 | POC-001～POC-042共42项，覆盖需求/服务身份、C1/C2稳定operation ID、响应丢失、权威NOT_ACCEPTED、节点/区域故障转移、provider epoch、账本灾备、原始DER回取、serial/nonce/imprint、Accuracy、PKI、安全审计和退出；全部PROPOSED_NOT_APPROVED / NOT_RUN，无供应商测试证据。 |

| provider-grant-floor-witness-time-authority-provider-adapter-contract-v1.csv | Provider Adapter与Time Evidence Verifier契约测试矩阵 / ASSET-000107 | 项目原创本地合成测试场景 | 2026-11-30 | 本地Protocol/状态归一/Verifier隔离测试，非生产/供应商验证 | CH17 / Round111-TAI-03 / ADR-111-003/004 | ADP-001～ADP-027覆盖Provider key/request bytes绑定、404归一及C1/C2/C3恢复；ADP-028～ADP-032覆盖Verifier注入、显式True成功语义、非本地Adapter隔离及验证失败隔离。ADP-001～ADP-032共32项本地测试由Knowledge Quality Run 46348282179通过；全部标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。Local proof使用非密码学fixture marker；无真实网络、远端Provider或RFC 3161密码学验证。 |

| provider-grant-floor-witness-time-authority-rfc3161-verifier-v1.csv | RFC 3161 DER/CMS离线Token验证器测试矩阵 / ASSET-000108 | 项目原创离线验证场景 | 2026-11-30 | 本地OpenSSL临时CA/TSA签名测试向量；非真实TSA/可信UTC证明 | CH17 / Round111-TAI-04 / ADR-111-002/003 | TST-001～TST-015共15项，覆盖原始TimeStampReq与CMS Token绑定、SHA-256/nonce/policy、genTime/Accuracy、ESS signer标识、单SignerInfo、OpenSSL显式CA验证、签名/信任失败和原始字节保真；Knowledge Quality Run 46350378435通过。全部标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；未连接真实TSA，不验证CRL/OCSP、可信UTC溯源或Provider C1/C2。 |

| provider-grant-floor-witness-time-authority-revocation-evidence-v1.csv | TSA CRL/OCSP撤销证据与历史信任验证矩阵 / ASSET-000109 | 项目原创离线验证场景 | 2026-11-30 | 项目原创场景；本地合成测试结果，非生产验证 | CH17 / Round111-TAI-05 / KNOW-000063 / SRC-000429/430/431 | REV-001～REV-030全部30/30场景通过本地合成CI验收；CRL/OCSP 61 tests、Evidence Bundle 21、冲突裁决15、Root compromise replay 17、Policy snapshot history 20 tests分别由Runs 46360481223、46361927789、46364537301、46365709288、46367410069、46395950546验收。仅Direct Complete CRL、严格OCSP、内存Bundle/read-back、本地冲突/Root重评与签名历史链；REV-030外部WORM/独立Anchor仍未部署，不代表生产TSA/PKI。 |
| provider-grant-floor-witness-time-authority-root-compromise-replay-ledger-template.csv | Root CA密钥失陷事件与历史Token重评登记模板 / ASSET-000111 | 项目原创治理模板 | 2026-11-30 | 空白模板，可在项目内使用；非实际事故记录 | CH17 / Round111-TAI-05 / REV-018 / KNOW-000063 | 记录独立Incident Authority签名、Root SPKI SHA-256、疑似/确认失陷时间窗、源证据digest、历史Token区间、TrustPolicySnapshot/Bundle digest、重评结论及QUARANTINE/审批引用；TO_BE_FILLED，不表示已有真实事件、批量重评或生产隔离。 |
| provider-grant-floor-witness-time-authority-policy-history-anchor-register-template.csv | TrustPolicySnapshot历史链与head checkpoint登记模板 / ASSET-000112 | 项目原创治理模板 | 2026-11-30 | 本地模型模板，可在项目内使用；非生产锚定证明 | CH17 / Round111-TAI-05 / REV-030 / KNOW-000063 | 记录first_revision/head_revision、签名record digest、canonical快照SHA-256、独立PolicyHistoryAuthority pin、checkpoint签名和外部锚定位置；字段TO_BE_FILLED/NOT_CONFIGURED；REV-030本地模型20/20专项测试经Run 46395950546验收；不表示外部WORM、独立Anchor或硬件防回滚已部署。 |

| provider-grant-floor-witness-time-authority-policy-history-sqlite-v1.csv | TrustPolicySnapshot历史SQLite适配器测试矩阵 / ASSET-000113 | 项目原创本地合成测试场景 | 2026-11-30 | 本地适配器与故障注入场景；Knowledge Quality Run 46404138116通过，非生产存储验证 | CH17 / Round112-TAI-06 / KNOW-000063 | TAISQL-001～TAISQL-018共18项，覆盖重启恢复、幂等、revision/链校验、签名、并发、SQL更新删除阻断、行篡改、旧备份相对域外checkpoint回滚检测及信任输入隔离；TAISQL-001～TAISQL-018共18/18由Knowledge Quality Run 46404138116通过并标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；仅本地合成验证，不代表WORM或生产防回滚。 |


| provider-grant-floor-witness-time-authority-policy-history-independent-checkpoint-witness-v1.csv | Time Authority策略历史独立单调Checkpoint Witness测试矩阵 / ASSET-000114 | 项目原创本地合成场景 | 2026-11-30 | 协议与本地fake本地合成验收通过；非生产Witness/防回滚服务 | CH17 / Round113-TAI-07 / KNOW-000063 | TAIWIT-001～TAIWIT-017覆盖explicit bootstrap、签名与Authority pin、独立sequence、双字段CAS、精确request重放、ID复用冲突、checkpoint单调性/Authority轮换拒绝、SQLite ahead/old backup回滚、并发CAS；全部PROPOSED_NOT_APPROVED / NOT_RUN。 |

| provider-grant-floor-witness-time-authority-policy-history-external-anchor-v1.csv | Time Authority Policy History外部单调锚定威胁与验收矩阵 / ASSET-000117 | 项目原创设计场景 | 2026-11-30 | 原创设计矩阵；待架构审查，非生产证据 | CH17 / Round116-TAI-10 / KNOW-000063 | TAIEA-001～TAIEA-020共20项覆盖SQLite/Root/Continuity回滚、分叉、线性一致性、unknown outcome、archive、epoch/generation与双人恢复；全部PROPOSED_NOT_APPROVED / NOT_RUN；无远端服务、WORM或独立故障域部署。 |
| provider-grant-floor-witness-time-authority-policy-history-witness-signed-receipt-v1.csv | Time Authority策略历史Witness签名服务回执测试矩阵 / ASSET-000115 | 项目原创合成协议场景 | 2026-11-30 | 原创测试规格；非生产服务证明 | CH17 / Round114-TAI-08 / KNOW-000063 | TAIWR-001～016覆盖签名、service pin/epoch、operation/request digest、fresh nonce、record digest、严格解析和GetRequest恢复；16个矩阵场景均已通过18项专项测试验收，标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；CI Run 46411915983，head 470a5ac6f586586ad11aedaac533e23ab6a44613。 |

| provider-grant-floor-witness-time-authority-policy-history-external-anchor-reference-v1.csv | 外部单调锚定本地参考模型测试矩阵 / ASSET-000118 | 项目原创本地合成测试场景 | 2026-11-30 | 本地协议参考模型，非生产服务或独立故障域证明 | CH17 / Round116-TAI-10 / KNOW-000063 | TAIEM-001～TAIEM-010覆盖归档read-back、Root CAS、幂等、回滚/分叉、Continuity未确认提交及unknown outcome恢复；等待CI验收。TAIEA-001～020仍未执行。 |


| provider-grant-floor-witness-time-authority-policy-history-external-anchor-reference-v1.csv | 外部单调锚定本地参考模型测试矩阵 / ASSET-000118 | 项目原创本地合成测试场景 | 2026-11-30 | 本地协议参考模型；非生产服务或独立故障域证明 | CH17 / Round116-TAI-10 / KNOW-000063 | TAIEM-001～TAIEM-010共10/10通过Knowledge Quality Run 46419016168（提交cef69166f4403645fe1a75eb3605e55202877a40）；1270 tests、CH12通过、strict lint 0 errors。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；TAIEA-001～020仍未执行。 |

| provider-grant-floor-witness-time-authority-policy-history-external-anchor-sqlite-v1.csv | 外部单调锚定Root/Continuity/客户端日志SQLite持久化矩阵 / ASSET-000119 | 项目原创本地合成测试场景 | 2026-11-30 | 单机SQLite参考实现，不是独立故障域或WORM | CH17 / Round117-TAI-11 / KNOW-000063 | TAIDB-001～TAIDB-010覆盖重启、Root CAS/幂等、identity/epoch pin、Continuity gap/fork及客户端请求日志恢复；等待CI。 |

| provider-grant-floor-witness-time-authority-policy-history-external-anchor-sqlite-v1.csv | 外部单调锚定Root/Continuity/客户端日志SQLite持久化矩阵 / ASSET-000119 | 项目原创本地合成测试场景 | 2026-11-30 | 单机SQLite参考实现；非独立故障域或WORM | CH17 / Round117-TAI-11 / KNOW-000063 | TAIDB-001～TAIDB-010共10项通过Knowledge Quality Run 46422074635（commit 741c5e1c696ca2c13ab328c6b077d5d98e89063f）；全库1281 tests/40 skipped，结构0 errors、strict校验0 errors，CH12通过。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。 |

| provider-grant-floor-witness-time-authority-policy-history-external-anchor-sqlite-v1.csv | 外部单调锚定恢复协调器测试矩阵 / ASSET-000120 | 项目原创本地合成测试场景 | 2026-11-30 | Root/Continuity/Client Journal恢复协调；非生产防回滚证明 | CH17 / Round117-TAI-12 / KNOW-000063 | TAIRC-001～TAIRC-012共12项通过Knowledge Quality Run 46424610717 / commit a8576e5c1d295784e40e4d87d71e67a8d4c6819a；全库1294 tests/40 skipped，知识结构/数据质量0 errors、strict lint 0 errors、CH12 Job success。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。 |

| provider-grant-floor-witness-time-authority-policy-history-external-anchor-sqlite-v1.csv | 外部单调锚定恢复故障注入与审计矩阵 / ASSET-000121 | 项目原创本地合成测试场景 | 2026-11-30 | 恢复故障注入、Journal哈希审计链及共同快照回滚边界 | CH17 / Round118-TAI-13 / KNOW-000063 | TAIRF-001～TAIRF-012通过Run 46427722849（22/22专项测试、全库1303 tests/40 skipped、质量校验0 errors）；本地审计链与协同回滚边界均已测试。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。 |

| provider-grant-floor-witness-time-authority-policy-history-external-audit-checkpoint-v1.csv | 外部审计签名检查点测试矩阵 / ASSET-000122 | 项目原创本地合成测试场景 | 2026-11-30 | Ed25519签名检查点、离线验签与单调存储参考fake；非生产独立锚定 | CH17 / Round119-TAI-14 / KNOW-000063 | TAISC-001～TAISC-012共12项通过Knowledge Quality Run 46437079901 / commit 9d3347f4a114c769adf7914adc0a77faf20a922c；仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。签名与本地fake不构成独立管理/备份故障域、WORM或生产防回滚。 |


| provider-grant-floor-witness-time-authority-policy-history-external-audit-checkpoint-sqlite-v1.csv | 外部审计签名检查点SQLite持久化测试矩阵 / ASSET-000123 | 项目原创本地合成测试场景 | 2026-12-01 | 单机SQLite检查点链与trust pin持久化参考适配器；非独立故障域/WORM | CH17 / Round120-TAI-15 / KNOW-000063 | TAICPS-001～TAICPS-010覆盖重启恢复、CAS、trust pin、存储篡改和共同快照回滚边界；CI前PROPOSED_NOT_APPROVED / NOT_RUN。 |


| provider-grant-floor-witness-time-authority-policy-history-external-audit-checkpoint-sqlite-v1.csv | 外部审计签名检查点SQLite持久化测试矩阵 / ASSET-000123 | 项目原创本地合成测试场景 | 2026-12-01 | 单机SQLite检查点链与trust pin持久化参考适配器；非独立故障域/WORM | CH17 / Round120-TAI-15 / KNOW-000063 | TAICPS-001～TAICPS-010共10项测试通过Knowledge Quality Run 46459207885 / commit d59746ffc2594ad651e784db62a18d14e39c580e；全库1326 tests/40 skipped，CH12通过，结构/数据质量0 errors/5 warnings，strict lint 0 errors。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；共同SQLite快照回滚仍不可检测。 |


| provider-grant-floor-witness-time-authority-policy-history-remote-witness-protocol-v1.csv | Remote Witness API与客户端协议一致性矩阵 / ASSET-000124 | 项目原创本地合成测试场景 | 2026-12-01 | Transport-neutral协议模型与单进程Fake；非远端服务或生产一致性证明 | CH17 / Round121-TAI-16 / KNOW-000063 | TAIRPC-001～TAIRPC-015覆盖强一致读、CAS、幂等、unknown outcome、Root/Continuity双确认、mTLS身份边界和receipt验签；CI前PROPOSED_NOT_APPROVED / NOT_RUN。 |


| provider-grant-floor-witness-time-authority-policy-history-remote-witness-protocol-v1.csv | Remote Witness API与客户端协议一致性矩阵 / ASSET-000124 | 项目原创本地合成测试场景 | 2026-12-01 | Transport-neutral协议模型与单进程Fake；非远端服务或生产一致性证明 | CH17 / Round121-TAI-16 / KNOW-000063 | TAIRPC-001～TAIRPC-015共15项通过Knowledge Quality Run 46467261223 / commit 5dad0a3ea89a5ba91736feca7fac01367cf1c7fa；全库1342 tests/40 skipped，CH12 143，CH17离线30/30，结构/数据质量0 errors/5 warnings，strict lint 0 errors。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；未部署远端服务或生产mTLS/RBAC。


| provider-grant-floor-witness-time-authority-policy-history-remote-witness-http-transport-v1.csv | Remote Witness HTTP Transport与OpenAPI测试矩阵 / ASSET-000125 | 项目原创本地合成测试场景 | 2026-12-01 | 标准库HTTP客户端适配器与OpenAPI 3.1契约；非已部署远端服务 | CH17 / Round122-TAI-17 / KNOW-000063 | TAIRHT-001～TAIRHT-012覆盖mTLS配置、HTTP loopback约束、wire schema、unknown outcome、身份映射和重定向保护；CI前PROPOSED_NOT_APPROVED / NOT_RUN。 |


| provider-grant-floor-witness-time-authority-policy-history-remote-witness-http-openapi-v1.json | Remote Witness HTTP API OpenAPI 3.1规范 / ASSET-000125A | CNC Knowledge项目生成的API规范 | 2026-12-01 | 项目原创规范；无外部复制资料 | CH17 / Round122-TAI-17 / KNOW-000063 | 定义mutualTLS security scheme、Initialize/AdvanceCAS/GetHead/GetRequest/GetAudit/GetTrustStatus接口；不代表服务端已部署。 |
| provider-grant-floor-witness-time-authority-policy-history-remote-witness-http-transport-v1.csv | Remote Witness HTTP Transport与OpenAPI测试矩阵 / ASSET-000125B | 项目原创本地合成测试场景 | 2026-12-01 | 标准库HTTP客户端适配器与OpenAPI 3.1契约；非已部署远端服务 | CH17 / Round122-TAI-17 / KNOW-000063 | TAIRHT-001～TAIRHT-012共12项通过Knowledge Quality Run 46551444337 / commit ae518481ce8c2e0f0f9e4eb12c6f75dd7c38d5c2；全库1354 tests/40 skipped，CH12 143，CH17离线30/30，结构/数据质量0 errors/5 warnings，strict lint 0 errors。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。 |


| provider-grant-floor-witness-time-authority-policy-history-remote-witness-mtls-identity-v1.csv | Remote Witness mTLS身份映射与Namespace RBAC测试矩阵 / ASSET-000126 | 项目原创本地合成TLS集成测试 | 2026-12-01 | 临时测试CA、测试证书和内存principal映射；非生产PKI | CH17 / Round123-TAI-18 / KNOW-000063 | TAIRMT-001～TAIRMT-012覆盖client cert握手、peer DER identity mapping、revocation、namespace/operation RBAC和Round122/121端到端receipt；CI前PROPOSED_NOT_APPROVED / NOT_RUN。 |


| provider-grant-floor-witness-time-authority-policy-history-remote-witness-mtls-identity-v1.csv | Remote Witness mTLS身份映射与Namespace RBAC测试矩阵 / ASSET-000126 | 项目原创本地TLS集成测试 | 2026-12-01 | 临时测试CA、证书和内存principal映射；非生产PKI | CH17 / Round123-TAI-18 / KNOW-000063 | TAIRMT-001～TAIRMT-012全部矩阵场景通过Knowledge Quality Run 46553638106 / commit ae014eebdeef8cdf34d6a83a22be18b58c453a3c；全库1364 tests/40 skipped，CH12 143，CH17离线30/30，结构/数据质量0 errors/5 warnings，strict lint 0 errors。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。 |

| provider-grant-floor-witness-time-authority-policy-history-remote-witness-durable-trust-registry-v1.csv | Remote Witness持久化Trust Registry与证书生命周期矩阵 / ASSET-000127 | 项目原创本地合成测试场景 | 2026-12-01 | SQLite信任绑定、证书生命周期、revision CAS与CRL/OCSP新鲜度策略参考模型 | CH17 / Round124-TAI-19 / KNOW-000063 | TAIDTR-001～TAIDTR-018共18项通过Knowledge Quality Run 46613050989 / test commit 8be0ff23cee8b70f5cd7b82fdae73002b32a7e35；全库1382 tests/40 skipped，CH12 143/143，CH17离线30/30，结构/数据质量0 errors/5 warnings，strict lint 0 errors。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；非生产PKI或独立防回滚证明。 |

| provider-grant-floor-witness-time-authority-policy-history-remote-witness-mtls-http-gateway-v1.csv | Remote Witness持久化mTLS HTTP Gateway集成测试矩阵 / ASSET-000128 | 项目原创本地HTTPS集成测试场景 | 2026-12-01 | 真实本地TLS握手、SQLite Durable Trust Registry动态身份授权与HTTP v1服务端路由；非生产Gateway | CH17 / Round125-TAI-20 / KNOW-000064 | TAIMHG-001～TAIMHG-012共12项场景由18项Gateway专项测试覆盖，通过Knowledge Quality Run 46623958320；全库1400 tests/40 skipped、CH12 143/143、结构/数据质量0 errors/5 warnings、strict lint 0 errors、CH17离线30/30。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。 |
| provider-grant-floor-witness-external-trust-registry-snapshot-v1.csv | External Witness Trust Registry持久化与签名snapshot同步矩阵 / ASSET-000129 | 项目原创本地合成测试场景 | 2026-12-01 | Witness Ed25519 signer public-key Registry、双签轮换、签名snapshot复制及Anchor revision同步；非生产独立信任服务 | CH17 / Round126-TAI-21 / KNOW-000065 | ETTR-001～ETTR-014覆盖持久化、CAS、双签/撤销、audit integrity、publisher pin、snapshot anti-rollback/fork/prefix及Anchor同步；18项测试方法通过Knowledge Quality Run 46646825304；全库1418 tests/40 skipped，CH12 143/143，strict lint 0 errors。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。 |
| provider-grant-floor-witness-root-continuity-quorum-v1.csv | Root Continuity 3-of-5 Quorum Certificate与域外高水位验证矩阵 / ASSET-000130 | 项目原创本地合成测试场景 | 2026-12-01 | Root/Continuity位置证明、成员Ed25519单签日志、3-of-5证书和外部高水位验证；非生产共识 | CH17 / Round127-TAI-22 / KNOW-000066 | ETQ-001～ETQ-016共16项通过Knowledge Quality Run 46650290707 / test head b42fd90125dffffa519354cd6de09b0af0109182；全库1434 tests/40 skipped，CH12 143/143，结构/数据质量0 errors/5 warnings，strict lint 0 errors，CH17离线30/30。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。 |
| provider-grant-floor-witness-root-of-roots-service-v1.csv | Root-of-Roots外部单调高水位服务接口与签名回执矩阵 / ASSET-000131 | 项目原创本地合成协议场景 | 2026-12-01 | Round127 quorum checkpoint承接、外部高水位CAS、Ed25519 nonce-bound service receipt、request-id恢复与外部floor反回滚验证；非生产服务 | CH17 / Round128-TAI-23 / KNOW-000067 | ETRO-001～ETRO-019共19项通过Knowledge Quality Run 46655512524 / test head 294b6179988bd712e238d498bbef6af0e4e6eef4；全库1453 tests/40 skipped，CH12 143/143，结构/数据质量0 errors/5 warnings，strict lint 0 errors，CH17离线30/30。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；InMemory fake不是remote consensus或独立故障域。 |
| provider-grant-floor-witness-root-of-roots-mtls-http-v1.csv | Root-of-Roots mTLS HTTPS Transport Adapter测试矩阵 / ASSET-000132 | 项目原创本地loopback TLS集成测试场景 | 2026-12-01 | Root-of-Roots四操作HTTP/1.1 mTLS传输、SQLite证书注册表动态授权、strict request routing、unknown outcome GetRequest恢复与错误映射；非生产部署 | CH17 / Round129-TAI-24 / KNOW-000068 | ETRM-001～ETRM-015共15项通过Knowledge Quality Run 46659881443 / test head 393bf2cab0548c4cd36ceb41d26e1feebb007a89；全库1468 tests/40 skipped，CH12 143/143，结构/数据质量0 errors/5 warnings，strict lint 0 errors，CH17离线30/30。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；临时CA/leaf、SQLite注册表和service test double不是生产独立故障域。 |
| provider-grant-floor-witness-root-of-roots-sqlite-v1.csv | Root-of-Roots SQLite持久化服务专项验收矩阵 / ASSET-000133 | 项目原创本地合成测试场景 | 2026-12-01 | 单机SQLite事务持久化、重启恢复、CAS、完整性检查和mTLS Gateway集成测试；非生产独立防回滚服务 | CH17 / Round130-TAI-25 / KNOW-000069 | ETROS-001～ETROS-019全部通过Knowledge Quality Run 46665910561 / test head 087c49bc3fc079391ed7f371a86e59ccf892dc8f；全库1503 tests/41 skipped，CH12数值资源Job成功，结构/数据质量0 errors/5 warnings，strict lint 0 errors，CH17离线30/30。仅LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；共同快照回滚仍依赖带外external floor。 |
| provider-grant-floor-witness-external-floor-authority-v1.csv | Root-of-Roots External Floor Authority协议验收矩阵 / ASSET-000134 | 项目原创协议设计与测试规划 | 2026-12-01 | External Floor Authority bootstrap、双trust pin、来源receipt验签、CAS、幂等恢复、floor catch-up及共同回滚边界；LOCAL_SYNTHETIC_TEST_PASS | CH17 / Round131-TAI-26 / KNOW-000070 | ETFA-001～ETFA-022共22项逐项自动化测试映射全部通过Knowledge Quality Run 46674403460 / head 6a8b197f3a8570b2e01451f2378b2e7e45c058d3；Authority专项27项；全库1559 tests/41 skipped，CH12数值Job成功，知识质量0 errors/5 warnings，strict lint 0 errors，CH17离线30/30。LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；Authority为local-only SQLite参考实现，不构成独立故障域。 |
| provider-grant-floor-witness-external-trust-pin-bundle-v1.csv | Offline Trust Root与双服务TrustPinBundle验收矩阵 / ASSET-000135 | 项目原创本地合成测试场景 | 2026-12-01 | OTR bootstrap阈值签名、双service pin、正常key轮换、紧急撤销、root-set双阈值迁移、trusted UTC与SQLite事件registry；非生产PKI/独立故障域认证 | CH17 / Round132-TAI-27 / KNOW-000071 | ETTB-001～ETTB-022共22项全部逐项测试映射通过Knowledge Quality Run 46682301487 / head 24348192afdfa1d4f0b959996b798030105efdc8；42项专项测试；全库1601 tests/41 skipped；CH12成功，质量0 errors/5 warnings，strict lint 0 errors，CH17离线30/30。LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；OTR quorum与唯一bootstrap pin共同回滚仍需更高层恢复根。 |
| provider-grant-floor-witness-trust-pin-runtime-v1.csv | TrustPinBundle运行时双服务pin原子消费验收矩阵 / ASSET-000136 | 项目原创本地合成测试场景 | 2026-12-02 | Registry单事务获取Root/Authority双pin、强类型转换、metadata/fingerprint/scope/expiry验证、rotation/revocation、restart/tamper及并发CAS/read；非生产PKI/独立故障域认证 | CH17 / Round133-TAI-28 / KNOW-000072 | ETRC-001～ETRC-018共18项逐项映射全部通过Knowledge Quality Run 46885637763 / head 40b5fd1e57094d77f84a18aa38b063a00f3e79e1；18项独立runtime测试；全库1619 tests/41 skipped，CH12成功，质量0 errors/5 warnings，strict lint 0 errors，CH17离线30/30。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；底层为local-only SQLite。 |
| provider-grant-floor-witness-trust-runtime-guard-v1.csv | TrustPinBundle运行时operation context有效期门禁矩阵 / ASSET-000137 | 项目原创协议设计与测试规划 | 2026-12-02 | raw coordinator不暴露、显式trusted UTC、过期前置拒绝、零side-effect与rotation captured pair保护；当前未实现 | CH17 / Round134-TAI-29 / KNOW-000073 | ETRG-001～ETRG-018共18项计划场景；当前均NOT_RUN，代码未实现，非生产安全边界或PKI认证。 |
| provider-grant-floor-witness-trust-runtime-guard-v1.csv | TrustPinBundle运行时operation context有效期门禁矩阵 / ASSET-000137 | 项目原创本地合成测试场景 | 2026-12-02 | raw coordinator不暴露、advance/recover/catch-up显式trusted UTC、过期前置拒绝、零side-effect和captured pair保护；Python API级误用防护，非恶意代码隔离 | CH17 / Round134-TAI-29 / KNOW-000073 | ETRG-001～ETRG-018共18项逐项测试映射通过Knowledge Quality Run 46888013779 / head 8f6ec3a04c3568f31b6dc46ac49574d8c9c9fe6b；1625 tests/41 skipped，CH12 success，质量0 errors/5 warnings，strict lint 0 errors，CH17离线30/30。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；trusted UTC仍需独立来源。 |
| provider-grant-floor-witness-trusted-time-evidence-v1.csv | Runtime TrustPinBundle可信时间证据验收矩阵 / ASSET-000138 | 项目原创本地合成测试场景 | 2026-12-02 | Trusted Time Authority pin、fresh challenge、nonce/request/scope/audience、Ed25519、Base64、canonical UTC、TTL、replay/sequence与Runtime guard集成；非生产时间源认证 | CH17 / Round135-TAI-30 / KNOW-000074 | ETTA-001～ETTA-020共20项逐项测试映射通过Knowledge Quality Run 46894746608 / head 630b71ed790e4d8e4de057f6dff9235fcd117895；协议测试20项、Runtime Context测试25项；全库1646 tests/41 skipped，CH12 success，质量0 errors/5 warnings，strict lint 0 errors，CH17离线30/30。LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；真实time source物理正确性与独立时间根未验证。 |
| provider-grant-floor-witness-trusted-time-issuer-v1.csv | Trusted Time Evidence持久化Issuer与mTLS Provider验收矩阵 / ASSET-000139 | 项目原创本地合成场景 | 2026-12-02 | TrustedUtcSource注入、SQLite持久sequence、challenge/request/nonce幂等、mTLS证书指纹授权、scope/audience、TLS验证及Runtime零副作用 | CH17 / Round136-TAI-31 / KNOW-000075 | ETTI-001～ETTI-020共20项逐项测试映射通过Knowledge Quality Run 46902174636 / head 0ad5ad0628b9a75eaad4974fbc4ccdaa287b6403；Issuer专项21项、mTLS/Runtime专项14项；全库1681 tests/41 skipped，CH12成功，结构0 errors/5 warnings，strict lint 0 errors，CH17离线30/30。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；local-only参考服务，不构成生产时间根/独立故障域认证。 |
| provider-grant-floor-witness-trusted-utc-source-attestation-v1.csv | TrustedUtcSource独立签名证据与Source Sequence验收矩阵 / ASSET-000140 | 项目原创本地合成测试场景 | 2026-12-02 | source trust pin、challenge-bound Ed25519 attestation、source sequence high-water、Issuer v2/schema fail-closed及mTLS Runtime兼容测试；非生产可信UTC认证 | CH17 / Round137-TAI-32 / KNOW-000076 | ETSA-001～ETSA-020全部逐项测试映射通过Knowledge Quality Run 46909624193 / head d695edafb1b2c0326652efbba9a2881b671e4e24；57项专项测试方法；全库1703 tests/41 skipped；CH12成功；结构0 errors/5 warnings；strict lint 0 errors；CH17离线30/30。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不证明source物理时钟真实或独立时间故障域。 |

| provider-grant-floor-witness-trusted-utc-source-sequence-witness-v1.csv | TrustedUtcSource序列外部Checkpoint Witness验收矩阵 / ASSET-000141 | 项目原创本地合成测试场景 | 2026-12-02 | explicit genesis bootstrap、Issuer/source双链checkpoint、Witness独立sequence/CAS、exact replay、unknown outcome recovery、single pending event和common snapshot rollback；非生产独立故障域证明 | CH17 / Round138-TAI-33 / KNOW-000077 | ETSW-001～ETSW-018全部逐项测试映射通过Knowledge Quality Run 46917820298 / head 83ec967c10e74d7b5627f58fe8fa49c9280117b9；22项专项测试方法；全库1725 tests/41 skipped；CH12成功；结构0 errors/5 warnings；strict lint 0 errors；CH17离线30/30。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不证明远端Witness独立故障域或生产anti-rollback。 |

| provider-grant-floor-witness-trusted-utc-source-sequence-witness-service-v1.csv | TrustedUtcSource序列Witness持久化与mTLS远程服务验收矩阵 / ASSET-000142 | 项目原创本地合成测试场景 | 2026-12-02 | durable SQLite、append-only witness chain、BEGIN IMMEDIATE CAS、mTLS namespace/operation auth、Ed25519 nonce-bound receipt和remote Anchored Issuer；非生产独立故障域认证 | CH17 / Round139-TAI-34 / KNOW-000078 | ETSR-001～ETSR-020全部逐项测试映射通过Knowledge Quality Run 46922825096 / head f3d8b74ca605236544705f147db80b63725c138f；37项专项测试方法；全库1762 tests/41 skipped；CH12成功；结构0 errors/5 warnings；strict lint 0 errors；CH17离线30/30。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不证明生产独立故障域或Witness自身anti-rollback。 |
| provider-grant-floor-witness-recovery-root-mtls-v1.csv | Recovery Root远程mTLS服务与HTTPS适配器验收矩阵 / ASSET-000144 | 项目原创loopback mTLS合成场景 | 2026-12-03 | Root/Witness/namespace/operation授权、POST-only canonical JSON、带外Ed25519 Root pin、显式签署Witness ID的nonce-bound receipt、远程Root bootstrap/advance和Round140 anchored wrapper集成；非生产独立故障域证明 | CH17 / Round141-TAI-36 / KNOW-000080 | ERRM-001～ERRM-018共18项场景，12项专项测试方法全部通过Knowledge Quality Run 47028924629 / head b12700316f632464c633ae40b1eb3c6c45bb7bc7；全库1797 tests / 41 skipped，两个必需Job success，strict lint 0 errors，CH17离线30/30。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不证明真实生产PKI或独立故障域。Loopback临时CA、软件签名key与SQLite reference adapter不证明生产PKI/HSM/KMS/WORM、跨主机共识或独立管理员/存储/备份故障域。 |

| provider-grant-floor-witness-recovery-root-backup-v1.csv | Recovery Root签名备份与只读恢复验证场景矩阵 / ASSET-000145 | 项目原创本地合成场景 | 2026-12-03 | SQLite一致性快照、独立OTR Ed25519 Manifest、Manifest链与域外exact digest pin、Root签名链/namespace双层high-water只读重验；非生产WORM/加密/OTR custody证明 | CH17 / Round141-TAI-36 Phase B2 / KNOW-000081 | ERRB-001～ERRB-020共20项，逐项测试映射由21项专项测试方法覆盖，通过Knowledge Quality Run 47029828453 / head 88b46a7bac6bdb3f87c88d33f6f2ed584369c3db；全库1818 tests / 41 skipped，两个必需Job success，strict lint 0 errors，CH17离线30/30。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。工具不加密、不提供WORM/对象锁、不执行restore；OTR离线custody/双人审批和独立故障域仍需外部生产证据。 |

| provider-grant-floor-witness-recovery-root-otr-approval-v1.csv | Recovery Root备份OTR多方审批声明与签名验证矩阵 / ASSET-000146 | 项目原创本地合成场景 | 2026-12-03 | 复用TrustRootPinSet进行OTR阈值签名、策略/Root Set pin、approval sequence/predecessor、Manifest/snapshot/namespace high-water绑定、requester/approver分离与trusted UTC验证；BACKUP_ARCHIVE不是restore授权 | CH17 / Round142-TAI-37 Phase C1 / KNOW-000082 | OTRA-001～OTRA-027共27项逐项测试映射通过Knowledge Quality Run 47035664045 / head 77eb79e72368aaccbd31b01ded28163f25410714；27项专项测试方法全部通过；全库1845 tests / 41 skipped，CH12 success，fixture 0 errors / 5 warnings，strict lint 0 errors，CH17离线30/30。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不证明生产OTR离线custody、人员身份认证、持久审批账本、HSM/KMS/WORM或独立故障域。 |

| provider-grant-floor-witness-recovery-root-hsm-kms-signer-v1.csv | Recovery Root HSM/KMS不可导出Ed25519签名Provider接口验收矩阵 / ASSET-000147 | 项目原创本地合成协议场景 | 2026-12-03 | provider-neutral metadata/sign、独立key attestation、外部key pin、key epoch、签名响应本地验签、Provider unavailable/unknown outcome及无软件fallback；不证明真实HSM/KMS | CH17 / Round143-TAI-38 Phase C2 / KNOW-000083 | HKMS-001～HKMS-037全部逐项映射37项专项测试方法，通过Knowledge Quality Run 47049476930 / head 331fef56ee3aa0adafb736edc390ab136576f37d；全库1882 tests / 41 skipped，CH12 success，fixture 0 errors / 5 warnings，strict lint 0 errors，CH17离线30/30。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不证明真实硬件不可导出或当前Root/Manifest签名调用链已集成。 |

| provider-grant-floor-witness-recovery-root-hsm-kms-integration-v1.csv | Recovery Root在线HSM/KMS签名调用链集成验收矩阵 / ASSET-000148 | 项目原创本地合成协议场景 | 2026-12-03 | 原创，可在项目内使用 | Root append-only record与mTLS receipt provider签名、固定公钥重验、trusted UTC注入、provider故障/事务回滚/无软件fallback；不证明真实HSM/KMS | CH17 / Round144-TAI-39 Phase C3 / KNOW-000084 | RHKI-001～RHKI-010共10项场景，4项新增Root-HSM集成测试及既有软件key回归映射；CI_PENDING；LOCAL_SYNTHETIC_TEST / NOT_PRODUCTION_VALIDATION。无真实Provider、持久operation journal或生产独立故障域。 |

| provider-grant-floor-witness-recovery-root-hsm-kms-operation-journal-v1.csv | Recovery Root HSM/KMS签名操作journal与unknown-outcome恢复矩阵 / ASSET-000149 | 项目原创本地合成协议场景 | 2026-12-03 | 稳定operation ID、签名意图持久化、Provider状态查询、unknown-outcome/rearm、Root写锁外签名、Root提交重放和receipt nonce重放 | CH17 / Round145-TAI-40 Phase C4 / KNOW-000085 | RHOJ-001～RHOJ-012共12项映射9项新增集成测试方法及既有Root signer回归；Knowledge Quality Run 47061735380 / tested head 50de023cb7688258d43749326ef6684722fd56c1 completed/success；全库1895 tests / 41 skipped，两个必需Job success，fixture 0 errors / 5 warnings，CH17离线30/30，strict lint 0 errors。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。本地SQLite journal和Synthetic Provider不证明生产幂等、强一致查询或独立故障域。 |

| provider-grant-floor-witness-recovery-root-hsm-kms-operation-lookup-contract-v1.csv | Recovery Root HSM/KMS Provider Operation Lookup资格合同与状态响应绑定矩阵 / ASSET-000150 | 项目原创本地合成协议场景 | 2026-12-03 | Provider/account/lookup合同pin、持久operation-ID幂等、LINEARIZABLE终态NOT_FOUND、retention关系、状态响应上下文绑定、journal schema v2合同固定及v1 fail-closed | CH17 / Round146-TAI-41 Phase D1 / KNOW-000086 | ROLC-001～ROLC-010共10项场景映射8项新增专项测试方法和Round145签名查询回归；Knowledge Quality Run 47063874149 / tested head 428752d7d3ce75b4a4c81229f4822c4477fb2a96 completed/success；全库1903 tests / 41 skipped，两个必需Job成功，fixture 0 errors / 5 warnings，CH17离线30/30，strict lint 0 errors。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。当前不证明真实Provider API认证/一致性或生产HSM/KMS。 |

| provider-grant-floor-witness-recovery-root-hsm-kms-operation-status-proof-v1.csv | Recovery Root HSM/KMS Provider Operation Status签名证明与Nonce防重放矩阵 / ASSET-000151 | 项目原创本地合成协议场景 | 2026-12-03 | 独立Status Authority Pin、256-bit per-query nonce、canonical Ed25519 proof、proof上下文/时效/结果摘要绑定、journal schema v3 append-only proof records及v1/v2 fail-closed | CH17 / Round147-TAI-42 Phase D2 / KNOW-000087 | RSP-001～RSP-012共12项场景映射8项新增专项测试方法；Knowledge Quality Run 47069051898 / tested head fc4845b8bec85d4143c8ab5c3548be4d1f5bea2e completed/success；全库1911 tests / 41 skipped，两个必需Job成功，fixture 0 errors / 5 warnings，CH17离线30/30，strict lint 0 errors。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。Synthetic Provider不证明真实Status Authority密钥保护或Provider后端状态真实性。 |
