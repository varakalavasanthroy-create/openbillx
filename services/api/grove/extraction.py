"""Printed receipt evidence. All fields are candidates until a person confirms them."""

import re
import unicodedata
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .domain import valid_gstin
from .indian_receipts import device_hints, local_date


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Region(Strict):
    left: int = Field(ge=0)
    top: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class Evidence(Strict):
    value: str | int | None
    confidence: float | None = Field(ge=0, le=100)
    box: Region | None
    reason: Literal["not_found_or_invalid", "conflicting_values", "not_visible"] | None


class Line(Strict):
    name: str
    quantity: int
    unit_minor: int
    total_minor: int
    confidence: float | None = Field(ge=0, le=100)
    box: Region | None


class ReceiptEvidence(Strict):
    version: Literal[1] = 1
    merchant: Evidence
    gstin: Evidence
    invoice_number: Evidence
    purchased_on: Evidence
    currency: Evidence
    subtotal_minor: Evidence
    discount_minor: Evidence
    cgst_minor: Evidence
    sgst_minor: Evidence
    igst_minor: Evidence
    cess_minor: Evidence
    tax_minor: Evidence
    total_minor: Evidence
    payment_text: Evidence
    warranty: Evidence
    serial: Evidence
    items: list[Line]
    warnings: list[str]
    requires_review: Literal[True] = True


def parse_tsv(raw: bytes):
    """Tesseract word rows grouped into lines. Coordinates refer to the OCR raster."""
    groups = {}
    decoded = raw.decode("utf-8", errors="replace")
    if not decoded.startswith("level\tpage_num\t"):
        raise ValueError("Unexpected recognition output")
    for line in decoded.splitlines()[1:30001]:
        cells = line.split("\t", 11)
        if len(cells) != 12 or cells[0] != "5" or not cells[11].strip():
            continue
        x, y, w, h = map(int, cells[6:10])
        confidence = float(cells[10])
        if x < 0 or y < 0 or w <= 0 or h <= 0 or not 0 <= confidence <= 100:
            continue
        groups.setdefault(tuple(cells[1:5]), []).append(
            (cells[11].strip(), x, y, x + w, y + h, confidence)
        )
    parts = []
    regions = []
    size = 0
    for words in groups.values():
        content = " ".join(w[0] for w in words)
        if size + len(content) + 1 > 30000:
            break
        size += len(content) + 1
        parts.append(content)
        left = min(w[1] for w in words)
        top = min(w[2] for w in words)
        box = Region(
            left=left,
            top=top,
            width=max(w[3] for w in words) - left,
            height=max(w[4] for w in words) - top,
        )
        regions.append((round(min(w[5] for w in words), 2), box))
    return "\n".join(parts), regions


LABELS = {
    "merchant": r"merchant|store|retailer|shop",
    "invoice_number": r"(?:invoice|bill|receipt)\s*(?:no\.?|number|#)",
    "payment_text": r"payment(?: mode| method)?|paid by|tender",
    "warranty": r"warranty(?: until| period)?",
    "serial": r"serial(?: no\.?| number)?|s/n",
}
MONEY_LABELS = {
    "grand total": "total",
    "amount due": "total",
    "amount": "total",
    "कुल": "total",
    "మొత్తం": "total",
    "மொத்தம்": "total",
    "gst": "tax",
    "total tax": "tax",
    "sub total": "subtotal",
    "taxable subtotal": "subtotal",
    "taxable value": "subtotal",
}
MONEY = re.compile(
    r"(taxable subtotal|taxable value|grand total|total tax|total|amount(?: due)?|कुल|మొత్తం|மொத்தம்|sub ?total|discount|cgst|sgst|igst|cess|gst|tax)(?:\s*@?\s*[0-9]{1,2}(?:\.[0-9]{1,2})?%)?\s*[:=]?\s*(INR|Rs\.?|₹)?\s*([0-9]{1,7}|[0-9]{1,3}(?:,[0-9]{2})?,[0-9]{3})\.([0-9]{2})",
    re.I,
)
ITEM = re.compile(
    r"(.{1,100}?)\s+([1-9][0-9]{0,4})\s*[xX×]\s*([0-9]{1,7})\.([0-9]{2})\s*(?:=\s*)?([0-9]{1,7})\.([0-9]{2})"
)
FIELDS = (
    "merchant",
    "gstin",
    "invoice_number",
    "purchased_on",
    "currency",
    "subtotal_minor",
    "discount_minor",
    "cgst_minor",
    "sgst_minor",
    "igst_minor",
    "cess_minor",
    "tax_minor",
    "total_minor",
    "payment_text",
    "warranty",
    "serial",
)


