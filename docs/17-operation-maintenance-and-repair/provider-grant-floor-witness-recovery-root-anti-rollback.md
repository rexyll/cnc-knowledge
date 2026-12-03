# TrustedUtcSource Sequence Witness第二层恢复根与自身防回滚

**任务：** Round140-TAI-35  
**知识实体：** KNOW-000079  
**验收资源：** ASSET-000143 / ERRT-001～ERRT-023  
**状态：** DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION

## 1. 为什么Round139还不够

Round139的SQLite Witness保存append-only记录、request index与namespace head，并对每次读写重验本地record chain、request index和head。mTLS确认远程客户端身份，Ed25519 receipt确认响应来自被pin的Witness signer。

这些能力仍不能抵抗Witness自己的数据库、WAL和普通备份一起被恢复到更早但内部一致的快照：旧快照中的record chain、head和历史签名都可能自洽，旧服务也能重新签发receipt。mTLS只证明连接对端身份，不能证明数据库状态仍处于最新高水位。

## 2. 第二层Recovery Root

新增SQLiteWitnessRecoveryRoot，其数据库、Root ID、签名key ID和Ed25519公钥fingerprint独立于Round139 Witness配置。Root记录包含：

- Witness ID与namespace；
- Recovery Root自身单调root_sequence及previous_root_record_digest；
- 被锚定的Witness witness_sequence和witness_record_digest；
- 被锚定Witness record的witness_previous_record_digest；
- 稳定request ID及Recovery Root Ed25519签名。

Root使用RFC8785 canonical JSON、domain-separated SHA-256摘要、append-only record、WAL、synchronous=FULL、BEGIN IMMEDIATE与head CAS。启动、每次读和每次推进均重验root record签名、链、请求索引摘要及可变head。私钥由调用方注入，不写入数据库；数据库只保存公钥与身份pin。

Recovery Root namespace必须由受控运维显式调用bootstrap(witness_id, namespace_id)建立零高水位（root sequence=0、witness sequence=0、摘要全零）。Witness wrapper不在缺少Recovery Root记录时自动创建根，也不采用TOFU。

## 3. Witness操作顺序

RecoveryRootAnchoredTrustedUtcSourceSequenceCheckpointWitness包装Round139 Witness Protocol：

1. **Preflight：** 读取Recovery Root并重验签名链，再读取Round139 Witness；两端sequence/digest必须一致，才允许推进。
2. **Witness commit：** 调用原Round139 Witness的initialize/advance，保留其CAS、请求幂等和append-only校验。
3. **Recovery Root commit：** 把新Witness record交给Recovery Root，按Root sequence及root digest CAS，并在成功锚定前不向调用者返回成功。
4. **Postflight：** 再次确认Recovery Root head对应刚提交的Witness record。

这不是一个跨两个SQLite的原子事务。若Witness已提交、Recovery Root尚未提交或响应丢失，wrapper允许在下一次调用时恢复**恰好一条**本地领先记录：sequence必须只比Root高1，且record.previous digest必须等于Root已锚digest。稳定request ID保证Recovery Root已经提交但响应丢失时可精确重放。

## 4. Fail-closed规则

| 状态 | 处理 |
|---|---|
| Recovery Root namespace不存在 | BootstrapRequired，不自动TOFU |
| 本地Witness与Root的sequence/digest一致 | 正常读取/推进 |
| 本地Witness恰好多一条且前驱digest匹配 | 允许按确定性request ID补锚 |
| 本地Witness低于Root高水位 | RollbackDetected |
| sequence相同但digest不同 | RollbackDetected / fork |
| 本地领先两条或更多 | RollbackDetected，转人工reconciliation |
| 单条领先记录前驱不匹配 | RollbackDetected |
| Recovery Root不可用 | fail-closed；不得先改Witness |
| Root自身签名、记录链、head、schema或signer pin异常 | IntegrityError，拒绝启动/读写 |

## 5. 部署与恢复要求

### 本轮参考实现

- Recovery Root和Witness使用不同SQLite文件路径；wrapper会拒绝同一路径。
- 两者均使用本地文件型SQLite与Ed25519软件key。
- 单元测试通过复制旧Witness数据库快照、保留未回滚Recovery Root，验证旧sequence恢复会被检测。
- 本地双文件只是一种可重复的synthetic测试夹具，不是部署拓扑证据。

### 生产部署尚需满足

1. Recovery Root部署在与Witness不同的主机、存储、网络区、管理账号和备份/恢复域。
2. Root签名key放在HSM/KMS或离线控制设备；Root自身的恢复和key轮换由独立双人/多方审批。
3. 使用独立的远程认证transport、最小权限mTLS身份、证书吊销、request审计和独立监控。
4. 对Recovery Root自身建立更高层的Offline Trust Root / 多方阈值签名 / WORM或独立外部高水位；否则Root自身仍可被共同快照回滚。
5. 制定正常故障、单条pending补锚、Witness快照回滚、Recovery Root不可用、Root备份回滚、key遗失和人工reconciliation演练；禁止在无法证明恢复点时静默重建Root。
6. 对source UTC真实性仍需单独评估。签名只能证明被pin key对challenge作出声明，不能证明真实物理时钟正确。

## 6. 代码与测试

- 实现：scripts/spare_parts_provider_grant_floor_witness_recovery_root.py
- 测试：tests/test_spare_parts_provider_grant_floor_witness_recovery_root.py
- 资源：resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-recovery-root-anti-rollback-v1.csv
- 22项Round140专项测试覆盖显式根bootstrap、签名根链、Witness回滚/分叉、pending catch-up、gap拒绝、outage、幂等、CAS、数据篡改和配置漂移；另将Round137跨Issuer并发sequence回归纳入ERRT-023，共23项验收场景。
- Recovery Root相同request ID的精确重放返回原始root head，即使之后已有更高root sequence。
- Round137 Issuer source取证与sequence写入由同一SQLite BEGIN IMMEDIATE事务串行化；TrustedUtcSource实现必须有有限I/O deadline，避免持锁调用无限等待。
- 最终验收：[Knowledge Quality Run 47020711249](https://github.com/rexyll/cnc-knowledge/actions/runs/47020711249)，head 3e6302a701d17643f863ddc038bb076b1b1a5962；全库1784 tests / 41 skipped；22项Round140专项测试与1项Round137并发Issuer回归全部通过；Knowledge structure and data quality、CH12 numerical resource tests两个必需job均success；strict knowledge lint 0 errors；CH17离线30/30、failed=0、external_connections=NO、writes=NO；business_test_status=NOT_RUN。
- 状态：DONE / LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。

## 7. 限制和非目标

当前adapter不是分布式共识、不是remote HTTPS/mTLS Recovery Root server、不是HSM/KMS/WORM实现，也不能证明管理员/网络/存储/备份真正独立。它不实现Root signer轮换、离线OTR root ceremony、灾备多站点quorum或Recovery Root自身的第三层反回滚。以上事项必须在专门生产架构与独立验收中解决。

**当前状态：** IN_PROGRESS / LOCAL_SYNTHETIC_TEST_PENDING / NOT_PRODUCTION_VALIDATION。
