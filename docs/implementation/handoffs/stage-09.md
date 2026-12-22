# Stage 09 · Android and iOS

Gate is PARTIAL.

## Implemented or recorded

Two Flutter apps share an authenticated API client, secure token store, merchant catalog/cart and persistent provisional-sale SQLite queue. Consumer app supports wallet listing, token claim and deletion requests. Shared client/outbox tests and signed-out widget tests are included.

Flutter labels distinguish inclusive products. CI builds debug APKs and macOS 26 simulator apps, with bounded retries for transient Android dependency downloads.

## Current revision

The Flutter client sends quoted prices and uses integer minor units for inclusive and exclusive previews. The merchant selects a store. Offline sales retain user and tenant scope. A lost session clears credentials. The consumer view supports search and deadlines. See the [build guide](../../mobile/build.md).

## Remaining work

Full mobile workflows, scanner and camera, printers, verified deep links, push, translations, airplane-mode device tests and production signing remain. Native build results are separate from physical device acceptance.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
