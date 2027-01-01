"""Bounded local Tesseract extraction. All results require human review."""

import json
import logging
import os
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import OperationalError

from .access import bind_scope
from .db import Document, Session
from .extraction import fields as fields
from .extraction import parse_tsv
from .media import prepare_ocr


class OcrEngine(Protocol):
    def extract(self, raw: bytes) -> dict: ...


class LocalTesseractEngine:
    def extract(self, raw: bytes) -> dict:
        languages = os.getenv("OCR_LANGUAGES", "eng+tel+hin").split("+")
        if not 1 <= len(languages) <= 4 or not set(languages) <= {"eng", "hin", "tel", "tam"}:
            raise ValueError("Unsupported OCR languages")
        return _tesseract(raw, "+".join(languages))


class VlmStructuredEngine:
    """The caller supplies the inference function and explicit per-document consent."""

    def __init__(self, infer: Callable[[bytes], str]):
        self.infer = infer

    def extract(self, raw: bytes, *, consent: bool = False) -> dict:
        if os.getenv("OCR_VLM_ENABLED") != "true" or consent is not True:
            raise PermissionError("Structured inference is disabled for this document")
        response = self.infer(raw)
        if not isinstance(response, str) or len(response) > 30000:
            raise ValueError("Invalid structured response size")
        try:
            data = json.loads(response)
        except RecursionError as exc:
            raise ValueError("Invalid structured response") from exc
        labels = {
            "text": "",
            "merchant": "Merchant",
            "invoice_number": "Invoice No",
            "gstin": "GSTIN",
            "date": "Date",
            "serial": "Serial No",
            "imei": "IMEI",
            "warranty": "Warranty",
            "total": "Grand Total",
            "subtotal": "Subtotal",
            "cgst": "CGST",
            "sgst": "SGST",
            "igst": "IGST",
        }
        if not isinstance(data, dict) or not data or data.keys() - labels.keys():
            raise ValueError("Unexpected structured fields")
        rows = []
        for key, value in data.items():
            if not isinstance(value, str) or (key != "text" and len(value.splitlines()) > 1):
                raise ValueError("Invalid structured field")
            rows.append(f"{labels[key]}: {value}" if key != "text" else value)
        text = "\n".join(rows)
        return {"engine": "structured", "text": text, **fields(text), "review_required": True}


def extract(raw: bytes):
    return LocalTesseractEngine().extract(raw)


def _tesseract(raw: bytes, language: str):
    started = time.monotonic()
    prepared, geometry = prepare_ocr(raw)
    result = subprocess.run(
        [
            shutil.which("tesseract", path="/usr/bin:/usr/local/bin") or "/usr/bin/tesseract",
            "stdin",
            "stdout",
            "-l",
            language,
            "--psm",
            "6",
            "-c",
            "tessedit_create_tsv=1",
        ],
        input=prepared,
        capture_output=True,
        timeout=25,
        check=False,
        env={
            "PATH": "/usr/bin:/usr/local/bin",
            "OMP_THREAD_LIMIT": "1",
            **(
                {"TESSDATA_PREFIX": os.environ["TESSDATA_PREFIX"]}
                if os.getenv("TESSDATA_PREFIX")
                else {}
            ),
        },
    )
    if b"Failed loading language" in result.stderr or b"Error opening data file" in result.stderr:
        if "eng" in language.split("+") and language != "eng":
            return _tesseract(raw, "eng")
        raise ValueError("Requested OCR language pack unavailable")
    result.check_returncode()
    text, regions = parse_tsv(result.stdout)
    return {
        "text": text,
        "preprocessing": geometry,
        **fields(text, regions),
        "review_required": True,
        "engine": "tesseract-" + language,
        "latency_ms": round((time.monotonic() - started) * 1000),
        "limitations": "Printed text suggestions. Confirm the merchant, date, currency and total manually.",
    }


RETRY_DELAYS = (30, 120, 600)


def run_once(engine: OcrEngine | None = None):
    from .care import deliver_due
    from .engagement import process_due

    with Session.begin() as db:
        worked = process_due(db, int(time.time()))

    with Session.begin() as db:
        notified = deliver_due(db, int(time.time()))
    with Session.begin() as db:
        bind_scope(db, "worker", "ocr")
        bind_scope(db, "task", "ocr")
        row = db.scalar(
            select(Document)
            .where(
                or_(
                    Document.state == "pending",
                    and_(
                        Document.state == "failed",
                        Document.attempts < len(RETRY_DELAYS),
                        Document.next_retry_at <= int(time.time()),
                    ),
                )
            )
            .order_by(Document.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if not row:
            return bool(notified or worked)
        bind_scope(db, "document_batch", row.id)
        directory = Path(os.getenv("DOCUMENT_DIR", "./data/documents"))
        attempts = max(row.attempts, row.result.get("attempts", 0)) + 1
        row.attempts = attempts
        row.next_retry_at = None
        try:
            from .private_files import LocalDocuments

            raw = LocalDocuments(directory).read(row)
            result = engine.extract(raw) if engine is not None else extract(raw)
            row.result = {**result, "attempts": attempts, "review_required": True}
            row.state = "review_required"
        except (OSError, subprocess.SubprocessError, ValueError):
            terminal = attempts >= len(RETRY_DELAYS)
            row.state = "dead_letter" if terminal else "failed"
            # Last interval is an operator cooldown. The worker never makes a fourth attempt.
            row.next_retry_at = (
                int(time.time()) + RETRY_DELAYS[min(attempts, len(RETRY_DELAYS)) - 1]
            )
            row.result = {
                "attempts": attempts,
                "error": "Review required. Upload a clearer image or enter the receipt manually."
                if terminal
                else "OCR failed. An automatic retry is scheduled.",
            }
        return True


def work(poll=run_once, sleep=time.sleep, stopping=None):
    """Finish an active transaction on shutdown without picking up another job."""
    delay = 1
    while stopping is None or not stopping():
        try:
            busy = poll()
            if heartbeat := os.getenv("WORKER_HEARTBEAT"):
                Path(heartbeat).touch()
        except OperationalError:
            logging.getLogger(__name__).warning(
                "Database unavailable. Retrying in %d seconds", delay
            )
            sleep(delay)
            delay = min(30, delay * 2)
        else:
            delay = 1
            if not busy:
                sleep(2)


if __name__ == "__main__":
    import argparse

    if os.getenv("APP_ENV") == "production":
        from .access import guard_runtime
        from .db import engine

        guard_runtime(engine)

    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.once:
        run_once()
    else:
        import signal
        from threading import Event

        shutdown = Event()
        signal.signal(signal.SIGTERM, lambda *_: shutdown.set())
        signal.signal(signal.SIGINT, lambda *_: shutdown.set())
        work(sleep=shutdown.wait, stopping=shutdown.is_set)
