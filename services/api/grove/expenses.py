"""Private category assignments, reviewed item splits and currency-specific reporting."""

import csv
import io
from collections import defaultdict
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import Field, StringConstraints
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from . import care
from . import db as m
from .auth import database, user
from .domain import fail, request_digest
from .schemas import Input
from .wallet_features import apportion, current_amount

router = APIRouter(prefix="/api/v1/expenses", tags=["Private expenses"])
Label = Annotated[str, StringConstraints(min_length=1, max_length=60)]
Currency = Annotated[str, StringConstraints(pattern="^[A-Z]{3}$")]
Month = Annotated[str, Query(pattern=r"^[1-9][0-9]{3}-(0[1-9]|1[0-2])$")]
MAX = 2**53 - 1


class Rule(Input):
    merchant: str = Field(min_length=1, max_length=200)
    currency: Currency
    category: Label


class Part(Input):
    category: Label
    units: int = Field(strict=True, ge=0, le=MAX)


class Allocation(Input):
    mode: Literal["items", "basis_points", "amounts"]
    currency: Currency
    expected_minor: int = Field(strict=True, gt=0, le=MAX)
    item_digest: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    parts: list[Part] = Field(min_length=1, max_length=100)


def merchant_key(name):
    return " ".join(name.casefold().split())


def categorize(db, receipt):
    rule = m.ExpenseRule
    category = db.scalar(
        select(rule.category).where(
            rule.user_id == receipt.user_id,
            rule.merchant_key == merchant_key(receipt.merchant),
            rule.currency == receipt.currency,
        )
    )
    if category:
        receipt.category = category


def rule_data(row):
    return dict(id=row.id, merchant=row.merchant, currency=row.currency, category=row.category)


@router.get("/rules")
def list_rules(account=Depends(user), db: Session = Depends(database)):
    return [
        rule_data(row)
        for row in db.scalars(
            select(m.ExpenseRule)
            .where(m.ExpenseRule.user_id == account.id)
            .order_by(m.ExpenseRule.merchant_key, m.ExpenseRule.currency)
        )
    ]


@router.put("/rules")
def put_rule(data: Rule, account=Depends(user), db: Session = Depends(database)):
    rule = m.ExpenseRule
    key = merchant_key(data.merchant)
    row = db.scalar(
        select(rule).where(
            rule.user_id == account.id, rule.merchant_key == key, rule.currency == data.currency
        )
    )
    if not row:
        row = rule(
            user_id=account.id, merchant_key=key, merchant=data.merchant, currency=data.currency
        )
        db.add(row)
    row.category = data.category
    db.flush()
    care.record(db, account, "expense.rule_saved", row.id)
    return rule_data(row)


@router.delete("/rules/{rule_id}")
def remove_rule(rule_id: str, account=Depends(user), db: Session = Depends(database)):
    row = db.scalar(
        select(m.ExpenseRule).where(
            m.ExpenseRule.user_id == account.id, m.ExpenseRule.id == rule_id
        )
    )
    if not row:
        fail("Rule not found", 404)
    db.delete(row)
    care.record(db, account, "expense.rule_removed", row.id)
    return {"removed": True}


def saved(db, account, receipt):
    return db.scalar(
        select(m.ExpenseAllocation).where(
            m.ExpenseAllocation.receipt_id == receipt.id, m.ExpenseAllocation.user_id == account.id
        )
    )


def quote(db, account, receipt):
    items = care.purchase_lines(db, account, receipt, care.profile(db, account, receipt.id))
    return dict(
        currency=receipt.currency,
        net_minor=current_amount(db, receipt),
        items=items,
        item_digest=request_digest(items) if items else None,
    )


def stale(row, net, item_digest):
    return row.net_minor != net or (row.mode == "items" and row.item_digest != item_digest)


@router.get("/allocations/{receipt_id}")
def review(receipt_id: str, account=Depends(user), db: Session = Depends(database)):
    from .main import wallet_owned

    receipt = wallet_owned(db, receipt_id, account)
    data = quote(db, account, receipt)
    row = saved(db, account, receipt)
    return {
        **data,
        "mode": row.mode if row else None,
        "parts": row.parts if row else [],
        "needs_review": bool(row and stale(row, data["net_minor"], data["item_digest"])),
    }


