"""研报身份过滤条件。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReportFilter:
    """唯一定位一份报告所需的三维身份。"""

    institution: str | None = None
    report_series: str | None = None
    report_version: str | None = None

    @property
    def is_complete(self) -> bool:
        """是否已经具备唯一报告身份的全部字段。"""
        return all(
            value is not None and value.strip()
            for value in (
                self.institution,
                self.report_series,
                self.report_version,
            )
        )
