"""Application composition, health probes and compatibility imports for internal clients."""

from fastapi import Depends, FastAPI
from sqlalchemy import select, text
from sqlalchemy.orm import Session as DbSession

from . import (
    billing_setup,
    books,
    care,
    catalog,
    demand,
    directory,
    engagement,
    events,
    expenses,
    export_jobs,
    http_security,
    insights,
    kitchen,
    lots,
    loyalty,
    modules,
    offers,
    portable,
    private_files,
    protection,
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
from .auth import database
from .domain import fail
from .http_helpers import FILES, encoded, listed, output, owned, receipt_by_token, wallet_owned
from .identity_features import router as identity_router
from .routers import accounting, auth, crm, pos, procurement, wallet
from .routers import catalog as inventory
from .routers.accounting import observed_forecast
from .routers.catalog import stock_adjust
from .routers.crm import purchase_metrics, segment
from .routers.pos import checkout, issue_sale, price_cart, sale_costs
from .routers.wallet import net_wallet_amount
from .store_operations import router as store_operations_router

# Existing service modules use deferred imports from this public surface.
__all__ = [
    "FILES", "SCHEMA", "app", "checkout", "encoded", "issue_sale", "listed",
    "net_wallet_amount", "observed_forecast", "output", "owned", "price_cart",
    "purchase_metrics", "receipt_by_token", "sale_costs", "segment", "stock_adjust",
    "wallet_owned",
]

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
http_security.install(app)

SCHEMA = "0024"


@app.get("/health/live")
def live():
    return {"status": "ok"}


@app.get("/health/ready")
def ready(db: DbSession = Depends(database)):
    if db.scalar(text("SELECT version_num FROM alembic_version")) != SCHEMA:
        fail("Database migration required", 503)
    db.scalar(select(m.Tenant.id).limit(1))
    return {"status": "ready", "mode": "local_core", "version": "0.1.0"}


for routes in (
    auth.router,
    inventory.router,
    pos.router,
    crm.router,
    wallet.router,
    accounting.router,
    procurement.router,
    accounting.analytics_router,
):
    app.include_router(routes)
