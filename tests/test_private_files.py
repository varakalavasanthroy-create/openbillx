import hashlib
import io

import cairocffi as cairo
import pyvips
from conftest import register
from grove import db as m
from grove import main, ocr
from grove import private_files as assets
from sqlalchemy import select
from test_wallet_care import exercise

DOCS = "/api/v1/documents"


def pdf(pages):
    stream = io.BytesIO()
    s = cairo.PDFSurface(stream, 400, 175)
    c = cairo.Context(s)
    for _ in range(pages):
        c.set_font_size(28)
        c.move_to(35, 75)
        c.show_text("TOTAL INR 119.00")
        c.show_page()
    s.finish()
    return stream.getvalue()


def send(client, auth, raw, mime="image/png"):
    return client.post(DOCS, headers=auth, files={"file": ("input", raw, mime)})


def test_single_page_pdf_raster_and_expiring_owner_preview(client, monkeypatch):
    owner = register(client, "owner-file@example.test", None)
    other = register(client, "outsider@example.test", None)
    raw = pdf(1)
    assert send(client, owner, pdf(2), "application/pdf").status_code == 400
    assert send(client, owner, raw, "image/png").status_code == 400
    assert send(client, owner, raw + b"garbage", "application/pdf").status_code == 400
    result = send(client, owner, raw, "application/pdf")
    assert result.status_code == 201, result.text
    data = result.json()
    root = DOCS + "/" + data["id"]
    assert data["checksum"] == hashlib.sha256(raw).hexdigest()
    with monkeypatch.context() as repeated:

        def unavailable(*args):
            raise AssertionError("Duplicate opened the PDF renderer")

        repeated.setattr(assets, "sanitize", unavailable)
        duplicate = send(client, owner, raw, "application/pdf")
        assert duplicate.status_code == 201, duplicate.text
        assert duplicate.json()["id"] == data["id"]
        assert send(client, owner, raw, "image/jpeg").status_code == 400
        main.app.dependency_overrides[assets.inspection] = lambda: lambda data: False
        try:
            assert send(client, owner, raw, "application/pdf").status_code == 400
        finally:
            del main.app.dependency_overrides[assets.inspection]
        assert "document.duplicate_viewed" in exercise(
            lambda db: list(db.scalars(select(m.PrivateAction.action)))
        )
    assert client.post(root + "/access", headers=owner).status_code == 409
    stored = (main.FILES / data["id"]).read_bytes()
    assert stored[:4] == b"\x89PNG" and data["size_bytes"] == len(stored)
    assert data["storage_digest"] == hashlib.sha256(stored).hexdigest()

    def ready(db):
        row = db.get(m.Document, data["id"])
        row.result = ocr.extract(stored)
        row.state = "review_required"
        return row.result["suggested_total_minor"]

    assert exercise(ready) == 11900
    assert client.get(root + "/extraction", headers=other).status_code == 404
    evidence = client.get(root + "/extraction", headers=owner).json()
    total = evidence["total_minor"]
    assert total["value"] == 11900 and total["box"]["width"] > 0
    assert 0 <= total["confidence"] <= 100 and evidence["requires_review"]
    wallet = {
        "merchant": "Shop",
        "purchased_on": "2026-01-01",
        "amount_minor": 11800,
        "confirmed": False,
    }
    assert client.post(root + "/review", headers=owner, json=wallet).status_code == 422
    review = client.post(root + "/review", headers=owner, json={**wallet, "confirmed": True})
    assert review.status_code == 200
    record = client.get(root, headers=owner).json()["result"]
    assert "amount_minor" in record["confirmation"]["changed_or_entered"]
    assert record["confirmation"]["receipt_id"] == review.json()["id"]
    assert record["evidence"] == evidence
    assert exercise(lambda db: db.scalar(select(m.Invoice.id))) is None
    assert client.post(root + "/access", headers=other).status_code == 404
    key = client.post(root + "/access", headers=owner).json()
    ticket = {"ticket": key["ticket"]}
    assert client.post(root + "/preview", headers=other, json=ticket).status_code == 404
    assert (
        client.post(root + "/preview", headers=owner, json={"ticket": "x" * 80}).status_code == 403
    )
    view = client.post(root + "/preview", headers=owner, json=ticket)
    assert view.status_code == 200 and view.content == stored
    assert (
        view.headers["content-type"] == "image/png" and view.headers["cache-control"] == "no-store"
    )
    assert "document.previewed" in exercise(
        lambda db: list(db.scalars(select(m.PrivateAction.action)))
    )
    now = assets.time.time()
    monkeypatch.setattr(assets.time, "time", lambda: now + 61)
    assert client.post(root + "/preview", headers=owner, json=ticket).status_code == 403


def test_attachment_cleanup_is_restartable_and_retracts_access(client, monkeypatch):
    owner = register(client, "owner-proof@example.test", None)
    peer = register(client, "other-proof@example.test", None)
    image = pyvips.Image.black(16, 16)
    raw = image.jpegsave_buffer(Q=90)
    main.app.dependency_overrides[assets.inspection] = lambda: lambda data: False
    try:
        assert send(client, owner, raw, "image/jpeg").status_code == 400
        assert not main.FILES.exists()
    finally:
        del main.app.dependency_overrides[assets.inspection]
    res = send(client, owner, raw, "image/jpeg")
    assert res.status_code == 201, res.text
    did = res.json()["id"]
    root = DOCS + "/" + did
    path = main.FILES / did
    assert not (path.stat().st_mode & 0o077)
    fresh = pyvips.Image.jpegload_buffer(path.read_bytes())
    assert not fresh.get_typeof("exif-data")

    def mark(db):
        row = db.get(m.Document, did)
        row.state = "review_required"
        row.result = {"text": "private upload"}

    exercise(mark)
    access = client.post(root + "/access", headers=owner).json()
    wallet = {
        "merchant": "Demo store",
        "purchased_on": "2026-01-01",
        "amount_minor": 999,
        "confirmed": True,
    }
    purchase = client.post(root + "/review", headers=owner, json=wallet)
    assert purchase.status_code == 200, purchase.text
    personal = "/api/v1/wallet/" + purchase.json()["id"] + "/personal"
    assert client.get(personal, headers=owner).json()["proofs"] == [did]
    assert client.delete(root, headers=peer).status_code == 404
    assert client.delete(root, headers=owner).status_code == 202
    assert (
        client.post(root + "/preview", headers=owner, json={"ticket": access["ticket"]}).status_code
        == 404
    )
    assert client.get(root, headers=owner).status_code == 404
    assert client.get(DOCS, headers=owner).json() == []
    assert client.get(personal, headers=owner).json()["proofs"] == []
    assert "private upload" not in client.get("/api/v1/account/export", headers=owner).text
    storage = assets.store()
    with monkeypatch.context() as patched:

        def offline(_):
            raise OSError("disk temporarily unavailable")

        patched.setattr(storage, "remove", offline)
        assert exercise(lambda db: assets.purge(db, storage)) == 0
    assert path.exists()
    assert exercise(lambda db: assets.purge(db, storage)) == 1
    assert exercise(lambda db: assets.purge(db, storage)) == 0
    assert not path.exists()
    assert client.delete(root, headers=owner).json()["state"] == "deleted"
    assert send(client, owner, raw, "image/jpeg").json()["id"] != did
