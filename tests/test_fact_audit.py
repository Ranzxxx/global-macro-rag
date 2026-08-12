"""Fact Audit 的成功、错配、空证据与非法引用测试。

这些测试不连接 PostgreSQL，也不调用 DeepSeek；它们保护的是确定性事实不能越过
EvidenceBundle 边界或在比较时被错误计算。
"""

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.evidence_bundle import DeterministicFact, EvidenceBundle
from backend.app.fact_audit import (
    FactAuditCode,
    FactAuditError,
    audit_risk_response,
    audit_single_growth_response,
    audit_version_comparison_response,
)
from backend.app.schemas import Citation, ChatResponse, MacroRiskAnalysis, MacroRiskItem
from backend.app.services.hybrid_search import HybridSearchResult


DISCLAIMER = "内容仅供研究参考，不构成投资建议。"


def _result(chunk_id: int, version: str = "2026-06") -> HybridSearchResult:
    return HybridSearchResult(
        chunk_id=chunk_id,
        document_id=1,
        institution="World Bank",
        report_series="Global Economic Prospects",
        report_version=version,
        source_url=f"https://example.test/gep-{version}.pdf",
        page_start=20,
        page_end=20,
        content="World growth evidence.",
        rrf_score=0.1,
        full_text_rank=1,
        vector_rank=1,
    )


def _bundle(
    *,
    results: list[HybridSearchResult],
    facts: list[DeterministicFact] = [],
) -> EvidenceBundle:
    return EvidenceBundle.from_hybrid_results(
        route="global_growth_version_comparison",
        results=results,
        facts=facts,
    )


def test_single_fact_audit_accepts_matching_fact_and_citation() -> None:
    source_id = "source-document-1-chunk-1"
    bundle = _bundle(
        results=[_result(1)],
        facts=[
            DeterministicFact(
                metric="global_real_gdp_growth",
                value=2.5,
                unit="percent",
                forecast_year=2026,
                source_ids=(source_id,),
            )
        ],
    )
    response = ChatResponse(
        answer="2026 年全球 GDP 增长预测为 2.5%。",
        citations=bundle.canonicalize_citations([source_id]),
        confidence=0.98,
        mode="grounded",
        disclaimer=DISCLAIMER,
    )

    assert audit_single_growth_response(response, bundle).citations[0].source_id == source_id


def test_single_fact_audit_rejects_a_mismatched_deterministic_answer() -> None:
    source_id = "source-document-1-chunk-1"
    bundle = _bundle(
        results=[_result(1)],
        facts=[
            DeterministicFact(
                metric="global_real_gdp_growth",
                value=2.5,
                unit="percent",
                forecast_year=2026,
                source_ids=(source_id,),
            )
        ],
    )
    response = ChatResponse(
        answer="2026 年全球 GDP 增长预测为 2.8%。",
        citations=bundle.canonicalize_citations([source_id]),
        confidence=0.98,
        mode="grounded",
        disclaimer=DISCLAIMER,
    )

    with pytest.raises(FactAuditError) as error:
        audit_single_growth_response(response, bundle)

    assert error.value.code == FactAuditCode.EVIDENCE_FACT_MISMATCH


def test_single_fact_audit_rejects_an_illegal_citation() -> None:
    source_id = "source-document-1-chunk-1"
    bundle = _bundle(
        results=[_result(1)],
        facts=[
            DeterministicFact(
                metric="global_real_gdp_growth",
                value=2.5,
                unit="percent",
                forecast_year=2026,
                source_ids=(source_id,),
            )
        ],
    )
    response = ChatResponse(
        answer="2026 年全球 GDP 增长预测为 2.5%。",
        citations=[
            Citation(
                source_id="source-document-99-chunk-99",
                title="fabricated",
                url="https://example.test/fabricated.pdf",
            )
        ],
        confidence=0.98,
        mode="grounded",
        disclaimer=DISCLAIMER,
    )

    with pytest.raises(FactAuditError) as error:
        audit_single_growth_response(response, bundle)

    assert error.value.code == FactAuditCode.EVIDENCE_FACT_MISMATCH


