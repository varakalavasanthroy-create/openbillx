# Local payment notification contract

Only the isolated test protocol is implemented. There is no live public webhook receiver or outbound delivery adapter. Run `PYTHONPATH=services/api .venv/bin/pytest -q tests/test_payments.py` with a disposable test database. The fixture supplies a synthetic signing secret. Do not supply a real provider secret.

1. A merchant owner, manager or cashier opens a test intent using `POST /api/v1/payments/sandbox-intents` with an accessible invoice ID and an Idempotency-Key of 8 to 100 characters. Reusing a key for a different invoice returns 409. The intent copies the issued total.
2. An authenticated owner or manager posts to `/api/v1/payments/sandbox-events` within five minutes of the event timestamp. Send JSON of at most 4,096 bytes with `payment_id`, `event_id`, `timestamp` in Unix seconds, `amount_minor` and `state` equal to `captured` or `failed`.
3. Set `X-Signature` to the hex HMAC-SHA256 of the exact body bytes under the isolated SANDBOX_WEBHOOK_SECRET. A missing or short server secret disables processing. A bad signature returns 401. An amount mismatch returns 409.
4. The first applicable event moves the test intent from sandbox_pending to sandbox_captured or sandbox_failed. An identical event is ignored. A changed payload or conflicting tenant under the same event ID returns 409. Later events cannot overwrite a terminal state.

A successful response always reports `live_money_moved=false` and `invoice_payment_changed=false`. See [manual posting](payment-state-machine.md) for recording verified funds. Partner onboarding, key rotation, endpoint verification, restricted outbound destinations, retries and provider-specific settlement tests remain open.
