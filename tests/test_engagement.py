import time

import pytest
from conftest import register
from grove import db as m
from grove.engagement import process_due
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError
from test_wallet_care import exercise
from test_workflows import checkout


def request(client, h, path, data=None, status=200, method=None):
    result = client.request(
        method or ("POST" if data is not None else "GET"), "/api/v1/" + path, headers=h, json=data
    )
    assert result.status_code == status, result.text
    return result.json()


def setup(customer, client, h):
    request(client, h, "engagement/settings", {"action": "configure", "version": 0})
    request(client, h, "engagement/settings", {"action": "authorize", "version": 1})
    consent(client, h, customer)


def consent(client, h, cid, granted=True, purpose="marketing"):
    return request(
        client,
        h,
        "consents",
        dict(customer_id=cid, purpose=purpose, granted=granted, policy_version="test-v1"),
        201,
    )


def person(client, h, name="A"):
    return request(
        client, h, "customers", {"name": name, "contact": "a@example.test", "tags": "Tea"}, 201
    )["id"]


def prepare(client, h, channel="local", schedule=True):
    row = request(
        client,
        h,
        "campaigns",
        dict(title="Demo", channel=channel, message="Thank you", recipient_cap=10),
        201,
    )
    path = "engagement/campaigns/" + row["id"]
    request(client, h, path + "/review", dict(budget_minor=10, unit_minor=1))
    if schedule:
        request(client, h, path + "/action", {"action": "schedule"})
    return path


def tick(now, *args):
    return exercise(lambda db: process_due(db, now, *args))


def link(client, h, cid, consumer):
    code = request(client, h, "rewards/issue/" + cid, {"verified_in_person": True})
    claim = request(client, consumer, "rewards/claim", {"code": code["code"]})
    request(client, consumer, "rewards/claim", {"code": code["code"]}, 404)
    return "rewards/" + claim["id"]


def test_directory_review_import_export_history_and_tenant_scope(client, shop):
    h, _, _, sale = shop
    cid = person(client, h)
    other = person(client, h, "B")
    path = "directory/profiles/" + cid
    request(client, h, path + "/channels", {"address": "+91 99999 99999"})
    request(client, h, path + "/channels", {"address": "not-email"}, 400)
    request(client, h, path + "/notes", {"note": "Check spelling"})
    request(
        client,
        h,
        path + "/notes",
        {"note": "Shared address", "candidate": other, "decision": "distinct"},
    )
    assert request(client, h, "directory?q=9999")[0]["id"] == cid
    assert len(request(client, h, "directory?q=tea")) == 2
    checkout(client, h, {**sale, "customer_id": cid})
    row = request(client, h, path)
    assert row["purchases"][0]["net_minor"] > 0 and row["points"] > 0
    assert row["candidates"] == [{"id": other, "name": "B"}]
    assert [r["kind"] for r in row["history"]] == ["duplicate_reviewed", "note"]
    batch = {
        "rows": [
            {"name": "New", "contact": x}
            for x in (
                "A@EXAMPLE.test",
                "+919999999999",
                "missing",
                "b@example.test",
                "B@example.test",
            )
        ]
    }
    preview = request(client, h, "directory/import", batch)
    assert preview["eligible"] == 1 and preview["created"] == 0 and len(preview["skipped"]) == 4
    batch["confirm"] = preview["preview"]
    assert request(client, h, "directory/import", batch)["created"] == 1
    request(client, h, "directory/import", batch, 409)
    export = request(client, h, "directory/export", {})
    assert len(export["customers"]) == 3 and not export["consents"] and len(export["history"]) == 3
    other_shop = register(client, "other@example.test", "Other")
    request(client, other_shop, path, status=404)
    assert not request(client, other_shop, "directory?q=tea")
    assert not request(client, other_shop, "directory/export", {})["history"]
    with pytest.raises(DBAPIError):
        exercise(lambda db: db.execute(update(m.CustomerEvent).values(kind="rewritten")))


