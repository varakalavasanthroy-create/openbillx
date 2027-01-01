# Stage 07 · CRM and loyalty

Gate is PARTIAL.

## Implemented or recorded

Customers, restricted contact display, purpose-specific consent, points earning/redemption/reversal and local campaign previews are implemented.

Customer activity uses the latest qualifying invoice date, net spend and frequency. Refunds reduce spend, and fully returned invoices do not count. The calculation follows store grants.

## Current revision

The [operator guide](../../ops/customer-engagement.md) covers customer search, duplicate review, import, export and assigned support conversations. Test campaigns freeze the audience and budget before scheduling. The worker rechecks grants and channel blocks, limits frequency and records attempts. Coupons are customer, product and store specific. Checkout and returns apply versioned rules alongside the stock and accounting transactions.

Owners and managers with access to all stores can set an earliest preview time and a campaign-wide recipient cap. A preview rechecks the latest consent for each customer and deduplicates recipients across runs. Starting a preview is manual. No sender is enabled.

## Earlier work

Campaign audiences use purchase recency, frequency and net spend. Previewing a receipt requires separate receipt-delivery permission. The API checks the latest grant before generating a local preview. Withdrawal leaves the QR route usable. Live sends remain disabled.

## Remaining work

Verify provider callbacks, rate limits, remote receipts and approved templates in a provider sandbox. The isolated merchant credit rehearsal exercises liability entries and simultaneous use. Gift cards and referrals still need approved ledger integration, accounting review and abuse controls. No real dispatch is enabled.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
