# 核心实体登记表

本文件是全库实体类型与ID前缀的权威目录。每个实际实体只有一个主记录，跨章节通过稳定ID和关系记录引用。模型说明见KNOWLEDGE-MODEL.md，机器可读定义见data-model目录。

## 1. 受控实体类型

| 实体类型 | ID前缀 | 主归属章节 | 定义/身份边界 |
|---|---|---|---|
| 知识条目 | KNOW | 所有章节 | 可独立引用的知识主题或技术条目；正式正文以KNOW-六位ID登记，attributes记录document_path、article_version、reviewed_on和content_scope。模板中的KNOW-000001只是格式示例，不代表真实知识条目。 |
| 术语 | TERM | 01 | 术语、缩写、同义词或术语定义记录。 |
| 机床类型 | MTYPE | 02 | 按加工方法、结构、用途或轴数定义的机床分类实体。 |
| 整机型号 | MACHINE | 02/22 | 厂商定义的数控机床产品型号或系列；不代表某一台实物设备。 |
| 机床实物实例 | MINST | 16/17/18/22 | 具有序列号、资产号或项目标识的一台具体物理机床实例。 |
| 组织/厂商 | VENDOR | 19 | 制造商、供应商、经销商、集成商或服务组织；组织角色用属性区分。 |
| 品牌 | BRAND | 19 | 产品品牌身份，与拥有品牌的法人组织分开管理。 |
| 部件/系统产品 | PRODUCT | 19 | CNC控制器、驱动器、电机、主轴、轴承、导轨、刀具等商品化产品型号。 |
| 子系统 | SUBSYS | 03/06-11 | 整机中的功能或物理子系统，如主轴单元、进给轴、电气柜、润滑系统。 |
| 零部件 | PART | 04 | 具有物料号、图号、规格或可独立管理的物理零件/装配件。 |
| 材料 | MAT | 04 | 材料牌号、材料规范或特定材料状态记录。 |
| 工艺/过程 | PROCESS | 04/13/16 | 零件制造、热处理、表面处理、切削加工或工艺过程。 |
| 刀具/工具 | TOOL | 05 | 切削刀具、刀柄、刀具组件或专用维修工具。 |
| 工装夹具 | FIXTURE | 05 | 用于工件定位、夹紧、支承或检测的工装实体。 |
| 软件/固件 | SOFTWARE | 07-11/21 | CNC软件、PLC程序包、嵌入式OS、驱动、固件或应用软件及其版本。 |
| 算法 | ALGO | 11/12/21 | 可描述输入、输出、假设和验证方法的控制或加工算法。 |
| 通信协议 | PROTO | 10/21 | 现场总线、工业以太网、上层互操作或数据通信协议。 |
| 接口 | INTERFACE | 06-11/21 | 电气、机械、通信、软件或人机接口及其规范/实现。 |
| 信号/变量 | SIGNAL | 06-11 | I/O点、总线过程数据、状态量、控制信号或数据变量定义。 |
| 参数 | PARAM | 07-12 | CNC、PLC、驱动、OS或算法中的可配置参数定义。 |
| 性能指标 | METRIC | 12/14 | 精度、效率、刚度、动态响应、可靠性等指标的定义和评价口径。 |
| 标准/法规 | STD | 15 | 标准、法规、规范或强制性技术要求的元数据记录。 |
| 测试方法 | TEST | 14/15 | 测试、测量、校准、验收或验证方法定义。 |
| 测量/验证记录 | MEAS | 14/18/22 | 具体设备、条件、时间和方法下得到的测量或测试结果。 |
| 物料清单 | BOM | 20 | 特定机型、配置或版本的整机、子系统或备件物料清单。 |
| 文档记录 | DOC | 20 | 手册、规格书、图纸、技术报告、工艺卡或标准等文档的元数据记录。 |
| 资源文件 | ASSET | 对应主归属章节 | 仓库中实际归档的图片、动图、图纸、PDF、Office文档、CSV及其他附件。 |
| 作业程序 | PROC | 16/17/18 | 安装、调试、操作、保养、维修、校准或检查的程序/指导。 |
| 故障模式 | FAULT | 18 | 可复用的故障现象、失效模式或根因分类记录。 |
| 报警/诊断码 | ALARM | 07/08/10/18 | 厂商或控制系统定义的报警、诊断代码及其版本语义。 |
| 工程案例 | CASE | 22 | 有明确对象、条件、证据、处理过程和结论的工程案例。 |
| 应用场景 | APP | 13/21/22 | 数控机床加工、生产管理、联网或智能化的具体应用场景。 |

| 主轴单元专题术语 | TERM-000050～TERM-000054 | CH01 | 主定义归CH01术语表；CH03使用时通过related_chapters和关系索引引用。 |

## 2. ID分配规则

- 格式：PREFIX加六位十进制序号，例如PART-000123。
- 同一前缀独立递增；分配前检索本登记表和所有实体记录，确保唯一。
- ID不得包含名称、厂商、型号、年份、状态或章节路径等可变信息。
- 一经分配永久保留，不因改名、停产、迁章、合并或删除页面而复用。
- 重复记录合并时保留旧ID，并将生命周期状态设为merged，记录主记录跳转目标。
- 尚未核实的记录可设为candidate，但不得把候选属性或关系当作已确认事实。
- 关系记录独立使用REL-000001序号；来源记录使用SRC-000001序号。REL和SRC是辅助记录命名空间，不属于实体类型枚举，也不能作为entity_id。
- 文档示例ID仅用于说明格式，不代表已登记真实产品。

