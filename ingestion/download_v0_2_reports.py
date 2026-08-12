"""下载 v0.2.0 的官方 AI 与新能源汽车宏观研究 PDF。"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from ingestion.document_contract import (
    calculate_sha256,
    load_metadata,
    validate_pdf_file,
    verify_metadata_hash,
)
from ingestion.document_paths import DocumentPaths


@dataclass(frozen=True)
class ReportSpec:
    """一份 v0.2.0 资料的不可变来源身份。"""

    document_key: str
    corpus_topic: str
    institution: str
    report_series: str
    title: str
    report_version: str
    published_on: str
    source_url: str
    landing_url: str
    license_note: str


REPORTS: tuple[ReportSpec, ...] = (
    ReportSpec(
        document_key="ai-oecd-miracle-myth-productivity-2024",
        corpus_topic="artificial-intelligence",
        institution="OECD",
        report_series="OECD Artificial Intelligence Papers",
        title="Miracle or Myth? Assessing the macroeconomic productivity gains from Artificial Intelligence",
        report_version="No. 29 (2024)",
        published_on="2024-11-22",
        source_url=(
            "https://www.oecd.org/content/dam/oecd/en/publications/reports/"
            "2024/11/miracle-or-myth-assessing-the-macroeconomic-productivity-"
            "gains-from-artificial-intelligence_fde2a597/b524a072-en.pdf"
        ),
        landing_url=(
            "https://www.oecd.org/en/publications/miracle-or-myth-assessing-"
            "the-macroeconomic-productivity-gains-from-artificial-intelligence_"
            "b524a072-en.html"
        ),
        license_note="OECD report lists CC BY 4.0; retain the official attribution.",
    ),
    ReportSpec(
        document_key="ai-oecd-macroeconomic-productivity-gains-g7-2025",
        corpus_topic="artificial-intelligence",
        institution="OECD",
        report_series="OECD Artificial Intelligence Papers",
        title="Macroeconomic productivity gains from Artificial Intelligence in G7 economies",
        report_version="No. 41 (2025)",
        published_on="2025-06-30",
        source_url=(
            "https://www.oecd.org/content/dam/oecd/en/publications/reports/"
            "2025/06/macroeconomic-productivity-gains-from-artificial-"
            "intelligence-in-g7-economies_dcf91c3e/a5319ab5-en.pdf"
        ),
        landing_url=(
            "https://www.oecd.org/en/publications/macroeconomic-productivity-"
            "gains-from-artificial-intelligence-in-g7-economies_a5319ab5-en.html"
        ),
        license_note="OECD report lists CC BY 4.0; retain the official attribution.",
    ),
    ReportSpec(
        document_key="ai-oecd-global-productivity-divide-2025",
        corpus_topic="artificial-intelligence",
        institution="OECD",
        report_series="OECD Artificial Intelligence Papers",
        title="AI and the global productivity divide: Fuel for the fast or a lift for the laggards?",
        report_version="No. 51 (2025)",
        published_on="2025-12-08",
        source_url=(
            "https://www.oecd.org/content/dam/oecd/en/publications/reports/"
            "2025/12/ai-and-the-global-productivity-divide_f47026c5/"
            "c315ea90-en.pdf"
        ),
        landing_url=(
            "https://www.oecd.org/en/publications/ai-and-the-global-productivity-"
            "divide_c315ea90-en.html"
        ),
        license_note="OECD report lists CC BY 4.0; retain the official attribution.",
    ),
    ReportSpec(
        document_key="ai-bis-artificial-intelligence-economy-2024",
        corpus_topic="artificial-intelligence",
        institution="BIS",
        report_series="BIS Annual Economic Report",
        title="Artificial intelligence and the economy: implications for central banks",
        report_version="2024 Chapter III",
        published_on="2024-06-25",
        source_url="https://www.bis.org/publ/arpdf/ar2024e3.pdf",
        landing_url="https://www.bis.org/publ/arpdf/ar2024e3.htm",
        license_note=(
            "Official BIS chapter PDF. Check BIS page-specific terms before any "
            "reuse; do not redistribute the PDF."
        ),
    ),
    ReportSpec(
        document_key="ai-world-bank-digital-progress-trends-2025",
        corpus_topic="artificial-intelligence",
        institution="World Bank",
        report_series="Digital Progress and Trends Report",
        title="Digital Progress and Trends Report 2025: Strengthening AI Foundations",
        report_version="2025",
        published_on="2026-01-09",
        source_url=(
            "https://documents1.worldbank.org/curated/en/099112525160593874/"
            "pdf/P505350-d12bf50c-2e65-4863-822b-8fb9e69bda4b.pdf"
        ),
        landing_url="https://www.worldbank.org/en/publication/dptr2025-ai-foundations",
        license_note=(
            "World Bank report lists CC BY 3.0 IGO; retain the official attribution "
            "and do not commit the PDF."
        ),
    ),
    ReportSpec(
        document_key="nev-iea-global-ev-outlook-2025",
        corpus_topic="new-energy-vehicles",
        institution="IEA",
        report_series="Global EV Outlook",
        title="Global EV Outlook 2025: Expanding sales in diverse markets",
        report_version="2025",
        published_on="2025-05-14",
        source_url=(
            "https://iea.blob.core.windows.net/assets/"
            "7ea38b60-3033-42a6-9589-71134f4229f4/GlobalEVOutlook2025.pdf"
        ),
        landing_url="https://www.iea.org/reports/global-ev-outlook-2025",
        license_note="IEA landing page lists CC BY 4.0; retain the official attribution.",
    ),
    ReportSpec(
        document_key="nev-iea-batteries-secure-energy-transitions-2024",
        corpus_topic="new-energy-vehicles",
        institution="IEA",
        report_series="World Energy Outlook Special Report",
        title="Batteries and Secure Energy Transitions",
        report_version="2024",
        published_on="2024-04-25",
        source_url=(
            "https://iea.blob.core.windows.net/assets/"
            "cb39c1bf-d2b3-446d-8c35-aae6b1f3a4a0/"
            "BatteriesandSecureEnergyTransitions.pdf"
        ),
        landing_url="https://www.iea.org/reports/batteries-and-secure-energy-transitions",
        license_note="IEA landing page lists CC BY 4.0; retain the official attribution.",
    ),
    ReportSpec(
        document_key="nev-iea-ev-battery-supply-chain-sustainability-2024",
        corpus_topic="new-energy-vehicles",
        institution="IEA",
        report_series="EV Battery Supply Chain Sustainability",
        title="EV Battery Supply Chain Sustainability: Life cycle impacts and the role of recycling",
        report_version="2024",
        published_on="2024-12-19",
        source_url=(
            "https://iea.blob.core.windows.net/assets/"
            "e75c9a13-3753-4677-933f-c7f9ae38cfdb/"
            "EVBatterySupplyChainSustainability.pdf"
        ),
        landing_url="https://www.iea.org/reports/ev-battery-supply-chain-sustainability",
        license_note="IEA landing page lists CC BY 4.0; retain the official attribution.",
    ),
    ReportSpec(
        document_key="nev-iea-global-supply-chains-ev-batteries-2022",
        corpus_topic="new-energy-vehicles",
        institution="IEA",
        report_series="Global Supply Chains of EV Batteries",
        title="Global Supply Chains of EV Batteries",
        report_version="2022",
        published_on="2022-07-10",
        source_url=(
            "https://iea.blob.core.windows.net/assets/"
            "4eb8c252-76b1-4710-8f5e-867e751c8dda/"
            "GlobalSupplyChainsofEVBatteries.pdf"
        ),
        landing_url="https://www.iea.org/reports/global-supply-chains-of-ev-batteries",
        license_note="IEA landing page lists CC BY 4.0; retain the official attribution.",
    ),
    ReportSpec(
        document_key="nev-iea-global-critical-minerals-outlook-2025",
        corpus_topic="new-energy-vehicles",
        institution="IEA",
        report_series="Global Critical Minerals Outlook",
        title="Global Critical Minerals Outlook 2025",
        report_version="2025",
        published_on="2025-05-21",
        source_url=(
            "https://iea.blob.core.windows.net/assets/"
            "ef5e9b70-3374-4caa-ba9d-19c72253bfc4/"
            "GlobalCriticalMineralsOutlook2025.pdf"
        ),
        landing_url="https://www.iea.org/reports/global-critical-minerals-outlook-2025",
        license_note="IEA landing page lists CC BY 4.0; retain the official attribution.",
    ),
)


def metadata_payload(spec: ReportSpec, content_sha256: str) -> dict[str, str]:
    """构造符合统一入库契约的 metadata，不把本地辅助字段写入数据库。"""
    return {
        "institution": spec.institution,
        "report_series": spec.report_series,
        "title": spec.title,
        "report_version": spec.report_version,
        "published_on": spec.published_on,
        "source_url": spec.source_url,
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "content_sha256": content_sha256,
    }


def _write_json_atomically(target: Path, payload: dict[str, str]) -> None:
    temporary = target.with_name(f"{target.name}.part")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(target)


def _download_pdf_atomically(spec: ReportSpec, target: Path) -> str:
    temporary = target.with_name(f"{target.name}.part")
    request = Request(spec.source_url, headers={"User-Agent": "GlobalMacroResearchAssistant/0.2"})
    try:
        with urlopen(request, timeout=180) as response:
            content_type = response.headers.get_content_type()
            if response.status != 200 or content_type not in {"application/pdf", "application/octet-stream"}:
                raise RuntimeError(
                    f"下载结果不是 PDF：{spec.document_key}, status={response.status}, content_type={content_type}"
                )
            with temporary.open("wb") as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
        content_sha256 = validate_pdf_file(temporary)
        temporary.replace(target)
        return content_sha256
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def prepare_report(spec: ReportSpec, force: bool = False) -> bool:
    """下载或校验一份报告；返回 True 表示本次产生了新文件。"""
    paths = DocumentPaths.for_document(spec.document_key)
    paths.ensure_directories()

    if paths.pdf_path.exists() or paths.metadata_path.exists():
        if not paths.pdf_path.exists() or not paths.metadata_path.exists():
            raise FileExistsError(
                f"发现不完整的本地报告对：{paths.pdf_path} / {paths.metadata_path}。请先人工检查。"
            )
        current_hash = validate_pdf_file(paths.pdf_path)
        metadata = load_metadata(paths.metadata_path)
        verify_metadata_hash(metadata, current_hash)
        if not force:
            print(f"跳过已校验资料：{spec.document_key}")
            return False
        raise FileExistsError(
            f"拒绝覆盖已存在资料：{spec.document_key}。请使用新的 document_key 保留 provenance。"
        )

    print(f"下载：{spec.document_key} <- {spec.source_url}", flush=True)
    content_sha256 = _download_pdf_atomically(spec, paths.pdf_path)
    _write_json_atomically(paths.metadata_path, metadata_payload(spec, content_sha256))
    print(f"已校验 SHA-256：{content_sha256}", flush=True)
    return True


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--document-id",
        action="append",
        dest="document_ids",
        help="只下载指定 document_key；可重复传入。默认下载全部 10 份。",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    requested = set(args.document_ids or ())
    selected = tuple(spec for spec in REPORTS if not requested or spec.document_key in requested)
    unknown = requested - {spec.document_key for spec in REPORTS}
    if unknown:
        raise ValueError(f"未知 document_id：{sorted(unknown)}")
    if not selected:
        raise ValueError("没有选中的报告。")

    for spec in selected:
        prepare_report(spec)


if __name__ == "__main__":
    main()
