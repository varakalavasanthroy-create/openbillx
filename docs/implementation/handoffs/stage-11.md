# Stage 11 · Payments and accounting

Gate is PARTIAL.

## Implemented or recorded

Checkout and returns post balanced immutable sales, tax and cash/receivable journals. Trial balance and period locks are available. Signed local sandbox events enforce amounts, expiry and terminal state while preserving real invoice payment state.

Provider IDs are unique across sandbox events. Confirmed handover moves cash out of refund payable. Unpaid returns reduce receivables. Costed purchases accrue goods received but not invoiced.

## Current revision

Migration 0011 adds append-only bank postings. Verified collections and refunds on receivable sales use a tenant reference and request key. [Posting rules](../../architecture/accounting-posting-rules.md) cover fees, overpayment rejection, refund liability, all-time reports and read-only reconciliation.

## Remaining work

Live gateway, IRP and bank access, external refunds, supplier invoice matching, full period statements, automated settlement feeds, outbound webhooks and ERP adapters remain. Manual recording cannot move funds.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
