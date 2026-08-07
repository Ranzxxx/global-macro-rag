import pytest
from pydantic_ai import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    models,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

lesson = pytest.importorskip(
    "learning.lesson_11_testable_agent",
    reason="本地课程目录 learning/ 不随公共仓库分发。",
)
MacroReportService = lesson.MacroReportService
macro_agent = lesson.macro_agent

# 阻止测试意外发送真实模型请求。
models.ALLOW_MODEL_REQUESTS = False


def fake_macro_model(
    messages: list[ModelMessage],
    info: AgentInfo,
) -> ModelResponse:
    """用本地函数模拟两步模型行为。"""

    # 第一步：模拟模型指定调用工具，且明确查询 2026-06。
    if len(messages) == 1:
        assert "2026-06" in str(messages[0])

        return ModelResponse(
            parts=[
                ToolCallPart(
                    "lookup_global_growth",
                    {"report_version": "2026-06"},
                )
            ]
        )

    # 第二步：确认收到了工具返回值，再生成最终文本。
    tool_result = messages[-1].parts[0]
    assert tool_result.part_kind == "tool-return"
    assert "2026-06：2.5%" in str(tool_result)

    return ModelResponse(
        parts=[TextPart("已查询 2026-06 版本：全球 GDP 增长预测为 2.5%。")]
    )


def test_macro_agent_queries_expected_version() -> None:
    service = MacroReportService()

    with macro_agent.override(model=FunctionModel(fake_macro_model)):
        result = macro_agent.run_sync(
            "查询 2026-06 版本的全球 GDP 增长预测。",
            deps=service,
        )

    # 这次不只是“工具被调用”，还验证了指定参数。
    assert service.requested_versions == ["2026-06"]
    assert result.output == "已查询 2026-06 版本：全球 GDP 增长预测为 2.5%。"
