"""Strict import profiles for merchant-configured sales exports and print copies."""

import csv
import hashlib
import io
import re
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from defusedxml import ElementTree

COLUMNS = {
    "invoice": "Invoice No",
    "date": "Date",
    "item": "Item",
    "quantity": "Quantity",
    "total": "Grand Total",
}


def amount(text):
    value = re.sub(r"^(?:INR|Rs\.?|₹)\s*", "", str(text).strip(), flags=re.I)
    if not re.fullmatch(r"(?:\d{1,12}|\d{1,3}(?:,\d{2})*,\d{3})(?:\.\d{1,2})?", value):
        raise ValueError("Expected a nonnegative INR amount with at most two decimal places")
    return int(Decimal(value.replace(",", "")) * 100)


def invoice_day(value):
    for fmt in ("%Y%m%d", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(value.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError("Unrecognized invoice date")


def envelope(profile, adapter, number, day, total, items):
    if not number or len(number) > 80 or not number.isprintable() or number != number.strip():
        raise ValueError("Expected a stable invoice number")
    store = profile.get("store_id")
    catalog = profile.get("products")
    if not isinstance(store, str) or not isinstance(catalog, dict) or not 1 <= len(items) <= 200:
        raise ValueError("Configure the store and an explicit product mapping")
    lines = []
    value = 0
    for name, raw in items:
        row = catalog.get(name)
        if not isinstance(row, dict) or not isinstance(row.get("product_id"), str):
            raise ValueError("Unmapped item")
        if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,3})?", raw) or not 0 < Decimal(raw) <= 100000:
            raise ValueError("Invalid quantity")
        qty = Decimal(raw)
        price, tax, inc = row.get("price_minor"), row.get("tax_bps"), row.get("tax_inclusive")
        if (
            type(price) is not int
            or not 0 <= price <= 100000000
            or type(tax) is not int
            or not 0 <= tax <= 10000
            or type(inc) is not bool
            or row.get("cess_bps")
            or row.get("reverse_charge")
        ):
            raise ValueError("Supply the unchanged unit quote for a standard GST item")
        net = int((qty * price).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        value += net + (
            0
            if inc
            else int((Decimal(net) * tax / 10000).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        )
        lines.append(
            {
                "product_id": row["product_id"],
                "quantity": format(qty.normalize(), "f"),
                "quote": {"price_minor": price, "tax_bps": tax, "tax_inclusive": inc},
            }
        )
    if value != total:
        raise ValueError("Grand total differs from the mapped catalog. Review before issuing.")
    identity = hashlib.sha256(f"{adapter}{number}{day}{total}".encode()).hexdigest()
    return {
        "source_event_id": identity,
        "sale": {
            "store_id": store,
            "lines": lines,
            "place_of_supply": profile.get("place_of_supply", "36"),
            "tender": profile.get("tender", "external_pending"),
        },
    }


def csv_exports(raw, profile):
    adapter = profile.get("adapter", "vyapar")
    columns = profile.get("columns", {})
    if (
        adapter not in ("vyapar", "marg")
        or not isinstance(columns, dict)
        or columns.keys() - COLUMNS.keys()
    ):
        raise ValueError("Invalid CSV profile")
    mapping = {**COLUMNS, **columns}
    table = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    names = table.fieldnames or []
    if (
        len(set(names)) != len(names)
        or not all(isinstance(v, str) and v in names for v in mapping.values())
        or len(set(mapping.values())) != len(mapping)
    ):
        raise ValueError("Ambiguous or missing CSV headers")
    batches = {}
    for row in table:
        if None in row or None in row.values():
            raise ValueError("Incomplete CSV row")
        entry = {key: row[name].strip() for key, name in mapping.items()}
        key = (entry["invoice"], invoice_day(entry["date"]))
        total = amount(entry["total"])
        saved, items = batches.setdefault(key, (total, []))
        if saved != total or len(items) >= 200 or len(batches) > 100:
            raise ValueError("Inconsistent totals or oversized batch")
        items.append((entry["item"], entry["quantity"]))
    if not batches:
        raise ValueError("Empty export")
    return [envelope(profile, adapter, n, d, t, items) for (n, d), (t, items) in batches.items()]


def tally_exports(raw, profile):
    try:
        root = ElementTree.fromstring(raw, forbid_dtd=True)
    except ElementTree.ParseError as exc:
        raise ValueError("Malformed voucher XML") from exc
    sales = []
    for voucher in root.iter("VOUCHER"):
        kind = (
            voucher.get("VOUCHERTYPE")
            or voucher.get("VCHTYPE")
            or voucher.findtext("VOUCHERTYPENAME")
            or ""
        ).strip()
        if kind.casefold() != "sales":
            continue
        if (
            any(
                (voucher.findtext(key) or "").strip().lower() in {"yes", "true", "1"}
                for key in ("ISCANCELLED", "ISOPTIONAL")
            )
            or voucher.get("ACTION", "Create") != "Create"
        ):
            raise ValueError("Only final original vouchers are importable")
        number = (voucher.findtext("VOUCHERNUMBER") or "").strip()
        day = invoice_day(voucher.findtext("DATE") or "")
        amounts = [
            (n.findtext("AMOUNT") or "").strip()
            for n in voucher
            if n.tag in ("ALLLEDGERENTRIES.LIST", "LEDGERENTRIES.LIST")
            and (n.findtext("ISPARTYLEDGER") or "").strip().lower() == "yes"
        ]
        explicit = (voucher.findtext("GRANDTOTAL") or voucher.findtext("AMOUNT") or "").strip()
        if len(amounts) > 1 or not (amounts or explicit):
            raise ValueError("Ambiguous party amount")
        total = amount(amounts[0].removeprefix("-") if amounts else explicit)
        if explicit and amount(explicit) != total:
            raise ValueError("Conflicting voucher totals")
        items = []
        for node in voucher:
            if node.tag not in ("ALLINVENTORYENTRIES.LIST", "INVENTORYENTRIES.LIST"):
                continue
            quantity = (node.findtext("BILLEDQTY") or node.findtext("ACTUALQTY") or "").split()
            if not quantity:
                raise ValueError("Missing voucher quantity")
            items.append(((node.findtext("STOCKITEMNAME") or "").strip(), quantity[0]))
        sales.append(envelope(profile, "tally", number, day, total, items))
        if len(sales) > 100:
            raise ValueError("Oversized voucher batch")
    if not sales:
        raise ValueError("No sales voucher")
    return sales


def strip_escpos(data):
    # Skip complete commands by length. Never treat binary payload or unknown commands as text.
    sizes = {
        b"\x1b@": 0,
        b"\x1ba": 1,
        b"\x1bE": 1,
        b"\x1b!": 1,
        b"\x1b-": 1,
        b"\x1bd": 1,
        b"\x1bt": 1,
        b"\x1b2": 0,
        b"\x1b3": 1,
        b"\x1d!": 1,
        b"\x1dB": 1,
        b"\x1dV": 1,
    }
    out = bytearray()
    i = 0
    while i < len(data):
        byte = data[i]
        if byte in (27, 29):
            cmd = data[i : i + 2]
            if cmd not in sizes:
                raise ValueError("Unsupported printer command")
            i += 2 + sizes[cmd]
            if i > len(data):
                raise ValueError("Truncated command")
            if cmd == b"\x1dV":
                if data[i - 1] in (65, 66):
                    i += 1
                if i > len(data) or data[i:].strip():
                    raise ValueError("Expected a single receipt")
            continue
        if byte < 32 and byte not in (9, 10, 13):
            raise ValueError("Unsupported control byte")
        out.append(byte)
        i += 1
    return out.decode("utf-8")


def print_export(raw, profile):
    rows = [s.strip() for s in strip_escpos(raw).splitlines() if s.strip() and s.strip("-=")]
    if not rows or rows[0] != profile.get("merchant"):
        raise ValueError("Expected configured merchant")
    fields = {}
    items = []
    for line in rows[1:]:
        match = re.fullmatch(
            r"(invoice(?: no)?|bill(?: no)?|date|(?:grand )?total)\s*[:#]?\s+(.+)", line, re.I
        )
        if match:
            label = match[1].lower()
            key = "total" if label.endswith("total") else "date" if label == "date" else "number"
            if key in fields:
                raise ValueError("Ambiguous print field")
            fields[key] = match[2].strip()
        elif item := re.fullmatch(r"(.{1,160}?)\s+[xX×]\s*([0-9.]+)(?:\s+[0-9,.]+)?", line):
            items.append((item[1].strip(), item[2]))
        elif not re.fullmatch(r"(?:CGST|SGST|IGST|Subtotal)\s*:?\s+[0-9,.]+", line, re.I):
            raise ValueError("Unrecognized print line")
    if set(fields) != {"number", "date", "total"}:
        raise ValueError("Missing print evidence")
    return envelope(
        profile,
        "escpos",
        fields["number"],
        invoice_day(fields["date"]),
        amount(fields["total"]),
        items,
    )
