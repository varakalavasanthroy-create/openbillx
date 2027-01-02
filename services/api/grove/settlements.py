"""Manual bank postings. Statement comparisons and sandbox callbacks never post money."""

from collections import Counter, defaultdict
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header
from pydantic import Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from . import db as m
from .auth import context, database, permit, require_all_stores, scope
from .domain import audit, entry, fail, post
from .schemas import Input

router = APIRouter(prefix="/api/v1/accounting", tags=["Accounting"])
MAX_MINOR = 4_000_000_000_000_000
REF = r"^[A-Za-z0-9][A-Za-z0-9._/-]{2,79}$"


class BankPosting(Input):
    invoice_id: str
    reference: str = Field(pattern=REF)
    kind: Literal["collection", "refund", "chargeback"]
    amount_minor: int = Field(strict=True, gt=0, le=MAX_MINOR)
    fee_minor: int = Field(default=0, strict=True, ge=0, le=MAX_MINOR)
    currency: Literal["INR"]
    confirmed: Literal[True]


class StatementLine(Input):
    reference: str = Field(pattern=REF)
    net_minor: int = Field(strict=True, ge=-MAX_MINOR, le=MAX_MINOR)
    currency: Literal["INR"]


class Statement(Input):
    lines: list[StatementLine] = Field(min_length=1, max_length=500)


def bank_total(db, invoice):
    amount = case(
        (m.BankEntry.kind == "collection", m.BankEntry.amount_minor),
        else_=-m.BankEntry.amount_minor,
    )
    return int(
        db.scalar(
            select(func.coalesce(func.sum(amount), 0)).where(
                m.BankEntry.tenant_id == invoice.tenant_id, m.BankEntry.invoice_id == invoice.id
            )
        )
    )


def update_payment(invoice, received):
    outstanding = invoice.total_minor - invoice.refunded_minor - received
    if outstanding < 0:
        invoice.payment_status = "refund_due"
    elif outstanding == 0:
        invoice.payment_status = "closed" if not received else "recorded"
    else:
        invoice.payment_status = "partial" if received else "pending"


def access(ctx):
    permit(ctx, "owner", "accountant")
    require_all_stores(ctx)


def bank_delta(row):
    return row.amount_minor - row.fee_minor if row.kind == "collection" else -row.amount_minor


@router.post("/bank-entries", status_code=201)
def record(
    data: BankPosting,
    idempotency_key: str = Header(min_length=8, max_length=100),
    ctx=Depends(context),
    db: Session = Depends(database),
):
    access(ctx)
    invoice = db.scalar(
        select(m.Invoice).where(scope(ctx, m.Invoice), m.Invoice.id == data.invoice_id)
    )
    if invoice is None:
        fail("Invoice not found", 404)
    if invoice.snapshot["tender"] != "external_pending":
        fail("Use only invoices originally billed to receivables", 409)
    details = data.model_dump(exclude={"currency", "confirmed"})
    existing = db.scalar(
        select(m.BankEntry).where(
            scope(ctx, m.BankEntry), m.BankEntry.request_key == idempotency_key
        )
    )
    if existing:
        if existing.actor_id != ctx.user.id or any(
            getattr(existing, k) != v for k, v in details.items()
        ):
            fail("Idempotency conflict", 409)
        return {"id": existing.id, "net_minor": bank_delta(existing), "replayed": True}
    if datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat() <= ctx.tenant.locked_through:
        fail("Accounting period is locked", 409)
    if db.scalar(
        select(m.BankEntry.id).where(
            scope(ctx, m.BankEntry), m.BankEntry.reference == data.reference
        )
    ):
        fail("Bank reference already recorded", 409)
    received = bank_total(db, invoice)
    outstanding = invoice.total_minor - invoice.refunded_minor - received
    amount, fee = data.amount_minor, data.fee_minor
    if data.kind == "collection":
        if amount > outstanding or fee > amount:
            fail("Collection exceeds the receivable or fee exceeds the collection", 409)
        lines = [entry("bank", debit=amount - fee), entry("receivables", credit=amount)]
        if fee:
            lines.append(entry("processing_fees", debit=fee))
        received += amount
    elif data.kind == "chargeback":
        if amount > received or fee:
            fail("Chargeback exceeds collections or includes a fee", 409)
        # A bank reversal can extinguish a refund already owed to this buyer.
        payable = min(amount, max(0, -outstanding))
        lines = [entry("bank", credit=amount)]
        if payable:
            lines.append(entry("refund_payable", debit=payable))
        if amount > payable:
            lines.append(entry("receivables", debit=amount - payable))
        received -= amount
    else:
        if amount > -outstanding or fee:
            fail("Record only the outstanding bank refund without fees", 409)
        lines = [entry("refund_payable", debit=amount), entry("bank", credit=amount)]
        received -= amount
    row = m.BankEntry(
        tenant_id=ctx.tenant.id, actor_id=ctx.user.id, request_key=idempotency_key, **details
    )
    db.add(row)
    db.flush()
    post(db, ctx.tenant.id, "bank:" + row.id, lines)
    update_payment(invoice, received)
    audit(db, ctx, "bank." + row.kind, row.id)
    return {"id": row.id, "net_minor": bank_delta(row), "replayed": False}


@router.post("/reconcile")
def reconcile(data: Statement, ctx=Depends(context), db: Session = Depends(database)):
    access(ctx)
    refs = Counter(line.reference for line in data.lines)
    expected = {
        row.reference: bank_delta(row)
        for row in db.scalars(
            select(m.BankEntry).where(
                scope(ctx, m.BankEntry), m.BankEntry.reference.in_(list(refs))
            )
        )
    }
    results = []
    for line in data.lines:
        ref = line.reference
        if refs[ref] > 1:
            state = "duplicate"
        elif ref not in expected:
            state = "unknown"
        elif line.net_minor != expected[ref]:
            state = "mismatch"
        else:
            state = "matched"
        results.append({"reference": ref, "state": state, "expected_net_minor": expected.get(ref)})
    return {
        "rows": results,
        "currency": "INR",
        "posted": False,
        "matched": sum(row["state"] == "matched" for row in results),
    }


@router.get("/statements")
def statements(ctx=Depends(context), db: Session = Depends(database)):
    access(ctx)
    balances = defaultdict(int)
    for lines in db.scalars(select(m.Journal.lines).where(scope(ctx, m.Journal))):
        for line in lines:
            balances[line["account"]] += line["debit_minor"] - line["credit_minor"]
    return summarize(balances)


def summarize(balances):
    assets = {
        k: balances[k]
        for k in (
            "bank",
            "cash",
            "receivables",
            "note_receivables",
            "inventory",
            "inventory_in_transit",
        )
    }
    liabilities = {
        k: -balances[k] for k in ("goods_received_not_invoiced", "refund_payable", "gst_payable")
    }
    profit = -balances["sales"] - balances["processing_fees"] - balances["cost_of_goods_sold"]
    adjustments = -balances["inventory_adjustment"]
    return {
        "basis": "all_time_accrual_INR",
        "assets": assets,
        "liabilities": liabilities,
        "net_revenue_minor": -balances["sales"],
        "processing_fees_minor": balances["processing_fees"],
        "recorded_cost_minor": balances["cost_of_goods_sold"],
        "profit_before_stock_adjustments_minor": profit,
        "stock_adjustments_minor": adjustments,
        "unclassified_residual_minor": sum(assets.values())
        - sum(liabilities.values())
        - profit
        - adjustments,
        "limitations": "Only cost-tracked products include cost of sales. Stock adjustments are separate.",
    }
