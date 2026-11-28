# 学历证书合约 cc71

该目录包含学历证书合约源码、构建脚本和部署验证工具。合约提供证书颁发、查询、撤销及全量列表接口，并与后端使用相同的字段和摘要规则。

## 路径与构建

- 源码：本目录的 main.go、go.mod 和 go.sum。
- 构建产物：`build/cc71.7z`，不纳入 Git。
- 默认部署位置：`~/chainmaker/chainmaker-go/tools/cmc/testdata/claim-docker-go-demo/cc71.7z`。可通过环境变量 `CMC_WORKDIR` 指定其他 CMC 目录。
- 合约名称固定 `cc71`，版本 `1.0`，运行时 `DOCKER_GO`。
- 复用现有 Go 1.18.10、7z 及 contract-sdk-go/v2 v2.4.0；不重新安装 Flask 或 bcrypt。

在虚拟机源码目录执行 `bash build.sh` 完成依赖解析、格式化、编译和打包；`python3 manage.py deploy` 创建合约；`python3 manage.py verify` 执行真实链验证。验证命令会新增并撤销一份 TEST 证书，产生的交易会保留在目标链上，因此应在确认链环境后运行。

CMC 始终从实际 tools/cmc 目录执行，SDK 配置文件和合约包使用绝对路径，因此现有配置中的相对证书路径仍可解析。部署使用四个组织现有 admin1.sign.key / admin1.sign.crt；未改动现有 SDK、节点或链底层配置。

## 接口与兼容规则

| 方法 | 参数 | 返回内容 |
| --- | --- | --- |
| issueCertificate | student_id、name、eduction、school_name、major、issue_date、graduation_date | 颁发成功文本及证书 ID |
| queryCertificate | cert_id 或 student_id + name，二选一 | 单份证书 JSON |
| revokeCertificate | cert_id、revoke_reason、operator_id | 撤销成功文本及证书 ID |
| listAllCertificates | 空对象 | 证书 JSON 数组 |

这些业务返回内容位于 CMC JSON 的 `contract_result.result`，需要先 Base64 解码；颁发和撤销返回的是文本，不能将所有结果一律作为 JSON 解析。`manage.py` 保存原始 stdout/stderr，并从混合日志中定位交易响应对象。

沿用 `eduction` 拼写、结构体字段顺序、`cert_{student_id}_{txID前8位}` 编号格式和双索引。学生 ID、姓名限 1–40 位英文字母、数字、点或下划线，姓名采用拼音；学校、专业等 value 字段可以使用中文。日期沿用 YYYYMMDD 字符串，完整日期业务校验仍由后端承担。

颁发和撤销均先将 hash 置空，再对完整 Go 结构体的 JSON 字节计算 SHA-256。撤销后的摘要属于当前版本；

## 实现与兼容性

- 统一结构体 `Education` 名称，修复示例构造时使用 `Eduction` 的编译不一致。
- 使用 SDK 的实际包路径，并通过 `string([]byte)` 完成字节数据转换。
- 全量列表以证书编号索引为准，用 CertID 去重并排序，保证结果顺序确定；空列表返回 `[]`。
- 编号已存在时拒绝覆盖；撤销旧证书时不覆盖同一学生已指向新证书的索引。
- 参数、状态读写、序列化和迭代失败均返回错误，不将异常记录静默跳过。
- 颁发、撤销记录链上审计和事件；查询采用只读方法，不写入审计日志。

合约不识别 SQLite 中的 query、uni、edu 账号角色，相关权限由 Flask 校验。`operator_id` 是应用层传入的操作标识，不代表独立验证过的链上调用身份；`IssuerOrg` 取自 `GetCreatorOrgId`，表示发起交易的链上组织。

