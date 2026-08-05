from backend.app.services.global_growth_comparison import (
    GlobalGrowthComparisonService,
    extract_world_2026_forecast,
)
from backend.app.services.hybrid_search import HybridSearchResult
from backend.app.services.report_filter import ReportFilter


def test_extract_world_2026_forecast_reads_the_2026f_column() -> None:
    content = (
        "Real GDP 2023 2024 2025e 2026f 2027f "
        "World 2.8 2.9 2.9 2.5 2.8"
    )

    assert extract_world_2026_forecast(content) == 2.5


def test_extract_world_2026_forecast_returns_none_without_forecast_table() -> None:
    assert extract_world_2026_forecast(
        "Global growth could fall to 1.3 percent in 2026."
    ) is None


def test_extract_world_2026_forecast_reads_oecd_interim_world_row() -> None:
    content = (
        "Table 1. Global growth is expected to moderate. "
        "2025 Interim EO\nprojections Difference from December EO "
        "Interim EO\nprojections Difference from December EO "
        "World 3.3 2.9 0.0 3.0 -0.1"
    )

    assert extract_world_2026_forecast(content) == 2.9


class _FallbackHybridSearch:
    def __init__(self, table_result: HybridSearchResult) -> None:
        self.table_result = table_result
        self.fallback_calls: list[dict[str, object]] = []

    def search_single_fact(self, **kwargs):
        return None, []

    def search_reports(self, **kwargs):
        self.fallback_calls.append(kwargs)
        if kwargs["keyword_query"] == '"World" "2026f"':
            return [self.table_result]
        return []


def test_comparison_uses_table_fallback_when_initial_top_k_misses() -> None:
    result = HybridSearchResult(
        chunk_id=34,
        document_id=2,
        institution="World Bank",
        report_series="Global Economic Prospects",
        report_version="2026-01",
        source_url="https://example.test/gep-jan.pdf",
        page_start=25,
        page_end=25,
        content="Real GDP 2023 2024 2025e 2026f 2027f World 2.8 2.8 2.7 2.6 2.7",
        rrf_score=0.1,
        full_text_rank=1,
        vector_rank=1,
    )
    search = _FallbackHybridSearch(result)
    service = GlobalGrowthComparisonService(
        settings=None,  # type: ignore[arg-type]
        hybrid_search=search,  # type: ignore[arg-type]
    )

    forecast = service.get_2026_forecast(
        ReportFilter("World Bank", "Global Economic Prospects", "2026-01")
    )

    assert forecast.value_percent == 2.6
    assert search.fallback_calls[0]["limit"] == 20
    assert search.fallback_calls[0]["candidate_limit"] == 20
