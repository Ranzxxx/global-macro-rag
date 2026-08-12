# Global Macro Research Assistant - 架构记录

## 1. 产品边界

系统面向需要阅读全球宏观公开报告的研究者与学习者，回答增长、通胀、贸易、商品、风险因素和预测修订问题。首版不提供投资、交易或资产配置建议，不抓取未经授权的付费研报，不接入实时行情或自动交易。

公共报告与未来的用户私有报告必须在数据权限层隔离，不能只依靠提示词隔离。

## 2. 当前请求数据流

```text
前端 Next.js
    -> POST /api/v1/chat
    -> FastAPI main.chat
       -> 版本比较路由
       -> 宏观风险路由
       -> 单一事实路由
       -> 受限的旧 grounded Agent fallback
    -> 查询规划器
    -> PostgreSQL 全文检索 + pgvector 向量检索
    -> RRF 混合排序
    -> EvidenceBundle（固定证据、确定性事实、检索摘要）
    -> 确定性计算 / 固定证据交给 PydanticAI Agent
    -> ChatResponse：answer、citations、confidence、mode、comparison、disclaimer
```

版本比较路线在应用层确定两个报告版本，并由代码提取 `World` 行的 2026f 数值；OECD Interim 的 `World` 表格行也由独立确定性解析器提取 2026 列；百分点变化由代码计算，避免模型自行计算。表格未召回时返回稳定的业务错误，不泄漏为 HTTP 500。

## 3. 当前路由

### 单一事实路线

适合“某个版本的全球 GDP 增长预测是多少”这类问题。查询规划器生成简短英文关键词和可选报告版本，混合检索服务分别执行全文检索、向量检索，再使用 RRF 合并结果。

### 版本比较路线

适合明确提供两个报告版本的问题。流程固定检索旧版本和新版本，提取结构化数字，计算 `new - old`，然后返回两条页码级引用和 `comparison` 字段。

### 宏观风险路线

```text
风险问题
    -> 校验 institution + report_series + report_version
    -> 固定四类风险子查询
    -> 每个子查询执行全文 + 向量检索
    -> RRF、chunk 去重和每主题证据预算
    -> 受控 Agent 输出 1-4 项结构化风险
```

当前四类子查询为增长下行、通胀与政策、贸易与地缘政治、金融稳定与债务。风险回答中的 `source_ids` 必须来自本次 `EvidenceBundle`，标题、URL、页码和摘录由后端 canonical citation 回填。

## 4. 模型生命周期

`backend/app/services/model_status.py` 在进程内记录 BGE-M3 状态：

```text
not_loaded -> loading -> ready
                       \-> failed
```

`VectorSearchService` 在模型初始化前后更新状态。模型加载失败时抛出 `EmbeddingModelInitializationError`，API 层统一转换为 503。单事实和版本比较路线共享一个混合检索服务，避免重复加载模型。

这是延迟加载：后端启动不会立即加载 BGE-M3，第一次需要向量检索的问题会触发加载；前端会显示“正在准备本地检索模型”。

## 5. 健康检查与错误边界

| 接口 | 作用 |
| --- | --- |
| `GET /api/v1/health` | 进程存活检查，并返回当前 embedding_model 状态。 |
| `GET /api/v1/health/ready` | 实际连接 PostgreSQL，并返回数据库和模型状态。模型尚未加载时返回 `degraded`。 |
| `POST /api/v1/chat` | 执行受控研究路线；数据库或模型初始化异常返回稳定的 HTTP 503。 |

错误码包括：

- `research_database_unavailable`：PostgreSQL 无法连接；
- `embedding_model_unavailable`：BGE-M3 初始化失败；
- `agent_budget_exceeded`：Agent 运行预算耗尽。
- `comparison_evidence_unavailable`：版本比较没有找到足够的确定性表格证据；
- `model_service_unavailable`：模型有限重试后仍不可用。

Fact Audit 在 Bundle 上只检查低歧义的结构化数据：单事实的指标/数值/单位/年份与 citation，版本比较的两份事实、报告版本与 new - old 百分点计算，以及风险条目的 source_id 与 citation 集合。它不会用字符串规则理解整段模型回答；审计失败会被 API 映射为稳定业务错误，避免在证据不一致时继续生成貌似可信的答案。

补充错误码：`evidence_fact_mismatch`（事实、citation 或百分点计算不一致）、`comparison_evidence_incomplete`（版本比较缺少两份同口径事实）与 `risk_evidence_unavailable`（风险条目与本次 Bundle 不一致或没有证据）。

