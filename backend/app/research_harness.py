"""统一研究请求编排层。

ResearchHarness 借鉴 Runner/Orchestrator 的职责边界：

* 应用层确定路线，不能让模型决定报告身份或绕过检索；
* 每条路线通过注入的 handler 执行，便于单元测试和替换实现；
* 所有回答在返回 HTTP 层前经过共享的输出契约审计；
* 运行过程只记录安全的 route、状态和耗时，不记录问题正文、密钥或证据全文。

第一版不引入新的 Agent 框架，也不持久化运行状态。后续可以在此处扩展
ResearchPlan、EvidenceBundle、conversation_id 和更细粒度的 trace。
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum
from time import perf_counter
from uuid import uuid4

from backend.app.fact_audit import FactAuditError
from backend.app.model_runtime import ModelRequestTimeoutError
from backend.app.research_trace import (
    LoggingResearchTraceSink,
    ResearchFailureCategory,
    ResearchTrace,
    ResearchTraceSink,
)
from backend.app.schemas import ChatResponse
from backend.app.services.query_planner import (
    ReportSelectionRequiredError,
    UnsupportedMacroRiskQuestionError,
    UnsupportedSingleFactQuestionError,
    UnsupportedVersionComparisonQuestionError,
    build_global_growth_comparison_plan,
    build_macro_risk_search_plan,
    build_single_fact_search_plan,
)


logger = logging.getLogger(__name__)

DISCLAIMER = "内容仅供研究参考，不构成投资建议。"


class ResearchRoute(StrEnum):
    """当前后端支持的研究路线。"""

    GLOBAL_GROWTH_VERSION_COMPARISON = "global_growth_version_comparison"
    MACRO_RISK_ANALYSIS = "macro_risk_analysis"
    SINGLE_FACT_GLOBAL_GROWTH = "single_fact_global_growth"
    GROUNDED_GENERAL = "grounded_general"


class ResearchHarnessContractError(ValueError):
    """handler 返回结果不符合公共研究回答契约。"""


def classify_research_failure(exc: Exception) -> ResearchFailureCategory:
    """将内部异常归为安全、有限的失败类别，而非记录异常原文。"""

    if isinstance(exc, FactAuditError):
        return ResearchFailureCategory.FACT_AUDIT
    if isinstance(exc, ModelRequestTimeoutError):
        return ResearchFailureCategory.MODEL
    if isinstance(exc, ResearchHarnessContractError):
        return ResearchFailureCategory.CONTRACT
    if isinstance(exc, ReportSelectionRequiredError):
        return ResearchFailureCategory.ROUTING
    if exc.__class__.__module__.startswith("psycopg"):
        return ResearchFailureCategory.DATABASE
    if exc.__class__.__name__ in {"EmbeddingModelInitializationError"}:
        return ResearchFailureCategory.RETRIEVAL
    if exc.__class__.__module__.startswith("pydantic_ai"):
        return ResearchFailureCategory.MODEL
    return ResearchFailureCategory.UNKNOWN


@dataclass(frozen=True)
class ResearchRouteSelection:
    """一次路由判断的不可变结果。"""

    route: ResearchRoute


AnswerHandler = Callable[[str], Awaitable[ChatResponse]]


@dataclass(frozen=True)
class ResearchHandlers:
    """Harness 使用的业务 handler 集合。

    通过依赖注入传入，而不是在 Harness 内部直接导入业务函数，
    这样 API 测试可以替换单条路线，不需要调用真实 DeepSeek、GPU 或数据库。
    """

    comparison: AnswerHandler
    risk: AnswerHandler
    single_fact: AnswerHandler
    grounded: AnswerHandler


def select_research_route(question: str) -> ResearchRouteSelection:
    """使用现有确定性 query planner 选择唯一研究路线。

    这里保留路线的优先级：版本比较 -> 宏观风险 -> 单一事实 -> 普通 grounded。
    只有对应 planner 明确表示“不属于此路线”时才继续尝试。
    报告身份不完整时仍然保留路线意图，让具体 handler 负责返回稳定的
    report_selection_required 错误；否则 API 层会在 handler 运行前丢失数据库、
    模型和业务错误的正确映射。
    """

    try:
        build_global_growth_comparison_plan(question)
    except UnsupportedVersionComparisonQuestionError:
        pass
    except ReportSelectionRequiredError:
        return ResearchRouteSelection(
            route=ResearchRoute.GLOBAL_GROWTH_VERSION_COMPARISON,
        )
    else:
        return ResearchRouteSelection(
            route=ResearchRoute.GLOBAL_GROWTH_VERSION_COMPARISON,
        )

    try:
        build_macro_risk_search_plan(question)
    except UnsupportedMacroRiskQuestionError:
        pass
    except ReportSelectionRequiredError:
        return ResearchRouteSelection(route=ResearchRoute.MACRO_RISK_ANALYSIS)
    else:
        return ResearchRouteSelection(route=ResearchRoute.MACRO_RISK_ANALYSIS)

    try:
        build_single_fact_search_plan(question)
    except UnsupportedSingleFactQuestionError:
        return ResearchRouteSelection(route=ResearchRoute.GROUNDED_GENERAL)
    except ReportSelectionRequiredError:
        return ResearchRouteSelection(
            route=ResearchRoute.SINGLE_FACT_GLOBAL_GROWTH,
        )
    else:
        return ResearchRouteSelection(
            route=ResearchRoute.SINGLE_FACT_GLOBAL_GROWTH,
        )


def audit_chat_response(response: ChatResponse) -> ChatResponse:
    """审计所有研究路线共享的 HTTP 输出契约。

    路线专属的证据校验仍由各自 Agent/service 完成；这里仅检查跨路线
    都必须成立的边界，避免某条新路线绕过免责声明、引用或结构互斥规则。
    """

    if response.mode != "grounded":
        raise ResearchHarnessContractError(
            "研究 Harness 只允许返回 grounded 回答。"
        )

    if response.disclaimer != DISCLAIMER:
        raise ResearchHarnessContractError("回答缺少统一研究免责声明。")

    citation_ids = [citation.source_id for citation in response.citations]
    if any(not source_id.strip() for source_id in citation_ids):
        raise ResearchHarnessContractError("引用必须包含非空 source_id。")

    if any(
        not citation.title.strip() or not citation.url.strip()
        for citation in response.citations
    ):
        raise ResearchHarnessContractError("引用必须包含真实标题和 URL。")

    if response.comparison is not None and response.risk_analysis is not None:
        raise ResearchHarnessContractError(
            "版本比较回答不能同时包含宏观风险结构。"
        )

    return response


class ResearchHarness:
    """统一编排当前四种研究回答路线。"""

    def __init__(
        self,
        handlers: ResearchHandlers,
        trace_sink: ResearchTraceSink | None = None,
    ) -> None:
        self._handlers = handlers
        self._trace_sink = trace_sink or LoggingResearchTraceSink(logger)

    async def run(self, question: str) -> ChatResponse:
        """选择路线、执行 handler、审计结果并记录安全 trace。"""

        trace_id = uuid4().hex
        started_at = perf_counter()
        selection = select_research_route(question)

        handler = {
            ResearchRoute.GLOBAL_GROWTH_VERSION_COMPARISON:
                self._handlers.comparison,
            ResearchRoute.MACRO_RISK_ANALYSIS: self._handlers.risk,
            ResearchRoute.SINGLE_FACT_GLOBAL_GROWTH:
                self._handlers.single_fact,
            ResearchRoute.GROUNDED_GENERAL: self._handlers.grounded,
        }[selection.route]

        self._trace_sink.record(
            ResearchTrace(
                trace_id=trace_id,
                route=selection.route.value,
                status="started",
                elapsed_ms=0.0,
            )
        )

        try:
            response = await handler(question)
            if not isinstance(response, ChatResponse):
                raise ResearchHarnessContractError(
                    "研究路线 handler 必须返回 ChatResponse。"
                )
            audited_response = audit_chat_response(response)
        except Exception as exc:
            elapsed_ms = round((perf_counter() - started_at) * 1000, 2)
            failure_category = classify_research_failure(exc)
            self._trace_sink.record(
                ResearchTrace(
                    trace_id=trace_id,
                    route=selection.route.value,
                    status="failed",
                    elapsed_ms=elapsed_ms,
                    failure_category=failure_category,
                )
            )
            raise

        elapsed_ms = round((perf_counter() - started_at) * 1000, 2)
        self._trace_sink.record(
            ResearchTrace(
                trace_id=trace_id,
                route=selection.route.value,
                status="completed",
                elapsed_ms=elapsed_ms,
                citation_count=len(audited_response.citations),
            )
        )
        return audited_response
