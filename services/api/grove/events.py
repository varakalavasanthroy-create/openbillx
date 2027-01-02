"""One durable, pull-based local consumer. Never forwards to a provider."""

from datetime import UTC, datetime
from typing import Literal, get_args

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db as m
from . import schemas as s
from .auth import context, database, permit, scope
from .domain import audit, fail

Topic = Literal[
    "tenant.created", "consent.changed", "membership.revoked",
    "invoice.issued", "receipt.claimed", "invoice.corrected",
]
router = APIRouter(prefix="/api/v1/events")


class Change(s.Input):
    version: Literal[1]
    event_id: str
    request_id: str | None = None
    topic: Topic
    resource_id: str
    occurred_at: datetime


def enqueue(db, tenant_id: str, topic: Topic, resource_id: str):
    # A revocation can follow re-grant of the same membership.
    event = m.uid()
    db.add(
        m.Outbox(
            id=event,
            topic=topic,
            tenant_id=tenant_id,
            payload={"version": 1, "resource_id": resource_id},
            dedup_key=f"{topic}:{event}",
        )
    )


def stream(ctx):
    permit(ctx, "owner")
    table = m.Outbox
    return select(table).where(scope(ctx, table), table.topic.in_(get_args(Topic)))


@router.post("/pull")
def pull(ctx=Depends(context), db: Session = Depends(database)) -> list[Change]:
    table = m.Outbox
    result = []
    for row in db.scalars(
        stream(ctx)
        .where(table.state == "pending")
        .order_by(table.created_at, table.id)
        .limit(100)
        .with_for_update()
    ):
        row.attempts += 1
        # The checkout producer persisted invoice_id before the public feed
        # included issuance. Project that older shape without mutating it.
        data: dict = row.payload
        if row.topic == "invoice.issued" and "invoice_id" in data:
            data = {"version": 1, "resource_id": data["invoice_id"]}
        result.append(
            Change(
                **data,
                topic=row.topic,
                event_id=row.id,
                request_id=row.request_id,
                occurred_at=row.created_at.replace(tzinfo=UTC)
                if not row.created_at.tzinfo
                else row.created_at,
            )
        )
    return result


@router.post("/{event_id}/ack")
def acknowledge(event_id: str, ctx=Depends(context), db: Session = Depends(database)):
    row = db.scalar(stream(ctx).where(m.Outbox.id == event_id).with_for_update())
    if not row:
        fail("Unknown event", 404)
    if not row.attempts:
        fail("Pull the event before acknowledging", 409)
    if row.state != "acknowledged":
        row.state = "acknowledged"
        audit(db, ctx, "event.acknowledged", row.id)
    return {"acknowledged": True}
