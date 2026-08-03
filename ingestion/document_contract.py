"""本地 PDF 入库的输入契约、哈希校验与原子化原始文件落盘。"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import date, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, field_validator

from ingestion.document_paths import DocumentPaths


class DocumentMetadata(BaseModel):
    """一份可追溯文档在进入处理管道前必须提供的元数据。"""

    model_config = ConfigDict(extra="ignore")

    institution: str
    report_series: str
    title: str
    report_version: str
    published_on: date
    source_url: str
    downloaded_at: datetime
    content_sha256: str

    @field_validator(
        "institution",
        "report_series",
        "title",
        "report_version",
        "source_url",
    )
    @classmethod
    def validate_non_empty_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("字段不能为空。")
        return normalized

    @field_validator("content_sha256")
    @classmethod
    def validate_sha256(cls, value: str) -> str:
        normalized = value.strip().lower()
        if len(normalized) != 64 or any(
            character not in "0123456789abcdef"
            for character in normalized
        ):
            raise ValueError("content_sha256 必须是 64 位十六进制 SHA-256。")
        return normalized


def calculate_sha256(file_path: Path) -> str:
    """分块计算文件哈希，避免把完整 PDF 一次读入内存。"""
    hasher = hashlib.sha256()

    with file_path.open("rb") as file:
        while chunk := file.read(1024 * 1024):
            hasher.update(chunk)

    return hasher.hexdigest()


def validate_pdf_file(pdf_path: Path) -> str:
    """确认文件存在、非空且具备 PDF 文件头，并返回实际哈希。"""
    if not pdf_path.is_file():
        raise FileNotFoundError(f"未找到 PDF 文件：{pdf_path}")

    if pdf_path.stat().st_size == 0:
        raise ValueError(f"PDF 文件为空：{pdf_path}")

    with pdf_path.open("rb") as file:
        header = file.read(5)

    if header != b"%PDF-":
        raise ValueError(f"文件不是有效 PDF 头：{pdf_path}")

    return calculate_sha256(pdf_path)


def load_metadata(metadata_path: Path) -> DocumentMetadata:
    """读取并校验 metadata JSON。"""
    if not metadata_path.is_file():
        raise FileNotFoundError(f"未找到 metadata 文件：{metadata_path}")

    try:
        payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"metadata 不是有效 JSON：{metadata_path}") from error

    return DocumentMetadata.model_validate(payload)


def verify_metadata_hash(
    metadata: DocumentMetadata,
    actual_sha256: str,
) -> None:
    """拒绝 metadata 与实际 PDF 内容不一致的输入。"""
    if metadata.content_sha256 != actual_sha256:
        raise ValueError(
            "metadata.content_sha256 与实际 PDF 不一致；"
            "请重新下载文件或更新正确的 metadata。"
        )


def _write_text_atomically(target_path: Path, text: str) -> None:
    temporary_path = target_path.with_name(f"{target_path.name}.part")
    temporary_path.write_text(text, encoding="utf-8")
    temporary_path.replace(target_path)


def _copy_atomically(source_path: Path, target_path: Path) -> None:
    temporary_path = target_path.with_name(f"{target_path.name}.part")
    shutil.copyfile(source_path, temporary_path)
    temporary_path.replace(target_path)


def _same_document_identity(
    left: DocumentMetadata,
    right: DocumentMetadata,
) -> bool:
    """避免相同文件被不同元数据悄然覆盖。"""
    return (
        left.institution,
        left.report_series,
        left.title,
        left.report_version,
        left.published_on,
        left.source_url,
        left.content_sha256,
    ) == (
        right.institution,
        right.report_series,
        right.title,
        right.report_version,
        right.published_on,
        right.source_url,
        right.content_sha256,
    )


def materialize_local_document(
    paths: DocumentPaths,
    source_pdf_path: Path | None = None,
    source_metadata_path: Path | None = None,
) -> DocumentMetadata:
    """校验外部或规范路径输入，并原子化保存为标准 raw 文件。"""
    if (source_pdf_path is None) != (source_metadata_path is None):
        raise ValueError("--pdf 与 --metadata 必须同时提供，或同时省略。")

    source_pdf = source_pdf_path or paths.pdf_path
    source_metadata = source_metadata_path or paths.metadata_path
    metadata = load_metadata(source_metadata)
    source_hash = validate_pdf_file(source_pdf)
    verify_metadata_hash(metadata, source_hash)
    paths.ensure_directories()

    target_exists = paths.pdf_path.exists()
    if target_exists:
        target_hash = validate_pdf_file(paths.pdf_path)
        if target_hash != source_hash:
            raise FileExistsError(
                f"规范路径已存在不同内容的 PDF：{paths.pdf_path}。"
                "请使用新的 document_id，不能静默覆盖。"
            )

        if paths.metadata_path.exists():
            canonical_metadata = load_metadata(paths.metadata_path)
            verify_metadata_hash(canonical_metadata, target_hash)
            if not _same_document_identity(metadata, canonical_metadata):
                raise FileExistsError(
                    "规范路径已存在相同 PDF 但元数据身份不同的文档。"
                    "请使用新的 document_id。"
                )
            return canonical_metadata

        _write_text_atomically(
            paths.metadata_path,
            json.dumps(metadata.model_dump(mode="json"), ensure_ascii=False, indent=2),
        )
        return metadata

    _copy_atomically(source_pdf, paths.pdf_path)
    copied_hash = validate_pdf_file(paths.pdf_path)
    if copied_hash != source_hash:
        raise RuntimeError("PDF 原子复制后哈希发生变化。")

    _write_text_atomically(
        paths.metadata_path,
        json.dumps(metadata.model_dump(mode="json"), ensure_ascii=False, indent=2),
    )
    return metadata
