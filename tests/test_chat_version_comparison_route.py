from fastapi.testclient import TestClient

from backend.app import main
from backend.app.schemas import ChatResponse, Citation
from backend.app.services.global_growth_errors import (
    GlobalGrowthEvidenceUnavailableError,
)


def test_chat_uses_comparison_route_when_two_versions_are_given(
    monkeypatch,
) -> None:
    """明确提供两个版本的比较题应优先走确定性版本比较路线。"""
    comparison_answer = ChatResponse(
        answer="预测从 2.6% 下调至 2.5%，下调 0.1 个百分点。",
        citations=[
            Citation(
                source_id="source-document-2-chunk-846",
                title="World Bank — Global Economic Prospects (2026-01)",
                url="https://example.com/gep-jan.pdf",
                page_start=26,
                page_end=26,
                excerpt="World 2.8 2.8 2.7 2.6 2.7",
            ),
            Citation(
                source_id="source-document-1-chunk-750",
                title="World Bank — Global Economic Prospects (2026-06)",
                url="https://example.com/gep-jun.pdf",
                page_start=187,
                page_end=187,
                excerpt="World 2.8 2.9 2.9 2.5 2.8",
            ),
        ],
        confidence=0.95,
        mode="grounded",
        disclaimer="内容仅供研究参考，不构成投资建议。",
    )

    async def fake_comparison_route(question: str) -> ChatResponse:
        return comparison_answer

    async def unexpected_single_fact_route(question: str) -> ChatResponse:
        raise AssertionError("比较题不应进入单一事实路线。")

    monkeypatch.setattr(
        main,
        "answer_global_growth_version_comparison",
        fake_comparison_route,
    )
    monkeypatch.setattr(
        main,
        "answer_single_fact_question",
        unexpected_single_fact_route,
    )

    client = TestClient(main.app)
    response = client.post(
        "/api/v1/chat",
        json={
            "question": (
                "比较 World Bank Global Economic Prospects 2026-01 和 2026-06 两版对 "
                "2026 年全球 GDP 增长的预测。"
            )
        },
    )

    assert response.status_code == 200
    assert response.json()["confidence"] == 0.95
    assert len(response.json()["citations"]) == 2


def test_chat_maps_missing_comparison_evidence_to_stable_error(
    monkeypatch,
) -> None:
    async def raise_missing_evidence(question: str) -> ChatResponse:
        raise GlobalGrowthEvidenceUnavailableError("table not found")

    monkeypatch.setattr(
        main,
        "answer_global_growth_version_comparison",
        raise_missing_evidence,
    )

    client = TestClient(main.app, raise_server_exceptions=False)
    response = client.post(
        "/api/v1/chat",
        json={
            "question": (
                "比较 World Bank Global Economic Prospects 2026-01 和 "
                "2026-06 两版对 2026 年全球 GDP 增长的预测。"
            )
        },
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": {
            "code": "comparison_evidence_unavailable",
            "message": (
                "没有检索到足以完成版本比较的确定性增长预测表格，"
                "请检查报告版本或稍后重试。"
            ),
        }
    }
