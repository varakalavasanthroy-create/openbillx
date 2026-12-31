"""Per-lot quantity and carrying value, derived from the immutable stock journal."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import db as m
from .auth import context, database, permit, scope
from .costing import average_value
from .domain import fail

router = APIRouter(prefix="/api/v1/inventory", tags=["Inventory lots"])


def today():
    return datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()


def convert(product, quantity, unit):
    if unit is None or unit == product.unit:
        return quantity
    if not product.pack_unit or unit != product.pack_unit:
        fail("Use the product's base unit or configured pack")
    result = quantity * product.pack_size
    if abs(result) >= 10**12 or result != result.quantize(Decimal("0.001")):
        fail("Conversion exceeds the quantity range or needs more than three decimals")
    return result


def select_lot(
    db, ctx, store, product, delta, batch=None, expiry=None, *, allow_expired=False, automatic=False
):
    """Called under the tenant lock. A sale line draws from one traceable batch."""
    stock = m.Stock
    if not product.batch_tracking:
        if batch or expiry:
            fail("This product does not track batches")
        return None, None
    if delta == 0:
        fail("Enter a nonzero movement")
    if not batch and not (automatic and delta < 0):
        fail("Choose a batch for this product")
    if delta > 0:
        if not expiry:
            fail("A new receipt requires an expiry date")
        # Expiry is attached to a product and batch across the entire tenant.
        previous = db.scalar(
            select(stock.expires_on)
            .where(
                stock.tenant_id == ctx.tenant.id,
                stock.product_id == product.id,
                stock.batch == batch,
            )
            .limit(1)
        )
        if previous and previous != expiry:
            fail("Batch expiry does not match the original receipt", 409)
        if expiry < today() and not allow_expired:
            fail("Expired batches cannot be received as sellable stock", 409)
        return batch, expiry
    eligible = select(stock.batch, stock.expires_on).where(
        scope(ctx, stock),
        stock.store_id == store,
        stock.product_id == product.id,
        stock.batch.is_not(None),
    )
    if batch:
        eligible = eligible.where(stock.batch == batch)
    if not allow_expired:
        eligible = eligible.where(stock.expires_on >= today())
    chosen = db.execute(
        eligible.group_by(stock.batch, stock.expires_on)
        .having(func.sum(stock.quantity) >= -delta)
        .order_by(stock.expires_on, stock.batch)
        .limit(1)
    ).first()
    if not chosen:
        fail("No eligible batch has enough stock. Check the expiry and quantity.", 409)
    if expiry and chosen.expires_on != expiry:
        fail("Batch expiry changed", 409)
    return chosen.batch, chosen.expires_on


def balance(db, ctx, store, product, batch):
    s = m.Stock
    return db.execute(
        select(func.sum(s.quantity), func.sum(s.value_minor)).where(
            scope(ctx, s), s.store_id == store, s.product_id == product, s.batch == batch
        )
    ).one()


def value(db, ctx, store, product, batch, delta):
    if not product.track_cost:
        return None
    return average_value(*balance(db, ctx, store, product.id, batch), delta)


def sale_lots(db, ctx, data, products):
    selected = {}
    for line in data.lines:
        product = products[line.product_id]
        if line.batch or product.batch_tracking:
            selected[product.id] = select_lot(
                db, ctx, data.store_id, product, -line.quantity, line.batch, automatic=True
            )
    return selected


@router.get("/lots")
def report(
    store_id: str,
    category: str | None = None,
    expires_by: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    product_id: str | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    ctx=Depends(context),
    db: Session = Depends(database),
):
    from datetime import date

    from .main import owned

    permit(ctx, "owner", "manager", "inventory", "accountant")
    owned(db, m.Store, store_id, ctx)
    p, s = m.Product, m.Stock
    fields = [p.id, p.sku, p.name, p.category, p.unit, s.batch, s.expires_on]
    query = (
        select(*fields, func.sum(s.quantity), func.sum(s.value_minor))
        .join(s, s.product_id == p.id)
        .where(scope(ctx, p), scope(ctx, s), s.store_id == store_id)
    )
    if category is not None:
        query = query.where(p.category == category)
    if product_id:
        owned(db, p, product_id, ctx)
        query = query.where(p.id == product_id)
    if expires_by is not None:
        try:
            date.fromisoformat(expires_by)
        except ValueError:
            fail("Invalid expiry date", 422)
        query = query.where(s.expires_on <= expires_by)
    rows = db.execute(
        query.group_by(*fields)
        .order_by(s.expires_on.asc().nulls_last(), p.sku, s.batch)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    current = today()
    return {
        "as_of": current,
        "more": len(rows) > limit,
        "lines": [
            dict(
                product_id=key,
                sku=sku,
                name=name,
                category=group,
                unit=unit,
                batch=batch,
                expires_on=expiry,
                quantity=format(qty, ".3f"),
                value_minor=amount,
                expired=bool(expiry and expiry < current),
            )
            for key, sku, name, group, unit, batch, expiry, qty, amount in rows[:limit]
        ],
    }
