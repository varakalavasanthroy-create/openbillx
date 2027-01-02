"""Split payment intents within a single merchant account and reconcile reversals."""

import hashlib
import json
import sqlite3

from grove.payment_providers import Candidate, Intent, identifier

from .settlement import Merchant


class SplitBook:
    def __init__(self, path, merchant: Merchant):
        self.merchant = merchant
        self.db = sqlite3.connect(path, timeout=5)
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS payee(id INTEGER PRIMARY KEY, fingerprint TEXT);
          CREATE TABLE IF NOT EXISTS parts(invoice TEXT, seq INTEGER, ref TEXT UNIQUE,
            amount INTEGER, PRIMARY KEY(invoice,seq));
          CREATE TABLE IF NOT EXISTS captured(provider TEXT, bank TEXT, ref TEXT UNIQUE,
            PRIMARY KEY(provider,bank));
          CREATE TABLE IF NOT EXISTS reversed(provider TEXT, bank TEXT, event TEXT,
            amount INTEGER, PRIMARY KEY(provider,event));
        """)
        self.fingerprint = hashlib.sha256(
            json.dumps([merchant.vpa, merchant.name]).encode()
        ).hexdigest()
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO payee VALUES(1,?)", (self.fingerprint,))
            if self.db.execute("SELECT fingerprint FROM payee WHERE id=1").fetchone() != (
                self.fingerprint,
            ):
                raise PermissionError("Merchant account mismatch")

    def links(self, order: Intent, amounts: list[int], *, approved: bool):
        if (
            not 2 <= len(amounts) <= 100
            or any(type(n) is not int or n < 1 for n in amounts)
            or sum(amounts) != order.amount_minor
        ):
            raise ValueError("Split must match the full order")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            rows = self.db.execute(
                "SELECT amount FROM parts WHERE invoice=? ORDER BY seq", (order.reference,)
            ).fetchall()
            if rows and [v for (v,) in rows] != amounts:
                raise ValueError("Cannot change existing split")
            links = []
            for index, n in enumerate(amounts):
                ref = hashlib.sha256(
                    f"{self.fingerprint}:{order.reference}:{index}".encode()
                ).hexdigest()[:32]
                intent = Intent(ref, n)
                if not rows:
                    self.db.execute(
                        "INSERT INTO parts VALUES(?,?,?,?)", (order.reference, index, ref, n)
                    )
                links.append(self.merchant.intent(intent, approved=approved))
            return links

    def capture(self, event: Candidate):
        # Only candidates from a previously authenticated provider verification may enter.
        values = (
            identifier(event.provider),
            identifier(event.transaction),
            identifier(event.reference),
        )
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            part = self.db.execute("SELECT amount FROM parts WHERE ref=?", values[2:]).fetchone()
            if type(event.amount_minor) is not int or part != (event.amount_minor,):
                raise ValueError("Capture does not match split")
            found = self.db.execute(
                "SELECT * FROM captured WHERE (provider=? AND bank=?) OR ref=?", values
            ).fetchall()
            if found:
                if found == [values]:
                    return "duplicate"
                raise ValueError("Capture conflict")
            self.db.execute("INSERT INTO captured VALUES(?,?,?)", values)
            return "pending_reconciliation"

    def reverse(self, provider, bank, event, amount):
        args = (identifier(provider), identifier(bank), identifier(event), amount)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            prior = self.db.execute(
                "SELECT * FROM reversed WHERE provider=? AND event=?", (provider, event)
            ).fetchone()
            if type(amount) is not int or amount <= 0 or (prior and prior != args):
                raise ValueError("Invalid reversal")
            if prior:
                return "duplicate"
            available = self.db.execute(
                """SELECT parts.amount-coalesce(sum(reversed.amount),0)
                FROM captured JOIN parts USING(ref) LEFT JOIN reversed USING(provider,bank)
                WHERE provider=? AND bank=? GROUP BY ref""",
                args[:2],
            ).fetchone()
            if not available or amount > available[0]:
                raise ValueError("Review unmatched or excessive reversal")
            self.db.execute("INSERT INTO reversed VALUES(?,?,?,?)", args)
            return "reversed"

    def outstanding(self, invoice):
        row = self.db.execute(
            """SELECT sum(CASE WHEN bank IS NULL THEN amount ELSE
             (SELECT coalesce(sum(r.amount),0) FROM reversed r WHERE r.provider=c.provider AND r.bank=c.bank)
             END) FROM parts LEFT JOIN captured c USING(ref) WHERE invoice=?""",
            (identifier(invoice),),
        ).fetchone()
        if row[0] is None:
            raise ValueError("Unknown invoice")
        return row[0]
