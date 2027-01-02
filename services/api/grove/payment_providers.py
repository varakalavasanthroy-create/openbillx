"""Offline payment contracts. A validated event is evidence for reconciliation only."""

import base64
import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

import httpx


@dataclass(frozen=True)
class Intent:
    reference: str
    amount_minor: int

    def __post_init__(self):
        if (
            not re.fullmatch("[A-Za-z0-9_-]{8,40}", self.reference)
            or type(self.amount_minor) is not int
            or not 0 < self.amount_minor <= 100_000_000
        ):
            raise ValueError("Invalid payment reference or amount")


@dataclass(frozen=True)
class Candidate:
    provider: str
    reference: str
    transaction: str
    amount_minor: int


class PaymentProvider(Protocol):
    def create(self, order: Intent) -> str: ...
    def verify(
        self, order: Intent, external_id: str, raw: bytes, headers: dict[str, str], now: int
    ) -> Candidate: ...


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Ambiguous payment fields")
    return obj


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", value):
        raise ValueError("Invalid external reference")
    return value


class OfflineGateway:
    name = ""

    def __init__(self, transport: httpx.MockTransport, webhook_key: bytes):
        if not isinstance(transport, httpx.MockTransport) or len(webhook_key) < 32:
            raise ValueError("Supply a test transport and a dedicated test webhook key")
        self.transport = transport
        self.key = webhook_key

    def post(self, order: Intent, path: str, payload: dict) -> dict:
        with httpx.Client(
            transport=self.transport, trust_env=False, follow_redirects=False, timeout=5
        ) as client:
            response = client.post(
                "https://sandbox.invalid" + path,
                json=payload,
                headers={"x-idempotency-key": order.reference},
            )
        response.raise_for_status()
        return self.decode(response.content)

    @staticmethod
    def decode(raw: bytes) -> dict:
        if not 0 < len(raw) <= 65536:
            raise ValueError("Invalid payment envelope")
        try:
            body = json.loads(raw, object_pairs_hook=unique, parse_float=Decimal)
        except (RecursionError, UnicodeError) as exc:
            raise ValueError("Invalid payment envelope") from exc
        if not isinstance(body, dict):
            raise ValueError("Invalid payment envelope")
        return body

    def check(self, raw: bytes, supplied: str, prefix: bytes = b""):
        if len(raw) > 65536:
            raise ValueError("Oversized event")
        mac = hmac.digest(self.key, prefix + raw, hashlib.sha256)
        expected = base64.b64encode(mac) if prefix else mac.hex().encode()
        if not hmac.compare_digest(expected, supplied.encode()):
            raise ValueError("Invalid payment signature")


class RazorpayOrders(OfflineGateway):
    name = "razorpay"

    def create(self, order: Intent) -> str:
        result = self.post(
            order,
            "/v1/orders",
            {"amount": order.amount_minor, "currency": "INR", "receipt": order.reference},
        )
        if (
            result.get("receipt") != order.reference
            or result.get("currency") != "INR"
            or type(result.get("amount")) is not int
            or result["amount"] != order.amount_minor
        ):
            raise ValueError("Order response mismatch")
        return identifier(result.get("id"))

    def verify(
        self, order: Intent, external_id: str, raw: bytes, headers: dict[str, str], now: int
    ) -> Candidate:
        self.check(raw, headers.get("x-razorpay-signature", ""))
        body = self.decode(raw)
        try:
            entity = body["payload"]["payment"]["entity"]
            if (
                body["event"] != "payment.captured"
                or type(body["created_at"]) is not int
                or abs(now - body["created_at"]) > 300
                or entity["status"] != "captured"
                or entity["order_id"] != identifier(external_id)
                or entity["currency"] != "INR"
                or type(entity["amount"]) is not int
                or entity["amount"] != order.amount_minor
            ):
                raise ValueError("Capture did not match the order")
            return Candidate(
                self.name, order.reference, identifier(entity["id"]), order.amount_minor
            )
        except (TypeError, KeyError) as exc:
            raise ValueError("Incomplete capture") from exc


class CashfreeOrders(OfflineGateway):
    name = "cashfree"

    @staticmethod
    def amount(value):
        if (
            isinstance(value, bool)
            or not isinstance(value, (Decimal, int, str))
            or not re.fullmatch(r"\d{1,7}(?:\.\d{1,2})?", str(value))
        ):
            raise ValueError("Invalid payment amount")
        return int(Decimal(value) * 100)

    def create(self, order: Intent) -> str:
        result = self.post(
            order,
            "/pg/orders",
            {
                "order_id": order.reference,
                "order_amount": format(Decimal(order.amount_minor) / 100, ".2f"),
                "order_currency": "INR",
            },
        )
        if (
            result.get("order_id") != order.reference
            or result.get("order_currency") != "INR"
            or self.amount(result.get("order_amount")) != order.amount_minor
        ):
            raise ValueError("Order response mismatch")
        return order.reference

    def verify(
        self, order: Intent, external_id: str, raw: bytes, headers: dict[str, str], now: int
    ) -> Candidate:
        timestamp = headers.get("x-webhook-timestamp", "")
        if not re.fullmatch("[0-9]{13}", timestamp) or abs(now * 1000 - int(timestamp)) > 300000:
            raise ValueError("Expired payment event")
        self.check(raw, headers.get("x-webhook-signature", ""), timestamp.encode())
        body = self.decode(raw)
        try:
            payment = body["data"]["payment"]
            if (
                body["type"] != "PAYMENT_SUCCESS_WEBHOOK"
                or body["data"]["order"]["order_id"] != external_id
                or external_id != order.reference
                or payment["payment_status"] != "SUCCESS"
                or payment["payment_currency"] != "INR"
                or self.amount(payment["payment_amount"]) != order.amount_minor
            ):
                raise ValueError("Payment did not match the order")
            transaction = payment["cf_payment_id"]
            if type(transaction) is int and transaction > 0:
                transaction = str(transaction)
            return Candidate(
                self.name, order.reference, identifier(transaction), order.amount_minor
            )
        except (TypeError, KeyError) as exc:
            raise ValueError("Incomplete payment") from exc


class UpiCollect(OfflineGateway):
    """Synthetic bank contract only. No assumption of eligibility for Collect."""

    name = "upi_collect"

    def create(self, order: Intent) -> str:
        result = self.post(
            order, "/synthetic/collect", {"reference": order.reference, "paise": order.amount_minor}
        )
        if result.get("reference") != order.reference or result.get("state") != "pending":
            raise ValueError("Unconfirmed collect request")
        return identifier(result.get("collect_id"))

    def verify(
        self, order: Intent, external_id: str, raw: bytes, headers: dict[str, str], now: int
    ) -> Candidate:
        self.check(raw, headers.get("x-synthetic-signature", ""))
        data = self.decode(raw)
        if (
            data.get("reference") != order.reference
            or data.get("collect_id") != identifier(external_id)
            or type(data.get("paise")) is not int
            or data["paise"] != order.amount_minor
            or data.get("status") != "confirmed"
            or type(data.get("timestamp")) is not int
            or abs(data["timestamp"] - now) > 300
        ):
            raise ValueError("Unconfirmed bank response")
        return Candidate(
            self.name, order.reference, identifier(data.get("bank_ref")), order.amount_minor
        )
