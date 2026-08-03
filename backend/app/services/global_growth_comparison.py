import re
from dataclasses import dataclass

from backend.app.schemas import Citation
from backend.app.services.hybrid_search import (
    HybridSearchResult,
    HybridSearchService,
)
from backend.app.services.report_filter import ReportFilter
from backend.app.services.report_search import DatabaseSettings


# 表格中 World 行前五列依次是：
# 2023、2024、2025e、2026f、2027f。
_WORLD_ROW_PATTERN = re.compile(
    r"\bWorld\s+"
    r"\d+(?:\.\d+)?\s+"  # 2023
    r"\d+(?:\.\d+)?\s+"  # 2024
    r"\d+(?:\.\d+)?\s+"  # 2025e
    r"(?P<forecast_2026>\d+(?:\.\d+)?)"  # 2026f
)

@dataclass(frozen=True)
class GlobalGrowthForecast:
    """一份报告中提取出的 2026 年全球增长预测。"""

    report_version: str
    forecast_year: int
    value_percent: float
    citation: Citation

@dataclass(frozen=True)
class GlobalGrowthComparison:
    """两个报告版本之间的全球增长预测变化。"""

    older: GlobalGrowthForecast
    newer: GlobalGrowthForecast
    change_percentage_points: float


def extract_world_2026_forecast(content: str) -> float | None:
    """从包含年度预测表的 chunk 中提取 World 的 2026f 数值。"""
    # 防止在不含年度预测列的普通段落中误匹配 World。
    if "2026f" not in content:
        return None

    match = _WORLD_ROW_PATTERN.search(content)
    if not match:
        return None

    return float(match.group("forecast_2026"))


def build_citation(result: HybridSearchResult) -> Citation:
    """由真实检索结果构建用户可见引用。"""
    return Citation(
        source_id=(
            f"source-document-{result.document_id}-"
            f"chunk-{result.chunk_id}"
        ),
        title=(
            f"{result.institution} — "
            f"{result.report_series} ({result.report_version})"
        ),
        url=result.source_url,
        page_start=result.page_start,
        page_end=result.page_end,
        excerpt=result.content.replace("\n", " ").strip()[:500],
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
            limit=5,
            candidate_limit=10,
        )

        for result in results:
            value_percent = extract_world_2026_forecast(result.content)

            if value_percent is not None:
                return GlobalGrowthForecast(
                    report_version=report_version,
                    forecast_year=2026,
                    value_percent=value_percent,
                    citation=build_citation(result),
                )

        raise LookupError(
            f"未在 {report_version} 的检索证据中找到 "
            "2026 年 World 增长预测表格。"
        )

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
