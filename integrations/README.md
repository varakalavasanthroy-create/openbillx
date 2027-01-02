# Local lifecycle events

One tenant owner can pull a shared tenant queue via `POST /api/v1/events/pull`. The response is an array of up to 100 envelopes conforming to [schema v1](lifecycle-event.schema.json), oldest first. Use the same tenant and authenticated owner for acknowledgement. Generate the schema using `make schema`.

Tenant creation, consent changes and membership revocations enqueue in the originating transaction. Treat the event as an invalidation hint. Fetch current state with fresh authorization before acting. Keep an inbox keyed by tenant and event ID, persist the result before `POST /api/v1/events/{event_id}/ack`, and retry pulls with bounded backoff after errors. A lost response or concurrent poll may redeliver the same event. A repeated acknowledgement is safe. Acknowledged events leave the pending queue. No public endpoint resets or republishes them.

A request ID correlates a transaction with the audit log. Historical records can have no request ID. Never use the correlation ID for authentication or idempotency. Resource IDs may be sensitive. Restrict and expire inbox copies under the tenant's retention policy. This queue has no external dispatcher or provider credentials.

## Offline invoice comparison

An authorized owner, manager or accountant can download the current merchant's invoice report from `GET /api/v1/export/invoices.csv`. Keep each tenant's files in a separate restricted folder. The CSV omits the tenant ID, so verify the account first. Use an opaque alias unique to that merchant. The alias is a safety check and cannot authenticate the origin of an imported file.

```sh
umask 077
.venv/bin/python integrations/reconcile.py invoices.csv --merchant shop01 --connector odoo > local.json
.venv/bin/python integrations/reconcile.py invoices.csv --merchant shop01 --connector odoo --compare mapped-partner.json
```

The [capability matrix](invoice-comparison.csv) names six review destinations. Each currently accepts the same OpenBillX comparison format through a local file. A connector label records the intended mapping. It cannot read a native vendor export automatically. No vendor account, credentials, paid service or network calls are used. No compatibility claim applies to a specific vendor edition.

The first command produces the JSON shape. Independently map the authorized second report to that shape. Keep the version, merchant alias and connector identical. Map each original invoice reference including fiscal year and leading zeros. Use the issue date in the merchant's India calendar, ISO format. Amounts are nonnegative integer paise in INR. The issued amount includes tax and precedes refunds. Record the positive cumulative refund separately. Preserve the merchant payment status exactly. Use one row per invoice. Reject a mapping if unit conversion, a tax-exclusive report, an unknown tender state or an unlinked credit note makes the totals ambiguous. The summary export has no line-level units or tax components and is unsuitable for posting. Both files are limited to 4 MiB and 10,000 invoices.

The second command returns a count of matches, missing references and conflicting field names. Exit status 0 means equal, 1 means review, and 2 means invalid input. An exact comparison cannot prove payment or authenticity. The issuing merchant retains control over invoices and returns. Correct discrepancies using the reviewed source process. The tool cannot update either ledger.

## Optional subscriber service

The [single-merchant relay](event_relay/README.md) accepts lifecycle envelopes via the authenticated owner queue. Service keys read only one topic. Local operation has no outbound destinations. The delivery harness covers expiry, revocation and signed retries with injected transports. Keep recipient authorization and egress controls separate from application credentials.

## Wallet passes

The optional [wallet library](wallet_passes/README.md) checks ownership and prepares Google Wallet operations and signed Apple pass archives. It ships without credentials or a provider transport. Use synthetic fixtures for evaluation.

## Partner test contracts

The [provider handoff tests](provider_trials/README.md) cover one-use sign-in callbacks, private device wakeups and invoice registration review. Live services remain disabled.