def fields(text: str, regions=None):
    text = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)
    text = re.sub(r"[\u200c\u200d]+(?=\s|[:=]|$)", "", text)
    found: dict[str, dict[str | int, int]] = {name: {} for name in FIELDS}
    warnings = []
    items = []

    def location(index):
        return regions[index] if regions and index < len(regions) else (None, None)

    for index, raw in enumerate(text.splitlines()):
        line = " ".join(raw.split())
        if amount := MONEY.fullmatch(line):
            label = amount[1].lower()
            key = MONEY_LABELS.get(label, label) + "_minor"
            found[key][int(amount[3].replace(",", "")) * 100 + int(amount[4])] = index
            if amount[2] and amount[2].upper() in {"INR", "₹"}:
                found["currency"]["INR"] = index
        if curr := re.fullmatch(r"currency\s*[:=]?\s*([A-Z]{3})", line, re.I):
            found["currency"][curr[1].upper()] = index
        try:
            if local := local_date(line):
                found["purchased_on"][local] = index
        except ValueError:
            warnings.append("invalid_calendar_date")
        if day := re.fullmatch(
            r"(?:date|invoice date|दिनांक|తేదీ|தேதி)\s*:?\s*([0-9]{4}-[0-9]{2}-[0-9]{2})", line, re.I
        ):
            try:
                found["purchased_on"][date.fromisoformat(day[1]).isoformat()] = index
            except ValueError:
                warnings.append("invalid_calendar_date")
        for gst in re.finditer(r"\bGSTIN(?:\s*/\s*UIN)?\s*[:=]?\s*([A-Z0-9]{15})\b", line.upper()):
            if valid_gstin(gst[1]):
                found["gstin"][gst[1]] = index
        for key, pattern in LABELS.items():
            if match := re.fullmatch(r"(?:" + pattern + r")\s*[:=]\s*(.{1,160})", line, re.I):
                found[key][match[1]] = index
        if item := ITEM.fullmatch(line):
            qty = int(item[2])
            unit = int(item[3]) * 100 + int(item[4])
            total = int(item[5]) * 100 + int(item[6])
            if qty * unit != total:
                warnings.append("line_arithmetic_mismatch")
            elif len(items) >= 100:
                warnings.append("more_than_100_items")
            else:
                confidence, box = location(index)
                items.append(
                    Line(
                        name=item[1],
                        quantity=qty,
                        unit_minor=unit,
                        total_minor=total,
                        confidence=confidence,
                        box=box,
                    )
                )
    candidates = {}
    for key, choices in found.items():
        if len(choices) == 1:
            value, row = next(iter(choices.items()))
            confidence, box = location(row)
            candidates[key] = Evidence(value=value, confidence=confidence, box=box, reason=None)
        else:
            candidates[key] = Evidence(
                value=None,
                confidence=None,
                box=None,
                reason="conflicting_values" if choices else "not_found_or_invalid",
            )
            if choices or key in ("total_minor", "purchased_on", "gstin"):
                warnings.append(key + ("_ambiguous" if choices else "_missing_or_invalid"))

    def number(key):
        v = candidates[key + "_minor"].value
        return v if isinstance(v, int) else None

    cgst, sgst, igst, cess = (number(n) for n in ("cgst", "sgst", "igst", "cess"))
    tax = number("tax")
    components = [c for c in (cgst, sgst, igst, cess) if c is not None]
    if components:
        if (cgst is None) != (sgst is None) or (igst and (cgst or sgst)):
            warnings.append("tax_components_inconsistent")
        if tax is not None and sum(components) != tax:
            warnings.append("tax_sum_mismatch")
    subtotal = number("subtotal")
    discount = number("discount")
    total = number("total")
    lines = sum(line.total_minor for line in items)
    if items and subtotal is not None and lines != subtotal:
        warnings.append("line_sum_mismatch")
    if items and total is not None:
        reference = subtotal if subtotal is not None else lines
        if reference + (tax if tax is not None else sum(components)) - (discount or 0) != total:
            warnings.append("check_inclusive_tax_or_total")
    elif not items:
        warnings.append("no_verified_items")
    if (
        subtotal is not None
        and tax is not None
        and total is not None
        and subtotal + tax - (discount or 0) != total
    ):
        warnings.append("subtotal_tax_total_mismatch")
    warnings = list(dict.fromkeys(warnings))
    evidence = ReceiptEvidence.model_validate({**candidates, "items": items, "warnings": warnings})
    day_hint = candidates["purchased_on"].value
    return {
        **device_hints(text, day_hint if isinstance(day_hint, str) else None),
        "review_required": True,
        "suggested_subtotal_minor": subtotal,
        "suggested_cgst_minor": cgst,
        "suggested_sgst_minor": sgst,
        "suggested_igst_minor": igst,
        "suggested_total_minor": total,
        "suggested_purchased_on": candidates["purchased_on"].value,
        "suggested_gstin": candidates["gstin"].value,
        "suggested_items": [r.model_dump(exclude={"confidence", "box"}) for r in items],
        "evidence": evidence.model_dump(mode="json"),
        "warnings": warnings,
    }
