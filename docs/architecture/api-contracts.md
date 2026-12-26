# API contracts

OpenAPI and generated TypeScript declarations live in packages/api-client. Regenerate with make schema. Fields ending in minor contain integer currency minor units. Quantities are decimal strings. Checkout and refund require Idempotency-Key. X-Tenant selects an authenticated membership. Consumer ownership comes from the session. Safe errors use a detail field. Providers have explicit local, sandbox or disabled states.

## Contracts added after migration 0009

Use the generated [OpenAPI](../../packages/api-client/openapi.json) for request schemas. Prefix routes with `/api/v1`. Browser cookie writes require an allowed Origin. For a merchant request include a valid session and the intended `X-Tenant`. The server checks membership and store grants. Consumer requests use the account identity.

| Path | Contract |
|---|---|
| POST /pos/checkout | Each quoted line includes price_minor, tax_bps and tax_inclusive inside quote. A stale quote returns 409. Reuse Idempotency-Key and X-Checkout-Actor on retries. |
| POST /products/import-preview | Send csv_text with the [catalog header](import-schema.md). Returns row errors and preview_id. |
| POST /products/import | Send the identical csv_text plus preview_id and Idempotency-Key. An error rolls back the batch. |
| GET /reports/summary | Optional start, end and store_id filter by inclusive invoice issue dates in Asia/Kolkata. |
| POST /invoices/{id}/delivery-preview | Select channel by query. Consent is checked before every local preview. No private link, contact or live message is stored in the preview. |
| POST /receipts/{token}/corrections | The bearer submits buyer_gstin. Only authorized staff see the review queue and decision. |
| POST /documents/{id}/review | Confirm merchant, date, currency, amount and category with confirmed set to true. One account-owned expense per completed scan. |
| GET /wallet | q matches merchant, category, notes, date, claimed invoice number, SKU or item. A literal percent sign is escaped. |
| POST /accounting/bank-entries | Confirm a collection or refund. Supply a unique reference, invoice_id, kind, currency, amount_minor, fee_minor, confirmed and Idempotency-Key. |
| POST /accounting/reconcile | Send lines with reference, signed net_minor and currency. Repeated references are marked duplicate across the entire input. No journals change. |
| GET /accounting/statements | All-time accrual figures, limited to recorded costs. See [posting rules](accounting-posting-rules.md). |
| POST /kitchen/tickets | Send table, store_id, place_of_supply and sale lines with a unique Idempotency-Key. No invoice is issued. |
| GET /kitchen/tickets | Select store_id to list open, preparing and ready tickets. |
| POST /kitchen/tickets/{id}/state | Move through preparing, ready and served, or cancel an active ticket. |
| GET /kitchen/tickets/{id}/split | Pass guests from 2 through 30 for an equal provisional split. Earlier shares receive remaining paise. |

The API accepts older checkout payloads without quotes so enrolled registers can retry. These use current prices at issuance. Review legacy pending sales before reconnecting. New web and Flutter checkouts supply quotes. Stale prices never authorize automatic repricing in these new checkouts.

## Versions and errors

The URL major version is v1. An incompatible request, response or authentication change needs a new major route and a documented migration period. Additive properties retain v1. Keep the root manifest, web manifest and OpenAPI release version equal. Run `make schema` and inspect the resulting [typed client declarations](../../packages/api-client/schema.d.ts). The API suite compares the running schema to the recorded JSON. The web type check regenerates declarations in a temporary directory and fails on drift.

For a handled application error, read the HTTP status first. The JSON envelope contains a detail string for a domain error or a detail array of objects with loc and type for field validation. A field location is a path of strings or integer indices. Never echo submitted values in errors. Treat 401 as an expired or absent session, 403 as denied scope, 404 as unavailable, 409 as a conflict for review and 422 as a validation failure. Preserve the original idempotency key on a transport retry. A proxy or network failure may produce no JSON at all. Give support the X-Request-ID value only. Never copy authentication headers, capability URLs or receipt text into diagnostics.

The [shared message catalog](../../packages/locales/README.md) contains initial fallback keys. The web theme uses CSS custom properties and reusable labeled controls. Require focus visibility, a text status for each save and an accessible error announcement when extending a form.
