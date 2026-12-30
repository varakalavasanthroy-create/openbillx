"""Exercise a disposable PostgreSQL instance. Run with PYTHONPATH=services/api on Linux."""

import argparse
import hashlib
import hmac
import json
import math
import os
import platform
import resource
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Lock

import psycopg
import psycopg.sql
from fastapi.testclient import TestClient
from sqlalchemy import event
from staging_check import sample

CLOCK = time.perf_counter


def docker(*args, **kwargs):
    return subprocess.check_output(["docker", *args], **kwargs)


def wait_database(container):
    for _ in range(90):
        if (
            subprocess.run(
                ["docker", "exec", container, "pg_isready", "-h", "127.0.0.1", "-U", "drill"],
                capture_output=True,
            ).returncode
            == 0
        ):
            return
        time.sleep(0.5)
    raise TimeoutError("The disposable database did not start")


@contextmanager
def disposable():
    # The only container touched by stop, restart, dump and removal is created here.
    if os.getenv("DOCKER_HOST", "unix:///var/run/docker.sock") != "unix:///var/run/docker.sock":
        raise RuntimeError("Use a local Docker socket")
    os.environ.pop("DOCKER_CONTEXT", None)
    os.environ["DOCKER_HOST"] = "unix:///var/run/docker.sock"
    password = secrets.token_hex(32)
    # Docker auto-published ports can move on restart. Keep one endpoint for the whole drill.
    with socket.socket() as candidate:
        candidate.bind(("127.0.0.1", 0))
        selected = candidate.getsockname()[1]
    container = (
        docker(
            "run",
            "-d",
            "-e",
            "POSTGRES_USER=drill",
            "-e",
            "POSTGRES_PASSWORD",
            "-p",
            f"127.0.0.1:{selected}:5432",
            "postgres:17-alpine",
            env={**os.environ, "POSTGRES_PASSWORD": password},
        )
        .decode()
        .strip()
    )
    try:
        wait_database(container)
        port = int(docker("port", container, "5432/tcp").decode().split(":")[-1])
        assert port == selected
        host = f"drill:{password}@127.0.0.1:{port}"
        os.environ["DATABASE_URL"] = "postgresql+psycopg://" + host + "/drill"
        yield container, "postgresql://" + host
    finally:
        docker("rm", "-fv", container)


def run_batch(count, threads, task):
    def timed(i):
        start = CLOCK()
        result = task(i)
        return 1000 * (CLOCK() - start), result

    start = CLOCK()
    with ThreadPoolExecutor(max_workers=threads) as pool:
        observed = list(pool.map(timed, range(count)))
    elapsed = CLOCK() - start
    samples = sorted(ms for ms, _ in observed)
    # Errors abort the run. A completed report cannot hide an unexpected response.
    metrics = {
        "operations": count,
        "parallel": threads,
        "error_percent": 0,
        "per_second": round(count / elapsed, 2),
    }
    for pct in (50, 95, 99):
        metrics[f"p{pct}_ms"] = round(samples[math.ceil(count * pct / 100) - 1], 2)
    return metrics, [result for _, result in observed]


def sample_waits(db, finished):
    # Sample only this disposable database. Never retain SQL, parameters, keys or session IDs.
    totals = {"samples": 0, "with_waiters": 0, "peak_waiters": 0, "oldest_observed_ms": 0.0}
    while not finished.is_set():
        row = db.execute(
            """SELECT count(*), COALESCE(max(EXTRACT(epoch FROM clock_timestamp() - waitstart) * 1000), 0)
               FROM pg_locks WHERE NOT granted AND pid IN (
                 SELECT pid FROM pg_stat_activity WHERE datname = current_database()
               )"""
        ).fetchone()
        assert row
        count, oldest = row
        totals["samples"] += 1
        totals["with_waiters"] += int(count > 0)
        totals["peak_waiters"] = max(totals["peak_waiters"], count)
        totals["oldest_observed_ms"] = max(totals["oldest_observed_ms"], round(float(oldest), 2))
        finished.wait(0.01)
    return totals


def locking_call(statement, parameters):
    """Count locks taken inside the session lookup as well as explicit row locks."""
    sql = statement.upper()
    return "FOR UPDATE" in sql or (
        "PUBLIC.GROVE_SESSION_ACCOUNT(" in sql
        and isinstance(parameters, Mapping)
        and parameters.get("writing") is True
    )


