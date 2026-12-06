# Stage 11 · Payments and accounting

Gate is PARTIAL.

## Implemented or recorded

Checkout and returns post balanced immutable sales, tax and cash/receivable journals. Trial balance and period locks are available. Signed local sandbox events enforce amounts, expiry and terminal state while preserving real invoice payment state.

## Remaining work

Official provider sandbox/live adapters, settlement fees, partial payment allocations, payment refunds, supplier/COGS postings, financial statements, outbound webhooks, scoped API credentials and vendor ERP adapters remain. Merchant gateway and IRP credentials are absent.

## Reproduction and evidence

Run the relevant commands in README.md and inspect docs/quality. API test XML files record individual pass, failure and skip outcomes. Browser-results.json records the web walkthrough. Mobile logs and build outcomes appear in docs/quality/mobile. Source claims are bounded by docs/research/evidence.csv. No live external provider or production deployment has been verified.

Database changes are versioned through Alembic. Take a consistent database and document-store backup before upgrading. Rollback uses an isolated restored copy, validated before cutover. The next stage retains every unresolved requirement in traceability.csv.
