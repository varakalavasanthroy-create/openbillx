"""Explicit, encrypted, single-store file queue. One operator action per invocation."""

import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import time
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path

import httpx
from agent import check_path, parse_sale, read_file
from cryptography.fernet import Fernet, InvalidToken

MAX_BYTES = 8 * 1024 * 1024
MAX_ITEMS = 500
TRIES = 6


def check_id(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{32}", value):
        raise ValueError("Expected an opaque ID")
    return value


def origin(value):
    if not re.fullmatch(r"https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?/?", value):
        raise ValueError("Expected an API origin without a path")
    parsed = httpx.URL(value)
    if not parsed.host or (
        parsed.scheme != "https" and parsed.host not in ("127.0.0.1", "localhost")
    ):
        raise ValueError("Remote service requires HTTPS")
    return value.rstrip("/")


def authorization(token):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{32,128}", token):
        raise ValueError("Missing credential")
    return {"Authorization": "Bearer " + token}


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


@contextmanager
def transaction(db, cipher):
    """Use SQLite for writer serialization and recovery. Persist only authenticated ciphertext."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        current = db.execute("SELECT sealed FROM vault WHERE slot=1").fetchone()
        state = json.loads(cipher.decrypt(current[0])) if current else {}
        original = encode(state)
        yield state
        updated = encode(state)
        if updated == original:
            return
        if len(updated) > MAX_BYTES:
            raise ValueError("Archive this queue before accepting further items")
        db.execute(
            "INSERT OR REPLACE INTO vault(slot,sealed) VALUES(1,?)", (cipher.encrypt(updated),)
        )


@contextmanager
def vault(path, create=False):
    check_path(path)
    cipher = Fernet(os.environ.get("OPENBILLX_QUEUE_KEY", "").encode())
    if not path.exists():
        if not create:
            raise ValueError("Pair the device first")
        path.touch(mode=0o600, exist_ok=False)
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("Use a private local file")
    path.chmod(0o600)
    with closing(sqlite3.connect(path, timeout=10)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables and tables != {"vault"}:
            raise ValueError("A separate encrypted queue is required")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute(
            "CREATE TABLE IF NOT EXISTS vault(slot INTEGER PRIMARY KEY CHECK(slot=1),sealed BLOB NOT NULL)"
        )
        yield db, cipher


def pair(state, client, base, tenant, store, code, operator, replace=False):
    """Confirm the operator, API and location before consuming a short-lived code."""
    base = origin(base)
    expected = dict(base=base, tenant_id=check_id(tenant), store_id=check_id(store))
    if bool(state) != replace or (state and any(state[k] != v for k, v in expected.items())):
        raise ValueError("Re-pair only with the original origin and location")
    actor = (
        client.get(base + "/api/v1/me", headers=authorization(operator)).raise_for_status().json()
    )
    expected["actor_id"] = check_id(actor["user"]["id"])
    if state and state["actor_id"] != expected["actor_id"]:
        raise ValueError("Use the original operator")
    membership = next((m for m in actor["memberships"] if m["tenant_id"] == tenant), None)
    if not membership or membership["role"] not in ("owner", "manager", "cashier"):
        raise ValueError("Operator needs checkout permission for this business")
    if membership["role"] != "owner":
        assigned = membership["store_ids"]
        if assigned is None:
            # A legacy membership without assignments works only in a single-store
            # business. Confirm scope before redeeming the owner's one-use code.
            stores = (
                client.get(
                    base + "/api/v1/stores",
                    params={"limit": 2},
                    headers={**authorization(operator), "X-Tenant": tenant},
                )
                .raise_for_status()
                .json()
            )
            assigned = [stores[0]["id"]] if len(stores) == 1 else []
        if store not in assigned:
            raise ValueError("Operator needs checkout permission for this location")
    issued = (
        client.post(base + "/api/v1/auth/device", headers=authorization(code))
        .raise_for_status()
        .json()
    )
    secret = issued["access_token"]
    location = (
        client.get(base + "/api/v1/device/store", headers=authorization(secret))
        .raise_for_status()
        .json()
    )
    if (
        issued["scope"] != "store:read"
        or location["tenant_id"] != tenant
        or location["store_id"] != store
    ):
        raise ValueError("Pairing code is for another location")
    state.update(expected, device_id=check_id(location["device_id"]), credential=secret)
    state.setdefault("sales", {})
    state.setdefault("quarantine", [])


def import_file(state, path, correct=None):
    if not state.get("credential"):
        raise ValueError("Pair a device before importing")
    raw = read_file(path)
    if correct and correct not in state["quarantine"]:
        raise ValueError("Select a rejected file digest")
    try:
        envelope = parse_sale(raw, path.suffix.lower())
        sale = envelope["sale"]
        if sale["store_id"] != state["store_id"]:
            raise ValueError("Wrong location")
        key = hashlib.sha256(envelope["source_event_id"].encode()).hexdigest()
        saved = state["sales"].get(key)
        if saved and saved["sale"] != sale:
            raise ValueError("A sale with this identity already exists")
    except (ValueError, csv.Error, RecursionError):
        digest = hashlib.sha256(raw).hexdigest()
        if digest not in state["quarantine"] and len(state["quarantine"]) < MAX_ITEMS:
            state["quarantine"].append(digest)
        return False
    if not saved:
        if len(state["sales"]) >= MAX_ITEMS:
            raise ValueError("Archive the queue first")
        state["sales"][key] = dict(sale=sale, state="pending", tries=0, due=0)
    if correct:
        state["quarantine"].remove(correct)
    # Leave room for retries, terminal states and rejected file digests.
    if len(encode(state)) > MAX_BYTES - 128 * 1024:
        raise ValueError("Archive this queue before accepting new files")
    return True


def deliver(state, client, operator, now):
    """At most one submission per transaction. Ambiguous results keep the same sale identity."""
    if not state.get("credential"):
        raise ValueError("No paired device")
    for key, item in state["sales"].items():
        if item["state"] != "pending" or now < item["due"]:
            continue
        headers = {
            **authorization(operator),
            "X-Tenant": state["tenant_id"],
            "X-Checkout-Actor": state["actor_id"],
            "X-Device-Credential": state["credential"],
            "Idempotency-Key": "pos-agent-" + key,
        }
        url = state["base"] + "/api/v1/devices/" + state["device_id"] + "/checkout"
        try:
            response = client.post(url, headers=headers, json=item["sale"])
        except httpx.TransportError:
            status = 0
        else:
            status = response.status_code
        if status == 201:
            try:
                confirmation = response.json()
                check_id(confirmation["id"])
                valid = confirmation["idempotency_key"] == headers["Idempotency-Key"] and all(
                    confirmation[k] == state[k] for k in ("tenant_id", "store_id", "actor_id")
                )
            except (ValueError, KeyError, TypeError):
                valid = False
            if valid:
                item["state"] = "acknowledged"
                return True
            status = 0  # Unknown result. Replay only the original sale and key.

        if status in (401, 403):
            # Keep the payload untouched until an operator restores authorization.
            return False
        if status in (0, 408, 429) or status >= 500:
            item["tries"] += 1
            item["due"] = now + min(3600, 30 * 2 ** (item["tries"] - 1))
            if item["tries"] >= TRIES:
                item["state"] = "paused"
        else:
            item["state"] = "review"
        return False
    return False


def command(args):
    if args.file and args.file.resolve() == args.database.resolve():
        raise ValueError("Choose a separate input file")
    with vault(args.database, args.pair) as (db, cipher):
        operator = os.getenv("GROVE_ACCESS_TOKEN", "")
        valid = True
        if args.sync:
            with httpx.Client(timeout=15, follow_redirects=False, trust_env=False) as client:
                for _ in range(25):
                    with transaction(db, cipher) as state:
                        if not deliver(state, client, operator, int(time.time())):
                            break
        else:
            with transaction(db, cipher) as state:
                if args.pair or args.replace:
                    if not args.base_url or not args.store or not args.tenant:
                        raise ValueError("Expected origin and location")
                    with httpx.Client(
                        timeout=15, follow_redirects=False, trust_env=False
                    ) as client:
                        pair(
                            state,
                            client,
                            args.base_url,
                            args.tenant,
                            args.store,
                            os.getenv("OPENBILLX_PAIRING_CODE", ""),
                            operator,
                            args.replace,
                        )
                elif not state:
                    raise ValueError("Not paired")
                elif args.file:
                    valid = import_file(state, args.file, args.correct)
                elif args.resume:
                    item = state["sales"][args.resume]
                    if item["state"] not in ("paused", "review"):
                        raise ValueError("Only resume a reviewed sale")
                    item.update(state="pending", tries=0, due=0)
                elif args.retire:
                    if (
                        any(row["state"] != "acknowledged" for row in state["sales"].values())
                        or state["quarantine"]
                    ):
                        raise ValueError("Reconcile first")
                    state.pop("credential", None)
        counts = Counter(v["state"] for v in state["sales"].values())
        review = [k for k, v in state["sales"].items() if v["state"] in ("paused", "review")]
        print(
            json.dumps(
                dict(
                    paired=bool(state.get("credential")),
                    counts=counts,
                    next_attempt=min(
                        (v["due"] for v in state["sales"].values() if v["state"] == "pending"),
                        default=None,
                    ),
                    review=review,
                    rejected=state["quarantine"],
                )
            )
        )
        return 0 if valid and (not args.sync or (not review and not counts["pending"])) else 1


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--database", type=Path, required=True)
    actions = p.add_mutually_exclusive_group()
    for name in ("pair", "replace", "sync", "retire"):
        actions.add_argument("--" + name, action="store_true")
    actions.add_argument("--file", type=Path)
    actions.add_argument("--resume")
    for name in ("base-url", "tenant", "store", "correct"):
        p.add_argument("--" + name)
    args = p.parse_args()
    if args.correct and not args.file:
        p.error("Use --correct with --file")
    if not (args.pair or args.replace) and any((args.base_url, args.tenant, args.store)):
        p.error("Choose an origin and store only when pairing")
    return command(args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (
        ValueError,
        InvalidToken,
        KeyError,
        TypeError,
        OSError,
        sqlite3.Error,
        httpx.HTTPError,
        httpx.InvalidURL,
    ):
        raise SystemExit(
            "Operation failed. Check the private queue, selected file, service and access settings."
        )
