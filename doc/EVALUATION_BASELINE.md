# 小型 RAG 评测基线

## 1. 评测范围

当前第一版评测固定使用 15 条问题，其 gold evidence 固定来自 v0.1 的 9 份报告，不包含区域路线、AI 或新能源汽车专属题目。为保证语料扩容不破坏既有检索行为，评测启动时仍校验当前完整的 19 份报告语料快照。语料快照记录在：

```text
tests/evaluation/data/corpus_manifest.json
```

当前快照标识为 `macro-corpus-2026-08-12-v0-2-stage-1`，包含每份报告的机构、报告系列、版本、SHA-256、chunk 数和 embedding 数。评测启动时会重新查询 PostgreSQL；如果数据库与快照不一致，评测会停止。

问题金标准记录在：

```text
tests/evaluation/data/small_golden.jsonl
```

问题分布为：

| 类型 | 数量 |
| --- | ---: |
| 单事实查询 | 4 |
| 版本比较 | 2 |
| 宏观风险分析 | 3 |
| 同义或跨语言表达 | 2 |
| 报告身份消歧 | 2 |
| 无证据拒答 | 2 |

## 2. 实现方式

运行器为 `scripts/run_small_evaluation.py`。它通过 `POST /api/v1/chat` 调用现有后端链路，第一轮使用真实 `deepseek-v4-flash`。每条回答的引用都会通过 `source_id` 回查 PostgreSQL，验证：

- source_id 是否指向真实 chunk；
- 机构、报告系列和版本是否匹配；
- 页码和证据锚点是否匹配固定金标准；
- 数值、单位和预测年份是否正确；
- 版本比较结构化字段和百分点变化是否正确；
- 风险类别、结构化风险字段和引用是否存在；
- 无证据时是否低置信度、无引用并拒绝编造。

评分规则位于 `tests/evaluation/grader.py`。评测执行本身完全自动化；金标准证据的首次确认需要人工阅读报告页面，但运行和评分不依赖人工逐条打分。

## 3. 运行命令

```powershell
conda activate global-macro-rag
python scripts/run_small_evaluation.py --validate-only
python -u scripts/run_small_evaluation.py
```

只复核指定问题：

```powershell
python -u scripts/run_small_evaluation.py --case-id risk_bis_june_2026
```

原始模型输出和结果写入 `.evaluation-results/`。该目录已加入 `.gitignore`，不会提交到 GitHub。

## 4. 第一轮真实 DeepSeek 结果

完整运行时间：2026-08-04。运行使用当前 9 份报告快照和 `deepseek-v4-flash`。

第一次全量运行产生 15 条原始响应，原始评分为 `8/15`。随后修正了中文上下文数字匹配和合法替代证据页的评分规则，并对同一批原始响应重新评分，最终可比基线为：

```text
10 / 15 passed
pass rate: 66.67%
```

修正后的 3 条重点用例（IMF GFSR、BIS Quarterly Review、OECD Economic Outlook）随后进行真实 DeepSeek 复核，结果为 `3/3 passed`。BIS 在全量运行中曾出现一次 HTTP 500，但单独复核成功，说明真实模型评测存在随机性和瞬态失败，不能把单次运行当作绝对稳定指标。

2026-08-05 修复后进行了分批真实链路复核：版本比较两条和 OECD Interim 一条为 `3/3 passed`；同一修复提交上的 IMF 单事实和 BIS 风险复核均通过。版本比较使用统计附录表格作为合法引用，评测金标准已覆盖该证据形态。

随后在提交 `ce9bd1d` 上完成 15 条完整复测，运行标识为 `20260805T095645Z`，结果为：

```text
15 / 15 passed
pass rate: 100%
```

## 5. 首轮问题与修复

### 5.1 版本比较路线返回 500（已修复）

两条版本比较问题都触发了未映射的异常：

```text
LookupError: 未在 2026-01 的检索证据中找到 2026 年 World 增长预测表格。
```

修复后，版本比较首轮候选上限提高到 20；未命中时追加面向 `World`/`2026f` 表头的全文+向量检索。仍无证据时返回 `comparison_evidence_unavailable` 和 HTTP 422，不再泄漏为 500。

### 5.2 单事实响应携带 risk_analysis（已修复）

IMF World Economic Outlook 单事实问题的回答正确给出了 3.1%，引用也真实有效，但 `ChatResponse` 额外返回了 `risk_analysis`。现在单事实 Agent 的后端 validator 会强制 `comparison` 和 `risk_analysis` 为 `null`，不会把模型的额外结构化字段返回给前端。

### 5.3 OECD Interim 数值抽取失败（已修复）

检索结果包含 OECD Interim Report 第 8 页的表格，其中有 `World 3.3 2.9 0.0 3.0 -0.1`，但模型回答仍表示无法确认 2026 年具体数值。现在独立确定性解析器识别 Interim 表头布局并直接返回 2026 年的 `2.9%`，避免把结构化表格交给模型自由解释。

### 5.4 真实模型运行波动（已增加防护）

BIS 风险问题全量运行中出现过一次 500，随后单独运行通过。受控风险、单事实和旧 grounded fallback 现在对模型 API/瞬态结构化输出做一次有限重试；重试仍失败时返回 `model_service_unavailable` 和 HTTP 503。评测器仍需通过重复运行报告单次通过率和多次稳定通过率，不能把重试后的单次结果视为绝对稳定。

## 6. 当前限制

- `ChatResponse` 没有显式返回 route 字段，当前通过 `comparison`、`risk_analysis` 等结构化字段判断响应形态；单事实路线的额外 `risk_analysis` 已证明这种输出契约需要继续收紧。
- 已新增 `scripts/run_retrieval_evaluation.py`：它直接调用全文、向量和 RRF 检索服务，不调用 DeepSeek，并复用本文件所述的金标准页码和证据锚点。它记录 Case Recall、Evidence Recall、MRR、报告身份匹配率、空结果控制和分步骤耗时；完整运行结果保存在 `.evaluation-results/retrieval/`。在 `macro-corpus-2026-08-04`（9 份报告）上的首次真实基线中，RRF 的 Case Recall / Evidence Recall 在 Top-5、10、20 均为 100%，MRR 为 0.8030；全文检索的 Case Recall@5 为 54.55%，向量检索的 Case Recall@5 为 72.73%。三种模式的报告身份匹配率和 4 条控制用例通过率均为 100%。
- 金标准包含“全球经济增长率”这类同义表达，而当前生产 `query_planner` 只直接识别“全球增长 / global growth / global GDP”。检索评测为这类已经人工确认了完整报告身份的用例使用固定 canonical 查询，确保不会因路由器词表不足而从 Recall 分母中消失；它同时揭示了后续应扩展路由器同义词覆盖的产品缺口。
- 真实 DeepSeek 评测依赖 API Key、网络、BGE-M3 和 PostgreSQL，不应作为普通单元测试的前提。
- 当前 15 条评测的 gold evidence 固定为 v0.1 的 9 份报告；后续应新增 AI、新能源汽车和区域问题，而不是修改这 15 条基线。
