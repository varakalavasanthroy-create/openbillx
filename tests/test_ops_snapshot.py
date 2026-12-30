import importlib.util
import json
import os
from io import BytesIO
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "ops_snapshot", Path(__file__).resolve().parents[1] / "scripts/ops_snapshot.py"
)
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)


def window(status=200, ms=31):
    return (
        b"INFO:  "
        + json.dumps(
            {
                "request_id": "a" * 24,
                "route": "/private@example.test",
                "status": status,
                "elapsed_ms": ms,
            }
        ).encode()
        + b"\n"
    )


@pytest.fixture
def service(monkeypatch, tmp_path):
    data = dict.fromkeys(ops.KEYS, 0)
    data.update(connection_limit=100, sample_time_seconds=100000)
    backup = tmp_path / "private.dump"
    backup.write_text("synthetic")
    os.utime(backup, (99999, 99999))
    responses = []

    class API:
        def __init__(self, host, port, timeout):
            assert host == "127.0.0.1" and port == 3000 and timeout == 5

        def request(self, method, path):
            assert (method, path) == ("GET", "/api/v1/me")

        def getresponse(self):
            self.status = responses.pop() if responses else 401
            if not self.status:
                raise TimeoutError("sensitive transport detail")
            return self

        def close(self):
            pass

    monkeypatch.setattr(ops.http.client, "HTTPConnection", API)

    def collect():
        return ops.collect(
            json.dumps(data).encode(), "127.0.0.1", backup, 100000, BytesIO(window())
        )

    return data, backup, responses, collect


def test_dashboard_alerts_and_recovery(service, tmp_path):
    data, backup, responses, collect = service
    directory = tmp_path / "report"
    responses.extend([200, None, 503])
    os.utime(backup, (1, 1))
    data.update(database_connections=80, delivery_queue_seconds=91, message_dead_letters=1)
    report = collect()
    assert set(report["alerts"]) == {
        "backup_stale",
        "database_pressure",
        "delivery_delayed",
        "delivery_failures",
        "unexpected_anonymous_access",
        "web_probe_failed",
    }
    assert report["metrics"]["web_probe_errors"] == 3
    ops.publish(directory, report)
    assert json.loads((directory / "alerts.json").read_text())["alerts"] == report["alerts"]
    data.update(database_connections=3, delivery_queue_seconds=0, message_dead_letters=0)
    os.utime(backup, (99999, 99999))
    clear = collect()
    assert clear["alerts"] == []
    ops.publish(directory, clear)
    assert json.loads((directory / "alerts.json").read_text())["alerts"] == []
    assert [json.loads(row) for row in (directory / "history.jsonl").read_text().splitlines()] == [
        report,
        clear,
    ]
    assert "openbillx_database_connections 3" in (directory / "openbillx.prom").read_text()
    assert "sensitive" not in (directory / "history.jsonl").read_text()


def test_telemetry_fails_closed_on_incomplete_or_identifying_input(service, tmp_path):
    data, backup, _, collect = service
    directory = tmp_path / "protected"
    backup.unlink()
    for field, value in [
        ("sample_time_seconds", 0),
        ("sync_pending", True),
        ("ocr_failed", -1),
        ("ocr_pending", "private@example.test"),
        ("receipt", "private@example.test"),
    ]:
        previous = data.get(field)
        data[field] = value
        report = collect()
        assert set(report["alerts"]) == {"database_sample_unavailable", "backup_missing"}
        ops.publish(directory, report)
        assert "sync_pending" not in report["metrics"]
        data[field] = previous
    for path in directory.iterdir():
        assert b"private@example.test" not in path.read_bytes()
    for raw in (b"", b"{", b"[]", b" " * 8193):
        assert ops.read_metrics(raw, 100000) == {}
    with pytest.raises(ValueError):
        ops.probe("8.8.8.8")


def test_snapshot_refuses_public_directory_and_redirected_history(service, tmp_path):
    *_, collect = service
    data = collect()
    output = tmp_path / "shared"
    output.mkdir()
    output.chmod(0o755)
    with pytest.raises(ValueError):
        ops.publish(output, data)
    output.chmod(0o700)
    (output / "history.jsonl").symlink_to(tmp_path / "outside")
    with pytest.raises(OSError):
        ops.publish(output, data)
    assert not (tmp_path / "outside").exists()


def test_redacted_request_metrics_do_not_publish_raw_logs(service, tmp_path):
    data, backup, _, _ = service
    raw = (
        window() * 18
        + window(404, 54)
        + window(503, 300)
        + window("private@example.test")
        + b"private@example.test"
    )
    report = ops.collect(json.dumps(data).encode(), "127.0.0.1", backup, 100000, BytesIO(raw))
    assert report["alerts"] == ["api_server_errors"]
    assert ops.api_totals(BytesIO(raw)) == dict(
        api_requests=20, api_p95_ms=54, api_max_ms=300, api_4xx=1, api_5xx=1
    )
    ops.publish(tmp_path / "metrics", report)
    for path in (tmp_path / "metrics").iterdir():
        assert b"private@example.test" not in path.read_bytes()
        assert b"a" * 24 not in path.read_bytes()
    for bad in (b"", b"x" * 4097, b"{}"):
        assert ops.api_totals(BytesIO(bad)) == {}
