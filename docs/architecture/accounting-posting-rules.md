# Accrual and reconciliation rules

Amounts are integer INR paise. Within one transaction the authenticated actor and tenant are locked before applying financial writes. Posted journals and bank entries are immutable. The general ledger and invoice payment status are separate from sandbox events. Bank records are staff attestations. No provider transaction is initiated or independently verified.

| Event | Debit | Credit |
|---|---|---|
| Cash or unpaid invoice | Cash or receivables | Tax-exclusive sales and GST payable |
| Collection | Net bank deposit and processing fees | Gross receivable |
| Return | Original sales and GST reversals | Unpaid receivable first, then refund payable |
| Confirmed bank refund | Refund payable | Bank |
| Confirmed cash handover | Refund payable | Cash |
| Costed receipt | Inventory | Goods received, pending supplier invoice |
| Costed sale | Cost of goods sold | Inventory |
| Sellable costed return | Inventory | Cost of goods sold |

For a ₹118.01 receivable, record a ₹30 collection with a ₹1 fee and another ₹40 collection. The outstanding balance is ₹48.01. A full return clears that receivable and accrues ₹70 payable. After a confirmed ₹70 bank refund the net bank movement is −₹1. The original fee remains an expense. A second refund or duplicate bank reference must be rejected.

Use a tenant-unique statement reference and stable idempotency key for each transfer. Replaying identical details by the same actor returns the original entry, even after a period lock. A changed request conflicts. An overdue or cancelled transfer must never be entered as received. A mistaken posting currently requires manual accounting review. There is no general bank adjustment or chargeback interface.

The statements endpoint reports all-time activity. Untracked item costs are unknown, and stock adjustments appear separately. The residual compares recognized assets, liabilities, operating result and stock adjustments. A zero residual proves only this arithmetic. It does not certify the books or establish complete inventory valuation. External refund entries settle at invoice level. The return event retains its original bank credit classification.

## Proposed chart and period control

The current functional currency is INR. Separate assets (cash, bank, receivables and inventory), liabilities (GST payable, refund payable, supplier payables and goods received pending invoice), sales income, processing fees, cost of sales and opening equity. The test ledger begins at zero. Never add unrelated currencies together. Each posting balances in integer paise and retains its unique source. Discounts reduce taxable sales before tax calculation. Keep the original tax snapshot when allocating partial returns. An accounting correction should reverse and replace with separate authorized documents in an open period. Do not alter a locked source.

Before migration from a real business, obtain signed opening counts, bank and cash confirmations, supplier balances, receivable aging and tax statements. The proposed opening journal debits each asset, credits each liability and posts the difference to opening equity. Reconcile to the previous closing balance sheet. Proposed supplier billing debits goods received pending invoice and eligible input tax and credits accounts payable. Payment debits the payable and credits bank. Keep disputed differences in review. Opening balance import, supplier invoicing, general corrections, full statutory reports and professional review remain outstanding. These are accounting design rules and must not be represented as posted transactions.
