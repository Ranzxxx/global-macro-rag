"""本地 PDF 的通用、可重复入库编排器。"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from ingestion.chunk_pages import ChunkingResult, create_chunks_from_pages
from ingestion.document_contract import (
    DocumentMetadata,
    materialize_local_document,
    validate_pdf_file,
)
from ingestion.document_paths import DocumentPaths
from ingestion.embed_pending_chunks import embed_pending_chunks
from ingestion.extract_pdf_text import ExtractionResult, extract_pdf_to_jsonl
from ingestion.postgres_repository import (
    DatabaseSettings,
    create_ingestion_run,
    get_embedding_counts,
    get_document_state,
    ingest_document_and_chunks,
    iter_jsonl,
    update_ingestion_run,
)


@dataclass(frozen=True)
class PipelineResult:
    document_id: int | None
    run_id: int
    status: str
    page_count: int | None
    chunk_count: int
    embedded_chunk_count: int


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="校验、解析、切块、写库并向量化一份本地 PDF。"
    )
    parser.add_argument(
        "--document-id",
        required=True,
        help="规范文档标识，例如 imf-weo-2026-04。",
    )
    parser.add_argument(
        "--pdf",
        type=Path,
        default=None,
        help="可选的外部 PDF 路径；不传时读取 data/raw/<document_id>.pdf。",
    )
    parser.add_argument(
        "--metadata",
        type=Path,
        default=None,
        help="可选的外部 metadata 路径；必须与 --pdf 同时提供。",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=4,
        help="BGE-M3 每批处理的 chunk 数，默认 4。",
    )
    parser.add_argument(
        "--skip-embedding",
        action="store_true",
        help="仅用于诊断；正常入库不应使用此选项。",
    )
    return parser.parse_args()


def _details(
    paths: DocumentPaths,
    pdf_sha256: str,
    page_count: int | None,
    chunk_count: int,
    embedded_chunk_count: int,
) -> dict[str, int | str | None]:
    return {
        "document_key": paths.document_id,
        "pdf_sha256": pdf_sha256,
        "page_count": page_count,
        "chunk_count": chunk_count,
        "embedded_chunk_count": embedded_chunk_count,
    }


def _ensure_embeddings_complete(
    settings: DatabaseSettings,
    document_id: int,
) -> tuple[int, int]:
    chunk_count, embedded_chunk_count = get_embedding_counts(
        settings,
        document_id,
    )
    if chunk_count == 0 or chunk_count != embedded_chunk_count:
        raise RuntimeError(
            "向量化未完成："
            f"document_id={document_id}, "
            f"chunks={chunk_count}, embeddings={embedded_chunk_count}。"
        )
    return chunk_count, embedded_chunk_count


def run_pdf_ingestion(
    document_key: str,
    source_pdf_path: Path | None = None,
    source_metadata_path: Path | None = None,
    batch_size: int = 4,
    skip_embedding: bool = False,
) -> PipelineResult:
    """运行一份规范化本地 PDF 的完整入库流程。"""
    paths = DocumentPaths.for_document(document_key)
    metadata = materialize_local_document(
        paths=paths,
        source_pdf_path=source_pdf_path,
        source_metadata_path=source_metadata_path,
    )
    pdf_sha256 = validate_pdf_file(paths.pdf_path)
    metadata_payload = metadata.model_dump(mode="json")
    settings = DatabaseSettings()
    run_id = create_ingestion_run(settings, metadata.source_url)
    database_document_id: int | None = None

    try:
        existing_state = get_document_state(settings, metadata_payload)
        if (
            existing_state is not None
            and existing_state.content_sha256 == pdf_sha256
            and existing_state.embeddings_complete
        ):
            update_ingestion_run(
                settings=settings,
                run_id=run_id,
                status="skipped",
                document_id=existing_state.document_id,
                stage="skipped",
                details=_details(
                    paths=paths,
                    pdf_sha256=pdf_sha256,
                    page_count=None,
                    chunk_count=existing_state.chunk_count,
                    embedded_chunk_count=existing_state.embedded_chunk_count,
                ),
            )
            return PipelineResult(
                document_id=existing_state.document_id,
                run_id=run_id,
                status="skipped",
                page_count=None,
                chunk_count=existing_state.chunk_count,
                embedded_chunk_count=existing_state.embedded_chunk_count,
            )

        if (
            existing_state is not None
            and existing_state.content_sha256 == pdf_sha256
            and existing_state.chunk_count > 0
            and not skip_embedding
        ):
            database_document_id = existing_state.document_id
            update_ingestion_run(
                settings=settings,
                run_id=run_id,
                status="running",
                document_id=database_document_id,
                stage="embedding",
            )
            embed_pending_chunks(
                settings=settings,
                document_id=database_document_id,
                batch_size=batch_size,
            )
            chunk_count, embedded_chunk_count = _ensure_embeddings_complete(
                settings,
                database_document_id,
            )
            update_ingestion_run(
                settings=settings,
                run_id=run_id,
                status="succeeded",
                document_id=database_document_id,
                stage="succeeded",
                details=_details(
                    paths,
                    pdf_sha256,
                    None,
                    chunk_count,
                    embedded_chunk_count,
                ),
            )
            return PipelineResult(
                document_id=database_document_id,
                run_id=run_id,
                status="succeeded",
                page_count=None,
                chunk_count=chunk_count,
                embedded_chunk_count=embedded_chunk_count,
            )

        update_ingestion_run(
            settings=settings,
            run_id=run_id,
            status="running",
            stage="parsing",
        )
        extraction: ExtractionResult = extract_pdf_to_jsonl(
            paths.pdf_path,
            paths.pages_path,
        )

        update_ingestion_run(
            settings=settings,
            run_id=run_id,
            status="running",
            stage="chunking",
        )
        chunking: ChunkingResult = create_chunks_from_pages(
            paths.pages_path,
            paths.chunks_path,
        )

        update_ingestion_run(
            settings=settings,
            run_id=run_id,
            status="running",
            stage="persisting",
        )
        database_document_id, inserted_count = ingest_document_and_chunks(
            settings=settings,
            metadata=metadata_payload,
            chunks=iter_jsonl(paths.chunks_path),
        )

        if skip_embedding:
            update_ingestion_run(
                settings=settings,
                run_id=run_id,
                status="succeeded",
                document_id=database_document_id,
                stage="succeeded",
                details=_details(
                    paths,
                    pdf_sha256,
                    extraction.total_pages,
                    inserted_count,
                    0,
                ),
            )
            return PipelineResult(
                document_id=database_document_id,
                run_id=run_id,
                status="succeeded",
                page_count=extraction.total_pages,
                chunk_count=inserted_count,
                embedded_chunk_count=0,
            )

        update_ingestion_run(
            settings=settings,
            run_id=run_id,
            status="running",
            document_id=database_document_id,
            stage="embedding",
        )
        embed_pending_chunks(
            settings=settings,
            document_id=database_document_id,
            batch_size=batch_size,
        )
        chunk_count, embedded_chunk_count = _ensure_embeddings_complete(
            settings,
            database_document_id,
        )

        update_ingestion_run(
            settings=settings,
            run_id=run_id,
            status="succeeded",
            document_id=database_document_id,
            stage="succeeded",
            details=_details(
                paths,
                pdf_sha256,
                extraction.total_pages,
                chunk_count,
                embedded_chunk_count,
            ),
        )
        return PipelineResult(
            document_id=database_document_id,
            run_id=run_id,
            status="succeeded",
            page_count=extraction.total_pages,
            chunk_count=chunk_count,
            embedded_chunk_count=embedded_chunk_count,
        )
    except Exception as error:
        update_ingestion_run(
            settings=settings,
            run_id=run_id,
            status="failed",
            document_id=database_document_id,
            stage="failed",
            error_message=str(error)[:2000],
        )
        raise


def _print_result(result: PipelineResult, metadata: DocumentMetadata) -> None:
    print(f"入库状态：{result.status}")
    print(f"来源：{metadata.institution} | {metadata.report_series}")
    print(f"数据库 document_id：{result.document_id}")
    print(f"ingestion_run.id：{result.run_id}")
    print(f"PDF 页数：{result.page_count}")
    print(f"chunk 数量：{result.chunk_count}")
    print(f"完整 embedding 数量：{result.embedded_chunk_count}")


def main() -> None:
    args = parse_args()
    paths = DocumentPaths.for_document(args.document_id)
    result = run_pdf_ingestion(
        document_key=paths.document_id,
        source_pdf_path=args.pdf,
        source_metadata_path=args.metadata,
        batch_size=args.batch_size,
        skip_embedding=args.skip_embedding,
    )
    metadata = materialize_local_document(paths)
    _print_result(result, metadata)


if __name__ == "__main__":
    main()
