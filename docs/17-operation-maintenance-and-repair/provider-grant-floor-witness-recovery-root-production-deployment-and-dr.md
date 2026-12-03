# TrustedUtcSource Recovery Root生产部署、安全域隔离与灾难恢复

**任务：** Round141-TAI-36  
**上游：** Round139-TAI-34、Round140-TAI-35  
**当前状态：** IN_PROGRESS / DESIGN_ONLY / NOT_PRODUCTION_VALIDATION

## 1. 目标与不可逾越的边界

Round140的Recovery Root是本地SQLite reference adapter。它能在两个数据库文件未同时回滚的前提下检测Witness回滚，但不能证明两个文件位于独立主机、独立管理员、独立存储或独立备份域。本文件定义生产化前必须具备的架构与灾难恢复控制，不代表这些控制已经部署。

安全目标是：任何已向Issuer确认成功的Witness高水位，都不能因单一主机、单一管理员、单一备份凭据、单一区域或单个在线签名密钥失陷而被静默回退；在无法证明单调状态时必须停止写入，而不是降级为本地信任。

## 2. 三个强制安全域

| 安全域 | 职责 | 必须独立的控制面 |
|---|---|---|
| A：在线Witness域 | 保存Witness事件链、处理Issuer请求 | 独立主机/集群、OS管理员、服务账号、存储卷、网络策略和备份身份 |
| B：在线Recovery Root域 | 保存Witness高水位，执行线性一致CAS并签发Root receipt | 不与A共用管理员、云账户/项目、KMS权限、运维凭据、可写存储或备份凭据 |
| C：离线OTR与恢复域 | 保存离线信任材料、授权恢复/切主/密钥epoch变更、持有不可变备份 | 离线或强隔离管理面、独立多方审批、独立备份账号/对象锁、离线审计介质 |

仅仅满足“不同文件路径”“不同容器”“不同虚拟机”或“不同可用区”不构成独立故障域。若A/B仍由同一云管理员、同一自动化凭据或同一存储管理员控制，必须在威胁模型中标记为共同失陷域。

## 3. 生产信任拓扑

- Issuer/Runtime只连接Recovery Root的受认证API；Recovery Root只接受显式注册的Witness ID、namespace、client identity、operation和key epoch。
- Recovery Root的持久化层由单写者线性一致存储支持。若采用主备，备节点不得在没有leader fencing和OTR授权epoch的情况下接受写入。
- Root签名私钥优先使用HSM/KMS内不可导出密钥；服务运行身份只获得指定key的签名权限，不获得管理/删除/轮换权限。
- Witness与Recovery Root使用不同mTLS CA或严格分离的签发权限。客户端证书只授权特定Witness、namespace和operation；服务端TLS身份与Root Ed25519签名身份是两种不同信任。
- Root signer、TLS CA、备份加密密钥、OTR审批密钥必须分离。任何一个在线管理员不能同时重置Root数据库、替换Root signer、修改客户端授权和删除不可变备份。

## 4. 离线OTR与密钥生命周期

OTR是Recovery Root自身的更高层信任来源，不应在线自动重建。初始bootstrap、active site切换、Root signer轮换/吊销、灾难恢复和高水位重置都必须生成可审计的审批记录。

建议密钥角色：

1. Root signing key：HSM/KMS不可导出，执行在线root record签名。
2. TLS server/client keys：用于mTLS身份认证，不得用于签署root chain。
3. Backup encryption key：仅用于备份加密/解密，不能替代root signer。
4. OTR approval keys：离线多方控制，用于批准root identity、key epoch、active leader和灾难恢复。
5. Audit/WORM credentials：仅追加写入和保留策略管理，普通服务身份无删除/缩短保留期权限。

密钥轮换至少包含：新旧key ID、公钥fingerprint、单调key epoch、生效序列/Root head、旧key对轮换声明的签名、新key对同一声明的签名、OTR审批和吊销时间。若旧key疑似泄漏，不能仅靠旧key自签撤销；必须由独立OTR quorum批准新epoch，并在恢复前冻结推进。

## 5. 备份manifest与恢复门禁

每个Recovery Root备份必须有独立manifest，至少包含：

- format/version、root_id、namespace清单、schema/application ID；
- root_sequence与root_record_digest（每个namespace分别列出）；
- signing_key_id、public_key_fingerprint、key_epoch；
- backup_id、snapshot digest、ciphertext digest、manifest digest；
- creation time声明及其来源类型（不得把主机墙上时间作为可信时间证明）；
- 上一份已确认备份的manifest digest；
- backup encryption key ID、WORM retention/object-lock状态；
- 备份工具版本、数据库一致性检查结果、OTR签名/审批引用。

