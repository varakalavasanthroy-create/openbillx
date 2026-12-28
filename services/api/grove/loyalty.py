"""Versioned merchant rewards. All writes share checkout's tenant lock and transaction."""

import time
from typing import Literal

from fastapi import APIRouter, Depends, Header
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db as m
from .auth import context, database, permit, require_all_stores, scope
from .domain import audit, fail, minor, request_digest
from .engagement import record
from .schemas import Input

router = APIRouter(prefix="/api/v1/loyalty")
POLICY = "merchant-points-v1"
TIERS = {"member": 0, "silver": 100, "gold": 500}


def lots(db, tenant, cid):
    """FIFO debits, except refunds and expiry target the originating grant first."""
    rows = db.scalars(
        select(m.Points)
        .where(m.Points.tenant_id == tenant, m.Points.customer_id == cid)
        .order_by(m.Points.created_at, m.Points.id)
    )
    balances = {}
    invoices = {}
    expiry = {
        event.resource_id: event.data["expires"]
        for event in db.scalars(
            select(m.CustomerEvent).where(
                m.CustomerEvent.tenant_id == tenant,
                m.CustomerEvent.customer_id == cid,
                m.CustomerEvent.kind == "points.adjusted",
            )
        )
    }
    for row in rows:
        if row.delta >= 0:
            balances[row.id] = row.delta
            if row.source.startswith("invoice:"):
                invoices[row.source[8:]] = row.id
            continue
        target = None
        if row.source.startswith("refund:"):
            invoice = db.scalar(
                select(m.Refund.invoice_id).where(
                    m.Refund.tenant_id == tenant, m.Refund.id == row.source[7:]
                )
            )
            target = invoices.get(invoice)
        elif row.source.startswith("expire:"):
            target = row.source[7:]
        debit = -row.delta
        if target in balances:
            take = min(debit, balances[target])
            balances[target] -= take
            debit -= take
        for key in balances:
            if not debit:
                break
            take = min(debit, balances[key])
            balances[key] -= take
            debit -= take
        if debit:
            # Existing overdrawn ledgers must be reconciled. Never create new spendable points.
            balances[row.id] = -debit
    return balances, expiry, invoices


def available(db, tenant, cid, now=None):
    now = int(time.time()) if now is None else now
    balances, expires, _ = lots(db, tenant, cid)
    return sum(v for key, v in balances.items() if not expires.get(key) or expires[key] > now)


def expire(db, ctx, cid, now):
    balances, expires, _ = lots(db, ctx.tenant.id, cid)
    count = 0
    for grant, when in expires.items():
        remaining = balances.get(grant, 0)
        if when and when <= now and remaining > 0:
            db.add(
                m.Points(
                    tenant_id=ctx.tenant.id,
                    customer_id=cid,
                    source="expire:" + grant,
                    delta=-remaining,
                )
            )
            record(
                db,
                ctx.tenant.id,
                cid,
                grant,
                "points.expired",
                ctx.user.id,
                points=remaining,
                policy=POLICY,
            )
            count += remaining
    if count:
        audit(db, ctx, "loyalty.expired", cid)
        db.flush()
    return count


def return_rewards(db, ctx, invoice, credit, previous):
    cid = invoice.customer_id
    tenant = ctx.tenant.id
    expire(db, ctx, cid, int(time.time()))
    balances, _, invoices = lots(db, tenant, cid)
    # Reverse the change in points earned on the remaining value. Never reclaim spent points.
    prior = (invoice.total_minor - previous) // 10000
    current = (invoice.total_minor - invoice.refunded_minor) // 10000
    left = balances.get(invoices.get(invoice.id), 0)
    reversal = min(max(0, prior - current), left)
    db.add(
        m.Points(tenant_id=tenant, customer_id=cid, delta=-reversal, source="refund:" + credit.id)
    )
    if invoice.refunded_minor == invoice.total_minor:
        used = db.scalar(
            select(m.CustomerEvent).where(
                scope(ctx, m.CustomerEvent),
                m.CustomerEvent.customer_id == cid,
                m.CustomerEvent.kind == "coupon.used",
                m.CustomerEvent.data["invoice"].as_string() == invoice.id,
            )
        )
        if used:
            record(
                db,
                tenant,
                cid,
                used.resource_id,
                "coupon.restored",
                ctx.user.id,
                invoice=invoice.id,
                policy=POLICY,
            )


