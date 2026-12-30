"""Reject incomplete drill records. Run scripts/resilience_drill.py to reproduce them."""

import hashlib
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
    assert len(set(deploy["passed"])) == len(deploy["passed"]) == 42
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
        "currency-isolated category allocation and CSV",
        "single-use private group invitation",
        "field selection and membership revocation",
        "scoped movement cursor after checkout replay",
        "catalog stock reconciles with uncosted valuation",
    }
    proxy = read("private-proxy.json")
    assert proxy["synthetic"] and proxy["secure_cookie_required"]
    assert proxy["application_commit"] == deploy["application_commit"]
    assert proxy["revocation_probe"] == deploy["revocation_probe"]
    assert proxy["checks_passed"] == len(deploy["passed"])
    assert proxy["api_timing_ms"]["requests"] >= 440
    probe = proxy["store_probe"]
    assert probe == deploy["store_probe"]
    assert probe["workers"] == 4 and probe["invoices_after_replay"] == 1
    for key in ("store_reads", "checkout_replays"):
        assert probe[key]["count"] == 120
        assert 0 < probe[key]["p95_ms"] <= probe[key]["maximum_ms"]
    grants = read("runtime-grants.json")
    assert grants["application_commit"] == deploy["application_commit"]
    assert grants["synthetic"] and grants["version"] == "0016"
    assert grants["checks_passed"] == 42 and grants["role"] == "grove_runtime"
    assert grants["metadata_select_before"] and grants["metadata_select_after"]
    assert not grants["metadata_writable_before"] and not grants["metadata_writable_after"]
    assert grants["record_counts_unchanged"] and grants["policies"] == 53
    assert grants["row_security_tables"] == 45 and grants["public_tables"] == 54
    assert grants["revocation_probe"] == deploy["revocation_probe"]
    assert grants["checked_utc"] == deploy["rechecked_utc"]
    assert grants["migration_files"] == read("identity-grants.json")["prior_migration_files"]
    restart = deploy["restart"]
    assert restart["application_commit"] == native["commit"]
    assert restart["schema"] == "0016" and restart["runtime_restricted"]
    assert restart["anonymous_me_status"] == 401 and restart["homepage_status"] == 200
    assert restart["retained_counts"]["rls_policies"] == 53
    assert deploy["checked_utc"] > deploy["before_restart_utc"]
    assert deploy["rechecked_utc"] > deploy["checked_utc"]
    assert deploy["revocation_probe"] == {
        "cycles": 20,
        "immediate_verify_404": 20,
        "immediate_read_404": 20,
        "wait_between_revoke_and_verify": False,
        "last_link_revoked": True,
    }
    for name in ("timings_before_restart", "api_timing_ms", "timings_after_restart_probe"):
        timing = deploy[name]
        assert timing["requests"] >= len(deploy["passed"])
        assert 0 <= timing["p95"] <= timing["maximum"]
        assert timing["store_listing"]
    upgrade = deploy["upgrade"]
    assert upgrade["from"] == "0015" and upgrade["to"] == "0016"
    assert upgrade["before"]["rls_policies"] == 46
    assert upgrade["after"] == {**upgrade["before"], "rls_policies": 53}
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
    restored = read("staging-restore.json")
    assert restored["synthetic"] and restored["application_commit"] == upgrade["commit"]
    assert (
        restored["version_before"] == upgrade["from"] and restored["version_after"] == upgrade["to"]
    )
    assert restored["public_policies"] == grants["policies"] and not restored["metadata_writable"]
    assert (
        restored["document_digests_checked"] == upgrade["before"]["documents_awaiting_review"] > 0
    )
    assert restored["rows_unchanged"] >= upgrade["before"]["audit_events"] > 0
    assert (
        restored["unchanged_data_tables"] + 1 + len(restored["empty_new_tables_with_rls"])
        == grants["public_tables"]
    )
    assert set(restored["empty_new_tables_with_rls"]) == {
        "wallet_members",
        "wallet_grants",
        "expense_allocations",
        "expense_rules",
    }
    update = deploy["redeployment"]
    assert update["from"] == upgrade["commit"] and update["to"] == native["commit"]
    assert update["before"] == update["after"]
    assert update["schema"] == restart["schema"]
    assert update["after"]["rls_policies"] == grants["policies"]
    drill = read("redeploy-restore.json")
    assert drill["synthetic"] and drill["application_commit"] == native["commit"]
    assert drill["version_before"] == drill["version_after"] == update["schema"]
    assert drill["unchanged_data_tables"] + 1 == grants["public_tables"]
    assert drill["rows_unchanged"] >= update["before"]["audit_events"] > 0
    assert drill["document_digests_checked"] == update["before"]["documents_awaiting_review"] > 0
    assert not drill["metadata_writable"] and drill["public_policies"] == grants["policies"]
    assert set(drill["wallet_tables_with_rls"]) == set(restored["empty_new_tables_with_rls"])
    comparison = read("mobile/comparison.json")
    assert [b["commit"] for b in comparison["builds"]] == [update["from"], update["to"]]
    assert comparison["builds"][-1]["run"] == native["run"]
    assert {x["filename"] for x in comparison["files"]} == {x["filename"] for x in native["files"]}
    assert len({row["archive_sha256"] for row in native["files"]}) == 4
    assert all(row["bytes"] > 0 and row["github_bytes"] > 0 for row in native["files"])
    assert {row["artifact_name"] for row in native["files"]} == {
        f"mobile-{app}-{target}"
        for app in ["merchant", "consumer"]
        for target in ["android-debug", "ios-simulator"]
    }


