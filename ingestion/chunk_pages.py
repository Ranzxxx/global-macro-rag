"""将逐页 JSONL 切分为可检索 chunk，并保留页码。"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from ingestion.document_paths import DocumentPaths


MAX_CHUNK_CHARACTERS = 1200
OVERLAP_CHARACTERS = 200


@dataclass(frozen=True)
class ChunkingResult:
    chunk_count: int
    skipped_empty_pages: int
    output_path: Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="将指定文档的逐页文本切分为 chunk。"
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


def split_page_text(text: str) -> list[str]:
    """按行累积文本，生成带少量重叠的 chunk。"""
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    chunks: list[str] = []
    current_text = ""

    for line in lines:
        if not current_text:
            current_text = line
            continue

        candidate = f"{current_text}\n{line}"

        if len(candidate) <= MAX_CHUNK_CHARACTERS:
            current_text = candidate
            continue

        chunks.append(current_text)
        overlap = current_text[-OVERLAP_CHARACTERS:]
        current_text = f"{overlap}\n{line}"

    if current_text:
        chunks.append(current_text)

    return chunks


def create_chunks_from_pages(
    pages_path: Path,
    chunks_path: Path,
) -> ChunkingResult:
    """读取任意逐页 JSONL，生成原子化、保留页码的 chunk 文件。"""
    if not pages_path.exists():
        raise FileNotFoundError(f"未找到逐页文本文件：{pages_path}")

    chunks_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = chunks_path.with_name(f"{chunks_path.name}.part")
    total_chunks = 0
    skipped_empty_pages = 0

    try:
        with (
            pages_path.open("r", encoding="utf-8") as pages_file,
            temporary_path.open("w", encoding="utf-8") as chunks_file,
        ):
            for page_line in pages_file:
                page_record = json.loads(page_line)
                page_text = page_record["text"]

                if not page_text:
                    skipped_empty_pages += 1
                    continue

                for chunk_text in split_page_text(page_text):
                    chunk_record = {
                        "chunk_index": total_chunks,
                        "document_file": page_record["document_file"],
                        "page_start": page_record["page_number"],
                        "page_end": page_record["page_number"],
                        "section_title": None,
                        "content": chunk_text,
                    }

                    chunks_file.write(
                        json.dumps(chunk_record, ensure_ascii=False) + "\n"
                    )
                    total_chunks += 1

        if total_chunks == 0:
            raise ValueError("逐页文本中没有可切分的内容。")

        temporary_path.replace(chunks_path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise

    return ChunkingResult(
        chunk_count=total_chunks,
        skipped_empty_pages=skipped_empty_pages,
        output_path=chunks_path,
    )


def _paths_from_args(args: argparse.Namespace) -> DocumentPaths:
    document_id = args.document_id
    if document_id is None:
        document_id = f"world-bank-gep-{args.report_version}"
    return DocumentPaths.for_document(document_id)


def main() -> None:
    args = parse_args()
    paths = _paths_from_args(args)
    result = create_chunks_from_pages(paths.pages_path, paths.chunks_path)

    print(f"文档标识：{paths.document_id}")
    print(f"空文本页跳过数量：{result.skipped_empty_pages}")
    print(f"生成 chunk 总数：{result.chunk_count}")
    print(f"chunk 文件已保存：{result.output_path}")


if __name__ == "__main__":
    main()
