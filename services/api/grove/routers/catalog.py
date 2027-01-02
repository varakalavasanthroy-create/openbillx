from decimal import Decimal
from typing import TypedDict

from fastapi import APIRouter, Depends, Header, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from .. import catalog, costing, lots
from .. import db as m
from .. import schemas as s
from ..auth import context, database, permit, scope
from ..domain import audit, fail, stock_balance
from ..http_helpers import output, owned

router = APIRouter()


@router.get("/api/v1/products")
def products(
    q: str = "",
    store_id: str | None = None,
    offset: int = 0,
    limit: int = 100,
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    query = select(m.Product).where(
        m.Product.tenant_id == ctx.tenant.id, m.Product.active.is_(True)
    )
    if q:
        query = query.where(
            m.Product.name.contains(q, autoescape=True)
            | m.Product.sku.contains(q, autoescape=True)
            | (m.Product.barcode == q)
            | m.Product.variant_group.contains(q, autoescape=True)
        )
    if store_id:
        owned(db, m.Store, store_id, ctx)
    rows = db.scalars(
        query.order_by(m.Product.name, m.Product.id)
        .offset(max(0, offset))
        .limit(min(max(1, limit), 200))
    ).all()
    balances = catalog.page_stock(db, ctx, store_id, rows)
    return [
        {**output(row), "stock": balances.get(row.id, "0.000") if store_id else None}
        for row in rows
    ]


@router.post("/api/v1/products", status_code=201)
def create_product(data: s.ProductInput, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "inventory")
    aliases = [data.sku] + ([data.barcode] if data.barcode else [])
    if db.scalar(
        select(m.Product.id).where(
            scope(ctx, m.Product), m.Product.sku.in_(aliases) | m.Product.barcode.in_(aliases)
        )
    ):
        fail("SKU or barcode already in use", 409)
    row = m.Product(tenant_id=ctx.tenant.id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, ctx, "product.created", row.id)
    return output(row)


@router.post("/api/v1/inventory/adjust", status_code=201)
def stock_adjust(
    data: s.StockInput,
    ctx=Depends(context),
    db: DbSession = Depends(database),
    idempotency_key: str | None = Header(default=None, min_length=8, max_length=100),
):
    from ..store_operations import append_event, replay

    permit(ctx, "owner", "manager")
    owned(db, m.Store, data.store_id, ctx)
    product = owned(db, m.Product, data.product_id, ctx)
    if idempotency_key:
        previous, fingerprint = replay(
            db, ctx, idempotency_key, "adjustment_posted", data.model_dump(mode="json")
        )
        if previous:
            return previous.payload
    quantity = lots.convert(product, data.quantity, data.input_unit)
    if not quantity:
        fail("Enter a nonzero movement")
    batch, expiry = lots.select_lot(
        db,
        ctx,
        data.store_id,
        product,
        quantity,
        data.batch,
        data.expires_on.isoformat() if data.expires_on else None,
        allow_expired=True,
    )
    if stock_balance(db, ctx.tenant.id, data.store_id, data.product_id) + quantity < 0:
        fail("Adjustment would make stock negative", 409)
    row = m.Stock(
        tenant_id=ctx.tenant.id,
        store_id=data.store_id,
        product_id=data.product_id,
        quantity=quantity,
        batch=batch,
        expires_on=expiry,
        reason=data.reason,
    )
    costing.adjustment(db, ctx, product, row, data.unit_cost_minor)
    db.flush()
    audit(db, ctx, "stock.adjusted", row.id)
    response = jsonable_encoder(output(row))
    if idempotency_key:
        append_event(db, ctx, idempotency_key, fingerprint, "adjustment_posted", row.id, response)
    return response


class ValuationLine(TypedDict):
    product_id: str
    sku: str
    unit: str
    name: str
    quantity: str
    value_minor: int | None


@router.get("/api/v1/inventory/valuation")
def valuation(store_id: str, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "inventory", "accountant")
    owned(db, m.Store, store_id, ctx)
    rows = db.execute(
        select(
            m.Product.id,
            m.Product.name,
            m.Product.sku,
            m.Product.unit,
            func.sum(m.Stock.quantity),
            func.sum(m.Stock.value_minor),
        )
        .join(m.Stock, m.Stock.product_id == m.Product.id)
        .where(scope(ctx, m.Product), scope(ctx, m.Stock), m.Stock.store_id == store_id)
        .group_by(m.Product.id, m.Product.name, m.Product.sku, m.Product.unit)
        .order_by(m.Product.name, m.Product.id)
    )
    lines: list[ValuationLine] = [
        {
            "product_id": key,
            "name": name,
            "sku": sku,
            "unit": unit,
            "quantity": str(qty),
            "value_minor": value,
        }
        for key, name, sku, unit, qty, value in rows
    ]
    return {
        "lines": lines,
        "costed_value_minor": sum(line["value_minor"] or 0 for line in lines),
        "unvalued_products": sum(
            line["value_minor"] is None and Decimal(line["quantity"]) != 0 for line in lines
        ),
    }


@router.get("/api/v1/inventory/history")
def stock_history(
    offset: int = 0,
    store_id: str | None = None,
    product_id: str | None = None,
    batch: str | None = None,
    before_id: str | None = None,
    limit: int = Query(100, ge=1, le=200),
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    """Page through authorized stock movements, newest first. A cursor belongs to its filter."""
    permit(ctx, "owner", "manager", "inventory", "accountant")
    stock = m.Stock
    query = select(stock).where(scope(ctx, stock))
    if store_id is not None:
        owned(db, m.Store, store_id, ctx)
        query = query.where(stock.store_id == store_id)
    if product_id is not None:
        owned(db, m.Product, product_id, ctx)
        query = query.where(stock.product_id == product_id)
    if batch is not None:
        query = query.where(stock.batch == batch)
    if before_id is not None:
        if offset:
            fail("Use either a movement cursor or an offset", 422)
        cursor = db.scalar(query.where(stock.id == before_id))
        if cursor is None:
            fail("Record not found", 404)
        query = query.where(
            (stock.created_at < cursor.created_at)
            | ((stock.created_at == cursor.created_at) & (stock.id > cursor.id))
        )
    rows = db.scalars(
        query.order_by(stock.created_at.desc(), stock.id).offset(max(0, offset)).limit(limit)
    )
    return [{**output(row), "quantity_text": format(row.quantity, ".3f")} for row in rows]


@router.post("/api/v1/inventory/transfer")
def transfer(
    data: s.StockInput,
    destination: str,
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    permit(ctx, "owner", "manager", "inventory")
    owned(db, m.Store, destination, ctx)
    owned(db, m.Store, data.store_id, ctx)
    product = owned(db, m.Product, data.product_id, ctx)
    data.quantity = lots.convert(product, data.quantity, data.input_unit)
    if data.quantity <= 0 or destination == data.store_id:
        fail("Transfer needs positive quantity and distinct stores")
    if stock_balance(db, ctx.tenant.id, data.store_id, data.product_id) < data.quantity:
        fail("Insufficient stock", 409)
    if data.unit_cost_minor is not None:
        fail("Transfer value follows the source stock")
    batch, expiry = lots.select_lot(
        db,
        ctx,
        data.store_id,
        product,
        -data.quantity,
        data.batch,
        data.expires_on.isoformat() if data.expires_on else None,
    )
    value = lots.value(db, ctx, data.store_id, product, batch, -data.quantity)
    ref = m.uid()
    for store, quantity in [
        (data.store_id, -data.quantity),
        (destination, data.quantity),
    ]:
        db.add(
            m.Stock(
                tenant_id=ctx.tenant.id,
                product_id=data.product_id,
                store_id=store,
                quantity=quantity,
                reason=data.reason,
                reference=ref,
                batch=batch,
                expires_on=expiry,
                value_minor=value if quantity < 0 or value is None else -value,
            )
        )
    audit(db, ctx, "stock.transferred", ref)
    return {"reference": ref}
