import logging
import os
import secrets
import time
from dataclasses import dataclass

from fastapi import Depends, Header, Request
from pwdlib import PasswordHash
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session as DbSession

from .db import LoginSession, Membership, Session, Store, Tenant, User
from .domain import digest, fail

passwords = PasswordHash.recommended()
DUMMY_HASH = passwords.hash("timing-only-dummy-password")


def transactional_database(factory):
    with factory() as db:
        try:
            yield db
            db.commit()
            db.info.pop("uncommitted_uploads", None)
        except Exception:
            db.rollback()
            for path in db.info.pop("uncommitted_uploads", []):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    logging.getLogger(__name__).error(
                        "Private upload cleanup needs operator review"
                    )
            raise


def transaction():
    yield from transactional_database(Session)


def database(session: DbSession = Depends(transaction, scope="function")) -> DbSession:
    # Finish commit or rollback before FastAPI sends response headers. In particular,
    # another client must not be able to use a receipt after an acknowledged revocation.
    return session


def user(request: Request, db: DbSession = Depends(database)):
    authorization = request.headers.get("authorization", "")
    token = (
        authorization[7:]
        if authorization.startswith("Bearer ")
        else request.cookies.get("grove_session")
    )
    if not token:
        fail("Sign in required", 401)
    token_hash = digest(token)
    writing = request.method not in ("GET", "HEAD", "OPTIONS")
    postgres = db.get_bind().dialect.name == "postgresql"
    if postgres:
        statement = (
            select(User)
            .from_statement(
                text("SELECT * FROM public.grove_session_account(:token_hash, :writing, :at_time)")
            )
            .execution_options(populate_existing=True)
        )
        account = db.scalar(
            statement, {"token_hash": token_hash, "writing": writing, "at_time": int(time.time())}
        )
    else:
        query = (
            select(User)
            .join(LoginSession, LoginSession.user_id == User.id)
            .where(
                LoginSession.token_hash == token_hash, LoginSession.expires_at > int(time.time())
            )
        )
        account = db.scalar(query)
    if not account or account.disabled:
        fail("Session expired or revoked", 401)
    if writing:
        # A logout or expiry may have occurred while waiting on the user row.
        # Check again in a fresh statement after acquiring the lock.
        # Bind the transaction's RLS identity only for a still-active session.
        identity = (
            func.set_config("grove.user_id", LoginSession.user_id, True)
            if postgres
            else LoginSession.user_id
        )
        active = db.scalar(
            select(identity).where(
                LoginSession.token_hash == token_hash,
                LoginSession.user_id == account.id,
                LoginSession.expires_at > int(time.time()),
            )
        )
        if active != account.id:
            fail("Session expired or revoked", 401)
    elif postgres:
        db.execute(
            text("SELECT set_config('grove.user_id', :user, true)"),
            {"user": account.id},
        )
    db.info["register_session"] = digest("register:" + token_hash)
    return account


@dataclass
class Context:
    user: User
    tenant: Tenant
    role: str
    stores: frozenset[str] | None = None


def context(
    request: Request,
    account=Depends(user),
    db: DbSession = Depends(database),
    x_tenant: str | None = Header(default=None),
):
    query = (
        select(Membership, Tenant)
        .join(Tenant, Tenant.id == Membership.tenant_id)
        .where(Membership.user_id == account.id)
        .order_by(Membership.created_at, Membership.id)
        .limit(1)
    )
    if x_tenant:
        query = query.where(Membership.tenant_id == x_tenant)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        query = query.with_for_update(of=Tenant)
    selected = db.execute(query).first()
    if not selected:
        fail("Merchant membership required", 403)
    member, tenant = selected
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('grove.tenant_id', :tenant, true)"),
            {"tenant": tenant.id},
        )
    if member.role == "owner":
        return Context(account, tenant, member.role)
    # Read assignments after the tenant lock, including revocations during a wait.
    db.refresh(member)
    available = frozenset(db.scalars(select(Store.id).where(Store.tenant_id == tenant.id)))
    granted = member.store_ids
    if granted is None:  # legacy staff and invitations
        granted = available if len(available) == 1 else []
    allowed = available.intersection(granted)
    if not allowed:
        fail("Ask the owner to assign a store", 403)
    return Context(account, tenant, member.role, None if allowed == available else allowed)


def require_all_stores(ctx):
    if ctx.stores is not None:
        fail("This operation requires access to every store", 403)


def scope(ctx, model):
    condition = model.tenant_id == ctx.tenant.id
    if ctx.stores is not None:
        if model is Store:
            condition &= Store.id.in_(ctx.stores)
        elif hasattr(model, "store_id"):
            condition &= model.store_id.in_(ctx.stores)
    return condition


def permit(ctx, *roles):
    if ctx.role not in roles:
        fail("Your role cannot perform this action", 403)


def session_for(db, account, response):
    token = secrets.token_urlsafe(40)
    db.add(
        LoginSession(
            user_id=account.id,
            token_hash=digest(token),
            expires_at=int(time.time()) + 86400,
        )
    )
    response.set_cookie(
        "grove_session",
        token,
        httponly=True,
        secure=os.getenv("COOKIE_SECURE", "false") == "true",
        samesite="lax",
        max_age=86400,
        path="/",
    )
    return token
