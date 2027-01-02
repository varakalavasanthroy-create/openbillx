"""Email-bound private invitations. Only explicitly selected snapshot fields are shared."""

import secrets
import time
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import delete, or_, select, text
from sqlalchemy.orm import Session

from . import care
from . import db as m
from .auth import database, user
from .domain import fail, request_digest
from .expenses import Label
from .schemas import Input

router = APIRouter(prefix="/api/v1/wallet-groups", tags=["Wallet groups"])
Member = m.WalletMember
Grant = m.WalletGrant


class Invitation(Input):
    group_name: Label
    label: Label
    email: str = Field(min_length=5, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class Accept(Input):
    code: str = Field(min_length=32, max_length=80)


class Selection(Input):
    fields: list[
        Literal["merchant", "purchased_on", "amount_minor", "warranty_until", "return_until"]
    ] = Field(min_length=1, max_length=5)


def fingerprint(code, email):
    return request_digest({"wallet_group": code, "email": email.lower()})


def member_data(row):
    state = row.state
    if state == "pending" and row.expires_at <= int(time.time()):
        state = "expired"
    return dict(id=row.id, group_name=row.group_name, label=row.label, state=state)


def summary(db, account):
    rows = list(
        db.scalars(
            select(Member)
            .where(
                or_(Member.owner_id == account.id, Member.recipient_id == account.id),
                Member.state != "revoked",
            )
            .order_by(Member.group_name, Member.label, Member.id)
        )
    )
    outgoing = []
    incoming = []
    for grant, member in db.execute(
        select(Grant, Member)
        .join(Member, Member.id == Grant.member_id)
        .where(
            Member.state == "active",
            Member.recipient_id == Grant.recipient_id,
            Member.owner_id == Grant.owner_id,
            or_(Grant.owner_id == account.id, Grant.recipient_id == account.id),
        )
        .order_by(Grant.created_at.desc(), Grant.id)
    ):
        shared = dict(id=grant.id, group_name=member.group_name, snapshot=grant.snapshot)
        if grant.owner_id == account.id:
            outgoing.append(
                {
                    **shared,
                    "member_id": member.id,
                    "label": member.label,
                    "receipt_id": grant.receipt_id,
                }
            )
        else:
            incoming.append(shared)
    return dict(
        people=[member_data(r) for r in rows if r.owner_id == account.id],
        joined=[member_data(r) for r in rows if r.recipient_id == account.id],
        outgoing=outgoing,
        incoming=incoming,
    )


@router.get("")
def groups(account=Depends(user), db: Session = Depends(database)):
    return summary(db, account)


@router.post("/invitations", status_code=201)
def invite(data: Invitation, account=Depends(user), db: Session = Depends(database)):
    # The same response for existing and unknown addresses prevents directory enumeration.
    if data.email.lower() == account.email.lower():
        fail("Invite another account", 422)
    duplicate = db.scalar(
        select(Member.id).where(
            Member.owner_id == account.id,
            Member.group_name == data.group_name,
            Member.label == data.label,
            or_(
                Member.state == "active",
                (Member.state == "pending") & (Member.expires_at > int(time.time())),
            ),
        )
    )
    if duplicate:
        fail("This group already has that nickname. Use another or revoke the earlier invite.", 409)
    code = secrets.token_urlsafe(32)
    row = Member(
        owner_id=account.id,
        group_name=data.group_name,
        label=data.label,
        state="pending",
        token_hash=fingerprint(code, data.email),
        expires_at=int(time.time()) + 86400,
    )
    db.add(row)
    db.flush()
    care.record(db, account, "group.invited", row.id)
    return {**member_data(row), "code": code, "expires_at": row.expires_at}


@router.post("/accept")
def accept(data: Accept, account=Depends(user), db: Session = Depends(database)):
    key = fingerprint(data.code, account.email)
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT set_config('grove.wallet_invite', :hash, true)"), {"hash": key})
    row = db.scalar(
        select(Member).where(Member.state == "pending", Member.token_hash == key).with_for_update()
    )
    if not row or row.owner_id == account.id or row.expires_at <= int(time.time()):
        fail("Invitation unavailable", 404)
    row.recipient_id = account.id
    row.token_hash = None
    row.state = "active"
    db.flush()
    care.record(db, account, "group.joined", row.id)
    return member_data(row)


@router.delete("/members/{member_id}")
def remove(member_id: str, account=Depends(user), db: Session = Depends(database)):
    row = db.scalar(
        select(Member)
        .where(
            Member.id == member_id,
            or_(Member.owner_id == account.id, Member.recipient_id == account.id),
        )
        .with_for_update()
    )
    if not row:
        fail("Membership not found", 404)
    if row.state != "revoked":
        # Remove snapshots before the recipient loses access under the active-member policy.
        removed = db.scalars(
            delete(Grant)
            .where(
                Grant.member_id == row.id,
                or_(Grant.owner_id == account.id, Grant.recipient_id == account.id),
            )
            .returning(Grant.id)
        )
        for grant_id in removed:
            care.record(db, account, "group.share_revoked", grant_id)
        row.state = "revoked"
        row.token_hash = None
        care.record(
            db, account, "group.removed" if row.owner_id == account.id else "group.left", row.id
        )
    return {"revoked": True}


@router.put("/members/{member_id}/receipts/{receipt_id}")
def share(
    member_id: str,
    receipt_id: str,
    data: Selection,
    account=Depends(user),
    db: Session = Depends(database),
):
    from .main import wallet_owned

    row = db.scalar(
        select(Member)
        .where(Member.id == member_id, Member.owner_id == account.id, Member.state == "active")
        .with_for_update()
    )
    if not row or not row.recipient_id:
        fail("Active membership required", 404)
    receipt = wallet_owned(db, receipt_id, account)
    snapshot: dict[str, object] = {key: getattr(receipt, key) for key in data.fields}
    if "amount_minor" in snapshot:
        snapshot["currency"] = receipt.currency
    grant = db.scalar(
        select(Grant).where(
            Grant.member_id == row.id, Grant.receipt_id == receipt.id, Grant.owner_id == account.id
        )
    )
    if not grant:
        grant = Grant(
            owner_id=account.id,
            member_id=row.id,
            receipt_id=receipt.id,
            recipient_id=row.recipient_id,
        )
        db.add(grant)
    if grant.snapshot != snapshot:
        grant.snapshot = snapshot
        db.flush()
        care.record(db, account, "group.shared", grant.id)
    return dict(id=grant.id, snapshot=snapshot)


@router.delete("/receipts/{grant_id}")
def revoke(grant_id: str, account=Depends(user), db: Session = Depends(database)):
    grant = db.scalar(
        select(Grant).where(Grant.id == grant_id, Grant.owner_id == account.id).with_for_update()
    )
    if not grant:
        fail("Shared receipt not found", 404)
    db.delete(grant)
    care.record(db, account, "group.share_revoked", grant.id)
    return {"revoked": True}
