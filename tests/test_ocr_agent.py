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
