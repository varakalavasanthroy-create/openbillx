# Stage 13 · Security and deployment

Gate is PARTIAL.

## Implemented or recorded

Recorded API suites exercise isolation, replay, concurrency, exact totals and financial immutability. Browser tests cover desktop/phone checkout, offline retry, claim, refund and accounting. Dependency scans, a local benchmark and an isolated SQLite restore drill are provided.

The SQLite recovery test compares ledger, stock, refund and document rows. It rejects corrupt images and existing restore destinations. CI keeps pip-audit enabled and adds three Chromium tests.

## Remaining work

Full OWASP/mobile/container scanning, production load and recovery SLOs, TLS ingress, encrypted offsite backup automation, observability, full RLS/app-role integration and complete production Compose verification remain. Actual production deployment is pending.

## Reproduction and evidence

See the [acceptance report](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
