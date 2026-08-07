"""单一事实问题的受控 RAG 回答链路。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from pydantic import SecretStr
from pydantic_ai import Agent, ModelRetry, RunContext, UsageLimits
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.deepseek import DeepSeekProvider
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.app.schemas import ChatResponse, Citation
from backend.app.model_runtime import run_with_transient_retry
from backend.app.services.global_growth_extraction import (
    extract_world_2026_forecast,
)
from backend.app.services.query_planner import build_single_fact_search_plan
from backend.app.services.report_search import DatabaseSettings
from functools import lru_cache

if TYPE_CHECKING:
    # 向量检索依赖 Torch；仅做类型检查时才导入，避免 API 启动时加载它。
    from backend.app.services.hybrid_search import (
        HybridSearchResult,
        HybridSearchService,
    )


class ModelSettings(BaseSettings):
    """读取模型密钥，并忽略 .env 中无关的数据库配置。"""

    deepseek_api_key: SecretStr

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@dataclass
class ControlledMacroDeps:
    """回答阶段的依赖：已经检索完成的固定证据。"""

    evidence: list[HybridSearchResult]
    citations_by_id: dict[str, Citation] = field(default_factory=dict)


def build_source_id(result: HybridSearchResult) -> str:
    """一个 source_id 精确指向本次检索出的某个 chunk。"""
    return (
        f"source-document-{result.document_id}-"
        f"chunk-{result.chunk_id}"
    )


def build_deps(
    evidence: list[HybridSearchResult],
) -> ControlledMacroDeps:
    """将检索结果转换为 Agent 可使用的证据与正式引用。"""
    citations_by_id: dict[str, Citation] = {}

    for result in evidence:
        source_id = build_source_id(result)
        citations_by_id[source_id] = Citation(
            source_id=source_id,
            title=(
                f"{result.institution} — "
                f"{result.report_series} ({result.report_version})"
            ),
            url=result.source_url,
            page_start=result.page_start,
            page_end=result.page_end,
            excerpt=result.content.replace("\n", " ").strip()[:500],
        )

    return ControlledMacroDeps(
        evidence=evidence,
        citations_by_id=citations_by_id,
    )


settings = ModelSettings()

model = OpenAIChatModel(
    "deepseek-v4-flash",
    provider=DeepSeekProvider(
        api_key=settings.deepseek_api_key.get_secret_value(),
    ),
)

controlled_macro_agent: Agent[ControlledMacroDeps, ChatResponse] = Agent(
    model,
    deps_type=ControlledMacroDeps,
    output_type=ChatResponse,
    retries={"output": 2},
    instructions=(
        "你是全球宏观研究助手。"
        "你将收到应用层已经检索并固定下来的研报证据。"
        "只能依据这些证据回答，不得补充证据中没有的数字、原因或结论。"
        "如果证据不足，必须明确说明无法确认。"
        "mode 必须为 grounded。"
        "有证据时，citations 必须引用提供给你的 source_id。"
        "这是单事实路线；comparison 和 risk_analysis 必须为 null。"
        "免责声明必须是：内容仅供研究参考，不构成投资建议。"
    ),
)


@controlled_macro_agent.instructions
def add_fixed_evidence(
    ctx: RunContext[ControlledMacroDeps],
) -> str:
    """把固定证据放入本次模型上下文，而不是暴露为 Tool。"""
    if not ctx.deps.evidence:
        return "本次没有检索到可用证据。不得编造答案或引用。"

    evidence_parts: list[str] = []

    for result in ctx.deps.evidence:
        source_id = build_source_id(result)
        excerpt = result.content.replace("\n", " ").strip()[:500]

        evidence_parts.append(
            f"来源标识：{source_id}\n"
            f"机构：{result.institution}\n"
            f"报告：{result.report_series}\n"
            f"版本：{result.report_version}\n"
            f"页码：{result.page_start}-{result.page_end}\n"
            f"证据：{excerpt}"
        )

    return (
        "以下是本次唯一允许使用的研报证据：\n\n"
        + "\n\n---\n\n".join(evidence_parts)
    )


@controlled_macro_agent.output_validator
def validate_controlled_answer(
    ctx: RunContext[ControlledMacroDeps],
    output: ChatResponse,
) -> ChatResponse:
    """校验回答没有绕过固定证据边界。"""
    if output.mode != "grounded":
        raise ModelRetry("受控检索链路的 mode 必须为 grounded。")

    if not ctx.deps.citations_by_id:
        if output.citations:
            raise ModelRetry("没有证据时 citations 必须为空。")
        if output.confidence > 0.2:
            raise ModelRetry("没有证据时 confidence 不得超过 0.2。")
        return output.model_copy(
            update={"comparison": None, "risk_analysis": None},
        )

    if not output.citations:
        raise ModelRetry("有检索证据时必须至少引用一个来源。")

    allowed_source_ids = set(ctx.deps.citations_by_id)
    cited_source_ids = {
        citation.source_id
        for citation in output.citations
    }
    unknown_source_ids = cited_source_ids - allowed_source_ids

    if unknown_source_ids:
        raise ModelRetry(
            f"回答引用了本次不存在的来源：{sorted(unknown_source_ids)}。"
        )

    # 标题、URL、页码和摘录始终由后端检索结果回填。
    canonical_citations = [
        ctx.deps.citations_by_id[source_id]
        for source_id in dict.fromkeys(
            citation.source_id
            for citation in output.citations
        )
    ]

    return output.model_copy(
        update={
            "citations": canonical_citations,
            "comparison": None,
            "risk_analysis": None,
        },
    )


def build_deterministic_growth_answer(
    evidence: list["HybridSearchResult"],
) -> ChatResponse | None:
    """对明确的 World 预测表格直接返回确定性数值回答。"""
    for result in evidence:
        value_percent = extract_world_2026_forecast(result.content)
        if value_percent is None:
            continue

        source_id = build_source_id(result)
        citation = build_deps([result]).citations_by_id[source_id]
        return ChatResponse(
            answer=f"2026 年全球 GDP 增长预测为 {value_percent:.1f}%。",
            citations=[citation],
            confidence=0.98,
            mode="grounded",
            disclaimer="内容仅供研究参考，不构成投资建议。",
        )

    return None

@lru_cache(maxsize=1)
def get_hybrid_search_service() -> "HybridSearchService":
    """在一个后端进程内复用全文检索、向量检索和 bge-m3 模型。"""
    # 保持延迟导入：应用启动时不加载 Torch。
    from backend.app.services.hybrid_search import HybridSearchService

    return HybridSearchService(DatabaseSettings())

async def answer_single_fact_question(
    question: str,
) -> ChatResponse:
    """单一事实的完整受控路径。"""
    # 先判断问题是否属于这条路线；不支持时不初始化 bge-m3。
    plan = build_single_fact_search_plan(question)

    # 只有确实需要执行混合检索时，才导入会触发 Torch 依赖的服务。
    search_service = get_hybrid_search_service()
    
    evidence = search_service.search_plan(plan)

    print(
        f"[受控检索] route={plan.route}, "
        f"keyword={plan.keyword_query!r}, "
        f"version={plan.report_version!r}"
    )

    deterministic_answer = build_deterministic_growth_answer(evidence)
    if deterministic_answer is not None:
        return deterministic_answer

    result = await run_with_transient_retry(
        lambda: controlled_macro_agent.run(
            question,
            deps=build_deps(evidence),
            # 没有 Tool；正常只需一次模型请求。
            usage_limits=UsageLimits(request_limit=3),
        ),
    )
    return result.output


async def main() -> None:
    answer = await answer_single_fact_question(
        "World Bank Global Economic Prospects 2026-06 版本的全球 GDP 增长预测是多少？"
    )
    print(answer.model_dump_json(indent=2))


if __name__ == "__main__":
    asyncio.run(main())
