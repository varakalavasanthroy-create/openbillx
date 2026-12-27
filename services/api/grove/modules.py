"""Tenant-level controls for optional record types. This never enables external services."""

from typing import Literal, get_args

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import db as m
from .auth import context, database, permit, require_all_stores, scope
from .domain import audit, fail
from .schemas import Input, VerticalKind

router = APIRouter(prefix="/api/v1", tags=["Merchant administration"])
KINDS = get_args(VerticalKind)
DEFAULT = ("restaurant",)


class ModuleUpdate(Input):
    enabled: bool = Field(strict=True)
    revision: int = Field(ge=0, strict=True)


class ModuleList(Input):
    revision: int
    enabled: list[VerticalKind]
    available: list[VerticalKind]


class AdminStatus(Input):
    stores: int
    members: int
    pending_lifecycle_events: int
    latest_schema: bool
    external_dispatch: Literal[False]
    modules: ModuleList


def settings(db, ctx):
    return db.scalar(
        select(m.VerticalRecord).where(
            scope(ctx, m.VerticalRecord), m.VerticalRecord.kind == "module_config"
        )
    )


def snapshot(row) -> ModuleList:
    config = row.details if row is not None else {"enabled": list(DEFAULT), "revision": 0}
    return ModuleList.model_validate({**config, "available": list(KINDS)})


def check_enabled(db, ctx, kind):
    if kind not in snapshot(settings(db, ctx)).enabled:
        fail("This module is disabled. Ask an owner to enable it.", 409)


@router.get("/modules")
def modules(ctx=Depends(context), db: Session = Depends(database)) -> ModuleList:
    permit(ctx, "owner", "manager", "cashier")
    return snapshot(settings(db, ctx))


@router.get("/admin/status")
def status(ctx=Depends(context), db: Session = Depends(database)) -> AdminStatus:
    from sqlalchemy import text

    from .events import stream
    from .main import SCHEMA

    permit(ctx, "owner")
    require_all_stores(ctx)

    def count(model):
        return db.scalar(select(func.count()).select_from(model).where(scope(ctx, model))) or 0

    pending = stream(ctx).where(m.Outbox.state == "pending").subquery()
    audit(db, ctx, "admin.status_viewed", ctx.tenant.id)
    return AdminStatus(
        stores=count(m.Store),
        members=count(m.Membership),
        pending_lifecycle_events=db.scalar(select(func.count()).select_from(pending)) or 0,
        latest_schema=db.scalar(text("SELECT version_num FROM alembic_version")) == SCHEMA,
        external_dispatch=False,
        modules=snapshot(settings(db, ctx)),
    )


@router.put("/admin/modules/{kind}")
def update(
    kind: VerticalKind, data: ModuleUpdate, ctx=Depends(context), db: Session = Depends(database)
) -> ModuleList:
    permit(ctx, "owner")
    require_all_stores(ctx)
    # context holds the tenant write lock. A stale screen cannot overwrite newer changes.
    row = settings(db, ctx)
    previous = snapshot(row)
    if previous.revision != data.revision:
        fail("Module settings have changed. Refresh the page.", 409)
    if (kind in previous.enabled) == data.enabled:
        return previous
    if (
        kind == "restaurant"
        and not data.enabled
        and db.scalar(
            select(m.VerticalRecord.id)
            .where(
                scope(ctx, m.VerticalRecord),
                m.VerticalRecord.kind == "kitchen_ticket",
                m.VerticalRecord.status.in_(("open", "preparing", "ready")),
            )
            .limit(1)
        )
    ):
        fail("Serve or cancel active tickets before disabling the kitchen", 409)
    enabled = set(previous.enabled)
    if data.enabled:
        enabled.add(kind)
    else:
        enabled.remove(kind)
    if row is None:
        row = m.VerticalRecord(tenant_id=ctx.tenant.id, kind="module_config", reference="modules")
        db.add(row)
    row.details = {"revision": previous.revision + 1, "enabled": sorted(enabled)}
    audit(db, ctx, "module.enabled" if data.enabled else "module.disabled", kind)
    return snapshot(row)
