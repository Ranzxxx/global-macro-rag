"""Unit tests for deterministic evaluation scoring."""

from backend.app.schemas import ChatResponse
from tests.evaluation.grader import anchor_matches, evaluate_case, parse_source_id


def test_source_id_parser_requires_canonical_format() -> None:
    assert parse_source_id("source-document-12-chunk-34") == (12, 34)
    assert parse_source_id("invented-source") is None


def test_anchor_matching_ignores_pdf_line_breaks() -> None:
    assert anchor_matches(
        "Global growth is projected to\nslow to 2.5 percent in 2026.",
        "global growth is projected to slow to 2.5 percent in 2026",
    )


def test_grader_rejects_wrong_numeric_answer() -> None:
    case = {
        "id": "fact",
        "expected_route": "single_fact_global_growth",
        "expected_behavior": "answer",
        "report_identity": {
            "institution": "World Bank",
            "report_series": "Global Economic Prospects",
            "report_version": "2026-06",
        },
        "expected_facts": [{"value": 2.5, "unit": "percent", "forecast_year": 2026}],
        "gold_evidence": [],
    }
    payload = ChatResponse(
        answer="2026 年全球 GDP 增长预测为 2.6%。",
        citations=[],
        confidence=0.5,
        mode="grounded",
        disclaimer="内容仅供研究参考，不构成投资建议。",
    ).model_dump()
    result = evaluate_case(case, 200, payload, [])
    assert not result.passed
    assert not result.checks["fact_0_value"]