恢复前必须从仍然可信的在线Root或离线OTR取得每个namespace的最低允许高水位。备份head低于OTR/在线head时，禁止恢复为可写服务；备份head高于外部已知head时也不能自动接受，必须查明是否存在未归档的合法推进或数据分叉。Manifest签名只能证明manifest未被修改，不能证明备份是最新的。

### 安全恢复顺序

1. **隔离：** 关闭Issuer写入口；恢复主机无生产网络写权限；旧主站点执行fencing。
2. **取得授权：** 至少两名不同职责人员核验incident ID、root ID、namespace、目标key epoch和恢复策略。
3. **校验备份：** 验证OTR签名、manifest链、签名key fingerprint、schema/application ID、WORM状态和ciphertext digest。
4. **校验高水位：** 对每个namespace比较备份sequence/digest与仍在线的Root或离线OTR下限；不一致即停止，不做自动“取较大值”或“重置为零”。
5. **隔离恢复：** 恢复到新主机/新存储；只读启动；校验完整root chain、签名、request index、head、schema和key epoch。
6. **一致性对账：** 对照Witness记录、Root高水位、已确认receipt和审计/WORM日志；所有已确认成功的推进必须存在。
7. **切主：** OTR批准新的active epoch/leader fencing token；旧站点加入拒绝列表；mTLS身份和网络策略更新。
8. **解封：** 双人签字后开放只读，再开放写入；记录演练结果、RPO/RTO实测、缺失证据和遗留风险。

任何一步无法证明安全时保持停写。禁止回退到本地SQLite、旧站点、系统时钟或未认证的“临时Root”。

## 6. 故障场景处置表

| 场景 | 必须执行的动作 | 禁止动作 | 恢复验收证据 |
|---|---|---|---|
| Witness主机/卷丢失 | 从签名备份重建，向在线Root对账 | 新建空Witness并重新TOFU | 每个namespace sequence/digest与Root一致 |
| Recovery Root主机丢失 | 由独立OTR授权恢复到新故障域 | 从Witness推导并重置Root高水位 | OTR授权、Root chain验证、fencing记录 |
| 区域/云账户级灾难 | 隔离旧区域凭据，启用独立备份域 | 同一账户内自助恢复并宣称独立 | 独立账户审计、WORM manifest、OTR批准 |
| 备份旧快照/篡改 | 校验manifest与外部高水位，拒绝旧快照 | 只验证本地签名链就开放写入 | 明确拒绝原因、head差异报告 |
| Root signer泄漏/丢失 | 冻结推进，OTR批准key epoch变更 | 由在线管理员直接替换key | 双签轮换声明、OTR审批、吊销证明 |
| mTLS CA失陷 | 撤销受影响身份，轮换CA并重发最小权限证书 | 仅更换Root Ed25519 signer | CA吊销记录、client allowlist复核 |
| 网络分区/双活风险 | 单站点写入，旧leader fencing | 两站点同时推进CAS | fencing token、active epoch和唯一leader审计 |
| OTR材料不可用 | 停止切主、重置和key变更 | 绕过审批恢复写入 | OTR quorum可用性恢复证明 |
| 恢复过程中再次中断 | 保持隔离，按同一incident继续只读校验 | 从半恢复状态直接开放服务 | 幂等恢复日志、全链重验和二次审批 |

## 7. 一致性、RPO/RTO与监控

- **RPO目标：0（已确认推进）：** Issuer只有在Witness和Recovery Root都确认相同record digest后才能收到成功结果。若在线Root的复制/持久化语义不能保证已确认记录不丢失，必须停止对外确认。
- **RTO：** 由设备业务关键性、现场维护窗口和服务等级目标确定；本项目尚未给出业务方确认值，因此不得自行宣称具体分钟数。
- **一致性：** Root写路径必须有唯一leader、线性一致CAS和可验证的持久化确认。异步复制只能作为备份，不能直接提升为可写主站。
- **监控：** Root/Witness sequence差异、Root receipt签名失败、key epoch不一致、证书吊销、CAS冲突率、WORM保留策略变化、备份年龄/完整性、复制延迟、leader epoch和恢复演练逾期。
- **告警策略：** 高水位不一致、未知key、OTR审批缺失、备份低于外部head、split-brain迹象均为安全告警并触发停写，不允许自动降级。

## 8. 生产验收门禁与责任分工

| 门禁 | 责任角色 | 必需证据 |
|---|---|---|
| A/B/C安全域独立 | 平台/基础设施负责人 + 安全负责人 | 账户、管理员、网络、存储、备份权限矩阵和云控制面审计 |
| Root signer不可导出 | PKI/HSM管理员 | HSM策略、key attestation、访问审计、备份/恢复策略 |
| mTLS身份最小权限 | PKI/服务负责人 | CA隔离、证书生命周期、client-to-namespace授权清单 |
| WORM备份 | 备份管理员 + 审计负责人 | Object Lock合规模式、保留策略、独立账号、删除权限证明 |
| OTR多方审批 | 安全治理负责人 | quorum成员、密钥保管、审批流程和离线演练记录 |
| DR演练 | SRE/机床运维负责人 | Witness/Root恢复演练日志、RPO/RTO、fencing和高水位对账 |
| 生产放行 | 系统所有者 + 安全负责人 | 所有门禁关闭、遗留风险接受记录、签名批准 |

