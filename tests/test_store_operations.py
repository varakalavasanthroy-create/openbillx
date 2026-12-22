from decimal import Decimal

from conftest import register


def operation(client, headers, path, key, body=None):
    return client.post(path, headers={**headers, "Idempotency-Key": key}, json=body)


def stock(client, headers, store, product):
    rows = client.get(f"/api/v1/products?store_id={store}", headers=headers).json()
    return Decimal(next(row["stock"] for row in rows if row["id"] == product))


def purchase(client, headers, store, product, quantity):
    supplier = client.post("/api/v1/suppliers", headers=headers, json={"name": "Tea supplier"})
    assert supplier.status_code == 201
    response = client.post(
        "/api/v1/purchases",
        headers=headers,
        json={
            "supplier_id": supplier.json()["id"],
            "store_id": store,
            "lines": [{"product_id": product, "quantity": quantity}],
        },
    )
    assert response.status_code == 201
    return f"/api/v1/purchases/{response.json()['id']}"


def test_purchase_receipt_retry_and_legacy_completion(client, shop):
    headers, location, item, _ = shop
    store, product = location["id"], item["id"]
    path = purchase(client, headers, store, product, "5")
    two = {"lines": [{"product_id": product, "quantity": "2"}]}
    assert operation(client, headers, path + "/receipts", "partial-1", two).status_code == 409
    assert client.post(path + "/approve", headers=headers).json()["status"] == "approved"
    response = operation(client, headers, path + "/receipts", "partial-1", two)
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "partially_received"
    assert response.json()["outstanding"][0]["remaining_quantity"] == "3.000"
    repeat = operation(client, headers, path + "/receipts", "partial-1", two)
    assert repeat.json()["replayed"]
    assert repeat.json()["receipt_id"] == response.json()["receipt_id"]
    four = {"lines": [{"product_id": product, "quantity": "4"}]}
    assert operation(client, headers, path + "/receipts", "partial-1", four).status_code == 409
    assert operation(client, headers, path + "/receipts", "partial-2", four).status_code == 409
    assert client.post(path + "/cancel", headers=headers).status_code == 409
    assert stock(client, headers, store, product) == 12
    assert client.post(path + "/receive", headers=headers).json()["status"] == "received"
    assert client.post(path + "/receive", headers=headers).json()["status"] == "received"
    assert stock(client, headers, store, product) == 15
    detail = client.get(path + "/receipts", headers=headers).json()
    assert len(detail["receipts"]) == 2
    assert detail["outstanding"][0]["remaining_quantity"] == "0.000"


def test_transfer_moves_stock_only_at_dispatch_and_receipt(client, shop):
    headers, location, item, _ = shop
    source, product = location["id"], item["id"]
    destination = client.post("/api/v1/stores", headers=headers, json={"name": "Warehouse"})
    target = destination.json()["id"]
    body = {
        "source_store_id": source,
        "destination_store_id": target,
        "lines": [{"product_id": product, "quantity": "2.125"}],
    }
    created = operation(client, headers, "/api/v1/inventory/transfers", "transfer-1", body)
    assert created.status_code == 201, created.text
    path = f"/api/v1/inventory/transfers/{created.json()['id']}"
    assert stock(client, headers, source, product) == 10
    assert operation(client, headers, path + "/receive", "receive-1").status_code == 409
    assert (
        operation(client, headers, path + "/dispatch", "dispatch-1").json()["state"] == "dispatched"
    )
    assert stock(client, headers, source, product) == Decimal("7.875")
    assert stock(client, headers, target, product) == 0
    assert operation(client, headers, path + "/dispatch", "dispatch-1").json()["replayed"]
    assert operation(client, headers, path + "/receive", "receive-1").json()["state"] == "received"
    assert operation(client, headers, path + "/receive", "receive-1").json()["replayed"]
    assert stock(client, headers, target, product) == Decimal("2.125")
    other = register(client, email="different@example.test")
    assert client.get("/api/v1/inventory/transfers", headers=other).json() == []
    assert operation(client, other, path + "/dispatch", "dispatch-2").status_code == 404

    pending = operation(client, headers, "/api/v1/inventory/transfers", "transfer-2", body)
    pending_path = f"/api/v1/inventory/transfers/{pending.json()['id']}"
    operation(client, headers, pending_path + "/dispatch", "dispatch-2")
    assert stock(client, headers, source, product) == Decimal("5.750")
    assert (
        operation(client, headers, pending_path + "/cancel", "cancel-01").json()["state"]
        == "cancelled"
    )
    assert operation(client, headers, pending_path + "/cancel", "cancel-01").json()["replayed"]
    assert stock(client, headers, source, product) == Decimal("7.875")


def test_stocktake_rejects_stale_count_and_replays_once(client, shop):
    headers, location, item, sale = shop
    store, product = location["id"], item["id"]
    data = {
        "store_id": store,
        "reason": "Physical count discrepancy",
        "lines": [{"product_id": product, "counted_quantity": "7.25"}],
    }
    preview = client.post("/api/v1/inventory/stocktakes/preview", headers=headers, json=data)
    assert preview.json()["lines"][0]["difference"] == "-2.750"
    data["lines"][0]["expected_quantity"] = "10"
    assert (
        operation(client, headers, "/api/v1/pos/checkout", "after-preview", sale).status_code == 201
    )
    path = "/api/v1/inventory/stocktakes"
    assert operation(client, headers, path, "stock-count-1", data).status_code == 409
    assert stock(client, headers, store, product) == 9
    data["lines"][0]["expected_quantity"] = "9"
    applied = operation(client, headers, path, "stock-count-1", data)
    assert applied.status_code == 201, applied.text
    assert applied.json()["lines"][0]["difference"] == "-1.750"
    repeat = operation(client, headers, path, "stock-count-1", data)
    assert repeat.json()["id"] == applied.json()["id"]
    assert repeat.json()["replayed"]
    assert stock(client, headers, store, product) == Decimal("7.25")


def test_purchase_creation_stable_retry_and_cross_tenant_supplier(client, shop):
    headers, location, item, _ = shop
    supplier = client.post(
        "/api/v1/suppliers", headers=headers, json={"name": "Checked supplier"}
    ).json()
    data = {
        "supplier_id": supplier["id"],
        "store_id": location["id"],
        "lines": [{"product_id": item["id"], "quantity": "1"}],
    }
    path = "/api/v1/purchases"
    first = operation(client, headers, path, "new-order-001", data)
    assert first.status_code == 201, first.text
    second = operation(client, headers, path, "new-order-001", data)
    assert second.status_code == 201, second.text
    assert second.json()["id"] == first.json()["id"]
    data["lines"][0]["quantity"] = "2"
    assert operation(client, headers, path, "new-order-001", data).status_code == 409
    other = register(client, email="other-supplier-tenant@example.test")
    assert operation(client, other, path, "new-order-001", data).status_code == 404
    assert len(client.get(path, headers=headers).json()) == 1
