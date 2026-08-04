"""Run the 15-case golden evaluation against the real chat API and DeepSeek."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from fastapi.testclient import TestClient

# 直接执行 `python scripts/run_small_evaluation.py` 时，Python 默认只把
# scripts/ 放入 sys.path；评测器需要从项目根目录导入 backend 和 tests。
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.main import app
from backend.app.services.report_search import DatabaseSettings
from tests.evaluation.grader import evaluate_case, parse_source_id


DEFAULT_DATASET = ROOT / "tests" / "evaluation" / "data" / "small_golden.jsonl"
DEFAULT_MANIFEST = ROOT / "tests" / "evaluation" / "data" / "corpus_manifest.json"
DEFAULT_OUTPUT_DIR = ROOT / ".evaluation-results" / "small-rag"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def git_revision() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def open_connection() -> psycopg.Connection:
    settings = DatabaseSettings()
    return psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=settings.postgres_db,
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
    )


def validate_corpus_snapshot(
    connection: psycopg.Connection,
    manifest: dict[str, Any],
) -> None:
    query = """
    SELECT
        institution,
        report_series,
        report_version,
        content_sha256,
        COUNT(document_chunks.id)::INTEGER AS chunk_count,
        COUNT(document_chunks.embedding)::INTEGER AS embedded_chunk_count
    FROM source_documents
    LEFT JOIN document_chunks
        ON document_chunks.document_id = source_documents.id
    GROUP BY
        source_documents.id,
        institution,
        report_series,
        report_version,
        content_sha256
    ORDER BY institution, report_series, report_version;
    """
    with connection.cursor() as cursor:
        cursor.execute(query)
        actual = [
            {
                "institution": row[0],
                "report_series": row[1],
                "report_version": row[2],
                "content_sha256": row[3],
                "chunk_count": row[4],
                "embedded_chunk_count": row[5],
            }
            for row in cursor.fetchall()
        ]

    expected = sorted(
        manifest["reports"],
        key=lambda item: (
            item["institution"],
            item["report_series"],
            item["report_version"],
        ),
    )
    if actual != expected:
        raise RuntimeError(
            "评测语料快照不一致；已停止评测。\n"
            f"expected={json.dumps(expected, ensure_ascii=False)}\n"
            f"actual={json.dumps(actual, ensure_ascii=False)}"
        )


def lookup_citations(
    connection: psycopg.Connection,
    payload: dict[str, Any],
) -> list[dict[str, Any]]:
    citations = payload.get("citations") or []
    parsed: list[tuple[str, int, int]] = []
    for citation in citations:
        source_id = citation.get("source_id", "")
        identity = parse_source_id(source_id)
        if identity is None:
            parsed.append((source_id, -1, -1))
        else:
            parsed.append((source_id, identity[0], identity[1]))

    if not parsed:
        return []

    records: list[dict[str, Any]] = []
    query = """
    SELECT
        document_chunks.id,
        source_documents.id,
        source_documents.institution,
        source_documents.report_series,
        source_documents.report_version,
        source_documents.source_url,
        document_chunks.page_start,
        document_chunks.page_end,
        document_chunks.content
    FROM document_chunks
    JOIN source_documents
        ON source_documents.id = document_chunks.document_id
    WHERE source_documents.id = %s AND document_chunks.id = %s;
    """
    with connection.cursor() as cursor:
        for source_id, document_id, chunk_id in parsed:
            if document_id < 0:
                continue
            cursor.execute(query, (document_id, chunk_id))
            row = cursor.fetchone()
            if row is None:
                records.append(
                    {
                        "source_id": source_id,
                        "resolved": False,
                        "document_id": document_id,
                        "chunk_id": chunk_id,
                    }
                )
                continue
            records.append(
                {
                    "source_id": source_id,
                    "resolved": True,
                    "chunk_id": row[0],
                    "document_id": row[1],
                    "institution": row[2],
                    "report_series": row[3],
                    "report_version": row[4],
                    "source_url": row[5],
                    "page_start": row[6],
                    "page_end": row[7],
                    "content": row[8],
                }
            )
    return records


def run_case(
    client: TestClient,
    connection: psycopg.Connection,
    case: dict[str, Any],
) -> dict[str, Any]:
    started = time.perf_counter()
    response = client.post(
        "/api/v1/chat",
        json={"question": case["question"]},
    )
    try:
        payload = response.json()
    except ValueError:
        payload = {"raw_response": response.text}
    citation_records = lookup_citations(connection, payload)
    result = evaluate_case(
        case=case,
        status_code=response.status_code,
        payload=payload,
        citation_records=citation_records,
    )
    result_dict = result.as_dict()
    result_dict["question"] = case["question"]
    result_dict["response"] = payload
    result_dict["citation_records"] = citation_records
    result_dict["duration_seconds"] = round(time.perf_counter() - started, 3)
    return result_dict


def build_summary(
    manifest: dict[str, Any],
    results: list[dict[str, Any]],
) -> dict[str, Any]:
    passed = sum(bool(result["passed"]) for result in results)
    total = len(results)
    check_counts: dict[str, dict[str, int]] = {}
    for result in results:
        for name, value in result["checks"].items():
            counts = check_counts.setdefault(name, {"passed": 0, "failed": 0})
            counts["passed" if value else "failed"] += 1
    return {
        "snapshot_id": manifest["snapshot_id"],
        "model": "deepseek-v4-flash",
        "evaluation_mode": "live_deepseek",
        "case_count": total,
        "passed_cases": passed,
        "failed_cases": total - passed,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "checks": check_counts,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--case-id", action="append", dest="case_ids")
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="只验证数据集和语料快照，不调用 DeepSeek。",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    cases = load_jsonl(args.dataset)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if len(cases) != 15:
        raise RuntimeError(f"当前小型评测集应为 15 条，实际为 {len(cases)} 条。")
    if len({case["id"] for case in cases}) != len(cases):
        raise RuntimeError("评测集存在重复 id。")
    if args.case_ids:
        cases = [case for case in cases if case["id"] in args.case_ids]
        if len(cases) != len(args.case_ids):
            raise RuntimeError("--case-id 包含不存在的评测用例。")

    connection = open_connection()
    try:
        validate_corpus_snapshot(connection, manifest)
        if args.validate_only:
            print(
                f"评测数据和语料快照验证通过：{len(load_jsonl(args.dataset))} 条、"
                f"{len(manifest['reports'])} 份报告。"
            )
            return 0

        # 评测应记录 API 的 500 响应，而不是让 TestClient 把后端未映射
        # 的异常重新抛出并中断剩余用例。
        client = TestClient(app, raise_server_exceptions=False)
        results: list[dict[str, Any]] = []
        for index, case in enumerate(cases, start=1):
            print(
                f"[{index}/{len(cases)}] running {case['id']}",
                flush=True,
            )
            result = run_case(client, connection, case)
            results.append(result)
            print(
                f"[{index}/{len(cases)}] {case['id']} "
                f"passed={result['passed']} "
                f"duration={result['duration_seconds']}s",
                flush=True,
            )
    finally:
        connection.close()

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    output_dir = args.output_dir / run_id
    output_dir.mkdir(parents=True, exist_ok=True)
    summary = build_summary(manifest, results)
    metadata = {
        "run_id": run_id,
        "git_revision": git_revision(),
        "dataset": str(args.dataset.relative_to(ROOT)),
        "manifest": str(args.manifest.relative_to(ROOT)),
        "snapshot_id": manifest["snapshot_id"],
        "model": "deepseek-v4-flash",
        "evaluation_mode": "live_deepseek",
    }
    (output_dir / "summary.json").write_text(
        json.dumps({**metadata, **summary}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (output_dir / "case_results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps({**metadata, **summary}, ensure_ascii=False, indent=2))
    print(f"详细结果：{output_dir}")
    return 0 if summary["failed_cases"] == 0 else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"评测未完成：{exc}", file=sys.stderr)
        raise
