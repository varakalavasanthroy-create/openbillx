"""Procurement and store operations backed by atomic, append-only stock movements."""

from collections import defaultdict
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import costing, lots
from . import db as m
from .auth import context, database, permit
from .domain import audit, fail, minor, request_digest, stock_balance
from .schemas import Input, LotFields, PurchaseLine, StockInput
from .store_operations_models import InventoryEvent

router = APIRouter(prefix="/api/v1", tags=["Store operations"])
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=100)]
Roles = ("owner", "manager", "inventory")
Quantity = Annotated[Decimal, Field(ge=0, max_digits=15, decimal_places=3)]


class ReceiptLine(PurchaseLine, LotFields):
    pass


class Lines(Input):
    lines: list[ReceiptLine] = Field(min_length=1, max_length=100)


class TransferInput(Lines):
    source_store_id: str
    destination_store_id: str


class CountLine(LotFields):
    product_id: str
    counted_quantity: Quantity
    expected_quantity: Quantity | None = None


class CountInput(Input):
    store_id: str
    reason: str = Field(min_length=3, max_length=160)
    lines: list[CountLine] = Field(min_length=1, max_length=100)


def resource(db, model, value, ctx):
    # Use the core resource boundary so store grants apply to extensions too.
    from .main import owned

    return owned(db, model, value, ctx)


def serial(record):
    from .main import output

    return output(record)


def line_quantities(lines):
    quantities = {}
    for line in lines:
        if line.product_id in quantities:
            fail("Combine duplicate products into one line")
        quantities[line.product_id] = line.quantity
    return quantities


def quantity_text(value):
    return format(Decimal(value).quantize(Decimal("0.001")), "f")


def event_query(ctx):
    return select(InventoryEvent).where(InventoryEvent.tenant_id == ctx.tenant.id)


def replay(db, ctx, key, kind, body):
    if key.startswith(("legacy-full:", "register.")) or (
        key.startswith("drawer.") and not kind.startswith("shift_")
    ):
        fail("This idempotency key prefix is reserved")
    fingerprint = request_digest({"actor": ctx.user.id, "kind": kind, "body": body})
    previous = db.scalar(event_query(ctx).where(InventoryEvent.request_key == key))
    if previous and previous.request_hash != fingerprint:
        fail("Idempotency key was already used for another operation", 409)
    return previous, fingerprint


def append_event(db, ctx, key, fingerprint, kind, resource_id, payload, event_id=None):
    event = InventoryEvent(
        id=event_id or m.uid(),
        tenant_id=ctx.tenant.id,
        actor_id=ctx.user.id,
        kind=kind,
        resource_id=resource_id,
        request_key=key,
        request_hash=fingerprint,
        payload=payload,
    )
    db.add(event)
    audit(db, ctx, "inventory." + kind, event.id)
    return event


def movement(
    db,
    ctx,
    store_id,
    product_id,
    amount,
    reason,
    event,
    value=None,
    counterpart=None,
    batch=None,
    expiry=None,
):
    stock = m.Stock(
        tenant_id=ctx.tenant.id,
        store_id=store_id,
        product_id=product_id,
        quantity=amount,
        reason=reason,
        reference=event.id,
        batch=batch,
        expires_on=expiry,
    )
    costing.record_value(db, ctx, stock, value, counterpart)


def order_quantities(db, ctx, order):
    ordered = defaultdict(Decimal)
    received = defaultdict(Decimal)
    for line in order.lines:
        ordered[line["product_id"]] += Decimal(line["quantity"])
    receipts = list(
        db.scalars(
            event_query(ctx)
            .where(
                InventoryEvent.resource_id == order.id,
                InventoryEvent.kind == "purchase_receipt",
            )
            .order_by(InventoryEvent.created_at, InventoryEvent.id)
        )
    )
    for event in receipts:
        for line in event.payload["lines"]:
            received[line["product_id"]] += Decimal(line["quantity"])
    # The original full-receive route issued stock before migration 0006.
    if order.status == "received" and not receipts:
        received.update(ordered)
    return ordered, received, receipts


def order_state(db, ctx, order):
    ordered, received, receipts = order_quantities(db, ctx, order)
    return {
        **serial(order),
        "outstanding": [
            {
                "product_id": product,
                "ordered_quantity": quantity_text(quantity),
                "received_quantity": quantity_text(received[product]),
                "remaining_quantity": quantity_text(quantity - received[product]),
            }
            for product, quantity in ordered.items()
        ],
        "receipts": [
            {"id": row.id, "created_at": row.created_at, "lines": row.payload["lines"]}
            for row in receipts
        ],
    }


