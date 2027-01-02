"""Checkout should read each tenant's cart once, irrespective of the number of SKUs."""

from decimal import Decimal

from conftest import register
from grove import db as m
from grove.auth import database
from grove.main import app
from sqlalchemy import event, select
from test_workflows import checkout

API = "/api/v1"


def test_full_cart_cost_order_and_bounded_reads(client, shop):
    owner, store, tea, sale = shop
    handle = app.dependency_overrides[database]()
    db = next(handle)
    try:
        engine = db.get_bind()
        extra = [
            m.Product(
                tenant_id=store["tenant_id"],
                sku=f"PACK-{i:03}",
                name=f"Pack {i}",
                price_minor=103,
                track_cost=i == 0,
            )
            for i in range(199)
        ]
        db.add_all(extra)
        db.flush()
        for i, product in enumerate(extra):
            db.add(
                m.Stock(
                    tenant_id=store["tenant_id"],
                    store_id=store["id"],
                    product_id=product.id,
                    reason="Opening",
                    quantity=Decimal("2"),
                    value_minor=201 if i == 0 else None,
                )
            )
        db.commit()
        costed = extra[0].id
        sale["lines"].extend(
            {"product_id": product.id, "quantity": "1"} for product in reversed(extra)
        )
    finally:
        handle.close()

    reads = []

    def capture(conn, cursor, statement, params, context, many):
        if statement.lstrip().upper().startswith("SELECT"):
            reads.append(statement.lower())

    event.listen(engine, "before_cursor_execute", capture)
    try:
        preview = client.post(API + "/pos/preview", headers=owner, json=sale)
        assert preview.status_code == 200
        assert sum("from products" in s for s in reads) == 1
        assert not any("stock_movements" in s for s in reads)
        reads.clear()
        issued = checkout(client, owner, sale)
        assert issued["snapshot"]["lines"] == preview.json()["lines"]
        assert [line["product_id"] for line in issued["snapshot"]["lines"]] == [
            line["product_id"] for line in sale["lines"]
        ]
        for table in ("stores", "invoices", "products", "stock_movements"):
            assert sum(table in s for s in reads) == 1, table
        reads.clear()
        replay = checkout(client, owner, sale)
        assert replay["id"] == issued["id"] and replay["receipt_token"] is None
        assert not any("products" in s or "stock_movements" in s for s in reads)
        assert sum("stores" in s or "invoices" in s for s in reads) == 1
        if engine.dialect.name == "postgresql":
            assert len(reads) == 5
    finally:
        event.remove(engine, "before_cursor_execute", capture)

    handle = app.dependency_overrides[database]()
    db = next(handle)
    try:
        sold = {
            row.product_id: row.value_minor
            for row in db.scalars(select(m.Stock).where(m.Stock.reference == issued["id"]))
        }
        assert len(sold) == 200
        assert sold[tea["id"]] is None and sold[costed] == -101
    finally:
        handle.close()
    assert client.get(API + "/accounting/trial-balance", headers=owner).json()["balanced"]


def test_branch_change_cannot_reuse_key_or_borrow_stock(client, shop):
    owner, _, product, sale = shop
    second = client.post(API + "/stores", headers=owner, json={"name": "Second"}).json()
    original = checkout(client, owner, sale)
    url = API + "/pos/checkout"
    changed = {**sale, "store_id": second["id"]}
    headers = {**owner, "Idempotency-Key": "sale-test-0001"}
    conflict = client.post(url, headers=headers, json=changed)
    assert conflict.status_code == 409 and "Idempotency" in conflict.json()["detail"]
    headers["Idempotency-Key"] = "second-store-fresh"
    shortage = client.post(url, headers=headers, json=changed)
    assert shortage.status_code == 409 and "Insufficient" in shortage.json()["detail"]
    assert (
        client.post(url, headers=headers, json={**sale, "lines": sale["lines"] * 2}).status_code
        == 400
    )
    outsider = register(client, "unrelated@example.test", "Unrelated")
    foreign = client.get(API + "/stores", headers=outsider).json()[0]
    assert (
        client.post(url, headers=headers, json={**sale, "store_id": foreign["id"]}).status_code
        == 404
    )
    foreign_key = {**outsider, "Idempotency-Key": "other-shop-cart"}
    assert (
        client.post(url, headers=foreign_key, json={**sale, "store_id": foreign["id"]}).status_code
        == 404
    )
    assert checkout(client, owner, sale)["id"] == original["id"]
    assert len(client.get(API + "/invoices", headers=owner).json()) == 1
