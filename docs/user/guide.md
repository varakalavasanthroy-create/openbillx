# Using OpenBillX

## Store access

Register with a business name to create a merchant workspace. Owners can add a branch in Settings. In **Staff and store access**, enter a new staff email, choose a role and select each permitted store. Give the single-use invitation code privately to the intended recipient. The recipient registers with that email and code within 24 hours and leaves the business field blank. This onboarding path requires a new account.

To change access, select stores for a staff member and save. Clearing every store suspends merchant access. It does not delete the account. Staff with a subset of stores can see only assigned invoices and stock. Transfers require both branches. Tenant-wide accounting, audit and campaign dispatch require every store. The product catalog, suppliers and customer directory remain shared.

After upgrading an existing multi-store workspace, assign each staff member before their next shift. Single-store staff retain that store. Old browser caches cannot detect a revocation offline. The server checks grants again at sync.

## Prices and stock

Add a product, enter a unit price and set the GST rate. Check **Price includes GST** for a gross price. Otherwise tax is added after any discount. With an inclusive price of ₹118 at 18%, the line contains ₹100 taxable value and ₹18 tax. This calculation does not determine statutory eligibility.

Choose **Track average cost per store** at product creation for perpetual costing. Enter unit cost on opening stock and purchase orders. Receipts accrue goods received but not invoiced. Sales recognize cost of goods sold at the current branch average. Transfers carry the dispatched cost to the receiving store. A sellable return restores the amount allocated to the original sale. A damaged return leaves stock unchanged.

Existing products have unknown cost. The Inventory page excludes them from the costed total and counts them separately. Do not treat the total as a full balance sheet. Enter a costed adjustment when no average exists. Review adjustment balances and receipt accruals with the accountant.

In **Inventory**, select the store and expand **Review product balances and movements**. Search for a product by name or SKU. The total covers the entire store even when you filter the list. **Uncosted** means that no carrying value is recorded. Select **Movements** to see the newest quantity and value changes in India time. Use **Older movements** to continue or **Refresh store operations** to reload the latest balances.

## Compare sales

In **Overview**, use **Filter sales by date or store**, then open **Compare issued sales**. Choose issue date, store or SKU. Select a group to inspect the matching invoice numbers and amounts. Gross sales include tax and unpaid invoices. Use **Net sales** to include later returns.

To limit the comparison to a product, enter its exact code and choose **Apply SKU**. Clear the code and apply again to include every product. **Export all matching lines** downloads the current results across every page in paise. It checks access again. Keep the file private. Narrow the dates or select a store if the report exceeds 10,000 lines.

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

In My wallet, claim a receipt or enter a personal purchase. Use **Edit dates and notes** to set a return deadline, warranty date, category and notes. Budgets group spending by category, month and currency after returns. Settings provides an export and a deletion request. In-app reminders require opt-in. A deletion request needs follow-up by the operator.

## Repeatable demo

1. Use the [seeded shop](../../README.md) and add a synthetic customer under **Customers**. Pick that customer in Checkout and sell one tea pack. The invoice total is ₹189 and the purchase earns one point. Check stock and sales on Overview.
2. Open the private link in a second browser profile signed in as a consumer. Save the receipt, search for tea, and add a warranty date and a category. Create a matching monthly budget. Return the item as the merchant, then check net spend, points, the budget and the refund payable. Confirm the cash handover separately.
3. Enable offline checkout before disconnecting. Save a provisional sale, reconnect and retry. Review the original invoice register before replacing any uncertain transaction. If a quotation was rejected because tax or price changed, verify nothing posted, obtain the buyer’s agreement and re-enter at the current price.
4. For a separate bank example select **Unpaid · collect later**. An owner or accountant with all stores can record a confirmed transfer in Accounting. Enter the gross amount, fee and statement reference. Compare the net deposit with **Check a statement entry**. The check only reads existing entries. Never enter a bank password, account number, PIN or card number.
5. For a simulated gateway run `.venv/bin/pytest tests/test_payments.py -k sandbox`. This uses a synthetic local secret and verifies that a simulated capture leaves the invoice pending. It contacts no bank.

## Reports, campaigns and private scans

On Overview, use **Filter sales by date or store**. The first three totals use invoice issue dates including later returns. Recent sales and the selected store’s stock do not change with that date filter. The customer directory excludes fully returned purchases. A customer with no qualifying purchase is in the no-purchase segment. More than 90 days since the last purchase takes precedence over high value (at least ₹1,000 lifetime net spend), followed by regular (two or more purchases) and new (one). These are local product defaults. Campaign previews recalculate membership and check the latest marketing grant. Receipt delivery is a separate purpose.

