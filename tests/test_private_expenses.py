import csv
from io import StringIO
from uuid import uuid4

import pytest
from conftest import register
from grove.auth import database
from grove.main import app
from sqlalchemy import text
from test_workflows import checkout

BASE = "/api/v1"
EXP = BASE + "/expenses"
GROUP = BASE + "/wallet-groups"
WALLET = BASE + "/wallet"
REPORT = EXP + "/monthly"
PERIOD = {"month": "2026-04", "currency": "INR"}


@pytest.fixture
def restricted(client):
    """Exercise the actual PostgreSQL policies in addition to SQLite scoping."""
    factory = app.dependency_overrides[database]
    setup = factory()
    db = next(setup)
    if db.get_bind().dialect.name != "postgresql":
        setup.close()
        yield
        return
    db.execute(
        text(
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='expense_test_role') THEN CREATE ROLE expense_test_role NOLOGIN; END IF; END $$"
        )
    )
    db.execute(text("GRANT USAGE ON SCHEMA public TO expense_test_role"))
    db.execute(
        text(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO expense_test_role"
        )
    )
    next(setup, None)

    def runtime():
        source = factory()
        session = next(source)
        try:
            session.execute(text("SET LOCAL ROLE expense_test_role"))
            yield session
            next(source, None)
        finally:
            source.close()

    app.dependency_overrides[database] = runtime
    try:
        yield
    finally:
        app.dependency_overrides[database] = factory


