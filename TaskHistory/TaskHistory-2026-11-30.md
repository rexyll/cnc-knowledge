# Task History — 2026-11-30

## Round111-TAI-03：Provider候选筛选与C1/C2技术PoC协议

- **分支与基线：** 仅在 `main` 工作；开始时HEAD为 `4f0e18ec4aa624d5b5cc132b055026ba4e3706ca`。仓库分支列表仅包含 `main`，本轮没有创建新分支。
- **目标：** 将ADR-111-004的provider-neutral尽调和生产准入要求拆成候选筛选阶段、可验证的C1/C2接口合同、真实故障注入场景及PoC证据规范。
- **新增正文：** `docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-provider-poc-and-candidate-screening-protocol.md`，定义S0～S5筛选阶段、不可补偿的硬门禁、operation ID/namespace/epoch/request digest绑定、C1原生幂等、C2稳定ID查询、Provider状态机、NOT_ACCEPTED权威证明、隔离测试控制、证据包、PASS/FAIL/BLOCKED判定与退出评估。
- **新增资源：** `resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-provider-poc-matrix-v1.csv`，登记ASSET-000106，共42项POC场景。涵盖相同请求幂等、并发、同ID异请求冲突、服务端接受后响应丢失、同/跨节点查询、最终一致性与404陷阱、超时/认证失败、节点/区域故障、provider epoch fencing、split-brain、账本灾备回滚、原始DER逐字节回取、serial/nonce/imprint/Accuracy、PKI/撤销、安全隔离、审计、限流、DR和退出。
- **设计原则：** strict automated profile只考虑经真实故障注入验证的C1/C2；C1同ID同请求必须返回同一operation/Token，C2必须支持客户端预选ID且首次响应丢失后可查询；NOT_ACCEPTED必须由同namespace/epoch权威强一致查询证明。普通404、缓存未命中、超时、认证失败、跨epoch NotFound不是NOT_ACCEPTED。结果未知时禁止换ID、跨Provider重试或推断未接受。
- **同步更新：** CH17任务计划、正文README、资源README、ASSET-INDEX、根TaskPlan已登记TAI-03和ASSET-000106。
- **状态：** 协议与矩阵只是PROPOSED草案；POC-001～042全部 `PROPOSED_NOT_APPROVED / NOT_RUN`。尚无候选供应商、问卷答复或真实测试；未联系厂商、未调用真实TSA、未签发Token、未创建任何密钥/证书、未采购、未部署、未接生产Root/Anchor。
- **前置缺口：** 业务用途/法域/法律效力、数据驻留、吞吐/延迟/可用性、RPO/RTO、证据保留期和预算仍需Business/Legal/Security/Operations批准。S0未批准前不发正式RFP、不作qualified服务目标判断。
- **验收限制：** 后续仓库CI只验证文档/索引/CSV结构和现有自动化测试，不证明任何供应商C1/C2声明、可信UTC、PKI、远端幂等或生产恢复。R111-11继续BLOCKING；ADR-111-002/003/004仍PROPOSED / NOT APPROVED。
