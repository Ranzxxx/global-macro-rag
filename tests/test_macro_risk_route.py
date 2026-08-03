"""宏观风险受控路线的计划、证据去重和 API 分流测试。"""

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.schemas import (
    ChatResponse,
    Citation,
    MacroRiskAnalysis,
    MacroRiskItem,
)
from backend.app.services.hybrid_search import HybridSearchResult
from backend.app.services.macro_risk_search import merge_macro_risk_evidence
from backend.app.services.query_planner import (
    MacroRiskSubquery,
    ReportSelectionRequiredError,
    build_macro_risk_search_plan,
)


def _result(chunk_id: int) -> HybridSearchResult:
    return HybridSearchResult(
        chunk_id=chunk_id,
        document_id=1,
        institution="World Bank",
        report_series="Global Economic Prospects",
        report_version="2026-06",
        source_url="https://example.test/gep.pdf",
        page_start=10,
        page_end=10,
        content=f"Evidence {chunk_id}",
        rrf_score=0.03,
        full_text_rank=1,
        vector_rank=1,
    )


def test_macro_risk_plan_has_four_fixed_subqueries() -> None:
    plan = build_macro_risk_search_plan(
        "World Bank Global Economic Prospects 2026-06 版本报告中的主要宏观风险是什么？"
    )

    assert plan.route == "macro_risk_analysis"
    assert plan.institution == "World Bank"
    assert plan.report_series == "Global Economic Prospects"
    assert plan.report_version == "2026-06"
    assert [subquery.topic for subquery in plan.subqueries] == [
        "growth",
        "inflation",
        "trade_geopolitics",
        "financial_stability",
    ]


def test_macro_risk_without_report_identity_is_rejected() -> None:
    with pytest.raises(ReportSelectionRequiredError):
        build_macro_risk_search_plan("这份报告提到的主要宏观风险是什么？")


def test_chat_returns_selection_error_for_ambiguous_risk_question() -> None:
    client = TestClient(main.app)

    result = client.post(
        "/api/v1/chat",
        json={"question": "这份报告提到的主要宏观风险是什么？"},
    )

    assert result.status_code == 422
    assert result.json()["detail"]["code"] == "report_selection_required"


def test_macro_risk_evidence_is_deduplicated_and_topic_labels_are_merged() -> None:
    growth = MacroRiskSubquery(
        topic="growth",
        label="增长与下行风险",
        semantic_query="growth risks",
        keyword_query="risk growth",
    )
    inflation = MacroRiskSubquery(
        topic="inflation",
        label="通胀与政策风险",
        semantic_query="inflation risks",
        keyword_query="risk inflation",
    )

    evidence = merge_macro_risk_evidence(
        [
            (growth, [_result(1), _result(2)]),
            (inflation, [_result(1), _result(3)]),
        ],
        limit=3,
    )

    assert [item.result.chunk_id for item in evidence] == [1, 2, 3]
    assert evidence[0].topics == ("growth", "inflation")
    assert evidence[0].topic_labels == ("增长与下行风险", "通胀与政策风险")


def test_chat_uses_macro_risk_route_before_single_fact_route(monkeypatch) -> None:
    response = ChatResponse(
        answer="报告证据显示，主要风险集中在增长、贸易和金融条件。",
        citations=[
            Citation(
                source_id="source-document-1-chunk-1",
                title="World Bank — Global Economic Prospects (2026-06)",
                url="https://example.test/gep.pdf",
                page_start=10,
                page_end=10,
                excerpt="Evidence 1",
            )
        ],
        confidence=0.8,
        mode="grounded",
        risk_analysis=MacroRiskAnalysis(
            risks=[
                MacroRiskItem(
                    category="增长与下行风险",
                    risk="增长前景面临下行风险。",
                    mechanism="外部需求走弱会压低增长。",
                    potential_impact="全球增长可能低于基准预测。",
                    source_ids=["source-document-1-chunk-1"],
                )
            ]
        ),
        disclaimer="内容仅供研究参考，不构成投资建议。",
    )

    async def fake_risk_route(question: str) -> ChatResponse:
        return response

    async def unexpected_single_fact_route(question: str) -> ChatResponse:
        raise AssertionError("风险问题不应进入单一事实路线。")

    monkeypatch.setattr(main, "answer_macro_risk_question", fake_risk_route)
    monkeypatch.setattr(
        main,
        "answer_single_fact_question",
        unexpected_single_fact_route,
    )

    client = TestClient(main.app)
    result = client.post(
        "/api/v1/chat",
        json={
            "question": (
                "World Bank Global Economic Prospects 2026-06 版本报告中的"
                "主要宏观风险是什么？"
            )
        },
    )

    assert result.status_code == 200
    assert result.json()["risk_analysis"]["risks"][0]["category"] == "增长与下行风险"
