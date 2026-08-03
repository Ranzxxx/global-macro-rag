"""通用 PDF 入库使用的 PostgreSQL 访问层。"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import islice
from pathlib import Path
from typing import Any

import psycopg
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from psycopg.types.json import Jsonb


INSERT_BATCH_SIZE = 500


class DatabaseSettings(BaseSettings):
    """从项目根目录 .env 读取数据库连接配置。"""

    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@dataclass(frozen=True)
class DocumentDatabaseState:
    """数据库中同一来源身份文档的当前完成度。"""

    document_id: int
    content_sha256: str | None
    chunk_count: int
    embedded_chunk_count: int

    @property
    def embeddings_complete(self) -> bool:
        return (
            self.chunk_count > 0
            and self.chunk_count == self.embedded_chunk_count
        )


def connect(settings: DatabaseSettings) -> psycopg.Connection:
    """创建数据库连接，避免手工拼接包含密码的 URL。"""
    return psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=settings.postgres_db,
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
    )


def iter_jsonl(file_path: Path) -> Iterator[dict[str, Any]]:
    """逐行读取 JSONL，避免把大型 chunk 文件整体载入内存。"""
    with file_path.open("r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                yield json.loads(line)


def load_jsonl(file_path: Path) -> list[dict[str, Any]]:
    """兼容旧脚本：读取完整 JSONL 列表。"""
    return list(iter_jsonl(file_path))


def create_ingestion_run(
    settings: DatabaseSettings,
    source_url: str,
    stage: str = "validating",
) -> int:
    """创建一条运行记录，即使后续失败也保留审计证据。"""
    with connect(settings) as connection:
        connection.autocommit = True

        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO ingestion_runs (source_url, status, stage)
                VALUES (%s, 'running', %s)
                RETURNING id;
                """,
                (source_url, stage),
            )
            return cursor.fetchone()[0]


def update_ingestion_run(
    settings: DatabaseSettings,
    run_id: int,
    status: str,
    document_id: int | None = None,
    error_message: str | None = None,
    stage: str | None = None,
    details: Mapping[str, Any] | None = None,
) -> None:
    """更新运行状态、处理阶段与结构化摘要。"""
    with connect(settings) as connection:
        connection.autocommit = True

        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE ingestion_runs
                SET
                    status = %s,
                    document_id = COALESCE(%s, document_id),
                    stage = COALESCE(%s, stage),
                    finished_at = CASE
                        WHEN %s IN ('succeeded', 'failed', 'skipped') THEN %s
                        ELSE finished_at
                    END,
                    error_message = COALESCE(%s, error_message),
                    details = COALESCE(%s, details)
                WHERE id = %s;
                """,
                (
                    status,
                    document_id,
                    stage,
                    status,
                    datetime.now(timezone.utc),
                    error_message,
                    Jsonb(dict(details)) if details is not None else None,
                    run_id,
                ),
            )


def get_document_state(
    settings: DatabaseSettings,
    metadata: Mapping[str, Any],
) -> DocumentDatabaseState | None:
    """按机构、系列和版本查询当前文档及其向量完成度。"""
    sql = """
        SELECT
            source_documents.id,
            source_documents.content_sha256,
            COUNT(document_chunks.id) AS chunk_count,
            COUNT(document_chunks.embedding) AS embedded_chunk_count
        FROM source_documents
        LEFT JOIN document_chunks
            ON document_chunks.document_id = source_documents.id
        WHERE source_documents.institution = %s
          AND source_documents.report_series = %s
          AND source_documents.report_version = %s
        GROUP BY source_documents.id, source_documents.content_sha256;
    """

    with connect(settings) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                sql,
                (
                    metadata["institution"],
                    metadata["report_series"],
                    metadata["report_version"],
                ),
            )
            row = cursor.fetchone()

    if row is None:
        return None

    return DocumentDatabaseState(
        document_id=row[0],
        content_sha256=row[1],
        chunk_count=row[2],
        embedded_chunk_count=row[3],
    )


def get_embedding_counts(
    settings: DatabaseSettings,
    document_id: int,
) -> tuple[int, int]:
    """返回指定文档的 chunk 总数和已生成向量数。"""
    with connect(settings) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT COUNT(*), COUNT(embedding)
                FROM document_chunks
                WHERE document_id = %s;
                """,
                (document_id,),
            )
            chunk_count, embedded_chunk_count = cursor.fetchone()

    return chunk_count, embedded_chunk_count


def _chunk_rows(chunks: Iterable[Mapping[str, Any]]) -> Iterator[tuple[Any, ...]]:
    for chunk in chunks:
        yield (
            chunk["chunk_index"],
            chunk["page_start"],
            chunk["page_end"],
            chunk.get("section_title"),
            chunk["content"],
        )


def _batched(
    rows: Iterable[tuple[Any, ...]],
    batch_size: int = INSERT_BATCH_SIZE,
) -> Iterator[list[tuple[Any, ...]]]:
    iterator = iter(rows)
    while batch := list(islice(iterator, batch_size)):
        yield batch


def ingest_document_and_chunks(
    settings: DatabaseSettings,
    metadata: Mapping[str, Any],
    chunks: Iterable[Mapping[str, Any]],
) -> tuple[int, int]:
    """原子替换一份文档的 chunk，并保留来源身份的唯一性。"""
    with connect(settings) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO source_documents (
                    institution,
                    report_series,
                    title,
                    report_version,
                    published_on,
                    data_cutoff_on,
                    source_url,
                    content_sha256,
                    language_code
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (
                    institution,
                    report_series,
                    report_version
                )
                DO UPDATE SET
                    title = EXCLUDED.title,
                    published_on = EXCLUDED.published_on,
                    source_url = EXCLUDED.source_url,
                    content_sha256 = EXCLUDED.content_sha256,
                    language_code = EXCLUDED.language_code
                RETURNING id;
                """,
                (
                    metadata["institution"],
                    metadata["report_series"],
                    metadata["title"],
                    metadata["report_version"],
                    metadata.get("published_on"),
                    metadata.get("data_cutoff_on"),
                    metadata["source_url"],
                    metadata.get("content_sha256"),
                    "en",
                ),
            )
            document_id = cursor.fetchone()[0]

            # 删除和重新插入处于同一事务：插入失败会回滚，不会留下半套 chunk。
            cursor.execute(
                "DELETE FROM document_chunks WHERE document_id = %s;",
                (document_id,),
            )

            inserted_count = 0
            for batch in _batched(_chunk_rows(chunks)):
                cursor.executemany(
                    """
                    INSERT INTO document_chunks (
                        document_id,
                        chunk_index,
                        page_start,
                        page_end,
                        section_title,
                        content
                    )
                    VALUES (%s, %s, %s, %s, %s, %s);
                    """,
                    [
                        (document_id, *chunk_row)
                        for chunk_row in batch
                    ],
                )
                inserted_count += len(batch)

            # 这里在事务尚未提交时失败，避免空输入清空一份已有文档。
            if inserted_count == 0:
                raise ValueError("chunk 文件没有可写入的内容。")

    return document_id, inserted_count