## 6. 数据层

当前 PostgreSQL 表：

| 表 | 职责 |
| --- | --- |
| `source_documents` | 机构、报告系列、版本、发布日期、URL、哈希等文档元数据。 |
| `document_chunks` | 文本、页码、chunk 顺序、token_count 和 1024 维 embedding。 |
| `ingestion_runs` | 下载、解析、切块和入库任务状态及错误信息。 |

当前真实语料目录包含 19 份报告，覆盖 BIS、IEA、IMF、OECD 和 World Bank；其中 v0.2.0 新增 AI 5 份和新能源汽车 5 份报告，共计 6551 个 chunk/embedding。World Bank GEP 2026-01 和 2026-06 分别有 727、791 个 chunk，其他报告的 chunk 数由报告目录查询返回。

PostgreSQL 使用 `tsvector + GIN` 做全文检索，pgvector 做余弦距离语义检索，RRF 只融合两路排名，不直接比较两个不同量纲的原始分数。FastAPI lifespan 会创建并在关闭时释放进程级同步 Psycopg 连接池；数据库不可用仍由 `/health/ready` 和聊天接口映射为稳定 503。全文候选数最多 20，向量候选数最多 100，默认向量侧使用 `max(全文候选数, 20, 最终返回数 × 4)`，但两路都保留完整三维报告身份过滤。

`infra/postgres/migrations/004_add_document_chunks_embedding_hnsw_idx.sql` 为 pgvector HNSW 索引迁移。因为 `CREATE INDEX CONCURRENTLY` 不能在事务中执行，必须通过 `scripts/apply_hnsw_index.py` 使用独立 autocommit 连接执行；脚本会拒绝无效索引并检查访问方法、余弦操作符类和 partial predicate。Compose 对 `migrations/` 的挂载不会自动执行该迁移。

## 7. API 与前端

`backend/app/schemas.py` 定义 `ChatRequest`、`Citation`、`GlobalGrowthComparison` 和 `ChatResponse`。前端通过 `NEXT_PUBLIC_API_BASE_URL` 请求后端，默认地址为 `http://127.0.0.1:8000`。

受控 Agent 的单事实 validator 会清空 `comparison` 和 `risk_analysis`，确保模型不能把其他路线的结构化字段带入单事实响应。普通 grounded 路线最多允许 7 次受控检索 Tool 调用和 6 次模型请求，以覆盖改写问法中已观测到的 `1 + 2 + 2 + 2` 并行检索批次，同时保持明确资源上限。模型 API 错误、瞬态结构化输出错误和单次请求超时（默认 60 秒）都使用有限重试；重试耗尽后由 API 返回 `model_service_unavailable` 和 HTTP 503。超时会在 Harness 的安全 trace 中归类为 `model`，不会记录用户问题或异常原文。

前端当前支持：聊天输入、加载状态、错误恢复提示、来源折叠、页码引用、版本比较卡片、结构化风险卡片、回答类型标签、证据快捷导航、可信报告范围卡片和固定免责声明。报告范围只消费 `/api/v1/reports` 返回的目录，不自行推断数据库内容；用户可以一键复制当前回答的引用，单条来源链接始终使用后端回填的官方 URL。报告身份不足、证据不足和 Fact Audit 错误会显示为可恢复提示，指导用户补全机构、报告系列与版本。

仅在 `NODE_ENV=development` 且显式设置 `NEXT_PUBLIC_RESEARCH_DEBUG=true` 时，前端才显示安全研究摘要（路线、证据数量、输出模式、置信度）。该摘要不接收或显示用户问题全文、PDF 正文、密钥、异常原文或内部 trace。

当前前端已经完成第一版研究工作台：页面和中间会话区使用固定视口高度与独立滚动，左侧会话列表不再随长回答增长；会话、消息、标题和更新时间保存在浏览器 `localStorage` 的 `global-macro-rag:conversations:v1` 中。首条问题自动生成标题，用户手动重命名后不再被覆盖。`POST /api/v1/chat` 尚未接收 `conversation_id`，因此 localStorage 历史目前只保证前端展示和恢复，不代表 Agent 已获得后端多轮上下文。

## 8. Research Harness

