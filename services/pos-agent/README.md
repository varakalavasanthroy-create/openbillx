# Opt-in file agent

Provide an explicit JSON envelope with a unique source_event_id for each actual sale and a sale object matching the checkout API. Two identical purchases need distinct source IDs. Replaying the same source ID and same content is deduplicated. Changing content while reusing a source ID is rejected.

Run `python services/pos-agent/agent.py --file YOUR_FILE.json` to queue it. Set GROVE_ACCESS_TOKEN and run with --sync --tenant YOUR_TENANT to send pending requests. The CLI requires the project's httpx dependency. Remote endpoints require HTTPS and redirects are disabled. Acknowledged records remain in the private local queue as history. Review states require manual correction. Source files, tenant, token and database path must belong to the intended merchant. OS printer hooks, device pairing/revocation and vendor formats remain unimplemented.

## CSV and recovery

The agent also accepts one [canonical CSV sale](../../docs/architecture/import-schema.md) per file. Run `.venv/bin/python services/pos-agent/agent.py --database shop.sqlite --file sale.csv`. A malformed file is rejected before insertion. Store the source and queue in an encrypted, access-controlled folder. The queue retains sale content and is not itself encrypted.

The first explicit sync binds this queue to the provided base URL and tenant. Use one queue per business and endpoint. An authorization failure, timeout, rate limit or server failure stops sync with remaining records pending. Resolve the problem before retrying with the same endpoint, user and tenant. Other rejected rows require human review against the till and server invoice register before resubmission. Never invent a new event ID to retry an uncertain sale.

Revoke the session through account settings before decommissioning. Reconcile all pending and review items, retain history as required, then remove the local queue and supplied export files according to the merchant policy. There is no background listener or print driver to uninstall.
