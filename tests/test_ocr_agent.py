import importlib.util
import io
import json
import sqlite3
from pathlib import Path

import pytest
from grove.ocr import extract
from PIL import Image, ImageDraw, ImageFont


def test_cpu_ocr_synthetic_total():
    image = Image.new("RGB", (1200, 400), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 45)
    draw.text(
        (50, 50),
        "SYNTHETIC STORE\nTea 100.00\nTOTAL INR 118.00",
        font=font,
        fill="black",
    )
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    result = extract(stream.getvalue())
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
