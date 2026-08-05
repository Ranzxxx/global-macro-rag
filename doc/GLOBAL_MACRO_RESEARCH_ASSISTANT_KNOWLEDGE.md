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

当前数据库目录已经确认 9 份报告，覆盖 BIS、IMF、OECD 和 World Bank。已完成的两份 World Bank GEP 为：

- 2026-01：727 个 chunk、727 个 embedding；
- 2026-06：791 个 chunk、791 个 embedding。

其余报告也已有对应的 raw PDF、metadata 及 pages/chunks 中间产物；数据库目录查询已确认 9 份报告均有报告记录和 chunk 数量。

## 3. 检索心智模型

```text
全文检索：擅长精确术语、数值、版本和表格关键词
向量检索：擅长跨语言和语义相似表达
RRF：融合两路排名，避免直接混合不同量纲的分数
路由器：决定问题应进入哪条受控研究流程
```

当前已实现单一事实、版本比较和宏观风险三条受控路线。宏观风险路线使用四个固定子查询，在同一报告身份范围内执行混合检索，再去重和结构化输出。

## 4. Agent 与 API 边界

- `main.py`：HTTP、路由、CORS、健康检查和异常映射；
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

提示词只能表达期望，不能替代约束。固定免责声明、来源、页码和版本等要求必须由 Pydantic Schema、后端回填和确定性代码共同保证。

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

1. 使用真实 DeepSeek 重跑修复后的 15 条基线，并增加多次运行稳定率；
2. 9 份报告批量入库的幂等集成复验；
3. 区域分析和结构化指标路线，并新增区域评测问题；
4. 用户上传私有 PDF 和权限隔离；
5. 部署、GitHub Actions、README 和开源发布。

## 8. 小型评测模式

当前评测由 `scripts/run_small_evaluation.py` 驱动，使用 `tests/evaluation/data/small_golden.jsonl` 和 `corpus_manifest.json`。评测执行调用现有 `/api/v1/chat` 和真实 DeepSeek，但引用、身份、页码、数值、拒答和风险结构由确定性规则评分。真实模型评测应记录每次运行的模型、代码版本、语料快照、状态码和原始结果；不能把一次通过率直接当成模型的稳定质量。
