"""A single-merchant lifecycle event relay. Deploy with a private database per tenant."""

import hashlib
import hmac
import http.client
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.security import HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from .delivery import Destination, headers, https_post

Topic = Literal[
    "tenant.created", "consent.changed", "membership.revoked",
    "invoice.issued", "receipt.claimed", "invoice.corrected",
]
DELAY = (60, 300, 1800, 7200)
SCHEMA = """
CREATE TABLE IF NOT EXISTS binding (id INTEGER PRIMARY KEY CHECK(id=1), tenant TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS clients (
 id TEXT PRIMARY KEY, digest TEXT UNIQUE, topic TEXT NOT NULL, quota INTEGER NOT NULL,
 expires INTEGER NOT NULL, window INTEGER DEFAULT 0, used INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS subscriptions (
 id TEXT PRIMARY KEY, client TEXT REFERENCES clients(id), destination TEXT NOT NULL,
 enabled INTEGER DEFAULT 1
);
CREATE UNIQUE INDEX IF NOT EXISTS active_route ON subscriptions(client,destination) WHERE enabled=1;
CREATE TABLE IF NOT EXISTS events (
 seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT UNIQUE NOT NULL, topic TEXT NOT NULL,
 body BLOB NOT NULL, fingerprint TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts (
 subscription TEXT REFERENCES subscriptions(id), event_id TEXT REFERENCES events(event_id),
 due INTEGER NOT NULL, count INTEGER DEFAULT 0, state TEXT DEFAULT 'pending',
 PRIMARY KEY(subscription,event_id)
);
CREATE INDEX IF NOT EXISTS event_page ON events(topic,seq);
CREATE INDEX IF NOT EXISTS due_queue ON attempts(state,due);
"""


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Client(Model):
    topic: Topic
    requests_per_minute: int = Field(default=30, ge=1, le=600, strict=True)


class Subscription(Model):
    client_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    destination: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,31}$")


class Envelope(Model):
    version: Literal[1]
    event_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    resource_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    request_id: str | None = Field(None, max_length=128)
    topic: Topic
    occurred_at: AwareDatetime


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def uid():
    return secrets.token_hex(16)


