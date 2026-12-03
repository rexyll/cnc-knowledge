# Recovery Root HSM/KMS签名操作持久化与未知结果协调

- 轮次：Round145-TAI-40
- 阶段：Phase C4
- 章节：CH17 运行维护、备件与信任链治理
- 基线：Round144-TAI-39 Phase C3
- 验收状态：CI_PENDING
- 证据等级：LOCAL_SYNTHETIC_TEST / NOT_PRODUCTION_VALIDATION

## 1. 目标与边界

本阶段为Round144已接入在线Recovery Root的HSM/KMS signer增加持久化签名意图、Provider操作查询和unknown-outcome协调。重点解决：Provider可能已完成签名，但响应在网络中丢失；进程也可能在发起请求前、签名完成后或Root提交后崩溃。调用方不能仅凭超时判断Provider未执行，更不能盲目重签。

保持原有Root record canonical JSON、签名域、签名结果格式、mTLS receipt wire schema和公钥pin不变。在线Root记录和receipt仍使用同一在线key epoch；离线OTR backup Manifest继续使用独立OTR key，两个信任域不合并。

本阶段使用独立SQLite文件作为本地参考journal和synthetic Provider operation lookup。它不是跨主机强一致存储、不是防篡改审计服务，也不证明真实HSM/KMS提供了强一致的操作查询。

## 2. 操作身份与签名意图

operation ID按用途和完整签名消息摘要稳定生成：

- record：recovery-root-record- + SHA-256(完整Root签名域消息)
- receipt：recovery-root-receipt- + SHA-256(完整receipt签名域消息)

同一operation ID必须绑定完全相同的Root ID、purpose、key ID/version/epoch、公钥fingerprint和消息bytes。任何字段或消息不同均拒绝重用。journal不保存私钥，只保存待签原始消息、消息摘要、已验证签名、Provider/key/attestation公共元数据及状态事件。

Provider必须把operation ID作为其幂等请求标识，并提供按该ID查询状态的接口。查询响应至少区分SUCCEEDED、PENDING、FAILED和NOT_FOUND。NOT_FOUND只有在真实Provider明确保证强一致、终态的缺失查询语义时才可用于人工重新派发；最终一致或暂时不可见的查询结果不能视为“未执行”。

## 3. 持久化状态机

| 状态 | 含义 | 自动行为 |
|---|---|---|
| PREPARED | 完整签名意图已提交到journal | 可以原子claim一次dispatch |
| DISPATCHING | dispatch claim已持久化，Provider请求可能已发出 | 崩溃后必须先查询Provider，禁止直接重签 |
| UNKNOWN | Provider结果未确定、查询仍pending或响应丢失 | 仅查询/对账，不自动重发 |
| SIGNED | 已取得并本地验签、且已持久保存签名结果 | 复用已存签名，不再次调用sign |
| COMMITTED | Root record已提交，或receipt签名结果已持久生成 | 幂等读取已存结果 |
| FAILED_FINAL | Provider明确报告终态失败 | 禁止重试；需新操作审批/新operation ID |

事件表记录状态变化和审计代码；操作身份与payload不可更新，状态只能经受控转换推进。SQLite事件触发器和文件权限是本地参考实现的防误操作措施，不抵御有数据库管理员权限的恶意篡改，也不构成WORM。

## 4. Root三阶段调用顺序

1. **只读预检：** Recovery Root打开只读事务，校验配置、Root历史链、当前Root/Witness high-water、expected sequence/digest和request ID，构造唯一canonical签名消息，然后结束该事务。
2. **签名协调：** journal先持久化PREPARED，再持久化DISPATCHING claim；之后才执行Provider metadata/attestation校验及网络签名。Provider网络调用不持有Root SQLite写事务。签名响应由固定公钥本地验签，再持久化为SIGNED。
3. **Root提交：** Root重新开启BEGIN IMMEDIATE，重新验证high-water与预检快照一致；检查request replay，追加签名记录并CAS更新Root head。事务成功后将journal标记COMMITTED。

若签名期间Root head已被其他writer推进，本次不覆盖新head，fail-closed；已经签出的签名保留为SIGNED，不自动改变Root。并发请求通过Root CAS和journal dispatch claim阻止重复推进/重复派发。

## 5. 崩溃窗口与恢复行为

