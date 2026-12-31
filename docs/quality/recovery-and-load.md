# Checkout capacity and recovery drill

## Separating retry timings

On Linux with two virtual CPUs, Python 3.12, Node 24 and PostgreSQL 17, the [two local batches](retry-paths.json) at 3659382 made 960 synthetic retries across eight trials. Both used the restricted runtime role with 89 active policies. Each trial created its own merchant, sold one item, then used four workers to read stores and replay the same sale 120 times. Every trial retained one invoice with the expected total and a balanced trial balance. This tests idempotency under contention. New sales, independent stores, HTTPS ingress, storage faults and provisioned production hardware require separate tests.

| Batch | Direct API first | Standalone web first | Standalone web second | Direct API last |
|---|---:|---:|---:|---:|
| 1 | 192.46 | 104.78 | 149.50 | 227.70 |
| 2 | 128.14 | 332.68 | 335.91 | 260.80 |

Numbers are p95 client milliseconds for checkout retries. Three of eight trials exceeded 250 ms. On both slower web trials, API time to headers alone exceeded the target at p95. Measurements include monitoring overhead and scheduling variability. This evidence does not isolate a single cause. Preserve account and store authorization and transaction locking while investigating.

From a fresh trusted checkout with dependencies installed, use a local Docker socket and leave port 8004 free. The [profiler](../../scripts/profile_retries.py) verifies the built rewrite destination and creates its own temporary database and local servers. Run one profiler at a time.

```sh
API_ORIGIN=http://127.0.0.1:8004 npm run build
PYTHONPATH=services/api:scripts .venv/bin/python scripts/profile_retries.py > /tmp/retry-paths.json
```

The client clock covers the entire HTTP call. The API clock ends when response headers are sent. SQL time measures cursor execution, including communication with PostgreSQL. Locking statement time is a subset of SQL time and includes execution as well as waits. The remaining API time includes scheduling, other work and transaction handling. Time outside the API includes body transfer and client processing as well as any proxy. Percentiles are computed independently and cannot be added. New runs also report p99. The original batches predate that field.

## Four registers at migration 0018

The [two trials at 6908627](staging-0018.json) exercised separate PostgreSQL 17 clusters with 89 active row policies. In each trial, four registers issued 120 invoices, a reader fetched stores, a simulated outage interrupted the service and the registers replayed all sales. Database restore checks matched all recorded rows, including 120 journals and 121 stock movements per trial. No missing or duplicate rows were observed.

| Trial | Checkout | Stores | PDF | Search | Dashboard | Callback | Upload | OCR | Replay |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 421.99 | 89.78 | 222.08 | 74.75 | 77.4 | 252.85 | 81.56 | 282.68 | 121.73 |
| 2 | 511.38 | 111.29 | 83.46 | 117.84 | 75.45 | 139.9 | 126.71 | 509.83 | 447.38 |
| Local target | 500 | 250 | 250 | 250 | 250 | 250 | 250 | 2000 | 250 |

All figures are milliseconds at the 95th percentile. Trial 1 exceeded the callback target. Trial 2 exceeded the checkout and offline replay targets. Database sampling showed up to three concurrent waiters for checkout locks. It does not isolate the full cost of a request through the web service.

Two additional runs used the deployed web proxy. Four workers read the store list and replayed the same checkout 120 times per run. Each run left a single invoice. Store listing p95 was 512.91 and 603.26 ms. Retry p95 was 770.89 and 776.02 ms. Both exceeded the 250 ms target. Keep the capacity gate open. Profile transport, database and application time separately before changing account and tenant locking, which also protects session revocation and stock.

## Four registers at migration 0017

All four trials ran the API from cf1ab92 with 80 active policies on the restricted PostgreSQL role. Each used a separate database, four registers and a concurrent store reader. The table reports milliseconds at the 95th percentile. These short, in-process tests ran on a shared Linux machine. They cannot establish sustained checkout capacity at a store.

