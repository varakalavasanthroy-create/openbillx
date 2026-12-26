"""Reject incomplete drill records. Run scripts/resilience_drill.py to reproduce them."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "docs/quality"


def read(file):
    return json.loads((BASE / file).read_text())


def test_staging_web_checks_and_native_builds_cover_same_application():
    deploy = read("staging-check.json")
    native = read("mobile/build-artifacts.json")
    assert native["commit"] == deploy["application_commit"]
    assert deploy["secure_cookie_required"] and deploy["synthetic"]
    assert len(set(deploy["passed"])) == 19
    assert {"owner isolation", "balanced journals", "OCR worker and review"} <= set(
        deploy["passed"]
    )
    assert len({row["archive_sha256"] for row in native["files"]}) == 4
    assert all(row["bytes"] > 0 and row["github_bytes"] > 0 for row in native["files"])
    assert {row["artifact_name"] for row in native["files"]} == {
        f"mobile-{app}-{target}"
        for app in ["merchant", "consumer"]
        for target in ["android-debug", "ios-simulator"]
    }


def test_simulated_outages_and_balanced_replay():
    expected = {
        "invoices": 40,
        "stock_movements": 41,
        "journals": 40,
        "points": 40,
        "provider_events": 1,
        "sandbox_payments": 1,
        "documents": 8,
    }
    for name in ("resilience.json", "resilience-single.json"):
        data = read(name)
        assert data["synthetic"] and data["postgres_major"] == 17
        assert data["rows_verified"] == expected
        result = data["recovery"]
        assert result["lost_or_duplicated_rows"] == 0
        assert result["queue_size_without_worker"] == 8
        assert result["failed_migration"] == "version and records unchanged"
        assert "23 duplicates" in result["unconfigured_provider"]
        assert "rolled back" in result["storage_error"]
        for key, bound in {
            "database_restart_seconds": 60,
            "worker_recovery_seconds": 60,
            "restore_and_compare_seconds": 120,
        }.items():
            assert 0 < result[key] <= bound
    stats = read("browser-results.json")["stats"]
    assert stats["expected"] >= 6 and not any(stats[k] for k in ("unexpected", "skipped", "flaky"))


def test_latency_and_resource_samples_cover_each_workload():
    for file, workers in [("resilience.json", 4), ("resilience-single.json", 1)]:
        report = read(file)
        samples = report["workload"]
        assert samples["checkout"]["parallel"] == workers
        assert report["catalog_products"] == 32
        for name, count in {
            "checkout": 40,
            "receipt_pdf": 24,
            "catalog_search": 64,
            "dashboard": 40,
            "sandbox_retries": 24,
            "ocr_enqueue": 8,
            "ocr_processing": 8,
            "offline_reconnect": 40,
        }.items():
            row = samples[name]
            assert row["operations"] == count and row["error_percent"] == 0
            assert row["per_second"] > 0
            assert 0 < row["p50_ms"] <= row["p95_ms"] <= row["p99_ms"]
        usage = report["resources"]
        assert usage["api_driver_cpu_seconds"] > 0 and usage["driver_max_rss_kib"] > 0
        assert usage["retry_query_plan"]
        assert usage["postgres_delta"]["wal_bytes"] > 0
        assert usage["postgres_delta"]["blocks_read"] >= 0
