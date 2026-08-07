"""下载首批多机构全球宏观报告并保存可追溯元数据。"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class ReportSpec:
    filename: str
    institution: str
    report_series: str
    title: str
    report_version: str
    published_on: str
    source_url: str


REPORTS = (
    ReportSpec(
        filename="imf-weo-2026-04.pdf",
        institution="IMF",
        report_series="World Economic Outlook",
        title="World Economic Outlook -- April 2026",
        report_version="2026-04",
        published_on="2026-04-14",
        source_url=(
            "https://www.elibrary.imf.org/downloadpdf/display/book/"
            "9798229042758/9798229042758.pdf"
        ),
    ),
    ReportSpec(
        filename="imf-weo-update-2026-07.pdf",
        institution="IMF",
        report_series="World Economic Outlook Update",
        title="World Economic Outlook Update -- July 2026",
        report_version="2026-07",
        published_on="2026-07-08",
        source_url=(
            "https://www.elibrary.imf.org/downloadpdf/display/book/"
            "9798229047999/9798229047999.pdf"
        ),
    ),
    ReportSpec(
        filename="oecd-economic-outlook-2026-06.pdf",
        institution="OECD",
        report_series="Economic Outlook",
        title="OECD Economic Outlook -- June 2026",
        report_version="2026-06",
        published_on="2026-06-03",
        source_url=(
            "https://www.oecd.org/content/dam/oecd/en/publications/"
            "reports/2026/06/oecd-economic-outlook-volume-2026-issue-1_"
            "8be0dba6/2d1956f0-en.pdf"
        ),
    ),
    ReportSpec(
        filename="oecd-economic-outlook-interim-2026-03.pdf",
        institution="OECD",
        report_series="Economic Outlook Interim Report",
        title="OECD Economic Outlook -- Interim Report March 2026",
        report_version="2026-03",
        published_on="2026-03-26",
        source_url=(
            "https://www.oecd.org/content/dam/oecd/en/publications/"
            "reports/2026/03/oecd-economic-outlook-interim-report-"
            "march-2026_254a8d56/d4623013-en.pdf"
        ),
    ),
    ReportSpec(
        filename="imf-gfsr-2026-04.pdf",
        institution="IMF",
        report_series="Global Financial Stability Report",
        title="Global Financial Stability Report -- April 2026",
        report_version="2026-04",
        published_on="2026-04-14",
        source_url=(
            "https://www.elibrary.imf.org/downloadpdf/display/book/"
            "9798229035910/9798229035910.pdf"
        ),
    ),
    ReportSpec(
        filename="bis-quarterly-review-2026-06.pdf",
        institution="BIS",
        report_series="BIS Quarterly Review",
        title="BIS Quarterly Review -- June 2026",
        report_version="2026-06",
        published_on="2026-06-15",
        source_url="https://www.bis.org/publ/qtrpdf/r_qt2606.pdf",
    ),
    ReportSpec(
        filename="world-bank-cmo-2026-04.pdf",
        institution="World Bank",
        report_series="Commodity Markets Outlook",
        title="Commodity Markets Outlook -- April 2026",
        report_version="2026-04",
        published_on="2026-04-28",
        source_url=(
            "https://thedocs.worldbank.org/en/doc/"
            "f3138644a1e8e2bb631399ae11d6c408-0050012026/"
            "original/CMO-April-2026.pdf"
        ),
    ),
)

RAW_DIRECTORY = Path("data/raw")


def calculate_sha256(file_path: Path) -> str:
    hasher = hashlib.sha256()
    with file_path.open("rb") as file:
        while chunk := file.read(1024 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


def download_report(spec: ReportSpec, force: bool) -> None:
    pdf_path = RAW_DIRECTORY / spec.filename
    metadata_path = pdf_path.with_suffix(".metadata.json")

    if pdf_path.exists() and metadata_path.exists() and not force:
        print(f"跳过已存在文件：{pdf_path}")
        return

    request = Request(
        spec.source_url,
        headers={"User-Agent": "GlobalMacroResearchAssistant/0.1"},
    )

    print(f"开始下载：{spec.title}")
    print(f"来源：{spec.source_url}")

    with urlopen(request, timeout=180) as response:
        if response.status != 200:
            raise RuntimeError(
                f"下载失败：{spec.title}，HTTP {response.status}"
            )

        with pdf_path.open("wb") as output_file:
            while chunk := response.read(1024 * 1024):
                output_file.write(chunk)

    content_sha256 = calculate_sha256(pdf_path)
    metadata = {
        **asdict(spec),
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "content_sha256": content_sha256,
    }
    metadata_path.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"PDF 已保存：{pdf_path}")
    print(f"元数据已保存：{metadata_path}")
    print(f"SHA-256：{content_sha256}\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--force",
        action="store_true",
        help="覆盖已存在的 PDF 和元数据；默认跳过已有文件。",
    )
    args = parser.parse_args()

    RAW_DIRECTORY.mkdir(parents=True, exist_ok=True)
    for report in REPORTS:
        download_report(report, force=args.force)


if __name__ == "__main__":
    main()
