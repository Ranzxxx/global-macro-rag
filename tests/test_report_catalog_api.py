"""报告目录 API 的单元测试。"""

from datetime import date

from fastapi.testclient import TestClient

from backend.app import main
from backend.app.services.report_search import ReportCatalogResult


def test_reports_endpoint_returns_database_catalog(monkeypatch) -> None:
    """前端目录必须使用数据库返回的实时报告数量，而不是写死数字。"""

    class FakeReportSearchService:
        def __init__(self, settings) -> None:
            pass

        def list_reports(self) -> list[ReportCatalogResult]:
            return [
                ReportCatalogResult(
                    id=1,
                    institution="World Bank",
                    report_series="Global Economic Prospects",
                    title="Global Economic Prospects -- June 2026",
                    report_version="2026-06",
                    published_on=date(2026, 6, 10),
                    source_url="https://example.com/gep.pdf",
                    chunk_count=791,
                ),
                ReportCatalogResult(
                    id=2,
                    institution="IMF",
                    report_series="World Economic Outlook",
                    title="World Economic Outlook -- April 2026",
                    report_version="2026-04",
                    published_on=date(2026, 4, 14),
                    source_url="https://example.com/weo.pdf",
                    chunk_count=738,
                ),
            ]

    monkeypatch.setattr(main, "ReportSearchService", FakeReportSearchService)

    response = TestClient(main.app).get("/api/v1/reports")

    assert response.status_code == 200
    payload = response.json()
    assert payload["report_count"] == 2
    assert payload["reports"][1]["institution"] == "IMF"
    assert payload["reports"][1]["chunk_count"] == 738
