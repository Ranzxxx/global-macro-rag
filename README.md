# Global Macro Research Assistant

一个面向公开宏观经济报告的 RAG 研究助手。它把 PDF 报告解析、全文检索、向量检索、受控查询路线和带页码的证据引用连接起来，帮助用户复核全球增长、版本变化和宏观风险问题。

当前版本是面向学习和技术验证的 `v0.2.0`。项目不提供投资、交易或资产配置建议。

## 当前能力

- 支持 PDF 报告的元数据校验、SHA-256 校验、逐页解析、分块和幂等入库；
- 使用 PostgreSQL + pgvector 保存报告、chunk 和 BGE-M3 向量；
- 支持全文、向量和 RRF 混合检索；
- 支持单事实、全球增长版本比较和宏观风险三条受控研究路线；
- 返回机构、报告系列、版本、官方 URL、页码和摘录等可追溯证据；
- 通过内部 `EvidenceBundle` 固定每次请求的证据白名单，并对确定性事实与引用执行 `Fact Audit`；
- 前端提供可信报告范围、路线/消歧提示、可复制页码引用、官方链接、版本比较卡片、风险卡片和本地会话管理；
- 使用 15 条既有问题和 AI / 新能源汽车各 5 条主题问题执行可复现检索评测；当前本地语料为 19 份报告。

## 当前边界

- 当前后端聊天接口仍是单轮请求，前端 `localStorage` 会话历史不会自动成为 Agent 的后端上下文；
- 尚未实现用户登录、服务端聊天历史、用户私有文档和公共/私有资料隔离；
- 区域增长路线尚未加入评测集；
- `learning/` 是本地课程练习目录，不随公共仓库分发；对应课程测试在公开克隆中会明确跳过；
- PDF 不提交到 GitHub，使用者需要从 metadata 中的官方来源自行准备并校验；
- 项目代码已采用 MIT License，但外部报告 PDF、报告正文和派生语料不因此获得再分发授权；Python 3.12 的 Conda 环境导出和 GitHub Actions CI 已加入仓库；
- 该项目目前适合作为本地技术预览，不应直接视为生产系统。

## 系统结构

```mermaid
flowchart LR
    A[公开 PDF 与 metadata] --> B[解析、分块、哈希校验]
    B --> C[(PostgreSQL + pgvector)]
    D[用户问题] --> E[受控查询规划]
    E --> C
    C --> F[全文 + 向量 + RRF]
    F --> G[DeepSeek Agent]
    G --> H[回答、数值字段与页码引用]
    H --> I[Next.js 研究工作台]
```

后端负责检索、证据身份和结构化字段；前端只调用 HTTP API，不连接 PostgreSQL，也不读取服务端密钥。

## 本地运行

### 前置条件

- Docker Desktop，且 Docker Compose 可用；
- Conda 环境 `global-macro-rag`，当前验证基线为 Python 3.12.13；
- Node.js/npm，能够运行 Next.js 16；
- DeepSeek API Key。

仓库提供 [environment.yml](environment.yml)，它是当前 Windows/Python 3.12 验证环境的完整 Conda 导出，可用于重建本地环境；CI 使用版本固定的 [requirements-ci.txt](requirements-ci.txt)。

### 配置

在项目根目录执行：

```powershell
Copy-Item .env.example .env
```

然后在 `.env` 中填写 `DEEPSEEK_API_KEY`，并按本地环境调整 PostgreSQL 配置。`POSTGRES_POOL_MIN_SIZE` 与 `POSTGRES_POOL_MAX_SIZE` 控制每个 FastAPI 进程的同步连接池，默认 1/4；多 worker 部署时总连接上限约为 worker 数乘以该上限。`.env` 只保存在本地，不能提交到 GitHub。

前端配置：

```powershell
Copy-Item frontend\.env.example frontend\.env.local
```

默认前端会请求 `http://127.0.0.1:8000`。

### 分步启动

在项目根目录打开一个 PowerShell：

```powershell
conda activate global-macro-rag
docker compose up -d
docker compose ps
python -m uvicorn backend.app.main:app --reload
```

再打开第二个 PowerShell：

```powershell
cd frontend
npm ci
npm run dev
```

打开 <http://localhost:3000>。后端 API 文档位于 <http://127.0.0.1:8000/docs>。

也可以在项目根目录使用一键脚本：

```powershell
.\scripts\start-dev.ps1
```

停止开发进程：

```powershell
.\scripts\stop-dev.ps1
```

默认停止脚本会停止本地开发进程并关闭 Compose 容器，但保留数据库卷。若确认需要连同数据库容器一起清理，先阅读脚本参数和 Docker Compose 数据边界，再使用对应选项。

## 报告与入库

PDF 和处理产物属于本地数据，不提交到公共仓库。下载脚本只面向项目记录的官方来源，并会保留 metadata、来源 URL、下载时间和哈希信息：

```powershell
conda activate global-macro-rag
python -m ingestion.download_gep_january_2026
python -m ingestion.download_gep_june_2026
python -m ingestion.download_selected_reports_2026
# v0.2.0: AI 5 篇 + 新能源汽车 5 篇官方宏观报告
python -m ingestion.download_v0_2_reports
```

统一入库入口：

```powershell
python -m ingestion.run_pdf_ingestion --document-id <document-id>
```

验证当前 19 份报告的完整性和幂等性：

```powershell
python scripts/verify_corpus_ingestion.py --repeat 2
```

当前 v0.2.0 语料快照为 19 份报告、6551 个 chunk、6551 个 embedding。只检查而不重复执行任务：

```powershell
python scripts/verify_corpus_ingestion.py --check-only
```

