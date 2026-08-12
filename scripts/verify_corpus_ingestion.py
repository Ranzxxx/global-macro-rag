"""验证当前 19 份宏观报告的本地输入、批量入库和幂等状态。"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ingestion.document_contract import (  # noqa: E402
    DocumentMetadata,
    load_metadata,
    validate_pdf_file,
    verify_metadata_hash,
)
from ingestion.document_paths import DocumentPaths  # noqa: E402
from ingestion.postgres_repository import (  # noqa: E402
    DatabaseSettings,
    connect,
)
from ingestion.run_pdf_ingestion import run_pdf_ingestion  # noqa: E402


DEFAULT_MANIFEST = ROOT / "tests" / "evaluation" / "data" / "corpus_manifest.json"
EXPECTED_REPORT_COUNT = 19


@dataclass(frozen=True)
class ReportSpec:
    """一份报告在本地文件、manifest 和数据库中的验证身份。"""

    document_key: str
    metadata: DocumentMetadata
    expected: dict[str, Any]


def _identity(payload: dict[str, Any]) -> tuple[str, str, str]:
    return (
        payload["institution"],
        payload["report_series"],
        payload["report_version"],
    )


def load_report_specs(manifest_path: Path) -> list[ReportSpec]:
    """校验当前 19 份本地 PDF、metadata、哈希和 manifest 是否一一对应。"""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_reports = {
        _identity(report): report for report in manifest["reports"]
    }
    metadata_paths = sorted((ROOT / "data" / "raw").glob("*.metadata.json"))

    specs: list[ReportSpec] = []
    actual_identities: set[tuple[str, str, str]] = set()
    for metadata_path in metadata_paths:
        document_key = metadata_path.name.removesuffix(".metadata.json")
        paths = DocumentPaths.for_document(document_key)
        metadata = load_metadata(metadata_path)
        actual_sha256 = validate_pdf_file(paths.pdf_path)
        verify_metadata_hash(metadata, actual_sha256)

        identity = (
            metadata.institution,
            metadata.report_series,
            metadata.report_version,
        )
        if identity in actual_identities:
            raise RuntimeError(f"本地语料存在重复报告身份：{identity}")
        actual_identities.add(identity)

        expected = expected_reports.get(identity)
        if expected is None:
            raise RuntimeError(f"manifest 未登记本地报告：{identity}")
        if expected["content_sha256"] != actual_sha256:
            raise RuntimeError(f"manifest 哈希与本地 PDF 不一致：{document_key}")

        specs.append(
            ReportSpec(
                document_key=document_key,
                metadata=metadata,
                expected=expected,
            )
        )

    if actual_identities != set(expected_reports):
        missing = sorted(set(expected_reports) - actual_identities)
        extra = sorted(actual_identities - set(expected_reports))
        raise RuntimeError(f"本地语料与 manifest 数量或身份不一致：missing={missing}, extra={extra}")

    if len(expected_reports) != EXPECTED_REPORT_COUNT:
        raise RuntimeError(
            "manifest 报告数量不符合当前语料契约："
            f"expected={EXPECTED_REPORT_COUNT}, actual={len(expected_reports)}"
        )
    if len(specs) != EXPECTED_REPORT_COUNT:
        raise RuntimeError(
            f"当前批量验证要求 {EXPECTED_REPORT_COUNT} 份报告，实际发现 {len(specs)} 份。"
        )

    return sorted(specs, key=lambda spec: _identity(spec.expected))


def read_database_snapshot(
    connection: psycopg.Connection,
) -> list[dict[str, Any]]:
    """读取数据库中的报告身份、哈希、chunk 和 embedding 数量。"""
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
        return [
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


def verify_database_snapshot(
    connection: psycopg.Connection,
    specs: list[ReportSpec],
) -> None:
    """确保数据库与当前 19 份报告快照完全一致。"""
    actual = read_database_snapshot(connection)
    expected = sorted(
        [spec.expected for spec in specs],
        key=lambda report: _identity(report),
    )
    if actual != expected:
        raise RuntimeError(
            "数据库语料快照不一致："
            f"expected={json.dumps(expected, ensure_ascii=False)} "
            f"actual={json.dumps(actual, ensure_ascii=False)}"
        )


def verify_latest_ingestion_runs(
    connection: psycopg.Connection,
    specs: list[ReportSpec],
) -> None:
    """确保每份报告最近一次入库任务都以 succeeded 或 skipped 结束。"""
    with connection.cursor() as cursor:
        for spec in specs:
            cursor.execute(
                """
                SELECT status, stage, document_id, finished_at, details
                FROM ingestion_runs
                WHERE source_url = %s
                ORDER BY id DESC
                LIMIT 1;
                """,
                (spec.metadata.source_url,),
            )
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError(
                    f"报告没有 ingestion_runs 记录：{spec.document_key}"
                )
            if row[0] not in {"succeeded", "skipped"} or row[1] not in {
                "succeeded",
                "skipped",
            }:
                raise RuntimeError(
                    f"报告最近一次入库未完成：{spec.document_key}, status={row[0]}, stage={row[1]}"
                )
            if row[2] is None or row[3] is None or not isinstance(row[4], dict):
                raise RuntimeError(
                    f"报告最近一次入库缺少完成审计信息：{spec.document_key}"
                )

            details = row[4]
            expected_details = {
                "document_key": spec.document_key,
                "pdf_sha256": spec.expected["content_sha256"],
                "chunk_count": spec.expected["chunk_count"],
                "embedded_chunk_count": spec.expected["embedded_chunk_count"],
            }
            if any(details.get(key) != value for key, value in expected_details.items()):
                raise RuntimeError(
                    f"报告最近一次入库审计摘要不一致：{spec.document_key}, "
                    f"expected={expected_details}, actual={details}"
                )


def run_batch(specs: list[ReportSpec], batch_size: int, repeat: int) -> None:
    """按固定顺序执行批量入库，并重复运行以验证幂等跳过。"""
    for round_number in range(1, repeat + 1):
        print(f"开始第 {round_number}/{repeat} 轮批量入库")
        for index, spec in enumerate(specs, start=1):
            result = run_pdf_ingestion(
                document_key=spec.document_key,
                batch_size=batch_size,
            )
            if result.status not in {"succeeded", "skipped"}:
                raise RuntimeError(
                    f"批量入库未完成：{spec.document_key}, status={result.status}"
                )
            print(
                f"[{index}/{len(specs)}] {spec.document_key} "
                f"status={result.status} chunks={result.chunk_count} "
                f"embeddings={result.embedded_chunk_count}",
                flush=True,
            )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument(
        "--repeat",
        type=int,
        default=2,
        help="批量入库重复次数；默认 2 次用于验证幂等跳过。",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="只校验本地输入和数据库快照，不执行入库。",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.batch_size < 1:
        raise ValueError("--batch-size 必须大于 0。")
    if args.repeat < 1:
        raise ValueError("--repeat 必须大于 0。")

    os.chdir(ROOT)
    specs = load_report_specs(args.manifest.resolve())
    print(f"本地 {EXPECTED_REPORT_COUNT} 份报告输入验证通过：{len(specs)} 份")

    if not args.check_only:
        run_batch(specs, batch_size=args.batch_size, repeat=args.repeat)

    settings = DatabaseSettings()
    with connect(settings) as connection:
        verify_database_snapshot(connection, specs)
        verify_latest_ingestion_runs(connection, specs)

    print(
        f"数据库 {EXPECTED_REPORT_COUNT} 份报告快照、chunk、embedding 和 ingestion_runs 验证通过。"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"批量入库验证失败：{exc}", file=sys.stderr)
        raise