class Adjustment(Input):
    delta: int = Field(ge=-100000, le=100000, strict=True)
    reason: str = Field(min_length=3, max_length=200)
    expires: int | None = Field(None, ge=1, le=4102444800, strict=True)


class Coupon(Input):
    store_id: str
    product_id: str
    discount_minor: int = Field(ge=1, le=10000000, strict=True)
    minimum_minor: int = Field(ge=0, le=100000000, strict=True)
    starts: int = Field(ge=0, le=4102444800, strict=True)
    expires: int = Field(ge=1, le=4102444800, strict=True)
    limit: int = Field(default=1, ge=1, le=100, strict=True)
    tier: Literal["member", "silver", "gold"] = "member"
    campaign_id: str | None = None


def previous_event(db, ctx, cid, data, key, kind):
    from .main import owned

    permit(ctx, "owner")
    owned(db, m.Customer, cid, ctx)
    fingerprint = request_digest([ctx.tenant.id, key, kind])
    old = db.scalar(
        select(m.CustomerEvent).where(
            scope(ctx, m.CustomerEvent),
            m.CustomerEvent.kind == kind,
            m.CustomerEvent.data["fingerprint"].as_string() == fingerprint,
        )
    )
    body = request_digest(data.model_dump())
    if old and (old.customer_id != cid or old.data["body"] != body):
        fail("Idempotency conflict", 409)
    return old, {"fingerprint": fingerprint, "body": body, "policy": POLICY}


@router.post("/{cid}/adjust")
def adjust(
    cid: str,
    data: Adjustment,
    idempotency_key: str = Header(min_length=8, max_length=80),
    ctx=Depends(context),
    db: Session = Depends(database),
):
    kind = "points.adjusted"
    old, info = previous_event(db, ctx, cid, data, idempotency_key, kind)
    if old:
        return {"id": old.resource_id, "delta": old.data["delta"]}
    now = int(time.time())
    if not data.delta or (data.expires and (data.expires <= now or data.delta < 0)):
        fail("Only positive bonus points may have a future expiry")
    expire(db, ctx, cid, now)
    if data.delta < 0 and available(db, ctx.tenant.id, cid, now) + data.delta < 0:
        fail("Insufficient points", 409)
    item = m.Points(
        tenant_id=ctx.tenant.id,
        customer_id=cid,
        delta=data.delta,
        source="adjust:" + info["fingerprint"],
    )
    db.add(item)
    db.flush()
    record(db, ctx.tenant.id, cid, item.id, kind, ctx.user.id, **info, **data.model_dump())
    audit(db, ctx, kind, item.id)
    return {"id": item.id, "delta": item.delta}


@router.post("/{cid}/expire")
def sweep(cid: str, ctx=Depends(context), db: Session = Depends(database)):
    from .main import owned

    permit(ctx, "owner", "manager")
    require_all_stores(ctx)
    owned(db, m.Customer, cid, ctx)
    return {"expired": expire(db, ctx, cid, int(time.time()))}


