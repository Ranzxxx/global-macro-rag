"""普通 grounded 路线的资源预算测试。"""

import pytest

from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.usage import RunUsage

from backend.app.grounded_macro_agent import RUN_USAGE_LIMITS


def test_grounded_route_allows_the_observed_bounded_tool_batch() -> None:
    """7 次检索可覆盖 1+2+2+2 批次，且模型请求仍受限。"""

    assert RUN_USAGE_LIMITS.tool_calls_limit == 7
    assert RUN_USAGE_LIMITS.request_limit == 6
    RUN_USAGE_LIMITS.check_before_tool_call(RunUsage(tool_calls=7))


def test_grounded_route_rejects_an_eighth_tool_call() -> None:
    """修复不能解除资源保护，超过 7 次仍必须被 PydanticAI 拒绝。"""

    with pytest.raises(UsageLimitExceeded, match="tool_calls_limit of 7"):
        RUN_USAGE_LIMITS.check_before_tool_call(RunUsage(tool_calls=8))
