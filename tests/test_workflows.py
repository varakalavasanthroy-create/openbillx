import io
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

import cairocffi as cairo
from conftest import register


def checkout(client, headers, sale, key="sale-test-0001"):
    response = client.post(
        "/api/v1/pos/checkout", headers={**headers, "Idempotency-Key": key}, json=sale
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_checkout_replay_refund_balanced(client, shop):
    headers, store, product, sale = shop
    invoice = checkout(client, headers, sale)
    assert invoice["total_minor"] == 11801
    assert invoice["snapshot"]["lines"][0]["cgst_minor"] == 900
    assert invoice["snapshot"]["lines"][0]["sgst_minor"] == 900
    replay = checkout(client, headers, sale)
    assert replay["id"] == invoice["id"] and replay["replayed"]
    sale["lines"][0]["quantity"] = "2"
    assert (
        client.post(
            "/api/v1/pos/checkout",
            headers={**headers, "Idempotency-Key": "sale-test-0001"},
            json=sale,
        ).status_code
        == 409
    )
    balance = client.get("/api/v1/accounting/trial-balance", headers=headers).json()
    assert balance["balanced"] and len(balance["accounts"]) == 3
    refund_headers = {**headers, "Idempotency-Key": "refund-0001"}
    for _ in range(2):
        response = client.post(
            f"/api/v1/invoices/{invoice['id']}/refund",
            headers=refund_headers,
            json={"reason": "Returned by customer", "restock": True},
        )
        assert response.status_code == 200, response.text
    stock = client.get(
        "/api/v1/products", params={"store_id": store["id"]}, headers=headers
    ).json()[0]["stock"]
    assert stock == "10.000"
    assert (
        client.get("/api/v1/reports/summary", headers=headers).json()[
            "net_sales_including_tax_minor"
        ]
        == 0
    )
    assert client.get("/api/v1/accounting/trial-balance", headers=headers).json()["balanced"]


def test_tenant_boundary_every_lookup(client, shop):
    a, store, product, sale = shop
    invoice = checkout(client, a, sale)
    b = register(client, "other@example.test", "Other shop")
    assert client.get("/api/v1/products", headers=b).json() == []
    assert client.get("/api/v1/invoices/" + invoice["id"], headers=b).status_code == 404
    assert client.post("/api/v1/pos/preview", headers=b, json=sale).status_code == 404
    assert (
        client.get("/api/v1/products", params={"store_id": store["id"]}, headers=b).status_code
        == 404
    )
    forged = {
        **b,
        "X-Tenant": client.get("/api/v1/me", headers=a).json()["memberships"][0]["tenant_id"],
    }
    assert client.get("/api/v1/invoices", headers=forged).status_code == 403
    assert client.get("/api/v1/accounting/journals", headers=b).json() == []


def test_receipt_claim_revocation_privacy_and_pdf(client, shop):
    headers, _, _, sale = shop
    invoice = checkout(client, headers, sale)
    token = invoice["receipt_token"]
    receipt = client.get("/api/v1/receipts/" + token)
    assert receipt.status_code == 200
    assert "customer_id" not in receipt.json()["snapshot"]
    pdf = client.get("/api/v1/receipts/" + token + "/pdf")
    assert pdf.content.startswith(b"%PDF")
    assert client.get("/api/v1/receipts/" + token + "/qr").content.startswith(b"\x89PNG")
    consumer = register(client, "consumer@example.test", None)
    response = client.post("/api/v1/wallet/claim", headers=consumer, json={"token": token})
    assert response.status_code == 201, response.text
    assert (
        client.post("/api/v1/wallet/claim", headers=consumer, json={"token": token}).json()["id"]
        == response.json()["id"]
    )
    other = register(client, "consumer2@example.test", None)
    assert (
        client.post("/api/v1/wallet/claim", headers=other, json={"token": token}).status_code == 409
    )
    assert client.get("/api/v1/wallet", headers=other).json() == []
    assert (
        client.delete(
            "/api/v1/invoices/" + invoice["id"] + "/receipt-link", headers=headers
        ).status_code
        == 200
    )
    assert client.get("/api/v1/receipts/" + token).status_code == 404


def test_last_unit_concurrency_and_no_duplicates(client, shop):
    headers, _, _, sale = shop
    sale["lines"][0]["quantity"] = "10"

    def issue(key):
        return client.post(
            "/api/v1/pos/checkout",
            headers={**headers, "Idempotency-Key": key},
            json=sale,
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(issue, ["concurrent-1", "concurrent-2"]))
    assert sorted(results) == [201, 409]
    assert len(client.get("/api/v1/invoices", headers=headers).json()) == 1


def test_invitation_role_replay_and_revoked_session(client, shop):
    headers, _, _, _ = shop
    invite = client.post(
        "/api/v1/invitations",
        headers=headers,
        json={"email": "cashier@example.test", "role": "cashier"},
    ).json()
    data = {
        "email": "cashier@example.test",
        "name": "Cashier",
        "password": "Long-enough-password-123",
        "token": invite["token"],
    }
    accepted = client.post(
        "/api/v1/auth/accept-invitation",
        json=data,
        headers={"Origin": "http://localhost:3000"},
    )
    assert accepted.status_code == 200, accepted.text
    cashier = {"Authorization": "Bearer " + accepted.json()["access_token"]}
    assert (
        client.post(
            "/api/v1/products",
            headers=cashier,
            json={"sku": "BAD", "name": "Unauthorized", "price_minor": 1},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/auth/accept-invitation",
            json=data,
            headers={"Origin": "http://localhost:3000"},
        ).status_code
        == 400
    )
    assert client.post("/api/v1/auth/logout", headers=cashier).status_code == 200
    assert client.get("/api/v1/me", headers=cashier).status_code == 401


def test_consent_at_dispatch_and_dedup(client, shop):
    headers, _, _, _ = shop
    customer = client.post(
        "/api/v1/customers", headers=headers, json={"name": "Example Shopper"}
    ).json()
    data = {
        "customer_id": customer["id"],
        "purpose": "marketing",
        "granted": True,
        "policy_version": "v1",
    }
    client.post("/api/v1/consents", headers=headers, json=data)
    campaign = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={"title": "Local example", "message": "Example offer"},
    ).json()
    data["granted"] = False
    client.post("/api/v1/consents", headers=headers, json=data)
    path = "/api/v1/campaigns/" + campaign["id"] + "/preview-send"
    assert client.post(path, headers=headers).json()["local_previews"] == 0
    data["granted"] = True
    client.post("/api/v1/consents", headers=headers, json=data)
    assert client.post(path, headers=headers).json()["local_previews"] == 1
    assert client.post(path, headers=headers).json()["local_previews"] == 0


