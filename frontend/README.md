# Frontend

这是 Global Macro Research Assistant 的 Next.js 前端研究工作台。项目整体说明、数据库启动、报告入库和后端测试请先阅读根目录 [README.md](../README.md)。

## 本地运行

在项目根目录启动后端和 Docker PostgreSQL，然后在 `frontend` 目录执行：

```powershell
npm ci
Copy-Item .env.example .env.local
npm run dev
```

浏览器打开 <http://localhost:3000>。默认 API 地址为 `http://127.0.0.1:8000`；需要时修改 `.env.local` 中的 `NEXT_PUBLIC_API_BASE_URL`。

如需在本地开发时查看安全研究摘要，可在 `.env.local` 增加：

```text
NEXT_PUBLIC_RESEARCH_DEBUG=true
```

该开关只在 `npm run dev` 的开发模式生效；它只展示路线、证据数量、输出模式和置信度，不展示问题全文、PDF 正文、密钥或后端 trace。

可用命令：

```powershell
npm run dev
npm run lint
npm run build
npm run start
```

## 前端职责

- 展示聊天回答、回答类型、加载状态、错误恢复提示和固定免责声明；
- 展示来源折叠、页码引用、版本比较卡片和结构化风险卡片；
- 展示可信报告范围、AI / 新能源汽车语料主题提示、路线/消歧建议，并可一键复制当前回答的引用；
- 提供固定视口的研究工作台和左侧会话管理；
- 在当前浏览器 origin 的 `localStorage` 中保存会话、消息、标题和更新时间。

前端不连接 PostgreSQL，不读取 `.env` 中的服务端密钥，也不复制后端检索、数值计算和证据回填规则。当前 `localStorage` 历史只保证界面展示和恢复，后端尚未通过 `conversation_id` 使用这些历史消息。

## 验证

提交前执行：

```powershell
npm run lint
npm run build
```

后端、Docker 和评测命令请按照根目录 README 执行。当前仓库使用 Next.js 16 和 React 19，修改路由、布局或异步 API 行为时应同时检查项目中的 `AGENTS.md` 约定。
