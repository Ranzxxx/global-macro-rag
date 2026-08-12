"""基于真实 PostgreSQL 研报检索的 PydanticAI Agent。"""

import asyncio
from dataclasses import dataclass, field

from pydantic import SecretStr
from pydantic_ai import Agent, ModelRetry, RunContext, UsageLimits
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.deepseek import DeepSeekProvider
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.app.schemas import ChatResponse, Citation
from backend.app.model_runtime import run_with_transient_retry
from backend.app.services.report_search import (
    DatabaseSettings,
    ReportSearchService,
)

class ModelSettings(BaseSettings):
    """只读取模型配置；忽略同一 .env 中的数据库配置。"""

    deepseek_api_key: SecretStr

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        # .env 同时存在 POSTGRES_*，本类不使用它们。
        extra="ignore",
    )

@dataclass
class GroundedMacroDeps:
    """
    Agent 的运行期依赖。

    report_search：真正执行数据库检索的服务。
    retrieved_citations：本次运行允许 Agent 引用的来源。
    search_performed：用于确认 Agent 至少调用过一次检索工具。
    """
    report_search: ReportSearchService
    retrieved_citations: dict[str, Citation] = field(default_factory=dict)
    search_performed: bool = False

settings = ModelSettings()

model = OpenAIChatModel(
    "deepseek-v4-flash",
    provider=DeepSeekProvider(
        api_key=settings.deepseek_api_key.get_secret_value(),
    ),
)

grounded_macro_agent: Agent[GroundedMacroDeps, ChatResponse] = Agent(
    model,
    deps_type=GroundedMacroDeps,
    output_type=ChatResponse,
    retries={"output": 2},
    instructions=(
        "你是全球宏观研究助手。"
        "回答宏观研究问题前，必须调用 search_reports 工具检索证据。"
        "只能根据工具返回的证据作答，不得编造数字、结论或来源。"

        "检索查询必须使用 2 到 5 个英文核心词，尽量贴近报告原文措辞。"
        "不要机械翻译用户问题中的所有词，也不要把未经证据支持的具体数值塞入查询。"
        "例如，用户询问“2026 年全球 GDP 增长预测”时，优先查询 "
        "`global growth 2026`，而不是 `global GDP growth forecast 2026`。"

        "如果问题指定了报告版本，必须同时提供 institution 和 report_series；"
        "不能只按 report_version 检索，因为同一版本可能存在多份报告。"

        "工具有结果时，mode 必须是 grounded，并引用工具提供的 source_id。"
        "工具无结果时，明确说明“未检索到足以支持回答的证据”，"
        "citations 必须为空，confidence 不得高于 0.2。"
        "始终使用免责声明：内容仅供研究参考，不构成投资建议。"
    ),
)

# 单次用户问题的资源预算。
# 改写问法可能在同一轮并行提出两次受控检索。7 次上限覆盖已经观测到的
# 1 + 2 + 2 + 2 批次，同时仍保留明确的外部检索资源边界。
RUN_USAGE_LIMITS = UsageLimits(
    tool_calls_limit=7,
    request_limit=6,
)

