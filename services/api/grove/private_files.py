"""Owner-scoped, sanitized receipt storage. Originals are never served."""

import hashlib
import json
import logging
import os
import re
import subprocess
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Event, Thread

import pyvips
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, Response
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import clamav
from . import db as m
from .access import bind_scope
from .auth import database, user
from .care import record
from .domain import fail
from .extraction import ReceiptEvidence
from .media import decode
from .schemas import Input

router = APIRouter(prefix="/api/v1/documents", tags=["Private files"])
MAX = 5 * 1024 * 1024
PREVIEW_TTL = 60
# Per-process tickets deliberately expire on restart. No MFA or receipt keys are reused.
tickets = Fernet(Fernet.generate_key())


def inspect_upload(raw: bytes) -> bool:
    """A replaceable pre-storage hook, not a malware detection engine."""
    if raw.startswith(b"%PDF-"):
        return raw.rstrip().endswith(b"%%EOF") and not re.search(
            rb"/(?:JS|JavaScript|Launch|EmbeddedFile|RichMedia|OpenAction|XFA|Encrypt)\b", raw
        )
    if raw.startswith(b"\x89PNG"):
        return raw.endswith(b"IEND\xaeB`\x82")
    if raw.startswith(b"\xff\xd8"):
        return raw.endswith(b"\xff\xd9")
    return False


def inspection():
    return lambda raw: inspect_upload(raw) and clamav.clean(raw)


def poppler(program: str, raw: bytes, *args: str) -> bytes:
    if program not in ("pdfinfo", "pdftoppm"):
        raise ValueError("Unknown PDF operation")
    prefix = Path(os.getenv("POPPLER_DIR", "/usr/bin"))
    limit = 1024 * 1024 if program == "pdfinfo" else 24 * 1024 * 1024
    with tempfile.TemporaryDirectory() as home, tempfile.TemporaryFile() as target:
        subprocess.run(
            [
                "/usr/bin/prlimit",
                "--as=402653184",
                "--cpu=10",
                f"--fsize={limit}",
                "--nofile=64",
                "--",
                str(prefix / program),
                *args,
                "-",
            ],
            input=raw,
            stdout=target,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=12,
            cwd=home,
            env={
                "HOME": home,
                "LANG": "C",
                "PATH": "/usr/bin",
                "LD_LIBRARY_PATH": str(prefix.parent / "lib/x86_64-linux-gnu")
                if os.getenv("POPPLER_DIR")
                else "",
            },
        )
        target.seek(0)
        return target.read(limit)


def sanitize(raw: bytes, declared: str | None) -> tuple[bytes, str]:
    try:
        if raw.startswith(b"%PDF-"):
            info = poppler("pdfinfo", raw)
            if not re.search(rb"^Pages:[ \t]+1[ \t]*$", info, re.M) or not re.search(
                rb"^Encrypted:[ \t]+no[ \t]*$", info, re.M
            ):
                raise ValueError("Only a single unencrypted page is supported")
            raster = poppler("pdftoppm", raw, "-singlefile", "-png", "-scale-to", "2200")
            image, _ = decode(raster)
            mime = "application/pdf"
        else:
            image, mime = decode(raw)
        if declared and declared not in (mime, "application/octet-stream"):
            raise ValueError("Declared type and file content differ")
        # Store a fresh raster. Flatten transparency, honor orientation once and strip metadata.
        image = image.autorot().colourspace("srgb")
        if image.hasalpha():
            image = image.flatten(background=[255, 255, 255])
        if mime == "image/jpeg":
            content = image.jpegsave_buffer(strip=True, Q=92)
        else:
            content = image.pngsave_buffer(strip=True)
        if len(content) > MAX:
            raise ValueError("Rendered document exceeds the upload limit")
        return content, mime
    except (subprocess.SubprocessError, OSError, pyvips.Error) as exc:
        raise ValueError("Cannot render this document safely") from exc


class LocalDocuments:
    def __init__(self, folder: Path):
        self.folder = folder

    def key(self, identifier: str):
        if not re.fullmatch("[0-9a-f]{32}", identifier):
            raise ValueError("Invalid object identifier")
        return self.folder / identifier

    def save(self, identifier: str, content: bytes, db: Session):
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        target = self.key(identifier)
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        db.info.setdefault("uncommitted_uploads", []).append(target)
        with os.fdopen(descriptor, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())

    def read(self, row):
        with os.fdopen(os.open(self.key(row.id), os.O_RDONLY | os.O_NOFOLLOW), "rb") as source:
            raw = source.read(MAX + 1)
        if len(raw) > MAX or hashlib.sha256(raw).hexdigest() != (
            row.storage_digest or row.checksum
        ):
            raise ValueError("File integrity check failed")
        return raw

    def remove(self, identifier):
        self.key(identifier).unlink(missing_ok=True)


def store():
    from .main import FILES

    return LocalDocuments(FILES)


def available(db, account, identifier, *, locked=False):
    query = select(m.Document).where(m.Document.id == identifier, m.Document.user_id == account.id)
    doc = db.scalar(query.with_for_update() if locked else query)
    if not doc or doc.state in ("delete_pending", "deleted"):
        fail("Document not found", 404)
    return doc


class RetryScan(Input):
    attempts: int = Field(ge=1, le=3, strict=True)


