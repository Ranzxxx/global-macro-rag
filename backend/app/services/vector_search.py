from dataclasses import dataclass

from FlagEmbedding import BGEM3FlagModel
from pgvector import Vector
from pgvector.psycopg import register_vector
from psycopg_pool import ConnectionPool

from backend.app.services.report_search import DatabaseSettings
from backend.app.services.model_status import (
    EmbeddingModelInitializationError,
    mark_embedding_model_failed,
    mark_embedding_model_loading,
    mark_embedding_model_ready,
)


@dataclass(frozen=True)
class VectorSearchResult:
    """一条可追溯的语义检索结果。"""

    chunk_id: int
    document_id: int
    institution: str
    report_series: str
    report_version: str
    source_url: str
    page_start: int | None
    page_end: int | None
    content: str
    cosine_distance: float

    @property
    def cosine_similarity(self) -> float:
        """余弦距离越小越好；转换后相似度越大越好。"""
        return 1.0 - self.cosine_distance


class VectorSearchService:
    """使用 bge-m3 与 pgvector 执行语义检索。"""

    def __init__(
        self,
        settings: DatabaseSettings,
        connection_pool: ConnectionPool | None = None,
    ) -> None:
        self._settings = settings
        self._connection_pool = connection_pool

        # 一个服务实例只加载一次模型，并记录状态供健康接口和前端展示。
        mark_embedding_model_loading()
        try:
            self._model = BGEM3FlagModel(
                "BAAI/bge-m3",
                use_fp16=True,
            )
        except Exception as exc:
            mark_embedding_model_failed(exc)
            raise EmbeddingModelInitializationError(
                "BGE-M3 初始化失败。"
            ) from exc
        else:
            mark_embedding_model_ready()

    def _connect(self):
        if self._connection_pool is not None:
            return self._connection_pool.connection()

        from backend.app.services.database_pool import get_database_connection_pool

        return get_database_connection_pool(self._settings).connection()

    def search_reports(
        self,
        query: str,
        report_version: str | None = None,
        limit: int = 5,
        institution: str | None = None,
        report_series: str | None = None,
    ) -> list[VectorSearchResult]:
        """将问题编码为向量，再查询语义最接近的研报 chunk。"""
        if not query.strip():
            raise ValueError("query 不能为空。")

        if not 1 <= limit <= 100:
            raise ValueError("limit 必须在 1 到 100 之间。")

        # bge-m3 将中文问题编码为与英文 chunk 相同的 1024 维空间。
        query_embedding = self._model.encode(
            [query],
            batch_size=1,
            max_length=512,
        )["dense_vecs"][0]

        # pgvector 的 Psycopg 适配器可以安全传递 Vector 参数。
        query_vector = Vector(query_embedding.tolist())

        sql = """
        SELECT
            document_chunks.id AS chunk_id,
            source_documents.id AS document_id,
            source_documents.institution,
            source_documents.report_series,
            source_documents.report_version,
            source_documents.source_url,
            document_chunks.page_start,
            document_chunks.page_end,
            document_chunks.content,

            -- <=> 是余弦距离：值越小，语义越接近。
            document_chunks.embedding <=> %s AS cosine_distance

        FROM document_chunks
        JOIN source_documents
            ON source_documents.id = document_chunks.document_id

        WHERE document_chunks.embedding IS NOT NULL
        AND (
            CAST(%s AS TEXT) IS NULL
            OR source_documents.institution = %s
        )
        AND (
            CAST(%s AS TEXT) IS NULL
            OR source_documents.report_series = %s
        )
        AND (
            CAST(%s AS TEXT) IS NULL
            OR source_documents.report_version = %s
        )

        ORDER BY cosine_distance ASC, document_chunks.page_start ASC
        LIMIT %s;
        """

        with self._connect() as connection:
            register_vector(connection)

            with connection.cursor() as cursor:
                cursor.execute(
                    sql,
                    (
                        query_vector,
                        institution,
                        institution,
                        report_series,
                        report_series,
                        report_version,
                        report_version,
                        limit,
                    ),
                )
                rows = cursor.fetchall()

        return [
            VectorSearchResult(
                chunk_id=row["chunk_id"],
                document_id=row["document_id"],
                institution=row["institution"],
                report_series=row["report_series"],
                report_version=row["report_version"],
                source_url=row["source_url"],
                page_start=row["page_start"],
                page_end=row["page_end"],
                content=row["content"],
                cosine_distance=float(row["cosine_distance"]),
            )
            for row in rows
        ]


def main() -> None:
    service = VectorSearchService(DatabaseSettings())

    results = service.search_reports(
        query="2026 年全球 GDP 增长预测是多少？",
        report_version="2026-06",
        limit=5,
    )

    print(f"语义检索命中数量：{len(results)}\n")

    for index, result in enumerate(results, start=1):
        excerpt = result.content.replace("\n", " ")[:220]

        print(
            f"[{index}] "
            f"distance={result.cosine_distance:.4f} "
            f"similarity={result.cosine_similarity:.4f}"
        )
        print(
            f"来源：{result.institution} | "
            f"{result.report_series} | "
            f"版本：{result.report_version} | "
            f"页码：{result.page_start}-{result.page_end}"
        )
        print(f"片段：{excerpt}")
        print(f"URL：{result.source_url}\n")


if __name__ == "__main__":
    main()
