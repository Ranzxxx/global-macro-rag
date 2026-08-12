# Global Macro Research Assistant - 知识库

## 1. 当前环境基线

学习者当前使用 Conda 环境 `global-macro-rag`。已验证的主要包包括：PydanticAI 2.13.0、FastAPI 0.139.2、Uvicorn 0.51.0、pypdf 6.14.2、psycopg 3.3.4、PyTorch 2.11.0+cu128、FlagEmbedding，以及 Next.js 16.2.12、React 19.2.4、TypeScript 5.9.3。

新增依赖必须遵守：用途说明 → 安装 → 版本/import 验证 → 最小运行验证。

## 2. RAG 数据处理基线

```text
官方 PDF
    -> metadata.json + SHA-256
    -> pypdf 逐页提取
    -> 保留页码的 chunk
    -> PostgreSQL document_chunks
    -> BGE-M3 1024 维向量
    -> pgvector + 全文检索
```

初版数据库目录曾确认 9 份报告，覆盖 BIS、IMF、OECD 和 World Bank。v0.2.0 阶段 1 又新增 5 份 AI 和 5 份新能源汽车官方报告，当前目录为 19 份，覆盖 BIS、IEA、IMF、OECD 和 World Bank，共 6551 个 chunk 与 1024 维 embedding。已完成的两份 World Bank GEP 为：

- 2026-01：727 个 chunk、727 个 embedding；
- 2026-06：791 个 chunk、791 个 embedding。

其余报告也已有对应的 raw PDF、metadata 及 pages/chunks 中间产物；2026-08-12 的两轮重跑证明 19 份报告均可按 SHA-256 幂等跳过，并保留 `ingestion_runs` 审计记录。

## 3. 检索心智模型

```text
全文检索：擅长精确术语、数值、版本和表格关键词
向量检索：擅长跨语言和语义相似表达
RRF：融合两路排名，避免直接混合不同量纲的分数
路由器：决定问题应进入哪条受控研究流程
```

可扩展性不会改变这个职责分工。连接池减少的是建立数据库连接的开销，不会让同步查询自动变成异步；HNSW 让向量检索变为近似搜索，必须始终用固定评测集确认它没有降低 Recall。对严格报告身份过滤，向量侧需要独立、受上限约束的候选数，再交给 RRF 排序，不能为使用索引而取消过滤。

当前已实现单一事实、版本比较和宏观风险三条受控路线。宏观风险路线使用四个固定子查询，在同一报告身份范围内执行混合检索，再去重和结构化输出。

## 4. Agent 与 API 边界

- `main.py`：HTTP、路由、CORS、健康检查和异常映射；
- `research_harness.py`：统一路线选择、handler 编排、公共输出审计和安全运行 trace；
- `query_planner.py`：识别问题类型并生成受控查询计划；
- `controlled_macro_agent.py`：基于固定证据生成 grounded 回答；
- `version_comparison.py`：版本比较 API 适配；
- `model_runtime.py`：模型 API 和瞬态结构化输出的有限重试；
- `services/global_growth_extraction.py`：`2026f` 与 OECD Interim 表格的确定性增长数字抽取；
- `services/global_growth_errors.py`：版本比较证据不足的稳定业务异常；
- `report_search.py`：PostgreSQL 全文检索；
- `vector_search.py`：BGE-M3 embedding 和 pgvector 检索；
- `hybrid_search.py`：全文、向量和 RRF；
- `macro_risk_search.py`：固定风险子查询、同报告过滤和证据去重；
- `controlled_risk_agent.py`：只基于固定风险证据生成结构化风险回答；
- `model_status.py`：BGE-M3 生命周期状态；
- `schemas.py`：HTTP 契约和结构化输出。

提示词只能表达期望，不能替代约束。固定免责声明、来源、页码和版本等要求必须由 Pydantic Schema、后端回填、确定性代码和 Research Harness 共同保证。Harness 第一版只负责统一编排和跨路线契约，尚未持久化 EvidenceBundle 或多轮状态。

## 5. 稳定性模式

数据库与模型是 RAG 的运行依赖，因此需要区分：

```text
/health       = 进程是否存活
/health/ready = 数据库和模型是否可用
/chat         = 实际研究请求
```

底层异常不直接返回给用户：

- 数据库连接错误 → `research_database_unavailable` + HTTP 503；
- BGE-M3 初始化错误 → `embedding_model_unavailable` + HTTP 503；
- Agent 预算耗尽 → `agent_budget_exceeded` + HTTP 503。
- 版本比较证据不足 → `comparison_evidence_unavailable` + HTTP 422；
- 模型有限重试后仍失败 → `model_service_unavailable` + HTTP 503。

前端按错误码显示恢复提示，数据库错误会提示 `docker compose up -d`，模型首次加载会显示准备状态。

## 6. 测试约定

测试是工程支持，不是当前主课程。新增重要用户路径时可以直接添加 focused test，但必须说明：

