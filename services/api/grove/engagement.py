"""Reviewed, local-only deliveries. No network client or customer addresses in the queue."""

import time
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from . import db as m
from .access import bind_scope
from .auth import context, database, permit, require_all_stores, scope
from .delivery import format_local
from .domain import audit, fail
from .schemas import Input

router = APIRouter(prefix="/api/v1/engagement")
Channel = Literal["local", "whatsapp", "email", "sms", "push"]
DELIVERY_STATES = ("prepared", "queued", "retry")
DAY = 86400
PROVIDER = "Local messaging"


def manage(ctx):
    require_all_stores(ctx)
    permit(ctx, "owner", "manager")


def set_tenant(db, tenant):
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT set_config('grove.tenant_id', :tenant, true)"), {"tenant": tenant})


def record(db, tenant, customer, resource, kind, actor=None, **data):
    db.add(
        m.CustomerEvent(
            tenant_id=tenant,
            customer_id=customer,
            resource_id=resource,
            kind=kind,
            actor_id=actor,
            data=data,
        )
    )


def latest(db, tenant, customer, purpose):
    return db.scalar(
        select(m.Consent)
        .where(
            m.Consent.tenant_id == tenant,
            m.Consent.customer_id == customer,
            m.Consent.purpose == purpose,
        )
        .order_by(m.Consent.created_at.desc(), m.Consent.id.desc())
        .limit(1)
    )


def exclusions(db, tenant, purpose, channel):
    ev = m.CustomerEvent
    return set(
        db.scalars(
            select(ev.customer_id).where(
                ev.tenant_id == tenant,
                ev.kind == "opt_out",
                ev.data["purpose"].as_string() == purpose,
                ev.data["channel"].as_string() == channel,
            )
        )
    )


def integration(db, tenant):
    return db.scalar(
        select(m.IntegrationStatus).where(
            m.IntegrationStatus.tenant_id == tenant, m.IntegrationStatus.provider == PROVIDER
        )
    )


def settings(db, ctx):
    status = integration(db, ctx.tenant.id)
    return {
        "name": PROVIDER,
        "state": status.state if status else "disabled",
        "version": status.version if status else 0,
        "last_sync": datetime.fromtimestamp(status.last_sync, ZoneInfo("UTC")).isoformat()
        if status and status.last_sync
        else None,
        "requires": "No fees. Live providers require separate accounts, approved templates and explicit authorization.",
        "setup": "Configure, then authorize the local sandbox. Reauthorize after an error. Disabling cancels pending jobs.",
    }


class Configuration(Input):
    action: Literal["configure", "authorize", "disable"]
    version: int = Field(ge=0, strict=True)


@router.post("/settings")
def configure(data: Configuration, ctx=Depends(context), db: Session = Depends(database)):
    permit(ctx, "owner")
    tenant = ctx.tenant.id
    status = integration(db, tenant)
    if data.version != (status.version if status else 0):
        fail("Settings changed. Reload and try again.", 409)
    if not status:
        status = m.IntegrationStatus(
            tenant_id=tenant, provider=PROVIDER, state="disabled", version=0
        )
        db.add(status)
    if data.action == "configure" and status.state == "disabled":
        status.state = "configured"
    elif data.action == "authorize" and status.state in ("configured", "error", "sandbox"):
        status.state = "sandbox"
    elif data.action == "disable" and status.state != "disabled":
        status.state = "disabled"
        for campaign in db.scalars(
            select(m.Campaign)
            .join(m.CampaignReview, m.CampaignReview.campaign_id == m.Campaign.id)
            .where(
                scope(ctx, m.Campaign),
                scope(ctx, m.CampaignReview),
                m.Campaign.status.in_(("scheduled", "sending", "paused", "reviewed")),
            )
        ):
            campaign.status = "cancelled"
        db.execute(delete(m.WorkTick).where(m.WorkTick.tenant_id == tenant))
        for job in db.scalars(
            select(m.LocalDelivery).where(
                scope(ctx, m.LocalDelivery), m.LocalDelivery.state.in_(DELIVERY_STATES)
            )
        ):
            finish(db, job, int(time.time()), "cancelled", "disabled")
    else:
        fail("Invalid configuration change", 409)
    status.version += 1
    db.flush()
    audit(db, ctx, "messaging." + data.action, status.id)
    return settings(db, ctx)


def sandbox(db, ctx):
    status = integration(db, ctx.tenant.id)
    if not status or status.state != "sandbox":
        fail("Ask the owner to authorize local messaging in Integrations", 409)


