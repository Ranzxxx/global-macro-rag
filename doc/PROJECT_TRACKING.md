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
| 当前阶段 | 核心 RAG、前后端稳定性和首版宏观风险受控路线已实现，正在建立当前 9 份报告上的小型质量基线。 |
| 下一学习目标 | 先根据小型评测暴露的问题收紧版本比较、结构化输出和表格数值抽取，再扩展区域增长和结构化指标路线。 |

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

测试输出中曾出现 `.pytest_cache` 目录权限警告；该警告不影响测试结果。

## 当前未完成

- [ ] 区域增长和结构化宏观指标路线。
- [ ] 对 9 份报告执行完整的批量入库端到端复验，并补充幂等重跑的集成证据。
- [ ] 用户登录、聊天历史、用户上传 PDF 和公共/私有资料隔离。
- [ ] 对修复后的 15 条评测执行多轮重复运行，记录稳定通过率。
- [ ] Docker 化完整应用、部署、GitHub Actions 和开源 README。

## 路线图

| 阶段 | 状态 | 目标 |
| --- | --- | --- |
| 需求与设计 | 已完成首版设计 | 明确全球宏观公开报告研究助手的边界和验收目标。 |
| PydanticAI 学习 | 核心闭环已完成 | 将类型化 Agent、Tool、Dependency、校验和测试连接到项目。 |
| 真实 RAG 数据层 | 已完成两份报告闭环 | 完成 PDF、页码、chunk、向量和 PostgreSQL 入库。 |
| 受控混合检索 | 已完成单事实与版本比较 | 全文 + 向量 + RRF，并由应用层路由。 |
| 稳定性 | 已完成首轮 | 数据库就绪、模型状态、503 错误和前端恢复提示。 |
| 研究能力扩展 | 进行中 | 宏观风险首版已完成，下一步扩展区域和结构化指标路线。 |
| 质量评测 | 修复后首轮通过 | 15 条问题、9 份报告快照、真实 DeepSeek 全量运行和全自动规则评分已完成；下一步测量多轮稳定通过率。 |
| 产品化与发布 | 未开始 | 登录、私有资料库、部署、开源文档和演示。 |

## 当前阻塞项

没有评测框架层面的技术阻塞。四个首轮问题已经完成代码修复，修复后 15 条真实评测全部通过；真实 DeepSeek 的多次运行稳定率尚待测量。区域路线暂不加入当前评测集。
