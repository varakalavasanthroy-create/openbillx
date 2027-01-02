"""Fixed, store-scoped invoice queries and reproducible customer cohorts."""

import re
from datetime import UTC, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from pydantic import Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import db as m
from . import sales_reports
from . import schemas as s
from .auth import context, database, permit, require_all_stores, scope
from .domain import audit, fail

router = APIRouter(prefix="/api/v1")
router.include_router(sales_reports.router)
IST = ZoneInfo("Asia/Kolkata")
LIMIT = 10000
QUESTION = re.compile(
    r"(?:(?:what (?:were|are)|show|how many) )?(net sales|gross sales|refunds|invoices) (today|yesterday|(?:in the )?last ([1-9]|[12][0-9]|3[01]) days?)\??"
)


def period(days, yesterday=False):
    now = m.now()
    today = now.astimezone(IST).date()
    stop = datetime.combine(today, time.min, IST) if yesterday else now
    start = datetime.combine(today - timedelta(days=days if yesterday else days - 1), time.min, IST)
    return start, stop


def scoped(db, ctx, start, stop, *columns):
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SET LOCAL statement_timeout = '3000ms'"))
    inv = m.Invoice
    query = select(*columns).where(
        scope(ctx, inv),
        inv.created_at >= start.astimezone(UTC),
        inv.created_at < stop.astimezone(UTC),
    )
    rows = db.execute(query.limit(LIMIT + 1)).all()
    if len(rows) > LIMIT:
        fail("Window exceeds 10,000 invoices. Choose a shorter period.", 422)
    return rows


@router.get("/analytics/ask")
def ask(
    question: str = Query(max_length=96), ctx=Depends(context), db: Session = Depends(database)
):
    permit(ctx, "owner", "manager", "accountant")
    match = QUESTION.fullmatch(" ".join(question.casefold().split()))
    if not match:
        fail(
            "Try net sales, gross sales, invoices or refunds for today, yesterday or the last 1–31 days.",
            422,
        )
    metric, window, days = match.groups()
    start, stop = period(int(days or 1), window == "yesterday")
    inv = m.Invoice
    rows = scoped(db, ctx, start, stop, inv.total_minor, inv.refunded_minor)
    gross = sum(row.total_minor for row in rows)
    returned = sum(row.refunded_minor for row in rows)
    values = {
        "net sales": gross - returned,
        "gross sales": gross,
        "refunds": returned,
        "invoices": len(rows),
    }
    return {
        "metric": metric,
        "value": values[metric],
        "unit": "count" if metric == "invoices" else "INR minor",
        "filters": {
            "issued_from": start,
            "before": stop,
            "timezone": IST.key,
            "stores": "assigned" if ctx.stores is not None else "all accessible",
        },
        "as_of": m.now(),
        "limitations": "Issued invoices including tax. Returns are attributed to the original sale using current refund totals. Includes unpaid invoices.",
    }


class Rule(s.Input):
    field: Literal["recency_days", "frequency", "monetary_minor"]
    operator: Literal["at_least", "at_most"]
    value: int = Field(ge=0, le=10**15, strict=True)


class Segment(s.Input):
    name: str = Field(min_length=1, max_length=80)
    days: int = Field(ge=1, le=365, strict=True)
    rules: list[Rule] = Field(min_length=1, max_length=6)


def members(db, ctx, segment):
    start, stop = period(segment.days)
    inv = m.Invoice
    rows = scoped(
        db, ctx, start, stop, inv.customer_id, inv.created_at, inv.total_minor, inv.refunded_minor
    )
    stats = {}
    for row in rows:
        net = row.total_minor - row.refunded_minor
        if not row.customer_id or net <= 0:
            continue
        at = row.created_at
        day = (at if at.tzinfo else at.replace(tzinfo=UTC)).astimezone(IST).date()
        values = stats.setdefault(
            row.customer_id, dict(recency_days=segment.days, frequency=0, monetary_minor=0)
        )
        values["recency_days"] = min(
            values["recency_days"], (stop.astimezone(IST).date() - day).days
        )
        values["frequency"] += 1
        values["monetary_minor"] += net
    selected = [
        {"customer_id": key, **values}
        for key, values in sorted(stats.items())
        if all(
            (values[r.field] >= r.value if r.operator == "at_least" else values[r.field] <= r.value)
            for r in segment.rules
        )
    ]
    return {
        "count": len(selected),
        "sample": selected[:50],
        "window_start": start.isoformat(),
        "as_of": stop.isoformat(),
        "timezone": IST.key,
    }


def manage(ctx):
    permit(ctx, "owner", "manager")
    require_all_stores(ctx)


@router.post("/segments/preview")
def preview(data: Segment, ctx=Depends(context), db: Session = Depends(database)):
    manage(ctx)
    audit(db, ctx, "segment.preview", ctx.tenant.id)
    return members(db, ctx, data)


@router.post("/segments", status_code=201)
def save(data: Segment, ctx=Depends(context), db: Session = Depends(database)):
    manage(ctx)
    result = members(db, ctx, data)
    row = m.VerticalRecord(
        tenant_id=ctx.tenant.id,
        kind="rfm_segment",
        reference=data.name,
        status="active",
        details={
            "definition": data.model_dump(),
            "last_count": result["count"],
            "as_of": result["as_of"],
        },
    )
    db.add(row)
    db.flush()
    audit(db, ctx, "segment.saved", row.id)
    return {"id": row.id, **result}


