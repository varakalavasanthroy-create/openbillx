"""Create-only catalog batches. A single invalid row rejects the entire batch."""

import csv
from io import StringIO

from fastapi import APIRouter, Depends, Header
from pydantic import Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import db as m
from .auth import context, database, permit, scope
from .domain import fail, request_digest
from .lots import today
from .schemas import Input, ProductInput
from .store_operations import append_event, replay

router = APIRouter(prefix="/api/v1/products", tags=["Catalog"])
COLUMNS = [
    "sku",
    "name",
    "price_minor",
    "tax_bps",
    "tax_inclusive",
    "unit",
    "hsn",
    "reorder_level",
    "track_cost",
]


def page_stock(db, ctx, store_id, products):
    """Aggregate only the requested page after the caller has authorized the store."""
    if not store_id or not products:
        return {}
    stock = m.Stock
    rows = db.execute(
        select(stock.product_id, func.sum(stock.quantity))
        .where(
            scope(ctx, stock),
            stock.store_id == store_id,
            stock.product_id.in_([p.id for p in products]),
            (stock.expires_on.is_(None) | (stock.expires_on >= today())),
        )
        .group_by(stock.product_id)
    )
    return {key: format(quantity, ".3f") for key, quantity in rows}


class Catalog(Input):
    csv_text: str = Field(min_length=1, max_length=500000)


class ReviewedCatalog(Catalog):
    preview_id: str = Field(pattern=r"^[0-9a-f]{64}$")


def validate_catalog(db, ctx, data):
    products = []
    errors = []
    line_numbers = {}
    try:
        reader = csv.DictReader(StringIO(data.csv_text.lstrip("\ufeff"), newline=""), strict=True)
        if reader.fieldnames != COLUMNS:
            fail("Use header " + ",".join(COLUMNS), 422)
        for number, values in enumerate(reader, 2):
            if number > 501:
                fail("Limit imports to 500 products", 422)
            try:
                if (
                    None in values
                    or any(
                        values[key] not in ("true", "false")
                        for key in ("tax_inclusive", "track_cost")
                    )
                    or any(
                        not values[key] or not values[key].isascii() or not values[key].isdigit()
                        for key in ("price_minor", "tax_bps", "reorder_level")
                    )
                ):
                    raise ValueError
                product = ProductInput.model_validate(values)
                if product.reorder_level > 2147483647 or not product.unit:
                    raise ValueError
            except (ValidationError, ValueError):
                errors.append({"row": number, "reason": "Invalid product fields"})
                continue
            if product.sku in line_numbers:
                errors.append({"row": number, "reason": "Duplicate SKU in file"})
                continue
            line_numbers[product.sku] = number
            products.append(product.model_dump())
    except csv.Error:
        fail("Invalid CSV quoting or field length", 422)
    if not products and not errors:
        fail("Include at least one product", 422)
    existing = db.scalars(
        select(m.Product.sku).where(scope(ctx, m.Product), m.Product.sku.in_(list(line_numbers)))
    )
    aliases = db.scalars(
        select(m.Product.barcode).where(
            scope(ctx, m.Product), m.Product.barcode.in_(list(line_numbers))
        )
    )
    for alias in aliases:
        errors.append({"row": line_numbers[alias], "reason": "SKU already used as a barcode"})
    for sku in existing:
        errors.append({"row": line_numbers[sku], "reason": "SKU already in catalog"})
    return {
        "preview_id": None
        if errors
        else request_digest({"tenant": ctx.tenant.id, "actor": ctx.user.id, "products": products}),
        "products": products,
        "errors": sorted(errors, key=lambda err: err["row"]),
    }


@router.post("/import-preview")
def preview(data: Catalog, ctx=Depends(context), db: Session = Depends(database)):
    permit(ctx, "owner", "manager", "inventory")
    return validate_catalog(db, ctx, data)


@router.post("/import", status_code=201)
def commit(
    data: ReviewedCatalog,
    idempotency_key: str = Header(min_length=8, max_length=100),
    ctx=Depends(context),
    db: Session = Depends(database),
):
    permit(ctx, "owner", "manager", "inventory")
    kind = "catalog_import"
    existing, fingerprint = replay(db, ctx, idempotency_key, kind, data.model_dump())
    if existing:
        return existing.payload
    result = validate_catalog(db, ctx, data)
    if result["errors"] or data.preview_id != result["preview_id"]:
        fail("Catalog changed or contains errors. Preview again.", 409)
    rows = [m.Product(tenant_id=ctx.tenant.id, **details) for details in result["products"]]
    db.add_all(rows)
    db.flush()
    response = {"created": len(rows), "product_ids": [row.id for row in rows]}
    append_event(db, ctx, idempotency_key, fingerprint, kind, ctx.tenant.id, response)
    db.flush()
    return response
