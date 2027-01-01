"""Regression checks for coverage claims and the invoice lifecycle."""

import csv
import json
from pathlib import Path

import pytest
from conftest import register
from test_engagement import request
from test_identity_scope import scoped as scoped
from test_lots_shifts import keyed
from test_workflows import checkout


def test_assessments_link_all_numbered_sources(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / "scripts"))
    from assess_competitors import assessments

    with (root / "docs/research/assessments.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows == list(assessments())
    assert [r["competitor_id"] for r in rows] == [f"C{i:03d}" for i in range(1, 69)]
    assert all(
        r["candidate_gap"] and r["user_feedback"] and r["limitations"] and r["observed_utc"]
        for r in rows
    )


def test_issued_claimed_corrected_events_are_private_and_once(client, shop):
    h, _, _, sale = shop
    other = register(client, "outside@example.test")
    consumer = register(client, "private@example.test", None)
    inv = checkout(client, h, sale)
    assert checkout(client, h, sale)["replayed"]
    token = inv["receipt_token"]
    for _ in range(2):
        receipt = request(client, consumer, "wallet/claim", dict(token=token), 201)
        request(
            client,
            keyed(h, "return"),
            "invoices/" + inv["id"] + "/refund",
            dict(reason="Returned by customer", restock=True),
        )
    rows = request(client, h, "events/pull", {})
    linked = [r for r in rows if r["resource_id"] == inv["id"]]
    assert sorted(r["topic"] for r in linked) == [
        "invoice.corrected",
        "invoice.issued",
        "receipt.claimed",
    ]
    assert all(r["version"] == 1 for r in linked)
    raw = json.dumps(rows)
    for secret in (receipt["id"], receipt["user_id"], token, "private@example.test"):
        assert secret not in raw
    assert inv["id"] not in str(request(client, other, "events/pull", {}))
    assert request(client, h, "events/pull", {}) == rows
    for r in linked:
        request(client, h, "events/" + r["event_id"] + "/ack", {})
    assert inv["id"] not in str(request(client, h, "events/pull", {}))


@pytest.mark.parametrize("reverse", [False, True])
def test_debit_note_preserves_issued_cess_and_recipient_tax(client, shop, reverse):
    h, store, _, sale = shop
    p = request(
        client,
        h,
        "products",
        dict(
            name="Item",
            sku="TAX-1",
            price_minor=10000,
            tax_bps=1800,
            cess_bps=200,
            reverse_charge=reverse,
        ),
        201,
    )
    request(
        client,
        h,
        "inventory/adjust",
        dict(product_id=p["id"], store_id=store["id"], reason="Initial", quantity="3"),
        201,
    )
    sale["lines"][0]["product_id"] = p["id"]
    inv = checkout(client, h, sale)
    doc = dict(
        product_id=p["id"],
        reason="Documented price difference",
        additional_taxable_minor=125,
        confirmed=True,
    )
    url = "accounting/invoices/" + inv["id"] + "/debit"
    debit = request(client, keyed(h, "memo"), url, doc, 201)
    assert request(client, keyed(h, "memo"), url, doc, 201) == debit
    assert debit["tax_minor"] == (0 if reverse else 26)
    assert debit["cess_minor"] == (0 if reverse else 3)
    assert debit["buyer_tax_minor"] == (26 if reverse else 0)
    assert request(client, h, "accounting/trial-balance")["balanced"]


def test_meta_callback_batch_signature_replay_consent_and_terminal_state(tmp_path, monkeypatch):
    import hmac
    import secrets

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "integrations"))
    from provider_trials.delivery import StatusInbox

    path = tmp_path / "dispatch.sqlite"
    key = secrets.token_bytes(32)
    phone = "912345678"
    now = 1700000000
    inbox = StatusInbox(path, phone, key)
    first, second = "wamid.sample1", "wamid.sample2"
    with pytest.raises(PermissionError):
        inbox.bind(first, "marketing", consent=False)
    inbox.bind(first, "receipt_delivery", consent=True)
    inbox.bind(second, "marketing", consent=True)

    def callback(*pairs, at=now, sender=phone, mutate=False):
        value = dict(
            metadata=dict(phone_number_id=sender),
            messaging_product="whatsapp",
            statuses=[
                dict(id=message, status=status, timestamp=str(at)) for message, status in pairs
            ],
        )
        body = json.dumps(
            dict(
                object="whatsapp_business_account",
                entry=[dict(changes=[dict(field="messages", value=value)])],
            )
        ).encode()
        signature = "sha256=" + hmac.digest(key, body, "sha256").hex()
        return inbox.consume(body + (b" " if mutate else b""), signature, now)

    with pytest.raises(PermissionError):
        callback((first, "sent"), mutate=True)
    with pytest.raises(PermissionError):
        callback((first, "sent"), sender="99887766")
    with pytest.raises(ValueError):
        callback((first, "sent"), at=now - 301)
    with pytest.raises(PermissionError):
        callback((first, "read"), ("unknown", "sent"))
    assert callback((first, "delivered"), (second, "failed")) == ["delivered", "failed"]
    inbox.close()
    inbox = StatusInbox(path, phone, key)
    assert callback((first, "delivered"), (first, "sent"), (second, "read")) == ["ignored"] * 3
    assert callback((first, "read"), (first, "failed")) == ["read", "ignored"]
    inbox.close()