@router.put("/allocations/{receipt_id}")
def allocate(
    receipt_id: str, data: Allocation, account=Depends(user), db: Session = Depends(database)
):
    from .main import wallet_owned

    receipt = wallet_owned(db, receipt_id, account)
    details = quote(db, account, receipt)
    if data.currency != receipt.currency or data.expected_minor != details["net_minor"]:
        fail("The receipt total or currency changed. Review the current receipt.", 409)
    values = [part.units for part in data.parts]
    if data.mode == "items":
        items = details["items"]
        if not items or details["item_digest"] != data.item_digest:
            fail("Review the current receipt items before assigning categories", 409)
        if sorted(values) != list(range(len(items))):
            fail("Assign every item once", 422)
        amounts = [items[i]["amount_minor"] for i in values]
        if sum(amounts) != data.expected_minor:
            fail("Use amounts or percentages for a refunded receipt", 409)
    else:
        if data.item_digest or min(values) <= 0:
            fail("Use positive amounts or percentages without item references", 422)
        if data.mode == "basis_points":
            if sum(values) != 10000:
                fail("Percentages must total 10000 basis points", 422)
            amounts = apportion(data.expected_minor, values)
        else:
            if sum(values) != data.expected_minor:
                fail("Amounts must add up to the current net total", 422)
            amounts = values
    parts = [
        {**p.model_dump(), "amount_minor": v} for p, v in zip(data.parts, amounts, strict=True)
    ]
    row = saved(db, account, receipt)
    if not row:
        row = m.ExpenseAllocation(user_id=account.id, receipt_id=receipt.id)
        db.add(row)
    elif (row.parts, row.net_minor, row.mode, row.item_digest) == (
        parts,
        data.expected_minor,
        data.mode,
        data.item_digest,
    ):
        return {"parts": parts}
    row.parts, row.net_minor, row.mode, row.item_digest = (
        parts,
        data.expected_minor,
        data.mode,
        data.item_digest,
    )
    db.flush()
    care.record(db, account, "expense.allocated", row.id)
    return {"parts": parts}


@router.delete("/allocations/{receipt_id}")
def clear_allocation(receipt_id: str, account=Depends(user), db: Session = Depends(database)):
    from .main import wallet_owned

    row = saved(db, account, wallet_owned(db, receipt_id, account))
    if not row:
        fail("Allocation not found", 404)
    db.delete(row)
    care.record(db, account, "expense.cleared", row.id)
    return {"removed": True}


def expenses(db, account, month=None, currency=None, periods=None):
    from .main import net_wallet_amount

    r, i, p, a = m.WalletReceipt, m.Invoice, m.WalletProfile, m.ExpenseAllocation
    query = (
        select(r, i, p, a)
        .outerjoin(i, and_(i.id == r.invoice_id, i.claimed_by == account.id))
        .outerjoin(p, and_(p.receipt_id == r.id, p.user_id == account.id))
        .outerjoin(a, and_(a.receipt_id == r.id, a.user_id == account.id))
        .where(r.user_id == account.id)
        .order_by(r.purchased_on, r.id)
    )
    if month:
        query = query.where(
            r.purchased_on.between(month + "-01", month + "-31"), r.currency == currency
        )
    if periods:
        from sqlalchemy import or_

        query = query.where(
            or_(
                *(
                    and_(r.purchased_on.between(k + "-01", k + "-31"), r.currency == c)
                    for k, c in periods
                )
            )
        )
    for receipt, invoice, profile, allocation in db.execute(query.execution_options(yield_per=250)):
        net = net_wallet_amount(receipt, invoice)
        signature = None
        if allocation and allocation.mode == "items":
            lines = (
                [
                    dict(name=line["name"], amount_minor=line["total_minor"])
                    for line in invoice.snapshot["lines"]
                ]
                if invoice
                else profile.items
                if profile
                else []
            )
            signature = request_digest(lines)
        needs = bool(allocation and stale(allocation, net, signature))
        parts = (
            allocation.parts
            if allocation and not needs
            else [dict(category=receipt.category, amount_minor=net)]
        )
        for part in parts:
            yield dict(
                receipt_id=receipt.id,
                date=receipt.purchased_on,
                merchant=receipt.merchant,
                currency=receipt.currency,
                category=part["category"],
                amount_minor=part["amount_minor"],
                mode=allocation.mode if allocation and not needs else "receipt",
                needs_review=needs,
            )


def spending(db, account, rows):
    totals = defaultdict(int)
    if rows:
        for part in expenses(db, account, periods={(r.month, r.currency) for r in rows}):
            totals[(part["date"][:7], part["category"], part["currency"])] += part["amount_minor"]
    return totals


@router.get("/monthly")
def monthly(
    month: Month, currency: Currency, account=Depends(user), db: Session = Depends(database)
):
    totals = defaultdict(int)
    reviews = set()
    for part in expenses(db, account, month, currency):
        totals[part["category"]] += part["amount_minor"]
        if part["needs_review"]:
            reviews.add(part["receipt_id"])
    total = sum(totals.values())
    if total > MAX:
        fail("This total exceeds the display limit. Export the original amounts.", 422)
    return dict(
        month=month,
        currency=currency,
        total_minor=total,
        conversion="none",
        needs_review=len(reviews),
        categories=[
            dict(category=k, amount_minor=v)
            for k, v in sorted(totals.items(), key=lambda x: (-x[1], x[0]))
        ],
    )


def safe(value):
    if isinstance(value, str) and value.lstrip().startswith(
        ("=", "+", "-", "@", "＝", "＋", "－", "＠")
    ):
        return "'" + value
    return value


@router.get("/monthly.csv")
def export(
    month: Month, currency: Currency, account=Depends(user), db: Session = Depends(database)
):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, quoting=csv.QUOTE_ALL)
    fields = (
        "receipt_id",
        "date",
        "merchant",
        "currency",
        "category",
        "amount_minor",
        "mode",
        "needs_review",
    )
    writer.writerow(fields)
    for row in expenses(db, account, month, currency):
        writer.writerow([safe(row[key]) for key in fields])
        if buffer.tell() > 8_000_000:
            fail("Export too large. Use smaller receipt batches.", 413)
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="expenses-{month}-{currency}.csv"'},
    )
