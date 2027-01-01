import json
import re
import shutil
import subprocess
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from conftest import register
from grove import messaging
from grove.domain import calculate
from grove.receipt_pdf import pdf_bytes
from grove.warranty import add_months, valid_imei
from test_workflows import checkout


def test_half_up_tax_cess_and_reverse_charge():
    product = SimpleNamespace(
        id="sku", sku="phone", name="Phone", unit="piece", hsn="8517",
        price_minor=12000, tax_inclusive=True, tax_bps=1800, cess_bps=200, reverse_charge=False,
    )
    cart = [(product, Decimal(1), 0)]
    local = calculate(cart)["lines"][0]
    assert (local["taxable_minor"], local["cgst_minor"], local["sgst_minor"]) == (10000, 900, 900)
    assert (local["cess_minor"], local["tax_minor"], local["total_minor"]) == (200, 2000, 12000)
    interstate = calculate(cart, True)["lines"][0]
    assert interstate["igst_minor"] == 1800
    assert interstate["cgst_minor"] == interstate["sgst_minor"] == 0
    product.reverse_charge = True
    reverse = calculate(cart)["lines"][0]
    assert reverse["total_minor"] == reverse["taxable_minor"] == 10000
    assert reverse["tax_minor"] == reverse["cess_minor"] == 0
    assert reverse["buyer_tax_minor"] == 2000
    product.reverse_charge = product.tax_inclusive = False
    product.price_minor = 25
    rounded = calculate(cart)["lines"][0]
    assert (rounded["taxable_minor"], rounded["tax_minor"], rounded["total_minor"]) == (25, 6, 31)


def test_device_identity_and_end_of_month():
    assert valid_imei("490154203237518")
    for number in ("490154203237519", "000000000000000", "ABC", "１２３４５６７８９０１２３４５"):
        assert not valid_imei(number)
    assert add_months(date(2024, 2, 29), 12) == date(2025, 2, 28)


def test_warranty_claim_receipt_and_device_replay(client, shop):
    headers, _, _, sale = shop
    line = sale["lines"][0]
    line.update(serial_numbers=["TEL/234"], imei_numbers=["490154203237518"], warranty_months=12)
    result = checkout(client, headers, sale)
    assert checkout(client, headers, sale)["replayed"] is True
    token = result["receipt_token"]
    assert parse_qs(urlsplit(result["whatsapp_link"]).query)["text"][0].endswith("/r/" + token)
    assert result["snapshot"]["lines"][0]["serial_numbers"] == ["TEL/234"]
    line["warranty_months"] = 24
    assert client.post(
        "/api/v1/pos/checkout",
        json=sale,
        headers={**headers, "Idempotency-Key": "sale-test-0001"},
    ).status_code == 409
    line["imei_numbers"] = ["490154203237519"]
    assert client.post("/api/v1/pos/preview", headers=headers, json=sale).status_code == 422

    path = "/api/v1/receipts/" + token + "/pdf"
    for paper, width in [("58mm", 58), ("80mm", 80), ("a4", 210)]:
        pdf = client.get(path, params={"format": paper})
        assert pdf.headers["content-type"] == "application/pdf"
        assert pdf.content.startswith(b"%PDF")
        if inspector := shutil.which("pdfinfo"):
            info = subprocess.run([inspector, "-"], input=pdf.content, capture_output=True,
                                  timeout=10, check=True).stdout
            box = re.search(rb"Page size:\s*([0-9.]+) x ([0-9.]+) pts", info)
            assert box and abs(float(box[1]) - width * 72 / 25.4) < 0.02, info
            assert float(box[2]) > 100
        if tool := shutil.which("pdftotext"):
            raw = subprocess.run([tool, "-", "-"], input=pdf.content, capture_output=True,
                                 timeout=10, check=True).stdout.decode()
            assert all(term in raw for term in ("TEL/234", "GSTIN", "HSN/SAC", "CGST", "Total INR"))
    assert client.get(path, params={"format": "unbounded"}).status_code == 422
    guest = register(client, "warranty@example.test", None)
    claimed = client.post("/api/v1/wallet/claim", headers=guest, json={"token": token})
    assert claimed.status_code == 201
    receipt = claimed.json()
    assert receipt["warranty_items"][0]["imei_numbers"] == ["490154203237518"]
    assert receipt["warranty_until"] == add_months(date.fromisoformat(receipt["purchased_on"]), 12).isoformat()


