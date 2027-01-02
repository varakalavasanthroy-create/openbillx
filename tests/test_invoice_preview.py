import json
import sys
from pathlib import Path

import pytest
from test_workflows import checkout

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import reconcile
finally:
    sys.path.pop(0)


def test_export_round_trip_and_conflict_ownership(client, shop):
    h, _, _, sale = shop
    one = checkout(client, h, sale)
    two = checkout(client, h, sale, key="second-sale")
    path = "/api/v1/export/invoices.csv"
    data = client.get(path, headers=h)
    assert data.status_code == 200
    for connector in reconcile.CONNECTORS:
        batch = reconcile.load_csv(data.content, "buyer01", connector)
        assert len(batch.rows) == 2
        assert batch.rows[0].total_minor == one["total_minor"]
        encoded = batch.model_dump_json()
        assert one["receipt_token"] not in encoded and "customer" not in encoded
        copy = reconcile.load_json(encoded.encode())
        assert reconcile.compare(batch, copy)["matched"] == 2
        raw = json.loads(encoded)
        raw["rows"][0]["refunded_minor"] = 1
        raw["rows"].pop()
        mismatch = reconcile.compare(batch, reconcile.load_json(json.dumps(raw).encode()))
        assert mismatch["matched"] == 0 and not mismatch["posting_enabled"]
        assert mismatch["review"] == [
            {"number": one["number"], "conflicting_fields": ["refunded_minor"]},
            {"number": two["number"], "missing_from": "partner"},
        ]
        raw["merchant_ref"] = "another"
        with pytest.raises(ValueError):
            reconcile.compare(batch, reconcile.load_json(json.dumps(raw).encode()))
    assert client.get(path, headers=h).content == data.content


def test_exchange_rejects_malformed_or_unmapped_data():
    row = b"2627/0000000001,2026-04-01,INR,101,0,pending\n"
    header = (",".join(reconcile.COLUMNS) + "\n").encode()

    def parse(data):
        return reconcile.load_csv(data, "fixture", "tally")

    valid = parse(header + row).model_dump_json().encode()
    for data in [
        header + row * 2,
        header + row.replace(b"INR", b"USD"),
        header + row.replace(b"101,0", b"11,12"),
        header + row.replace(b"2026-04", b"2026-03"),
        header + row.replace(b"101", b"1.2"),
        header + row.replace(b"2627", b"=1+1"),
        header + row.replace(b"pending", b"pending,user"),
        header + row.replace(b"pending", b"unknown"),
        header + b"0" * reconcile.MAX_BYTES,
    ]:
        with pytest.raises(ValueError):
            parse(data)
    for payload in (
        valid.replace(b"v1", b"v2"),
        valid.replace(b":101", b":true"),
        b'{"version":"v2",' + valid[1:],
        valid[:-1] + b',"email":"unwanted"}',
    ):
        assert payload != valid
        with pytest.raises(ValueError):
            reconcile.load_json(payload)
