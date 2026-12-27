from datetime import UTC, date, datetime

import pytest
from conftest import register
from grove import care
from grove import db as m
from grove.auth import database
from grove.main import app
from sqlalchemy import func, select
from test_workflows import checkout

WALLET = "/api/v1/wallet"
CARE = WALLET + "/care"
TICKET = {"Idempotency-Key": "test-001"}
PREF = {"timezone": "Asia/Kolkata", "days_before": 2}


def purchase(client, h):
    r = client.post(
        WALLET,
        headers=h,
        json={"merchant": "Paper shop", "purchased_on": "2025-04-01", "amount_minor": 151},
    )
    assert r.status_code == 201
    return r.json()["id"]


def exercise(model):
    gen = app.dependency_overrides[database]()
    db = next(gen)
    try:
        result = model(db)
    except Exception:
        gen.close()
        raise
    next(gen, None)
    return result


def test_reviewed_item_warranty_proof_revision_and_private_export(client, shop):
    h, _, _, sale = shop
    issuer = checkout(client, h, sale)
    owner = register(client, "recipient@example.test", None)
    row = client.post(
        WALLET + "/claim", headers=owner, json={"token": issuer["receipt_token"]}
    ).json()
    rid = row["id"]
    path = f"{WALLET}/{rid}/personal"
    initial = client.get(path, headers=owner).json()
    assert initial["immutable_items"] and initial["items"][0]["amount_minor"] == 11801
    assert client.get(path, headers=h).status_code == 404
    assert (
        client.put(
            path,
            headers=owner,
            json={"revision": 0, "items": [{"name": "changed", "amount_minor": 11801}]},
        ).status_code
        == 409
    )

    def fixture(db):
        doc = m.Document(
            user_id=db.scalar(select(m.WalletReceipt.user_id).where(m.WalletReceipt.id == rid)),
            state="review_required",
            mime="image/png",
            checksum="f" * 64,
        )
        db.add(doc)
        db.flush()
        return doc.id

    proof = exercise(fixture)
    fields = {"revision": 0, "tags": ["Family"], "proofs": [proof]}
    saved = client.put(path, headers=owner, json=fields)
    assert saved.status_code == 200 and saved.json()["revision"] == 1
    assert client.put(path, headers=owner, json=fields).status_code == 409
    item = {
        "kind": "warranty",
        "line": 0,
        "receipt_id": rid,
        "end": "2035-04-01",
        "serial": "private-123",
        "source": "warranty_card",
        "confidence": "documented",
        "contact": "Sample retailer",
        "confirmed": True,
        "reminder": PREF,
    }
    headers = {**owner, **TICKET}
    assert client.post(CARE, headers=headers, json=item).status_code == 422
    item["proof_id"] = proof
    assert client.post(CARE, headers={**h, **TICKET}, json=item).status_code == 404
    saved = client.post(CARE, headers=headers, json=item)
    assert saved.status_code == 201, saved.text
    result = saved.json()
    assert (
        result["details"]["duration_days"]
        == (date(2035, 4, 1) - date.fromisoformat(row["purchased_on"])).days
    )
    assert client.post(CARE, headers=headers, json=item).json() == result
    assert (
        client.post(CARE, headers=headers, json={**item, "claim": "requested"}).status_code == 409
    )
    current = f"{CARE}/{result['id']}"
    update = {
        "revision": 1,
        "details": {
            **item,
            "claim": "requested",
            "reminder": {**PREF, "snooze_until": "2035-03-31"},
        },
    }
    assert client.put(current, headers=h, json=update).status_code == 404
    assert client.put(current, headers=owner, json=update).json()["revision"] == 2
    assert client.put(current, headers=owner, json=update).status_code == 409
    assert not client.get(CARE, headers=h).json()
    export = client.get("/api/v1/account/export", headers=owner).json()
    assert export["warranties_and_renewals"][0]["details"]["claim"] == "requested"
    assert export["wallet_details"][0]["tags"] == ["Family"]
    assert "private-123" not in client.get("/api/v1/account/export", headers=h).text
    assert "private-123" not in client.get(WALLET + "/" + rid + "/portable", headers=owner).text


