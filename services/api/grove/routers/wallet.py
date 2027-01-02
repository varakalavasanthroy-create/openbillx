import hashlib
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, UploadFile
from sqlalchemy import func, select, text, true
from sqlalchemy.orm import Session as DbSession
from starlette.concurrency import run_in_threadpool

from .. import care, events, expenses, private_files, tenancy
from .. import db as m
from .. import schemas as s
from ..access import bind_scope
from ..auth import database, user
from ..domain import fail, request_digest
from ..http_helpers import encoded, output, receipt_by_token, wallet_owned
from ..warranty import coverage

router = APIRouter()


def item_search(db, user_id, term):
    # Only search item names and SKUs, never internal IDs or hidden metadata.
    if db.get_bind().dialect.name == "postgresql":
        items = (
            func.json_array_elements(m.Invoice.snapshot["lines"])
            .table_valued("value")
            .alias("items")
        )
        name = func.json_extract_path_text(items.c.value, "name")
        sku = func.json_extract_path_text(items.c.value, "sku")
    else:
        items = func.json_each(m.Invoice.snapshot, "$.lines").table_valued("value").alias("items")
        name = func.json_extract(items.c.value, "$.name")
        sku = func.json_extract(items.c.value, "$.sku")
    return (
        select(m.Invoice.id)
        .select_from(m.Invoice)
        .join(items, true())
        .where(
            m.Invoice.claimed_by == user_id,
            name.icontains(term, autoescape=True) | sku.icontains(term, autoescape=True),
        )
    )


@router.get("/api/v1/wallet")
def wallet(
    q: str = Query(default="", max_length=200),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    start: date | None = None,
    end: date | None = None,
    category: str | None = Query(default=None, max_length=60),
    currency: str | None = Query(default=None, pattern=r"^[A-Z]{3}$"),
    min_minor: int | None = Query(default=None, ge=0, le=2**53 - 1),
    max_minor: int | None = Query(default=None, ge=0, le=2**53 - 1),
    source: Literal["issuer", "manual", "reviewed_scan"] | None = None,
    sort: Literal["newest", "oldest", "merchant", "highest", "lowest"] = "newest",
    account=Depends(user),
    db: DbSession = Depends(database),
):
    """Filter private receipts by their original purchase value, in one currency at a time."""
    receipt = m.WalletReceipt
    if start and end and start > end:
        fail("Start date must be on or before end date", 422)
    if min_minor is not None and max_minor is not None and min_minor > max_minor:
        fail("Minimum amount cannot exceed maximum", 422)
    if (
        min_minor is not None or max_minor is not None or sort in ("highest", "lowest")
    ) and not currency:
        fail("Select a currency to compare receipt amounts", 422)
    query = select(receipt).where(receipt.user_id == account.id)
    if start:
        query = query.where(receipt.purchased_on >= start.isoformat())
    if end:
        query = query.where(receipt.purchased_on <= end.isoformat())
    if category:
        query = query.where(func.lower(receipt.category) == category.strip().lower())
    if currency:
        query = query.where(receipt.currency == currency)
    if source:
        query = query.where(receipt.provenance == source)
    if min_minor is not None:
        query = query.where(receipt.amount_minor >= min_minor)
    if max_minor is not None:
        query = query.where(receipt.amount_minor <= max_minor)
    q = q.strip()
    if q:
        query = query.where(
            m.WalletReceipt.merchant.icontains(q, autoescape=True)
            | m.WalletReceipt.purchased_on.contains(q, autoescape=True)
            | m.WalletReceipt.invoice_id.in_(
                select(m.Invoice.id).where(
                    m.Invoice.claimed_by == account.id,
                    m.Invoice.number.icontains(q, autoescape=True)
                    | m.Invoice.id.in_(item_search(db, account.id, q)),
                )
            )
            | m.WalletReceipt.category.icontains(q, autoescape=True)
            | m.WalletReceipt.notes.icontains(q, autoescape=True)
        )
    order = {
        "newest": receipt.purchased_on.desc(),
        "oldest": receipt.purchased_on.asc(),
        "merchant": func.lower(receipt.merchant),
        "highest": receipt.amount_minor.desc(),
        "lowest": receipt.amount_minor.asc(),
    }
    page = query.order_by(order[sort], receipt.id).offset(offset).limit(limit)
    return [output(row) for row in db.scalars(page)]


