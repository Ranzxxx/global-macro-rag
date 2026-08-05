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
    -> 固定证据交给 PydanticAI Agent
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

当前四类子查询为增长下行、通胀与政策、贸易与地缘政治、金融稳定与债务。风险回答中的 `source_ids` 必须来自本次固定证据，标题、URL、页码和摘录由后端 canonical citation 回填。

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

## 6. 数据层

当前 PostgreSQL 表：

| 表 | 职责 |
| --- | --- |
| `source_documents` | 机构、报告系列、版本、发布日期、URL、哈希等文档元数据。 |
| `document_chunks` | 文本、页码、chunk 顺序、token_count 和 1024 维 embedding。 |
| `ingestion_runs` | 下载、解析、切块和入库任务状态及错误信息。 |

当前真实语料目录包含 9 份报告，覆盖 BIS、IMF、OECD 和 World Bank；World Bank GEP 2026-01 和 2026-06 分别有 727、791 个 chunk，其他报告的 chunk 数由报告目录查询返回。

PostgreSQL 使用 `tsvector + GIN` 做全文检索，pgvector 做余弦距离语义检索，RRF 只融合两路排名，不直接比较两个不同量纲的原始分数。

## 7. API 与前端

`backend/app/schemas.py` 定义 `ChatRequest`、`Citation`、`GlobalGrowthComparison` 和 `ChatResponse`。前端通过 `NEXT_PUBLIC_API_BASE_URL` 请求后端，默认地址为 `http://127.0.0.1:8000`。

受控 Agent 的单事实 validator 会清空 `comparison` 和 `risk_analysis`，确保模型不能把其他路线的结构化字段带入单事实响应。模型 API 错误和瞬态结构化输出错误使用有限重试；重试耗尽后由 API 返回 `model_service_unavailable` 和 HTTP 503。

前端当前支持：聊天输入、加载状态、错误恢复提示、来源折叠、页码引用、版本比较卡片、结构化风险卡片和固定免责声明。前端已通过 `npm run lint` 与 `npm run build`。

## 8. 后续架构计划

1. 区域增长和结构化指标路线；
2. 9 份报告批量摄取的幂等集成复验；
3. 用户、会话、私有文档和权限隔离；
4. 评测集、质量指标和部署发布。
