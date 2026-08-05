from fastapi.testclient import TestClient

from backend.app import main
from backend.app.schemas import ChatResponse, Citation
from backend.app.controlled_macro_agent import (
    ControlledMacroDeps,
    build_deps,
    validate_controlled_answer,
)
from backend.app.services.hybrid_search import HybridSearchResult
from backend.app.schemas import MacroRiskAnalysis, MacroRiskItem


def test_chat_uses_controlled_route_for_global_growth_question(
    monkeypatch,
) -> None:
    """全球增长单一事实问题应优先走受控路线。"""

    controlled_answer = ChatResponse(
        answer="2026 年全球 GDP 增长预测为 2.5%。",
        citations=[
            Citation(
                source_id="source-document-1-chunk-43",
                title="World Bank — Global Economic Prospects (2026-06)",
                url="https://example.com/gep.pdf",
                page_start=19,
                page_end=19,
                excerpt="Global growth is projected to slow to 2.5 percent.",
            )
        ],
        confidence=0.9,
        mode="grounded",
        disclaimer="内容仅供研究参考，不构成投资建议。",
    )

    async def fake_controlled_route(question: str) -> ChatResponse:
        return controlled_answer

    async def unexpected_fallback(question: str) -> ChatResponse:
        raise AssertionError("不应调用旧的自由 Tool-loop 路线。")

    # 只验证 FastAPI 的分流逻辑，不调用真实模型、GPU 或数据库。
    monkeypatch.setattr(
        main,
        "answer_single_fact_question",
        fake_controlled_route,
    )
    monkeypatch.setattr(
        main,
        "answer_grounded_question",
        unexpected_fallback,
    )

    client = TestClient(main.app)
    response = client.post(
        "/api/v1/chat",
        json={
            "question": (
                "World Bank Global Economic Prospects 2026-06 版本的"
                "全球 GDP 增长预测是多少？"
            )
        },
    )

    assert response.status_code == 200
    assert response.json()["answer"] == "2026 年全球 GDP 增长预测为 2.5%。"
    assert response.json()["citations"][0]["page_start"] == 19


def test_single_fact_validator_clears_structured_route_fields() -> None:
    result = HybridSearchResult(
        chunk_id=43,
        document_id=1,
        institution="World Bank",
        report_series="Global Economic Prospects",
        report_version="2026-06",
        source_url="https://example.test/gep.pdf",
        page_start=19,
        page_end=19,
        content="Global growth is projected to slow to 2.5 percent in 2026.",
        rrf_score=0.1,
        full_text_rank=1,
        vector_rank=1,
    )
    deps = build_deps([result])
    source_id = next(iter(deps.citations_by_id))
    output = ChatResponse(
        answer="2026 年全球增长预测为 2.5%。",
        citations=[deps.citations_by_id[source_id]],
        confidence=0.9,
        mode="grounded",
        comparison={
            "forecast_year": 2026,
            "older_report_version": "2026-01",
            "older_value_percent": 2.6,
            "newer_report_version": "2026-06",
            "newer_value_percent": 2.5,
            "change_percentage_points": -0.1,
        },
        risk_analysis=MacroRiskAnalysis(
            risks=[
                MacroRiskItem(
                    category="growth",
                    risk="downside",
                    mechanism="weaker demand",
                    potential_impact="slower growth",
                    source_ids=[source_id],
                )
            ]
        ),
        disclaimer="内容仅供研究参考，不构成投资建议。",
    )

    normalized = validate_controlled_answer(
        type("Context", (), {"deps": deps})(),
        output,
    )

    assert normalized.comparison is None
    assert normalized.risk_analysis is None
