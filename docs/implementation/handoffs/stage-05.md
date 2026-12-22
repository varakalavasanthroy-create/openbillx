# Stage 05 · Billing and receipts

Gate is PARTIAL.

## Implemented or recorded

Exact tax-exclusive INR billing supports fractional quantities, explicit tax basis points, immutable snapshots, idempotent checkout, concurrent stock protection, full/item-level refunds, QR/PDF receipt links and buyer GSTIN correction requests. Web offline sales remain provisional until server acceptance.

Migration 0009 defaults old products to tax-exclusive pricing. New products may include tax. Mixed sales and discounted returns have an exact money test. Browser sales and catalogs are encrypted locally.

## Remaining work

Effective-dated rules, cess, reverse charge, statutory invoice particulars, correction documents, thermal printing, Indic shaping, IRP integration and offline conflict resolution remain. Tax treatment needs qualified review.

## Reproduction and evidence

See the [acceptance report](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