def test_manual_line_totals_completed_return_and_separate_deadlines(client):
    owner = register(client, "owner@example.test", None)
    second = register(client, "second@example.test", None)
    rid = purchase(client, owner)
    root = WALLET + "/" + rid
    details = root + "/personal"
    assert client.patch(
        root, headers=owner, json={"return_until": "2031-04-30", "warranty_until": "2031-06-30"}
    ).is_success
    for kind in ("return", "warranty"):
        assert client.put(root + "/reminders/" + kind, headers=owner, json=PREF).is_success
    assert exercise(lambda db: db.scalar(select(func.count()).select_from(m.DeliveryClock))) == 2
    data = {"revision": 0, "items": [{"name": "Notebook", "amount_minor": 150}], "tags": ["Home"]}
    assert client.put(details, headers=owner, json=data).status_code == 422
    data["items"][0]["amount_minor"] = 151
    data["returned_on"] = "2025-04-02"
    assert client.put(details, headers=second, json=data).status_code == 404
    assert (
        client.put(details, headers=owner, json={**data, "tags": ["Home", "HOME"]}).status_code
        == 422
    )
    assert client.put(details, headers=owner, json=data).status_code == 200
    assert client.put(root + "/reminders/return", headers=owner, json=PREF).status_code == 409
    assert [x["kind"] for x in client.get(WALLET + "/reminders", headers=owner).json()] == [
        "warranty"
    ]
    assert exercise(lambda db: db.scalar(select(func.count()).select_from(m.DeliveryClock))) == 1
    item = {
        "kind": "warranty",
        "line": 0,
        "receipt_id": rid,
        "end": "2031-03-01",
        "source": "user",
        "confidence": "reported",
        "confirmed": False,
    }
    assert (
        client.post(CARE, headers={**owner, **TICKET}, json={**item, "line": 5}).status_code == 422
    )
    assert client.post(CARE, headers={**owner, **TICKET}, json=item).status_code == 201
    assert client.put(details, headers=owner, json={"revision": 1}).status_code == 409
    assert client.delete(root + "/reminders/warranty", headers=owner).is_success
    assert exercise(lambda db: db.scalar(select(func.count()).select_from(m.DeliveryClock))) == 0


def test_subscription_consent_calendar_job_delivery_and_cancellation(client, monkeypatch):
    owner = register(client, "test-a@example.test", None)
    other = register(client, "test-b@example.test", None)
    monkeypatch.setattr(m, "now", lambda: datetime(2032, 1, 29, 0, 0, tzinfo=UTC))
    proposed = {
        "kind": "subscription",
        "merchant": "Books",
        "amount_minor": 199,
        "currency": "EUR",
        "source": "suggested",
        "recurrence": "monthly",
        "renewal": "2032-01-31",
        "confirmed": False,
    }
    h = {**owner, **TICKET}
    assert client.post(CARE, headers=h, json={**proposed, "reminder": PREF}).status_code == 422
    initial = client.post(CARE, headers=h, json=proposed).json()
    path = CARE + "/" + initial["id"]
    assert (
        client.post(
            path + "/decision", headers=owner, json={"revision": 1, "action": "advance"}
        ).status_code
        == 409
    )
    assert not exercise(lambda db: care.deliver_due(db, 2**40))
    item = {**proposed, "confirmed": True, "reminder": PREF}
    assert client.put(path, headers=owner, json={"revision": 1, "details": item}).status_code == 200
    due = int(datetime(2032, 1, 29, 3, 30, tzinfo=UTC).timestamp())
    assert exercise(lambda db: care.deliver_due(db, due - 1)) == 0
    assert exercise(lambda db: care.deliver_due(db, due)) == 1
    assert exercise(lambda db: care.deliver_due(db, due)) == 0
    inbox = WALLET + "/inbox"
    notices = client.get(inbox, headers=owner).json()
    assert len(notices) == 1 and notices[0]["resource_id"] == initial["id"]
    assert client.get(inbox, headers=other).json() == []
    read = inbox + "/" + notices[0]["id"] + "/read"
    assert client.post(read, headers=other).status_code == 404
    assert client.post(read, headers=owner).json() == client.post(read, headers=owner).json()
    assert not client.get(inbox, headers=owner).json()
    for rev, deadline in ((2, "2032-02-29"), (3, "2032-03-31")):
        request = {"revision": rev, "action": "advance"}
        res = client.post(path + "/decision", headers=owner, json=request)
        assert res.json()["details"]["renewal"] == deadline
        assert client.post(path + "/decision", headers=owner, json=request).status_code == 409
    assert client.post(
        path + "/decision", headers=owner, json={"revision": 4, "action": "cancel"}
    ).is_success
    assert exercise(lambda db: care.deliver_due(db, 2**40)) == 0
    assert exercise(lambda db: db.scalar(select(func.count()).select_from(m.Invoice))) == 0


@pytest.mark.parametrize(
    "day,cycle,expected",
    [
        ("2032-02-29", "yearly", "2033-02-28"),
        ("2030-11-30", "quarterly", "2031-02-28"),
        ("2030-12-27", "weekly", "2031-01-03"),
    ],
)
def test_calendar_transitions(day, cycle, expected):
    d = date.fromisoformat(day)
    assert care.next_date(d, d.day, cycle).isoformat() == expected
