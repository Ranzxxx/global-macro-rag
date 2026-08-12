# Global Macro Research Assistant - 项目跟踪

## 项目上下文

| 项目项 | 当前记录 |
| --- | --- |
| 项目目标 | 构建一个可公开部署、可开源的全球宏观公开报告研究助手，回答带来源、版本、页码和计算过程的研究问题。 |
| 学习者水平 | 学习驱动的项目开发阶段；已完成 PydanticAI 2.x 与 FastAPI 最小闭环。 |
| 主技术栈 | Python 3.12、FastAPI 0.139.2、Uvicorn 0.51.0、PydanticAI 2.13.0、DeepSeek V4 Flash、PostgreSQL 16 + pgvector 0.8.5、BGE-M3、Next.js 16.2.12、React 19.2.4、TypeScript 5.9.3。 |
| Conda 环境 | `global-macro-rag`。 |
| 后端启动 | `python -m uvicorn backend.app.main:app`（项目根目录；开发时可加 `--reload`）。 |
| 前端启动 | `cd frontend; npm run dev`。 |
| 标准测试 | `python -m pytest tests -q`；前端为 `npm run lint` 和 `npm run build`。 |
| 当前阶段 | `v0.2.0` 阶段 4（可观测性与评测）已通过 PR #18 合入 main；阶段 5（研究工作台与发布）已完成本地验证，等待独立 PR 的 CI/合并与最终发布门槛。 |
| 下一学习目标 | 在不扩展到多轮会话或区域路线的前提下，完成 v0.2.0 发布门槛、tag 与 GitHub Release。 |

## 当前已完成

- [x] 确定全球宏观研究助手的产品边界和技术栈。
- [x] 完成 PydanticAI 2.x 核心学习：输出、Tool、Dependency、Capability、Toolset、校验、异步和测试模型。
- [x] 建立 FastAPI 健康检查、聊天接口和 CORS 配置。
- [x] 使用 Docker 启动并验证 PostgreSQL + pgvector。
- [x] 下载、提取、切分 World Bank GEP 2026-01 和 2026-06 两份 PDF。
- [x] 两份报告写入 PostgreSQL：2026-01 为 727 个 chunk，2026-06 为 791 个 chunk。
- [x] 两份报告的全部 1518 个 chunk 均已生成 1024 维 embedding，数据库中 pending chunk 为 0。
- [x] 实现 PostgreSQL 全文检索、pgvector 语义检索和 RRF 混合检索。
- [x] 实现受控单事实路线和全球增长版本比较路线。
- [x] 实现页码级 Citation 和版本比较结构化字段。
- [x] 前端完成聊天界面、来源折叠、版本比较卡片和前后端连接。
- [x] 增加数据库就绪检查、BGE-M3 状态检查和稳定的 503 错误映射。
- [x] 增加前后端一键启动/停止脚本：`scripts/start-dev.ps1`、`scripts/stop-dev.ps1`。
- [x] 将报告检索绑定到 `institution + report_series + report_version`，并新增实时报告目录接口。
- [x] 实现宏观风险受控路线：固定四类子查询、混合检索、chunk 去重、结构化风险输出和前端风险卡片。
- [x] 将本地 PDF 入库入口抽象为通用 `ingestion.run_pdf_ingestion`，支持元数据、哈希、原子文件和文档范围向量化。
- [x] 在 `test/small-rag-evaluation` 分支建立 15 条金标准问题、9 份报告快照和全自动评分器，并完成第一轮真实 DeepSeek 基线。
- [x] 根据评测基线修复版本比较的表格召回与错误边界、单事实结构化字段泄漏、OECD Interim 表格数值抽取和模型瞬态失败处理。
- [x] 完成前端研究体验小迭代：回答类型标签、核心结论层级、证据快捷导航、分阶段加载状态和失败重试。
- [x] 完成研究工作台第一版：固定滚动布局、localStorage 会话管理、自动标题、手动重命名、新建、切换和删除。
- [x] 建立本地项目面试问题准备文档；该文件已加入 `.gitignore`，不提交到 GitHub。
- [x] 补齐开源准备第一版：根目录 README、贡献指南、安全说明、`.env.example`、前端 README 和开源准备清单。
- [x] 完成 Research Harness 第一版：统一路线选择、handler 编排、公共输出审计和安全运行 trace。

