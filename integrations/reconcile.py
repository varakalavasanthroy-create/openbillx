"""Offline invoice comparison. This program has no network or ledger write path."""

import argparse
import csv
import io
import json
import re
from datetime import date
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

VERSION = "openbillx.invoice-comparison.v1"
MAX_BYTES = 4 * 1024 * 1024
COLUMNS = ("number", "issued_on", "currency", "total_minor", "refunded_minor", "payment_status")
Connector = Literal["erpnext", "odoo", "tally", "marg", "petpooja", "shopify"]
CONNECTORS = get_args(Connector)


class Invoice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    number: str = Field(pattern=r"^[0-9]{4}/[0-9]{10,11}$")
    issued_on: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    currency: Literal["INR"]
    total_minor: int = Field(ge=0, le=2**53 - 1)
    refunded_minor: int = Field(ge=0, le=2**53 - 1)
    payment_status: Literal[
        "cash_recorded", "pending", "refund_due", "closed", "recorded", "partial"
    ]

    @model_validator(mode="after")
    def check(self):
        day = date.fromisoformat(self.issued_on)
        year = day.year - int(day.month < 4)
        if self.number.split("/")[0] != f"{year % 100:02d}{(year + 1) % 100:02d}":
            raise ValueError("Fiscal-year mismatch")
        if self.refunded_minor > self.total_minor:
            raise ValueError("Refund exceeds issued value")
        return self


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal["openbillx.invoice-comparison.v1"] = VERSION
    merchant_ref: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    connector: Connector
    rows: list[Invoice] = Field(min_length=1, max_length=10000)

    @model_validator(mode="after")
    def distinct(self):
        if len({r.number for r in self.rows}) != len(self.rows):
            raise ValueError("Repeated invoice reference")
        return self


def load_csv(content: bytes, merchant: str, connector: str) -> Batch:
    if len(content) > MAX_BYTES:
        raise ValueError("CSV too large")
    reader = csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
    if tuple(next(reader, [])) != COLUMNS:
        raise ValueError("Unexpected merchant export header")
    rows = []
    for values in reader:
        raw = dict(zip(COLUMNS, values, strict=True))
        for field in ("total_minor", "refunded_minor"):
            if not re.fullmatch(r"0|[1-9][0-9]{0,15}", raw[field]):
                raise ValueError("Invalid minor amount")
        rows.append(
            Invoice.model_validate(
                {
                    **raw,
                    "total_minor": int(raw["total_minor"]),
                    "refunded_minor": int(raw["refunded_minor"]),
                }
            )
        )
        if len(rows) > 10000:
            raise ValueError("Batch too large")
    return Batch.model_validate({"merchant_ref": merchant, "connector": connector, "rows": rows})


def no_duplicate_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Repeated JSON key")
    return obj


def load_json(content: bytes) -> Batch:
    if len(content) > MAX_BYTES:
        raise ValueError("JSON too large")
    raw = json.loads(content.decode("utf-8"), object_pairs_hook=no_duplicate_fields)
    if not isinstance(raw, dict) or raw.get("version") != VERSION:
        raise ValueError("Unsupported exchange format")
    return Batch.model_validate(raw)


def compare(local: Batch, other: Batch) -> dict:
    if (local.merchant_ref, local.connector) != (other.merchant_ref, other.connector):
        raise ValueError("Merchant or connector mismatch")
    left = {r.number: r for r in local.rows}
    right = {r.number: r for r in other.rows}
    differences = []
    for key in sorted(left.keys() | right.keys()):
        if key not in right or key not in left:
            differences.append(
                {"number": key, "missing_from": "partner" if key in left else "merchant"}
            )
        elif left[key] != right[key]:
            fields = [
                field
                for field in COLUMNS
                if getattr(left[key], field) != getattr(right[key], field)
            ]
            differences.append({"number": key, "conflicting_fields": fields})
    return {
        "version": VERSION,
        "connector": local.connector,
        "matched": len(left.keys() | right.keys()) - len(differences),
        "review": differences,
        "posting_enabled": False,
    }


def bounded(path: Path) -> bytes:
    with path.open("rb") as stream:
        return stream.read(MAX_BYTES + 1)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("export", type=Path)
    cli.add_argument("--merchant", required=True, help="Local non-personal merchant alias")
    cli.add_argument("--connector", choices=CONNECTORS, required=True)
    cli.add_argument("--compare", type=Path, help="Locally normalized partner comparison JSON")
    args = cli.parse_args()
    try:
        local = load_csv(bounded(args.export), args.merchant, args.connector)
        if args.compare is None:
            print(local.model_dump_json(indent=2))
            return
        result = compare(local, load_json(bounded(args.compare)))
        print(json.dumps(result, indent=2))
        if result["review"]:
            raise SystemExit(1)
    except (OSError, ValueError, csv.Error, RecursionError):
        cli.error("Invalid or unreadable comparison input. Check scope, version and fields.")


if __name__ == "__main__":
    main()