def test_wallet_budget_split_and_share_revocation(client):
    owner = register(client, "wallet@example.test", None)
    recipient = register(client, "family@example.test", None)
    receipt = client.post(
        "/api/v1/wallet",
        headers=owner,
        json={
            "merchant": "Synthetic Store",
            "purchased_on": "2026-12-01",
            "amount_minor": 10001,
            "category": "Food",
        },
    ).json()
    client.post(
        "/api/v1/budgets",
        headers=owner,
        json={"month": "2026-12", "category": "Food", "limit_minor": 20000},
    )
    assert client.get("/api/v1/budgets", headers=owner).json()[0]["spent_minor"] == 10001
    split = client.post(
        "/api/v1/wallet/" + receipt["id"] + "/split",
        headers=owner,
        json={"participants": ["A", "B", "C"]},
    ).json()
    assert sum(x["amount_minor"] for x in split["obligations"]) == 10001
    assert (
        client.patch(
            "/api/v1/wallet/" + receipt["id"],
            headers=recipient,
            json={"notes": "forged"},
        ).status_code
        == 404
    )
    shared = client.post(
        "/api/v1/wallet/" + receipt["id"] + "/share",
        params={"email": "family@example.test"},
        headers=owner,
    ).json()
    assert len(client.get("/api/v1/shared-receipts", headers=recipient).json()) == 1
    client.delete("/api/v1/shares/" + shared["id"], headers=owner)
    assert client.get("/api/v1/shared-receipts", headers=recipient).json() == []


def test_upload_validation_and_document_boundary(client):
    headers = register(client, "uploader@example.test", None)
    assert (
        client.post(
            "/api/v1/documents",
            headers=headers,
            files={"file": ("bad.png", b"<script>bad</script>", "image/png")},
        ).status_code
        == 400
    )
    image = io.BytesIO()
    cairo.ImageSurface(cairo.FORMAT_RGB24, 100, 100).write_to_png(image)
    response = client.post(
        "/api/v1/documents",
        headers=headers,
        files={"file": ("receipt.png", image.getvalue(), "image/png")},
    )
    assert response.status_code == 201, response.text
    other = register(client, "otherdoc@example.test", None)
    assert (
        client.get("/api/v1/documents/" + response.json()["id"], headers=other).status_code == 404
    )


