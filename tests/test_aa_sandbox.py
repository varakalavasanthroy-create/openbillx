"""Fictional statements only. Confirm that wallet use has no aggregation dependency."""

import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations/account-aggregator"))
try:
    import aa_sandbox as aa
    import server as simulator
finally:
    sys.path.pop(0)


class Fixture:
    def __init__(self, *rows):
        self.rows = rows
        self.calls = 0

    def fetch(self, grant):
        self.calls += 1
        return self.rows


def test_synthetic_replay_review_and_conflict_quarantine():
    feed = Fixture(*aa.EXAMPLES)
    audit = aa.Review(feed)
    with pytest.raises(aa.Denied):
        audit.refresh("missing")
    assert feed.calls == 0
    grant = audit.approve(aa.ACCOUNTS, "month")
    with pytest.raises(aa.Denied):
        audit.approve(aa.ACCOUNTS, "month")
    audit.refresh(grant)
    audit.refresh(grant)
    assert [r["status"] for r in audit.view()["rows"]] == [
        "Match",
        "Match",
        "Amount differs",
        "No collection",
    ]
    for ref, account in [("T103", "A"), ("T104", "B"), ("T101", "B")]:
        with pytest.raises(aa.Denied):
            audit.confirm(grant, account, ref)
    audit.confirm(grant, "A", "T101")
    audit.confirm(grant, "A", "T101")
    assert len(audit.reviewed) == 1
    feed.rows = (replace(aa.TEA, minor=12346), replace(aa.BOOK, event="S088"))
    audit.refresh(grant)
    assert not audit.reviewed
    feed.rows = aa.EXAMPLES
    audit.refresh(grant)
    assert [r["status"] for r in audit.view()["rows"][:2]] == ["Conflicting entries"] * 2
    with pytest.raises(aa.Denied):
        audit.confirm(grant, "A", "T101")
    assert sum(r["action"] == "Statement requested" for r in audit.view()["history"]) == 4


def test_synthetic_scopes_expiry_and_withdrawal_stop_access():
    now = datetime(2026, 6, 1, tzinfo=UTC)
    audit = aa.Review(aa.SyntheticSource(), lambda: now)
    grant = audit.approve(aa.ACCOUNTS, "second-half")
    before = audit.view()["grant"]
    audit.refresh(grant)
    assert {r["reference"] for r in audit.view()["rows"]} == {"T102", "T103", "T104"}
    now += timedelta(minutes=2)
    audit.withdraw(grant, "A")
    reduced = audit.view()
    assert reduced["uses"] == 1 and not reduced["rows"]
    assert reduced["grant"]["accounts"] == ["B"]
    assert reduced["grant"]["expires"] == before["expires"]
    with pytest.raises(aa.Denied):
        audit.refresh(grant)
    key = reduced["grant"]["id"]
    audit.refresh(key)
    assert {r["account"] for r in audit.view()["rows"]} == {"B"}
    audit.withdraw(key)
    feed = Fixture(aa.BOOK)
    audit.source = feed
    with pytest.raises(aa.Denied):
        audit.refresh(key)
    assert feed.calls == 0 and not audit.view()["rows"] and not audit.grant
    new = audit.approve(frozenset("B"), "month")
    audit.refresh(new)
    now += aa.LIFETIME
    with pytest.raises(aa.Denied):
        audit.refresh(new)
    assert feed.calls == 1 and audit.state == "Expired" and not audit.view()["rows"]
    assert not audit.grant and not audit.events and not audit.conflicts
    assert "T102" not in str(audit.history)


def test_synthetic_withdrawal_during_pending_fetch():
    started, release = Event(), Event()

    class Slow:
        def fetch(self, consent):
            started.set()
            assert release.wait(10)
            return (aa.TEA,)

    audit = aa.Review(Slow())
    old = audit.approve(aa.ACCOUNTS, "month")
    with ThreadPoolExecutor(max_workers=1) as pool:
        task = pool.submit(audit.refresh, old)
        try:
            assert started.wait(5)
            with pytest.raises(aa.Denied):
                audit.refresh(old)
            audit.withdraw(old)
            new = audit.approve(frozenset("B"), "month")
        finally:
            release.set()
        with pytest.raises(aa.Denied):
            task.result()
    assert not audit.events and not audit.busy and audit.grant.id == new


def test_synthetic_rejects_malformed_or_out_of_scope_batch_atomically():
    invalid = [
        aa.BOOK,
        replace(aa.TEA, booked=aa.START - timedelta(days=1)),
        replace(aa.TEA, booked=aa.END + timedelta(days=1)),
        replace(aa.TEA, minor=True),
        replace(aa.TEA, minor=-1),
        replace(aa.TEA, currency="USD"),
        replace(aa.TEA, reference="trailing space "),
        {"account": "A", "unexpected": "extra"},
    ]
    for row in invalid:
        feed = Fixture(aa.TEA, row)
        audit = aa.Review(feed)
        grant = audit.approve(frozenset("A"), "month")
        with pytest.raises(aa.Denied):
            audit.refresh(grant)
        assert not audit.view()["rows"]
    feed = Fixture(aa.TEA)
    audit = aa.Review(feed)
    grant = audit.approve(frozenset("A"), "month")
    for _ in range(aa.LIMIT):
        audit.refresh(grant)
    with pytest.raises(aa.Denied):
        audit.refresh(grant)
    assert feed.calls == aa.LIMIT


def test_synthetic_offline_and_independent_receipt_wallet(client, shop):
    from test_workflows import checkout

    class Offline:
        def fetch(self, consent):
            raise ConnectionError("private diagnostic")

    demo = aa.Review(Offline())
    grant = demo.approve(aa.ACCOUNTS, "month")
    with pytest.raises(aa.Denied, match="Source unavailable"):
        demo.refresh(grant)
    assert "private diagnostic" not in str(demo.view())
    demo.withdraw(grant)
    owner, _, _, sale = shop
    invoice = checkout(client, owner, sale)
    token = {"token": invoice["receipt_token"]}
    assert client.post("/api/v1/wallet/claim", headers=owner, json=token).status_code == 201
    assert len(client.get("/api/v1/wallet", headers=owner).json()) == 1


def test_demo_api_is_local_and_separates_sessions():
    with TestClient(
        simulator.app,
        base_url=simulator.ORIGIN,
        headers={"Origin": simulator.ORIGIN},
        client=("127.0.0.1", 41014),
    ) as web:
        url = "/api/review"
        assert web.get(url).status_code == 401
        assert web.post("/api/session", headers={"Origin": "https://bad.test"}).status_code == 403
        assert web.post("/api/session", json={"unexpected": True}).status_code == 403
        assert web.get("/", headers={"host": "bad.test"}).status_code == 403
        first, second = [web.post("/api/session").json()["session"] for _ in range(2)]
        headers = {"X-Demo-Session": first}
        grant = web.post(
            url + "/approve",
            headers={
                **headers,
                "X-Account": "A",
                "X-Window": "month",
            },
        ).json()["grant"]["id"]
        headers["X-Grant"] = grant
        other = {**headers, "X-Demo-Session": second}
        assert web.post(url + "/refresh", headers=other).status_code == 409
        response = web.post(url + "/refresh", headers=headers)
        assert response.headers["cache-control"] == "no-store"
        assert len(response.json()["rows"]) == 2
        assert not web.get(url, headers=other).json()["rows"]
        assert web.post(url + "/withdraw", headers=other).status_code == 409
        assert not web.post(url + "/withdraw", headers=headers).json()["rows"]
        assert web.post(url + "/refresh", headers=headers).status_code == 409