## 当前验证证据

| 项目 | 已验证结果 |
| --- | --- |
| PostgreSQL | Docker Compose 容器可启动，pgvector 扩展为 0.8.5。 |
| 报告入库 | `source_documents` 中有 2026-01、2026-06 两个版本；对应 chunk 数为 727、791。 |
| 向量状态 | 两个版本分别有 727、791 个非空 embedding，pending 均为 0；向量维度为 1024。 |
| 报告目录 | PostgreSQL 实际返回 9 份报告，覆盖 BIS、IMF、OECD 和 World Bank。 |
| 版本比较 | 2026-01 全球 GDP 预测 2.6%，2026-06 为 2.5%，变化为 -0.1 个百分点。 |
| 宏观风险检索 | 真实 BGE-M3 + pgvector + RRF smoke test 返回 11 个去重证据，四个子查询结果均过滤到 World Bank GEP 2026-06。 |
| API 就绪检查 | `/api/v1/health/ready` 可返回数据库与 embedding_model 状态。 |
| 后端稳定性测试 | 模型状态、数据库错误、模型错误和路由测试组成的目标套件结果为 `5 passed`。 |
| 前端质量门禁 | `npm run lint` 和 `npm run build` 均通过。 |
| 前端实际连接 | 浏览器已通过 `/api/v1/chat` 获得 grounded 回答和 World Bank 页码引用。 |
| 小型评测数据 | `--validate-only` 已验证 15 条问题、9 份报告，哈希、chunk 数和 embedding 数与快照一致。 |
| 真实 DeepSeek 基线 | 全量原始运行 8/15；按最终评分规则重评分为 10/15（66.67%）；3 条修正后重点用例复核为 3/3。 |
| 评测问题修复验证 | 修复相关 focused tests 为 `12 passed`；`compileall backend` 通过；导入 `backend.app.main` 时未提前加载 Torch。 |
| 修复后真实链路 | PostgreSQL 健康；完整后端测试 `32 passed`；版本比较与 OECD Interim 补测 `3/3`，此前同批 IMF 单事实和 BIS 风险均通过。 |
| 修复后完整评测 | 2026-08-05 使用真实 DeepSeek、9 份报告快照和提交 `ce9bd1d` 运行 15 条，结果 `15/15`，通过率 `100%`。 |
| 前端研究体验 | `frontend/app/page.tsx` 与 `page.module.css` 已完成回答、证据、加载和错误状态改造；`npm run lint`、`npm run build` 均通过。 |
| 核心 RAG smoke test | 真实 PostgreSQL + BGE-M3 + pgvector + RRF：单事实、版本比较、宏观风险三条路线均通过；风险路线返回 11 个去重证据并覆盖 4 类主题。 |
| 代表性真实 Agent 验证 | 2026-08-07 使用真实 DeepSeek、当前 9 份报告，单事实/版本比较/宏观风险 `3/3`，通过率 `100%`。 |
| 9 份报告批量入库 | `scripts/verify_corpus_ingestion.py --repeat 2` 验证 9 份本地 PDF、metadata、SHA-256、数据库快照、4062/4062 embedding 和最近 ingestion_runs；两轮共 18 次均安全 `skipped`。 |
| 开源发布基础设施 | 根目录 README、CONTRIBUTING、SECURITY、`.env.example`、前端 README、MIT `LICENSE`、`environment.yml`、`requirements-ci.txt`、`doc/DATA_SOURCES.md` 和 GitHub Actions 已补齐；`v0.1.0` Release 已发布，仓库已公开。 |
| v0.2.0 语料扩展 | 2026-08-12 从 OECD、BIS、World Bank 与 IEA 官方 PDF 下载 AI 5 份和新能源汽车 5 份，SHA-256、metadata、`source_documents`、chunk、1024 维 embedding 与 `ingestion_runs` 均已验证。新增 2489 个 chunk；当前共 19 份报告、6551 个 chunk/embedding。 |
| v0.2.0 幂等性 | `python scripts/verify_corpus_ingestion.py --repeat 2` 对 19 份报告运行 38 次；全部返回 `skipped`，数据库快照、哈希、chunk、embedding 与最近 `ingestion_runs` 一致。 |
| v0.2.0 检索回归 | 2026-08-12 在 19 份报告快照运行 15 条无模型检索评测；RRF Recall@5/10/20 均为 100%，身份匹配率和 4 条空结果控制用例通过率均为 100%，未低于 v0.1 基线。 |
| v0.2.0 代码验证 | 阶段 1 下载器单元测试通过；完整 Python 测试为 `54 passed, 1 skipped`，`compileall backend ingestion scripts` 通过。 |
| v0.2.0 EvidenceBundle | 单事实、版本比较和宏观风险路线已改为由内部 Bundle 构造 canonical citation；版本比较同时记录 `metric/value/unit/forecast_year/source_ids`。无数据库、无真实模型测试为 `58 passed, 1 skipped`，`compileall backend/app tests` 通过。 |
| v0.2.0 Fact Audit | 结构化审计覆盖单事实、版本比较和宏观风险；API 使用 `evidence_fact_mismatch`、`comparison_evidence_incomplete`、`risk_evidence_unavailable` 映射一致性失败。focused tests 为 `25 passed`；最终完整测试为 `67 passed, 1 skipped`，`compileall backend/app tests` 通过。 |
| v0.2.0 可观测性与评测 | Harness 记录不含问题/PDF/异常原文的安全 trace 和失败分类。2026-08-12 实测旧 15 条 RRF Recall@5/10/20 均为 100%，身份与空结果控制均为 100%；新增 AI 5 条 + 新能源汽车 5 条主题检索基线为 RRF Recall@5 20%、@10 40%、@20 60%，身份匹配 100%。主题集是首次透明基线，不应误表述为达到旧全球增长集的质量。 |
| v0.2.0 研究工作台 | 可信报告范围卡片消费实时报告目录；页面展示 AI / 新能源汽车主题边界和报告消歧提示；来源可复制为页码级官方引用。安全研究摘要仅在开发模式且 `NEXT_PUBLIC_RESEARCH_DEBUG=true` 时显示，且不包含问题、PDF、密钥、异常原文或内部 trace。2026-08-12 已完成浏览器实际渲染检查，`npm run lint` 与 `npm run build` 通过。 |