def create_order(db, ctx, data, key=None):
    """Preserve the unkeyed client contract while allowing explicit safe retries."""
    permit(ctx, *Roles)
    resource(db, m.Supplier, data.supplier_id, ctx)
    resource(db, m.Store, data.store_id, ctx)
    line_quantities(data.lines)
    for line in data.lines:
        product = resource(db, m.Product, line.product_id, ctx)
        if product.track_cost != (line.unit_cost_minor is not None):
            fail("Provide unit cost only for products with costing enabled")
    payload = data.model_dump(mode="json", exclude_none=True)
    key = key or m.uid()
    previous, fingerprint = replay(db, ctx, key, "purchase_created", payload)
    if previous:
        order = resource(db, m.Purchase, previous.resource_id, ctx)
        return serial(order)
    order = m.Purchase(id=m.uid(), tenant_id=ctx.tenant.id, **payload)
    db.add(order)
    append_event(db, ctx, key, fingerprint, "purchase_created", order.id, {})
    db.flush()
    return serial(order)


def receive_order(db, ctx, purchase_id):
    """Compatibility hook for the original full receipt route and request shape."""
    permit(ctx, *Roles)
    order = resource(db, m.Purchase, purchase_id, ctx)
    resource(db, m.Store, order.store_id, ctx)
    if order.status == "received":
        return serial(order)
    ordered, received, _ = order_quantities(db, ctx, order)
    quantities = {
        product: quantity - received[product]
        for product, quantity in ordered.items()
        if quantity > received[product]
    }
    key = f"legacy-full:{order.id}"
    fingerprint = request_digest({"legacy_full_purchase": order.id})
    record_receipt(db, ctx, order, quantities, key, fingerprint, ordered, received)
    return serial(order)


def record_receipt(db, ctx, order, quantities, key, fingerprint, ordered, received, details=None):
    if order.status not in ("draft", "approved", "partially_received"):
        fail("This purchase is no longer open for receiving", 409)
    if not quantities or any(
        product not in ordered or quantity > ordered[product] - received[product]
        for product, quantity in quantities.items()
    ):
        fail("Receipt would exceed the outstanding purchase quantity", 409)
    details = details or {}
    event = append_event(
        db,
        ctx,
        key,
        fingerprint,
        "purchase_receipt",
        order.id,
        {
            "store_id": order.store_id,
            "lines": [
                {
                    "product_id": product,
                    "quantity": quantity_text(quantity),
                    **details.get(product, {}),
                }
                for product, quantity in quantities.items()
            ],
        },
    )
    prices = {line["product_id"]: line.get("unit_cost_minor") for line in order.lines}
    for product, quantity in quantities.items():
        item = resource(db, m.Product, product, ctx)
        info = details.get(product, {})
        batch, expiry = lots.select_lot(
            db, ctx, order.store_id, item, quantity, info.get("batch"), info.get("expires_on")
        )
        value = None
        if item.track_cost:
            price = prices[product]
            if price is None:
                fail("Missing purchase cost", 409)
            value = minor(price * (received[product] + quantity)) - minor(price * received[product])
        movement(
            db,
            ctx,
            order.store_id,
            product,
            quantity,
            "purchase_receipt",
            event,
            value,
            "goods_received_not_invoiced",
            batch,
            expiry,
        )
    order.status = (
        "received"
        if all(
            received[product] + quantities.get(product, 0) == quantity
            for product, quantity in ordered.items()
        )
        else "partially_received"
    )
    db.flush()
    return event


@router.get("/purchases/{purchase_id}/receipts")
def purchase_receipts(purchase_id: str, ctx=Depends(context), db: Session = Depends(database)):
    permit(ctx, *Roles)
    order = resource(db, m.Purchase, purchase_id, ctx)
    resource(db, m.Store, order.store_id, ctx)
    return order_state(db, ctx, order)


@router.post("/purchases/{purchase_id}/approve")
def approve(purchase_id: str, ctx=Depends(context), db: Session = Depends(database)):
    permit(ctx, "owner", "manager")
    order = resource(db, m.Purchase, purchase_id, ctx)
    resource(db, m.Store, order.store_id, ctx)
    if order.status == "draft":
        order.status = "approved"
        audit(db, ctx, "purchase.approved", order.id)
    elif order.status != "approved":
        fail("Only a draft purchase can be approved", 409)
    return serial(order)


@router.post("/purchases/{purchase_id}/cancel")
def cancel(purchase_id: str, ctx=Depends(context), db: Session = Depends(database)):
    permit(ctx, "owner", "manager")
    order = resource(db, m.Purchase, purchase_id, ctx)
    resource(db, m.Store, order.store_id, ctx)
    if order.status in ("draft", "approved"):
        order.status = "cancelled"
        audit(db, ctx, "purchase.cancelled", order.id)
    elif order.status != "cancelled":
        fail("A purchase with received goods requires a separate supplier return", 409)
    return serial(order)


