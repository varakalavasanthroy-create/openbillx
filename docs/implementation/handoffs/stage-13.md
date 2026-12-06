# Stage 13 · Security and deployment

Gate is PARTIAL.

## Implemented or recorded

Recorded API suites exercise isolation, replay, concurrency, exact totals and financial immutability. Browser tests cover desktop/phone checkout, offline retry, claim, refund and accounting. Dependency scans, a local benchmark and an isolated SQLite restore drill are provided.

## Remaining work

Full OWASP/mobile/container scanning, production load and recovery SLOs, TLS ingress, encrypted offsite backup automation, observability, full RLS/app-role integration and complete production Compose verification remain. Actual production deployment is pending.

## Reproduction and evidence

Run the relevant commands in README.md and inspect docs/quality. API test XML files record individual pass, failure and skip outcomes. Browser-results.json records the web walkthrough. Mobile logs and build outcomes appear in docs/quality/mobile. Source claims are bounded by docs/research/evidence.csv. No live external provider or production deployment has been verified.

Database changes are versioned through Alembic. Take a consistent database and document-store backup before upgrading. Rollback uses an isolated restored copy, validated before cutover. The next stage retains every unresolved requirement in traceability.csv.
