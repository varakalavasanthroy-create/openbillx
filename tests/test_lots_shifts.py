"""Sales, procurement and till journal tests, including the restricted PostgreSQL role."""

from concurrent.futures import ThreadPoolExecutor

from conftest import PASSWORD, register
from test_engagement import request
from test_identity_scope import scoped as scoped


def keyed(h, k):
    return {**h, "Idempotency-Key": "test-key-" + k}


def team(client, owner, store, role):
    email = role + "@example.test"
    token = request(
        client, owner, "invitations", dict(email=email, role=role, store_ids=[store]), 201
    )["token"]
    r = client.post(
        "/api/v1/auth/accept-invitation",
        headers={"Origin": "http://localhost:3000"},
        json=dict(email=email, name=role, password=PASSWORD, token=token),
    )
    assert r.is_success, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def product(client, h):
    return request(
        client,
        h,
        "products",
        dict(
            sku="D-1",
            barcode="1800001123",
            category="Dairy",
            name="Milk",
            variant_group="Milk",
            variant="1 litre",
            unit="bottle",
            pack_unit="crate",
            pack_size="6",
            batch_tracking=True,
            track_cost=True,
            price_minor=5500,
        ),
        201,
    )["id"]


def lot_trade(client, shop):
    h, store, _, _ = shop
    a = store["id"]
    b = request(client, h, "stores", dict(name="Other"), 201)["id"]
    p = product(client, h)
    supplier = request(client, h, "suppliers", dict(name="Supplier"), 201)["id"]
    line = dict(product_id=p, quantity="2")
    order = request(
        client,
        h,
        "purchases",
        dict(
            supplier_id=supplier, store_id=a, lines=[dict(line, quantity="5", unit_cost_minor=205)]
        ),
        201,
    )
    route = "purchases/" + order["id"]
    request(client, h, route + "/approve", {})

    def receive(key, qty, batch, expires, status=201):
        return request(
            client,
            keyed(h, key),
            route + "/receipts",
            dict(lines=[dict(line, quantity=qty, batch=batch, expires_on=expires)]),
            status,
        )

    receive("past", 1, "A", "2001-01-01", 409)
    assert receive("a", "2", "A", "2090-01-01")["status"] == "partially_received"
    assert receive("a", "2", "A", "2090-01-01")["replayed"]
    receive("a", "2", "B", "2091-01-01", 409)
    receive("conflict", "2", "A", "2091-01-01", 409)
    assert receive("b", "3", "B", "2091-01-01")["status"] == "received"
    other = request(
        client,
        h,
        "purchases",
        dict(supplier_id=supplier, store_id=a, lines=[dict(line, unit_cost_minor=205)]),
        201,
    )
    request(client, h, "purchases/" + other["id"] + "/cancel", {})
    request(
        client,
        keyed(h, "cancelled"),
        "purchases/" + other["id"] + "/receipts",
        dict(lines=[dict(line, batch="Z", expires_on="2091-01-01")]),
        409,
    )
    transfer = request(
        client,
        keyed(h, "move"),
        "inventory/transfers",
        dict(source_store_id=a, destination_store_id=b, lines=[dict(line, batch="B")]),
        201,
    )
    path = "inventory/transfers/" + transfer["id"]
    for step in ("dispatch", "receive"):
        for replay in (False, True):
            assert request(client, keyed(h, step), path + "/" + step, {})["replayed"] == replay

    def view(store):
        return request(client, h, "inventory/lots?category=Dairy&store_id=" + store)["lines"]

    assert [(r["batch"], r["quantity"], r["value_minor"]) for r in view(a)] == [
        ("A", "2.000", 410),
        ("B", "1.000", 205),
    ]
    assert view(b)[0]["value_minor"] == 410
    assert (
        len(request(client, h, "inventory/lots?store_id=" + a + "&expires_by=2090-01-01")["lines"])
        == 1
    )
    invoice = request(client, keyed(h, "sell"), "pos/checkout", dict(store_id=a, lines=[line]), 201)
    assert invoice["snapshot"]["lines"][0]["batch"] == "A"
    assert request(client, keyed(h, "sell"), "pos/checkout", dict(store_id=a, lines=[line]), 201)[
        "replayed"
    ]
    assert view(a)[0]["quantity"] == "0.000"
    for restock in (True, False):
        data = dict(
            reason="Damaged or resalable", restock=restock, lines=[dict(line, quantity="1")]
        )
        for _ in range(2):
            request(
                client,
                keyed(h, "refund-" + str(restock)),
                "invoices/" + invoice["id"] + "/refund",
                data,
            )
    assert view(a)[0]["quantity"] == "1.000" and view(a)[0]["value_minor"] == 205
    history = request(client, h, f"inventory/history?store_id={a}&product_id={p}&batch=A")
    assert {r["reason"] for r in history} == {"purchase_receipt", "sale", "refund"}
    assert len(history) == 3 and all(r["expires_on"] == "2090-01-01" for r in history)
    cashier = team(client, h, a, "cashier")
    request(client, cashier, "inventory/lots?store_id=" + a, status=403)
    manager = team(client, h, b, "manager")
    request(client, manager, "inventory/lots?store_id=" + a, status=404)
    assert request(client, h, "accounting/trial-balance")["balanced"]


