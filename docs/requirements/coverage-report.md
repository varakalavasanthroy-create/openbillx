# Requirements coverage

The [deployment checks](../release/operations-review.md) record the MFA and recovery aliases, optional scanner, metrics, offline payment contracts, benchmark and notice generation. Private staging passed 47 checks twice and both browser groups on schema 0024 at 07ac8a1. At e0fcba2 all 47 service checks passed before and after restart. Both Chromium groups passed again, covering 17 tests. The [partner trials](../../integrations/provider_trials/README.md) add limited evidence for stages 04, 07, 09 and 11. [Mobile capture](../mobile/capture.md) records the scanner, receipt link, printer simulation and connected client results. The image review still blocks release. Commercial and device approvals remain open.

The [Sprint 2 report](../release/sprint-2.md) records the modular split and migration 0023 receipt checks at a8ceceb. Hosted checks passed. A private staging run exposed a catalog form race. See the [Sprint 3 record](../release/sprint-3.md) for the correction, OCR and local POS tests.

The [Sprint 1 report](../release/sprint-1.md) records hosted verification for migration 0022 and the [security procedure](../ops/sprint-1.md). Independent approval and deployment evidence remain separate.

Compound instructions and individually tested behaviors overlap. These counts do not measure a percentage of the product. See [stage gates](../implementation/status.md) for review decisions and [coverage by source](final-coverage.md) for the evidence trail.

| Stage | Tested behaviors | In progress | Other |
|---|---|---|---|
| [01](../implementation/handoffs/stage-01.md) | 11 | 2 | 0 |
| [02](../implementation/handoffs/stage-02.md) | 5 | 5 | 0 |
| [03](../implementation/handoffs/stage-03.md) | 9 | 0 | 0 |
| [04](../implementation/handoffs/stage-04.md) | 18 | 3 | 0 |
| [05](../implementation/handoffs/stage-05.md) | 15 | 5 | 0 |
| [06](../implementation/handoffs/stage-06.md) | 15 | 0 | 0 |
| [07](../implementation/handoffs/stage-07.md) | 11 | 2 | 0 |
| [08](../implementation/handoffs/stage-08.md) | 16 | 0 | 0 |
| [09](../implementation/handoffs/stage-09.md) | 1 | 9 | 0 |
| [10](../implementation/handoffs/stage-10.md) | 10 | 6 | 0 |
| [11](../implementation/handoffs/stage-11.md) | 10 | 6 | 0 |
| [12](../implementation/handoffs/stage-12.md) | 11 | 4 | 0 |
| [13](../implementation/handoffs/stage-13.md) | 11 | 5 | 0 |
| [14](../implementation/handoffs/stage-14.md) | 10 | 3 | 0 |

See the [deployment evidence](evidence-summary.md) for stage, platform and source counts. Test IDs include [feature checks](../quality/pg-features.xml), [requirement checks](../quality/requirements-tests.xml), [SQLite](../quality/api-tests.xml) and [PostgreSQL](../quality/postgres-tests.xml) reports. The same test may run on both databases.

The [Chromium run](../quality/browser-results.json) recorded 11 expected outcomes, 0 unexpected, 0 flaky and 0 skipped. Browser results apply to the web app only. [Mobile checks](../release/acceptance-report.md) distinguish package tests, native builds and physical device coverage.
