"""Tenant directory, review of possible duplicates and staff support inbox."""

import re
from collections import defaultdict
from datetime import UTC, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from . import db as m
from . import loyalty
from .auth import context, database, permit, require_all_stores, scope
from .domain import audit, fail, request_digest
from .engagement import manage, record
from .schemas import CustomerInput, Input

router = APIRouter(prefix="/api/v1/directory")


def canonical(value):
    address = value.strip().casefold()
    if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", address):
        return "email", address
    phone = re.sub(r"[ ().-]", "", address)
    if re.fullmatch(r"\+[1-9][0-9]{7,14}", phone):
        return "phone", phone
    return "other", address


def index(db, ctx):
    addresses = defaultdict(set)
    for cid, address in db.execute(
        select(m.Customer.id, m.Customer.contact).where(scope(ctx, m.Customer))
    ):
        if address:
            addresses[canonical(address)].add(cid)
    for contact in db.scalars(select(m.ContactChannel).where(scope(ctx, m.ContactChannel))):
        addresses[(contact.kind, contact.address)].add(contact.customer_id)
    return addresses


@router.get("")
def search(
    q: str = Query("", max_length=120),
    offset: int = Query(0, ge=0),
    ctx=Depends(context),
    db: Session = Depends(database),
):
    from .main import output, purchase_metrics

    manage(ctx)
    cond = scope(ctx, m.Customer)
    if q.strip():
        q = q.strip()
        cond &= or_(
            m.Customer.name.icontains(q, autoescape=True),
            m.Customer.tags.icontains(q, autoescape=True),
            m.Customer.contact.icontains(q, autoescape=True),
            m.Customer.id.in_(
                select(m.ContactChannel.customer_id).where(
                    scope(ctx, m.ContactChannel),
                    m.ContactChannel.address.icontains(q, autoescape=True),
                )
            ),
        )
    people = list(
        db.scalars(
            select(m.Customer)
            .where(cond)
            .order_by(m.Customer.name, m.Customer.id)
            .limit(50)
            .offset(offset)
        )
    )
    metrics = purchase_metrics(db, ctx, [c.id for c in people])
    result = []
    for person in people:
        count, last, total = metrics.get(person.id, (0, None, 0))
        result.append(
            {
                **output(person),
                "purchases": count,
                "last_purchase_on": last,
                "net_spend_minor": total,
            }
        )
    return result


class ImportBatch(Input):
    rows: list[CustomerInput] = Field(min_length=1, max_length=500)
    confirm: str | None = Field(None, min_length=64, max_length=64)


@router.post("/import")
def bulk(data: ImportBatch, ctx=Depends(context), db: Session = Depends(database)):
    permit(ctx, "owner")
    entries = index(db, ctx)
    seen = set()
    create = []
    skipped = []
    for i, line in enumerate(data.rows, 1):
        key = canonical(line.contact)
        if key[0] == "other" or key in seen or entries.get(key):
            skipped.append(
                {
                    "row": i,
                    "reason": "invalid" if key[0] == "other" else "duplicate",
                    "existing": sorted(entries.get(key, [])),
                }
            )
            continue
        create.append(line)
        seen.add(key)
    proof = request_digest([ctx.tenant.id, [row.model_dump() for row in data.rows], skipped])
    if data.confirm is not None:
        if proof != data.confirm:
            fail("Directory changed. Preview this batch again.", 409)
        for row in create:
            customer = m.Customer(tenant_id=ctx.tenant.id, **row.model_dump())
            db.add(customer)
            db.flush()
            record(db, ctx.tenant.id, customer.id, customer.id, "imported", ctx.user.id)
        audit(db, ctx, "directory.import", ctx.tenant.id)
    return {
        "preview": proof,
        "eligible": len(create),
        "created": len(create) if data.confirm else 0,
        "skipped": skipped,
    }


@router.post("/export")
def export(response: Response, ctx=Depends(context), db: Session = Depends(database)):
    from .main import output

    permit(ctx, "owner")
    response.headers["Content-Disposition"] = 'attachment; filename="directory.json"'
    audit(db, ctx, "directory.export", ctx.tenant.id)
    return {
        name: [
            output(item)
            for item in db.scalars(
                select(model).where(scope(ctx, model)).order_by(model.created_at, model.id)
            )
        ]
        for name, model in (
            ("customers", m.Customer),
            ("channels", m.ContactChannel),
            ("consents", m.Consent),
            ("history", m.CustomerEvent),
            ("conversations", m.Conversation),
        )
    }