@contextmanager
def database_profile(dsn, profile):
    """Measure completed cursor calls and independently observe pending PostgreSQL locks."""
    from grove.db import engine

    lock = Lock()
    groups = {"locking": [], "other": []}

    def start(conn, cursor, statement, parameters, context, many):
        conn.info["drill_start"] = CLOCK()

    def end(conn, cursor, statement, parameters, context, many):
        duration = (CLOCK() - conn.info.pop("drill_start")) * 1000
        category = "locking" if locking_call(statement, parameters) else "other"
        with lock:
            groups[category].append(duration)

    finished = Event()
    with psycopg.connect(dsn, autocommit=True) as db, ThreadPoolExecutor(max_workers=1) as pool:
        event.listen(engine, "before_cursor_execute", start)
        event.listen(engine, "after_cursor_execute", end)
        try:
            waits = pool.submit(sample_waits, db, finished)
            yield
        finally:
            finished.set()
            event.remove(engine, "after_cursor_execute", end)
            event.remove(engine, "before_cursor_execute", start)
        profile["locks"] = waits.result()
    for group, samples in groups.items():
        samples.sort()
        profile[group] = {
            "calls": len(samples),
            "total_ms": round(sum(samples), 2),
            "p95_ms": round(samples[math.ceil(len(samples) * 0.95) - 1], 2) if samples else 0,
        }


def db_counters(dsn):
    with psycopg.connect(dsn) as db:
        row = db.execute(
            """SELECT blks_read, blks_hit, pg_wal_lsn_diff(pg_current_wal_lsn(),'0/0')
               FROM pg_stat_database WHERE datname = current_database()"""
        ).fetchone()
        assert row
        return dict(zip(("blocks_read", "buffer_hits", "wal_bytes"), map(int, row), strict=True))


def history(dsn):
    with psycopg.connect(dsn) as db:
        result = {}
        for table in (
            "invoices",
            "stock_movements",
            "journals",
            "points",
            "provider_events",
            "sandbox_payments",
            "documents",
        ):
            rows = db.execute(
                psycopg.sql.SQL("SELECT to_jsonb(r)::text FROM {} r ORDER BY id").format(
                    psycopg.sql.Identifier(table)
                )
            ).fetchall()
            result[table] = (len(rows), hashlib.sha256(json.dumps(rows).encode()).hexdigest())
        return result


