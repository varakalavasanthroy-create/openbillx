# Receipt and analytics contracts

## Moving a receipt between applications

Choose **My wallet → Download JSON with private notes**. Treat the file as private. The contract is [PortableReceipt in OpenAPI](../../packages/api-client/openapi.json). Version 1 uses UTF-8, ISO calendar dates and integer minor currency units. Quantities are decimal strings. The purchase includes line prices, discounts, taxable values, CGST, SGST, IGST and totals. Issued receipts retain their original sale amount after a return. Check the live refund status before relying on a balance.

An issuer record comes from an immutable issued snapshot claimed by this consumer. Manual and reviewed scan records are unverified. Personal annotations, warranty dates and category can change independently. No signature is issued. A digest alone does not establish origin.

1. Decode a receipt QR against the intended issuer's HTTPS origin. Never follow an arbitrary host supplied by an imported file.
2. Validate the schema. Recompute SHA-256 over only the purchase object. Serialize sorted keys recursively, UTF-8 strings without ASCII substitution, no extra whitespace, decimal integers and no trailing newline. Python callers can use the [reference encoder](../../services/api/grove/portable.py). Reject unexpected keys and duplicate JSON names before import.
3. Send the recomputed lowercase hexadecimal digest as `sha256` and the opaque QR capability as `token` in the JSON body of `POST /api/v1/receipts/verify`. A match confirms the original purchase only. A mismatch, invalid schema, timeout or HTTP 404 leaves the record unverified. No personal data is returned. Do not transmit personal annotations.
4. Reissue or revoke links from the merchant account. Expiry affects new verification attempts. The consumer keeps their claimed copy. Links are bearer capabilities. Anyone holding an active link can see the receipt and a signed-in holder can attempt the first claim.

Category suggestions use only the signed-in wallet. The last 500 non-default category choices support exact merchant recall after Unicode NFKC normalization, case folding and whitespace cleanup. A small keyword classifier supplies the fallback. Duplicate review compares up to 500 same-date, same-currency and same-amount candidates. Uploads additionally deduplicate by per-account file checksum. No vector store, remote inference, shared training or automatic overwrite occurs.

## Merchant metrics

All routes require an active membership. The API derives authorized stores. Business days use Asia/Kolkata from midnight inclusive to the query time exclusive. Yesterday ends at today's midnight. The window covers at most 31 calendar days and 10,000 invoices. An oversized request fails instead of returning a sample. PostgreSQL caps each query at three seconds. There is no shared cache or precomputed aggregate.

Use Overview to ask for gross sales, net sales, refunds or invoice counts. Only the documented phrases map to predefined expressions. No text enters SQL as syntax. For example, ask “How many invoices in the last 7 days?” or “Net sales yesterday”. Responses include the interpreted metric, scope, start, end and retrieval time.

The trading endpoint groups issued invoices by day, local clock hour and store. Empty buckets are omitted. Gross sales include tax and unpaid invoices. Revenue before returns excludes tax. Cash tendered sums original cash sales and excludes pending external collections. Reconcile actual payouts and deposits against the journals. Refunds are cumulative credits attributed to their original sale, including credits issued later. Net sales equal gross less refunds. Average order value divides gross by issued count, rounded half up to paise, and is undefined without sales. Rank up to 20 SKUs by pre-return taxable value. Issued margin deducts cost recorded by sale stock movements. One uncosted movement makes that SKU's margin unknown. These measures describe the original sale economics and are unsuitable for tax filing or tracking settled funds.

New customers have a positive net purchase in the window and no earlier positive net purchase in accessible stores. Returning customers have both. Anonymous and fully refunded purchases contribute to neither group.

## RFM and event consumers

Customer segments require owners or managers with all stores. Give a segment 1–365 calendar days and one to six conjunctive numeric rules. Recency counts calendar days since the last positive purchase. Frequency counts positive invoices. Monetary value sums their net amount including tax. Preview displays at most 50 examples. Refresh recomputes each saved definition and replaces its count and time. No names, inferred churn or marketing permissions enter the calculation. Consent must be checked separately before dispatch.

The owner-only internal consumer calls POST /api/v1/events/pull. Version 1 returns up to 100 ordered items with a stable event ID, occurrence time, topic and opaque resource ID. The resource is the new tenant for tenant.created, the immutable consent record for consent.changed or the membership losing its last store for membership.revoked. The change and event commit together. Apply the change and insert the event ID under a unique constraint in the destination transaction. Only after that commit, POST /api/v1/events/{event_id}/ack. Lost responses are safe to retry. Unacknowledged events are redelivered. This single consumer has no automatic external delivery. Follow the [backup](../ops/backup-restore.md) and [rollback](../ops/rollback.md) procedures and reconcile destination event IDs after recovery.

An operator may run `.venv/bin/python scripts/refresh_segments.py` as a bounded job after injecting PUBLIC_WEB_URL, GROVE_TENANT and a short-lived GROVE_ACCESS_TOKEN from a trusted scheduler. Pin the target origin in the scheduler and never put a token in the command, logs or a repository file. The job uses the same permission and audit paths as interactive refresh. Schedule during a quiet period without concurrent segment definitions. It stops on error or after 1,000 definitions and returns no customer data to its caller. Repeating the job refreshes current counts without sending campaigns. Membership samples are the only data returned by refresh and preview endpoints. Both are audited. There is no contact export endpoint. No churn score is inferred.
