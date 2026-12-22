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
