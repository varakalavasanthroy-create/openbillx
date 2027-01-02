"""Test checkout state, financial controls and correction scope through the HTTP boundary."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from conftest import register
from grove.auth import database
from grove.main import app
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_engagement import request
from test_identity_scope import scoped as scoped
from test_lots_shifts import keyed, team
from test_workflows import checkout


def test_price_list_tax_snapshot_stale_quote_and_store_restriction(client, shop):
    h, store, product, sale = shop
    product = request(
        client,
        h,
        "products",
        dict(
            name="Rice",
            sku="KG",
            hsn="1006",
            unit="kg",
            price_minor=4500,
            tax_bps=500,
            track_cost=True,
        ),
        201,
    )
    sid = store["id"]
    pid = product["id"]
    request(
        client,
        h,
        "inventory/adjust",
        dict(
            product_id=pid,
            store_id=sid,
            reason="Opening stock",
            quantity="10.5",
            unit_cost_minor=2200,
        ),
        201,
    )
    path = "pos/prices/" + sid

    def publish(name, category, revision=0, status=200, who=h):
        return request(
            client,
            keyed(who, name),
            path,
            dict(
                name=name,
                revision=revision,
                items=[dict(product_id=pid, price_minor=4000, tax_category=category)],
            ),
            status,
            "PUT",
        )

    publish("Exempt", "exempt", status=409)
    listing = publish("Wholesale", "taxable")
    assert publish("Wholesale", "taxable") == listing
    assert request(client, h, path)["revision"] == 1
    other = request(client, h, "stores", {"name": "South"}, 201)
    cashier = team(client, h, sid, "cashier")
    publish("Staff", "taxable", 1, 403, cashier)
    request(client, cashier, "pos/prices/" + other["id"], status=404)
    cart = dict(
        sale,
        price_list_id=listing["id"],
        place_of_supply="29",
        lines=[dict(product_id=pid, quantity="1.125", discount_minor=100)],
    )
    request(client, cashier, "pos/preview", cart, 403)
    request(client, h, "pos/preview", dict(cart, store_id=other["id"]), 409)
    result = checkout(client, h, cart)
    line = result["snapshot"]["lines"][0]
    assert (
        line["hsn"],
        line["unit"],
        line["tax_category"],
        line["taxable_minor"],
        line["igst_minor"],
    ) == ("1006", "kg", "taxable", 4400, 220)
    assert (
        request(client, h, "pos/preview", dict(cart, price_list_id=None))["lines"][0]["price_minor"]
        == 4500
    )
    publish("New", "taxable", 1)
    request(client, h, "pos/preview", cart, 409)
    assert checkout(client, h, cart)["snapshot"] == result["snapshot"]
    report = request(client, h, books())
    assert report["controls"]["stock_difference_minor"] == 0
    assert report["controls"]["stock_valuation_minor"] == 20625
    assert report["statements"]["recorded_cost_minor"] == 2475


def test_draft_issue_race_scope_replay_and_return_states(client, shop):
    h, store, p, sale = shop
    draft = request(client, keyed(h, "save"), "pos/drafts", sale, 201)
    path = "pos/drafts/" + draft["id"]
    cashier = team(client, h, store["id"], "cashier")
    request(client, cashier, path, status=404)
    request(client, register(client, "outsider@example.test"), path, status=404)
    request(client, keyed(h, "wrong"), path, dict(action="issue", revision=1), 409)
    move = dict(action="validate", revision=1)
    assert request(client, keyed(h, "check"), path, move)["state"] == "validated"
    request(client, keyed(h, "expired"), path, move, 409)
    assert request(client, h, "invoices") == []

    def issue(i):
        return client.post(
            "/api/v1/" + path,
            headers=keyed(h, "issue" + str(i)),
            json=dict(action="issue", revision=2),
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(issue, [0, 1]))
    assert sorted(r.status_code for r in result) == [200, 409]
    index = next(i for i, r in enumerate(result) if r.status_code == 200)
    issued = result[index].json()
    assert issued["receipt_token"]
    assert issue(index).json()["receipt_token"] is None
    assert "receipt_token" not in request(client, h, path)
    invoice_id = issued["invoice_id"]
    assert len(request(client, h, "invoices")) == 1
    lifecycle = "pos/lifecycle/" + invoice_id
    assert request(client, h, lifecycle)["state"] == "issued"
    for i, state in enumerate(("partially_refunded", "refunded")):
        request(
            client,
            keyed(h, "return" + str(i)),
            "invoices/" + invoice_id + "/refund",
            dict(reason="Item return", lines=[dict(product_id=p["id"], quantity="0.500")]),
        )
        current = request(client, h, lifecycle)
        assert current["state"] == state and len(current["returns"]) == i + 1
        assert current["payment_status"] == "cash_recorded"


def test_void_unissued_and_stock_recheck(client, shop):
    h, _, p, sale = shop
    draft = request(client, keyed(h, "save"), "pos/drafts", sale, 201)
    path = "pos/drafts/" + draft["id"]
    request(client, keyed(h, "ok"), path, dict(action="validate", revision=1))
    checkout(client, h, dict(sale, lines=[dict(product_id=p["id"], quantity="10")]))
    request(client, keyed(h, "gone"), path, dict(action="issue", revision=2), 409)
    request(client, keyed(h, "reason"), path, dict(action="void", revision=2), 400)
    assert (
        request(
            client, keyed(h, "cancel"), path, dict(action="void", revision=2, reason="Sold out")
        )["state"]
        == "voided"
    )
    request(client, keyed(h, "closed"), path, dict(action="issue", revision=3), 409)
    assert len(request(client, h, "invoices")) == 1


def books():
    return "accounting/books?through=" + datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()


def posting_checks(client, shop):
    h, store, p, sale = shop
    issued = checkout(client, h, dict(sale, tender="external_pending"))
    iid = issued["id"]

    def bank(ref, amount, kind="collection", fee=0, status=201):
        return request(
            client,
            keyed(h, ref),
            "accounting/bank-entries",
            dict(
                reference=ref,
                invoice_id=iid,
                amount_minor=amount,
                kind=kind,
                currency="INR",
                fee_minor=fee,
                confirmed=True,
            ),
            status,
        )

    bank("deposit", 9000, fee=100)
    assert bank("reversed", 2000, "chargeback")["net_minor"] == -2000
    assert bank("reversed", 2000, "chargeback")["replayed"]
    bank("too-large", 7001, "chargeback", status=409)
    bank("fees", 1, "chargeback", fee=1, status=409)
    prefix = "accounting/invoices/" + iid
    doc = dict(
        reason="Understated price", additional_taxable_minor=150, product_id=p["id"], confirmed=True
    )
    debit = request(client, keyed(h, "memo"), prefix + "/debit", doc, 201)
    assert debit["amount_minor"] == 177
    assert request(client, keyed(h, "memo"), prefix + "/debit", doc, 201) == debit
    report = request(client, h, books())
    assert report["statements"]["assets"]["note_receivables"] == 177
    assert report["controls"]["billing_difference_minor"] == 0
    assert report["cash_basis"]["net_change_minor"] == 6900
    assert report["statements"]["net_revenue_minor"] == 10151
    path = prefix + "/reverse/" + debit["id"]
    body = dict(reason="Agreed original price", confirmed=True)
    assert request(client, keyed(h, "credit"), path, body, 201)["reverses"] == debit["id"]
    request(client, keyed(h, "duplicate"), path, body, 409)
    request(
        client,
        keyed(h, "partial"),
        "invoices/" + iid + "/refund",
        dict(reason="Half returned", lines=[dict(product_id=p["id"], quantity="0.5")]),
    )
    bank("combined", 2000, "chargeback")
    report = request(client, h, books())
    assert report["balanced"] and report["controls"]["billing_difference_minor"] == 0
    pnl = report["statements"]
    assert pnl["assets"]["receivables"] == 900 and pnl["liabilities"]["refund_payable"] == 0
    assert pnl["assets"]["note_receivables"] == 0
    assert pnl["unclassified_residual_minor"] == 0
    assert report["cash_basis"]["gross_receipts_including_tax_minor"] == 9000
    assert report["cash_basis"]["fees_paid_minor"] == 100
    assert report["cash_basis"]["payouts_and_reversals_minor"] == 4000
    assert report["cash_basis"]["net_change_minor"] == 4900
    assert request(client, h, books() + "&offset=1&limit=1")["ledger"] == report["ledger"][1:2]
    earlier = request(client, h, "accounting/books?through=2000-12-31")
    assert earlier["ledger"] == [] and earlier["controls"]["billing_difference_minor"] == 0
    exported = client.get("/api/v1/" + books() + "&export=csv", headers=h)
    assert (
        "invoice:" + iid in exported.text
        and debit["id"] in exported.text
        and "no-store" in exported.headers["cache-control"]
    )
    assert request(client, h, "invoices")[0]["snapshot"] == issued["snapshot"]
    outsider = register(client, "outsider@example.test")
    assert request(client, outsider, books())["entry_count"] == 0
    request(client, keyed(outsider, "foreign"), prefix + "/debit", doc, 404)
    cashier = team(client, h, store["id"], "cashier")
    request(client, cashier, books(), status=403)
    request(client, h, books().replace("books", "lock"), {})
    bank("locked", 1, "chargeback", status=409)
    assert bank("combined", 2000, "chargeback")["replayed"]
    request(client, keyed(h, "locked"), prefix + "/debit", doc, 409)
    assert request(client, h, books()) == report


def test_partial_reversal_memos_reconciliation_and_cutoff(client, shop):
    posting_checks(client, shop)


def test_restricted_posting_and_books(client, shop, scoped):
    posting_checks(client, shop)


def test_bank_history_stays_immutable(client, shop):
    h, _, _, sale = shop
    issued = checkout(client, h, dict(sale, tender="external_pending"))
    request(
        client,
        keyed(h, "bank"),
        "accounting/bank-entries",
        dict(
            reference="statement-001",
            invoice_id=issued["id"],
            amount_minor=20,
            kind="collection",
            currency="INR",
            confirmed=True,
        ),
        201,
    )
    for sql in ("DELETE FROM bank_entries", "UPDATE bank_entries SET amount_minor=1"):
        source = app.dependency_overrides[database]()
        db = next(source)
        try:
            with pytest.raises(DBAPIError):
                db.execute(text(sql))
            db.rollback()
        finally:
            source.close()


def test_shared_merchant_checkout_vectors():
    import json
    from pathlib import Path
    from types import SimpleNamespace

    from grove.domain import calculate

    vectors = json.loads((Path(__file__).parent / "fixtures/tender-vectors.json").read_text())
    for row in vectors:
        product = SimpleNamespace(id="x", sku="a", name="Tea", unit="unit", hsn="", **row)
        assert (
            calculate([(product, row["quantity"], row["discount_minor"])])["total_minor"]
            == row["total_minor"]
        )


def test_practice_and_draft_list_only_show_active_owned_work(client, shop):
    h, store, _, sale = shop
    request(client, h, "pos/preview", dict(sale, place_of_supply="00"), 422)
    practice = request(client, h, "pos/practice", sale)
    assert (
        practice["totals"]["total_minor"] == 11801
        and not practice["posted"]
        and not practice["settled"]
    )
    draft = request(client, keyed(h, "save"), "pos/drafts", sale, 201)
    path = "pos/drafts/" + draft["id"]
    query = "pos/drafts?store_id=" + store["id"]
    assert request(client, h, query) == [draft]
    cashier = team(client, h, store["id"], "cashier")
    assert request(client, cashier, query) == []
    request(client, keyed(h, "validated"), path, dict(action="validate", revision=1))
    assert [item["state"] for item in request(client, h, query)] == ["validated"]
    request(
        client, keyed(h, "cancel"), path, dict(action="void", revision=2, reason="Changed mind")
    )
    assert request(client, h, query) == []
    assert request(client, h, "invoices") == [] and request(client, h, "accounting/journals") == []


def setup_checks(client, shop):
    h, store, _, sale = shop
    path = "billing-setup/" + store["id"]
    body = dict(
        name="First counter",
        address="Test road",
        state_code="36",
        gstin="36ABCDE1234F1Z1",
        currency="INR",
        series="fiscal_merchant",
        confirmed=True,
    )
    assert request(client, h, path)["locked"] is False
    cashier = team(client, h, store["id"], "cashier")
    request(client, keyed(cashier, "setup"), path, body, 403, "PUT")
    request(client, keyed(h, "other-state"), path, dict(body, state_code="29"), 400, "PUT")
    request(client, keyed(h, "wrong-check"), path, dict(body, gstin="36ABCDE1234F1Z2"), 400, "PUT")
    request(client, keyed(h, "currency"), path, dict(body, currency="USD"), 422, "PUT")
    result = request(client, keyed(h, "setup"), path, body, 200, "PUT")
    assert result["locked"] and request(client, h, path)["address"] == "Test road"
    doc = checkout(client, h, dict(sale, place_of_supply="29"))
    assert (
        doc["snapshot"]["gstin"] == body["gstin"]
        and doc["snapshot"]["store"]["name"] == body["name"]
    )
    assert doc["snapshot"]["lines"][0]["igst_minor"] == 1800
    assert request(client, keyed(h, "setup"), path, body, 200, "PUT") == result
    request(client, keyed(h, "new"), path, dict(body, name="Other"), 409, "PUT")


def test_initial_billing_setup_identity_lock_and_audit(client, shop):
    setup_checks(client, shop)


def test_restricted_billing_setup(client, shop, scoped):
    setup_checks(client, shop)
