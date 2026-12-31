"""Authorized, tax-inclusive issued lines for an interactive report and its CSV."""

import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import db as m
from .auth import context, database, permit, scope
from .domain import audit, fail
from .expenses import safe

router = APIRouter(prefix="/reports", tags=["Sales reports"])
MAX_LINES = 10_000


class IssuedSale(BaseModel):
    issued_on: date
    number: str
    store_id: str
    store: str
    sku: str
    product: str
    unit: str
    quantity: str
    currency: str
    taxable_minor: int
    tax_minor: int
    gross_minor: int


def issued_lines(
    start: date | None = None,
    end: date | None = None,
    store_id: str | None = None,
    sku: str | None = Query(None, min_length=1, max_length=80),
    ctx=Depends(context),
    db: Session = Depends(database),
) -> list[IssuedSale]:
    """Use the issued snapshot so later product edits cannot change the breakdown."""
    return report_lines(start, end, store_id, sku, ctx, db)


def report_lines(start, end, store_id, sku, ctx, db, cutoff=None) -> list[IssuedSale]:
    permit(ctx, "owner", "manager", "accountant")
    if start and end and start > end:
        fail("Start must be on or before end", 422)
    inv, store = m.Invoice, m.Store
    day = inv.snapshot["issued_on"].as_string()
    query = (
        select(day, inv.number, store.id, store.name, inv.snapshot["lines"])
        .join(store, store.id == inv.store_id)
        .where(scope(ctx, inv), scope(ctx, store))
    )
    if store_id is not None:
        if db.scalar(select(store.id).where(scope(ctx, store), store.id == store_id)) is None:
            fail("Store not found", 404)
        query = query.where(inv.store_id == store_id)
    if cutoff is not None:
        query = query.where(inv.created_at < cutoff)
    if start:
        query = query.where(day >= start.isoformat())
    if end:
        query = query.where(day <= end.isoformat())
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SET LOCAL statement_timeout = '3000ms'"))
    # Bound source work too. A rare SKU must not cause an unlimited snapshot scan.
    query = query.order_by(day, inv.number).limit(MAX_LINES + 1).execution_options(yield_per=50)
    result = []
    seen = 0
    with db.execute(query) as rows:
        for issued, number, branch, label, lines in rows:
            seen += len(lines)
            if seen > MAX_LINES:
                fail("Report exceeds 10,000 issued lines. Narrow the dates or choose a store.", 422)
            for line in lines:
                if sku is not None and sku != line["sku"]:
                    continue
                result.append(
                    IssuedSale(
                        issued_on=issued,
                        number=number,
                        store_id=branch,
                        store=label,
                        sku=line["sku"],
                        product=line["name"],
                        unit=line["unit"],
                        quantity=str(line["quantity"]),
                        currency="INR",
                        taxable_minor=line["taxable_minor"],
                        tax_minor=line["tax_minor"],
                        gross_minor=line["total_minor"],
                    )
                )
    return result


@router.get("/issued-lines")
def sales(rows: list[IssuedSale] = Depends(issued_lines)) -> list[IssuedSale]:
    """Sales at issue, after discounts and before later returns. Includes unpaid invoices."""
    return rows


@router.get(
    "/issued-lines.csv", response_class=Response, responses={200: {"content": {"text/csv": {}}}}
)
def export_sales(
    rows: list[IssuedSale] = Depends(issued_lines),
    ctx=Depends(context),
    db: Session = Depends(database),
):
    """Recheck membership and filters for a fresh export. Never persist a server-side copy."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, quoting=csv.QUOTE_ALL)
    fields = list(IssuedSale.model_fields)
    writer.writerow(fields)
    for row in rows:
        writer.writerow([safe(getattr(row, field)) for field in fields])
    audit(db, ctx, "sales.lines_exported", ctx.tenant.id)
    return Response(
        buffer.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="issued-sales.csv"',
            "Cache-Control": "private, no-store",
        },
    )
