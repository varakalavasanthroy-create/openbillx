"""Versioned store defaults. Existing invoices never read current preferences."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db as m
from .auth import context, database, permit
from .domain import fail
from .engagement import settings
from .schemas import Input
from .store_operations import Key, append_event, replay, resource
from .store_operations_models import InventoryEvent as Event

router = APIRouter(prefix="/api/v1/stores", tags=["Store preferences"])


class Defaults(Input):
    revision: int = Field(ge=0, strict=True)
    language: Literal["en", "te", "ta", "hi"] = "en"
    paper: Literal["58", "80"] = "80"
    footer: str = Field(default="", max_length=64, pattern=r"^[^\p{Cc}]*$")
    low_stock_alerts: bool = True
    default_tax_bps: int = Field(default=0, ge=0, le=10000, strict=True)
    price_includes_tax: bool = False


def current(db, ctx, store):
    payload = db.scalar(
        select(Event.payload)
        .where(
            Event.tenant_id == ctx.tenant.id,
            Event.kind == "store_defaults",
            Event.resource_id == store,
        )
        .order_by(Event.payload["revision"].as_integer().desc())
        .limit(1)
    )
    return payload or Defaults(revision=0).model_dump()


def receipt_template(db, ctx, store):
    values = current(db, ctx, store)
    return {name: values[name] for name in ("revision", "language", "paper", "footer")}


@router.get("/{store_id}/preferences")
def read(store_id: str, ctx=Depends(context), db: Session = Depends(database)):
    resource(db, m.Store, store_id, ctx)
    return {
        "store_id": store_id,
        "state_code": ctx.tenant.state_code,
        **current(db, ctx, store_id),
        "messaging": settings(db, ctx)["state"],
    }


@router.put("/{store_id}/preferences")
def update(
    store_id: str,
    data: Defaults,
    idempotency_key: Key,
    ctx=Depends(context),
    db: Session = Depends(database),
):
    permit(ctx, "owner")
    resource(db, m.Store, store_id, ctx)
    body = {"store_id": store_id, **data.model_dump()}
    previous, fingerprint = replay(db, ctx, idempotency_key, "store_defaults", body)
    if previous:
        return previous.payload
    if current(db, ctx, store_id)["revision"] != data.revision:
        fail("This store changed. Reload preferences before editing.", 409)
    values = {**data.model_dump(), "revision": data.revision + 1}
    append_event(db, ctx, idempotency_key, fingerprint, "store_defaults", store_id, values)
    return values
