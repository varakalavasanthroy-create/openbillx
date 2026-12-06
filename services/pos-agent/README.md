# Opt-in file agent

Provide an explicit JSON envelope with a unique source_event_id for each actual sale and a sale object matching the checkout API. Two identical purchases need distinct source IDs. Replaying the same source ID and same content is deduplicated. Changing content while reusing a source ID is rejected.

Run `python services/pos-agent/agent.py --file YOUR_FILE.json` to queue it. Set GROVE_ACCESS_TOKEN and run with --sync --tenant YOUR_TENANT to send pending requests. The CLI requires the project's httpx dependency. Remote endpoints require HTTPS and redirects are disabled. Acknowledged records remain in the private local queue as history. Review states require manual correction. Source files, tenant, token and database path must belong to the intended merchant. OS printer hooks, device pairing/revocation and vendor formats remain unimplemented.
