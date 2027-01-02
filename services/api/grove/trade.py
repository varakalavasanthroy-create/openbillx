"""Store price revisions and actor-owned, append-only checkout drafts."""

from types import SimpleNamespace
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db as m
from .auth import context, database, permit, scope
from .domain import fail, request_digest
from .schemas import Input, Sale
from .store_operations import Key, append_event, event_query, replay, resource
from .store_operations_models import InventoryEvent as Event

router = APIRouter(prefix="/api/v1/pos", tags=["Price lists and drafts"])
ROLES = ("owner", "manager", "cashier")


class Price(Input):
    product_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    price_minor: int = Field(strict=True, ge=0, le=100000000)
    tax_category: Literal["taxable", "nil_rated", "exempt", "non_gst"]


class PriceList(Input):
    name: str = Field(min_length=1, max_length=60, pattern=r"^[^\p{Cc}]+$")
    revision: int = Field(strict=True, ge=0)
    items: list[Price] = Field(max_length=200)


def current(db, ctx, store):
    return db.scalar(
        event_query(ctx)
        .where(Event.kind == "price_list", Event.resource_id == store)
        .order_by(Event.payload["revision"].as_integer().desc())
        .limit(1)
    )


@router.get("/prices/{store_id}")
def read_prices(store_id: str, ctx=Depends(context), db: Session = Depends(database)):
    permit(ctx, *ROLES)
    resource(db, m.Store, store_id, ctx)
    row = current(db, ctx, store_id)
    return row.payload if row else {"revision": 0, "id": None, "items": []}


def validate_category(product, category):
    if (category == "taxable") != (product.tax_bps > 0):
        fail("Tax category conflicts with the catalog rate", 409)
    if not product.hsn or not product.unit:
        fail("Specify an HSN or SAC and a base unit before publishing a price list", 409)


@router.put("/prices/{store_id}")
def publish(
    store_id: str,
    data: PriceList,
    idempotency_key: Key,
    ctx=Depends(context),
    db: Session = Depends(database),
):
    permit(ctx, "owner", "manager")
    resource(db, m.Store, store_id, ctx)
    body = {"store_id": store_id, **data.model_dump()}
    prior, fingerprint = replay(db, ctx, idempotency_key, "price_list", body)
    if prior:
        return prior.payload
    row = current(db, ctx, store_id)
    if data.revision != (row.payload["revision"] if row else 0):
        fail("Reload the current price list", 409)
    categories = {item.product_id: item.tax_category for item in data.items}
    if len(categories) != len(data.items):
        fail("Combine duplicate product lines")
    products = db.scalars(
        select(m.Product).where(
            scope(ctx, m.Product), m.Product.id.in_(categories.keys()), m.Product.active.is_(True)
        )
    ).all()
    if len(products) != len(categories):
        fail("Active product not found", 404)
    for p in products:
        validate_category(p, categories[p.id])
    uid = m.uid()
    payload = {**body, "revision": data.revision + 1, "id": uid}
    append_event(db, ctx, idempotency_key, fingerprint, "price_list", store_id, payload, uid)
    return payload


def prices(db, ctx, data):
    if not data.price_list_id:
        return None
    row = current(db, ctx, data.store_id)
    if not row or row.id != data.price_list_id or not row.payload["items"]:
        fail("Price list no longer active at this store", 409)
    return {**row.payload, "items": {p["product_id"]: p for p in row.payload["items"]}}


def priced(product, price_list):
    if not price_list:
        return product
    item = price_list["items"].get(product.id)
    if not item:
        fail("Product missing from this price list", 409)
    validate_category(product, item["tax_category"])
    # Pricing must never dirty the ORM product or affect inventory costing.
    fields = ("active", "id", "sku", "name", "unit", "hsn", "tax_bps", "tax_inclusive",
              "cess_bps", "reverse_charge")
    return SimpleNamespace(
        **{k: getattr(product, k) for k in fields}, price_minor=item["price_minor"]
    )


def classify(totals, price_list):
    for line in totals["lines"]:
        line["tax_category"] = (
            price_list["items"][line["product_id"]]["tax_category"]
            if price_list
            else "taxable"
            if line["tax_bps"]
            else "unspecified_zero"
        )
    if price_list:
        totals["price_list"] = {k: price_list[k] for k in ("id", "name", "revision")}


class Transition(Input):
    revision: int = Field(strict=True, gt=0)
    action: Literal["validate", "issue", "void"]
    reason: str | None = Field(default=None, min_length=3, max_length=160)


def latest(db, ctx, draft):
    row = db.scalar(
        event_query(ctx)
        .where(Event.kind == "pos_draft", Event.actor_id == ctx.user.id, Event.resource_id == draft)
        .order_by(Event.payload["revision"].as_integer().desc())
        .limit(1)
    )
    if not row:
        fail("Draft not found", 404)
    resource(db, m.Store, row.payload["cart"]["store_id"], ctx)
    return row.payload


@router.get("/drafts/{draft_id}")
def read_draft(draft_id: str, ctx=Depends(context), db: Session = Depends(database)):
    permit(ctx, *ROLES)
    return latest(db, ctx, draft_id)


