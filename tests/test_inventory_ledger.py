"""The merchant catalog and movement history must agree within each authorized branch."""

from datetime import UTC, datetime
from decimal import Decimal

from conftest import PASSWORD, register
from grove import db as m
from grove.auth import database
from grove.main import app
from sqlalchemy import event

API = "/api/v1"


def test_store_catalog_bounds_stock_queries_and_preserves_quantities(client, shop):
    owner, store, item, _ = shop
    branch = client.post(API + "/stores", headers=owner, json={"name": "Other"}).json()
    data = dict(product_id=item["id"], reason="Stock count")
    for key, quantity in [(store["id"], "-0.875"), (branch["id"], "3.125")]:
        result = client.post(
            API + "/inventory/adjust",
            headers=owner,
            json=dict(data, store_id=key, quantity=quantity),
        )
        assert result.status_code == 201
    handle = app.dependency_overrides[database]()
    db = next(handle)
    try:
        engine = db.get_bind()
        db.add_all(
            m.Product(
                tenant_id=store["tenant_id"], sku=f"Z{i:03d}", name=f"Zinc {i:03d}", price_minor=200
            )
            for i in range(200)
        )
        db.commit()
    finally:
        handle.close()
    queries = []

    def count_stock_queries(conn, cursor, statement, params, context, many):
        if "stock_movements" in statement.lower():
            queries.append(statement)

    def catalog(**params):
        queries.clear()
        result = client.get(API + "/products", headers=owner, params=params)
        assert result.status_code == 200
        return result.json()

    event.listen(engine, "before_cursor_execute", count_stock_queries)
    try:
        page = catalog(store_id=store["id"], limit=200)
        assert len(page) == 200 and len(queries) == 1
        assert page[0]["sku"] == "TEA" and page[0]["stock"] == "9.125"
        assert all(row["stock"] == "0.000" for row in page[1:])
        assert all("value_minor" not in row for row in page)
        assert [row["sku"] for row in catalog(store_id=store["id"], offset=200)] == ["Z199"]
        assert len(queries) == 1
        assert catalog(store_id=branch["id"], q="TEA")[0]["stock"] == "3.125"
        assert catalog(q="TEA")[0]["stock"] is None and queries == []
        assert catalog(store_id=store["id"], q="absent") == [] and queries == []
    finally:
        event.remove(engine, "before_cursor_execute", count_stock_queries)


def test_store_movement_cursor_scope_and_cost_visibility(client, shop):
    owner, store, tea, _ = shop
    branch = client.post(API + "/stores", headers=owner, json={"name": "Other"}).json()
    product = client.post(
        API + "/products",
        headers=owner,
        json={"sku": "BEAN", "name": "Beans", "unit": "kg", "track_cost": True, "price_minor": 700},
    ).json()
    key = product["id"]
    filters = {"store_id": store["id"], "product_id": key}
    history = API + "/inventory/history"
    valuation = API + "/inventory/valuation"
    handle = app.dependency_overrides[database]()
    db = next(handle)
    try:
        # Imported movements can share one timestamp. Use the id as a stable tie breaker.
        for i in range(3):
            db.add(
                m.Stock(
                    id=str(i + 1) * 32,
                    tenant_id=store["tenant_id"],
                    **filters,
                    created_at=datetime(2026, 1, 1, tzinfo=UTC),
                    reason="Opening",
                    quantity=Decimal("1.250"),
                    value_minor=250,
                )
            )
        db.commit()
    finally:
        handle.close()
    first = client.get(history, headers=owner, params={**filters, "limit": 2}).json()
    assert [r["id"] for r in first] == ["1" * 32, "2" * 32]
    assert all(r["quantity_text"] == "1.250" for r in first)
    cursor = {**filters, "before_id": first[-1]["id"]}
    # New stock arriving between requests must not repeat entries on the next page.
    assert (
        client.post(
            API + "/inventory/adjust",
            headers=owner,
            json={**filters, "quantity": "1", "unit_cost_minor": 100, "reason": "Delivery"},
        ).status_code
        == 201
    )
    assert [r["id"] for r in client.get(history, headers=owner, params=cursor).json()] == ["3" * 32]
    for wrong in ({"product_id": tea["id"]}, {"store_id": branch["id"]}, {"before_id": "unknown"}):
        assert client.get(history, headers=owner, params={**cursor, **wrong}).status_code == 404
    for invalid in ({"limit": 0}, {"limit": 201}, {"offset": 1}):
        assert client.get(history, headers=owner, params={**cursor, **invalid}).status_code == 422
    report = client.get(valuation, headers=owner, params={"store_id": store["id"]}).json()
    assert report["costed_value_minor"] == 850 and report["unvalued_products"] == 1
    assert report["lines"][0] == {
        "product_id": key,
        "sku": "BEAN",
        "name": "Beans",
        "unit": "kg",
        "quantity": "4.750",
        "value_minor": 850,
    }
    assert report["lines"][1]["value_minor"] is None
    outsider = register(client, email="unrelated@example.test")
    assert client.get(history, headers=outsider, params=cursor).status_code == 404
    for role in ("cashier", "manager"):
        email = f"{role}-branch@example.test"
        token = client.post(
            API + "/invitations",
            headers=owner,
            json={"role": role, "email": email, "store_ids": [branch["id"]]},
        ).json()["token"]
        user = client.post(
            API + "/auth/accept-invitation",
            headers={"Origin": "http://localhost:3000"},
            json={"name": "Staff", "email": email, "password": PASSWORD, "token": token},
        ).json()
        staff = {"Authorization": "Bearer " + user["access_token"]}
        assert (
            client.get(
                API + "/products", headers=staff, params={"store_id": store["id"]}
            ).status_code
            == 404
        )
        for url in (history, valuation):
            assert client.get(url, headers=staff, params=filters).status_code == (
                403 if role == "cashier" else 404
            )
            result = client.get(url, headers=staff, params={"store_id": branch["id"]})
            assert result.status_code == (403 if role == "cashier" else 200)
            if role == "manager":
                assert result.json() == (
                    []
                    if url == history
                    else {"costed_value_minor": 0, "unvalued_products": 0, "lines": []}
                )
