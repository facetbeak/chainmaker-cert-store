# Vue 前端

Vue 3 + TypeScript + Router + Pinia，Axios 访问 Flask API，ECharts 绘制统计图，html2canvas 与 jsPDF 导出证书。完整环境准备见根目录 README。

## 运行

在 WSL 或 Linux 的本目录执行：

```bash
npm ci
cp .env.example .env.local
npm run dev -- --host 0.0.0.0
```

启动前将 `.env.local` 的 `BACKEND_URL` 改为 Flask 可访问地址。同机默认 `http://127.0.0.1:5000`，分机部署时填写后端 IP；配置变化后重启 Vite。已有依赖不必重复安装。

```bash
npm run type-check
npm run build
npm run preview -- --host 0.0.0.0
```

构建先检查类型再打包至 dist，预览默认 4173 端口。正式托管需要配置 Vue 路由回退和 `/api` 反向代理。

## 代码入口

| 文件 | 功能 |
| --- | --- |
| src/App.vue | 公共导航、顶部账号栏与主题切换 |
| src/views/WorkspaceView.vue | 登录、颁发、查询、撤销及台账 |
| src/views/ProfileView.vue | 当前用户及服务端权限 |
| src/views/StatisticsView.vue | 月度趋势、学历扇形图与院校分布 |
| src/views/CertificateView.vue | 证书详情、JSON、导出与打印 |
| src/components/IntegrityPanel.vue | 原记录与修改副本的摘要对照 |
| src/stores/auth.ts | 会话状态；访问控制仍由 Flask 执行 |
| src/stores/theme.ts | 浅色、深色、跟随系统偏好 |
| src/api/http.ts | API 地址、超时和错误消息 |

## 导出与校验

详情页的导出、打印按钮先重读证书，失败时不导出旧数据。PDF 保留有效/撤销状态、交易编号、摘要和读取时间，以图像呈现中文，文字不可选择或检索。浏览器打印快捷键只打印当前记录，不执行重读。操作按钮和校验面板不进入打印结果。

副本实验只在后端内存中修改内容，不提交链上写入。摘要一致不能使撤销证书重新有效。当前没有二维码功能。
