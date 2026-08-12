# Data Sources and Redistribution Boundary

本文档记录当前 19 份报告的来源、版本、哈希和公开仓库边界。它不是法律意见，也不是第三方机构许可的替代品。

## 统一边界

- 所有报告均从机构官方域名或官方出版平台获取；
- GitHub 只追踪 metadata、评测 manifest、下载脚本和哈希，不追踪 PDF；
- PDF、逐页 JSONL、chunk、embedding、数据库备份和评测原始结果只保存在本地或由使用者重新生成；
- 本仓库没有确认这些报告正文可以按 MIT License 再分发，因此不把报告正文、PDF 或派生全文数据作为项目开源内容；
- 使用者重新下载时必须遵守来源网站的访问、版权和再分发条款，并通过 SHA-256 和入库完整性检查；
- MIT License 仅适用于项目作者拥有版权的代码和项目文档。

官方条款入口也必须单独查看：IMF eLibrary 提供 [Rights and Permissions](https://www.elibrary.imf.org/page/53)，OECD 提供 [Terms and Conditions](https://www.oecd.org/en/about/terms-conditions.html)，World Bank Group 提供 [Terms and Conditions](https://www.worldbank.org/ext/en/legal/terms-conditions)。这些页面说明公开可访问不等于可以把完整报告或派生全文重新发布；如果需要超出允许范围的使用，应向相应机构申请许可。BIS 报告页面的具体版权和使用条件也应以该报告页面及 BIS 官方说明为准。

## 当前语料清单

以下 URL 来自 `data/raw/*.metadata.json`；`content_sha256` 和 chunk 数来自当前语料快照 `macro-corpus-2026-08-12-v0-2-stage-1`。

`ingestion/download_selected_reports_2026.py` 已与初始 IMF eLibrary URL 对齐；v0.2.0 新增的 AI / 新能源汽车资料由 `ingestion/download_v0_2_reports.py` 从其官方 PDF URL 下载。重新下载不会因为脚本默认来源不同而改变这些报告的 provenance 记录。

| 机构 | 报告系列 | 版本 | 官方来源 | SHA-256 前 12 位 | chunks |
| --- | --- | --- | --- | --- | ---: |
| BIS | BIS Quarterly Review | 2026-06 | [BIS PDF](https://www.bis.org/publ/qtrpdf/r_qt2606.pdf) | `dfcfd923c736` | 110 |
| IMF | Global Financial Stability Report | 2026-04 | [IMF eLibrary PDF](https://www.elibrary.imf.org/downloadpdf/display/book/9798229035910/9798229035910.pdf) | `7b2cd827da93` | 352 |
| IMF | World Economic Outlook | 2026-04 | [IMF eLibrary PDF](https://www.elibrary.imf.org/downloadpdf/display/book/9798229042758/9798229042758.pdf) | `683c2e3c8962` | 738 |
| IMF | World Economic Outlook Update | 2026-07 | [IMF eLibrary PDF](https://www.elibrary.imf.org/downloadpdf/display/book/9798229047999/9798229047999.pdf) | `9d63a61fdeb6` | 55 |
| OECD | Economic Outlook | 2026-06 | [OECD PDF](https://www.oecd.org/content/dam/oecd/en/publications/reports/2026/06/oecd-economic-outlook-volume-2026-issue-1_8be0dba6/2d1956f0-en.pdf) | `2abb06218955` | 935 |
| OECD | Economic Outlook Interim Report | 2026-03 | [OECD PDF](https://www.oecd.org/content/dam/oecd/en/publications/reports/2026/03/oecd-economic-outlook-interim-report-march-2026_254a8d56/d4623013-en.pdf) | `120d19d7919b` | 83 |
| World Bank | Commodity Markets Outlook | 2026-04 | [World Bank PDF](https://thedocs.worldbank.org/en/doc/f3138644a1e8e2bb631399ae11d6c408-0050012026/original/CMO-April-2026.pdf) | `b46a88660b21` | 271 |
| World Bank | Global Economic Prospects | 2026-01 | [World Bank PDF](https://thedocs.worldbank.org/en/doc/7ce50b5aa95bef66048680bba9926ec8-0050012026/original/GEP-Jan-2026.pdf) | `b3b724c3a299` | 727 |
| World Bank | Global Economic Prospects | 2026-06 | [World Bank PDF](https://thedocs.worldbank.org/en/doc/2b672b3b0415d6b66c45b66579db4ef5-0050012026/original/GEP-Jun-2026.pdf) | `26b979eb197c` | 791 |

### v0.2.0 新增 AI / 新能源汽车资料

| 主题 | 机构 | 报告系列 | 版本 | 官方来源 | SHA-256 前 12 位 | chunks |
| --- | --- | --- | --- | --- | --- | ---: |
| AI | BIS | BIS Annual Economic Report | 2024 Chapter III | [BIS PDF](https://www.bis.org/publ/arpdf/ar2024e3.pdf) | `301e2ff4a018` | 135 |
| AI | OECD | OECD Artificial Intelligence Papers | No. 29 (2024) | [OECD PDF](https://www.oecd.org/content/dam/oecd/en/publications/reports/2024/11/miracle-or-myth-assessing-the-macroeconomic-productivity-gains-from-artificial-intelligence_fde2a597/b524a072-en.pdf) | `e2bc37e1b85b` | 194 |
| AI | OECD | OECD Artificial Intelligence Papers | No. 41 (2025) | [OECD PDF](https://www.oecd.org/content/dam/oecd/en/publications/reports/2025/06/macroeconomic-productivity-gains-from-artificial-intelligence-in-g7-economies_dcf91c3e/a5319ab5-en.pdf) | `ae374b6af8a5` | 140 |
| AI | OECD | OECD Artificial Intelligence Papers | No. 51 (2025) | [OECD PDF](https://www.oecd.org/content/dam/oecd/en/publications/reports/2025/12/ai-and-the-global-productivity-divide_f47026c5/c315ea90-en.pdf) | `de586e79714d` | 129 |
| AI | World Bank | Digital Progress and Trends Report | 2025 | [World Bank PDF](https://documents1.worldbank.org/curated/en/099112525160593874/pdf/P505350-d12bf50c-2e65-4863-822b-8fb9e69bda4b.pdf) | `13932011b1fc` | 109 |
| 新能源汽车 | IEA | Global EV Outlook | 2025 | [IEA PDF](https://iea.blob.core.windows.net/assets/7ea38b60-3033-42a6-9589-71134f4229f4/GlobalEVOutlook2025.pdf) | `7522f23a3844` | 472 |
| 新能源汽车 | IEA | World Energy Outlook Special Report | 2024 | [IEA PDF](https://iea.blob.core.windows.net/assets/cb39c1bf-d2b3-446d-8c35-aae6b1f3a4a0/BatteriesandSecureEnergyTransitions.pdf) | `04c824a8f086` | 470 |
| 新能源汽车 | IEA | EV Battery Supply Chain Sustainability | 2024 | [IEA PDF](https://iea.blob.core.windows.net/assets/e75c9a13-3753-4677-933f-c7f9ae38cfdb/EVBatterySupplyChainSustainability.pdf) | `92440a6d1227` | 64 |
| 新能源汽车 | IEA | Global Supply Chains of EV Batteries | 2022 | [IEA PDF](https://iea.blob.core.windows.net/assets/4eb8c252-76b1-4710-8f5e-867e751c8dda/GlobalSupplyChainsofEVBatteries.pdf) | `544605fb3916` | 150 |
| 新能源汽车 | IEA | Global Critical Minerals Outlook | 2025 | [IEA PDF](https://iea.blob.core.windows.net/assets/ef5e9b70-3374-4caa-ba9d-19c72253bfc4/GlobalCriticalMineralsOutlook2025.pdf) | `278acd84c144` | 626 |

v0.2.0 新资料中，IEA 和 OECD 的报告页面标注了 CC BY 4.0，World Bank 的资料标注 CC BY 3.0 IGO；这些许可仍不改变本仓库“不分发 PDF、派生全文或 embedding”的默认边界。BIS 的章节资料继续按照其页面条款处理。快照只证明当前本地语料与哈希一致，不证明第三方内容可以公开再分发。

总计：19 份报告、6551 个 chunk、6551 个 embedding。

## 重新准备语料

```powershell
conda activate global-macro-rag
python -m ingestion.download_gep_january_2026
python -m ingestion.download_gep_june_2026
python -m ingestion.download_selected_reports_2026
python scripts/verify_corpus_ingestion.py --repeat 2
```

如果官方 URL、报告版本或访问条款发生变化，应重新下载、重新计算哈希并更新评测快照；不能只修改 metadata 中的哈希来绕过校验。
