# OpenBillX developer build acceptance

The [draft PR](https://github.com/varakalavasanthroy-create/openbillx/pull/4) addresses the audit failure and several billing, permissions and recovery gaps. All 14 stages have [remaining requirements](blockers.md). The tracker distinguishes 36 tested behaviors from 141 broader requirements still in progress. It does not measure a percentage of product completion.

## Local evidence for application revision d722127

The workspace used Python 3.12.14, Node 24.22.3, Chromium, SQLite and a disposable PostgreSQL 17 container. The tests used synthetic data. The web app was built with Next.js and served against FastAPI. The schema upgraded through Alembic 0009.

| Check | Outcome | Evidence |
|---|---|---|
| SQLite | 39 passed, 2 PostgreSQL cases skipped | [API results](../quality/api-tests.xml) |
| PostgreSQL | 40 passed, SQLite restore skipped | [Database results](../quality/postgres-tests.xml) |
| Chromium | 3 passed | [Browser results](../quality/browser-results.json) |
| Dependency audit | No known findings in the Python lock or npm audit | [Python audit](../quality/python-audit.json) and [npm audit](../quality/npm-audit.json) |
| Static Python scan | 8 low severity findings | [Review](../security/findings.csv) |
| Build and lint | Production Next.js build with TypeScript, API schema generation and Ruff passed | [Reproduction commands](../../README.md) |

The suites share cases across databases. The PostgreSQL checks include restricted-role checkout, RLS, competing sales and concurrent receipt claims. Browser checks cover encrypted offline reload, receipt claim, a cashier invitation and revocation, costed checkout, cash payout confirmation and overview accessibility. The API test client emits an HTTP transport deprecation warning.

The original [API job](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51169329838/job/158034782515) reported CVE-2026-137940. The replacement removes Pillow and its PDF dependency path. Tests check PNG and JPEG OCR, truncated images and PDF retrieval. The audit covers reported package advisories. Redistribution of native libraries still needs a license review.

## Upgrade notes

Take a [database and document backup](../ops/backup-restore.md). Migration 0007 adds staff store assignments and append-only payment and refund history. Assign existing multi-store staff explicitly. Historical cash credits must be checked against till records. New payouts require separate initiation and cash handover. Unpaid sales reduce receivables. Sandbox events never move money. Migration 0008 enables optional cost tracking for new products. Migration 0009 keeps existing prices tax-exclusive.

Costed stock uses a moving average by store. The tests reconcile receipt accrual, cost of goods sold, two partial returns and a transfer. Quantity-only products have unknown cost. The app does not match supplier invoices, settle provider payments or certify statutory GST treatment.

The SQLite recovery test compares invoice, refund, stock, journal, refund-event and private document records after copying them to a new directory. It checks image bytes, rejects corruption and refuses overwrite. A hosted PostgreSQL disaster recovery exercise is still required.

## Hosted and external evidence

GitHub runs the [Checks](https://github.com/varakalavasanthroy-create/openbillx/actions/workflows/ci.yml) and [debug artifact builds](https://github.com/varakalavasanthroy-create/openbillx/actions/workflows/build-artifacts.yml). Use the run for the revision under review. A prior merchant simulator build and container check passed on macOS 26 and Linux respectively. Maven Central returned HTTP 429 during a consumer Android dependency download. The workflow now retries transient network errors.

No live provider, production deployment, signing, store submission, physical device, printer, or professional tax review is established by these checks. The earlier 40-request synthetic benchmark remains historical and gives no production capacity guarantee.
