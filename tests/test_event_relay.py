"""Use a disposable per-merchant relay and injected transports. No external calls."""

import secrets
import socket
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations"))
try:
    from event_relay import delivery, sdk, service
finally:
    sys.path.pop(0)


def auth(token):
    return {"Authorization": "Bearer " + token}


class Relay:
    def __init__(self, root, tenant=None, enabled=True):
        self.tenant = tenant or service.uid()
        self.db = root / "relay.sqlite"
        self.now = 1800000000
        self.operator = secrets.token_urlsafe(32)
        self.route = delivery.Destination("https://events.example.test/notify", secrets.token_bytes(32))
        self.out = []
        self.status = 202
        self.open(enabled)

    def send(self, route, body, headers):
        assert route == self.route
        self.out.append((headers, body))
        return self.status

    def open(self, enabled=True):
        self.app = service.create_app(
            self.db, self.tenant, self.operator, {"test": self.route},
            dispatch=enabled, clock=lambda: self.now, send=self.send,
        )
        self.owner = TestClient(self.app, headers=auth(self.operator))

    def create(self, topic="consent.changed", quota=30):
        response = self.owner.post("/clients", json={"topic": topic, "requests_per_minute": quota})
        assert response.status_code == 201 and "no-store" in response.headers["cache-control"]
        return response.json()

    def subscribe(self, account):
        response = self.owner.post(
            "/subscriptions", json={"client_id": account["client_id"], "destination": "test"}
        )
        assert response.status_code == 201
        return response.json()["subscription_id"]

    def event(self, topic="consent.changed"):
        return dict(version=1, event_id=service.uid(), topic=topic, resource_id=service.uid(),
                    occurred_at="2026-06-01T00:00:00Z")

    def accept(self, event):
        return self.owner.post("/tenants/" + self.tenant + "/events", json=event)

    def deliver(self):
        return self.owner.post("/dispatch").json()["state"]


def test_relay_scoped_read_quota_rotation_and_binding(tmp_path):
    relay = Relay(tmp_path)
    client = relay.create(quota=2)
    reader = TestClient(relay.app, headers=auth(client["key"]))
    assert "/events" in reader.get("/openapi.json").json()["paths"]
    assert reader.post("/clients", json={"topic": "tenant.created"}).status_code == 403
    assert reader.post("/dispatch").status_code == 403
    assert reader.get("/subscriptions").status_code == 403
    event = relay.event()
    assert relay.accept(event).json() == {"replayed": False}
    assert relay.accept(event).json() == {"replayed": True}
    assert relay.accept(dict(event, resource_id=service.uid())).status_code == 409
    assert relay.accept(dict(event, private_text="hidden")).status_code == 422
    assert relay.owner.post("/tenants/" + service.uid() + "/events", json=event).status_code == 404
    relay.accept(relay.event("membership.revoked"))
    second = relay.event()
    relay.accept(second)
    first = sdk.page(reader, limit=1)
    assert first["events"][0]["event_id"] == event["event_id"]
    assert "resource_id" not in first["events"][0]
    assert [r["event_id"] for r in sdk.page(reader, first["after"])["events"]] == [second["event_id"]]
    assert reader.get("/events").status_code == 429
    path = "/clients/" + client["client_id"]
    key = relay.owner.post(path + "/rotate").json()["key"]
    assert reader.get("/events").status_code == 401
    reader.headers.update(auth(key))
    assert reader.get("/events").status_code == 429
    relay.now += 60
    with ThreadPoolExecutor(max_workers=3) as pool:
        states = list(pool.map(lambda _: reader.get("/events").status_code, range(3)))
    assert sorted(states) == [200, 200, 429]
    assert relay.owner.delete(path).is_success
    assert reader.get("/events").status_code == 401
    assert relay.owner.post(path + "/rotate").status_code == 404
    assert key.encode() not in relay.db.read_bytes()
    with pytest.raises(ValueError):
        service.create_app(relay.db, service.uid(), relay.operator, {})


