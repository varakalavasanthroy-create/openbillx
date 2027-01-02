"""Commercial correction memos and as-of accounting controls. INR paise only."""

import csv
import io
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Response
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import db as m
from . import events
from .auth import context, database, scope
from .domain import entry, fail, minor, post
from .schemas import Input
from .settlements import access, summarize
from .store_operations import Key, append_event, event_query, replay, resource
from .store_operations_models import InventoryEvent as Event

router = APIRouter(prefix="/api/v1/accounting", tags=["Accounting"])
IST = ZoneInfo("Asia/Kolkata")


class Memo(Input):
    reason: str = Field(min_length=3, max_length=160, pattern=r"^[^\p{Cc}]+$")
    confirmed: Literal[True]


class Debit(Memo):
    product_id: str
    additional_taxable_minor: int = Field(strict=True, gt=0, le=100000000)


def document(db, ctx, key, fp, invoice, body, against=None):
    if datetime.now(IST).date().isoformat() <= ctx.tenant.locked_through:
        fail("Accounting period is locked", 409)
    uid = m.uid()
    if against:
        prior = db.scalar(
            event_query(ctx).where(
                Event.kind == "invoice_note", Event.id == against, Event.resource_id == invoice.id
            )
        )
        if not prior or prior.payload["kind"] != "debit":
            fail("Debit note not found", 404)
        if db.scalar(
            event_query(ctx).where(
                Event.kind == "invoice_note",
                Event.resource_id == invoice.id,
                Event.payload["reverses"].as_string() == against,
            )
        ):
            fail("Debit note already reversed", 409)
        values = {**prior.payload, "reverses": against, "kind": "credit", "reason": body["reason"]}
    else:
        line = next(
            (
                line
                for line in invoice.snapshot["lines"]
                if line["product_id"] == body["product_id"]
            ),
            None,
        )
        if (
            not line
            or db.scalar(
                select(m.Refund.id).where(scope(ctx, m.Refund), m.Refund.invoice_id == invoice.id)
            )
            or not line["taxable_minor"]
        ):
            fail("Use an original charged line from a non-returned invoice", 409)
        net = body["additional_taxable_minor"]
        gst = minor(Decimal(net) * line["tax_bps"] / 10000)
        cess = minor(Decimal(net) * line.get("cess_bps", 0) / 10000)
        reverse_charge = line.get("reverse_charge", False)
        tax = 0 if reverse_charge else gst + cess
        values = {
            "kind": "debit",
            "invoice_id": invoice.id,
            "invoice_number": invoice.number,
            "product_id": line["product_id"],
            "tax_bps": line["tax_bps"],
            "reason": body["reason"],
            "taxable_minor": net,
            "tax_minor": tax,
            "cess_minor": 0 if reverse_charge else cess,
            "buyer_tax_minor": gst + cess if reverse_charge else 0,
            "amount_minor": net + tax,
            "currency": "INR",
        }
    values.update(id=uid, issued_on=datetime.now(IST).date().isoformat())
    lines = [
        entry("note_receivables", debit=values["amount_minor"]),
        entry("sales", credit=values["taxable_minor"]),
        entry("gst_payable", credit=values["tax_minor"]),
    ]
    if against:
        lines = [
            entry(line["account"], debit=line["credit_minor"], credit=line["debit_minor"])
            for line in lines
        ]
    post(db, ctx.tenant.id, "memo:" + uid, lines)
    append_event(db, ctx, key, fp, "invoice_note", invoice.id, values, uid)
    events.enqueue(db, ctx.tenant.id, "invoice.corrected", invoice.id)
    return values


@router.post("/invoices/{invoice_id}/debit", status_code=201)
def debit(
    invoice_id: str,
    data: Debit,
    idempotency_key: Key,
    ctx=Depends(context),
    db: Session = Depends(database),
):
    access(ctx)
    invoice = resource(db, m.Invoice, invoice_id, ctx)
    body = {"invoice_id": invoice_id, **data.model_dump()}
    old, fp = replay(db, ctx, idempotency_key, "invoice_note", body)
    return old.payload if old else document(db, ctx, idempotency_key, fp, invoice, body)


@router.post("/invoices/{invoice_id}/reverse/{note_id}", status_code=201)
def reverse(
    invoice_id: str,
    note_id: str,
    data: Memo,
    idempotency_key: Key,
    ctx=Depends(context),
    db: Session = Depends(database),
):
    access(ctx)
    invoice = resource(db, m.Invoice, invoice_id, ctx)
    body = {"invoice_id": invoice_id, "reverses": note_id, **data.model_dump()}
    old, fp = replay(db, ctx, idempotency_key, "invoice_note", body)
    return old.payload if old else document(db, ctx, idempotency_key, fp, invoice, body, note_id)


