"""Merchant-scoped preflight for supervised fulfillment, never a posting or legal opinion."""

import calendar
import sqlite3
from datetime import date

from grove.payment_providers import identifier


def paise(n):
    if type(n) is not int or not 0 < n <= 10**12:
        raise ValueError("Positive integer paise required")
    return n


def restaurant_split(net_minor, seats, *, service_bps=0, approved=False, accepted=False):
    paise(net_minor)
    if type(seats) is not int or not 1 <= seats <= 200:
        raise ValueError("Invalid number of covers")
    if type(service_bps) is not int or not 0 <= service_bps <= 10000:
        raise ValueError("Invalid charge")
    if service_bps and (approved is not True or accepted is not True):
        raise PermissionError("No automatic service fee")
    charge = (net_minor * service_bps + 5000) // 10000
    each, remainder = divmod(net_minor + charge, seats)
    return dict(charge_minor=charge, seats_minor=[each + int(i < remainder) for i in range(seats)])


def service_dates(anchor: date, count: int):
    if type(count) is not int or not 1 <= count <= 120:
        raise ValueError("Invalid term")
    for offset in range(count):
        year, month = divmod(anchor.year * 12 + anchor.month - 1 + offset, 12)
        yield date(year, month + 1, min(anchor.day, calendar.monthrange(year, month + 1)[1]))


class Fulfillment:
    def __init__(self, path, merchant):
        self.merchant = identifier(merchant)
        self.db = sqlite3.connect(path, timeout=5)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS fills(shop TEXT, permit TEXT, sale TEXT, batch TEXT,
              PRIMARY KEY(shop,permit), UNIQUE(shop,sale));
            CREATE TABLE IF NOT EXISTS exchanges(shop TEXT, invoice TEXT, return_ref TEXT,
              replacement TEXT, returned INTEGER, charged INTEGER,
              PRIMARY KEY(shop,return_ref), UNIQUE(shop,replacement));
        """)

    def dispense(self, permit, batch, sale, *, today, pharmacist):
        if (
            pharmacist is not True
            or permit["shop"] != self.merchant
            or batch["shop"] != self.merchant
            or permit["sku"] != batch["sku"]
            or permit["authorized"] is not True
            or batch["quarantined"] is not False
            or permit["valid_through"] < today
            or batch["expires"] <= today
        ):
            raise PermissionError("Pharmacy review required")
        # Keep only references. Do not put prescription details in the receipt.
        row = (self.merchant, identifier(permit["id"]), identifier(sale), identifier(batch["id"]))
        return self._reserve("fills", row)

    def exchange(self, credit, replacement):
        if (
            credit["shop"] != self.merchant
            or replacement["shop"] != self.merchant
            or credit["posted"] is not True
            or replacement["issued"] is not True
            or replacement["id"] == credit["original"]
        ):
            raise PermissionError("Require a posted return and distinct replacement")
        row = (
            self.merchant,
            identifier(credit["original"]),
            identifier(credit["id"]),
            identifier(replacement["id"]),
            paise(credit["total"]),
            paise(replacement["total"]),
        )
        self._reserve("exchanges", row)
        return row[-1] - row[-2]

    def _reserve(self, table, row):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if table == "fills":
                prior = self.db.execute(
                    "SELECT * FROM fills WHERE shop=? AND permit=?", row[:2]
                ).fetchone()
                sql = "INSERT INTO fills VALUES(?,?,?,?)"
            else:
                prior = self.db.execute(
                    "SELECT * FROM exchanges WHERE shop=? AND return_ref=?", (row[0], row[2])
                ).fetchone()
                sql = "INSERT INTO exchanges VALUES(?,?,?,?,?,?)"
            if prior == row:
                return "duplicate"
            try:
                self.db.execute(sql, row)
            except sqlite3.IntegrityError as exc:
                raise ValueError("Document already used") from exc
            return "reserved"
