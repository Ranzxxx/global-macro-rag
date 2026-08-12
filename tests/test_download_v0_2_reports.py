from __future__ import annotations

from urllib.parse import urlparse

from ingestion.document_contract import DocumentMetadata
from ingestion.download_v0_2_reports import REPORTS, metadata_payload


def test_v0_2_corpus_has_five_ai_and_five_nev_reports() -> None:
    topics = [report.corpus_topic for report in REPORTS]

    assert len(REPORTS) == 10
    assert topics.count("artificial-intelligence") == 5
    assert topics.count("new-energy-vehicles") == 5
    assert len({report.document_key for report in REPORTS}) == 10
    assert {
        urlparse(report.source_url).hostname for report in REPORTS
    } <= {
        "www.bis.org",
        "www.oecd.org",
        "documents1.worldbank.org",
        "iea.blob.core.windows.net",
    }


def test_v0_2_metadata_payload_keeps_only_ingestion_contract_fields() -> None:
    report = REPORTS[0]

    payload = metadata_payload(report, "a" * 64)

    assert payload == {
        "institution": report.institution,
        "report_series": report.report_series,
        "title": report.title,
        "report_version": report.report_version,
        "published_on": report.published_on,
        "source_url": report.source_url,
        "downloaded_at": payload["downloaded_at"],
        "content_sha256": "a" * 64,
    }
    assert "license_note" not in payload
    assert "landing_url" not in payload
    assert DocumentMetadata.model_validate(payload).content_sha256 == "a" * 64
