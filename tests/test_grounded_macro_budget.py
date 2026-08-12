"""普通 grounded 路线的资源预算测试。"""

from backend.app.grounded_macro_agent import RUN_USAGE_LIMITS


def test_grounded_route_keeps_a_bounded_five_tool_budget() -> None:
    """改写问法可完成额外检索，但不会解除模型请求上限。"""

    assert RUN_USAGE_LIMITS.tool_calls_limit == 5
    assert RUN_USAGE_LIMITS.request_limit == 6
