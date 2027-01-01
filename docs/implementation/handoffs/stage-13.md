# Stage 13 · Security and deployment

Gate is PARTIAL.

## Implemented or recorded

Recorded API suites exercise isolation, replay, concurrency, exact totals and financial immutability. Browser tests cover desktop/phone checkout, offline retry, claim, refund and accounting. Dependency scans, a local benchmark and an isolated SQLite restore drill are provided.

The SQLite recovery test compares ledger, stock, refund and document rows. It rejects corrupt images and existing restore destinations. CI keeps pip-audit enabled and runs the Chromium suite. Its [static scan check](../../security/remediation.md) compares fresh Bandit results with the recorded findings and verifies the reviewed service files by digest. A test changes a migration without changing any flagged line and confirms that approval for the previous source no longer applies.

## Current revision

The [loopback timing procedure](../../quality/recovery-and-load.md#separating-retry-timings) separates client, API and database execution time without logging requests or SQL. All eight 120-retry trials balanced at one invoice apiece. Three missed the 250 ms client p95 target. Follow up with a controlled ingress comparison on the intended host before capacity approval. Revert the profiler, tests and evidence together if needed. No change to application locking or deployment settings is required.

The [migration 0017 profile](../../quality/recovery-and-load.md) covers four sets of 120 sales, worker exit, storage and database faults, repeated provider events and replay. Each set reconciled on restore. The revised profiler recognizes both explicit row locks and the write path inside the session lookup function. All four trials missed at least one latency target. Sustained capacity, actual provider availability and physical device reconnection require separate verification.

The [monitoring guide](../../ops/monitoring.md) explains the one-shot private dashboard and alert file. The [staging probe](../../quality/ops-probe.json) rejected identifying input and cleared the alarm after a fresh aggregate arrived. Its recovery window contained 902 API log entries, 126 client errors and no server errors. The application tests deliberately exercise authentication failures, validation and permission boundaries. The [response guide](../../ops/incident-response.md) covers breach triage, evidence handling, privacy requests and recovery. Independent assessment, scheduled collection and delivery to an on-call team remain open.

The [restricted database benchmark](../../quality/recovery-and-load.md) used 120 sales and 120 retries per run. A new comparison verifies the account and tenant locks while cutting ordinary SQL calls on the replay path. Four follow-up trials met the existing local p95 thresholds. One pre-change trial missed the reconnect target. The [proxy check](../../quality/private-proxy.json) measures requests through the deployed web server. A sustained capacity decision still needs dedicated hardware and a production traffic model.

Full database and browser jobs retain passing reports for seven days. The hosted runs used the standard test timeouts. A local competing workload triggered a proxy timeout during one staging run. See [acceptance](../../release/acceptance-report.md) before interpreting these checks as evidence of capacity.

The [restore drill](../../quality/postgres-restore.txt) compares 37 populated tables at migration 0023 with 93 public row policies. The restored bill retained 200 paise of cess and a matching 12-month device warranty in the claimed receipt. The OCR retry fields and index were present. The drill uses synthetic values and does not establish tax compliance. The [SQLite drill](../../../tests/test_recovery.py) validates the raster digest, skips removed proofs and refuses damaged input. The API startup path retries interrupted deletion and the OCR worker handles due private alerts.

The private stack passed 42 checks before and after restart. Recreating the stopped migration service before startup avoids the stale revision failure found on an earlier release. The [upgrade steps](../../ops/deploy.md) include this dependency. See [repeat measurements](../../quality/recovery-and-load.md) before interpreting checkout capacity.

Production startup requires secure cookies, an exact HTTPS site origin, PostgreSQL and a persistent key. Readiness checks migration 0023. Each production API and worker connection verifies the restricted role and active row security. The OCR worker rejects substituted files and retries database outages with capped delays. The [backup utility](../../ops/backup-restore.md) seals a completed archive with GnuPG and refuses damaged inputs or existing destinations. See [deployment](../../ops/deploy.md).

## Earlier work

The isolated PostgreSQL drill upgraded a seeded 0009 database, posted a sale and a fee-bearing collection, restored a custom dump to another database and compared row counts and checksums across twelve tables. See [recovery](../../ops/backup-restore.md) and [scan review](../../security/findings.csv).

## Remaining work

Complete mobile and container security review, independent application-role review, load and recovery objectives, TLS ingress, offsite encrypted backups and monitoring remain. Production deployment requires operator approval.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.

## Historical synthetic recovery and timing

The [two PostgreSQL runs](../../quality/recovery-and-load.md) tested rollback, an OCR worker exit, a database restart, storage failure, disabled sandbox callbacks, replay, and restoration of records and documents. The four-register checkout p95 of 2.14 seconds missed the 500 ms local target. The single-register repeat reached 212 ms. Reproduce with the [drill](../../../scripts/resilience_drill.py) and use the report's resource limits before comparing results.

## Checkout revision c7a962c

The checkout redeployment adds a fresh backup and restore, a full restart and two more restricted four-register trials. See the [verification record](../../quality/checkout-recovery.json). Independent approval remains open.

## API entry checks

The [operation inventory](../../architecture/endpoint-access.csv) assigns an entry condition to every published method and path. It includes 138 merchant operations, 76 account operations, two device operations, five receipt token operations, two health probes and four registration or account access operations. The [access tests](../../../tests/test_endpoint_access.py) compare these rows with the running OpenAPI schema and verify that a missing session or device credential is rejected before processing request data.

The disposable client also checks for membership rejection on all merchant operations using an account without a business. It checks the origin requirement on all 139 writes using a synthetic browser session. Run `PYTHONPATH=services/api pytest -q tests/test_endpoint_access.py` on both disposable database configurations.

When adding or changing an operation, review the entry condition and update the inventory with the method, path and operation ID. Review non-session access explicitly. Continue using the [permissions matrix](../../architecture/permissions-matrix.csv) and resource-specific tests for manager, cashier, store and document boundaries. These entry checks do not establish authorization within an authenticated account or replace independent review.
