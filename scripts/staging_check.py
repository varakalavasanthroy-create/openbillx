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


def verify(base, origin, secure=True, revocation_cycles=1, profile_stores=False):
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
        return {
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
            ),
            indent=2,
        )
    )
