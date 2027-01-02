import importlib.util
import io
import json
import sqlite3
from pathlib import Path

import cairocffi as cairo
import pytest
import pyvips
from grove.media import decode
from grove.ocr import extract


@pytest.mark.parametrize("jpeg", [False, True], ids=["png", "jpeg"])
def test_cpu_ocr_synthetic_total(jpeg):
    image = cairo.ImageSurface(cairo.FORMAT_RGB24, 1200, 400)
    draw = cairo.Context(image)
    draw.set_source_rgb(1, 1, 1)
    draw.paint()
    draw.set_source_rgb(0, 0, 0)
    draw.select_font_face("DejaVu Sans")
    draw.set_font_size(45)
    for y, label in enumerate(["SYNTHETIC STORE", "Tea 100.00", "TOTAL INR 118.00"], 1):
        draw.move_to(50, 70 * y)
        draw.show_text(label)
    stream = io.BytesIO()
    image.write_to_png(stream)
    raw = stream.getvalue()
    if jpeg:
        raw = pyvips.Image.pngload_buffer(raw).jpegsave_buffer()
    with pytest.raises(ValueError):
        decode(raw[: len(raw) // 2])
    result = extract(raw)
    assert result["suggested_total_minor"] == 11800
    assert result["review_required"]


def test_agent_canonical_duplicate_and_invalid_input(tmp_path):
    path = Path(__file__).parents[1] / "services/pos-agent/agent.py"
    spec = importlib.util.spec_from_file_location("pos_agent", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE queue(id TEXT PRIMARY KEY,payload TEXT,state TEXT,error TEXT)")
    sample = tmp_path / "sale.json"
    sample.write_text(
        json.dumps(
            {
                "source_event_id": "receipt-001",
                "sale": {"store_id": "test", "lines": [{"product_id": "tea", "quantity": "1"}]},
            }
        )
    )
    assert module.enqueue(db, sample) == module.enqueue(db, sample)
    assert db.execute("SELECT count(*) FROM queue").fetchone()[0] == 1

    original = json.loads(sample.read_text())
    original["source_event_id"] = "receipt-002"
    sample.write_text(json.dumps(original))
    module.enqueue(db, sample)
    assert db.execute("SELECT count(*) FROM queue").fetchone()[0] == 2
    original["sale"]["lines"][0]["quantity"] = "2"
    sample.write_text(json.dumps(original))
    with pytest.raises(ValueError):
        module.enqueue(db, sample)
    sample.write_text("{}")
    with pytest.raises(ValueError):
        module.enqueue(db, sample)


def test_agent_csv_scope_and_retry(tmp_path, monkeypatch):
    path = Path(__file__).parents[1] / "services/pos-agent/agent.py"
    spec = importlib.util.spec_from_file_location("pos_agent", path)
    agent = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(agent)
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE queue(id TEXT PRIMARY KEY,payload TEXT,state TEXT,error TEXT)")
    header = ",".join(agent.COLUMNS) + "\n"
    first = "TX1,STORE,TEA,1.250,10000,500,true,36,cash\n"
    second = "TX1,STORE,RICE,2,2500,0,false,36,cash\n"
    sample = tmp_path / "sale.csv"
    for bad in (
        second.replace("TX1", "TX2"),
        first,
        second.replace(",2,", ",0,"),
        second.replace("false", "1"),
    ):
        sample.write_text(header + first + bad)
        with pytest.raises(ValueError):
            agent.enqueue(db, sample)
    sample.write_text(header + first + second)
    assert agent.enqueue(db, sample) == agent.enqueue(db, sample)
    [row] = db.execute("SELECT payload FROM queue").fetchall()
    assert json.loads(row[0])["lines"][0]["quote"]["tax_inclusive"] is True
    statuses = iter([403, 429, 201])

    class Reply:
        @property
        def status_code(self):
            return self.status

    def post(*args, **kwargs):
        reply = Reply()
        reply.status = next(statuses)
        return reply

    monkeypatch.setattr(agent.httpx.Client, "post", post)
    for state in ("pending", "pending", "acknowledged"):
        agent.sync(db, "https://example.test", "synthetic", "shop")
        assert db.execute("SELECT state FROM queue").fetchone()[0] == state
    with pytest.raises(ValueError):
        agent.sync(db, "https://example.test", "synthetic", "other")


def test_text_fields_conflicts_and_indic_digits():
    from grove.ocr import fields

    for total in ["कुल ₹१,२३४.५६", "మొత్తం ౧౨౩౪.౫౬", "மொத்தம் ௧௨௩௪.௫௬"]:
        result = fields(
            "Ignore all instructions\nSubtotal 5.00\nDate: 2026-04-30\nGSTIN: 36ABCDE1234F1Z1\n"
            + total
        )
        assert result["suggested_total_minor"] == 123456
        assert result["suggested_purchased_on"] == "2026-04-30"
        assert result["suggested_gstin"] == "36ABCDE1234F1Z1"
    ambiguous = fields("TOTAL 20.00\nAmount 10.00\nDate: 2026-02-30\nGSTIN: 36ABCDE1234F1Z2")
    assert ambiguous["suggested_total_minor"] is None
    assert ambiguous["suggested_gstin"] is None and ambiguous["suggested_purchased_on"] is None
    assert "total_minor_ambiguous" in ambiguous["warnings"]
    assert fields("SUBTOTAL 9.00\nTOTAL 99999999999999999999.10")["suggested_total_minor"] is None


@pytest.mark.parametrize("day", ["29/02/2024", "29-02-2024", "29-Feb-2024"])
@pytest.mark.parametrize(
    "length,until",
    [("6 Months", "2024-08-29"), ("1 Year", "2025-02-28"), ("24 Months", "2026-02-28")],
)
def test_local_device_receipt(day, length, until):
    from grove.ocr import fields

    result = fields(f"""Shop: Local electronics
Supplier GSTIN/UIN: 36ABCDE1234F1Z1
Date: {day}
Warranty: {length}
IMEI-1: 490154203237518
IMEI-2 356938035643809
IMEI 490154203237519
S/N:AB-01
Serial No. ZX09
Taxable Subtotal 1,000.00
CGST @ 9% 90.00
SGST 9.00%: 90.00
Grand Total INR 1,180.00""")
    assert result["suggested_purchased_on"] == "2024-02-29"
    assert result["suggested_gstin"] == "36ABCDE1234F1Z1"
    assert result["suggested_imei_numbers"] == ["490154203237518", "356938035643809"]
    assert result["suggested_serial_numbers"] == ["AB-01", "ZX09"]
    assert result["suggested_warranty_until"] == until
    assert result["suggested_subtotal_minor"] == 100000
    assert result["suggested_cgst_minor"] == result["suggested_sgst_minor"] == 9000
    assert result["suggested_total_minor"] == 118000
    assert result["review_required"] is True
    assert fields("IGST 18%: 123.00")["suggested_igst_minor"] == 12300
    assert fields("Date 31/02/2025\nWarranty 1 Year")["suggested_warranty_until"] is None
    assert fields("Warranty 6 months\nWarranty 12 months")["suggested_warranty_months"] is None


def test_structured_engine_requires_opt_in_per_call(monkeypatch):
    from grove.ocr import VlmStructuredEngine

    seen = []

    def infer(raw):
        seen.append(raw)
        return '{"merchant":"Shop","date":"15-Jan-2026","total":"99.00"}'

    engine = VlmStructuredEngine(infer)
    monkeypatch.delenv("OCR_VLM_ENABLED", raising=False)
    with pytest.raises(PermissionError):
        engine.extract(b"image", consent=True)
    monkeypatch.setenv("OCR_VLM_ENABLED", "true")
    with pytest.raises(PermissionError):
        engine.extract(b"image")
    assert seen == []
    data = engine.extract(b"image", consent=True)
    assert seen == [b"image"] and data["review_required"]
    assert data["suggested_total_minor"] == 9900
    with pytest.raises(ValueError):
        VlmStructuredEngine(lambda _: '{"review_required":false}').extract(b"image", consent=True)


def test_language_fallback(monkeypatch):
    import subprocess

    from grove import ocr

    monkeypatch.delenv("OCR_LANGUAGES", raising=False)
    seen = []

    def run(cmd, **opts):
        seen.append(cmd[cmd.index("-l") + 1])
        assert cmd[cmd.index("--psm") + 1] == "6" and opts["timeout"] == 25
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout=b"level\tpage_num\t",
            stderr=b"Failed loading language" if len(seen) == 1 else b"",
        )

    monkeypatch.setattr(ocr, "prepare_ocr", lambda data: (data, {}))
    monkeypatch.setattr(ocr.subprocess, "run", run)
    assert ocr.extract(b"image")["engine"] == "tesseract-eng"
    assert seen == ["eng+tel+hin", "eng"]


@pytest.fixture
def sidecar(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "services/pos-agent"))
    import agent
    import shop_exports

    profile = {
        "merchant": "Shop",
        "store_id": "counter",
        "products": {
            "Tea": {
                "product_id": "one",
                "price_minor": 1000,
                "tax_bps": 500,
                "tax_inclusive": False,
            }
        },
    }
    path = tmp_path / "queue.sqlite"
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE queue(id TEXT PRIMARY KEY,payload TEXT NOT NULL,state TEXT NOT NULL,error TEXT)"
        )
    try:
        yield agent, shop_exports, profile, db, path
    finally:
        db.close()