def create_app(path, tenant: str, operator: str, destinations: dict[str, Destination],
               *, dispatch=False, clock=time.time, send=https_post):
    if not re.fullmatch("[0-9a-f]{32}", tenant) or not re.fullmatch("[a-zA-Z0-9_-]{43,128}", operator):
        raise ValueError("Configure a tenant and a strong, dedicated operator credential")
    routes = dict(destinations)
    if any(not isinstance(d, Destination) or d.secret == operator.encode() for d in routes.values()):
        raise ValueError("Use independent callback signing keys")
    if len({d.secret for d in routes.values()}) != len(routes):
        raise ValueError("Do not share signing keys across destinations")
    admin_hash = digest(operator)

    @contextmanager
    def transaction():
        with closing(sqlite3.connect(path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db

    with closing(sqlite3.connect(path)) as db:
        db.executescript(SCHEMA)
    with transaction() as db:
        db.execute("INSERT OR IGNORE INTO binding VALUES (1,?)", (tenant,))
        if db.execute("SELECT tenant FROM binding").fetchone()[0] != tenant:
            raise ValueError("Database already bound to a different merchant")

    app = FastAPI(title="OpenBillX lifecycle relay", version="1.0", docs_url=None, redoc_url=None)
    bearer = HTTPBearer(auto_error=False)

    @app.middleware("http")
    async def no_store(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        return response

    def owner(auth=Depends(bearer)):
        if not auth or not hmac.compare_digest(digest(auth.credentials), admin_hash):
            raise HTTPException(403, "Operator authorization required")

    def authenticate(auth=Depends(bearer)):
        if not auth:
            raise HTTPException(401, "Service key required")
        now = int(clock())
        with transaction() as db:
            client = db.execute("SELECT * FROM clients WHERE digest=? AND expires>?",
                                (digest(auth.credentials), now)).fetchone()
            if not client:
                raise HTTPException(401, "Invalid or expired service key")
            window = now // 60
            used = client["used"] if window == client["window"] else 0
            if used >= client["quota"]:
                raise HTTPException(429, "Minute quota exhausted",
                                    headers={"Retry-After": str(60 - now % 60)})
            db.execute("UPDATE clients SET window=?, used=? WHERE id=?",
                       (window, used + 1, client["id"]))
        return client["topic"]

    admin = [Depends(owner)]

    @app.post("/clients", dependencies=admin, status_code=201)
    def register(data: Client):
        """Issue one read-only topic credential. The secret is returned once."""
        key, identity = secrets.token_urlsafe(32), uid()
        expires = int(clock()) + 30 * 86400
        with transaction() as db:
            db.execute("INSERT INTO clients(id,digest,topic,quota,expires) VALUES (?,?,?,?,?)",
                       (identity, digest(key), data.topic, data.requests_per_minute, expires))
        return {"client_id": identity, "key": key, "expires": expires, "topic": data.topic}

    @app.post("/clients/{identity}/rotate", dependencies=admin)
    def rotate(identity: str):
        key, expires = secrets.token_urlsafe(32), int(clock()) + 30 * 86400
        with transaction() as db:
            if not db.execute("UPDATE clients SET digest=?,expires=? WHERE id=? AND digest IS NOT NULL",
                              (digest(key), expires, identity)).rowcount:
                raise HTTPException(404, "Unknown or revoked client")
        return {"client_id": identity, "key": key, "expires": expires}

    @app.delete("/clients/{identity}", dependencies=admin)
    def revoke(identity: str):
        with transaction() as db:
            db.execute("UPDATE clients SET digest=NULL,expires=0 WHERE id=?", (identity,))
            db.execute("UPDATE subscriptions SET enabled=0 WHERE client=?", (identity,))
            db.execute("""UPDATE attempts SET state='cancelled' WHERE state='pending'
                        AND subscription IN (SELECT id FROM subscriptions WHERE client=?)""", (identity,))
        return {"revoked": True}

    @app.post("/subscriptions", dependencies=admin, status_code=201)
    def subscribe(data: Subscription):
        if data.destination not in routes:
            raise HTTPException(422, "Unknown operator route")
        with transaction() as db:
            if not db.execute("SELECT 1 FROM clients WHERE id=? AND expires>?",
                              (data.client_id, int(clock()))).fetchone():
                raise HTTPException(404, "Active client required")
            db.execute("INSERT OR IGNORE INTO subscriptions(id,client,destination) VALUES (?,?,?)",
                       (uid(), data.client_id, data.destination))
            row = db.execute("SELECT id FROM subscriptions WHERE client=? AND destination=? AND enabled=1",
                             (data.client_id, data.destination)).fetchone()
        return {"subscription_id": row[0]}

    @app.get("/subscriptions", dependencies=admin)
    def subscriptions(offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100)):
        with transaction() as db:
            return [dict(row) for row in db.execute("""SELECT s.id,s.client,s.destination,s.enabled,
                    c.topic,c.expires,(SELECT count(*) FROM attempts a
                    WHERE a.subscription=s.id AND a.state='dead') AS failed
                    FROM subscriptions s JOIN clients c ON c.id=s.client ORDER BY s.rowid
                    LIMIT ? OFFSET ?""", (limit, offset))]

    @app.delete("/subscriptions/{identity}", dependencies=admin)
    def cancel(identity: str):
        with transaction() as db:
            db.execute("UPDATE subscriptions SET enabled=0 WHERE id=?", (identity,))
            db.execute("UPDATE attempts SET state='cancelled' WHERE subscription=? AND state='pending'",
                       (identity,))
        return {"disabled": True}

    @app.post("/tenants/{tenant_id}/events", dependencies=admin, status_code=201)
    def ingest(tenant_id: str, data: Envelope):
        """Accept a single owner-pulled event and omit resource and request IDs on egress."""
        if tenant_id != tenant:
            raise HTTPException(404, "Unknown tenant")
        fingerprint = digest(data.model_dump_json())
        body = json.dumps(data.model_dump(mode="json", exclude={"resource_id", "request_id"}),
                          separators=(",", ":"), sort_keys=True).encode()
        now = int(clock())
        with transaction() as db:
            old = db.execute("SELECT fingerprint FROM events WHERE event_id=?", (data.event_id,)).fetchone()
            if old:
                if old[0] != fingerprint:
                    raise HTTPException(409, "Conflicting event")
                return {"replayed": True}
            db.execute("INSERT INTO events(event_id,topic,body,fingerprint) VALUES (?,?,?,?)",
                       (data.event_id, data.topic, body, fingerprint))
            db.execute("""INSERT INTO attempts(subscription,event_id,due)
                SELECT s.id,?,? FROM subscriptions s JOIN clients c ON c.id=s.client
                WHERE s.enabled=1 AND c.expires>? AND c.topic=?""", (data.event_id, now, now, data.topic))
        return {"replayed": False}

    @app.get("/events")
    def events(after: int = Query(0, ge=0, le=9223372036854775807),
               limit: int = Query(25, ge=1, le=100), topic=Depends(authenticate)):
        """Read one authorized topic using an exclusive sequence cursor."""
        with transaction() as db:
            rows = db.execute("SELECT seq,body FROM events WHERE topic=? AND seq>? ORDER BY seq LIMIT ?",
                              (topic, after, limit)).fetchall()
        return {"events": [json.loads(r["body"]) for r in rows],
                "after": rows[-1]["seq"] if rows else after}

    @app.post("/dispatch", dependencies=admin)
    def deliver():
        """Claim at most one due notification. The process starts with egress disabled."""
        if dispatch is not True:
            raise HTTPException(409, "Dispatch disabled")
        now = int(clock())
        with transaction() as db:
            row = db.execute("""SELECT a.rowid AS job,a.event_id,a.count,s.destination,e.body
                FROM attempts a JOIN subscriptions s ON s.id=a.subscription
                JOIN clients c ON c.id=s.client JOIN events e ON e.event_id=a.event_id
                WHERE a.state='pending' AND a.due<=? AND c.expires>? AND s.enabled=1
                ORDER BY a.due,a.rowid LIMIT 1""", (now, now)).fetchone()
            if not row:
                return {"state": "idle"}
            # The lease survives process loss. Receivers must deduplicate event IDs.
            db.execute("UPDATE attempts SET due=?,count=count+1 WHERE rowid=?", (now+90, row["job"]))
        route = routes.get(row["destination"])
        status = 0
        try:
            if route:
                fields = headers(route, row["event_id"], now, row["body"])
                status = send(route, row["body"], fields)
        except (OSError, http.client.HTTPException, ValueError):
            status = 0
        attempt = row["count"] + 1
        if 200 <= status < 300:
            state, due = "sent", now
        elif attempt <= len(DELAY) and (status in {0, 408, 429} or status >= 500):
            state, due = "pending", int(clock()) + DELAY[attempt - 1]
        else:
            state, due = "dead", now
        with transaction() as db:
            changed = db.execute("""UPDATE attempts SET state=?,due=? WHERE rowid=?
                      AND count=? AND state='pending'""", (state, due, row["job"], attempt))
        return {"state": state if changed.rowcount else "superseded", "attempt": attempt}

    return app
