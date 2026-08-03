"""受控检索计划：把已支持的问题映射为确定的检索输入。"""

from dataclasses import dataclass
import re

from backend.app.services.report_filter import ReportFilter


class UnsupportedSingleFactQuestionError(ValueError):
    """问题不属于当前已启用的单一事实检索范围。"""


class UnsupportedVersionComparisonQuestionError(ValueError):
    """问题不属于当前已启用的版本比较检索范围。"""


class UnsupportedMacroRiskQuestionError(ValueError):
    """问题不属于当前已启用的宏观风险检索范围。"""


class ReportSelectionRequiredError(ValueError):
    """问题指定了版本，但没有足够信息唯一定位报告。"""


@dataclass(frozen=True)
class SingleFactSearchPlan:
    """单一事实路线交给混合检索层的确定性输入。"""

    route: str
    semantic_query: str
    keyword_query: str
    report_filter: ReportFilter

    @property
    def institution(self) -> str | None:
        return self.report_filter.institution

    @property
    def report_series(self) -> str | None:
        return self.report_filter.report_series

    @property
    def report_version(self) -> str | None:
        return self.report_filter.report_version


@dataclass(frozen=True)
class GlobalGrowthComparisonPlan:
    """全球增长预测版本比较的确定性输入。"""

    route: str
    forecast_year: int
    institution: str
    report_series: str
    older_report_version: str
    newer_report_version: str


@dataclass(frozen=True)
class MacroRiskSubquery:
    """宏观风险路线中的一个固定子查询。"""

    topic: str
    label: str
    semantic_query: str
    keyword_query: str


@dataclass(frozen=True)
class MacroRiskSearchPlan:
    """绑定到一份具体报告的宏观风险检索计划。"""

    route: str
    report_filter: ReportFilter
    subqueries: tuple[MacroRiskSubquery, ...]

    @property
    def institution(self) -> str:
        return self.report_filter.institution or ""

    @property
    def report_series(self) -> str:
        return self.report_filter.report_series or ""

    @property
    def report_version(self) -> str:
        return self.report_filter.report_version or ""


_REPORT_VERSION_PATTERN = re.compile(r"\b(20\d{2}-(?:0[1-9]|1[0-2]))\b")
_FORECAST_YEAR_PATTERN = re.compile(r"\b(20\d{2})\s*年")

_COMPARISON_MARKERS = (
    "比较",
    "对比",
    "变化",
    "变动",
    "修订",
    "差异",
    "多个版本",
    "compare",
    "versus",
)

_MACRO_RISK_MARKERS = (
    "风险",
    "不确定性",
    "脆弱性",
    "下行",
    "risk",
    "uncertainty",
    "vulnerab",
    "downside",
)

_MACRO_RISK_SUBQUERIES = (
    MacroRiskSubquery(
        topic="growth",
        label="增长与下行风险",
        semantic_query="macroeconomic growth outlook downside risks and vulnerabilities",
        keyword_query='"risk" growth outlook',
    ),
    MacroRiskSubquery(
        topic="inflation",
        label="通胀与政策风险",
        semantic_query="inflation price pressure monetary policy risks and uncertainty",
        keyword_query='"risk" inflation monetary policy',
    ),
    MacroRiskSubquery(
        topic="trade_geopolitics",
        label="贸易与地缘政治风险",
        semantic_query="trade restrictions geopolitical tensions fragmentation external risks",
        keyword_query='"risk" trade geopolitical',
    ),
    MacroRiskSubquery(
        topic="financial_stability",
        label="金融稳定与债务风险",
        semantic_query="financial stability debt financial market and refinancing risks",
        keyword_query='"risk" debt financial stability',
    ),
)

_INSTITUTION_ALIASES = (
    (("world bank", "世界银行"), "World Bank"),
    (("imf", "国际货币基金组织"), "IMF"),
    (("oecd", "经合组织", "经济合作与发展组织"), "OECD"),
    (("bis", "国际清算银行"), "BIS"),
)

# 长别名必须优先匹配，例如 WEO Update 不能先被 WEO 匹配。
_REPORT_SERIES_ALIASES = (
    (("world economic outlook update", "weo update"), "World Economic Outlook Update"),
    (("global financial stability report", "gfsr"), "Global Financial Stability Report"),
    (("economic outlook interim report", "economic outlook interim", "interim economic outlook"), "Economic Outlook Interim Report"),
    (("world economic outlook", "weo"), "World Economic Outlook"),
    (("global economic prospects", "gep"), "Global Economic Prospects"),
    (("bis quarterly review", "quarterly review"), "BIS Quarterly Review"),
    (("commodity markets outlook",), "Commodity Markets Outlook"),
    (("economic outlook",), "Economic Outlook"),
)


def _find_alias(
    question: str,
    aliases: tuple[tuple[tuple[str, ...], str], ...],
) -> str | None:
    lower_question = question.lower()

    ordered_aliases = sorted(
        aliases,
        key=lambda item: max(len(alias) for alias in item[0]),
        reverse=True,
    )
    for alias_group, canonical_name in ordered_aliases:
        if any(alias.lower() in lower_question for alias in alias_group):
            return canonical_name
    return None


