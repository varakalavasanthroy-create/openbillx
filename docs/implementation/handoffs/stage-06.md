# Stage 06 · Merchant and inventory

Gate is PARTIAL.

## Implemented or recorded

Web catalog, stock adjustment, low-stock view, invoice register and all-time sales summary are implemented. APIs cover suppliers, purchase receipt and immediate store transfers.

## Remaining work

Purchasing UI, partial receiving, stocktakes, dispatch/receive transfer lifecycle, batch/serial/expiry, inventory valuation, date-filtered analytics, shifts, settings breadth and admin workflows remain.

## Reproduction and evidence

Run the relevant commands in README.md and inspect docs/quality. API test XML files record individual pass, failure and skip outcomes. Browser-results.json records the web walkthrough. Mobile logs and build outcomes appear in docs/quality/mobile. Source claims are bounded by docs/research/evidence.csv. No live external provider or production deployment has been verified.

Database changes are versioned through Alembic. Take a consistent database and document-store backup before upgrading. Rollback uses an isolated restored copy, validated before cutover. The next stage retains every unresolved requirement in traceability.csv.