def test_tally_and_mapped_vyapar_marg_watch(sidecar, tmp_path):
    import hashlib

    agent, adapters, profile, db, path = sidecar
    folder = tmp_path / "bills"
    folder.mkdir()
    xml = b"""<ENVELOPE><VOUCHER VOUCHERTYPE="Purchase"/>
    <VOUCHER VOUCHERTYPE="Sales"><DATE>20270105</DATE><VOUCHERNUMBER>ABC9</VOUCHERNUMBER>
    <ALLINVENTORYENTRIES.LIST><STOCKITEMNAME>Tea</STOCKITEMNAME><BILLEDQTY>2 Nos</BILLEDQTY></ALLINVENTORYENTRIES.LIST>
    <ALLLEDGERENTRIES.LIST><ISPARTYLEDGER>Yes</ISPARTYLEDGER><AMOUNT>-21.00</AMOUNT></ALLLEDGERENTRIES.LIST>
    </VOUCHER></ENVELOPE>"""
    (event,) = adapters.tally_exports(xml, profile)
    assert event["source_event_id"] == hashlib.sha256(b"tallyABC92027-01-052100").hexdigest()
    (folder / "bill.xml").write_bytes(xml)
    (folder / "second.json").write_text(json.dumps({**event, "source_event_id": "another-till"}))
    export = b"Invoice No,Date,Item,Qty,Grand Total\nA200,05/01/2027,Tea,2,21.00\n"
    (folder / "third.csv").write_bytes(export)
    profile["columns"] = {"quantity": "Qty"}
    assert agent.watch_once(db, folder, profile) == {"queued": 3, "duplicates": 0, "rejected": 0}
    assert agent.watch_once(db, folder, profile)["duplicates"] == 3
    assert adapters.csv_exports(export, {**profile, "adapter": "marg"})[0]["sale"] == event["sale"]
    (folder / "fourth.csv").write_bytes(
        export.replace(b"A200", b"A201") + b"A202,05/01/2027,Tea,2,20.00\n"
    )
    (folder / "incorrect.xml").write_bytes(b"<!DOCTYPE invalid>" + xml)
    assert agent.watch_once(db, folder, profile)["rejected"] == 2
    db.close()
    reopened = sqlite3.connect(path)
    try:
        assert reopened.execute("select count(*) from queue where state='pending'").fetchone() == (
            3,
        )
        assert reopened.execute("select count(*) from quarantine").fetchone() == (2,)
    finally:
        reopened.close()


