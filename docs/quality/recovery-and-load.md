# Checkout capacity and recovery drill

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