def reviewed(db, tenant, campaign):
    return db.scalar(
        select(m.CampaignReview).where(
            m.CampaignReview.tenant_id == tenant, m.CampaignReview.campaign_id == campaign
        )
    )


class Budget(Input):
    budget_minor: int = Field(ge=0, le=100000000, strict=True)
    unit_minor: int = Field(ge=0, le=100000, strict=True)


@router.post("/campaigns/{cid}/review")
def review(cid: str, data: Budget, ctx=Depends(context), db: Session = Depends(database)):
    from .main import owned, purchase_metrics, segment

    manage(ctx)
    sandbox(db, ctx)
    row = owned(db, m.Campaign, cid, ctx)
    tenant = ctx.tenant.id
    if row.status not in ("draft", "scheduled", "local_preview_created") or reviewed(
        db, tenant, cid
    ):
        fail("Campaign is paused or already reviewed", 409)
    receipts = purchase_metrics(db, ctx) if row.audience != "all" else {}
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    blocked = exclusions(db, tenant, "marketing", row.channel)
    consents = (
        select(
            m.Consent.id,
            m.Consent.customer_id,
            m.Consent.granted,
            func.row_number()
            .over(
                partition_by=m.Consent.customer_id,
                order_by=(m.Consent.created_at.desc(), m.Consent.id.desc()),
            )
            .label("rank"),
        )
        .where(scope(ctx, m.Consent), m.Consent.purpose == "marketing")
        .subquery()
    )
    audience = []
    for customer, grant in db.execute(
        select(m.Customer.id, consents.c.id)
        .join(consents, consents.c.customer_id == m.Customer.id)
        .where(scope(ctx, m.Customer), consents.c.rank == 1, consents.c.granted.is_(True))
        .order_by(m.Customer.created_at, m.Customer.id)
    ):
        if customer in blocked or (
            row.audience != "all"
            and segment(*receipts.get(customer, (0, None, 0)), today) != row.audience
        ):
            continue
        audience.append((customer, grant))
        if len(audience) == row.recipient_cap:
            break
    if not audience:
        fail("No consenting customers match this audience", 409)
    estimate = len(audience) * data.unit_minor
    if estimate > data.budget_minor:
        fail("Estimated cost exceeds budget", 409)
    snapshot = {
        "title": row.title,
        "message": row.message,
        "template_version": 1,
        "category": "marketing",
        "channel": row.channel,
        "segment": row.audience,
        "cap": row.recipient_cap,
        "recipients": len(audience),
        "estimate_minor": estimate,
    }
    db.add(
        m.CampaignReview(
            tenant_id=tenant,
            campaign_id=cid,
            reviewer=ctx.user.id,
            snapshot={**snapshot, "grants": [list(pair) for pair in audience]},
            **data.model_dump(),
        )
    )
    for customer, grant in audience:
        db.add(
            m.LocalDelivery(
                tenant_id=tenant,
                campaign_id=cid,
                customer_id=customer,
                consent_id=grant,
                channel=row.channel,
                dedup=cid + ":" + customer,
                state="prepared",
            )
        )
    row.status = "reviewed"
    audit(db, ctx, "campaign.reviewed", cid)
    return snapshot


class Schedule(Input):
    action: Literal["schedule", "pause", "resume", "cancel"]
    at: int | None = Field(default=None, ge=0, le=4102444800, strict=True)


@router.post("/campaigns/{cid}/action")
def transition(cid: str, data: Schedule, ctx=Depends(context), db: Session = Depends(database)):
    from .main import owned

    permit(ctx, "owner")
    row = owned(db, m.Campaign, cid, ctx)
    sandbox(db, ctx)
    allowed = {
        "schedule": ("reviewed",),
        "pause": ("scheduled", "sending"),
        "resume": ("paused",),
        "cancel": ("reviewed", "scheduled", "paused", "sending"),
    }
    if (
        not reviewed(db, ctx.tenant.id, cid)
        or row.status not in allowed[data.action]
        or (data.at is not None and data.action != "schedule")
    ):
        fail("Invalid campaign transition", 409)
    now = int(time.time())
    jobs = select(m.LocalDelivery).where(
        scope(ctx, m.LocalDelivery),
        m.LocalDelivery.campaign_id == cid,
        m.LocalDelivery.state.in_(DELIVERY_STATES),
    )
    if data.action in ("pause", "cancel"):
        row.status = "paused" if data.action == "pause" else "cancelled"
        if data.action == "cancel":
            db.execute(
                delete(m.WorkTick).where(
                    m.WorkTick.tenant_id == ctx.tenant.id,
                    m.WorkTick.delivery_id.in_(jobs.with_only_columns(m.LocalDelivery.id)),
                )
            )
            for job in db.scalars(jobs):
                finish(db, job, now, "cancelled", "owner")
    else:
        row.status = "scheduled"
        if data.action == "schedule":
            row.scheduled_at = max(now, data.at if data.at is not None else row.scheduled_at or now)
            for job in db.scalars(jobs):
                queue(db, job, row.scheduled_at)
    audit(db, ctx, "campaign." + data.action, cid)
    return {"state": row.status, "scheduled_at": row.scheduled_at, "live_messages_sent": 0}


