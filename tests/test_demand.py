from datetime import UTC, datetime, timedelta

from conftest import register
from grove import db as m
from grove.auth import database
from grove.demand import estimates, evaluate
from grove.main import app


def test_walk_forward_baselines_sparse_dates_and_no_lookahead():
    assert evaluate([1] * 41)["state"] == "insufficient_history"
    assert evaluate([10] * 50 + [0] * 14)["state"] == "insufficient_history"
    assert evaluate([0] * 84)["state"] == "insufficient_history"
    data = [1, 5, 3, 12, 0, 0, 8] * 12
    result = evaluate(data)
    assert result["method"] == "prior_week"
    assert result["value"] == 1 and result["rolling_origins"] == 28
    assert result["scores"]["prior_week"]["wape_bps"] == 0
    assert result["scores"]["seven_day_mean"]["mae"] > 0
    assert result["scores"]["weekday_smoothing"]["mae"] == 0
    growing = [v for week in range(12) for v in [week * 100] * 7]
    pre = estimates(growing[:56])
    assert pre == {"prior_week": 700, "seven_day_mean": 700, "weekday_smoothing": 613}
    growing[56:] = [50000] * 28
    assert estimates(growing[:56]) == pre
    assert evaluate(growing)["scores"]["prior_week"]["mae"] == 12325
    interval = evaluate([1, 2, 50, 100, 4, 15] * 10)
    assert 0 <= interval["lower"] <= interval["value"] <= interval["upper"]


def test_demand_store_product_currency_and_excluded_today(client, shop, monkeypatch):
    owner, store, product, _ = shop
    start = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
    monkeypatch.setattr(m, "now", lambda: start + timedelta(days=70))
    route = "/api/v1/analytics/demand"
    args = dict(store_id=store["id"], product_id=product["id"], metric="quantity")
    assert client.get(route, headers=owner, params=args).json()["state"] == "insufficient_history"
    assert (
        client.get(
            route, headers=owner, params={"store_id": store["id"], "metric": "quantity"}
        ).status_code
        == 422
    )
    other = register(client, "outside@example.test")
    assert client.get(route, headers=other, params=args).status_code == 404
    new = client.post("/api/v1/stores", headers=owner, json={"name": "Second store"}).json()["id"]
    gen = app.dependency_overrides[database]()
    db = next(gen)
    try:
        actor = db.query(m.User).filter_by(email="owner@example.test").one()
        for i in range(71):
            amount = 901 if i < 70 else 90000000
            line = {
                "product_id": product["id"],
                "quantity": "1.125" if i < 70 else "500",
                "unit": "unit",
                "total_minor": amount,
            }
            db.add(
                m.Invoice(
                    tenant_id=store["tenant_id"],
                    store_id=store["id"],
                    actor_id=actor.id,
                    number=f"D{i}",
                    idempotency_key=f"forecast-{i}",
                    request_hash="fixture",
                    receipt_token_hash=f"expired-{i}",
                    receipt_expires=1,
                    created_at=start + timedelta(days=i),
                    snapshot={"lines": [line], "currency": "INR"},
                    total_minor=amount,
                    subtotal_minor=amount,
                    tax_minor=0,
                    payment_status="pending",
                    refunded_minor=amount if i == 55 else 0,
                )
            )
        db.commit()
    finally:
        gen.close()
    estimate = client.get(route, headers=owner, params=args).json()
    assert (
        estimate["state"] == "estimate" and estimate["scale"] == 1000 and estimate["value"] == 1125
    )
    assert estimate["calendar"]["festival_adjustment"] is False and not estimate["automatic_order"]
    assert estimate["days"] == 70
    sales = client.get(route, headers=owner, params={"store_id": store["id"]}).json()
    assert sales["value"] == 901 and sales["unit"] == "INR" and sales["lower"] == sales["upper"]
    assert (
        client.get(route, headers=owner, params={"store_id": new}).json()["state"]
        == "insufficient_history"
    )
    assert client.get("/api/v1/purchases", headers=owner).json() == []
