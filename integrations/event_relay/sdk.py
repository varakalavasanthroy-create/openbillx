"""Small clients for the owner queue and the read-only relay. Supply trusted HTTP clients."""

import hmac
import json
import re
import time

from .delivery import signature


def transfer(core, relay, tenant):
    """Pull one merchant page. Acknowledge only after durable acceptance."""
    if not re.fullmatch(r"[0-9a-f]{32}", tenant):
        raise ValueError("Invalid tenant")
    headers = {"X-Tenant": tenant}
    response = core.post("/api/v1/events/pull", headers=headers)
    response.raise_for_status()
    count = 0
    for event in response.json():
        identity = event["event_id"]
        if not re.fullmatch(r"[0-9a-f]{32}", identity):
            raise ValueError("Invalid event identifier")
        accepted = relay.post(f"/tenants/{tenant}/events", json=event)
        accepted.raise_for_status()
        if accepted.status_code != 201 or type(accepted.json().get("replayed")) is not bool:
            raise ValueError("Expected a durable relay receipt")
        ack = core.post(f"/api/v1/events/{identity}/ack", headers=headers)
        ack.raise_for_status()
        count += 1
    return count


def page(reader, after=0, limit=25):
    response = reader.get("/events", params={"after": after, "limit": limit})
    response.raise_for_status()
    return response.json()


def receive(db, secret, fields, body, *, clock=time.time):
    """Write the verified event to a receiver-owned SQLite inbox once, across restarts."""
    headers = {k.lower(): v for k, v in fields.items()}
    event_id = headers.get("x-event-id", "")
    timestamp = headers.get("x-event-time", "")
    supplied = headers.get("x-event-signature", "")
    if (
        len(secret) < 32
        or len(body) > 4096
        or not re.fullmatch(r"[0-9a-f]{32}", event_id)
        or not re.fullmatch(r"[0-9]{1,12}", timestamp)
        or abs(int(clock()) - int(timestamp)) > 300
        or not re.fullmatch(r"v1=[0-9a-f]{64}", supplied)
        or not hmac.compare_digest(signature(secret, event_id, timestamp, body), supplied)
    ):
        raise ValueError("Invalid or stale callback")
    if json.loads(body)["event_id"] != event_id:
        raise ValueError("Conflicting identity")
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS inbox(event_id TEXT PRIMARY KEY, body BLOB NOT NULL)")
        inserted = db.execute("INSERT OR IGNORE INTO inbox VALUES (?,?)", (event_id, body))
        if inserted.rowcount == 0:
            existing = db.execute("SELECT body FROM inbox WHERE event_id=?", (event_id,)).fetchone()
            if existing[0] != body:
                raise ValueError("Conflicting event")
            return False
    return True
