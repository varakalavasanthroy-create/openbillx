import csv
from datetime import date, timedelta
from io import StringIO

from conftest import PASSWORD, register
from grove import sales_reports
from test_workflows import checkout

REPORT = "/api/v1/reports/issued-lines"


def invite(client, owner, store_id, role):
    email = f"{role}-report@example.test"
    token = client.post(
        "/api/v1/invitations",
        headers=owner,
        json={"email": email, "role": role, "store_ids": [store_id]},
    ).json()["token"]
    result = client.post(
        "/api/v1/auth/accept-invitation",
        headers={"Origin": "http://localhost:3000"},
        json={"email": email, "name": "Staff", "password": PASSWORD, "token": token},
    )
    return {"Authorization": "Bearer " + result.json()["access_token"]}


def test_issued_breakdown_reconciles_lines_dates_and_csv(client, shop, monkeypatch):
    h, store, _, sale = shop
    product = client.post(
        "/api/v1/products",
        headers=h,
        json={"sku": "=SPECIAL", "name": "+New, spice", "unit": "kg", "price_minor": 432},
    ).json()
    assert client.post(
        "/api/v1/inventory/adjust",
        headers=h,
        json={
            "product_id": product["id"],
            "store_id": store["id"],
            "quantity": "5",
            "reason": "Opening",
        },
    ).is_success
    invoice = checkout(
        client,
        h,
        {
            **sale,
            "lines": sale["lines"]
            + [
                {"product_id": product["id"], "quantity": "1.250", "discount_minor": 40},
            ],
        },
    )
    day = date.fromisoformat(invoice["snapshot"]["issued_on"])
    window = {"start": day.isoformat(), "end": day.isoformat(), "store_id": store["id"]}
    assert client.post(
        "/api/v1/invoices/" + invoice["id"] + "/refund",
        headers={**h, "Idempotency-Key": "issued-breakdown-return"},
        json={"reason": "One item returned", "restock": True, "lines": sale["lines"]},
    ).is_success
    result = client.get(REPORT, headers=h, params=window)
    assert result.status_code == 200, result.text
    rows = result.json()
    assert len(rows) == 2
    summary = client.get("/api/v1/reports/summary", headers=h, params=window).json()
    assert sum(row["gross_minor"] for row in rows) == summary["gross_sales_minor"] == 12301
    assert summary["net_sales_including_tax_minor"] == 500
    assert all(r["taxable_minor"] + r["tax_minor"] == r["gross_minor"] for r in rows)
    assert all(r["number"] == invoice["number"] for r in rows)
    assert set(rows[0]) == {
        "number",
        "issued_on",
        "store",
        "store_id",
        "sku",
        "product",
        "unit",
        "quantity",
        "currency",
        "taxable_minor",
        "tax_minor",
        "gross_minor",
    }
    filtered = {**window, "sku": "=SPECIAL"}
    line = client.get(REPORT, headers=h, params=filtered).json()
    assert len(line) == 1 and line[0]["quantity"] == "1.250" and line[0]["gross_minor"] == 500
    assert client.get(REPORT, headers=h, params={"end": str(day - timedelta(days=1))}).json() == []
    assert (
        client.get(REPORT, headers=h, params={"start": str(day + timedelta(days=1))}).json() == []
    )
    assert (
        client.get(
            REPORT, headers=h, params={"start": "2026-03-01", "end": "2026-02-28"}
        ).status_code
        == 422
    )
    download = client.get(REPORT + ".csv", headers=h, params=filtered)
    assert download.status_code == 200 and "no-store" in download.headers["cache-control"]
    exported = list(csv.DictReader(StringIO(download.text)))
    assert len(exported) == 1 and exported[0]["sku"] == "'=SPECIAL"
    assert exported[0]["product"] == "'+New, spice" and exported[0]["gross_minor"] == "500"
    monkeypatch.setattr(sales_reports, "MAX_LINES", 1)
    for path in [REPORT, REPORT + ".csv"]:
        large = client.get(path, headers=h, params=filtered)
        assert large.status_code == 422 and "Narrow the dates" in large.text


def test_issued_sales_rechecks_permissions_on_export(client, shop):
    owner, store, _, sale = shop
    invoice = checkout(client, owner, sale)
    second = client.post("/api/v1/stores", headers=owner, json={"name": "Other"}).json()
    manager = invite(client, owner, store["id"], "manager")
    cashier = invite(client, owner, store["id"], "cashier")
    outsider = register(client, email="other-owner@example.test")
    for path in [REPORT, REPORT + ".csv"]:
        assert client.get(path, headers=cashier).status_code == 403
        assert invoice["number"] in client.get(path, headers=manager).text
        assert invoice["number"] not in client.get(path, headers=outsider).text
        assert (
            client.get(path, headers=outsider, params={"store_id": store["id"]}).status_code == 404
        )
        assert (
            client.get(path, headers=manager, params={"store_id": second["id"]}).status_code == 404
        )
    members = client.get("/api/v1/memberships", headers=owner).json()
    member = next(row for row in members if row["role"] == "manager")
    assert client.put(
        "/api/v1/memberships/" + member["id"] + "/stores",
        headers=owner,
        json={"store_ids": [second["id"]]},
    ).is_success
    assert client.get(REPORT, headers=manager).json() == []
    assert invoice["number"] not in client.get(REPORT + ".csv", headers=manager).text
    assert (
        client.get(REPORT + ".csv", headers=manager, params={"store_id": store["id"]}).status_code
        == 404
    )
