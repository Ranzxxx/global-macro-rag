"""对 EvidenceBundle 内的可确定性事实执行代码审计。

本模块不会尝试理解模型生成的整段自然语言。它只检查已经结构化的数值、年份、
单位、版本与 source_id，并把失败归类为可由 HTTP 层稳定映射的业务错误。
"""

from __future__ import annotations

from enum import StrEnum

from backend.app.evidence_bundle import (
    DeterministicFact,
    EvidenceBundle,
    EvidenceBundleContractError,
)
from backend.app.schemas import ChatResponse


class FactAuditCode(StrEnum):
    EVIDENCE_FACT_MISMATCH = "evidence_fact_mismatch"
    COMPARISON_EVIDENCE_INCOMPLETE = "comparison_evidence_incomplete"
    RISK_EVIDENCE_UNAVAILABLE = "risk_evidence_unavailable"


class FactAuditError(ValueError):
    """可公开返回的确定性事实/证据契约错误。"""

    def __init__(self, code: FactAuditCode, message: str) -> None:
        self.code = code
        super().__init__(message)


def _canonicalize_response_citations(
    response: ChatResponse,
    bundle: EvidenceBundle,
    *,
    code: FactAuditCode,
    require_at_least_one: bool,
) -> ChatResponse:
    try:
        citations = bundle.canonicalize_citations(
            (citation.source_id for citation in response.citations),
            require_at_least_one=require_at_least_one,
        )
    except EvidenceBundleContractError as exc:
        raise FactAuditError(code, str(exc)) from exc
    return response.model_copy(update={"citations": citations})


def _single_growth_fact(bundle: EvidenceBundle) -> DeterministicFact:
    facts = [
        fact
        for fact in bundle.facts
        if fact.metric == "global_real_gdp_growth"
    ]
    if len(facts) != 1:
        raise FactAuditError(
            FactAuditCode.EVIDENCE_FACT_MISMATCH,
            "单事实回答必须恰好绑定一项全球实际 GDP 增长事实。",
        )
    fact = facts[0]
    if fact.unit != "percent" or fact.forecast_year != 2026:
        raise FactAuditError(
            FactAuditCode.EVIDENCE_FACT_MISMATCH,
            "全球增长事实的单位必须为 percent，预测年份必须为 2026。",
        )
    return fact


def audit_single_growth_response(
    response: ChatResponse,
    bundle: EvidenceBundle,
) -> ChatResponse:
    """核验单一全球增长事实的来源、单位和确定性回答格式。"""

    fact = _single_growth_fact(bundle)
    audited = _canonicalize_response_citations(
        response,
        bundle,
        code=FactAuditCode.EVIDENCE_FACT_MISMATCH,
        require_at_least_one=True,
    )
    if not set(fact.source_ids).issubset(
        {citation.source_id for citation in audited.citations}
    ):
        raise FactAuditError(
            FactAuditCode.EVIDENCE_FACT_MISMATCH,
            "单事实回答没有引用该确定性事实的来源。",
        )
    expected_answer = (
        f"{fact.forecast_year} 年全球 GDP 增长预测为 {fact.value:.1f}%。"
    )
    if audited.answer != expected_answer:
        raise FactAuditError(
            FactAuditCode.EVIDENCE_FACT_MISMATCH,
            "单事实确定性回答与已审计事实不一致。",
        )
    return audited


def audit_citation_scope(
    response: ChatResponse,
    bundle: EvidenceBundle,
) -> ChatResponse:
    """为非确定性文字回答保留 Bundle 的 citation 白名单。"""

    return _canonicalize_response_citations(
        response,
        bundle,
        code=FactAuditCode.EVIDENCE_FACT_MISMATCH,
        require_at_least_one=not bundle.is_empty,
    )