def queue(db, job, when):
    job.state = "queued"
    db.add(m.WorkTick(tenant_id=job.tenant_id, delivery_id=job.id, due_at=when))


@router.post("/receipts/{invoice_id}")
def receipt(
    invoice_id: str,
    channel: Literal["whatsapp", "email", "sms"],
    ctx=Depends(context),
    db: Session = Depends(database),
):
    from .main import owned

    permit(ctx, "owner", "manager", "cashier")
    sandbox(db, ctx)
    invoice = owned(db, m.Invoice, invoice_id, ctx)
    tenant = ctx.tenant.id
    customer = invoice.customer_id
    now = int(time.time())
    if not customer or invoice.revoked or invoice.receipt_expires <= now:
        fail("Use the QR fallback or renew the receipt first", 409)
    grant = latest(db, tenant, customer, "receipt_delivery")
    if (
        not grant
        or not grant.granted
        or customer in exclusions(db, tenant, "receipt_delivery", channel)
    ):
        fail("Receipt delivery consent is required", 409)
    key = "receipt:" + invoice.id + ":" + channel
    job = db.scalar(
        select(m.LocalDelivery).where(scope(ctx, m.LocalDelivery), m.LocalDelivery.dedup == key)
    )
    if not job:
        job = m.LocalDelivery(
            tenant_id=tenant,
            customer_id=customer,
            invoice_id=invoice.id,
            channel=channel,
            consent_id=grant.id,
            dedup=key,
            state="queued",
        )
        db.add(job)
        db.flush()
        queue(db, job, now)
        audit(db, ctx, "receipt.queued", job.id)
    return {"id": job.id, "state": job.state, "attempts": job.attempts, "live_messages_sent": 0}


def finish(db, job, now, state, reason):
    job.finished_at = now
    job.state = state
    record(
        db,
        job.tenant_id,
        job.customer_id,
        job.id,
        "delivery." + state,
        attempt=job.attempts,
        reason=reason,
        channel=job.channel,
        at=now,
    )


def local_sink(payload):
    """Validate the local envelope. Transactional history is the only destination."""
    if not payload["message"] or payload["channel"] not in (
        "whatsapp",
        "email",
        "sms",
        "push",
        "local",
    ):
        raise ValueError("Invalid template")


def process_due(db, now, sink=local_sink):
    bind_scope(db, "task", "dispatch")
    tick = m.WorkTick
    tenant = db.scalar(
        select(m.Tenant.id)
        .join(tick, tick.tenant_id == m.Tenant.id)
        .where(tick.due_at <= now)
        .order_by(tick.due_at, tick.id)
        .limit(1)
        .with_for_update(of=m.Tenant, skip_locked=True)
    )
    if not tenant:
        return False
    set_tenant(db, tenant)
    bind_scope(db, "task", "")
    status = integration(db, tenant)
    for timer in list(
        db.scalars(
            select(tick)
            .where(tick.tenant_id == tenant, tick.due_at <= now)
            .order_by(tick.due_at, tick.id)
            .limit(25)
            .with_for_update()
        )
    ):
        job = db.scalar(
            select(m.LocalDelivery).where(
                m.LocalDelivery.tenant_id == tenant, m.LocalDelivery.id == timer.delivery_id
            )
        )
        if not job or job.state not in ("queued", "retry"):
            db.delete(timer)
            continue
        campaign = None
        if job.campaign_id:
            campaign = db.scalar(
                select(m.Campaign).where(
                    m.Campaign.tenant_id == tenant, m.Campaign.id == job.campaign_id
                )
            )
            if campaign and campaign.status == "paused":
                timer.due_at = now + 60
                continue
            if campaign and campaign.status in ("scheduled", "sending"):
                campaign.status = "sending"
            else:
                finish(db, job, now, "cancelled", "schedule")
                db.delete(timer)
                continue
        if not status or status.state != "sandbox":
            finish(db, job, now, "suppressed", "disabled")
        else:
            attempt(db, job, now, sink)
            if job.state == "retry":
                timer.due_at = now + 30 * 2 ** (job.attempts - 1)
                continue
            if job.state == "recorded":
                status.last_sync = now
            if job.state == "dead_letter":
                status.state = "error"
                status.version += 1
        db.delete(timer)
        db.flush()
        if campaign and not db.scalar(
            select(m.LocalDelivery.id)
            .where(
                m.LocalDelivery.tenant_id == tenant,
                m.LocalDelivery.campaign_id == campaign.id,
                m.LocalDelivery.state.in_(DELIVERY_STATES),
            )
            .limit(1)
        ):
            campaign.status = "completed"
    return True


