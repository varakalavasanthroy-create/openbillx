"""Review-only daily demand estimates using completed, gross sales days."""

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import db as m
from .auth import context, database, permit, scope
from .domain import audit, fail, minor
from .insights import IST, LIMIT

router = APIRouter(prefix="/api/v1/analytics", tags=["Demand review"])
METHODS = ("prior_week", "seven_day_mean", "weekday_smoothing")


def estimates(past: list[int]) -> dict[str, int]:
    """Freeze all predictors before looking at the next observation."""
    if len(past) < 28:
        raise ValueError("Four complete weeks are required")
    weekly = past[-28::7]
    # Exponential smoothing on the same weekday, fixed alpha = 0.5.
    smooth = Decimal(weekly[0])
    for observation in weekly[1:]:
        smooth = (smooth + observation) / 2
    return {
        "prior_week": past[-7],
        "seven_day_mean": minor(Decimal(sum(past[-7:])) / 7),
        "weekday_smoothing": minor(smooth),
    }


def evaluate(series: list[int]):
    if len(series) < 42 or sum(v > 0 for v in series) < 14 or not any(series[-14:]):
        return {
            "state": "insufficient_history",
            "days": len(series),
            "reason": "Need 42 completed days, at least 14 selling days and activity within the last 14 days.",
        }
    start = max(28, len(series) - 28)
    errors: dict[str, list[int]] = {name: [] for name in METHODS}
    for t in range(start, len(series)):
        for name, predicted in estimates(series[:t]).items():
            errors[name].append(abs(predicted - series[t]))
    actual = sum(series[start:])
    scores = {}
    for name, values in errors.items():
        scores[name] = {
            "mae": minor(Decimal(sum(values)) / len(values)),
            "wape_bps": minor(Decimal(sum(values)) * 10000 / actual) if actual else None,
            "p90_absolute_error": sorted(values)[(9 * len(values) - 1) // 10],
        }
    # Use the unrounded error. Ties prefer the simpler baseline.
    best = min(METHODS, key=lambda k: sum(errors[k]))
    value = estimates(series)[best]
    radius = sorted(errors[best])[(9 * len(errors[best]) - 1) // 10]
    return {
        "state": "estimate",
        "days": len(series),
        "method": best,
        "value": value,
        "lower": max(0, value - radius),
        "upper": value + radius,
        "rolling_origins": len(series) - start,
        "scores": scores,
    }


@router.get("/demand")
def demand(
    store_id: str = Query(min_length=1, max_length=32),
    product_id: str | None = Query(default=None, min_length=1, max_length=32),
    metric: Literal["gross_sales", "quantity"] = "gross_sales",
    ctx=Depends(context),
    db: Session = Depends(database),
):
    from .main import owned

    permit(ctx, "owner", "manager")
    owned(db, m.Store, store_id, ctx)
    if metric == "quantity" and not product_id:
        fail("Select one product to avoid adding unlike units", 422)
    product = owned(db, m.Product, product_id, ctx) if product_id else None
    day = m.now().astimezone(IST).date()
    stop = datetime.combine(day, time.min, IST)
    start = stop - timedelta(days=84)
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SET LOCAL statement_timeout = '3000ms'"))
    inv = m.Invoice
    query = (
        select(inv.created_at, inv.snapshot, inv.total_minor)
        .where(
            scope(ctx, inv),
            inv.store_id == store_id,
            inv.created_at >= start.astimezone(UTC),
            inv.created_at < stop.astimezone(UTC),
        )
        .order_by(inv.created_at, inv.id)
        .limit(LIMIT + 1)
    )
    observations = [0] * 84
    first = 84
    for i, (created, snapshot, total) in enumerate(
        db.execute(query.execution_options(yield_per=100))
    ):
        if i >= LIMIT:
            fail("Store exceeds the 10,000 invoice limit for a local estimate", 422)
        if snapshot.get("currency", "INR") != "INR":
            fail("Only INR sales are supported", 422)
        when = created if created.tzinfo else created.replace(tzinfo=UTC)
        index = (when.astimezone(IST).date() - start.date()).days
        if not product:
            observations[index] += total
            first = min(first, index)
            continue
        for line in snapshot["lines"]:
            if line["product_id"] != product_id:
                continue
            if metric == "quantity" and line["unit"] != product.unit:
                fail("Product unit changed. Review the historical units first.", 422)
            first = min(first, index)
            observations[index] += (
                minor(1000 * Decimal(line["quantity"]))
                if metric == "quantity"
                else line["total_minor"]
            )
    series = observations[first:]
    audit(db, ctx, "demand.review", store_id)
    return {
        "target": day,
        "through": day - timedelta(days=1),
        "store_id": store_id,
        "product_id": product_id,
        "metric": metric,
        "unit": product.unit if metric == "quantity" and product else "INR",
        "scale": 1000 if metric == "quantity" else 100,
        "calendar": {
            "timezone": "Asia/Kolkata",
            "weekday": day.isoweekday(),
            "festival_adjustment": False,
        },
        "limitations": "Gross issued sales only. Returns and today's sales are excluded. Missing days after the first sale count as zero. The range uses historical errors and cannot guarantee coverage.",
        "automatic_order": False,
        **evaluate(series),
    }
