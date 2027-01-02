"""The timing harness must keep synthetic accounts on its own local API."""

import json
from pathlib import Path

import pytest


@pytest.fixture
def harness(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import profile_retries

    return profile_retries


def test_retry_profile_validates_standalone_rewrites(harness, tmp_path):
    manifest = tmp_path / "routes-manifest.json"

    def check(*urls):
        rules = [{"source": "/api/:path*", "destination": url} for url in urls]
        manifest.write_text(json.dumps({"rewrites": {"afterFiles": rules}}))
        harness.verify_target(manifest)

    local = "http://127.0.0.1:8004/api/:path*"
    check(local)
    remote = "https://billing.example.test/api/:path*"
    for routes in [(), (remote,), (local, remote), (local.replace("8004", "8060"),)]:
        with pytest.raises(SystemExit, match="loopback"):
            check(*routes)


def test_retry_profile_uses_nearest_rank_for_each_timing(harness):
    assert harness.quantiles(reversed(range(1, 121))) == {
        "median": 60,
        "p95": 114,
        "p99": 119,
        "max": 120,
    }
    with pytest.raises(ValueError):
        harness.quantiles([])
