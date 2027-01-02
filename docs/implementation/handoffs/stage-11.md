# Stage 11 · Payments and accounting

Gate is PASS for manual accounting and matching.

Deterministic tests reconciled balanced journal entries, partial bank collections, fees, full credits, refunds, duplicate and mismatched statement lines, period locks and conflicting sandbox notifications. See the [payment states](../../architecture/payment-state-machine.md), [provider matrix](../../integrations/provider-matrix.csv) and [test event protocol](../../architecture/webhook-contract.md). No live provider or outbound webhook is configured.

## Implemented or recorded

Checkout and returns post balanced immutable sales, tax and cash/receivable journals. Trial balance and period locks are available. Signed local sandbox events enforce amounts, expiry and terminal state while preserving real invoice payment state.

Provider IDs are unique across sandbox events. Confirmed handover moves cash out of refund payable. Unpaid returns reduce receivables. Costed purchases accrue goods received but not invoiced.

## Current revision

The integration panel shows disabled providers, fee and approval dependencies, the current local state, successful sync time and owner reauthorization. Only the local messaging sandbox can be configured. The payment simulator still cannot collect funds.

The [local invoice comparison](../../../integrations/README.md) validates merchant report dates, references, refunds and currency against a manually mapped file. Discrepancies are review items only. Six destination labels share a format. Native schema mapping and partner sandbox acceptance remain open.

Migration 0011 adds append-only bank postings. Verified collections and refunds on receivable sales use a tenant reference and request key. [Posting rules](../../architecture/accounting-posting-rules.md) cover fees, overpayment rejection, refund liability, all-time reports and read-only reconciliation.

## Remaining work

Live gateway, IRP and bank access, external refunds, supplier invoice matching, full period statements, automated settlement feeds, approved live webhook deployments and ERP adapters remain. Manual recording cannot move funds.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.

## Billing and reporting update

The [posting rules](../../architecture/accounting-posting-rules.md) cover manual partial chargebacks, linked debit notes and single credit reversals. Books by date displays accrual statements and cash movements with billing and stock controls. This evidence covers local seller records. Partner settlement feeds, tax filing, opening balances and reviewed statutory reporting are outstanding.

## Lifecycle subscriptions

The [optional event relay](../../../integrations/event_relay/README.md) uses a private database per merchant. Operator keys provision read-only topic accounts. The SDK acknowledges owner events after durable reception. The local factory disables callback delivery. Run the synthetic harness with `PYTHONPATH=services/api .venv/bin/pytest -q tests/test_event_relay.py`. Independent review, authorization of each external recipient and deployment of a managed delivery worker remain open.
