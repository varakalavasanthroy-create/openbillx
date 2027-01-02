import hashlib
import time
from datetime import UTC, datetime, timedelta

import pyotp
import pytest
from conftest import PASSWORD, register
from cryptography.fernet import Fernet
from fastapi import HTTPException
from grove import db as m
from grove import ocr, protection
from grove.auth import database
from grove.main import app
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker
from test_workflows import checkout

auth = "/api/v1/auth/"
wallet = "/api/v1/wallet"
origin = {"Origin": "http://localhost:3000"}


def test_authenticator_replay_and_password_recovery(client, monkeypatch):
    check_recovery(client, monkeypatch, ("authenticator/start", "authenticator/confirm", "recover"))


def test_mfa_and_reset_aliases(client, monkeypatch):
    check_recovery(client, monkeypatch, ("mfa/setup", "mfa/verify", "password-reset"))


def check_recovery(client, monkeypatch, paths):
    monkeypatch.setenv("MFA_ENCRYPTION_KEY", Fernet.generate_key().decode())
    h = register(client)
    password = PASSWORD
    credentials = {"email": "owner@example.test", "password": password}
    prior = client.post(auth + "login", headers=origin, json=credentials).json()["access_token"]
    reauth = {"current_password": password}
    setup = client.post(auth + paths[0], headers=h, json=reauth).json()["setup_key"]
    totp = pyotp.TOTP(setup)
    code = totp.now()
    result = client.post(auth + paths[1], headers=h, json={**reauth, "code": code})
    assert result.status_code == 200, result.text
    backups = result.json()["backup_codes"]
    assert len(set(backups)) == 8
    assert client.get("/api/v1/me", headers={"Authorization": "Bearer " + prior}).status_code == 401
    for attempt in ("", code):
        assert (
            client.post(
                auth + "login", headers=origin, json={**credentials, "code": attempt}
            ).status_code
            == 401
        )
    fresh = totp.at(int(time.time()) + 30)
    assert (
        client.post(auth + "login", headers=origin, json={**credentials, "code": fresh}).status_code
        == 200
    )
    key = client.post(auth + "recovery-key", headers=h, json={**reauth, "code": backups[0]}).json()[
        "recovery_key"
    ]
    session = app.dependency_overrides[database]()
    record = next(session).scalar(select(m.AccountSecurity))
    assert setup not in record.encrypted_seed
    assert backups[1] not in record.backup_hashes and record.recovery_hash != key
    session.close()
    exported = client.get("/api/v1/account/export", headers=h).text
    assert setup not in exported and backups[1] not in exported and key not in exported
    credentials["password"] = "A-new-password-for-recovery"

    def reset(code):
        return client.post(
            auth + paths[2],
            headers=origin,
            json={**credentials, "recovery_key": key, "code": code},
        )

    assert reset(backups[0]).status_code == 401
    assert reset(backups[1]).status_code == 200
    assert reset(backups[2]).status_code == 401
    assert client.get("/api/v1/me", headers=h).status_code == 401
    assert client.post(auth + "login", headers=origin, json=credentials).status_code == 401
    assert (
        client.post(
            auth + "login", headers=origin, json={**credentials, "code": backups[2]}
        ).status_code
        == 200
    )
    assert (
        client.post(
            auth + "login", headers=origin, json={**credentials, "code": backups[2]}
        ).status_code
        == 401
    )
    assert (
        client.post(
            auth + "authenticator/disable",
            headers=origin,
            json={"current_password": credentials["password"], "code": backups[3]},
        ).status_code
        == 200
    )
    assert client.post(auth + "login", headers=origin, json=credentials).status_code == 200


def test_recovery_replacement_and_reauthentication(client, monkeypatch):
    monkeypatch.delenv("MFA_ENCRYPTION_KEY", raising=False)
    h = register(client)
    data = {"current_password": PASSWORD}
    assert client.post(auth + "authenticator/start", headers=h, json=data).status_code == 503
    assert (
        client.post(
            auth + "recovery-key", headers=h, json={"current_password": "incorrect password"}
        ).status_code
        == 403
    )
    old, new = [
        client.post(auth + "recovery-key", headers=h, json=data).json()["recovery_key"]
        for _ in range(2)
    ]

    def reset(key):
        return client.post(
            auth + "recover",
            headers=origin,
            json={
                "email": "owner@example.test",
                "password": "new-secure-password",
                "recovery_key": key,
            },
        )

    assert reset(old).status_code == 401
    assert (
        client.post(
            auth + "change-password",
            headers=h,
            json={**data, "new_password": "other-secure-password"},
        ).status_code
        == 200
    )
    assert reset(new).status_code == 401


