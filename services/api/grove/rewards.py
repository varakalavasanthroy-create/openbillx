"""A merchant hands the verified customer a single-use, short-lived code in person."""

import secrets
import time
from typing import Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db as m
from . import events, loyalty
from .auth import context, database, permit, scope, user
from .domain import audit, digest, fail
from .engagement import Channel, latest, record, set_tenant
from .schemas import Input

router = APIRouter(prefix="/api/v1/rewards")
PURPOSES = ("marketing", "receipt_delivery")


class Issue(Input):
    verified_in_person: Literal[True]


@router.post("/issue/{cid}")
def issue(cid: str, data: Issue, ctx=Depends(context), db: Session = Depends(database)):
    from .main import owned

    permit(ctx, "owner")
    owned(db, m.Customer, cid, ctx)
    link = db.scalar(
        select(m.RewardLink).where(scope(ctx, m.RewardLink), m.RewardLink.customer_id == cid)
    )
    if not link:
        link = m.RewardLink(tenant_id=ctx.tenant.id, customer_id=cid)
        db.add(link)
    if link.user_id:
        fail("Rewards are already linked", 409)
    code = ctx.tenant.id + "." + secrets.token_urlsafe(32)
    link.token_hash = digest(code)
    link.expires = int(time.time()) + 600
    audit(db, ctx, "reward.issued", cid)
    return {"code": code, "expires": link.expires}


class Claim(Input):
    code: str = Field(pattern=r"^[a-f0-9]{32}\.[A-Za-z0-9_-]{43}$")


@router.post("/claim")
def claim(data: Claim, account=Depends(user), db: Session = Depends(database)):
    tenant = data.code.split(".")[0]
    set_tenant(db, tenant)
    db.scalar(select(m.Tenant.id).where(m.Tenant.id == tenant).with_for_update())
    link = db.scalar(
        select(m.RewardLink).where(
            m.RewardLink.tenant_id == tenant,
            m.RewardLink.user_id.is_(None),
            m.RewardLink.token_hash == digest(data.code),
            m.RewardLink.expires > int(time.time()),
        )
    )
    if not link:
        fail("Code is expired or invalid", 404)
    if db.scalar(
        select(m.RewardLink.id).where(
            m.RewardLink.tenant_id == tenant, m.RewardLink.user_id == account.id
        )
    ):
        fail("This merchant is already linked", 409)
    link.token_hash = None
    link.expires = 0
    link.user_id = account.id
    db.add(m.PrivateAction(user_id=account.id, action="rewards.claim", resource_id=link.id))
    record(db, tenant, link.customer_id, link.id, "rewards.linked")
    return {"id": link.id}


def active_link(db, account, lid):
    tenant = db.scalar(
        select(m.RewardLink.tenant_id).where(
            m.RewardLink.user_id == account.id, m.RewardLink.id == lid
        )
    )
    if not tenant:
        fail("Rewards not found", 404)
    set_tenant(db, tenant)
    db.scalar(select(m.Tenant.id).where(m.Tenant.id == tenant).with_for_update())
    link = db.scalar(
        select(m.RewardLink).where(
            m.RewardLink.id == lid,
            m.RewardLink.tenant_id == tenant,
            m.RewardLink.user_id == account.id,
        )
    )
    if not link:
        fail("Rewards not found", 404)
    return link


@router.get("")
def rewards(account=Depends(user), db: Session = Depends(database)):
    result = []
    for link, name in db.execute(
        select(m.RewardLink, m.Tenant.name)
        .join(m.Tenant, m.RewardLink.tenant_id == m.Tenant.id)
        .where(m.RewardLink.user_id == account.id)
        .order_by(m.Tenant.name, m.RewardLink.id)
    ):
        tenant, cid = link.tenant_id, link.customer_id
        set_tenant(db, tenant)
        preferences = {}
        for purpose in PURPOSES:
            grant = latest(db, tenant, cid, purpose)
            preferences[purpose] = bool(grant and grant.granted)
        blocked = list(
            db.scalars(
                select(m.CustomerEvent.data).where(
                    m.CustomerEvent.tenant_id == tenant,
                    m.CustomerEvent.customer_id == cid,
                    m.CustomerEvent.kind == "opt_out",
                )
            )
        )
        messages = [
            {"id": job.id, "title": review.snapshot["title"], "at": job.finished_at}
            for job, review in db.execute(
                select(m.LocalDelivery, m.CampaignReview)
                .join(m.CampaignReview, m.CampaignReview.campaign_id == m.LocalDelivery.campaign_id)
                .where(
                    m.LocalDelivery.tenant_id == tenant,
                    m.CampaignReview.tenant_id == tenant,
                    m.LocalDelivery.customer_id == cid,
                    m.LocalDelivery.state == "recorded",
                    m.LocalDelivery.channel == "local",
                )
                .order_by(m.LocalDelivery.finished_at.desc())
                .limit(50)
            )
        ]
        result.append(
            {
                "id": link.id,
                "merchant": name,
                **loyalty.summary(db, tenant, cid),
                "preferences": preferences,
                "blocked": blocked,
                "messages": messages,
                "review_url": "https://www.google.com/maps/search/?"
                + urlencode({"api": 1, "query": name}),
            }
        )
    return result