def test_merchant_qr_is_an_intent_and_refund_retry_needs_review(tmp_path, monkeypatch):
    from unittest.mock import Mock
    from urllib.parse import parse_qs, urlsplit

    from grove.payment_providers import Candidate, Intent

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "integrations"))
    from provider_trials.settlement import Merchant, Reconciliation

    shop = Merchant("store@test", "Tea & Co")
    intent = Intent("bill-00001", 101)
    with pytest.raises(PermissionError):
        shop.qr(intent, approved=False)
    with pytest.raises(ValueError):
        Merchant("store@test&cu=USD", "Tea")
    assert parse_qs(urlsplit(shop.intent(intent, approved=True)).query) == {
        "pa": ["store@test"],
        "pn": ["Tea & Co"],
        "tr": ["bill-00001"],
        "am": ["1.01"],
        "cu": ["INR"],
    }
    assert shop.qr(intent, approved=True).startswith(b"\x89PNG")
    book = Reconciliation(tmp_path / "isolated.db")
    bank = Mock()
    with pytest.raises(ValueError):
        book.reserve_refund(bank, "provider", "tx", 1, "refund1")
    event = Candidate("provider", intent.reference, "tx", 101)
    assert book.record("provider", intent, event) == "pending_reconciliation"
    assert book.record("provider", intent, event) == "duplicate"
    with pytest.raises(ValueError):
        book.record("provider", intent, Candidate("provider", intent.reference, "another", 101))
    bank.reconcile.return_value = [Candidate("provider", intent.reference, "tx", 100)]
    assert book.compare(bank, "provider", "sample") == dict(missing=0, unmatched=0, mismatched=1)
    bank.refund.side_effect = TimeoutError
    with pytest.raises(TimeoutError):
        book.reserve_refund(bank, "provider", "tx", 60, "refund1")
    book.db.close()
    book = Reconciliation(tmp_path / "isolated.db")
    assert book.reserve_refund(bank, "provider", "tx", 60, "refund1") == "review_required"
    with pytest.raises(ValueError):
        book.reserve_refund(bank, "provider", "tx", 42, "refund2")
    bank.refund.assert_called_once()
    book.db.close()


def test_claim_event_without_merchant_membership_in_runtime_role(client, scoped, shop):
    test_issued_claimed_corrected_events_are_private_and_once(client, shop)


def test_sale_acknowledgements_survive_actor_and_store_checks(client, shop):
    headers, store, _, sale = shop
    actor = request(client, headers, "me")["user"]["id"]
    headers = {**headers, "X-Checkout-Actor": actor}
    inv = checkout(client, headers, sale)
    key = "sale-test-0001"
    for ack in (inv, checkout(client, headers, sale)):
        assert ack["actor_id"] == actor and ack["store_id"] == store["id"]
        assert ack["tenant_id"] == store["tenant_id"] and ack["idempotency_key"] == key
        assert ack["id"] == inv["id"]
    denied = client.post(
        "/api/v1/pos/checkout",
        json=sale,
        headers={**headers, "X-Checkout-Actor": "another", "Idempotency-Key": key},
    )
    assert denied.status_code == 403