def audit_version_comparison_response(
    response: ChatResponse,
    bundle: EvidenceBundle,
) -> ChatResponse:
    """验证版本比较的两份事实、版本、引用和百分点计算。"""

    comparison = response.comparison
    if comparison is None:
        raise FactAuditError(
            FactAuditCode.COMPARISON_EVIDENCE_INCOMPLETE,
            "版本比较响应缺少 comparison 结构。",
        )
    facts = [
        fact
        for fact in bundle.facts
        if (
            fact.metric == "global_real_gdp_growth"
            and fact.unit == "percent"
            and fact.forecast_year == comparison.forecast_year
        )
    ]
    if len(facts) != 2:
        raise FactAuditError(
            FactAuditCode.COMPARISON_EVIDENCE_INCOMPLETE,
            "版本比较必须有新旧两份同口径的确定性增长事实。",
        )

    fact_by_version: dict[str, DeterministicFact] = {}
    for fact in facts:
        if len(fact.source_ids) != 1:
            raise FactAuditError(
                FactAuditCode.COMPARISON_EVIDENCE_INCOMPLETE,
                "每份版本比较事实必须精确绑定一个来源。",
            )
        source_id = fact.source_ids[0]
        evidence = next(
            (item for item in bundle.evidence if item.source_id == source_id),
            None,
        )
        if evidence is None:
            raise FactAuditError(
                FactAuditCode.COMPARISON_EVIDENCE_INCOMPLETE,
                "版本比较事实缺少对应证据。",
            )
        if evidence.report_version in fact_by_version:
            raise FactAuditError(
                FactAuditCode.COMPARISON_EVIDENCE_INCOMPLETE,
                "版本比较不能把两个事实绑定到同一报告版本。",
            )
        fact_by_version[evidence.report_version] = fact

    older = fact_by_version.get(comparison.older_report_version)
    newer = fact_by_version.get(comparison.newer_report_version)
    if older is None or newer is None:
        raise FactAuditError(
            FactAuditCode.COMPARISON_EVIDENCE_INCOMPLETE,
            "comparison 中的报告版本与 Bundle 事实不一致。",
        )
    expected_change = round(newer.value - older.value, 1)
    if (
        comparison.older_value_percent != older.value
        or comparison.newer_value_percent != newer.value
        or comparison.change_percentage_points != expected_change
    ):
        raise FactAuditError(
            FactAuditCode.EVIDENCE_FACT_MISMATCH,
            "版本比较的数值或百分点计算与确定性事实不一致。",
        )

    audited = _canonicalize_response_citations(
        response,
        bundle,
        code=FactAuditCode.COMPARISON_EVIDENCE_INCOMPLETE,
        require_at_least_one=True,
    )
    expected_source_ids = {older.source_ids[0], newer.source_ids[0]}
    actual_source_ids = {citation.source_id for citation in audited.citations}
    if actual_source_ids != expected_source_ids:
        raise FactAuditError(
            FactAuditCode.COMPARISON_EVIDENCE_INCOMPLETE,
            "版本比较必须引用新旧两份确定性事实的来源。",
        )
    return audited


def audit_risk_response(
    response: ChatResponse,
    bundle: EvidenceBundle,
) -> ChatResponse:
    """验证风险条目的 source_id 和返回 citations 均属于当前 Bundle。"""

    if bundle.is_empty:
        if response.citations or response.risk_analysis is not None:
            raise FactAuditError(
                FactAuditCode.RISK_EVIDENCE_UNAVAILABLE,
                "没有风险证据时不得返回风险条目或引用。",
            )
        return response

    if response.risk_analysis is None:
        raise FactAuditError(
            FactAuditCode.RISK_EVIDENCE_UNAVAILABLE,
            "有风险证据时必须返回风险分析结构。",
        )

    source_ids = [
        source_id
        for risk in response.risk_analysis.risks
        for source_id in risk.source_ids
    ]
    audited = _canonicalize_response_citations(
        response,
        bundle,
        code=FactAuditCode.RISK_EVIDENCE_UNAVAILABLE,
        require_at_least_one=True,
    )
    try:
        canonical_risk_citations = bundle.canonicalize_citations(
            source_ids,
            require_at_least_one=True,
        )
    except EvidenceBundleContractError as exc:
        raise FactAuditError(
            FactAuditCode.RISK_EVIDENCE_UNAVAILABLE,
            str(exc),
        ) from exc
    if {
        citation.source_id for citation in audited.citations
    } != {citation.source_id for citation in canonical_risk_citations}:
        raise FactAuditError(
            FactAuditCode.RISK_EVIDENCE_UNAVAILABLE,
            "风险回答 citations 必须与风险条目 source_ids 一致。",
        )
    return audited
