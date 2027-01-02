# Private lifecycle relay

This optional process accepts events from one merchant owner. It exposes read-only service accounts for one topic each. The main API, account login, POS, customer wallet and payment processing are independent of the relay. Never use a mobile token, a payment webhook key or a customer session as its operator key.

## Run the local harness

Use Python 3.12 and the repository's locked requirements. The tests inject their own clock, DNS responses and delivery transport. No approved recipient, real token or internet access is needed.

```sh
PYTHONPATH=services/api .venv/bin/pytest -q tests/test_event_relay.py
```

The local entry point enables only ingestion and reads. Create a private directory with mode 0700 and set OBX_RELAY_DB to the path of a new SQLite file in that directory. Set OBX_RELAY_TENANT to the selected business ID and OBX_RELAY_OPERATOR to a dedicated high-entropy credential generated with at least 32 random bytes in URL-safe base64. Supply these through the operator's secret store. Use a different file and secrets for each merchant. Back up the database and the route configuration together. A second merchant cannot reuse that database.

```sh
umask 077
PYTHONPATH=integrations .venv/bin/uvicorn event_relay.local:application --factory --host 127.0.0.1 --port 8019 --no-access-log
```

The public machine-readable contract at `GET /openapi.json` requires no credentials. Keep the operator routes private. An ingress must terminate TLS, reject oversized inputs, redact authorization headers and rate-limit unauthenticated clients. Use a single writer instance with local durable storage. Keep only operationally necessary event IDs and timestamps. The owner must approve a retention and archive plan before connecting real sources.

## Operator and SDK

Use separate authenticated HTTP clients with fixed trusted origins and disabled redirects. Only the core client receives the merchant owner's short-lived API bearer. Only the operator client receives the relay operator bearer. Service clients receive their own topic credential. The SDK does not forward headers or cookies between clients.

```python
from event_relay import sdk

registration = operator.post("/clients", json={
    "topic": "consent.changed", "requests_per_minute": 30
})
registration.raise_for_status()
identity = registration.json()["client_id"]
# Store the returned key once in the reader's secret store. Never log it.
accepted = sdk.transfer(core, operator, merchant_id)
first = sdk.page(reader, after=0, limit=25)
next_cursor = first["after"]
```

The owner queue has a single consumer. Coordinate with existing consumers before enabling transfer. Each batch pulls up to 100 records. The SDK acknowledges only a successful, durable relay insert or identical replay. Changed content for the same event ID returns 409 and remains unacknowledged. Downstream envelopes contain version, event ID, topic and occurrence time. They omit customer, resource, request, receipt and payment details. Treat an event as a hint and recheck current authorization before acting on any source data.

| Operator operation | Result |
|---|---|
| POST /clients | Create one topic reader for 30 days and reveal the key once |
| POST /clients/{id}/rotate | Immediately invalidate the previous key, retain its minute quota and renew the expiry |
| DELETE /clients/{id} | Revoke reads and cancel outstanding deliveries |
| POST /subscriptions | Bind a client ID to a pre-approved destination name for future events |
| GET /subscriptions | Page through routes, expirations and failed delivery counts using offset and limit |
| DELETE /subscriptions/{id} | Disable future deliveries and cancel pending attempts |
| POST /dispatch | Claim at most one due attempt when explicitly enabled |

The read route uses a cursor and up to 100 rows per call. A per-client fixed UTC minute quota survives restarts and key rotations. HTTP 429 includes Retry-After. A client can read retained events of its topic from before enrollment. Grant a credential only if this scope is intended.

## Outbound delivery boundary

The supplied factory has no destinations and dispatch is disabled. Before enabling it in a separate approved deployment, review recipient identity, data processing terms, route ownership and outbound firewall rules. An operator can construct `service.create_app` with a private mapping of names to `delivery.Destination` records and explicitly enable dispatch after authorization. Each record uses a fixed canonical HTTPS hostname, default port 443, fixed callback path and a unique signing key of at least 32 bytes. Never reassign a route name to a different recipient. Disable old subscriptions and drain or cancel work before changing ownership. The subscription API accepts only a registered name.

The sender checks all IPv4 answers for every attempt and connects directly to the selected public address. TLS certificate verification uses the original hostname. Alternate ports, URL credentials, IP literals, redirects and proxy environment settings are unsupported. The transport needs an independent network egress policy. A five-second socket timeout applies. DNS delays and in-flight requests may outlive cancellation.

Sign the exact body with HMAC-SHA256 over the ASCII prefix `v1.{event_id}.{unix_seconds}.` and the raw JSON bytes. The X-Event-Id, X-Event-Time and X-Event-Signature headers carry the identity, time and v1-prefixed hexadecimal signature. Call `sdk.receive(db, secret, fields, raw_body)` with a durable SQLite inbox. It checks a five-minute window in both directions, compares signatures in constant time and inserts a given event only once. Return a success status for an identical replay. Only process a newly inserted inbox item. Retain deduplication history through the full retry and recovery horizon.

A successful 2xx response completes delivery. Timeouts, transport errors, HTTP 408, 429 and 5xx retry after 60, 300, 1,800 and 7,200 seconds. A 90-second lease permits recovery after worker loss. Other responses, including redirects, terminate the attempt. Reconcile dead deliveries with the owner. No subscription can execute a financial write or authorize marketing.

## Open-source review

The [Svix webhook project](https://github.com/svix/svix-webhooks) was considered for hosted or self-hosted delivery. The private adapter uses the existing locked API dependencies and Python standard library. No new server, managed service, third-party code or license was imported. The wire contract is specific to OpenBillX. Independent security and recipient review remain outstanding.

## Invoice events

The relay exposes its contract at /openapi.json. Topic readers may also select invoice.issued, receipt.claimed or invoice.corrected. These version 1 events carry the merchant's invoice ID as resource_id. A posted credit, refund or debit note invalidates the cached state. A pending buyer request never changes the issued snapshot. Issuance records predating this subscription can be delivered on first pull. Check event_id for replay and read current state with renewed authorization.