## 3. 关键实体边界

### 3.1 整机型号与实物实例

- MACHINE记录厂商定义的机床型号/产品系列及其公开规格，不代表单台实物机床。
- MINST记录有实际交付、安装、调试、维护或故障历史的具体机床实例。
- MTYPE记录抽象机床类型。不得把机床类型、产品型号和实物机床混为同一记录。

### 3.2 组织、品牌与产品

- VENDOR表示组织实体；制造商、供应商、经销商、集成商和服务商是组织角色属性。
- BRAND表示品牌身份，可与拥有/运营品牌的法人组织建立关系。
- MACHINE和PRODUCT表示产品型号；整机型号与通用部件/系统产品分开管理。
- 同一法人在多个业务角色下仍是同一VENDOR实体。

### 3.3 文档来源与文件资源

- SRC记录发布主体、标题、版本、日期、链接、定位信息和权利状态。
- DOC记录技术文档本身的元数据，例如手册编号、版本和适用型号。
- ASSET记录仓库中实际归档的文件及相对路径、校验值和许可状态。
- 外部文档可以有DOC/SRC记录但没有本地ASSET；保存文件也不代表自动拥有公开分发权。

## 4. 通用字段

通用实体字段遵循data-model/entity.schema.json：

- 标识与名称：entity_id、entity_type、canonical_name、english_name、aliases。
- 定义与分类：description、primary_chapter、related_chapters、classification_path、tags。
- 生命周期与核验：lifecycle_status、verification_status、created_at、updated_at、verified_at、valid_from、valid_to。
- 溯源：source_ids、notes。
- 类型专属字段：attributes对象；字段语义、单位、允许值、适用条件和来源由所属章节数据字典定义。

## 5. 常见类型的扩展字段建议

| 类型 | 建议attributes字段（按适用情况取用） |
|---|---|
| MACHINE | manufacturer_id、brand_id、machine_type_id、model_code、series、axis_configuration、controller_product_ids、configuration_options、published_specs |
| MINST | machine_model_id、serial_number_or_asset_ref、commissioning_date、site_ref、configuration_snapshot、maintenance_status；敏感字段受权限控制 |
| VENDOR | legal_name、registered_country、website、organization_roles、parent_organization_id、official_contact_page |
| BRAND | brand_name、owner_vendor_id、brand_scope、validity_period |
| PRODUCT | manufacturer_id、brand_id、model_code、product_family、hardware_revision、firmware_versions、key_specs、interfaces |
| SUBSYS | subsystem_type、parent_machine_or_subsystem_id、function、interfaces、operating_conditions |
| PART | part_number、drawing_number、revision、quantity_unit、installation_location、function、material_id、manufacturer_id、supplier_ids、replacement_models |
| MAT | standard_system、grade、material_condition、heat_treatment、chemical_composition、mechanical_properties、physical_properties、test_conditions |
| PROCESS | process_category、input_material_or_part、process_steps、process_window、equipment、quality_checks |
| SOFTWARE | vendor_id、product_name、version、build、supported_platforms、dependencies、license、release_date |
| PROTO | issuing_organization、specification_version、communication_layers、topologies、timing_characteristics、conformance_profiles |
| PARAM | parameter_name、unit、data_type、range、default_value、applicability、software_or_drive_version |
| METRIC | definition、unit、measurement_method_id、test_conditions、acceptance_criteria、uncertainty |
| STD | standard_number、title、issuing_body、edition、publication_date、status、scope、official_catalog_url |
| TEST | method、equipment、procedure、environmental_conditions、calculation_method、uncertainty |
| MEAS | subject_entity_id、metric_id、value、unit、method_id、test_conditions、measured_at、operator_or_lab_role |
| BOM | bom_type、parent_entity_id、revision、configuration、effective_from、line_items |
| DOC | document_number、title、revision、language、document_type、applicable_models、publisher、rights_status、official_url |
| ASSET | file_path、file_name、media_type、mime_type、sha256、file_size、source_id、license_status、chapter_owner |
| FAULT | symptom、failure_mode、affected_subsystems、possible_causes、diagnostic_evidence、severity、occurrence_conditions |
| ALARM | alarm_code、controller_vendor、controller_family、software_version、message、possible_triggers、reset_conditions |
| CASE | case_context、machine_id、configuration、symptom、evidence、analysis、action_taken、verification_result |
| PROC | procedure_type、applicability、prerequisites、hazards、required_tools、steps_reference、verification_points |

扩展字段是建议字段而非全部强制字段。正式录入时应由对应章节定义字段语义和校验规则，不得只因字段存在就填入猜测值。

## 6. 登记与变更流程

