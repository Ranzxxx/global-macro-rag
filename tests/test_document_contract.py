import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from ingestion.document_contract import (
    load_metadata,
    validate_pdf_file,
    verify_metadata_hash,
)
from ingestion.document_paths import DocumentPaths, validate_document_id


def _write_metadata(path: Path, content_sha256: str) -> None:
    path.write_text(
        json.dumps(
            {
                "institution": "Test Institute",
                "report_series": "Test Series",
                "title": "Test Report",
                "report_version": "2026-01",
                "published_on": "2026-01-01",
                "source_url": "https://example.test/report.pdf",
                "downloaded_at": datetime.now(timezone.utc).isoformat(),
                "content_sha256": content_sha256,
            }
        ),
        encoding="utf-8",
    )


def test_document_paths_are_determined_by_document_id() -> None:
    paths = DocumentPaths.for_document("imf-weo-2026-04")

    assert paths.pdf_path == Path("data/raw/imf-weo-2026-04.pdf")
    assert paths.chunks_path == Path(
        "data/processed/imf-weo-2026-04.chunks.jsonl"
    )
    assert validate_document_id(" IMF-WEO-2026-04 ") == "imf-weo-2026-04"


def test_metadata_hash_must_match_actual_pdf(tmp_path: Path) -> None:
    pdf_path = tmp_path / "report.pdf"
    pdf_content = b"%PDF-1.7\nminimal-contract-test"
    pdf_path.write_bytes(pdf_content)
    metadata_path = tmp_path / "report.metadata.json"
    _write_metadata(
        metadata_path,
        hashlib.sha256(pdf_content).hexdigest(),
    )

    metadata = load_metadata(metadata_path)
    actual_hash = validate_pdf_file(pdf_path)
    verify_metadata_hash(metadata, actual_hash)

    pdf_path.write_bytes(b"%PDF-1.7\ntampered")
    with pytest.raises(ValueError, match="不一致"):
        verify_metadata_hash(metadata, validate_pdf_file(pdf_path))
