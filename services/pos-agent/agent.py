"""Explicit file import to a durable SQLite outbox. Select one file or a dedicated drop directory."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import stat
from contextlib import closing
from decimal import Decimal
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
    rows = csv.DictReader(source, strict=True)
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


LIMIT = 1024 * 1024
PRINT_HEADER = b"\x1b@OpenBillX test sale v1\n"
PRINT_END = b"\x1dV\x00"


def reject_duplicate_keys(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Repeated JSON field")
    return fields


def identifier(value):
    return (
        isinstance(value, str)
        and 1 <= len(value) <= 100
        and value.isprintable()
        and value == value.strip()
    )


def validate(envelope):
    if not isinstance(envelope, dict) or set(envelope) != {"source_event_id", "sale"}:
        raise ValueError("Expected exactly one sale envelope")
    payload = envelope["sale"]
    if not identifier(envelope["source_event_id"]):
        raise ValueError("Unique source event required")
    if (
        not isinstance(payload, dict)
        or payload.keys()
        - {"store_id", "lines", "place_of_supply", "customer_id", "coupon", "tender"}
        or not identifier(payload.get("store_id"))
        or (payload.get("customer_id") is not None and not identifier(payload["customer_id"]))
        or payload.get("tender", "cash") not in ("cash", "external_pending")
        or not isinstance(payload.get("place_of_supply", "36"), str)
        or not re.fullmatch("[0-9]{2}", payload.get("place_of_supply", "36"))
        or not isinstance(payload.get("lines"), list)
        or not 1 <= len(payload["lines"]) <= 200
    ):
        raise ValueError("Invalid sale")
    coupon = payload.get("coupon")
    if coupon is not None and (
        not isinstance(coupon, str) or not re.fullmatch("[0-9a-f]{32}", coupon)
    ):
        raise ValueError("Invalid coupon")
    seen = set()
    for line in payload["lines"]:
        if (
            not isinstance(line, dict)
            or line.keys() - {"product_id", "quantity", "quote", "discount_minor"}
            or not identifier(line.get("product_id"))
            or line["product_id"] in seen
        ):
            raise ValueError("Missing or repeated product")
        seen.add(line["product_id"])
        qty = str(line.get("quantity"))
        if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,3})?", qty) or not 0 < Decimal(qty) <= 100000:
            raise ValueError("Invalid quantity")
        discount = line.get("discount_minor", 0)
        if type(discount) is not int or discount < 0:
            raise ValueError("Invalid discount")
        quote = line.get("quote")
        if quote is not None and (
            not isinstance(quote, dict)
            or set(quote) != {"price_minor", "tax_bps", "tax_inclusive"}
            or type(quote["price_minor"]) is not int
            or not 0 <= quote["price_minor"] <= 100000000
            or type(quote["tax_bps"]) is not int
            or not 0 <= quote["tax_bps"] <= 10000
            or not isinstance(quote["tax_inclusive"], bool)
        ):
            raise ValueError("Invalid quotation")
    return envelope


def check_path(path):
    # Import only from a merchant-controlled directory. Never follow links into another folder.
    if any(p.is_symlink() or p.is_junction() for p in (path, *path.parents)):
        raise ValueError("Select a local path without links")


def read_file(file):
    check_path(file)
    if not file.is_file():
        raise ValueError("Select a regular file")
    with file.open("rb") as source:
        details = os.fstat(source.fileno())
        if not stat.S_ISREG(details.st_mode) or details.st_nlink != 1:
            raise ValueError("Select a regular file")
        raw = source.read(LIMIT + 1)
    if not raw or len(raw) > LIMIT:
        raise ValueError("Select a nonempty file up to 1 MiB")
    return raw


def parse_print(file):
    """Offline test fixture only. Nothing is spooled, executed or queued."""
    raw = read_file(file)
    if not raw.startswith(PRINT_HEADER) or not raw.endswith(PRINT_END):
        raise ValueError("Expected OpenBillX test sale v1")
    body = raw[len(PRINT_HEADER) : -len(PRINT_END)]
    if any(byte not in (10, 13) and not 32 <= byte <= 126 for byte in body):
        raise ValueError("Unexpected printer command")
    return validate(csv_sale(io.StringIO(body.decode("ascii"), newline="")))


def parse_sale(raw, suffix):
    text = raw.decode("utf-8-sig")
    if suffix == ".csv":
        return validate(csv_sale(io.StringIO(text, newline="")))
    if suffix == ".json":
        return validate(json.loads(text, object_pairs_hook=reject_duplicate_keys))
    raise ValueError("Choose a JSON or CSV export")


def store(database, envelope):
    source_id = envelope["source_event_id"]
    payload = envelope["sale"]
    fingerprint = hashlib.sha256(source_id.encode()).hexdigest()
    serialized = json.dumps(payload, sort_keys=True, allow_nan=False)
    with database:
        result = database.execute(
            "INSERT OR IGNORE INTO queue(id,payload,state) VALUES(?,?,?)",
            (fingerprint, serialized, "pending"),
        )
        saved = database.execute("SELECT payload FROM queue WHERE id=?", (fingerprint,)).fetchone()
        if saved[0] != serialized:
            raise ValueError("Source event ID reused with different sale content")
    return fingerprint, bool(result.rowcount)


def enqueue(database, file):
    file = Path(file)
    return store(database, parse_sale(read_file(file), file.suffix.lower()))[0]


def ingest_drop(database, folder):
    """One bounded pass. The merchant retains and corrects the original exports."""
    check_path(folder)
    if not folder.is_dir():
        raise ValueError("Select a dedicated export folder")
    files = []
    for entry in folder.iterdir():
        if entry.name.endswith((".ready.csv", ".ready.json")):
            files.append(entry)
            if len(files) > 100:
                raise ValueError("Select at most 100 ready files")
    counts = dict(queued=0, duplicates=0, rejected=0)
    for entry in sorted(files):
        try:
            raw = read_file(entry)
        except (OSError, ValueError):
            counts["rejected"] += 1
            continue
        try:
            _, created = store(database, parse_sale(raw, entry.suffix))
        except (ValueError, csv.Error, RecursionError):
            counts["rejected"] += 1
            # Track rejected content without retaining its path or customer information.
            with database:
                database.execute("CREATE TABLE IF NOT EXISTS quarantine(digest TEXT PRIMARY KEY)")
                database.execute(
                    "INSERT OR IGNORE INTO quarantine VALUES(?)", (hashlib.sha256(raw).hexdigest(),)
                )
        else:
            counts["queued" if created else "duplicates"] += 1
    return counts


def sync(database, base_url, token, tenant):
    parsed = urlparse(base_url)
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1")
    ):
        raise ValueError("Remote endpoints require HTTPS")
    if (
        not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in ("", "/")
        or not identifier(tenant)
    ):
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--file", type=Path)
    source.add_argument("--drop", type=Path)
    source.add_argument("--test-print", type=Path)
    parser.add_argument("--sync", action="store_true")
    parser.add_argument("--base-url", default="http://127.0.0.1:8004")
    parser.add_argument("--tenant")
    args = parser.parse_args()
    if args.test_print:
        if args.sync or args.database or args.tenant:
            parser.error("Test print is offline only")
        sale = parse_print(args.test_print)
        print(json.dumps({"fixture_lines": len(sale["sale"]["lines"]), "queued": 0}))
        return 0
    if args.sync and (not args.tenant or not os.getenv("GROVE_ACCESS_TOKEN")):
        parser.error("Set GROVE_ACCESS_TOKEN and --tenant")
    path = args.database or Path("pos-queue.sqlite")
    check_path(path)
    if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError("Choose an unshared private database file")
    if args.file and path.resolve() == args.file.resolve():
        raise ValueError("Choose a separate database")
    if args.drop and path.resolve().is_relative_to(args.drop.resolve()):
        raise ValueError("Keep the queue outside the export folder")
    if not path.exists():
        path.touch(mode=0o600, exist_ok=False)
    path.chmod(0o600)
    with closing(sqlite3.connect(path)) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS queue(id TEXT PRIMARY KEY,payload TEXT NOT NULL,state TEXT NOT NULL,error TEXT)"
        )
        if args.file:
            enqueue(db, args.file)
        if args.drop:
            counts = ingest_drop(db, args.drop)
            print(json.dumps(counts))
            if counts["rejected"]:
                return 2
        if args.sync:
            sync(db, args.base_url, os.environ["GROVE_ACCESS_TOKEN"], args.tenant)
        states = dict(db.execute("SELECT state, count(*) FROM queue GROUP BY state"))
        print(json.dumps(states))
        if args.sync and (states.get("pending") or states.get("review")):
            return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (
        ValueError,
        csv.Error,
        RecursionError,
        OSError,
        sqlite3.Error,
        httpx.HTTPError,
        httpx.InvalidURL,
    ):
        raise SystemExit(
            "Import or sync failed. Check the selected files, private queue and settings."
        )
