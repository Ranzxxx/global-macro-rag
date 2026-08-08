"""Research Harness 的编排、契约和错误边界测试。"""

import asyncio

import pytest

from backend.app.research_harness import (
    ResearchHarness,
    ResearchHarnessContractError,
    ResearchHandlers,
    ResearchRoute,
    audit_chat_response,
    select_research_route,
)
from backend.app.schemas import ChatResponse


DISCLAIMER = "内容仅供研究参考，不构成投资建议。"


def _response() -> ChatResponse:
    return ChatResponse(
        answer="证据支持的研究回答。",
        confidence=0.8,
        mode="grounded",
        disclaimer=DISCLAIMER,
    )


def test_select_research_route_uses_explicit_priority() -> None:
    comparison = select_research_route(
        "比较 World Bank Global Economic Prospects 2026-01 和 2026-06 两版对 "
        "2026 年全球 GDP 增长的预测。"
    )
    risk = select_research_route(
        "World Bank Global Economic Prospects 2026-06 版本的主要宏观风险是什么？"
    )
    single_fact = select_research_route(
        "World Bank Global Economic Prospects 2026-06 版本的全球 GDP 增长预测是多少？"
    )
    grounded = select_research_route("请解释宏观研究中的通胀传导机制。")

    assert comparison.route == ResearchRoute.GLOBAL_GROWTH_VERSION_COMPARISON
    assert risk.route == ResearchRoute.MACRO_RISK_ANALYSIS
    assert single_fact.route == ResearchRoute.SINGLE_FACT_GLOBAL_GROWTH
    assert grounded.route == ResearchRoute.GROUNDED_GENERAL


def test_select_research_route_preserves_incomplete_route_intent() -> None:
    selection = select_research_route("2026-06 版本的全球 GDP 增长预测是多少？")

    assert selection.route == ResearchRoute.SINGLE_FACT_GLOBAL_GROWTH


def test_harness_invokes_only_the_selected_handler() -> None:
    calls: list[str] = []

    def handler(name: str):
        async def run(question: str) -> ChatResponse:
            calls.append(name)
            return _response()

        return run

    harness = ResearchHarness(
        ResearchHandlers(
            comparison=handler("comparison"),
            risk=handler("risk"),
            single_fact=handler("single_fact"),
            grounded=handler("grounded"),
        )
    )

    result = asyncio.run(
        harness.run(
            "World Bank Global Economic Prospects 2026-06 版本的"
            "全球 GDP 增长预测是多少？"
        )
    )

    assert result.answer == "证据支持的研究回答。"
    assert calls == ["single_fact"]


def test_harness_rejects_non_grounded_handler_output() -> None:
    invalid = ChatResponse.model_construct(
        answer="演示回答",
        citations=[],
        confidence=0.1,
        mode="demo",
        comparison=None,
        risk_analysis=None,
        disclaimer=DISCLAIMER,
    )

    with pytest.raises(ResearchHarnessContractError):
        audit_chat_response(invalid)


def test_harness_rejects_mixed_structured_outputs() -> None:
    invalid = ChatResponse(
        answer="回答",
        confidence=0.8,
        mode="grounded",
        comparison={
            "forecast_year": 2026,
            "older_report_version": "2026-01",
            "older_value_percent": 2.6,
            "newer_report_version": "2026-06",
            "newer_value_percent": 2.5,
            "change_percentage_points": -0.1,
        },
        risk_analysis={
            "risks": [
                {
                    "category": "growth",
                    "risk": "下行风险",
                    "mechanism": "需求走弱",
                    "potential_impact": "增长下降",
                    "source_ids": ["source-1"],
                }
            ]
        },
        disclaimer=DISCLAIMER,
    )

    with pytest.raises(ResearchHarnessContractError):
        audit_chat_response(invalid)
