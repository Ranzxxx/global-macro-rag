"""Unit tests for separate full-text and vector candidate budgets."""

import pytest

from backend.app.services.hybrid_search import HybridSearchService


class FakeSearch:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def search_reports(self, **kwargs):
        self.calls.append(kwargs)
        return []


def _service() -> tuple[HybridSearchService, FakeSearch, FakeSearch]:
    service = object.__new__(HybridSearchService)
    full_text = FakeSearch()
    vector = FakeSearch()
    service._full_text_search = full_text
    service._vector_search = vector
    return service, full_text, vector


def test_default_vector_budget_overfetches_without_expanding_full_text() -> None:
    service, full_text, vector = _service()

    result = service.search_reports(
        semantic_query="global growth forecast",
        keyword_query='"global growth" 2026',
        institution="World Bank",
        report_series="Global Economic Prospects",
        report_version="2026-06",
        limit=5,
        candidate_limit=10,
    )

    assert result == []
    assert full_text.calls[0]["limit"] == 10
    assert vector.calls[0]["limit"] == 20
    assert full_text.calls[0]["report_version"] == "2026-06"
    assert vector.calls[0]["institution"] == "World Bank"


def test_explicit_vector_budget_is_independent_from_full_text() -> None:
    service, full_text, vector = _service()

    service.search_reports(
        semantic_query="global growth forecast",
        keyword_query='"global growth" 2026',
        limit=5,
        candidate_limit=10,
        vector_candidate_limit=40,
    )

    assert full_text.calls[0]["limit"] == 10
    assert vector.calls[0]["limit"] == 40


@pytest.mark.parametrize("vector_candidate_limit", [0, 101])
def test_invalid_vector_budget_is_rejected(vector_candidate_limit: int) -> None:
    service, _, _ = _service()

    with pytest.raises(ValueError, match="vector_candidate_limit"):
        service.search_reports(
            semantic_query="global growth forecast",
            keyword_query='"global growth" 2026',
            limit=5,
            candidate_limit=10,
            vector_candidate_limit=vector_candidate_limit,
        )
