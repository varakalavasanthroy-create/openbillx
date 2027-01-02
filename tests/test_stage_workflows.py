from datetime import date, timedelta

from conftest import register
from grove import db as m
from grove.auth import database
from grove.main import app, segment
from test_workflows import checkout


def test_queued_quote_and_duplicate_registers(client, shop):
    h, store, p, sale = shop
    line = sale["lines"][0]
    line["quote"] = {k: p[k] for k in ("price_minor", "tax_bps", "tax_inclusive")}
    first = checkout(client, h, sale, "register-1")
    second = checkout(client, h, sale, "register-2")
    assert first["number"] != second["number"]
    assert checkout(client, h, sale, "register-1")["replayed"]
    for key in line["quote"]:
        quote = {**line["quote"], key: True if key == "tax_inclusive" else 0}
        response = client.post(
            "/api/v1/pos/checkout",
            headers={**h, "Idempotency-Key": "register-3"},
            json={**sale, "lines": [{**line, "quote": quote}]},
        )
        assert response.status_code == 409 and "Price or tax" in response.text
    assert len(client.get("/api/v1/invoices", headers=h).json()) == 2
    assert (
        float(client.get("/api/v1/products?store_id=" + store["id"], headers=h).json()[0]["stock"])
        == 8
    )
    assert len(client.get("/api/v1/accounting/journals", headers=h).json()) == 2


def test_cookie_origin_validation_and_private_shares(client):
    h = register(client, business=None)
    res = client.post("/api/v1/privacy-requests?kind=delete", headers={"Authorization": "unknown"})
    assert res.status_code == 403
    response = client.post(
        "/api/v1/auth/login", headers=h, json={"email": "invalid", "password": "fakePW9"}
    )
    assert response.status_code == 422 and "fakePW9" not in response.text
    recipient = register(client, "friend@example.test", None)
    receipt = client.post(
        "/api/v1/wallet",
        headers=h,
        json={
            "merchant": "Shop",
            "amount_minor": 103,
            "purchased_on": "2026-02-03",
            "notes": "private note",
        },
    ).json()
    share = client.post(
        "/api/v1/wallet/" + receipt["id"] + "/share?email=friend@example.test", headers=h
    ).json()
    item = client.get("/api/v1/shared-receipts", headers=recipient).json()[0]
    assert item["amount_minor"] == 103 and not {
        "notes",
        "invoice_id",
        "user_id",
        "id",
    }.intersection(item)
    client.delete("/api/v1/shares/" + share["id"], headers=h)
    assert not client.get("/api/v1/shared-receipts", headers=recipient).json()


def test_correction_review_preserves_snapshot_and_privacy(client, shop):
    h, _, _, sale = shop
    invoice = checkout(client, h, sale)
    other = register(client, "other@example.test")
    path = "/api/v1/receipts/" + invoice["receipt_token"]

    def submit(value):
        return client.post(
            path + "/corrections",
            headers={"Origin": "http://localhost:3000"},
            json={"buyer_gstin": value},
        )

    assert submit("36ABCDE1234F1Z2").status_code == 400
    for _ in range(2):
        assert submit("36ABCDE1234F1Z1").json() == {"status": "submitted_for_review"}
    assert client.get("/api/v1/corrections", headers=other).json() == []
    [row] = client.get("/api/v1/corrections", headers=h).json()
    review = "/api/v1/corrections/" + row["id"] + "/review?decision="
    assert client.post(review + "rejected", headers=other).status_code == 404
    assert client.post(review + "pending_tax_review", headers=h).status_code == 200
    assert client.post(review + "rejected", headers=h).status_code == 409
    assert client.get(path).json()["snapshot"] == invoice["snapshot"]


def test_report_window_and_targeted_consent(client, shop):
    h, store, _, sale = shop
    customers = []
    for name in ["A", "B"]:
        cid = client.post("/api/v1/customers", headers=h, json={"name": name}).json()["id"]
        customers.append(cid)
        client.post(
            "/api/v1/consents",
            headers=h,
            json={
                "customer_id": cid,
                "granted": True,
                "policy_version": "1",
                "purpose": "marketing",
            },
        )
    sale["customer_id"] = customers[0]
    inv = checkout(client, h, sale)
    day = inv["snapshot"]["issued_on"]
    path = "/api/v1/reports/summary"
    assert (
        client.get(
            path, headers=h, params={"start": day, "end": day, "store_id": store["id"]}
        ).json()["average_net_order_minor"]
        == inv["total_minor"]
    )
    assert client.get(path + "?end=2000-01-01", headers=h).json()["invoice_count"] == 0
    assert client.get(path + "?start=2026-01-01&end=2025-01-01", headers=h).status_code == 422
    assert client.get(path + "?store_id=missing", headers=h).status_code == 404
    assert {r["segment"] for r in client.get("/api/v1/customers", headers=h).json()} == {
        "new",
        "no_purchase",
    }
    campaign = client.post(
        "/api/v1/campaigns",
        headers=h,
        json={"title": "Test", "message": "Hello", "audience": "regular"},
    ).json()
    url = "/api/v1/campaigns/" + campaign["id"] + "/preview-send"
    assert client.post(url, headers=h).json()["local_previews"] == 0
    checkout(client, h, sale, "second-sale")
    assert client.post(url, headers=h).json() == {"local_previews": 1, "live_messages_sent": 0}
    assert client.post(url, headers=h).json()["local_previews"] == 0
    today = date.fromisoformat(day)
    assert segment(4, day, 100000, today + timedelta(days=90)) == "high_value"
    assert segment(4, day, 100000, today + timedelta(days=91)) == "lapsed"


