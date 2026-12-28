import time
from concurrent.futures import ThreadPoolExecutor

from grove import db as m
from grove import loyalty
from grove.auth import Context
from sqlalchemy import select
from test_engagement import person, request
from test_wallet_care import exercise
from test_workflows import checkout


def test_adjustment_expiration_and_return_preserve_spent_points(client, shop):
    h, _, _, sale = shop
    cid = person(client, h)
    root = "loyalty/" + cid
    now = int(time.time())
    data = dict(delta=105, reason="Launch bonus", expires=now + 3600)
    key = {**h, "Idempotency-Key": "bonus-0001"}
    assert request(client, key, root + "/adjust", data) == request(
        client, key, root + "/adjust", data
    )
    request(client, key, root + "/adjust", {**data, "delta": 10}, 409)
    assert request(client, h, root)["tier"] == "silver"
    request(client, key, "customers/" + cid + "/redeem", {"points": 10})

    def sweep(db):
        owner = db.scalar(select(m.User))
        tenant = db.scalar(select(m.Tenant))
        ctx = Context(owner, tenant, "owner")
        assert loyalty.available(db, tenant.id, cid, now + 3600) == 0
        assert loyalty.expire(db, ctx, cid, now + 3600) == 95
        assert loyalty.expire(db, ctx, cid, now + 3601) == 0

    exercise(sweep)
    request(
        client,
        {**h, "Idempotency-Key": "negative-1"},
        root + "/adjust",
        {"delta": -1, "reason": "Correction"},
        409,
    )
    assert request(client, h, root)["balance"] == 0
    inv = checkout(client, h, {**sale, "customer_id": cid})
    request(
        client,
        {**h, "Idempotency-Key": "redeem-sale"},
        "customers/" + cid + "/redeem",
        {"points": 1},
    )
    request(
        client,
        {**h, "Idempotency-Key": "refund-sale"},
        "invoices/" + inv["id"] + "/refund",
        {"reason": "Return spent bonus", "restock": True},
        200,
    )
    assert request(client, h, root)["balance"] == 0


def test_concurrent_coupon_limits_scope_replay_and_return(client, shop):
    h, store, product, sale = shop
    cid = person(client, h)
    root = "loyalty/" + cid
    body = dict(
        store_id=store["id"],
        product_id=product["id"],
        starts=0,
        expires=int(time.time()) + 3600,
        discount_minor=50,
        minimum_minor=100,
        limit=1,
    )
    key = {**h, "Idempotency-Key": "coupon-unique"}
    coupon = request(client, key, root + "/coupons", body)
    assert coupon == request(client, key, root + "/coupons", body)
    order = {**sale, "customer_id": cid, "coupon": coupon["code"]}
    request(client, h, "pos/preview", {**order, "customer_id": person(client, h, "B")}, 404)
    request(
        client,
        h,
        "pos/preview",
        {**order, "lines": [{**sale["lines"][0], "discount_minor": 3}]},
        409,
    )
    preview = request(client, h, "pos/preview", order)
    assert preview["lines"][0]["discount_minor"] == 50

    def buy(num):
        return client.post(
            "/api/v1/pos/checkout",
            headers={**h, "Idempotency-Key": "coupon-try-" + str(num)},
            json=order,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(buy, [0, 1]))
    codes = [result.status_code for result in results]
    assert sorted(codes) == [201, 409]
    assert not request(client, h, root)["coupons"]
    i = codes.index(201)
    inv = results[i].json()
    assert buy(i).json()["replayed"] and inv["total_minor"] == preview["total_minor"]
    refund = {**h, "Idempotency-Key": "coupon-return"}
    request(
        client,
        refund,
        "invoices/" + inv["id"] + "/refund",
        {"reason": "Full return", "restock": True},
        200,
    )
    assert request(client, h, root)["coupons"][0]["remaining"] == 1
    assert buy(2).status_code == 201 and buy(3).status_code == 409
    assert request(client, h, "accounting/trial-balance")["balanced"]


def test_multiple_coupon_uses_and_partial_return_boundaries(client, shop):
    h, store, product, sale = shop
    cid = person(client, h)
    root = "loyalty/" + cid
    body = dict(
        store_id=store["id"],
        product_id=product["id"],
        starts=0,
        expires=int(time.time()) + 3600,
        discount_minor=5,
        minimum_minor=100,
        limit=2,
        tier="silver",
    )
    code = request(client, {**h, "Idempotency-Key": "coupon-multi"}, root + "/coupons", body)[
        "code"
    ]
    sale.update(customer_id=cid, coupon=code)
    sale["lines"][0]["quantity"] = "2"
    request(client, h, "pos/preview", sale, 409)
    request(
        client,
        {**h, "Idempotency-Key": "silver-bonus"},
        root + "/adjust",
        {"delta": 100, "reason": "Eligibility test"},
    )
    first = checkout(client, h, sale)
    request(
        client,
        {**h, "Idempotency-Key": "partial-return"},
        "invoices/" + first["id"] + "/refund",
        {
            "reason": "Partial return",
            "restock": True,
            "lines": [{"product_id": product["id"], "quantity": "1"}],
        },
        200,
    )
    assert request(client, h, root)["coupons"][0]["remaining"] == 1
    checkout(client, h, sale, key="multi-second")
    request(client, h, "pos/preview", sale, 409)
    assert not request(client, h, root)["coupons"]
