# 基于长安链的学历证书存证

在 Go 合约的颁发、查询、撤销、全量列表四个接口上，采用 Vue 3 + TypeScript 前端与 Flask JSON API，实现学历证书管理、统计、导出和完整性校验。

## 功能

- 三类账号登录、会话管理和服务端权限校验。
- 按证书编号或学生 ID 与姓名查询；颁发、撤销及全量台账。
- 月度颁发折线图、学历分布扇形图和院校分布条形图。
- 电子证书详情、PDF 导出与打印；有效及撤销状态均保留。
- SHA-256 摘要复算，以及仅修改内存副本的内容对照实验。
- 浅色、深色、跟随系统主题；公共顶部账号栏。

| 角色 | 查询 | 颁发 | 撤销 | 台账与统计 |
| --- | --- | --- | --- | --- |
| query 查询机构 | 是 | 否 | 否 | 否 |
| uni 高校 | 是 | 是 | 否 | 否 |
| edu 教育主管部门 | 是 | 是 | 是 | 是 |

前端采用 Vue 单页应用，Flask 统一提供 JSON API，并支持统计、证书导出及交互式摘要校验。合约名固定为 `cc71`，保留既有方法和 `eduction` 字段拼写。

## 目录

```text
contracts/cc71/    Go 合约、go.mod/go.sum、构建及 CMC 调用脚本
backend/          Flask API、数据库结构、验证脚本与隔离测试
frontend/         Vue 页面、组件、package-lock.json 和 Vite 配置
```

请求流程：浏览器 → Vue/Axios → `/api` 代理 → Flask → CMC → 长安链 `chain1` / `cc71`。SQLite 保存应用账号；真实模式从链读取证书。应用角色不等同于 SDK 的链上组织身份。

## 环境

实验使用 Windows 管理源码、WSL 运行前端、Ubuntu 22.04 虚拟机运行后端与链。也可以在同一 Linux 主机运行前后端。

| 模块 | 实验环境 |
| --- | --- |
| 前端 | Node.js 22.14.0、npm 11.12.0；依赖以 package-lock.json 为准 |
| 后端 | Python 3.10.12、Flask 3.1.1、bcrypt 4.3.0、python-dotenv 1.1.0 |
| 链与合约 | ChainMaker v2.3.4、Docker_VM；Go 1.18.10、7z、contract-sdk-go/v2 v2.4.0 |

仓库不包含链节点程序、SDK 私钥证书或数据库。真实链运行前须具备已启动的链、可用的 CMC 和 SDK 配置。已有环境不需要重复部署。

## 1. 准备合约

在具备 Go 与 7z 的 Linux 环境进入合约目录：

```bash
cd contracts/cc71
bash build.sh
```

生成 `build/cc71.7z`，包内二进制名称为 `cc71`。默认 CMC 目录为 `~/chainmaker/chainmaker-go/tools/cmc`；路径不同时先设置 `export CMC_WORKDIR=/实际路径/tools/cmc`。

```bash
python3 manage.py deploy
```

部署创建 `cc71`，使用四个组织的 `admin1.sign.key/crt` 与现有 `testdata/sdk_config.yml`；已有合约不要重复创建。脚本不修改链配置，目标合约包已存在时拒绝覆盖。

```bash
python3 manage.py verify
```

该验证会在真实链上新增并撤销一份 TEST 证书，检查两种查询、去重列表及摘要，结果写入本地 `evidence/`。四个 CMC 方法、参数及限制见 [合约说明](contracts/cc71/README.md)。

## 2. 启动后端

实验部署将仓库的 `backend/` 复制到 Ubuntu 的 `~/backend`。以下命令在该目录运行；若放在其他位置，调整 `.env` 中数据库和 CMC 路径。

```bash
cd ~/backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -c 'import secrets; print(secrets.token_hex(32))'
```

将生成的随机值填写到 `.env` 的 `SECRET_KEY`，核对其余路径。Linux 中配置示例的 `${HOME}` 由 python-dotenv 展开；`CHAIN_MODE=chainmaker` 表示真实链，`CONTRACT_NAME=cc71`。不要将 `.env` 提交到仓库。

```bash
flask --app app init-db
flask --app app create-user --username query_org --role query
flask --app app create-user --username uni_org_bupt --role uni
flask --app app create-user --username edu_org_moe --role edu
flask --app app run --host=0.0.0.0 --port=5000
```

创建账号时交互输入自己的密码，没有内置公共密码。已有数据库和账号可跳过初始化与创建。`/api/health` 检查服务，`/api/ready` 检查数据库；二者不表示链可用。接口说明见 [后端 README](backend/README.md)。

## 3. 启动前端

在 WSL 或 Linux 中进入 `frontend/`：

```bash
npm ci
cp .env.example .env.local
npm run dev -- --host 0.0.0.0
```

启动前将 `.env.local` 的 `BACKEND_URL` 改为浏览器开发服务能够访问的 Flask 地址。前后端同机时可用 `http://127.0.0.1:5000`；WSL 与虚拟机分离时填写虚拟机 IP。配置变化后重启 Vite。

浏览器打开终端显示的地址（通常为 `http://localhost:5173`），进入业务工作台并使用已创建的账号登录。

```bash
npm run type-check
npm run build
npm run preview -- --host 0.0.0.0
```

`build` 串行执行类型检查和打包，产物位于 `dist/`；预览通常使用 4173 端口。Vite 预览仅用于本地检查。正式部署需要 Web 服务托管 `dist/`、为 Vue 路由提供回退到 index.html 的规则，并将 `/api` 反向代理至后端；Flask 开发服务不用于正式生产部署。

## 4. 验证

后端已激活虚拟环境时：

```bash
python -m unittest discover -s tests -v
python scripts/check_auth.py
```

单元测试使用隔离客户端和替代适配器，不要求真实链。认证脚本需要运行中的 Flask 与上述三个账号，交互输入密码。

`python scripts/check_chain.py` 验证真实链接口，会新增并撤销 TEST 证书。仅在明确使用模拟模式时运行 `python scripts/check_mock.py`；模拟记录不能作为真实上链证据，真实链故障也不会自动降级为模拟结果。

测试覆盖核心业务流程、权限控制、统计、PDF、打印和完整性校验。修改代码后应重新运行后端测试、前端类型检查及构建命令，以当前执行结果为准。


合约接口、兼容规则及验证方法见 [合约说明](contracts/cc71/README.md)。
