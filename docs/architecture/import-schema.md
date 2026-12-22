# CSV contracts

Use UTF-8, comma-separated values, headers in the exact order shown, a period for decimal quantities, integer paise and lowercase true or false. Quotes around names containing commas follow CSV rules. Use synthetic data in development.

## Merchant catalog

```csv
sku,name,price_minor,tax_bps,tax_inclusive,unit,hsn,reorder_level,track_cost
TEA100,"Assam tea, 100 g",18000,500,false,pack,0902,5,true
```

The API creates up to 500 new products per batch. No existing product is edited. The preview returns numbered errors and validated products. Fix all errors and review again before committing. The preview ID binds the normalized catalog to the submitting tenant and actor. Committing revalidates it under the tenant lock. Reuse the original key on transport failure. An imported item starts with no stock. Use an opening adjustment or a purchase receipt.

## Local till agent

```csv
source_event_id,store_id,product_id,quantity,price_minor,tax_bps,tax_inclusive,place_of_supply,tender
tillA-134,STORE_ID,PRODUCT_ID,1.250,18000,500,false,36,cash
```

Supply actual authorized store and product IDs. Each file contains one sale of up to 200 distinct items, all with the same source event, store, place of supply and tender. Every CSV line carries a price quote. A conflicting event ID requires review. See the [agent instructions](../../services/pos-agent/README.md). Neither schema implies compatibility with a particular vendor export.
