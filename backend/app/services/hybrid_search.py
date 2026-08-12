from collections import defaultdict
from dataclasses import dataclass

from backend.app.services.report_search import (
    DatabaseSettings,
    ReportSearchResult,
    ReportSearchService,
)
from backend.app.services.query_planner import (
    SingleFactSearchPlan,
    build_single_fact_search_plan,
)
from backend.app.services.vector_search import (
    VectorSearchResult,
    VectorSearchService,
)


RRF_K = 60
MAX_FULL_TEXT_CANDIDATE_LIMIT = 20
MAX_VECTOR_CANDIDATE_LIMIT = 100
MIN_VECTOR_CANDIDATE_LIMIT = 20


@dataclass(frozen=True)
class HybridSearchResult:
    """融合全文检索与向量检索后的最终证据。"""

    chunk_id: int
    document_id: int
    institution: str
    report_series: str
    report_version: str
    source_url: str
    page_start: int | None
    page_end: int | None
    content: str

    rrf_score: float
    full_text_rank: int | None
    vector_rank: int | None


def reciprocal_rank_fusion(
    full_text_results: list[ReportSearchResult],
    vector_results: list[VectorSearchResult],
    limit: int,
) -> list[HybridSearchResult]:
    """
    使用 RRF 融合两份“已排序”的检索结果。

    不混合 ts_rank_cd 与 cosine similarity 的原始分数，
    因为它们的数值含义不同；RRF 只使用各自在列表中的排名。
    """
    scores: dict[int, float] = defaultdict(float)
    records: dict[int, ReportSearchResult | VectorSearchResult] = {}
    full_text_ranks: dict[int, int] = {}
    vector_ranks: dict[int, int] = {}

    for rank, result in enumerate(full_text_results, start=1):
        scores[result.chunk_id] += 1 / (RRF_K + rank)
        records.setdefault(result.chunk_id, result)
        full_text_ranks[result.chunk_id] = rank

    for rank, result in enumerate(vector_results, start=1):
        scores[result.chunk_id] += 1 / (RRF_K + rank)
        records.setdefault(result.chunk_id, result)
        vector_ranks[result.chunk_id] = rank

    ranked_chunk_ids = sorted(
        scores,
        key=lambda chunk_id: scores[chunk_id],
        reverse=True,
    )[:limit]

    return [
        HybridSearchResult(
            chunk_id=chunk_id,
            document_id=records[chunk_id].document_id,
            institution=records[chunk_id].institution,
            report_series=records[chunk_id].report_series,
            report_version=records[chunk_id].report_version,
            source_url=records[chunk_id].source_url,
            page_start=records[chunk_id].page_start,
            page_end=records[chunk_id].page_end,
            content=records[chunk_id].content,
            rrf_score=scores[chunk_id],
            full_text_rank=full_text_ranks.get(chunk_id),
            vector_rank=vector_ranks.get(chunk_id),
        )
        for chunk_id in ranked_chunk_ids
    ]


class HybridSearchService:
    """协调全文检索、向量检索与 RRF 融合。"""

    def __init__(self, settings: DatabaseSettings) -> None:
        self._full_text_search = ReportSearchService(settings)
        self._vector_search = VectorSearchService(settings)

    def search_reports(
        self,
        semantic_query: str,
        keyword_query: str,
        report_version: str | None = None,
        limit: int = 5,
        candidate_limit: int = 10,
        vector_candidate_limit: int | None = None,
        institution: str | None = None,
        report_series: str | None = None,
    ) -> list[HybridSearchResult]:
        if not semantic_query.strip():
            raise ValueError("semantic_query 不能为空。")

        if not keyword_query.strip():
            raise ValueError("keyword_query 不能为空。")

        if not 1 <= limit <= candidate_limit <= MAX_FULL_TEXT_CANDIDATE_LIMIT:
            raise ValueError(
                "必须满足 1 <= limit <= candidate_limit <= "
                f"{MAX_FULL_TEXT_CANDIDATE_LIMIT}。"
            )

        if vector_candidate_limit is None:
            resolved_vector_candidate_limit = max(
                candidate_limit,
                MIN_VECTOR_CANDIDATE_LIMIT,
                limit * 4,
            )
        else:
            resolved_vector_candidate_limit = vector_candidate_limit
        if not limit <= resolved_vector_candidate_limit <= MAX_VECTOR_CANDIDATE_LIMIT:
            raise ValueError(
                "vector_candidate_limit 必须满足 "
                f"{limit} <= value <= {MAX_VECTOR_CANDIDATE_LIMIT}。"
            )

        full_text_results = self._full_text_search.search_reports(
            query=keyword_query,
            institution=institution,
            report_series=report_series,
            report_version=report_version,
            limit=candidate_limit,
        )

        vector_results = self._vector_search.search_reports(
            query=semantic_query,
            institution=institution,
            report_series=report_series,
            report_version=report_version,
            limit=resolved_vector_candidate_limit,
        )

        return reciprocal_rank_fusion(
            full_text_results=full_text_results,
            vector_results=vector_results,
            limit=limit,
        )

    def search_single_fact(
        self,
        question: str,
        report_version: str | None = None,
        limit: int = 5,
        candidate_limit: int = 10,
        vector_candidate_limit: int | None = None,
    ) -> tuple[SingleFactSearchPlan, list[HybridSearchResult]]:
        """执行受控的“单一事实”混合检索路线。

        路由器只负责确定查询计划；真正的全文检索、向量检索和 RRF
        仍由本服务已有的 search_reports 方法完成。
        """
        plan = build_single_fact_search_plan(
            question=question,
            report_version=report_version,
        )
        results = self.search_plan(
            plan=plan,
            limit=limit,
            candidate_limit=candidate_limit,
            vector_candidate_limit=vector_candidate_limit,
        )
        return plan, results

    def search_plan(
        self,
        plan: SingleFactSearchPlan,
        limit: int = 5,
        candidate_limit: int = 10,
        vector_candidate_limit: int | None = None,
    ) -> list[HybridSearchResult]:
        """执行已经生成且已校验的受控检索计划。"""
        return self.search_reports(
            semantic_query=plan.semantic_query,
            keyword_query=plan.keyword_query,
            institution=plan.institution,
            report_series=plan.report_series,
            report_version=plan.report_version,
            limit=limit,
            candidate_limit=candidate_limit,
            vector_candidate_limit=vector_candidate_limit,
        )


def main() -> None:
    service = HybridSearchService(DatabaseSettings())

    plan, results = service.search_single_fact(
        question=(
            "World Bank Global Economic Prospects 2026-06 版本的全球 GDP "
            "增长预测是多少？"
        ),
        limit=5,
        candidate_limit=10,
    )

    print(f"受控路线：{plan.route}")
    print(f"全文关键词：{plan.keyword_query!r}")
    print(f"报告版本：{plan.report_version}\n")
    print(f"混合检索命中数量：{len(results)}\n")

    for index, result in enumerate(results, start=1):
        excerpt = result.content.replace("\n", " ")[:220]

        print(
            f"[{index}] rrf={result.rrf_score:.5f} | "
            f"全文排名={result.full_text_rank} | "
            f"向量排名={result.vector_rank}"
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
