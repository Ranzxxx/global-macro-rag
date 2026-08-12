"""Evaluate full-text, vector and RRF retrieval without calling DeepSeek."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.services.hybrid_search import reciprocal_rank_fusion
from backend.app.services.report_search import DatabaseSettings, ReportSearchService
from backend.app.services.vector_search import VectorSearchService
from scripts.run_small_evaluation import (
    DEFAULT_MANIFEST,
    load_jsonl,
    open_connection,
    validate_corpus_snapshot,
)
from tests.evaluation.retrieval import (
    TOP_K_VALUES,
    RankedRecord,
    RetrievalCase,
    build_retrieval_case,
    evaluate_retrieval_case,
    summarize_retrieval_results,
)


DEFAULT_DATASET = ROOT / "tests" / "evaluation" / "data" / "small_golden.jsonl"
DEFAULT_OUTPUT_DIR = ROOT / ".evaluation-results" / "retrieval"
MAX_CANDIDATES = max(TOP_K_VALUES)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--case-id", action="append", dest="case_ids")
    parser.add_argument(
        "--expected-case-count",
        type=int,
        help="显式校验任意评测集的用例数；默认小型基线固定为 15 条。",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="只验证 15 条数据、路线计划和语料快照，不初始化 BGE-M3。",
    )
    return parser.parse_args()


def select_cases(
    cases: list[dict[str, Any]],
    case_ids: list[str] | None,
    expected_case_count: int | None,
) -> list[dict[str, Any]]:
    expected = expected_case_count
    if expected is None and not case_ids:
        expected = 15
    if expected is not None and len(cases) != expected:
        raise RuntimeError(f"评测集应为 {expected} 条，实际为 {len(cases)} 条。")
    if len({case["id"] for case in cases}) != len(cases):
        raise RuntimeError("评测集存在重复 id。")
    if not case_ids:
        return cases
    selected = [case for case in cases if case["id"] in case_ids]
    if len(selected) != len(case_ids):
        raise RuntimeError("--case-id 包含不存在的评测用例。")
    return selected


def run_case(
    case: RetrievalCase,
    *,
    full_text: ReportSearchService,
    vector: VectorSearchService,
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    """Run each route query once at Top-20, then derive all configured cutoffs."""

    mode_records: dict[str, list[RankedRecord]] = {
        "full_text": [],
        "vector": [],
        "hybrid_rrf": [],
    }
    elapsed = {"full_text_ms": 0.0, "vector_ms": 0.0, "hybrid_rrf_ms": 0.0}

    for query in case.queries:
        started = time.perf_counter()
        full_text_results = full_text.search_reports(
            query=query.keyword_query,
            institution=query.report_filter.institution,
            report_series=query.report_filter.report_series,
            report_version=query.report_filter.report_version,
            limit=MAX_CANDIDATES,
        )
        elapsed["full_text_ms"] += (time.perf_counter() - started) * 1000

        started = time.perf_counter()
        vector_results = vector.search_reports(
            query=query.semantic_query,
            institution=query.report_filter.institution,
            report_series=query.report_filter.report_series,
            report_version=query.report_filter.report_version,
            limit=MAX_CANDIDATES,
        )
        elapsed["vector_ms"] += (time.perf_counter() - started) * 1000

        started = time.perf_counter()
        hybrid_results = reciprocal_rank_fusion(
            full_text_results=full_text_results,
            vector_results=vector_results,
            limit=MAX_CANDIDATES,
        )
        elapsed["hybrid_rrf_ms"] += (time.perf_counter() - started) * 1000

        for mode, results in (
            ("full_text", full_text_results),
            ("vector", vector_results),
            ("hybrid_rrf", hybrid_results),
        ):
            mode_records[mode].extend(
                RankedRecord(query_label=query.label, rank=rank, record=result)
                for rank, result in enumerate(results, start=1)
            )

    output: list[dict[str, Any]] = []
    for mode, records in mode_records.items():
        for cutoff in TOP_K_VALUES:
            output.append(
                evaluate_retrieval_case(
                    case,
                    mode=mode,
                    cutoff=cutoff,
                    ranked_records=records,
                ).as_dict()
            )
    return output, {name: round(value, 2) for name, value in elapsed.items()}


def build_markdown_summary(summary: list[dict[str, Any]]) -> str:
    header = (
        "| Mode | K | Answer cases | Case Recall | Evidence Recall | MRR | "
        "Identity match | Empty control |\n"
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |\n"
    )
    rows = [
        "| {mode} | {cutoff} | {answer_case_count} | {case_recall} | "
        "{evidence_recall} | {mean_reciprocal_rank} | {identity_match_rate} | "
        "{expected_empty_pass_rate} |".format(**item)
        for item in summary
    ]
    return header + "\n".join(rows) + "\n"


def repository_commit() -> str | None:
    """读取当前代码快照；Git 不可用时显式记录为空而不是伪造版本。"""

    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def main() -> int:
    args = parse_args()
    raw_cases = select_cases(
        load_jsonl(args.dataset),
        args.case_ids,
        args.expected_case_count,
    )
    retrieval_cases = [build_retrieval_case(case) for case in raw_cases]
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))

    connection = open_connection()
    try:
        validate_corpus_snapshot(connection, manifest)
    finally:
        connection.close()

    if args.validate_only:
        recall_cases = sum(item.recall_eligible for item in retrieval_cases)
        controls = sum(not item.recall_eligible for item in retrieval_cases)
        print(
            "检索评测计划验证通过："
            f"{len(retrieval_cases)} 条，{recall_cases} 条 Recall 用例，"
            f"{controls} 条消歧/空结果控制用例。"
        )
        return 0

    settings = DatabaseSettings()
    full_text = ReportSearchService(settings)
    vector = VectorSearchService(settings)
    results: list[dict[str, Any]] = []
    latencies: list[dict[str, Any]] = []
    for index, case in enumerate(retrieval_cases, start=1):
        print(f"[{index}/{len(retrieval_cases)}] running {case.case_id}", flush=True)
        case_results, elapsed = run_case(case, full_text=full_text, vector=vector)
        results.extend(case_results)
        latencies.append({"case_id": case.case_id, **elapsed})

    from tests.evaluation.retrieval import RetrievalCaseResult

    summary = summarize_retrieval_results(
        RetrievalCaseResult(**result) for result in results
    )
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    output_dir = args.output_dir / run_id
    output_dir.mkdir(parents=True, exist_ok=False)
    metadata = {
        "run_id": run_id,
        "snapshot_id": manifest["snapshot_id"],
        "code_commit": repository_commit(),
        "dataset_sha256": hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
        "evaluation_mode": "retrieval_only",
        "max_candidates": MAX_CANDIDATES,
        "top_k_values": list(TOP_K_VALUES),
        "case_count": len(retrieval_cases),
    }
    (output_dir / "summary.json").write_text(
        json.dumps({**metadata, "metrics": summary}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (output_dir / "case_results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output_dir / "latency.json").write_text(
        json.dumps(latencies, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output_dir / "summary.md").write_text(build_markdown_summary(summary), encoding="utf-8")
    print(json.dumps({**metadata, "metrics": summary}, ensure_ascii=False, indent=2))
    print(f"详细结果：{output_dir}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"检索评测未完成：{exc}", file=sys.stderr)
        raise
