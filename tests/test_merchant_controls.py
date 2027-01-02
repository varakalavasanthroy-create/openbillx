import secrets
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest


@pytest.fixture(autouse=True)
def paths(monkeypatch):
    for directory in ("scripts", "integrations"):
        monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / directory))


def test_first_conversion_limits_and_refund_reversal(tmp_path):
    from gift_credit_rehearsal import Referrals

    book = Referrals(tmp_path / "credits", "shop", "spring", cap=1, reward_minor=500)
    sponsor = dict(merchant="shop", id="s", device_tag="d", verified_contact_tag="e")
    buyer = dict(merchant="shop", id="b", device_tag="f", verified_contact_tag="g")
    bill = dict(merchant="shop", buyer="b", id="sale", state="settled", net_minor=500)

    def apply(person, invoice=bill):
        return book.authorize(sponsor, person, invoice, first_settled_sale=True, reviewed=True)

    for attr in ("id", "device_tag", "verified_contact_tag"):
        with pytest.raises(PermissionError):
            apply({**buyer, attr: sponsor[attr]})
    with pytest.raises(PermissionError):
        apply(buyer, {**bill, "merchant": "other"})
    assert apply(buyer) == "authorized" and apply(buyer) == "duplicate"
    assert book.earned("s") == 500
    with pytest.raises(ValueError):
        apply({**buyer, "id": "x"}, {**bill, "id": "second", "buyer": "x"})
    assert book.reverse({**bill, "state": "refunded"})
    assert book.earned("s") == 0
    with pytest.raises(ValueError):
        apply(buyer)
    book.db.close()


def test_pharmacy_authorization_restaurant_consent_and_service_dates(tmp_path):
    from provider_trials.order_controls import Fulfillment, restaurant_split, service_dates

    ledger = Fulfillment(tmp_path / "orders", "store")
    today = date(2028, 1, 31)
    permit = dict(shop="store", id="opaque", sku="sku", authorized=True, valid_through=today)
    lot = dict(shop="store", id="lot", sku="sku", quarantined=False, expires=date(2028, 2, 1))
    for change in ({"shop": "other"}, {"quarantined": True}, {"expires": today}, {"sku": "wrong"}):
        with pytest.raises(PermissionError):
            ledger.dispense(permit, lot | change, "sale", today=today, pharmacist=True)
    assert ledger.dispense(permit, lot, "sale", today=today, pharmacist=True) == "reserved"
    with pytest.raises(ValueError):
        ledger.dispense(permit, lot, "another", today=today, pharmacist=True)
    credit = dict(shop="store", posted=True, original="old", id="credit", total=250)
    replacement = dict(shop="store", issued=True, id="next", total=200)
    assert ledger.exchange(credit, replacement) == -50
    with pytest.raises(ValueError):
        ledger.exchange(credit, replacement | {"total": 300})
    ledger.db.close()
    with pytest.raises(PermissionError):
        restaurant_split(105, 3, service_bps=1000, approved=True)
    assert restaurant_split(105, 3, service_bps=1000, approved=True, accepted=True) == {
        "charge_minor": 11,
        "seats_minor": [39, 39, 38],
    }
    assert [x.day for x in service_dates(today, 3)] == [31, 29, 31]


def test_bound_receipt_authorization_suppression_and_uncertain_send(tmp_path, monkeypatch):
    from provider_trials.dispatch import BoundDelivery, Recipient

    monkeypatch.setenv("PUBLIC_WEB_URL", "https://shop.example.test")
    source = Mock()
    messenger = Mock()
    for i, change in enumerate(
        [
            {"phone": "+919876543211"},
            {"token": "x" * 32},
            {"buyer": "other"},
            {"tenant": "other"},
            {"receipt_opt_in": False},
            {"active": False},
            {},
        ]
    ):
        client = BoundDelivery(tmp_path / f"send{i}", "shop", secrets.token_bytes(32), source)
        row = Recipient(
            "shop", "invoice", "buyer", "consent", "+919876543210", "t" * 32, 500, True, True
        )
        source.lookup.return_value = row
        client.approve("invoice", 100)
        source.lookup.return_value = replace(row, **change)
        messenger.send.side_effect = TimeoutError
        with pytest.raises(PermissionError if change else TimeoutError):
            client.send("invoice", messenger, 101)
        source.lookup.return_value = row
        with pytest.raises(PermissionError):
            client.send("invoice", messenger, 102)
        client.db.close()
        assert row.phone.encode() not in (tmp_path / f"send{i}").read_bytes()
    messenger.send.assert_called_once_with("919876543210", "t" * 32, consent=True)


def test_merchant_split_callbacks_lost_ack_and_reversals(tmp_path):
    from provider_trials.settlement import Candidate, Intent, Merchant
    from provider_trials.splits import SplitBook

    book = SplitBook(tmp_path / "split", Merchant("store@upi", "Shop"))
    order = Intent("invoice123", 501)
    with pytest.raises(PermissionError):
        book.links(order, [200, 301], approved=False)
    links = book.links(order, [200, 301], approved=True)
    assert links == book.links(order, [200, 301], approved=True)
    with pytest.raises(ValueError):
        book.links(order, [201, 300], approved=True)
    for index, link in enumerate(links):
        query = parse_qs(urlsplit(link).query)
        assert query["pa"] == ["store@upi"]
        event = Candidate("cashfree", query["tr"][0], str(index), [200, 301][index])
        assert book.capture(event) == "pending_reconciliation"
        assert book.capture(event) == "duplicate"
    assert book.outstanding(order.reference) == 0
    assert book.reverse("cashfree", "1", "rev", 50) == "reversed"
    assert book.reverse("cashfree", "1", "rev", 50) == "duplicate"
    assert book.outstanding(order.reference) == 50
    with pytest.raises(ValueError):
        book.reverse("cashfree", "1", "more", 252)
    book.db.close()
