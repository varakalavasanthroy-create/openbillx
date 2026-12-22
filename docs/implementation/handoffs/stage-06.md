# Stage 06 · Merchant and inventory

Gate is PARTIAL.

## Implemented or recorded

Web catalog, stock adjustment, low-stock view, invoice register and all-time sales summary are implemented. APIs cover suppliers, purchase receipt and immediate store transfers.

Migration 0008 adds optional per-store moving average valuation for new items. Purchase receipts, COGS, transfer and restock tests reconcile value. The web app supports purchase approval, partial receipt, stocktake and dispatch.

## Current revision

[Catalog import](../../architecture/import-schema.md) reports row errors and commits a validated batch atomically with a replay key. Store and date filters on the sales summary reject inaccessible stores and inverted intervals.

## Remaining work

Legacy cost conversion, purchase invoice matching, batch, serial and expiry tracking, shifts, advanced reporting and broader administration remain.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
