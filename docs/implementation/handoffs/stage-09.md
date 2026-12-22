# Stage 09 · Android and iOS

Gate is PARTIAL.

## Implemented or recorded

Two Flutter apps share an authenticated API client, secure token store, merchant catalog/cart and persistent provisional-sale SQLite queue. Consumer app supports wallet listing, token claim and deletion requests. Shared client/outbox tests and signed-out widget tests are included.

Flutter labels distinguish inclusive products. CI builds debug APKs and macOS 26 simulator apps, with bounded retries for transient Android dependency downloads.

## Remaining work

Full mobile feature parity, scanner/camera, printer, deep-link verification, notifications, locale coverage, airplane-mode device tests and production native signing remain. iOS builds require macOS/Xcode and authorized signing. Native artifact outcomes are recorded in acceptance-report.md.

## Reproduction and evidence

See the [acceptance report](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
