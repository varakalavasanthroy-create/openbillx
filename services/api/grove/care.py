"""Private receipt annotations, reviewed warranties and non-financial renewal tracking."""

from calendar import monthrange
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, Query
from pydantic import Field, StrictBool, StringConstraints, model_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from . import db as m
from .access import bind_scope
from .auth import database, user
from .domain import fail, request_digest
from .schemas import Input
from .wallet_features import ReminderSettings

router = APIRouter(prefix="/api/v1/wallet", tags=["Wallet care"])
Id = Annotated[str, StringConstraints(pattern="^[0-9a-f]{32}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Key = Annotated[str, Header(min_length=8, max_length=100)]


def record(db, account, action, resource_id):
    db.add(m.PrivateAction(user_id=account.id, action=action, resource_id=resource_id))


class PrivateItem(Input):
    name: Label
    amount_minor: int = Field(strict=True, ge=0, le=100000000)


class Profile(Input):
    revision: int = Field(strict=True, ge=0)
    tags: list[
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    ] = Field(default_factory=list, max_length=20)
    items: list[PrivateItem] = Field(default_factory=list, max_length=100)
    proofs: list[Id] = Field(default_factory=list, max_length=10)
    returned_on: date | None = None

    @model_validator(mode="after")
    def distinct(self):
        if len(set(self.proofs)) != len(self.proofs) or len(
            {tag.casefold() for tag in self.tags}
        ) != len(self.tags):
            raise ValueError("Duplicate tags or attachments")
        return self


class Preference(ReminderSettings):
    snooze_until: date | None = None


class Warranty(Input):
    kind: Literal["warranty"]
    receipt_id: Id
    line: int = Field(strict=True, ge=0, lt=1000)
    serial: str = Field(default="", max_length=100)
    end: date
    source: Literal["receipt", "retailer", "warranty_card", "user"]
    confidence: Literal["uncertain", "reported", "documented"]
    proof_id: Id | None = None
    contact: str = Field(default="", max_length=180)
    claim: Literal["none", "requested", "approved", "rejected", "closed"] = "none"
    confirmed: StrictBool
    reminder: Preference | None = None


class Subscription(Input):
    kind: Literal["subscription"]
    merchant: Label
    renewal: date
    recurrence: Literal["weekly", "monthly", "quarterly", "yearly"]
    amount_minor: int = Field(strict=True, ge=0, le=100000000)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    source: Literal["manual", "suggested"] = "manual"
    confirmed: StrictBool
    reminder: Preference | None = None


Details = Annotated[Warranty | Subscription, Field(discriminator="kind")]


class Revision(Input):
    revision: int = Field(strict=True, ge=1)


class Edit(Revision):
    details: Details


class Decision(Revision):
    action: Literal["advance", "cancel"]


def owner_proof(db, account, document_id):
    doc = db.scalar(
        select(m.Document).where(m.Document.id == document_id, m.Document.user_id == account.id)
    )
    if not doc or doc.state not in {"review_required", "imported"}:
        fail("Reviewed attachment unavailable", 404)
    return doc


def profile(db, account, receipt_id):
    return db.scalar(
        select(m.WalletProfile).where(
            m.WalletProfile.receipt_id == receipt_id, m.WalletProfile.user_id == account.id
        )
    )


def purchase_lines(db, account, receipt, extra):
    if receipt.invoice_id:
        invoice = db.scalar(
            select(m.Invoice).where(
                m.Invoice.id == receipt.invoice_id, m.Invoice.claimed_by == account.id
            )
        )
        if not invoice:
            fail("Claimed purchase unavailable", 404)
        return [
            dict(name=line["name"], amount_minor=line["total_minor"])
            for line in invoice.snapshot["lines"]
        ]
    return extra.items if extra else []


def profile_output(db, account, receipt, row):
    return dict(
        revision=row.revision if row else 0,
        tags=row.tags if row else [],
        proofs=row.proofs if row else [],
        returned_on=row.returned_on if row else None,
        items=purchase_lines(db, account, receipt, row),
        immutable_items=bool(receipt.invoice_id),
        purchased_on=receipt.purchased_on,
        source=receipt.provenance,
    )


@router.get("/{receipt_id}/personal")
def personal(receipt_id: str, account=Depends(user), db: Session = Depends(database)):
    from .main import wallet_owned

    receipt = wallet_owned(db, receipt_id, account)
    return profile_output(db, account, receipt, profile(db, account, receipt.id))


@router.put("/{receipt_id}/personal")
def save_personal(
    receipt_id: str, data: Profile, account=Depends(user), db: Session = Depends(database)
):
    from .main import wallet_owned

    receipt = wallet_owned(db, receipt_id, account)
    row = profile(db, account, receipt.id)
    if data.revision != (row.revision if row else 0):
        fail("Purchase details changed. Reload before editing.", 409)
    if (
        data.returned_on
        and not date.fromisoformat(receipt.purchased_on) <= data.returned_on <= m.now().date()
    ):
        fail("Check the completed return date", 422)
    if receipt.invoice_id and data.items:
        fail("Issued lines cannot be edited", 409)
    if data.items and sum(i.amount_minor for i in data.items) != receipt.amount_minor:
        fail("Enter line amounts including tax that add up to the original purchase", 422)
    for proof_id in data.proofs:
        owner_proof(db, account, proof_id)
    lines = [i.model_dump() for i in data.items]
    if row and not receipt.invoice_id and row.items != lines:
        for covered in db.scalars(
            select(m.CareRecord).where(
                m.CareRecord.user_id == account.id, m.CareRecord.receipt_id == receipt.id
            )
        ):
            index = covered.details["line"]
            if index >= len(lines) or lines[index] != row.items[index]:
                fail("A warranty references this item. Keep the item unchanged.", 409)
    if not row:
        row = m.WalletProfile(user_id=account.id, receipt_id=receipt.id)
        db.add(row)
    row.revision = data.revision + 1
    row.tags = data.tags
    row.items = lines
    row.proofs = data.proofs
    row.returned_on = data.returned_on.isoformat() if data.returned_on else None
    db.flush()
    refresh_receipt(db, account, receipt, "return")
    record(db, account, "wallet.private_details_updated", receipt.id)
    return profile_output(db, account, receipt, row)


def replace_alert(db, account, kind, resource_id, end, preference):
    existing = db.scalar(
        select(m.WalletAlert).where(
            m.WalletAlert.user_id == account.id,
            m.WalletAlert.kind == kind,
            m.WalletAlert.resource_id == resource_id,
        )
    )
    due = None
    if end and preference:
        zone = ZoneInfo(preference.timezone)
        if preference.snooze_until and preference.snooze_until > end:
            fail("Snooze cannot go beyond the deadline", 422)
        if end >= m.now().astimezone(zone).date():
            day = max(
                end - timedelta(days=preference.days_before), preference.snooze_until or date.min
            )
            due = int(datetime.combine(day, time(9), zone).timestamp())
    if existing:
        clock = db.scalar(
            select(m.DeliveryClock).where(m.DeliveryClock.id == existing.clock_id).with_for_update()
        )
        if (
            due is not None
            and clock
            and clock.due_at == due
            and existing.deadline == end.isoformat()
            and existing.timezone == preference.timezone
        ):
            return
        db.delete(existing)
        db.flush()
        if clock:
            bind_scope(db, "detached_clock", clock.id)
            db.delete(clock)
            db.flush()
            bind_scope(db, "detached_clock", "")
    if due is not None:
        clock = m.DeliveryClock(due_at=due)
        db.add(clock)
        db.flush()
        db.add(
            m.WalletAlert(
                user_id=account.id,
                clock_id=clock.id,
                kind=kind,
                resource_id=resource_id,
                deadline=end.isoformat(),
                timezone=preference.timezone,
            )
        )


def refresh_receipt(db, account, receipt, kind):
    from .wallet_features import reminder_query

    db.flush()
    setting = db.scalar(reminder_query(account, receipt.id, kind))
    raw = getattr(receipt, kind + "_until")
    extra = profile(db, account, receipt.id)
    if kind == "return" and extra and extra.returned_on:
        raw = None
    preference = (
        Preference(days_before=setting.days_before, timezone=setting.timezone) if setting else None
    )
    replace_alert(
        db,
        account,
        "receipt_" + kind,
        receipt.id,
        date.fromisoformat(raw) if raw else None,
        preference,
    )


def deliver_due(db: Session, now: int):
    """One atomic state transition per job, even across retries or multiple workers."""
    bind_scope(db, "task", "reminders")
    table = m.DeliveryClock
    ids = list(
        db.scalars(
            select(table.id)
            .where(table.delivered_at.is_(None), table.due_at <= now)
            .order_by(table.due_at, table.id)
            .limit(100)
            .with_for_update(skip_locked=True)
        )
    )
    if not ids:
        return 0
    delivered = db.scalars(
        update(table)
        .where(table.id.in_(ids), table.delivered_at.is_(None))
        .values(delivered_at=now)
        .returning(table.id)
    )
    return len(list(delivered))


@router.get("/inbox")
def inbox(
    unread: bool = True,
    offset: int = Query(0, ge=0),
    account=Depends(user),
    db: Session = Depends(database),
):
    a, c = m.WalletAlert, m.DeliveryClock
    query = (
        select(a, c.delivered_at)
        .join(c, a.clock_id == c.id)
        .where(a.user_id == account.id, c.delivered_at.is_not(None))
    )
    if unread:
        query = query.where(a.opened_at.is_(None))
    result = []
    for alert, stamp in db.execute(
        query.order_by(c.delivered_at.desc(), a.id).offset(offset).limit(50)
    ):
        day = m.now().astimezone(ZoneInfo(alert.timezone)).date()
        result.append(
            dict(
                id=alert.id,
                kind=alert.kind,
                resource_id=alert.resource_id,
                delivered_at=stamp,
                deadline=alert.deadline,
                timezone=alert.timezone,
                opened_at=alert.opened_at,
                expired=alert.deadline < day.isoformat(),
            )
        )
    return result


@router.post("/inbox/{alert_id}/read")
def acknowledge(alert_id: str, account=Depends(user), db: Session = Depends(database)):
    row = db.scalar(
        select(m.WalletAlert)
        .join(m.DeliveryClock, m.WalletAlert.clock_id == m.DeliveryClock.id)
        .where(
            m.WalletAlert.id == alert_id,
            m.WalletAlert.user_id == account.id,
            m.DeliveryClock.delivered_at.is_not(None),
        )
    )
    if not row:
        fail("Alert not found", 404)
    row.opened_at = row.opened_at or int(m.now().timestamp())
    return {"opened_at": row.opened_at}


def serialize(row):
    return dict(id=row.id, revision=row.revision, details=row.details)


def owned(db, account, record_id):
    row = db.scalar(
        select(m.CareRecord).where(m.CareRecord.user_id == account.id, m.CareRecord.id == record_id)
    )
    if not row:
        fail("Tracker not found", 404)
    return row


def apply(db, account, row, data, anchor=None):
    from .main import wallet_owned

    values = data.model_dump(mode="json")
    if row.revision and row.details.get("cancelled"):
        fail("Cancelled entries cannot be reactivated", 409)
    if row.revision and row.kind != data.kind:
        fail("Tracker type cannot change", 409)
    if not data.confirmed and data.reminder:
        fail("Confirm the details before enabling notifications", 422)
    if isinstance(data, Warranty):
        receipt = wallet_owned(db, data.receipt_id, account)
        if row.revision and (row.receipt_id != receipt.id or row.details["line"] != data.line):
            fail("Cannot transfer a warranty to another item", 409)
        items = purchase_lines(db, account, receipt, profile(db, account, receipt.id))
        if data.line >= len(items):
            fail("Select an existing receipt item", 422)
        start = date.fromisoformat(receipt.purchased_on)
        if data.end < start:
            fail("End date precedes purchase", 422)
        if data.proof_id:
            owner_proof(db, account, data.proof_id)
        if data.confidence == "documented" and not data.proof_id:
            fail("Attach a proof document or choose reported coverage", 422)
        values.update(
            item=items[data.line]["name"],
            merchant=receipt.merchant,
            purchased_on=start.isoformat(),
            duration_days=(data.end - start).days,
        )
        row.receipt_id = receipt.id
        end = data.end
    else:
        same_date = row.revision and row.details["renewal"] == data.renewal.isoformat()
        values["anchor_day"] = anchor or (
            row.details["anchor_day"] if same_date else data.renewal.day
        )
        end = data.renewal
    row.details = values
    row.kind = data.kind
    row.revision += 1
    db.add(row)
    db.flush()
    replace_alert(db, account, data.kind, row.id, end, data.reminder)
    record(db, account, "wallet." + data.kind + "_saved", row.id)
    return serialize(row)


@router.post("/care", status_code=201)
def create(
    data: Details, idempotency_key: Key, account=Depends(user), db: Session = Depends(database)
):
    fingerprint = request_digest(data.model_dump(mode="json"))
    existing = db.scalar(
        select(m.CareRecord).where(
            m.CareRecord.user_id == account.id, m.CareRecord.request_key == idempotency_key
        )
    )
    if existing:
        if existing.request_hash != fingerprint:
            fail("Request key already used for different details", 409)
        return serialize(existing)
    row = m.CareRecord(
        user_id=account.id, request_key=idempotency_key, request_hash=fingerprint, revision=0
    )
    return apply(db, account, row, data)


@router.get("/care")
def records(
    receipt_id: str | None = None,
    kind: Literal["warranty", "subscription"] | None = None,
    offset: int = Query(default=0, ge=0),
    account=Depends(user),
    db: Session = Depends(database),
):
    query = select(m.CareRecord).where(m.CareRecord.user_id == account.id)
    if kind:
        query = query.where(m.CareRecord.kind == kind)
    if receipt_id:
        query = query.where(m.CareRecord.receipt_id == receipt_id)
    return [
        serialize(row)
        for row in db.scalars(
            query.order_by(m.CareRecord.created_at.desc(), m.CareRecord.id).offset(offset).limit(50)
        )
    ]


@router.put("/care/{record_id}")
def revise(record_id: str, data: Edit, account=Depends(user), db: Session = Depends(database)):
    row = owned(db, account, record_id)
    if row.revision != data.revision:
        fail("Details changed. Reload to see the current version.", 409)
    return apply(db, account, row, data.details)


def next_date(current: date, anchor: int, recurrence: str) -> date:
    if recurrence == "weekly":
        return current + timedelta(days=7)
    delta = {"monthly": 1, "yearly": 12, "quarterly": 3}[recurrence]
    year, month = divmod(current.year * 12 + current.month - 1 + delta, 12)
    return date(year, month + 1, min(anchor, monthrange(year, month + 1)[1]))


@router.post("/care/{record_id}/decision")
def decide(record_id: str, data: Decision, account=Depends(user), db: Session = Depends(database)):
    row = owned(db, account, record_id)
    if row.revision != data.revision or row.details.get("cancelled"):
        fail("Tracker changed. Reload to see the current version.", 409)
    if data.action == "cancel":
        replace_alert(db, account, row.kind, row.id, None, None)
        row.details = {**row.details, "reminder": None, "cancelled": True}
        row.revision += 1
        record(db, account, "wallet." + row.kind + "_cancelled", row.id)
        return serialize(row)
    if row.kind != "subscription" or not row.details["confirmed"]:
        fail("Advance only a confirmed renewal", 409)
    values = dict(row.details)
    anchor = values.pop("anchor_day")
    current = Subscription.model_validate(values)
    try:
        current.renewal = next_date(current.renewal, anchor, current.recurrence)
    except (ValueError, OverflowError):
        fail("Renewal exceeds calendar limits", 422)
    if current.reminder:
        current.reminder.snooze_until = None
    return apply(db, account, row, current, anchor)
