import pytest

from backend.app.services.query_planner import (
    ReportSelectionRequiredError,
    UnsupportedSingleFactQuestionError,
    build_single_fact_search_plan,
)


def test_global_growth_question_builds_controlled_search_plan() -> None:
    plan = build_single_fact_search_plan(
        "World Bank Global Economic Prospects 2026-06 版本的全球 GDP 增长预测是多少？"
    )

    assert plan.route == "single_fact_global_growth"
    assert plan.semantic_query == (
        "World Bank Global Economic Prospects 2026-06 版本的"
        "全球 GDP 增长预测是多少？"
    )
    assert plan.keyword_query == '"global growth" 2026'
    assert plan.institution == "World Bank"
    assert plan.report_series == "Global Economic Prospects"
    assert plan.report_version == "2026-06"


def test_versioned_question_without_report_identity_is_rejected() -> None:
    with pytest.raises(ReportSelectionRequiredError):
        build_single_fact_search_plan(
            "2026-06 版本的全球 GDP 增长预测是多少？"
        )


def test_unsupported_question_is_rejected_instead_of_using_a_bad_plan() -> None:
    with pytest.raises(UnsupportedSingleFactQuestionError):
        build_single_fact_search_plan("美国 2026 年通胀预测是多少？")
