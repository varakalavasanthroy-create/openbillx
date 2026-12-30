# Merchant metric dictionary

Read the [store ledger](inventory-ledger.md) for on-hand quantities and inventory value. Sales metrics use issued invoices visible to the caller. Invoices with an outstanding payment still count. Currency is INR, stored in paise. Monetary averages round half up to a whole paisa.

## Sales summary

`GET /api/v1/reports/summary` accepts optional start and end dates and a store ID. Both dates are inclusive and apply to the issue date in Asia/Kolkata. Without a store ID the report includes the caller's authorized stores.

| Metric | Definition |
|---|---|
| Invoice count | Number of issued invoices, including fully returned ones |
| Gross sales | Original invoice totals after discounts, including tax |
| Refunds | Amount returned against those invoices to date, including outstanding payouts |
| Net sales including tax | Gross sales less refunds |
| Average net order | Net sales including tax divided by invoice count, or null for no invoices |

A return can change an earlier period's net figure. Use the [accounting rules](accounting-posting-rules.md) and payment records for cash movement and settlement. A refund recorded against an invoice does not establish that money reached the customer.

## Trading analysis

`GET /api/v1/analytics/trading` covers 1 to 31 calendar days including today, starting at midnight in Asia/Kolkata and ending just before the request time. It limits the window to 10,000 invoices. Daily, hourly and store groups include only buckets with activity.

| Metric | Definition |
|---|---|
| Revenue before returns | Sum of invoice subtotals excluding tax |
| Cash tendered | Original total of cash invoices, before payouts and without external receipts |
| Gross average order | Original gross sales divided by invoice count, or null for no invoices |
| New and returning customers | Distinct identified customers with a positive net sale, split by whether they had an earlier positive net sale in an accessible store |
| Top SKUs | Up to 20 products ordered by issued taxable sales before returns, then SKU |
| Issued margin | Issued taxable sales less original cost of goods sold. Missing cost for any sale makes this SKU's margin unknown |

The [trading tests](../../tests/test_portability.py) check the cost basis. The [analytics contracts](receipt-and-insights.md) describe supported questions and customer segments.
