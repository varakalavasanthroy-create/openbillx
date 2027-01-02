# Store inventory ledger

Stock movements are append-only. The balance for one product at one store is the sum of the signed quantities in that tenant and store. A catalog entry without movements has a zero balance. A catalog request without a store returns a null stock field. It does not combine stores.

## Reading balances

`GET /api/v1/products?store_id=…` validates store access before reading balances. After searching and paging the active catalog, the API sums the movements for only the returned IDs in one grouped query. The page size is capped at 200. Empty pages and requests without a store perform no stock query. A new sale may change the balance after the read. Checkout checks the current balance again inside the write transaction.

`GET /api/v1/inventory/valuation?store_id=…` returns every product with movement history in the store, including zero balances. Each line contains the product ID, current name, SKU, unit, quantity and carrying value. The value is the sum of the signed movements in paise. A null value means no recorded cost. The total excludes these lines and counts the unvalued products that still have stock. A recorded zero cost differs from an unknown cost.

`GET /api/v1/inventory/history` accepts store_id, product_id, limit and before_id. Dates descend and equal timestamps sort by ascending movement ID. Send the last visible movement ID as before_id with the same filters for older entries. The API looks up the cursor within the caller's current scope and filters. Missing or inaccessible records return 404. Existing offset paging remains available without a cursor. The default page size is 100 and the maximum is 200. Use quantity_text for exact signed quantities with three decimal places.

Only an owner, manager, inventory clerk or accountant can read history and valuation. Store grants apply to every request. The Inventory workspace also has mutation controls, so accountants use the read API. Cashiers can see available quantities in the catalog but cannot read cost reports.

## Reconciliation

- Additions to a costed product carry an entered value or use the existing moving average where supported. Partial purchase receipts use the difference of cumulative rounded costs.
- Checkout removes quantity and cost from its own store. A sellable return restores the proportional cost of the original sale, including any remaining rounding adjustment. A return marked for no restock leaves inventory unchanged. The refund payable and payment confirmation follow separate accounting events.
- Dispatch removes the source quantity and moves the value into inventory in transit. Receipt adds the same value at the destination. The older immediate transfer endpoint moves both sides in one transaction.
- A count posts only the difference from the expected quantity. A change after preview requires another review. Retrying a confirmed count with the same key reuses its result.

The [store operation tests](../../tests/test_store_operations.py) follow costed units through purchase, sale, two partial returns, transfer and a replayed count. The [ledger tests](../../tests/test_inventory_ledger.py) cover the query count, permissions and cursor behavior. The [browser test](../../tests/e2e/inventory.spec.ts) checks cost labels, a failed request, retry, paging and switching stores.

The store report shows current product balances. The [batch and valuation decision](adr/0005-lot-costs.md) describes selection, reservations, approvals and costing. The inventory lots endpoint filters the store by category, product and expiry date and exposes the batch movement history. Serial tracking, legacy cost conversion, matching supplier invoices and closing inventory by historical period remain open. No historical price or tax record is rewritten.
