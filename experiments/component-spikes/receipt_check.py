"""Read a real receipt QR and PDF back from a disposable, synthetic sale on Linux."""

import os
import subprocess
from tempfile import TemporaryDirectory

from cffi import FFI


def read_qr(raw):
    from grove.media import decode

    image, mime = decode(raw)
    assert mime == "image/png"
    gray = image.colourspace("b-w")[0].cast("uchar").copy_memory()
    pixels = gray.write_to_memory()
    ffi = FFI()
    ffi.cdef("""
        void *zbar_image_scanner_create(void);
        void zbar_image_scanner_destroy(void *);
        void *zbar_image_create(void);
        void zbar_image_destroy(void *);
        void zbar_image_set_format(void *, unsigned long);
        void zbar_image_set_size(void *, unsigned, unsigned);
        void zbar_image_set_data(void *, const void *, unsigned long, void (*)(void *));
        int zbar_scan_image(void *, void *);
        const void *zbar_image_first_symbol(const void *);
        const char *zbar_symbol_get_data(const void *);
    """)
    zbar = ffi.dlopen("libzbar.so.0")
    scanner = zbar.zbar_image_scanner_create()
    frame = zbar.zbar_image_create()
    try:
        zbar.zbar_image_set_format(frame, int.from_bytes(b"Y800", "little"))
        zbar.zbar_image_set_size(frame, gray.width, gray.height)
        zbar.zbar_image_set_data(frame, ffi.from_buffer(pixels), len(pixels), ffi.NULL)
        assert zbar.zbar_scan_image(scanner, frame) == 1
        symbol = zbar.zbar_image_first_symbol(frame)
        assert symbol != ffi.NULL
        return ffi.string(zbar.zbar_symbol_get_data(symbol)).decode()
    finally:
        zbar.zbar_image_destroy(frame)
        zbar.zbar_image_scanner_destroy(scanner)


def check():
    from alembic import command
    from alembic.config import Config
    from conftest import register
    from fastapi.testclient import TestClient
    from grove import db
    from grove.main import app
    from test_workflows import checkout

    command.upgrade(Config("alembic.ini"), "head")
    with TestClient(app) as client:
        headers = register(client)
        store = client.get("/api/v1/stores", headers=headers).json()[0]["id"]
        product = client.post(
            "/api/v1/products",
            headers=headers,
            json={"sku": "TEA", "name": "Tea", "price_minor": 10001, "tax_bps": 1800},
        ).json()["id"]
        assert (
            client.post(
                "/api/v1/inventory/adjust",
                headers=headers,
                json={
                    "store_id": store,
                    "product_id": product,
                    "quantity": "1",
                    "reason": "Opening",
                },
            ).status_code
            == 201
        )
        request = {"store_id": store, "lines": [{"product_id": product, "quantity": "1"}]}
        invoice = checkout(client, headers, request)
        token = invoice["receipt_token"]
        path = "/api/v1/receipts/" + token
        qr = client.get(path + "/qr").content
        if read_qr(qr) != "http://localhost:3000/r/" + token:
            raise ValueError("The decoded QR did not match the issued receipt.")
        pdf = client.get(path + "/pdf").content
        printed = subprocess.run(
            ["pdftotext", "-", "-"], input=pdf, capture_output=True, check=True, timeout=15
        ).stdout.decode()
        for value in [
            invoice["number"],
            invoice["snapshot"]["issued_on"],
            "Test shop",
            "1 x Tea",
            "Tax INR 18.00",
            "Total INR 118.01",
        ]:
            assert value in printed, value
        assert token not in printed
        assert checkout(client, headers, request)["replayed"]
        with db.Session.begin() as session:
            session.get(db.Invoice, invoice["id"]).receipt_expires = 1
        for suffix in ["", "/pdf", "/qr"]:
            assert client.get(path + suffix).status_code == 404
        assert (
            client.post("/api/v1/wallet/claim", headers=headers, json={"token": token}).status_code
            == 404
        )
        renewed = client.post(
            "/api/v1/invoices/" + invoice["id"] + "/receipt-link", headers=headers
        ).json()
        assert client.get(path).status_code == 404
        latest = client.get("/api/v1/receipts/" + renewed["receipt_token"]).json()
        assert latest["snapshot"] == invoice["snapshot"]
    print(
        "Decoded the issued QR, checked PDF text, rejected four expired operations and preserved the renewed invoice."
    )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        os.environ.update(
            DATABASE_URL=f"sqlite:///{tmp}/receipt.db",
            DOCUMENT_DIR=tmp,
            PUBLIC_WEB_URL="http://localhost:3000",
        )
        check()