def test_campaign_budget_snapshot_withdrawal_pause_cancel_and_frequency(client, shop):
    h = shop[0]
    cid = person(client, h)
    setup(cid, client, h)
    denied = person(client, h, "Withdraw")
    consent(client, h, denied)
    campaign = request(client, h, "campaigns", dict(title="Sale", message="Local"), 201)["id"]
    path = "engagement/campaigns/" + campaign
    request(client, h, path + "/review", dict(budget_minor=3, unit_minor=2), 409)
    assert (
        request(client, h, path + "/review", dict(budget_minor=4, unit_minor=2))["recipients"] == 2
    )
    request(client, h, "campaigns/" + campaign + "/preview-send", {}, 409)
    request(client, h, "campaigns/" + campaign + "/state?state=pause", {}, 409)
    now = int(time.time()) + 100
    request(client, h, path + "/action", {"action": "schedule", "at": now})
    assert not tick(now - 1)
    request(client, h, path + "/action", {"action": "pause"})
    assert tick(now)
    consent(client, h, denied, False)
    consent(client, h, denied)
    consent(client, h, person(client, h, "Late"))
    request(client, h, path + "/action", {"action": "resume"})
    assert tick(now + 100)
    assert not tick(now + 100)
    calendar = request(client, h, "engagement/calendar")
    item = calendar["campaigns"][0]
    assert item["state"] == "completed" and item["counts"] == {"recorded": 1, "suppressed": 1}
    assert "grants" not in item and item["estimate_minor"] == 4
    request(client, h, path + "/action", {"action": "resume"}, 409)
    cancelled = prepare(client, h)
    request(client, h, cancelled + "/action", {"action": "cancel"})
    assert not tick(now + 120)
    prepare(client, h, "sms")
    assert tick(now + 120)
    results = exercise(
        lambda db: list(
            db.scalars(
                select(m.CustomerEvent.data).where(m.CustomerEvent.kind == "delivery.suppressed")
            )
        )
    )
    assert {r["reason"] for r in results} == {"consent", "frequency"}
    with pytest.raises(DBAPIError):
        exercise(lambda db: db.execute(update(m.CampaignReview).values(unit_minor=0)))


@pytest.mark.parametrize("permanent", [False, True])
def test_integration_reauthorization_retry_limits_and_permanent_failure(client, shop, permanent):
    h = shop[0]
    settings = "engagement/settings"
    request(client, h, settings, {"action": "live", "version": 0}, 422)
    setup(person(client, h), client, h)
    request(client, h, settings, {"action": "disable", "version": 0}, 409)
    prepare(client, h)
    now = int(time.time()) + 2

    def sink(payload):
        assert "contact" not in payload
        if permanent:
            raise ValueError
        raise TimeoutError

    assert tick(now, sink)
    if not permanent:
        assert not tick(now + 29, sink)
        assert tick(now + 30, sink)
        assert not tick(now + 89, sink)
        assert tick(now + 90, sink)
    assert not tick(now + 1000, sink)
    assert request(client, h, "integrations")[1]["state"] == "error"
    job = exercise(lambda db: db.scalar(select(m.LocalDelivery)))
    assert job.state == "dead_letter" and job.attempts == (1 if permanent else 3)
    assert request(client, h, settings, {"action": "authorize", "version": 3})["state"] == "sandbox"
    prepare(client, h)
    assert request(client, h, settings, {"action": "disable", "version": 4})["state"] == "disabled"
    assert not tick(now + 1100)
    assert request(client, h, "engagement/calendar")["live_messages_sent"] == 0


def test_transactional_queue_rechecks_revocation_and_consent(client, shop):
    h, _, _, sale = shop
    cid = person(client, h)
    setup(cid, client, h)
    invoice = checkout(client, h, {**sale, "customer_id": cid})
    path = "engagement/receipts/" + invoice["id"] + "?channel="
    request(client, h, path + "whatsapp", {}, 409)
    consent(client, h, cid, True, "receipt_delivery")
    job = request(client, h, path + "whatsapp", {})
    assert request(client, h, path + "whatsapp", {}) == job
    consent(client, h, cid, False)
    now = int(time.time()) + 10
    received = []
    assert tick(now, received.append)
    assert len(received) == 1 and received[0]["category"] == "receipt_delivery"
    assert invoice["receipt_token"] not in str(received)
    assert request(client, h, path + "whatsapp", {})["state"] == "recorded"
    request(client, h, path + "email", {})
    request(client, h, "invoices/" + invoice["id"] + "/receipt-link", method="DELETE")
    assert tick(now + 1, received.append) and len(received) == 1
    assert request(client, h, "engagement/calendar")["receipts"] == {"recorded": 1, "suppressed": 1}
    assert request(client, h, "integrations")[1]["last_sync"]


