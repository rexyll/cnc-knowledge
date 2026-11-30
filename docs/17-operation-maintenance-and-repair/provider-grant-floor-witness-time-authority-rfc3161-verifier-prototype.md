# RFC 3161 DER/CMS离线Token验证器原型

**任务：** Round111-TAI-04  
**日期：** 2026-11-30  
**状态：** LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION  
**资源：** ASSET-000108  
**关联：** ADR-111-002、ADR-111-003、ADR-111-004、ASSET-000101、ASSET-000102、ASSET-000107

## 1. 目的与范围

本原型在已完成的`TimeEvidenceVerifier`注入边界上，首次处理真实RFC 3161结构的TimeStampReq DER和TimeStampToken CMS/DER。它不再使用Round111-TAI-01的合成JSON Token，而是通过本地OpenSSL TSA配置生成测试私钥、CA/TSA证书、请求和签名Token；然后使用asn1crypto解析结构，并调用OpenSSL的TSP验证命令校验Token与原始请求及显式信任根。

**这不是生产TSA客户端，也不是可信UTC或长期PKI验证服务。** 临时私钥和证书只存在于CI测试临时目录，没有保存进仓库；不调用外部TSA，不发送网络请求，不使用真实业务数据或生产证书。

## 2. 实现构成

### 2.1 依赖和模块

- `asn1crypto==1.5.1`：严格解析TimeStampReq、CMS ContentInfo/SignedData、TSTInfo、SignerInfo及ESS签名者证书标识。
- 系统OpenSSL CLI：执行`openssl ts -verify`，验证原始TimeStampToken与原始TimeStampReq之间的绑定、签名和调用方显式提供的证书信任路径。
- 实现：`scripts/spare_parts_provider_grant_floor_witness_time_authority_rfc3161_verifier.py`。
- 测试：`tests/test_spare_parts_provider_grant_floor_witness_time_authority_rfc3161_verifier.py`。

解析和密码学验证分层：asn1crypto只检查结构、严格profile字段和请求/Token语义绑定；签名算法和X.509路径验证委托OpenSSL，不在Python代码中自行实现密码算法。

### 2.2 请求与Token结构校验

当前本地严格profile仅接受：

- TimeStampReq Version 1、显式SHA-256 MessageImprint、非空正整数nonce、明确TSA policy，并要求`certReq=TRUE`；
- CMS ContentInfo / SignedData，eContentType为`id-ct-TSTInfo`，内容可严格解析为TSTInfo；
- TSTInfo Version 1；MessageImprint算法OID/摘要、policy和nonce必须与原始TimeStampReq完全一致，并再次匹配不可变Time Authority请求上下文；
- 单一SignerInfo、签名属性中的contentType和messageDigest唯一存在，并包含SigningCertificate或SigningCertificateV2证书标识；
- 有效正整数serialNumber、带时区的GeneralizedTime genTime；
- 不接受当前严格profile未定义的请求扩展或TSTInfo扩展，避免未知字段被静默忽略；
- DER严格解码并限制请求/Token字节大小；尾随数据、空Token、非DER或结构异常均拒绝。

nonce是请求/响应关联字段，不是上游幂等键；本原型只验证原始请求nonce精确回显，不由此推导Provider C1/C2能力。

### 2.3 Accuracy规则

若Token包含Accuracy，分别解析seconds、millis和micros，并使用Decimal计算误差上界；millis/micros按RFC 3161语义限制在1..999。超出当前profile允许误差上界时拒绝。

若Token没有Accuracy，必须由调用方显式传入有限且大于零的policy accuracy bound；没有可用上界时不能构造可用时间区间。本原型的构造参数只是边界接口，不是已经批准的企业TSA policy对象或policy revision。正式接入必须把该数值绑定到经批准、可追溯的版本化TSA policy。

serialNumber只从单个Token解析并返回；单Token验证器不能证明TSA跨重启、备份恢复和多节点环境的serial唯一性，必须由上游durable issuance ledger及独立PoC另行证明。

### 2.4 OpenSSL签名和信任路径

`OpenSSLTimeStampTokenVerifier`在临时目录中逐字节写入原始request DER和token DER，按参数数组调用：

```bash
openssl ts -verify \
  -queryfile request.tsq \
  -token_in -in token.der \
  -CAfile pinned-tsa-trust-roots.pem \
  -attime <token-genTime-unix>
```

