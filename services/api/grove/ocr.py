"""Bounded local Tesseract extraction. All results require human review."""

import os
import re
import subprocess
import time
import unicodedata
from datetime import date
from pathlib import Path

from sqlalchemy import select

from .db import Document, Session
from .domain import valid_gstin
from .media import ocr_input


def fields(text):
    """Return conservative suggestions. Conflicting or malformed fields stay unset."""
    text = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)
    amounts = set()
    dates = set()
    gstins = set()
    for line in text.splitlines():
        amount = re.fullmatch(
            r"\s*(?:grand\s+total|total|amount(?:\s+due)?|कुल|మొత్తం|மொத்தம்)\s*[:=]?\s*"
            r"(?:INR|Rs\.?|₹)?\s*([0-9]{1,7}|[0-9]{1,3}(?:,[0-9]{2})?,[0-9]{3})\.([0-9]{2})\s*",
            line,
            re.IGNORECASE,
        )
        if amount:
            amounts.add(int(amount[1].replace(",", "")) * 100 + int(amount[2]))
        day = re.fullmatch(
            r"\s*(?:date|invoice date)\s*:?\s*([0-9]{4}-[0-9]{2}-[0-9]{2})\s*", line, re.IGNORECASE
        )
        if day:
            try:
                dates.add(date.fromisoformat(day[1]).isoformat())
            except ValueError:
                pass
        identifier = re.fullmatch(r"\s*GSTIN\s*:?\s*([A-Z0-9]{15})\s*", line.upper())
        if identifier and valid_gstin(identifier[1]):
            gstins.add(identifier[1])
    result = {}
    warnings = []
    for name, options in (("total_minor", amounts), ("purchased_on", dates), ("gstin", gstins)):
        result["suggested_" + name] = next(iter(options)) if len(options) == 1 else None
        if len(options) != 1:
            warnings.append(name + ("_ambiguous" if options else "_missing_or_invalid"))
    return {**result, "warnings": warnings}


def extract(raw: bytes):
    started = time.monotonic()
    languages = os.getenv("OCR_LANGUAGES", "eng").split("+")
    if not 1 <= len(languages) <= 4 or not set(languages) <= {"eng", "hin", "tel", "tam"}:
        raise ValueError("Unsupported OCR languages")
    language = "+".join(languages)
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", language, "--psm", "6"],
        input=ocr_input(raw),
        capture_output=True,
        timeout=25,
        check=True,
        env={"PATH": "/usr/bin:/usr/local/bin", "OMP_THREAD_LIMIT": "1"},
    )
    if b"Failed loading language" in result.stderr or b"Error opening data file" in result.stderr:
        raise ValueError("Requested OCR language pack unavailable")
    text = result.stdout.decode("utf-8", errors="replace")[:30000]
    return {
        "text": text,
        **fields(text),
        "review_required": True,
        "engine": "tesseract-" + language,
        "latency_ms": round((time.monotonic() - started) * 1000),
        "limitations": "Printed text suggestions. Confirm the merchant, date, currency and total manually.",
    }


def run_once():
    with Session.begin() as db:
        row = db.scalar(
            select(Document)
            .where(Document.state == "pending")
            .order_by(Document.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if not row:
            return False
        directory = Path(os.getenv("DOCUMENT_DIR", "./data/documents"))
        try:
            row.result = extract((directory / row.id).read_bytes())
            row.state = "review_required"
        except (OSError, subprocess.SubprocessError, ValueError):
            row.state = "failed"
            row.result = {
                "error": "OCR failed. Retry with a clear image or enter the receipt manually."
            }
        return True


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.once:
        run_once()
    else:
        while True:
            if not run_once():
                time.sleep(2)
