"""Per-store moving average. A null value denotes quantity-only stock."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from .db import Stock
from .domain import entry, fail, minor, post


def valuation(db, ctx, store_id, product_id):
    return db.execute(
        select(func.sum(Stock.quantity), func.sum(Stock.value_minor)).where(
            Stock.tenant_id == ctx.tenant.id,
            Stock.store_id == store_id,
            Stock.product_id == product_id,
        )
    ).one()


def average(db, ctx, store_id, product, delta):
    if not product.track_cost:
        return None
    return average_value(*valuation(db, ctx, store_id, product.id), delta)


def average_value(quantity, value, delta):
    if not quantity or value is None or quantity + delta < 0:
        fail("A costed adjustment is required when there is no stock", 409)
    return minor(Decimal(value) * delta / quantity)


def record_value(db, ctx, stock, value, counterpart):
    db.add(stock)
    if value is None:
        return
    if datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat() <= ctx.tenant.locked_through:
        fail("Accounting period is locked", 409)
    stock.value_minor = value
    if not value or not counterpart:
        return
    db.flush()
    debit, credit = ("inventory", counterpart) if value > 0 else (counterpart, "inventory")
    post(
        db,
        ctx.tenant.id,
        "stock:" + stock.id,
        [entry(debit, debit=abs(value)), entry(credit, credit=abs(value))],
    )


def adjustment(db, ctx, product, stock, unit_cost):
    if unit_cost is not None:
        if not product.track_cost or stock.quantity <= 0:
            fail("Enter unit cost only for additions to costed products")
        value = minor(stock.quantity * unit_cost)
    else:
        from .lots import value as batch_value

        value = batch_value(db, ctx, stock.store_id, product, stock.batch, stock.quantity)
    record_value(db, ctx, stock, value, "inventory_adjustment")


def restore_cost(db, ctx, stock, invoice_id, previous):
    original = db.scalar(
        select(Stock).where(
            Stock.tenant_id == ctx.tenant.id,
            Stock.product_id == stock.product_id,
            Stock.store_id == stock.store_id,
            Stock.reference == invoice_id,
            Stock.reason == "sale",
            Stock.quantity < 0,
        )
    )
    if original is None or original.value_minor is None:
        db.add(stock)
        return
    cost = Decimal(original.value_minor)
    value = minor(cost * (previous + stock.quantity) / original.quantity) - minor(
        cost * previous / original.quantity
    )
    record_value(db, ctx, stock, value, "cost_of_goods_sold")