@router.post("/api/v1/wallet", status_code=201)
def wallet_create(data: s.WalletInput, account=Depends(user), db: DbSession = Depends(database)):
    row = m.WalletReceipt(user_id=account.id, **data.model_dump(mode="json"))
    if "category" not in data.model_fields_set:
        expenses.categorize(db, row)
    db.add(row)
    db.flush()
    return output(row)


@router.post("/api/v1/wallet/claim", status_code=201)
def claim(data: s.Claim, account=Depends(user), db: DbSession = Depends(database)):
    invoice = receipt_by_token(db, data.token, lock=True)
    if invoice.claimed_by and invoice.claimed_by != account.id:
        fail("Receipt has already been claimed", 409)
    existing = db.scalar(
        select(m.WalletReceipt).where(
            m.WalletReceipt.user_id == account.id,
            m.WalletReceipt.invoice_id == invoice.id,
        )
    )
    if existing:
        return output(existing)
    invoice.claimed_by = account.id
    items = coverage(invoice.snapshot)
    deadlines = [item["warranty_until"] for item in items if "warranty_until" in item]
    row = m.WalletReceipt(
        user_id=account.id,
        invoice_id=invoice.id,
        merchant=invoice.snapshot["merchant"],
        purchased_on=invoice.snapshot["issued_on"],
        amount_minor=invoice.total_minor,
        provenance="issuer",
        warranty_items=items,
        warranty_until=min(deadlines, default=None),
        currency=invoice.snapshot.get("currency", "INR"),
    )
    expenses.categorize(db, row)
    db.add(row)
    db.flush()
    # Only the verified, locked invoice can determine the outbox tenant.
    # Flush the one event in isolation, never granting general membership.
    postgres = db.get_bind().dialect.name == "postgresql"
    if postgres:
        prior = db.scalar(text("SELECT current_setting('grove.tenant_id', true)"))
        bind_scope(db, "tenant_id", invoice.tenant_id)
    events.enqueue(db, invoice.tenant_id, "receipt.claimed", invoice.id)
    db.flush()
    if postgres:
        bind_scope(db, "tenant_id", prior or "")
    return output(row)


@router.patch("/api/v1/wallet/{receipt_id}")
def wallet_update(
    receipt_id: str,
    data: s.WalletUpdate,
    account=Depends(user),
    db: DbSession = Depends(database),
):
    row = wallet_owned(db, receipt_id, account)
    for key, value in data.model_dump(mode="json", exclude_unset=True).items():
        setattr(row, key, value)
    for kind in ("return", "warranty"):
        if kind + "_until" in data.model_fields_set:
            care.refresh_receipt(db, account, row, kind)
    return output(row)


def net_wallet_amount(receipt, invoice):
    if not invoice or invoice.claimed_by != receipt.user_id:
        return receipt.amount_minor
    return max(0, receipt.amount_minor - invoice.refunded_minor)


@router.post("/api/v1/wallet/{receipt_id}/split")
def split(
    receipt_id: str,
    data: s.SplitInput,
    account=Depends(user),
    db: DbSession = Depends(database),
):
    row = wallet_owned(db, receipt_id, account)
    share, remainder = divmod(
        net_wallet_amount(row, db.get(m.Invoice, row.invoice_id) if row.invoice_id else None),
        len(data.participants),
    )
    return {
        "currency": row.currency,
        "obligations": [
            {
                "participant": name,
                "amount_minor": share + (index < remainder),
                "status": "unsettled",
            }
            for index, name in enumerate(data.participants)
        ],
        "method": "equal_with_minor_unit_residual",
    }


@router.post("/api/v1/wallet/{receipt_id}/share")
def share(
    receipt_id: str,
    email: str,
    account=Depends(user),
    db: DbSession = Depends(database),
):
    wallet_owned(db, receipt_id, account)
    bind_scope(db, "lookup_email", email.lower())
    recipient = db.scalar(select(m.User.id).where(m.User.email == email.lower()))
    if not recipient or recipient == account.id:
        fail("Choose another registered recipient")
    row = db.scalar(
        select(m.Share).where(m.Share.receipt_id == receipt_id, m.Share.recipient_id == recipient)
    )
    if row:
        row.revoked = False
    else:
        row = m.Share(receipt_id=receipt_id, owner_id=account.id, recipient_id=recipient)
        db.add(row)
    db.flush()
    care.record(db, account, "share.granted", row.id)
    return output(row)


