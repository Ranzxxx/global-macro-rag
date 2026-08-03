import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen


@dataclass
class ReportMetadata:
    """与原始 PDF 一起保存的可追溯元数据。"""

    institution: str
    report_series: str
    title: str
    report_version: str
    published_on: str
    source_url: str
    downloaded_at: str
    content_sha256: str


# 世界银行官方 GEP 2026 年 1 月完整 PDF。
SOURCE_URL = (
    "https://thedocs.worldbank.org/en/doc/"
    "7ce50b5aa95bef66048680bba9926ec8-0050012026/"
    "original/GEP-Jan-2026.pdf"
)

RAW_DIRECTORY = Path("data/raw")
PDF_PATH = RAW_DIRECTORY / "world-bank-gep-2026-01.pdf"
METADATA_PATH = RAW_DIRECTORY / "world-bank-gep-2026-01.metadata.json"


def calculate_sha256(file_path: Path) -> str:
    """分块计算哈希，避免将完整 PDF 一次读入内存。"""
    hasher = hashlib.sha256()

    with file_path.open("rb") as file:
        while chunk := file.read(1024 * 1024):
            hasher.update(chunk)

    return hasher.hexdigest()


def download_report() -> None:
    """下载官方 PDF，并保存版本、来源和内容哈希。"""
    RAW_DIRECTORY.mkdir(parents=True, exist_ok=True)

    request = Request(
        SOURCE_URL,
        headers={"User-Agent": "GlobalMacroResearchAssistant/0.1"},
    )

    print(f"开始下载：{SOURCE_URL}")

    with urlopen(request, timeout=120) as response:
        if response.status != 200:
            raise RuntimeError(f"下载失败，HTTP 状态码：{response.status}")

        with PDF_PATH.open("wb") as output_file:
            while chunk := response.read(1024 * 1024):
                output_file.write(chunk)

    file_hash = calculate_sha256(PDF_PATH)

    metadata = ReportMetadata(
        institution="World Bank",
        report_series="Global Economic Prospects",
        title="Global Economic Prospects -- January 2026",
        report_version="2026-01",
        published_on="2026-01-13",
        source_url=SOURCE_URL,
        downloaded_at=datetime.now(timezone.utc).isoformat(),
        content_sha256=file_hash,
    )

    METADATA_PATH.write_text(
        json.dumps(asdict(metadata), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"PDF 已保存：{PDF_PATH}")
    print(f"元数据已保存：{METADATA_PATH}")
    print(f"SHA-256：{file_hash}")


if __name__ == "__main__":
    download_report()