import argparse
import json
from pathlib import Path

from ingestion.load_gep_june_2026_to_postgres import (
    DatabaseSettings,
    create_ingestion_run,
    ingest_document_and_chunks,
    load_jsonl,
    update_ingestion_run,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="将指定版本的世界银行 GEP 写入 PostgreSQL。"
    )
    parser.add_argument(
        "--report-version",
        required=True,
        help="报告版本，例如 2026-01 或 2026-06。",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report_version = args.report_version

    metadata_path = Path(
        f"data/raw/world-bank-gep-{report_version}.metadata.json"
    )
    chunks_path = Path(
        f"data/processed/world-bank-gep-{report_version}.chunks.jsonl"
    )

    if not metadata_path.exists() or not chunks_path.exists():
        raise FileNotFoundError(
            "缺少元数据或 chunk 文件，请先完成下载、解析和切块。"
        )

    settings = DatabaseSettings()
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    chunks = load_jsonl(chunks_path)

    print(f"报告版本：{report_version}")
    print(f"准备写入来源文档：{metadata['title']}")
    print(f"准备写入 chunk 数量：{len(chunks)}")

    run_id = create_ingestion_run(
        settings,
        source_url=metadata["source_url"],
    )

    try:
        document_id, inserted_count = ingest_document_and_chunks(
            settings,
            metadata,
            chunks,
        )
    except Exception as error:
        update_ingestion_run(
            settings,
            run_id=run_id,
            status="failed",
            error_message=str(error)[:2000],
        )
        raise

    update_ingestion_run(
        settings,
        run_id=run_id,
        status="succeeded",
        document_id=document_id,
    )

    print(f"写入 source_documents.id：{document_id}")
    print(f"成功写入 chunk 数量：{inserted_count}")
    print(f"摄取任务 ID：{run_id}")


if __name__ == "__main__":
    main()