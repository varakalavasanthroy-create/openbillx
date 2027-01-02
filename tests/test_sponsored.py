"""A promotion cannot be inferred from a receipt or a generic marketing grant."""

from datetime import date, timedelta

from conftest import register
from grove.lots import today
from test_engagement import consent, link, person, request
from test_identity_scope import scoped as scoped
from test_lots_shifts import keyed, team


def draft(client, h):
    data = {
        "sponsor": "Sample Farm",
        "terms": "Mention this offer before buying two packs.",
        "through": today(),
    }
    post = keyed(h, "sponsored-draft")
    row = request(client, post, "sponsored", data, 201)
    assert request(client, post, "sponsored", data, 201) == row
    request(client, post, "sponsored", dict(data, sponsor="Other"), 409)
    return row["id"]


def exercise_offer(client, shop):
    h, location, _, _ = shop
    cid = person(client, h)
    user = register(client, "reader@example.test", None)
    stranger = register(client, "stranger@example.test")
    lid = link(client, h, cid, user).split("/")[-1]
    path = "sponsored/wallet/" + lid
    show = path + "/show"

    def grant(enabled=True, status=200):
        return request(client, user, path, dict(granted=enabled), status, "PUT")

    grant(True, 409)
    consent(client, h, cid)
    key = draft(client, h)
    route = f"sponsored/{key}/decision"
    ok = {"action": "approve"}
    request(client, stranger, route, ok, 404)
    request(client, team(client, h, location["id"], "cashier"), route, ok, 403)
    request(client, stranger, show, {}, 404)
    assert request(client, user, show, {}) == {"offer": None}
    assert grant()["enabled"]
    assert request(client, user, show, {}) == {"offer": None}
    request(client, h, route, ok)
    assert not grant(False)["enabled"]
    assert request(client, user, show, {}) == {"offer": None}
    grant()
    consent(client, h, cid, False)
    consent(client, h, cid)
    assert request(client, user, show, {}) == {"offer": None}
    assert grant()["enabled"]
    referral = key[:10].upper()
    wrong = ("0" if referral[0] != "0" else "1") + referral[1:]
    assert request(client, user, show, dict(referral=wrong)) == {"offer": None}
    offer = request(client, user, show, dict(referral=referral))["offer"]
    assert offer["label"] == "Sponsored" and offer["referral"] == referral
    assert request(client, user, show, {}) == {"offer": None}
    report = request(client, h, "sponsored")[0]
    assert report["served"] is None and report["referred"] is None
    assert cid not in str(report) and lid not in str(report)
    assert request(client, stranger, "sponsored") == []
    request(client, h, route, dict(action="stop"))
    request(client, h, route, ok, 409)
    request(client, user, "rewards/" + lid, method="DELETE")
    request(client, user, show, {}, 404)


def test_sponsored_placement_without_third_party_tracking(client, shop):
    exercise_offer(client, shop)


def test_sponsored_placement_restricted_postgres(client, shop, scoped):
    exercise_offer(client, shop)


def test_aggregate_reporting_frequency_and_expiry(client, shop, monkeypatch):
    h = shop[0]
    key = draft(client, h)
    request(client, h, f"sponsored/{key}/decision", dict(action="approve"))
    for n in range(6):
        cid = request(client, h, "customers", dict(name=f"Visitor {n}"), 201)["id"]
        user = register(client, f"visit{n}@example.test", None)
        lid = link(client, h, cid, user).split("/")[-1]
        path = "sponsored/wallet/" + lid
        consent(client, h, cid)
        request(client, user, path, dict(granted=True), method="PUT")
        assert request(client, user, path + "/show", {})["offer"]
        assert not request(client, user, path + "/show", {})["offer"]
    row = request(client, h, "sponsored")[0]
    assert row["served"] == 5 and row["referred"] is None
    tomorrow = (date.fromisoformat(today()) + timedelta(days=1)).isoformat()
    monkeypatch.setattr("grove.offers.today", lambda: tomorrow)
    assert not request(client, user, path + "/show", {})["offer"]
