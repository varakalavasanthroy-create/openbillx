"""Compare a transaction-consistent local PostgreSQL dump with a fresh isolated database."""

import hashlib
import json
import os
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

TABLES = ("invoices", "journals", "stock_movements", "inventory_events")


def fingerprint(connection):
    result = {}
    for table in TABLES:
        checksum = hashlib.sha256()
        count = 0
        statement = sql.SQL("SELECT to_jsonb(t)::text FROM {} t ORDER BY id").format(
            sql.Identifier("public", table)
        )
        with connection.cursor(name="restore_check") as cursor:
            cursor.execute(statement)
            for (row,) in cursor:
                data = row.encode("utf-8")
                checksum.update(len(data).to_bytes(8, "big"))
                checksum.update(data)
                count += 1
        result[table] = {"rows": count, "sha256": checksum.hexdigest()}
    return result


def drill(dsn):
    url = make_url(dsn)
    if url.get_backend_name() != "postgresql" or url.host not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("Use an isolated, local PostgreSQL rehearsal cluster")
    if not url.database or not url.username or url.query:
        raise ValueError("Specify a local database and role without connection options")
    target = "obx_drill_" + secrets.token_hex(12)
    dump = shutil.which("pg_dump")
    restore = shutil.which("pg_restore")
    if not dump or not restore:
        raise RuntimeError("Install compatible PostgreSQL client tools")
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PGUSER": url.username,
        "PGHOST": url.host,
        "PGPORT": str(url.port or 5432),
        "PGDATABASE": url.database,
        "PGCONNECT_TIMEOUT": "10",
    }
    if url.password:
        env["PGPASSWORD"] = url.password

    def connect(database, autocommit=False):
        return psycopg.connect(
            dbname=database, user=url.username, password=url.password, host=url.host,
            port=url.port or 5432, connect_timeout=10, autocommit=autocommit,
            options="-c timezone=UTC -c search_path=public,pg_catalog",
        )

    with tempfile.TemporaryDirectory(prefix="obx-drill-") as tmp:
        archive = str(Path(tmp) / "backup.dump")
        with connect(url.database) as source:
            source.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            exported = source.execute("SELECT pg_export_snapshot()").fetchone()
            if not exported:
                raise RuntimeError("Could not export a PostgreSQL snapshot")
            snapshot = exported[0]
            before = fingerprint(source)
            subprocess.run(
                [dump, "-Fc", "--no-password", "--snapshot", snapshot, "-f", archive],
                check=True, timeout=600, env=env,
            )
        with connect("postgres", True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(target)))
            try:
                subprocess.run(
                    [restore, "--no-owner", "--no-privileges", "--no-password",
                     "--exit-on-error", "-d", target, archive],
                    env={**env, "PGDATABASE": target}, check=True, timeout=600,
                )
                with connect(target) as restored:
                    after = fingerprint(restored)
                if before != after:
                    raise RuntimeError("Restored row counts or ordered SHA-256 checksums differ")
                if any(row["rows"] == 0 for row in before.values()):
                    raise RuntimeError("Seed all four tables before recording a recovery result")
                return before
            finally:
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(target)))


if __name__ == "__main__":
    print(json.dumps(drill(os.environ["DRILL_DATABASE_URL"]), indent=2, sort_keys=True))