def attempt(db, job, now, sink):
    tenant, customer = job.tenant_id, job.customer_id
    purpose = "marketing" if job.campaign_id else "receipt_delivery"
    grant = latest(db, tenant, customer, purpose)
    if (
        not grant
        or grant.id != job.consent_id
        or not grant.granted
        or customer in exclusions(db, tenant, purpose, job.channel)
    ):
        return finish(db, job, now, "suppressed", "consent")
    if job.campaign_id:
        review = reviewed(db, tenant, job.campaign_id)
        if (
            not review
            or review.snapshot["estimate_minor"] > review.budget_minor
            or [customer, grant.id] not in review.snapshot["grants"]
        ):
            return finish(db, job, now, "suppressed", "review")
        if db.scalar(
            select(m.LocalDelivery.id)
            .where(
                m.LocalDelivery.tenant_id == tenant,
                m.LocalDelivery.customer_id == customer,
                m.LocalDelivery.state == "recorded",
                m.LocalDelivery.campaign_id.is_not(None),
                m.LocalDelivery.finished_at > now - DAY,
            )
            .limit(1)
        ):
            return finish(db, job, now, "suppressed", "frequency")
        message = review.snapshot["message"]
    else:
        invoice = db.scalar(
            select(m.Invoice).where(
                m.Invoice.id == job.invoice_id,
                m.Invoice.tenant_id == tenant,
                m.Invoice.customer_id == customer,
            )
        )
        if not invoice or invoice.revoked or invoice.receipt_expires <= now:
            return finish(db, job, now, "suppressed", "receipt")
        message = "Your receipt is available at {{private_receipt_link}}."
    job.attempts += 1
    try:
        sink(
            {
                "category": purpose,
                "channel": job.channel,
                "message": message,
                "delivery_id": job.id,
                "payload": format_local(job.channel, purpose, message),
            }
        )
    except (TimeoutError, ConnectionError):
        if job.attempts >= 3:
            return finish(db, job, now, "dead_letter", "retry_limit")
        job.state = "retry"
        record(db, tenant, customer, job.id, "delivery.retry", attempt=job.attempts, at=now)
    except ValueError:
        finish(db, job, now, "dead_letter", "permanent")
    else:
        finish(db, job, now, "recorded", "local_only")


@router.get("/calendar")
def calendar(ctx=Depends(context), db: Session = Depends(database)):
    manage(ctx)
    stats = {}
    for cid, state, count in db.execute(
        select(m.LocalDelivery.campaign_id, m.LocalDelivery.state, func.count())
        .where(scope(ctx, m.LocalDelivery))
        .group_by(m.LocalDelivery.campaign_id, m.LocalDelivery.state)
    ):
        stats.setdefault(cid, {})[state] = count
    campaigns = []
    for row, review in db.execute(
        select(m.Campaign, m.CampaignReview)
        .join(m.CampaignReview, m.Campaign.id == m.CampaignReview.campaign_id)
        .where(scope(ctx, m.Campaign), scope(ctx, m.CampaignReview))
        .order_by(m.Campaign.scheduled_at, m.Campaign.created_at.desc())
    ):
        counts = stats.get(row.id, {})
        campaigns.append(
            {
                "id": row.id,
                "state": row.status,
                "at": row.scheduled_at,
                "counts": counts,
                "budget_minor": review.budget_minor,
                "unit_minor": review.unit_minor,
                **{k: v for k, v in review.snapshot.items() if k != "grants"},
            }
        )
    earned, spent = db.execute(
        select(
            func.sum(m.Points.delta).filter(m.Points.delta > 0),
            func.sum(m.Points.delta).filter(m.Points.delta < 0),
        ).where(scope(ctx, m.Points))
    ).one()
    return {
        "campaigns": campaigns,
        "receipts": stats.get(None, {}),
        "earned": earned or 0,
        "deducted": -(spent or 0),
        "outstanding": (earned or 0) + (spent or 0),
        "live_messages_sent": 0,
    }
