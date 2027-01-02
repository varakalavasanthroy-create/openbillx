"""Fault-boundary checks. No connection to live processors."""

import sqlite3
import time
from pathlib import Path

import pytest
from conftest import register
from test_engagement import consent, link, person, request, setup, tick
from test_workflows import checkout


def test_receipt_lifecycle_with_lost_ack_and_withdrawal(client, shop, tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "integrations"))
    from provider_trials.privacy import PolicyReceipts

    merchant, store, _, draft = shop
    consumer = register(client, "privacy@example.test", None)
    customer = person(client, merchant)
    setup(customer, client, merchant)
    link(client, merchant, customer, consumer)
    grant = consent(client, merchant, customer, True, "receipt_delivery")
    sale = {**draft, "customer_id": customer}
    bill = checkout(client, merchant, sale)
    retry = checkout(client, merchant, sale)
    assert retry["replayed"] and retry["id"] == bill["id"] and not retry["receipt_token"]
    assert request(client, consumer, "rewards")[0]["balance"] > 0
    token = bill["receipt_token"]
    qr = client.get("/api/v1/receipts/" + token + "/qr")
    assert qr.is_success and qr.content.startswith(b"\x89PNG")
    saved = request(client, consumer, "wallet/claim", {"token": token}, 201)
    assert request(client, consumer, "wallet/claim", {"token": token}, 201)["id"] == saved["id"]
    assert request(client, merchant, "wallet") == []
    request(client, merchant, "engagement/receipts/" + bill["id"] + "?channel=whatsapp", {})
    withdrawal = consent(client, merchant, customer, False, "receipt_delivery")
    now = int(time.time()) + 5
    sent = []
    assert tick(now, sent.append) and not sent

    class Processor:
        def __init__(self):
            self.attempts = []

        def withdraw(self, **payload):
            self.attempts.append(payload)
            if len(self.attempts) == 1:
                raise TimeoutError
            return payload["key"]

    processor = Processor()
    database = tmp_path / "receipts.sqlite"
    processors = {"shop_mailer": processor}
    scope = grant["tenant_id"]
    ledger = PolicyReceipts(database, scope, processors)
    args = dict(channel="whatsapp", notice=b"Delivery only", observed_at=now)
    assert ledger.record(grant, **args) == "recorded"
    assert ledger.record(withdrawal, **args) == "recorded"
    assert ledger.record(withdrawal, **args) == "duplicate"
    with pytest.raises(ValueError):
        ledger.record(withdrawal, **{**args, "notice": b"Other terms"})
    with pytest.raises(PermissionError):
        ledger.record({**grant, "tenant_id": "other"}, **args)
    with pytest.raises(sqlite3.IntegrityError):
        ledger.db.execute("DELETE FROM notices")
    ledger.db.rollback()
    assert ledger.propagate(now) == {"pending": 1}
    ledger.db.close()
    with pytest.raises(PermissionError):
        PolicyReceipts(database, "other", processors)
    restarted = PolicyReceipts(database, scope, processors)
    assert restarted.propagate(now + 29) == {"pending": 1}
    assert restarted.propagate(now + 30) == {"confirmed": 1}
    assert processor.attempts[0] == processor.attempts[1]
    assert token not in str(processor.attempts) and customer not in str(processor.attempts)
    restarted.db.close()
    headers = {**merchant, "Idempotency-Key": "refund-after-network-loss"}
    refund = "invoices/" + bill["id"] + "/refund"
    for _ in range(2):
        request(client, headers, refund, {"reason": "Customer return", "restock": True})
    assert request(client, merchant, "products?store_id=" + store["id"])[0]["stock"] == "10.000"
    assert request(client, merchant, "reports/summary")["net_sales_including_tax_minor"] == 0
    assert request(client, merchant, "accounting/trial-balance")["balanced"]
    assert request(client, consumer, "rewards")[0]["balance"] == 0
    export = request(client, consumer, "privacy/export")
    assert export["receipts"][0]["id"] == saved["id"] and token not in str(export)
    headers = {**consumer, "Idempotency-Key": "account-removal-review"}
    case = request(client, headers, "privacy-requests?kind=delete", {})
    assert request(client, headers, "privacy-requests?kind=delete", {})["id"] == case["id"]
    assert case["status"] == "review_pending"
    assert not request(client, merchant, "privacy-requests")


