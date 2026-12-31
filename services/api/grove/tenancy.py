"""Authenticated business setup and one-store, read-only machine identities."""

import secrets
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.security import HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db as m
from . import events
from .access import bind_scope
from .auth import Context, context, database, permit, scope, user
from .domain import audit, digest, fail, request_digest
from .schemas import Input, Sale, StoreInput


class Problem(BaseModel):
    detail: str


router = APIRouter(
    prefix="/api/v1",
    tags=["Business and device provisioning"],
    responses={code: {"model": Problem} for code in (400, 401, 403, 404, 409, 429)},
)
Key = Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9._:-]{8,100}$")]
RetryKey = Annotated[
    str | None, Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9._:-]{8,100}$")
]
PageSize = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=2147483647)]
Identifier = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
BusinessName = Annotated[str, Field(min_length=1, max_length=160, pattern=r"^[^\p{Cc}]+$")]


class Names(Input):
    organization: BusinessName
    business: BusinessName


class Setup(Names):
    store: StoreInput


class Rename(Names):
    revision: int = Field(strict=True, ge=1, le=2147483646)


class TenantSummary(BaseModel):
    tenant_id: str
    business: str
    role: str


class TenantDetails(TenantSummary):
    organization_id: str
    organization: str
    revision: int


class RegisterDevice(Input):
    store_id: Identifier
    label: str = Field(min_length=1, max_length=80, pattern=r"^[^\p{Cc}]+$")


class DeviceDetails(BaseModel):
    id: str
    tenant_id: str
    store_id: str
    label: str
    scope: Literal["store:read"]
    generation: int
    state: Literal["pairing", "active", "expired", "revoked"]
    expires_at: int


class Enrollment(BaseModel):
    device: DeviceDetails
    pairing_token: str | None = Field(
        description="Shown once. Rotate if the first response was lost."
    )