可选`-untrusted`文件只用于构建中间证书路径，不会提升为信任锚。CAfile必须由调用方明确指定，不能依赖操作系统默认根集合，也不能把Token携带的证书自动当作信任根。使用Token genTime作为证书路径验证时点，是为了验证签名者证书在声明签发时刻的路径条件；它**不证明genTime对应真实可信UTC**。

调用通过subprocess参数数组执行，不经过shell，具有命令超时和固定输入大小限制。OpenSSL缺失、执行超时、命令异常、签名不匹配或证书链无法建立均fail-closed。验证器声明`local_only=True`，因此现有ProviderAdapter/local-only边界禁止它被用于非本地Provider。

## 3. 当前验证覆盖

ASSET-000108 / TST-001～TST-015覆盖15个本地用例：

- 由临时CA和具备critical timestamping EKU的TSA签名证书产生真实DER请求和CMS Token；合法Token对原始请求和显式CA bundle验证通过；
- Accuracy缺失时使用显式policy bound；
- 错误CA、签名篡改、错误imprint、nonce、policy、SHA-1请求、错误TSTInfo contentType、多SignerInfo、缺少ESS signer certificate identifier、越界Accuracy和尾随DER数据均被拒绝；
- OpenSSL二进制不可用时fail-closed；
- 验证器不重新编码或重写输入Token字节。

**最终CI：** [Knowledge Quality Run 46350378435](https://github.com/rexyll/cnc-knowledge/actions/runs/46350378435)在提交`e8cb36f8fbb892ba5a8e5346e1a35563dc722908`上两个必需Job均通过：全库1054 tests / 40 skipped；CH12数值资源143 tests；strict knowledge lint 0 errors / 5 warnings；CH17离线模拟30项、0失败、无外部连接和业务写入。TST-001～TST-015全部标记`LOCAL_SYNTHETIC_TEST_PASS / NOT_PRODUCTION_VALIDATION`。

## 4. 未实现和不得推导的能力

本原型当前**不**执行或证明：

1. CRL/OCSP或历史撤销证据验证、证书状态长期归档和长期签名验证；
2. TSA可信UTC源、溯源、holdover、闰秒策略及独立时间校准；
3. 多TSA quorum或独立时间源的交叉确认；
4. TSA serial跨进程/节点/备份恢复唯一性与防回滚；
5. 真实Provider API、C1原生幂等、C2耐久查询、NOT_ACCEPTED证明或真实故障注入；
6. HSM/KMS、生产证书治理、密钥仪式、证书撤销事件响应；
7. Time Authority生产部署、证据WORM/独立归档、Root/Continuity Anchor集成、age-SLO或生产激活。

OpenSSL验证成功只表示：给定的本地测试Token与测试请求匹配、签名可验证，并在指定测试信任根下通过当前证书路径检查。它不证明真实TSA钟表准确，也不证明供应商、法律效力或生产服务满足要求。R111-11继续BLOCKING；ADR-111-002/003/004仍为PROPOSED / NOT APPROVED。

## 5. 标准与工具依据

- IETF [RFC 3161 — Time-Stamp Protocol](https://www.rfc-editor.org/rfc/rfc3161.html)：TimeStampReq、TimeStampToken、TSTInfo、nonce、policy、genTime和Accuracy。
- IETF [RFC 5816 — ESSCertIDv2 Update for RFC 3161](https://www.rfc-editor.org/rfc/rfc5816.html)：ESSCertIDv2及证书标识哈希更新。
- IETF [RFC 5652 — Cryptographic Message Syntax (CMS)](https://www.rfc-editor.org/rfc/rfc5652.html)：CMS SignedData / SignerInfo结构。
- OpenSSL官方 [openssl-ts 命令文档](https://docs.openssl.org/3.5/man1/openssl-ts/)：`-verify`、`-token_in`、`-queryfile`、`-CAfile`、`-untrusted`和`-attime`参数语义。

**最终状态：** DONE（仅本地真实DER/CMS格式测试向量、结构校验和OpenSSL签名/信任路径原型）。不代表真实TSA或生产PKI/UTC验证；Round111-TAI-03整体仍IN_PROGRESS，R111-11继续BLOCKING。
