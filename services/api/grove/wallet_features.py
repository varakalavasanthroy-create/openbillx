"""Private deadline feed and append-only, self-reported expense splits."""

from datetime import date, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Header
from pydantic import Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db as m
from .auth import database, user
from .domain import fail, request_digest
from .schemas import Input

router = APIRouter(prefix="/api/v1/wallet", tags=["Private wallet"])
Kind = Literal["warranty", "return"]
RequestKey = Annotated[str, Header(min_length=8, max_length=100)]


class ReminderSettings(Input):
    timezone: str = Field(min_length=1, max_length=64)
    days_before: int = Field(ge=0, le=365, strict=True)

    @field_validator("timezone")
    @classmethod
    def timezone_exists(cls, value):
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise ValueError("Unknown timezone") from exc
        return value


def deadline(receipt, kind):
    return getattr(receipt, kind + "_until")


def reminder_details(row, receipt):
    end = deadline(receipt, row.kind)
    remaining = (
        (date.fromisoformat(end) - datetime.now(ZoneInfo(row.timezone)).date()).days
        if end
        else None
    )
    return {
        "receipt_id": receipt.id,
        "merchant": receipt.merchant,
        "kind": row.kind,
        "deadline": end,
        "days_before": row.days_before,
        "timezone": row.timezone,
        "days_left": remaining,
        "status": "no_deadline"
        if remaining is None
        else "expired"
        if remaining < 0
        else "due"
        if remaining <= row.days_before
        else "upcoming",
    }


def reminder_query(account, receipt_id, kind):
    return select(m.Reminder).where(
        m.Reminder.user_id == account.id,
        m.Reminder.receipt_id == receipt_id,
        m.Reminder.kind == kind,
    )


@router.put("/{receipt_id}/reminders/{kind}")
def schedule(
    receipt_id: str,
    kind: Kind,
    data: ReminderSettings,
    account=Depends(user),
    db: Session = Depends(database),
):
    from .main import wallet_owned

    receipt = wallet_owned(db, receipt_id, account)
    if not deadline(receipt, kind):
        fail("Save a deadline before setting a reminder", 409)
    row = db.scalar(reminder_query(account, receipt_id, kind))
    if row is None:
        row = m.Reminder(user_id=account.id, receipt_id=receipt.id, kind=kind)
        db.add(row)
    row.timezone = data.timezone
    row.days_before = data.days_before
    from .care import profile, refresh_receipt

    if kind == "return" and (extra := profile(db, account, receipt.id)) and extra.returned_on:
        fail("This return is marked complete", 409)
    refresh_receipt(db, account, receipt, kind)
    return reminder_details(row, receipt)


@router.delete("/{receipt_id}/reminders/{kind}")
def unsubscribe(
    receipt_id: str, kind: Kind, account=Depends(user), db: Session = Depends(database)
):
    row = db.scalar(reminder_query(account, receipt_id, kind))
    if row:
        db.delete(row)
    from .care import replace_alert

    replace_alert(db, account, "receipt_" + kind, receipt_id, None, None)
    return {"subscribed": False}


@router.get("/reminders")
def reminders(due_only: bool = False, account=Depends(user), db: Session = Depends(database)):
    rows = db.execute(
        select(m.Reminder, m.WalletReceipt)
        .join(m.WalletReceipt, m.Reminder.receipt_id == m.WalletReceipt.id)
        .where(m.Reminder.user_id == account.id, m.WalletReceipt.user_id == account.id)
    )
    completed = set(
        db.scalars(
            select(m.WalletProfile.receipt_id).where(
                m.WalletProfile.user_id == account.id, m.WalletProfile.returned_on.is_not(None)
            )
        )
    )
    result = [
        reminder_details(row, receipt)
        for row, receipt in rows
        if row.kind != "return" or receipt.id not in completed
    ]
    return sorted(
        (r for r in result if not due_only or r["status"] == "due"),
        key=lambda r: r["deadline"] or "9999-12-31",
    )


class Participant(Input):
    name: str = Field(min_length=1, max_length=60)
    units: int = Field(default=1, ge=1, le=100000000, strict=True)


