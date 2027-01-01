"""Isolated closed-loop accounting rehearsal. No production database or HTTP endpoint."""

import sqlite3
from dataclasses import dataclass
from threading import Lock

from grove.domain import entry


@dataclass(frozen=True)
class Posting:
    journal_id: int
    debit: str
    credit: str
    amount_minor: int

    def lines(self):
        return [
            entry(self.debit, debit=self.amount_minor),
            entry(self.credit, credit=self.amount_minor),
        ]


class SyntheticCreditBook:
    """Separate merchant books in one disposable in-memory accounting exercise."""

    def __init__(self, cap_minor: int):
        if type(cap_minor) is not int or cap_minor <= 0:
            raise ValueError("Set a positive rehearsal cap in paise")
        self.cap = cap_minor
        self.lock = Lock()
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.executescript("""
          CREATE TABLE events (
              id INTEGER PRIMARY KEY, merchant TEXT NOT NULL, customer TEXT NOT NULL,
              sale TEXT NOT NULL, reference TEXT NOT NULL, request TEXT NOT NULL,
              kind TEXT NOT NULL CHECK(kind IN ('issue','apply')),
              amount INTEGER NOT NULL CHECK(amount>0),
              UNIQUE(merchant, request), UNIQUE(merchant,kind,reference)
          );
          CREATE UNIQUE INDEX one_origination ON events(merchant,sale) WHERE kind='issue';
          CREATE TRIGGER preserve_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'immutable'); END;
          CREATE TRIGGER preserve_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'immutable'); END;
        """)

    def close(self):
        self.db.close()

    def balance(self, merchant: str, customer: str) -> int:
        with self.lock:
            return self._balance(merchant, customer)

    def _balance(self, merchant, customer):
        return self.db.execute(
            """SELECT coalesce(sum(CASE kind WHEN 'issue' THEN amount ELSE -amount END),0)
                      FROM events WHERE merchant=? AND customer=?""",
            (merchant, customer),
        ).fetchone()[0]

    def record(
        self,
        merchant: str,
        customer: str,
        sale: str,
        reference: str,
        request: str,
        kind: str,
        amount_minor: int,
        *,
        reviewed: bool,
    ) -> Posting:
        if (
            reviewed is not True
            or type(amount_minor) is not int
            or not 0 < amount_minor <= self.cap
            or kind not in ("issue", "apply")
            or not all(
                isinstance(key, str)
                and 0 < len(key) <= 60
                and key.strip() == key
                and key.isprintable()
                for key in (merchant, customer, sale, reference, request)
            )
        ):
            raise ValueError("Review the simulated posting and cap")
        debit, credit = (
            ("cash", "gift_liability") if kind == "issue" else ("gift_liability", "receivables")
        )
        with self.lock, self.db:
            prior = self.db.execute(
                """SELECT id,customer,sale,reference,kind,amount FROM events
                WHERE merchant=? AND request=?""",
                (merchant, request),
            ).fetchone()
            if prior:
                if prior[1:] != (customer, sale, reference, kind, amount_minor):
                    raise ValueError("Conflicting replay")
                return Posting(prior[0], debit, credit, amount_minor)
            if kind == "issue":
                if self._balance(merchant, customer) + amount_minor > self.cap:
                    raise ValueError("Customer cap exceeded")
            else:
                available = self.db.execute(
                    """SELECT coalesce(sum(CASE kind WHEN 'issue' THEN amount ELSE -amount END),0)
                          FROM events WHERE merchant=? AND customer=? AND sale=?""",
                    (merchant, customer, sale),
                ).fetchone()[0]
                if amount_minor > available:
                    raise ValueError("Insufficient credit for this merchant and buyer")
            try:
                row = self.db.execute(
                    """INSERT INTO events(merchant,customer,sale,reference,request,kind,amount)
                         VALUES(?,?,?,?,?,?,?) RETURNING id""",
                    (merchant, customer, sale, reference, request, kind, amount_minor),
                ).fetchone()
            except sqlite3.IntegrityError as exc:
                raise ValueError("Already recorded") from exc
            return Posting(row[0], debit, credit, amount_minor)


if __name__ == "__main__":
    book = SyntheticCreditBook(5000)
    try:
        for activity, amount in [("issue", 5000), ("apply", 1234)]:
            print(
                book.record(
                    "shop", "buyer", "credit-1", activity, activity, activity, amount, reviewed=True
                ).lines()
            )
        print("Remaining liability in paise", book.balance("shop", "buyer"))
    finally:
        book.close()
