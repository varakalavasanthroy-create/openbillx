from itertools import product
from uuid import uuid4

import pytest
from conftest import register

WALLET = "/api/v1/wallet"


def test_wallet_filters_limits_stable_pages_and_currency_boundaries(client):
    owner = register(client, "w@example.test", None)
    peer = register(client, "peer@example.test", None)

    def create(auth, day, amount, currency="INR"):
        response = client.post(
            WALLET,
            headers=auth,
            json={
                "merchant": "Tea 100%",
                "category": "Cafe",
                "purchased_on": f"2026-01-{day:02d}",
                "amount_minor": amount,
                "currency": currency,
                "notes": "only mine",
            },
        )
        assert response.status_code == 201
        return response.json()["id"]

    first = create(owner, 1, 0)
    ids = [create(owner, 2, 100) for _ in range(2)]
    other = create(owner, 3, 900, "USD")
    create(peer, 2, 100)

    def results(**params):
        r = client.get(WALLET, params=params, headers=owner)
        assert r.status_code == 200
        return [row["id"] for row in r.json()]

    args = dict(
        start="2026-01-02",
        end="2026-01-02",
        currency="INR",
        min_minor=100,
        max_minor=100,
        source="manual",
        category="cafe",
        q="100%",
    )
    assert results(**args) == sorted(ids)
    assert results(**args, limit=1) + results(**args, limit=1, offset=1) == sorted(ids)
    assert results(sort="lowest", currency="INR") == [first] + sorted(ids)
    assert results(sort="highest", currency="INR") == sorted(ids) + [first]
    assert results(sort="oldest")[0] == first
    assert results(currency="USD") == [other]
    assert results(max_minor=0, currency="INR") == [first]
    assert results(q="_") == [] and results(q="only mine", source="issuer") == []
    for params in (
        {"sort": "highest"},
        {"min_minor": 0},
        {"currency": "INR", "min_minor": 12, "max_minor": 5},
        {"start": "2026-02-01", "end": "2026-01-01"},
        {"limit": 101},
        {"offset": -1},
        {"q": "a" * 201},
        {"sort": "other"},
        {"currency": "inr"},
    ):
        assert client.get(WALLET, headers=owner, params=params).status_code == 422


def test_split_apportionment_preserves_every_minor_unit():
    from grove.wallet_features import Plan, allocate

    for gross, mode in product(range(1, 21), ("equal", "weights", "basis_points")):
        units = {"equal": [1, 1, 1], "weights": [4, 1, 13], "basis_points": [7800, 2100, 100]}[mode]
        for tax in range(gross + 1):
            tip = (gross - tax) // 2
            plan = Plan(
                expected_minor=gross,
                mode=mode,
                included_tax_minor=tax,
                included_tip_minor=tip,
                people=[{"name": str(i), "units": unit} for i, unit in enumerate(units)],
            )
            shares = allocate(plan)
            assert sum(s["amount_minor"] for s in shares) == gross
            assert sum(s["tip_minor"] for s in shares) == tip
            assert sum(s["tax_minor"] for s in shares) == tax
            for s in shares:
                assert s["remainder_minor"] >= 0
                assert s["tax_minor"] + s["tip_minor"] + s["remainder_minor"] == s["amount_minor"]


@pytest.mark.parametrize("mode,units", [("amounts", [39, 62]), ("weights", [1, 2])])
def test_manual_split_reconciliation_idempotency_and_privacy(client, mode, units):
    owner = register(client, "private@example.test", None)
    peer = register(client, "outsider@example.test", None)
    receipt = client.post(
        WALLET,
        headers=owner,
        json={"merchant": "Cafe", "purchased_on": "2026-01-01", "amount_minor": 101},
    ).json()
    path = f"{WALLET}/{receipt['id']}/plan"
    data = {
        "expected_minor": 101,
        "mode": mode,
        "included_tax_minor": 10,
        "included_tip_minor": 11,
        "people": [{"name": "A", "units": units[0]}, {"name": "B", "units": units[1]}],
    }
    key = {**owner, "Idempotency-Key": uuid4().hex}
    assert (
        client.post(path, headers=key, json={**data, "included_tip_minor": 92}).status_code == 422
    )
    start = client.post(path, headers=key, json=data)
    assert start.status_code == 201
    plan = start.json()
    assert plan["recorded_minor"] == 0 and plan["outstanding_minor"] == 101
    assert client.post(path, headers=key, json=data).json() == plan
    assert client.post(path, headers=key, json={**data, "included_tax_minor": 9}).status_code == 409
    assert client.get(path, headers=peer).status_code == 404
    for i, o in enumerate(plan["obligations"]):
        decision = client.post(
            path + "/" + plan["id"] + "/events",
            headers={**owner, "Idempotency-Key": "record-split-" + str(i)},
            json={"participant": o["participant"], "action": "settled"},
        ).json()
        assert decision["recorded_minor"] + decision["outstanding_minor"] == 101
        assert decision["provider_verified"] is False
    assert decision["outstanding_minor"] == 0


def test_issuer_split_rejects_wrong_tax_and_rechecks_after_refund(client, shop):
    from test_workflows import checkout

    seller, _, _, sale = shop
    invoice = checkout(client, seller, sale)
    owner = register(client, "claimant@example.test", None)
    receipt = client.post(
        WALLET + "/claim", headers=owner, json={"token": invoice["receipt_token"]}
    ).json()
    path = f"{WALLET}/{receipt['id']}/plan"
    assert client.get(path, headers=owner).json()["issuer_tax_minor"] == 1800
    data = {"people": [{"name": "One"}, {"name": "Two"}], "expected_minor": 11801}
    key = {**owner, "Idempotency-Key": "issuer-tax-01"}
    assert client.post(path, headers=key, json={**data, "included_tax_minor": 1}).status_code == 422
    plan = client.post(path, headers=key, json=data).json()
    assert sum(s["tax_minor"] for s in plan["obligations"]) == 1800
    assert all(s["tax_source"] == "issuer" for s in plan["obligations"])
    assert (
        client.post(
            "/api/v1/invoices/" + invoice["id"] + "/refund",
            json={"reason": "Returned", "restock": True},
            headers={**seller, "Idempotency-Key": uuid4().hex},
        ).status_code
        == 200
    )
    stale = client.get(path, headers=owner).json()
    assert stale["net_minor"] == 0 and stale["outstanding_minor"] is None
    assert stale["needs_review"] and stale["issuer_tax_minor"] is None
