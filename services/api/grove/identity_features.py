"""Account-scoped session controls and portable personal data export."""

import time
from datetime import UTC

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from pydantic import Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession

from . import db as m
from .auth import database, passwords, session_for, user
from .domain import digest, fail
from .schemas import Input

router = APIRouter(prefix="/api/v1", tags=["Account security"])


class ChangePassword(Input):
    code: str = Field(default="", max_length=64)
    current_password: str = Field(min_length=12, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


def request_token_hash(request: Request) -> str:
    authorization = request.headers.get("authorization", "")
    token = (
        authorization[7:]
        if authorization.startswith("Bearer ")
        else request.cookies.get("grove_session", "")
    )
    return digest(token)


def locked_account(db: DbSession, account: m.User, request: Request):
    """Serialize account mutations and recheck authentication after acquiring the lock."""
    locked = db.scalar(
        select(m.User)
        .where(m.User.id == account.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    session = db.scalar(
        select(m.LoginSession).where(
            m.LoginSession.user_id == account.id,
            m.LoginSession.token_hash == request_token_hash(request),
            m.LoginSession.expires_at > int(time.time()),
        )
    )
    if locked is None or locked.disabled or session is None:
        fail("Session expired or revoked", 401)
    return locked, session


def session_metadata(session: m.LoginSession, current_hash: str) -> dict:
    return {
        "id": session.id,
        "created_at": jsonable_encoder(
            session.created_at.replace(tzinfo=UTC)
            if session.created_at.tzinfo is None
            else session.created_at
        ),
        "expires_at": session.expires_at,
        "current": session.token_hash == current_hash,
    }


@router.get("/auth/sessions")
def sessions(
    request: Request,
    account: m.User = Depends(user),
    db: DbSession = Depends(database),
    offset: int = Query(default=0, ge=0, le=10000),
):
    current_hash = request_token_hash(request)
    return [
        session_metadata(row, current_hash)
        for row in db.scalars(
            select(m.LoginSession)
            .where(
                m.LoginSession.user_id == account.id,
                m.LoginSession.expires_at > int(time.time()),
            )
            .order_by(m.LoginSession.created_at.desc(), m.LoginSession.id)
            .offset(offset)
            .limit(100)
        )
    ]


@router.delete("/auth/sessions/{session_id}")
def revoke_session(
    session_id: str,
    request: Request,
    response: Response,
    account: m.User = Depends(user),
    db: DbSession = Depends(database),
):
    account, active = locked_account(db, account, request)
    target = db.scalar(
        select(m.LoginSession).where(
            m.LoginSession.id == session_id,
            m.LoginSession.user_id == account.id,
        )
    )
    if target is None:
        fail("Session not found", 404)
    current = target.id == active.id
    db.delete(target)
    cookie = request.cookies.get("grove_session")
    if current and cookie and digest(cookie) == target.token_hash:
        response.delete_cookie("grove_session")
    return {"revoked": True, "current": current}


@router.post("/auth/revoke-other-sessions")
def revoke_other_sessions(
    request: Request,
    account: m.User = Depends(user),
    db: DbSession = Depends(database),
):
    account, active = locked_account(db, account, request)
    db.execute(
        delete(m.LoginSession).where(
            m.LoginSession.user_id == account.id,
            m.LoginSession.id != active.id,
        )
    )
    return {"other_sessions_revoked": True}


@router.post("/auth/change-password")
def change_password(
    data: ChangePassword,
    request: Request,
    response: Response,
    account: m.User = Depends(user),
    db: DbSession = Depends(database),
):
    account, _ = locked_account(db, account, request)
    if not passwords.verify(data.current_password, account.password_hash):
        fail("Current password is incorrect", 403)
    if data.current_password == data.new_password:
        fail("Choose a different password", 422)
    from .protection import second_factor, settings

    record = settings(db, account)
    second_factor(record, data.code)
    if record:
        record.recovery_hash = record.recovery_expires = None
        if record.last_step is None:
            record.encrypted_seed = record.enrollment_expires = None
    account.password_hash = passwords.hash(data.new_password)
    db.execute(delete(m.LoginSession).where(m.LoginSession.user_id == account.id))
    return {
        "password_changed": True,
        "access_token": session_for(db, account, response),
        "token_type": "bearer",
    }


def export_rows(db: DbSession, model, scope, fields: tuple[str, ...]) -> list[dict]:
    return [
        {field: jsonable_encoder(getattr(row, field)) for field in fields}
        for row in db.scalars(select(model).where(scope).order_by(model.created_at, model.id))
    ]


@router.get("/account/export")
def export_account(
    response: Response,
    account: m.User = Depends(user),
    db: DbSession = Depends(database),
):
    from .rewards import rewards
    from .wallet_groups import summary

    response.headers["Content-Disposition"] = 'attachment; filename="openbillx-account.json"'
    return {
        "schema": "openbillx.account-export.v1",
        "rewards": rewards(account, db),
        "wallet_groups": summary(db, account),
        "expense_rules": export_rows(
            db,
            m.ExpenseRule,
            m.ExpenseRule.user_id == account.id,
            ("id", "merchant", "category", "currency"),
        ),
        "expense_allocations": export_rows(
            db,
            m.ExpenseAllocation,
            m.ExpenseAllocation.user_id == account.id,
            ("id", "receipt_id", "mode", "net_minor", "parts"),
        ),
        "exported_at": jsonable_encoder(m.now()),
        "account": {
            "id": account.id,
            "name": account.name,
            "email": account.email,
            "created_at": jsonable_encoder(account.created_at),
        },
        "memberships": export_rows(
            db,
            m.Membership,
            m.Membership.user_id == account.id,
            ("tenant_id", "role", "created_at"),
        ),
        "receipts": export_rows(
            db,
            m.WalletReceipt,
            m.WalletReceipt.user_id == account.id,
            (
                "id",
                "invoice_id",
                "merchant",
                "purchased_on",
                "amount_minor",
                "currency",
                "category",
                "notes",
                "warranty_until",
                "return_until",
                "provenance",
                "created_at",
            ),
        ),
        "wallet_details": export_rows(
            db,
            m.WalletProfile,
            m.WalletProfile.user_id == account.id,
            ("receipt_id", "tags", "items", "proofs", "returned_on", "revision"),
        ),
        "warranties_and_renewals": export_rows(
            db,
            m.CareRecord,
            m.CareRecord.user_id == account.id,
            ("id", "revision", "details", "created_at"),
        ),
        "wallet_alerts": export_rows(
            db,
            m.WalletAlert,
            m.WalletAlert.user_id == account.id,
            ("kind", "resource_id", "deadline", "timezone", "opened_at"),
        ),
        "private_activity": export_rows(
            db,
            m.PrivateAction,
            m.PrivateAction.user_id == account.id,
            ("action", "resource_id", "created_at"),
        ),
        "reminders": export_rows(
            db,
            m.Reminder,
            m.Reminder.user_id == account.id,
            ("receipt_id", "kind", "timezone", "days_before", "created_at"),
        ),
        "splits": export_rows(
            db,
            m.SplitPlan,
            m.SplitPlan.user_id == account.id,
            ("id", "receipt_id", "amount_minor", "obligations", "created_at"),
        ),
        "split_events": export_rows(
            db,
            m.SplitEvent,
            m.SplitEvent.user_id == account.id,
            ("plan_id", "participant", "action", "created_at"),
        ),
        "budgets": export_rows(
            db,
            m.Budget,
            m.Budget.user_id == account.id,
            ("id", "month", "category", "currency", "limit_minor", "created_at"),
        ),
        "document_records": export_rows(
            db,
            m.Document,
            (m.Document.user_id == account.id)
            & m.Document.state.not_in(("delete_pending", "deleted")),
            ("id", "mime", "state", "result", "created_at"),
        ),
        "outgoing_shares": export_rows(
            db,
            m.Share,
            m.Share.owner_id == account.id,
            ("id", "receipt_id", "revoked", "created_at"),
        ),
        "privacy_requests": export_rows(
            db,
            m.PrivacyRequest,
            m.PrivacyRequest.user_id == account.id,
            ("id", "kind", "status", "created_at"),
        ),
    }
