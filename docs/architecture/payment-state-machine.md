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