def receipt(client, h, **fields):
    r = client.post(
        WALLET,
        headers=h,
        json={
            "merchant": "Tea shop",
            "amount_minor": 101,
            "purchased_on": "2026-04-05",
            "notes": "private note",
            **fields,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_monthly_categories_currency_and_csv(client, restricted):
    user = register(client)
    other = register(client, "second@example.test")
    rule = {"merchant": "TEA  SHOP", "currency": "INR", "category": "Dining"}
    saved = client.put(EXP + "/rules", headers=user, json=rule).json()
    assert client.put(EXP + "/rules", headers=user, json=rule).json() == saved
    row = receipt(client, user)
    assert row["category"] == "Dining"
    assert receipt(client, user, currency="USD")["category"] == "Other"
    assert receipt(client, user, purchased_on="2026-05-01", category="Work")["category"] == "Work"
    assert receipt(client, other)["category"] == "Other"
    assert client.delete(EXP + "/rules/" + saved["id"], headers=other).status_code == 404
    path = EXP + "/allocations/" + row["id"]
    parts = [{"category": "Food", "units": 5000}, {"category": "=@danger", "units": 5000}]
    data = dict(mode="basis_points", parts=parts, expected_minor=101, currency="INR")
    assert client.put(path, headers=user, json={**data, "currency": "USD"}).status_code == 409
    assert client.put(path, headers=other, json=data).status_code == 404
    assert client.put(path, headers=user, json={**data, "mode": "amounts"}).status_code == 422
    for _ in range(2):
        assert [
            p["amount_minor"] for p in client.put(path, headers=user, json=data).json()["parts"]
        ] == [51, 50]
    assert client.get(REPORT, headers=user).status_code == 422
    assert (
        client.get(REPORT, headers=user, params={**PERIOD, "month": "2026-13"}).status_code == 422
    )
    report = client.get(REPORT, headers=user, params=PERIOD).json()
    assert report["total_minor"] == 101 and report["conversion"] == "none"
    assert report["categories"][0] == dict(category="Food", amount_minor=51)
    assert client.get(REPORT, headers=other, params=PERIOD).json()["categories"] == [
        dict(category="Other", amount_minor=101)
    ]
    assert client.post(
        BASE + "/budgets", headers=user, json={**PERIOD, "category": "Food", "limit_minor": 100}
    ).is_success
    assert client.get(BASE + "/budgets", headers=user).json()[0]["spent_minor"] == 51
    export = client.get(REPORT + ".csv", headers=user, params=PERIOD)
    assert "no-store" in export.headers["cache-control"] and "private note" not in export.text
    parsed = list(csv.DictReader(StringIO(export.text)))
    assert [r["category"] for r in parsed] == ["Food", "'=@danger"]
    assert {r["currency"] for r in parsed} == {"INR"}
    assert [int(r["amount_minor"]) for r in parsed] == [51, 50]
    for p, value in zip(parts, (61, 40), strict=True):
        p["units"] = value
    assert client.put(path, headers=user, json={**data, "mode": "amounts"}).is_success
    assert client.get(BASE + "/budgets", headers=user).json()[0]["spent_minor"] == 61
    assert client.delete(path, headers=other).status_code == 404
    assert client.delete(path, headers=user).is_success
    assert client.get(BASE + "/budgets", headers=user).json()[0]["spent_minor"] == 0
    assert client.delete(EXP + "/rules/" + saved["id"], headers=user).is_success


def test_item_expenses_require_current_complete_lines(client, restricted):
    h = register(client)
    row = receipt(client, h)
    path = EXP + "/allocations/" + row["id"]
    personal = WALLET + "/" + row["id"] + "/personal"
    items = [dict(name="Tea", amount_minor=81), dict(name="Pen", amount_minor=20)]
    assert client.put(personal, headers=h, json={"revision": 0, "items": items}).is_success
    current = client.get(path, headers=h).json()
    parts = [dict(category="Food", units=0), dict(category="Office", units=1)]
    data = dict(
        currency="INR",
        mode="items",
        expected_minor=101,
        item_digest=current["item_digest"],
        parts=parts,
    )
    for bad in (parts[:1], parts[:1] * 2):
        assert client.put(path, headers=h, json={**data, "parts": bad}).status_code == 422
    assert client.put(path, headers=h, json=data).is_success
    assert (
        client.get(REPORT, params=PERIOD, headers=h).json()["categories"][0]["amount_minor"] == 81
    )
    assert client.put(
        personal, headers=h, json={"revision": 1, "items": list(reversed(items))}
    ).is_success
    assert client.put(path, headers=h, json=data).status_code == 409
    result = client.get(REPORT, params=PERIOD, headers=h).json()
    assert result["needs_review"] == 1 and result["categories"] == [
        dict(category="Other", amount_minor=101)
    ]


def test_refunded_category_split_reconciles_once(client, restricted, shop):
    seller, _, _, sale = shop
    invoice = checkout(client, seller, sale)
    h = register(client, "consumer@example.test", None)
    row = client.post(WALLET + "/claim", headers=h, json={"token": invoice["receipt_token"]}).json()
    path = EXP + "/allocations/" + row["id"]
    quote = client.get(path, headers=h).json()
    data = dict(
        currency="INR",
        mode="items",
        expected_minor=11801,
        item_digest=quote["item_digest"],
        parts=[dict(category="Tea", units=0)],
    )
    assert client.put(path, headers=h, json=data).is_success
    params = {"month": row["purchased_on"][:7], "currency": "INR"}
    assert client.get(REPORT, params=params, headers=h).json()["total_minor"] == 11801
    assert client.post(
        BASE + "/invoices/" + invoice["id"] + "/refund",
        json={"reason": "Returned", "restock": True},
        headers={**seller, "Idempotency-Key": uuid4().hex},
    ).is_success
    assert client.put(path, headers=h, json=data).status_code == 409
    report = client.get(REPORT, params=params, headers=h).json()
    assert report["total_minor"] == 0 and report["needs_review"] == 1


def test_group_invite_is_bound_and_revocable(client, restricted):
    owner = register(client)
    target = "private@example.test"
    guest = register(client, target, None)
    stranger = register(client, "stranger@example.test")
    row = receipt(client, owner)
    invite = dict(email=target, group_name="Family", label="Alex")
    member = client.post(GROUP + "/invitations", headers=owner, json=invite).json()
    assert "code" not in client.get(GROUP, headers=owner).text
    assert not client.get(GROUP, headers=guest).json()["joined"]
    accept = {"code": member["code"]}
    path = GROUP + "/members/" + member["id"]
    share = path + "/receipts/" + row["id"]
    fields = {"fields": ["merchant", "amount_minor"]}
    assert client.put(share, json=fields, headers=owner).status_code == 404
    assert client.post(GROUP + "/accept", headers=stranger, json=accept).status_code == 404
    assert client.post(GROUP + "/accept", headers=guest, json=accept).json()["state"] == "active"
    assert client.post(GROUP + "/accept", headers=guest, json=accept).status_code == 404
    assert not client.get(GROUP, headers=guest).json()["incoming"]
    assert client.put(share, headers=owner, json={"fields": ["notes"]}).status_code == 422
    assert client.put(share, headers=guest, json=fields).status_code == 404
    grant = client.put(share, headers=owner, json=fields).json()
    assert client.put(share, headers=owner, json=fields).json() == grant
    assert not client.get(WALLET, headers=guest).json()
    assert not client.get(GROUP, headers=stranger).json()["incoming"]
    entry = client.get(GROUP, headers=guest).json()["incoming"][0]
    assert entry == dict(
        id=grant["id"],
        group_name="Family",
        snapshot=dict(merchant="Tea shop", currency="INR", amount_minor=101),
    )
    assert client.put(share, headers=owner, json={"fields": ["merchant"]}).is_success
    assert client.get(GROUP, headers=guest).json()["incoming"][0]["snapshot"] == {
        "merchant": "Tea shop"
    }
    revoke = GROUP + "/receipts/" + grant["id"]
    assert client.delete(revoke, headers=stranger).status_code == 404
    assert client.delete(revoke, headers=owner).is_success
    assert not client.get(GROUP, headers=guest).json()["incoming"]
    assert client.put(share, headers=owner, json=fields).is_success
    assert client.delete(path, headers=guest).is_success
    assert not client.get(GROUP, headers=guest).json()["incoming"]
    assert not client.get(GROUP, headers=owner).json()["outgoing"]
    assert client.put(share, headers=owner, json=fields).status_code == 404
    export = client.get(BASE + "/account/export", headers=owner)
    assert member["code"] not in export.text
    assert {"group.shared", "group.share_revoked"} <= {
        r["action"] for r in export.json()["private_activity"]
    }
    second = client.post(GROUP + "/invitations", headers=owner, json=invite).json()
    assert client.delete(GROUP + "/members/" + second["id"], headers=owner).is_success
    assert (
        client.post(GROUP + "/accept", headers=guest, json={"code": second["code"]}).status_code
        == 404
    )


def test_expired_invitation_and_receipt_never_create_membership_or_claim(
    client, restricted, shop, monkeypatch
):
    import time
    from types import SimpleNamespace

    from grove import http_helpers, wallet_groups
    from grove.routers import pos

    seller, _, _, sale = shop
    guest = register(client, "recipient@example.test", None)
    now = int(time.time())
    clock = SimpleNamespace(time=lambda: now, monotonic=time.monotonic)
    monkeypatch.setattr(pos, "time", clock)
    monkeypatch.setattr(http_helpers, "time", clock)
    monkeypatch.setattr(wallet_groups, "time", clock)
    monkeypatch.setattr(pos, "RECEIPT_TTL", 86400)
    invoice = checkout(client, seller, sale)
    invite = {"email": "recipient@example.test", "label": "Reader", "group_name": "Home"}
    first = client.post(GROUP + "/invitations", headers=seller, json=invite).json()
    assert first["expires_at"] == invoice["receipt_expires"] == now + 86400
    now += 86400
    assert client.get(GROUP, headers=seller).json()["people"][0]["state"] == "expired"
    assert (
        client.post(GROUP + "/accept", headers=guest, json={"code": first["code"]}).status_code
        == 404
    )
    assert (
        client.post(
            WALLET + "/claim", headers=guest, json={"token": invoice["receipt_token"]}
        ).status_code
        == 404
    )
    assert not client.get(WALLET, headers=guest).json()
    assert not client.get(GROUP, headers=guest).json()["joined"]
    second = client.post(GROUP + "/invitations", headers=seller, json=invite)
    assert second.status_code == 201 and second.json()["code"] != first["code"]
    assert client.post(
        GROUP + "/accept", headers=guest, json={"code": second.json()["code"]}
    ).is_success
    assert (
        client.post(GROUP + "/accept", headers=guest, json={"code": first["code"]}).status_code
        == 404
    )
