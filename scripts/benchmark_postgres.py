"""Measure synthetic in-process HTTP checkout against an isolated local PostgreSQL 17 DB."""

import json
import os
import secrets
import statistics
import time
from concurrent.futures import ThreadPoolExecutor

import psycopg
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from psycopg import sql
from sqlalchemy.engine import make_url


def measure(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "business": "Benchmark",
            "name": "Synthetic Owner",
            "email": "load@example.test",
            "password": secrets.token_urlsafe(24),
        },
    )
    response.raise_for_status()
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    store = client.get("/api/v1/stores", headers=headers).json()[0]["id"]
    product = client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "Benchmark item", "sku": "T", "price_minor": 10001, "tax_bps": 1800},
    )
    product.raise_for_status()
    item = product.json()["id"]
    client.post(
        "/api/v1/inventory/adjust",
        headers=headers,
        json={
            "store_id": store,
            "product_id": item,
            "quantity": "100",
            "reason": "Synthetic stock",
        },
    ).raise_for_status()

    def issue(index):
        started = time.perf_counter()
        result = client.post(
            "/api/v1/pos/checkout",
            headers={**headers, "Idempotency-Key": f"benchmark-{index:08d}"},
            json={"store_id": store, "lines": [{"product_id": item, "quantity": "0.125"}]},
        )
        result.raise_for_status()
        return (time.perf_counter() - started) * 1000, result.json()["id"]

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        observations = list(pool.map(issue, range(40)))
    seconds = time.perf_counter() - started
    unique = len({value for _, value in observations})
    if unique != 40 or issue(0)[1] != observations[0][1]:
        raise RuntimeError("Checkout or replay identity mismatch")
    times = sorted(t for t, _ in observations)
    return {
        "requests": len(times),
        "unique_invoices": unique,
        "replay_verified": True,
        "concurrency": 4,
        "requests_per_second": round(len(times) / seconds, 2),
        "p50_ms": round(statistics.median(times), 2),
        "p95_ms": round(times[37], 2),
        "p99_ms": round(times[-1], 2),
        "scope": "Synthetic TestClient with an isolated owner database on PostgreSQL 17. Excludes network, printing and production role overhead.",
    }


def main():
    url = make_url(os.environ["TEST_DATABASE_URL"])
    if (
        url.drivername != "postgresql+psycopg"
        or url.host not in ("127.0.0.1", "localhost")
        or url.database != "grove_test"
        or not url.username
        or url.query
    ):
        raise ValueError(
            "Provide a local, disposable grove_test cluster without connection options"
        )
    target = "obx_load_" + secrets.token_hex(12)
    with psycopg.connect(
        host=url.host,
        port=url.port or 5432,
        user=url.username,
        password=url.password,
        dbname="postgres",
        connect_timeout=10,
        autocommit=True,
    ) as admin:
        if admin.info.server_version // 10000 != 17:
            raise ValueError("PostgreSQL 17 required")
        admin.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(target))
        )
        try:
            os.environ["DATABASE_URL"] = url.set(database=target).render_as_string(
                hide_password=False
            )
            command.upgrade(Config("alembic.ini"), "head")
            from grove import db
            from grove.main import app

            with TestClient(app) as client:
                print(json.dumps(measure(client)))
            db.engine.dispose()
        finally:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(target)))


if __name__ == "__main__":
    main()