def test_purchase_receive_is_idempotent_and_stock_atomic(client, shop):
    headers, store, product, _ = shop
    supplier = client.post(
        "/api/v1/suppliers", headers=headers, json={"name": "Example Supplier"}
    ).json()
    order = client.post(
        "/api/v1/purchases",
        headers=headers,
        json={
            "supplier_id": supplier["id"],
            "store_id": store["id"],
            "lines": [{"product_id": product["id"], "quantity": "2.5"}],
        },
    ).json()
    for _ in range(2):
        assert (
            client.post(
                "/api/v1/purchases/" + order["id"] + "/receive", headers=headers
            ).status_code
            == 200
        )
    assert (
        client.get("/api/v1/products", headers=headers, params={"store_id": store["id"]}).json()[0][
            "stock"
        ]
        == "12.500"
    )


def test_csrf_cookie_origin_and_security_headers(client):
    headers = register(client)
    response = client.post(
        "/api/v1/stores",
        json={"name": "forged"},
        headers={"Origin": "https://evil.invalid"},
    )
    assert response.status_code == 403
    assert client.get("/api/v1/me", headers=headers).headers["cache-control"] == "no-store"
    assert (
        client.post(
            "/api/v1/stores",
            json={"name": "trusted"},
            headers={"Origin": "http://localhost:3000"},
        ).status_code
        == 201
    )


def test_period_lock_blocks_invoice_and_refund(client, shop):
    headers, _, _, sale = shop
    invoice = checkout(client, headers, sale)
    assert (
        client.post(
            "/api/v1/accounting/lock",
            params={"through": datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()},
            headers=headers,
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/pos/checkout",
            headers={**headers, "Idempotency-Key": "after-lock-0001"},
            json=sale,
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/invoices/" + invoice["id"] + "/refund",
            headers={**headers, "Idempotency-Key": "refund-lock-0001"},
            json={"reason": "Returned"},
        ).status_code
        == 409
    )


def test_interstate_fractional_rounding_and_discount(client, shop):
    headers, _, _, sale = shop
    sale["place_of_supply"] = "29"
    sale["lines"][0].update(quantity="0.125", discount_minor=1)
    response = client.post("/api/v1/pos/preview", headers=headers, json=sale)
    assert response.status_code == 200, response.text
    line = response.json()["lines"][0]
    assert line["taxable_minor"] == 1249 and line["igst_minor"] == 225
    assert line["cgst_minor"] == line["sgst_minor"] == 0


def test_analytics_rejects_arbitrary_queries(client, shop):
    headers, _, _, _ = shop
    assert (
        client.get(
            "/api/v1/analytics/query",
            params={"metric": "DROP TABLE users"},
            headers=headers,
        ).status_code
        == 400
    )
    assert (
        client.get("/api/v1/analytics/forecast", headers=headers).json()["state"]
        == "insufficient_history"
    )


def test_partial_returns_allocate_rounding_once(client, shop):
    headers, store, product, sale = shop
    sale["lines"][0]["quantity"] = "3"
    invoice = checkout(client, headers, sale)
    total = 0
    for index in range(3):
        response = client.post(
            "/api/v1/invoices/" + invoice["id"] + "/refund",
            headers={**headers, "Idempotency-Key": f"partial-return-{index}"},
            json={
                "reason": "One item returned",
                "restock": True,
                "lines": [{"product_id": product["id"], "quantity": "1"}],
            },
        )
        assert response.status_code == 200, response.text
        credit = response.json()
        total += credit["amount_minor"]
        for state in ("initiated", "settled"):
            payout = client.post(
                f"/api/v1/refunds/{credit['id']}/cash-payout",
                headers=headers,
                json={
                    "amount_minor": credit["amount_minor"],
                    "state": state,
                    "reference": f"Till slip {index}",
                },
            )
            assert payout.status_code == 200, payout.text
    assert total == invoice["total_minor"]
    assert (
        client.get("/api/v1/products", headers=headers, params={"store_id": store["id"]}).json()[0][
            "stock"
        ]
        == "10.000"
    )
    over = client.post(
        "/api/v1/invoices/" + invoice["id"] + "/refund",
        headers={**headers, "Idempotency-Key": "partial-return-over"},
        json={
            "reason": "Too many returned",
            "restock": True,
            "lines": [{"product_id": product["id"], "quantity": "1"}],
        },
    )
    assert over.status_code == 409
    balance = client.get("/api/v1/accounting/trial-balance", headers=headers).json()
    assert all(row["balance_minor"] == 0 for row in balance["accounts"])