Run the OCR worker, upload an image in My wallet and choose **Refresh OCR jobs**. Check the text, correct the amount and enter the store and date. Confirm the details once. Subsequent retries with the same values return the same private record. A failed extraction can be entered manually. Search results show up to 100 receipts. A share discloses the merchant, purchase date, amount, currency and deadlines. Private notes remain with the owner.

The receipt language selector changes key browser labels. The PDF remains separate. Select the matching paper size in the printer driver, disable browser headers and footers, and inspect the print preview. No physical printer has been certified. A GSTIN submission goes to the merchant’s Accounting review queue. A decision records review only. It cannot issue a corrected tax document.

## Sign-in and business access

Open Settings to configure a time-based authenticator. Verify the current password, copy the setup key to your authenticator and enter its six-digit code within ten minutes. Save the eight single-use backup codes separately. Sign-in requires a fresh code or one unused backup code. If you lose your password, use the independently saved recovery key on the sign-in page. Creating a replacement invalidates the previous key. A reset still requires your second factor when enabled. Password resets end all sessions.

To accept a second merchant invitation, sign in to the matching email and choose Settings → Join another business. Select the business before choosing a store. Finish the current cart before switching. On mobile, synchronize every provisional queue before clearing local data at sign-out.

## Campaign controls and kitchen tickets

In Campaigns, set an optional local start time and a maximum number of recipients. Pause to block further previews. Resume and run the preview manually after the scheduled time. Each run checks current marketing consent and counts earlier previews toward the cap. No message leaves the workspace.

In Checkout, add items, expand Table tickets and split checks, enter the table name and send the cart. Refresh tickets, preview guest shares and advance the ticket through preparing, ready and served. Cancellation closes an open ticket. Final billing is separate. Check the cart before issuing the invoice.

## Reminders, splits and reviewed scans

Open My wallet. Edit a receipt to save return or warranty dates, then choose the reminder lead time. The deadline list follows the saved time zone and updates when you edit the date or return to the page. Remove a reminder to opt out. The worker publishes a private in-app alert at 9 am in your chosen time zone on the reminder day. Look in **Renewals and alerts** when you open the app. Use **Mark as read** to clear an alert. There is no email, phone or push delivery.

Open **Items, returns and warranties** on a receipt to add personal tags and proof documents. Issuer lines are read-only. For a manual purchase, enter items whose amounts add up to the purchase. A completed return date stops its return reminder. It does not credit a payment. Attach a warranty to an item, enter its source, end date, contact and claim status, and set an optional reminder. Keep uncertain details marked as such. A documented warranty requires a proof. The account export includes these details.

Add a subscription only when you know the merchant, amount, currency and next date. Confirm the details to schedule a reminder. Advance one period after checking the renewal, or stop tracking it. January 31 advances to the last day in February and then March 31 on a monthly schedule. These actions only update your own record. Contact the provider separately to change or cancel a contract.

Choose Split this expense and enter names separated by commas. Leave weights empty for equal shares, or enter whole numbers such as 1, 2 for one-third and two-thirds. A settlement records your own confirmation. Reopen it for a correction. A refund flags the old plan and blocks new confirmations. Reopen settled shares and review the net total before making a new plan. The account export includes earlier plans and corrections. The ledger cannot transfer funds.

Upload a JPEG, PNG or one unencrypted PDF page up to 5 MiB. Keep the original. The app saves a rendered image without the original metadata. A second upload of the same bytes returns the existing scan. Check possible matches yourself. Inspect extracted text, line suggestions and warnings against your receipt. Deleting a proof withdraws access immediately and queues file removal. A purchase already confirmed remains in your wallet. Re-enter the total from the original even if the suggested amount looks plausible. A confirmed import saves a personal record.

## Role walkthroughs

Start with the [staging exercise](staging-demo.md). Compare the [dashboard](../images/tea-dashboard.png) and [buyer receipt](../images/tea-receipt.png) for a separate ₹189 example. The invoice number and total should agree. Personal notes belong only to the consumer.

### Staff, campaigns and loyalty

An owner assigns stores in Settings. To remove access for a departing cashier, clear all store assignments, sign out the device and confirm its next request is refused. Reconcile any queued sales with the original cashier before revoking access. Never switch to another person's login to clear a queue. There is no global administrator dashboard.

Owners and managers with all stores can use Customers to preview frequent visitors. Select purchase count, at least two, over 30 days. Choose preview to inspect the sample or save the definition to refresh later. A match alone gives no marketing permission. Record a purpose-specific grant before a campaign preview. A withdrawal, daily cap or disallowed time can suppress an entry. Pausing a campaign stops further previews. No real message is sent.

