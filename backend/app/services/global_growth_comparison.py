from dataclasses import dataclass

from backend.app.evidence_bundle import (
    DeterministicFact,
    EvidenceBundle,
    build_source_id,
)
from backend.app.schemas import Citation
from backend.app.services.hybrid_search import (
    HybridSearchResult,
    HybridSearchService,
)
from backend.app.services.report_filter import ReportFilter
from backend.app.services.report_search import DatabaseSettings
from backend.app.services.global_growth_extraction import (
    extract_world_2026_forecast,
)
from backend.app.services.global_growth_errors import (
    GlobalGrowthEvidenceUnavailableError,
)

@dataclass(frozen=True)
class GlobalGrowthForecast:
    """一份报告中提取出的 2026 年全球增长预测。"""

    report_version: str
    forecast_year: int
    value_percent: float
    citation: Citation
    bundle: EvidenceBundle

@dataclass(frozen=True)
class GlobalGrowthComparison:
    """两个报告版本之间的全球增长预测变化。"""

    older: GlobalGrowthForecast
    newer: GlobalGrowthForecast
    change_percentage_points: float


def build_forecast_bundle(
    result: HybridSearchResult,
    value_percent: float,
) -> EvidenceBundle:
    """将表格提取的预测和值的证据绑定成一个最小 Bundle。"""

    source_id = build_source_id(result.document_id, result.chunk_id)
    return EvidenceBundle.from_hybrid_results(
        route="global_growth_version_comparison",
        results=[result],
        facts=[
            DeterministicFact(
                metric="global_real_gdp_growth",
                value=value_percent,
                unit="percent",
                forecast_year=2026,
                source_ids=(source_id,),
            )
        ],
    )


class GlobalGrowthComparisonService:
    """全球增长预测的受控版本比较服务。"""

    def __init__(
        self,
        settings: DatabaseSettings,
        hybrid_search: HybridSearchService | None = None,
    ) -> None:
        # API 路由会传入共享服务，避免比较路线重复加载 BGE-M3。
        self._hybrid_search = hybrid_search or HybridSearchService(settings)

    def get_2026_forecast(
        self,
        report_filter: ReportFilter,
    ) -> GlobalGrowthForecast:
        """检索指定报告版本，并从表格证据中提取 2026f。"""
        if not report_filter.is_complete:
            raise ValueError("版本比较必须提供完整的报告三维身份。")

        report_version = report_filter.report_version
        _, results = self._hybrid_search.search_single_fact(
            question=(
                f"{report_filter.institution} {report_filter.report_series} "
                f"{report_version} 版本的 2026 年全球 GDP "
                "增长预测是多少？"
            ),
            limit=10,
            candidate_limit=20,
        )

        value = self._find_forecast(results)
        if value is not None:
            result = next(
                result
                for result in results
                if extract_world_2026_forecast(result.content) is not None
            )
            bundle = build_forecast_bundle(result, value)
            return GlobalGrowthForecast(
                report_version=report_version,
                forecast_year=2026,
                value_percent=value,
                citation=bundle.canonicalize_citations([
                    build_source_id(result.document_id, result.chunk_id)
                ])[0],
                bundle=bundle,
            )

        # 表格问题对自然语言语义检索较敏感；未命中时追加面向表头和
        # World 行的全文+向量检索。候选上限为 20，仍受数据库服务边界限制。
        fallback_queries = (
            (
                f"{report_filter.institution} {report_filter.report_series} "
                f"{report_version} World 2026f growth forecast",
                '"World" "2026f"',
            ),
            (
                f"{report_filter.institution} {report_filter.report_series} "
                f"{report_version} World 2026 growth table",
                "World 2026 growth",
            ),
        )

        for semantic_query, keyword_query in fallback_queries:
            fallback_results = self._hybrid_search.search_reports(
                semantic_query=semantic_query,
                keyword_query=keyword_query,
                institution=report_filter.institution,
                report_series=report_filter.report_series,
                report_version=report_version,
                limit=20,
                candidate_limit=20,
            )
            value = self._find_forecast(fallback_results)
            if value is not None:
                result = next(
                    result
                    for result in fallback_results
                    if extract_world_2026_forecast(result.content) is not None
                )
                bundle = build_forecast_bundle(result, value)
                return GlobalGrowthForecast(
                    report_version=report_version,
                    forecast_year=2026,
                    value_percent=value,
                    citation=bundle.canonicalize_citations([
                        build_source_id(result.document_id, result.chunk_id)
                    ])[0],
                    bundle=bundle,
                )

        raise GlobalGrowthEvidenceUnavailableError(
            f"未在 {report_version} 的检索证据中找到 "
            "2026 年 World 增长预测表格。"
        )

    @staticmethod
    def _find_forecast(
        results: list[HybridSearchResult],
    ) -> float | None:
        for result in results:
            value_percent = extract_world_2026_forecast(result.content)
            if value_percent is not None:
                return value_percent
        return None

    def compare_2026_forecasts(
        self,
        institution: str,
        report_series: str,
        older_report_version: str,
        newer_report_version: str,
    ) -> GlobalGrowthComparison:
        """按“新版本 - 旧版本”计算预测变化，单位是百分点。"""
        older = self.get_2026_forecast(
            ReportFilter(institution, report_series, older_report_version)
        )
        newer = self.get_2026_forecast(
            ReportFilter(institution, report_series, newer_report_version)
        )

        return GlobalGrowthComparison(
            older=older,
            newer=newer,
            change_percentage_points=round(
                newer.value_percent - older.value_percent,
                1,
            ),
        )


def main() -> None:
    service = GlobalGrowthComparisonService(DatabaseSettings())

    comparison = service.compare_2026_forecasts(
        institution="World Bank",
        report_series="Global Economic Prospects",
        older_report_version="2026-01",
        newer_report_version="2026-06",
    )

    print("2026 年全球 GDP 增长预测版本比较")
    print(
        f"{comparison.older.report_version}："
        f"{comparison.older.value_percent:.1f}% "
        f"（第 {comparison.older.citation.page_start} 页）"
    )
    print(
        f"{comparison.newer.report_version}："
        f"{comparison.newer.value_percent:.1f}% "
        f"（第 {comparison.newer.citation.page_start} 页）"
    )
    print(
        "变化（新 - 旧）："
        f"{comparison.change_percentage_points:+.1f} 个百分点"
    )


if __name__ == "__main__":
    main()