1. 检索规范名称、英文名称、别名、型号、图号和制造商，排查已有记录。
2. 确认实体边界及类型，区分类型、型号、产品、实例、组织、品牌、文档和文件。
3. 分配ID并创建主记录；缺失字段显式留空或标记待核实。
4. 记录来源SRC，并按明确谓词添加REL关系；每条关键关系需有证据。
5. 迁移、合并、停产或改名时更新生命周期和关系，不删除/复用ID。
6. 定期核验厂商、产品、软件版本、标准状态和供应信息。

## 7. 机器可读文件

- entity-types.csv：实体类型、ID前缀、主归属和身份边界。
- relation-types.csv：关系谓词、方向和语义约束。
- entity.schema.json：实体JSON Schema。
- relationship.schema.json：关系JSON Schema。
- source.schema.json：来源记录JSON Schema。

- `KNOW-000017` — 数控机床材料数据库：标准体系、牌号与性能数据规则（CH04）。

- `KNOW-000018` — 双驱龙门轴的 MIMO 耦合同步控制与鲁棒性评估（CH12）。
- `KNOW-000019` — 双驱龙门轴的横梁模态、变位置负载与离散延迟鲁棒性（CH12）。

- KNOW-000020 — 龙门连续移动负载时变模型与MIMO多回路disk margin（CH12）。

- KNOW-000020 — 龙门移动负载时变模型与MIMO多回路disk margin（CH12，含电气驱动接口解析扩展）。

- KNOW-000061 — 备件库存备份 Coordinator 真实 etcd v3 Gateway 驱动与三节点集成环境（CH17）。
- ASSET-000092 — Coordinator etcd3gw 驱动与三节点集成正式验证矩阵v1（CH17）。

- KNOW-000062 — Time Authority生产部署架构、Provider准入与信任域治理（CH17）。

- KNOW-000063 — Time Authority TSA证书撤销证据与历史信任验证（CH17，Round111-TAI-05；REV-001～REV-030共30/30类本地合成场景已验收；外部WORM/独立Anchor/HSM/KMS及生产隔离未部署，均为非生产验证）。
- KNOW-000064 — Remote Witness持久化mTLS HTTP Gateway服务端集成参考（CH17，Round125-TAI-20；本地真实TLS握手 + SQLite Durable Trust Registry动态授权；NOT_PRODUCTION_VALIDATION）。
- KNOW-000065 — External Witness Trust Registry持久化与签名快照同步（CH17，Round126-TAI-21；Witness signer key lifecycle与Anchor trust revision同步的本地参考适配器；NOT_PRODUCTION_VALIDATION）。
- KNOW-000066 — Root Continuity 3-of-5 Quorum Certificate与域外高水位验证（CH17，Round127-TAI-22；本地成员投票/签名证书参考模型；LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- KNOW-000067 — Root-of-Roots外部单调高水位服务接口与签名回执（CH17，Round128-TAI-23；Root quorum checkpoint的外层单调序列、nonce-bound签名回执和域外floor本地conformance fake；LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- KNOW-000068 — Root-of-Roots mTLS HTTPS Transport Adapter（CH17，Round129-TAI-24；HTTP/1.1 over TLS四操作服务端/client transport、本地SQLite客户端证书授权与route/resource scope绑定；LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。

- KNOW-000069 — Root-of-Roots SQLite持久化服务参考适配器（CH17，Round130-TAI-25；单机文件型SQLite、事务性CAS、持久化签名receipt、完整链验证和mTLS Gateway集成；LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- ASSET-000133 — Root-of-Roots SQLite持久化服务专项验收矩阵v1（CH17；ETROS-001～ETROS-019共19项本地合成场景；非生产远端共识或独立防回滚证明）。

- KNOW-000070 — Root-of-Roots独立外部高水位托管协议与客户端协调器（CH17，Round131-TAI-26；local-only SQLite参考实现、双trust pin/receipt验证、GetRecord逐条catch-up；LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- ASSET-000134 — Root-of-Roots External Floor Authority协议验收矩阵v1（CH17；ETFA-001～ETFA-022共22项本地合成场景，有逐项自动化测试映射并通过Knowledge Quality Run 46674403460（1559 tests / 41 skipped；Authority专项27项）；非生产独立故障域证明）。

- KNOW-000071 — Offline Trust Root与双服务TrustPinBundle引导、轮换及撤销协议（CH17，Round132-TAI-27；OTR阈值签名、双service pin bundle、normal/emergency rotation、root-set双阈值、可信UTC、双service ID/签名公钥分离、过期active pin fail-closed读取、local-only SQLite registry；LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，42项专项测试通过Run 46682301487）。
- ASSET-000135 — Offline Trust Root与双服务TrustPinBundle验收矩阵v1（CH17；ETTB-001～ETTB-022共22项本地合成场景，42项专项测试有逐项覆盖并通过Knowledge Quality Run 46682301487；非生产PKI/独立故障域证明）。

- KNOW-000072 — TrustPinBundle运行时双服务pin原子消费器（CH17，Round133-TAI-28；同一SQLite snapshot构建Root/Authority typed pin pair和coordinator context；18项专项测试通过，DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- ASSET-000136 — TrustPinBundle运行时双服务pin原子消费验收矩阵v1（CH17；ETRC-001～ETRC-018共18项逐项自动化测试映射通过Knowledge Quality Run 46885637763；非生产独立故障域认证）。