def test_monitoring_records_alarm_and_recovery_without_identifying_input():
    result = read("ops-probe.json")
    assert result["application_commit"] == read("staging-check.json")["application_commit"]
    assert result["identifying_input_retained"] is False
    bad = result["rejected_sample"]
    assert bad["metrics"]["database_sample_valid"] == 0
    assert bad["alerts"] == ["database_sample_unavailable"]
    good = result["recovered"]
    assert good["alerts"] == []
    metrics = good["metrics"]
    assert metrics["database_sample_valid"] == 1 and metrics["api_requests"] > 0
    assert metrics["api_5xx"] == metrics["web_probe_errors"] == metrics["anonymous_successes"] == 0
    assert metrics["api_max_ms"] >= metrics["api_p95_ms"] > 0
    assert 0 <= metrics["sync_unacknowledged"] <= metrics["sync_pending"]
    assert 0 <= metrics["backup_file_age_seconds"] <= 86400
    assert all(type(value) is int for obj in (bad, good) for value in obj["metrics"].values())


PROFILES = {
    "restricted-4-1.json": 4,
    "restricted-1-1.json": 1,
    "restricted-4-2.json": 4,
    "restricted-4-3.json": 4,
    "restricted-new-4-1.json": 4,
    "restricted-new-1-1.json": 1,
    "restricted-new-4-2.json": 4,
    "restricted-new-4-3.json": 4,
    "restricted-grants.json": 4,
    "restricted-0016-1.json": 4,
    "restricted-0016-2.json": 4,
    "checkout-registers-1.json": 4,
    "checkout-registers-2.json": 4,
    **{f"identity-registers-{trial}.json": 4 for trial in range(1, 5)},
}


RUNS = {
    **PROFILES,
    "resilience.json": 4,
    "resilience-single.json": 1,
    "current-perf-4.json": 4,
    "current-perf-1.json": 1,
    "current-repeat-2.json": 4,
    "current-repeat-3.json": 4,
}


