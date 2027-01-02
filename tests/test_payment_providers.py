import base64
import hmac
import json
import secrets

import httpx
import pytest
from grove.payment_providers import CashfreeOrders, Intent, RazorpayOrders, UpiCollect


@pytest.mark.parametrize("gateway", [RazorpayOrders, CashfreeOrders, UpiCollect])
def test_confirm_only_matching_signed_payment_candidate(gateway):
    now = 1800000000
    key = secrets.token_bytes(32)
    order = Intent("sale_10023", 10807)
    reference = order.reference

    def mock(request):
        assert request.headers["x-idempotency-key"] == reference
        assert request.url.host == "sandbox.invalid"
        data = json.loads(request.content)
        if request.url.path == "/v1/orders":
            assert data["amount"] == 10807
            result = {**data, "id": "order_a"}
        elif request.url.path == "/pg/orders":
            assert data["order_amount"] == "108.07"
            result = data
        else:
            assert request.url.path == "/synthetic/collect"
            result = {"collect_id": "request_b", "reference": reference, "state": "pending"}
        return httpx.Response(200, json=result)

    client = gateway(httpx.MockTransport(mock), key)
    external = client.create(order)
    if gateway == RazorpayOrders:
        body = {
            "event": "payment.captured",
            "created_at": now,
            "payload": {
                "payment": {
                    "entity": {
                        "status": "captured",
                        "order_id": external,
                        "currency": "INR",
                        "amount": 10807,
                        "id": "100",
                    }
                }
            },
        }
    elif gateway == CashfreeOrders:
        body = {
            "type": "PAYMENT_SUCCESS_WEBHOOK",
            "data": {
                "order": {"order_id": external},
                "payment": {
                    "payment_status": "SUCCESS",
                    "payment_currency": "INR",
                    "payment_amount": "108.07",
                    "cf_payment_id": 100,
                },
            },
        }
    else:
        body = {
            "reference": reference,
            "collect_id": external,
            "status": "confirmed",
            "timestamp": now,
            "bank_ref": "100",
            "paise": 10807,
        }
    raw = json.dumps(body).encode()
    if gateway == CashfreeOrders:
        timestamp = str(now * 1000)
        signed = base64.b64encode(hmac.digest(key, timestamp.encode() + raw, "sha256")).decode()
        headers = {"x-webhook-timestamp": timestamp, "x-webhook-signature": signed}
    else:
        header = "x-razorpay-signature" if gateway == RazorpayOrders else "x-synthetic-signature"
        headers = {header: hmac.digest(key, raw, "sha256").hex()}
    candidate = client.verify(order, external, raw, headers, now)
    assert candidate.amount_minor == 10807 and candidate.transaction == "100"
    assert candidate == client.verify(order, external, raw, headers, now)
    for args in [
        (order, external, raw + b" ", headers, now),
        (order, external, raw, headers, now + 301),
        (order, "other", raw, headers, now),
        (Intent(reference, 10808), external, raw, headers, now),
    ]:
        with pytest.raises(ValueError):
            client.verify(*args)
    with pytest.raises(ValueError):
        gateway(None, key)