- KNOW-000073 — TrustPinBundle运行时operation context有效期强制门禁（CH17，Round134-TAI-29；计划将可选有效期检查升级为advance/recover/catch-up入口强制guard，当前IN_PROGRESS）。
- ASSET-000137 — TrustPinBundle运行时operation context有效期门禁验收矩阵v1（CH17；ETRG-001～ETRG-018共18项计划场景，当前NOT_RUN）。

- KNOW-000073 — TrustPinBundle运行时operation context有效期强制门禁（CH17，Round134-TAI-29；三个coordinator入口强制trusted UTC与expiry guard，ETRG 18项映射通过，DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- ASSET-000137 — TrustPinBundle运行时operation context有效期门禁验收矩阵v1（CH17；ETRG-001～ETRG-018共18项逐项自动化测试映射通过Knowledge Quality Run 46888013779；非恶意代码隔离/生产PKI认证）。

- KNOW-000074 — Runtime TrustPinBundle的Challenge-Bound签名可信时间证据（CH17，Round135-TAI-30；独立预置time pin、fresh nonce/request/scope/audience证据、Ed25519验证和Runtime guard；20项协议测试与25项Runtime测试通过Knowledge Quality Run 46894746608；LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，非生产可信UTC认证）。
- ASSET-000138 — Runtime TrustPinBundle可信时间证据验收矩阵v1（CH17；ETTA-001～ETTA-020共20项逐项映射自动化测试并通过Knowledge Quality Run 46894746608；非生产独立时间根证明）。

- KNOW-000075 — Trusted Time Evidence持久化Issuer与mTLS HTTPS Provider（CH17，Round136-TAI-31；注入式TrustedUtcSource、SQLite持久sequence、request/nonce幂等、mTLS fingerprint身份授权、Runtime HTTPS集成；35项专项测试通过Knowledge Quality Run 46902174636；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，非生产可信UTC认证）。
- ASSET-000139 — Trusted Time Evidence Issuer与mTLS Provider验收矩阵v1（CH17；ETTI-001～ETTI-020共20项逐项测试映射通过Knowledge Quality Run 46902174636；本地合成参考测试，不代表生产PKI/独立时间根/独立故障域）。

- KNOW-000076 — TrustedUtcSource独立签名证据与持久化Sequence防重放（CH17，Round137-TAI-32；独立source pin、Ed25519 challenge attestation、SQLite source sequence high-water及Round136 Issuer v2集成；57项专项测试方法通过Knowledge Quality Run 46909624193；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，非生产可信UTC认证）。
- ASSET-000140 — TrustedUtcSource独立签名证据与Source Sequence验收矩阵v1（CH17；ETSA-001～ETSA-020共20项本地合成场景，逐项测试映射通过Knowledge Quality Run 46909624193；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，不构成生产时间根证明）。

- KNOW-000077 — TrustedUtcSource序列外部高水位Checkpoint Witness（CH17，Round138-TAI-33；Issuer authenticated checkpoint、独立Witness sequence/CAS、双链前驱绑定和anchored issuer facade；22个Round138专项测试方法通过Knowledge Quality Run 46917820298；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，未部署生产独立Witness）。
- ASSET-000141 — TrustedUtcSource序列外部Checkpoint Witness验收矩阵v1（CH17；ETSW-001～ETSW-018全部逐项测试映射通过Knowledge Quality Run 46917820298；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，不构成生产anti-rollback证明）。

- KNOW-000078 — TrustedUtcSource序列Witness持久化服务与mTLS远程接口（CH17，Round139-TAI-34；SQLite durable append-only store、BEGIN IMMEDIATE CAS、mTLS namespace/operation authorization、out-of-band Ed25519 receipt pin与remote client；37个专项测试方法通过Knowledge Quality Run 46922825096；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，不代表生产独立故障域）。
- ASSET-000142 — TrustedUtcSource序列Witness持久化与mTLS远程服务验收矩阵v1（CH17；ETSR-001～ETSR-020全部逐项测试映射通过Knowledge Quality Run 46922825096；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，不代表生产独立故障域或Witness自身anti-rollback）。


