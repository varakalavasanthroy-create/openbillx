"""Use complete consecutive days of nonnegative integer paise. No network access."""

import argparse
import csv
import json
from datetime import date, timedelta
from pathlib import Path

from grove.demand import evaluate


def holdout(source):
    table = csv.DictReader(source, strict=True)
    if table.fieldnames != ["date", "amount_minor"]:
        raise ValueError("Supply date,amount_minor")
    previous = None
    values = []
    for record in table:
        if (
            None in record
            or not record["date"]
            or not record["amount_minor"]
            or len(values) >= 3660
        ):
            raise ValueError("Expected at most 3660 complete daily totals")
        day = date.fromisoformat(record["date"])
        raw = record["amount_minor"]
        if (
            day.isoformat() != record["date"]
            or (previous and day - previous != timedelta(days=1))
            or not raw.isascii()
            or not raw.isdecimal()
            or len(raw) > 14
        ):
            raise ValueError("Expected consecutive ISO dates and unsigned integer paise")
        values.append(int(raw))
        previous = day
    return evaluate(values)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    options = parser.parse_args()
    with options.input.open(newline="", encoding="utf-8") as source:
        print(json.dumps(holdout(source), sort_keys=True))
