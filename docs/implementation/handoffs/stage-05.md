# Stage 05 · Billing and receipts

Gate is PARTIAL.

## Implemented or recorded

Exact tax-exclusive INR billing supports fractional quantities, explicit tax basis points, immutable snapshots, idempotent checkout, concurrent stock protection, full/item-level refunds, QR/PDF receipt links and buyer GSTIN correction requests. Web offline sales remain provisional until server acceptance.

Migration 0009 defaults old products to tax-exclusive pricing. New products may include tax. Mixed sales and discounted returns have an exact money test. Browser sales and catalogs are encrypted locally.

## Current revision

New queued lines carry the price, tax rate and inclusion flag for server comparison. The two-register test interrupts the first acknowledgement. The review queue can reject a GSTIN request or escalate it without modifying the invoice. Receipt labels support four languages and 58 or 80 mm print layouts.

## Remaining work

Effective-dated tax rules, cess, reverse charge, full statutory particulars, correction documents, printer tests, Indic shaping and conflict resolution UI remain. IRP access and qualified tax review are required for statutory use.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