@router.get("/profiles/{cid}")
def profile(cid: str, ctx=Depends(context), db: Session = Depends(database)):
    from .main import output, owned

    manage(ctx)
    customer = owned(db, m.Customer, cid, ctx)
    candidates = set()
    for matched in index(db, ctx).values():
        if cid in matched:
            candidates.update(matched - {cid})

    def rows(model):
        return [
            output(item)
            for item in db.scalars(
                select(model)
                .where(scope(ctx, model), model.customer_id == cid)
                .order_by(model.created_at.desc(), model.id.desc())
            )
        ]

    return {
        "customer": output(customer),
        "channels": rows(m.ContactChannel),
        "history": rows(m.CustomerEvent),
        "consents": rows(m.Consent),
        "points": loyalty.available(db, ctx.tenant.id, cid),
        "candidates": [
            {"id": item.id, "name": item.name}
            for item in db.scalars(
                select(m.Customer).where(scope(ctx, m.Customer), m.Customer.id.in_(candidates))
            )
        ],
        "purchases": [
            {
                "number": bill.number,
                "date": bill.snapshot["issued_on"],
                "net_minor": bill.total_minor - bill.refunded_minor,
            }
            for bill in db.scalars(
                select(m.Invoice)
                .where(scope(ctx, m.Invoice), m.Invoice.customer_id == cid)
                .order_by(m.Invoice.created_at.desc())
            )
        ],
    }


class Contact(Input):
    address: str = Field(min_length=3, max_length=254)


@router.post("/profiles/{cid}/channels")
def channel(cid: str, data: Contact, ctx=Depends(context), db: Session = Depends(database)):
    from .main import owned

    manage(ctx)
    owned(db, m.Customer, cid, ctx)
    kind, address = canonical(data.address)
    if kind == "other":
        fail("Enter an email address or international phone number")
    if index(db, ctx).get((kind, address)) or db.scalar(
        select(m.ContactChannel.id).where(
            scope(ctx, m.ContactChannel),
            m.ContactChannel.customer_id == cid,
            m.ContactChannel.kind == kind,
        )
    ):
        fail("Contact already registered. Review the existing profile.", 409)
    db.add(m.ContactChannel(tenant_id=ctx.tenant.id, customer_id=cid, kind=kind, address=address))
    audit(db, ctx, "contact.added", cid)
    return {"kind": kind, "address": address}


class Note(Input):
    note: str = Field(min_length=1, max_length=500)
    candidate: str | None = None
    decision: Literal["distinct", "possible_duplicate"] | None = None


@router.post("/profiles/{cid}/notes")
def note(cid: str, data: Note, ctx=Depends(context), db: Session = Depends(database)):
    from .main import owned

    manage(ctx)
    owned(db, m.Customer, cid, ctx)
    if data.candidate is not None or data.decision is not None:
        if (
            not data.decision
            or not data.candidate
            or data.candidate == cid
            or not any({cid, data.candidate} <= ids for ids in index(db, ctx).values())
        ):
            fail("Choose a matching record and decision", 409)
    kind = "duplicate_reviewed" if data.candidate else "note"
    record(db, ctx.tenant.id, cid, cid, kind, ctx.user.id, **data.model_dump(exclude_none=True))
    audit(db, ctx, "customer." + kind, cid)
    return {"kind": kind}


TEMPLATES = {
    "received": "Thanks for contacting us. We are reviewing your request.",
    "resolved": "We have completed our review. Please let us know if you need further help.",
}


def agents(db, ctx):
    stores = set(db.scalars(select(m.Store.id).where(scope(ctx, m.Store))))
    return {
        member.user_id: name
        for member, name in db.execute(
            select(m.Membership, m.User.name)
            .join(m.User, m.Membership.user_id == m.User.id)
            .where(
                scope(ctx, m.Membership),
                m.User.disabled.is_(False),
                m.Membership.role.in_(("owner", "manager", "support")),
            )
        )
        if member.role == "owner"
        or (member.store_ids is None and len(stores) == 1)
        or stores.issubset(member.store_ids or [])
    }