For loyalty, select the customer before checkout. A ₹250 eligible invoice earns two points under the current whole-hundreds rule. Recheck the balance after a return. If a redemption fails, check the current account, available balance and earlier transaction before retrying. Expiry, gift cards and tiers are outside this preview.

### Mobile and offline recovery

Use the merchant app for the assigned store and the consumer app for personal receipts. Check the configured test origin before signing in. Keep a provisional cart on the same device until its authenticated operator sees a server invoice. If the connection drops during submission, refresh and retry the original item. Never create a second payment merely because a receipt is missing. Review a stale quotation with the buyer. Reconcile outstanding work before uninstalling or clearing app storage. Do not use these debug or simulator packages with real data.

### Accounting and exceptions

The owner or accountant compares bank deposits and fees with actual records in Accounting. With a synthetic ₹100 outstanding sale and ₹30 gross collection including a ₹1 fee, record the ₹30 collection and ₹1 fee once. Expect ₹29 in bank and ₹70 still due. Investigate a duplicate statement match before making another entry. The simulator cannot settle a real invoice. Reconcile cash refunds with the person handing over the cash and consult the [posting rules](../architecture/accounting-posting-rules.md) before locking a period.

### Accessibility and language

Use Tab and Shift+Tab to move between labeled fields, Enter to submit and a screen reader to check status text. Review the item table, units and tax lines before issuing. Increase text size on a narrow screen and verify all amounts remain visible. If focus gets stuck or a currency symbol is missing, stop before confirmation and report the device and language with a synthetic example. The interface is primarily English. Hindi, Tamil and Telugu OCR suggestions need manual review. Verify every date, number and currency. Complete translated screens and printer fonts remain unverified.

## Reviewing purchases and estimates

In Wallet, use the merchant, invoice or item text, dates, category and source to find a purchase. Select a single currency before comparing amounts. Download a portable copy from the purchase. For splits, enter relative weights and any tip already included. The app allocates leftover minor units and reconciles the assigned amount against the purchase. Issuer tax takes priority. Unknown tax stays unknown. Manual settlement marks record what you entered. They do not transfer money or verify a payment. Review again after a return.

Owners and managers can open **Review a sales or demand estimate** on the overview for one store. Select a single product for quantities. The review compares the previous week, seven-day average and weekday smoothing on up to 28 rolling historical predictions. It uses up to 84 completed India calendar days from issued sales, excludes returns and today's transactions and treats gaps after the first sale as zeros. At least 42 days, 14 selling days and recent activity are required. The range uses the 90th percentile of past absolute errors. Closures, stockouts and festivals can make it unreliable. The planning override is temporary and never orders stock.

See [module controls](../ops/modules.md) for tenant settings and [mobile receipt access](../mobile/wallet-sync.md) for device limitations.

## Customer profiles and rewards

In Customers, search by name, contact or tag. Select a result to review purchases, add a staff note or open a conversation. A shared phone or email is a prompt to check the records. Saving your decision keeps both histories intact. Record marketing choices separately from receipt delivery. Closing a confirmation changes nothing.

To test a campaign, the owner configures Local messaging under Integrations and authorizes the sandbox. In Campaigns, save the message, check its text and recipient limit, then freeze the audience. The calendar shows the estimate and remaining work. Only the owner can schedule, pause or cancel. A recorded delivery is a local test result.

For rewards, the owner verifies the customer at the counter and issues a one-time code. The customer enters it under My wallet. There they can check points and coupons, change permissions, block a channel, download their data and remove a link. Removal withdraws both permissions. The merchant retains accounting and loyalty records. See [the operating rules](../ops/customer-engagement.md) for expiry and refunds.

## Categorize and export expenses

1. In Budgets, open **Automatic categories**. Set a merchant name, currency and category for future receipts. The match ignores case and repeated spaces. A category supplied with the receipt takes priority. Removing a rule keeps previous assignments.
2. In My wallet, expand **Allocate or share** on a receipt. Assign every item once, enter percentages totaling 100, or enter positive amounts adding up to the net total in minor units. For example, a 50% split of 101 minor units assigns 51 to the first category and 50 to the second. Use **Use receipt category** to remove the allocation.
3. After a return or a change to allocated items, review the split. Until corrected, the current net amount counts once in the original category. A fully refunded receipt contributes zero. These categories affect budgets, separately from recording who owes money.
4. Under **Spending by category**, choose a purchase month and three-letter currency. Select **Show spending** to see the category table and bars. **Download monthly CSV** includes the receipt reference, purchase date, merchant, currency, category, amount in minor units, allocation method and review flag. Each allocation gets a row. Keep downloads private. No conversion or mixed-currency total is calculated.