def test_unconfirmed_processor_ack_enters_dead_letter(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "integrations"))
    from provider_trials.privacy import PolicyReceipts

    class BadAck:
        def withdraw(self, **payload):
            return "unrelated-ack"

    ledger = PolicyReceipts(tmp_path / "notice.sqlite", "store", {"email": BadAck()})
    event = dict(
        id="withdraw",
        tenant_id="store",
        customer_id="customer",
        purpose="marketing",
        granted=False,
        policy_version="approved-v2",
    )
    ledger.record(event, channel="email", notice=b"test", observed_at=100)
    assert ledger.propagate(100) == {"pending": 1}
    assert ledger.propagate(130) == {"pending": 1}
    assert ledger.propagate(250) == {"dead_letter": 1}
    assert ledger.propagate(5000) == {"dead_letter": 1}
    ledger.db.close()


@pytest.mark.parametrize("provider", ["cashfree", "razorpay"])
def test_gateway_order_deadline_key_rotation_and_duplicate_capture(tmp_path, monkeypatch, provider):
    import base64
    import hmac
    import json
    import secrets

    from grove.payment_providers import Intent

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "integrations"))
    from provider_trials.callbacks import CallbackJournal, VerificationKey, settlement_rows
    from provider_trials.settlement import Reconciliation

    path = tmp_path / "money.sqlite"
    store = Reconciliation(path)
    journal = CallbackJournal(store, "merchant")
    now = 1800000000
    current = VerificationKey(secrets.token_bytes(32), now - 5, now + 900)
    retiring = VerificationKey(secrets.token_bytes(32), now - 10, now + 2)
    order = Intent("test_sale_01", 12345)
    journal.expect(provider, order, order.reference, now + 600)

    def send(ref, tx, key, at=now, mutate=False, amount=12345):
        payment = dict(id=tx, amount=amount, order_id=ref, status="captured", currency="INR")
        if provider == "razorpay":
            body = json.dumps(
                dict(
                    event="payment.captured",
                    created_at=at,
                    payload={"payment": {"entity": payment}},
                )
            ).encode()
            headers = {"x-razorpay-signature": hmac.digest(key.secret, body, "sha256").hex()}
        else:
            data = dict(
                order={"order_id": ref},
                payment=dict(
                    cf_payment_id=tx,
                    payment_status="SUCCESS",
                    payment_currency="INR",
                    payment_amount=f"{amount // 100}.{amount % 100:02}",
                ),
            )
            body = json.dumps(dict(type="PAYMENT_SUCCESS_WEBHOOK", data=data)).encode()
            stamp = str(at * 1000)
            signature = hmac.digest(key.secret, stamp.encode() + body, "sha256")
            headers = {
                "x-webhook-signature": base64.b64encode(signature).decode(),
                "x-webhook-timestamp": stamp,
            }
        return journal.receive(
            provider, ref, body + (b" " if mutate else b""), headers, (current, retiring), at
        )

    ref = order.reference
    with pytest.raises(PermissionError):
        send(ref, "tx1", retiring, at=now + 2)
    with pytest.raises(PermissionError):
        send(ref, "tx1", current, mutate=True)
    with pytest.raises(PermissionError):
        send(ref, "tx1", current, amount=12344)
    assert send(ref, "tx1", retiring) == "pending_reconciliation"
    assert not journal.cancel(provider, ref)
    store.db.close()
    store = Reconciliation(path)
    with pytest.raises(PermissionError):
        CallbackJournal(store, "wrong")
    journal = CallbackJournal(store, "merchant")
    assert send(ref, "tx1", current) == "duplicate"
    assert send(ref, "tx1", current, now + 1) == "duplicate"
    assert send(ref, "tx2", current) == "dead_letter"
    for reason in ("cancelled", "expired", "collision"):
        ref = "order_" + reason
        journal.expect(provider, Intent(ref, 12345), ref, now if reason == "expired" else now + 60)
        if reason == "cancelled":
            assert journal.cancel(provider, ref)
        assert send(ref, "tx1" if reason == "collision" else reason, current) == "dead_letter"
    assert store.db.execute("SELECT SUM(amount) FROM payments").fetchone() == (12345,)
    report = "order_reference,transaction,amount_minor,currency\ntest_sale_01,tx1,12345,INR\n"
    assert settlement_rows(provider, report)[0].amount_minor == 12345
    for bad in (
        report.replace("INR", "USD"),
        report + report.splitlines()[1],
        report.replace("12345", "123.45"),
        report.replace("12345", "-5"),
    ):
        with pytest.raises(ValueError):
            settlement_rows(provider, bad)
    store.db.close()
