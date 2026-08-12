# v0.2.0 Research Harness 与 AI / 新能源汽车语料计划

## 1. 版本目标

`v0.2.0` 将项目从“可回答固定宏观问题的 RAG 应用”推进为“能统一管理证据、审计确定性事实、评估检索质量并解释研究范围的 Research Harness”。

本版本的主链为：

```text
官方 AI / 新能源汽车宏观报告
    -> 可重复入库与语料快照
    -> ResearchPlan
    -> EvidenceBundle
    -> 确定性事实 / 受控 Agent
    -> Fact Audit
    -> 可追溯 ChatResponse 与研究工作台
```

本版本不纳入用户登录、私有文档权限、完整后端会话记忆、区域路线、实时行情或投资建议。

## 2. GitHub 自动化前置条件

后续每个 v0.2.0 阶段都应使用 Git 分支和 Pull Request。GitHub CLI 是本机自动创建、检查和合并 PR 的标准入口。

一次性初始化：

```text
安装 GitHub CLI
-> 用户在 GitHub 网页完成一次 OAuth 授权
-> 验证仓库读写、创建 PR 和合并 PR 权限
-> 检查 CI 与 main 分支保护规则
```

授权完成后，标准流程为：

```text
创建 feat/ 或 docs/ 分支
-> 编码和验证
-> git push
-> gh pr create
-> gh pr checks --watch
-> gh pr merge --squash --delete-branch
-> 拉取并 fast-forward 本地 main
```

阶段 0 已于 2026-08-12 验证：GitHub CLI 已授权账号 `Ranzxxx`，仓库拥有
admin/push 权限且允许 squash merge。当前 `main` 没有 GitHub branch protection，
因此自动化脚本仍会主动等待已报告的 CI checks 成功，不能因保护规则缺失而跳过 CI；
对检查观察期间的 GitHub HTTP 502/503/504，脚本最多作 3 次短暂退避重试，其他失败仍会停止合并。
可复用入口为：

```powershell
# 仅创建 PR
./scripts/github_pr.ps1 -Action create -Title "feat: example" -Body "修改摘要与测试结果"

# 等已报告 CI 成功后合并并删除远端功能分支
./scripts/github_pr.ps1 -Action merge -Head feat/example
```

如果权限不足、CI 未启动/失败或出现冲突，必须停止并报告具体原因；不得绕过分支保护或强制推送。

## 3. 阶段与分工

| 阶段 | 负责人 | 目标 | 验收 |
| --- | --- | --- | --- |
| 0. 协议与自动化 | Terra | 记录本计划、更新 Agent 协议、配置 GitHub CLI 自动 PR/merge | 文档可审查；`gh auth status`、仓库权限与 PR 查询验证通过 |
| 1. AI / 新能源汽车语料 | Luna #1，Terra 审查 | 官方 AI 5 篇 + 新能源汽车 5 篇全球经济宏观研报入库 | 19 篇报告快照；SHA-256、metadata、chunk、embedding 与 ingestion_runs 完整；重跑幂等 |
| 2. EvidenceBundle | Terra，Luna #2 测试 | 统一三条受控路线的证据、事实、citation 与检索元数据 | 三条路线均从 Bundle 构造引用；现有 API 兼容；固定评测不回归 |
| 3. Fact Audit | Terra，Luna #2 反例/测试 | 验证数值、年份、单位、版本和 source_id 与 Bundle 一致 | 成功、错配、空证据、非法引用有稳定测试与错误码 |
| 4. RAG 可观测性与评测 | Terra，Luna #1 汇总 | 扩展安全 trace、评测快照与失败分类 | 能区分路由、检索、事实、模型与数据库失败；质量结果可横向比较 |
| 5. 研究工作台体验 | Luna #2，Terra 审查 | 展示可信研究范围、路线、消歧、引用与状态 | 前后端类型一致；lint/build 和浏览器流程验证通过 |
| 6. 发布 | Terra，Luna #1 发布审查 | 通过 PR 合并、同步 main、创建 v0.2.0 tag 与 Release | 完整测试、评测、文档与 Release 清单通过 |

截至 2026-08-12，阶段 0、1、2、3、4 已分别完成；阶段 2、3、4 已通过 PR #16、#17、#18 squash merge 到 `main`。阶段 5 的本地实现和浏览器/构建验证完成，发布门槛将在其独立 PR 合并到 `main` 后按第 9 节逐项执行。

## 4. 阶段 1：10 篇官方宏观研报