@router.post("/purchases/{purchase_id}/receipts", status_code=201)
def receive(
    purchase_id: str,
    data: Lines,
    idempotency_key: Key,
    ctx=Depends(context),
    db: Session = Depends(database),
):
    permit(ctx, *Roles)
    order = resource(db, m.Purchase, purchase_id, ctx)
    resource(db, m.Store, order.store_id, ctx)
    quantities = line_quantities(data.lines)
    body = {
        "purchase_id": order.id,
        "lines": data.model_dump(mode="json", exclude_none=True)["lines"],
    }
    previous, fingerprint = replay(db, ctx, idempotency_key, "purchase_receipt", body)
    if previous:
        return {"receipt_id": previous.id, "replayed": True, **order_state(db, ctx, order)}
    if order.status == "draft":
        fail("Approve the purchase before receiving goods", 409)
    ordered, received, _ = order_quantities(db, ctx, order)
    event = record_receipt(
        db,
        ctx,
        order,
        quantities,
        idempotency_key,
        fingerprint,
        ordered,
        received,
        {
            line.product_id: line.model_dump(
                mode="json", exclude_none=True, exclude={"product_id", "quantity"}
            )
            for line in data.lines
        },
    )
    return {"receipt_id": event.id, "replayed": False, **order_state(db, ctx, order)}


def transfer_state(db, ctx, created):
    kinds = set(
        db.scalars(
            event_query(ctx)
            .with_only_columns(InventoryEvent.kind)
            .where(InventoryEvent.resource_id == created.id)
        )
    )
    if "transfer_cancelled" in kinds:
        state = "cancelled"
    elif "transfer_received" in kinds:
        state = "received"
    elif "transfer_dispatched" in kinds:
        state = "dispatched"
    else:
        state = "draft"
    return {"id": created.id, "state": state, **created.payload}


def assert_transfer_scope(db, ctx, payload):
    for field in ("source_store_id", "destination_store_id"):
        resource(db, m.Store, payload[field], ctx)


@router.get("/inventory/transfers")
def list_transfers(offset: int = 0, ctx=Depends(context), db: Session = Depends(database)):
    permit(ctx, *Roles)
    query = (
        event_query(ctx)
        .where(InventoryEvent.kind == "transfer_created")
        .order_by(InventoryEvent.created_at.desc(), InventoryEvent.id.desc())
        .offset(max(0, offset))
        .limit(100)
    )
    result = []
    for created in db.scalars(query):
        try:
            assert_transfer_scope(db, ctx, created.payload)
        except HTTPException as error:
            if error.status_code not in (403, 404):
                raise
            continue
        result.append(transfer_state(db, ctx, created))
    return result


@router.post("/inventory/transfers", status_code=201)
def create_transfer(
    data: TransferInput, idempotency_key: Key, ctx=Depends(context), db: Session = Depends(database)
):
    permit(ctx, *Roles)
    if data.source_store_id == data.destination_store_id:
        fail("Select different source and destination stores")
    payload = data.model_dump(mode="json", exclude_none=True)
    assert_transfer_scope(db, ctx, payload)
    for product in line_quantities(data.lines):
        resource(db, m.Product, product, ctx)
    previous, fingerprint = replay(db, ctx, idempotency_key, "transfer_created", payload)
    if previous:
        return {**transfer_state(db, ctx, previous), "replayed": True}
    transfer_id = m.uid()
    event = append_event(
        db,
        ctx,
        idempotency_key,
        fingerprint,
        "transfer_created",
        transfer_id,
        payload,
        event_id=transfer_id,
    )
    db.flush()
    return {**transfer_state(db, ctx, event), "replayed": False}


