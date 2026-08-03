"""兼容旧命令：将 World Bank GEP 2026-06 写入 PostgreSQL。"""

from __future__ import annotations

import json
from pathlib import Path

from ingestion.postgres_repository import (
    DatabaseSettings,
    connect,
    create_ingestion_run,
    ingest_document_and_chunks,
    load_jsonl,
    update_ingestion_run,
)


# 保留此文件与导入名，避免已有学习命令失效；通用实现位于 postgres_repository。
METADATA_PATH = Path("data/raw/world-bank-gep-2026-06.metadata.json")
CHUNKS_PATH = Path("data/processed/world-bank-gep-2026-06.chunks.jsonl")


def main() -> None:
    """执行一次旧版 GEP 2026-06 摄取，供兼容性验证使用。"""
    if not METADATA_PATH.exists() or not CHUNKS_PATH.exists():
        raise FileNotFoundError(
            "缺少元数据或 chunk 文件，请先完成下载、PDF 解析与切块。"
        )

    settings = DatabaseSettings()
    metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    chunks = load_jsonl(CHUNKS_PATH)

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
            stage="failed",
        )
        raise

    update_ingestion_run(
        settings,
        run_id=run_id,
        status="succeeded",
        document_id=document_id,
        stage="succeeded",
        details={"chunk_count": inserted_count},
    )

    print(f"写入 source_documents.id：{document_id}")
    print(f"成功写入 chunk 数量：{inserted_count}")
    print(f"摄取任务 ID：{run_id}")


if __name__ == "__main__":
    main()