测试输出中曾出现 `.pytest_cache` 目录权限警告；该警告不影响测试结果。

## 当前未完成

- [ ] 区域增长和结构化宏观指标路线。
- [ ] 增加后端 `conversation_id` 和真正的多轮上下文。
- [ ] 用户登录、聊天历史、用户上传 PDF 和公共/私有资料隔离。
- [ ] 对修复后的 15 条评测执行多轮重复运行，记录稳定通过率。
- [x] 导出或锁定 Python 依赖，提供当前 Conda 环境和 CI 安装集。
- [x] 增加 GitHub Actions，建立测试、编译和前端构建门禁。
- [x] 明确 9 份报告的官方来源、哈希和不随仓库分发的资料边界。
- [x] 完成 `v0.1.0` tag、GitHub Release 和公开化前后审计。
- [x] Research Harness 第一版通过 focused tests，保留现有三条业务路线和稳定错误映射。
- [x] 新增不调用 DeepSeek 的检索级评测运行器，复用 15 条金标准以衡量全文、向量与 RRF 的 Recall、MRR、身份过滤和延迟；已在 `macro-corpus-2026-08-04` 的 9 份报告快照完成首次真实基线：RRF 在 11 条可回答用例的 Recall@5/10/20 均为 100%，身份过滤和 4 条控制用例均为 100%。
- [x] 建立同步 PostgreSQL 连接池、独立向量候选策略和可验证 HNSW 索引迁移；本地 pgvector 0.8.5 已创建 `document_chunks_embedding_hnsw_idx`，完整 15 条检索复测保持 RRF Recall@5/10/20、身份过滤和控制用例均为 100%。
- [x] 完成 v0.2.0 阶段 1：新增 AI 5 篇和新能源汽车 5 篇官方宏观报告，19 份报告语料快照、6551/6551 embedding、`ingestion_runs` 与两轮幂等重跑均已验证。
- [x] 完成 v0.2.0 阶段 2 的本地实现与测试：建立 EvidenceBundle，统一三条受控路线的证据/citation 边界与版本比较确定性事实；待 PR CI 通过后合并 main。
- [x] 完成 v0.2.0 阶段 2：EvidenceBundle 已经 PR #16、Backend tests 与 Frontend checks 后 squash merge 到 main。
- [x] 完成 v0.2.0 阶段 3 的本地 Fact Audit 实现与反例测试；待 PR CI 通过后合并 main。
- [x] 完成 v0.2.0 阶段 3：Fact Audit 已经 PR #17、Backend tests 与 Frontend checks 后 squash merge 到 main。
- [x] 完成 v0.2.0 阶段 4 的本地安全 trace、失败分类与 10 条 AI/新能源汽车主题检索评测；已通过 PR #18、Backend tests 与 Frontend checks 后 squash merge 到 main。
- [x] 完成 v0.2.0 阶段 5 的本地研究工作台优化：可信范围、消歧提示、引用复制、可恢复错误与开发模式安全摘要；待独立 PR CI 通过后合并 main。
- [ ] 完成 `v0.2.0`：AI 5 篇 + 新能源汽车 5 篇官方宏观语料、EvidenceBundle、事实审计、可观测评测、研究工作台优化与发布。
- [x] 完成 v0.2.0 阶段 0 的 GitHub CLI 授权与自动 PR/merge 脚本准备；已验证账号对仓库有 admin/push 权限。当前 `main` 未配置分支保护，自动化仍会等待 CI checks 后合并，并对 GitHub HTTP 502/503/504 作有限重试。

