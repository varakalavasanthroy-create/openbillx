"""Exercise an isolated local deployment over its real web-to-API route.

Uses fresh, unreachable example.test users and retains synthetic financial history.
Never supply real credentials or a remote target.
"""

import argparse
import io
import ipaddress
import json
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import cairocffi as cairo
import httpx


def sample(merchant="SAMPLE STORE"):
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 840, 300)
    ctx = cairo.Context(surface)
    ctx.set_source_rgb(1, 1, 1)
    ctx.paint()
    ctx.set_source_rgb(0, 0, 0)
    ctx.set_font_size(44)
    for i, line in enumerate((merchant, "2026-01-01", "TOTAL INR 118.01")):
        ctx.move_to(48, 80 + i * 70)
        ctx.show_text(line)
    stream = io.BytesIO()
    surface.write_to_png(stream)
    return stream.getvalue()


def local(url):
    target = urlsplit(url)
    address = ipaddress.ip_address(target.hostname)
    if (
        target.scheme != "http"
        or not address.is_private
        or target.port != 3000
        or target.username
        or target.path
        or target.query
        or target.fragment
    ):
        raise ValueError("Use the private staging IP with HTTP on port 3000")
    return url


def store_probe(request, shop, headers, data, invoice, store):
    """Read the private listing while retrying the same completed sale through the web proxy."""

    def pair(_):
        listing = request("GET", "/stores", shop)
        assert [row["id"] for row in listing.json()] == [store["id"]]
        retry = request("POST", "/pos/checkout", headers, 201, json=data)
        row = retry.json()
        assert row["replayed"] and row["id"] == invoice["id"] and row["receipt_token"] is None
        return (listing.elapsed.total_seconds(), retry.elapsed.total_seconds())

    def summary(values):
        ordered = sorted(round(value * 1000, 2) for value in values)
        return {
            "count": len(ordered),
            "p95_ms": ordered[(len(ordered) * 95 - 1) // 100],
            "maximum_ms": ordered[-1],
        }

    with ThreadPoolExecutor(max_workers=4) as pool:
        times = list(pool.map(pair, range(120)))
    report = request("GET", "/reports/summary", shop).json()
    assert report["invoice_count"] == 1 and report["gross_sales_minor"] == invoice["total_minor"]
    return {
        "workers": 4,
        "store_reads": summary(r[0] for r in times),
        "checkout_replays": summary(r[1] for r in times),
        "invoices_after_replay": report["invoice_count"],
    }


def billing_probe(request, shop, outsider):
    """Issue one synthetic held basket and reconcile it using only the public API."""
    def keyed():
        return {**shop, "Idempotency-Key": secrets.token_hex(16)}

    store = request("GET", "/stores", shop).json()[0]["id"]
    product = request(
        "POST", "/products", shop, 201,
        json=dict(sku="STAGED", name="Synthetic tea", price_minor=12000, tax_bps=1800,
                  hsn="0902", unit="kg"),
    ).json()["id"]
    line = {"product_id": product, "quantity": "1"}
    request("POST", "/inventory/adjust", shop, 201,
            json={**line, "store_id": store, "reason": "Opening stock"})
    prices = {
        "name": "Wholesale", "revision": 0,
        "items": [dict(product_id=product, price_minor=10001, tax_category="taxable")],
    }
    path = "/pos/prices/" + store
    unclassified = request(
        "POST", "/products", shop, 201,
        json=dict(sku="UNCLASSIFIED", name="Synthetic item", price_minor=100, tax_bps=1800),
    ).json()
    incomplete = {**prices, "items": [dict(prices["items"][0], product_id=unclassified["id"])]}
    rejected = request("PUT", path, keyed(), 409, json=incomplete)
    assert "HSN" in rejected.json()["detail"]
    headers = keyed()
    listing = request("PUT", path, headers, json=prices).json()
    assert request("PUT", path, headers, json=prices).json() == listing
    sale = dict(store_id=store, lines=[line], price_list_id=listing["id"], tender="external_pending")
    draft = request("POST", "/pos/drafts", keyed(), 201, json=sale).json()
    path = "/pos/drafts/" + draft["id"]
    request("GET", path, outsider, 404)
    validate = {"action": "validate", "revision": 1}
    assert request("POST", path, keyed(), json=validate).json()["state"] == "validated"
    request("POST", path, keyed(), 409, json=validate)
    assert not request("GET", "/invoices", shop).json()
    headers = keyed()
    issue = {"action": "issue", "revision": 2}
    issued = request("POST", path, headers, json=issue).json()
    replay = request("POST", path, headers, json=issue).json()
    iid = issued["invoice_id"]
    assert issued["receipt_token"] and replay["invoice_id"] == iid and replay["receipt_token"] is None
    invoices = request("GET", "/invoices", shop).json()
    assert len(invoices) == 1 and invoices[0]["total_minor"] == 11801

    bank = "/accounting/bank-entries"
    deposit = dict(reference="deposit", invoice_id=iid, amount_minor=9000, kind="collection",
                   currency="INR", fee_minor=100, confirmed=True)
    request("POST", bank, keyed(), 201, json=deposit)
    debit = dict(deposit, reference="chargeback", amount_minor=2000, kind="chargeback", fee_minor=0)
    headers = keyed()
    assert request("POST", bank, headers, 201, json=debit).json()["net_minor"] == -2000
    assert request("POST", bank, headers, 201, json=debit).json()["replayed"]
    request("POST", bank, keyed(), 409, json=dict(debit, reference="excess", amount_minor=7001))

    path = "/accounting/invoices/" + iid
    body = dict(reason="Price correction", additional_taxable_minor=150, product_id=product,
                confirmed=True)
    note = request("POST", path + "/debit", keyed(), 201, json=body).json()
    assert note["amount_minor"] == 177
    reverse = path + "/reverse/" + note["id"]
    credit = dict(reason="Original price confirmed", confirmed=True)
    assert request("POST", reverse, keyed(), 201, json=credit).json()["reverses"] == note["id"]
    request("POST", reverse, keyed(), 409, json=credit)
    cutoff = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    report = request("GET", "/accounting/books", shop, params={"through": cutoff}).json()
    assert report["balanced"] and report["controls"]["billing_difference_minor"] == 0
    assert report["statements"]["assets"]["note_receivables"] == 0
    assert report["cash_basis"]["net_change_minor"] == 6900
    assert request("GET", "/invoices", shop).json()[0]["snapshot"] == invoices[0]["snapshot"]

    target = "/reports/exports"
    for fmt in ("csv", "json", "pdf"):
        headers = keyed()
        filters = dict(store_id=store, format=fmt, sku="STAGED")
        job = request("POST", target, headers, 201, json=filters).json()
        assert request("POST", target, headers, 201, json=filters).json() == job
        assert job["count"] == 1 and job["state"] == "ready"
        download = target + "/" + job["id"] + "/download"
        request("POST", download, outsider, 404, json=filters)
        request("POST", download, shop, 409, json=dict(filters, sku="OTHER"))
        export = request("POST", download, shop, json=filters)
        assert "no-store" in export.headers["cache-control"]
        if fmt == "json":
            assert export.json()[0]["number"] == issued["number"]
        elif fmt == "csv":
            assert len(export.text.splitlines()) == 2
        else:
            assert export.content.startswith(b"%PDF-") and b"%%EOF" in export.content
    return [
        "store price list and held sale",
        "single issue after a lost draft response",
        "confirmed chargeback and excess reversal rejection",
        "debit reversal and balanced cash report",
        "owner-only exports in three formats",
    ]


def full_cart_probe(request, shop):
    """Use a new synthetic merchant to exercise the 200-line checkout limit and replay."""
    store = request("GET", "/stores", shop).json()[0]["id"]
    other = request("POST", "/stores", shop, 201, json={"name": "Other branch"}).json()["id"]
    supplier = request("POST", "/suppliers", shop, 201, json={"name": "Cart fixture"}).json()
    csv_text = "sku,name,price_minor,tax_bps,tax_inclusive,unit,hsn,reorder_level,track_cost\n"
    csv_text += "".join(
        f"PACK-{i:03},Pack {i},{100 + i},0,false,unit,,0,false\n" for i in range(200)
    )
    review = request("POST", "/products/import-preview", shop, json={"csv_text": csv_text}).json()
    assert not review["errors"]

    def keyed():
        return {**shop, "Idempotency-Key": secrets.token_hex(16)}

    catalog = request(
        "POST",
        "/products/import",
        keyed(),
        201,
        json={"csv_text": csv_text, "preview_id": review["preview_id"]},
    ).json()
    assert catalog["created"] == 200
    lines = [{"product_id": item, "quantity": "1"} for item in reversed(catalog["product_ids"])]
    for start in (0, 100):
        order = request(
            "POST",
            "/purchases",
            keyed(),
            201,
            json={
                "supplier_id": supplier["id"],
                "store_id": store,
                "lines": lines[start : start + 100],
            },
        ).json()
        request("POST", "/purchases/" + order["id"] + "/receive", shop)
    sale = {"store_id": store, "lines": lines}
    target = "/pos/checkout"
    headers = keyed()
    preview = request("POST", "/pos/preview", shop, json=sale)
    issued = request("POST", target, headers, 201, json=sale)
    receipt = issued.json()
    assert receipt["snapshot"]["lines"] == preview.json()["lines"]
    assert [item["product_id"] for item in receipt["snapshot"]["lines"]] == [
        line["product_id"] for line in lines
    ]
    assert receipt["total_minor"] == sum(range(100, 300))
    replay = request("POST", target, headers, 201, json=sale)
    assert replay.json()["id"] == receipt["id"] and replay.json()["receipt_token"] is None
    assert replay.json()["replayed"]
    # Stock is exhausted. A new key must fail and the original key cannot change branch.
    blocked = request("POST", target, keyed(), 409, json=sale)
    assert "Insufficient" in blocked.json()["detail"]
    changed = request("POST", target, headers, 409, json={**sale, "store_id": other})
    assert "Idempotency" in changed.json()["detail"]
    products = request("GET", "/products", shop, params={"store_id": store, "limit": 200}).json()
    assert len(products) == 200 and all(row["stock"] == "0.000" for row in products)
    assert len(request("GET", "/invoices", shop).json()) == 1
    assert request("GET", "/accounting/trial-balance", shop).json()["balanced"]
    return {
        "items": len(lines),
        "amount_minor": receipt["total_minor"],
        "invoice_count": 1,
        "zero_balances": len(products),
        "changed_branch": changed.status_code,
        "exhausted_stock": blocked.status_code,
        "balanced": True,
        "elapsed_ms": {
            label: round(response.elapsed.total_seconds() * 1000)
            for label, response in (("preview", preview), ("issue", issued), ("replay", replay))
        },
    }


def private_wallet_probe(request, owner, guest, address):
    receipt = request(
        "POST",
        "/wallet",
        owner,
        201,
        json={
            "merchant": "Synthetic cafe",
            "purchased_on": "2026-04-05",
            "currency": "USD",
            "amount_minor": 101,
            "notes": "Never shared",
        },
    ).json()
    path = "/expenses/allocations/" + receipt["id"]
    split = {
        "mode": "basis_points",
        "currency": "USD",
        "expected_minor": 101,
        "parts": [{"category": "Food", "units": 5000}, {"category": "Travel", "units": 5000}],
    }
    request("PUT", path, guest, 404, json=split)
    result = request("PUT", path, owner, json=split).json()
    assert [r["amount_minor"] for r in result["parts"]] == [51, 50]
    month = {"month": "2026-04", "currency": "USD"}
    summary = request("GET", "/expenses/monthly", owner, params=month).json()
    assert summary["total_minor"] == 101 and summary["conversion"] == "none"
    csv = request("GET", "/expenses/monthly.csv", owner, params=month).text
    assert '"Food","51"' in csv and '"Travel","50"' in csv and "Never shared" not in csv
    assert request("GET", "/expenses/monthly", guest, params=month).json()["total_minor"] == 0
    group = "/wallet-groups"
    member = request(
        "POST",
        group + "/invitations",
        owner,
        201,
        json={"group_name": "Private group", "label": "Reader", "email": address},
    ).json()
    accept = {"code": member["code"]}
    request("POST", group + "/accept", owner, 404, json=accept)
    request("POST", group + "/accept", guest, json=accept)
    request("POST", group + "/accept", guest, 404, json=accept)
    assert not request("GET", group, guest).json()["incoming"]
    target = group + "/members/" + member["id"]
    grant = request(
        "PUT", target + "/receipts/" + receipt["id"], owner, json={"fields": ["merchant"]}
    ).json()
    row = request("GET", group, guest).json()["incoming"][0]
    assert row == {
        "group_name": "Private group",
        "id": grant["id"],
        "snapshot": {"merchant": "Synthetic cafe"},
    }
    request("DELETE", target, owner)
    assert not request("GET", group, guest).json()["incoming"]


def verify(base, origin, secure=True, revocation_cycles=1, profile_stores=False, full_cart=False):
    if not 1 <= revocation_cycles <= 50:
        raise ValueError("Use between one and fifty receipt revocation cycles")
    with httpx.Client(
        base_url=base, timeout=60, trust_env=False, headers={"Origin": origin}
    ) as client:
        checks = []
        timings = []
        store_times = []

        def request(method, path, h=None, code=200, **kwargs):
            response = client.request(method, "/api/v1" + path, headers=h, **kwargs)
            elapsed = round(response.elapsed.total_seconds() * 1000)
            timings.append(elapsed)
            if method == "GET" and path == "/stores":
                store_times.append(elapsed)
            if response.status_code != code:
                raise RuntimeError(
                    f"{method} {path.split('/')[1]} returned {response.status_code}, expected {code}"
                )
            if code != 401 and "no-store" not in response.headers.get("cache-control", ""):
                raise RuntimeError("Private response lacks no-store")
            return response

        addresses = []

        def register(business):
            user = {
                "name": "Staging verifier",
                "email": secrets.token_hex(12) + "@example.test",
                "password": secrets.token_urlsafe(32),
                "business": business,
            }
            addresses.append(user["email"])
            resp = request("POST", "/auth/register", json=user, code=201)
            flags = resp.headers["set-cookie"].lower()
            assert "httponly" in flags and "samesite" in flags and ("secure" in flags or not secure)
            client.cookies.clear()
            return {"Authorization": "Bearer " + resp.json()["access_token"]}

        home = client.get("/")
        assert home.status_code == 200 and "openbillx" in home.text.lower()
        request("GET", "/me", code=401)
        shop = register("Synthetic validation store")
        consumer = register(None)
        checks.extend(["web", "anonymous rejection", "session flags", "registration"])
        store = request("GET", "/stores", shop).json()[0]
        product = request(
            "POST",
            "/products",
            shop,
            201,
            json=dict(sku="SAMPLE", name="Tea", price_minor=10001, tax_bps=1800),
        ).json()
        line = {"product_id": product["id"], "quantity": "1"}
        request(
            "POST",
            "/inventory/adjust",
            shop,
            201,
            json={**line, "store_id": store["id"], "quantity": "2", "reason": "Synthetic opening"},
        )
        customer = request(
            "POST", "/customers", shop, 201, json={"name": "Synthetic customer"}
        ).json()
        data = {"store_id": store["id"], "lines": [line], "customer_id": customer["id"]}
        headers = {**shop, "Idempotency-Key": secrets.token_hex(14)}
        invoice = request("POST", "/pos/checkout", headers, 201, json=data).json()
        replay = request("POST", "/pos/checkout", headers, 201, json=data).json()
        assert (
            invoice["id"] == replay["id"] and replay["replayed"] and invoice["total_minor"] == 11801
        )
        proxy = (
            store_probe(request, shop, headers, data, invoice, store) if profile_stores else None
        )
        assert request("GET", "/accounting/trial-balance", shop).json()["balanced"]
        checks.extend(["inventory", "tax and idempotency", "balanced journals"])
        filters = {"store_id": store["id"], "product_id": product["id"], "limit": 1}
        history = "/inventory/history"
        page = request("GET", history, shop, params=filters).json()
        assert len(page) == 1 and page[0]["quantity_text"] == "-1.000"
        cursor = {**filters, "before_id": page[0]["id"]}
        previous = request("GET", history, shop, params=cursor).json()
        assert len(previous) == 1 and previous[0]["quantity_text"] == "2.000"
        assert not request(
            "GET", history, shop, params={**cursor, "before_id": previous[0]["id"]}
        ).json()
        request("GET", history, shop, 404, params={**cursor, "before_id": "unknown"})
        checks.append("scoped movement cursor after checkout replay")
        scope = {"store_id": store["id"]}
        valuation = request("GET", "/inventory/valuation", shop, params=scope).json()
        item = valuation["lines"][0]
        assert item["sku"] == "SAMPLE" and item["quantity"] == "1.000"
        assert item["value_minor"] is None and valuation["unvalued_products"] == 1
        product_page = request("GET", "/products", shop, params=scope).json()
        assert product_page[0]["stock"] == "1.000"
        checks.append("catalog stock reconciles with uncosted valuation")
        token = invoice["receipt_token"]
        for suffix, signature in [("qr", b"\x89PNG"), ("pdf", b"%PDF")]:
            assert request("GET", f"/receipts/{token}/{suffix}").content.startswith(signature)
        row = request("POST", "/wallet/claim", consumer, 201, json={"token": token}).json()
        query = {"q": "Tea", "currency": "INR", "min_minor": 11801, "max_minor": 11801}
        hits = request("GET", "/wallet", consumer, params=query).json()
        assert [r["id"] for r in hits] == [row["id"]]
        assert not request("GET", "/wallet", shop, params=query).json()
        personal = "/wallet/" + row["id"] + "/personal"
        view = request("GET", personal, consumer).json()
        assert view["immutable_items"] and view["items"][0]["amount_minor"] == 11801
        request("GET", personal, shop, 404)
        change = {"revision": 0, "tags": ["Home"]}
        assert request("PUT", personal, consumer, json=change).json()["revision"] == 1
        request("PUT", personal, consumer, 409, json=change)
        checks.append("owner tags and stale revision rejection")
        care = "/wallet/care"
        warranty = {
            "kind": "warranty",
            "receipt_id": row["id"],
            "line": 0,
            "end": "2035-02-01",
            "source": "user",
            "confidence": "reported",
            "confirmed": True,
        }
        key = {**consumer, "Idempotency-Key": secrets.token_hex(14)}
        coverage = request("POST", care, key, 201, json=warranty).json()
        assert request("POST", care, key, 201, json=warranty).json()["id"] == coverage["id"]
        assert not request("GET", care, shop).json()
        checks.append("line warranty and idempotent replay")
        renewal = {
            "kind": "subscription",
            "merchant": "Books",
            "amount_minor": 750,
            "currency": "INR",
            "renewal": "2032-01-31",
            "recurrence": "monthly",
            "confirmed": True,
        }

        def subscribe(details):
            return request(
                "POST",
                care,
                {**consumer, "Idempotency-Key": secrets.token_hex(14)},
                201,
                json=details,
            ).json()["id"]

        decision = care + "/" + subscribe(renewal) + "/decision"
        advance = {"revision": 1, "action": "advance"}
        confirmed = request("POST", decision, consumer, json=advance).json()
        assert confirmed["details"]["renewal"] == "2032-02-29"
        request("POST", decision, consumer, 409, json=advance)
        checks.append("confirmed month-end renewal")
        due = subscribe(
            {
                **renewal,
                "renewal": datetime.now(UTC).date().isoformat(),
                "reminder": {"timezone": "UTC", "days_before": 2},
            }
        )
        inbox = "/wallet/inbox"
        for _ in range(45):
            messages = request("GET", inbox, consumer).json()
            if messages:
                break
            time.sleep(2)
        assert len(messages) == 1 and messages[0]["resource_id"] == due
        read = inbox + "/" + messages[0]["id"] + "/read"
        request("POST", read, shop, 404)
        for _ in range(2):
            request("POST", read, consumer)
        assert not request("GET", inbox, consumer).json()
        checks.append("private reminder delivery and acknowledgement")
        plan = request(
            "POST",
            "/wallet/" + row["id"] + "/plan",
            {**consumer, "Idempotency-Key": secrets.token_hex(14)},
            201,
            json={"people": [{"name": "A"}, {"name": "B"}], "expected_minor": 11801},
        ).json()
        assert sum(x["tax_minor"] for x in plan["obligations"]) == 1800
        assert plan["outstanding_minor"] == 11801 and not plan["provider_verified"]
        checks.extend(["filtered wallet isolation", "split tax reconciliation"])
        url = "/wallet/" + row["id"] + "/portable"
        request("GET", url, shop, 404)
        receipt = request("GET", url, consumer).json()
        proof = {"token": token, "sha256": receipt["verification"]["sha256"]}
        assert request("POST", "/receipts/verify", json=proof).json() == {"matches": True}
        cid = customer["id"]
        profile = "/directory/profiles/" + cid
        request("POST", profile + "/channels", shop, json={"address": "person@example.test"})
        request("POST", profile + "/notes", shop, json={"note": "Synthetic visit"})
        request("GET", profile, consumer, 403)
        assert request("GET", profile, shop).json()["purchases"][0]["net_minor"] == 11801
        assert request("GET", "/directory?q=person", shop).json()[0]["id"] == cid
        checks.append("private profile and contact search")
        code = request(
            "POST", "/rewards/issue/" + cid, shop, json={"verified_in_person": True}
        ).json()["code"]
        link = request("POST", "/rewards/claim", consumer, json={"code": code}).json()["id"]
        request("POST", "/rewards/claim", consumer, 404, json={"code": code})
        assert request("GET", "/rewards", shop).json() == []
        link_path = "/rewards/" + link
        request("POST", link_path + "/feedback", consumer, json={"score": 1, "comment": "Example"})
        inbox = request("GET", "/directory/inbox", shop).json()
        assert inbox["threads"][0]["history"][0]["data"]["score"] == 1
        request(
            "POST",
            "/directory/inbox/" + inbox["threads"][0]["id"],
            shop,
            json={"action": "reply", "value": "received"},
        )
        checks.append("single-use rewards link and feedback inbox")
        for purpose in ("marketing", "receipt_delivery"):
            request(
                "POST",
                link_path + "/preferences",
                consumer,
                json={"purpose": purpose, "granted": True},
            )
        for version, action in enumerate(("configure", "authorize")):
            request(
                "POST", "/engagement/settings", shop, json={"action": action, "version": version}
            )
        path = "/engagement/receipts/" + invoice["id"] + "?channel=whatsapp"
        first = request("POST", path, shop).json()
        assert request("POST", path, shop).json()["id"] == first["id"]
        for channel in ("local", "email"):
            campaign = request(
                "POST",
                "/campaigns",
                shop,
                201,
                json={"title": "Local review", "channel": channel, "message": "Test offer"},
            ).json()
            prefix = "/engagement/campaigns/" + campaign["id"]
            review = request(
                "POST", prefix + "/review", shop, json={"unit_minor": 1, "budget_minor": 1}
            ).json()
            assert review["recipients"] == 1
            if channel == "email":
                request(
                    "POST",
                    link_path + "/preferences",
                    consumer,
                    json={"purpose": "marketing", "granted": False, "channel": "email"},
                )
            request("POST", prefix + "/action", shop, json={"action": "schedule"})
        for _ in range(35):
            calendar = request("GET", "/engagement/calendar", shop).json()
            if all(c["state"] == "completed" for c in calendar["campaigns"]) and calendar[
                "receipts"
            ] == {"recorded": 1}:
                break
            time.sleep(2)
        assert calendar["live_messages_sent"] == 0 and calendar["receipts"] == {"recorded": 1}
        assert {c["channel"]: c["counts"] for c in calendar["campaigns"]} == {
            "email": {"suppressed": 1},
            "local": {"recorded": 1},
        }
        assert request("GET", "/integrations", shop).json()[1]["last_sync"]
        checks.extend(
            ["deduplicated local receipt delivery", "reviewed schedule and channel opt-out"]
        )
        rewards = request("GET", "/account/export", consumer).json()["rewards"]
        assert len(rewards) == 1 and rewards[0]["balance"] == 1
        opened = link_path + "/open/" + rewards[0]["messages"][0]["id"]
        assert request("POST", opened, consumer).json()["message"] == "Test offer"
        request("DELETE", link_path, consumer)
        assert request("GET", "/rewards", consumer).json() == []
        checks.append("consumer rewards export and unlink")
        link_path = "/invoices/" + invoice["id"] + "/receipt-link"
        for index in range(revocation_cycles):
            if index:
                proof["token"] = request("POST", link_path, shop).json()["receipt_token"]
                assert request("POST", "/receipts/verify", json=proof).json()["matches"]
            # A successful response must mean the revocation has already committed.
            request("DELETE", link_path, shop)
            request("POST", "/receipts/verify", code=404, json=proof)
            request("GET", "/receipts/" + proof["token"], code=404)
        checks.extend(
            ["QR and PDF", "consumer claim", "owner isolation", "verification and revocation"]
        )
        assert request("GET", "/analytics/ask", shop, params={"question": "sales today"}, code=422)
        assert (
            request("GET", "/analytics/ask", shop, params={"question": "net sales today"}).json()[
                "value"
            ]
            == 11801
        )
        assert request("GET", "/analytics/trading", shop).json()["gross_minor"] == 11801
        assert request("POST", "/events/pull", shop).json()[0]["topic"] == "tenant.created"
        assert request("GET", "/admin/status", shop).json()["latest_schema"]
        request("GET", "/admin/status", consumer, 403)
        estimate = request("GET", "/analytics/demand", shop, params={"store_id": store["id"]})
        assert estimate.json()["state"] == "insufficient_history"
        evidence = request(
            "GET", "/audit", shop, params={"request_id": estimate.headers["x-request-id"]}
        )
        assert [e["action"] for e in evidence.json()] == ["demand.review"]
        checks.extend(["owner controls", "sparse demand", "audit correlation"])
        checks.extend(["bounded analytics", "store metrics", "event delivery"])
        request(
            "PATCH",
            "/wallet/" + row["id"],
            consumer,
            json={"category": "Food", "warranty_until": "2030-12-31"},
        )
        request(
            "POST",
            "/budgets",
            consumer,
            json={"category": "Food", "month": row["purchased_on"][:7], "limit_minor": 20000},
        )
        assert request("GET", "/budgets", consumer).json()[0]["spent_minor"] == 11801
        assert request("GET", url, consumer).json()["personal"]["warranty_until"] == "2030-12-31"
        assert request("GET", "/customers", shop).json()[0]["points"] == 1
        credit = request(
            "POST",
            "/invoices/" + invoice["id"] + "/refund",
            {**shop, "Idempotency-Key": secrets.token_hex(14)},
            json={"reason": "Synthetic return", "restock": True},
        ).json()
        assert credit["amount_minor"] == 11801
        assert request("GET", "/customers", shop).json()[0]["points"] == 0
        assert request("GET", "/budgets", consumer).json()[0]["spent_minor"] == 0
        assert request("GET", "/analytics/trading", shop).json()["net_minor"] == 0
        assert request("GET", "/accounting/trial-balance", shop).json()["balanced"]
        checks.extend(
            ["warranty and expense budget", "loyalty reversal", "full return and balanced journals"]
        )
        doc = request(
            "POST",
            "/documents",
            consumer,
            201,
            files={"file": ("synthetic.png", sample(), "image/png")},
        ).json()
        path = "/documents/" + doc["id"]
        request("GET", path, shop, 404)
        for _ in range(60):
            result = request("GET", path, consumer).json()
            if result["state"] != "pending":
                break
            time.sleep(2)
        assert result["state"] == "review_required" and result["result"]["text"]
        checks.extend(["private upload", "OCR worker and review"])
        evidence = request("GET", path + "/extraction", consumer).json()
        total = evidence["total_minor"]
        assert evidence["requires_review"] and total["value"] == 11801
        assert total["box"]["width"] > 0 and 0 <= total["confidence"] <= 100
        request("GET", path + "/extraction", shop, 404)
        checks.append("typed OCR with raster coordinates")
        ticket = request("POST", path + "/access", consumer).json()["ticket"]
        request("POST", path + "/preview", shop, 404, json={"ticket": ticket})
        rendered = request("POST", path + "/preview", consumer, json={"ticket": ticket})
        assert rendered.content.startswith(b"\x89PNG")
        checks.append("owner-only preview ticket")
        stream = io.BytesIO()
        page = cairo.PDFSurface(stream, 400, 180)
        context = cairo.Context(page)
        context.set_font_size(24)
        context.move_to(20, 70)
        context.show_text("TOTAL INR 119.00")
        context.show_page()
        page.finish()
        upload = {"file": ("synthetic.pdf", stream.getvalue(), "application/pdf")}
        pdf = request("POST", "/documents", consumer, 201, files=upload).json()
        again = request("POST", "/documents", consumer, 201, files=upload).json()
        assert pdf["id"] == again["id"] and pdf["checksum"] != pdf["storage_digest"]
        checks.append("single-page PDF raster and duplicate handling")
        proof_path = "/documents/" + pdf["id"]
        request("DELETE", proof_path, shop, 404)
        request("DELETE", proof_path, consumer, 202)
        request("GET", proof_path, consumer, 404)
        for _ in range(40):
            tombstone = request("DELETE", proof_path, consumer, 202).json()
            if tombstone["state"] == "deleted":
                break
            time.sleep(2)
        assert tombstone["state"] == "deleted"
        checks.append("private document deletion job")
        private_wallet_probe(request, consumer, shop, addresses[0])
        checks.extend(
            [
                "currency-isolated category allocation and CSV",
                "single-use private group invitation",
                "field selection and membership revocation",
            ]
        )
        checks.extend(billing_probe(request, register("Synthetic billing controls"), shop))
        cart = full_cart_probe(request, register("Synthetic full cart")) if full_cart else None
        return {
            **({"full_cart": cart} if cart else {}),
            "checked_utc": datetime.now(UTC).isoformat(),
            "passed": checks,
            "revocation_probe": {
                "cycles": revocation_cycles,
                "immediate_verify_404": revocation_cycles,
                "immediate_read_404": revocation_cycles,
                "wait_between_revoke_and_verify": False,
                "last_link_revoked": True,
            },
            **({"store_probe": proxy} if proxy else {}),
            "api_timing_ms": {
                "requests": len(timings),
                "p95": sorted(timings)[(len(timings) * 95 - 1) // 100],
                "maximum": max(timings),
                "store_listing": store_times,
            },
            "synthetic": True,
            "secure_cookie_required": secure,
        }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--base", type=local, default="http://127.0.0.1:3000")
    cli.add_argument("--origin", required=True)
    cli.add_argument("--development", action="store_true")
    cli.add_argument(
        "--revocation-cycles",
        type=int,
        default=1,
        help="Immediate revoke and verify checks per synthetic receipt, from 1 to 50",
    )
    cli.add_argument(
        "--profile-stores",
        action="store_true",
        help="Run 120 private store reads and 120 checkout retries across four workers",
    )
    cli.add_argument(
        "--full-cart",
        action="store_true",
        help="Import, receive, sell and retry 200 products at a separate synthetic merchant",
    )
    args = cli.parse_args()
    if not __debug__:
        raise SystemExit("Checks require Python assertions")
    print(
        json.dumps(
            verify(
                args.base,
                args.origin,
                not args.development,
                args.revocation_cycles,
                args.profile_stores,
                args.full_cart,
            ),
            indent=2,
        )
    )
