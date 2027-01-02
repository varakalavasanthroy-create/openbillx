"""Run from a fresh checkout after building Next against http://127.0.0.1:8004.
Use PYTHONPATH=services/api:scripts and Python 3.12. Run in isolation on a Linux Docker host.
"""

import json
import os
import secrets
import socket
import subprocess
import tempfile
import threading
import time
from contextvars import ContextVar
from pathlib import Path

import httpx
import uvicorn
from resilience_drill import disposable, prepare_runtime
from sqlalchemy import event
from staging_check import store_probe

clock = time.perf_counter
ctx: ContextVar[dict[str, float] | None] = ContextVar("probe", default=None)


def quantiles(xs):
    """Nearest ranks for a non-empty batch, with rounding after sorting."""
    v = sorted(xs)
    n = len(v)
    if not n:
        raise ValueError("Cannot summarize an empty batch")
    return {
        k: round(v[(n * p - 1) // 100], 2)
        for k, p in (("median", 50), ("p95", 95), ("p99", 99), ("max", 100))
    }


def trial(mode, port, samples):
    with httpx.Client(
        base_url="http://127.0.0.1:" + str(port), timeout=30, trust_env=False
    ) as client:
        results = {"stores": [], "replay": []}

        def request(method, path, headers=None, expected=200, **options):
            t = clock()
            resp = client.request(method, "/api/v1" + path, headers=headers, **options)
            elapsed = (clock() - t) * 1000
            assert resp.status_code == expected, (method, path, resp.status_code)
            assert "no-store" in resp.headers["cache-control"]
            if active and path in ("/stores", "/pos/checkout"):
                key = resp.headers["X-Request-ID"]
                stats = samples.pop(key)
                results["replay" if method == "POST" else "stores"].append(
                    {
                        "client_ms": elapsed,
                        "api_ms": stats["api"],
                        "sql_ms": stats["sql"],
                        "query_count": stats["count"],
                        "other_api_ms": stats["api"] - stats["sql"],
                        "outside_api_ms": elapsed - stats["api"],
                        "lock_queries_ms": stats["locks"],
                    }
                )
            return resp

        active = False
        reg = request(
            "POST",
            "/auth/register",
            None,
            201,
            json={
                "business": "Synthetic store",
                "name": "Synthetic operator",
                "email": secrets.token_hex(12) + "@example.test",
                "password": secrets.token_urlsafe(32),
            },
        )
        client.cookies.clear()
        shop = {"Authorization": "Bearer " + reg.json()["access_token"]}
        store = request("GET", "/stores", shop).json()[0]
        product = request(
            "POST",
            "/products",
            shop,
            201,
            json={"sku": "TEA", "name": "Tea", "price_minor": 10001, "tax_bps": 1800},
        ).json()
        line = {"product_id": product["id"], "quantity": "1"}
        request(
            "POST",
            "/inventory/adjust",
            shop,
            201,
            json={
                **line,
                "store_id": store["id"],
                "quantity": "2",
                "reason": "Opening",
            },
        )
        customer = request("POST", "/customers", shop, 201, json={"name": "Synthetic buyer"}).json()
        data = {"store_id": store["id"], "lines": [line], "customer_id": customer["id"]}
        headers = {**shop, "Idempotency-Key": secrets.token_hex(16)}
        invoice = request("POST", "/pos/checkout", headers, 201, json=data).json()
        assert invoice["total_minor"] == 11801 and not invoice.get("replayed")
        active = True
        checked = store_probe(request, shop, headers, data, invoice, store)
        active = False
        assert request("GET", "/accounting/trial-balance", shop).json()["balanced"]
        summary = {}
        for action, rows in results.items():
            assert len(rows) == 120
            summary[action] = {k: quantiles(x[k] for x in rows) for k in rows[0]}
            summary[action]["over_250_ms"] = sum(x["client_ms"] > 250 for x in rows)
        return {
            "path": mode,
            "measurements": summary,
            "balanced": True,
            "probe": checked,
        }


def verify_target(manifest: Path):
    rules = json.loads(manifest.read_bytes())["rewrites"]
    targets = [(r["source"], r["destination"]) for group in rules.values() for r in group]
    if targets != [("/api/:path*", "http://127.0.0.1:8004/api/:path*")]:
        raise SystemExit("Rebuild the local standalone server against the loopback API")


def main():
    if not __debug__:
        raise SystemExit("Run without optimization to enable billing assertions")
    verify_target(Path("apps/web/.next/standalone/apps/web/.next/routes-manifest.json"))
    samples = {}
    with (
        socket.socket() as sock,
        disposable() as (container, host),
        tempfile.TemporaryDirectory() as folder,
    ):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", 8004))
        sock.listen(64)
        os.environ["DOCUMENT_DIR"] = folder
        os.environ["APP_ENV"] = "development"
        runtime = prepare_runtime(container, host)
        from grove.db import engine
        from grove.main import app

        # Each ASGI request owns a separate counter, inherited by its FastAPI worker thread.
        # Capture elapsed cursor time only. Do not retain SQL parameters or statements.
        @event.listens_for(engine, "before_cursor_execute")
        def start(conn, cursor, stmt, params, context, many):
            context.probe_t0 = clock()

        @event.listens_for(engine, "after_cursor_execute")
        def end(conn, cursor, stmt, params, context, many):
            row = ctx.get()
            if row is not None and "api" not in row:
                dt = (clock() - context.probe_t0) * 1000
                row["sql"] += dt
                row["count"] += 1
                if "FOR UPDATE" in stmt.upper() or "FOR SHARE" in stmt.upper():
                    row["locks"] += dt

        async def measured(scope, receive, send):
            if scope["type"] != "http":
                return await app(scope, receive, send)
            begin = clock()
            record = {"sql": 0.0, "count": 0, "locks": 0.0}
            token = ctx.set(record)

            async def forward(message):
                if message["type"] == "http.response.start":
                    key = dict(message["headers"])[b"x-request-id"].decode()
                    record["api"] = (clock() - begin) * 1000
                    # Only measure API work up to response headers. Body transfer is in the remainder.
                    samples[key] = record.copy()
                await send(message)

            try:
                return await app(scope, receive, forward)
            finally:
                ctx.reset(token)

        server = uvicorn.Server(
            uvicorn.Config(measured, interface="asgi3", log_level="error", access_log=False)
        )
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        with socket.socket() as tmp:
            tmp.bind(("127.0.0.1", 0))
            port = tmp.getsockname()[1]
        node = subprocess.Popen(
            ["node", ".next/standalone/apps/web/server.js"],
            cwd="apps/web",
            env={
                "PATH": os.environ["PATH"],
                "NEXT_TELEMETRY_DISABLED": "1",
                "PORT": str(port),
                "HOSTNAME": "127.0.0.1",
            },
            stdout=subprocess.DEVNULL,
        )
        try:
            for _ in range(100):
                if node.poll() is not None:
                    raise RuntimeError("The standalone web process exited during startup")
                if server.started:
                    try:
                        if (
                            httpx.get(
                                f"http://127.0.0.1:{port}/api/v1/me", trust_env=False
                            ).status_code
                            == 401
                        ):
                            break
                    except httpx.TransportError:
                        pass
                time.sleep(0.15)
            else:
                raise TimeoutError("Loopback deployment did not start")
            trials = [
                trial(mode, 8004 if mode == "direct" else port, samples)
                for mode in ("direct", "proxy", "proxy", "direct")
            ]
            print(
                json.dumps(
                    {"synthetic": True, "postgres_runtime": runtime, "trials": trials},
                    indent=2,
                )
            )
        finally:
            node.terminate()
            node.wait(timeout=15)
            server.should_exit = True
            worker.join(timeout=15)


if __name__ == "__main__":
    main()
