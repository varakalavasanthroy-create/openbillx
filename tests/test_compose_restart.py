"""The self-host drill must fail if files, transactions or images change."""

import importlib.util
import json
from pathlib import Path

import pytest
from conftest import register

path = Path(__file__).resolve().parents[1] / "scripts/verify_compose_restart.py"
spec = importlib.util.spec_from_file_location("verify_compose_restart", path)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def test_compose_restart_rejects_missing_extra_or_changed_files():
    saved = {"private-id": "a" * 64}
    check.check_documents(saved, saved.copy())
    for on_disk in [{}, {**saved, "other": "a" * 64}, {"private-id": "b" * 64}]:
        with pytest.raises(ValueError):
            check.check_documents(saved, on_disk)
    with pytest.raises(ValueError):
        check.check_documents({}, {})
    with pytest.raises(ValueError):
        check.check_documents({"id": "bad"}, {"id": "bad"})


def test_restart_policy_snapshot_requires_enabled_row_security():
    sample = b'{"policyname":"example"}|t\n'
    assert check.policy_snapshot(sample * 93)[0] == 93
    for invalid in (sample * 92, sample * 94, sample * 92 + b"{}|f\n"):
        with pytest.raises(ValueError, match="row security"):
            check.policy_snapshot(invalid)


def test_compose_restart_rejects_drift_and_reports_only_counts():
    state = {
        "schema": "0023",
        "policies": (93, "sensitive-policy-digest"),
        "tables": {name: (3, "sensitive-row-digest") for name in check.TABLES},
        "files": {"private-id": "d" * 64},
    }
    images = {name: "sha256:" + "a" * 64 for name in check.SERVICES}
    run = {
        "synthetic": True,
        "full_cart": {"items": 200, "balanced": True},
        "passed": [f"check {n}" for n in range(47)],
    }
    report = check.report(state, state, images, images, run, run)
    assert report["matched_documents"] == 1 and report["matched_rows"]["invoices"] == 3
    assert report["matched_rows"]["bank_entries"] == 3
    assert report["matched_rows"]["inventory_events"] == 3
    assert "private-id" not in json.dumps(report)
    assert "sensitive-row-digest" not in json.dumps(report)
    assert report["matched_policies"] == 93
    assert "sensitive-policy-digest" not in json.dumps(report)
    for after in [
        {**state, "schema": "0022"},
        {**state, "policies": (93, "changed")},
        {**state, "tables": {**state["tables"], "bank_entries": (4, "changed")}},
        {**state, "files": {}},
        {**state, "tables": {**state["tables"], "invoices": (3, "different")}},
    ]:
        with pytest.raises(ValueError):
            check.report(state, after, images, images, run, run)
    with pytest.raises(ValueError):
        check.report(state, state, images, {**images, "web": "sha256:" + "b" * 64}, run, run)
    for second in [
        {**run, "passed": run["passed"][:-1]},
        {**run, "passed": run["passed"][::-1]},
        {**run, "full_cart": {"items": 200, "balanced": False}},
        {**run, "synthetic": False},
    ]:
        with pytest.raises(ValueError):
            check.report(state, state, images, images, run, second)


def test_billing_restart_probe_on_disposable_api(client):
    module = importlib.util.spec_from_file_location(
        "staging_check", path.with_name("staging_check.py")
    )
    staging = importlib.util.module_from_spec(module)
    module.loader.exec_module(staging)
    merchant = register(client)
    other = register(client, "another@example.test", "Second shop")

    def request(method, endpoint, headers, code=200, **kwargs):
        result = client.request(method, "/api/v1" + endpoint, headers=headers, **kwargs)
        assert result.status_code == code, (method, endpoint.split("/")[1], result.status_code)
        return result

    checks = staging.billing_probe(request, merchant, other)
    assert len(set(checks)) == 5
