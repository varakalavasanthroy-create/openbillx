"""A small, explicitly selected receipt contract. No contact or internal IDs."""

import json
import re
from datetime import date
from typing import Literal
from unicodedata import normalize

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db as m
from . import schemas as s
from .auth import database, user
from .domain import digest, fail

router = APIRouter(prefix="/api/v1")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ReceiptLine(Strict):
    sku: str
    name: str
    quantity: str
    price_minor: int
    discount_minor: int
    taxable_minor: int
    tax_bps: int
    tax_minor: int
    cgst_minor: int
    sgst_minor: int
    igst_minor: int
    total_minor: int


class Purchase(Strict):
    merchant: str
    purchased_on: str
    currency: str
    amount_minor: int
    number: str | None
    tax_minor: int | None
    lines: list[ReceiptLine]


class Annotation(Strict):
    category: str
    notes: str
    return_until: str | None
    warranty_until: str | None


class Verification(Strict):
    method: Literal["issuer_lookup", "unverified"]
    sha256: str | None
    signature: None


class PortableReceipt(Strict):
    format: Literal["openbillx.receipt.v1"]
    provenance: Literal["issuer", "manual", "reviewed_scan"]
    purchase: Purchase
    personal: Annotation
    verification: Verification


def purchase_from_invoice(invoice):
    snapshot = invoice.snapshot
    return Purchase(
        merchant=snapshot["merchant"],
        purchased_on=snapshot["issued_on"],
        number=invoice.number,
        currency=snapshot.get("currency", "INR"),
        amount_minor=invoice.total_minor,
        tax_minor=invoice.tax_minor,
        lines=[
            ReceiptLine(**{k: line[k] for k in ReceiptLine.model_fields})
            for line in snapshot["lines"]
        ],
    )


def fingerprint(purchase):
    return digest(
        json.dumps(purchase.model_dump(), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    )


@router.get("/wallet/{receipt_id}/portable")
def download(
    receipt_id: str, response: Response, account=Depends(user), db: Session = Depends(database)
) -> PortableReceipt:
    from .main import wallet_owned

    row = wallet_owned(db, receipt_id, account)
    if row.invoice_id:
        invoice = db.scalar(
            select(m.Invoice).where(
                m.Invoice.id == row.invoice_id, m.Invoice.claimed_by == account.id
            )
        )
        if not invoice:
            fail("Issuer record unavailable", 404)
        data = purchase_from_invoice(invoice)
    else:
        data = Purchase(
            merchant=row.merchant,
            purchased_on=row.purchased_on,
            currency=row.currency,
            amount_minor=row.amount_minor,
            number=None,
            tax_minor=None,
            lines=[],
        )
    response.headers["Content-Disposition"] = 'attachment; filename="openbillx-receipt.json"'
    return PortableReceipt(
        format="openbillx.receipt.v1",
        provenance=row.provenance,
        purchase=data,
        personal=Annotation(**{k: getattr(row, k) for k in Annotation.model_fields}),
        verification=Verification(
            method="issuer_lookup" if row.invoice_id else "unverified",
            sha256=fingerprint(data) if row.invoice_id else None,
            signature=None,
        ),
    )


class VerifyReceipt(s.Claim):
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


@router.post("/receipts/verify")
def verify(data: VerifyReceipt, db: Session = Depends(database)) -> dict[str, bool]:
    from .main import receipt_by_token

    invoice = receipt_by_token(db, data.token)
    return {"matches": fingerprint(purchase_from_invoice(invoice)) == data.sha256}


class Candidate(s.Input):
    merchant: str = Field(min_length=1, max_length=200)
    purchased_on: date
    currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    amount_minor: int = Field(ge=0, le=100000000)


def key(value):
    return " ".join(normalize("NFKC", value).casefold().split())


RULES = {
    "Groceries": {"grocer", "grocery", "supermarket", "vegetables", "kirana"},
    "Transport": {"fuel", "taxi", "petrol", "metro", "railway"},
    "Food": {"cafe", "café", "restaurant", "canteen", "bakery"},
    "Books": {"bookshop", "bookstore", "books"},
}


@router.post("/wallet/suggestions")
def suggest(data: Candidate, account=Depends(user), db: Session = Depends(database)):
    from .expenses import merchant_key

    name = key(data.merchant)
    custom = db.scalar(
        select(m.ExpenseRule.category).where(
            m.ExpenseRule.user_id == account.id,
            m.ExpenseRule.merchant_key == merchant_key(data.merchant),
            m.ExpenseRule.currency == data.currency,
        )
    )
    table = m.WalletReceipt
    owned = (
        select(table.id, table.merchant, table.category)
        .where(table.user_id == account.id)
        .order_by(table.created_at.desc(), table.id)
    )
    same_day = db.execute(
        owned.where(
            table.amount_minor == data.amount_minor,
            table.purchased_on == data.purchased_on.isoformat(),
            table.currency == data.currency,
        ).limit(501)
    ).all()
    duplicates = [row.id for row in same_day[:500] if key(row.merchant) == name]
    category = next(
        (
            row.category
            for row in db.execute(owned.where(table.category.notin_(["Other", ""])).limit(500))
            if key(row.merchant) == name
        ),
        None,
    )
    terms = set(re.findall(r"\w+", name))
    rule = next((label for label, words in RULES.items() if terms & words), None)
    return {
        "category": custom or category or rule or "Other",
        "basis": "saved_rule"
        if custom
        else "your_labels"
        if category
        else "keyword"
        if rule
        else "unknown",
        "duplicates": duplicates,
        "truncated": len(same_day) > 500,
    }
