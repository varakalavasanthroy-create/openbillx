# 0005 · Batch selection and inventory valuation

Accepted for private staging at schema 0019. This decision governs new merchandise. Merchant and tax reviews remain open.

## Quantities and reservation

A SKU represents one variant. A merchant may group variants, register one alternate barcode and define a conversion from a named pack to its base unit. Conversions must be exact to 0.001 base units. Prices, thresholds and unit costs refer to the base unit. Existing products keep their identifiers, stock, prices and historical values. They start without tracking or a pack. Create a new tracked SKU to introduce batch tracking.

A draft cart, quote, purchase order and offline sale reserve no stock. During issuance the server takes the tenant write lock, rechecks the selected store and available quantity, and posts the movement with the sale. The first valid writer wins. Insufficient stock or a stale quote requires a new decision. Draft availability can change.

Each batch code identifies a single expiry date for that tenant and SKU, across locations. The expiry date is inclusive in India. Expired units stay in physical counts and valuation until removed. Checkout uses one explicitly requested batch or the earliest unexpired batch sufficient for the line. Stock across multiple batches may exceed the largest available line. Split that sale into separate transactions if necessary. Transfers preserve the chosen lot and carry its value in transit. Cancelling a dispatch restores that lot. A sellable return posts to the original lot, including expired stock, which remains unavailable. A damaged return creates no stock.

## Value and authorization

Moving average cost is calculated within each store, product and batch. The untracked balance is one pool per store and SKU. Sale and transfer costs use the pool's value in minor currency units, rounding per movement and taking the remaining value when depleted. Repeated partial returns use the original cost and accumulated returned fraction. The location report sums carrying values. A quantity-only item has unknown cost. No market price, statutory cost or forecast is inferred.

A manager or owner may post an adjustment with a reason or apply a reviewed stock count. Clerks request a correction. The review records a decision and note from a different supervisor with access to the store. Approval revalidates quantity, lot and available stock in the transaction. Reject stale proposals and recount. The UI sends an idempotency key for retry. Older direct adjustment callers without a key must reconcile before retrying.

The [transaction tests](../../../tests/test_lots_shifts.py) cover unit conversion, receipts, transfers, stocktakes, expiry, valuation, simultaneous checkout, retries and returns. The [store tests](../../../tests/test_store_operations.py) cover untracked products and transfer costing.