@router.post("/{document_id}/retry", status_code=202)
def retry_scan(
    document_id: str, data: RetryScan, account=Depends(user), db: Session = Depends(database)
):
    """Accept a retry once for each observed failure. Never trust new bytes from this route."""
    doc = available(db, account, document_id, locked=True)
    attempts = doc.result.get("attempts", 1)
    if data.attempts != attempts:
        fail("Scan changed. Refresh to see the latest result.", 409)
    if doc.state == "pending" and doc.result.get("retry"):
        return {"state": "pending", "attempts": attempts}
    if doc.state != "failed" or attempts >= 3 or not doc.storage_digest:
        fail("Upload a clearer document or enter its details manually.", 409)
    try:
        raw = store().read(doc)
    except (OSError, ValueError):
        fail("Stored scan is unavailable. Upload a new document.", 409)
    if not inspect_upload(raw) or raw.startswith(b"%PDF-"):
        fail("Only verified, sanitized images can be reprocessed", 409)
    doc.state = "pending"
    doc.next_retry_at = None
    doc.result = {"attempts": attempts, "retry": True}
    record(db, account, "document.retry", doc.id)
    return {"state": "pending", "attempts": attempts}


@router.get("/{document_id}/extraction")
def extraction(
    document_id: str, account=Depends(user), db: Session = Depends(database)
) -> ReceiptEvidence:
    doc = available(db, account, document_id)
    if doc.state not in ("review_required", "imported") or "evidence" not in doc.result:
        fail("Structured evidence unavailable for this scan", 409)
    record(db, account, "document.extraction_viewed", doc.id)
    return ReceiptEvidence.model_validate(doc.result["evidence"])


class Preview(Input):
    ticket: str = Field(min_length=16, max_length=1024)


def binding(row):
    return json.dumps([row.user_id, row.id, row.storage_digest or row.checksum]).encode()


@router.post("/{document_id}/access")
def access(document_id: str, account=Depends(user), db: Session = Depends(database)):
    doc = available(db, account, document_id)
    if doc.state not in ("review_required", "imported"):
        fail("Wait for a completed review scan", 409)
    record(db, account, "document.preview_requested", doc.id)
    return {
        "ticket": tickets.encrypt_at_time(binding(doc), int(time.time())).decode(),
        "valid_seconds": PREVIEW_TTL,
    }


@router.post("/{document_id}/preview")
def preview(
    document_id: str, data: Preview, account=Depends(user), db: Session = Depends(database)
):
    doc = available(db, account, document_id, locked=True)
    try:
        actual = tickets.decrypt_at_time(data.ticket.encode(), PREVIEW_TTL, int(time.time()))
    except InvalidToken:
        fail("Request a fresh preview", 403)
    if actual != binding(doc) or doc.state not in ("review_required", "imported"):
        fail("Request a fresh preview", 403)
    try:
        raw = store().read(doc)
        # Sanitize legacy images on read. Never return the original upload.
        if not doc.storage_digest:
            raw, _ = sanitize(raw, doc.mime)
    except (OSError, ValueError):
        fail("Preview unavailable", 409)
    record(db, account, "document.previewed", doc.id)
    media = "image/jpeg" if raw.startswith(b"\xff\xd8") else "image/png"
    return Response(
        raw,
        media_type=media,
        headers={
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Content-Disposition": "inline",
        },
    )


@router.delete("/{document_id}", status_code=202)
def remove(document_id: str, account=Depends(user), db: Session = Depends(database)):
    doc = db.scalar(
        select(m.Document)
        .where(m.Document.id == document_id, m.Document.user_id == account.id)
        .with_for_update()
    )
    if not doc:
        fail("Document not found", 404)
    if doc.state not in ("delete_pending", "deleted"):
        doc.state = "delete_pending"
        doc.result = {}
        doc.storage_digest = None
        doc.checksum = ""
        doc.size_bytes = None
        for row in db.scalars(select(m.WalletProfile).where(m.WalletProfile.user_id == account.id)):
            if doc.id in row.proofs:
                row.proofs = [i for i in row.proofs if i != doc.id]
                row.revision += 1
        for entry in db.scalars(
            select(m.CareRecord).where(
                m.CareRecord.user_id == account.id, m.CareRecord.kind == "warranty"
            )
        ):
            if entry.details.get("proof_id") == doc.id:
                entry.details = {**entry.details, "proof_id": None, "confidence": "reported"}
                entry.revision += 1
        record(db, account, "document.deletion_requested", doc.id)
    return {"state": doc.state}


def purge(db: Session, storage: LocalDocuments):
    """Deletion is repeatable after a crash between unlink and database commit."""
    bind_scope(db, "task", "purge")
    rows = list(
        db.scalars(
            select(m.Document)
            .where(m.Document.state == "delete_pending")
            .order_by(m.Document.created_at)
            .limit(25)
            .with_for_update(skip_locked=True)
        )
    )
    if rows:
        bind_scope(db, "document_batch", ",".join(row.id for row in rows))
    count = 0
    for row in rows:
        try:
            storage.remove(row.id)
        except OSError:
            logging.getLogger(__name__).warning("Private file removal will be retried")
        else:
            row.state = "deleted"
            count += 1
    if rows:
        db.flush()
        bind_scope(db, "document_batch", "")
    return count


@asynccontextmanager
async def lifecycle(app):
    if database in app.dependency_overrides:
        yield
        return
    stop = Event()

    def clean():
        from sqlalchemy.exc import SQLAlchemyError

        while not stop.wait(15):
            try:
                with m.Session.begin() as db:
                    purge(db, store())
            except SQLAlchemyError:
                logging.getLogger(__name__).warning("File cleanup unavailable. Retrying.")

    task = Thread(target=clean, daemon=True, name="document-cleanup")
    task.start()
    try:
        yield
    finally:
        stop.set()
        task.join(timeout=3)