- KNOW-000079 — TrustedUtcSource序列Witness第二层Recovery Root与自身防回滚（CH17，Round140-TAI-35；独立Recovery Root高水位、签名append-only root chain、双层sequence/digest比对、single-pending catch-up及rollback/fork/multi-gap fail-closed；22项Round140专项测试+1项Round137并发Issuer回归全部通过Knowledge Quality Run 47020711249 / head 3e6302a701d17643f863ddc038bb076b1b1a5962；全库1784 tests / 41 skipped；两个必需job success、CH12 success、strict lint 0 errors、CH17离线30/30。DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；本地SQLite参考实现不证明生产独立故障域或Recovery Root自身防回滚）。
- ASSET-000143 — TrustedUtcSource序列Witness Recovery Root自身防回滚验收矩阵v1（CH17；ERRT-001～ERRT-023共23项逐项自动化测试映射全部通过Knowledge Quality Run 47020711249 / head 3e6302a701d17643f863ddc038bb076b1b1a5962）。
- REL-000251 — KNOW-000079采用ASSET-000143进行第二层Recovery Root自身防回滚验证（CH17 / Round140-TAI-35）。
- KNOW-000080 — TrustedUtcSource序列Witness Recovery Root远程mTLS服务与HTTPS适配器（CH17，Round141-TAI-36 Phase B1；Root/Witness/namespace/operation授权、显式绑定Witness ID的nonce-bound Ed25519 receipt、带外Root public-key pin和远程Root read/bootstrap/advance接口；12项专项测试方法通过Knowledge Quality Run 47028924629 / head b12700316f632464c633ae40b1eb3c6c45bb7bc7；全库1797 tests / 41 skipped，两个必需Job success；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION，不代表生产独立故障域）。
- ASSET-000144 — Recovery Root远程mTLS服务与HTTPS适配器验收矩阵v1（CH17；ERRM-001～ERRM-018共18项loopback合成场景，12项专项测试方法逐项映射通过Knowledge Quality Run 47028924629 / head b12700316f632464c633ae40b1eb3c6c45bb7bc7；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- REL-000252 — KNOW-000080采用ASSET-000144进行Recovery Root远程mTLS协议与适配器验证（CH17 / Round141-TAI-36 Phase B1）。

- KNOW-000081 — Recovery Root离线OTR签名备份与只读恢复验证器（CH17，Round141-TAI-36 Phase B2；SQLite Online Backup API快照、独立OTR Ed25519 Manifest、精确Manifest/previous digest和逐namespace双层high-water域外pin、只读内部Root链重验；21项专项测试方法通过Knowledge Quality Run 47029828453 / head 88b46a7bac6bdb3f87c88d33f6f2ed584369c3db；全库1818 tests / 41 skipped，两个必需Job success；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不执行加密/WORM/restore，不代表生产OTR离线保管或独立故障域）。
- ASSET-000145 — Recovery Root签名备份与只读恢复验证场景矩阵v1（CH17；ERRB-001～ERRB-020逐项映射21项专项测试方法并通过Knowledge Quality Run 47029828453 / head 88b46a7bac6bdb3f87c88d33f6f2ed584369c3db；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- REL-000253 — KNOW-000081采用ASSET-000145验证Recovery Root离线签名备份、Manifest完整性与只读恢复门禁（CH17 / Round141-TAI-36 Phase B2）。

- KNOW-000082 — Recovery Root备份OTR多方审批声明与签名验证（CH17，Round142-TAI-37 Phase C1；复用Round132 TrustRootPinSet/OTRMemberPin，为已验证备份绑定Manifest/previous digest、snapshot digest、全namespace high-water、Root identity、policy/root-set digest与approval sequence；固定BACKUP_ARCHIVE用途，restore_authorized=false；27项专项测试方法通过Knowledge Quality Run 47035664045 / head 77eb79e72368aaccbd31b01ded28163f25410714，全库1845 tests / 41 skipped；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不证明真实OTR离线custody/人员身份/审批账本/WORM）。
- ASSET-000146 — Recovery Root备份OTR多方审批验收矩阵v1（CH17；OTRA-001～OTRA-027共27项逐项映射测试全部通过Knowledge Quality Run 47035664045 / head 77eb79e72368aaccbd31b01ded28163f25410714；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- REL-000254 — KNOW-000082复用KNOW-000071的TrustRootPinSet验证KNOW-000081已核验备份的OTR阈值审批（CH17 / Round142-TAI-37 Phase C1；本地合成阈值签名测试通过，不代表生产独立身份/审批域）。

- KNOW-000083 — Recovery Root HSM/KMS不可导出Ed25519签名Provider接口（CH17，Round143-TAI-38 Phase C2；provider-neutral metadata/sign protocol、out-of-band SigningKeyPin与独立AttestationAuthorityPin、签名attestation验证、公钥本地验签、key epoch pin及unknown-outcome no-retry；37项专项测试方法通过Knowledge Quality Run 47049476930 / head 331fef56ee3aa0adafb736edc390ab136576f37d，全库1882 tests / 41 skipped；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不代表真实HSM/KMS或现有Root signer已集成）。
- ASSET-000147 — Recovery Root HSM/KMS签名Provider接口验收矩阵v1（CH17；HKMS-001～HKMS-037共37项逐项映射专项测试全部通过Knowledge Quality Run 47049476930 / head 331fef56ee3aa0adafb736edc390ab136576f37d；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- REL-000255 — KNOW-000083定义供KNOW-000079/KNOW-000080 Recovery Root及签名服务后续接入的不可导出key Provider契约；当前未修改其私钥注入实现（CH17 / Round143-TAI-38 Phase C2）。

