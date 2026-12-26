"""Explicit file import to a durable SQLite outbox. Reads only the supplied file."""

import argparse
import csv
import hashlib
import json
import re
import sqlite3
from pathlib import Path
from urllib.parse import urlparse

import httpx

COLUMNS = [
    "source_event_id",
    "store_id",
    "product_id",
    "quantity",
    "price_minor",
    "tax_bps",
    "tax_inclusive",
    "place_of_supply",
    "tender",
]


def csv_sale(source):
    rows = csv.DictReader(source)
    if rows.fieldnames != COLUMNS:
        raise ValueError("Expected the canonical CSV header")
    lines = []
    seen = set()
    identity = None
    for row in rows:
        if None in row or not all(row.values()) or len(lines) >= 200:
            raise ValueError("One complete sale of up to 200 lines is required")
        current = tuple(
            row[k] for k in ("source_event_id", "store_id", "place_of_supply", "tender")
        )
        if identity is not None and current != identity:
            raise ValueError("Do not mix transactions")
        identity = current
        if (
            row["product_id"] in seen
            or not re.fullmatch(r"[0-9]{2}", row["place_of_supply"])
            or row["tender"] not in ("cash", "external_pending")
            or row["tax_inclusive"] not in ("true", "false")
            or not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,3})?", row["quantity"])
            or not re.fullmatch(r"[0-9]{1,9}", row["price_minor"])
            or not re.fullmatch(r"[0-9]{1,5}", row["tax_bps"])
        ):
            raise ValueError("Invalid or duplicate CSV line")
        seen.add(row["product_id"])
        lines.append(
            {
                "product_id": row["product_id"],
                "quantity": row["quantity"],
                "quote": {
                    "price_minor": int(row["price_minor"]),
                    "tax_bps": int(row["tax_bps"]),
                    "tax_inclusive": row["tax_inclusive"] == "true",
                },
            }
        )
    if identity is None:
        raise ValueError("Empty CSV")
    event, store, place, tender = identity
    return {
        "source_event_id": event,
        "sale": {"store_id": store, "lines": lines, "place_of_supply": place, "tender": tender},
    }


def enqueue(database, file):
    from decimal import Decimal

    file = Path(file)
    if file.is_symlink() or not file.is_file() or file.stat().st_size > 1024 * 1024:
        raise ValueError("Select a regular file up to 1 MiB")
    with file.open(encoding="utf-8-sig", newline="") as source:
        envelope = csv_sale(source) if file.suffix.lower() == ".csv" else json.load(source)
    if not isinstance(envelope, dict):
        raise ValueError("Expected a source_event_id and sale envelope")
    source_id = envelope.get("source_event_id")
    payload = envelope.get("sale")
    if not isinstance(source_id, str) or not 1 <= len(source_id) <= 100:
        raise ValueError("A unique source_event_id is required for each actual sale")
    if not isinstance(payload, dict) or not payload.get("store_id") or not payload.get("lines"):
        raise ValueError("Expected canonical checkout JSON with store_id and lines")
    if not isinstance(payload["lines"], list) or len(payload["lines"]) > 200:
        raise ValueError("Invalid checkout lines")
    for line in payload["lines"]:
        if not isinstance(line, dict) or not line.get("product_id"):
            raise ValueError("Product required")
        qty = str(line.get("quantity"))
        if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,3})?", qty) or not 0 < Decimal(qty) <= 100000:
            raise ValueError("Invalid quantity")
        if file.suffix.lower() == ".csv" and (
            line["quote"]["price_minor"] > 100000000 or line["quote"]["tax_bps"] > 10000
        ):
            raise ValueError("Quotation is out of range")
    fingerprint = hashlib.sha256(source_id.encode()).hexdigest()
    serialized = json.dumps(payload, sort_keys=True)
    database.execute(
        "INSERT OR IGNORE INTO queue(id,payload,state) VALUES(?,?,?)",
        (fingerprint, serialized, "pending"),
    )
    saved = database.execute("SELECT payload FROM queue WHERE id=?", (fingerprint,)).fetchone()
    if saved[0] != serialized:
        database.rollback()
        raise ValueError("Source event ID reused with different sale content")
    database.commit()
    return fingerprint


def sync(database, base_url, token, tenant):
    parsed = urlparse(base_url)
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1")
    ):
        raise ValueError("Remote endpoints require HTTPS")
    if parsed.username or parsed.password or parsed.query or parsed.fragment or not tenant:
        raise ValueError("Choose a plain API origin and a tenant")
    binding = json.dumps([base_url.rstrip("/"), tenant])
    with database:
        database.execute(
            "CREATE TABLE IF NOT EXISTS binding (id INTEGER PRIMARY KEY,scope TEXT NOT NULL)"
        )
        database.execute("INSERT OR IGNORE INTO binding VALUES(1,?)", (binding,))
        if database.execute("SELECT scope FROM binding WHERE id=1").fetchone()[0] != binding:
            raise ValueError("Use a separate queue for each API and tenant")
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
                elif response.status_code in (401, 403, 408, 429) or response.status_code >= 500:
                    # Resume on the next explicit sync, preserving every pending request.
                    break
                else:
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