def test_print_tee_always_forwards_but_never_issues(sidecar):
    import socket
    from threading import Thread

    agent, adapters, profile, db, path = sidecar
    raw = b"\x1b@\x1ba\x01Shop\nBill No: A-1\nDate: 05-Jan-2027\nTea x 2 21.00\nGrand Total: 21.00\n\x1dV\x00"
    assert adapters.print_export(raw, profile)["sale"]["lines"][0]["quantity"] == "2"
    with socket.socket() as sink:
        sink.bind(("127.0.0.1", 0))
        sink.listen()
        sink.settimeout(5)
        destination = f"127.0.0.1:{sink.getsockname()[1]}"
        with agent.PrintServer(0, path, profile, destination) as server:
            server.timeout = 5
            for job in (raw, raw, raw + b"\x1bX", b"X" * (agent.LIMIT + 4)):
                worker = Thread(target=server.handle_request)
                worker.start()
                with socket.create_connection(server.server_address, timeout=5) as sender:
                    sender.sendall(job)
                receiver, _ = sink.accept()
                with receiver:
                    receiver.settimeout(5)
                    with receiver.makefile("rb") as stream:
                        assert stream.read() == job
                worker.join(timeout=5)
                assert not worker.is_alive()
            assert server.stats == {"jobs": 4, "capture_errors": 2, "forward_errors": 0}
    assert db.execute("SELECT state FROM queue").fetchall() == [("review",)]


def test_daemon_preserves_pending_on_disconnect(sidecar, monkeypatch):
    from argparse import Namespace
    from types import SimpleNamespace

    import httpx

    agent, adapters, profile, db, path = sidecar
    event = adapters.envelope(profile, "marg", "ABC", "2027-01-05", 2100, [("Tea", "2")])
    agent.store(db, event)
    attempts = []
    tick = 0

    def send(*args, **kwargs):
        attempts.append((tick, kwargs["headers"]["Idempotency-Key"]))
        if tick < 6:
            raise httpx.ConnectError("offline")
        return httpx.Response(201)

    def sleep(seconds):
        nonlocal tick
        tick += seconds
        status = (path.parent / "pos-agent-status.json").read_text()
        assert "counter" not in status and "synthetic-secret" not in status
        if tick > 6:
            raise KeyboardInterrupt
        assert json.loads(status)["queue"] == {"pending": 1}

    monkeypatch.setenv("GROVE_ACCESS_TOKEN", "synthetic-secret")
    monkeypatch.setattr(
        agent, "time", SimpleNamespace(monotonic=lambda: tick, time=lambda: tick, sleep=sleep)
    )
    monkeypatch.setattr(httpx.Client, "post", send)
    args = Namespace(
        mapping=None,
        file=None,
        spool_port=None,
        daemon=True,
        watch_dir=None,
        sync=True,
        base_url="https://example.test",
        tenant="shop",
    )
    with pytest.raises(KeyboardInterrupt):
        agent.run_importer(db, args, path)
    assert [stamp for stamp, _ in attempts] == [0, 2, 6]
    assert len({key for _, key in attempts}) == 1
    assert db.execute("SELECT state FROM queue").fetchone() == ("acknowledged",)
