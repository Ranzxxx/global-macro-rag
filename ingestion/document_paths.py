"""统一管理本地 PDF 入库过程使用的文件路径。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


_DOCUMENT_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{2,127}$")


def validate_document_id(document_id: str) -> str:
    """校验可用于文件名和命令行的稳定文档标识。"""
    normalized = document_id.strip().lower()

    if not _DOCUMENT_ID_PATTERN.fullmatch(normalized):
        raise ValueError(
            "document_id 必须由 3-128 个小写字母、数字和连字符组成，"
            "并且以字母或数字开头。"
        )

    return normalized


@dataclass(frozen=True)
class DocumentPaths:
    """一份文档在 raw 与 processed 层的规范路径。"""

    document_id: str
    pdf_path: Path
    metadata_path: Path
    pages_path: Path
    chunks_path: Path

    @classmethod
    def for_document(cls, document_id: str) -> "DocumentPaths":
        normalized = validate_document_id(document_id)
        raw_directory = Path("data/raw")
        processed_directory = Path("data/processed")

        return cls(
            document_id=normalized,
            pdf_path=raw_directory / f"{normalized}.pdf",
            metadata_path=raw_directory / f"{normalized}.metadata.json",
            pages_path=processed_directory / f"{normalized}.pages.jsonl",
            chunks_path=processed_directory / f"{normalized}.chunks.jsonl",
        )

    def ensure_directories(self) -> None:
        """只创建本次文档需要的父目录。"""
        self.pdf_path.parent.mkdir(parents=True, exist_ok=True)
        self.pages_path.parent.mkdir(parents=True, exist_ok=True)
