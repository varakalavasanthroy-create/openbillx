import secrets
import time

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from .. import events, protection, tenancy
from .. import db as m
from .. import schemas as s
from ..access import bind_scope
from ..auth import (
    DUMMY_HASH,
    context,
    database,
    passwords,
    permit,
    require_all_stores,
    scope,
    session_for,
    user,
)
from ..domain import audit, digest, fail
from ..http_helpers import listed, output, owned

router = APIRouter()


def create_account(db, data):
    account = m.User(
        id=m.uid(),
        email=data.email.lower(),
        name=data.name,
        password_hash=passwords.hash(data.password),
    )
    bind_scope(db, "user_id", account.id)
    db.add(account)
    db.flush()
    bind_scope(db, "user_id", account.id)
    return account


@router.post("/api/v1/auth/register", status_code=201)
def register(data: s.Register, response: Response, db: DbSession = Depends(database)):
    account = create_account(db, data)
    if data.business:
        tenancy.provision(
            db,
            account,
            tenancy.Setup(
                organization=data.business,
                business=data.business,
                store=s.StoreInput(name="Main store"),
            ),
        )
    token = session_for(db, account, response)
    return {"user": output(account), "access_token": token, "token_type": "bearer"}


@router.post("/api/v1/auth/login")
def login(data: protection.Login, response: Response, db: DbSession = Depends(database)):
    bind_scope(db, "lookup_email", data.email.lower())
    account = db.scalar(select(m.User).where(m.User.email == data.email.lower()).with_for_update())
    valid = passwords.verify(data.password, account.password_hash if account else DUMMY_HASH)
    if not valid or not account or account.disabled:
        fail("Email or password is incorrect", 401)
    protection.second_factor(protection.settings(db, account), data.code)
    return {
        "user": output(account),
        "access_token": session_for(db, account, response),
        "token_type": "bearer",
    }


@router.post("/api/v1/auth/logout")
def logout(
    request: Request,
    response: Response,
    account=Depends(user),
    db: DbSession = Depends(database),
):
    auth = request.headers.get("authorization", "")
    token = auth[7:] if auth.startswith("Bearer ") else request.cookies.get("grove_session", "")
    session = db.scalar(select(m.LoginSession).where(m.LoginSession.token_hash == digest(token)))
    db.delete(session)
    response.delete_cookie("grove_session")
    return {"status": "signed_out"}


@router.get("/api/v1/me")
def me(account=Depends(user), db: DbSession = Depends(database)):
    memberships = db.execute(
        select(m.Membership, m.Tenant.name)
        .join(m.Tenant, m.Tenant.id == m.Membership.tenant_id)
        .where(m.Membership.user_id == account.id)
    )
    return {
        "user": output(account),
        "memberships": [{**output(row), "business": business} for row, business in memberships],
    }


@router.get("/api/v1/stores")
def stores(
    ctx=Depends(context),
    db: DbSession = Depends(database),
    offset: tenancy.Offset = 0,
    limit: tenancy.PageSize = 100,
):
    return listed(db, m.Store, ctx, offset, limit)


@router.post("/api/v1/stores", status_code=201)
def store_create(
    data: s.StoreInput,
    ctx=Depends(context),
    db: DbSession = Depends(database),
    key: tenancy.RetryKey = None,
):
    require_all_stores(ctx)
    permit(ctx, "owner", "manager")
    row = m.Store(id=m.uid(), tenant_id=ctx.tenant.id, **data.model_dump())
    if key:
        prior = tenancy.action(
            db, ctx.user, ctx.tenant.id, key, ["store", data.model_dump()], row.id
        )
        if prior:
            return output(owned(db, m.Store, prior, ctx))
    db.add(row)
    db.flush()
    audit(db, ctx, "store.created", row.id)
    return output(row)


@router.get("/api/v1/memberships")
def members(
    ctx=Depends(context),
    db: DbSession = Depends(database),
    offset: tenancy.Offset = 0,
    limit: tenancy.PageSize = 100,
):
    permit(ctx, "owner", "manager")
    require_all_stores(ctx)
    rows = listed(db, m.Membership, ctx, offset, limit)
    if ctx.role == "owner":
        names = dict(
            db.execute(
                select(m.User.id, m.User.email).where(
                    m.User.id.in_([row["user_id"] for row in rows])
                )
            ).all()
        )
        for row in rows:
            row["email"] = names.get(row["user_id"])
    return rows


