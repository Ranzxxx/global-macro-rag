"""真实研报全文检索的集成测试。

此测试需要本地 Docker PostgreSQL 已启动，且 GEP 2026-06 已入库。
它不会调用 DeepSeek，也不会写入数据库。
"""

import os

import pytest

if os.getenv("RUN_INTEGRATION_TESTS") != "1":
    pytest.skip(
        "需要 Docker PostgreSQL 和本地语料；设置 RUN_INTEGRATION_TESTS=1 后执行。",
        allow_module_level=True,
    )

from backend.app.services.report_search import (
    DatabaseSettings,
    ReportSearchService,
)


def test_global_growth_query_returns_2026_forecast_evidence() -> None:
    """短英文查询应召回包含 2026 年全球增长预测的真实证据。"""

    service = ReportSearchService(DatabaseSettings())

    results = service.search_reports(
        query="global growth 2026",
        institution="World Bank",
        report_series="Global Economic Prospects",
        report_version="2026-06",
        limit=5,
    )

    # 基础检索契约：必须找到来自指定报告版本的结果。
    assert results
    assert all(result.report_version == "2026-06" for result in results)
    assert all(result.institution == "World Bank" for result in results)
    assert all(result.report_series == "Global Economic Prospects" for result in results)
    assert all(result.source_url.startswith("https://thedocs.worldbank.org/") for result in results)

    # 核心业务证据：至少一个片段同时包含全球增长和 2.5% 预测。
    assert any(
        "global growth" in result.content.lower()
        and "2.5 percent" in result.content.lower()
        for result in results
    )
