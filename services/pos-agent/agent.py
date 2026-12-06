"""Explicit file import to a durable SQLite outbox. Reads only the supplied file."""

import argparse
import hashlib
import json
import sqlite3
from pathlib import Path
from urllib.parse import urlparse

import httpx


def enqueue(database, file):
    envelope = json.loads(Path(file).read_text())
    if not isinstance(envelope, dict):
        raise ValueError("Expected a source_event_id and sale envelope")
    source_id = envelope.get("source_event_id")
    payload = envelope.get("sale")
    if not isinstance(source_id, str) or not 1 <= len(source_id) <= 100:
        raise ValueError("A unique source_event_id is required for each actual sale")
    if not isinstance(payload, dict) or not payload.get("store_id") or not payload.get("lines"):
        raise ValueError("Expected canonical checkout JSON with store_id and lines")
    fingerprint = hashlib.sha256(source_id.encode()).hexdigest()
    serialized = json.dumps(payload, sort_keys=True)
    previous = database.execute("SELECT payload FROM queue WHERE id=?", (fingerprint,)).fetchone()
    if previous and previous[0] != serialized:
        raise ValueError("Source event ID reused with different sale content")
    database.execute(
        "INSERT OR IGNORE INTO queue(id,payload,state) VALUES(?,?,?)",
        (fingerprint, serialized, "pending"),
    )
    database.commit()
    return fingerprint


def sync(database, base_url, token, tenant):
    parsed = urlparse(base_url)
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1")
    ):
        raise ValueError("Remote endpoints require HTTPS")
    with httpx.Client(timeout=15, follow_redirects=False) as client:
        for key, payload in database.execute(
            "SELECT id,payload FROM queue WHERE state='pending'"
        ).fetchall():
            try:
                response = client.post(
                    base_url.rstrip("/") + "/api/v1/pos/checkout",
                    content=payload.encode(),
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": "Bearer " + token,
                        "X-Tenant": tenant,
                        "Idempotency-Key": "pos-agent-" + key,
                    },
                )
                if response.status_code == 201:
                    database.execute(
                        "UPDATE queue SET state='acknowledged',error=NULL WHERE id=?", (key,)
                    )
                elif response.status_code < 500:
                    database.execute(
                        "UPDATE queue SET state='review',error=? WHERE id=?",
                        ("HTTP " + str(response.status_code), key),
                    )
            except httpx.TransportError:
                break
            database.commit()


if __name__ == "__main__":
    import os

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default="pos-queue.sqlite")
    parser.add_argument("--file")
    parser.add_argument("--sync", action="store_true")
    parser.add_argument("--base-url", default="http://127.0.0.1:8004")
    parser.add_argument("--tenant")
    args = parser.parse_args()
    with sqlite3.connect(args.database) as db:
        Path(args.database).chmod(0o600)
        db.execute(
            "CREATE TABLE IF NOT EXISTS queue(id TEXT PRIMARY KEY,payload TEXT NOT NULL,state TEXT NOT NULL,error TEXT)"
        )
        if args.file:
            print(enqueue(db, args.file))
        if args.sync:
            if not args.tenant or not os.getenv("GROVE_ACCESS_TOKEN"):
                raise SystemExit("Set GROVE_ACCESS_TOKEN and --tenant")
            sync(db, args.base_url, os.environ["GROVE_ACCESS_TOKEN"], args.tenant)
        print(dict(db.execute("SELECT state, count(*) FROM queue GROUP BY state")))
