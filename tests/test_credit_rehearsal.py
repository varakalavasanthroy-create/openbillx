import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest


def test_simulated_credit_liability_replay_and_simultaneous_spend(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from gift_credit_rehearsal import SyntheticCreditBook

    book = SyntheticCreditBook(5000)

    def apply(key):
        try:
            return book.record("merchant", "buyer", "sale", key, key, "apply", 3500, reviewed=True)
        except ValueError:
            return None

    try:
        issue = ("merchant", "buyer", "sale", "payment", "issue", "issue", 5000)
        with pytest.raises(ValueError):
            book.record(*issue, reviewed=False)
        original = book.record(*issue, reviewed=True)
        assert original == book.record(*issue, reviewed=True)
        assert original.credit == "gift_liability"
        with pytest.raises(ValueError):
            book.record(*issue[:-1], 4999, reviewed=True)
        with pytest.raises(ValueError):
            book.record(
                "merchant", "buyer", "sale2", "receipt", "second", "issue", 1, reviewed=True
            )
        for shop, buyer in [("other", "buyer"), ("merchant", "other")]:
            with pytest.raises(ValueError):
                book.record(shop, buyer, "sale", "bill", "1", "apply", 100, reviewed=True)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(apply, ["one", "two"]))
        (paid,) = [r for r in results if r]
        assert paid.debit == "gift_liability" and paid.credit == "receivables"
        assert book.balance("merchant", "buyer") == 1500
        for event in (original, paid):
            assert sum(row["debit_minor"] - row["credit_minor"] for row in event.lines()) == 0
        with pytest.raises(sqlite3.IntegrityError):
            book.db.execute("DELETE FROM events")
    finally:
        book.close()
