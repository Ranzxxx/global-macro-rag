from fastapi.testclient import TestClient

from backend.app import main
from backend.app.schemas import ChatResponse, Citation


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
