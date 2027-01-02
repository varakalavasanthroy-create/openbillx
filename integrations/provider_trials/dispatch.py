"""Bind an operator-approved send to a fresh receipt, contact and consent snapshot."""

import hashlib
import hmac
import json
import sqlite3
from dataclasses import dataclass, field
from typing import Protocol

from grove.messaging import ReceiptMessenger, destination, receipt_url
from grove.payment_providers import identifier


@dataclass(frozen=True)
class Recipient:
    tenant: str
    invoice: str
    buyer: str
    consent: str
    phone: str = field(repr=False)
    token: str = field(repr=False)
    expires_at: int
    receipt_opt_in: bool
    active: bool


class Source(Protocol):
    def lookup(self, tenant: str, invoice: str) -> Recipient: ...


class BoundDelivery:
    """No retry after uncertain acceptance. Resolve lost responses via status reconciliation."""

    def __init__(self, path, tenant: str, key: bytes, source: Source):
        if not isinstance(key, bytes) or len(key) < 32:
            raise ValueError("Supply a protected binding key")
        self.tenant = identifier(tenant)
        self.source = source
        self.key = key
        self.db = sqlite3.connect(path, timeout=5)
        self.db.execute("""CREATE TABLE IF NOT EXISTS sends(
          tenant TEXT, invoice TEXT, binding TEXT, deadline INTEGER, state TEXT, response TEXT,
          PRIMARY KEY(tenant,invoice))""")

    def _current(self, invoice, now):
        r = self.source.lookup(self.tenant, identifier(invoice))
        if (
            r.tenant != self.tenant
            or r.invoice != invoice
            or not r.buyer
            or not r.consent
            or r.receipt_opt_in is not True
            or r.active is not True
            or r.expires_at <= now
        ):
            raise PermissionError("Review receipt delivery authorization")
        payload = json.dumps(
            [
                r.tenant,
                r.invoice,
                r.buyer,
                r.consent,
                destination(r.phone),
                receipt_url(r.token),
                r.expires_at,
            ],
            separators=(",", ":"),
        ).encode()
        return r, hmac.digest(self.key, payload, hashlib.sha256).hex()

    def approve(self, invoice, now):
        recipient, tag = self._current(invoice, now)
        with self.db:
            self.db.execute(
                "INSERT INTO sends VALUES(?,?,?,?,'approved',NULL)",
                (self.tenant, invoice, tag, min(now + 300, recipient.expires_at)),
            )

    def send(self, invoice, messenger: ReceiptMessenger, now):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute(
                "SELECT binding,deadline,state FROM sends WHERE tenant=? AND invoice=?",
                (self.tenant, invoice),
            ).fetchone()
            if not row or row[1] <= now or row[2] != "approved":
                raise PermissionError("Expired, unapproved or already attempted")
            try:
                recipient, binding = self._current(invoice, now)
                valid = hmac.compare_digest(binding, row[0])
            except PermissionError:
                valid = False
            self.db.execute(
                "UPDATE sends SET state=? WHERE tenant=? AND invoice=?",
                ("review" if valid else "suppressed", self.tenant, invoice),
            )
        if not valid:
            raise PermissionError("Recipient or consent changed")
        response = messenger.send(destination(recipient.phone), recipient.token, consent=True)
        if not isinstance(response, str) or not 1 <= len(response) <= 256:
            raise ValueError("Unconfirmed acceptance")
        with self.db:
            self.db.execute(
                "UPDATE sends SET state='accepted',response=? WHERE tenant=? AND invoice=?",
                (response, self.tenant, invoice),
            )
        return response
