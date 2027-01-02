"""Optional first-party sponsored slot. No advertising SDK, URLs or user-level attribution."""

from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db as m
from .auth import context, database, permit, scope, user
from .domain import audit, fail
from .engagement import exclusions, latest, manage
from .lots import today
from .rewards import active_link, change
from .schemas import Input
from .store_operations import Key, append_event, replay

router = APIRouter(prefix="/api/v1/sponsored", tags=["Optional wallet offers"])
PURPOSE = "sponsored_offers"


class Proposal(Input):
    sponsor: str = Field(min_length=2, max_length=60, pattern=r"^[\p{L}\p{N} &()'-]+$")
    terms: str = Field(min_length=8, max_length=180, pattern=r"^[\p{L}\p{N} .,%₹&()'-]+$")
    through: date


class Decision(Input):
    action: Literal["approve", "stop"]


class Grant(Input):
    granted: bool = Field(strict=True)


class Show(Input):
    referral: str = Field(default="", pattern=r"^(?:[A-F0-9]{10})?$")


def visible(row):
    return {
        "id": row.id,
        "sponsor": row.sponsor,
        "terms": row.terms,
        "through": row.through,
        "label": "Sponsored",
        "referral": row.id[:10].upper(),
    }


@router.get("")
def report(ctx=Depends(context), db: Session = Depends(database)):
    manage(ctx)
    rows = db.scalars(
        select(m.SponsoredOffer)
        .where(scope(ctx, m.SponsoredOffer))
        .order_by(m.SponsoredOffer.created_at.desc())
        .limit(100)
    )
    # Do not publish exact event times, individual identifiers or small counts.
    return [
        {
            **visible(r),
            "state": r.state,
            "served": r.served // 5 * 5 if r.served >= 5 else None,
            "referred": r.referred // 5 * 5 if r.referred >= 5 else None,
        }
        for r in rows
    ]


@router.post("", status_code=201)
def propose(
    data: Proposal, idempotency_key: Key, ctx=Depends(context), db: Session = Depends(database)
):
    manage(ctx)
    previous, fingerprint = replay(
        db, ctx, idempotency_key, "sponsor_draft", data.model_dump(mode="json")
    )
    if previous:
        return previous.payload
    start = date.fromisoformat(today())
    if not start <= data.through <= start + timedelta(days=30):
        fail("Choose an expiry within 30 days")
    row = m.SponsoredOffer(
        tenant_id=ctx.tenant.id,
        sponsor=data.sponsor,
        terms=data.terms,
        through=data.through.isoformat(),
        state="draft",
    )
    db.add(row)
    db.flush()
    answer = {"id": row.id}
    append_event(db, ctx, idempotency_key, fingerprint, "sponsor_draft", row.id, answer)
    return answer


@router.post("/{oid}/decision")
def decide(oid: str, data: Decision, ctx=Depends(context), db: Session = Depends(database)):
    manage(ctx)
    permit(ctx, "owner")
    offer = m.SponsoredOffer
    row = db.scalar(select(offer).where(scope(ctx, offer), offer.id == oid))
    if not row:
        fail("Unknown offer", 404)
    new = "active" if data.action == "approve" else "stopped"
    if new == row.state:
        return {"state": new}
    if new == "active":
        if row.state != "draft" or row.through < today():
            fail("Draft not eligible", 409)
        if db.scalar(
            select(offer.id).where(
                scope(ctx, offer), offer.state == "active", offer.through >= today()
            )
        ):
            fail("Stop the current offer before approving another", 409)
    row.state = new
    audit(db, ctx, "sponsored." + new, row.id)
    return {"state": new}


def eligibility(db, link):
    args = (db, link.tenant_id, link.customer_id)
    marketing = latest(*args, "marketing")
    permission = latest(*args, PURPOSE)
    allowed = bool(
        marketing
        and marketing.granted
        and link.customer_id not in exclusions(db, link.tenant_id, "marketing", "local")
    )
    opt_in = bool(permission and permission.granted and permission.actor_id == link.user_id)
    # A new marketing decision invalidates the older sponsored grant.
    return {
        "eligible": allowed,
        "granted": opt_in,
        "enabled": bool(allowed and opt_in and permission.created_at > marketing.created_at),
    }


@router.get("/wallet/{lid}")
def preferences(
    lid: str, response: Response, account=Depends(user), db: Session = Depends(database)
):
    response.headers["Cache-Control"] = "no-store"
    return eligibility(db, active_link(db, account, lid))


@router.put("/wallet/{lid}")
def permission(lid: str, data: Grant, account=Depends(user), db: Session = Depends(database)):
    link = active_link(db, account, lid)
    state = eligibility(db, link)
    if data.granted and not state["eligible"]:
        fail("Marketing or local offers are disabled", 409)
    if (data.granted and not state["enabled"]) or (not data.granted and state["granted"]):
        change(db, link, account.id, PURPOSE, data.granted)
    return eligibility(db, link)


@router.post("/wallet/{lid}/show")
def serve(
    lid: str, data: Show, response: Response, account=Depends(user), db: Session = Depends(database)
):
    response.headers["Cache-Control"] = "no-store"
    link = active_link(db, account, lid)
    day = today()
    if link.sponsored_day == day or not eligibility(db, link)["enabled"]:
        return {"offer": None}
    model = m.SponsoredOffer
    row = db.scalar(
        select(model)
        .where(model.tenant_id == link.tenant_id, model.state == "active", model.through >= day)
        .with_for_update()
    )
    if not row or (data.referral and data.referral != row.id[:10].upper()):
        return {"offer": None}
    # Retain only a day for frequency control, never an offer ID on the link.
    link.sponsored_day = day
    row.served += 1
    if data.referral:
        row.referred += 1
    return {"offer": visible(row)}
