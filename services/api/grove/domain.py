import hashlib
import json
import re
from decimal import ROUND_HALF_UP, Decimal
from typing import NoReturn, NotRequired, TypedDict

from fastapi import HTTPException
from sqlalchemy import func, select

from .db import Audit, Journal, Stock


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def request_digest(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":"), default=str))


def fail(message, status=400) -> NoReturn:
    raise HTTPException(status, message)


def minor(value):
    return int(Decimal(value).quantize(Decimal(1), rounding=ROUND_HALF_UP))


class ReturnedLine(TypedDict):
    product_id: str
    quantity: str
    taxable_minor: int
    tax_minor: int
    total_minor: int


class IssuedLine(ReturnedLine):
    batch: NotRequired[str]
    expires_on: NotRequired[str]
    sku: str
    name: str
    hsn: str
    unit: str
    price_minor: int
    discount_minor: int
    tax_bps: int
    tax_inclusive: bool
    cgst_minor: int
    sgst_minor: int
    igst_minor: int


def calculate(lines, interstate=False):
    snapshots: list[IssuedLine] = []
    for product, quantity, discount in lines:
        base = minor(Decimal(product.price_minor) * quantity)
        if discount > base:
            fail("Discount exceeds line value")
        net = base - discount
        if product.tax_inclusive:
            tax = minor(Decimal(net) * product.tax_bps / (10000 + product.tax_bps))
            taxable = net - tax
        else:
            taxable = net
            tax = minor(Decimal(taxable) * product.tax_bps / 10000)
        cgst = 0 if interstate else tax // 2
        snapshots.append(
            IssuedLine(
                product_id=product.id,
                sku=product.sku,
                name=product.name,
                hsn=product.hsn,
                unit=product.unit,
                quantity=str(quantity),
                price_minor=product.price_minor,
                discount_minor=discount,
                taxable_minor=taxable,
                tax_bps=product.tax_bps,
                tax_inclusive=product.tax_inclusive,
                cgst_minor=cgst,
                sgst_minor=0 if interstate else tax - cgst,
                igst_minor=tax if interstate else 0,
                tax_minor=tax,
                total_minor=taxable + tax,
            )
        )
    return dict(
        lines=snapshots,
        subtotal_minor=sum(line["taxable_minor"] for line in snapshots),
        tax_minor=sum(line["tax_minor"] for line in snapshots),
        total_minor=sum(line["total_minor"] for line in snapshots),
        currency="INR",
    )


def valid_gstin(value):
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", value):
        return False
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    total = 0
    factor = 2
    for char in reversed(value[:-1]):
        digit = alphabet.index(char) * factor
        total += digit // 36 + digit % 36
        factor = 1 if factor == 2 else 2
    return alphabet[(36 - total % 36) % 36] == value[-1]


def stock_balance(db, tenant_id, store_id, product_id):
    return db.scalar(
        select(func.coalesce(func.sum(Stock.quantity), 0)).where(
            Stock.tenant_id == tenant_id,
            Stock.store_id == store_id,
            Stock.product_id == product_id,
        )
    )


def post(db, tenant_id, source, lines):
    if sum(line["debit_minor"] - line["credit_minor"] for line in lines):
        fail("Unbalanced journal")
    if any(line["debit_minor"] < 0 or line["credit_minor"] < 0 for line in lines):
        fail("Negative journal amounts")
    journal = Journal(tenant_id=tenant_id, source=source, lines=lines)
    db.add(journal)
    return journal


def entry(account, debit=0, credit=0):
    return dict(account=account, debit_minor=debit, credit_minor=credit)


def audit(db, ctx, action, resource):
    db.add(
        Audit(
            tenant_id=ctx.tenant.id,
            actor_id=ctx.user.id,
            action=action,
            resource_id=resource,
        )
    )
