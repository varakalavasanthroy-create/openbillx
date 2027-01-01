import csv
import hashlib
import io
import json
import logging
import os
import secrets
import time
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal, TypedDict
from zoneinfo import ZoneInfo

import segno
from fastapi import Depends, FastAPI, Header, Query, Request, Response, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import func, select, text, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession
from starlette.concurrency import run_in_threadpool

from . import (
    billing_setup,
    books,
    care,
    catalog,
    costing,
    demand,
    directory,
    engagement,
    events,
    expenses,
    export_jobs,
    insights,
    kitchen,
    lots,
    loyalty,
    modules,
    offers,
    portable,
    private_files,
    protection,
    rate_limit,
    rewards,
    settlements,
    shifts,
    store_preferences,
    tenancy,
    trade,
    wallet_features,
    wallet_groups,
)
from . import db as m
from . import schemas as s
from .access import bind_scope, guard_runtime
from .auth import (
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
from .domain import (
    ReturnedLine,
    audit,
    calculate,
    digest,
    entry,
    fail,
    minor,
    post,
    request_digest,
    stock_balance,
    valid_gstin,
)
from .identity_features import router as identity_router
from .media import pdf_bytes
from .store_operations import create_order, receive_order
from .store_operations import router as store_operations_router

app = FastAPI(
    lifespan=private_files.lifecycle,
    title="OpenBillX API",
    version="0.1.0",
    max_body_size=6 * 1024 * 1024,
)
app.include_router(tenancy.router)
app.include_router(expenses.router)
app.include_router(export_jobs.router)
app.include_router(wallet_groups.router)
app.include_router(private_files.router)
app.include_router(care.router)
app.include_router(directory.router)
app.include_router(engagement.router)
app.include_router(rewards.router)
app.include_router(events.router)
app.include_router(portable.router)
app.include_router(insights.router)
app.include_router(identity_router)
app.include_router(protection.router)
app.include_router(wallet_features.router)
app.include_router(settlements.router)
app.include_router(trade.router)
app.include_router(books.router)
app.include_router(billing_setup.router)
app.include_router(kitchen.router)
app.include_router(loyalty.router)
app.include_router(modules.router)
app.include_router(demand.router)
app.include_router(catalog.router)
app.include_router(store_operations_router)
app.include_router(lots.router)
app.include_router(shifts.router)
app.include_router(offers.router)
app.include_router(store_preferences.router)
origins = rate_limit.normalize_origins(
    os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
)
trusted_proxies = rate_limit.parse_trusted_proxies(os.getenv("TRUSTED_PROXY_CIDRS"))
protection.validate_production(origins)
if os.getenv("APP_ENV") == "production":
    guard_runtime(m.engine)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "X-Tenant",
        "Idempotency-Key",
        "X-Checkout-Actor",
    ],
)
RECEIPT_TTL = int(os.getenv("RECEIPT_TTL_SECONDS", "2592000"))
if not 60 <= RECEIPT_TTL <= 90 * 86400:
    raise ValueError("RECEIPT_TTL_SECONDS must be between 60 and 7776000")
app.state.auth_sessions = m.Session
FILES = Path(os.getenv("DOCUMENT_DIR", "./data/documents"))


@app.middleware("http")
async def security(request: Request, call_next):
    request_id = secrets.token_hex(12)
    marker = m.request_id.set(request_id)
    start = time.monotonic()
    response = None
    try:
        response = await dispatch(request, call_next)
    finally:
        m.request_id.reset(marker)
        # Log route templates only. Never log query strings, headers, bodies or credentials.
        if os.getenv("APP_ENV") == "production":
            logging.getLogger("uvicorn.error").info(
                json.dumps(
                    {
                        "request_id": request_id,
                        "route": getattr(request.scope.get("route"), "path", "unmatched"),
                        "status": response.status_code if response else 500,
                        "elapsed_ms": round((time.monotonic() - start) * 1000),
                    },
                    separators=(",", ":"),
                )
            )
    response.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
            "X-Request-ID": request_id,
            "X-Frame-Options": "DENY",
        }
    )
    if os.getenv("COOKIE_SECURE") == "true":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


async def dispatch(request, call_next):
    if (
        request.method in ("POST", "PUT", "PATCH", "DELETE")
        and request.cookies.get("grove_session")
        and not request.headers.get("authorization", "").startswith("Bearer ")
    ):
        origin = request.headers.get("origin")
        if not origin or origin not in origins:
            return JSONResponse({"detail": "Origin rejected"}, status_code=403)
    if request.url.path.startswith("/api/v1/auth/") and request.method == "POST":
        peer = request.client.host if request.client else None
        key = rate_limit.resolve_client_ip(
            peer, ",".join(request.headers.getlist("x-forwarded-for")), trusted_proxies
        )
        allowed, retry_after = await run_in_threadpool(
            rate_limit.record, request.app.state.auth_sessions, key
        )
        if not allowed:
            return JSONResponse(
                {"detail": "Too many attempts. Retry in one minute."},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def validation_error(_, exc):
    # Input and context may include credentials, receipt tokens or private document text.
    return JSONResponse(
        {"detail": [{"loc": list(item["loc"]), "type": item["type"]} for item in exc.errors()]},
        status_code=422,
    )


@app.exception_handler(IntegrityError)
async def conflict(_, exc):
    return JSONResponse({"detail": "Conflicting or duplicate record"}, status_code=409)


def encoded(value):
    # SQLite drops offsets when loading UTC timestamps from DateTime columns.
    if isinstance(value, m.datetime) and value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return jsonable_encoder(value)


def output(record):
    return {
        column.name: encoded(getattr(record, column.name))
        for column in record.__table__.columns
        if column.name not in ("password_hash", "token_hash", "receipt_token_hash", "request_hash")
    }


def owned(db, model, record_id, ctx):
    item = db.scalar(select(model).where(model.id == record_id, scope(ctx, model)))
    if item is None:
        fail("Record not found", 404)
    return item


def wallet_owned(db, record_id, account):
    item = db.scalar(
        select(m.WalletReceipt).where(
            m.WalletReceipt.id == record_id, m.WalletReceipt.user_id == account.id
        )
    )
    if not item:
        fail("Receipt not found", 404)
    return item


def listed(db, model, ctx, offset=0, limit=100):
    return [
        output(row)
        for row in db.scalars(
            select(model)
            .where(scope(ctx, model))
            .order_by(model.created_at.desc(), model.id)
            .offset(max(0, offset))
            .limit(min(max(1, limit), 200))
        )
    ]


def receipt_by_token(db, token, lock=False):
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('grove.receipt_hash', :hash, true)"),
            {"hash": digest(token)},
        )
    query = select(m.Invoice).where(
        m.Invoice.receipt_token_hash == digest(token),
        m.Invoice.receipt_expires > int(time.time()),
        m.Invoice.revoked.is_(False),
    )
    if lock:
        query = query.with_for_update()
    invoice = db.scalar(query)
    if not invoice:
        fail("Receipt link expired or unavailable", 404)
    return invoice


SCHEMA = "0022"


@app.get("/health/live")
def live():
    return {"status": "ok"}


@app.get("/health/ready")
def ready(db: DbSession = Depends(database)):
    if db.scalar(text("SELECT version_num FROM alembic_version")) != SCHEMA:
        fail("Database migration required", 503)
    db.scalar(select(m.Tenant.id).limit(1))
    return {"status": "ready", "mode": "local_core", "version": "0.1.0"}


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


@app.post("/api/v1/auth/register", status_code=201)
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


@app.post("/api/v1/auth/login")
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


@app.post("/api/v1/auth/logout")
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


@app.get("/api/v1/me")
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


@app.get("/api/v1/stores")
def stores(
    ctx=Depends(context),
    db: DbSession = Depends(database),
    offset: tenancy.Offset = 0,
    limit: tenancy.PageSize = 100,
):
    return listed(db, m.Store, ctx, offset, limit)


@app.post("/api/v1/stores", status_code=201)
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


@app.get("/api/v1/memberships")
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


@app.put("/api/v1/memberships/{membership_id}/stores")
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


@app.post("/api/v1/invitations", status_code=201)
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


@app.post("/api/v1/auth/accept-invitation")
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


@app.post("/api/v1/memberships/join", status_code=201)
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


