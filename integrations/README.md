# Local lifecycle events

One tenant owner can pull a shared tenant queue via `POST /api/v1/events/pull`. The response is an array of up to 100 envelopes conforming to [schema v1](lifecycle-event.schema.json), oldest first. Use the same tenant and authenticated owner for acknowledgement. Generate the schema using `make schema`.

Tenant creation, consent changes and membership revocations enqueue in the originating transaction. Treat the event as an invalidation hint. Fetch current state with fresh authorization before acting. Keep an inbox keyed by tenant and event ID, persist the result before `POST /api/v1/events/{event_id}/ack`, and retry pulls with bounded backoff after errors. A lost response or concurrent poll may redeliver the same event. A repeated acknowledgement is safe. Acknowledged events leave the pending queue. No public endpoint resets or republishes them.

A request ID correlates a transaction with the audit log. Historical records can have no request ID. Never use the correlation ID for authentication or idempotency. Resource IDs may be sensitive. Restrict and expire inbox copies under the tenant's retention policy. This queue has no external dispatcher or provider credentials.
