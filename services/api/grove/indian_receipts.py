"""Indian calendar and device hints shared by both recognition engines."""

import re
from datetime import date

from .warranty import add_months, valid_imei

MONTHS: tuple[str, ...] = tuple("jan feb mar apr may jun jul aug sep oct nov dec".split())
LOCAL_DATE = re.compile(
    r"(?:(?:invoice\s+|bill\s+)?date|dated|दिनांक|తేదీ|தேதி)?\s*[:=]?\s*"
    r"([0-9]{1,2})([-/])([0-9]{1,2}|[a-z]{3})\2([0-9]{4})",
    re.I,
)
IMEI = re.compile(r"\bIMEI(?:\s*[- ]?[12]\b)?\s*[:=#-]?\s*(\d{15})(?!\d)", re.I)
SERIAL = re.compile(
    r"\b(?:S/N|Serial(?:\s+(?:No\.?|Number))?)(?:\s*[:=#-]\s*|\s+)"
    r"([a-z0-9][a-z0-9._/-]{1,63})(?![a-z0-9._/-])",
    re.I,
)
PERIOD = re.compile(r"\b(\d{1,3})\s*(months?|years?|yrs?|mos?)\b", re.I)


def local_date(line: str) -> str | None:
    if not (match := LOCAL_DATE.fullmatch(line)):
        return None
    month = match[3].lower()
    number = int(month) if month.isdigit() else MONTHS.index(month) + 1
    return date(int(match[4]), number, int(match[1])).isoformat()


def device_hints(text: str, purchased_on: str | None) -> dict:
    devices: dict[str, None] = {}
    serials: dict[str, None] = {}
    periods = set()
    for line in text.splitlines():
        for match in IMEI.finditer(line):
            if valid_imei(match[1]):
                devices[match[1]] = None
        for match in SERIAL.finditer(line):
            serials[match[1]] = None
        for match in PERIOD.finditer(line):
            if re.search(r"warranty|guarantee", line, re.I) or match[0] == line.strip():
                months = int(match[1]) * (12 if match[2][0].lower() == "y" else 1)
                if 1 <= months <= 240:
                    periods.add(months)
    duration = next(iter(periods)) if len(periods) == 1 else None
    until = None
    if purchased_on and duration:
        try:
            until = add_months(date.fromisoformat(purchased_on), duration).isoformat()
        except ValueError:
            # An impossible end date must not discard other evidence.
            until = None
    return {
        "suggested_imei_numbers": list(devices)[:200],
        "suggested_serial_numbers": list(serials)[:100],
        "suggested_warranty_months": duration,
        "suggested_warranty_until": until,
    }