@grounded_macro_agent.tool
def search_reports(
    ctx: RunContext[GroundedMacroDeps],
    query: str,
    institution: str | None = None,
    report_series: str | None = None,
    report_version: str | None = None,
) -> str:
    """
    从已入库的宏观研报中检索证据。

    检索词策略：
    - 使用简短英文短语，通常为 2 到 5 个词；
    - 优先采用报告可能使用的表达，而非用户问题的逐字翻译；
    - 不要预设答案数字，例如不要查询 “global growth 2.5 percent”；
    - 例如：查询全球 2026 年增长预测时，使用 “global growth 2026”。

    Args:
        query: 英文核心检索词或短语。
        institution: 机构，例如 World Bank、IMF、OECD 或 BIS。
        report_series: 报告系列，例如 Global Economic Prospects。
        report_version: 可选报告版本，例如 2026-06。
    """
    print(f"[真实检索工具] query={query!r}, report_version={report_version!r}")

    if report_version and (not institution or not report_series):
        return (
            "报告版本不能单独作为过滤条件。请同时提供 institution、"
            "report_series 和 report_version。"
        )

    # 这次 Agent 已经实际发起过检索。
    ctx.deps.search_performed = True

    results = ctx.deps.report_search.search_reports(
        query=query,
        institution=institution,
        report_series=report_series,
        report_version=report_version,
        limit=5,
    )

    if not results:
        return "未检索到匹配的研报片段。不得据此编造答案或来源。"

    evidence_parts: list[str] = []

    for result in results:
        # 一个 source_id 对应一个具体数据库 chunk，而不是整份报告。
        source_id = (
            f"source-document-{result.document_id}-"
            f"chunk-{result.chunk_id}"
        )

        # 同一份文本一份用于工具证据，一份作为用户可见引用摘录。
        excerpt = result.content.replace("\n", " ").strip()[:400]

        # Citation 元数据来自真实检索结果，而不是模型自由生成。
        ctx.deps.retrieved_citations[source_id] = Citation(
            source_id=source_id,
            title=(
                f"{result.institution} — "
                f"{result.report_series} ({result.report_version})"
            ),
            url=result.source_url,
            page_start=result.page_start,
            page_end=result.page_end,
            excerpt=excerpt,
        )

        evidence_parts.append(
            f"来源标识：{source_id}\n"
            f"机构：{result.institution}\n"
            f"报告：{result.report_series}\n"
            f"版本：{result.report_version}\n"
            f"页码：{result.page_start}-{result.page_end}\n"
            f"检索分数：{result.score:.4f}\n"
            f"证据内容：{excerpt}"
        )

    return "\n\n---\n\n".join(evidence_parts)

@grounded_macro_agent.output_validator
def validate_grounded_answer(
    ctx: RunContext[GroundedMacroDeps],
    output: ChatResponse,
) -> ChatResponse:
    """防止 Agent 绕过工具、伪造来源或误标数据模式。"""

    if output.mode != "grounded":
        raise ModelRetry("真实检索链路的 mode 必须为 grounded。")

    if not ctx.deps.search_performed:
        raise ModelRetry("回答前必须调用 search_reports 工具。")

    # 工具未找到证据时，允许低置信度的“无法回答”结果。
    if not ctx.deps.retrieved_citations:
        if output.citations:
            raise ModelRetry("没有检索证据时，citations 必须为空。")
        if output.confidence > 0.2:
            raise ModelRetry("没有检索证据时，confidence 不得超过 0.2。")
        if "未检索到" not in output.answer:
            raise ModelRetry("没有检索证据时，回答必须明确说明未检索到证据。")
        return output

    # 工具返回证据时，回答必须给出至少一个真实来源。
    if not output.citations:
        raise ModelRetry("检索到证据后，回答必须至少引用一个来源。")

    allowed_source_ids = set(ctx.deps.retrieved_citations)
    cited_source_ids = {citation.source_id for citation in output.citations}
    unknown_source_ids = cited_source_ids - allowed_source_ids

    if unknown_source_ids:
        raise ModelRetry(f"回答包含本次未检索到的来源：{sorted(unknown_source_ids)}。")

    # 模型只负责选择 source_id；标题和 URL 必须由后端的真实检索结果回填。
    # dict.fromkeys 会保留顺序，并自动去掉重复 source_id。
    canonical_citations = [
        ctx.deps.retrieved_citations[source_id]
        for source_id in dict.fromkeys(
            citation.source_id for citation in output.citations
        )
    ]

    return output.model_copy(
        update={"citations": canonical_citations},
    )

def build_grounded_deps() -> GroundedMacroDeps:
    """组装一次真实检索 Agent 运行所需的依赖。"""
    return GroundedMacroDeps(
        report_search=ReportSearchService(DatabaseSettings()),
    )

async def answer_grounded_question(question: str) -> ChatResponse:
    """供后续 FastAPI 路由调用的真实 RAG 应用层函数。"""

    result = await run_with_transient_retry(
        lambda: grounded_macro_agent.run(
            question,
            deps=build_grounded_deps(),
            usage_limits=RUN_USAGE_LIMITS,
        ),
    )
    return result.output


async def main() -> None:
    """本地验证真实 Agent → 工具 → PostgreSQL 的完整链路。"""

    answer = await answer_grounded_question(
        "World Bank Global Economic Prospects 2026-06 版本的全球 GDP 增长预测是多少？"
    )

    print(answer.model_dump_json(indent=2))


if __name__ == "__main__":
    asyncio.run(main())
