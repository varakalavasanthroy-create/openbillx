# Synthetic collection review

The [partner review](../../docs/integrations/account-aggregator.md) explains the limits of this exercise. The demo reads four fictional deposits and one duplicate from memory. It has no partner URL, account sign-in, credential fields, file upload, database or journal writer. It runs independently of the receipt wallet.

## Start the demo

From the repository root, use the Python environment installed by `make bootstrap`.

```sh
.venv/bin/python integrations/account-aggregator/server.py
```

Open `http://127.0.0.1:8118` on the same machine. The service accepts only requests from IPv4 loopback on that host and port. Do not publish it through a reverse proxy. Exit with Ctrl+C. Each new page starts an independent temporary session. Reloading drops the browser's access to the previous session. For immediate clearing, withdraw access before reloading.

1. Choose both accounts and April 1–30. Read the scope, then choose **Allow sample access**.
2. Choose **Refresh statement**. T101 and T102 match. T103 is one paisa short. T104 has no collection. The second delivery of T101 produces no extra match.
3. Mark T101 reviewed, then refresh. A review changes only the demo's visible state. It cannot settle an invoice.
4. Remove account A. All previous results clear. A new grant for B keeps the original expiry and remaining request allowance. Refresh again to see T102 and T104.
5. Withdraw all access. Both access and review results end. Repeat with the second half of April to exclude T101. The receipt wallet continues to work with this server stopped.

## Reproduce the checks

Stop any running copy of the simulator before the browser check. Use the repository's Playwright installation with Chromium.

```sh
PYTHONPATH=services/api .venv/bin/pytest -q tests/test_aa_sandbox.py
node_modules/.bin/playwright test tests/e2e/aa-sandbox.spec.ts --reporter=list --trace off
```

The browser check starts and stops its own local process. It covers account selection by keyboard, offline refresh, repeated delivery, human review, partial and full withdrawal and a delayed response after withdrawal. Automated accessibility checks at 390 and 1280 pixels cover the populated results view. Screen-reader, assistive-device and partner testing remain outstanding.

## Adapter boundary

`StatementSource.fetch(Consent)` receives an immutable customer alias, recipient, purpose, accounts, inclusive date interval, issue time and expiry. The sample uses a single batch of at most 100 INR credit entries from the approved window. Each has a positive integer amount in paise, booking date, opaque event ID, reference and account alias. The review retains the union of observations for the same grant. An absent row in a later batch never reverses an earlier observation. A changed event, or another event for the same account and reference, puts the match into review and removes any previous approval. No auto-posting or journal correction exists. Out-of-scope or malformed batches fail before any entries are applied.

The demo API has no body parameters. A same-origin POST to `/api/session` creates a random browser session handle. The page keeps it in memory and uses `X-Demo-Session` on subsequent requests. GET `/api/review` returns the current scope, rows and activity. POST actions under `/api/review/` are limited to `approve`, `refresh`, `confirm` and `withdraw`. Approve takes `X-Account` (A, B or AB) and `X-Window` (month or second-half). Other actions require the current `X-Grant`. Confirm also requires the account and reference. Withdrawal with one account removes its access. A full withdrawal omits the account. Empty request bodies, fixed origins, disabled proxy headers, no-store responses and a restrictive content security policy reduce accidental exposure. These local controls do not establish regulated identity or consent.

The simulation permits five minutes and 12 source requests per grant, including failed requests. Scope reductions never reset either limit. Expired rows are inaccessible on the next operation and swept approximately every second. Consent expiry, reduction and withdrawal clear the active entries, conflicts and reviews. The session retains up to 30 action names and times, without statement references or amounts, until session expiry after 30 minutes or process exit. These are demonstration settings. A production policy requires separate review.