- KNOW-000084 — Recovery Root在线HSM/KMS签名调用链集成（CH17，Round144-TAI-39 Phase C3；将Round143不可导出签名Provider接入在线Root record与mTLS receipt；固定公钥重验、显式trusted UTC callback、provider故障fail-closed与事务回滚；4项新增专项测试、RHKI-001～RHKI-010；CI_PENDING / LOCAL_SYNTHETIC_TEST / NOT_PRODUCTION_VALIDATION）。
- ASSET-000148 — Recovery Root在线HSM/KMS签名调用链集成验收矩阵v1（CH17；RHKI-001～RHKI-010共10项场景映射；CI_PENDING / NOT_PRODUCTION_VALIDATION）。
- REL-000256 — KNOW-000084使用ASSET-000148验证Recovery Root在线HSM/KMS签名集成（CH17 / Round144-TAI-39 Phase C3）。
- REL-000257 — KNOW-000084基于KNOW-000083定义的provider-neutral HSM/KMS不可导出签名契约扩展在线Root调用链（CH17 / Round144-TAI-39 Phase C3）。

- KNOW-000085 — Recovery Root HSM/KMS签名操作持久化与未知结果协调（CH17，Round145-TAI-40 Phase C4；使用独立SQLite intent journal，Provider按稳定operation ID查询SUCCEEDED/PENDING/FAILED/NOT_FOUND；Root provider网络调用移出SQLite写事务；response loss和Root commit replay可复用既有签名；RHOJ-001～RHOJ-012，新增9项专项集成测试；Knowledge Quality Run 47061735380 / tested head 50de023cb7688258d43749326ef6684722fd56c1 completed/success；全库1895 tests / 41 skipped，两个必需Job success，fixture 0 errors / 5 warnings，CH17离线30/30，strict lint 0 errors；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不代表真实Provider强一致幂等或生产独立故障域）。
- ASSET-000149 — Recovery Root HSM/KMS签名操作journal与unknown-outcome恢复验收矩阵v1（CH17；RHOJ-001～RHOJ-012共12项场景映射；CI_PENDING / NOT_PRODUCTION_VALIDATION）。
- REL-000258 — KNOW-000085使用ASSET-000149登记Provider签名操作journal与unknown-outcome恢复验收矩阵（CH17 / Round145-TAI-40 Phase C4）。
- REL-000259 — KNOW-000085扩展KNOW-000084在线Recovery Root HSM/KMS签名调用链，增加持久化operation ID和未知结果协调（CH17 / Round145-TAI-40 Phase C4）。

- KNOW-000086 — Recovery Root HSM/KMS Provider Operation Lookup资格合同与状态响应绑定（CH17，Round146-TAI-41 Phase D1；out-of-band ProviderOperationLookupContractPin固定provider/account、persistent operation-ID幂等、consistency model、terminal NOT_FOUND策略及retention；ProviderOperationStatus绑定operation ID、provider/account、contract ID、key ID/version/epoch和message SHA-256；journal schema v2固定contract ID，v1不自动迁移；ROLC-001～ROLC-010，8项新增专项测试；Knowledge Quality Run 47063874149 / tested head 428752d7d3ce75b4a4c81229f4822c4477fb2a96 completed/success；全库1903 tests / 41 skipped，两个必需Job success，fixture 0 errors / 5 warnings，CH17离线30/30，strict lint 0 errors；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；状态对象不是Provider签名证明，真实供应商一致性/幂等/retention尚未验收）。
- ASSET-000150 — Recovery Root HSM/KMS Provider Operation Lookup资格合同与状态响应绑定矩阵v1（CH17；ROLC-001～ROLC-010共10项场景映射8项新增专项测试方法；Knowledge Quality Run 47063874149 / tested head 428752d7d3ce75b4a4c81229f4822c4477fb2a96 completed/success；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- REL-000260 — KNOW-000086使用ASSET-000150登记Provider Operation Lookup资格合同与状态响应绑定验收矩阵（CH17 / Round146-TAI-41 Phase D1）。
- REL-000261 — KNOW-000086基于KNOW-000085扩展Provider状态查询资格pin、响应上下文绑定和journal schema v2合同固定（CH17 / Round146-TAI-41 Phase D1）。

- KNOW-000087 — Recovery Root HSM/KMS Provider Operation Status签名证明与Nonce防重放（CH17，Round147-TAI-42 Phase D2；独立ProviderOperationStatusAuthorityPin、256-bit per-query nonce和canonical JCS Ed25519 status proof；proof绑定provider/account/lookup contract/operation/key epoch/message摘要/status/finality/result signature摘要/有效期；journal schema v3固定Provider与status authority pin并保存append-only proof body/signature，写入入口二次验签，v1/v2不自动迁移；RSP-001～RSP-012，8项新增专项测试；Knowledge Quality Run 47069051898 / tested head fc4845b8bec85d4143c8ab5c3548be4d1f5bea2e completed/success；全库1911 tests / 41 skipped，两个必需Job success，fixture 0 errors / 5 warnings，CH17离线30/30，strict lint 0 errors；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不证明真实状态密钥硬件保护或Provider后端状态真实性）。
- ASSET-000151 — Recovery Root HSM/KMS Provider Operation Status签名证明与Nonce防重放矩阵v1（CH17；RSP-001～RSP-012共12项场景映射8项新增专项测试方法；Knowledge Quality Run 47069051898 / tested head fc4845b8bec85d4143c8ab5c3548be4d1f5bea2e completed/success；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- REL-000262 — KNOW-000087使用ASSET-000151登记Provider Operation Status签名证明与Nonce防重放验收矩阵（CH17 / Round147-TAI-42 Phase D2）。
- REL-000263 — KNOW-000087基于KNOW-000086扩展独立状态签名证明、per-query nonce和journal schema v3证明持久化（CH17 / Round147-TAI-42 Phase D2）。

