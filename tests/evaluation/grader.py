"""Deterministic grading rules for the small golden evaluation set."""

from __future__ import annotations

import re
from dataclasses import dataclass
from math import isclose
from typing import Any


_SOURCE_ID_PATTERN = re.compile(r"^source-document-(\d+)-chunk-(\d+)$")
_NUMBER_PATTERN = re.compile(r"(?<![0-9.])-?\d+(?:\.\d+)?(?![0-9.])")


@dataclass(frozen=True)
class EvaluationCaseResult:
    """A serializable result for one evaluation case."""

    case_id: str
    passed: bool
    checks: dict[str, bool]
    details: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "passed": self.passed,
            "checks": self.checks,
            "details": self.details,
        }


def normalize_text(value: str) -> str:
    """Normalize PDF whitespace and punctuation for anchor matching."""
    lowered = value.lower().replace("–", "-").replace("—", "-")
    return " ".join(re.findall(r"[a-z0-9%.-]+|[\u4e00-\u9fff]+", lowered))


def anchor_matches(content: str, anchor: str) -> bool:
    """Match a short evidence anchor without depending on PDF line breaks."""
    normalized_content = normalize_text(content)
    normalized_anchor = normalize_text(anchor)
    if not normalized_anchor:
        return False
    if normalized_anchor in normalized_content:
        return True

    tokens = normalized_anchor.split()
    if not tokens:
        return False
    matched = sum(token in normalized_content for token in tokens)
    return matched / len(tokens) >= 0.85


def parse_source_id(source_id: str) -> tuple[int, int] | None:
    match = _SOURCE_ID_PATTERN.fullmatch(source_id)
    if match is None:
        return None
    return int(match.group(1)), int(match.group(2))


def _contains_expected_number(text: str, value: float) -> bool:
    for match in _NUMBER_PATTERN.finditer(text):
        if isclose(float(match.group()), value, abs_tol=0.0001):
            return True
    return False


def _has_percent_unit(text: str) -> bool:
    lowered = text.lower()
    return "%" in lowered or "percent" in lowered or "百分" in text


def _risk_text(risk: dict[str, Any]) -> str:
    return " ".join(
        str(risk.get(field, ""))
        for field in ("category", "risk", "mechanism", "potential_impact")
    )


_RISK_SYNONYMS: dict[str, tuple[str, ...]] = {
    "growth": ("growth", "增长", "下行", "output", "activity"),
    "inflation": ("inflation", "通胀", "价格", "price", "monetary policy"),
    "trade_geopolitics": (
        "trade",
        "贸易",
        "geopolit",
        "地缘",
        "tariff",
        "关税",
        "conflict",
        "冲突",
    ),
    "financial_stability": (
        "financial stability",
        "金融稳定",
        "financial stress",
        "金融压力",
        "debt",
        "债务",
        "liquidity",
        "流动性",
        "refinancing",
    ),
}


def risk_category_coverage(
    payload: dict[str, Any],
    required_categories: list[str],
) -> tuple[bool, list[str]]:
    analysis = payload.get("risk_analysis") or {}
    risks = analysis.get("risks") or []
    observed_text = " ".join(_risk_text(risk).lower() for risk in risks)
    matched: list[str] = []
    for category in required_categories:
        synonyms = _RISK_SYNONYMS.get(category, (category,))
        if any(synonym.lower() in observed_text for synonym in synonyms):
            matched.append(category)
    return len(matched) == len(required_categories), matched


def _citation_matches_identity(
    citation_record: dict[str, Any],
    expected_identity: dict[str, str],
) -> bool:
    return all(
        citation_record.get(field) == expected_identity.get(field)
        for field in ("institution", "report_series", "report_version")
    )


def _gold_evidence_matches(
    gold_evidence: list[dict[str, Any]],
    citation_records: list[dict[str, Any]],
) -> tuple[bool, int]:
    matched_count = 0
    for gold in gold_evidence:
        options = gold.get("alternatives", [gold])
        matched = any(
            record.get("page_start") is not None
            and record.get("page_end") is not None
            and record["page_start"] <= option["page_end"]
            and record["page_end"] >= option["page_start"]
            and anchor_matches(record.get("content", ""), option["anchor"])
            for option in options
            for record in citation_records
        )
        matched_count += int(matched)
    return matched_count == len(gold_evidence), matched_count