@app.get("/api/v1/products")
def products(
    q: str = "",
    store_id: str | None = None,
    offset: int = 0,
    limit: int = 100,
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    query = select(m.Product).where(
        m.Product.tenant_id == ctx.tenant.id, m.Product.active.is_(True)
    )
    if q:
        query = query.where(
            m.Product.name.contains(q, autoescape=True)
            | m.Product.sku.contains(q, autoescape=True)
            | (m.Product.barcode == q)
            | m.Product.variant_group.contains(q, autoescape=True)
        )
    if store_id:
        owned(db, m.Store, store_id, ctx)
    rows = db.scalars(
        query.order_by(m.Product.name, m.Product.id)
        .offset(max(0, offset))
        .limit(min(max(1, limit), 200))
    ).all()
    balances = catalog.page_stock(db, ctx, store_id, rows)
    return [
        {**output(row), "stock": balances.get(row.id, "0.000") if store_id else None}
        for row in rows
    ]


@app.post("/api/v1/products", status_code=201)
def create_product(data: s.ProductInput, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "inventory")
    aliases = [data.sku] + ([data.barcode] if data.barcode else [])
    if db.scalar(
        select(m.Product.id).where(
            scope(ctx, m.Product), m.Product.sku.in_(aliases) | m.Product.barcode.in_(aliases)
        )
    ):
        fail("SKU or barcode already in use", 409)
    row = m.Product(tenant_id=ctx.tenant.id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, ctx, "product.created", row.id)
    return output(row)


@app.post("/api/v1/inventory/adjust", status_code=201)
def stock_adjust(
    data: s.StockInput,
    ctx=Depends(context),
    db: DbSession = Depends(database),
    idempotency_key: str | None = Header(default=None, min_length=8, max_length=100),
):
    from .store_operations import append_event, replay

    permit(ctx, "owner", "manager")
    owned(db, m.Store, data.store_id, ctx)
    product = owned(db, m.Product, data.product_id, ctx)
    if idempotency_key:
        previous, fingerprint = replay(
            db, ctx, idempotency_key, "adjustment_posted", data.model_dump(mode="json")
        )
        if previous:
            return previous.payload
    quantity = lots.convert(product, data.quantity, data.input_unit)
    if not quantity:
        fail("Enter a nonzero movement")
    batch, expiry = lots.select_lot(
        db,
        ctx,
        data.store_id,
        product,
        quantity,
        data.batch,
        data.expires_on.isoformat() if data.expires_on else None,
        allow_expired=True,
    )
    if stock_balance(db, ctx.tenant.id, data.store_id, data.product_id) + quantity < 0:
        fail("Adjustment would make stock negative", 409)
    row = m.Stock(
        tenant_id=ctx.tenant.id,
        store_id=data.store_id,
        product_id=data.product_id,
        quantity=quantity,
        batch=batch,
        expires_on=expiry,
        reason=data.reason,
    )
    costing.adjustment(db, ctx, product, row, data.unit_cost_minor)
    db.flush()
    audit(db, ctx, "stock.adjusted", row.id)
    response = jsonable_encoder(output(row))
    if idempotency_key:
        append_event(db, ctx, idempotency_key, fingerprint, "adjustment_posted", row.id, response)
    return response


class ValuationLine(TypedDict):
    product_id: str
    sku: str
    unit: str
    name: str
    quantity: str
    value_minor: int | None


@app.get("/api/v1/inventory/valuation")
def valuation(store_id: str, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "inventory", "accountant")
    owned(db, m.Store, store_id, ctx)
    rows = db.execute(
        select(
            m.Product.id,
            m.Product.name,
            m.Product.sku,
            m.Product.unit,
            func.sum(m.Stock.quantity),
            func.sum(m.Stock.value_minor),
        )
        .join(m.Stock, m.Stock.product_id == m.Product.id)
        .where(scope(ctx, m.Product), scope(ctx, m.Stock), m.Stock.store_id == store_id)
        .group_by(m.Product.id, m.Product.name, m.Product.sku, m.Product.unit)
        .order_by(m.Product.name, m.Product.id)
    )
    lines: list[ValuationLine] = [
        {
            "product_id": key,
            "name": name,
            "sku": sku,
            "unit": unit,
            "quantity": str(qty),
            "value_minor": value,
        }
        for key, name, sku, unit, qty, value in rows
    ]
    return {
        "lines": lines,
        "costed_value_minor": sum(line["value_minor"] or 0 for line in lines),
        "unvalued_products": sum(
            line["value_minor"] is None and Decimal(line["quantity"]) != 0 for line in lines
        ),
    }


@app.get("/api/v1/inventory/history")
def stock_history(
    offset: int = 0,
    store_id: str | None = None,
    product_id: str | None = None,
    batch: str | None = None,
    before_id: str | None = None,
    limit: int = Query(100, ge=1, le=200),
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    """Page through authorized stock movements, newest first. A cursor belongs to its filter."""
    permit(ctx, "owner", "manager", "inventory", "accountant")
    stock = m.Stock
    query = select(stock).where(scope(ctx, stock))
    if store_id is not None:
        owned(db, m.Store, store_id, ctx)
        query = query.where(stock.store_id == store_id)
    if product_id is not None:
        owned(db, m.Product, product_id, ctx)
        query = query.where(stock.product_id == product_id)
    if batch is not None:
        query = query.where(stock.batch == batch)
    if before_id is not None:
        if offset:
            fail("Use either a movement cursor or an offset", 422)
        cursor = db.scalar(query.where(stock.id == before_id))
        if cursor is None:
            fail("Record not found", 404)
        query = query.where(
            (stock.created_at < cursor.created_at)
            | ((stock.created_at == cursor.created_at) & (stock.id > cursor.id))
        )
    rows = db.scalars(
        query.order_by(stock.created_at.desc(), stock.id).offset(max(0, offset)).limit(limit)
    )
    return [{**output(row), "quantity_text": format(row.quantity, ".3f")} for row in rows]


@app.post("/api/v1/inventory/transfer")
def transfer(
    data: s.StockInput,
    destination: str,
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    permit(ctx, "owner", "manager", "inventory")
    owned(db, m.Store, destination, ctx)
    owned(db, m.Store, data.store_id, ctx)
    product = owned(db, m.Product, data.product_id, ctx)
    data.quantity = lots.convert(product, data.quantity, data.input_unit)
    if data.quantity <= 0 or destination == data.store_id:
        fail("Transfer needs positive quantity and distinct stores")
    if stock_balance(db, ctx.tenant.id, data.store_id, data.product_id) < data.quantity:
        fail("Insufficient stock", 409)
    if data.unit_cost_minor is not None:
        fail("Transfer value follows the source stock")
    batch, expiry = lots.select_lot(
        db,
        ctx,
        data.store_id,
        product,
        -data.quantity,
        data.batch,
        data.expires_on.isoformat() if data.expires_on else None,
    )
    value = lots.value(db, ctx, data.store_id, product, batch, -data.quantity)
    ref = m.uid()
    for store, quantity in [
        (data.store_id, -data.quantity),
        (destination, data.quantity),
    ]:
        db.add(
            m.Stock(
                tenant_id=ctx.tenant.id,
                product_id=data.product_id,
                store_id=store,
                quantity=quantity,
                reason=data.reason,
                reference=ref,
                batch=batch,
                expires_on=expiry,
                value_minor=value if quantity < 0 or value is None else -value,
            )
        )
    audit(db, ctx, "stock.transferred", ref)
    return {"reference": ref}


def price_cart(data, ctx, db):
    """Price an authorized store's cart in request order."""
    if data.customer_id:
        owned(db, m.Customer, data.customer_id, ctx)
    ids = {line.product_id for line in data.lines}
    if len(ids) != len(data.lines):
        fail("Combine duplicate product lines")
    products = {
        item.id: item
        for item in db.scalars(
            select(m.Product).where(scope(ctx, m.Product), m.Product.id.in_(ids))
        )
    }
    if len(products) != len(ids):
        fail("Record not found", 404)
    price_list = trade.prices(db, ctx, data)
    lines = []
    for line in data.lines:
        product = trade.priced(products[line.product_id], price_list)
        if not product.active:
            fail("Product is inactive")
        if line.quote is not None and any(
            getattr(product, field) != value for field, value in line.quote.model_dump().items()
        ):
            fail("Price or tax changed. Review the current catalog and create a new sale.", 409)
        if line.discount_minor:
            permit(ctx, "owner", "manager")
        lines.append((product, line.quantity, line.discount_minor))
    totals = calculate(
        loyalty.apply(db, ctx, data, lines), data.place_of_supply != ctx.tenant.state_code
    )
    trade.classify(totals, price_list)
    selected = lots.sale_lots(db, ctx, data, products)
    for issued in totals["lines"]:
        if issued["product_id"] in selected:
            batch, expiry = selected[issued["product_id"]]
            issued["batch"] = batch
            issued["expires_on"] = expiry
    return totals, products


def sale_costs(db, ctx, data, products, batches):
    # The tenant write lock covers this snapshot through posting. Each item occurs once.
    stock = m.Stock
    rows = db.execute(
        select(stock.product_id, stock.batch, func.sum(stock.quantity), func.sum(stock.value_minor))
        .where(
            scope(ctx, stock),
            stock.store_id == data.store_id,
            stock.product_id.in_(list(products)),
        )
        .group_by(stock.product_id, stock.batch)
    )
    balances = {(key, batch): (quantity, value) for key, batch, quantity, value in rows}
    costs = {}
    for line in data.lines:
        quantity, value = balances.get(
            (line.product_id, batches[line.product_id].get("batch")), (0, None)
        )
        if quantity < line.quantity:
            fail("Insufficient stock. Review this provisional sale.", 409)
        if products[line.product_id].track_cost:
            costs[line.product_id] = costing.average_value(quantity, value, -line.quantity)
    return costs


@app.post("/api/v1/pos/preview")
def preview(data: s.Sale, ctx=Depends(context), db: DbSession = Depends(database)):
    owned(db, m.Store, data.store_id, ctx)
    totals, _ = price_cart(data, ctx, db)
    return totals


@app.post("/api/v1/pos/checkout", status_code=201)
def checkout(
    data: s.Sale,
    idempotency_key: str = Header(min_length=8, max_length=100),
    x_checkout_actor: str | None = Header(default=None, max_length=32),
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    if idempotency_key.startswith("draft:"):
        fail("Reserved draft checkout key")
    return issue_sale(data, idempotency_key, x_checkout_actor, ctx, db)


def issue_sale(data, idempotency_key, x_checkout_actor, ctx, db):
    permit(ctx, "owner", "manager", "cashier")
    if x_checkout_actor is not None and x_checkout_actor != ctx.user.id:
        fail("This queued sale belongs to a different account", 403)
    # Keys span a tenant. A change to another permitted store must still conflict.
    selected = db.execute(
        select(m.Store, m.Invoice)
        .outerjoin(
            m.Invoice,
            (m.Invoice.tenant_id == m.Store.tenant_id)
            & scope(ctx, m.Invoice)
            & (m.Invoice.idempotency_key == idempotency_key),
        )
        .where(scope(ctx, m.Store), m.Store.id == data.store_id)
    ).one_or_none()
    if selected is None:
        fail("Record not found", 404)
    store, previous = selected
    # Preserve the exact pre-quote digest for old pending and already-issued sales.
    payload = data.model_dump(mode="json")
    if payload["price_list_id"] is None:
        del payload["price_list_id"]
    if payload["coupon"] is None:
        del payload["coupon"]
    for line in payload["lines"]:
        if line["batch"] is None:
            del line["batch"]
        if line["quote"] is None:
            del line["quote"]
    payload_hash = request_digest({"actor": ctx.user.id, **payload})
    if previous:
        if previous.request_hash != payload_hash:
            fail("Idempotency key used with a different request", 409)
        return {**output(previous), "replayed": True, "receipt_token": None}
    if datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat() <= ctx.tenant.locked_through:
        fail("Accounting period is locked", 409)
    totals, products = price_cart(data, ctx, db)
    batches = {entry["product_id"]: entry for entry in totals["lines"]}
    costs = sale_costs(db, ctx, data, products, batches)
    ctx.tenant.sequence += 1
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    year = today.year if today.month >= 4 else today.year - 1
    number = f"{year % 100:02d}{(year + 1) % 100:02d}/{ctx.tenant.sequence:010d}"
    if len(number) > 16:
        fail("Invoice series exhausted", 409)
    token = secrets.token_urlsafe(32)
    snapshot = {
        **totals,
        "merchant": ctx.tenant.name,
        "gstin": ctx.tenant.gstin,
        "state_code": ctx.tenant.state_code,
        "place_of_supply": data.place_of_supply,
        "store": output(store),
        "number": number,
        "issued_on": today.isoformat(),
        "tender": data.tender,
        "tax_policy": "per_product_line_half_up_v2",
        "template": store_preferences.receipt_template(db, ctx, data.store_id),
        "timezone": "Asia/Kolkata",
    }
    invoice = m.Invoice(
        tenant_id=ctx.tenant.id,
        store_id=data.store_id,
        actor_id=ctx.user.id,
        customer_id=data.customer_id,
        number=number,
        idempotency_key=idempotency_key,
        request_hash=payload_hash,
        snapshot=snapshot,
        subtotal_minor=totals["subtotal_minor"],
        tax_minor=totals["tax_minor"],
        total_minor=totals["total_minor"],
        payment_status="cash_recorded" if data.tender == "cash" else "pending",
        receipt_token_hash=digest(token),
        receipt_expires=int(time.time()) + RECEIPT_TTL,
    )
    db.add(invoice)
    db.flush()
    if data.tender == "cash":
        shifts.record_cash(db, ctx, data.store_id, invoice.id, invoice.total_minor)
    if data.coupon:
        engagement.record(
            db,
            ctx.tenant.id,
            data.customer_id,
            data.coupon,
            "coupon.used",
            ctx.user.id,
            invoice=invoice.id,
            policy=loyalty.POLICY,
        )
        audit(db, ctx, "coupon.used", invoice.id)
    for line in data.lines:
        value = costs.get(line.product_id)
        movement = m.Stock(
            tenant_id=ctx.tenant.id,
            product_id=line.product_id,
            store_id=data.store_id,
            quantity=-line.quantity,
            reason="sale",
            batch=batches[line.product_id].get("batch"),
            expires_on=batches[line.product_id].get("expires_on"),
            reference=invoice.id,
        )
        costing.record_value(db, ctx, movement, value, "cost_of_goods_sold")
    post(
        db,
        ctx.tenant.id,
        "invoice:" + invoice.id,
        [
            entry(
                "cash" if data.tender == "cash" else "receivables",
                debit=invoice.total_minor,
            ),
            entry("sales", credit=invoice.subtotal_minor),
            entry("gst_payable", credit=invoice.tax_minor),
        ],
    )
    if data.customer_id:
        db.add(
            m.Points(
                tenant_id=ctx.tenant.id,
                customer_id=data.customer_id,
                delta=invoice.total_minor // 10000,
                source="invoice:" + invoice.id,
            )
        )
    db.add(
        m.Outbox(
            tenant_id=ctx.tenant.id,
            topic="invoice.issued",
            payload={"invoice_id": invoice.id},
            dedup_key="invoice:" + invoice.id,
        )
    )
    audit(db, ctx, "invoice.issued", invoice.id)
    return {**output(invoice), "receipt_token": token, "replayed": False}


@app.get("/api/v1/invoices")
def invoices(offset: int = 0, ctx=Depends(context), db: DbSession = Depends(database)):
    return listed(db, m.Invoice, ctx, offset)


@app.get("/api/v1/invoices/{invoice_id}")
def invoice_detail(invoice_id: str, ctx=Depends(context), db: DbSession = Depends(database)):
    return output(owned(db, m.Invoice, invoice_id, ctx))


@app.post("/api/v1/invoices/{invoice_id}/delivery-preview")
def delivery_preview(
    invoice_id: str,
    channel: Literal["whatsapp", "email", "sms"],
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    permit(ctx, "owner", "manager", "cashier")
    invoice = owned(db, m.Invoice, invoice_id, ctx)
    if invoice.revoked or invoice.receipt_expires <= int(time.time()):
        fail("Renew the receipt link first", 409)
    if not invoice.customer_id:
        fail("Use the QR link for a walk-in sale", 409)
    consent = db.scalar(
        select(m.Consent)
        .where(
            scope(ctx, m.Consent),
            m.Consent.customer_id == invoice.customer_id,
            m.Consent.purpose == "receipt_delivery",
        )
        .order_by(m.Consent.created_at.desc(), m.Consent.id.desc())
        .limit(1)
    )
    if (
        not consent
        or not consent.granted
        or invoice.customer_id
        in engagement.exclusions(db, ctx.tenant.id, "receipt_delivery", channel)
    ):
        fail("Receipt delivery consent is required", 409)
    key = "receipt:" + channel + ":" + invoice.id
    prior = db.scalar(select(m.Outbox.id).where(scope(ctx, m.Outbox), m.Outbox.dedup_key == key))
    if not prior:
        db.add(
            m.Outbox(
                tenant_id=ctx.tenant.id,
                topic="receipt.local_preview",
                payload={"invoice_id": invoice.id, "channel": channel, "consent_id": consent.id},
                dedup_key=key,
                state="local_preview",
            )
        )
        audit(db, ctx, "receipt.delivery_preview", invoice.id)
    return {
        "channel": channel,
        "live_messages_sent": 0,
        "local_previews": int(not prior),
        "template": "Your receipt is available at {{private_receipt_link}}.",
    }


@app.post("/api/v1/invoices/{invoice_id}/receipt-link")
def renew_receipt(invoice_id: str, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "cashier")
    row = owned(db, m.Invoice, invoice_id, ctx)
    token = secrets.token_urlsafe(32)
    row.receipt_token_hash, row.receipt_expires, row.revoked = (
        digest(token),
        int(time.time()) + RECEIPT_TTL,
        False,
    )
    audit(db, ctx, "receipt.link_rotated", row.id)
    return {"receipt_token": token}


@app.delete("/api/v1/invoices/{invoice_id}/receipt-link")
def revoke_receipt(invoice_id: str, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager")
    row = owned(db, m.Invoice, invoice_id, ctx)
    row.revoked = True
    audit(db, ctx, "receipt.revoked", row.id)
    return {"status": "revoked"}


def invoice_return_history(db, invoice):
    history = list(
        db.scalars(
            select(m.Refund)
            .where(
                m.Refund.tenant_id == invoice.tenant_id,
                m.Refund.invoice_id == invoice.id,
            )
            .order_by(m.Refund.created_at, m.Refund.id)
        )
    )
    returned = defaultdict(lambda: Decimal(0))
    for record in history:
        for line in record.lines or invoice.snapshot["lines"]:
            returned[line["product_id"]] += Decimal(line["quantity"])
    return history, returned


@app.get("/api/v1/invoices/{invoice_id}/returns")
def invoice_returns(invoice_id: str, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "cashier", "accountant")
    invoice = owned(db, m.Invoice, invoice_id, ctx)
    history, returned = invoice_return_history(db, invoice)
    lines = []
    for item in invoice.snapshot["lines"]:
        quantity = Decimal(item["quantity"])
        already_returned = returned[item["product_id"]]
        lines.append(
            {
                "product_id": item["product_id"],
                "name": item["name"],
                "quantity": str(quantity),
                "returned_quantity": str(already_returned),
                "remaining_quantity": str(quantity - already_returned),
            }
        )
    states = {record.id: refund_status(db, record) for record in history}
    public_history = [
        {
            key: value
            for key, value in {**output(record), "settlement": states[record.id]}.items()
            if key != "request_key" and (ctx.role != "cashier" or key != "reason")
        }
        for record in history
    ]
    return {
        "lines": lines,
        "history": public_history,
        "remaining_minor": invoice.total_minor - invoice.refunded_minor,
    }


@app.post("/api/v1/invoices/{invoice_id}/refund")
def refund(
    invoice_id: str,
    data: s.RefundInput,
    idempotency_key: str = Header(min_length=8, max_length=100),
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    permit(ctx, "owner", "manager")
    row = owned(db, m.Invoice, invoice_id, ctx)
    payload_hash = request_digest({"invoice_id": row.id, **data.model_dump(mode="json")})
    previous = db.scalar(
        select(m.Refund).where(
            m.Refund.tenant_id == ctx.tenant.id, m.Refund.request_key == idempotency_key
        )
    )
    if previous:
        legacy_match = (
            previous.request_hash is None
            and previous.invoice_id == row.id
            and previous.reason == data.reason
            and previous.restock == data.restock
            and data.lines is None
        )
        if previous.request_hash != payload_hash and not legacy_match:
            fail("Idempotency conflict", 409)
        return {**output(previous), "settlement": refund_status(db, previous)}
    if datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat() <= ctx.tenant.locked_through:
        fail("Accounting period is locked", 409)
    books.check_return(db, ctx, row.id)
    _, returned = invoice_return_history(db, row)
    originals = {line["product_id"]: line for line in row.snapshot["lines"]}
    requested = (
        {line.product_id: line.quantity for line in data.lines}
        if data.lines
        else {
            product_id: Decimal(line["quantity"]) - returned[product_id]
            for product_id, line in originals.items()
            if Decimal(line["quantity"]) > returned[product_id]
        }
    )
    if not requested:
        fail("All items have already been returned", 409)
    if data.lines and len(requested) != len(data.lines):
        fail("Combine duplicate return lines")
    refund_lines: list[ReturnedLine] = []
    for product_id, quantity in requested.items():
        original = originals.get(product_id)
        if not original:
            fail("Return item is absent from the invoice")
        original_quantity = Decimal(original["quantity"])
        cumulative = returned[product_id] + quantity
        if cumulative > original_quantity:
            fail("Return quantity exceeds the remaining quantity", 409)
        # Cumulative allocation ensures the final return receives any rounding residual.
        taxable = minor(
            Decimal(original["taxable_minor"]) * cumulative / original_quantity
        ) - minor(Decimal(original["taxable_minor"]) * returned[product_id] / original_quantity)
        tax = minor(Decimal(original["tax_minor"]) * cumulative / original_quantity) - minor(
            Decimal(original["tax_minor"]) * returned[product_id] / original_quantity
        )
        refund_lines.append(
            {
                "product_id": product_id,
                "quantity": str(quantity),
                "taxable_minor": taxable,
                "tax_minor": tax,
                "total_minor": taxable + tax,
            }
        )
    amount = sum(line["total_minor"] for line in refund_lines)
    taxable = sum(line["taxable_minor"] for line in refund_lines)
    tax = sum(line["tax_minor"] for line in refund_lines)
    credit = m.Refund(
        tenant_id=ctx.tenant.id,
        invoice_id=row.id,
        amount_minor=amount,
        reason=data.reason,
        request_key=idempotency_key,
        request_hash=payload_hash,
        restock=data.restock,
        lines=refund_lines,
    )
    db.add(credit)
    db.flush()
    previous_refunded = row.refunded_minor
    row.refunded_minor += amount
    cash = row.snapshot["tender"] == "cash"
    payable = amount
    if not cash:
        received = settlements.bank_total(db, row)
        unpaid = max(0, row.total_minor - previous_refunded - received)
        payable = max(0, amount - unpaid)
        settlements.update_payment(row, received)
    lines = [entry("sales", debit=taxable), entry("gst_payable", debit=tax)]
    if payable:
        lines.append(entry("refund_payable", credit=payable))
    if amount > payable:
        lines.append(entry("receivables", credit=amount - payable))
    post(db, ctx.tenant.id, "refund:" + credit.id, lines)
    if data.restock:
        for line in refund_lines:
            movement = m.Stock(
                tenant_id=ctx.tenant.id,
                product_id=line["product_id"],
                store_id=row.store_id,
                quantity=Decimal(line["quantity"]),
                reason="refund",
                batch=originals[line["product_id"]].get("batch"),
                expires_on=originals[line["product_id"]].get("expires_on"),
                reference=credit.id,
            )
            costing.restore_cost(db, ctx, movement, row.id, returned[line["product_id"]])
    if row.customer_id:
        loyalty.return_rewards(db, ctx, row, credit, previous_refunded)
    audit(db, ctx, "invoice.refunded", row.id)
    state = ("payable" if cash else "bank_credit") if payable else "credited"
    record_refund_event(db, ctx, credit, state)
    return {**output(credit), "settlement": state}


def refund_status(db, credit):
    states = set(
        db.scalars(
            select(m.RefundEvent.state).where(
                m.RefundEvent.tenant_id == credit.tenant_id, m.RefundEvent.refund_id == credit.id
            )
        )
    )
    # Pre-migration refunds were credited immediately. Never allow a second payout.
    return next(
        (
            state
            for state in ("settled", "initiated", "payable", "bank_credit", "credited")
            if state in states
        ),
        "legacy_review",
    )


def record_refund_event(db, ctx, credit, state, reference=None):
    db.add(
        m.RefundEvent(
            tenant_id=ctx.tenant.id,
            actor_id=ctx.user.id,
            refund_id=credit.id,
            state=state,
            reference=reference,
        )
    )


@app.post("/api/v1/refunds/{refund_id}/cash-payout")
def cash_payout(
    refund_id: str, data: s.CashPayout, ctx=Depends(context), db: DbSession = Depends(database)
):
    permit(ctx, "owner", "manager")
    credit = owned(db, m.Refund, refund_id, ctx)
    invoice = owned(db, m.Invoice, credit.invoice_id, ctx)
    if invoice.snapshot["tender"] != "cash" or data.amount_minor != credit.amount_minor:
        fail("Payout must match a cash return", 409)
    previous = db.scalar(
        select(m.RefundEvent).where(
            m.RefundEvent.refund_id == credit.id,
            m.RefundEvent.state == data.state,
            m.RefundEvent.tenant_id == ctx.tenant.id,
        )
    )
    current = refund_status(db, credit)
    if previous:
        if previous.reference != data.reference:
            fail("Payout reference conflict", 409)
        return {"settlement": current, "replayed": True}
    if (current, data.state) not in {("payable", "initiated"), ("initiated", "settled")}:
        fail("Invalid payout transition", 409)
    if datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat() <= ctx.tenant.locked_through:
        fail("Accounting period is locked", 409)
    record_refund_event(db, ctx, credit, data.state, data.reference)
    if data.state == "settled":
        shifts.record_cash(db, ctx, invoice.store_id, credit.id, credit.amount_minor, payout=True)
        post(
            db,
            ctx.tenant.id,
            "cash-payout:" + credit.id,
            [
                entry("refund_payable", debit=credit.amount_minor),
                entry("cash", credit=credit.amount_minor),
            ],
        )
    audit(db, ctx, "cash_payout." + data.state, credit.id)
    return {"settlement": data.state, "replayed": False}


@app.get("/api/v1/receipts/{token}")
def public_receipt(token: str, db: DbSession = Depends(database)):
    row = receipt_by_token(db, token)
    return {
        "snapshot": row.snapshot,
        "payment_status": row.payment_status,
        "refunded_minor": row.refunded_minor,
        "claim_available": row.claimed_by is None,
    }


@app.get("/api/v1/receipts/{token}/qr")
def qr(token: str, db: DbSession = Depends(database)):
    receipt_by_token(db, token)
    public = os.getenv("PUBLIC_WEB_URL", "http://localhost:3000").rstrip("/")
    stream = io.BytesIO()
    segno.make(f"{public}/r/{token}", micro=False).save(stream, kind="png", scale=6)
    return Response(stream.getvalue(), media_type="image/png")


@app.get("/api/v1/receipts/{token}/pdf")
def receipt_pdf(token: str, db: DbSession = Depends(database)):
    row = receipt_by_token(db, token)
    return Response(
        pdf_bytes(row.snapshot),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="receipt.pdf"'},
    )


@app.post("/api/v1/receipts/{token}/corrections")
def correction(token: str, data: s.CorrectionInput, db: DbSession = Depends(database)):
    row = receipt_by_token(db, token, lock=True)
    if not valid_gstin(data.buyer_gstin):
        fail("GSTIN format or checksum is invalid")
    request = m.Correction(tenant_id=row.tenant_id, invoice_id=row.id, buyer_gstin=data.buyer_gstin)
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('grove.tenant_id', :tenant, true)"),
            {"tenant": row.tenant_id},
        )
    previous = db.scalar(
        select(m.Correction).where(
            m.Correction.tenant_id == row.tenant_id,
            m.Correction.invoice_id == row.id,
            m.Correction.buyer_gstin == data.buyer_gstin,
        )
    )
    if previous is None:
        db.add(request)
        db.flush()
    return {"status": "submitted_for_review"}


@app.get("/api/v1/corrections")
def corrections(ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "accountant", "manager")
    return [
        {**output(row), "number": number}
        for row, number in db.execute(
            select(m.Correction, m.Invoice.number)
            .join(m.Invoice, m.Invoice.id == m.Correction.invoice_id)
            .where(scope(ctx, m.Invoice), scope(ctx, m.Correction))
            .order_by(m.Correction.created_at.desc())
            .limit(100)
        )
    ]


@app.post("/api/v1/corrections/{correction_id}/review")
def review_correction(
    correction_id: str,
    decision: Literal["rejected", "pending_tax_review"],
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    permit(ctx, "owner", "accountant")
    row = owned(db, m.Correction, correction_id, ctx)
    owned(db, m.Invoice, row.invoice_id, ctx)
    if row.status == "merchant_review_required":
        row.status = decision
        audit(db, ctx, "correction." + decision, row.id)
    elif row.status != decision:
        fail("A review decision was already recorded", 409)
    return output(row)


@app.get("/api/v1/customers")
def customers(offset: int = 0, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "cashier", "support")
    rows = listed(db, m.Customer, ctx, offset)
    ids = [row["id"] for row in rows]
    points = {}
    if ctx.stores is None:
        points = dict(
            db.execute(
                select(m.Points.customer_id, func.sum(m.Points.delta))
                .where(scope(ctx, m.Points), m.Points.customer_id.in_(ids))
                .group_by(m.Points.customer_id)
            ).all()
        )
    if ctx.stores is None:
        adjusted = set(
            db.scalars(
                select(m.CustomerEvent.customer_id).where(
                    scope(ctx, m.CustomerEvent),
                    m.CustomerEvent.kind == "points.adjusted",
                    m.CustomerEvent.customer_id.in_(ids),
                )
            )
        )
        for cid in adjusted:
            points[cid] = loyalty.available(db, ctx.tenant.id, cid)
    metrics = purchase_metrics(db, ctx, ids)
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    for row in rows:
        if ctx.role in ("cashier", "support") or ctx.stores is not None:
            row["contact"] = "••••" + row["contact"][-4:] if row["contact"] else ""
        row["points"] = points.get(row["id"], 0) if ctx.stores is None else None
        count, latest, total = metrics.get(row["id"], (0, None, 0))
        row["purchases"] = count
        if ctx.role in ("owner", "manager"):
            row["last_purchase_on"] = latest
            row["net_spend_minor"] = int(total)
            row["segment"] = segment(count, latest, total, today)
    return rows


def segment(count, latest, total, today):
    if not count:
        return "no_purchase"
    if (today - date.fromisoformat(latest)).days > 90:
        return "lapsed"
    if total >= 100000:
        return "high_value"
    return "regular" if count >= 2 else "new"


def purchase_metrics(db, ctx, ids=None):
    return {
        customer: (count, latest, total)
        for customer, count, latest, total in db.execute(
            select(
                m.Invoice.customer_id,
                func.count(),
                func.max(m.Invoice.snapshot["issued_on"].as_string()),
                func.sum(m.Invoice.total_minor - m.Invoice.refunded_minor),
            )
            .where(
                scope(ctx, m.Invoice),
                m.Invoice.customer_id.in_(ids)
                if ids is not None
                else m.Invoice.customer_id.is_not(None),
                m.Invoice.total_minor > m.Invoice.refunded_minor,
            )
            .group_by(m.Invoice.customer_id)
        )
    }


@app.post("/api/v1/customers", status_code=201)
def customer_create(data: s.CustomerInput, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "cashier", "support")
    row = m.Customer(tenant_id=ctx.tenant.id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, ctx, "customer.created", row.id)
    return output(row)


@app.post("/api/v1/consents", status_code=201)
def consent(
    data: s.ConsentInput,
    ctx=Depends(context),
    db: DbSession = Depends(database),
    key: tenancy.RetryKey = None,
):
    permit(ctx, "owner", "manager", "support")
    owned(db, m.Customer, data.customer_id, ctx)
    row = m.Consent(id=m.uid(), tenant_id=ctx.tenant.id, actor_id=ctx.user.id, **data.model_dump())
    if key:
        prior = tenancy.action(
            db, ctx.user, ctx.tenant.id, key, ["consent", data.model_dump()], row.id
        )
        if prior:
            return output(owned(db, m.Consent, prior, ctx))
    db.add(row)
    db.flush()
    events.enqueue(db, ctx.tenant.id, "consent.changed", row.id)
    audit(db, ctx, "consent.recorded", row.id)
    return output(row)


@app.get("/api/v1/consents")
def consents(
    ctx=Depends(context),
    db: DbSession = Depends(database),
    offset: tenancy.Offset = 0,
    limit: tenancy.PageSize = 100,
):
    permit(ctx, "owner", "manager", "support")
    return listed(db, m.Consent, ctx, offset, limit)


@app.post("/api/v1/customers/{customer_id}/redeem")
def redeem(
    customer_id: str,
    data: s.RedeemInput,
    idempotency_key: str = Header(min_length=8, max_length=80),
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    require_all_stores(ctx)
    permit(ctx, "owner", "manager", "cashier")
    owned(db, m.Customer, customer_id, ctx)
    source = "redeem:" + idempotency_key
    previous = db.scalar(
        select(m.Points).where(m.Points.tenant_id == ctx.tenant.id, m.Points.source == source)
    )
    if previous:
        if previous.customer_id != customer_id or previous.delta != -data.points:
            fail("Idempotency conflict", 409)
        return output(previous)
    loyalty.expire(db, ctx, customer_id, int(time.time()))
    balance = db.scalar(
        select(func.coalesce(func.sum(m.Points.delta), 0)).where(
            m.Points.tenant_id == ctx.tenant.id, m.Points.customer_id == customer_id
        )
    )
    if balance is None or balance < data.points:
        fail("Insufficient points", 409)
    row = m.Points(
        tenant_id=ctx.tenant.id,
        customer_id=customer_id,
        delta=-data.points,
        source=source,
    )
    db.add(row)
    db.flush()
    audit(db, ctx, "loyalty.redeemed", row.id)
    return output(row)


@app.get("/api/v1/campaigns")
def campaigns(ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager")
    rows = listed(db, m.Campaign, ctx)
    approved = set(
        db.scalars(select(m.CampaignReview.campaign_id).where(scope(ctx, m.CampaignReview)))
    )
    return [{**row, "reviewed": row["id"] in approved} for row in rows]


@app.post("/api/v1/campaigns", status_code=201)
def campaign_create(data: s.CampaignInput, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager")
    require_all_stores(ctx)
    row = m.Campaign(
        tenant_id=ctx.tenant.id,
        status="scheduled" if data.scheduled_at else "draft",
        **data.model_dump(),
    )
    db.add(row)
    db.flush()
    audit(db, ctx, "campaign.created", row.id)
    return output(row)


@app.post("/api/v1/campaigns/{campaign_id}/state")
def campaign_state(
    campaign_id: str,
    state: Literal["pause", "resume"],
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    require_all_stores(ctx)
    permit(ctx, "owner", "manager")
    row = owned(db, m.Campaign, campaign_id, ctx)
    if engagement.reviewed(db, ctx.tenant.id, campaign_id):
        fail("Use the reviewed campaign schedule", 409)
    if state == "pause" and row.status != "paused":
        row.status = "paused"
        audit(db, ctx, "campaign.paused", row.id)
    elif state == "resume" and row.status == "paused":
        row.status = "scheduled" if row.scheduled_at and row.scheduled_at > time.time() else "draft"
        audit(db, ctx, "campaign.resumed", row.id)
    return output(row)


@app.post("/api/v1/campaigns/{campaign_id}/preview-send")
def campaign_send(campaign_id: str, ctx=Depends(context), db: DbSession = Depends(database)):
    require_all_stores(ctx)
    permit(ctx, "owner", "manager")
    campaign = owned(db, m.Campaign, campaign_id, ctx)
    if engagement.reviewed(db, ctx.tenant.id, campaign_id):
        fail("Use the reviewed campaign schedule", 409)
    if campaign.channel != "local":
        fail("Provider credentials and authorized live dispatch are required", 409)
    if campaign.status == "paused" or (
        campaign.scheduled_at and campaign.scheduled_at > time.time()
    ):
        fail("Preview is paused or scheduled for later", 409)
    # Rank before filtering. A withdrawal must supersede an older grant.
    grants = (
        select(
            m.Consent.customer_id,
            m.Consent.granted,
            func.row_number()
            .over(
                partition_by=m.Consent.customer_id,
                order_by=(m.Consent.created_at.desc(), m.Consent.id.desc()),
            )
            .label("position"),
        )
        .where(m.Consent.tenant_id == ctx.tenant.id, m.Consent.purpose == "marketing")
        .subquery()
    )
    customers = db.scalars(
        select(m.Customer.id)
        .join(grants, grants.c.customer_id == m.Customer.id)
        .where(
            m.Customer.tenant_id == ctx.tenant.id,
            grants.c.position == 1,
            grants.c.granted.is_(True),
        )
        .order_by(m.Customer.created_at, m.Customer.id)
    )
    prefix = f"campaign:{campaign.id}:"
    recorded = set(
        db.scalars(
            select(m.Outbox.dedup_key).where(
                m.Outbox.tenant_id == ctx.tenant.id, m.Outbox.dedup_key.startswith(prefix)
            )
        )
    )
    metrics = purchase_metrics(db, ctx) if campaign.audience != "all" else {}
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    blocked = engagement.exclusions(db, ctx.tenant.id, "marketing", campaign.channel)
    sent = 0
    for customer_id in customers:
        if customer_id in blocked:
            continue
        if len(recorded) + sent >= campaign.recipient_cap:
            break
        if campaign.audience != "all":
            count, latest, total = metrics.get(customer_id, (0, None, 0))
            if segment(count, latest, total, today) != campaign.audience:
                continue
        if prefix + customer_id not in recorded:
            db.add(
                m.Outbox(
                    tenant_id=ctx.tenant.id,
                    topic="campaign.local_preview",
                    payload={"campaign_id": campaign.id, "customer_id": customer_id},
                    dedup_key=prefix + customer_id,
                    state="local_preview",
                )
            )
            sent += 1
    campaign.status = "local_preview_created"
    audit(db, ctx, "campaign.preview", campaign.id)
    return {"local_previews": sent, "live_messages_sent": 0}


def item_search(db, user_id, term):
    # Only search item names and SKUs, never internal IDs or hidden metadata.
    if db.get_bind().dialect.name == "postgresql":
        items = (
            func.json_array_elements(m.Invoice.snapshot["lines"])
            .table_valued("value")
            .alias("items")
        )
        name = func.json_extract_path_text(items.c.value, "name")
        sku = func.json_extract_path_text(items.c.value, "sku")
    else:
        items = func.json_each(m.Invoice.snapshot, "$.lines").table_valued("value").alias("items")
        name = func.json_extract(items.c.value, "$.name")
        sku = func.json_extract(items.c.value, "$.sku")
    return (
        select(m.Invoice.id)
        .select_from(m.Invoice)
        .join(items, true())
        .where(
            m.Invoice.claimed_by == user_id,
            name.icontains(term, autoescape=True) | sku.icontains(term, autoescape=True),
        )
    )


@app.get("/api/v1/wallet")
def wallet(
    q: str = Query(default="", max_length=200),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    start: date | None = None,
    end: date | None = None,
    category: str | None = Query(default=None, max_length=60),
    currency: str | None = Query(default=None, pattern=r"^[A-Z]{3}$"),
    min_minor: int | None = Query(default=None, ge=0, le=2**53 - 1),
    max_minor: int | None = Query(default=None, ge=0, le=2**53 - 1),
    source: Literal["issuer", "manual", "reviewed_scan"] | None = None,
    sort: Literal["newest", "oldest", "merchant", "highest", "lowest"] = "newest",
    account=Depends(user),
    db: DbSession = Depends(database),
):
    """Filter private receipts by their original purchase value, in one currency at a time."""
    receipt = m.WalletReceipt
    if start and end and start > end:
        fail("Start date must be on or before end date", 422)
    if min_minor is not None and max_minor is not None and min_minor > max_minor:
        fail("Minimum amount cannot exceed maximum", 422)
    if (
        min_minor is not None or max_minor is not None or sort in ("highest", "lowest")
    ) and not currency:
        fail("Select a currency to compare receipt amounts", 422)
    query = select(receipt).where(receipt.user_id == account.id)
    if start:
        query = query.where(receipt.purchased_on >= start.isoformat())
    if end:
        query = query.where(receipt.purchased_on <= end.isoformat())
    if category:
        query = query.where(func.lower(receipt.category) == category.strip().lower())
    if currency:
        query = query.where(receipt.currency == currency)
    if source:
        query = query.where(receipt.provenance == source)
    if min_minor is not None:
        query = query.where(receipt.amount_minor >= min_minor)
    if max_minor is not None:
        query = query.where(receipt.amount_minor <= max_minor)
    q = q.strip()
    if q:
        query = query.where(
            m.WalletReceipt.merchant.icontains(q, autoescape=True)
            | m.WalletReceipt.purchased_on.contains(q, autoescape=True)
            | m.WalletReceipt.invoice_id.in_(
                select(m.Invoice.id).where(
                    m.Invoice.claimed_by == account.id,
                    m.Invoice.number.icontains(q, autoescape=True)
                    | m.Invoice.id.in_(item_search(db, account.id, q)),
                )
            )
            | m.WalletReceipt.category.icontains(q, autoescape=True)
            | m.WalletReceipt.notes.icontains(q, autoescape=True)
        )
    order = {
        "newest": receipt.purchased_on.desc(),
        "oldest": receipt.purchased_on.asc(),
        "merchant": func.lower(receipt.merchant),
        "highest": receipt.amount_minor.desc(),
        "lowest": receipt.amount_minor.asc(),
    }
    page = query.order_by(order[sort], receipt.id).offset(offset).limit(limit)
    return [output(row) for row in db.scalars(page)]


@app.post("/api/v1/wallet", status_code=201)
def wallet_create(data: s.WalletInput, account=Depends(user), db: DbSession = Depends(database)):
    row = m.WalletReceipt(user_id=account.id, **data.model_dump(mode="json"))
    if "category" not in data.model_fields_set:
        expenses.categorize(db, row)
    db.add(row)
    db.flush()
    return output(row)


@app.post("/api/v1/wallet/claim", status_code=201)
def claim(data: s.Claim, account=Depends(user), db: DbSession = Depends(database)):
    invoice = receipt_by_token(db, data.token, lock=True)
    if invoice.claimed_by and invoice.claimed_by != account.id:
        fail("Receipt has already been claimed", 409)
    existing = db.scalar(
        select(m.WalletReceipt).where(
            m.WalletReceipt.user_id == account.id,
            m.WalletReceipt.invoice_id == invoice.id,
        )
    )
    if existing:
        return output(existing)
    invoice.claimed_by = account.id
    row = m.WalletReceipt(
        user_id=account.id,
        invoice_id=invoice.id,
        merchant=invoice.snapshot["merchant"],
        purchased_on=invoice.snapshot["issued_on"],
        amount_minor=invoice.total_minor,
        provenance="issuer",
        currency=invoice.snapshot.get("currency", "INR"),
    )
    expenses.categorize(db, row)
    db.add(row)
    db.flush()
    return output(row)


@app.patch("/api/v1/wallet/{receipt_id}")
def wallet_update(
    receipt_id: str,
    data: s.WalletUpdate,
    account=Depends(user),
    db: DbSession = Depends(database),
):
    row = wallet_owned(db, receipt_id, account)
    for key, value in data.model_dump(mode="json", exclude_unset=True).items():
        setattr(row, key, value)
    for kind in ("return", "warranty"):
        if kind + "_until" in data.model_fields_set:
            care.refresh_receipt(db, account, row, kind)
    return output(row)


def net_wallet_amount(receipt, invoice):
    if not invoice or invoice.claimed_by != receipt.user_id:
        return receipt.amount_minor
    return max(0, receipt.amount_minor - invoice.refunded_minor)


@app.post("/api/v1/wallet/{receipt_id}/split")
def split(
    receipt_id: str,
    data: s.SplitInput,
    account=Depends(user),
    db: DbSession = Depends(database),
):
    row = wallet_owned(db, receipt_id, account)
    share, remainder = divmod(
        net_wallet_amount(row, db.get(m.Invoice, row.invoice_id) if row.invoice_id else None),
        len(data.participants),
    )
    return {
        "currency": row.currency,
        "obligations": [
            {
                "participant": name,
                "amount_minor": share + (index < remainder),
                "status": "unsettled",
            }
            for index, name in enumerate(data.participants)
        ],
        "method": "equal_with_minor_unit_residual",
    }


@app.post("/api/v1/wallet/{receipt_id}/share")
def share(
    receipt_id: str,
    email: str,
    account=Depends(user),
    db: DbSession = Depends(database),
):
    wallet_owned(db, receipt_id, account)
    bind_scope(db, "lookup_email", email.lower())
    recipient = db.scalar(select(m.User.id).where(m.User.email == email.lower()))
    if not recipient or recipient == account.id:
        fail("Choose another registered recipient")
    row = db.scalar(
        select(m.Share).where(m.Share.receipt_id == receipt_id, m.Share.recipient_id == recipient)
    )
    if row:
        row.revoked = False
    else:
        row = m.Share(receipt_id=receipt_id, owner_id=account.id, recipient_id=recipient)
        db.add(row)
    db.flush()
    care.record(db, account, "share.granted", row.id)
    return output(row)


@app.get("/api/v1/shared-receipts")
def shared(account=Depends(user), db: DbSession = Depends(database)):
    rows = db.scalars(
        select(m.WalletReceipt)
        .join(m.Share, m.Share.receipt_id == m.WalletReceipt.id)
        .where(m.Share.recipient_id == account.id, m.Share.revoked.is_(False))
        .limit(100)
    )
    return [
        {
            key: getattr(row, key)
            for key in (
                "merchant",
                "purchased_on",
                "amount_minor",
                "currency",
                "warranty_until",
                "return_until",
            )
        }
        for row in rows
    ]


@app.delete("/api/v1/shares/{share_id}")
def unshare(share_id: str, account=Depends(user), db: DbSession = Depends(database)):
    row = db.scalar(select(m.Share).where(m.Share.id == share_id, m.Share.owner_id == account.id))
    if not row:
        fail("Share not found", 404)
    row.revoked = True
    care.record(db, account, "share.revoked", row.id)
    return {"status": "revoked"}


@app.get("/api/v1/budgets")
def budgets(account=Depends(user), db: DbSession = Depends(database)):
    rows = list(db.scalars(select(m.Budget).where(m.Budget.user_id == account.id).limit(100)))
    if not rows:
        return []
    spending = expenses.spending(db, account, rows)
    return [
        {**output(row), "spent_minor": spending[(row.month, row.category, row.currency)]}
        for row in rows
    ]


@app.post("/api/v1/budgets")
def budget_create(data: s.BudgetInput, account=Depends(user), db: DbSession = Depends(database)):
    row = db.scalar(
        select(m.Budget).where(
            m.Budget.user_id == account.id,
            m.Budget.month == data.month,
            m.Budget.category == data.category,
            m.Budget.currency == data.currency,
        )
    )
    if row:
        row.limit_minor = data.limit_minor
    else:
        row = m.Budget(user_id=account.id, **data.model_dump())
        db.add(row)
    db.flush()
    return output(row)


@app.get("/api/v1/privacy/export")
def export(account=Depends(user), db: DbSession = Depends(database)):
    receipts = [
        output(row)
        for row in db.scalars(select(m.WalletReceipt).where(m.WalletReceipt.user_id == account.id))
    ]
    return {
        "schema": "grove.consumer-export.v1",
        "user": output(account),
        "receipts": receipts,
        "budgets": budgets(account, db),
    }


@app.post("/api/v1/privacy-requests")
def privacy(
    kind: str,
    account=Depends(user),
    db: DbSession = Depends(database),
    key: tenancy.RetryKey = None,
):
    if kind not in ("export", "delete"):
        fail("Unknown request kind")
    row = m.PrivacyRequest(id=m.uid(), user_id=account.id, kind=kind)
    if key:
        prior = tenancy.action(db, account, None, key, ["privacy", kind], row.id)
        if prior:
            existing = db.scalar(
                select(m.PrivacyRequest).where(
                    m.PrivacyRequest.id == prior, m.PrivacyRequest.user_id == account.id
                )
            )
            if not existing:
                fail("Privacy request no longer available", 404)
            return output(existing)
    db.add(row)
    db.flush()
    return output(row)


@app.get("/api/v1/privacy-requests")
def privacy_list(
    account=Depends(user),
    db: DbSession = Depends(database),
    offset: tenancy.Offset = 0,
    limit: tenancy.PageSize = 100,
):
    return [
        output(row)
        for row in db.scalars(
            select(m.PrivacyRequest)
            .where(m.PrivacyRequest.user_id == account.id)
            .order_by(m.PrivacyRequest.created_at.desc(), m.PrivacyRequest.id)
            .offset(offset)
            .limit(limit)
        )
    ]


@app.post("/api/v1/documents", status_code=201)
async def upload(
    file: UploadFile,
    account=Depends(user),
    db: DbSession = Depends(database),
    scan=Depends(private_files.inspection),
):
    raw = await file.read(private_files.MAX + 1)
    if len(raw) > private_files.MAX:
        fail("Upload exceeds 5 MB", 413)
    if not await run_in_threadpool(scan, raw):
        fail("File rejected by inspection. Use a clean JPEG, PNG or a single unencrypted PDF page.")
    checksum = hashlib.sha256(raw).hexdigest()
    existing = db.scalar(
        select(m.Document).where(m.Document.user_id == account.id, m.Document.checksum == checksum)
    )
    if existing:
        # The same owner already submitted these exact bytes. Keep the type
        # and inspection checks, without queueing or rendering the file again.
        if file.content_type and file.content_type not in (
            existing.mime,
            "application/octet-stream",
        ):
            fail("Declared type and file content differ")
        care.record(db, account, "document.duplicate_viewed", existing.id)
        return output(existing)
    try:
        content, mime = await run_in_threadpool(private_files.sanitize, raw, file.content_type)
    except ValueError:
        fail("Use a valid image up to 16 megapixels or one unencrypted PDF page")
    row = m.Document(
        user_id=account.id,
        checksum=checksum,
        mime=mime,
        storage_digest=hashlib.sha256(content).hexdigest(),
        size_bytes=len(content),
    )
    db.add(row)
    db.flush()
    private_files.store().save(row.id, content, db)
    care.record(db, account, "document.uploaded", row.id)
    return output(row)


@app.get("/api/v1/documents")
def documents(
    summary: bool = False,
    offset: int = Query(default=0, ge=0),
    account=Depends(user),
    db: DbSession = Depends(database),
):
    care.record(db, account, "document.list_viewed", account.id)
    return [
        {"id": row.id, "mime": row.mime, "created_at": encoded(row.created_at), "state": row.state}
        if summary
        else output(row)
        for row in db.scalars(
            select(m.Document)
            .where(
                m.Document.user_id == account.id,
                m.Document.state.not_in(("deleted", "delete_pending")),
            )
            .order_by(m.Document.created_at.desc(), m.Document.id)
            .offset(offset)
            .limit(100)
        )
    ]


@app.get("/api/v1/documents/{document_id}")
def document_get(document_id: str, account=Depends(user), db: DbSession = Depends(database)):
    row = private_files.available(db, account, document_id)
    care.record(db, account, "document.metadata_viewed", row.id)
    return output(row)


@app.post("/api/v1/documents/{document_id}/review")
def review_document(
    document_id: str,
    data: s.ReviewedReceipt,
    account=Depends(user),
    db: DbSession = Depends(database),
):
    doc = private_files.available(db, account, document_id, locked=True)
    values = data.model_dump(mode="json", exclude={"confirmed"})
    fingerprint = request_digest(values)
    prior = db.scalar(
        select(m.DocumentImport).where(
            m.DocumentImport.document_id == doc.id, m.DocumentImport.user_id == account.id
        )
    )
    if prior:
        if prior.request_hash != fingerprint:
            fail("This scan has already been saved with other values", 409)
        return output(wallet_owned(db, prior.receipt_id, account))
    if doc.state != "review_required":
        fail("Wait for a completed extraction before confirming", 409)
    receipt = m.WalletReceipt(user_id=account.id, provenance="reviewed_scan", **values)
    if "category" not in data.model_fields_set:
        expenses.categorize(db, receipt)
    db.add(receipt)
    db.flush()
    db.add(
        m.DocumentImport(
            document_id=doc.id, user_id=account.id, receipt_id=receipt.id, request_hash=fingerprint
        )
    )
    db.add(
        m.WalletProfile(
            user_id=account.id,
            receipt_id=receipt.id,
            revision=1,
            items=[],
            tags=[],
            proofs=[doc.id],
        )
    )
    corrected = []
    for key, source in (
        ("amount_minor", "total_minor"),
        ("currency", "currency"),
        ("purchased_on", "purchased_on"),
        ("merchant", "merchant"),
    ):
        if doc.result.get("evidence", {}).get(source, {}).get("value") != values[key]:
            corrected.append(key)
    doc.result = {
        **doc.result,
        "confirmation": {
            "receipt_id": receipt.id,
            "changed_or_entered": corrected,
            "source": "owner_review",
        },
    }
    care.record(db, account, "document.confirmed", doc.id)
    doc.state = "imported"
    db.flush()
    return output(receipt)


@app.get("/api/v1/reports/summary")
def summary(
    ctx=Depends(context),
    db: DbSession = Depends(database),
    start: date | None = None,
    end: date | None = None,
    store_id: str | None = None,
):
    permit(ctx, "owner", "manager", "accountant")
    filters = [scope(ctx, m.Invoice)]
    if start and end and start > end:
        fail("Start must be on or before end", 422)
    if store_id is not None:
        owned(db, m.Store, store_id, ctx)
        filters.append(m.Invoice.store_id == store_id)
    issued = m.Invoice.snapshot["issued_on"].as_string()
    if start:
        filters.append(issued >= start.isoformat())
    if end:
        filters.append(issued <= end.isoformat())
    row = db.execute(
        select(
            func.coalesce(func.sum(m.Invoice.total_minor), 0),
            func.coalesce(func.sum(m.Invoice.refunded_minor), 0),
            func.count(),
        ).where(*filters)
    ).one()
    return {
        "gross_sales_minor": row[0],
        "refunds_minor": row[1],
        "net_sales_including_tax_minor": row[0] - row[1],
        "invoice_count": row[2],
        "currency": "INR",
        "definition": "By invoice issue date in Asia/Kolkata, including tax and subsequent returns",
        "average_net_order_minor": minor(Decimal(row[0] - row[1]) / row[2]) if row[2] else None,
    }


@app.get("/api/v1/accounting/trial-balance")
def trial_balance(ctx=Depends(context), db: DbSession = Depends(database)):
    require_all_stores(ctx)
    permit(ctx, "owner", "manager", "accountant")
    balances = defaultdict(lambda: [0, 0])
    for journal in db.scalars(select(m.Journal).where(m.Journal.tenant_id == ctx.tenant.id)):
        for line in journal.lines:
            balances[line["account"]][0] += line["debit_minor"]
            balances[line["account"]][1] += line["credit_minor"]
    return {
        "currency": "INR",
        "accounts": [
            dict(
                account=name,
                debit_minor=amounts[0],
                credit_minor=amounts[1],
                balance_minor=amounts[0] - amounts[1],
            )
            for name, amounts in sorted(balances.items())
        ],
        "balanced": sum(x[0] - x[1] for x in balances.values()) == 0,
    }


@app.post("/api/v1/accounting/lock")
def lock_period(through: date, ctx=Depends(context), db: DbSession = Depends(database)):
    require_all_stores(ctx)
    permit(ctx, "owner", "accountant")
    if through.isoformat() < ctx.tenant.locked_through:
        fail("Period locks cannot be moved backwards")
    ctx.tenant.locked_through = through.isoformat()
    audit(db, ctx, "accounting.period_locked", ctx.tenant.id)
    return {"locked_through": ctx.tenant.locked_through}


@app.get("/api/v1/accounting/journals")
def journals(ctx=Depends(context), db: DbSession = Depends(database)):
    require_all_stores(ctx)
    permit(ctx, "owner", "manager", "accountant")
    return listed(db, m.Journal, ctx)


@app.get("/api/v1/audit")
def audits(
    offset: tenancy.Offset = 0,
    limit: tenancy.PageSize = 100,
    request_id: str | None = Query(default=None, pattern="^[0-9a-f]{24}$"),
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    require_all_stores(ctx)
    permit(ctx, "owner", "manager")
    query = select(m.Audit).where(scope(ctx, m.Audit))
    if request_id:
        query = query.where(m.Audit.request_id == request_id)
    rows = [
        output(row)
        for row in db.scalars(
            query.order_by(m.Audit.created_at.desc(), m.Audit.id).offset(offset).limit(limit)
        )
    ]
    audit(db, ctx, "audit.viewed", ctx.tenant.id)
    return rows


@app.get("/api/v1/integrations")
def integrations(ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager")
    secret = os.getenv("SANDBOX_WEBHOOK_SECRET", "")
    mode = "disabled" if not secret else "sandbox" if len(secret) >= 32 else "error"
    latest = (
        db.scalar(
            select(func.max(m.ProviderEvent.created_at)).where(
                scope(ctx, m.ProviderEvent), m.ProviderEvent.provider == "sandbox"
            )
        )
        if ctx.stores is None
        else None
    )
    return [
        {
            "name": "Local payment simulator",
            "state": mode,
            "requires": "Synthetic callbacks only. No fees or live collection.",
            "last_sync": encoded(latest),
            "setup": "Operator can rotate the test webhook key and restart the API."
            if mode == "sandbox"
            else "Operator must configure a separate test webhook key of at least 32 characters and restart the API.",
        },
        engagement.settings(db, ctx),
    ] + [
        {
            "name": name,
            "state": "disabled",
            "requires": requirement,
            "last_sync": None,
            "setup": "No connected account. Review provider fees and approval before connecting.",
        }
        for name, requirement in [
            (
                "WhatsApp",
                "Meta WABA, templates, credentials and live dispatch authorization",
            ),
            ("Payment gateway", "Merchant provider credentials and verified sandbox"),
            ("IRP", "Authorized GSP/IRP access and applicability review"),
            ("Apple Wallet", "Issuer certificate and device test"),
            ("Google Wallet", "Issuer account and signing credentials"),
            ("Account Aggregator", "Licensed partner and explicit consent"),
            ("POS hardware", "Authorized device and supported vendor format"),
        ]
    ]


@app.get("/api/v1/suppliers")
def suppliers(ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "inventory")
    return listed(db, m.Supplier, ctx)


@app.post("/api/v1/suppliers", status_code=201)
def supplier_create(data: s.SupplierInput, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "inventory")
    row = m.Supplier(tenant_id=ctx.tenant.id, **data.model_dump())
    db.add(row)
    db.flush()
    return output(row)


@app.get("/api/v1/purchases")
def purchases(ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "inventory")
    return listed(db, m.Purchase, ctx)


@app.post("/api/v1/purchases", status_code=201)
def purchase_create(
    data: s.PurchaseInput,
    idempotency_key: str | None = Header(default=None, min_length=8, max_length=100),
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    return create_order(db, ctx, data, idempotency_key)


@app.post("/api/v1/purchases/{purchase_id}/receive")
def receive_purchase(purchase_id: str, ctx=Depends(context), db: DbSession = Depends(database)):
    return receive_order(db, ctx, purchase_id)


@app.get("/api/v1/verticals")
def verticals(ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager")
    require_all_stores(ctx)
    return [
        output(row)
        for row in db.scalars(
            select(m.VerticalRecord)
            .where(
                scope(ctx, m.VerticalRecord),
                m.VerticalRecord.kind.in_(modules.snapshot(modules.settings(db, ctx)).enabled),
            )
            .order_by(m.VerticalRecord.created_at.desc())
            .limit(100)
        )
    ]


@app.post("/api/v1/verticals", status_code=201)
def vertical_create(data: s.VerticalInput, ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager")
    require_all_stores(ctx)
    modules.check_enabled(db, ctx, data.kind)
    if len(json.dumps(data.details)) > 10000:
        fail("Details too large")
    row = m.VerticalRecord(tenant_id=ctx.tenant.id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, ctx, "vertical.record_created", row.id)
    return output(row)


@app.get("/api/v1/analytics/query")
def analytics(metric: str, ctx=Depends(context), db: DbSession = Depends(database)):
    allowed = {
        "sales": "gross_sales_minor",
        "refunds": "refunds_minor",
        "invoices": "invoice_count",
    }
    if metric not in allowed:
        fail("Choose sales, refunds or invoices")
    values = summary(ctx, db)
    return {
        "metric": metric,
        "value": values[allowed[metric]],
        "scope": "current_merchant_all_time",
        "method": "allowlisted_metric",
    }


@app.get("/api/v1/analytics/forecast")
def forecast(ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager")
    inv = m.Invoice
    query = (
        select(inv.snapshot["issued_on"].as_string(), inv.total_minor)
        .where(scope(ctx, inv))
        .limit(10001)
    )
    today = m.now().astimezone(ZoneInfo("Asia/Kolkata")).date().isoformat()
    daily = defaultdict(int)
    for i, (issued, total) in enumerate(db.execute(query)):
        if i >= 10000:
            fail("Use the store demand report for larger histories", 422)
        if issued < today:
            daily[issued] += total
    return observed_forecast(daily)


def observed_forecast(daily):
    if len(daily) < 7:
        return {
            "state": "insufficient_history",
            "required_days": 7,
            "available_days": len(daily),
        }
    series = [amount for _, amount in sorted(daily.items())]
    errors = [abs(series[i] - sum(series[i - 7 : i]) // 7) for i in range(7, len(series))]
    actual = sum(series[7:])
    values = sorted(daily.items())[-7:]
    return {
        "state": "estimate",
        "next_observed_day_minor": sum(v for _, v in values) // 7,
        "method": "seven_observed_day_mean",
        "through": values[-1][0],
        "holdout": {
            "observations": len(errors),
            "mae_minor": minor(Decimal(sum(errors)) / len(errors)) if errors else None,
            "wape_bps": minor(Decimal(sum(errors)) * 10000 / actual) if actual else None,
            "method": "rolling_previous_seven_observations",
        },
        "limitation": "Gross sales on completed trading days. No returns, missing days or festival adjustment.",
    }


@app.get("/api/v1/export/invoices.csv")
def export_invoices(ctx=Depends(context), db: DbSession = Depends(database)):
    permit(ctx, "owner", "manager", "accountant")
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(
        [
            "number",
            "issued_on",
            "currency",
            "total_minor",
            "refunded_minor",
            "payment_status",
        ]
    )
    for row in db.scalars(
        select(m.Invoice).where(scope(ctx, m.Invoice)).order_by(m.Invoice.created_at)
    ):
        writer.writerow(
            [
                row.number,
                row.snapshot["issued_on"],
                "INR",
                row.total_minor,
                row.refunded_minor,
                row.payment_status,
            ]
        )
    audit(db, ctx, "invoices.exported", ctx.tenant.id)
    return StreamingResponse(
        iter([stream.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="invoices.csv"'},
    )


@app.post("/api/v1/payments/sandbox-intents", status_code=201)
def sandbox_intent(
    data: s.SandboxIntent,
    idempotency_key: str = Header(min_length=8, max_length=100),
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    permit(ctx, "owner", "manager", "cashier")
    invoice = owned(db, m.Invoice, data.invoice_id, ctx)
    existing = db.scalar(
        select(m.SandboxPayment).where(
            m.SandboxPayment.tenant_id == ctx.tenant.id,
            m.SandboxPayment.request_key == idempotency_key,
        )
    )
    if existing:
        if existing.invoice_id != invoice.id:
            fail("Idempotency conflict", 409)
        return output(existing)
    row = m.SandboxPayment(
        tenant_id=ctx.tenant.id,
        invoice_id=invoice.id,
        request_key=idempotency_key,
        amount_minor=invoice.total_minor,
    )
    db.add(row)
    db.flush()
    audit(db, ctx, "payment.sandbox_created", row.id)
    return output(row)


@app.post("/api/v1/payments/sandbox-events")
async def sandbox_event(
    request: Request,
    x_signature: str = Header(),
    ctx=Depends(context),
    db: DbSession = Depends(database),
):
    import hashlib
    import hmac

    secret = os.getenv("SANDBOX_WEBHOOK_SECRET")
    if not secret or len(secret) < 32:
        fail("Sandbox webhook secret is unconfigured", 409)
    permit(ctx, "owner", "manager")
    raw = await request.body()
    if len(raw) > 4096:
        fail("Event too large", 413)
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, x_signature):
        fail("Invalid sandbox signature", 401)
    try:
        event = s.SandboxEvent.model_validate_json(raw)
    except ValueError:
        fail("Invalid event")
    if abs(int(time.time()) - event.timestamp) > 300:
        fail("Sandbox event expired", 400)
    row = owned(db, m.SandboxPayment, event.payment_id, ctx)
    if event.amount_minor != row.amount_minor:
        fail("Amount mismatch", 409)
    owned(db, m.Invoice, row.invoice_id, ctx)
    event_hash = digest(event.event_id)
    fingerprint = request_digest(event.model_dump())
    previous = db.scalar(
        select(m.ProviderEvent).where(
            m.ProviderEvent.provider == "sandbox", m.ProviderEvent.event_hash == event_hash
        )
    )
    result: dict[str, bool | str] = {"live_money_moved": False, "invoice_payment_changed": False}
    if previous:
        if previous.tenant_id != ctx.tenant.id or previous.payload_hash != fingerprint:
            fail("Provider event ID conflict", 409)
        return {**output(row), **result, "ignored": "duplicate"}
    applied = row.state == "sandbox_pending"
    outcome = "applied" if applied else "terminal_state"
    db.add(
        m.ProviderEvent(
            provider="sandbox",
            tenant_id=ctx.tenant.id,
            payment_id=row.id,
            event_hash=event_hash,
            payload_hash=fingerprint,
            outcome=outcome,
        )
    )
    db.flush()
    if applied:
        row.state = "sandbox_" + event.state
        row.event_hash = event_hash
        audit(db, ctx, "payment.sandbox_event", row.id)
    else:
        result["ignored"] = outcome
    return {**output(row), **result}
