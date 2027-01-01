import time
from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from .. import engagement, events, loyalty, tenancy
from .. import db as m
from .. import schemas as s
from ..auth import context, database, permit, require_all_stores, scope
from ..domain import audit, fail
from ..http_helpers import listed, output, owned

router = APIRouter()


@router.get("/api/v1/customers")
def customers(offset: int = 0, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "cashier", "support")
    rows = listed(db, m.Customer, ctx, offset)
    ids = [row["id"] for row in rows]
    points = {}
    if ctx.stores is None:
        points = dict(
            db.execute(
                select(m.Points.customer_id, func.sum(m.Points.delta))
                .where(scope(ctx, m.Points), m.Points.customer_id.in_(ids))
                .group_by(m.Points.customer_id)
            ).all()
        )
    if ctx.stores is None:
        adjusted = set(
            db.scalars(
                select(m.CustomerEvent.customer_id).where(
                    scope(ctx, m.CustomerEvent),
                    m.CustomerEvent.kind == "points.adjusted",
                    m.CustomerEvent.customer_id.in_(ids),
                )
            )
        )
        for cid in adjusted:
            points[cid] = loyalty.available(db, ctx.tenant.id, cid)
    metrics = purchase_metrics(db, ctx, ids)
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    for row in rows:
        if ctx.role in ("cashier", "support") or ctx.stores is not None:
            row["contact"] = "••••" + row["contact"][-4:] if row["contact"] else ""
        row["points"] = points.get(row["id"], 0) if ctx.stores is None else None
        count, latest, total = metrics.get(row["id"], (0, None, 0))
        row["purchases"] = count
        if ctx.role in ("owner", "manager"):
            row["last_purchase_on"] = latest
            row["net_spend_minor"] = int(total)
            row["segment"] = segment(count, latest, total, today)
    return rows


def segment(count, latest, total, today):
    if not count:
        return "no_purchase"
    if (today - date.fromisoformat(latest)).days > 90:
        return "lapsed"
    if total >= 100000:
        return "high_value"
    return "regular" if count >= 2 else "new"


def purchase_metrics(db, ctx, ids=None):
    return {
        customer: (count, latest, total)
        for customer, count, latest, total in db.execute(
            select(
                m.Invoice.customer_id,
                func.count(),
                func.max(m.Invoice.snapshot["issued_on"].as_string()),
                func.sum(m.Invoice.total_minor - m.Invoice.refunded_minor),
            )
            .where(
                scope(ctx, m.Invoice),
                m.Invoice.customer_id.in_(ids)
                if ids is not None
                else m.Invoice.customer_id.is_not(None),
                m.Invoice.total_minor > m.Invoice.refunded_minor,
            )
            .group_by(m.Invoice.customer_id)
        )
    }


@router.post("/api/v1/customers", status_code=201)
def customer_create(data: s.CustomerInput, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "cashier", "support")
    row = m.Customer(tenant_id=ctx.tenant.id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, ctx, "customer.created", row.id)
    return output(row)


@router.post("/api/v1/consents", status_code=201)
def consent(
    data: s.ConsentInput,
    ctx=Depends(context),
    db: DbSession = Depends(database),
    key: tenancy.RetryKey = None,
):
    permit(ctx, "owner", "manager", "support")
    owned(db, m.Customer, data.customer_id, ctx)
    row = m.Consent(id=m.uid(), tenant_id=ctx.tenant.id, actor_id=ctx.user.id, **data.model_dump())
    if key:
        prior = tenancy.action(
            db, ctx.user, ctx.tenant.id, key, ["consent", data.model_dump()], row.id
        )
        if prior:
            return output(owned(db, m.Consent, prior, ctx))
    db.add(row)
    db.flush()
    events.enqueue(db, ctx.tenant.id, "consent.changed", row.id)
    audit(db, ctx, "consent.recorded", row.id)
    return output(row)


@router.get("/api/v1/consents")
def consents(
    ctx=Depends(context),
    db: DbSession = Depends(database),
    offset: tenancy.Offset = 0,
    limit: tenancy.PageSize = 100,
):
    permit(ctx, "owner", "manager", "support")
    return listed(db, m.Consent, ctx, offset, limit)