| Trial | Checkout | Stores | PDF | Search | Dashboard | Callback | Upload | OCR | Replay |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [Trial 1](identity-registers-1.json) | 363.54 | 101.02 | 60.86 | 253.1 | 88.7 | 133.54 | 230.08 | 377.22 | 167.35 |
| [Trial 2](identity-registers-2.json) | 548.46 | 143.72 | 88.81 | 96.31 | 165.6 | 230.92 | 230.16 | 341.68 | 140.98 |
| [Trial 3](identity-registers-3.json) | 332.27 | 75.81 | 100.78 | 239.59 | 128.61 | 267.09 | 92.91 | 368.81 | 309.66 |
| [Trial 4](identity-registers-4.json) | 349.28 | 56.3 | 140.35 | 163.85 | 57.32 | 118.64 | 323.92 | 367.23 | 103.25 |
| Local target | 500 | 250 | 250 | 250 | 250 | 250 | 250 | 2000 | 250 |

Trial 1 missed the search target, trial 2 missed checkout, trial 3 missed callback and replay, and trial 4 missed upload. Across 480 sales and 480 retries, the four restores matched the original records with zero lost or duplicate rows. Each trial reconciled 120 invoices, 121 movements, 120 journals, 120 points entries, eight documents and one sandbox payment with one recorded provider event. Each also tested a failed migration, unavailable storage, worker exit with a locked job, disabled sandbox callbacks and a database restart. The slowest database recovery was 1.743 seconds. The slowest worker recovery was 1.33 seconds and the slowest dump restore and comparison took 2.731 seconds. Live services and device recovery remain unverified.

Trials 1 and 2 classified only explicit SQL text containing `FOR UPDATE` as a locking call. Migration 0017 moved one account lock into the session lookup function. The [profiler](../../scripts/resilience_drill.py) in trials 3 and 4 also counts this function when the API requests a write lock. The five reads on each completed replay include both account and tenant locking. The database wait sampler is separate from this SQL classification. The correction does not change application transactions.

To reproduce, use a bootstrapped Linux checkout with Docker and run the following from the repository root.

```sh
PYTHONPATH=services/api .venv/bin/python scripts/resilience_drill.py --registers 4 --profile --sales 120
```

## Checkout at c7a962c

Use the command below for the same four-register profile. Both PostgreSQL 17 runs used 120 sales and retries with 53 active policies. Each recovery compared invoices, stock, journals, rewards, payment events and documents. There were zero request errors or missing or duplicate rows in the measured workloads. Timings are p95 in milliseconds.

| Trial | Checkout | Dashboard | Reconnect | Sandbox retries | OCR worker |
|---|---:|---:|---:|---:|---:|
| [Run 1](checkout-registers-1.json) | 1511.85 | 440.95 | 2147.45 | 1872.41 | 543.43 |
| [Run 2](checkout-registers-2.json) | 2643.09 | 194.2 | 493.31 | 190.07 | 552.44 |
| Local target | 500 | 250 | 250 | 250 | 2000 |

Both trials missed checkout and reconnect targets. The first also missed dashboard and sandbox retry targets. Store listing p95 was 377.89 ms and 562.45 ms, both over 250 ms. In the first run catalog search took 437.05 ms at p95 and receipt PDF retrieval took 251.74 ms. OCR enqueue p95 varied from 2,867.51 to 188.68 ms. Keep these measurements separate from OCR processing time.

The sampler found pending locks in 754 of 769 checkout samples and 895 of 906 on the repeat. Reconnects showed pending locks in 358 of 369 and 278 of 286 samples. These observations do not isolate the effect of host load or establish the cause of the waits. Repeat the profiles with an isolated API, a separate load generator and independent cashiers before changing transaction boundaries. Preserve last-unit serialization, session rechecks and tenant isolation.

For 120 retries each profile recorded 241 locking calls. Nonlocking calls fell from 600 on f90c4a1 to 360 per trial. The profiler observes all statements on the engine, including periodic document cleanup which can add a locking query. The isolated 200-item test measured exactly five reads for the owner retry. A second session check still occurs after the account lock. The query sets the transaction's user ID only when that session remains valid. The store query looks up any visible invoice with the same tenant-wide key. This preserves rejection of changed requests even if the merchant has access to both stores.