class MachineToken(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: int
    scope: Literal["store:read"] = "store:read"


class AssignedStore(BaseModel):
    device_id: str
    tenant_id: str
    store_id: str
    store_name: str


def provision(db, account, data, tenant_id=None):
    tenant = m.Tenant(id=tenant_id or m.uid(), name=data.business)
    bind_scope(db, "tenant_id", tenant.id)
    db.add(tenant)
    db.flush()
    org = m.Organization(tenant_id=tenant.id, name=data.organization)
    db.add_all(
        [
            org,
            m.Membership(tenant_id=tenant.id, user_id=account.id, role="owner"),
            m.Store(tenant_id=tenant.id, **data.store.model_dump()),
        ]
    )
    db.flush()
    events.enqueue(db, tenant.id, "tenant.created", tenant.id)
    ctx = Context(account, tenant, "owner")
    audit(db, ctx, "organization.created", org.id)
    return ctx, org


def resolve_action(db, actor, tenant_id, key, request, resource):
    """Account and tenant write locks serialize retries. Never persist the result or raw key."""
    fingerprint = request_digest([actor.id, tenant_id, key])
    payload = request_digest(request)
    prior = db.scalar(
        select(m.ProvisionAction).where(
            m.ProvisionAction.actor_id == actor.id, m.ProvisionAction.key_hash == fingerprint
        )
    )
    if prior:
        if prior.request_hash != payload:
            fail("Idempotency key already used for a different request", 409)
        return prior, True
    return m.ProvisionAction(
        actor_id=actor.id,
        tenant_id=tenant_id,
        key_hash=fingerprint,
        request_hash=payload,
        resource_id=resource,
    ), False


def action(db, actor, tenant_id, key, request, resource):
    record, replay = resolve_action(db, actor, tenant_id, key, request, resource)
    if replay:
        return record.resource_id
    db.add(record)
    return None


def profile(db, ctx):
    org = db.scalar(select(m.Organization).where(m.Organization.tenant_id == ctx.tenant.id))
    if not org:
        fail("Business profile not found", 404)
    return org


def details(ctx, org):
    return TenantDetails(
        tenant_id=ctx.tenant.id,
        business=ctx.tenant.name,
        role=ctx.role,
        organization_id=org.id,
        organization=org.name,
        revision=org.revision,
    )


@router.get("/tenants")
def list_tenants(
    limit: PageSize = 50, offset: Offset = 0, account=Depends(user), db: Session = Depends(database)
) -> list[TenantSummary]:
    businesses = db.execute(
        select(m.Tenant.id, m.Tenant.name, m.Membership.role)
        .join(m.Membership, m.Membership.tenant_id == m.Tenant.id)
        .where(m.Membership.user_id == account.id)
        .order_by(m.Membership.created_at, m.Membership.id)
        .offset(offset)
        .limit(limit)
    )
    return [
        TenantSummary(tenant_id=tid, business=name, role=role) for tid, name, role in businesses
    ]


@router.post("/tenants", status_code=201)
def create_tenant(
    data: Setup, key: Key, request: Request, account=Depends(user), db: Session = Depends(database)
) -> TenantDetails:
    if "x-tenant" in request.headers:
        fail("Create a new business without a tenant selection", 400)
    # A new tenant has no pre-existing tenant scope. Use the account as the retry boundary.
    candidate = m.uid()
    record, replay = resolve_action(
        db, account, None, key, ["create", data.model_dump()], candidate
    )
    if replay:
        prior = record.resource_id
        tenant = db.scalar(
            select(m.Tenant)
            .join(m.Membership, m.Membership.tenant_id == m.Tenant.id)
            .where(
                m.Tenant.id == prior,
                m.Membership.user_id == account.id,
                m.Membership.role == "owner",
            )
        )
        if tenant is None:
            fail("Business access no longer available", 403)
        bind_scope(db, "tenant_id", tenant.id)
        ctx = Context(account, tenant, "owner")
        return details(ctx, profile(db, ctx))
    ctx, org = provision(db, account, data, candidate)
    record.tenant_id = candidate
    db.add(record)
    return details(ctx, org)


def select_business(tenant_id: Identifier, ctx=Depends(context)):
    if ctx.tenant.id != tenant_id:
        fail("Selected business does not match the requested business", 403)
    return ctx


@router.get("/tenants/{tenant_id}")
def read_tenant(ctx=Depends(select_business), db: Session = Depends(database)) -> TenantDetails:
    return details(ctx, profile(db, ctx))


@router.patch("/tenants/{tenant_id}")
def rename_tenant(
    data: Rename, key: Key, ctx=Depends(select_business), db: Session = Depends(database)
) -> TenantDetails:
    permit(ctx, "owner")
    org = profile(db, ctx)
    if not action(db, ctx.user, ctx.tenant.id, key, ["rename", data.model_dump()], org.id):
        if org.revision != data.revision:
            fail("Business profile changed. Refresh and try again.", 409)
        org.name = data.organization
        ctx.tenant.name = data.business
        org.revision += 1
        audit(db, ctx, "organization.updated", org.id)
    return details(ctx, org)


def device_owner(x_tenant: Annotated[str, Header(pattern=r"^[0-9a-f]{32}$")], ctx=Depends(context)):
    permit(ctx, "owner")
    if x_tenant != ctx.tenant.id:
        fail("Explicit store business required", 403)
    return ctx


def assigned(ctx):
    return (
        select(m.Device, m.ServiceCredential)
        .join(
            m.ServiceCredential,
            (m.ServiceCredential.device_id == m.Device.id)
            & (m.ServiceCredential.tenant_id == m.Device.tenant_id),
        )
        .where(scope(ctx, m.Device))
    )


def find_device(db, ctx, device_id, *, lock=False):
    query = assigned(ctx).where(m.Device.id == device_id)
    if lock:
        query = query.with_for_update(of=m.ServiceCredential)
    row = db.execute(query).first()
    if not row:
        fail("Device not found", 404)
    return row


def view(device, grant):
    state = grant.phase
    if device.revoked_at is not None:
        state = "revoked"
    elif grant.expires_at <= int(time.time()):
        state = "expired"
    return DeviceDetails(
        id=device.id,
        tenant_id=device.tenant_id,
        store_id=device.store_id,
        label=device.label,
        scope=grant.scope,
        generation=grant.generation,
        state=state,
        expires_at=grant.expires_at,
    )


def issue(grant, device):
    token = "pair_" + secrets.token_urlsafe(40)
    grant.token_hash = digest(token)
    grant.expires_at = int(time.time()) + 300
    grant.phase = "pairing"
    return Enrollment(device=view(device, grant), pairing_token=token)


@router.get("/devices")
def list_devices(
    store_id: Identifier | None = None,
    limit: PageSize = 50,
    offset: Offset = 0,
    ctx=Depends(device_owner),
    db: Session = Depends(database),
) -> list[DeviceDetails]:
    query = assigned(ctx)
    if store_id:
        query = query.where(m.Device.store_id == store_id)
    return [
        view(*row)
        for row in db.execute(
            query.order_by(m.Device.created_at.desc(), m.Device.id).limit(limit).offset(offset)
        )
    ]


@router.get("/devices/{device_id}")
def read_device(
    device_id: Identifier, ctx=Depends(device_owner), db: Session = Depends(database)
) -> DeviceDetails:
    return view(*find_device(db, ctx, device_id))


@router.post("/devices", status_code=201)
def register_device(
    data: RegisterDevice, key: Key, ctx=Depends(device_owner), db: Session = Depends(database)
) -> Enrollment:
    if not db.scalar(select(m.Store.id).where(scope(ctx, m.Store), m.Store.id == data.store_id)):
        fail("Store not found", 404)
    device_id = m.uid()
    prior = action(db, ctx.user, ctx.tenant.id, key, ["register", data.model_dump()], device_id)
    if prior:
        return Enrollment(device=view(*find_device(db, ctx, prior)), pairing_token=None)
    device = m.Device(
        id=device_id, tenant_id=ctx.tenant.id, registered_by=ctx.user.id, **data.model_dump()
    )
    db.add(device)
    db.flush()
    grant = m.ServiceCredential(
        tenant_id=ctx.tenant.id, device_id=device_id, scope="store:read", generation=1
    )
    db.add(grant)
    audit(db, ctx, "device.registered", device_id)
    return issue(grant, device)


@router.post("/devices/{device_id}/rotate")
def rotate(
    device_id: Identifier, key: Key, ctx=Depends(device_owner), db: Session = Depends(database)
) -> Enrollment:
    device, grant = find_device(db, ctx, device_id, lock=True)
    if action(db, ctx.user, ctx.tenant.id, key, ["rotate", device_id], device_id):
        return Enrollment(device=view(device, grant), pairing_token=None)
    if device.revoked_at is not None:
        fail("Revoked devices cannot be reactivated", 409)
    grant.generation += 1
    audit(db, ctx, "device.rotated", device_id)
    return issue(grant, device)


@router.delete("/devices/{device_id}")
def revoke(
    device_id: Identifier, key: Key, ctx=Depends(device_owner), db: Session = Depends(database)
) -> DeviceDetails:
    device, grant = find_device(db, ctx, device_id, lock=True)
    if (
        not action(db, ctx.user, ctx.tenant.id, key, ["revoke", device_id], device_id)
        and device.revoked_at is None
    ):
        device.revoked_at = grant.expires_at = int(time.time())
        grant.phase = "revoked"
        grant.token_hash = None
        audit(db, ctx, "device.revoked", device_id)
    return view(device, grant)


def machine_grant(db, request, phase):
    # Never fall back to a browser session or use a caller-supplied tenant.
    if "x-tenant" in request.headers:
        fail("Device scope cannot be changed", 403)
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer ") or len(header) > 128:
        fail("Device authorization required", 401)
    token_hash = digest(header[7:])
    bind_scope(db, "device_hash", token_hash)
    lookup = select(m.ServiceCredential).where(
        m.ServiceCredential.token_hash == token_hash,
        m.ServiceCredential.phase == phase,
        m.ServiceCredential.scope == "store:read",
    )
    tenant_id = db.scalar(lookup.with_only_columns(m.ServiceCredential.tenant_id))
    if not tenant_id:
        fail("Device credential expired or invalid", 401)
    bind_scope(db, "tenant_id", tenant_id)
    query = lookup.where(m.ServiceCredential.tenant_id == tenant_id)
    if phase == "pairing":
        query = query.with_for_update()
    grant = db.scalar(query)
    if grant is None or grant.expires_at <= int(time.time()):
        fail("Device credential expired or invalid", 401)
    return grant


def bound_store(db, grant):
    row = db.execute(
        select(m.Device.id, m.Store.id, m.Store.name)
        .join(
            m.Store, (m.Device.store_id == m.Store.id) & (m.Device.tenant_id == m.Store.tenant_id)
        )
        .where(
            m.Device.id == grant.device_id,
            m.Device.tenant_id == grant.tenant_id,
            m.Device.revoked_at.is_(None),
        )
    ).first()
    if not row:
        fail("Device credential expired or invalid", 401)
    return AssignedStore(
        device_id=row[0], tenant_id=grant.tenant_id, store_id=row[1], store_name=row[2]
    )


pairing_auth = HTTPBearer(scheme_name="PairingToken", auto_error=False)
machine_auth = HTTPBearer(scheme_name="StoreDevice", auto_error=False)


@router.post("/auth/device", dependencies=[Depends(pairing_auth)])
def exchange_pairing(request: Request, db: Session = Depends(database)) -> MachineToken:
    """Exchange the single-use pairing bearer for a device credential. No account cookie is set."""
    grant = machine_grant(db, request, "pairing")
    bound_store(db, grant)
    secret = "device_" + secrets.token_urlsafe(40)
    # Bind the replacement before changing the grant. A scope query can autoflush pending writes.
    replacement = digest(secret)
    bind_scope(db, "next_device_hash", replacement)
    grant.token_hash = replacement
    grant.phase = "active"
    grant.expires_at = int(time.time()) + 30 * 86400
    db.flush()
    return MachineToken(access_token=secret, expires_at=grant.expires_at)


@router.get("/device/store", dependencies=[Depends(machine_auth)])
def device_store(request: Request, db: Session = Depends(database)) -> AssignedStore:
    """Return only the store assigned to this device bearer."""
    return bound_store(db, machine_grant(db, request, "active"))


class DeviceConfirmation(BaseModel):
    id: str
    tenant_id: str
    store_id: str
    actor_id: str
    idempotency_key: str
    replayed: bool


@router.post("/devices/{device_id}/checkout", status_code=201)
def assigned_checkout(
    device_id: Identifier,
    data: Sale,
    x_device_credential: Annotated[str, Header(min_length=40, max_length=128)],
    idempotency_key: Annotated[str, Header(pattern=r"^pos-agent-[a-f0-9]{64}$")],
    x_checkout_actor: Identifier = Header(),
    ctx=Depends(context),
    db: Session = Depends(database),
) -> DeviceConfirmation:
    """Require an operator session and current registration under the checkout tenant lock."""
    from .main import checkout

    permit(ctx, "owner", "manager", "cashier")
    # A device proof can only narrow the operator's ordinary checkout authority.
    # The same tenant write lock covers owner rotation and revocation.
    fingerprint = digest(x_device_credential)
    bind_scope(db, "device_hash", fingerprint)
    match = db.scalar(
        select(m.Device.id)
        .join(
            m.ServiceCredential,
            (m.ServiceCredential.device_id == m.Device.id)
            & (m.ServiceCredential.tenant_id == m.Device.tenant_id),
        )
        .where(
            scope(ctx, m.Device),
            m.Device.id == device_id,
            m.Device.store_id == data.store_id,
            m.Device.revoked_at.is_(None),
            m.ServiceCredential.token_hash == fingerprint,
            m.ServiceCredential.phase == "active",
            m.ServiceCredential.scope == "store:read",
            m.ServiceCredential.expires_at > int(time.time()),
        )
    )
    if match is None:
        fail("Registered device required for the selected store", 403)
    # The agent needs a receipt for the request, never a claim token or customer details.
    result = checkout(data, idempotency_key, x_checkout_actor, ctx, db)
    return DeviceConfirmation.model_validate(result)