def drill(client, container, host, files, registers, sales, profile):
    from grove import main

    dsn = host + "/drill"
    customer = {
        "name": "Load fixture",
        "business": "Isolated shop",
        "email": "drill@example.test",
        "password": secrets.token_urlsafe(24),
    }
    registration = client.post("/api/v1/auth/register", json=customer)
    assert registration.status_code == 201
    auth = {"Authorization": "Bearer " + registration.json()["access_token"]}
    client.cookies.clear()

    def request(path, body=None, key=None, expected=200, headers=None, **kwargs):
        h = {**auth, **(headers or {})}
        if key:
            h["Idempotency-Key"] = key
        if body is not None:
            kwargs["json"] = body
        response = client.request(
            "POST" if kwargs else "GET", "/api/v1/" + path, headers=h, **kwargs
        )
        if response.status_code != expected:
            raise RuntimeError(f"{path.split('/')[0]} returned {response.status_code}")
        return response

    store = request("stores").json()[0]["id"]
    buyer = request("customers", {"name": "Customer"}, expected=201).json()["id"]
    for i in range(32):
        item = request(
            "products",
            {"name": f"Sample {i}", "sku": f"SKU-{i:03d}", "price_minor": 10001, "tax_bps": 1800},
            expected=201,
        ).json()
    line = {"product_id": item["id"], "quantity": "1"}
    request(
        "inventory/adjust",
        {**line, "store_id": store, "reason": "Fixture", "quantity": str(sales + 60)},
        expected=201,
    )
    sale = {"store_id": store, "lines": [line], "customer_id": buyer, "tender": "external_pending"}
    stats = {}
    fault = {}
    before = db_counters(dsn)
    cpu = time.process_time()
    started = CLOCK()

    def issue(i):
        row = request("pos/checkout", sale, f"offline-{i:04d}", 201).json()
        assert row["total_minor"] == 11801
        return row

    database_samples = {}

    @contextmanager
    def observe(workload):
        if not profile:
            yield
            return
        database_samples[workload] = {}
        with database_profile(dsn, database_samples[workload]):
            yield

    def read_stores(_):
        assert [r["id"] for r in request("stores").json()] == [store]

    with observe("checkout"):
        if profile:
            with ThreadPoolExecutor(max_workers=1) as reader:
                reads = reader.submit(run_batch, sales, 1, read_stores)
                stats["checkout"], invoices = run_batch(sales, registers, issue)
                stats["store_listing"], _ = reads.result()
        else:
            stats["checkout"], invoices = run_batch(sales, registers, issue)
    assert len({r["id"] for r in invoices}) == sales

    def render(i):
        token = invoices[i]["receipt_token"]
        assert request(f"receipts/{token}/pdf").content.startswith(b"%PDF")

    def lookup(i):
        assert (
            request(f"products?q=SKU-{i % 32:03d}&limit=8").json()[0]["sku"] == f"SKU-{i % 32:03d}"
        )

    def summary(_):
        report = request("reports/summary").json()
        assert report["invoice_count"] == sales and report["gross_sales_minor"] == sales * 11801

    stats["receipt_pdf"], _ = run_batch(24, 3, render)
    stats["catalog_search"], _ = run_batch(64, 4, lookup)
    stats["dashboard"], _ = run_batch(40, 4, summary)
    payment = request(
        "payments/sandbox-intents", {"invoice_id": invoices[0]["id"]}, "pending-0001", 201
    ).json()
    raw = json.dumps(
        {
            "event_id": "replay-test",
            "payment_id": payment["id"],
            "amount_minor": 11801,
            "state": "captured",
            "timestamp": int(time.time()),
        }
    ).encode()
    secret = secrets.token_urlsafe(36)
    signature = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()

    def callback(_, expected=200):
        return request(
            "payments/sandbox-events",
            expected=expected,
            content=raw,
            headers={"X-Signature": signature, "Content-Type": "application/json"},
        ).json()

    os.environ.pop("SANDBOX_WEBHOOK_SECRET", None)
    callback(0, 409)
    os.environ["SANDBOX_WEBHOOK_SECRET"] = secret
    with observe("sandbox_retries"):
        stats["sandbox_retries"], results = run_batch(24, registers if profile else 4, callback)
    assert sum(row.get("ignored") == "duplicate" for row in results) == 23
    fault["unconfigured_provider"] = "409, then 1 accepted and 23 duplicates after configuration"

    def upload(i, expected=201):
        return request(
            "documents",
            files={"file": ("test.png", sample(f"SAMPLE {i}"), "image/png")},
            expected=expected,
        )

    # A regular file in place of the document directory forces a real write error.
    files.touch()
    upload(0, 500)
    assert request("documents").json() == []
    files.unlink()
    fault["storage_error"] = "500, rolled back, retry accepted"
    stats["ocr_enqueue"], queued = run_batch(8, 2, upload)
    ids = [r.json()["id"] for r in queued]
    assert upload(0).json()["id"] == ids[0] and len(set(ids)) == 8
    assert all(r["state"] == "pending" for r in request("documents").json())
    fault["queue_size_without_worker"] = len(ids)
    # A worker exits with its first row locked, before finishing OCR. PostgreSQL rolls back.
    crash = subprocess.run(
        [
            sys.executable,
            "-c",
            "import os; from grove import ocr; ocr.extract=lambda _:os._exit(19); ocr.run_once()",
        ]
    )
    assert crash.returncode == 19
    from grove import ocr

    recover = CLOCK()

    def drain(_):
        assert ocr.run_once()

    stats["ocr_processing"], _ = run_batch(8, 2, drain)
    assert not ocr.run_once()
    docs = request("documents").json()
    assert len(docs) == 8 and all(d["state"] == "review_required" for d in docs)
    fault["worker_recovery_seconds"] = round(CLOCK() - recover, 3)
    assert all(
        hashlib.sha256((files / d["id"]).read_bytes()).hexdigest()
        == (d["storage_digest"] or d["checksum"])
        for d in docs
    )
    assert main.FILES == files
    sql = "EXPLAIN (FORMAT JSON) SELECT * FROM invoices WHERE tenant_id=%s AND idempotency_key=%s"
    with psycopg.connect(os.environ["DATABASE_URL"].replace("+psycopg", "", 1)) as db:
        db.execute("SELECT set_config('grove.tenant_id', %s, true)", (invoices[0]["tenant_id"],))
        plan = db.execute(sql, (invoices[0]["tenant_id"], "offline-0000")).fetchone()
        assert plan
        access = plan[0][0]["Plan"]["Node Type"]
    original = history(dsn)
    assert {k: v[0] for k, v in original.items()} == {
        "invoices": sales,
        "stock_movements": sales + 1,
        "journals": sales,
        "points": sales,
        "provider_events": 1,
        "sandbox_payments": 1,
        "documents": 8,
    }
    try:
        with psycopg.connect(dsn) as db:
            db.execute("UPDATE alembic_version SET version_num='interrupted'")
            db.execute("CREATE TABLE invoices(id int)")
    except psycopg.errors.DuplicateTable:
        pass
    else:
        raise AssertionError("The simulated migration should fail")
    assert client.get("/health/ready").status_code == 200
    assert history(dsn) == original
    fault["failed_migration"] = "version and records unchanged"
    recover = CLOCK()
    docker("restart", "-t", "15", container)
    wait_database(container)
    assert client.get("/health/ready").status_code == 200
    fault["database_restart_seconds"] = round(CLOCK() - recover, 3)

    def resync(i):
        replay = issue(i)
        assert replay["replayed"] and replay["id"] == invoices[i]["id"]

    with observe("offline_reconnect"):
        stats["offline_reconnect"], _ = run_batch(sales, registers if profile else 4, resync)
    assert callback(0)["ignored"] == "duplicate"
    assert history(dsn) == original
    assert request("accounting/trial-balance").json()["balanced"]
    end = db_counters(dsn)
    usage = {
        "api_driver_cpu_seconds": round(time.process_time() - cpu, 3),
        "duration_seconds": round(CLOCK() - started, 3),
        "driver_max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "postgres_delta": {k: end[k] - v for k, v in before.items()},
        "retry_query_plan": access,
        "window": "from checkout through reconnect and trial balance",
    }

    dump = docker("exec", container, "pg_dump", "-U", "drill", "-Fc", "drill")
    documents = {p.name: p.read_bytes() for p in files.iterdir()}
    recover = CLOCK()
    docker("exec", container, "createdb", "-U", "drill", "restored")
    docker(
        "exec",
        "-i",
        container,
        "pg_restore",
        "--exit-on-error",
        "-U",
        "drill",
        "-d",
        "restored",
        input=dump,
    )
    restored = files.parent / "restored"
    restored.mkdir(mode=0o700)
    for name, data in documents.items():
        (restored / name).write_bytes(data)
    assert history(host + "/restored") == original
    assert all(
        hashlib.sha256((restored / d["id"]).read_bytes()).hexdigest()
        == (d["storage_digest"] or d["checksum"])
        for d in docs
    )
    fault["restore_and_compare_seconds"] = round(CLOCK() - recover, 3)
    fault["lost_or_duplicated_rows"] = 0
    return {
        "synthetic": True,
        "postgres_major": 17,
        "catalog_products": 32,
        "host": platform.machine(),
        "cpu_quota": Path("/sys/fs/cgroup/cpu.max").read_text().strip(),
        "memory_limit_bytes": Path("/sys/fs/cgroup/memory.max").read_text().strip(),
        "workload": stats,
        "database_profile": database_samples,
        "resources": usage,
        "recovery": fault,
        "rows_verified": {k: v[0] for k, v in original.items()},
    }


