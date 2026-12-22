# Source verification

The original Gemini report is preserved byte-for-byte. Its SHA-256 and table counts appear in provenance.json. All 68 numbered competitor records and the benchmark have individual assessments. Primary-source samples cover receipt links, offline POS, messaging APIs, a consumer finance wallet and an ERP ledger. Evidence.csv records their actual claim boundaries and observation date. Product pricing, uptime, complete limitations, customer complaints, developer identities and most app-store claims remain unverified.

The component table contains 105 rows. The model table contains 21 grouped rows, while the report claims 25 models. The tools table contains four category rows that claim 46 tools. The dataset table contains 15 rows. Grouped entries require expansion and individual license verification before selection. No candidate models or external datasets were downloaded or bundled. The implemented OCR sample is generated synthetically.

Billbox returned no readable page content through the research tool. The official CBIC Rule 46 page was inaccessible through that tool. These observations establish verification gaps. They provide no evidence that the underlying products or legal requirements are absent.

## Reproducible indexes

Run `python scripts/research_index.py` from the checkout. [Source lines](source-index.csv) identify headings, table starts and URL occurrences. [Benchmark](benchmark.csv) maps the 29 supplied areas to design targets. The app availability claim is unverified. [Dispositions](dispositions.csv) joins the 69 records to [observations](verification-recovery.csv) by competitor and evidence ID. The requirement is a design response, with scope and evidence in [traceability](../requirements/traceability.csv). No price, customer opinion, closure or missing feature is implied by these links. The grouped Crater and InvoiceShelf row requires separate maintenance checks.

For five example chains, follow evidence E001–E005 in [evidence](evidence.csv) to the receipt link, offline checkout, marketing, wallet and immutable ledger requirements, then follow their named tests. These test OpenBillX only. Report gaps are hypotheses addressed in [acceptance examples](../requirements/gap-matrix.csv).

## Scope of the review

[Profiles](profiles.csv) separate the original market, lifecycle, price, licensing, interface and product fields from dated observations. The [96 retrieval records](verification-recovery-sources.json) preserve original source IDs. Availability and customer experience were never independently tested. The [observation log](verification-recovery.csv) records one unresolved identity and one limited retrieval. The other 67 entries include narrow evidence such as pricing pages, store listings and a historical partner statement. None establishes all claims for a product. See each assessment for its next validation task.

The benchmark keeps the original mapping from the earlier review alongside the current design target. Seven areas have an HTTP or metadata observation. The remaining areas depend on the supplied report, including Android and iOS availability. Grouping competitors under the same OpenBillX requirement avoids duplicating features. A lesson from uncertain maintenance informs a risk decision. It has no bearing on whether the product is currently active. Unrelated lending, crypto, card issuing and banking products are outside the core. Bank data access is restricted to the separate partner workstream.

Reproduce with `python3 scripts/research_index.py`, `python3 scripts/report_coverage.py`, `.venv/bin/python scripts/validate_traceability.py` and `python3 scripts/check_docs.py`.
