from datetime import datetime

from conftest import register
from test_workflows import checkout


def test_provisional_actor_binding_cannot_issue_another_users_sale(client, shop):
    headers, _, _, sale = shop
    response = client.post(
        "/api/v1/pos/checkout",
        headers={**headers, "Idempotency-Key": "other-actor-sale", "X-Checkout-Actor": "0" * 32},
        json=sale,
    )
    assert response.status_code == 403
    assert client.get("/api/v1/invoices", headers=headers).json() == []


def test_business_midnight_controls_invoice_date_and_series(client, shop, monkeypatch):
    class FrozenTime(datetime):
        @classmethod
        def now(cls, tz=None):
            actual = datetime.fromisoformat("2026-03-31T20:00:00+00:00")
            return actual.astimezone(tz) if tz else actual.replace(tzinfo=None)

    monkeypatch.setattr("grove.routers.pos.datetime", FrozenTime)
    headers, _, _, sale = shop
    invoice = checkout(client, headers, sale)
    assert invoice["snapshot"]["issued_on"] == "2026-04-01"
    assert invoice["number"].startswith("2627/")


def test_return_quantity_and_budget_reflect_recorded_partial_return(client, shop):
    merchant, _, product, sale = shop
    sale["lines"][0]["quantity"] = "2"
    invoice = checkout(client, merchant, sale)
    consumer = register(client, "receipt-owner@example.test", business=None)
    claim = client.post(
        "/api/v1/wallet/claim", headers=consumer, json={"token": invoice["receipt_token"]}
    )
    assert claim.status_code == 201, claim.text
    receipt = claim.json()
    budget = client.post(
        "/api/v1/budgets",
        headers=consumer,
        json={
            "month": receipt["purchased_on"][:7],
            "category": receipt["category"],
            "currency": receipt["currency"],
            "limit_minor": 50000,
        },
    )
    assert budget.status_code == 200, budget.text
    refund = client.post(
        f"/api/v1/invoices/{invoice['id']}/refund",
        headers={**merchant, "Idempotency-Key": "return-quantity-recovery"},
        json={
            "reason": "Synthetic return",
            "restock": False,
            "lines": [{"product_id": product["id"], "quantity": "0.5"}],
        },
    )
    assert refund.status_code == 200, refund.text
    status = client.get(f"/api/v1/invoices/{invoice['id']}/returns", headers=merchant)
    assert status.status_code == 200, status.text
    remaining = invoice["total_minor"] - refund.json()["amount_minor"]
    assert status.json()["remaining_minor"] == remaining
    assert status.json()["lines"][0]["remaining_quantity"] == "1.5"
    assert client.get("/api/v1/budgets", headers=consumer).json()[0]["spent_minor"] == remaining
    assert (
        client.get(f"/api/v1/invoices/{invoice['id']}/returns", headers=consumer).status_code == 403
    )


def test_oversize_multipart_rejected_without_document(client):
    headers = register(client, business=None)
    response = client.post(
        "/api/v1/documents",
        headers=headers,
        files={"file": ("oversized.png", b"x" * (7 * 1024 * 1024), "image/png")},
    )
    assert response.status_code == 413, response.text
    assert client.get("/api/v1/documents", headers=headers).json() == []
