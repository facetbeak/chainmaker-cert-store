# Flask 后端

提供会话认证、证书业务、统计和完整性校验 JSON API。安装、创建账号及启动步骤见根目录 README；实验运行目录为 Ubuntu 的 `~/backend`。

## 配置和模块

复制 `.env.example` 为 `.env`，填写随机 SECRET_KEY 并核对数据库、CMC 与 SDK 配置路径。Linux 的 `${HOME}` 由 python-dotenv 展开。服务不会自动创建或覆盖账号，首次使用需运行 init-db 和 create-user。

`CHAIN_MODE=chainmaker` 为真实链，合约名 cc71；`mock` 仅用于隔离演示。切换模式不迁移数据，真实链失败不自动降级。部署时保留本地 `.env`、`.venv/` 与 `instance/`。

| 模块 | 职责 |
| --- | --- |
| app/__init__.py | 应用工厂和配置 |
| app/db.py、schema.sql | SQLite 与用户管理命令 |
| app/auth.py | bcrypt、会话、CSRF 和角色权限 |
| app/certificates.py | 参数校验、业务接口 |
| app/chainmaker.py | CMC 执行、结果解码及异常区分 |
| app/statistics.py | 去重与统计汇总 |
| app/integrity.py | 与 Go JSON 序列化一致的摘要复算 |
| app/mock_chain.py | 显式模拟适配器 |

## 接口

| 方法与路径 | 用途 |
| --- | --- |
| GET /api/health、/api/ready | 服务及数据库检查，不检查链 |
| GET /api/system | 当前运行模式 |
| GET /api/auth/session | 会话及 CSRF 令牌 |
| POST /api/auth/login、/api/auth/logout | 登录与退出 |
| GET /api/auth/me | 当前用户 |
| GET /api/certificates/query | 编号或学生组合查询 |
| POST /api/certificates | 颁发 |
| GET /api/certificates | 全量台账 |
| POST /api/certificates/<cert_id>/revoke | 撤销 |
| GET /api/certificates/statistics | 统计 |
| GET /api/certificates/<cert_id>/integrity | 原记录摘要校验 |
| POST /api/certificates/<cert_id>/integrity/experiment | 内存副本摘要对照 |

业务接口需要登录。query 仅查询；uni 可查询、颁发；edu 可查询、颁发、撤销及查看台账和统计。写请求使用 JSON，并在 X-CSRF-Token 中携带会话令牌；操作员由服务端当前用户确定。

颁发字段为 student_id、name、eduction、school_name、major、issue_date、graduation_date。日期格式 YYYYMMDD，毕业日期不能晚于颁发日期。查询参数为 cert_id，或 student_id 与 name，不能混用。撤销正文示例：`{"revoke_reason":"信息错误"}`；副本实验正文：`{"changes":{"major":"软件工程"}}`。

## 链调用和统计

使用 subprocess 参数数组调用 CMC，不通过 shell 拼接。固定工作目录读取 SDK 配置，只解码 contract_result.result，区分文本写回执和 JSON 查询结果。进程退出成功不等于合约成功；写入超时或写后回读失败返回 CHAIN_PENDING，保留交易信息供核查，不自动重复写入。

统计按 cert_id 去重，月度趋势采用业务颁发日期，包括 TEST 和撤销记录。链读取失败不返回虚构的零值。完整性校验采用 Go 字段顺序、空 hash、紧凑 JSON 及一致的字符转义；撤销后校验当前版本，副本实验不改链和数据库。

## 验证

```bash
source .venv/bin/activate
python -m unittest discover -s tests -v
python scripts/check_auth.py
```

单元测试使用隔离客户端、替代适配器及 TEST 样例；摘要样例直接包含于测试代码，不依赖未公开的 evidence。认证脚本需要运行中的服务和三个已创建账号，密码交互输入。

`python scripts/check_chain.py` 新增并撤销真实 TEST 证书；`python scripts/check_mock.py` 只用于 mock 模式。不要将模拟测试或健康接口成功当作真实上链验证。