def extract_report_filter(
    question: str,
    report_version: str | None = None,
) -> ReportFilter:
    """从用户问题中提取机构、报告系列和版本。"""
    matched_version = _REPORT_VERSION_PATTERN.search(question)
    resolved_version = report_version or (
        matched_version.group(1) if matched_version else None
    )

    return ReportFilter(
        institution=_find_alias(question, _INSTITUTION_ALIASES),
        report_series=_find_alias(question, _REPORT_SERIES_ALIASES),
        report_version=resolved_version,
    )


def require_complete_versioned_filter(report_filter: ReportFilter) -> None:
    """版本问题缺少报告身份时，阻止系统混合多个报告回答。"""
    if report_filter.report_version and not report_filter.is_complete:
        raise ReportSelectionRequiredError(
            "请同时提供机构、报告系列和报告版本，例如："
            "World Bank Global Economic Prospects 2026-06。"
        )


def is_global_growth_question(question: str) -> bool:
    """判断问题是否属于当前支持的全球增长主题。"""
    lower_question = question.lower()

    return (
        "全球 gdp" in lower_question
        or "全球gdp" in lower_question
        or "全球增长" in lower_question
        or "global gdp" in lower_question
        or "global growth" in lower_question
    )


def is_macro_risk_question(question: str) -> bool:
    """判断问题是否明确询问风险、不确定性或脆弱性。"""
    lower_question = question.lower()
    return any(marker in lower_question for marker in _MACRO_RISK_MARKERS)


def build_macro_risk_search_plan(question: str) -> MacroRiskSearchPlan:
    """为指定报告生成固定四主题宏观风险检索计划。"""
    normalized_question = " ".join(question.split())
    if not normalized_question:
        raise ValueError("question 不能为空。")

    if not is_macro_risk_question(normalized_question):
        raise UnsupportedMacroRiskQuestionError(
            "当前宏观风险路线需要问题明确包含风险或不确定性主题。"
        )

    report_filter = extract_report_filter(normalized_question)
    if not report_filter.is_complete:
        raise ReportSelectionRequiredError(
            "宏观风险分析必须指定机构、报告系列和报告版本，"
            "例如：World Bank Global Economic Prospects 2026-06。"
        )

    return MacroRiskSearchPlan(
        route="macro_risk_analysis",
        report_filter=report_filter,
        subqueries=_MACRO_RISK_SUBQUERIES,
    )


def build_global_growth_comparison_plan(
    question: str,
) -> GlobalGrowthComparisonPlan:
    """为两个报告版本的 2026 年全球增长预测比较生成计划。"""
    normalized_question = " ".join(question.split())
    lower_question = normalized_question.lower()

    if not is_global_growth_question(normalized_question):
        raise UnsupportedVersionComparisonQuestionError(
            "当前版本比较路线仅支持全球增长预测问题。"
        )

    if not any(marker in lower_question for marker in _COMPARISON_MARKERS):
        raise UnsupportedVersionComparisonQuestionError(
            "问题未表达版本比较意图。"
        )

    report_filter = extract_report_filter(normalized_question)
    require_complete_versioned_filter(report_filter)

    report_versions = list(
        dict.fromkeys(_REPORT_VERSION_PATTERN.findall(normalized_question))
    )
    if len(report_versions) != 2:
        raise UnsupportedVersionComparisonQuestionError(
            "版本比较路线需要在问题中明确提供两个报告版本。"
        )

    forecast_year_match = _FORECAST_YEAR_PATTERN.search(normalized_question)
    if not forecast_year_match:
        raise UnsupportedVersionComparisonQuestionError(
            "请明确说明需要比较的预测年份，例如“2026 年”。"
        )

    forecast_year = int(forecast_year_match.group(1))
    if forecast_year != 2026:
        raise UnsupportedVersionComparisonQuestionError(
            "当前版本比较路线仅支持 2026 年全球增长预测。"
        )

    older_report_version, newer_report_version = sorted(report_versions)

    return GlobalGrowthComparisonPlan(
        route="global_growth_version_comparison",
        forecast_year=forecast_year,
        institution=report_filter.institution,
        report_series=report_filter.report_series,
        older_report_version=older_report_version,
        newer_report_version=newer_report_version,
    )


def build_single_fact_search_plan(
    question: str,
    report_version: str | None = None,
) -> SingleFactSearchPlan:
    """为当前支持的“全球增长预测”问题生成受控检索计划。"""
    normalized_question = " ".join(question.split())
    if not normalized_question:
        raise ValueError("question 不能为空。")

    lower_question = normalized_question.lower()

    if any(marker in lower_question for marker in _COMPARISON_MARKERS):
        raise UnsupportedSingleFactQuestionError(
            "版本比较问题不属于当前单一事实路线。"
        )

    if not is_global_growth_question(normalized_question):
        raise UnsupportedSingleFactQuestionError(
            "当前单一事实路线仅支持全球增长预测问题。"
        )

    report_filter = extract_report_filter(
        normalized_question,
        report_version=report_version,
    )
    require_complete_versioned_filter(report_filter)

    matched_year = _FORECAST_YEAR_PATTERN.search(normalized_question)
    keyword_parts = ['"global growth"']
    if matched_year:
        keyword_parts.append(matched_year.group(1))
    elif report_filter.report_version:
        # 版本格式为 YYYY-MM；即使用户没有写“YYYY 年”，
        # 全文检索仍应使用版本对应的预测年份。
        keyword_parts.append(report_filter.report_version[:4])

    return SingleFactSearchPlan(
        route="single_fact_global_growth",
        semantic_query=normalized_question,
        keyword_query=" ".join(keyword_parts),
        report_filter=report_filter,
    )