不要把 PDF、数据库备份、模型缓存或包含密钥的文件加入提交。即使资料来自公开网站，也应先确认来源许可和再分发边界。

## 测试与评测

后端测试：

```powershell
conda activate global-macro-rag
python -m pytest tests -q
python -m compileall backend ingestion scripts
```

上面的默认测试不要求 PostgreSQL 或真实模型。需要验证真实数据库检索时，先启动 Docker 并准备语料，再执行：

```powershell
$env:RUN_INTEGRATION_TESTS = "1"
python -m pytest tests/test_report_search_integration.py -q
Remove-Item Env:RUN_INTEGRATION_TESTS
```

前端质量检查：

```powershell
cd frontend
npm run lint
npm run build
```

小型评测：

```powershell
cd ..
python scripts/run_small_evaluation.py --validate-only
python -u scripts/run_small_evaluation.py
```

完整评测会调用真实 DeepSeek，可能产生 API 费用、受网络影响，并把结果写入被 Git 忽略的 `.evaluation-results/`。`--validate-only` 只检查 15 条问题、当前 19 份报告快照和哈希/数量一致性，不调用模型。

### 检索级评测

检索级评测复用同一份 15 条金标准中的报告身份、页码和证据锚点，但不调用 DeepSeek。它分别测量全文、向量和 RRF 混合检索的 Case Recall、Evidence Recall、MRR、报告身份匹配率、空结果控制用例，以及每种检索步骤的耗时。

```powershell
conda activate global-macro-rag
python scripts/run_retrieval_evaluation.py --validate-only
python -u scripts/run_retrieval_evaluation.py
```

完整运行仍需要本地 PostgreSQL、19 份报告快照和 BGE-M3；结果保存在 Git 忽略的 `.evaluation-results/retrieval/`。这套评测定位的是“正确证据有没有被找到”，不替代真实 DeepSeek 的最终回答评测。

AI / 新能源汽车主题检索评测使用 10 条独立金标准，不调用真实模型：

```powershell
python scripts/run_retrieval_evaluation.py --dataset tests/evaluation/data/v0_2_topic_retrieval.jsonl --expected-case-count 10
```

### 可扩展检索设置

后端以进程级 Psycopg 连接池复用只读数据库连接。混合检索保留全文候选上限 20，并单独为向量检索设置最多 100 条候选；未显式指定时，向量候选数为 `max(全文候选数, 20, 最终返回数 × 4)`。这不会放宽 `institution + report_series + report_version` 过滤。

当数据库已完成前序 schema 迁移、且确认可执行 DDL 时，可使用以下命令创建 HNSW 向量索引：

```powershell
conda activate global-macro-rag
python scripts/apply_hnsw_index.py
```

该脚本使用独立 autocommit 连接，因为 `CREATE INDEX CONCURRENTLY` 不能在事务中执行；它会拒绝忽略无效索引，并验证 `vector(1024)`、`vector_cosine_ops` 与 `embedding IS NOT NULL` 条件。创建索引后应重新运行完整检索级评测，不能只凭索引存在就判断质量未回归。

## API

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| `GET` | `/api/v1/health` | 进程存活和 embedding 模型状态 |
| `GET` | `/api/v1/health/ready` | PostgreSQL 与 embedding 模型就绪状态 |
| `GET` | `/api/v1/reports` | 当前报告目录 |
| `POST` | `/api/v1/chat` | 执行受控研究路线并返回回答与引用 |

推荐先用完整报告身份描述问题，例如：“比较 World Bank Global Economic Prospects 2026 年 1 月和 6 月版本的 2026 年全球 GDP 增长预测，并说明变化多少个百分点。”报告身份越完整，证据消歧越可靠。

若系统提示报告选择、证据不足或事实核验失败，请补充机构、报告系列和版本，或缩小到单个可核验的问题；不要将错误提示视为模型已经得出的研究结论。

## 文档导航

- [项目跟踪](doc/PROJECT_TRACKING.md)：当前阶段、验证证据、未完成事项和路线图；
- [架构说明](doc/ARCHITECTURE.md)：系统边界、数据流、接口和技术决策；
- [项目知识文档](doc/GLOBAL_MACRO_RESEARCH_ASSISTANT_KNOWLEDGE.md)：概念、调试经验和可复用模式；
- [评测基线](doc/EVALUATION_BASELINE.md)：15 条问题、9 份报告和评分规则；
- [开源准备清单](doc/OPEN_SOURCE_READINESS.md)：发布前缺口与验收项；
- [报告来源与资料边界](doc/DATA_SOURCES.md)：19 份报告的官方来源、哈希和不随仓库分发的边界；
- [贡献指南](CONTRIBUTING.md)：分支、测试、提交和 Pull Request 约定；
- [安全说明](SECURITY.md)：密钥、资料和漏洞报告边界；
- [前端说明](frontend/README.md)：前端本地运行和职责边界。

`doc/PROJECT_INTERVIEW_QUESTIONS.md` 是本地面试准备资料，已加入 `.gitignore`，不会提交到 GitHub。

## 许可证与贡献

项目代码采用 [MIT License](LICENSE)，版权署名为 `Ranzxxx`。MIT 许可允许使用、复制、修改、合并、发布、分发、再许可和销售代码副本，但必须保留版权和许可证声明，并按“现状”提供、不承诺担保。

MIT License 只覆盖项目作者拥有权利的代码和文档，不自动覆盖外部机构发布的报告 PDF、报告正文、模型文件或其他第三方资料；这些资料仍需分别确认来源许可和再分发边界。欢迎通过 Issue 或 Pull Request 讨论问题和实现方向，具体流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。