@router.get("/api/v1/shared-receipts")
def shared(account=Depends(user), db: DbSession = Depends(database)):
    rows = db.scalars(
        select(m.WalletReceipt)
        .join(m.Share, m.Share.receipt_id == m.WalletReceipt.id)
        .where(m.Share.recipient_id == account.id, m.Share.revoked.is_(False))
        .limit(100)
    )
    return [
        {
            key: getattr(row, key)
            for key in (
                "merchant",
                "purchased_on",
                "amount_minor",
                "currency",
                "warranty_until",
                "return_until",
            )
        }
        for row in rows
    ]


@router.delete("/api/v1/shares/{share_id}")
def unshare(share_id: str, account=Depends(user), db: DbSession = Depends(database)):
    row = db.scalar(select(m.Share).where(m.Share.id == share_id, m.Share.owner_id == account.id))
    if not row:
        fail("Share not found", 404)
    row.revoked = True
    care.record(db, account, "share.revoked", row.id)
    return {"status": "revoked"}


@router.get("/api/v1/budgets")
def budgets(account=Depends(user), db: DbSession = Depends(database)):
    rows = list(db.scalars(select(m.Budget).where(m.Budget.user_id == account.id).limit(100)))
    if not rows:
        return []
    spending = expenses.spending(db, account, rows)
    return [
        {**output(row), "spent_minor": spending[(row.month, row.category, row.currency)]}
        for row in rows
    ]


@router.post("/api/v1/budgets")
def budget_create(data: s.BudgetInput, account=Depends(user), db: DbSession = Depends(database)):
    row = db.scalar(
        select(m.Budget).where(
            m.Budget.user_id == account.id,
            m.Budget.month == data.month,
            m.Budget.category == data.category,
            m.Budget.currency == data.currency,
        )
    )
    if row:
        row.limit_minor = data.limit_minor
    else:
        row = m.Budget(user_id=account.id, **data.model_dump())
        db.add(row)
    db.flush()
    return output(row)


@router.get("/api/v1/privacy/export")
def export(account=Depends(user), db: DbSession = Depends(database)):
    receipts = [
        output(row)
        for row in db.scalars(select(m.WalletReceipt).where(m.WalletReceipt.user_id == account.id))
    ]
    return {
        "schema": "grove.consumer-export.v1",
        "user": output(account),
        "receipts": receipts,
        "budgets": budgets(account, db),
    }


@router.post("/api/v1/privacy-requests")
def privacy(
    kind: str,
    account=Depends(user),
    db: DbSession = Depends(database),
    key: tenancy.RetryKey = None,
):
    if kind not in ("export", "delete"):
        fail("Unknown request kind")
    row = m.PrivacyRequest(id=m.uid(), user_id=account.id, kind=kind)
    if key:
        prior = tenancy.action(db, account, None, key, ["privacy", kind], row.id)
        if prior:
            existing = db.scalar(
                select(m.PrivacyRequest).where(
                    m.PrivacyRequest.id == prior, m.PrivacyRequest.user_id == account.id
                )
            )
            if not existing:
                fail("Privacy request no longer available", 404)
            return output(existing)
    db.add(row)
    db.flush()
    return output(row)


@router.get("/api/v1/privacy-requests")
def privacy_list(
    account=Depends(user),
    db: DbSession = Depends(database),
    offset: tenancy.Offset = 0,
    limit: tenancy.PageSize = 100,
):
    return [
        output(row)
        for row in db.scalars(
            select(m.PrivacyRequest)
            .where(m.PrivacyRequest.user_id == account.id)
            .order_by(m.PrivacyRequest.created_at.desc(), m.PrivacyRequest.id)
            .offset(offset)
            .limit(limit)
        )
    ]


