from dataclasses import dataclass
from typing import Literal

from pydantic import SecretStr
from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.deepseek import DeepSeekProvider
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.app.schemas import ChatResponse, Citation

class Settings(BaseSettings):
    """从项目根目录的 .env 读取配置。"""

    deepseek_api_key: SecretStr
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )

@dataclass
class DemoReport:
    version: str
    global_growth_forecast: float
    source_id: str
    title: str
    url: str

@dataclass
class MacroResearchDeps:
    """当前为内存演示数据，未来会替换为数据库服务。"""

    reports: dict[str, DemoReport]

    @property
    def allowed_source_ids(self) -> set[str]:
        return {report.source_id for report in self.reports.values()}
    
    def get_growth_forecast(self, report_version: str) -> str:
        report = self.reports[report_version]

        return (
            f"报告版本：{report.version}\n"
            f"全球 GDP 增长预测：{report.global_growth_forecast}%\n"
            f"来源标识：{report.source_id}\n"
            f"来源标题：{report.title}\n"
            f"来源地址：{report.url}\n"
            "数据性质：课程演示数据，不是正式宏观研究结论。"
        )
    
settings = Settings()

model = OpenAIChatModel(
    "deepseek-v4-flash",
    provider=DeepSeekProvider(
        api_key=settings.deepseek_api_key.get_secret_value()
    ),
)

macro_agent: Agent[MacroResearchDeps, ChatResponse] = Agent(
    model,
    deps_type=MacroResearchDeps,
    output_type=ChatResponse,
    retries={"output":2},
    instructions=(
        "你是全球宏观研究助手。"
        "当用户询问指定版本的全球 GDP 增长预测时，必须调用工具。"
        "只能依据工具返回内容作答。"
        "当前数据是课程演示数据：mode 必须是 demo，"
        "不得补充报告发布日期、经济原因或其他未提供的信息。"
        "必须提供工具返回的来源信息，并使用指定免责声明。"
    ),
)

@macro_agent.tool
def lookup_global_growth(
    ctx: RunContext[MacroResearchDeps],
    report_version: Literal["2026-01", "2026-06"],
) -> str:
    """查询指定报告版本的全球 GDP 增长预测。"""
    print(f"[宏观查询工具] report_version={report_version}")
    return ctx.deps.get_growth_forecast(report_version)

@macro_agent.output_validator
def validate_answer(
    ctx: RunContext[MacroResearchDeps],
    output: ChatResponse,
) -> ChatResponse:
    """验证来源来自本次检索结果，且不把演示数据伪装为正式结论。"""
    if output.mode != "demo":
        raise ModelRetry("当前仅有演示数据，mode 必须为 demo。")
    
    if not output.citations:
        raise ModelRetry("回答必须至少包含一条来源。")
    
    cited_source_ids = {citation.source_id for citation in output.citations}
    unknown_sources = cited_source_ids - ctx.deps.allowed_source_ids
    if unknown_sources:
        raise ModelRetry(f"包含未知来源：{sorted(unknown_sources)}。")
    
    return output


def build_demo_deps() -> MacroResearchDeps:
    """创建当前阶段的演示研报数据。"""
    return MacroResearchDeps(
        reports={
            "2026-01": DemoReport(
                version="2026-01",
                global_growth_forecast=2.6,
                source_id="demo-macro-report-2026-01",
                title="课程演示宏观报告版本 2026-01",
                url="https://example.com/demo-macro-report-2026-01",
            ),
            "2026-06": DemoReport(
                version="2026-06",
                global_growth_forecast=2.5,
                source_id="demo-macro-report-2026-06",
                title="课程演示宏观报告版本 2026-06",
                url="https://example.com/demo-macro-report-2026-06",
            ),
        }
    )


async def answer_question(question: str) -> ChatResponse:
    """供 FastAPI 路由调用的应用层函数。"""
    result = await macro_agent.run(
        question,
        deps=build_demo_deps(),
    )
    return result.output

