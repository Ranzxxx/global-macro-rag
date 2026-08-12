"""Unit tests for retrieval-level metrics without PostgreSQL or BGE-M3."""

from dataclasses import dataclass

from tests.evaluation.retrieval import (
    RankedRecord,
    RetrievalCase,
    RetrievalQuery,
    build_retrieval_case,
    evaluate_retrieval_case,
    summarize_retrieval_results,
)
from backend.app.services.report_filter import ReportFilter


@dataclass(frozen=True)
class _Record:
    institution: str = "World Bank"
    report_series: str = "Global Economic Prospects"
    report_version: str = "2026-06"
    page_start: int | None = 25
    page_end: int | None = 25
    content: str = "Global growth is projected to slow to 2.5 percent in 2026."


def _case(*, behavior: str = "answer") -> RetrievalCase:
    return RetrievalCase(
        case_id="retrieval_case",
        behavior=behavior,
        recall_eligible=behavior == "answer",
        queries=(
            RetrievalQuery(
                label="fact",
                semantic_query="global growth",
                keyword_query='"global growth" 2026',
                report_filter=ReportFilter(
                    "World Bank", "Global Economic Prospects", "2026-06"
                ),
            ),
        ),
        gold_evidence=(
            {
                "page_start": 25,
                "page_end": 25,
                "anchor": "global growth is projected to slow to 2.5 percent in 2026",
            },
        ) if behavior == "answer" else (),
    )


def test_retrieval_metrics_count_a_gold_page_and_anchor_hit() -> None:
    result = evaluate_retrieval_case(
        _case(),
        mode="hybrid_rrf",
        cutoff=5,
        ranked_records=[RankedRecord(query_label="fact", rank=2, record=_Record())],
    )

    assert result.case_recall == 1.0
    assert result.evidence_recall == 1.0
    assert result.mean_reciprocal_rank == 0.5
    assert result.identity_ok


def test_retrieval_metrics_reject_wrong_report_identity() -> None:
    wrong = _Record(report_version="2026-01")
    result = evaluate_retrieval_case(
        _case(),
        mode="full_text",
        cutoff=5,
        ranked_records=[RankedRecord(query_label="fact", rank=1, record=wrong)],
    )

    assert not result.identity_ok
    assert result.case_recall == 1.0


def test_no_evidence_control_requires_an_empty_result_set() -> None:
    result = evaluate_retrieval_case(
        _case(behavior="no_evidence"),
        mode="vector",
        cutoff=5,
        ranked_records=[],
    )

    assert result.empty_ok
    assert result.case_recall is None


def test_summary_excludes_controls_from_recall_denominator() -> None:
    answer = evaluate_retrieval_case(
        _case(),
        mode="full_text",
        cutoff=5,
        ranked_records=[RankedRecord(query_label="fact", rank=1, record=_Record())],
    )
    control = evaluate_retrieval_case(
        _case(behavior="no_evidence"),
        mode="full_text",
        cutoff=5,
        ranked_records=[],
    )

    summary = summarize_retrieval_results([answer, control])

    assert summary[0]["answer_case_count"] == 1
    assert summary[0]["case_recall"] == 1.0
    assert summary[0]["expected_empty_pass_rate"] == 1.0


def test_retrieval_case_reuses_the_supported_single_fact_plan() -> None:
    case = build_retrieval_case(
        {
            "id": "single_fact",
            "question": "World Bank Global Economic Prospects 2026-06 版本的全球 GDP 增长预测是多少？",
            "expected_route": "single_fact_global_growth",
            "expected_behavior": "answer",
            "gold_evidence": [],
        }
    )

    assert case.queries[0].keyword_query == '"global growth" 2026'
    assert case.queries[0].report_filter.report_version == "2026-06"


def test_retrieval_case_keeps_a_canonical_query_for_golden_paraphrases() -> None:
    case = build_retrieval_case(
        {
            "id": "paraphrase",
            "question": "OECD Economic Outlook 2026-06 版预计 2026 年全球经济增长率是多少？",
            "expected_route": "single_fact_global_growth",
            "expected_behavior": "answer",
            "report_identity": {
                "institution": "OECD",
                "report_series": "Economic Outlook",
                "report_version": "2026-06",
            },
            "gold_evidence": [],
        }
    )

    assert case.queries[0].label == "single_fact_canonical_paraphrase"
    assert case.queries[0].keyword_query == '"global growth" 2026'


def test_comparison_case_builds_one_query_per_report_version() -> None:
    case = build_retrieval_case(
        {
            "id": "comparison",
            "question": "比较 World Bank Global Economic Prospects 2026-01 和 2026-06 两版对 2026 年全球 GDP 增长预测的变化。",
            "expected_route": "global_growth_version_comparison",
            "expected_behavior": "answer",
            "gold_evidence": [],
        }
    )

    assert [query.report_filter.report_version for query in case.queries] == [
        "2026-01",
        "2026-06",
    ]


def test_topic_case_uses_explicit_evaluation_query_without_changing_router() -> None:
    case = build_retrieval_case(
        {
            "id": "ai_topic",
            "question": "AI topic retrieval benchmark",
            "expected_route": "topic_retrieval",
            "expected_behavior": "answer",
            "report_identity": {
                "institution": "BIS",
                "report_series": "BIS Annual Economic Report",
                "report_version": "2024 Chapter III",
            },
            "retrieval_query": {
                "semantic_query": "artificial intelligence economy",
                "keyword_query": "\"artificial intelligence\" economy",
            },
            "gold_evidence": [],
        }
    )

    assert case.queries[0].label == "topic_retrieval"
    assert case.queries[0].report_filter.report_version == "2024 Chapter III"
    assert case.queries[0].keyword_query == '"artificial intelligence" economy'
