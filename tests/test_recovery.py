import hashlib
import io
import os
import sqlite3
import subprocess
import sys
from contextlib import closing

import cairocffi as cairo
import pytest
from test_workflows import checkout


@pytest.mark.skipif(bool(os.getenv("TEST_DATABASE_URL")), reason="SQLite file restore drill")
def test_recovery_preserves_ledger_and_private_files(client, shop, tmp_path):
    headers, _, _, sale = shop
    invoice = checkout(client, headers, sale)
    assert (
        client.post(
            f"/api/v1/invoices/{invoice['id']}/refund",
            headers={**headers, "Idempotency-Key": "recovery-return"},
            json={"reason": "Test return"},
        ).status_code
        == 200
    )
    stream = io.BytesIO()
    cairo.ImageSurface(cairo.FORMAT_RGB24, 64, 64).write_to_png(stream)
    response = client.post(
        "/api/v1/documents",
        headers=headers,
        files={"file": ("receipt.png", stream.getvalue(), "image/png")},
    )
    key = response.json()["id"]
    stored = (tmp_path / "documents" / key).read_bytes()
    assert response.json()["storage_digest"] == hashlib.sha256(stored).hexdigest()
    assert response.json()["checksum"] == hashlib.sha256(stream.getvalue()).hexdigest()
    second = io.BytesIO()
    cairo.ImageSurface(cairo.FORMAT_RGB24, 32, 32).write_to_png(second)
    deleted = client.post(
        "/api/v1/documents",
        headers=headers,
        files={"file": ("erase.png", second.getvalue(), "image/png")},
    ).json()["id"]
    assert client.delete("/api/v1/documents/" + deleted, headers=headers).status_code == 202
    assert (tmp_path / "documents" / deleted).is_file()

    def run(*args):
        return subprocess.run(
            [sys.executable, "scripts/recovery.py", *args], capture_output=True, text=True
        )

    db = tmp_path / "test.db"
    bundle = tmp_path / "snapshot"
    target = tmp_path / "restored"
    assert run("snapshot", db, tmp_path / "documents", bundle).returncode == 0
    result = run("restore", bundle, target)
    assert result.returncode == 0, result.stderr
    with (
        closing(sqlite3.connect(db)) as before,
        closing(sqlite3.connect(target / "grove.db")) as after,
    ):
        for table in (
            "invoices",
            "journals",
            "refunds",
            "stock_movements",
            "documents",
            "refund_events",
        ):
            sql = f"SELECT * FROM {table} ORDER BY id"
            rows = before.execute(sql).fetchall()
            assert rows and rows == after.execute(sql).fetchall()
    assert (target / "documents" / key).read_bytes() == stored
    assert not (bundle / "documents" / deleted).exists()
    assert not (target / "documents" / deleted).exists()
    assert run("restore", bundle, target).returncode != 0
    (bundle / "documents" / key).write_bytes(b"damaged")
    assert run("restore", bundle, tmp_path / "bad").returncode != 0
    assert not (tmp_path / "bad" / "manifest.json").exists()
