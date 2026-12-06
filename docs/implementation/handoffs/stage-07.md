# Stage 07 · CRM and loyalty

Gate is PARTIAL.

## Implemented or recorded

Customers, restricted contact display, purpose-specific consent, points earning/redemption/reversal and local campaign previews are implemented.

## Remaining work

RFM segments, merge review, omnichannel inbox, provider callbacks, durable live dispatch, coupons, tiers, referrals, gift-card accounting and promotion UI remain. All live delivery channels require merchant credentials and authorization.

## Reproduction and evidence

Run the relevant commands in README.md and inspect docs/quality. API test XML files record individual pass, failure and skip outcomes. Browser-results.json records the web walkthrough. Mobile logs and build outcomes appear in docs/quality/mobile. Source claims are bounded by docs/research/evidence.csv. No live external provider or production deployment has been verified.

Database changes are versioned through Alembic. Take a consistent database and document-store backup before upgrading. Rollback uses an isolated restored copy, validated before cutover. The next stage retains every unresolved requirement in traceability.csv.
