"""将受控版本比较结果转换为 HTTP 可返回的回答。"""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING

from backend.app.evidence_bundle import EvidenceBundle
from backend.app.fact_audit import audit_version_comparison_response
from backend.app.schemas import ChatResponse, GlobalGrowthComparison
from backend.app.services.query_planner import (
    build_global_growth_comparison_plan,
)
from backend.app.services.report_search import DatabaseSettings

if TYPE_CHECKING:
    from backend.app.services.global_growth_comparison import (
        GlobalGrowthComparisonService,
    )


@lru_cache(maxsize=1)
def get_comparison_service() -> "GlobalGrowthComparisonService":
    """仅在真正执行版本比较时加载向量检索服务和 bge-m3。"""
    from backend.app.controlled_macro_agent import get_hybrid_search_service
    from backend.app.services.global_growth_comparison import (
        GlobalGrowthComparisonService,
    )

    return GlobalGrowthComparisonService(
        DatabaseSettings(),
        hybrid_search=get_hybrid_search_service(),
    )


async def answer_global_growth_version_comparison(
    question: str,
) -> ChatResponse:
    """执行两版本检索、确定性提取和百分点计算。"""
    plan = build_global_growth_comparison_plan(question)

    comparison = get_comparison_service().compare_2026_forecasts(
        institution=plan.institution,
        report_series=plan.report_series,
        older_report_version=plan.older_report_version,
        newer_report_version=plan.newer_report_version,
    )
    bundle = EvidenceBundle.combine(
        route="global_growth_version_comparison",
        bundles=[comparison.older.bundle, comparison.newer.bundle],
    )

    change = comparison.change_percentage_points
    if change < 0:
        change_text = f"下调了 {abs(change):.1f} 个百分点"
    elif change > 0:
        change_text = f"上调了 {change:.1f} 个百分点"
    else:
        change_text = "没有变化"

    answer = (
        f"{plan.institution} 的 {plan.report_series} 对 "
        f"{plan.forecast_year} 年全球 GDP 增长的预测，"
        f"从 {comparison.older.report_version} 版的 "
        f"{comparison.older.value_percent:.1f}% 变为 "
        f"{comparison.newer.report_version} 版的 "
        f"{comparison.newer.value_percent:.1f}%，"
        f"即{change_text}。"
    )

    return audit_version_comparison_response(
        ChatResponse(
            answer=answer,
            citations=bundle.canonicalize_citations([
                comparison.older.citation.source_id,
                comparison.newer.citation.source_id,
            ]),
            confidence=0.95,
            mode="grounded",
            comparison=GlobalGrowthComparison(
                forecast_year=plan.forecast_year,
                older_report_version=comparison.older.report_version,
                older_value_percent=comparison.older.value_percent,
                newer_report_version=comparison.newer.report_version,
                newer_value_percent=comparison.newer.value_percent,
                change_percentage_points=change,
            ),
            disclaimer="内容仅供研究参考，不构成投资建议。",
        ),
        bundle,
    )
