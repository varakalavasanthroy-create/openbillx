import hashlib
import hmac
import json
import time

from test_workflows import checkout


def test_sandbox_signature_amount_replay_and_terminal_state(client, shop, monkeypatch):
    headers, _, _, sale = shop
    sale["tender"] = "external_pending"
    invoice = checkout(client, headers, sale)
    intent = client.post(
        "/api/v1/payments/sandbox-intents",
        headers={**headers, "Idempotency-Key": "intent-0001"},
        json={"invoice_id": invoice["id"]},
    )
    assert intent.status_code == 201, intent.text
    payment = intent.json()
    secret = "synthetic-test-secret-32-characters-minimum"
    monkeypatch.setenv("SANDBOX_WEBHOOK_SECRET", secret)
    event = {
        "payment_id": payment["id"],
        "amount_minor": payment["amount_minor"],
        "state": "captured",
        "event_id": "event-0001",
        "timestamp": int(time.time()),
    }

    def send(payload, valid=True):
        raw = json.dumps(payload).encode()
        signature = (
            hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest() if valid else "forged"
        )
        return client.post(
            "/api/v1/payments/sandbox-events",
            headers={
                **headers,
                "X-Signature": signature,
                "Content-Type": "application/json",
            },
            content=raw,
        )

    assert send(event, False).status_code == 401
    assert send({**event, "amount_minor": 1}).status_code == 409
    assert send(event).json()["state"] == "sandbox_captured"
    assert send(event).json()["ignored"] == "duplicate"
    assert send({**event, "state": "failed"}).status_code == 409
    assert send({**event, "event_id": "another-capture"}).json()["ignored"] == "terminal_state"
    assert send(event).json()["ignored"] == "duplicate"
    assert (
        send({**event, "state": "failed", "event_id": "event-later"}).json()["state"]
        == "sandbox_captured"
    )
    assert send({**event, "timestamp": int(time.time()) - 1000}).status_code == 400
    assert (
        client.get("/api/v1/invoices/" + invoice["id"], headers=headers).json()["payment_status"]
        == "pending"
    )
    assert len(client.get("/api/v1/accounting/journals", headers=headers).json()) == 1


def test_payout_requires_confirmation_and_posts_once(client, shop):
    headers, _, _, sale = shop
    invoice = checkout(client, headers, sale)
    credit = client.post(
        f"/api/v1/invoices/{invoice['id']}/refund",
        headers={**headers, "Idempotency-Key": "cash-return-1"},
        json={"reason": "Damaged"},
    ).json()
    assert credit["settlement"] == "payable"
    url = "/api/v1/refunds/" + credit["id"] + "/cash-payout"
    data = {"amount_minor": credit["amount_minor"], "state": "settled", "reference": "Till slip 42"}

    def pay(**changes):
        return client.post(url, headers=headers, json={**data, **changes})

    def balance():
        rows = client.get("/api/v1/accounting/trial-balance", headers=headers).json()["accounts"]
        return {r["account"]: r["balance_minor"] for r in rows}

    assert pay().status_code == 409
    assert pay(state="initiated").status_code == 200
    assert pay(amount_minor=1).status_code == 409
    assert balance()["cash"] == -balance()["refund_payable"] == invoice["total_minor"]
    assert pay().json()["settlement"] == "settled"
    assert pay().json()["replayed"]
    assert pay(reference="other").status_code == 409
    assert balance()["cash"] == balance()["refund_payable"] == 0
    assert len(client.get("/api/v1/accounting/journals", headers=headers).json()) == 3


def test_unpaid_invoice_return_only_reduces_receivables(client, shop):
    headers, _, _, sale = shop
    invoice = checkout(client, headers, {**sale, "tender": "external_pending"})
    credit = client.post(
        f"/api/v1/invoices/{invoice['id']}/refund",
        headers={**headers, "Idempotency-Key": "external-return"},
        json={"reason": "Damaged"},
    ).json()
    assert credit["settlement"] == "credited"
    assert (
        client.post(
            "/api/v1/refunds/" + credit["id"] + "/cash-payout",
            headers=headers,
            json={"amount_minor": credit["amount_minor"], "state": "initiated", "reference": "ref"},
        ).status_code
        == 409
    )
    assert all(
        r["balance_minor"] == 0
        for r in client.get("/api/v1/accounting/trial-balance", headers=headers).json()["accounts"]
    )