| 崩溃/故障点 | 持久状态 | 恢复动作 |
|---|---|---|
| PREPARED前 | 无Provider请求 | 相同请求重新生成相同operation ID并准备 |
| DISPATCHING已提交、请求是否发送不明 | DISPATCHING | 先查询Provider；不直接sign |
| Provider已签名、响应丢失 | UNKNOWN | 查询同一operation ID；SUCCEEDED时取回签名并本地验签 |
| Provider返回PENDING | UNKNOWN | 保持unknown，只允许后续查询 |
| Provider返回FAILED终态 | FAILED_FINAL | 停止该operation，不自动重试 |
| Provider返回NOT_FOUND但不是强一致终态 | UNKNOWN | 拒绝当作未执行，继续人工/供应商对账 |
| Provider确认强一致终态NOT_FOUND | UNKNOWN | 仍不自动重发；要求显式确认和审批引用，再重置为PREPARED |
| 已持久化SIGNED、Root事务未提交 | SIGNED | 从journal读取并重验原签名，继续Root CAS；不再次调用Provider |
| Root已提交、响应丢失、journal未标COMMITTED | Root有记录，journal可能SIGNED | 相同Root request replay查询已存在record，再将journal补标COMMITTED |
| mTLS receipt已签名、响应丢失 | COMMITTED | 相同nonce/body重放返回同一已存签名 |

Coordinator不会把网络timeout、进程崩溃或Provider unavailable解释为“确定未执行”。如果状态查询也不可用，操作保持UNKNOWN并fail-closed。

## 6. 代码交付

- 实现：scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_operation_journal.py
- Provider接口扩展：scripts/spare_parts_provider_grant_floor_witness_recovery_root_hsm_kms_signer.py
- Root集成：scripts/spare_parts_provider_grant_floor_witness_recovery_root.py
- 集成测试：tests/test_spare_parts_provider_grant_floor_witness_recovery_root.py
- 场景矩阵：resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-recovery-root-hsm-kms-operation-journal-v1.csv

## 7. 安全要求与生产门禁

- journal数据库必须与Recovery Root数据库使用不同文件；当前只在构造时阻止同一路径，不证明两个文件位于不同主机、磁盘、管理员或备份故障域。
- 当前journal保存完整待签消息和签名bytes；需要生产部署前定义 at-rest encryption、访问控制、密钥管理、备份、保留期、审计导出、恢复演练和高可用策略。
- 当前SQLite状态与事件记录不是外部防回滚锚点；能访问文件/数据库的管理员可绕过应用层状态机。生产应使用有审计和防回滚能力的独立持久操作账本。
- 真实Provider必须证明operation ID幂等、持久操作结果查询、NOT_FOUND强一致终态语义、状态保留时间、故障期间可查询性和签名结果检索能力。不能证明时，NOT_FOUND不得授权自动重签，应由人工供应商对账和外部审批。
- Provider请求必须有界超时、速率/并发控制、取消语义与供应商侧审计；不能通过客户端超时推断服务端执行状态。
- 当前更新的audit timestamp使用本机UTC时间，仅用于journal事件排序；它不是TrustedUtcSource，也不参与attestation有效期验证。签名时仍必须由Recovery Root注入可信UTC。
- 不连接真实HSM/KMS、真实云SDK、生产PKI或外部账本；不执行云端写入；不声明密钥不可导出已经得到硬件证明。
- 不改变独立OTR Manifest key。在线Root operation journal不是OTR离线备份/审批账本，不能用于生产恢复授权。

## 8. 验收矩阵及状态

RHOJ-001～RHOJ-012覆盖意图持久化、稳定operation ID、Provider未知/待处理/终态缺失、显式rearm、签名结果复用、Root网络调用与写事务隔离、Root提交后响应丢失、receipt nonce重放和journal/Root数据库分离。新增9项专门集成测试方法；另保留Round144 Root signer兼容回归。

**最终验收：** [Knowledge Quality Run 47061735380](https://github.com/rexyll/cnc-knowledge/actions/runs/47061735380) / tested head `50de023cb7688258d43749326ef6684722fd56c1` completed/success；两个必需Job均completed/success；全库1895 tests / 41 skipped；CH12 numerical resource tests success；CH17 fixture validator 0 errors / 5 warnings；CH17离线模拟30/30、failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO；strict knowledge lint 0 errors。**状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

## 9. 明确未完成事项

未实现真实Provider SDK与真实operation ledger；未部署跨节点强一致journal、独立安全域、WORM或防回滚审计；未实现生产key rotation/revocation、灾难恢复和操作员身份授权系统；未做真实网络分区、供应商端超时、硬件故障或多主并发HIL验证。Synthetic Provider的内存操作状态只验证调用契约，不等同供应商真实幂等能力。