To repeat the proxy exercise, add `--profile-stores --revocation-cycles 20 --full-cart` to the [staging verifier](../../scripts/staging_check.py) on a private synthetic instance. The [deployment record](checkout-deployment.json) includes a 200-item comparison, startup and recovery timings. The [proxy results](checkout-proxy.json) include application and web server overhead. Separate these from the shorter in-process drills. Repeat on dedicated hardware before drawing capacity conclusions.

## Earlier four-register trials at migration 0016

The following runs used revision f90c4a1 and a disposable PostgreSQL 17 instance per trial. The API and OCR worker ran with all 53 policies active under the restricted runtime role. Run `PYTHONPATH=services/api .venv/bin/python scripts/resilience_drill.py --registers 4 --profile --sales 120` on a Linux Docker host. Timings are p95 in milliseconds.

| Trial | Checkout | Dashboard | Reconnect | Sandbox retries | OCR worker |
|---|---:|---:|---:|---:|---:|
| [First](restricted-0016-1.json) | 437.33 | 181.30 | 202.64 | 130.86 | 411.29 |
| [Second](restricted-0016-2.json) | 388.16 | 388.65 | 424.51 | 451.88 | 620.75 |
| Local target | 500 | 250 | 250 | 250 | 2000 |

**The second trial missed three latency targets.** Pending locks appeared in 309 of 317 reconnect samples and 63 of 69 sandbox retry samples. The oldest observed waits were 325.52 and 260.47 ms. Both retry lookups used an index. The profiler did not sample dashboard locks. Repeat on a dedicated host, separate queueing from query time and verify session revocation and duplicate protection after any optimization. These two trials cannot establish sustained capacity or identify one cause.

Each run reconciled 120 sales, 120 retries, 121 stock movements, 120 journals and the single accepted sandbox event. The intentional storage error rolled back, and the invalid migration left the schema and records unchanged. The recovery step compared records and eight document digests. Neither run lost or duplicated a row.

## Restricted database profiles at migration 0015

Trials 1 to 4 measured application dd2b7de. Trials 5 to 8 repeated the same workload after consolidating the user and membership lookups in 69b3f85. Each batch kept both account and tenant row locks. The separate session check runs after acquiring the account lock, so expiring a session or signing out still blocks a waiting checkout. [Regression tests](../../tests/test_session_lock.py) cover both events.

Eight independent PostgreSQL 17 trials used the same four-vCPU, 16 GiB x86-64 Cloud quota. Each used 32 products, one merchant account, one store, one buyer, 120 checkouts of one product and 120 store reads from another client during checkout. Each database restarted before all 120 sales were retried. The benchmark replayed one signed sandbox event 24 times, queued eight documents and interrupted a worker. It also checked 24 receipt PDFs, 64 searches and 40 dashboard reads per trial.

The API and OCR worker ran as grove_runtime. The drill checked the role for superuser and bypass privileges and verified that row security applied to the tables covered by all 46 public policies. The database owner ran migrations, sampling, recovery and record comparisons. Earlier drills used the owner for application requests. All eight trials kept the authorization checks, stock controls, idempotency keys and transaction boundaries used by the application.

The latency columns give p95 in milliseconds. The last column counts samples with at least one blocked database lock during checkout. Each one-register comparison also used one worker for each retry batch.