- KNOW-000088 — Recovery Root HSM/KMS Provider状态Authority密钥生命周期与Nonce共享账本参考实现（CH17，Round148-TAI-43 Phase D3A；新增签名Status Authority PinSet更新链、key version/epoch与fingerprint不可变、ACTIVE/OVERLAP/SUSPENDED/REVOKED单向状态、最大proof有效期覆盖检查、外部checkpoint链核验及SQLite nonce reserve/dispatch/verified/rejected追加账本；SAL-001～SAL-016共16项场景、17项专项测试方法；Knowledge Quality Run 47072911879 / tested head dd92841b5eff188d90b5898e990984fe9bf336bb completed/success；全库1928 tests / 41 skipped，两个必需Job success，fixture 0 errors / 5 warnings，CH17离线30/30，strict lint 0 errors；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；Round147 Adapter/journal schema v3未集成，跨主机共享强一致nonce服务未实现）。
- ASSET-000152 — Recovery Root HSM/KMS Provider状态Authority密钥生命周期与Nonce共享账本矩阵v1（CH17；SAL-001～SAL-016共16项场景映射17项专项测试方法；Knowledge Quality Run 47072911879 / tested head dd92841b5eff188d90b5898e990984fe9bf336bb completed/success；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- REL-000264 — KNOW-000088使用ASSET-000152登记Provider Status Authority生命周期与Nonce账本验收矩阵（CH17 / Round148-TAI-43 Phase D3A）。
- REL-000265 — KNOW-000088基于KNOW-000087扩展签名状态证明的密钥生命周期、外部checkpoint及事务化nonce账本（CH17 / Round148-TAI-43 Phase D3A）。

- KNOW-000089 — Recovery Root HSM/KMS Provider Status Authority生命周期PinSet与Nonce账本端到端集成（CH17，Round148-TAI-43 Phase D3B；Adapter按外部checkpoint刷新并验证Status Authority PinSet，支持ACTIVE/OVERLAP key授权并拒绝SUSPENDED/REVOKED；Operation Journal schema v4固定PinSet genesis digest/Update Signer fingerprint并在proof表记录status key ID/version/epoch与PinSet sequence/digest；Durable Coordinator使用nonce ledger按RESERVED→DISPATCHED→proof durable→VERIFIED排序；v1/v2/v3不自动迁移至v4；SLI-001～SLI-006共6项场景映射6项专项测试；Knowledge Quality Run 47077236247 / tested head 9cca69c90f0e4f8ac19223dbf08f82a8efb73a62 completed/success；全库1934 tests / 41 skipped，两个必需Job success，CH12 success，fixture 0 errors / 5 warnings，CH17离线30/30，strict lint 0 errors；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不证明生产外部checkpoint或多主机共享强一致nonce服务）。
- ASSET-000153 — Recovery Root HSM/KMS Provider Status Authority PinSet与Nonce Coordinator集成矩阵v1（CH17；SLI-001～SLI-006映射6项专项测试；Knowledge Quality Run 47077236247 / tested head 9cca69c90f0e4f8ac19223dbf08f82a8efb73a62 completed/success；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- REL-000266 — KNOW-000089使用ASSET-000153登记Provider Status Authority PinSet与Nonce Coordinator集成矩阵（CH17 / Round148-TAI-43 Phase D3B）。
- REL-000267 — KNOW-000089基于KNOW-000088将D3A生命周期PinSet与nonce账本参考组件接入Round147 Adapter、Journal schema v4及Coordinator（CH17 / Round148-TAI-43 Phase D3B）。

- KNOW-000090 — Recovery Root HSM/KMS Provider Status Proof归档与PinSet历史导出/恢复参考实现（CH17，Round148-TAI-43 Phase D3C；新增PinSet history export、独立Trust Anchor校验、external checkpoint约束下的空库restore；Operation Journal schema v5只读proof inventory和verified_at_utc；独立Ed25519签名manifest链、proof/nonce/PinSet history校验；新增FileSystemImmutableStatusProofArchiveStore本地持久content-addressed参考实现，支持create-only、0600对象/0700目录、fsync/read-back、SHA-256篡改检测和新实例重开归档链验证；PHR/PPA/JRN/FS矩阵22项场景映射22项专项测试方法；Knowledge Quality Run 47084936051 / tested head 34e4cc21f8c48193874c230fb9f8e2b7fadd15fd completed/success；全库1956 tests / 41 skipped，两个必需Job success，fixture 0 errors / 5 warnings，CH17离线30/30，strict lint 0 errors；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；不代表WORM/Object Lock、rollback resistance、外部archive head服务或生产灾备）。
- ASSET-000154 — Recovery Root HSM/KMS Provider Status Proof归档与PinSet历史恢复验收矩阵v1（CH17；PHR-001～005、PPA-001～012、JRN-001～003、FS-001～002共22项场景映射22项专项测试方法；Knowledge Quality Run 47084936051 / tested head 34e4cc21f8c48193874c230fb9f8e2b7fadd15fd completed/success；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- REL-000268 — KNOW-000090使用ASSET-000154登记Provider Status Proof归档与PinSet恢复矩阵（CH17 / Round148-TAI-43 Phase D3C）。
- REL-000269 — KNOW-000090基于KNOW-000089扩展PinSet历史恢复、schema v5签名proof归档和本地持久Filesystem Store重开复验（CH17 / Round148-TAI-43 Phase D3C）。

