"""Research Harness 内部的统一证据契约。

EvidenceBundle 是一次受控研究运行的唯一引用边界：路线只能把 Bundle 中的
source_id 返回给用户或模型。它不改变 HTTP ChatResponse，但将此前分散在
各路线中的 citation 回填和白名单校验收敛到同一处。
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from backend.app.schemas import Citation

if TYPE_CHECKING:
    from backend.app.services.hybrid_search import HybridSearchResult


class EvidenceBundleContractError(ValueError):
    """证据、事实或引用超出本次 Bundle 的可信边界。"""


def build_source_id(document_id: int, chunk_id: int) -> str:
    """生成精确指向数据库 chunk 的稳定公开 source_id。"""

    return f"source-document-{document_id}-chunk-{chunk_id}"


@dataclass(frozen=True)
class EvidenceItem:
    """一次检索返回的最小、可公开引用的证据片段。"""

    source_id: str
    document_id: int | None
    chunk_id: int | None
    institution: str
    report_series: str
    report_version: str
    source_url: str
    page_start: int | None
    page_end: int | None
    excerpt: str
    provenance: tuple[tuple[str, str], ...] = ()

    def citation(self) -> Citation:
        return Citation(
            source_id=self.source_id,
            title=(
                f"{self.institution} — {self.report_series} "
                f"({self.report_version})"
            ),
            url=self.source_url,
            page_start=self.page_start,
            page_end=self.page_end,
            excerpt=self.excerpt,
        )


@dataclass(frozen=True)
class DeterministicFact:
    """可由代码复核的结构化事实；自然语言结论不放入这里。"""

    metric: str
    value: float
    unit: str
    forecast_year: int | None
    source_ids: tuple[str, ...]


@dataclass(frozen=True)
class RetrievalSummary:
    """不含问题正文或 PDF 正文的检索摘要。"""

    final_evidence_count: int
    full_text_candidate_count: int | None = None
    vector_candidate_count: int | None = None


@dataclass(frozen=True)
class EvidenceBundle:
    """一次路线运行的证据、确定性事实与检索摘要。"""

    route: str
    evidence: tuple[EvidenceItem, ...]
    facts: tuple[DeterministicFact, ...] = ()
    retrieval_summary: RetrievalSummary | None = None
    _citations_by_id: dict[str, Citation] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not self.route.strip():
            raise EvidenceBundleContractError("EvidenceBundle 必须标记 route。")

        source_ids = [item.source_id for item in self.evidence]
        if any(not source_id.strip() for source_id in source_ids):
            raise EvidenceBundleContractError("证据必须包含非空 source_id。")
        if len(source_ids) != len(set(source_ids)):
            raise EvidenceBundleContractError("同一个 Bundle 不能重复包含 source_id。")

        citations_by_id = {item.source_id: item.citation() for item in self.evidence}
        object.__setattr__(self, "_citations_by_id", citations_by_id)

        for fact in self.facts:
            if not fact.metric.strip() or not fact.unit.strip() or not fact.source_ids:
                raise EvidenceBundleContractError(
                    "确定性事实必须包含 metric、unit 和 source_ids。"
                )
            unknown = set(fact.source_ids) - set(citations_by_id)
            if unknown:
                raise EvidenceBundleContractError(
                    f"事实引用了 Bundle 外来源：{sorted(unknown)}。"
                )

        if (
            self.retrieval_summary is not None
            and self.retrieval_summary.final_evidence_count != len(self.evidence)
        ):
            raise EvidenceBundleContractError(
                "检索摘要 final_evidence_count 必须等于 Bundle 证据数。"
            )

    @property
    def citations_by_id(self) -> dict[str, Citation]:
        """返回 canonical citation 映射的浅拷贝，避免调用方篡改 Bundle。"""

        return self._citations_by_id.copy()

    @property
    def is_empty(self) -> bool:
        return not self.evidence

    def canonicalize_citations(
        self,
        source_ids: Iterable[str],
        *,
        require_at_least_one: bool = False,
    ) -> list[Citation]:
        """只按 Bundle 内 source_id 回填用户可见引用并保留原有顺序。"""

        unique_ids = list(dict.fromkeys(source_ids))
        if require_at_least_one and not unique_ids:
            raise EvidenceBundleContractError("有证据时回答必须至少引用一个来源。")

        unknown = set(unique_ids) - set(self._citations_by_id)
        if unknown:
            raise EvidenceBundleContractError(
                f"回答引用了本次 Bundle 外来源：{sorted(unknown)}。"
            )
        return [self._citations_by_id[source_id] for source_id in unique_ids]

    def format_for_model(self) -> str:
        """生成给模型的最小可信证据上下文，不含原始 PDF 全文。"""

        if self.is_empty:
            return "本次没有检索到可用证据。不得编造答案、事实或引用。"

        parts: list[str] = []
        for item in self.evidence:
            provenance = "；".join(
                f"{key}={value}" for key, value in item.provenance
            )
            parts.append(
                f"来源标识：{item.source_id}\n"
                f"机构：{item.institution}\n"
                f"报告：{item.report_series}\n"
                f"版本：{item.report_version}\n"
                f"页码：{item.page_start}-{item.page_end}\n"
                + (f"检索来源：{provenance}\n" if provenance else "")
                + f"证据：{item.excerpt}"
            )
        return "以下是本次唯一允许使用的研报证据：\n\n" + "\n\n---\n\n".join(parts)

    @classmethod
    def from_hybrid_results(
        cls,
        *,
        route: str,
        results: Iterable[HybridSearchResult],
        facts: Iterable[DeterministicFact] = (),
        provenance_by_chunk: Mapping[int, Mapping[str, object]] | None = None,
        full_text_candidate_count: int | None = None,
        vector_candidate_count: int | None = None,
    ) -> "EvidenceBundle":
        """由真实混合检索结果构造 Bundle，禁止模型自行制造元数据。"""

        evidence: list[EvidenceItem] = []
        for result in results:
            provenance = (provenance_by_chunk or {}).get(result.chunk_id, {})
            base_provenance = {
                "rrf_score": f"{result.rrf_score:.6f}",
                "full_text_rank": str(result.full_text_rank or ""),
                "vector_rank": str(result.vector_rank or ""),
                **{str(key): str(value) for key, value in provenance.items()},
            }
            evidence.append(
                EvidenceItem(
                    source_id=build_source_id(result.document_id, result.chunk_id),
                    document_id=result.document_id,
                    chunk_id=result.chunk_id,
                    institution=result.institution,
                    report_series=result.report_series,
                    report_version=result.report_version,
                    source_url=result.source_url,
                    page_start=result.page_start,
                    page_end=result.page_end,
                    excerpt=result.content.replace("\n", " ").strip()[:500],
                    provenance=tuple(sorted(base_provenance.items())),
                )
            )
        return cls(
            route=route,
            evidence=tuple(evidence),
            facts=tuple(facts),
            retrieval_summary=RetrievalSummary(
                final_evidence_count=len(evidence),
                full_text_candidate_count=full_text_candidate_count,
                vector_candidate_count=vector_candidate_count,
            ),
        )

    @classmethod
    def combine(
        cls,
        *,
        route: str,
        bundles: Iterable["EvidenceBundle"],
        facts: Iterable[DeterministicFact] | None = None,
    ) -> "EvidenceBundle":
        """合并受控子步骤的 Bundle，仍拒绝同 source_id 的冲突证据。"""

        evidence_by_id: dict[str, EvidenceItem] = {}
        inherited_facts: list[DeterministicFact] = []
        for bundle in bundles:
            for item in bundle.evidence:
                existing = evidence_by_id.get(item.source_id)
                if existing is not None and existing != item:
                    raise EvidenceBundleContractError(
                        f"无法合并 source_id 冲突的证据：{item.source_id}。"
                    )
                evidence_by_id[item.source_id] = item
            inherited_facts.extend(bundle.facts)
        return cls(
            route=route,
            evidence=tuple(evidence_by_id.values()),
            facts=tuple(inherited_facts if facts is None else facts),
            retrieval_summary=RetrievalSummary(
                final_evidence_count=len(evidence_by_id),
            ),
        )
