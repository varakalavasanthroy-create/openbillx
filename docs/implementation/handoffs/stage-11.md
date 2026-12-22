# Stage 11 · Payments and accounting

Gate is PARTIAL.

## Implemented or recorded

Checkout and returns post balanced immutable sales, tax and cash/receivable journals. Trial balance and period locks are available. Signed local sandbox events enforce amounts, expiry and terminal state while preserving real invoice payment state.

Provider IDs are unique across sandbox events. Confirmed handover moves cash out of refund payable. Unpaid returns reduce receivables. Costed purchases accrue goods received but not invoiced.

## Remaining work

Gateway and IRP credentials, external refunds, payment allocations, settlement fees, supplier invoice matching, reconciliation, financial statements, outbound webhooks and ERP adapters remain.

## Reproduction and evidence

See the [acceptance report](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
