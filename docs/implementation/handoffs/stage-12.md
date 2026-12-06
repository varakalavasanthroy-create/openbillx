# Stage 12 · Advanced integrations and verticals

Gate is PARTIAL.

## Implemented or recorded

An explicit opt-in canonical JSON file agent has a durable local queue and duplicate fingerprint. Vertical records can be stored through an authenticated API.

## Remaining work

Restaurant KOT/splits, pharmacy batch/refill consent, electronics serial workflows, apparel exchanges, service recurrence, sponsored offers, signed wallet passes, AA interfaces and authorized OS/vendor/printer integration remain. Generic vertical records are scaffolding.

## Reproduction and evidence

Run the relevant commands in README.md and inspect docs/quality. API test XML files record individual pass, failure and skip outcomes. Browser-results.json records the web walkthrough. Mobile logs and build outcomes appear in docs/quality/mobile. Source claims are bounded by docs/research/evidence.csv. No live external provider or production deployment has been verified.

Database changes are versioned through Alembic. Take a consistent database and document-store backup before upgrading. Rollback uses an isolated restored copy, validated before cutover. The next stage retains every unresolved requirement in traceability.csv.