- KNOW-000091 — Recovery Root HSM/KMS Provider Status Proof Archive Head Authority协议与本地SQLite参考实现（CH17，Round148-TAI-43 Phase D3D-A；新增StatusProofArchiveHeadWitness transport-neutral API、固定服务及Provider/account/authority/lookup contract/archive_id scope、Ed25519 nonce-bound receipt、generation+1 CAS、durable request ID幂等、GetRequest unknown-outcome恢复、签名GetAudit/GetTrustStatus、audit/head一致性检测及Verifier-first发布Coordinator；D3C VerificationReport增加previous_head用于直接前驱比较；WHA-001～WHA-018共18项场景映射16项专项测试方法；Knowledge Quality Run 47114916898 / head b6652ea449b6aa5fa368175f1aa394bea5afe359 completed/success，1972 tests / 41 skipped，CH12 success，fixture 0 errors / 5 warnings，离线30/30，strict lint 0 errors；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；SQLite仅单机reference，不是生产LINEARIZABLE服务/quorum/WORM/anti-rollback）。
- ASSET-000155 — Provider Status Proof Archive外部Head Authority验收矩阵v1（CH17；WHA-001～WHA-018共18项场景映射16项专项测试方法；Knowledge Quality Run 47114916898 completed/success；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- REL-000270 — KNOW-000091使用ASSET-000155登记Archive Head Authority验收矩阵（CH17 / Round148-TAI-43 Phase D3D-A）。
- REL-000271 — KNOW-000091基于KNOW-000090扩展Provider Status Proof manifest归档的scoped external-head发布协议与本地单机参考Witness（CH17 / Round148-TAI-43 Phase D3D-A）。

- KNOW-000092 — Recovery Root HSM/KMS Provider Status Proof Archive独立Quorum Checkpoint参考实现（CH17，Round148-TAI-43 Phase D3D-B1；新增ArchiveHeadCheckpoint typed schema、独立5成员/3票archive quorum membership、domain-separated Ed25519 vote/certificate、D3C verifier-derived checkpoint factory及SQLite单成员持久投票账本；BQF-001～BQF-018共18项场景映射18项专项测试方法；Knowledge Quality Run 47122990774 / tested head db1faa4d362010d8c03ff3799397a8feddb16bd5 completed/success；全库1990 tests / 41 skipped，两个必需Job success，CH12 success，fixture 0 errors / 5 warnings，离线30/30，strict lint 0 errors；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION；Root-of-Roots typed record v2、Archive External Floor Authority和端到端Coordinator尚未实现）。
- ASSET-000156 — Provider Status Proof Archive独立Quorum Checkpoint验收矩阵v1（CH17；BQF-001～BQF-018共18项场景映射18项专项测试方法；Knowledge Quality Run 47120352615 completed/success；DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION）。
- REL-000272 — KNOW-000092使用ASSET-000156登记Archive Head Quorum验收矩阵（CH17 / Round148-TAI-43 Phase D3D-B1）。
- REL-000273 — KNOW-000092基于KNOW-000091扩展typed ArchiveHeadCheckpoint与独立3-of-5 quorum证书（CH17 / Round148-TAI-43 Phase D3D-B1）。


- KNOW-000093 — Provider Status Proof Archive Root-of-Roots Typed Checkpoint / Record v2本地参考实现（CH17，Round148-TAI-43 Phase D3D-B2；新增ROOT_CONTINUITY与STATUS_PROOF_ARCHIVE_HEAD显式kind路由、typed request/record/receipt v2、独立archive membership registry、namespace kind/archive scope pin、CAS、request ID/digest幂等与nonce-bound GetHead/GetRequest/GetRecord；非genesis双前驱链校验及operation/outcome语义约束；BTR-001～BTR-015共15项场景映射15项专项测试方法；Knowledge Quality Run 47129071534 completed/success；2005 tests / 41 skipped，CH12 143 tests success，fixture 0 errors / 5 warnings，offline 30/30，strict lint 0 errors；仅InMemory本地合成服务，不具备持久化、跨节点或rollback resistance）。
- ASSET-000157 — Provider Status Proof Archive Root-of-Roots Typed Checkpoint / Record v2验收矩阵（CH17；BTR-001～BTR-015共15项场景映射15项专项测试方法；D3D-B2本地合成协议范围）。
- REL-000274 — KNOW-000093使用ASSET-000157登记Root-of-Roots Typed v2验收矩阵（CH17 / Round148-TAI-43 Phase D3D-B2）。
- REL-000275 — KNOW-000093基于KNOW-000092扩展typed Archive Head quorum checkpoint至Root-of-Roots record v2（CH17 / Round148-TAI-43 Phase D3D-B2）。
