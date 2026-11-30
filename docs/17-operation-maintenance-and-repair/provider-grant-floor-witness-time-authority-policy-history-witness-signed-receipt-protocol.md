# Time Authority Policy History Witness 签名服务回执与客户端验证协议（Round114-TAI-08）

## 1. 目标与范围

Round113-TAI-07定义了策略历史专用的单调Checkpoint Witness记录、独立sequence、双字段CAS和request-id恢复语义。本轮为其服务响应增加可验证证据：客户端使用域外固定的Witness服务公钥，验证服务身份、操作上下文、客户端挑战值与返回记录摘要。

本轮只交付传输无关的签名回执协议、客户端验签器及单进程合成服务封装；不部署远端服务，也不提供独立生产故障域或防回滚保证。

## 2. 威胁模型与信任输入

处理：错误Witness实例响应、非固定签名公钥/key ID、service epoch漂移、操作/策略/request身份错配、旧响应跨调用重放、签名或record摘要字段篡改、伪造GetRequest结果。

客户端从Witness数据库及策略SQLite之外的可信配置通道取得固定快照：witness_id、key_id、32-byte Ed25519 public key、公钥SHA-256 fingerprint、精确service_epoch和trust_revision。本轮不实现注册表、审批、双签轮换或撤销；服务端不允许靠回执自报新pin。

### 不提供的安全属性

签名回执仅证明持有被pin私钥的一方签署了特定响应。它不证明服务端数据最新，也不能阻止持有合法私钥的服务在整体回滚后为旧record签发新nonce回执。nonce只绑定单次调用、防止原样旧响应跨请求重放，不是独立单调硬件或域外minimum checkpoint。

不实现远端HTTP/gRPC、mTLS、客户端AuthN/RBAC、速率限制、KMS/HSM、WORM/透明日志、独立灾备域、跨主机强一致CAS、耐久request journal、service epoch自动接管或Witness自身rollback protection。InMemory Witness及本轮签名封装都只是单进程测试模型。

## 3. 回执协议

### 3.1 密钥与格式隔离

采用Time Authority policy-history独有receipt format、canonical claims和签名domain separator，不复用Provider Grant Floor migration Witness attestation claims。服务响应签名key与PolicyHistoryAuthority策略签名key必须分离：前者认证Witness服务响应，后者继续签署策略历史checkpoint。

### 3.2 Claims绑定

回执至少绑定协议格式、witness ID、service epoch、key ID、操作（INITIALIZE / ADVANCE / READ / GET_REQUEST）、policy ID、目标request ID、canonical request digest、客户端challenge nonce、结果（RECORDED / NOT_FOUND），以及响应record的sequence、checkpoint digest、previous record digest和record digest。NOT_FOUND不携带record摘要；RECORDED必须逐字段匹配不可变record。

签名采用Ed25519；签名输入包含专用domain separator、key ID和RFC 8785 canonical JSON claims。Envelope要求严格字段集、规范编码、有限大小和严格base64解码。客户端先验签，再使用claims。

### 3.3 Challenge与精确恢复

每次调用由客户端生成CSPRNG 256-bit nonce并作为参数发送。验签方必须提供本次预期nonce、operation、request digest及policy/request身份。GetRequest使用新nonce，但找回的record保留原mutation request ID，故恢复响应与原写响应不同。

### 3.4 线性一致边界

签名协议本身不实现线性一致性。生产READ必须从权威存储做linearizable read，服务端再对读取结果签名；陈旧副本读取不会因签名而成为线性一致读取。本轮in-process facade仅调用既有Witness Protocol，不声称跨主机共识。

## 4. 接口和场景验收

定义域外PolicyHistoryWitnessServiceTrust、不可变PolicyHistoryWitnessServiceResponse、InProcessSignedPolicyHistoryWitnessService（测试专用，local_only=True）以及客户端验签函数。验签需覆盖Ed25519、trust pin/epoch、请求上下文、fresh nonce和record digest一致性。

ASSET-000115：TAIWR-001～TAIWR-016，初始均为PROPOSED_NOT_APPROVED / NOT_RUN。

## 5. 生产门禁

通过本地测试/CI最多标记LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。真实服务仍需独立上线评审：mTLS客户端身份、RBAC和policy scope、线性一致存储、耐久幂等日志、服务密钥治理、独立信任注册表、管理/备份域隔离、旧快照回滚与灾备演练。不得因本轮实现关闭R111-11或既有生产PKI/Time Authority门禁。

## 6. 关联文件

- 既有记录契约：scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness.py
- 本轮回执模块（实施后）：scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness_receipt.py
- 本轮专项测试（实施后）：tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness_receipt.py
- 场景矩阵：resouces/17-operation-maintenance-and-repair/provider-grant-floor-witness-time-authority-policy-history-witness-signed-receipt-v1.csv

## 7. 实现与最终CI验收（2026-11-30）

已实现模块`scripts/spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness_receipt.py`和专项测试`tests/test_spare_parts_provider_grant_floor_witness_time_authority_policy_history_witness_receipt.py`。当前接口包含`PolicyHistoryWitnessServiceTrust`、`PolicyHistoryWitnessServiceResponse`、`VerifiedPolicyHistoryWitnessServiceReceipt`、`InProcessSignedPolicyHistoryWitnessService`、`policy_history_witness_service_request_digest`、`new_policy_history_witness_challenge_nonce`和`verify_policy_history_witness_service_response`。

服务回执使用独立Ed25519 key；canonical request digest只覆盖逻辑操作及载荷，客户端challenge nonce作为另一独立签名claim绑定一次调用。客户端使用域外固定service ID/key ID/public-key fingerprint/service epoch/trust revision。验签严格校验canonical envelope、重复/未知字段、签名、请求上下文和record字段；GetRequest以新nonce恢复原mutation record。

**CI：** [Knowledge Quality Run 46411915983](https://github.com/rexyll/cnc-knowledge/actions/runs/46411915983)，head `470a5ac6f586586ad11aedaac533e23ab6a44613`，成功。回执专项18/18；全库1242 tests / 40 skipped；CH12 143 tests；strict knowledge lint 0 errors；结构/数据质量0 errors、5 warnings；CH17离线模拟30/30，failed=0、business_test_status=NOT_RUN、external_connections=NO、writes=NO。

**状态：LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION。** In-process facade为单进程合成服务，不提供持久性或独立故障域；没有remote HTTP/gRPC、mTLS/client AuthN/RBAC、linearizable storage、durable request journal、KMS/HSM、WORM或Witness自身rollback protection。合法服务密钥在服务整体回滚后仍能对旧状态签署fresh-nonce receipt；nonce只防原样跨请求重放，不提供状态最新性证明。
