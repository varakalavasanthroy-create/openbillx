# Opt-in point of sale exports

Use this console tool on a merchant-controlled computer with permission to read one export or a dedicated folder. It needs Python 3.12, SQLite and the pinned HTTP client. There is no printer hook, service, folder watcher or background upload. A failed import cannot interrupt the original till or print job. The [compatibility record](../../docs/integrations/pos-compatibility.md) lists the supported formats.

## Start offline

From the repository root in a private virtual environment, install the client with `python -m pip install -c requirements.lock httpx`. On Windows, `py -3.12` selects the interpreter if needed. Choose a local directory on encrypted storage with access restricted to the operator. Windows requires a private folder ACL. Keep exports and queues in separate folders outside the repository, shared drives, synced folders and backups accessible to other users. Use a fully resolved path without links or junctions.

Run these commands individually in a test directory. Substitute your own private paths.

```sh
python services/pos-agent/agent.py --database shop.sqlite --file sale.csv
python services/pos-agent/agent.py --database shop.sqlite --drop exports
python services/pos-agent/agent.py --database shop.sqlite
```

- Supply one canonical [CSV receipt](../../docs/architecture/import-schema.md) or a JSON object with exactly `source_event_id` and `sale`. The sale uses the checkout contract. Each exported sale must have its own stable event ID, including identical purchases. Repeated IDs with the same payload are safe to retry. Changed payloads need review. The server checks the products, permitted store, stock, prices and taxes again.
- For a drop, finish writing a temporary file and atomically rename it to a unique name ending in `.ready.csv` or `.ready.json`. One run processes up to 100 ready files in name order in the specified directory only. Larger batches are refused before any import. Only trusted operators should be able to change that directory. Each file can contain up to 200 different products and occupy up to 1 MiB. Do not use customer details in filenames or event IDs.
- Every valid sale is committed independently. The originals stay in place. If any file is rejected, exit status 2 prevents a combined sync. Invalid or conflicting readable payloads leave a digest in the local quarantine table. Unreadable files and oversized inputs are counted without copying their contents. The queue contains the actual accepted sale and is **unencrypted at the SQLite layer**. The CLI prints counts and omits file names and receipt contents.
- Review failures locally with the merchant. Use `--file` on each selected export separately to distinguish accepted replays from rejections. Fix a malformed, never-accepted export at the source and retry with its original event ID. If a queued or issued receipt differs, stop and reconcile it against the till and the invoice register before using the authorized correction flow. Never edit a queued or issued receipt, or invent a new event ID to bypass a conflict.

## Test a print export without a printer

The preview reads a deliberately narrow ESC/POS fixture. It accepts the two bytes `1b 40`, the ASCII heading `OpenBillX test sale v1` followed by LF, a canonical ASCII CSV sale and the three bytes `1d 56 00`. Unknown control codes and multiple receipts fail closed. Never submit the fixture to a physical printer. No bytes are sent to a device.

```sh
python services/pos-agent/agent.py --test-print sample.bin
python tests/test_pos_files.py -v
```

The first command reports the number of lines and zero queued sales. It cannot open the queue, combine with import or sync, or send an HTTP request. The second command builds temporary synthetic fixtures and tests the actual CLI.

## Explicit synchronization and removal

Only after checking the exports and counts, provide a valid merchant session through the local `GROVE_ACCESS_TOKEN` environment variable. Run `python services/pos-agent/agent.py --database shop.sqlite --sync --tenant YOUR_TENANT --base-url https://YOUR_HOST`. Remote origins require HTTPS. The first sync binds the queue to one API origin and one tenant. Use a dedicated queue per business and endpoint. Keep the same merchant identity for retries.

A timeout, revoked session, authorization failure, rate limit or server failure leaves outstanding rows pending. Exit status 1 indicates that review, retry or setup is required. Resolve the cause before another explicit sync. Other rejected responses mark the sale for review. A successful replay after a lost acknowledgement uses the original idempotency key. Acknowledged rows remain as history.

Revoke the session in account settings before removal. Clear the environment variable, reconcile every pending and review item, then archive or remove source files, quarantine and queue files under the merchant retention policy. No listener or driver needs removal. Short-lived device pairing, device-specific revocation and managed encrypted queues remain open. Keep real customer data off test installations.
