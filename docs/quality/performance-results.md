# Synthetic checkout results

The [recorded run](performance.json) used 40 distinct sale keys, one SKU and four concurrent clients against SQLite on Linux x86-64. All 40 requests returned 201. Elapsed time was 8.056 seconds, or 4.97 checkouts per second. Median latency was 135.53 ms, p95 was 3,123.21 ms, and the slowest request took 5,118.86 ms.

The test ran during other package and database checks in a shared four-vCPU workspace. Run `.venv/bin/python scripts/benchmark.py` against a disposable local API on port 8004. This small workload cannot predict production capacity. Repeat on dedicated hardware with mixed operations, sustained arrivals, contention and tail-latency targets before setting an SLO.

The later [PostgreSQL measurements](recovery-and-load.md) include eight workloads, observed resource consumption, restore times and a repeat with a single checkout client. The initial four-client p95 missed the local target. The latest comparison uses the deployed database role, a threefold increase in the number of checkouts and a concurrent store reader. All four follow-up trials met the local targets. See the [per-trial measurements and limitations](recovery-and-load.md).
