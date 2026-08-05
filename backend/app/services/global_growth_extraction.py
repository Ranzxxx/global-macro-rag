"""全球增长预测表格的确定性数值抽取。"""

from __future__ import annotations

import re


# 表格中 World 行前五列依次是：2023、2024、2025e、2026f、2027f。
_WORLD_ROW_PATTERN = re.compile(
    r"\bWorld\s+"
    r"\d+(?:\.\d+)?\s+"
    r"\d+(?:\.\d+)?\s+"
    r"\d+(?:\.\d+)?\s+"
    r"(?P<forecast_2026>\d+(?:\.\d+)?)"
)

_OECD_INTERIM_WORLD_ROW_PATTERN = re.compile(
    r"\bWorld\s+"
    r"(?P<forecast_2025>-?\d+(?:\.\d+)?)\s+"
    r"(?P<forecast_2026>-?\d+(?:\.\d+)?)\s+"
    r"-?\d+(?:\.\d+)?\s+"
    r"-?\d+(?:\.\d+)?\s+"
    r"-?\d+(?:\.\d+)?",
    re.IGNORECASE,
)


def extract_world_2026_forecast(content: str) -> float | None:
    """从明确的年度预测表中提取 World 的 2026 年数值。

    除了常见的 ``2026f`` 表格，也支持 OECD Interim 的固定表头布局：
    World 行的前两列分别是 2025 和 2026 预测，后面三列是差异、下一年
    预测及其差异。只有识别到对应表格标记时才使用该布局，避免把普通
    段落中的数字误当成预测值。
    """
    lowered = content.lower()

    if "2026f" in lowered:
        match = _WORLD_ROW_PATTERN.search(content)
        if match is not None:
            return float(match.group("forecast_2026"))

    normalized = " ".join(lowered.split())
    if "interim eo projections" not in normalized:
        return None

    oecd_match = _OECD_INTERIM_WORLD_ROW_PATTERN.search(content)
    if oecd_match is None:
        return None
    return float(oecd_match.group("forecast_2026"))
