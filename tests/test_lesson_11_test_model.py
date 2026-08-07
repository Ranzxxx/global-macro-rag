import pytest
from pydantic_ai import models
from pydantic_ai.models.test import TestModel

lesson = pytest.importorskip(
    "learning.lesson_11_testable_agent",
    reason="本地课程目录 learning/ 不随公共仓库分发。",
)
MacroReportService = lesson.MacroReportService
macro_agent = lesson.macro_agent

# 测试期间禁止意外调用 DeepSeek 等真实模型。
models.ALLOW_MODEL_REQUESTS = False


def test_macro_agent_calls_report_tool() -> None:
    service = MacroReportService()

    # 临时替换真实模型；离开 with 块后自动恢复 DeepSeek 模型。
    with macro_agent.override(model=TestModel()):
        result = macro_agent.run_sync(
            "查询一个全球 GDP 增长预测版本。",
            deps=service,
        )

    # 验证工具通过 ctx.deps 调用了测试服务。
    assert len(service.requested_versions) == 1
    assert service.requested_versions[0] in {"2026-01", "2026-06"}

    # TestModel 会给出测试用途的文本结果。
    assert isinstance(result.output, str)
