# Recording a payment

An invoice and payment have independent histories. A cash sale posts a cash debit at checkout. A sale marked `external_pending` opens a receivable. Displaying a link, recording a promise or receiving a test notification never authorizes a bank posting.

| Operation | State after the operation | Guard |
|---|---|---|
| Create a receivable invoice | pending | The customer owes the full total. |
| Record part of the bank transfer | partial | An owner or accountant with all-store access confirms receipt. Gross amount cannot exceed the outstanding receivable. |
| Collect the remaining balance | recorded | Gross receipts equal invoice total less credits. Processing fees reduce the bank debit separately. |
| Credit an unpaid item | pending, partial or closed | Offset any outstanding receivable first. |
| Return more than remains unpaid | refund_due | The difference is a liability until a bank refund is confirmed. |
| Confirm the bank refund | refund_due, recorded or closed | The payment may cover only the outstanding liability. A full credit with no remaining collections closes the account. |
| Start a cash refund | initiated | The credit has already posted a liability. Cash has yet to leave the till. |
| Confirm a cash handover | settled | The amount must match the payout. A second handover cannot post again. |

Outstanding means gross invoice amount less return credits and net confirmed collections. Net collections here means received principal less refunded principal. Fees stay separate. Statement comparison never changes the state. Period locks block new entries, while replaying an existing matching request returns its original result. A mistaken manual posting requires operator review. See [posting rules](accounting-posting-rules.md), [test notifications](webhook-contract.md) and [provider status](../integrations/provider-matrix.csv).

## Payment boundaries and identifiers

| Record | Owner, identity and policy |
|---|---|
| Intent | Merchant, invoice, request key, currency and expected amount. The simulator creates one local intent per merchant request key. A repeated key for a different invoice is a conflict. |
| Attempt | One provider interaction against an intent, with its own opaque attempt ID, creation time and result. Future provider retries must preserve the original attempt identity after an ambiguous timeout and query status before a new attempt. |
| External transaction | Bind a confirmed provider transaction to exactly one merchant account, provider and reference. In manual mode a bank reference is unique within the merchant and links to one invoice. |
| Tender allocation | Link invoice, amount and tender type. Cash posts at checkout. Each confirmed bank collection reduces the outstanding external balance. Splitting a personal expense creates no tender. |
| Settlement | Record gross, fee, currency, signed net, effective date, statement reference and evidence. Require the matched bank credit to reconcile with gross less fees. |
| Refund | A credit reverses eligible line amounts. The resulting payable remains independent of a confirmed bank transfer or cash handover. A repeated handover cannot create another cash credit. |
| Reconciliation | Compare one currency and unique statement reference at a time. Distinguish exact matches, duplicates, unmatched and disputed amounts. The current comparison returns a report without automatically posting discrepancies. |
| Webhook event | Hash the provider event ID for deduplication and retain the validated payload hash, payment reference and outcome. The local signed simulator cannot change real settlement state. |

Use integer paise and INR at the current boundary. Reject mixed currencies and amounts beyond the open liability or receivable. Keep secrets outside ordinary transaction records. Do not accept card numbers, security codes, UPI PINs or banking passwords. No custody, pooling or forwarding of funds is authorized. External attempts, signed provider callbacks and settlement feeds require a separately approved adapter and reconciliation tests. The [simulator](webhook-contract.md) exercises a local protocol only.