def test_reward_link_preferences_feedback_attribution_and_delete(client, shop):
    h, _, _, sale = shop
    cid = person(client, h)
    setup(cid, client, h)
    consumer = register(client, "member@example.test", None)
    outsider = register(client, "nobody@example.test", None)
    path = link(client, h, cid, consumer)
    request(client, h, "rewards/issue/" + cid, {"verified_in_person": True}, 409)
    assert not request(client, outsider, "rewards")
    request(client, outsider, path, method="DELETE", status=404)
    before = request(client, consumer, "rewards")[0]
    prepare(client, h, "email")
    request(
        client,
        consumer,
        path + "/preferences",
        dict(channel="email", granted=False, purpose="marketing"),
    )
    prepare(client, h)
    assert tick(int(time.time()) + 10)
    schedule = request(client, h, "engagement/calendar")["campaigns"]
    assert {c["channel"]: c["counts"] for c in schedule} == {
        "email": {"suppressed": 1},
        "local": {"recorded": 1},
    }
    msg = request(client, consumer, "rewards")[0]["messages"][0]
    request(client, outsider, path + "/open/" + msg["id"], {}, 404)
    for _ in range(2):
        assert request(client, consumer, path + "/open/" + msg["id"], {})["message"] == "Thank you"
    bill = checkout(client, h, {**sale, "customer_id": cid})
    checkout(client, h, sale, key="no-link-001")
    matches = request(client, h, "directory/attribution")["matches"]
    assert len(matches) == 1 and matches[0]["invoice"] == bill["number"]
    for score in (1, 5):
        request(client, consumer, path + "/feedback", dict(score=score, comment="Hello"))
        assert request(client, consumer, "rewards")[0]["review_url"] == before["review_url"]
    assert len(request(client, h, "directory/inbox")["threads"]) == 2
    exported = request(client, consumer, "account/export")["rewards"]
    assert exported[0]["balance"] > 0 and exported[0]["blocked"][0]["channel"] == "email"
    assert "contact" not in str(exported) and "token" not in str(exported)
    request(client, consumer, path, method="DELETE")
    assert request(client, consumer, "account/export")["rewards"] == []
    assert request(client, h, "directory/profiles/" + cid)["points"] > 0
    assert not request(client, h, "consents")[0]["granted"]


def test_assigned_inbox_masks_contacts_and_forbids_role_escalation(client, shop):
    h = shop[0]
    cid = person(client, h)
    email = "agent@example.test"
    token = request(client, h, "invitations", dict(email=email, role="support"), 201)["token"]
    agent = register(client, email, None)
    request(client, agent, "memberships/join", dict(token=token), 201)
    uid = request(client, agent, "me")["user"]["id"]
    path = "directory/inbox"
    tid = request(client, h, path, dict(customer_id=cid, channel="phone", subject="Request"))["id"]
    thread = path + "/" + tid
    assert request(client, agent, path)["threads"] == []
    request(client, agent, thread, dict(action="note", value="No"), 403)
    request(client, h, thread, dict(action="assign", value=uid))
    assert "a@example.test" not in str(request(client, agent, path))
    assert "a@example.test" not in str(request(client, agent, "customers"))
    request(client, agent, "directory/profiles/" + cid, status=403)
    request(client, agent, thread, dict(action="assign", value=uid), 403)
    request(client, agent, thread, dict(action="note", value="Helping"))
    request(client, agent, thread, dict(action="reply", value="free text"), 409)
    request(client, agent, thread, dict(action="reply", value="resolved"))
    request(client, agent, thread, dict(action="close"))
    request(client, agent, thread, dict(action="note", value="Closed"), 409)
    assert len(request(client, h, path)["threads"][0]["history"]) == 4


def test_utility_template_and_channel_sinks():
    from grove.delivery import format_local

    receipt = format_local("whatsapp", "receipt_delivery", "synthetic")
    assert receipt["messaging_product"] == "whatsapp"
    assert receipt["template"]["name"] == "receipt_ready_v1"
    assert receipt["template"]["components"][0]["parameters"][0]["text"].startswith(
        "https://example.invalid/"
    )
    assert (
        format_local("whatsapp", "marketing", "Coupon")["template"]["name"] == "merchant_offer_v1"
    )
    assert "sink@example.invalid" in format_local("email", "receipt_delivery", "Receipt")["mime"]
    assert format_local("sms", "receipt_delivery", "Receipt")["body"] == "Receipt"
    assert format_local("push", "marketing", "Voucher")["target"] == "sandbox"
    with pytest.raises(ValueError):
        format_local("push", "receipt_delivery", "Receipt")
