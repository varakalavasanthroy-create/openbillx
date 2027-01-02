"""Append-only cash shift journal, scoped to the active operator session and store."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query
from pydantic import Field
from sqlalchemy import exists, select
from sqlalchemy.orm import Session, aliased

from . import db as m
from .auth import context, database, permit
from .domain import digest, fail
from .schemas import Input
from .store_operations import append_event, replay, resource
from .store_operations_models import InventoryEvent as Event

router = APIRouter(prefix="/api/v1/register-shifts", tags=["Register shifts"])
Key = Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[a-zA-Z0-9._:-]{8,80}$")]
Cash = Annotated[int, Field(strict=True, ge=0, le=10**12)]


class Opening(Input):
    store_id: str
    register_name: str = Field(
        alias="register", min_length=1, max_length=48, pattern=r"^[^\p{Cc}]+$"
    )
    opening_minor: Cash


class Closing(Input):
    counted_minor: Cash
    note: str = Field(default="", max_length=300)


class Review(Input):
    note: str = Field(min_length=3, max_length=300)


def openings(ctx, store=None):
    query = select(Event).where(Event.tenant_id == ctx.tenant.id, Event.kind == "shift_open")
    if store:
        query = query.where(Event.payload["store"].as_string() == store)
    return query


def active(ctx, store):
    closed = aliased(Event)
    return openings(ctx, store).where(
        ~exists().where(
            closed.tenant_id == ctx.tenant.id,
            closed.resource_id == Event.id,
            closed.kind == "shift_close",
        )
    )


def access(db, ctx, key):
    row = db.scalar(openings(ctx).where(Event.id == key))
    if not row:
        fail("Shift not found", 404)
    resource(db, m.Store, row.payload["store"], ctx)
    if row.actor_id != ctx.user.id:
        permit(ctx, "owner", "manager")
    return row


def belongs(db, ctx, row):
    return row.actor_id == ctx.user.id and row.payload["session"] == db.info["register_session"]


def current(db, ctx, store):
    return db.scalar(
        active(ctx, store).where(
            Event.actor_id == ctx.user.id,
            Event.payload["session"].as_string() == db.info["register_session"],
        )
    )


def summarize(db, ctx, row):
    from .main import encoded

    events = db.scalars(
        select(Event).where(
            Event.tenant_id == ctx.tenant.id,
            Event.resource_id == row.id,
            Event.kind.in_(["shift_cash", "shift_payout", "shift_close", "shift_review"]),
        )
    )
    sales = paid = 0
    closing = review = None
    for event in events:
        if event.kind == "shift_cash":
            sales += event.payload["amount"]
        elif event.kind == "shift_payout":
            paid += event.payload["amount"]
        elif event.kind == "shift_close":
            closing = event
        else:
            review = event
    own = belongs(db, ctx, row)
    summary = dict(
        id=row.id,
        register=row.payload["register"],
        opened_at=encoded(row.created_at),
        opening_minor=row.payload["opening"],
        this_session=own,
        state="open",
        can_review=False,
    )
    expected = row.payload["opening"] + sales - paid
    if ctx.role != "cashier" or closing:
        summary.update(cash_sales_minor=sales, paid_out_minor=paid, expected_minor=expected)
    if closing:
        counted = closing.payload["counted_minor"]
        summary.update(
            state="closed",
            closed_at=encoded(closing.created_at),
            counted_minor=counted,
            difference_minor=counted - expected,
            note=closing.payload["note"],
            can_review=ctx.role in ("owner", "manager")
            and ctx.user.id not in (row.actor_id, closing.actor_id),
        )
    if review:
        summary.update(
            state="reviewed",
            review_note=review.payload["note"],
            reviewed_at=encoded(review.created_at),
            can_review=False,
        )
    return summary


def record_cash(db, ctx, store, source, amount, *, payout=False):
    """Called once in the original issue or payout transaction, never on replay."""
    row = current(db, ctx, store)
    if row:
        kind = "shift_payout" if payout else "shift_cash"
        append_event(
            db,
            ctx,
            "register." + kind + "." + source,
            digest(source),
            kind,
            row.id,
            {"amount": amount, "source": source},
        )


@router.get("")
def list_shifts(
    store_id: str,
    offset: int = Query(0, ge=0),
    ctx=Depends(context),
    db: Session = Depends(database),
):
    permit(ctx, "owner", "manager", "cashier")
    resource(db, m.Store, store_id, ctx)
    query = openings(ctx, store_id)
    if ctx.role == "cashier":
        query = query.where(Event.actor_id == ctx.user.id)
    rows = db.scalars(
        query.order_by(Event.created_at.desc(), Event.id).offset(offset).limit(21)
    ).all()
    opened = current(db, ctx, store_id)
    return {
        "active": summarize(db, ctx, opened) if opened else None,
        "rows": [summarize(db, ctx, r) for r in rows[:20]],
        "more": len(rows) > 20,
    }


def prior(db, ctx, key, kind, body):
    # Namespace the request separately from purchase, transfer and sale events.
    return replay(db, ctx, "drawer." + key, kind, body)


@router.post("", status_code=201)
def start(
    data: Opening, idempotency_key: Key, ctx=Depends(context), db: Session = Depends(database)
):
    permit(ctx, "owner", "manager", "cashier")
    resource(db, m.Store, data.store_id, ctx)
    payload = {
        "session": db.info["register_session"],
        "register": data.register_name,
        "opening": data.opening_minor,
        "store": data.store_id,
    }
    saved, fingerprint = prior(db, ctx, idempotency_key, "shift_open", payload)
    if saved:
        return summarize(db, ctx, saved)
    if current(db, ctx, data.store_id):
        fail("Close the current shift first", 409)
    if any(
        r.payload["register"].casefold() == data.register_name.casefold()
        for r in db.scalars(active(ctx, data.store_id))
    ):
        fail("This register already has an open shift", 409)
    identifier = m.uid()
    row = append_event(
        db,
        ctx,
        "drawer." + idempotency_key,
        fingerprint,
        "shift_open",
        identifier,
        payload,
        identifier,
    )
    db.flush()
    return summarize(db, ctx, row)


@router.post("/{shift_id}/close")
def close(
    shift_id: str,
    data: Closing,
    idempotency_key: Key,
    ctx=Depends(context),
    db: Session = Depends(database),
):
    permit(ctx, "owner", "manager", "cashier")
    row = access(db, ctx, shift_id)
    payload = data.model_dump()
    saved, fingerprint = prior(db, ctx, idempotency_key, "shift_close", {"id": shift_id, **payload})
    if saved:
        return summarize(db, ctx, row)
    if not belongs(db, ctx, row):
        permit(ctx, "owner", "manager")
        if len(data.note) < 3:
            fail("Explain why a supervisor is closing another session", 422)
    if summarize(db, ctx, row)["state"] != "open":
        fail("Shift is already closed", 409)
    append_event(db, ctx, "drawer." + idempotency_key, fingerprint, "shift_close", row.id, payload)
    db.flush()
    return summarize(db, ctx, row)


@router.post("/{shift_id}/review")
def review_shift(
    shift_id: str,
    data: Review,
    idempotency_key: Key,
    ctx=Depends(context),
    db: Session = Depends(database),
):
    permit(ctx, "owner", "manager")
    row = access(db, ctx, shift_id)
    saved, fingerprint = prior(
        db, ctx, idempotency_key, "shift_review", {"id": shift_id, **data.model_dump()}
    )
    previous = summarize(db, ctx, row)
    if saved:
        return previous
    if previous["state"] != "closed":
        fail("Only a closed, unreviewed shift can be reviewed", 409)
    if not previous["can_review"]:
        fail("A different supervisor must review the count", 403)
    append_event(
        db, ctx, "drawer." + idempotency_key, fingerprint, "shift_review", row.id, data.model_dump()
    )
    db.flush()
    return summarize(db, ctx, row)
