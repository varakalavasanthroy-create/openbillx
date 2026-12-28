# Stage 08 · Consumer wallet

Gate is PARTIAL.

## Implemented or recorded

Issuer receipt claim, manual receipt entry, notes, warranty dates, budgets, equal splits, export, explicit sharing and revocation are available through web and/or API. Image uploads queue OCR review.

Wallet edits preserve omitted fields. Return and warranty deadlines, notes and category can be edited together. Budgets account for issuer returns.

## Current revision

[Items, returns and warranties](../../user/guide.md) keeps personal lines, proof and tags separate from the issuer. A documented warranty needs an attachment. Completion stops the return alert while preserving separate warranty coverage. User-confirmed renewals retain the calendar anchor across short months. The SQL worker publishes owner-only in-app alerts. Read acknowledgements can be retried. No payment is initiated.

[Wallet filters](../../user/guide.md) include purchase date, amount, category, merchant and claimed item text. The server rejects cross-currency amount comparisons. Splits allocate residuals, tax and included tips and flag stale totals after refunds. Owner-entered settlement records have no provider verification.

The private wallet supports in-app deadline reminders with IANA time zones and split histories with integer allocation. A refund blocks new settlement confirmations until review. Account exports include reminders, plans and corrections. There is no money transfer.

## Earlier work

Owners can search claimed items, invoice numbers and dates. Confirmation of a reviewed scan creates one wallet record, retains provenance and rejects conflicting repeats. Sharing gives the recipient a restricted summary.

## Remaining work

Shared group allocation, richer budget exports, offline mobile wallet startup, verified rewards and full privacy request fulfillment remain. Delivery is limited to the in-app inbox.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
