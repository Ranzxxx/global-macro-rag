"""为指定文档或全部待处理 chunk 写入 BGE-M3 向量。"""

from __future__ import annotations

import argparse

from FlagEmbedding import BGEM3FlagModel
from pgvector import Vector
from pgvector.psycopg import register_vector

from ingestion.postgres_repository import DatabaseSettings, connect


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="为尚未生成 embedding 的研报 chunk 批量写入 bge-m3 向量。"
    )
    parser.add_argument(
        "--document-id",
        type=int,
        default=None,
        help="只处理指定 source_documents.id；不传则处理全部待处理 chunk。",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="本次最多处理多少条；不传则处理全部待处理 chunk。",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=4,
        help="每批交给 GPU 的 chunk 数量，默认 4。",
    )
    return parser.parse_args()


def load_pending_chunks(
    settings: DatabaseSettings,
    limit: int | None,
    document_id: int | None = None,
) -> list[tuple[int, str]]:
    """只读取尚未向量化的 chunk，可安全重跑。"""
    sql = """
        SELECT id, content
        FROM document_chunks
        WHERE embedding IS NULL
    """
    parameters: list[int] = []

    if document_id is not None:
        sql += " AND document_id = %s"
        parameters.append(document_id)

    sql += " ORDER BY id"
    if limit is not None:
        sql += " LIMIT %s"
        parameters.append(limit)

    with connect(settings) as connection:
        with connection.cursor() as cursor:
            cursor.execute(sql, tuple(parameters))
            return cursor.fetchall()


def save_batch(
    settings: DatabaseSettings,
    chunk_ids: list[int],
    dense_vectors: object,
) -> None:
    """将一批向量写入数据库；函数正常结束时事务自动提交。"""
    update_rows = [
        (Vector(vector.tolist()), chunk_id)
        for chunk_id, vector in zip(chunk_ids, dense_vectors, strict=True)
    ]

    with connect(settings) as connection:
        register_vector(connection)

        with connection.cursor() as cursor:
            cursor.executemany(
                """
                UPDATE document_chunks
                SET embedding = %s
                WHERE id = %s;
                """,
                update_rows,
            )


def embed_pending_chunks(
    settings: DatabaseSettings,
    batch_size: int = 4,
    limit: int | None = None,
    document_id: int | None = None,
) -> int:
    """向量化待处理 chunk；document_id 用于限制本次入库范围。"""
    if limit is not None and limit < 1:
        raise ValueError("limit 必须大于 0。")

    if batch_size < 1:
        raise ValueError("batch_size 必须大于 0。")

    chunks = load_pending_chunks(
        settings=settings,
        limit=limit,
        document_id=document_id,
    )
    if not chunks:
        return 0

    model = BGEM3FlagModel("BAAI/bge-m3", use_fp16=True)
    processed_count = 0

    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        chunk_ids = [chunk_id for chunk_id, _ in batch]
        texts = [content for _, content in batch]

        dense_vectors = model.encode(
            texts,
            batch_size=batch_size,
            max_length=512,
        )["dense_vecs"]

        save_batch(settings, chunk_ids, dense_vectors)
        processed_count += len(batch)

    return processed_count


def main() -> None:
    args = parse_args()
    settings = DatabaseSettings()

    processed_count = embed_pending_chunks(
        settings=settings,
        document_id=args.document_id,
        limit=args.limit,
        batch_size=args.batch_size,
    )

    if processed_count == 0:
        print("没有待向量化的 chunk。")
        return

    print(f"本次成功写入 {processed_count} 条向量。")


if __name__ == "__main__":
    main()