def controls(db, ctx, end, balances):
    def total(table, field):
        return int(
            db.scalar(select(func.sum(field)).where(scope(ctx, table), table.created_at < end)) or 0
        )

    # Recompute from append-only documents rather than today's mutable invoice counters.
    net = total(m.Invoice, m.Invoice.total_minor) - total(m.Refund, m.Refund.amount_minor)
    adjustments = sum(
        (1 if p["kind"] == "debit" else -1) * p["amount_minor"]
        for p in db.scalars(
            select(Event.payload).where(
                scope(ctx, Event), Event.kind == "invoice_note", Event.created_at < end
            )
        )
    )
    inventory = total(m.Stock, m.Stock.value_minor)
    return {
        "billing_including_tax_minor": net,
        "net_notes_minor": adjustments,
        "billing_difference_minor": net + adjustments + balances["sales"] + balances["gst_payable"],
        "stock_valuation_minor": inventory,
        "stock_difference_minor": inventory - balances["inventory"],
    }


@router.get("/books")
def books(
    through: date,
    offset: int = Query(default=0, ge=0, le=100000000),
    limit: int = Query(default=100, ge=1, le=500),
    export: Literal["json", "csv"] = "json",
    ctx=Depends(context),
    db: Session = Depends(database),
):
    access(ctx)
    if through < date(1900, 1, 1) or through > datetime.now(IST).date():
        fail("Choose a reporting date through today in India")
    # Hold a shared lock for the multi-query snapshot. All financial writers require
    # an exclusive lock on the same tenant before posting.
    db.execute(select(m.Tenant.id).where(m.Tenant.id == ctx.tenant.id).with_for_update(read=True))
    end = datetime.combine(through + timedelta(days=1), time.min, IST).astimezone(UTC)
    balances = defaultdict(int)
    trial = defaultdict(lambda: [0, 0])
    ledger = []
    count = 0
    query = (
        select(m.Journal)
        .where(scope(ctx, m.Journal), m.Journal.created_at < end)
        .order_by(m.Journal.created_at, m.Journal.id)
    )
    for row in db.scalars(query.execution_options(yield_per=250)):
        posted = (
            row.created_at.replace(tzinfo=UTC) if row.created_at.tzinfo is None else row.created_at
        )
        for line in row.lines:
            account = line["account"]
            trial[account][0] += line["debit_minor"]
            trial[account][1] += line["credit_minor"]
            balances[account] += line["debit_minor"] - line["credit_minor"]
            if export == "csv" or offset <= count < offset + limit:
                ledger.append(
                    {
                        "source": row.source,
                        "posted_ist": posted.astimezone(IST).isoformat(),
                        **line,
                        "running_debit_minor": balances[account],
                    }
                )
            count += 1
            if export == "csv" and count > 50000:
                fail("Export too large. Use paged JSON.", 413)
    pnl = summarize(balances)
    pnl.pop("basis")
    report: dict = {
        "currency": "INR",
        "through": through.isoformat(),
        "timezone": "Asia/Kolkata",
        "basis": "accrual_since_inception",
        "statements": pnl,
        "cash_basis": {
            # Bank deposits are posted net of fees. Add those fees once to
            # recover the amount received from the buyer before expenses.
            "gross_receipts_including_tax_minor": trial.get("cash", (0, 0))[0]
            + trial.get("bank", (0, 0))[0]
            + balances["processing_fees"],
            "payouts_and_reversals_minor": trial.get("cash", (0, 0))[1]
            + trial.get("bank", (0, 0))[1],
            "fees_paid_minor": balances["processing_fees"],
            "cash_change_minor": balances["cash"],
            "bank_change_minor": balances["bank"],
            "net_change_minor": balances["cash"] + balances["bank"],
        },
        "controls": controls(db, ctx, end, balances),
        "trial_balance": [
            {"account": a, "debit_minor": d, "credit_minor": c}
            for a, (d, c) in sorted(trial.items())
        ],
        "balanced": sum(balances.values()) == 0,
        "entry_count": count,
        "offset": offset,
        "ledger": ledger,
    }
    if export == "json":
        return report
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["through_ist", "basis", "currency", "balanced", "entries"])
    writer.writerow([through, report["basis"], "INR", report["balanced"], count])
    writer.writerow(["section", "measure", "value"])
    for section in ("statements", "cash_basis", "controls"):
        for k, v in report[section].items():
            if isinstance(v, dict):
                writer.writerows([k, name, amount] for name, amount in v.items())
            else:
                writer.writerow([section, k, v])
    writer.writerow(["account", "debit_minor", "credit_minor"])
    writer.writerows([a, d, c] for a, (d, c) in sorted(trial.items()))
    keys = ["posted_ist", "source", "account", "debit_minor", "credit_minor", "running_debit_minor"]
    writer.writerow(keys)
    writer.writerows([line[k] for k in keys] for line in ledger)
    return Response(
        stream.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="ledger-{through}.csv"',
            "Cache-Control": "private, no-store",
        },
    )


def check_return(db, ctx, invoice_id):
    balances = sum(
        1 if payload["kind"] == "debit" else -1
        for payload in db.scalars(
            select(Event.payload).where(
                scope(ctx, Event), Event.resource_id == invoice_id, Event.kind == "invoice_note"
            )
        )
    )
    if balances:
        fail("Reverse linked debit notes before accepting this return", 409)
