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
    for _ in range(2):
        assert send(event).json()["state"] == "sandbox_captured"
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