class Plan(Input):
    mode: Literal["equal", "weights", "basis_points", "amounts"] = "equal"
    people: list[Participant] = Field(min_length=2, max_length=30)
    expected_minor: int = Field(gt=0, le=2**53 - 1, strict=True)
    included_tax_minor: int | None = Field(default=None, ge=0, le=2**53 - 1, strict=True)
    included_tip_minor: int = Field(default=0, ge=0, le=2**53 - 1, strict=True)

    @model_validator(mode="after")
    def validate_shares(self):
        if (self.included_tax_minor or 0) + self.included_tip_minor > self.expected_minor:
            raise ValueError("Tax and tip must already be included in the receipt total")
        if len({p.name.casefold() for p in self.people}) != len(self.people):
            raise ValueError("Use distinct participant names")
        total = sum(p.units for p in self.people)
        if self.mode == "equal" and total != len(self.people):
            raise ValueError("Equal splits require one unit each")
        if self.mode == "basis_points" and total != 10000:
            raise ValueError("Percentages must total 10000 basis points")
        if self.mode == "amounts" and total != self.expected_minor:
            raise ValueError("Shares must sum to the net receipt amount")
        return self


class Decision(Input):
    participant: str = Field(min_length=1, max_length=60)
    action: Literal["settled", "reopened"]


def apportion(amount: int, weights: list[int]) -> list[int]:
    """Exact largest remainders with stable input order for ties."""
    if amount == 0:
        return [0] * len(weights)
    total = sum(weights)
    parts = [divmod(amount * weight, total) for weight in weights]
    left = amount - sum(whole for whole, _ in parts)
    order = sorted(range(len(parts)), key=lambda i: -parts[i][1])
    extra = set(order[:left])
    return [whole + int(i in extra) for i, (whole, _) in enumerate(parts)]


def allocate(data: Plan, issuer_tax: int | None = None):
    tax = data.included_tax_minor
    if issuer_tax is not None:
        if tax is not None and tax != issuer_tax:
            fail("The tax must match the issued receipt", 422)
        tax = issuer_tax
    if (tax or 0) + data.included_tip_minor > data.expected_minor:
        fail("Tax and tip cannot exceed the net total", 422)
    totals = apportion(data.expected_minor, [p.units for p in data.people])
    taxes = apportion(tax or 0, totals)
    # Allocate tips against remaining capacity so no share has a negative base.
    capacity = [amount - value for amount, value in zip(totals, taxes, strict=True)]
    tips = apportion(data.included_tip_minor, capacity)
    return [
        {
            "participant": p.name,
            "amount_minor": totals[i],
            "tax_minor": taxes[i] if tax is not None else None,
            "tip_minor": tips[i],
            "remainder_minor": capacity[i] - tips[i],
            "tax_source": "issuer"
            if issuer_tax is not None
            else "personal"
            if tax is not None
            else "unknown",
        }
        for i, p in enumerate(data.people)
    ]


def known_tax(db, receipt) -> int | None:
    if receipt.invoice_id:
        # After a refund the gross tax is no longer authoritative for the net share.
        return db.scalar(
            select(m.Invoice.tax_minor).where(
                m.Invoice.id == receipt.invoice_id,
                m.Invoice.claimed_by == receipt.user_id,
                m.Invoice.refunded_minor == 0,
            )
        )
    return None


def current_amount(db, receipt):
    from .main import net_wallet_amount

    invoice = (
        db.scalar(
            select(m.Invoice).where(
                m.Invoice.id == receipt.invoice_id, m.Invoice.claimed_by == receipt.user_id
            )
        )
        if receipt.invoice_id
        else None
    )
    return net_wallet_amount(receipt, invoice)


def latest(db, receipt):
    return db.scalar(
        select(m.SplitPlan)
        .where(m.SplitPlan.user_id == receipt.user_id, m.SplitPlan.receipt_id == receipt.id)
        .order_by(m.SplitPlan.created_at.desc(), m.SplitPlan.id.desc())
        .limit(1)
    )


