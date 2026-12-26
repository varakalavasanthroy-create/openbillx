# Stage 07 · CRM and loyalty

Gate is PARTIAL.

## Implemented or recorded

Customers, restricted contact display, purpose-specific consent, points earning/redemption/reversal and local campaign previews are implemented.

Customer activity uses the latest qualifying invoice date, net spend and frequency. Refunds reduce spend, and fully returned invoices do not count. The calculation follows store grants.

## Current revision

Owners and managers with access to all stores can set an earliest preview time and a campaign-wide recipient cap. A preview rechecks the latest consent for each customer and deduplicates recipients across runs. Starting a preview is manual. No sender is enabled.

## Earlier work

Campaign audiences use purchase recency, frequency and net spend. Previewing a receipt requires separate receipt-delivery permission. The API checks the latest grant before generating a local preview. Withdrawal leaves the QR route usable. Live sends remain disabled.

## Remaining work

Contact merge review, omnichannel inbox, provider callbacks, live dispatch, coupons, tiers, referrals and gift-card accounting remain. All live channels need credentials and authorization.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