def prepare_runtime(container, host):
    """Apply the deployment roles before migrating as owner. Never benchmark as owner."""
    password = secrets.token_hex(32)
    init = Path(__file__).resolve().parents[1] / "infra/postgres/01-runtime.sh"
    docker(
        "exec",
        "-i",
        "-e",
        "GROVE_DB_PASSWORD",
        "-e",
        "POSTGRES_DB=drill",
        container,
        "sh",
        "-s",
        env={**os.environ, "GROVE_DB_PASSWORD": password},
        input=init.read_bytes(),
    )
    subprocess.run(
        [sys.executable, str(Path(__file__).with_name("migrate_runtime.py"))], check=True
    )
    address = host.rsplit("@", 1)[1]
    runtime = f"grove_runtime:{password}@{address}/drill"
    with psycopg.connect("postgresql://" + runtime) as db:
        role = db.execute(
            "SELECT NOT rolsuper AND NOT rolbypassrls FROM pg_roles WHERE rolname = current_user"
        ).fetchone()
        assert role and role[0]
        row = db.execute(
            """SELECT count(*), bool_and(row_security_active(format('%I.%I', schemaname, tablename)::regclass))
               FROM pg_policies WHERE schemaname = 'public'"""
        ).fetchone()
        assert row and row[0] > 0 and row[1]
    os.environ["DATABASE_URL"] = "postgresql+psycopg://" + runtime
    return {"role": "grove_runtime", "active_policies": row[0], "bypass": False}


def main():
    if not __debug__ or "grove.db" in sys.modules:
        raise SystemExit("Run this standalone with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registers", type=int, choices=(1, 4), default=4)
    parser.add_argument("--sales", type=int, choices=(40, 120), default=40)
    parser.add_argument(
        "--profile",
        action="store_true",
        help="Run a concurrent store reader, match retry workers to registers and sample database activity",
    )
    args = parser.parse_args()
    with disposable() as (container, host), tempfile.TemporaryDirectory() as directory:
        files = Path(directory) / "files"
        os.environ["DOCUMENT_DIR"] = str(files)
        os.environ["APP_ENV"] = "development"
        runtime = prepare_runtime(container, host)
        from grove.main import app

        with TestClient(app, raise_server_exceptions=False) as client:
            report = drill(client, container, host, files, args.registers, args.sales, args.profile)
            report["runtime"] = runtime
            print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
