"""A small synthetic checkout benchmark restricted to a local API."""

import concurrent.futures
import json
import platform
import secrets
import statistics
import time

import httpx

base = "http://127.0.0.1:8004"
with httpx.Client(base_url=base, timeout=30) as client:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Benchmark Fixture",
            "email": secrets.token_hex(8) + "@example.test",
            "password": secrets.token_urlsafe(24),
            "business": "Synthetic benchmark only",
        },
    )
    response.raise_for_status()
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    store = client.get("/api/v1/stores", headers=headers).json()[0]
    product = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "sku": "BENCH",
            "name": "Synthetic benchmark item",
            "price_minor": 10001,
            "tax_bps": 1800,
        },
    ).json()
    client.post(
        "/api/v1/inventory/adjust",
        headers=headers,
        json={
            "store_id": store["id"],
            "product_id": product["id"],
            "quantity": "100",
            "reason": "Synthetic benchmark stock",
        },
    )
    sale = {"store_id": store["id"], "lines": [{"product_id": product["id"], "quantity": "0.125"}]}

    def issue(index):
        started = time.perf_counter()
        result = client.post(
            "/api/v1/pos/checkout",
            headers={**headers, "Idempotency-Key": f"benchmark-{index:08d}"},
            json=sale,
        )
        return ((time.perf_counter() - started) * 1000, result.status_code)

    start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(issue, range(40)))
    duration = time.perf_counter() - start
latencies = sorted(x[0] for x in results)
summary = {
    "system": platform.platform(),
    "processor": platform.machine(),
    "requests": len(results),
    "concurrency": 4,
    "successes": sum(x[1] == 201 for x in results),
    "elapsed_seconds": round(duration, 3),
    "requests_per_second": round(len(results) / duration, 2),
    "p50_ms": round(statistics.median(latencies), 2),
    "p95_ms": round(latencies[int(len(latencies) * 0.95) - 1], 2),
    "p99_ms": round(latencies[-1], 2),
    "limitations": "Small synthetic local SQLite workload. This establishes no production capacity or SLO.",
}
open("docs/quality/performance.json", "w").write(json.dumps(summary, indent=2) + "\n")
print(json.dumps(summary))
