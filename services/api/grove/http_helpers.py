import os
import time
from datetime import UTC
from pathlib import Path

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select, text

from . import db as m
from .auth import scope
from .domain import digest, fail
from .media import pdf_bytes as pdf_bytes

RECEIPT_TTL = int(os.getenv("RECEIPT_TTL_SECONDS", "2592000"))
if not 60 <= RECEIPT_TTL <= 90 * 86400:
    raise ValueError("RECEIPT_TTL_SECONDS must be between 60 and 7776000")
FILES = Path(os.getenv("DOCUMENT_DIR", "./data/documents"))


def encoded(value):
    # SQLite drops offsets when loading UTC timestamps from DateTime columns.
    if isinstance(value, m.datetime) and value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return jsonable_encoder(value)


def output(record):
    return {
        column.name: encoded(getattr(record, column.name))
        for column in record.__table__.columns
        if column.name not in ("password_hash", "token_hash", "receipt_token_hash", "request_hash")
    }


def owned(db, model, record_id, ctx):
    item = db.scalar(select(model).where(model.id == record_id, scope(ctx, model)))
    if item is None:
        fail("Record not found", 404)
    return item


def wallet_owned(db, record_id, account):
    item = db.scalar(
        select(m.WalletReceipt).where(
            m.WalletReceipt.id == record_id, m.WalletReceipt.user_id == account.id
        )
    )
    if not item:
        fail("Receipt not found", 404)
    return item


def listed(db, model, ctx, offset=0, limit=100):
    return [
        output(row)
        for row in db.scalars(
            select(model)
            .where(scope(ctx, model))
            .order_by(model.created_at.desc(), model.id)
            .offset(max(0, offset))
            .limit(min(max(1, limit), 200))
        )
    ]


def receipt_by_token(db, token, lock=False):
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('grove.receipt_hash', :hash, true)"),
            {"hash": digest(token)},
        )
    query = select(m.Invoice).where(
        m.Invoice.receipt_token_hash == digest(token),
        m.Invoice.receipt_expires > int(time.time()),
        m.Invoice.revoked.is_(False),
    )
    if lock:
        query = query.with_for_update()
    invoice = db.scalar(query)
    if not invoice:
        fail("Receipt link expired or unavailable", 404)
    return invoice
