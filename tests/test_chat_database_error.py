"""聊天接口数据库不可用时的错误映射测试。"""

import psycopg
from fastapi.testclient import TestClient

from backend.app import main


def test_chat_returns_clear_response_when_database_is_unavailable(
    monkeypatch,
) -> None:
    """数据库连接失败不应暴露为未处理的 500 错误。"""

    async def raise_database_error(question: str) -> None:
        """模拟版本比较路线访问 PostgreSQL 时连接失败。"""
        raise psycopg.OperationalError("connection timeout expired")

    # 替换路由最先调用的业务函数，避免真实加载模型和访问数据库。
    monkeypatch.setattr(
        main,
        "answer_global_growth_version_comparison",
        raise_database_error,
    )

    client = TestClient(main.app, raise_server_exceptions=False)
    response = client.post(
        "/api/v1/chat",
        json={"question": "比较 2026-01 和 2026-06 两版全球增长预测。"},
    )

    assert response.status_code == 503
    assert response.json() == {
        "detail": {
            "code": "research_database_unavailable",
            "message": (
                "研究数据库暂不可用。请确认 Docker Desktop 已启动，"
                "并运行 docker compose up -d 后重试。"
            ),
        }
    }