def test_lot_purchase_transfer_return_and_expiry_reports(client, shop):
    lot_trade(client, shop)


def test_lots_under_postgres_policies(client, scoped, shop):
    lot_trade(client, shop)


def test_variant_barcode_pack_conversion_expired_stock_and_count(client, shop):
    h, store, _, _ = shop
    loc = store["id"]
    p = product(client, h)
    request(client, h, "products", dict(sku="1800001123", name="Other", price_minor=200), 409)
    row = dict(
        store_id=loc,
        product_id=p,
        quantity="1.5",
        unit_cost_minor=140,
        reason="Starting count",
        batch="G",
        expires_on="2090-01-01",
        input_unit="crate",
    )
    request(client, h, "inventory/adjust", dict(row, input_unit="unknown"), 400)
    request(client, h, "inventory/adjust", row, 201)
    request(client, h, "inventory/adjust", dict(row, batch="X", expires_on="2001-01-01"), 201)
    rows = request(client, h, "products?q=1800001123&store_id=" + loc)
    assert len(rows) == 1 and rows[0]["stock"] == "9.000" and rows[0]["variant"] == "1 litre"
    sale = dict(store_id=loc, lines=[dict(product_id=p, quantity=1, batch="X")])
    request(client, keyed(h, "expired"), "pos/checkout", sale, 409)
    data = dict(
        store_id=loc,
        reason="Broken seal",
        lines=[dict(product_id=p, batch="G", expires_on="2090-01-01", counted_quantity=8)],
    )
    check = request(client, h, "inventory/stocktakes/preview", data)
    assert check["lines"][0]["difference"] == "-1.000"
    data["lines"][0]["expected_quantity"] = "9.000"
    for replay in (False, True):
        assert (
            request(client, keyed(h, "count"), "inventory/stocktakes", data, 201)["replayed"]
            == replay
        )
    old, new = request(client, h, "inventory/lots?store_id=" + loc + "&product_id=" + p)["lines"]
    assert old["expired"] and old["quantity"] == "9.000" and new["value_minor"] == 1120
    request(client, h, "inventory/lots?store_id=" + loc + "&expires_by=2090-02-30", status=422)
    wrong = register(client, "other-store@example.test")
    request(client, wrong, "inventory/lots?store_id=" + loc, status=404)


def test_concurrent_last_batch_and_idempotent_retry(client, shop):
    h, store, _, _ = shop
    loc = store["id"]
    p = product(client, h)
    for batch in ["A", "B"]:
        request(
            client,
            h,
            "inventory/adjust",
            dict(
                store_id=loc,
                product_id=p,
                quantity="1",
                unit_cost_minor=250,
                reason="Initial stock",
                batch=batch,
                expires_on="2090-01-01",
            ),
            201,
        )
    data = dict(store_id=loc, lines=[dict(product_id=p, quantity=1, batch="A")])

    def sell(k):
        return client.post("/api/v1/pos/checkout", headers=keyed(h, k), json=data)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(sell, ["one", "two"]))
    assert sorted(r.status_code for r in results) == [201, 409]
    winner = next(i for i, r in enumerate(results) if r.status_code == 201)
    assert sell(["one", "two"][winner]).json()["replayed"]
    assert len(request(client, h, "invoices")) == 1
    assert [
        row["quantity"]
        for row in request(client, h, "inventory/lots?store_id=" + loc + "&product_id=" + p)[
            "lines"
        ]
    ] == ["0.000", "1.000"]