@router.post("/api/v1/customers/{customer_id}/redeem")
def redeem(
    customer_id: str,
    data: s.RedeemInput,
    idempotency_key: str = Header(min_length=8, max_length=80),
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    require_all_stores(ctx)
    permit(ctx, "owner", "manager", "cashier")
    owned(db, m.Customer, customer_id, ctx)
    source = "redeem:" + idempotency_key
    previous = db.scalar(
        select(m.Points).where(m.Points.tenant_id == ctx.tenant.id, m.Points.source == source)
    )
    if previous:
        if previous.customer_id != customer_id or previous.delta != -data.points:
            fail("Idempotency conflict", 409)
        return output(previous)
    loyalty.expire(db, ctx, customer_id, int(time.time()))
    balance = db.scalar(
        select(func.coalesce(func.sum(m.Points.delta), 0)).where(
            m.Points.tenant_id == ctx.tenant.id, m.Points.customer_id == customer_id
        )
    )
    if balance is None or balance < data.points:
        fail("Insufficient points", 409)
    row = m.Points(
        tenant_id=ctx.tenant.id,
        customer_id=customer_id,
        delta=-data.points,
        source=source,
    )
    db.add(row)
    db.flush()
    audit(db, ctx, "loyalty.redeemed", row.id)
    return output(row)


@router.get("/api/v1/campaigns")
def campaigns(ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager")
    rows = listed(db, m.Campaign, ctx)
    approved = set(
        db.scalars(select(m.CampaignReview.campaign_id).where(scope(ctx, m.CampaignReview)))
    )
    return [{**row, "reviewed": row["id"] in approved} for row in rows]


@router.post("/api/v1/campaigns", status_code=201)
def campaign_create(data: s.CampaignInput, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager")
    require_all_stores(ctx)
    row = m.Campaign(
        tenant_id=ctx.tenant.id,
        status="scheduled" if data.scheduled_at else "draft",
        **data.model_dump(),
    )
    db.add(row)
    db.flush()
    audit(db, ctx, "campaign.created", row.id)
    return output(row)


@router.post("/api/v1/campaigns/{campaign_id}/state")
def campaign_state(
    campaign_id: str,
    state: Literal["pause", "resume"],
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    require_all_stores(ctx)
    permit(ctx, "owner", "manager")
    row = owned(db, m.Campaign, campaign_id, ctx)
    if engagement.reviewed(db, ctx.tenant.id, campaign_id):
        fail("Use the reviewed campaign schedule", 409)
    if state == "pause" and row.status != "paused":
        row.status = "paused"
        audit(db, ctx, "campaign.paused", row.id)
    elif state == "resume" and row.status == "paused":
        row.status = "scheduled" if row.scheduled_at and row.scheduled_at > time.time() else "draft"
        audit(db, ctx, "campaign.resumed", row.id)
    return output(row)


@router.post("/api/v1/campaigns/{campaign_id}/preview-send")
def campaign_send(campaign_id: str, ctx=Depends(context), db: DbSession = Depends(database)):
    require_all_stores(ctx)
    permit(ctx, "owner", "manager")
    campaign = owned(db, m.Campaign, campaign_id, ctx)
    if engagement.reviewed(db, ctx.tenant.id, campaign_id):
        fail("Use the reviewed campaign schedule", 409)
    if campaign.channel != "local":
        fail("Provider credentials and authorized live dispatch are required", 409)
    if campaign.status == "paused" or (
        campaign.scheduled_at and campaign.scheduled_at > time.time()
    ):
        fail("Preview is paused or scheduled for later", 409)
    # Rank before filtering. A withdrawal must supersede an older grant.
    grants = (
        select(
            m.Consent.customer_id,
            m.Consent.granted,
            func.row_number()
            .over(
                partition_by=m.Consent.customer_id,
                order_by=(m.Consent.created_at.desc(), m.Consent.id.desc()),
            )
            .label("position"),
        )
        .where(m.Consent.tenant_id == ctx.tenant.id, m.Consent.purpose == "marketing")
        .subquery()
    )
    customers = db.scalars(
        select(m.Customer.id)
        .join(grants, grants.c.customer_id == m.Customer.id)
        .where(
            m.Customer.tenant_id == ctx.tenant.id,
            grants.c.position == 1,
            grants.c.granted.is_(True),
        )
        .order_by(m.Customer.created_at, m.Customer.id)
    )
    prefix = f"campaign:{campaign.id}:"
    recorded = set(
        db.scalars(
            select(m.Outbox.dedup_key).where(
                m.Outbox.tenant_id == ctx.tenant.id, m.Outbox.dedup_key.startswith(prefix)
            )
        )
    )
    metrics = purchase_metrics(db, ctx) if campaign.audience != "all" else {}
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    blocked = engagement.exclusions(db, ctx.tenant.id, "marketing", campaign.channel)
    sent = 0
    for customer_id in customers:
        if customer_id in blocked:
            continue
        if len(recorded) + sent >= campaign.recipient_cap:
            break
        if campaign.audience != "all":
            count, latest, total = metrics.get(customer_id, (0, None, 0))
            if segment(count, latest, total, today) != campaign.audience:
                continue
        if prefix + customer_id not in recorded:
            db.add(
                m.Outbox(
                    tenant_id=ctx.tenant.id,
                    topic="campaign.local_preview",
                    payload={"campaign_id": campaign.id, "customer_id": customer_id},
                    dedup_key=prefix + customer_id,
                    state="local_preview",
                )
            )
            sent += 1
    campaign.status = "local_preview_created"
    audit(db, ctx, "campaign.preview", campaign.id)
    return {"local_previews": sent, "live_messages_sent": 0}