def test_large_supported_invoice_uses_64_bit_money(client, shop):
    headers, store, _, _ = shop
    product = client.post(
        "/api/v1/products",
        headers=headers,
        json={"sku": "BULK", "name": "Bulk item", "price_minor": 100000000, "tax_bps": 1800},
    ).json()
    client.post(
        "/api/v1/inventory/adjust",
        headers=headers,
        json={
            "store_id": store["id"],
            "product_id": product["id"],
            "quantity": "100000",
            "reason": "Bulk opening stock",
        },
    )
    sale = {"store_id": store["id"], "lines": [{"product_id": product["id"], "quantity": "100000"}]}
    invoice = checkout(client, headers, sale, key="bulk-money-0001")
    assert invoice["total_minor"] == 11800000000000


def test_concurrent_receipt_claim_has_one_owner(client, shop):
    import threading

    headers, _, _, sale = shop
    invoice = checkout(client, headers, sale)
    first = register(client, "claim-a@example.test", None)
    second = register(client, "claim-b@example.test", None)
    barrier = threading.Barrier(2)

    def attempt(headers):
        barrier.wait(timeout=10)
        return client.post(
            "/api/v1/wallet/claim", headers=headers, json={"token": invoice["receipt_token"]}
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(attempt, [first, second]))
    assert sorted(results) == [201, 409]
    assert (
        len(client.get("/api/v1/wallet", headers=first).json())
        + len(client.get("/api/v1/wallet", headers=second).json())
        == 1
    )


def test_mixed_pricing_discount_and_customer_net_spend(client, shop):
    headers, store, _, sale = shop
    product = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "sku": "INC",
            "name": "Gross",
            "price_minor": 11800,
            "tax_bps": 1800,
            "tax_inclusive": True,
        },
    ).json()
    assert (
        client.post(
            "/api/v1/inventory/adjust",
            headers=headers,
            json={
                "store_id": store["id"],
                "product_id": product["id"],
                "quantity": "2",
                "reason": "Opening",
            },
        ).status_code
        == 201
    )
    customer = client.post("/api/v1/customers", headers=headers, json={"name": "Shopper"}).json()
    sale["customer_id"] = customer["id"]
    sale["lines"].append({"product_id": product["id"], "quantity": "1.5", "discount_minor": 5900})
    invoice = checkout(client, headers, sale)
    line = invoice["snapshot"]["lines"][1]
    assert (line["total_minor"], line["taxable_minor"], line["tax_minor"]) == (11800, 10000, 1800)
    assert invoice["total_minor"] == 23601

    def metrics():
        return client.get("/api/v1/customers", headers=headers).json()[0]

    assert metrics()["net_spend_minor"] == 23601
    assert metrics()["last_purchase_on"] == invoice["snapshot"]["issued_on"]
    result = client.post(
        "/api/v1/invoices/" + invoice["id"] + "/refund",
        headers={**headers, "Idempotency-Key": "inclusive-return"},
        json={
            "reason": "Returned line",
            "lines": [{"product_id": product["id"], "quantity": "1.5"}],
        },
    )
    assert result.json()["amount_minor"] == 11800
    assert metrics()["net_spend_minor"] == 11801
    assert metrics()["purchases"] == 1


def test_wallet_patch_preserves_deadlines(client):
    headers = register(client, business=None)
    receipt = client.post(
        "/api/v1/wallet",
        headers=headers,
        json={
            "purchased_on": "2026-04-01",
            "merchant": "Shop",
            "amount_minor": 1200,
            "return_until": "2026-04-14",
            "notes": "Keep this",
        },
    ).json()
    updated = client.patch(
        "/api/v1/wallet/" + receipt["id"], headers=headers, json={"warranty_until": "2027-03-31"}
    ).json()
    assert updated["return_until"] == "2026-04-14" and updated["notes"] == "Keep this"
    assert updated["warranty_until"] == "2027-03-31"
