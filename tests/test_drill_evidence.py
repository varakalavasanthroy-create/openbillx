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
    assert len(set(deploy["passed"])) == len(deploy["passed"]) == 37
    assert set(deploy["passed"]) >= {
        "private profile and contact search",
        "single-use rewards link and feedback inbox",
        "deduplicated local receipt delivery",
        "reviewed schedule and channel opt-out",
        "consumer rewards export and unlink",
        "filtered wallet isolation",
        "split tax reconciliation",
        "owner controls",
        "sparse demand",
        "audit correlation",
        "private document deletion job",
        "private reminder delivery and acknowledgement",
        "typed OCR with raster coordinates",
        "owner-only preview ticket",
        "single-page PDF raster and duplicate handling",
        "line warranty and idempotent replay",
        "confirmed month-end renewal",
        "owner tags and stale revision rejection",
    }
    restart = deploy["restart"]
    assert restart["application_commit"] == native["commit"]
    assert restart["schema"] == "0015" and restart["runtime_restricted"]
    assert restart["anonymous_me_status"] == 401 and restart["homepage_status"] == 200
    assert restart["retained_counts"]["rls_policies"] == 46
    assert deploy["checked_utc"] > deploy["before_restart_utc"]
    assert deploy["rechecked_utc"] > deploy["checked_utc"]
    assert deploy["revocation_probe"] == {
        "cycles": 20,
        "immediate_verify_404": 20,
        "immediate_read_404": 20,
        "wait_between_revoke_and_verify": False,
        "last_link_revoked": True,
    }
    for name in ("timings_before_restart", "api_timing_ms", "timings_after_resume"):
        timing = deploy[name]
        assert timing["requests"] >= len(deploy["passed"])
        assert 0 <= timing["p95"] <= timing["maximum"]
        assert timing["store_listing"]
    upgrade = deploy["upgrade"]
    assert upgrade["from"] == "0014" and upgrade["to"] == "0015"
    assert upgrade["before"]["rls_policies"] == 38
    assert upgrade["after"] == {**upgrade["before"], "rls_policies": 46}
    assert {
        "invoices",
        "refunds",
        "journals",
        "stock_movements",
        "wallet_receipts",
        "documents_awaiting_review",
        "audit_events",
        "outbox",
    } <= upgrade["before"].keys()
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


RUNS = {
    "resilience.json": 4,
    "resilience-single.json": 1,
    "current-perf-4.json": 4,
    "current-perf-1.json": 1,
    "current-repeat-2.json": 4,
    "current-repeat-3.json": 4,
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
    for name in RUNS:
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
    assert stats["expected"] >= 7 and not any(stats[k] for k in ("unexpected", "skipped", "flaky"))


def test_latency_and_resource_samples_cover_each_workload():
    for file, workers in RUNS.items():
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