@router.post("/drafts", status_code=201)
def save(data: Sale, idempotency_key: Key, ctx=Depends(context), db: Session = Depends(database)):
    from .main import price_cart

    permit(ctx, *ROLES)
    resource(db, m.Store, data.store_id, ctx)
    body = data.model_dump(mode="json")
    old, fp = replay(db, ctx, idempotency_key, "pos_draft", body)
    if old:
        return old.payload
    totals, _ = price_cart(data, ctx, db)
    uid = m.uid()
    payload = {"id": uid, "revision": 1, "state": "draft", "cart": body, "totals": totals}
    append_event(db, ctx, idempotency_key, fp, "pos_draft", uid, payload)
    return payload


@router.post("/drafts/{draft_id}")
def transition(
    draft_id: str,
    data: Transition,
    idempotency_key: Key,
    ctx=Depends(context),
    db: Session = Depends(database),
):
    from .main import issue_sale, price_cart, sale_costs

    permit(ctx, *ROLES)
    current_draft = latest(db, ctx, draft_id)
    old, fp = replay(
        db, ctx, idempotency_key, "pos_draft", {"draft_id": draft_id, **data.model_dump()}
    )
    token = None
    if old:
        return {**old.payload, "receipt_token": token, "replayed": True}
    if data.revision != current_draft["revision"] or current_draft["state"] not in (
        "draft",
        "validated",
    ):
        fail("Draft changed or already closed", 409)
    payload = {**current_draft, "revision": data.revision + 1}
    cart = Sale.model_validate(payload["cart"])
    if data.action == "void":
        if not data.reason:
            fail("A reason is required to void a draft")
        payload.update(state="voided", reason=data.reason)
    elif data.action == "validate" and current_draft["state"] == "draft":
        totals, products = price_cart(cart, ctx, db)
        sale_costs(db, ctx, cart, products, {line["product_id"]: line for line in totals["lines"]})
        payload.update(state="validated", totals=totals)
    elif data.action == "issue" and current_draft["state"] == "validated":
        totals, _ = price_cart(cart, ctx, db)
        if request_digest(totals) != request_digest(payload["totals"]):
            fail("Cart changed after validation. Void and recreate the draft.", 409)
        result = issue_sale(cart, "draft:" + draft_id, None, ctx, db)
        payload.update(state="issued", invoice_id=result["id"], number=result["number"])
        token = result["receipt_token"]
    else:
        fail("Invalid draft transition", 409)
    append_event(db, ctx, idempotency_key, fp, "pos_draft", draft_id, payload)
    return {**payload, "receipt_token": token, "replayed": False}


@router.get("/lifecycle/{invoice_id}")
def lifecycle(invoice_id: str, ctx=Depends(context), db: Session = Depends(database)):
    permit(ctx, *ROLES, "accountant")
    row = resource(db, m.Invoice, invoice_id, ctx)
    credits = db.scalars(
        select(m.Refund)
        .where(scope(ctx, m.Refund), m.Refund.invoice_id == row.id)
        .order_by(m.Refund.created_at, m.Refund.id)
    ).all()
    notes = db.scalars(
        event_query(ctx)
        .where(Event.kind == "invoice_note", Event.resource_id == row.id)
        .order_by(Event.created_at, Event.id)
    )
    state = "issued"
    if credits:
        state = "refunded" if row.refunded_minor == row.total_minor else "partially_refunded"
    return {
        "id": row.id,
        "number": row.number,
        "state": state,
        "payment_status": row.payment_status,
        "returns": [{"credit_id": c.id, "amount_minor": c.amount_minor} for c in credits],
        "notes": [
            {"id": n.id, "kind": n.payload["kind"], "amount_minor": n.payload["amount_minor"]}
            for n in notes
        ],
    }


@router.get("/drafts")
def active_drafts(store_id: str, ctx=Depends(context), db: Session = Depends(database)):
    from sqlalchemy import func

    permit(ctx, *ROLES)
    resource(db, m.Store, store_id, ctx)
    ranked = (
        select(
            Event.id,
            func.row_number()
            .over(
                partition_by=Event.resource_id,
                order_by=Event.payload["revision"].as_integer().desc(),
            )
            .label("position"),
        )
        .where(
            scope(ctx, Event),
            Event.kind == "pos_draft",
            Event.actor_id == ctx.user.id,
            Event.payload["cart"]["store_id"].as_string() == store_id,
        )
        .subquery()
    )
    return db.scalars(
        select(Event.payload)
        .join(ranked, ranked.c.id == Event.id)
        .where(
            scope(ctx, Event),
            ranked.c.position == 1,
            Event.payload["state"].as_string().in_(["draft", "validated"]),
        )
        .order_by(Event.created_at.desc(), Event.id)
        .limit(50)
    ).all()


@router.post("/practice")
def practice(data: Sale, ctx=Depends(context), db: Session = Depends(database)):
    """Sandbox tender rehearsal. The operation cannot issue or settle an invoice."""
    from .main import price_cart, sale_costs

    permit(ctx, *ROLES)
    resource(db, m.Store, data.store_id, ctx)
    totals, products = price_cart(data, ctx, db)
    sale_costs(db, ctx, data, products, {line["product_id"]: line for line in totals["lines"]})
    return {"state": "simulation", "posted": False, "settled": False, "totals": totals}
