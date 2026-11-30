# Root Commit可信时间证明设计资源

**状态：** PROPOSED / NOT APPROVED；文档/计划/资源索引通过Knowledge Quality run 46277392974  
**日期：** 2026-11-29  
**关联ADR：** `docs/17-operation-maintenance-and-repair/provider-grant-floor-witness-root-commit-time-attestation-adr.md`  
**资产：** ASSET-000100 / ASSET-000101

本资源记录Round111 Root commit时间证明的两阶段证据设计：Root CommitCAS之前，对精确canonical request和immutable envelope digest取得RFC 3161 intent token；Root CommitCAS之后，对精确Root position、commit ID、predecessor digest和commit digest取得post-commit token。前者的误差下界与后者的误差上界形成Root commit时间区间；时间证据bundle digest随Root proof一同绑定进Root Continuity Anchor。时间令牌不会替代Root log position决定提交顺序。

RFC 3161令牌格式只是候选；生产Time Authority仍需独立管理域、可信UTC源、受版本控制的accuracy policy、专用时间戳证书/HSM、唯一serial耐久性和应用级持久GetTimestampRequest接口。未知结果必须按原request ID和nonce查询原token，不重新生成请求。NTS用于认证NTP同步，不替代对Root commit的长期时间证明。

没有批准TSA供应商、时间准确度、策略、SLO或多TSA门槛。本资源不含真实证书、token、服务地址或任何生产凭证。故障矩阵为设计场景，不是已执行测试；R111-11仍BLOCKING，所有正式矩阵状态保持不变。

官方标准：
- RFC 3161: https://www.rfc-editor.org/rfc/rfc3161
- RFC 5816: https://www.rfc-editor.org/rfc/rfc5816
- RFC 8915: https://www.rfc-editor.org/rfc/rfc8915


**仓库验证：** [Knowledge Quality run 46277392974](https://github.com/rexyll/cnc-knowledge/actions/runs/46277392974)两个必需Job通过（976项测试/40项环境skip，CH12 143项，strict lint 0 errors，204 Markdown/665内部链接，CH17模拟30/0失败）。该CI只验证仓库文档及既有自动化，不构成TSA或生产时间准确度验收。
