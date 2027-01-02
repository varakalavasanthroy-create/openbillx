"""Local Unix scanner wire format, conservative availability and telemetry isolation."""

import socket
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException
from grove import clamav, private_files


def test_metrics_off_by_default_aggregate_only(client, monkeypatch):
    monkeypatch.delenv("METRICS_BEARER_TOKEN", raising=False)
    assert client.get("/metrics").status_code == 404
    value = "synthetic-for-tests-only-" * 2
    monkeypatch.setenv("METRICS_BEARER_TOKEN", value)
    assert client.get("/metrics").status_code == 401
    client.get("/api/v1/receipts/private-fixture?account=secret")
    response = client.get("/metrics", headers={"Authorization": "Bearer " + value})
    assert response.status_code == 200
    assert 'openbillx_requests_total{status="4xx"}' in response.text
    assert "openbillx_request_duration_seconds_total" in response.text
    assert all(
        item not in response.text
        for item in ("private-fixture", value, "secret", "account", "receipts")
    )
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.skipif(not hasattr(socket, "AF_UNIX"), reason="local Unix socket")
@pytest.mark.parametrize(
    "reply,verdict",
    [
        (b"stream: OK\0", True),
        (b"stream: Fixture FOUND\0", False),
        (b"stream: ERROR\0", None),
        (b"stream: OK", None),
    ],
)
def test_clam_instream_packet_boundaries(tmp_path, monkeypatch, reply, verdict):
    endpoint = str(tmp_path / "av")
    monkeypatch.setenv("CLAMAV_SOCKET", endpoint)
    raw = b"\xff\xd8" + b"x" * 70000 + b"\xff\xd9"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.settimeout(4)
        server.bind(endpoint)
        server.listen()

        def receive():
            connection, _ = server.accept()
            with connection:
                connection.settimeout(4)
                with connection.makefile("rb") as stream:
                    assert stream.read(10) == b"zINSTREAM\0"
                    for expected in (raw[:65536], raw[65536:], b""):
                        assert stream.read(4) == len(expected).to_bytes(4, "big")
                        assert stream.read(len(expected)) == expected
                    connection.sendall(reply)

        with ThreadPoolExecutor(1) as pool:
            task = pool.submit(receive)
            if verdict is None:
                with pytest.raises(HTTPException) as failure:
                    private_files.inspection()(raw)
                assert failure.value.status_code == 503
            else:
                assert private_files.inspection()(raw) is verdict
            task.result(timeout=5)
    with pytest.raises(HTTPException) as failure:
        clamav.clean(raw)
    assert failure.value.status_code == 503
    assert private_files.inspection()(b"unknown") is False


def test_walk_forward_csv_has_no_future_leakage(monkeypatch):
    import io
    from datetime import date, timedelta
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from evaluate_forecast import holdout

    header = "date,amount_minor\n"
    series = [f"{date(2026, 1, 1) + timedelta(days=i)},{i % 7 + 1}\n" for i in range(55)]
    report = holdout(io.StringIO(header + "".join(series)))
    assert report["rolling_origins"] == 27
    assert report["scores"]["prior_week"]["mae"] == 0
    changed = holdout(
        io.StringIO(header + "".join(series[:-1]) + series[-1].split(",")[0] + ",9999\n")
    )
    assert changed["scores"]["prior_week"]["mae"] > 0
    assert holdout(io.StringIO(header + series[0]))["state"] == "insufficient_history"
    with pytest.raises(ValueError):
        holdout(io.StringIO(header + series[0] + series[2]))
