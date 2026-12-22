# Source verification

The original Gemini report is preserved byte-for-byte. Its SHA-256 and table counts appear in provenance.json. All 68 numbered competitor records and the benchmark have individual assessments. Primary-source samples cover receipt links, offline POS, messaging APIs, a consumer finance wallet and an ERP ledger. Evidence.csv records their actual claim boundaries and observation date. Product pricing, uptime, complete limitations, customer complaints, developer identities and most app-store claims remain unverified.

The component table contains 105 rows. The model table contains 21 grouped rows, while the report claims 25 models. The tools table contains four category rows that claim 46 tools. The dataset table contains 15 rows. Grouped entries require expansion and individual license verification before selection. No candidate models or external datasets were downloaded or bundled. The implemented OCR sample is generated synthetically.

Billbox returned no readable page content through the research tool. The official CBIC Rule 46 page was inaccessible through that tool. These observations establish verification gaps. They provide no evidence that the underlying products or legal requirements are absent.

## Reproducible indexes

Run `python scripts/research_index.py` from the checkout. [Source lines](source-index.csv) identify headings, table starts and URL occurrences. [Benchmark](benchmark.csv) maps the 29 supplied areas to design targets. The app availability claim is unverified. [Dispositions](dispositions.csv) joins the 69 records to [observations](verification-recovery.csv) by competitor and evidence ID. The requirement is a design response, with scope and evidence in [traceability](../requirements/traceability.csv). No price, customer opinion, closure or missing feature is implied by these links. The grouped Crater and InvoiceShelf row requires separate maintenance checks.

For five example chains, follow evidence E001–E005 in [evidence](evidence.csv) to the receipt link, offline checkout, marketing, wallet and immutable ledger requirements, then follow their named tests. These test OpenBillX only. Report gaps are hypotheses addressed in [acceptance examples](../requirements/gap-matrix.csv).