## 路线图

| 阶段 | 状态 | 目标 |
| --- | --- | --- |
| 需求与设计 | 已完成首版设计 | 明确全球宏观公开报告研究助手的边界和验收目标。 |
| PydanticAI 学习 | 核心闭环已完成 | 将类型化 Agent、Tool、Dependency、校验和测试连接到项目。 |
| 真实 RAG 数据层 | 已完成两份报告闭环 | 完成 PDF、页码、chunk、向量和 PostgreSQL 入库。 |
| 受控混合检索 | 已完成单事实与版本比较 | 全文 + 向量 + RRF，并由应用层路由。 |
| 稳定性 | 已完成首轮 | 数据库就绪、模型状态、503 错误和前端恢复提示。 |
| 前端产品化 | 第一阶段已完成 | 工作区独立滚动和 localStorage 会话 MVP 已完成；下一步是后端多轮上下文。 |
| 研究能力扩展 | 排队中 | 宏观风险首版已完成；区域增长和结构化指标路线在会话与评测稳定后推进。 |
| 质量评测 | 修复后首轮通过 | 15 条问题、9 份报告快照、真实 DeepSeek 全量运行和全自动规则评分已完成；下一步测量多轮稳定通过率。 |
| 产品化与发布 | `v0.1.0` tag、GitHub Release 和公开化审计已完成 | 后续聚焦后端多轮上下文、评测稳定率和权限隔离。 |

## 当前阻塞项

当前核心 RAG 链路、9 份报告批量入库、前端研究工作台、开源文档、MIT 许可证、依赖导出、CI 和 `v0.1.0` 公开发布没有新的阻塞。区域路线、多轮上下文和权限隔离继续属于后续产品阶段。