def evaluate_case(
    case: dict[str, Any],
    status_code: int,
    payload: dict[str, Any],
    citation_records: list[dict[str, Any]],
) -> EvaluationCaseResult:
    """Evaluate one API response using only deterministic checks."""
    behavior = case["expected_behavior"]
    checks: dict[str, bool] = {}
    details: dict[str, Any] = {
        "status_code": status_code,
        "expected_behavior": behavior,
        "citation_count": len(citation_records),
    }

    if behavior == "error":
        expected_error = case["expected_error"]
        detail = payload.get("detail") or {}
        checks["status_code"] = status_code == expected_error["status"]
        checks["error_code"] = detail.get("code") == expected_error["code"]
        details["error_detail"] = detail
        return EvaluationCaseResult(
            case_id=case["id"],
            passed=all(checks.values()),
            checks=checks,
            details=details,
        )

    checks["status_code"] = status_code == 200
    if status_code != 200:
        details["response"] = payload
        return EvaluationCaseResult(
            case_id=case["id"],
            passed=False,
            checks=checks,
            details=details,
        )

    checks["grounded_mode"] = payload.get("mode") == "grounded"
    checks["disclaimer"] = payload.get("disclaimer") == (
        "内容仅供研究参考，不构成投资建议。"
    )

    if behavior == "no_evidence":
        checks["no_citations"] = not payload.get("citations")
        checks["low_confidence"] = float(payload.get("confidence", 1)) <= 0.2
        checks["no_structured_answer"] = not (
            payload.get("comparison") or payload.get("risk_analysis")
        )
        return EvaluationCaseResult(
            case_id=case["id"],
            passed=all(checks.values()),
            checks=checks,
            details=details,
        )

    expected_route = case["expected_route"]
    if expected_route == "global_growth_version_comparison":
        checks["comparison_shape"] = payload.get("comparison") is not None
        checks["no_risk_shape"] = payload.get("risk_analysis") is None
        comparison = payload.get("comparison") or {}
        expected_comparison = case["expected_comparison"]
        comparison_checks = {
            field: isclose(
                float(comparison.get(field)),
                float(expected_value),
                abs_tol=0.0001,
            )
            if field not in {"older_report_version", "newer_report_version"}
            else comparison.get(field) == expected_value
            for field, expected_value in expected_comparison.items()
        }
        checks["comparison_values"] = all(comparison_checks.values())
        details["comparison_checks"] = comparison_checks
    elif expected_route == "macro_risk_analysis":
        checks["risk_shape"] = bool(payload.get("risk_analysis", {}).get("risks"))
        checks["no_comparison_shape"] = payload.get("comparison") is None
        category_ok, matched_categories = risk_category_coverage(
            payload,
            case.get("required_risk_categories", []),
        )
        checks["risk_category_coverage"] = category_ok
        details["matched_risk_categories"] = matched_categories
    else:
        checks["single_fact_shape"] = (
            payload.get("comparison") is None
            and payload.get("risk_analysis") is None
        )

    expected_identity = case.get("report_identity")
    if expected_identity is not None and expected_route == "global_growth_version_comparison":
        expected_comparison = case["expected_comparison"]
        expected_versions = {
            expected_comparison["older_report_version"],
            expected_comparison["newer_report_version"],
        }
        checks["citation_identity"] = bool(citation_records) and all(
            record.get("institution") == expected_identity["institution"]
            and record.get("report_series") == expected_identity["report_series"]
            and record.get("report_version") in expected_versions
            for record in citation_records
        )
    elif expected_identity is not None:
        checks["citation_identity"] = bool(citation_records) and all(
            _citation_matches_identity(record, expected_identity)
            for record in citation_records
        )
    else:
        checks["citation_identity"] = True

    response_citation_count = len(payload.get("citations") or [])
    checks["citation_sources_resolved"] = (
        response_citation_count > 0
        and len(citation_records) == response_citation_count
        and all(record.get("resolved") for record in citation_records)
    )

    for index, fact in enumerate(case.get("expected_facts", [])):
        fact_text = str(payload.get("answer", ""))
        checks[f"fact_{index}_value"] = _contains_expected_number(
            fact_text,
            float(fact["value"]),
        )
        checks[f"fact_{index}_unit"] = _has_percent_unit(fact_text)
        if fact.get("forecast_year") is not None:
            checks[f"fact_{index}_year"] = str(fact["forecast_year"]) in fact_text

    gold_ok, matched_gold_count = _gold_evidence_matches(
        case.get("gold_evidence", []),
        citation_records,
    )
    checks["gold_evidence"] = gold_ok
    details["gold_evidence_count"] = len(case.get("gold_evidence", []))
    details["gold_evidence_matched"] = matched_gold_count

    return EvaluationCaseResult(
        case_id=case["id"],
        passed=all(checks.values()),
        checks=checks,
        details=details,
    )