def test_wallet_issuer_item_search_is_scoped(client, shop):
    h, _, _, sale = shop
    inv = checkout(client, h, sale)
    consumer = register(client, "buyer@example.test", None)
    other = register(client, "other@example.test", None)
    client.post("/api/v1/wallet/claim", headers=consumer, json={"token": inv["receipt_token"]})
    for term in ("tea", inv["number"], inv["snapshot"]["issued_on"]):
        path = "/api/v1/wallet"
        assert len(client.get(path, params={"q": term}, headers=consumer).json()) == 1
        assert client.get(path, params={"q": term}, headers=other).json() == []
    assert not client.get("/api/v1/wallet", params={"q": "%"}, headers=consumer).json()


def test_confirm_scan_exactly_once(client):
    consumer = register(client, business=None)
    other = register(client, "other@example.test", None)
    session = app.dependency_overrides[database]()
    db = next(session)
    uid = db.query(m.User).filter_by(email="owner@example.test").one().id
    doc = m.Document(
        user_id=uid,
        mime="image/png",
        checksum="a" * 64,
        state="review_required",
        result={"suggested_total_minor": 555},
    )
    db.add(doc)
    db.commit()
    url = "/api/v1/documents/" + doc.id + "/review"
    session.close()
    data = {
        "merchant": "Shop",
        "amount_minor": 549,
        "purchased_on": "2026-02-03",
        "confirmed": True,
    }
    assert client.post(url, headers=other, json=data).status_code == 404
    assert client.post(url, headers=consumer, json={**data, "confirmed": False}).status_code == 422
    assert client.get("/api/v1/wallet", headers=consumer).json() == []
    result = client.post(url, headers=consumer, json=data).json()
    assert result["amount_minor"] == 549 and result["provenance"] == "reviewed_scan"
    assert client.post(url, headers=consumer, json=data).json() == result
    assert client.post(url, headers=consumer, json={**data, "amount_minor": 555}).status_code == 409
    assert len(client.get("/api/v1/wallet", headers=consumer).json()) == 1
    assert client.get("/api/v1/documents", headers=consumer).json()[0]["state"] == "imported"


def test_manual_collections_partial_return_fees_and_statement(client, shop):
    h, _, _, sale = shop
    inv = checkout(client, h, {**sale, "tender": "external_pending"})
    other = register(client, "other@example.test")
    path = "/api/v1/accounting/"

    def bank(ref, amount, fee=0, kind="collection", key=None, headers=h):
        return client.post(
            path + "bank-entries",
            headers={**headers, "Idempotency-Key": key or "bank-key-" + ref},
            json={
                "kind": kind,
                "amount_minor": amount,
                "fee_minor": fee,
                "invoice_id": inv["id"],
                "currency": "INR",
                "confirmed": True,
                "reference": ref,
            },
        )

    assert bank("ref1", 3000, headers=other).status_code == 404
    assert bank("ref1", 3000, 100).json()["net_minor"] == 2900
    assert bank("ref1", 3000, 100).json()["replayed"]
    assert bank("ref1", 2000).status_code == 409
    assert bank("ref1", 3000, 100, key="changed-key").status_code == 409
    assert bank("ref2", inv["total_minor"]).status_code == 409
    assert bank("ref2", 4000).status_code == 201
    assert client.get("/api/v1/invoices", headers=h).json()[0]["payment_status"] == "partial"
    credit = client.post(
        "/api/v1/invoices/" + inv["id"] + "/refund",
        headers={**h, "Idempotency-Key": "credit-001"},
        json={"reason": "Full return"},
    ).json()
    assert credit["settlement"] == "bank_credit"

    def statements():
        result = client.get(path + "statements", headers=h).json()
        assert result["unclassified_residual_minor"] == 0
        return result

    assert statements()["liabilities"]["refund_payable"] == 7000
    assert bank("ref3", 7001, kind="refund").status_code == 409
    assert bank("ref3", 7000, kind="refund").json()["net_minor"] == -7000
    assert statements()["assets"]["bank"] == -100
    assert statements()["profit_before_stock_adjustments_minor"] == -100
    assert statements()["liabilities"]["refund_payable"] == 0
    lines = [
        {"reference": r, "net_minor": n, "currency": "INR"}
        for r, n in [
            ("ref1", 2900),
            ("ref2", 0),
            ("ref3", -7000),
            ("ref4", 1),
            ("ref4", 2),
            ("ref5", 9),
        ]
    ]
    for _ in range(2):
        result = client.post(path + "reconcile", headers=h, json={"lines": lines}).json()
        assert [r["state"] for r in result["rows"]] == [
            "matched",
            "mismatch",
            "matched",
            "duplicate",
            "duplicate",
            "unknown",
        ]
        assert result["matched"] == 2 and not result["posted"]
    assert len(client.get(path + "journals", headers=h).json()) == 5
    assert (
        client.post(path + "reconcile", headers=other, json={"lines": lines}).json()["matched"] == 0
    )
    client.post(path + "lock?through=2099-01-01", headers=h)
    assert bank("ref1", 3000, 100).json()["replayed"]
    assert "locked" in bank("ref6", 100).text


