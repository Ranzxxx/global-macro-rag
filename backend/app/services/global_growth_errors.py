"""全球增长路线的稳定业务异常。"""


class GlobalGrowthEvidenceUnavailableError(LookupError):
    """指定报告版本没有检索到足以完成比较的全球增长表格。"""