def test_production_configuration_rejects_unsafe_defaults(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://localhost/test")
    origin = "https://billing.example.test"
    monkeypatch.setenv("PUBLIC_WEB_URL", origin)
    monkeypatch.setenv("COOKIE_SECURE", "false")
    with pytest.raises(RuntimeError):
        protection.validate_production([origin])
    monkeypatch.setenv("COOKIE_SECURE", "true")
    with pytest.raises(RuntimeError):
        protection.validate_production(["*"])
    monkeypatch.setenv("MFA_ENCRYPTION_KEY", "")
    with pytest.raises(HTTPException):
        protection.validate_production([origin])
    monkeypatch.setenv("MFA_ENCRYPTION_KEY", Fernet.generate_key().decode())
    protection.validate_production([origin])


def test_marketing_window_cap_pause_and_withdrawal(client):
    h = register(client)

    def consent(customer, granted):
        assert client.post(
            "/api/v1/consents",
            headers=h,
            json={
                "customer_id": customer,
                "purpose": "marketing",
                "policy_version": "1",
                "granted": granted,
            },
        ).is_success

    customers = [
        client.post("/api/v1/customers", headers=h, json={"name": name}).json()["id"]
        for name in ["A", "B", "C"]
    ]
    for cid in customers:
        consent(cid, True)
    base = "/api/v1/campaigns"

    def campaign(at):
        return (
            base
            + "/"
            + client.post(
                base,
                headers=h,
                json={"title": "Local", "message": "Test", "recipient_cap": 1, "scheduled_at": at},
            ).json()["id"]
        )

    assert client.post(campaign(4102444800) + "/preview-send", headers=h).status_code == 409
    path = campaign(1)
    assert client.post(path + "/state?state=pause", headers=h).json()["status"] == "paused"
    assert client.post(path + "/preview-send", headers=h).status_code == 409
    consent(customers[0], False)
    assert client.post(path + "/state?state=resume", headers=h).is_success
    for count in (1, 0):
        assert client.post(path + "/preview-send", headers=h).json() == {
            "local_previews": count,
            "live_messages_sent": 0,
        }
    session = app.dependency_overrides[database]()
    row = next(session).scalar(select(m.Outbox).where(m.Outbox.topic == "campaign.local_preview"))
    assert row.payload["customer_id"] != customers[0]
    session.close()
    other = register(client, "unrelated@example.test")
    assert client.post(path + "/state?state=pause", headers=other).status_code == 404


def test_deadline_opt_in_tracks_edits_and_timezone(client):
    h = register(client, business=None)
    other = register(client, "other@example.test", None)
    today = datetime.now(UTC).date()
    rid = client.post(
        wallet,
        headers=h,
        json={"purchased_on": str(today), "merchant": "Store", "amount_minor": 123},
    ).json()["id"]
    url = wallet + "/" + rid
    path = url + "/reminders/return"
    body = {"days_before": 2, "timezone": "UTC"}
    assert client.put(path, headers=h, json=body).status_code == 409
    assert client.put(path, headers=h, json={**body, "timezone": "../invalid"}).status_code == 422
    assert client.patch(
        url, headers=h, json={"return_until": str(today + timedelta(days=1))}
    ).is_success
    assert client.put(path, headers=other, json=body).status_code == 404
    for _ in range(2):
        assert client.put(path, headers=h, json=body).json()["status"] == "due"
    assert len(client.get(wallet + "/reminders?due_only=true", headers=h).json()) == 1
    assert not client.get(wallet + "/reminders", headers=other).json()
    assert client.patch(
        url, headers=h, json={"return_until": str(today + timedelta(days=8))}
    ).is_success
    assert client.get(wallet + "/reminders", headers=h).json()[0]["status"] == "upcoming"
    assert client.delete(path, headers=h).is_success
    assert client.get(wallet + "/reminders", headers=h).json() == []


def test_private_split_settlements_and_refund_review(client, shop):
    owner, _, _, sale = shop
    inv = checkout(client, owner, sale)
    h = register(client, "buyer@example.test", None)
    receipt = client.post(wallet + "/claim", headers=h, json={"token": inv["receipt_token"]}).json()
    path = wallet + "/" + receipt["id"] + "/plan"
    assert client.get(path, headers=owner).status_code == 404

    def post(url, key, data):
        return client.post(url, headers={**h, "Idempotency-Key": key}, json=data)

    data = {
        "expected_minor": inv["total_minor"],
        "mode": "weights",
        "people": [{"name": "One"}, {"name": "Two", "units": 2}],
    }
    assert post(path, "first-key", {**data, "mode": "basis_points"}).status_code == 422
    assert post(path, "first-key", {**data, "mode": "amounts"}).status_code == 422
    plan = post(path, "first-key", data).json()
    assert [o["amount_minor"] for o in plan["obligations"]] == [3934, 7867]
    assert post(path, "first-key", data).json() == plan
    assert post(path, "first-key", {**data, "expected_minor": 10}).status_code == 409
    event = path + "/" + plan["id"] + "/events"
    settled = {"action": "settled", "participant": "One"}
    for _ in range(2):
        assert len(post(event, "event-key", settled).json()["history"]) == 1
    assert post(event, "event-key", {**settled, "action": "reopened"}).status_code == 409
    assert client.post(
        "/api/v1/invoices/" + inv["id"] + "/refund",
        headers={**owner, "Idempotency-Key": "refund-key"},
        json={"reason": "Return"},
    ).is_success
    assert client.get(path, headers=h).json()["needs_review"]
    assert post(event, "other-key", {**settled, "participant": "Two"}).status_code == 409
    assert len(post(event, "undo-key", {**settled, "action": "reopened"}).json()["history"]) == 2
    assert len(client.get("/api/v1/account/export", headers=h).json()["split_events"]) == 2
    assert not client.get("/api/v1/account/export", headers=owner).json()["splits"]


def test_worker_integrity_and_transient_recovery(client, tmp_path, monkeypatch):
    register(client)
    session = app.dependency_overrides[database]()
    db = next(session)
    factory = sessionmaker(db.bind)
    record = m.Document(
        user_id=db.scalar(select(m.User.id)),
        mime="image/png",
        checksum=hashlib.sha256(b"original").hexdigest(),
    )
    db.add(record)
    db.commit()
    (tmp_path / record.id).write_bytes(b"changed")
    session.close()
    monkeypatch.setenv("DOCUMENT_DIR", str(tmp_path))
    monkeypatch.setattr(ocr, "Session", factory)
    monkeypatch.setattr(ocr, "extract", lambda raw: pytest.fail("corrupt upload reached OCR"))
    assert ocr.run_once()
    with factory() as db:
        assert db.scalar(select(m.Document.state)) == "failed"
    events = iter([None] * 7 + [True, None, False])
    delays = []

    def poll():
        outcome = next(events)
        if outcome is None:
            raise OperationalError("offline", {}, Exception())
        return outcome

    with pytest.raises(StopIteration):
        ocr.work(poll, delays.append)
    assert delays == [1, 2, 4, 8, 16, 30, 30, 1, 2]

    completed = []

    def finish_one():
        completed.append("committed")
        assert len(completed) == 1
        return True

    ocr.work(finish_one, delays.append, stopping=lambda: bool(completed))
    assert completed == ["committed"]


def test_ocr_verified_item_suggestions_and_local_dates():
    result = ocr.fields("दिनांक २०२६-०३-१२\nचाय २ × १०.५० = २१.००\nCoffee 2 x 10.00 10.00\nकुल २१.००")
    assert result["suggested_items"] == [
        {"name": "चाय", "quantity": 2, "unit_minor": 1050, "total_minor": 2100}
    ]
    assert ocr.fields("மொத்தம்\u200c 10.30")["suggested_total_minor"] == 1030
    assert "line_arithmetic_mismatch" in result["warnings"]
    assert result["suggested_purchased_on"] == "2026-03-12"
    assert ocr.fields("தேதி 2026-03-12\nతేదీ 2026-03-13")["suggested_purchased_on"] is None


def test_existing_account_joins_invited_store_once(client, shop):
    owner, store, _, _ = shop
    staff = register(client, "staff@example.test", "Another business")
    invite = client.post(
        "/api/v1/invitations",
        headers=owner,
        json={"email": "staff@example.test", "role": "cashier", "store_ids": [store["id"]]},
    ).json()
    url = "/api/v1/memberships/join"
    data = {"token": invite["token"]}
    assert client.post(url, headers=owner, json=data).status_code == 400
    member = client.post(url, headers=staff, json=data)
    assert member.status_code == 201, member.text
    assert member.json()["role"] == "cashier"
    assert client.post(url, headers=staff, json=data).status_code == 400
    assert len(client.get("/api/v1/me", headers=staff).json()["memberships"]) == 2
    scoped = {**staff, "X-Tenant": member.json()["tenant_id"]}
    assert client.get("/api/v1/stores", headers=scoped).json()[0]["id"] == store["id"]
    assert (
        client.post(
            "/api/v1/products",
            headers=scoped,
            json={"sku": "X", "name": "Test", "price_minor": 100},
        ).status_code
        == 403
    )
