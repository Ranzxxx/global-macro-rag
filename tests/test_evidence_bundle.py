"""EvidenceBundle 的纯函数契约测试。

这些测试保护的风险是：路线把 Bundle 外 source_id、伪造 citation 或没有来源的
确定性事实带入用户响应。它们不连接数据库，也不调用真实模型。
"""

import pytest

from backend.app.evidence_bundle import (
    DeterministicFact,
    EvidenceBundle,
    EvidenceBundleContractError,
)
from backend.app.controlled_macro_agent import build_deps
from backend.app.controlled_risk_agent import build_risk_deps
from backend.app.services.hybrid_search import HybridSearchResult
from backend.app.services.macro_risk_search import MacroRiskEvidence


def _result(chunk_id: int = 7) -> HybridSearchResult:
    return HybridSearchResult(
        chunk_id=chunk_id,
        document_id=3,
        institution="BIS",
        report_series="Annual Economic Report",
        report_version="2024",
        source_url="https://example.test/bis.pdf",
        page_start=31,
        page_end=32,
        content="Artificial intelligence could raise productivity.",
        rrf_score=0.03125,
        full_text_rank=2,
        vector_rank=1,
    )


def test_bundle_canonicalizes_only_its_own_citation_metadata() -> None:
    bundle = EvidenceBundle.from_hybrid_results(
        route="single_fact_global_growth",
        results=[_result()],
    )

    citation = bundle.canonicalize_citations(["source-document-3-chunk-7"])[0]

    assert citation.title == "BIS — Annual Economic Report (2024)"
    assert citation.page_start == 31
    assert citation.excerpt == "Artificial intelligence could raise productivity."
    assert bundle.retrieval_summary is not None
    assert bundle.retrieval_summary.final_evidence_count == 1


def test_bundle_rejects_a_citation_outside_the_current_run() -> None:
    bundle = EvidenceBundle.from_hybrid_results(
        route="macro_risk_analysis",
        results=[_result()],
    )

    with pytest.raises(EvidenceBundleContractError, match="Bundle 外来源"):
        bundle.canonicalize_citations(["source-document-999-chunk-1"])


def test_bundle_rejects_fact_without_evidence() -> None:
    with pytest.raises(EvidenceBundleContractError, match="事实引用了 Bundle 外来源"):
        EvidenceBundle.from_hybrid_results(
            route="global_growth_version_comparison",
            results=[_result()],
            facts=[
                DeterministicFact(
                    metric="global_real_gdp_growth",
                    value=2.5,
                    unit="percent",
                    forecast_year=2026,
                    source_ids=("source-document-3-chunk-99",),
                )
            ],
        )


def test_single_fact_route_deps_uses_a_bundle_for_its_citations() -> None:
    deps = build_deps([_result()])

    assert deps.bundle.route == "single_fact_global_growth"
    assert deps.citations_by_id["source-document-3-chunk-7"].url == (
        "https://example.test/bis.pdf"
    )


def test_macro_risk_route_deps_preserves_risk_provenance_in_its_bundle() -> None:
    deps = build_risk_deps(
        [
            MacroRiskEvidence(
                result=_result(),
                topics=("growth", "trade_geopolitics"),
                topic_labels=("增长与下行风险", "贸易与地缘政治风险"),
            )
        ]
    )

    assert deps.bundle.route == "macro_risk_analysis"
    assert dict(deps.bundle.evidence[0].provenance)["risk_topics"] == (
        "growth,trade_geopolitics"
    )


def test_combined_version_bundle_keeps_both_facts_and_evidence() -> None:
    older = EvidenceBundle.from_hybrid_results(
        route="global_growth_version_comparison",
        results=[_result(7)],
        facts=[
            DeterministicFact(
                metric="global_real_gdp_growth",
                value=2.6,
                unit="percent",
                forecast_year=2026,
                source_ids=("source-document-3-chunk-7",),
            )
        ],
    )
    newer = EvidenceBundle.from_hybrid_results(
        route="global_growth_version_comparison",
        results=[_result(8)],
        facts=[
            DeterministicFact(
                metric="global_real_gdp_growth",
                value=2.5,
                unit="percent",
                forecast_year=2026,
                source_ids=("source-document-3-chunk-8",),
            )
        ],
    )

    combined = EvidenceBundle.combine(
        route="global_growth_version_comparison",
        bundles=[older, newer],
    )

    assert len(combined.evidence) == 2
    assert len(combined.facts) == 2
    assert [
        citation.source_id
        for citation in combined.canonicalize_citations([
            "source-document-3-chunk-7",
            "source-document-3-chunk-8",
        ])
    ] == ["source-document-3-chunk-7", "source-document-3-chunk-8"]