@router.get("/inbox")
def inbox(ctx=Depends(context), db: Session = Depends(database)):
    from .main import output

    permit(ctx, "owner", "manager", "support")
    require_all_stores(ctx)
    cond = scope(ctx, m.Conversation)
    if ctx.role == "support":
        cond &= m.Conversation.assignee == ctx.user.id
    threads = []
    for thread, person in db.execute(
        select(m.Conversation, m.Customer)
        .join(m.Customer, m.Customer.id == m.Conversation.customer_id)
        .where(cond, scope(ctx, m.Customer))
        .order_by(m.Conversation.created_at.desc())
    ):
        history = [
            output(event)
            for event in db.scalars(
                select(m.CustomerEvent)
                .where(
                    scope(ctx, m.CustomerEvent),
                    m.CustomerEvent.customer_id == person.id,
                    m.CustomerEvent.resource_id == thread.id,
                )
                .order_by(m.CustomerEvent.created_at)
            )
        ]
        threads.append(
            {
                **output(thread),
                "name": person.name,
                "contact": "••••" if ctx.role == "support" else person.contact,
                "history": history,
            }
        )
    return {
        "threads": threads,
        "templates": TEMPLATES,
        "agents": agents(db, ctx) if ctx.role != "support" else {},
    }


class NewThread(Input):
    customer_id: str
    subject: str = Field(min_length=1, max_length=120)
    channel: Literal["counter", "email", "sms", "whatsapp", "phone"]


@router.post("/inbox")
def start(data: NewThread, ctx=Depends(context), db: Session = Depends(database)):
    from .main import owned

    manage(ctx)
    owned(db, m.Customer, data.customer_id, ctx)
    row = m.Conversation(tenant_id=ctx.tenant.id, assignee=ctx.user.id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, ctx, "support.open", row.id)
    return {"id": row.id}


class ThreadChange(Input):
    action: Literal["assign", "note", "reply", "close"]
    value: str = Field(default="", max_length=500)


@router.post("/inbox/{tid}")
def update_thread(
    tid: str, data: ThreadChange, ctx=Depends(context), db: Session = Depends(database)
):
    from .main import owned

    permit(ctx, "owner", "manager", "support")
    require_all_stores(ctx)
    thread = owned(db, m.Conversation, tid, ctx)
    if ctx.role == "support" and thread.assignee != ctx.user.id:
        fail("Conversation is not assigned to you", 403)
    if thread.closed:
        fail("Conversation closed", 409)
    value = data.value
    if data.action == "assign":
        manage(ctx)
        if value not in agents(db, ctx):
            fail("Choose a team member with access to all stores", 409)
        thread.assignee = value
    elif data.action == "reply":
        if value not in TEMPLATES:
            fail("Choose an approved local response", 409)
        value = TEMPLATES[value]
    elif data.action == "close":
        thread.closed = True
        value = ""
    elif not value:
        fail("Enter a note")
    record(
        db,
        ctx.tenant.id,
        thread.customer_id,
        tid,
        "support." + data.action,
        ctx.user.id,
        value=value,
    )
    audit(db, ctx, "support." + data.action, tid)
    return {"closed": thread.closed, "live_messages_sent": 0}


@router.get("/attribution")
def attribution(ctx=Depends(context), db: Session = Depends(database)):
    manage(ctx)
    rows = []
    for event, job in db.execute(
        select(m.CustomerEvent, m.LocalDelivery)
        .join(m.LocalDelivery, m.CustomerEvent.resource_id == m.LocalDelivery.id)
        .where(
            scope(ctx, m.CustomerEvent),
            scope(ctx, m.LocalDelivery),
            m.CustomerEvent.kind == "campaign.opened",
            m.CustomerEvent.customer_id == m.LocalDelivery.customer_id,
            m.LocalDelivery.state == "recorded",
        )
    ):
        start = (
            event.created_at.replace(tzinfo=UTC)
            if not event.created_at.tzinfo
            else event.created_at
        )
        for bill in db.scalars(
            select(m.Invoice).where(
                scope(ctx, m.Invoice),
                m.Invoice.customer_id == event.customer_id,
                m.Invoice.created_at >= start,
                m.Invoice.created_at < start + timedelta(days=7),
                m.Invoice.refunded_minor < m.Invoice.total_minor,
            )
        ):
            rows.append(
                {
                    "campaign_id": job.campaign_id,
                    "opened": start,
                    "invoice": bill.number,
                    "net_minor": bill.total_minor - bill.refunded_minor,
                }
            )
    return {
        "matches": rows,
        "method": "Orders within seven days of first open. Matches can overlap and do not prove causation.",
    }
