"""Merchant-owned UPI intent and durable review ledger. No bank calls or GL writes."""

import io
import re
import sqlite3
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import quote, urlencode

import segno
from grove.payment_providers import Candidate, Intent, identifier


@dataclass(frozen=True)
class Merchant:
    vpa: str
    name: str

    def __post_init__(self):
        if (
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,63}@[A-Za-z][A-Za-z0-9]{1,31}", self.vpa)
            or not 1 <= len(self.name) <= 64
            or not self.name.isprintable()
            or not self.name.strip()
            or self.name != self.name.strip()
        ):
            raise ValueError("Review the merchant VPA and payee name")

    def intent(self, order: Intent, *, approved: bool) -> str:
        if approved is not True:
            raise PermissionError("Verify the merchant's own payee address before use")
        rupees, paise = divmod(order.amount_minor, 100)
        return "upi://pay?" + urlencode(
            dict(
                pa=self.vpa, pn=self.name, tr=order.reference, am=f"{rupees}.{paise:02d}", cu="INR"
            ),
            quote_via=quote,
        )

    def qr(self, order: Intent, *, approved: bool) -> bytes:
        stream = io.BytesIO()
        segno.make_qr(self.intent(order, approved=approved), error="m").save(
            stream, kind="png", scale=6, border=4
        )
        return stream.getvalue()


class SettlementProvider(Protocol):
    def status(self, provider_reference: str) -> Candidate: ...
    def refund(self, transaction: str, amount_minor: int, key: str) -> str: ...
    def reconcile(self, settlement_id: str) -> list[Candidate]: ...


class Reconciliation:
    """One database per authorized merchant. Candidates come from signature checks."""

    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=5)
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS payments(
            provider TEXT, ref TEXT, bank_id TEXT, amount INTEGER CHECK(amount>0),
            PRIMARY KEY(provider,ref), UNIQUE(provider,bank_id));
          CREATE TABLE IF NOT EXISTS refunds(
            provider TEXT, bank_id TEXT, request TEXT, amount INTEGER CHECK(amount>0),
            result TEXT, PRIMARY KEY(provider,request));
        """)

    def record(self, provider: str, order: Intent, event: Candidate) -> str:
        if (
            identifier(event.provider) != identifier(provider)
            or event.reference != order.reference
            or type(event.amount_minor) is not int
            or order.amount_minor != event.amount_minor
        ):
            raise ValueError("Payment mismatch needs review")
        values = (provider, event.reference, identifier(event.transaction), event.amount_minor)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            prior = self.db.execute(
                "SELECT * FROM payments WHERE provider=? AND (ref=? OR bank_id=?)", values[:3]
            ).fetchall()
            if prior:
                if prior != [values]:
                    raise ValueError("A transaction was already attributed differently")
                return "duplicate"
            self.db.execute("INSERT INTO payments VALUES(?,?,?,?)", values)
        return "pending_reconciliation"

    def compare(self, gateway: SettlementProvider, provider: str, batch: str):
        rows = gateway.reconcile(identifier(batch))
        external = {}
        for row in rows:
            if (
                row.provider != provider
                or row.transaction in external
                or type(row.amount_minor) is not int
                or row.amount_minor <= 0
            ):
                raise ValueError("Ambiguous provider batch")
            external[identifier(row.transaction)] = (identifier(row.reference), row.amount_minor)
        internal = {
            tx: (ref, amount)
            for tx, ref, amount in self.db.execute(
                "SELECT bank_id,ref,amount FROM payments WHERE provider=?", (identifier(provider),)
            )
        }
        return dict(
            missing=len(internal.keys() - external.keys()),
            unmatched=len(external.keys() - internal.keys()),
            mismatched=sum(internal[k] != external[k] for k in internal.keys() & external.keys()),
        )

    def reserve_refund(
        self, gateway: SettlementProvider, provider: str, transaction: str, amount: int, key: str
    ):
        if type(amount) is not int or amount <= 0:
            raise ValueError("Positive integer paise required")
        ident = (identifier(provider), identifier(transaction))
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            prior = self.db.execute(
                "SELECT bank_id,amount,result FROM refunds WHERE provider=? AND request=?",
                (provider, identifier(key)),
            ).fetchone()
            if prior:
                if prior[:2] != (transaction, amount):
                    raise ValueError("Changed refund request")
                return prior[2] or "review_required"
            paid = self.db.execute(
                "SELECT amount FROM payments WHERE provider=? AND bank_id=?", ident
            ).fetchone()
            used = self.db.execute(
                "SELECT COALESCE(SUM(amount),0) FROM refunds WHERE provider=? AND bank_id=?", ident
            ).fetchone()[0]
            if not paid or amount > paid[0] - used:
                raise ValueError("Unconfirmed or excessive refund")
            self.db.execute("INSERT INTO refunds VALUES(?,?,?,?,NULL)", (*ident, key, amount))
        # A lost response leaves the full reservation pending manual reconciliation.
        result = identifier(gateway.refund(transaction, amount, key))
        with self.db:
            self.db.execute(
                "UPDATE refunds SET result=? WHERE provider=? AND request=?",
                (result, provider, key),
            )
        return result
