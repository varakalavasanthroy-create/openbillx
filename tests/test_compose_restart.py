"""The self-host drill must fail if files, transactions or images change."""

import importlib.util
import json
from pathlib import Path

import pytest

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


def test_compose_restart_rejects_drift_and_reports_only_counts():
    state = {
        "schema": "0018",
        "tables": {name: (3, "sensitive-row-digest") for name in check.TABLES},
        "files": {"private-id": "d" * 64},
    }
    images = {name: "sha256:" + "a" * 64 for name in check.SERVICES}
    run = {
        "synthetic": True,
        "full_cart": {"items": 200, "balanced": True},
        "passed": [f"check {n}" for n in range(42)],
    }
    report = check.report(state, state, images, images, run, run)
    assert report["matched_documents"] == 1 and report["matched_rows"]["invoices"] == 3
    assert "private-id" not in json.dumps(report)
    assert "sensitive-row-digest" not in json.dumps(report)
    for after in [
        {**state, "schema": "0017"},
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
