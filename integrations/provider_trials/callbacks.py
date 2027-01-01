"""Rehearse gateway callbacks and late settlement without moving funds."""

import csv
import hashlib
import io
from dataclasses import dataclass, field

import httpx
from grove.payment_providers import Candidate, CashfreeOrders, Intent, RazorpayOrders, identifier

from .settlement import Reconciliation


@dataclass(frozen=True)
class VerificationKey:
    secret: bytes = field(repr=False)
    valid_from: int
    retire_at: int

    def __post_init__(self):
        if (
            type(self.secret) is not bytes
            or len(self.secret) < 32
            or type(self.valid_from) is not int
            or type(self.retire_at) is not int
            or not 0 <= self.valid_from < self.retire_at
        ):
            raise ValueError("Invalid verification window")


class CallbackJournal:
    """Bound to a single authorized merchant and an existing reconciliation store."""

    def __init__(self, store: Reconciliation, merchant: str):
        self.db = store.db
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS controller(
              singleton INTEGER PRIMARY KEY CHECK(singleton=1), merchant TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS expected(
              provider TEXT, ref TEXT, external TEXT NOT NULL, amount INTEGER NOT NULL,
              deadline INTEGER NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
              PRIMARY KEY(provider, ref), UNIQUE(provider,external));
            CREATE TABLE IF NOT EXISTS callbacks(
              provider TEXT, digest TEXT, ref TEXT NOT NULL, bank_id TEXT NOT NULL,
              received INTEGER NOT NULL, disposition TEXT NOT NULL, PRIMARY KEY(provider,digest));
        """)
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO controller VALUES(1,?)", (identifier(merchant),))
            if self.db.execute("SELECT merchant FROM controller").fetchone() != (merchant,):
                raise PermissionError("Merchant scope mismatch")

    def expect(self, provider: str, order: Intent, external: str, deadline: int):
        if provider not in {"razorpay", "cashfree"} or type(deadline) is not int or deadline < 1:
            raise ValueError("Expected a gateway and a deadline")
        if provider == "cashfree" and external != order.reference:
            raise ValueError("Invalid Cashfree reference")
        with self.db:
            self.db.execute(
                "INSERT INTO expected(provider,ref,external,amount,deadline) VALUES(?,?,?,?,?)",
                (provider, order.reference, identifier(external), order.amount_minor, deadline),
            )

    def cancel(self, provider, reference):
        with self.db:
            changed = self.db.execute(
                "UPDATE expected SET state='cancelled' WHERE provider=? AND ref=? AND state='pending'",
                (identifier(provider), identifier(reference)),
            )
            return changed.rowcount == 1

    def receive(
        self,
        provider: str,
        reference: str,
        raw: bytes,
        headers: dict[str, str],
        keys: tuple[VerificationKey, ...],
        now: int,
    ) -> str:
        if (
            type(now) is not int
            or type(raw) is not bytes
            or not 0 < len(raw) <= 65536
            or not 1 <= len(keys) <= 2
            or not all(isinstance(v, str) for v in headers.values())
        ):
            raise ValueError("Invalid callback envelope")
        scope = (identifier(provider), identifier(reference))
        expected = self.db.execute(
            "SELECT external,amount FROM expected WHERE provider=? AND ref=?", scope
        ).fetchone()
        if expected is None:
            raise PermissionError("Unknown order")
        external, amount = expected
        order = Intent(reference, amount)
        gateway = {"razorpay": RazorpayOrders, "cashfree": CashfreeOrders}[provider]
        for key in keys:
            if key.valid_from <= now < key.retire_at:
                # This path verifies the unmodified body. It never initiates a request.
                verifier = gateway(httpx.MockTransport(lambda _: httpx.Response(403)), key.secret)
                try:
                    candidate = verifier.verify(order, external, raw, headers, now)
                except ValueError:
                    continue
                break
        else:
            raise PermissionError("Unverified or inconsistent payment")
        digest = hashlib.sha256(raw).hexdigest()
        bank_id = candidate.transaction
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.db.execute(
                "SELECT 1 FROM callbacks WHERE provider=? AND digest=?", (provider, digest)
            ).fetchone():
                return "duplicate"
            state, deadline = self.db.execute(
                "SELECT state,deadline FROM expected WHERE provider=? AND ref=?", scope
            ).fetchone()
            prior = self.db.execute(
                "SELECT ref,bank_id,amount FROM payments WHERE provider=? AND (ref=? OR bank_id=?)",
                (*scope, bank_id),
            ).fetchall()
            if prior == [(reference, bank_id, amount)]:
                disposition = "duplicate"
            elif prior or state != "pending" or now >= deadline:
                # Do not replace the first candidate or reopen a cancelled order.
                disposition = "dead_letter"
            else:
                disposition = "pending_reconciliation"
                self.db.execute("INSERT INTO payments VALUES(?,?,?,?)", (*scope, bank_id, amount))
                self.db.execute(
                    "UPDATE expected SET state=? WHERE provider=? AND ref=?", (disposition, *scope)
                )
            self.db.execute(
                "INSERT INTO callbacks VALUES(?,?,?,?,?,?)",
                (provider, digest, reference, bank_id, now, disposition),
            )
        return disposition


def settlement_rows(provider, report: str) -> list[Candidate]:
    """Parse a normalized INR export. No payment or journal mutations."""
    if provider not in {"razorpay", "cashfree"} or len(report) > 2_000_000:
        raise ValueError("Unsupported settlement report")
    rows = csv.reader(io.StringIO(report), strict=True)
    if next(rows, []) != ["order_reference", "transaction", "amount_minor", "currency"]:
        raise ValueError("Unexpected settlement columns")
    transactions = set()
    result = []
    for ref, tx, amount, currency in rows:
        if (
            currency != "INR"
            or not amount.isascii()
            or not amount.isdigit()
            or amount.startswith("0")
            or len(amount) > 9
            or tx in transactions
        ):
            raise ValueError("Ambiguous settlement")
        order = Intent(ref, int(amount))
        transactions.add(identifier(tx))
        result.append(Candidate(provider, order.reference, tx, order.amount_minor))
    if not result:
        raise ValueError("Missing settlement rows")
    return result