| Run | Registers | Sales/s | Checkout | Stores | Reconnect | Callback | OCR worker | Samples with lock waits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [Trial 1](restricted-4-1.json) | 4 | 24.03 | 231.39 | 45.22 | 104.32 | 197.77 | 267.33 | 374 / 380 |
| [Trial 2](restricted-1-1.json) | 1 | 19.07 | 91.19 | 36.95 | 36.42 | 36.64 | 257.42 | 0 / 494 |
| [Trial 3](restricted-4-2.json) | 4 | 23.82 | 257.5 | 48.33 | 92.15 | 90.62 | 186.56 | 361 / 367 |
| [Trial 4](restricted-4-3.json) | 4 | 24.53 | 208.76 | 37.21 | 334.84 | 81.46 | 213.47 | 356 / 364 |
| [Trial 5](restricted-new-4-1.json) | 4 | 23.39 | 270.79 | 48.68 | 81.72 | 85.49 | 266.41 | 369 / 376 |
| [Trial 6](restricted-new-1-1.json) | 1 | 26.61 | 56.29 | 29.18 | 78.86 | 35.06 | 251.67 | 0 / 369 |
| [Trial 7](restricted-new-4-2.json) | 4 | 13.87 | 470.55 | 108.43 | 105.12 | 86.47 | 256.21 | 522 / 529 |
| [Trial 8](restricted-new-4-3.json) | 4 | 24.98 | 200.71 | 39.24 | 94.76 | 83.56 | 402.49 | 362 / 368 |

All 960 checkouts and 960 retries reconciled. Each trial retained one provider event and restored all seven compared tables and eight document digests. Trial 4 missed the 250 ms replay target at 334.84 ms. In the four repeat trials after the change, p95 values met the existing local goals of less than 500 ms for checkout, 250 ms for reads and retries, and two seconds for each printed OCR job. The JSON records include throughput, error percentage, median, p95 and p99. An unexpected response stops the drill. The deliberate storage error and disabled provider are outside the timed request batches.

### Contention

The first four-register trial spent 143.67 ms at p95 on SQL calls containing FOR UPDATE, compared with 3.15 ms for other cursor calls. The single-register checkout had no waits in 494 lock samples. The retry lookup used an index scan each time. These observations identify lock contention on the shared checkout path. They do not identify the exact share of time spent on each row. Authentication and tenant locks prevent revoked users and competing tills from making conflicting changes. Keep those protections and scope any future read cache by tenant, store, permission and invalidation state. The application does not share a private sales response cache across requests.

The first replay batch used 960 ordinary cursor calls and 240 locking calls. Trial 5 used 600 ordinary calls and 240 locking calls for the same 120 retries. This reduces database round trips. Checkout latency varied across runs. The sample cannot establish a sustained speed improvement or production capacity.

The sampler reads pending locks from the disposable database every ten milliseconds plus query time. It can miss short waits. Cursor times include network and driver overhead. It saves no SQL text, inputs or user identifiers. CPU and peak memory measure the API test process. PostgreSQL block, cache and WAL counters cover checkout through reconnect and trial balance, including restart and comparison overhead. This is a short in-process workload on shared hardware. Dedicated multi-store trials, sustained traffic, provider outages and operator approval remain open.

### Web proxy

At migration 0016 a [separate private staging check](private-proxy.json) sent four concurrent clients through the web proxy. All 120 store reads returned the expected store and all 120 retries returned the original invoice with no new receipt token. Only one invoice remained. The read p95 was 230.56 ms and the replay p95 was 455.60 ms. This replay missed the 250 ms target. An earlier run of the same schema on revision 35d4cda measured 126.16 ms and 229 ms. Earlier measurements at migration 0015 were 42.14 ms and 68.97 ms. These runs used a shared host under different loads and cannot isolate the cause of the change. The earlier 30.6-second upstream delay under competing system load remains a deployment risk.

## Migration permission check

A [ninth trial](restricted-grants.json) also used the production migration command and four registers. It retained all 120 sales, replayed all 120 requests, and restored the same seven table groups and eight files. The reconnect p95 was 99.63 ms and checkout p95 was 285.53 ms. Sandbox callback retry p95 reached **300.93 ms**, above the 250 ms local target. The sampler observed pending locks in 54 of 57 callback samples. The tests do not establish the cause of the difference. Callback latency and sustained capacity remain open for operational acceptance. The local benchmark requirement covers measurement and iteration only.

### Reproduce the profiles

Run the following commands on a Linux host with cgroup v2, a local Docker Engine, PostgreSQL 17 Alpine, Tesseract and the project development dependencies. Run four registers, one register and then four registers twice more with a new output file each time. Use only a synthetic staging deployment for the proxy check.

