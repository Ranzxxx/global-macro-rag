"""不包含问题正文或证据正文的 Harness 运行 trace。"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Protocol


class ResearchFailureCategory(StrEnum):
    ROUTING = "routing"
    RETRIEVAL = "retrieval"
    FACT_AUDIT = "fact_audit"
    MODEL = "model"
    DATABASE = "database"
    CONTRACT = "contract"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ResearchTrace:
    """可用于诊断与评测关联的安全运行摘要。"""

    trace_id: str
    route: str
    status: str
    elapsed_ms: float
    citation_count: int = 0
    failure_category: ResearchFailureCategory | None = None

    def as_log_fields(self) -> dict[str, object]:
        """仅允许输出白名单字段，避免泄露问题、PDF 或配置秘密。"""

        return {
            key: value.value if isinstance(value, StrEnum) else value
            for key, value in asdict(self).items()
        }


class ResearchTraceSink(Protocol):
    def record(self, trace: ResearchTrace) -> None: ...


class LoggingResearchTraceSink:
    """默认 trace sink；只写结构化、白名单字段。"""

    def __init__(self, logger: logging.Logger) -> None:
        self._logger = logger

    def record(self, trace: ResearchTrace) -> None:
        self._logger.info("research_trace=%s", trace.as_log_fields())
