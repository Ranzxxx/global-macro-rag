from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

class ChatRequest(BaseModel):
    """前端提交的问题。"""

    question: str = Field(
        min_length=1,
        max_length=2000,
        description="用户的宏观研究问题。"
    )

class Citation(BaseModel):
    """用户可见的、精确到研报证据片段的引用。"""

    # 唯一指向本次检索出的具体 chunk。
    source_id: str

    # 报告级元数据，由后端回填，模型不能自行决定。
    title: str
    url: str

    # 证据在 PDF 中的位置。None 兼容旧 demo 数据。
    page_start: int | None = None
    page_end: int | None = None

    # 用户可直接检查的证据摘录。
    # 默认值兼容模型中间输出，最终会被后端的真实检索结果覆盖。
    excerpt: str = Field(default="", max_length=500)


class GlobalGrowthComparison(BaseModel):
    """前端可直接展示的全球增长预测版本比较数据。"""

    forecast_year: int
    older_report_version: str
    older_value_percent: float
    newer_report_version: str
    newer_value_percent: float
    change_percentage_points: float


class MacroRiskItem(BaseModel):
    """一项由研报证据支持的宏观风险。"""

    category: str = Field(min_length=1, max_length=80)
    risk: str = Field(min_length=1, max_length=500)
    mechanism: str = Field(min_length=1, max_length=800)
    potential_impact: str = Field(min_length=1, max_length=800)
    source_ids: list[str] = Field(min_length=1, max_length=4)


class MacroRiskAnalysis(BaseModel):
    """前端可展示的结构化宏观风险分析。"""

    risks: list[MacroRiskItem] = Field(min_length=1, max_length=4)


class ChatResponse(BaseModel):
    """后端返回给前端的统一回答结构。"""

    # Agent 最终生成的主要回答内容。
    answer: str = Field(description="面向用户的最终回答文本。")

    # 回答所依据的研报、数据或文档来源；默认没有来源时为空列表。
    citations: list[Citation] = Field(
        default_factory=list,
        description="回答使用的证据来源列表。",
    )

    # 回答可靠程度，0 表示很不可靠，1 表示很可靠。
    confidence: float = Field(
        ge=0,
        le=1,
        description="回答的置信度，范围为 0 到 1。",
    )

    # demo 是演示数据；grounded 是基于真实检索来源的回答。
    mode: Literal["demo", "grounded"] = Field(
        description="回答的数据依据模式。",
    )

    # 只有版本比较路线会提供该字段。普通问答保持为 None，兼容统一的聊天接口。
    comparison: GlobalGrowthComparison | None = None

    # 只有宏观风险路线会提供该字段。
    risk_analysis: MacroRiskAnalysis | None = None

    # 金融研究项目必须明确说明不构成投资建议。
    disclaimer: Literal["内容仅供研究参考，不构成投资建议。"]


class ReportCatalogItem(BaseModel):
    """前端报告目录中的一份已入库报告。"""

    id: int
    institution: str
    report_series: str
    title: str
    report_version: str
    published_on: date | None = None
    source_url: str
    chunk_count: int


class ReportCatalogResponse(BaseModel):
    """当前数据库报告目录及总数。"""

    report_count: int
    reports: list[ReportCatalogItem]