```sh
PYTHONPATH=services/api .venv/bin/python scripts/resilience_drill.py --registers 4 --sales 120 --profile
PYTHONPATH=services/api .venv/bin/python scripts/resilience_drill.py --registers 1 --sales 120 --profile
.venv/bin/python scripts/staging_check.py --base "$PRIVATE_HTTP_BASE" --origin "$PUBLIC_WEB_URL" --revocation-cycles 20 --profile-stores
```

## Earlier measurements on f4e5674

Trial 4 is the single-register comparison. It ran between trials 1 and 2. All 160 new checkouts and all 160 reconnect retries completed without unexpected errors across four independent databases. Each trial used the same 32-product, one-store workload and four-core, 16 GiB shared Cloud quota. Every retry returned the original invoice. The service uses tenant-scoped filters and indexes, bounded reads, idempotent requests and row locking. The database selected an index scan for the retry query. No authorization or accounting controls were disabled.

| Trial | Registers | Sales/s | p50 ms | p95 ms | p99 ms | Restart s | Restore s | Worker s | Lost or duplicated |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [Trial 1](current-perf-4.json) | 4 | 11.63 | 322.61 | 468.66 | 491.80 | 0.834 | 1.219 | 0.946 | 0 |
| [Trial 2](current-repeat-2.json) | 4 | 15.44 | 232.71 | 368.60 | 385.98 | 0.829 | 2.366 | 1.075 | 0 |
| [Trial 3](current-repeat-3.json) | 4 | 16.36 | 224.64 | 359.72 | 374.60 | 1.186 | 2.076 | 1.329 | 0 |
| [Trial 4](current-perf-1.json) | 1 | 13.61 | 62.71 | 126.44 | 168.56 | 1.054 | 1.414 | 0.975 | 0 |

All three four-register trials met the local checkout p95 target of 500 ms. The 250 ms retry target failed on two reconnect trials (397.86 and 336.16 ms) and one sandbox retry trial (273.26 ms). Read p95 stayed below 250 ms and OCR processing p95 below two seconds in each run. Keep the performance review open. Profile retry lock waits and database round trips under concurrent replay before rollout.

Each JSON record includes eight workloads, driver CPU seconds, memory, PostgreSQL block and WAL counters, retry plan, fault results and seven table checks. Each run verified all eight document digests. This is a synthetic service test. Storage failure and a disabled sandbox callback simulate two specific faults. A live provider outage, physical device reconnection and offsite restore are untested.

Four writers sharing a tenant, store and buyer were slower than one writer. Lock serialization and host load may both contribute. The new scoped indexes and reduced build activity changed together, so this comparison cannot attribute the improvement to either one. Collect per-query timings and lock waits on representative multi-store hardware before setting production service objectives. The short runs do not measure sustained capacity.

## Historical baseline

The earlier [four-client run](resilience.json) missed the checkout target. A [one-client run](resilience-single.json) was faster. Both preserved their financial records. The detailed tables below refer to those earlier runs.

## Reproduction

Use Linux with cgroup v2, a local Docker Engine, PostgreSQL 17 Alpine, Python 3.12, the bootstrapped dependencies and Tesseract. Run from the repository root.

```sh
PYTHONPATH=services/api .venv/bin/python scripts/resilience_drill.py --registers 4 > /tmp/obx-four.json
PYTHONPATH=services/api .venv/bin/python scripts/resilience_drill.py --registers 1 > /tmp/obx-one.json
```

The script creates and removes its own PostgreSQL container and temporary private directory. It binds one loopback port for the full run so that the endpoint survives a restart. An earlier attempt let Docker change that port on restart and correctly failed readiness. Another attempt used an incorrect column name when inspecting the plan. Both exited without reporting a successful drill.

The two runs used the API from 8490693, a shared x86-64 Cloud workspace with a quota of four CPU cores and 16 GiB of memory, one tenant, one store, 32 products and a single buyer. Each run uses fresh synthetic data, the normal application authentication and an isolated database owner. The separate staging check exercises the restricted database role. FastAPI's test transport omits TLS, a real browser and edge latency. Each workload runs as a distinct batch. Percentiles use nearest rank, so p99 is the maximum in these small samples. Unexpected responses or wrong records abort the run.

