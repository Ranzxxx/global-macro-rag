"""聊天接口模型初始化失败时的错误映射测试。"""

from fastapi.testclient import TestClient
from pydantic_ai.exceptions import UnexpectedModelBehavior

from backend.app import main
from backend.app.model_runtime import ModelRequestTimeoutError
from backend.app.services.model_status import EmbeddingModelInitializationError


def test_chat_returns_clear_response_when_embedding_model_fails(
    monkeypatch,
) -> None:
    """本地检索模型失败不应暴露为未处理的 500 错误。"""

    async def raise_model_error(question: str) -> None:
        raise EmbeddingModelInitializationError("BGE-M3 初始化失败。")

    monkeypatch.setattr(
        main,
        "answer_global_growth_version_comparison",
        raise_model_error,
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

    assert response.status_code == 503
    assert response.json() == {
        "detail": {
            "code": "embedding_model_unavailable",
            "message": (
                "本地检索模型加载失败。请检查 CUDA、显存和模型缓存后重试。"
            ),
        }
    }


def test_chat_returns_stable_response_when_external_model_fails(
    monkeypatch,
) -> None:
    """外部模型重试耗尽不应暴露为未处理的 500 错误。"""

    async def raise_model_error(question: str) -> None:
        raise UnexpectedModelBehavior("provider returned invalid output")

    monkeypatch.setattr(
        main,
        "answer_global_growth_version_comparison",
        raise_model_error,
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

    assert response.status_code == 503
    assert response.json() == {
        "detail": {
            "code": "model_service_unavailable",
            "message": "研究模型暂时不可用，请稍后重试。",
        }
    }


def test_chat_returns_stable_response_when_model_times_out(
    monkeypatch,
) -> None:
    """模型无响应超时也必须映射为可恢复的 503。"""

    async def raise_model_timeout(question: str) -> None:
        raise ModelRequestTimeoutError(60)

    monkeypatch.setattr(
        main,
        "answer_global_growth_version_comparison",
        raise_model_timeout,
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

    assert response.status_code == 503
    assert response.json() == {
        "detail": {
            "code": "model_service_unavailable",
            "message": "研究模型暂时不可用，请稍后重试。",
        }
    }