@router.get("/segments")
def segments(
    ctx=Depends(context), db: Session = Depends(database), offset: int = Query(default=0, ge=0)
):
    manage(ctx)
    audit(db, ctx, "segment.list", ctx.tenant.id)
    table = m.VerticalRecord
    return [
        {"id": r.id, **r.details}
        for r in db.scalars(
            select(table)
            .where(scope(ctx, table), table.kind == "rfm_segment")
            .order_by(table.created_at.desc(), table.id)
            .offset(offset)
            .limit(100)
        )
    ]


@router.post("/segments/{segment_id}/refresh")
def refresh(segment_id: str, ctx=Depends(context), db: Session = Depends(database)):
    manage(ctx)
    table = m.VerticalRecord
    row = db.scalar(
        select(table)
        .where(scope(ctx, table), table.kind == "rfm_segment", table.id == segment_id)
        .with_for_update()
    )
    if row is None:
        fail("Unknown segment", 404)
    result = members(db, ctx, Segment.model_validate(row.details["definition"]))
    row.details = {**row.details, "last_count": result["count"], "as_of": result["as_of"]}
    audit(db, ctx, "segment.refresh", row.id)
    return result


@router.get("/analytics/trading")
def trading(
    days: int = Query(default=7, ge=1, le=31), ctx=Depends(context), db: Session = Depends(database)
):
    """Issued sales, cash tender, cohort and SKU performance over the same window."""
    from collections import defaultdict
    from decimal import Decimal

    from .domain import minor

    permit(ctx, "owner", "manager", "accountant")
    start, stop = period(days)
    inv = m.Invoice
    rows = scoped(
        db,
        ctx,
        start,
        stop,
        inv.id,
        inv.created_at,
        inv.customer_id,
        inv.store_id,
        inv.total_minor,
        inv.refunded_minor,
        inv.subtotal_minor,
        inv.snapshot,
    )

    def buckets():
        return defaultdict(lambda: dict(invoices=0, gross_minor=0, net_minor=0))

    daily, hourly, stores = buckets(), buckets(), buckets()
    skus = {}
    movements = m.Stock
    issued = select(inv.id).where(
        scope(ctx, inv),
        inv.created_at >= start.astimezone(UTC),
        inv.created_at < stop.astimezone(UTC),
    )
    costs = {
        (mvt.reference, mvt.product_id): mvt.value_minor
        for mvt in db.execute(
            select(movements.reference, movements.product_id, movements.value_minor).where(
                scope(ctx, movements), movements.reason == "sale", movements.reference.in_(issued)
            )
        )
    }
    customers = {
        row.customer_id for row in rows if row.customer_id and row.total_minor > row.refunded_minor
    }
    returning = (
        set(
            db.scalars(
                select(inv.customer_id)
                .distinct()
                .where(
                    scope(ctx, inv),
                    inv.created_at < start.astimezone(UTC),
                    inv.customer_id.in_(customers),
                    inv.total_minor > inv.refunded_minor,
                )
            )
        )
        if customers
        else set()
    )
    cash = 0
    for row in rows:
        when = row.created_at
        when = (when if when.tzinfo else when.replace(tzinfo=UTC)).astimezone(IST)
        for bucket in (
            daily[when.date().isoformat()],
            hourly[when.strftime("%H")],
            stores[row.store_id],
        ):
            bucket["invoices"] += 1
            bucket["gross_minor"] += row.total_minor
            bucket["net_minor"] += row.total_minor - row.refunded_minor
        if row.snapshot["tender"] == "cash":
            cash += row.total_minor
        for line in row.snapshot["lines"]:
            sku = skus.setdefault(
                line["sku"], {"sku": line["sku"], "issued_minor": 0, "margin_minor": 0}
            )
            sku["issued_minor"] += line["taxable_minor"]
            cost = costs.get((row.id, line["product_id"]))
            if cost is None:
                sku["margin_minor"] = None
            elif sku["margin_minor"] is not None:
                sku["margin_minor"] += line["taxable_minor"] + cost
    gross = sum(row.total_minor for row in rows)
    returns = sum(row.refunded_minor for row in rows)
    return {
        "issued_from": start,
        "before": stop,
        "timezone": IST.key,
        "invoices": len(rows),
        "gross_minor": gross,
        "issued_revenue_before_returns_minor": sum(row.subtotal_minor for row in rows),
        "cash_tendered_minor": cash,
        "refunds_minor": returns,
        "net_minor": gross - returns,
        "gross_aov_minor": minor(Decimal(gross) / len(rows)) if rows else None,
        "new_customers": len(customers - returning),
        "returning_customers": len(returning),
        "daily": dict(sorted(daily.items())),
        "hourly": dict(sorted(hourly.items())),
        "stores": stores,
        "top_skus": sorted(skus.values(), key=lambda val: (-val["issued_minor"], val["sku"]))[:20],
    }
