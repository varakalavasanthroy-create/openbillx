import csv
import hashlib
import io
import os
import time
from collections import defaultdict
from datetime import date
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from .. import engagement, tenancy
from .. import db as m
from .. import schemas as s
from ..auth import context, database, permit, require_all_stores, scope
from ..domain import audit, digest, fail, minor, request_digest
from ..http_helpers import encoded, listed, output, owned

router = APIRouter()
analytics_router = APIRouter()


@router.get("/api/v1/reports/summary")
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


@router.get("/api/v1/accounting/trial-balance")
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


@router.post("/api/v1/accounting/lock")
def lock_period(through: date, ctx=Depends(context), db: DbSession = Depends(database)):
    require_all_stores(ctx)
    permit(ctx, "owner", "accountant")
    if through.isoformat() < ctx.tenant.locked_through:
        fail("Period locks cannot be moved backwards")
    ctx.tenant.locked_through = through.isoformat()
    audit(db, ctx, "accounting.period_locked", ctx.tenant.id)
    return {"locked_through": ctx.tenant.locked_through}


@router.get("/api/v1/accounting/journals")
def journals(ctx=Depends(context), db: DbSession = Depends(database)):
    require_all_stores(ctx)
    permit(ctx, "owner", "manager", "accountant")
    return listed(db, m.Journal, ctx)


@router.get("/api/v1/audit")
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


@router.get("/api/v1/integrations")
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


@analytics_router.get("/api/v1/analytics/query")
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


@analytics_router.get("/api/v1/analytics/forecast")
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


@analytics_router.get("/api/v1/export/invoices.csv")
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


@analytics_router.post("/api/v1/payments/sandbox-intents", status_code=201)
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


@analytics_router.post("/api/v1/payments/sandbox-events")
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
