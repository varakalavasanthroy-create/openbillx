# Stage 06 · Merchant and inventory

Gate is PARTIAL.

## Implemented or recorded

Web catalog, stock adjustment, low-stock view, invoice register and all-time sales summary are implemented. APIs cover suppliers, purchase receipt and immediate store transfers.

Migration 0008 adds optional per-store moving average valuation for new items. Purchase receipts, COGS, transfer and restock tests reconcile value. The web app supports purchase approval, partial receipt, stocktake and dispatch.

## Remaining work

Legacy cost conversion, supplier invoice matching, batch and serial tracking, expiry, date filters, shifts and broader administration remain.

## Reproduction and evidence

See the [acceptance report](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
