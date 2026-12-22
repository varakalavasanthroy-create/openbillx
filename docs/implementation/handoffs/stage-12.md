# Stage 12 · Advanced integrations and verticals

Gate is PARTIAL.

## Implemented or recorded

An explicit opt-in canonical JSON file agent has a durable local queue and duplicate fingerprint. Vertical records can be stored through an authenticated API.

The canonical POS adapter is covered by a duplicate import and changed-payload test. Real hardware and partner data remain unverified.

## Current revision

The opt-in [file agent](../../../services/pos-agent/README.md) accepts validated CSV batches and guards queue scope on retry. The kitchen API keeps preparation, cancellation and split previews separate from posted stock and invoicing.

## Remaining work

Cashier and kitchen screens, food-service compliance, pharmacy consent and batch tracking, electronics serials, apparel exchanges, recurring services, offers, signed wallet passes, AA and authorized vendor or printer integrations remain.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
