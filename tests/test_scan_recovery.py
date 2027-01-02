"""Exercise local receipt preprocessing and retry without a third-party OCR provider."""

import io
import subprocess
from contextlib import contextmanager

import cairocffi as cairo
import pyvips
from conftest import register
from grove import db as m
from grove import main, ocr
from grove.auth import database
from sqlalchemy.orm import sessionmaker
from test_identity_scope import scoped as scoped
from test_private_files import DOCS, pdf, send


def test_tilted_print_is_deskewed_and_still_requires_review():
    page = cairo.ImageSurface(cairo.FORMAT_RGB24, 1250, 850)
    ctx = cairo.Context(page)
    ctx.set_source_rgb(1, 1, 1)
    ctx.paint()
    ctx.set_source_rgb(0, 0, 0)
    ctx.select_font_face("DejaVu Sans")
    ctx.set_font_size(39)
    for i, words in enumerate(
        [
            "EXAMPLE MARKET",
            "Printed sales receipt",
            "Rice 2 x 100.00",
            "Tea 1 x 23.00",
            "TOTAL INR 223.00",
        ]
    ):
        ctx.move_to(100, 130 + 100 * i)
        ctx.show_text(words)
    stream = io.BytesIO()
    page.write_to_png(stream)
    tilted = pyvips.Image.pngload_buffer(stream.getvalue()).rotate(3, background=[255] * 3)
    result = ocr.extract(tilted.pngsave_buffer())
    prep = result["preprocessing"]
    assert -4 <= prep["correction_degrees"] <= -2
    assert prep["crop_left"] > 0 and prep["width"] < tilted.width
    assert prep["coordinates"] == "processed_pixels"
    assert result["suggested_total_minor"] == 22300 and result["review_required"]


def worker(monkeypatch):
    with contextmanager(main.app.dependency_overrides[database])() as db:
        monkeypatch.setattr(ocr, "Session", sessionmaker(db.get_bind()))
    monkeypatch.setenv("DOCUMENT_DIR", str(main.FILES))


def timeout(raw):
    raise subprocess.TimeoutExpired("tesseract", 25)


def test_failed_raster_retry_is_owned_integrity_checked_and_bounded(client, monkeypatch):
    h = register(client, business=None)
    other = register(client, "other-scan@example.test", None)
    worker(monkeypatch)
    doc = send(client, h, pdf(1), "application/pdf").json()
    route = DOCS + "/" + doc["id"]
    storage = main.FILES / doc["id"]
    content = storage.read_bytes()
    assert content.startswith(b"\x89PNG")

    def retry(n=1, headers=h):
        return client.post(route + "/retry", headers=headers, json={"attempts": n})

    assert retry().status_code == 409
    monkeypatch.setattr(ocr, "extract", timeout)
    assert ocr.run_once()
    assert retry(headers=other).status_code == 404
    storage.write_bytes(content + b"corrupt")
    assert retry().status_code == 409
    storage.write_bytes(content)
    assert retry().status_code == 202
    assert retry().status_code == 202
    assert ocr.run_once()
    assert retry().status_code == 409
    assert retry(2).status_code == 202
    assert ocr.run_once()
    assert retry(3).status_code == 409
    assert client.get(route, headers=h).json()["result"]["attempts"] == 3
    assert client.delete(route, headers=h).status_code == 202
    assert retry(3).status_code == 404


def test_retry_returns_to_review_without_creating_a_receipt(client, monkeypatch):
    h = register(client, business=None)
    worker(monkeypatch)
    doc = send(client, h, pdf(1), "application/pdf").json()
    path = DOCS + "/" + doc["id"]
    with monkeypatch.context() as temporary:
        temporary.setattr(ocr, "extract", timeout)
        assert ocr.run_once()
    assert client.post(path + "/retry", headers=h, json={"attempts": 1}).status_code == 202
    assert ocr.run_once()
    result = client.get(path, headers=h).json()
    assert result["state"] == "review_required"
    assert result["result"]["suggested_total_minor"] == 11900
    assert result["result"]["attempts"] == 2
    assert client.get("/api/v1/wallet", headers=h).json() == []
    assert client.post(path + "/retry", headers=h, json={"attempts": 2}).status_code == 409


def test_only_owner_can_requeue_under_postgres_policies(client, scoped):
    h = register(client, business=None)
    other = register(client, "unlinked@example.test", None)
    doc = send(client, h, pdf(1), "application/pdf").json()
    path = DOCS + "/" + doc["id"] + "/retry"
    owner, _ = scoped
    with owner() as db:
        record = db.get(m.Document, doc["id"])
        record.state = "failed"
        record.result = {"attempts": 1}
    for auth, status in [(other, 404), (h, 202), (h, 202)]:
        assert client.post(path, headers=auth, json={"attempts": 1}).status_code == status


def test_automatic_retries_are_durable_and_terminal(client, monkeypatch):
    import time
    from types import SimpleNamespace

    auth = register(client, business=None)
    worker(monkeypatch)
    doc = send(client, auth, pdf(1), "application/pdf").json()
    route = DOCS + "/" + doc["id"]
    now = int(time.time())
    monkeypatch.setattr(ocr, "time", SimpleNamespace(time=lambda: now))
    monkeypatch.setattr(ocr, "extract", timeout)
    for index, delay in enumerate((30, 120, 600), start=1):
        assert ocr.run_once()
        status = client.get(route, headers=auth).json()
        assert status["attempts"] == index
        assert status["next_retry_at"] == now + delay
        assert status["state"] == ("dead_letter" if index == 3 else "failed")
        now += delay - 1
        ocr.run_once()
        assert client.get(route, headers=auth).json()["attempts"] == index
        now += 1
    now += 86400
    ocr.run_once()
    assert client.get(route, headers=auth).json()["attempts"] == 3
    assert client.get("/api/v1/wallet", headers=auth).json() == []
