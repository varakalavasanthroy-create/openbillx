import json

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from .. import db as m
from .. import modules
from .. import schemas as s
from ..auth import context, database, permit, require_all_stores, scope
from ..domain import audit, fail
from ..http_helpers import listed, output
from ..store_operations import create_order, receive_order

router = APIRouter()


@router.get("/api/v1/suppliers")
def suppliers(ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "inventory")
    return listed(db, m.Supplier, ctx)


@router.post("/api/v1/suppliers", status_code=201)
def supplier_create(data: s.SupplierInput, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "inventory")
    row = m.Supplier(tenant_id=ctx.tenant.id, **data.model_dump())
    db.add(row)
    db.flush()
    return output(row)


@router.get("/api/v1/purchases")
def purchases(ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "inventory")
    return listed(db, m.Purchase, ctx)


@router.post("/api/v1/purchases", status_code=201)
def purchase_create(
    data: s.PurchaseInput,
    idempotency_key: str | None = Header(default=None, min_length=8, max_length=100),
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    return create_order(db, ctx, data, idempotency_key)


@router.post("/api/v1/purchases/{purchase_id}/receive")
def receive_purchase(purchase_id: str, ctx=Depends(context), db: DbSession = Depends(database)):
    return receive_order(db, ctx, purchase_id)


@router.get("/api/v1/verticals")
def verticals(ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager")
    require_all_stores(ctx)
    return [
        output(row)
        for row in db.scalars(
            select(m.VerticalRecord)
            .where(
                scope(ctx, m.VerticalRecord),
                m.VerticalRecord.kind.in_(modules.snapshot(modules.settings(db, ctx)).enabled),
            )
            .order_by(m.VerticalRecord.created_at.desc())
            .limit(100)
        )
    ]


@router.post("/api/v1/verticals", status_code=201)
def vertical_create(data: s.VerticalInput, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager")
    require_all_stores(ctx)
    modules.check_enabled(db, ctx, data.kind)
    if len(json.dumps(data.details)) > 10000:
        fail("Details too large")
    row = m.VerticalRecord(tenant_id=ctx.tenant.id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, ctx, "vertical.record_created", row.id)
    return output(row)