1. 保护的业务风险；
2. 测试级别（unit、integration 或 API）；
3. 为什么使用 fake、mock 或 monkeypatch；
4. 关键断言证明什么；
5. 失败说明什么；
6. 通过不能证明什么。

当前已增加并验证模型状态、数据库异常、模型异常和路由测试；目标套件结果为 `5 passed`。测试使用 monkeypatch，不依赖真实 GPU、DeepSeek 或数据库。

## 7. 当前开发顺序

用户决定第一版评测固定当前 9 份报告和 15 条问题，区域路线完成后再加入区域问题。当前顺序为：

1. 修复聊天工作区滚动布局并实现第一版本地会话管理（已完成）；
2. 增加后端 `conversation_id` 和真正的多轮上下文；
3. 使用真实 DeepSeek 重复运行修复后的 15 条基线，记录稳定通过率；
4. 9 份报告批量入库的幂等集成复验（已完成首轮验证）；
5. 区域分析和结构化指标路线，并新增区域评测问题；
6. 用户上传私有 PDF 和权限隔离；
7. 开源文档第一版、MIT License、Conda 环境导出、GitHub Actions、release tag 和公开仓库（已完成）。
8. Research Harness 第一版统一路线、输出审计和安全 trace（已完成）；
9. 部署、后端多轮上下文、区域路线和权限隔离，按项目跟踪中的优先级推进。

项目面试准备单独保存在本地 `doc/PROJECT_INTERVIEW_QUESTIONS.md`，不属于公共项目文档，不应作为 GitHub 上的项目状态或架构契约引用。

## 8. 从 RAG Demo 到研究产品

当前项目已经具备受控检索、证据回填、确定性数值处理和自动评测基线，但仍需区分三个层次：

```text
回答正确
  -> 回答可追溯
  -> 回答可重复验证
  -> 用户可以持续管理和复用研究过程
```

因此，前端会话管理不仅是视觉优化。第一版可以使用 `localStorage` 保存界面历史，但真正的多轮研究需要后端接收 `conversation_id`、加载历史上下文并执行权限过滤；否则前端显示的历史不会自动成为 Agent 的有效上下文。

## 9. 小型评测模式

当前评测由 `scripts/run_small_evaluation.py` 驱动，使用 `tests/evaluation/data/small_golden.jsonl` 和 `corpus_manifest.json`。评测执行调用现有 `/api/v1/chat` 和真实 DeepSeek，但引用、身份、页码、数值、拒答和风险结构由确定性规则评分。15 条既有题目的 gold evidence 仍来自 v0.1 的 9 份报告；v0.2.0 的 19 份语料快照用于确认扩容不破坏既有基线，AI/新能源汽车专属评测题将在后续评测阶段新增。真实模型评测应记录每次运行的模型、代码版本、语料快照、状态码和原始结果；不能把一次通过率直接当成模型的稳定质量。

## 10. 开源文档与发布边界

开源文档的核心作用不是把项目包装得更完整，而是让其他开发者知道：如何运行、哪些结果已经验证、哪些资料需要自行准备、哪些能力尚不存在，以及贡献时不能触碰什么数据。根目录 README 负责快速上手，`CONTRIBUTING.md` 负责分支、测试和 Pull Request，`SECURITY.md` 负责密钥与资料边界，`doc/OPEN_SOURCE_READINESS.md` 负责发布状态与后续检查项。

本项目使用的报告是外部资料，不因“可以从网上访问”就自动拥有再分发权。PDF 不提交到 GitHub，metadata 和官方 URL 只帮助使用者按来源重新准备；使用者仍需要逐项确认来源、许可、下载方式和派生全文数据的边界。项目代码已添加 MIT `LICENSE`，可以按 MIT 条款使用，但不能把该授权扩展解释为外部报告资料的授权。

开源可复现性现在已有 `environment.yml`、CI 工作流和 19 份报告的来源边界清单；`v0.1.0` 已公开发布，但 CI 不替代真实 PostgreSQL、DeepSeek 和完整语料的本地验证。`doc/PROJECT_INTERVIEW_QUESTIONS.md` 只用于本地面试准备，已加入 `.gitignore`，不属于公共项目契约。

## 11. MIT License 知识点

MIT License 是宽松型开源许可证，核心授权包括使用、复制、修改、合并、发布、分发、再许可和销售软件副本。使用者通常只需要在副本或实质性部分中保留版权声明和许可证文本。

MIT License 还包含免责声明：软件按“现状”提供，作者不对适销性、特定用途适用性或不侵权作保证，也不承担因使用软件产生的责任。它降低了使用门槛，但并不等于放弃版权。

许可证的适用范围必须和版权范围一起判断。项目作者可以授权自己拥有版权的代码和文档，但不能通过项目的 MIT License 自动授权 World Bank、IMF、OECD、BIS 等机构的报告、PDF、商标、数据或第三方模型；这些内容仍需按照各自许可和使用条款处理。
