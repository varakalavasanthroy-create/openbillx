"""Bounded local Tesseract extraction. All results require human review."""

import io
import re
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageOps
from sqlalchemy import select

from .db import Document, Session
from .domain import minor


def extract(raw: bytes):
    started = time.monotonic()
    with Image.open(io.BytesIO(raw)) as image:
        if image.width * image.height > 16000000:
            raise ValueError("Image too large")
        safe = ImageOps.autocontrast(ImageOps.exif_transpose(image).convert("L"))
        with tempfile.TemporaryDirectory(prefix="grove-ocr-") as directory:
            path = Path(directory) / "input.png"
            safe.save(path)
            result = subprocess.run(
                ["tesseract", str(path), "stdout", "-l", "eng", "--psm", "6"],
                capture_output=True,
                timeout=25,
                check=True,
                env={"PATH": "/usr/bin:/usr/local/bin", "OMP_THREAD_LIMIT": "1"},
            )
    text = result.stdout.decode("utf-8", errors="replace")[:30000]
    matches = re.findall(
        r"(?:grand\s+total|total|amount)\s*[:=]?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+\.\d{2})",
        text,
        re.IGNORECASE,
    )
    suggestion = (
        minor(__import__("decimal").Decimal(matches[-1].replace(",", "")) * 100)
        if matches
        else None
    )
    return {
        "text": text,
        "suggested_total_minor": suggestion,
        "review_required": True,
        "engine": "tesseract-eng",
        "latency_ms": round((time.monotonic() - started) * 1000),
        "limitations": "English printed text baseline. Merchant, date and items require manual entry.",
    }


def run_once():
    with Session.begin() as db:
        row = db.scalar(
            select(Document)
            .where(Document.state == "pending")
            .order_by(Document.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if not row:
            return False
        directory = Path(__import__("os").getenv("DOCUMENT_DIR", "./data/documents"))
        try:
            row.result = extract((directory / row.id).read_bytes())
            row.state = "review_required"
        except (OSError, subprocess.SubprocessError, ValueError):
            row.state = "failed"
            row.result = {
                "error": "OCR failed. Retry with a clear image or enter the receipt manually."
            }
        return True


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.once:
        run_once()
    else:
        while True:
            if not run_once():
                time.sleep(2)