def test_simulated_outages_and_balanced_replay():
    for name in RUNS:
        sales = 120 if name in PROFILES else 40
        expected = {
            "invoices": sales,
            "stock_movements": sales + 1,
            "journals": sales,
            "points": sales,
            "provider_events": 1,
            "sandbox_payments": 1,
            "documents": 8,
        }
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
        sales = 120 if file in PROFILES else 40
        for name, count in {
            **({"store_listing": sales} if file in PROFILES else {}),
            "checkout": sales,
            "receipt_pdf": 24,
            "catalog_search": 64,
            "dashboard": 40,
            "sandbox_retries": 24,
            "ocr_enqueue": 8,
            "ocr_processing": 8,
            "offline_reconnect": sales,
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
        if file in PROFILES:
            policies = 46
            if file.startswith(("restricted-0016-", "checkout-registers-")):
                policies = 53
            elif file.startswith("identity-registers-"):
                policies = 80
            assert report["runtime"] == {
                "role": "grove_runtime",
                "active_policies": policies,
                "bypass": False,
            }
            assert samples["store_listing"]["parallel"] == 1
            assert usage["window"] == "from checkout through reconnect and trial balance"
            assert usage["retry_query_plan"] == "Index Scan"
            profiles = report["database_profile"]
            assert set(profiles) == {"checkout", "offline_reconnect", "sandbox_retries"}
            for operation, observations in profiles.items():
                assert samples[operation]["parallel"] == workers
                locks = observations["locks"]
                assert 0 <= locks["with_waiters"] <= locks["samples"] and locks["samples"] > 0
                assert locks["peak_waiters"] >= 0 and locks["oldest_observed_ms"] >= 0
                for group in ("locking", "other"):
                    durations = observations[group]
                    assert durations["calls"] >= samples[operation]["operations"]
                    assert 0 < durations["p95_ms"] <= durations["total_ms"]
            if file in ("identity-registers-1.json", "identity-registers-2.json"):
                # The first sampler counted the account function in the other group.
                replay = profiles["offline_reconnect"]
                assert replay["locking"]["calls"] >= sales
                assert replay["other"]["calls"] == 4 * sales
            if file.startswith("checkout-registers-") or file in (
                "identity-registers-3.json",
                "identity-registers-4.json",
            ):
                replay = profiles["offline_reconnect"]
                # Background cleanup can add a locking call to the engine-wide sample.
                assert replay["locking"]["calls"] >= 2 * sales
                assert replay["other"]["calls"] == 3 * sales
            if file.startswith("restricted-new-"):
                for operation, row in samples.items():
                    target = {"checkout": 500, "ocr_processing": 2000}.get(operation, 250)
                    assert row["p95_ms"] < target, (file, operation, row)
    before = read("restricted-4-1.json")["database_profile"]["offline_reconnect"]
    after = read("restricted-new-4-1.json")["database_profile"]["offline_reconnect"]
    assert before["locking"]["calls"] == after["locking"]["calls"] == 240
    assert before["other"]["calls"] == 960 and after["other"]["calls"] == 600
    assert read("restricted-4-3.json")["workload"]["offline_reconnect"]["p95_ms"] > 250


def test_checkout_rollout_keeps_stock_and_ledger_balanced():
    before = read("staging-check.json")
    deploy = read("checkout-deployment.json")
    probe = read("checkout-proxy.json")
    drill = read("checkout-recovery.json")
    grants = read("checkout-grants.json")
    operations = read("checkout-monitor.json")
    repeat = read("checkout-repeat.json")
    assert repeat["checked_utc"] > probe["checked_utc"]
    assert repeat["revocation_probe"] == probe["revocation_probe"]
    assert repeat["checks_passed"] == probe["checks_passed"]
    assert repeat["store_probe"]["checkout_replays"]["count"] == 120
    assert repeat["store_probe"]["store_reads"]["count"] == 120
    assert repeat["store_probe"]["invoices_after_replay"] == 1
    update = deploy["redeployment"]
    assert update["from"] == before["application_commit"]
    assert update["to"] == deploy["application_commit"] == deploy["restart"]["application_commit"]
    assert update["schema"] == deploy["restart"]["schema"] == "0016"
    assert update["before"] == update["after"]
    assert deploy["passed"] == before["passed"] and deploy["secure_cookie_required"]
    assert deploy["before_restart_utc"] < deploy["checked_utc"] < deploy["rechecked_utc"]
    for record in (grants, probe, drill, operations, repeat):
        assert record["application_commit"] == update["to"]
    assert probe["checked_utc"] == deploy["rechecked_utc"] and probe["checks_passed"] == 42
    assert probe["revocation_probe"] == deploy["revocation_probe"] == before["revocation_probe"]
    assert probe["store_probe"] == deploy["store_probe"]
    assert probe["store_probe"]["invoices_after_replay"] == 1
    assert probe["store_probe"]["checkout_replays"]["count"] == 120
    assert probe["store_probe"]["store_reads"]["count"] == 120
    assert deploy["prior_cart"]["synthetic"] and deploy["synthetic"]
    for cart in (deploy["full_cart"], deploy["prior_cart"]["full_cart"], repeat["full_cart"]):
        assert cart["items"] == cart["zero_balances"] == 200
        assert cart["amount_minor"] == 39900 and cart["balanced"]
        assert cart["invoice_count"] == 1
        assert cart["exhausted_stock"] == cart["changed_branch"] == 409
        assert set(cart["elapsed_ms"]) == {"preview", "issue", "replay"}
        assert all(value > 0 for value in cart["elapsed_ms"].values())
    assert not grants["metadata_writable_after"] and not drill["metadata_writable"]
    assert drill["rows_unchanged"] >= update["before"]["audit_events"] > 0
    assert drill["document_digests_checked"] == update["before"]["documents_awaiting_review"] > 0
    assert drill["unchanged_data_tables"] + 1 == grants["public_tables"] == 54
    assert drill["public_policies"] == grants["policies"] == 53
    assert not operations["identifying_input_retained"]
    assert operations["rejected_sample"]["alerts"] == ["database_sample_unavailable"]
    assert operations["recovered"]["alerts"] == []
    assert operations["recovered"]["metrics"]["api_5xx"] == 0


def test_identity_migration_matches_deployed_policy_and_recovery():
    evidence = read("identity-grants.json")
    restored = read("identity-recovery.json")
    assert evidence["synthetic"] and restored["synthetic"]
    assert restored["application_commit"] == evidence["application_commit"]
    assert restored["backup_reference"] == "rev-" + evidence["application_commit"][:7]
    assert evidence["role"] == "grove_runtime"
    assert evidence["metadata_select"] and not evidence["metadata_writable"]
    assert evidence["before"]["version"] == "0016" and evidence["before"]["policies"] == 53
    assert evidence["after"]["version"] == "0017" and evidence["after"]["policies"] == 80
    assert evidence["after"]["protected_tables"] == 53 and evidence["after"]["public_tables"] == 54
    assert evidence["before"]["counts"] == evidence["after"]["counts"]
    assert len(evidence["before"]["counts"]) == 7
    assert evidence["restart_counts_equal"]
    before = evidence["before_restart"]["passed"]
    assert len(set(before)) == 42 and before == evidence["after_restart"]["passed"]
    assert restored["version_before"] == "0016" and restored["version_after"] == "0017"
    assert restored["public_policies"] == 80 and restored["unchanged_data_tables"] == 53
    assert restored["rows_unchanged"] > 0 and restored["document_digests_checked"] > 0
    assert restored["unscoped_rows"] == 0 and not restored["metadata_writable"]
    assert len(restored["additional_protected_tables"]) == 8
    names = {
        "compose.production.yaml",
        "scripts/migrate_runtime.py",
        "services/api/migrations/versions/0017_identity_scope.py",
        "services/api/grove/access.py",
    }
    files = {entry["path"]: entry["sha256"] for entry in evidence["migration_files"]}
    assert set(files) == names and len(evidence["migration_files"]) == len(names)
    for name in names:
        assert files[name] == hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


def test_profile_counts_only_writing_session_lookups_as_locks(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from resilience_drill import locking_call

    lookup = "SELECT * FROM public.grove_session_account(%(token_hash)s, %(writing)s, %(at_time)s)"
    assert locking_call(lookup, {"writing": True})
    assert not locking_call(lookup, {"writing": False})
    assert not locking_call(lookup, None)
    assert not locking_call("SELECT 1", {"writing": True})
    assert locking_call("select id from tenants for update", ())


def test_ios_developer_artifacts_follow_launch_and_relaunch():
    proof = read("mobile/simulator-checks.json")
    manifest = read("mobile/simulator-artifacts.json")
    assert proof["commit"] == manifest["commit"] and len(proof["commit"]) == 40
    assert proof["run"] == manifest["run"] and proof["run"].endswith(str(proof["run_id"]))
    assert len(proof["simulators"]) == 2
    assert {row["role"] for row in proof["simulators"]} == {"merchant", "consumer"}
    files = {item["artifact_name"]: item for item in manifest["files"]}
    assert len(files) == 4 and len({item["artifact_id"] for item in files.values()}) == 4
    for row in proof["simulators"]:
        assert row["launch"] and row["relaunch"] and row["success"]
        assert row["job_id"] > 0 and row["runtime"].startswith(
            "com.apple.CoreSimulator.SimRuntime.iOS-"
        )
        role = row["role"]
        ios = files[f"mobile-{role}-ios-simulator"]
        android = files[f"mobile-{role}-android-debug"]
        assert ios["bundle_id"] == row["app_id"] == f"dev.openbillx.{role}"
        assert ios["platform"] == "iphonesimulator"
        assert "lib/arm64-v8a/libflutter.so" in android["verified_members"]
        for item in (ios, android):
            assert item["bytes"] > 0 and item["github_bytes"] > 0
            assert len(item["archive_sha256"]) == len(item["member_sha256"]) == 64