def test_relay_delivery_retry_signature_replay_and_unsubscribe(tmp_path):
    relay = Relay(tmp_path, enabled=False)
    account = relay.create()
    sub = relay.subscribe(account)
    assert sub == relay.subscribe(account)
    assert relay.owner.post("/subscriptions", json=dict(client_id=account["client_id"],
                            destination="unknown")).status_code == 422
    relay.accept(relay.event())
    assert relay.owner.post("/dispatch").status_code == 409 and not relay.out
    relay.open()
    relay.status = 503
    assert relay.deliver() == "pending"
    relay.now += 59
    assert relay.deliver() == "idle"
    relay.now += 1
    relay.status = 200
    with ThreadPoolExecutor(max_workers=2) as pool:
        states = list(pool.map(lambda _: relay.deliver(), range(2)))
    assert sorted(states) == ["idle", "sent"]
    (old, original), (fields, body) = relay.out
    assert old["X-Event-Time"] != fields["X-Event-Time"] and original == body
    assert b"resource_id" not in body and b"request_id" not in body
    inbox = tmp_path / "receiver.sqlite"
    with closing(sqlite3.connect(inbox)) as db:
        assert sdk.receive(db, relay.route.secret, old, original, clock=lambda: relay.now)
    with closing(sqlite3.connect(inbox)) as db:
        assert not sdk.receive(db, relay.route.secret, fields, body, clock=lambda: relay.now)
        for payload, now in [(body + b" ", relay.now), (body, relay.now+301), (body, relay.now-301)]:
            with pytest.raises(ValueError):
                sdk.receive(db, relay.route.secret, fields, payload, clock=lambda: now)
        assert db.execute("SELECT count(*) FROM inbox").fetchone()[0] == 1
    relay.accept(relay.event())
    relay.owner.delete("/subscriptions/" + sub)
    assert relay.deliver() == "idle"
    assert not relay.owner.get("/subscriptions").json()[0]["enabled"]


def test_relay_failure_budget_no_redirect_and_expiry(tmp_path):
    relay = Relay(tmp_path)
    account = relay.create()
    relay.subscribe(account)
    relay.accept(relay.event())
    relay.status = 302
    assert relay.deliver() == "dead"
    relay.status = 429
    relay.accept(relay.event())
    for seconds in service.DELAY:
        assert relay.deliver() == "pending"
        relay.now += seconds
    assert relay.deliver() == "dead" and len(relay.out) == 6
    assert relay.owner.get("/subscriptions").json()[0]["failed"] == 2
    relay.accept(relay.event())
    relay.now = account["expires"]
    assert relay.deliver() == "idle"
    assert relay.owner.get("/events", headers=auth(account["key"])).status_code == 401


def test_relay_routes_never_connect_on_forbidden_resolution(monkeypatch):
    for endpoint in ["http://example.test/app", "https://127.0.0.1/app", "https://foo:443/app",
                     "https://ok.test@other.test/app", "https://other.test/a?token=x",
                     "https://other.test/../admin", "https://other.test//host"]:
        with pytest.raises(ValueError):
            delivery.Destination(endpoint, secrets.token_bytes(32))
    route = delivery.Destination("https://events.example.test/hooks", secrets.token_bytes(32))
    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected socket connection")
    monkeypatch.setattr(socket, "socket", forbidden)
    for ip in ["127.0.0.1", "169.254.169.254", "10.0.0.1", "224.0.0.1", "0.0.0.0"]:
        records = [(0,0,0,"",(addr,443)) for addr in ("8.8.8.8",ip)]
        monkeypatch.setattr(socket, "getaddrinfo", lambda *args: records)
        with pytest.raises(ValueError):
            delivery.https_post(route, b"{}", {})


def test_relay_real_owner_pull_ack_and_recovery(client, shop, tmp_path):
    h, store, _, _ = shop
    tenant = store["tenant_id"]
    relay = Relay(tmp_path, tenant)
    account = relay.create("tenant.created")
    relay.subscribe(account)
    client.headers.update(h)
    bad = TestClient(relay.app, headers=auth(account["key"]))
    with pytest.raises(httpx.HTTPStatusError):
        sdk.transfer(client, bad, tenant)
    assert sdk.transfer(client, relay.owner, tenant) == 1
    assert sdk.transfer(client, relay.owner, tenant) == 0
    assert relay.deliver() == "sent"
    assert sdk.page(bad)["events"][0]["topic"] == "tenant.created"
