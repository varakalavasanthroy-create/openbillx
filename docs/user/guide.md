# Using OpenBillX

## Store access

Register with a business name to create a merchant workspace. Owners can add a branch in Settings. In **Staff and store access**, enter a new staff email, choose a role and select each permitted store. Give the single-use invitation code privately to the intended recipient. The recipient registers with that email and code within 24 hours and leaves the business field blank. This onboarding path requires a new account.

To change access, select stores for a staff member and save. Clearing every store suspends merchant access. It does not delete the account. Staff with a subset of stores can see only assigned invoices and stock. Transfers require both branches. Tenant-wide accounting, audit and campaign dispatch require every store. The product catalog, suppliers and customer directory remain shared.

After upgrading an existing multi-store workspace, assign each staff member before their next shift. Single-store staff retain that store. Old browser caches cannot detect a revocation offline. The server checks grants again at sync.

## Prices and stock

Add a product, enter a unit price and set the GST rate. Check **Price includes GST** for a gross price. Otherwise tax is added after any discount. With an inclusive price of ₹118 at 18%, the line contains ₹100 taxable value and ₹18 tax. This calculation does not determine statutory eligibility.

Choose **Track average cost per store** at product creation for perpetual costing. Enter unit cost on opening stock and purchase orders. Receipts accrue goods received but not invoiced. Sales recognize cost of goods sold at the current branch average. Transfers carry the dispatched cost to the receiving store. A sellable return restores the amount allocated to the original sale. A damaged return leaves stock unchanged.

Existing products have unknown cost. The Inventory page excludes them from the costed total and counts them separately. Do not treat the total as a full balance sheet. Enter a costed adjustment when no average exists. Review adjustment balances and receipt accruals with the accountant.

## Checkout and receipts

Select a store, add items and confirm quantities, totals and cash received. Only server acceptance issues an invoice. Open its private QR receipt or download the PDF. Replacing a link invalidates the previous link. Consumers can sign in and claim a receipt once.

Enable offline checkout on a trusted device while online. The catalog lasts up to 24 hours. Re-enable after the upgrade if an older unencrypted catalog was removed. A provisional sale remains pending until sync. Reconnect in the same browser profile and review rejected sales. Do not repeat the sale while its status is uncertain. Signing out discards pending sales after confirmation.

## Returns and cash handover

In Invoices use **Returns and payouts** for selected quantities. Restock only sellable goods. **Refund** returns the full invoice and restores every item. If the sale was unpaid the return reduces receivables. For a cash sale the amount becomes payable.

1. Open **Returns and payouts** and check the amount owed. Enter a till reference and choose **Start cash payout**.
2. Hand the specified amount to the customer. Enter the payout slip reference and check the cash handover box.
3. Choose **Confirm cash paid** once. The ledger clears the liability and credits cash. If a response is interrupted, reopen the history before acting.

Older returns show a review message because cash was credited immediately by earlier builds. Verify till records manually before any further action. The app records staff confirmation and does not send money.

## Customers and wallet

Managers can see the latest purchase date, purchase count and net spend across permitted stores. Fully returned invoices are excluded. Consent is purpose-specific. Campaigns create local previews only.

In My wallet, claim a receipt or enter a personal purchase. Use **Edit dates and notes** to set a return deadline, warranty date, category and notes. Budgets group spending by category, month and currency after returns. Settings provides an export and a deletion request. Fulfillment and scheduled reminders remain open.