def test_kitchen_ticket_cancel_split_and_isolation(client, shop):
    h, store, _, sale = shop
    other = register(client, "other@example.test")
    path = "/api/v1/kitchen/tickets"
    data = {**sale, "table": "A1", "place_of_supply": "36"}

    def submit(payload, key="table-001"):
        return client.post(path, headers={**h, "Idempotency-Key": key}, json=payload)

    ticket = submit(data).json()
    assert submit(data).json() == ticket
    assert submit({**data, "table": "A2"}).status_code == 409
    url = path + "/" + ticket["id"]
    assert client.get(url + "/split?guests=3", headers=other).status_code == 404
    shares = client.get(url + "/split?guests=3", headers=h).json()
    assert shares["provisional"] and sum(shares["shares_minor"]) == 11801
    assert client.get(path + "?store_id=" + store["id"], headers=h).json() == [ticket]
    for state in ["preparing", "cancelled"]:
        assert client.post(url + "/state?state=" + state, headers=h).json()["state"] == state
    assert client.post(url + "/state?state=ready", headers=h).status_code == 409
    assert not client.get(path + "?store_id=" + store["id"], headers=h).json()
    assert not client.get("/api/v1/invoices", headers=h).json()


def test_delivery_preview_separate_consent_and_withdrawal(client, shop):
    h, _, _, sale = shop
    customer = client.post("/api/v1/customers", headers=h, json={"name": "Example"}).json()
    inv = checkout(client, h, {**sale, "customer_id": customer["id"]})
    path = "/api/v1/invoices/" + inv["id"] + "/delivery-preview?channel=whatsapp"

    def consent(purpose, allow):
        result = client.post(
            "/api/v1/consents",
            headers=h,
            json={
                "customer_id": customer["id"],
                "purpose": purpose,
                "granted": allow,
                "policy_version": "test",
            },
        )
        assert result.status_code == 201

    consent("marketing", True)
    assert client.post(path, headers=h).status_code == 409
    consent("receipt_delivery", True)
    first = client.post(path, headers=h)
    assert first.json()["live_messages_sent"] == 0 and first.json()["local_previews"] == 1
    assert inv["receipt_token"] not in first.text
    assert client.post(path, headers=h).json()["local_previews"] == 0
    consent("receipt_delivery", False)
    assert client.post(path, headers=h).status_code == 409
    assert client.get("/api/v1/receipts/" + inv["receipt_token"]).status_code == 200


def test_rolling_forecast_holdout():
    from grove.main import observed_forecast

    daily = {f"2026-01-{i:02}": 100 for i in range(1, 8)}
    assert observed_forecast(daily)["holdout"]["mae_minor"] is None
    daily.update({"2026-01-08": 170, "2026-01-09": 110})
    result = observed_forecast(daily)
    assert result["holdout"]["observations"] == 2
    assert result["holdout"]["mae_minor"] == 35
    assert result["holdout"]["wape_bps"] == 2500
    assert result["next_observed_day_minor"] == 111


def test_catalog_preview_atomic_replay_and_scope(client, shop):
    from grove.catalog import COLUMNS

    h, _, _, _ = shop
    other = register(client, "csv@example.test")
    path = "/api/v1/products/import"
    source = ",".join(COLUMNS) + "\n" + 'COF,"Coffee, fine",901,500,true,pack,0901,8,false\n'

    def preview(text):
        return client.post(path + "-preview", headers=h, json={"csv_text": text}).json()

    batch = preview(source)
    assert batch["products"][0]["price_minor"] == 901 and not batch["errors"]
    invalid = source + "TEA,Tea,500,0,false,pack,,5,true\nmissing\n"
    assert [r["row"] for r in preview(invalid)["errors"]] == [3, 4]

    def submit(text, headers=h, key="import-001"):
        return client.post(
            path,
            headers={**headers, "Idempotency-Key": key},
            json={"preview_id": batch["preview_id"], "csv_text": text},
        )

    assert submit(invalid).status_code == 409
    assert submit(source, other).status_code == 409
    assert client.get("/api/v1/products?q=COF", headers=h).json() == []
    posted = submit(source)
    assert posted.status_code == 201 and posted.json()["created"] == 1
    assert submit(source).json() == posted.json()
    assert submit(source, key="import-002").status_code == 409
    assert len(client.get("/api/v1/products?q=COF", headers=h).json()) == 1