class Preference(Input):
    purpose: Literal["marketing", "receipt_delivery"]
    channel: Channel | None = None
    granted: bool = Field(strict=True)


def change(db, link, uid, purpose, granted):
    row = m.Consent(
        tenant_id=link.tenant_id,
        customer_id=link.customer_id,
        actor_id=uid,
        purpose=purpose,
        granted=granted,
        policy_version="sponsored-v1" if purpose == "sponsored_offers" else "rewards-v1",
    )
    db.add(row)
    db.flush()
    events.enqueue(db, link.tenant_id, "consent.changed", row.id)


@router.post("/{lid}/preferences")
def preference(lid: str, data: Preference, account=Depends(user), db: Session = Depends(database)):
    link = active_link(db, account, lid)
    if data.channel:
        if data.granted:
            fail("A general marketing grant cannot undo a channel opt-out", 409)
        from .engagement import exclusions

        if link.customer_id not in exclusions(db, link.tenant_id, data.purpose, data.channel):
            record(
                db,
                link.tenant_id,
                link.customer_id,
                lid,
                "opt_out",
                purpose=data.purpose,
                channel=data.channel,
            )
    else:
        change(db, link, account.id, data.purpose, data.granted)
    db.add(m.PrivateAction(user_id=account.id, action="rewards.preference", resource_id=lid))
    return {"saved": True}


@router.delete("/{lid}")
def unlink(lid: str, account=Depends(user), db: Session = Depends(database)):
    link = active_link(db, account, lid)
    for purpose in (*PURPOSES, "sponsored_offers"):
        change(db, link, account.id, purpose, False)
    db.add(m.PrivateAction(user_id=account.id, action="rewards.removed", resource_id=lid))
    record(db, link.tenant_id, link.customer_id, lid, "rewards.removed")
    db.delete(link)
    return {"unlinked": True, "retained": "Merchant points, purchase history and consent records"}


class Feedback(Input):
    score: int = Field(ge=1, le=5, strict=True)
    comment: str = Field(max_length=500, default="")


@router.post("/{lid}/feedback")
def feedback(lid: str, data: Feedback, account=Depends(user), db: Session = Depends(database)):
    link = active_link(db, account, lid)
    thread = m.Conversation(
        tenant_id=link.tenant_id,
        customer_id=link.customer_id,
        channel="rewards",
        subject="Customer feedback",
    )
    db.add(thread)
    db.flush()
    record(db, link.tenant_id, link.customer_id, thread.id, "feedback", **data.model_dump())
    return {"saved": True}


@router.post("/{lid}/open/{delivery}")
def opened(lid: str, delivery: str, account=Depends(user), db: Session = Depends(database)):
    link = active_link(db, account, lid)
    review = db.scalar(
        select(m.CampaignReview)
        .join(m.LocalDelivery, m.LocalDelivery.campaign_id == m.CampaignReview.campaign_id)
        .where(
            m.LocalDelivery.tenant_id == link.tenant_id,
            m.CampaignReview.tenant_id == link.tenant_id,
            m.LocalDelivery.customer_id == link.customer_id,
            m.LocalDelivery.id == delivery,
            m.LocalDelivery.state == "recorded",
            m.LocalDelivery.channel == "local",
        )
    )
    if not review:
        fail("Message not found", 404)
    if not db.scalar(
        select(m.CustomerEvent.id).where(
            m.CustomerEvent.tenant_id == link.tenant_id,
            m.CustomerEvent.resource_id == delivery,
            m.CustomerEvent.customer_id == link.customer_id,
            m.CustomerEvent.kind == "campaign.opened",
        )
    ):
        record(db, link.tenant_id, link.customer_id, delivery, "campaign.opened")
    return {"message": review.snapshot["message"]}
