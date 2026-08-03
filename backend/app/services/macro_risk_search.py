"""宏观风险路线的多子查询检索与证据去重。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from backend.app.services.query_planner import (
    MacroRiskSearchPlan,
    MacroRiskSubquery,
)
from backend.app.services.report_search import DatabaseSettings

if TYPE_CHECKING:
    from backend.app.services.hybrid_search import (
        HybridSearchResult,
        HybridSearchService,
    )


@dataclass(frozen=True)
class MacroRiskEvidence:
    """一个风险证据片段及其覆盖的主题。"""

    result: HybridSearchResult
    topics: tuple[str, ...]
    topic_labels: tuple[str, ...]


def merge_macro_risk_evidence(
    grouped_results: list[tuple[MacroRiskSubquery, list[HybridSearchResult]]],
    limit: int = 12,
) -> list[MacroRiskEvidence]:
    """按子查询顺序合并并去重，保证不同风险主题都有证据预算。"""
    if not 1 <= limit <= 20:
        raise ValueError("limit 必须在 1 到 20 之间。")

    merged: dict[int, MacroRiskEvidence] = {}

    for subquery, results in grouped_results:
        for result in results:
            existing = merged.get(result.chunk_id)
            if existing is None:
                if len(merged) >= limit:
                    continue
                merged[result.chunk_id] = MacroRiskEvidence(
                    result=result,
                    topics=(subquery.topic,),
                    topic_labels=(subquery.label,),
                )
                continue

            merged[result.chunk_id] = MacroRiskEvidence(
                result=existing.result,
                topics=tuple(dict.fromkeys((*existing.topics, subquery.topic))),
                topic_labels=tuple(
                    dict.fromkeys((*existing.topic_labels, subquery.label))
                ),
            )

    return list(merged.values())[:limit]


class MacroRiskSearchService:
    """执行固定风险子查询，并将结果限制在同一份报告内。"""

    def __init__(self, settings: DatabaseSettings) -> None:
        # 延迟导入，避免 API 进程启动时加载 Torch/BGE-M3。
        from backend.app.services.hybrid_search import HybridSearchService

        self._hybrid_search: HybridSearchService = HybridSearchService(settings)

    def search_plan(
        self,
        plan: MacroRiskSearchPlan,
        per_subquery_limit: int = 3,
        final_limit: int = 12,
    ) -> list[MacroRiskEvidence]:
        """按固定主题检索，并执行文档身份过滤和 chunk 去重。"""
        if not 1 <= per_subquery_limit <= 5:
            raise ValueError("per_subquery_limit 必须在 1 到 5 之间。")

        grouped_results: list[
            tuple[MacroRiskSubquery, list[HybridSearchResult]]
        ] = []
        for subquery in plan.subqueries:
            results = self._hybrid_search.search_reports(
                semantic_query=subquery.semantic_query,
                keyword_query=subquery.keyword_query,
                institution=plan.institution,
                report_series=plan.report_series,
                report_version=plan.report_version,
                limit=per_subquery_limit,
                candidate_limit=min(20, per_subquery_limit * 2),
            )
            grouped_results.append((subquery, results))

        return merge_macro_risk_evidence(
            grouped_results=grouped_results,
            limit=final_limit,
        )
