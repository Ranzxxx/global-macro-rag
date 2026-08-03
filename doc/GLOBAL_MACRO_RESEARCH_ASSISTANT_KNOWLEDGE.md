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

当前已经完成两份 World Bank GEP：

- 2026-01：727 个 chunk、727 个 embedding；
- 2026-06：791 个 chunk、791 个 embedding。

当前只有这两份 PDF 在 `data/raw`；“7 份报告”任务还缺少另外 5 份报告的清单或官方链接，不能凭空猜测下载。

## 3. 检索心智模型

```text
全文检索：擅长精确术语、数值、版本和表格关键词
向量检索：擅长跨语言和语义相似表达
RRF：融合两路排名，避免直接混合不同量纲的分数
路由器：决定问题应进入哪条受控研究流程
```

当前已实现单一事实和版本比较两条路线。下一步是宏观风险分析路线，使用有限数量的子查询合并证据。

## 4. Agent 与 API 边界

- `main.py`：HTTP、路由、CORS、健康检查和异常映射；
- `query_planner.py`：识别问题类型并生成受控查询计划；
- `controlled_macro_agent.py`：基于固定证据生成 grounded 回答；
- `version_comparison.py`：版本比较 API 适配；
- `report_search.py`：PostgreSQL 全文检索；
- `vector_search.py`：BGE-M3 embedding 和 pgvector 检索；
- `hybrid_search.py`：全文、向量和 RRF；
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

用户决定先增加整体 RAG 复杂度，再开展正式评测。当前顺序为：

1. 宏观风险分析多子查询路线；
2. 区域分析和结构化指标路线；
3. 通用多报告下载、解析、入库和向量化；
4. 用户上传私有 PDF 和权限隔离；
5. 至少 40 条人工标注问题集与质量评测；
6. 部署、GitHub Actions、README 和开源发布。