def test_cess_quote_conflict_and_ledger(client, shop):
    headers, store, _, _ = shop
    product = client.post("/api/v1/products", headers=headers, json={
        "sku": "PHONE", "name": "Phone", "price_minor": 12000, "hsn": "8517",
        "tax_inclusive": True, "tax_bps": 1800, "cess_bps": 200,
    }).json()
    line = {"product_id": product["id"], "quantity": "1"}
    assert client.post("/api/v1/inventory/adjust", headers=headers, json={
        **line, "store_id": store["id"], "reason": "Opening stock",
    }).status_code == 201
    sale = {"store_id": store["id"], "lines": [line]}
    line["quote"] = {"tax_bps": 1800, "price_minor": 12000, "tax_inclusive": True}
    assert client.post("/api/v1/pos/preview", headers=headers, json=sale).status_code == 409
    line["quote"]["cess_bps"] = 200
    result = checkout(client, headers, sale)
    assert result["tax_minor"] == 2000 and result["total_minor"] == 12000
    replay = client.get("/api/v1/accounting/trial-balance", headers=headers).json()["accounts"]
    assert sum(row["debit_minor"] - row["credit_minor"] for row in replay) == 0


def test_whatsapp_requires_opt_in_and_does_not_follow_redirects(monkeypatch):
    requests = []

    def send(request):
        requests.append(request)
        if len(requests) > 1:
            return httpx.Response(307, headers={"Location": "https://unrelated.invalid"})
        return httpx.Response(200, json={"messages": [{"id": "accepted"}]})

    adapter = messaging.WhatsAppCloudAdapter(httpx.MockTransport(send))
    phone, token = "+919000000001", "q" * 43
    monkeypatch.setenv("PUBLIC_WEB_URL", "https://bills.example.test")
    assert messaging.click_to_share(token, phone).startswith("https://wa.me/919000000001?text=")
    monkeypatch.delenv("WHATSAPP_ENABLED", raising=False)
    with pytest.raises(PermissionError):
        adapter.send(phone, token, consent=True)
    monkeypatch.setenv("WHATSAPP_ENABLED", "true")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "12345678")
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "synthetic")
    monkeypatch.setenv("WHATSAPP_GRAPH_VERSION", "v25.0")
    monkeypatch.setenv("WHATSAPP_UTILITY_TEMPLATE", "receipt_ready")
    with pytest.raises(PermissionError):
        adapter.send(phone, token, consent=False)
    assert not requests
    assert adapter.send(phone, token, consent=True) == "accepted"
    payload = json.loads(requests[0].content)
    assert payload["to"] == phone[1:]
    assert payload["template"]["components"][0]["parameters"][0]["text"].endswith("/r/" + token)
    with pytest.raises(RuntimeError):
        adapter.send(phone, token, consent=True)
    assert len(requests) == 2


@pytest.mark.parametrize("paper", ["58mm", "80mm", "a4"])
def test_multi_page_receipt_preserves_every_device_and_final_total(paper):
    tool = shutil.which("pdftotext")
    if not tool:
        pytest.skip("Poppler is required to inspect the rendered PDF")
    snapshot = {
        "merchant": "Receipt test",
        "number": "SAMPLE-01",
        "issued_on": "2026-12-31",
        "lines": [
            {
                "quantity": "1",
                "name": "Device",
                "total_minor": 1200,
                "serial_numbers": [f"TEST-{n:03d}"],
                "warranty_months": 12,
                "taxable_minor": 1000,
                "tax_bps": 1800,
                "cgst_minor": 90,
                "sgst_minor": 90,
                "cess_bps": 200,
                "cess_minor": 20,
            }
            for n in range(120)
        ],
        "tax_minor": 24000,
        "total_minor": 144000,
    }
    pdf = pdf_bytes(snapshot, paper, "https://example.test/r/sample")
    text = subprocess.run(
        [tool, "-", "-"], input=pdf, capture_output=True, timeout=10, check=True
    ).stdout.decode()
    pages = text.removesuffix("\f").split("\f")
    assert len(pages) > 1 and all(page.strip() for page in pages)
    assert all("Continued SAMPLE-01" in page for page in pages[1:])
    assert re.findall(r"TEST-\d{3}", text) == [f"TEST-{n:03d}" for n in range(120)]
    assert text.count("Warranty 12 months") == 120
    assert text.count("Total INR 1440.00") == 1