@router.post("/inventory/transfers/{transfer_id}/{action}")
def act_on_transfer(
    transfer_id: str,
    action: Literal["dispatch", "receive", "cancel"],
    idempotency_key: Key,
    ctx=Depends(context),
    db: Session = Depends(database),
):
    permit(ctx, *Roles)
    created = db.scalar(
        event_query(ctx).where(
            InventoryEvent.id == transfer_id, InventoryEvent.kind == "transfer_created"
        )
    )
    if not created:
        fail("Transfer not found", 404)
    assert_transfer_scope(db, ctx, created.payload)
    state = transfer_state(db, ctx, created)["state"]
    kinds = {
        "dispatch": "transfer_dispatched",
        "receive": "transfer_received",
        "cancel": "transfer_cancelled",
    }
    kind = kinds[action]
    previous, fingerprint = replay(db, ctx, idempotency_key, kind, {"transfer_id": transfer_id})
    if previous:
        return {**transfer_state(db, ctx, created), "replayed": True}
    if not (
        (action == "dispatch" and state == "draft")
        or (action == "receive" and state == "dispatched")
        or (action == "cancel" and state in ("draft", "dispatched"))
    ):
        fail("Transfer cannot take this action in its current state", 409)
    source = created.payload["source_store_id"]
    target = created.payload["destination_store_id"]
    lines = created.payload["lines"]
    event = append_event(db, ctx, idempotency_key, fingerprint, kind, transfer_id, {})
    for line in lines:
        product, quantity = line["product_id"], Decimal(line["quantity"])
        if action == "dispatch":
            if stock_balance(db, ctx.tenant.id, source, product) < quantity:
                fail("Insufficient stock to dispatch transfer", 409)
            item = resource(db, m.Product, product, ctx)
            batch, expiry = lots.select_lot(
                db, ctx, source, item, -quantity, line.get("batch"), line.get("expires_on")
            )
            value = lots.value(db, ctx, source, item, batch, -quantity)
            movement(
                db,
                ctx,
                source,
                product,
                -quantity,
                kind,
                event,
                value,
                "inventory_in_transit",
                batch,
                expiry,
            )
        elif state == "dispatched":
            dispatch = db.scalar(
                event_query(ctx).where(
                    InventoryEvent.resource_id == transfer_id,
                    InventoryEvent.kind == "transfer_dispatched",
                )
            )
            if dispatch is None:
                fail("Dispatch record requires review", 409)
            sent = db.scalar(
                select(m.Stock).where(
                    m.Stock.tenant_id == ctx.tenant.id,
                    m.Stock.reference == dispatch.id,
                    m.Stock.product_id == product,
                    m.Stock.store_id == source,
                )
            )
            if not sent or sent.quantity != -quantity:
                fail("Dispatch record requires review", 409)
            value = -sent.value_minor if sent.value_minor is not None else None
            movement(
                db,
                ctx,
                target if action == "receive" else source,
                product,
                quantity,
                kind,
                event,
                value,
                "inventory_in_transit",
                sent.batch,
                sent.expires_on,
            )
    db.flush()
    return {**transfer_state(db, ctx, created), "replayed": False}


def count_preview(db, ctx, data):
    resource(db, m.Store, data.store_id, ctx)
    seen = set()
    rows = []
    for line in data.lines:
        if line.product_id in seen:
            fail("Combine duplicate products into one count line")
        seen.add(line.product_id)
        item = resource(db, m.Product, line.product_id, ctx)
        if item.batch_tracking or line.batch or line.expires_on:
            lots.select_lot(
                db,
                ctx,
                data.store_id,
                item,
                Decimal(1),
                line.batch,
                line.expires_on.isoformat() if line.expires_on else None,
                allow_expired=True,
            )
        current = lots.balance(db, ctx, data.store_id, item.id, line.batch)[0] or Decimal(0)
        rows.append(
            {
                "product_id": line.product_id,
                **(
                    line.model_dump(mode="json", include={"batch", "expires_on"}, exclude_none=True)
                ),
                "expected_quantity": quantity_text(current),
                "counted_quantity": quantity_text(line.counted_quantity),
                "difference": quantity_text(line.counted_quantity - current),
            }
        )
    return rows


@router.post("/inventory/stocktakes/preview")
def preview(data: CountInput, ctx=Depends(context), db: Session = Depends(database)):
    permit(ctx, *Roles)
    return {"store_id": data.store_id, "lines": count_preview(db, ctx, data)}


@router.post("/inventory/stocktakes", status_code=201)
def commit_count(
    data: CountInput, idempotency_key: Key, ctx=Depends(context), db: Session = Depends(database)
):
    permit(ctx, "owner", "manager")
    resource(db, m.Store, data.store_id, ctx)
    previous, fingerprint = replay(
        db,
        ctx,
        idempotency_key,
        "stocktake",
        {
            **data.model_dump(mode="json"),
            "lines": [
                line.model_dump(
                    mode="json",
                    exclude={k for k in ("batch", "expires_on") if getattr(line, k) is None},
                )
                for line in data.lines
            ],
        },
    )
    if previous:
        return {"id": previous.id, **previous.payload, "replayed": True}
    rows = count_preview(db, ctx, data)
    for line, row in zip(data.lines, rows, strict=True):
        if line.expected_quantity != Decimal(row["expected_quantity"]):
            fail("Stock changed after preview. Review the new count before applying", 409)
    payload = {"store_id": data.store_id, "reason": data.reason, "lines": rows}
    event = append_event(db, ctx, idempotency_key, fingerprint, "stocktake", m.uid(), payload)
    for row in rows:
        difference = Decimal(row["difference"])
        if difference:
            item = resource(db, m.Product, row["product_id"], ctx)
            value = lots.value(db, ctx, data.store_id, item, row.get("batch"), difference)
            movement(
                db,
                ctx,
                data.store_id,
                item.id,
                difference,
                data.reason,
                event,
                value,
                "inventory_adjustment",
                row.get("batch"),
                row.get("expires_on"),
            )
    db.flush()
    return {"id": event.id, **payload, "replayed": False}