def test_comparison_audit_rejects_incomplete_old_new_evidence() -> None:
    source_id = "source-document-1-chunk-1"
    bundle = _bundle(
        results=[_result(1)],
        facts=[
            DeterministicFact(
                metric="global_real_gdp_growth",
                value=2.5,
                unit="percent",
                forecast_year=2026,
                source_ids=(source_id,),
            )
        ],
    )
    response = ChatResponse(
        answer="版本比较。",
        citations=bundle.canonicalize_citations([source_id]),
        confidence=0.95,
        mode="grounded",
        comparison={
            "forecast_year": 2026,
            "older_report_version": "2026-01",
            "older_value_percent": 2.6,
            "newer_report_version": "2026-06",
            "newer_value_percent": 2.5,
            "change_percentage_points": -0.1,
        },
        disclaimer=DISCLAIMER,
    )

    with pytest.raises(FactAuditError) as error:
        audit_version_comparison_response(response, bundle)

    assert error.value.code == FactAuditCode.COMPARISON_EVIDENCE_INCOMPLETE


def test_comparison_audit_rejects_wrong_percentage_point_calculation() -> None:
    older_source_id = "source-document-1-chunk-1"
    newer_source_id = "source-document-1-chunk-2"
    bundle = _bundle(
        results=[_result(1, "2026-01"), _result(2, "2026-06")],
        facts=[
            DeterministicFact(
                metric="global_real_gdp_growth",
                value=2.6,
                unit="percent",
                forecast_year=2026,
                source_ids=(older_source_id,),
            ),
            DeterministicFact(
                metric="global_real_gdp_growth",
                value=2.5,
                unit="percent",
                forecast_year=2026,
                source_ids=(newer_source_id,),
            ),
        ],
    )
    response = ChatResponse(
        answer="版本比较。",
        citations=bundle.canonicalize_citations([older_source_id, newer_source_id]),
        confidence=0.95,
        mode="grounded",
        comparison={
            "forecast_year": 2026,
            "older_report_version": "2026-01",
            "older_value_percent": 2.6,
            "newer_report_version": "2026-06",
            "newer_value_percent": 2.5,
            "change_percentage_points": 0.1,
        },
        disclaimer=DISCLAIMER,
    )

    with pytest.raises(FactAuditError) as error:
        audit_version_comparison_response(response, bundle)

    assert error.value.code == FactAuditCode.EVIDENCE_FACT_MISMATCH


def test_risk_audit_rejects_risk_analysis_without_evidence() -> None:
    bundle = _bundle(results=[])
    response = ChatResponse(
        answer="存在风险。",
        confidence=0.1,
        mode="grounded",
        risk_analysis=MacroRiskAnalysis(
            risks=[
                MacroRiskItem(
                    category="增长",
                    risk="下行",
                    mechanism="需求减弱",
                    potential_impact="增长下降",
                    source_ids=["source-document-1-chunk-1"],
                )
            ]
        ),
        disclaimer=DISCLAIMER,
    )

    with pytest.raises(FactAuditError) as error:
        audit_risk_response(response, bundle)

    assert error.value.code == FactAuditCode.RISK_EVIDENCE_UNAVAILABLE


def test_chat_maps_fact_audit_error_to_a_stable_code(monkeypatch) -> None:
    async def raise_audit_error(_: str) -> ChatResponse:
        raise FactAuditError(
            FactAuditCode.EVIDENCE_FACT_MISMATCH,
            "internal mismatch",
        )

    monkeypatch.setattr(
        main,
        "answer_global_growth_version_comparison",
        raise_audit_error,
    )

    response = TestClient(main.app, raise_server_exceptions=False).post(
        "/api/v1/chat",
        json={"question": "比较 2026-01 和 2026-06 两版全球增长预测。"},
    )

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "evidence_fact_mismatch"