def assigned_stores(db, ctx, requested):
    existing = set(db.scalars(select(m.Store.id).where(scope(ctx, m.Store))))
    if requested is None:
        if len(existing) != 1:
            fail("Select stores for the invitation")
        return list(existing)
    if not existing.issuperset(requested):
        fail("Store not found", 404)
    return sorted(set(requested))


@router.put("/api/v1/memberships/{membership_id}/stores")
def assign_stores(
    membership_id: str,
    data: s.StoreAccess,
    ctx=Depends(context),
    db: DbSession = Depends(database),
    key: tenancy.RetryKey = None,
):
    permit(ctx, "owner")
    member = owned(db, m.Membership, membership_id, ctx)
    if member.role == "owner":
        fail("Owners manage every store", 409)
    if key and tenancy.action(
        db,
        ctx.user,
        ctx.tenant.id,
        key,
        ["assign", membership_id, data.model_dump()],
        membership_id,
    ):
        return output(member)
    revoked = member.store_ids != [] and data.store_ids == []
    member.store_ids = assigned_stores(db, ctx, data.store_ids)
    if revoked:
        events.enqueue(db, ctx.tenant.id, "membership.revoked", member.id)
        audit(db, ctx, "membership.revoked", member.id)
    audit(db, ctx, "membership.stores_changed", member.id)
    return output(member)


@router.post("/api/v1/invitations", status_code=201)
def invite(data: s.InvitationInput, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner")
    token = secrets.token_urlsafe(32)
    row = m.Invitation(
        store_ids=assigned_stores(db, ctx, data.store_ids),
        tenant_id=ctx.tenant.id,
        email=data.email.lower(),
        role=data.role,
        token_hash=digest(token),
        expires_at=int(time.time()) + 86400,
    )
    db.add(row)
    db.flush()
    audit(db, ctx, "invitation.created", row.id)
    return {"token": token, "expires_at": row.expires_at, "delivery": "copy_link_only"}


@router.post("/api/v1/auth/accept-invitation")
def accept_invitation(
    data: s.InvitationAccept, response: Response, db: DbSession = Depends(database)
):
    bind_scope(db, "invitation_hash", digest(data.token))
    invite = db.scalar(
        select(m.Invitation).where(m.Invitation.token_hash == digest(data.token)).with_for_update()
    )
    if (
        not invite
        or invite.accepted
        or invite.expires_at <= time.time()
        or invite.email != data.email.lower()
    ):
        fail("Invalid invitation", 400)
    account = create_account(db, data)
    bind_scope(db, "tenant_id", invite.tenant_id)
    invite.accepted = True
    db.add(
        m.Membership(
            tenant_id=invite.tenant_id,
            user_id=account.id,
            role=invite.role,
            store_ids=invite.store_ids,
        )
    )
    return {"access_token": session_for(db, account, response)}


@router.post("/api/v1/memberships/join", status_code=201)
def join_business(data: s.Claim, account=Depends(user), db: DbSession = Depends(database)):
    bind_scope(db, "invitation_hash", digest(data.token))
    invitation = db.scalar(
        select(m.Invitation).where(m.Invitation.token_hash == digest(data.token)).with_for_update()
    )
    if (
        not invitation
        or invitation.email != account.email
        or invitation.accepted
        or invitation.expires_at <= time.time()
    ):
        fail("Invalid invitation", 400)
    if db.scalar(
        select(m.Membership.id).where(
            m.Membership.user_id == account.id, m.Membership.tenant_id == invitation.tenant_id
        )
    ):
        fail("Already a member. Ask the owner to change store access.", 409)
    bind_scope(db, "tenant_id", invitation.tenant_id)
    member = m.Membership(
        tenant_id=invitation.tenant_id,
        user_id=account.id,
        role=invitation.role,
        store_ids=invitation.store_ids,
    )
    db.add(member)
    invitation.accepted = True
    db.flush()
    db.add(
        m.Audit(
            tenant_id=member.tenant_id,
            actor_id=account.id,
            action="membership.joined",
            resource_id=member.id,
        )
    )
    return output(member)
