"""Safely apply and verify the standalone HNSW index migration.

This is deliberately not a generic migration runner.  Existing migrations were
historically applied manually, and CREATE INDEX CONCURRENTLY must be executed
outside a transaction.  The script only owns migration 004, detects an invalid
index instead of silently skipping it, and is safe to repeat after success.
"""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import psycopg
from psycopg.rows import dict_row

from backend.app.services.report_search import DatabaseSettings


MIGRATION_PATH = (
    ROOT
    / "infra"
    / "postgres"
    / "migrations"
    / "004_add_document_chunks_embedding_hnsw_idx.sql"
)
INDEX_NAME = "document_chunks_embedding_hnsw_idx"


def get_index_status(connection: psycopg.Connection) -> dict[str, object] | None:
    """Return index validity and definition, if the target index exists."""

    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT
                index_class.relname AS index_name,
                index_meta.indisvalid AS is_valid,
                index_meta.indisready AS is_ready,
                access_method.amname AS access_method,
                operator_class.opcname AS operator_class,
                pg_get_expr(index_meta.indpred, index_meta.indrelid) AS predicate,
                pg_get_indexdef(index_meta.indexrelid) AS definition
            FROM pg_index AS index_meta
            JOIN pg_class AS index_class
                ON index_class.oid = index_meta.indexrelid
            JOIN pg_am AS access_method
                ON access_method.oid = index_class.relam
            JOIN pg_opclass AS operator_class
                ON operator_class.oid = ANY(index_meta.indclass)
            WHERE index_class.relname = %s;
            """,
            (INDEX_NAME,),
        )
        return cursor.fetchone()


def validate_prerequisites(connection: psycopg.Connection) -> str:
    """Fail before DDL when pgvector or the 1024-dimensional column is absent."""

    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector';")
        vector_extension = cursor.fetchone()
        if vector_extension is None:
            raise RuntimeError("未找到 pgvector 扩展，不能创建 HNSW 索引。")

        cursor.execute(
            """
            SELECT format_type(attribute.atttypid, attribute.atttypmod) AS column_type
            FROM pg_attribute AS attribute
            JOIN pg_class AS table_class ON table_class.oid = attribute.attrelid
            WHERE table_class.relname = 'document_chunks'
              AND attribute.attname = 'embedding'
              AND attribute.attnum > 0
              AND NOT attribute.attisdropped;
            """
        )
        embedding_column = cursor.fetchone()
        if embedding_column is None:
            raise RuntimeError("document_chunks.embedding 不存在，不能创建 HNSW 索引。")
        if embedding_column["column_type"] != "vector(1024)":
            raise RuntimeError(
                "embedding 列必须是 vector(1024)，实际为 "
                f"{embedding_column['column_type']}。"
            )
        return str(vector_extension["extversion"])


def assert_valid_hnsw_index(status: dict[str, object] | None) -> None:
    """Validate the exact index contract after creation or an idempotent rerun."""

    if status is None:
        raise RuntimeError("HNSW 索引未创建。")
    if not status["is_valid"] or not status["is_ready"]:
        raise RuntimeError(
            "发现无效或未就绪的 HNSW 索引；请先由数据库管理员检查并重建，"
            "脚本不会自动删除索引。"
        )
    if status["access_method"] != "hnsw":
        raise RuntimeError("索引访问方法不是 hnsw。")
    if status["operator_class"] != "vector_cosine_ops":
        raise RuntimeError("HNSW 索引未使用 vector_cosine_ops。")
    if status["predicate"] != "(embedding IS NOT NULL)":
        raise RuntimeError("HNSW 索引缺少 embedding IS NOT NULL 条件。")


def main() -> int:
    settings = DatabaseSettings()
    sql = MIGRATION_PATH.read_text(encoding="utf-8")
    connection = psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=settings.postgres_db,
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        autocommit=True,
    )
    try:
        vector_version = validate_prerequisites(connection)
        before = get_index_status(connection)
        if before is not None:
            assert_valid_hnsw_index(before)
            print(f"HNSW 索引已存在且有效：{INDEX_NAME}（pgvector {vector_version}）。")
            return 0

        with connection.cursor() as cursor:
            cursor.execute(sql)

        after = get_index_status(connection)
        assert_valid_hnsw_index(after)
        print(f"HNSW 索引已创建并验证：{INDEX_NAME}（pgvector {vector_version}）。")
        return 0
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
