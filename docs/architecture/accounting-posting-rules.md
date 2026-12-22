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
