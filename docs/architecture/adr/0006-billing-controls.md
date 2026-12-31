# 0006 · Prices, drafts and corrections

Accepted for synthetic checkout at schema 0021. These are product controls. A qualified reviewer still needs to approve tax treatments, seller registration, fiscal series and permitted corrections before live use.

## Prices and rounding

The standard catalog retains its base unit, price, HSN or SAC where recorded, tax basis points and inclusive flag. For an optional alternate list, use `GET /api/v1/pos/prices/{store_id}` and replace it with `PUT` using the current revision and a fresh Idempotency-Key. A manager or owner can publish one active list per store. An empty replacement retires it. Each selected SKU needs an explicit base-unit price, classification, code and unit. Positive rates require taxable treatment. The system distinguishes exempt, nil-rated and non-GST items only when the seller has explicitly classified them. Unclassified zero-rate catalog rows remain marked as such. This check cannot determine the correct legal HSN, SAC or rate.

Pass the revision ID as `price_list_id` on the cart. Every item must be present in the current store list. The catalog remains unchanged. A stale ID, inactive product or mismatched quote prevents a new issue. The invoice retains the list identity, item descriptions, classification, unit, rate, discount, price and tax split. Replay reads the original invoice even after the list changes.

Amounts are integer INR paise. Multiply unit price by exact decimal quantity and round half up to paise. Subtract the whole line discount before computing tax. Apply the rate once per product line. Sum rounded amounts across the invoice. Avoid rounding aggregate tax a second time.

| Example | Taxable paise | Tax paise | Gross paise |
|---|---:|---:|---:|
| 1.125 kg at 4,000 paise per kg, 100 off, 5% exclusive | 4,400 | 220 | 4,620 |
| Two units at 11,800 paise each, 590 off, 18% inclusive | 19,500 | 3,510 | 23,010 |
| Three units at 101 paise, 13 off, 5% exclusive | 290 | 15 | 305 |

For inclusive pricing, tax is the rounded product of net price and rate divided by 10,000 plus the rate. Taxable value receives the remainder. Two distinct one-paisa lines at 50% each produce two paise of tax under line rounding. Rounding once on the combined value would produce one paisa. The local split assigns the odd paisa to SGST. An interstate line assigns all tax to IGST. Return allocation calculates the difference between cumulative rounded entitlements so the final return clears the original line.

## Seller and checkout states

Before the first issue an owner can confirm one business registration and the selected location. This version assumes one jurisdiction for the business. The local checksum and state match do not prove registration. Void open drafts before saving. A saved identity or issued invoice locks this interface. Offline registers must refresh their catalog and verify place of supply before use.

| From | Allowed action | Result |
|---|---|---|
| Empty | Save current sale | Actor-owned draft, no stock reservation |
| Draft | Validate | Reprice, check stock, record validated total |
| Draft or validated | Void with reason | Terminal, no number or journal |
| Validated | Confirm issue | Recheck quote, coupon, batch, stock and period, then post atomically |
| Issued | Accept part of a return | Linked credit and partially refunded status |
| Issued or partially refunded | Return remainder | Refunded, with any payout tracked separately |

Multiple stores and registers share a merchant sequence serialized by the tenant lock. April 2026 through March 2027 uses the prefix 2627 and a ten-digit counter separated by a slash. The counter continues across fiscal years. Draft issue consumes one reserved key per draft. Failed stock or price checks roll back the entire event. Replay suppresses the private receipt token. The original issued number is permanent. No issued cancellation, IRP action or statutory debit note can be inferred from voiding an unissued draft. Refer to [posting rules](../accounting-posting-rules.md) for linked corrections.

## Recovery

Back up the database and private documents together. Migration 0021 expands the allowed bank entry kinds and retains the amount constraint and immutable history triggers. PostgreSQL replaces one check in place. SQLite rebuilds the table and explicitly recreates both checks and both triggers. Restore a verified pre-upgrade backup to roll back. Reconcile all later bank and billing events before resuming writes. Never delete a chargeback to make older software accept the database.
