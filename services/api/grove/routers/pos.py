import io
import os
import secrets
import time
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

import segno
from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session as DbSession

from .. import (
    books,
    costing,
    engagement,
    events,
    lots,
    loyalty,
    messaging,
    settlements,
    shifts,
    store_preferences,
    trade,
)
from .. import db as m
from .. import schemas as s
from ..auth import context, database, permit, scope
from ..domain import (
    ReturnedLine,
    audit,
    calculate,
    digest,
    entry,
    fail,
    minor,
    post,
    request_digest,
    valid_gstin,
)
from ..http_helpers import RECEIPT_TTL, listed, output, owned, pdf_bytes, receipt_by_token

router = APIRouter()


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
    details = {line.product_id: line for line in data.lines}
    for issued in totals["lines"]:
        line = details[issued["product_id"]]
        if line.serial_numbers:
            issued["serial_numbers"] = line.serial_numbers
        if line.imei_numbers:
            issued["imei_numbers"] = line.imei_numbers
        if line.warranty_months:
            issued["warranty_months"] = line.warranty_months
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


@router.post("/api/v1/pos/preview")
def preview(data: s.Sale, ctx=Depends(context), db: DbSession = Depends(database)):
    owned(db, m.Store, data.store_id, ctx)
    totals, _ = price_cart(data, ctx, db)
    return totals


@router.post("/api/v1/pos/checkout", status_code=201)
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
        for field in ("serial_numbers", "imei_numbers", "warranty_months"):
            if not line[field]:
                del line[field]
        if line["quote"] is not None:
            for field in ("cess_bps", "reverse_charge"):
                if not line["quote"][field]:
                    del line["quote"][field]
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
    return {
        **output(invoice),
        "receipt_token": token,
        "replayed": False,
        "whatsapp_link": messaging.click_to_share(token),
    }


@router.get("/api/v1/invoices")
def invoices(offset: int = 0, ctx=Depends(context), db: DbSession = Depends(database)):
    return listed(db, m.Invoice, ctx, offset)


@router.get("/api/v1/invoices/{invoice_id}")
def invoice_detail(invoice_id: str, ctx=Depends(context), db: DbSession = Depends(database)):
    return output(owned(db, m.Invoice, invoice_id, ctx))


@router.post("/api/v1/invoices/{invoice_id}/delivery-preview")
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


@router.post("/api/v1/invoices/{invoice_id}/receipt-link")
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
    return {"receipt_token": token, "whatsapp_link": messaging.click_to_share(token)}


@router.delete("/api/v1/invoices/{invoice_id}/receipt-link")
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


@router.get("/api/v1/invoices/{invoice_id}/returns")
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


@router.post("/api/v1/invoices/{invoice_id}/refund")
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
    events.enqueue(db, ctx.tenant.id, "invoice.corrected", row.id)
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


@router.post("/api/v1/refunds/{refund_id}/cash-payout")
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


@router.get("/api/v1/receipts/{token}")
def public_receipt(token: str, db: DbSession = Depends(database)):
    row = receipt_by_token(db, token)
    return {
        "snapshot": row.snapshot,
        "payment_status": row.payment_status,
        "refunded_minor": row.refunded_minor,
        "claim_available": row.claimed_by is None,
    }


@router.get("/api/v1/receipts/{token}/qr")
def qr(token: str, db: DbSession = Depends(database)):
    receipt_by_token(db, token)
    public = os.getenv("PUBLIC_WEB_URL", "http://localhost:3000").rstrip("/")
    stream = io.BytesIO()
    segno.make(f"{public}/r/{token}", micro=False).save(stream, kind="png", scale=6)
    return Response(stream.getvalue(), media_type="image/png")


@router.get("/api/v1/receipts/{token}/pdf")
def receipt_pdf(
    token: str, db: DbSession = Depends(database), format: Literal["a4", "80mm", "58mm"] = "a4"
):
    row = receipt_by_token(db, token)
    return Response(
        pdf_bytes(row.snapshot, format, messaging.receipt_url(token)),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="receipt.pdf"'},
    )


@router.post("/api/v1/receipts/{token}/corrections")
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


@router.get("/api/v1/corrections")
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


@router.post("/api/v1/corrections/{correction_id}/review")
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
