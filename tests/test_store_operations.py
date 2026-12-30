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


def test_store_assignment_limits_sales_reports_stock_and_replay(client, shop):
    from test_workflows import checkout

    owner, store, product, sale = shop
    second = client.post("/api/v1/stores", headers=owner, json={"name": "Second"}).json()
    hidden = checkout(client, owner, sale)
    email = "branch-manager@example.test"
    token = client.post(
        "/api/v1/invitations",
        headers=owner,
        json={"email": email, "role": "manager", "store_ids": [second["id"]]},
    ).json()["token"]
    accepted = client.post(
        "/api/v1/auth/accept-invitation",
        headers={"Origin": "http://localhost:3000"},
        json={"email": email, "name": "Manager", "password": "ExamplePassword123", "token": token},
    )
    branch = {"Authorization": "Bearer " + accepted.json()["access_token"]}

    def get(path):
        return client.get("/api/v1/" + path, headers=branch)

    assert [row["id"] for row in get("stores").json()] == [second["id"]]
    assert get("invoices").json() == get("inventory/history").json() == []
    assert get("invoices/" + hidden["id"]).status_code == 404
    assert get("reports/summary").json()["invoice_count"] == 0
    assert hidden["number"] not in get("export/invoices.csv").text
    assert get("accounting/journals").status_code == 403
    assert (
        client.post(
            "/api/v1/inventory/transfers",
            headers={**branch, "Idempotency-Key": "transfer-check"},
            json={
                "source_store_id": store["id"],
                "destination_store_id": second["id"],
                "lines": sale["lines"],
            },
        ).status_code
        == 404
    )
    members = client.get("/api/v1/memberships", headers=owner).json()
    member = next(m for m in members if m["role"] == "manager")
    path = "/api/v1/memberships/" + member["id"] + "/stores"
    assert client.put(path, headers=owner, json={"store_ids": [store["id"]]}).status_code == 200
    checkout(client, branch, sale, "branch-sale-1")
    assert client.put(path, headers=owner, json={"store_ids": [second["id"]]}).status_code == 200
    assert (
        client.post(
            "/api/v1/pos/checkout",
            headers={**branch, "Idempotency-Key": "branch-sale-1"},
            json=sale,
        ).status_code
        == 404
    )
    assert client.put(path, headers=owner, json={"store_ids": []}).status_code == 200
    assert get("stores").status_code == 403


def test_perpetual_cost_receipts_sale_return_and_transfer(client, shop):
    from test_workflows import checkout

    headers, location, _, _ = shop
    store = location["id"]

    def post(path, body):
        return client.post("/api/v1/" + path, headers=headers, json=body)

    product = post(
        "products", {"sku": "COST", "name": "Beans", "price_minor": 500, "track_cost": True}
    ).json()["id"]

    def value(key):
        result = client.get(
            "/api/v1/inventory/valuation", params={"store_id": key}, headers=headers
        ).json()
        return result["costed_value_minor"]

    def accounts():
        result = client.get("/api/v1/accounting/trial-balance", headers=headers).json()
        assert result["balanced"]
        return {line["account"]: line["balance_minor"] for line in result["accounts"]}

    stock = {"product_id": product, "store_id": store, "quantity": "2", "reason": "Opening"}
    assert post("inventory/adjust", stock).status_code == 409
    assert post("inventory/adjust", {**stock, "unit_cost_minor": 101}).status_code == 201
    supplier = post("suppliers", {"name": "Farm"}).json()["id"]
    line = {"product_id": product, "quantity": "2"}
    order = post(
        "purchases",
        {"supplier_id": supplier, "store_id": store, "lines": [{**line, "unit_cost_minor": 200}]},
    ).json()
    path = "/api/v1/purchases/" + order["id"]
    assert client.post(path + "/approve", headers=headers).status_code == 200
    for _ in range(2):
        assert (
            operation(
                client, headers, path + "/receipts", "costed-receipt", {"lines": [line]}
            ).status_code
            == 201
        )
    assert value(store) == 602
    assert accounts()["goods_received_not_invoiced"] == -400
    invoice = checkout(client, headers, {"store_id": store, "lines": [line]})
    assert value(store) == accounts()["cost_of_goods_sold"] == 301
    assert "value_minor" not in str(invoice["snapshot"])
    one = {"product_id": product, "quantity": "1"}
    for index in range(2):
        result = operation(
            client,
            headers,
            "/api/v1/invoices/" + invoice["id"] + "/refund",
            f"cost-return-{index}",
            {"reason": "Sellable", "restock": True, "lines": [one]},
        )
        assert result.status_code == 200, result.text
    assert accounts()["cost_of_goods_sold"] == 0
    assert value(store) == 602
    target = post("stores", {"name": "Other"}).json()["id"]
    transfer = operation(
        client,
        headers,
        "/api/v1/inventory/transfers",
        "cost-transfer",
        {"source_store_id": store, "destination_store_id": target, "lines": [one]},
    ).json()
    path = "/api/v1/inventory/transfers/" + transfer["id"]
    assert operation(client, headers, path + "/dispatch", "cost-dispatch").status_code == 200
    assert accounts()["inventory_in_transit"] == 151
    assert operation(client, headers, path + "/receive", "cost-arrival").status_code == 200
    assert value(target) == 151
    assert value(store) + value(target) == accounts()["inventory"] == 602
    assert accounts()["inventory_in_transit"] == 0

    # Reconcile the same product through a physical count after the partial returns.
    count = {
        "store_id": store,
        "reason": "Breakage after dispatch",
        "lines": [{"product_id": product, "expected_quantity": "3", "counted_quantity": "2"}],
    }
    for replayed in (False, True):
        checked = operation(client, headers, "/api/v1/inventory/stocktakes", "cost-recount", count)
        assert checked.status_code == 201 and checked.json()["replayed"] is replayed
    for location_id, units, paise, movements in [(store, 2, 301, 7), (target, 1, 151, 1)]:
        ledger = client.get(
            "/api/v1/inventory/history",
            params={"store_id": location_id, "product_id": product},
            headers=headers,
        ).json()
        assert len(ledger) == movements
        assert sum(Decimal(row["quantity_text"]) for row in ledger) == units
        assert sum(row["value_minor"] for row in ledger) == value(location_id) == paise
    assert accounts()["inventory"] == 452
