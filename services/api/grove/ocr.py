"""Bounded local Tesseract extraction. All results require human review."""

import logging
import os
import shutil
import subprocess
import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from .access import bind_scope
from .db import Document, Session
from .extraction import fields as fields
from .extraction import parse_tsv
from .media import prepare_ocr


def extract(raw: bytes):
    started = time.monotonic()
    languages = os.getenv("OCR_LANGUAGES", "eng").split("+")
    if not 1 <= len(languages) <= 4 or not set(languages) <= {"eng", "hin", "tel", "tam"}:
        raise ValueError("Unsupported OCR languages")
    language = "+".join(languages)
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
        check=True,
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
        raise ValueError("Requested OCR language pack unavailable")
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


def run_once():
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
            .where(Document.state == "pending")
            .order_by(Document.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if not row:
            return bool(notified or worked)
        bind_scope(db, "document_batch", row.id)
        directory = Path(os.getenv("DOCUMENT_DIR", "./data/documents"))
        attempts = row.result.get("attempts", 0) + 1
        try:
            from .private_files import LocalDocuments

            raw = LocalDocuments(directory).read(row)
            row.result = {**extract(raw), "attempts": attempts}
            row.state = "review_required"
        except (OSError, subprocess.SubprocessError, ValueError):
            row.state = "failed"
            row.result = {
                "attempts": attempts,
                "error": "OCR failed. Retry with a clear image or enter the receipt manually.",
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