@router.post("/{cid}/coupons")
def issue(
    cid: str,
    data: Coupon,
    idempotency_key: str = Header(min_length=8, max_length=80),
    ctx=Depends(context),
    db: Session = Depends(database),
):
    from .main import owned

    kind = "coupon.issued"
    old, info = previous_event(db, ctx, cid, data, idempotency_key, kind)
    if old:
        return {"code": old.resource_id, "policy": old.data["policy"]}
    owned(db, m.Store, data.store_id, ctx)
    owned(db, m.Product, data.product_id, ctx)
    if data.campaign_id:
        owned(db, m.Campaign, data.campaign_id, ctx)
    if data.expires <= max(int(time.time()), data.starts):
        fail("Choose a future expiry after the start")
    # The event primary key is the code, globally unique and bound to the customer.
    code = m.uid()
    db.add(
        m.CustomerEvent(
            id=code,
            tenant_id=ctx.tenant.id,
            customer_id=cid,
            resource_id=code,
            kind=kind,
            actor_id=ctx.user.id,
            data={**info, **data.model_dump()},
        )
    )
    audit(db, ctx, kind, code)
    return {"code": code, "policy": POLICY}


def remaining(db, tenant, cid, code, limit):
    changes = list(
        db.scalars(
            select(m.CustomerEvent.kind).where(
                m.CustomerEvent.tenant_id == tenant,
                m.CustomerEvent.customer_id == cid,
                m.CustomerEvent.resource_id == code,
            )
        )
    )
    return limit - changes.count("coupon.used") + changes.count("coupon.restored")


def summary(db, tenant, cid):
    now = int(time.time())
    balance = available(db, tenant, cid, now)
    coupons = []
    for row in db.scalars(
        select(m.CustomerEvent).where(
            m.CustomerEvent.tenant_id == tenant,
            m.CustomerEvent.customer_id == cid,
            m.CustomerEvent.kind == "coupon.issued",
        )
    ):
        c = row.data
        if c["expires"] <= now:
            continue
        left = remaining(db, tenant, cid, row.id, c["limit"])
        if left > 0:
            coupons.append(
                {
                    "code": row.id,
                    "remaining": left,
                    **{
                        k: c[k]
                        for k in (
                            "discount_minor",
                            "minimum_minor",
                            "tier",
                            "starts",
                            "expires",
                            "store_id",
                            "product_id",
                        )
                    },
                }
            )
    return {
        "balance": balance,
        "tier": next((k for k in reversed(TIERS) if balance >= TIERS[k]), "member"),
        "policy": POLICY,
        "coupons": coupons,
    }


@router.get("/{cid}")
def details(cid: str, ctx=Depends(context), db: Session = Depends(database)):
    from .main import owned

    permit(ctx, "owner", "manager", "cashier")
    require_all_stores(ctx)
    owned(db, m.Customer, cid, ctx)
    return summary(db, ctx.tenant.id, cid)


def apply(db, ctx, sale, lines):
    if not sale.coupon:
        return lines
    if not sale.customer_id or any(d for _, _, d in lines):
        fail("Select a customer and remove other discounts", 409)
    row = db.scalar(
        select(m.CustomerEvent).where(
            scope(ctx, m.CustomerEvent),
            m.CustomerEvent.id == sale.coupon,
            m.CustomerEvent.kind == "coupon.issued",
            m.CustomerEvent.customer_id == sale.customer_id,
        )
    )
    if not row:
        fail("Coupon not found", 404)
    c = row.data
    now = int(time.time())
    if (
        c["store_id"] != sale.store_id
        or not c["starts"] <= now < c["expires"]
        or c["policy"] != POLICY
        or available(db, ctx.tenant.id, sale.customer_id, now) < TIERS[c["tier"]]
        or sum(minor(p.price_minor * q) for p, q, _ in lines) < c["minimum_minor"]
        or remaining(db, ctx.tenant.id, sale.customer_id, row.id, c["limit"]) <= 0
    ):
        fail("Coupon is not eligible for this purchase", 409)
    if not any(
        p.id == c["product_id"] and minor(p.price_minor * q) > c["discount_minor"]
        for p, q, _ in lines
    ):
        fail("Coupon requires an eligible product above the discount amount", 409)
    return [(p, q, c["discount_minor"] if p.id == c["product_id"] else d) for p, q, d in lines]
