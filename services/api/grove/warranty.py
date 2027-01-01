"""Device checks and calendar-accurate receipt coverage shared by checkout and OCR."""

from calendar import monthrange
from datetime import date


def valid_imei(number: str) -> bool:
    if len(number) != 15 or not number.isascii() or not number.isdigit() or len(set(number)) == 1:
        return False
    total = 0
    for index, char in enumerate(number):
        digit = int(char) * (2 if index % 2 else 1)
        total += digit - 9 if digit > 9 else digit
    return total % 10 == 0


def add_months(day: date, months: int) -> date:
    year, month = divmod(day.month - 1 + months, 12)
    year += day.year
    return date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))


def coverage(snapshot):
    items = []
    for line in snapshot["lines"]:
        fields = {
            name: line[name]
            for name in ("serial_numbers", "imei_numbers", "warranty_months")
            if line.get(name)
        }
        if fields:
            if months := fields.get("warranty_months"):
                day = date.fromisoformat(snapshot["issued_on"])
                fields["warranty_until"] = add_months(day, months).isoformat()
            items.append({"product_id": line["product_id"], "name": line["name"], **fields})
    return items
