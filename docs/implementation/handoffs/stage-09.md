# Stage 09 · Android and iOS

Gate is PARTIAL.

## Implemented or recorded

Two Flutter apps share an authenticated API client, secure token store, merchant catalog/cart and persistent provisional-sale SQLite queue. Consumer app supports wallet listing, token claim and deletion requests. Shared client/outbox tests and signed-out widget tests are included.

## Remaining work

Full mobile feature parity, scanner/camera, printer, deep-link verification, notifications, locale coverage, airplane-mode device tests and production native signing remain. iOS builds require macOS/Xcode and authorized signing. Native artifact outcomes are recorded in acceptance-report.md.

## Reproduction and evidence

Run the relevant commands in README.md and inspect docs/quality. API test XML files record individual pass, failure and skip outcomes. Browser-results.json records the web walkthrough. Mobile logs and build outcomes appear in docs/quality/mobile. Source claims are bounded by docs/research/evidence.csv. No live external provider or production deployment has been verified.

Database changes are versioned through Alembic. Take a consistent database and document-store backup before upgrading. Rollback uses an isolated restored copy, validated before cutover. The next stage retains every unresolved requirement in traceability.csv.
