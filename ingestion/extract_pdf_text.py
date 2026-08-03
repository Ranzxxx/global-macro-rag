"""按页提取任意规范化 PDF 的文本，并保留原始页码。"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from ingestion.document_paths import DocumentPaths


@dataclass(frozen=True)
class ExtractionResult:
    total_pages: int
    non_empty_pages: int
    output_path: Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="提取指定文档 PDF 的逐页文本。"
    )
    identifier = parser.add_mutually_exclusive_group(required=True)
    identifier.add_argument(
        "--document-id",
        help="规范文档标识，例如 imf-weo-2026-04。",
    )
    identifier.add_argument(
        "--report-version",
        help="兼容旧 GEP 命令；例如 2026-01。",
    )
    return parser.parse_args()


def normalize_text(text: str) -> str:
    """清理行首尾空白和空行，不破坏原始段落顺序。"""
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def extract_pdf_to_jsonl(
    pdf_path: Path,
    output_path: Path,
) -> ExtractionResult:
    """将任意 PDF 提取为逐页 JSONL，并原子替换输出文件。"""
    if not pdf_path.exists():
        raise FileNotFoundError(f"未找到 PDF：{pdf_path}。")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_name(f"{output_path.name}.part")
    reader = PdfReader(pdf_path)
    non_empty_page_count = 0

    try:
        with temporary_path.open("w", encoding="utf-8") as output_file:
            for page_number, page in enumerate(reader.pages, start=1):
                raw_text = page.extract_text() or ""
                text = normalize_text(raw_text)

                if text:
                    non_empty_page_count += 1

                record = {
                    "document_file": pdf_path.name,
                    "page_number": page_number,
                    "text": text,
                }
                output_file.write(
                    json.dumps(record, ensure_ascii=False) + "\n"
                )

        if non_empty_page_count == 0:
            raise RuntimeError(
                "PDF 没有提取到文本，可能是扫描型 PDF，需要 OCR。"
            )

        temporary_path.replace(output_path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise

    return ExtractionResult(
        total_pages=len(reader.pages),
        non_empty_pages=non_empty_page_count,
        output_path=output_path,
    )


def _paths_from_args(args: argparse.Namespace) -> DocumentPaths:
    document_id = args.document_id
    if document_id is None:
        document_id = f"world-bank-gep-{args.report_version}"
    return DocumentPaths.for_document(document_id)


def main() -> None:
    args = parse_args()
    paths = _paths_from_args(args)
    result = extract_pdf_to_jsonl(paths.pdf_path, paths.pages_path)

    print(f"文档标识：{paths.document_id}")
    print(f"PDF 总页数：{result.total_pages}")
    print(f"成功提取文字的页数：{result.non_empty_pages}")
    print(f"逐页文本已保存：{result.output_path}")


if __name__ == "__main__":
    main()
