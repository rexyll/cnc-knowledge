# Archive External Floor recovery、read API与catch-up — D3D-B3-C设计门禁

> 状态：DESIGN GATE / IMPLEMENTATION NOT STARTED
> 前置：D3D-B3-A/B已通过本地合成CI；B3-C不扩大SQLite的防回滚承诺。

## 1. 目标与非目标

B3-C补齐Archive External Floor只读可验证接口、unknown-outcome恢复、逐代Root typed record追赶及独立minimum-floor比较。实现仍以B3-B单机SQLite Authority为唯一floor写入者；Root-of-Roots typed service作为上游Archive Head记录来源。

非目标：远端分布式一致性、跨节点CAS、SQLite快照防回滚、同一管理故障域内的灾备保证、生产HSM/KMS部署。

## 2. 只读接口

所有只读响应采用独立 status-proof-archive-external-floor-read-receipt/v1 格式及独立Ed25519 domain separator；不改变B3-A mutation receipt v1的字节格式。

### 2.1 GetFloor

输入fresh 256-bit nonce。输出GET_FLOOR/FLOOR：当前完整六字段floor、对应floor record digest、source Root receipt digest/source record digest；或GET_FLOOR/NOT_INITIALIZED：严格genesis floor与零record/source digest。Authority identity、epoch、cluster/key/trust revision、archive/provider/witness/namespace scope、nonce均由签名覆盖。

### 2.2 GetRequest

输入request_id、expected request_digest、fresh nonce。COMMITTED返回exact canonical request digest、original signed mutation receipt、committed external_sequence和floor record digest；NOT_FOUND绑定查询的request_id/request_digest且不携带mutation receipt。request_id存在但digest不同必须返回冲突，不得伪装NOT_FOUND。

unknown mutation outcome时使用原request_id+原request_digest+新nonce查询；COMMITTED验原mutation receipt并确认floor记录；NOT_FOUND才允许重放完全相同request bytes及原request_id。任何digest不一致均停止自动恢复。

### 2.3 GetRecord

输入external_sequence与fresh nonce。RECORD返回该序号floor六字段、previous floor、floor record digest、previous record digest、original request id/digest、original Floor mutation receipt及原始Root typed source receipt。NOT_FOUND仅对大于当前head的序号；序号空洞或低于head却缺失记录视为完整性错误。read receipt签名覆盖所有返回字段，source receipt digest必须一致。

## 3. Root typed record逐代追赶

1. 调用Root typed service GET_HEAD，验证Root service trust pin、Archive Head kind、archive_id、witness、namespace generation、nonce和签名。
2. 对每个local_floor.external_sequence+1调用GET_RECORD，不允许直接复制head。
3. 每条Root GET_RECORD/RECORD使用D3D-B2 typed receipt verifier验签；target必须恰为下一序号，head不得低于target，同序号时record digest必须一致。
4. Archive checkpoint须满足generation逐代+1；manifest_digest、object_sha256、archive_checkpoint_digest及Root record digest的previous链接全部与当前六字段floor匹配。
5. 以原始Root GET_RECORD receipt作为ADVANCE_FLOOR_CAS source proof；Floor Authority仍在BEGIN IMMEDIATE事务内校验并执行单步CAS，每一代单独提交并产生独立Floor receipt。
6. 中间任一记录缺失、签名/类型/scope/membership错误、双前驱断裂、跳代或CAS竞争失败均停止；重新读取本地floor后再决定是否继续，不允许跳过失败记录。

## 4. 独立minimum floor

调用方可提供域外保存的minimum_floor，且必须明确其来源独立于当前SQLite文件、WAL、卷快照、同一备份和同一Authority响应。

- local sequence低于minimum sequence：ROLLBACK。
- 两者sequence相同但任一floor字段/digest不同：FORK_OR_ROLLBACK。
- local sequence高于minimum：读取本地该minimum sequence的GetRecord，逐字段比较；不匹配则FORK_OR_ROLLBACK。
- local低于minimum时不得直接把minimum写入本地；必须从Root typed source逐代catch-up，且minimum所指记录必须与逐代验证链吻合。
- 未提供域外minimum floor时，只能报告 minimum_floor_checked=false，不得声称检测到本地数据库快照回滚。

## 5. B3-C API与状态语义

- get_floor(nonce)、get_request(request_id, request_digest, nonce)、get_record(external_sequence, nonce)：只读、fresh nonce、Authority签名回执。
- recover_unknown_outcome(original_request, recovery_nonce)：只执行GetRequest查询；只有NOT_FOUND才以原始request原样重放。
- catch_up_from_root_typed_service(root_service, minimum_floor=None)：先比较本地/域外minimum，再读取Root head，逐代GetRecord与CAS；返回每代结果及停止原因。
- rollback_resistant=false、cross_node_supported=false在服务、报告、回执中持续显式标注。

## 6. 验收矩阵

BFC-001～BFC-018：GetFloor genesis/initialized；GetRequest COMMITTED/NOT_FOUND/digest mismatch；GetRecord RECORD/NOT_FOUND及低于head缺失检测；read receipt nonce/scope/signature篡改；unknown outcome COMMITTED恢复不重复写入；NOT_FOUND仅原request重放；Root head领先多代逐代catch-up；错序号/跨archive/namespace/kind拒绝；四类前驱断裂拒绝；中间record缺失或篡改停止；并发CAS后重读floor；minimum floor落后/相等/领先/fork/历史不一致；未提供minimum时显式未检查；B3-A/B mutation receipt v1兼容回归。

**状态边界：** 以上为设计验收要求，当前尚无B3-C实现或测试通过声明。