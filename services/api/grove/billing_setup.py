"""Owner-only store setup. Issued seller identity is immutable through this interface."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import db as m
from .auth import context, database, permit
from .domain import fail, valid_gstin
from .schemas import STATE_CODE, Input
from .store_operations import Key, append_event, event_query, replay, resource
from .store_operations_models import InventoryEvent as Event

router = APIRouter(prefix="/api/v1/billing-setup", tags=["Merchant onboarding"])


class Setup(Input):
    name: str = Field(min_length=1, max_length=120, pattern=r"^[^\p{Cc}]+$")
    address: str = Field(min_length=3, max_length=500, pattern=r"^[^\p{Cc}]+$")
    state_code: str = Field(pattern=STATE_CODE)
    gstin: str | None = Field(default=None, pattern=r"^[0-9A-Z]{15}$")
    currency: Literal["INR"]
    series: Literal["fiscal_merchant"]
    confirmed: Literal[True]


def configured(db, ctx):
    return db.scalar(
        event_query(ctx).where(Event.kind == "billing_setup", Event.resource_id == ctx.tenant.id)
    )


@router.get("/{store_id}")
def read(store_id: str, ctx=Depends(context), db: Session = Depends(database)):
    permit(ctx, "owner")
    store = resource(db, m.Store, store_id, ctx)
    return {
        "business": ctx.tenant.name,
        "name": store.name,
        "address": store.address,
        "state_code": ctx.tenant.state_code,
        "gstin": ctx.tenant.gstin,
        "currency": "INR",
        "series": "fiscal_merchant",
        "locked": bool(ctx.tenant.sequence or configured(db, ctx)),
    }


@router.put("/{store_id}")
def setup(
    store_id: str,
    data: Setup,
    idempotency_key: Key,
    ctx=Depends(context),
    db: Session = Depends(database),
):
    permit(ctx, "owner")
    store = resource(db, m.Store, store_id, ctx)
    body = {"store_id": store.id, **data.model_dump()}
    old, fp = replay(db, ctx, idempotency_key, "billing_setup", body)
    if old:
        return old.payload
    if ctx.tenant.sequence or configured(db, ctx):
        fail("Billing setup is locked. Use a reviewed registration change process.", 409)
    if data.gstin and (not valid_gstin(data.gstin) or not data.gstin.startswith(data.state_code)):
        fail("Check the GSTIN checksum and seller state")
    open_draft = (
        select(Event.resource_id)
        .where(Event.tenant_id == ctx.tenant.id, Event.kind == "pos_draft")
        .group_by(Event.resource_id)
        .having(
            func.count().filter(Event.payload["state"].as_string().in_(["issued", "voided"])) == 0
        )
        .limit(1)
    )
    if db.scalar(open_draft):
        fail("Void open drafts before changing billing identity", 409)
    ctx.tenant.gstin = data.gstin
    ctx.tenant.state_code = data.state_code
    store.name = data.name
    store.address = data.address
    result = {"business": ctx.tenant.name, "locked": True, **body}
    append_event(db, ctx, idempotency_key, fp, "billing_setup", ctx.tenant.id, result)
    return result