class AdjustmentDecision(Input):
    approve: bool
    note: str = Field(min_length=3, max_length=160)


@router.post("/inventory/adjustments", status_code=201)
def propose_adjustment(
    data: StockInput, idempotency_key: Key, ctx=Depends(context), db: Session = Depends(database)
):
    permit(ctx, *Roles)
    resource(db, m.Store, data.store_id, ctx)
    product = resource(db, m.Product, data.product_id, ctx)
    body = data.model_dump(mode="json")
    previous, fingerprint = replay(db, ctx, idempotency_key, "adjustment_requested", body)
    if previous:
        return {"id": previous.id}
    delta = lots.convert(product, data.quantity, data.input_unit)
    if not delta:
        fail("Enter a nonzero movement")
    lots.select_lot(
        db, ctx, data.store_id, product, delta, data.batch, body["expires_on"], allow_expired=True
    )
    balance = stock_balance(db, ctx.tenant.id, data.store_id, product.id)
    if balance + delta < 0:
        fail("Adjustment would make stock negative", 409)
    event = append_event(
        db,
        ctx,
        idempotency_key,
        fingerprint,
        "adjustment_requested",
        data.store_id,
        {
            "change": body,
            "balance": quantity_text(balance),
            "delta": quantity_text(delta),
            "sku": product.sku,
            "unit": product.unit,
        },
    )
    return {"id": event.id}


@router.get("/inventory/adjustments")
def pending_adjustments(store_id: str, ctx=Depends(context), db: Session = Depends(database)):
    permit(ctx, "owner", "manager")
    resource(db, m.Store, store_id, ctx)
    reviewed = select(InventoryEvent.resource_id).where(
        InventoryEvent.tenant_id == ctx.tenant.id, InventoryEvent.kind == "adjustment_reviewed"
    )
    query = (
        event_query(ctx)
        .where(
            InventoryEvent.kind == "adjustment_requested",
            InventoryEvent.resource_id == store_id,
            InventoryEvent.id.not_in(reviewed),
        )
        .order_by(InventoryEvent.created_at, InventoryEvent.id)
        .limit(50)
    )
    return [
        {"id": r.id, "can_review": r.actor_id != ctx.user.id, **r.payload}
        for r in db.scalars(query)
    ]


@router.post("/inventory/adjustments/{request_id}/review")
def review_adjustment(
    request_id: str,
    data: AdjustmentDecision,
    idempotency_key: Key,
    ctx=Depends(context),
    db: Session = Depends(database),
):
    from .main import stock_adjust

    permit(ctx, "owner", "manager")
    event = db.scalar(
        event_query(ctx).where(
            InventoryEvent.id == request_id, InventoryEvent.kind == "adjustment_requested"
        )
    )
    if not event:
        fail("Adjustment request not found", 404)
    resource(db, m.Store, event.resource_id, ctx)
    if event.actor_id == ctx.user.id:
        fail("A different supervisor must review this request", 403)
    previous, fingerprint = replay(
        db, ctx, idempotency_key, "adjustment_reviewed", {"id": request_id, **data.model_dump()}
    )
    if previous:
        return previous.payload
    if db.scalar(
        event_query(ctx).where(
            InventoryEvent.kind == "adjustment_reviewed", InventoryEvent.resource_id == request_id
        )
    ):
        fail("This request has already been reviewed", 409)
    result = data.model_dump()
    if data.approve:
        change = StockInput.model_validate(event.payload["change"])
        if (
            quantity_text(stock_balance(db, ctx.tenant.id, event.resource_id, change.product_id))
            != event.payload["balance"]
        ):
            fail("Stock changed since submission. Reject this request and count again.", 409)
        result["movement_id"] = stock_adjust(change, ctx, db, None)["id"]
    append_event(db, ctx, idempotency_key, fingerprint, "adjustment_reviewed", request_id, result)
    return result