资料目标为 AI 5 篇、新能源汽车 5 篇，均应讨论其对全球经济、生产率、劳动市场、投资、贸易、产业链、能源转型、关键矿产或宏观政策的影响，而不是一般企业营销材料。

阶段 1 已于 2026-08-12 完成：资料来自 OECD、BIS、World Bank 与 IEA 的官方 PDF，19 份报告语料快照为 6551 个 chunk/embedding。两轮 19 份报告幂等重跑均为 `skipped`，既有 15 条无模型检索评测的 RRF Recall@5/10/20、报告身份匹配率和空结果控制用例均保持 100%。AI/新能源汽车专属评测题留待阶段 4 增加，不能用旧的 15 条题目替代该质量验证。

优先机构包括 IMF、OECD、World Bank、BIS、IEA、UNCTAD 和其他可确认的官方国际组织。

每篇必须满足：

1. 来自机构官方页面或官方 PDF URL；
2. 公开获取，且项目不再分发 PDF 或正文；
3. 提供完整 `metadata`、官方 URL、下载时间与 SHA-256；
4. 使用统一入口入库，保留 `ingestion_runs`；
5. 检查解析、chunk 和 1024 维 embedding 数量；
6. 对相同文件重跑时安全跳过，不产生重复文档或 chunk；
7. 更新资料来源边界与语料快照文档。

Luna #1 可以处理候选检索、官方 URL 核验、metadata 准备和统一入库；Terra 决定语料是否符合产品范围，并审查许可、数据质量和最终入库证据。

## 5. 阶段 2：EvidenceBundle

EvidenceBundle 是 Harness 统一管理证据的内部数据契约，至少包含：

```text
route / trace_id
report identities
evidence items
  - source_id, chunk_id, document_id
  - institution, report_series, report_version
  - page range, official URL, excerpt
  - full-text / vector / RRF / risk-topic provenance
deterministic facts
  - metric, value, unit, forecast year
  - report identity, source_ids
retrieval summary
  - candidate counts, final evidence count, elapsed time
```

单事实、版本比较和宏观风险路线必须逐步适配 Bundle，但对外仍保持 `ChatResponse` 兼容，避免不必要的前端破坏。

## 6. 阶段 3：Fact Audit

Fact Audit 仅验证低歧义、可由代码证明的事实：

- 单事实：数值、单位、预测年份和来源一致；
- 版本比较：新旧版本证据都存在，百分点变化与代码结果一致；
- 风险分析：每个风险项的 `source_id` 都属于本次 Bundle；
- 全部路线：citation 不得跨 Bundle，不得伪造 URL、页码或版本。

建议稳定错误码：`evidence_fact_mismatch`、`comparison_evidence_incomplete`、`risk_evidence_unavailable`。不应尝试用规则理解整段自然语言，而应先保护确定性事实边界。

## 7. 阶段 4：RAG 评测与可观测性

安全 trace 与评测输出可记录：

```text
trace_id、route、是否完成报告消歧、候选数量、最终证据数、
embedding/SQL/RRF/Agent 耗时、HNSW 状态、失败类别、
Git commit、语料快照和评测配置
```

不得记录用户问题全文、PDF 正文、密钥、数据库连接串或未授权资料。

RAG 改动涉及检索 SQL、embedding、索引、候选数、查询规划或报告过滤时，必须重新运行检索级评测。报告身份匹配率和控制用例通过率必须保持 100%，RRF Recall@5/10/20 不得低于已记录基线。

## 8. 阶段 5：前端研究工作台

Luna #2 负责低风险、边界明确的前端优化：

- 可信的当前报告范围卡片；
- 路线标签与消歧建议；
- Citation 双向定位、复制引用与官方链接；
- 正常、加载、无证据和可恢复错误状态；
- 开发模式下的研究过程摘要。

前端只能消费后端提供的可信契约，不能连接数据库、读取密钥或自行推断报告身份。生产默认不显示内部 trace 和敏感耗时详情。

## 9. 发布门槛

发布 `v0.2.0` 前必须完成：

```text
19 篇报告语料快照与幂等入库验证
-> 单元/API/集成测试
-> Python compileall
-> 前端 lint/build
-> 15 条既有检索评测不回归
-> 新 AI/新能源汽车扩展评测（建议各 5 条）
-> 真实模型端到端评测连续 3 次，并分类失败原因
-> Git diff 与资料/密钥审查
-> PR、CI、合并 main
-> v0.2.0 tag 与 GitHub Release
```

任何阶段均不得提交 PDF、embedding、原始评测正文、数据库文件、`.env`、密钥或本地缓存。
