"""聊天接口资源预算异常的回归测试。"""

from fastapi.testclient import TestClient
from pydantic_ai.exceptions import UsageLimitExceeded

from backend.app import main


def test_chat_returns_clear_response_when_agent_budget_is_exceeded(
    monkeypatch,
) -> None:
    """预算耗尽不应暴露为未处理的 500 错误。"""

    async def raise_usage_limit(question: str) -> None:
        """模拟 Agent 在运行时超出工具或模型调用预算。"""
        raise UsageLimitExceeded("tool call budget exceeded")

    # 只替换本次测试中 main.py 实际调用的函数，不会调用真实 Agent。
    monkeypatch.setattr(main, "answer_grounded_question", raise_usage_limit)

    client = TestClient(main.app, raise_server_exceptions=False)
    response = client.post(
        "/api/v1/chat",
        json={"question": "请比较多个版本的全球增长预测。"},
    )

    assert response.status_code == 503
    assert response.json() == {
        "detail": {
            "code": "agent_budget_exceeded",
            "message": "本次研究步骤超过系统预算。请缩小问题范围后重试。",
        }
    }