@router.post("/api/v1/documents", status_code=201)
async def upload(
    file: UploadFile,
    account=Depends(user),
    db: DbSession = Depends(database),
    scan=Depends(private_files.inspection),
):
    raw = await file.read(private_files.MAX + 1)
    if len(raw) > private_files.MAX:
        fail("Upload exceeds 5 MB", 413)
    if not await run_in_threadpool(scan, raw):
        fail("File rejected by inspection. Use a clean JPEG, PNG or a single unencrypted PDF page.")
    checksum = hashlib.sha256(raw).hexdigest()
    existing = db.scalar(
        select(m.Document).where(m.Document.user_id == account.id, m.Document.checksum == checksum)
    )
    if existing:
        # The same owner already submitted these exact bytes. Keep the type
        # and inspection checks, without queueing or rendering the file again.
        if file.content_type and file.content_type not in (
            existing.mime,
            "application/octet-stream",
        ):
            fail("Declared type and file content differ")
        care.record(db, account, "document.duplicate_viewed", existing.id)
        return output(existing)
    try:
        content, mime = await run_in_threadpool(private_files.sanitize, raw, file.content_type)
    except ValueError:
        fail("Use a valid image up to 16 megapixels or one unencrypted PDF page")
    row = m.Document(
        user_id=account.id,
        checksum=checksum,
        mime=mime,
        storage_digest=hashlib.sha256(content).hexdigest(),
        size_bytes=len(content),
    )
    db.add(row)
    db.flush()
    private_files.store().save(row.id, content, db)
    care.record(db, account, "document.uploaded", row.id)
    return output(row)


@router.get("/api/v1/documents")
def documents(
    summary: bool = False,
    offset: int = Query(default=0, ge=0),
    account=Depends(user),
    db: DbSession = Depends(database),
):
    care.record(db, account, "document.list_viewed", account.id)
    return [
        {"id": row.id, "mime": row.mime, "created_at": encoded(row.created_at), "state": row.state}
        if summary
        else output(row)
        for row in db.scalars(
            select(m.Document)
            .where(
                m.Document.user_id == account.id,
                m.Document.state.not_in(("deleted", "delete_pending")),
            )
            .order_by(m.Document.created_at.desc(), m.Document.id)
            .offset(offset)
            .limit(100)
        )
    ]


@router.get("/api/v1/documents/{document_id}")
def document_get(document_id: str, account=Depends(user), db: DbSession = Depends(database)):
    row = private_files.available(db, account, document_id)
    care.record(db, account, "document.metadata_viewed", row.id)
    return output(row)


@router.post("/api/v1/documents/{document_id}/review")
def review_document(
    document_id: str,
    data: s.ReviewedReceipt,
    account=Depends(user),
    db: DbSession = Depends(database),
):
    doc = private_files.available(db, account, document_id, locked=True)
    values = data.model_dump(mode="json", exclude={"confirmed"})
    fingerprint = request_digest(values)
    prior = db.scalar(
        select(m.DocumentImport).where(
            m.DocumentImport.document_id == doc.id, m.DocumentImport.user_id == account.id
        )
    )
    if prior:
        if prior.request_hash != fingerprint:
            fail("This scan has already been saved with other values", 409)
        return output(wallet_owned(db, prior.receipt_id, account))
    if doc.state != "review_required":
        fail("Wait for a completed extraction before confirming", 409)
    receipt = m.WalletReceipt(user_id=account.id, provenance="reviewed_scan", **values)
    if "category" not in data.model_fields_set:
        expenses.categorize(db, receipt)
    db.add(receipt)
    db.flush()
    db.add(
        m.DocumentImport(
            document_id=doc.id, user_id=account.id, receipt_id=receipt.id, request_hash=fingerprint
        )
    )
    db.add(
        m.WalletProfile(
            user_id=account.id,
            receipt_id=receipt.id,
            revision=1,
            items=[],
            tags=[],
            proofs=[doc.id],
        )
    )
    corrected = []
    for key, source in (
        ("amount_minor", "total_minor"),
        ("currency", "currency"),
        ("purchased_on", "purchased_on"),
        ("merchant", "merchant"),
    ):
        if doc.result.get("evidence", {}).get(source, {}).get("value") != values[key]:
            corrected.append(key)
    doc.result = {
        **doc.result,
        "confirmation": {
            "receipt_id": receipt.id,
            "changed_or_entered": corrected,
            "source": "owner_review",
        },
    }
    care.record(db, account, "document.confirmed", doc.id)
    doc.state = "imported"
    db.flush()
    return output(receipt)