def drawer(client, shop):
    owner, store, _, sale = shop
    loc = store["id"]
    cashier = team(client, owner, loc, "cashier")
    args = dict(store_id=loc, register="North till", opening_minor=500)
    start = request(client, keyed(cashier, "start"), "register-shifts", args, 201)
    assert "session" not in start and "expected_minor" not in start
    assert request(client, keyed(cashier, "start"), "register-shifts", args, 201) == start
    request(client, keyed(owner, "other"), "register-shifts", args, 409)
    sub = "register-shifts/" + start["id"]
    for _ in range(2):
        request(client, keyed(cashier, "sale"), "pos/checkout", sale, 201)
    request(
        client,
        keyed(cashier, "pending"),
        "pos/checkout",
        dict(sale, tender="external_pending"),
        201,
    )
    second = request(
        client, keyed(owner, "second"), "register-shifts", dict(args, register="South till"), 201
    )
    listing = "register-shifts?store_id=" + loc
    assert len(request(client, cashier, listing)["rows"]) == 1
    request(
        client,
        keyed(cashier, "wrong"),
        "register-shifts/" + second["id"] + "/close",
        dict(counted_minor=1),
        403,
    )
    closing = dict(counted_minor=12000, note="Recount required")
    end = request(client, keyed(cashier, "close"), sub + "/close", closing)
    assert end["cash_sales_minor"] == 11801 and end["difference_minor"] == -301
    assert request(client, keyed(cashier, "close"), sub + "/close", closing) == end
    request(
        client, keyed(cashier, "close"), sub + "/close", dict(closing, counted_minor=12301), 409
    )
    request(client, keyed(cashier, "reopen"), sub + "/close", closing, 409)
    assert request(client, owner, listing)["active"]["cash_sales_minor"] == 0
    assert (
        request(client, keyed(owner, "review"), sub + "/review", dict(note="Count witnessed"))[
            "state"
        ]
        == "reviewed"
    )
    row = request(client, keyed(owner, "owner-sale"), "pos/checkout", sale, 201)
    refund = request(
        client,
        keyed(owner, "return"),
        "invoices/" + row["id"] + "/refund",
        dict(reason="Refund requested"),
    )
    assert request(client, owner, listing)["active"]["paid_out_minor"] == 0
    for state in ("initiated", "settled", "settled"):
        request(
            client,
            owner,
            "refunds/" + refund["id"] + "/cash-payout",
            dict(reference="Till payout", state=state, amount_minor=11801),
        )
    view = request(client, owner, listing)["active"]
    assert view["expected_minor"] == 500 and view["paid_out_minor"] == 11801
    own = "register-shifts/" + second["id"]
    request(client, keyed(owner, "own-close"), own + "/close", dict(counted_minor=500))
    request(client, keyed(owner, "selfreview"), own + "/review", dict(note="Own count"), 403)
    other = register(client, "unrelated@example.test")
    request(client, other, listing, status=404)
    request(client, keyed(other, "not-mine"), own + "/review", dict(note="Other business"), 404)


def test_drawer_cash_payout_discrepancy_and_review(client, shop):
    drawer(client, shop)


def test_shift_book_under_postgres_policies(client, scoped, shop):
    drawer(client, shop)