## Invite someone to a private group

Under **Budgets → Private groups**, enter a group name, nickname and the recipient's account email. Give them the one-time code through a private channel. The app sends no email. The invitation expires in 24 hours and works only with the matching account. Accepting it shares no purchases. Members cannot browse one another's wallets.

In **My wallet → Allocate or share**, choose one active recipient and the fields to copy. Sharing the purchase amount includes the currency. The saved snapshot stays unchanged until you replace or withdraw it. Private notes, attachments and the issuer link are excluded. Review **Shared by you** to revoke a snapshot or remove the membership to revoke all its snapshots. Recipients can leave. Revocation blocks further reads. It cannot erase previously saved copies or information already displayed. Account exports include the current group summaries and private activity history.

## Business and device setup

In Settings, open **Create a separate business** to add a new business and location. Owners can change the business profile and use **Manage devices** to register, rotate or permanently revoke read-only access to one store. See the [setup guide](../ops/tenant-devices.md) for code handling, expiry and lost responses.

## Register a POS file import

Choose **Store devices** in Settings, select the store and issue one pairing code. Follow the [paired file instructions](../../services/pos-agent/README.md) on a trusted computer. The operator can queue an export offline. Sending it requires both the current device registration and a staff session with checkout permission. If a response is lost, resend the same queued sale. Verify the invoice register before changing the export. Revoke a lost till immediately and end exposed staff sessions separately.

## Batch inventory and shifts

1. In Products, expand Variants, packs and expiry when creating an item. Give each variant its own SKU. A pack of six means one crate adds six base units. Enter prices and unit costs for a single base unit.
2. In Adjust stock, select the product, enter a signed amount and a reason. Enter the pack name for pack quantities. Add the batch code and expiry date for a tracked addition. Clerks submit requests. A manager or owner can review them on Products. If the balance changed, reject the request and recount.
3. In Inventory, filter by category and expiry date, then inspect the selected batch history. Expired quantities are still physically present. Checkout excludes them. A single sale line must fit in one unexpired batch.
4. In Checkout, open Cash register and enter the opening float. Use your own sign-in. Search by barcode or SKU. To dictate a draft, open Voice or typed order. If no installed English (India) model is available, type a product name. Select a match, verify the unit, edit quantity and add the reviewed item. Check totals and collect the tender before recording the sale.
5. Sync queued sales, count the drawer and close the shift. A second supervisor reviews any difference. A later correction does not rewrite a closed shift.
6. In Settings, the owner can set receipt language, paper size, public footer, tax defaults and staff warnings per store. Confirm the applicable tax for each product. New defaults do not change issued receipts.

## Recover a failed receipt scan

In My wallet, refresh OCR jobs. If a scan failed, use Retry saved scan to reprocess the same inspected file. A scan can run three times in total. If the stored file is unavailable, the image is unclear or retries are exhausted, upload a clearer copy or enter the purchase manually. Check the merchant, date, items and amount before saving. Scans do not add ledger entries automatically.

## From the first sale to daily reconciliation

1. Open the **First sale checklist** on Overview. Under Settings, confirm the business and store, seller state, optional GSTIN and INR numbering policy before saving. Saving locks the billing identity. Configure the receipt footer, language and paper, then pair devices and invite staff by store. Use synthetic data on staging.
2. In Checkout, press **Alt + F** to focus search. Scan or type an exact SKU or barcode and press Enter. **Alt + Q** selects the first quantity. An owner or manager can enter a discount in rupees. Check the state of supply and the server total. Sandbox practice checks the cart without posting a sale.
3. **Hold current basket** saves an online draft tied to your account and store. It does not reserve stock. Validate the held basket, check the amount and confirm cash only after receipt. Unpaid invoices remain receivables. Void unissued drafts with a reason. Issue credits for returns through Invoices.
4. Use **Accounting → Books by date** to compare accrual revenue to cash and bank movement. Review differences against sales and valued stock, page through journal lines and download the ledger. Record a chargeback only from a confirmed bank statement.
5. Under Overview, compare issued sales by store, date or SKU. PDF and JSON downloads use short-lived jobs that freeze matching issue lines, recheck access and expire after ten minutes. CSV is also available directly. PDFs shorten long labels. Use JSON for complete text. Protect downloaded copies and delete them under your organization's retention policy.