## Historical performance on 8490693

Times are milliseconds. The first run exercised the following workloads with zero unexpected errors.

| Workload | Count | Clients | Per second | p50 | p95 | p99 |
|---|---:|---:|---:|---:|---:|---:|
| Checkout | 40 | 4 | 3.47 | 806.55 | 2135.93 | 2408.49 |
| Receipt PDF | 24 | 3 | 39.14 | 51.53 | 205.52 | 206.53 |
| Catalog search | 64 | 4 | 51.62 | 70.93 | 151.54 | 162.63 |
| Dashboard | 40 | 4 | 60.28 | 59.28 | 95.95 | 105.37 |
| Sandbox callback burst | 24 | 4 | 40.45 | 86.71 | 118.01 | 150.01 |
| Scan upload | 8 | 2 | 35.56 | 49.51 | 65.62 | 65.62 |
| OCR queue | 8 | 2 | 8.66 | 223.15 | 250.05 | 250.05 |
| Reconnect and replay | 40 | 4 | 33.54 | 98.16 | 172.90 | 221.88 |

Before restart, the API and driver consumed 10.19 CPU seconds in 17.55 seconds with peak resident memory of 167,672 KiB. This excludes PostgreSQL and Tesseract subprocess memory. PostgreSQL counted 52 block reads, 15,613 buffer hits and 225,120 bytes of WAL. Physical disk latency was outside the scope of these database counters.

The follow-up limited new sales to one client. It processed 10.91 per second at 64.46 ms median, 212.48 ms p95 and 360.10 ms p99. Replay still used four clients. The earlier four-client run overlapped other Cloud work. These samples suggest contention but cannot isolate its cause. The retry plan used an index scan on tenant and idempotency key. Search bounded the result set and the OCR worker locked one queued job at a time.

For the next dedicated run target p95 below 500 ms for checkout, below 250 ms for reads and retries, and below 2 seconds per printed OCR job. Require no incorrect or duplicated records. Capture lock wait and query durations on a larger dataset, compare stores under sustained traffic, and repeat under a fixed CPU budget. Keep tenant, session and inventory checks in place. A shared response cache for private sales data would require tenant, store, role and invalidation controls.

## Historical synthetic recovery objectives

Allow at most 60 seconds to restore API readiness or drain eight pending OCR jobs and 120 seconds to restore and compare this dataset. The recovery point objective is zero lost acknowledged records at the frozen snapshot. The script stops new writes for the dump and copies the eight validated files separately. Post-snapshot writes, offsite key recovery and disaster recovery on production volumes remain untested.

| Failure | Measured result |
|---|---|
| Database restart with existing application connections | Readiness returned in 0.933 and 1.458 seconds. Each replay returned its original invoice. |
| Worker process exit while holding a row lock | PostgreSQL released the job. Two workers drained the queue in 0.946 and 1.280 seconds, with eight distinct review records. |
| Document storage unavailable | The API returned 500 and rolled back the row. The upload succeeded on retry and a duplicate returned the same ID. |
| Disabled sandbox callback route | Missing configuration returned 409. Once enabled, one signed test event was accepted, 23 simultaneous retries were ignored, and replay after restart was ignored. No provider or money movement was involved. |
| Failed migration transaction | An intentional DDL conflict rolled back the changed version. Readiness and seven table comparisons passed. |
| Restore from a fresh dump | Restoration and comparison took 1.728 and 1.372 seconds. The script checked all eight private file digests and full rows ordered by ID for 40 invoices, 41 stock movements, 40 journals, 40 points entries, one sandbox payment, one event and eight documents. |

The [browser reconnect test](../../tests/e2e/offline-reload.spec.ts) separately simulated loss of network, reload and sync of a provisional sale. The [hosted run](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51902064362/job/160467602090) passed. Test actual partner outages and on-device replay when those services and devices are available.
