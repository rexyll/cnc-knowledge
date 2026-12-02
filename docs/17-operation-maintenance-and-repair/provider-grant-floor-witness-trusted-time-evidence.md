# Runtime TrustPinBundle的Challenge-Bound签名可信时间证据

**任务：** Round135-TAI-30  
**状态：** IN_PROGRESS（协议与验收矩阵已建立）  
**实体：** KNOW-000074 / ASSET-000138 / REL-000246  
**依赖：** Round132 Offline Trust Root与TrustPinBundle；Round133 RuntimeTrustPinSnapshot；Round134 guarded operation context。

## 1. 问题定义

Round134将RuntimeOperationContext的advance/recover/catch-up方法改为必须显式传入canonical \`trusted_now_utc\`，并在任何Root/Authority调用前检查bundle not-before/expiry。但普通字符串本身不提供来源证明，也不绑定当前操作、scope或新鲜challenge。调用方可能误传缓存时间、错误环境时间或非可信主机时间，令有效期检查在API层看似存在、实际无法证明时间证据的来源。

Round135将时间输入升级为challenge-bound signed evidence：每个新的context装载和每个新的顶层coordinator操作都向单独的Trusted Time Authority请求一个新的签名时间回执，并使用独立预置的Ed25519 trust pin验证后再使用其UTC。

## 2. 信任域与角色

### 2.1 Trusted Time Authority

提供挑战应答式时间声明。它在收到客户端fresh challenge后，返回签名的canonical UTC、有效窗口、authority identity、scope、operation/audience、request ID、nonce和序号。真正权威必须部署在独立时间源/管理域中；本轮仅提供Protocol与local-only deterministic provider fixture。

### 2.2 TrustedTimeAuthorityTrustPin

客户端或Runtime Consumer必须通过独立bootstrap/configuration渠道持有Time Authority trust pin。pin绑定authority ID/epoch/cluster/key ID/trust revision与32-byte Ed25519 public key。不能从Root-of-Roots、External Floor Authority、TrustPinBundle service response或时间回执本身学习公钥。

### 2.3 RuntimeTrustPinSnapshot与Guarded Operation Context

Snapshot的not-before/expiry检查只能消费\`VerifiedTrustedTimeEvidence.trusted_now_utc\`，不再接受任意字符串作为guarded runtime入口。每个新的顶层操作取得fresh time challenge/evidence；旧证据不能跨操作复用。

## 3. Challenge与签名证据协议

### 3.1 客户端挑战

\`TrustedTimeChallenge\`包含：
- protocol format/version；
- unique request ID；
- 256-bit random nonce；
- system ID和environment；
- audience/operation；
- requested maximum evidence lifetime。

nonce和request ID必须在每次请求新生成。一个挑战的应答只对该挑战、scope、audience有效。

### 3.2 服务签名回执

拟定字段：
- authority ID/epoch/cluster/key ID/trust revision；
- request ID与nonce；
- system/environment scope；
- audience/operation；
- signed \`trusted_now_utc\`；
- \`valid_until_utc\`；
- monotonically increasing authority sequence；
- Ed25519 signature。

签名使用domain-separated RFC8785 canonical payload。签名正文包含所有字段，不允许在验签前丢弃或替换scope/nonce/sequence。

### 3.3 Client verification

\`verify_trusted_time_evidence\`必须：
1. 严格验证exact field set与format；
2. 校验authority identity、epoch、cluster、key ID、trust revision与bootstrap pin；
3. 严格Base64解码，要求canonical编码与64-byte signature；
4. 验证Ed25519签名；
5. 对照本次challenge，检查request ID、nonce、scope、audience/operation逐项相等；
6. 校验trusted UTC与valid-until使用canonical \`YYYY-MM-DDTHH:MM:SSZ\`；
7. 确认valid-until晚于trusted UTC，且窗口长度不超过本地policy上限；
8. 在同一个RuntimeOperationContext生命周期内检查authority sequence严格增加；
9. 返回冻结的\`VerifiedTrustedTimeEvidence\`，其digest绑定完整签名证据和pin identity。

失败时统一fail-closed，不能使用host wall clock或上一份成功证据作为fallback。

## 4. 与Runtime Context集成

- Runtime Consumer构建snapshot时，先请求fresh challenge/evidence并验签，再用verified UTC执行Registry atomic snapshot与bundle有效期校验。
- 每个Guarded OperationContext入口不再接收普通\`trusted_now_utc\`，而是同步取得一次新的time evidence、验证后执行snapshot有效期检查，最后才dispatch内部Root/Authority coordinator。
- 时间服务超时、不可用、签名错误、nonce/request/scope/audience mismatch、sequence回退、时间格式错误或证据窗口超限时，必须在任何Root/Authority调用前失败。
- 每个顶层操作使用一份新证据；不能把上一操作的VerifiedTrustedTimeEvidence缓存复用。
- 已开始的单次操作继续使用captured immutable service pin pair；time evidence在操作入口验证后不在中途替换。

## 5. 新鲜度与抗重放边界

Challenge nonce证明回执响应了本次新的请求，避免历史响应原样重放；request ID和operation/audience防止跨操作复用。短validity window和authority sequence可辅助检测异常或回退。

但要明确：在没有任何独立本地时间基准、单调硬件计数器或域外floor的情况下，客户端无法单凭签名验证证明时间authority自身没有回拨其物理时钟。一个被攻陷或时钟错误的权威可以对fresh nonce签署错误时间。sequence只证明authority宣称的顺序；若authority私钥、sequence数据库和其唯一trust pin共同回滚，仍需要更高层独立时间根与恢复过程。

## 6. 本轮实现限制

本轮只实现transport-neutral protocol/verifier、provider interface和deterministic local test provider；不会接入真实NTP/PTP/GPS、生产时间云、TPM/HSM/KMS或公网time quorum。时间Authority trust pin从独立配置注入，不写进业务服务响应；不把OTR/Root/Authority私钥写入仓库。

## 7. 验收矩阵与状态

资源矩阵ETTA-001～ETTA-020共20项，覆盖pin identity、fresh challenge、nonce/request/scope/audience绑定、Ed25519验签、Base64、canonical UTC、maximum TTL、replay、sequence regression、每operation fresh evidence、authority unavailable、无系统时钟fallback、snapshot/context integration、guarded facade side-effect ordering和time-authority compromise boundary。当前所有ETTA场景均为NOT_RUN。

## 8. 生产边界

- 一个本地签名fixture不是独立时间服务，也不是生产可信UTC。
- 签名只证明受信key对challenge作出声明，不证明该key所在设备时钟真实正确。
- 生产需独立时间源、受保护签名key、独立网络/管理/备份域、时间漂移监测、独立sequence/floor管理、审计及故障切换。
- Time Authority自身与私钥、唯一trust pin、序号存储共同失陷时需要更高层恢复根。
- 不接入Production Unified schema-v2，不执行机床业务写操作。
