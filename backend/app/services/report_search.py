from dataclasses import dataclass
from datetime import date

from psycopg_pool import ConnectionPool
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class DatabaseSettings(BaseSettings):
    """从共享 .env 读取数据库配置。"""

    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_pool_min_size: int = Field(default=1, ge=1)
    postgres_pool_max_size: int = Field(default=4, ge=1)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        # .env 同时包含 DeepSeek 配置，数据库服务不需要读取它。
        extra="ignore",
    )

@dataclass(frozen=True)
class ReportSearchResult:
    """一个可直接交给 Agent 的可追溯证据片段。"""
    chunk_id: int
    document_id: int
    institution: str
    report_series: str
    report_version: str
    source_url: str

    page_start: int | None
    page_end: int | None
    content: str
    score: float


@dataclass(frozen=True)
class ReportCatalogResult:
    """报告目录中供前端展示的最小报告信息。"""

    id: int
    institution: str
    report_series: str
    title: str
    report_version: str
    published_on: date | None
    source_url: str
    chunk_count: int

class ReportSearchService:
    """
    只读报告检索服务。

    当前使用 PostgreSQL 全文检索。
    后续会在这里加入 pgvector 语义检索和混合排序，
    Agent 与 API 层不需要知道底层 SQL 如何变化。
    """
    def __init__(
        self,
        settings: DatabaseSettings,
        connection_pool: ConnectionPool | None = None,
    ) -> None:
        """保存配置，并复用进程级连接池避免每次检索重新握手。"""
        self._settings = settings
        self._connection_pool = connection_pool

    def _connect(self):
        """
        创建一个 PostgreSQL 连接。

        row_factory=dict_row 让查询结果按字典读取，
        因此后面可以写 row["document_id"]，可读性更高。
        """
        if self._connection_pool is not None:
            return self._connection_pool.connection()

        # 局部导入避免 DatabaseSettings 与连接池模块形成导入循环。
        # 这也让缓存的检索服务能在应用重启后获取新建的共享连接池。
        from backend.app.services.database_pool import get_database_connection_pool

        return get_database_connection_pool(self._settings).connection()
    
    def search_reports(
            self,
            query: str,
            report_version: str | None = None,
            limit: int = 5,
            institution: str | None = None,
            report_series: str | None = None,
        ) -> list[ReportSearchResult]:
        """
        搜索相关报告片段。

        参数：
        - query：当前仅适合英文关键词或短语；
        - institution/report_series/report_version：报告三维身份过滤；
        - limit：最多返回多少条证据。
        """
        if not query.strip():
            raise ValueError("query 不能为空。")

        if not 1 <= limit <= 20:
            raise ValueError("limit 必须在 1 到 20 之间。")

        # 参数全部使用 %()s 绑定，不能把用户输入拼进 SQL 字符串。
        # 这样能防止 SQL 注入。
        sql = """
        WITH search_terms AS (
            SELECT websearch_to_tsquery('english', %(query)s) AS terms
        )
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

            ts_rank_cd(
                to_tsvector('english', document_chunks.content),
                search_terms.terms
            ) AS score

        FROM document_chunks
        JOIN source_documents
            ON source_documents.id = document_chunks.document_id
        CROSS JOIN search_terms

        WHERE to_tsvector('english', document_chunks.content)
            @@ search_terms.terms

        -- 三个过滤条件均使用绑定参数，避免把用户输入拼入 SQL。
        -- 明确 NULL 参数的类型，避免 PostgreSQL 无法推断其数据类型。
        AND (
            CAST(%(institution)s AS TEXT) IS NULL
            OR source_documents.institution = %(institution)s
        )
        AND (
            CAST(%(report_series)s AS TEXT) IS NULL
            OR source_documents.report_series = %(report_series)s
        )
        AND (
            CAST(%(report_version)s AS TEXT) IS NULL
            OR source_documents.report_version = %(report_version)s
        )

        ORDER BY score DESC, document_chunks.page_start ASC
        LIMIT %(limit)s;
        """

        parameters = {
            "query": query,
            "institution": institution,
            "report_series": report_series,
            "report_version": report_version,
            "limit": limit,
        }

        with self._connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql, parameters)
                rows = cursor.fetchall()

        return [
            ReportSearchResult(
                chunk_id=row["chunk_id"],
                document_id=row["document_id"],
                institution=row["institution"],
                report_series=row["report_series"],
                report_version=row["report_version"],
                source_url=row["source_url"],
                page_start=row["page_start"],
                page_end=row["page_end"],
                content=row["content"],
                score=float(row["score"]),
            )
            for row in rows
        ]

    def list_reports(self) -> list[ReportCatalogResult]:
        """读取当前数据库中的报告目录和分块数量。"""
        sql = """
        SELECT
            source_documents.id,
            source_documents.institution,
            source_documents.report_series,
            source_documents.title,
            source_documents.report_version,
            source_documents.published_on,
            source_documents.source_url,
            COUNT(document_chunks.id)::INTEGER AS chunk_count
        FROM source_documents
        LEFT JOIN document_chunks
            ON document_chunks.document_id = source_documents.id
        GROUP BY
            source_documents.id,
            source_documents.institution,
            source_documents.report_series,
            source_documents.title,
            source_documents.report_version,
            source_documents.published_on,
            source_documents.source_url
        ORDER BY
            source_documents.institution,
            source_documents.report_series,
            source_documents.report_version;
        """

        with self._connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql)
                rows = cursor.fetchall()

        return [
            ReportCatalogResult(
                id=row["id"],
                institution=row["institution"],
                report_series=row["report_series"],
                title=row["title"],
                report_version=row["report_version"],
                published_on=row["published_on"],
                source_url=row["source_url"],
                chunk_count=int(row["chunk_count"]),
            )
            for row in rows
        ]

def main() -> None:
    """本地验证：检索 GEP 2026-06 中的全球增长内容。"""
    service = ReportSearchService(DatabaseSettings())

    results = service.search_reports(
        query="global growth",
        report_version="2026-06",
        limit=5,
    )

    print(f"命中结果数量：{len(results)}\n")

    for index, result in enumerate(results, start=1):
        excerpt = result.content.replace("\n", " ")[:220]

        print(f"[{index}] score={result.score:.4f}")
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