def summary(db, row, receipt):
    from .main import encoded

    history = [
        {"participant": e.participant, "action": e.action, "at": encoded(e.created_at)}
        for e in db.scalars(
            select(m.SplitEvent)
            .where(m.SplitEvent.user_id == receipt.user_id, m.SplitEvent.plan_id == row.id)
            .order_by(m.SplitEvent.created_at, m.SplitEvent.id)
        )
    ]
    states = {e["participant"]: e["action"] for e in history}
    amount = current_amount(db, receipt)
    confirmed = sum(
        o["amount_minor"] for o in row.obligations if states.get(o["participant"]) == "settled"
    )
    return {
        "recorded_minor": confirmed,
        "outstanding_minor": row.amount_minor - confirmed if row.amount_minor == amount else None,
        "provider_verified": False,
        "issuer_tax_minor": known_tax(db, receipt),
        "id": row.id,
        "currency": receipt.currency,
        "amount_minor": row.amount_minor,
        "net_minor": amount,
        "needs_review": row.amount_minor != amount,
        "history": history,
        "obligations": [
            {**o, "settled": states.get(o["participant"]) == "settled"} for o in row.obligations
        ],
    }


@router.get("/{receipt_id}/plan")
def read_plan(receipt_id: str, account=Depends(user), db: Session = Depends(database)):
    from .main import wallet_owned

    receipt = wallet_owned(db, receipt_id, account)
    row = latest(db, receipt)
    return (
        summary(db, row, receipt)
        if row
        else {
            "net_minor": current_amount(db, receipt),
            "id": None,
            "issuer_tax_minor": known_tax(db, receipt),
        }
    )


@router.post("/{receipt_id}/plan", status_code=201)
def save_plan(
    receipt_id: str,
    data: Plan,
    idempotency_key: RequestKey,
    account=Depends(user),
    db: Session = Depends(database),
):
    from .main import wallet_owned

    receipt = wallet_owned(db, receipt_id, account)
    # Preserve the request digest for existing splits created before tax/tip details.
    payload = data.model_dump()
    if data.included_tax_minor is None:
        payload.pop("included_tax_minor")
    if not data.included_tip_minor:
        payload.pop("included_tip_minor")
    fingerprint = request_digest({"receipt_id": receipt_id, **payload})
    prior = db.scalar(
        select(m.SplitPlan).where(
            m.SplitPlan.user_id == account.id, m.SplitPlan.request_key == idempotency_key
        )
    )
    if prior:
        if prior.request_hash != fingerprint:
            fail("Split key already used", 409)
        return summary(db, prior, receipt)
    if current_amount(db, receipt) != data.expected_minor:
        fail("Receipt amount changed. Review the split.", 409)
    previous = latest(db, receipt)
    if previous and previous.amount_minor == data.expected_minor:
        fail("This receipt already has a split", 409)
    if previous and any(o["settled"] for o in summary(db, previous, receipt)["obligations"]):
        fail("Reopen previous settlements before rebalancing", 409)
    row = m.SplitPlan(
        user_id=account.id,
        receipt_id=receipt_id,
        amount_minor=data.expected_minor,
        request_key=idempotency_key,
        request_hash=fingerprint,
        obligations=allocate(data, known_tax(db, receipt)),
    )
    db.add(row)
    db.flush()
    return summary(db, row, receipt)


@router.post("/{receipt_id}/plan/{plan_id}/events")
def record_event(
    receipt_id: str,
    plan_id: str,
    data: Decision,
    idempotency_key: RequestKey,
    account=Depends(user),
    db: Session = Depends(database),
):
    from .main import wallet_owned

    receipt = wallet_owned(db, receipt_id, account)
    row = latest(db, receipt)
    if not row or row.id != plan_id:
        fail("No matching current plan", 404)
    view = summary(db, row, receipt)
    prior = db.scalar(
        select(m.SplitEvent).where(
            m.SplitEvent.user_id == account.id, m.SplitEvent.request_key == idempotency_key
        )
    )
    if prior:
        if (prior.plan_id, prior.participant, prior.action) != (
            plan_id,
            data.participant,
            data.action,
        ):
            fail("Decision key already used", 409)
        return view
    share = next((o for o in view["obligations"] if o["participant"] == data.participant), None)
    if not share:
        fail("Participant not found", 404)
    if data.action == "settled" and view["needs_review"]:
        fail("A refund changed this receipt. Rebalance first.", 409)
    if share["settled"] == (data.action == "settled"):
        fail("Settlement state already recorded", 409)
    db.add(
        m.SplitEvent(
            plan_id=plan_id, user_id=account.id, request_key=idempotency_key, **data.model_dump()
        )
    )
    db.flush()
    return summary(db, row, receipt)