`backend/app/research_harness.py` 是当前后端研究请求的统一编排层。它借鉴 Runner/Orchestrator、guardrail 和显式分支的设计，将请求按“版本比较 → 宏观风险 → 单一事实 → 普通 grounded”顺序选择路线，再通过依赖注入的 handler 执行业务路线。具体路线仍由 `query_planner.py`、RAG 服务和受控 Agent 负责，Harness 不直接连接数据库或决定报告身份。

所有路线返回 HTTP 响应前都会经过共享输出审计：必须是 `grounded`、使用固定免责声明、引用包含真实标题和 URL，且版本比较与风险结构不能同时出现。Harness 现在为开始、完成和失败各记录一条安全 trace：`trace_id`、路线、状态、耗时、引用数量和有限失败类别。trace 明确不包含问题正文、PDF 正文、异常原文、密钥或连接串；失败类别仅为 routing、retrieval、fact_audit、model、database、contract 和 unknown。

设计参考了 [OpenAI Agents SDK 的 Runner 与 guardrails](https://openai.github.io/openai-agents-python/running_agents/)、[OpenAI Agents SDK tracing](https://openai.github.io/openai-agents-python/tracing/)、[Pydantic Graph 的显式 decision nodes](https://ai.pydantic.dev/graph/beta/decisions/) 和 [LangGraph 的状态化编排能力](https://langchain-ai.github.io/langgraph/reference/)，但当前实现不新增这些框架依赖。

v0.2.0 的第一项架构升级已实现内部 `EvidenceBundle`：单事实、版本比较和宏观风险路线都以它保存真实 chunk 身份、报告三维身份、页码、官方 URL、摘录和检索 provenance。版本比较还把代码提取的数值保存为 `DeterministicFact`。Bundle 是引用白名单和 canonical metadata 的唯一来源；它仅在后端内部流转，因此现有 `ChatResponse` API 保持兼容。后续 Fact Audit 会在此契约上验证数值、年份、单位、版本和 citation 一致性。

## 9. 会话与多轮上下文计划

会话能力分为两个阶段：

1. 前端 MVP：已完成会话 ID、标题、消息列表、创建时间和更新时间，支持新建、切换、删除，并使用 `localStorage` 持久化；
2. 后端产品化：增加会话和消息数据模型，`ChatRequest` 携带 `conversation_id`，服务端按会话加载上下文，并在用户登录后增加权限过滤。

前端保存历史不等于 Agent 自动获得上下文。只有前后端共同传递并验证会话身份，后端检索和回答路线才能安全使用历史消息。

## 10. 后续架构计划

1. 后端多轮上下文和会话持久化；
2. 多轮评测、质量指标和回归门禁；
3. 19 份报告批量摄取的幂等集成复验已完成，后续维护验证脚本；
4. 区域增长和结构化指标路线；
5. 用户、私有文档、权限隔离和部署发布。

## 11. 开源运行与数据边界

根目录 `README.md` 是开发者入口，负责说明本地环境、启动、测试、评测和报告准备方式；`CONTRIBUTING.md`、`SECURITY.md` 和 `doc/OPEN_SOURCE_READINESS.md` 分别负责贡献流程、安全/资料边界和发布状态与后续检查。当前 Compose 只负责 PostgreSQL + pgvector，不代表完整应用已经容器化。

报告 PDF 不进入 Git 仓库。仓库保留报告 metadata、官方来源 URL 和评测语料清单；使用者需要从官方来源准备本地 PDF，并通过统一入库入口完成路径、metadata、SHA-256、解析、分块、向量和完整性检查。`data/raw/*.pdf`、`data/processed/` 和数据库备份均属于本地或可重新生成数据。

`.env` 中的 DeepSeek API Key 和数据库凭据只用于本地后端，`.env.example` 只提供变量名和占位值。前端通过 `NEXT_PUBLIC_API_BASE_URL` 调用 HTTP API，不能读取服务端密钥，也不能直接访问数据库。前端当前使用浏览器 `localStorage` 保存展示用会话；这不等于服务端会话持久化、身份认证或权限隔离。

项目代码当前采用 MIT License；但该许可证只覆盖项目作者拥有版权的代码和文档，不自动覆盖外部报告 PDF、报告正文、第三方模型或其他外部资料。`environment.yml` 和 GitHub Actions CI 已加入仓库；项目仍尚未实现用户登录、私有资料权限过滤和后端 `conversation_id` 多轮上下文，因此开源准备文档将这些内容明确列为后续里程碑，而不是隐藏在架构描述之外。
