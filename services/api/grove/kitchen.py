"""Store-scoped kitchen orders. Preview checks do not post sales or stock."""

from typing import Literal

from fastapi import APIRouter, Depends, Header, Query
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db as m
from .auth import context, database, permit, scope
from .domain import audit, fail, request_digest
from .schemas import STATE_CODE, Input, Sale, SaleLine

router = APIRouter(prefix="/api/v1/kitchen", tags=["Kitchen"])


class Ticket(Input):
    table: str = Field(min_length=1, max_length=40)
    store_id: str
    lines: list[SaleLine] = Field(min_length=1, max_length=100)
    place_of_supply: str = Field(pattern=STATE_CODE)


def details(ticket):
    return {
        "id": ticket.id,
        "state": ticket.status,
        "table": ticket.details["table"],
        "store_id": ticket.details["store_id"],
        "items": ticket.details["items"],
    }


def authorize(ctx, db, store_id):
    from .modules import check_enabled

    permit(ctx, "owner", "manager", "cashier")
    check_enabled(db, ctx, "restaurant")
    if not db.scalar(select(m.Store.id).where(scope(ctx, m.Store), m.Store.id == store_id)):
        fail("Store not found", 404)


@router.post("/tickets", status_code=201)
def open_ticket(
    data: Ticket,
    idempotency_key: str = Header(min_length=8, max_length=100),
    ctx=Depends(context),
    db: Session = Depends(database),
):
    from .main import price_cart

    authorize(ctx, db, data.store_id)
    fingerprint = request_digest({"actor": ctx.user.id, "ticket": data.model_dump(mode="json")})
    previous = db.scalar(
        select(m.VerticalRecord).where(
            scope(ctx, m.VerticalRecord),
            m.VerticalRecord.kind == "kitchen_ticket",
            m.VerticalRecord.reference == idempotency_key,
        )
    )
    if previous:
        if previous.details["hash"] != fingerprint:
            fail("Ticket key already used", 409)
        return details(previous)
    sale = Sale(**data.model_dump(exclude={"table"}))
    totals, _ = price_cart(sale, ctx, db)
    row = m.VerticalRecord(
        tenant_id=ctx.tenant.id,
        kind="kitchen_ticket",
        reference=idempotency_key,
        details={
            "table": data.table,
            "hash": fingerprint,
            "store_id": data.store_id,
            "total_minor": totals["total_minor"],
            "items": [
                {k: line[k] for k in ("name", "unit", "quantity", "sku")}
                for line in totals["lines"]
            ],
        },
    )
    db.add(row)
    db.flush()
    audit(db, ctx, "kitchen.opened", row.id)
    return details(row)


@router.get("/tickets")
def active(store_id: str, ctx=Depends(context), db: Session = Depends(database)):
    authorize(ctx, db, store_id)
    return [
        details(t)
        for t in db.scalars(
            select(m.VerticalRecord)
            .where(
                scope(ctx, m.VerticalRecord),
                m.VerticalRecord.kind == "kitchen_ticket",
                m.VerticalRecord.details["store_id"].as_string() == store_id,
                m.VerticalRecord.status.in_(("open", "preparing", "ready")),
            )
            .order_by(m.VerticalRecord.created_at, m.VerticalRecord.id)
            .limit(100)
        )
    ]


def get_ticket(db, ctx, ticket_id):
    ticket = db.scalar(
        select(m.VerticalRecord).where(
            scope(ctx, m.VerticalRecord),
            m.VerticalRecord.id == ticket_id,
            m.VerticalRecord.kind == "kitchen_ticket",
        )
    )
    if ticket is None:
        fail("Ticket not found", 404)
    authorize(ctx, db, ticket.details["store_id"])
    return ticket


@router.post("/tickets/{ticket_id}/state")
def transition(
    ticket_id: str,
    state: Literal["preparing", "ready", "served", "cancelled"],
    ctx=Depends(context),
    db: Session = Depends(database),
):
    ticket = get_ticket(db, ctx, ticket_id)
    if state != ticket.status:
        transitions = {
            "open": {"preparing", "cancelled"},
            "preparing": {"ready", "cancelled"},
            "ready": {"served", "cancelled"},
        }
        if state not in transitions.get(ticket.status, set()):
            fail("Invalid kitchen transition", 409)
        ticket.status = state
        audit(db, ctx, "kitchen." + state, ticket.id)
    return details(ticket)


@router.get("/tickets/{ticket_id}/split")
def check(
    ticket_id: str,
    guests: int = Query(ge=2, le=30),
    ctx=Depends(context),
    db: Session = Depends(database),
):
    ticket = get_ticket(db, ctx, ticket_id)
    if ticket.status == "cancelled":
        fail("Cancelled ticket", 409)
    amount, extra = divmod(ticket.details["total_minor"], guests)
    return {
        "provisional": True,
        "currency": "INR",
        "shares_minor": [amount + int(i < extra) for i in range(guests)],
    }
