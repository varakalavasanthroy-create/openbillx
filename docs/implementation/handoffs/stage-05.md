# Stage 05 · Billing and receipts

Gate is PARTIAL.

## Implemented or recorded

Exact tax-exclusive INR billing supports fractional quantities, explicit tax basis points, immutable snapshots, idempotent checkout, concurrent stock protection, full/item-level refunds, QR/PDF receipt links and buyer GSTIN correction requests. Web offline sales remain provisional until server acceptance.

## Remaining work

Effective-dated tax rules, inclusive tax, cess/reverse charge, complete statutory invoice fields, correction-document issuance, 58/80 mm layouts, Indic PDF shaping and IRP integration remain. Legal applicability requires review. Offline reload and conflict editing require additional UI work.

## Reproduction and evidence

Run the relevant commands in README.md and inspect docs/quality. API test XML files record individual pass, failure and skip outcomes. Browser-results.json records the web walkthrough. Mobile logs and build outcomes appear in docs/quality/mobile. Source claims are bounded by docs/research/evidence.csv. No live external provider or production deployment has been verified.

Database changes are versioned through Alembic. Take a consistent database and document-store backup before upgrading. Rollback uses an isolated restored copy, validated before cutover. The next stage retains every unresolved requirement in traceability.csv.