## 9. 当前未实现项与下一阶段

本轮只定义架构和操作门禁。后续阶段应分别实现并测试：Recovery Root远程mTLS API与nonce-bound receipt、HSM/KMS签名provider接口、签名/加密备份manifest工具、只读恢复验证器、OTR审批声明验证、active epoch/fencing协议和DR自动化演练。每个组件必须有明确的生产外部依赖及失败语义。

**当前结论：** 本文是生产设计基线，不是部署证明。状态保持 \`IN_PROGRESS / DESIGN_ONLY / NOT_PRODUCTION_VALIDATION\`。

## Phase B1补充：远程Recovery Root访问层

已增加Recovery Root mTLS HTTPS服务与远程客户端参考实现，服务端按证书指纹授权Root/Witness/namespace/operation，客户端校验带外Root Ed25519 pin及nonce-bound回执。远程适配器已可接入Round140 wrapper的接口契约。当前仅为代码与loopback测试候选，CI待运行；真实独立部署、HSM/KMS、WORM和DR演练仍未验证。


## Phase B2补充：签名备份与只读恢复核验

新增Recovery Root备份参考工具：通过SQLite Online Backup API创建一致性快照；Manifest绑定Root身份/key fingerprint、OTR key、snapshot SHA-256、schema/application ID、前序Manifest digest和逐namespace Root/Witness高水位；Manifest由独立OTR Ed25519 key签名。只读验证器必须从包外接收OTR公钥pin、精确Manifest digest、前序摘要及namespace high-water授权，重新验证SQLite内部Root签名链和head。

当前仅为本地合成参考实现。工具不加密、不提供WORM、不证明OTR私钥真实离线、不执行restore；有效Manifest签名不自动证明备份最新。生产恢复仍须依赖独立OTR授权、加密WORM存储、双人审批、旧站点fencing和只读对账证据。


## Phase B2本地合成验收记录（2026-12-03）

[Knowledge Quality Run 47029828453](https://github.com/rexyll/cnc-knowledge/actions/runs/47029828453) completed/success：全库1818 tests / 41 skipped，21项备份/验证专项测试通过，CH12数值资源Job成功，CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。该验收仅覆盖本地SQLite Online Backup快照、合成OTR Ed25519 signer和只读校验逻辑。

本验收**不改变本文生产设计状态**：OTR私钥离线保管、双人/多方审批、快照加密、WORM对象锁、独立主机/管理员/存储/备份域、线性一致Root集群、真实隔离恢复及RPO/RTO演练仍未实现或验证。

## Phase C2补充：HSM/KMS provider-neutral签名与attestation接口（Round143-TAI-38）

新增本地参考契约，调用方只持有域外key reference与public key pin；每次签名前读取Provider metadata并核验provider/account/key/version/algorithm/fingerprint/epoch/protection class，再验证独立attestation。签名时由Provider对原始bytes执行操作，适配器本地公钥重新验签。Provider不可用时不允许软件key fallback；签名结果unknown时不自动重试。

当前仅验证接口和合成Ed25519路径。真实供应商attestation需要provider-specific verifier；Synthetic fake不是HSM/KMS硬件证明。现有SQLite Recovery Root和Round141 backup Manifest仍直接注入Ed25519PrivateKey，尚未接入本接口；Root/Manifest调用链改造、真实provider SDK、non-exportable配置证明、key rotation/revoke与operation journal仍是后续工作。本补充不改变本文DESIGN_ONLY / NOT_PRODUCTION_VALIDATION状态。


## Phase C2本地合成验收记录（2026-12-03）

[Knowledge Quality Run 47049476930](https://github.com/rexyll/cnc-knowledge/actions/runs/47049476930) completed/success：全库1882 tests / 41 skipped，37项HSM/KMS signer专项测试方法全部通过；CH12 numerical resource tests success；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO；fixture validator 0 errors / 5 warnings；strict knowledge lint 0 errors。

本验收**不改变本文生产设计状态**：合成Provider/attestation issuer使用测试软件密钥；没有真实HSM/KMS、云SDK、供应商key attestation、不可导出配置证明或独立管理/存储故障域。SQLite Recovery Root和backup Manifest signer仍直接注入Ed25519PrivateKey；生产调用链集成与实际key rotation/revoke仍未完成。