def test_shift_session_separation_and_supervised_closure(client, shop):
    owner, store, _, sale = shop
    loc = store["id"]
    second = request(
        client, owner, "auth/login", dict(email="owner@example.test", password=PASSWORD)
    )
    h = {"Authorization": "Bearer " + second["access_token"]}
    first = request(
        client,
        keyed(owner, "till"),
        "register-shifts",
        dict(register="Counter", store_id=loc, opening_minor=0),
        201,
    )
    request(client, keyed(h, "separate"), "pos/checkout", sale, 201)
    listed = request(client, h, "register-shifts?store_id=" + loc)
    assert listed["active"] is None and listed["rows"][0]["expected_minor"] == 0
    route = "register-shifts/" + first["id"] + "/close"
    request(client, keyed(h, "close"), route, dict(counted_minor=0), 422)
    assert (
        request(client, keyed(h, "close"), route, dict(counted_minor=0, note="Lost session"))[
            "state"
        ]
        == "closed"
    )


def test_scoped_receipt_defaults_and_immutable_template(client, shop):
    h, store, _, sale = shop
    loc = store["id"]
    path = f"stores/{loc}/preferences"
    b = request(client, h, "stores", dict(name="West"), 201)["id"]
    manager = team(client, h, loc, "manager")
    body = dict(
        revision=0,
        language="te",
        paper="58",
        footer="Visit again",
        low_stock_alerts=False,
        default_tax_bps=500,
        price_includes_tax=True,
    )
    request(client, keyed(manager, "bad"), path, body, 403, "PUT")
    request(client, manager, f"stores/{b}/preferences", status=404)
    for _ in range(2):
        assert request(client, keyed(h, "config"), path, body, 200, "PUT")["revision"] == 1
    request(client, keyed(h, "stale"), path, body, 409, "PUT")
    assert not request(client, manager, path)["low_stock_alerts"]
    assert request(client, h, f"stores/{b}/preferences")["revision"] == 0
    invoice = request(client, keyed(h, "custom"), "pos/checkout", sale, 201)
    request(client, keyed(h, "edit"), path, dict(body, revision=1, footer="Updated"), 200, "PUT")
    token = invoice["receipt_token"]
    stored = request(client, {}, "receipts/" + token)["snapshot"]
    assert stored["template"] == dict(language="te", paper="58", footer="Visit again", revision=1)
    assert "low_stock_alerts" not in str(stored)
    assert client.get("/api/v1/receipts/" + token + "/pdf").content.startswith(b"%PDF")
    assert request(client, keyed(h, "custom"), "pos/checkout", sale, 201)["snapshot"] == stored
    assert (
        request(client, keyed(h, "fresh"), "pos/checkout", sale, 201)["snapshot"]["template"][
            "footer"
        ]
        == "Updated"
    )


def test_adjustment_review_is_scoped_and_posts_once(client, shop):
    owner, store, sku, _ = shop
    loc = store["id"]
    clerk = team(client, owner, loc, "inventory")
    manager = team(client, owner, loc, "manager")
    path = "inventory/adjustments"
    listing = path + "?store_id=" + loc
    body = dict(store_id=loc, product_id=sku["id"], quantity="-2", reason="Spoiled")
    request(client, clerk, "inventory/adjust", body, 403)
    request(client, clerk, listing, status=403)

    def submit(key):
        return request(client, keyed(clerk, key), path, body, 201)["id"]

    first = submit("request")
    assert submit("request") == first
    second = submit("second")
    assert len(request(client, manager, listing)) == 2
    approve = dict(approve=True, note="Count verified")
    route = f"{path}/{first}/review"
    request(client, keyed(clerk, "illegal"), route, approve, 403)
    outcome = request(client, keyed(manager, "review"), route, approve)
    assert request(client, keyed(manager, "review"), route, approve) == outcome
    request(client, keyed(owner, "repeat"), route, approve, 409)
    route = f"{path}/{second}/review"
    request(client, keyed(owner, "stale"), route, approve, 409)
    request(client, keyed(owner, "deny"), route, dict(approve=False, note="Duplicate"))
    assert request(client, owner, listing) == []
    adjust = keyed(manager, "restock")
    for _ in range(2):
        request(
            client, adjust, "inventory/adjust", dict(body, quantity="1", reason="Extra unit"), 201
        )
    assert request(client, manager, "products?store_id=" + loc)[0]["stock"] == "9.000"
