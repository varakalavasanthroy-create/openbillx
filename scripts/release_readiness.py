"""Validate component evidence and report blockers across all fourteen stages.

This tool can deny a release. It cannot approve or publish one.
"""

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {
    1: "source review",
    2: "redistribution and license clearance",
    3: "clean installation and recovery",
    4: "identity and privacy acceptance",
    5: "tax and printer validation",
    6: "merchant acceptance",
    7: "messaging consent and provider review",
    8: "wallet privacy and retention",
    9: "signed device and store testing",
    10: "language quality and data rights",
    11: "financial reconciliation and partner review",
    12: "integration and vertical acceptance",
    13: "security and operational sign-off",
    14: "release, support and rollback authorization",
}


def read(path):
    with (ROOT / path).open() as f:
        return list(csv.DictReader(f))


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def check_licenses():
    inventory = {
        canonical(row["name"]): row for row in read("docs/compliance/python-dependencies.csv")
    }
    pins = {}
    for line in (ROOT / "requirements.lock").read_text().splitlines():
        name, version = line.split(";", 1)[0].strip().split("==")
        key = canonical(name)
        if not version or key in pins:
            raise ValueError("Invalid or duplicate pin for " + name)
        pins[key] = version
        row = inventory.get(key)
        if not row or row["version"] != version:
            raise ValueError("Stale component inventory for " + name)
        hashes = row["license_sha256"].split()
        if not hashes or not all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes):
            raise ValueError("Missing license digest for " + name)
        if row["status"] == "upstream_notice":
            path = ROOT / "docs/compliance/notices" / f"{name}-{version}.txt"
            if hashes != [hashlib.sha256(path.read_bytes()).hexdigest()]:
                raise ValueError("Upstream notice mismatch for " + name)
        elif row["status"] != "bundled_files_read":
            raise ValueError("Manual license investigation needed for " + name)
    if not pins:
        raise ValueError("Missing dependency pins")
    return pins


def check_client_notices():
    """Match each client dependency to a notice or an explicitly pending review."""
    import yaml

    web = read("docs/compliance/web-dependencies.csv")
    packages = json.loads((ROOT / "package-lock.json").read_text())["packages"]
    paths = {path for path in packages if "node_modules/" in path}
    if len(web) != len(paths) or {row["path"] for row in web} != paths:
        raise ValueError("Web notice inventory does not cover each lock entry once")
    directory = ROOT / "docs/compliance/web-notices"
    collected = json.loads((directory / "index.json").read_text())
    indexed = {"manual_review_pending", "archive_notices", "source_notice"}
    if set(collected) != {r["path"] for r in web if r["status"] in indexed}:
        raise ValueError("Archive inventory and web notice statuses disagree")
    pending = 0
    for row in web:
        entry = packages[row["path"]]
        if (entry.get("version", ""), entry.get("license", "")) != (
            row["version"],
            row["reported_license"],
        ):
            raise ValueError("Stale web notice for " + row["path"])
        if entry.get("link") or row["status"] == "project_license":
            if not (
                (
                    (row["path"] == "node_modules/@openbillx/web"
                     and entry == {"link": True, "resolved": "apps/web"})
                    or (row["path"] == "node_modules/client-only"
                        and entry == {"link": True, "resolved": "packages/client-boundary"}
                        and packages["packages/client-boundary"] == {
                            "name": "@openbillx/client-boundary", "version": "1.0.0",
                            "license": "Apache-2.0",
                        })
                )
                and row["status"] == "project_license"
                and row["license_sha256"]
                == hashlib.sha256((ROOT / "LICENSE").read_bytes()).hexdigest()
            ):
                raise ValueError("Unexpected web workspace link or license")
            continue
        if row["status"] in indexed:
            record = collected[row["path"]]
            if (record["integrity"], record["archive"]) != (entry["integrity"], entry["resolved"]):
                raise ValueError("Changed npm archive for " + row["path"])
            files = record["files"]
            if row["status"] == "manual_review_pending":
                pending += 1
                continue
            if not files or [f["original"] for f in files] != row["license_sha256"].split():
                raise ValueError("Missing original archive notice for " + row["path"])
            for notice in files:
                digest = notice["normalized"]
                if not re.fullmatch("[0-9a-f]{64}", digest) or not re.fullmatch(
                    "[0-9a-f]{64}", notice["original"]
                ):
                    raise ValueError("Invalid archive notice hash")
                if row["status"] == "source_notice":
                    commit = record.get("source_commit", "")
                    if not (
                        re.fullmatch("[0-9a-f]{40}", commit)
                        and re.fullmatch("[0-9a-f]{40}", record.get("source_blob", ""))
                        and "/blob/" + commit + "/" in notice["source"]
                    ):
                        raise ValueError("Missing web notice provenance")
                elif not notice["source"].startswith("package/"):
                    raise ValueError("Invalid archive member")
                file = directory / (digest + ".txt")
                if (
                    file.is_symlink()
                    or not file.is_file()
                    or hashlib.sha256(file.read_bytes()).hexdigest() != digest
                ):
                    raise ValueError("Changed archived web notice for " + row["path"])
            continue
        hashes = row["license_sha256"].split()
        if (
            row["status"] != "bundled_files_read"
            or not hashes
            or not all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes)
        ):
            raise ValueError("Missing or invalid web notice for " + row["path"])

    rows = read("docs/compliance/mobile-lock-review.csv")
    if not rows or any(not (r["merchant"] or r["consumer"]) for r in rows):
        raise ValueError("Empty mobile evidence")
    for name in ("merchant", "consumer"):
        lock = ROOT / "apps" / ("mobile-" + name) / "pubspec.lock"
        deps = yaml.safe_load(lock.read_text())["packages"]
        records = [r for r in rows if r[name]]
        if len(records) != len(deps) or {r["package"] for r in records} != set(deps):
            raise ValueError("Mobile inventory mismatch for " + name)
        for row in records:
            dep = deps[row["package"]]
            if (row["version"], row["source"], row[name]) != (
                dep["version"],
                dep["source"],
                dep["dependency"],
            ) or not re.fullmatch("[0-9a-f]{64}", row["license_sha256"]):
                raise ValueError("Stale mobile notice for " + row["package"])
            if dep["source"] == "hosted":
                data = dep["description"]
                if (
                    data["url"] != "https://pub.dev"
                    or data["name"] != row["package"]
                    or not re.fullmatch("[0-9a-f]{64}", data["sha256"])
                    or row["archive_sha256_in_lock"] != data["sha256"]
                ):
                    raise ValueError("Mobile archive mismatch for " + row["package"])
            elif dep["source"] == "path":
                if (
                    row["package"] != "mobile_core"
                    or dep["description"]
                    != {"relative": True, "path": "../../packages/mobile-core"}
                    or row["archive_sha256_in_lock"]
                    or row["origin"] != "packages/mobile-core"
                ):
                    raise ValueError("Unexpected mobile project path")
            elif (
                dep["source"] != "sdk"
                or dep["description"] != "flutter"
                or row["archive_sha256_in_lock"]
            ):
                raise ValueError("Unexpected mobile source for " + row["package"])
    return pending


def blockers(rows, evidence):
    if not isinstance(evidence, dict) or set(evidence) != {str(i) for i in REQUIRED}:
        raise ValueError("Expect one evidence entry per stage")
    results = []
    for stage, review in REQUIRED.items():
        group = [r for r in rows if r["stage"] == str(stage)]
        if not group:
            raise ValueError(f"Missing requirements for stage {stage}")
        unverified = [
            r["requirement_id"]
            for r in group
            if r["status"] != "tested"
            and not (r["status"] == "not_applicable" and r["blocker"].strip())
        ]
        record = evidence[str(stage)]
        path = record.get("path", "")
        target = (ROOT / path).resolve()
        verified = (
            record.get("status") == "approved"
            and record.get("reviewer", "").strip()
            and target.is_relative_to(ROOT / "docs/release/evidence")
            and target.is_file()
            and target.stat().st_size > 0
            and hashlib.sha256(target.read_bytes()).hexdigest() == record.get("sha256")
        )
        if unverified or not verified:
            results.append(
                {"stage": stage, "open": unverified, "missing_review": None if verified else review}
            )
    return results


def current_scan_issues(recorded, fresh):
    """Compare all findings, including low severity. Timing fields are not significant."""

    def findings(scan):
        keys = ("filename", "line_number", "test_id", "issue_severity", "issue_confidence", "code")
        return sorted(tuple(row[key] for key in keys) for row in scan["results"])

    if fresh.get("errors") or not fresh.get("metrics", {}).get("_totals", {}).get("loc"):
        return ["Current static scan missing or incomplete"]
    if findings(recorded) != findings(fresh):
        return ["Current Bandit findings differ from the reviewed report"]
    return []


def check_current_services():
    # Bandit uses exit code 1 when findings exist. Review them against the tracked report.
    result = subprocess.run(
        [sys.executable, "-m", "bandit", "-q", "-r", "services", "-f", "json"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        timeout=180,
        check=False,
    )
    if result.returncode not in (0, 1):
        return ["Could not run the current static scan"]
    recorded = json.loads((ROOT / "docs/quality/sast.json").read_text())
    try:
        fresh = json.loads(result.stdout)
    except json.JSONDecodeError:
        return ["Current static scan did not return a JSON report"]
    return current_scan_issues(recorded, fresh)


def quality_checks(pins):
    """Fail closed on missing evidence, known findings or a changed dependency graph."""
    from urllib.parse import unquote

    from defusedxml import ElementTree

    base = ROOT / "docs/quality"

    def load(name):
        return json.loads((base / name).read_text())

    issues = []
    scan = load("sast.json")
    if scan.get("errors") or not scan.get("metrics", {}).get("_totals", {}).get("loc"):
        issues.append("Static scan missing or incomplete")
    findings = read("docs/security/findings.csv")
    reviewed = set()
    for row in findings:
        severity, status = row["severity"].upper(), row["status"]
        if not row["review"].strip():
            continue
        if not (
            status == "fixed_and_retested"
            or (status == "reviewed_low" and severity == "LOW")
            or (
                status == "reviewed_constant_sql"
                and severity == "MEDIUM"
                and row["scanner_id"] == "B608"
                and row["path"].startswith("services/api/migrations/versions/")
            )
        ):
            continue
        source = (ROOT / row["path"]).resolve()
        if not source.is_relative_to(ROOT / "services") or not source.is_file():
            issues.append("Static review has no matching service file")
            continue
        if hashlib.sha256(source.read_bytes()).hexdigest() != row.get("source_sha256"):
            issues.append("Static review is stale for " + row["path"])
            continue
        reviewed.add((row["path"], row["line"], row["scanner_id"], severity))
    for result in scan["results"]:
        location = (
            result.get("filename"),
            str(result.get("line_number")),
            result["test_id"],
            result["issue_severity"],
        )
        if location not in reviewed:
            issues.append("Static finding has no matching review: " + result["test_id"])

        if result["issue_severity"] not in {"LOW", "MEDIUM"}:
            issues.append("Unresolved high or unknown static finding: " + result["test_id"])
    if any(
        row["severity"].upper() in {"HIGH", "CRITICAL"} and row["status"] != "fixed_and_retested"
        for row in findings
    ):
        issues.append("A high or critical finding still needs remediation and retesting")
    components = load("python-sbom.json")["components"]
    observed = {(canonical(item["name"]), item["version"]) for item in components}
    if set(pins.items()) != observed:
        issues.append("Python SBOM does not match pinned dependencies")
    lock = json.loads((ROOT / "package-lock.json").read_text())["packages"]
    expected = set()
    for path, package in lock.items():
        if path and not package.get("link"):
            name = package.get("name") or path.split("node_modules/")[-1]
            expected.add(f"pkg:npm/{name}@{package['version']}")
    actual = {unquote(c.get("purl", "")) for c in load("web-sbom.json")["components"]}
    if not expected or expected != actual:
        issues.append("Web SBOM does not match the dependency lock")
    for db in ["api", "postgres"]:
        xml = ElementTree.parse(base / (db + "-tests.xml"))
        required = {
            "test_checkout_replay_refund_balanced",
            "test_last_unit_concurrency_and_no_duplicates",
            "test_tenant_boundary_every_lookup",
            "test_database_blocks_issued_invoice_tampering",
            "test_concurrent_receipt_claim_has_one_owner",
            "test_interstate_fractional_rounding_and_discount",
            "test_single_page_pdf_raster_and_expiring_owner_preview",
            "test_attachment_cleanup_is_restartable_and_retracts_access",
            "test_reviewed_item_warranty_proof_revision_and_private_export",
            "test_subscription_consent_calendar_job_delivery_and_cancellation",
            "test_field_evidence_binds_raster_coordinates_confidence_and_checked_amounts",
            "test_commit_before_receipt_revocation_response",
            "test_commit_failure_cannot_acknowledge_a_write",
            "test_concurrent_coupon_limits_scope_replay_and_return",
            "test_campaign_budget_snapshot_withdrawal_pause_cancel_and_frequency",
            "test_reward_link_preferences_feedback_attribution_and_delete",
        }
        if db == "postgres":
            required.add("test_postgres_rls_without_owner_bypass")
            required.add("test_runtime_role_checkout_and_consumer_claim")
        else:
            required.add("test_recovery_preserves_ledger_and_private_files")
        passed = {
            case.get("name")
            for case in xml.iter("testcase")
            if case.find("failure") is None
            and case.find("error") is None
            and case.find("skipped") is None
        }
        if not required <= passed or list(xml.iter("failure")) or list(xml.iter("error")):
            issues.append(db + " correctness and isolation evidence is incomplete")
    restore = load("restore-drill.json")
    if not all(
        restore.get(k, {}).get("identical") is True and restore[k]["rows"] > 0
        for k in ("invoices", "stock_movements", "journals")
    ):
        issues.append("SQLite restore comparison failed")
    postgres = (base / "postgres-restore.txt").read_text()
    # The API readiness probe and the restore drill must agree on the deployed revision.
    entrypoint = ROOT / "services/api/grove/main.py"
    schema = re.findall(r'^SCHEMA = "(\d+)"$', entrypoint.read_text(), re.MULTILINE)
    migrations = re.findall(r"^Migration (.*)$", postgres, re.MULTILINE)
    policy_counts = re.findall(r"^(.*) public schema policies$", postgres, re.MULTILINE)
    restored = set(re.findall(r"^(\w+) [1-9]\d* rows matched$", postgres, re.MULTILINE))
    if (
        not {
            "invoices",
            "stock_movements",
            "journals",
            "bank_entries",
            "wallet_receipts",
            "account_security",
            "audit_events",
            "outbox",
            "products",
            "reminders",
            "split_plans",
            "split_events",
            "wallet_profiles",
            "care_records",
            "delivery_clock",
            "wallet_alerts",
            "private_actions",
            "customers",
            "contact_channels",
            "customer_events",
            "consents",
            "conversations",
            "reward_links",
            "sponsored_offers",
            "integration_status",
            "campaigns",
            "campaign_reviews",
            "local_deliveries",
            "work_ticks",
            "expense_rules",
            "expense_allocations",
            "wallet_members",
            "wallet_grants",
            "organizations",
            "devices",
            "service_credentials",
            "provision_actions",
        }
        <= restored
        or len(schema) != 1
        or migrations != schema
        or policy_counts != ["93"]
        or "Restored invoice cess and device warranty verified" not in postgres.splitlines()
        or "Restored OCR retry schema verified" not in postgres.splitlines()
    ):
        issues.append("PostgreSQL restore must cover the reviewed schema and private tables")
    return issues


def image_issues(report, manifest):
    images = report.get("images", {})
    if set(images) != {"api", "worker", "web"}:
        return ["Missing container review for one or more runtime images"]
    issues = []
    for name, row in images.items():
        files = {".dockerignore", f"infra/docker/{name}.Dockerfile"}
        if name == "web":
            files.update({"packages/api-client/schema.d.ts", "package.json", "package-lock.json"})
            prefix = ("apps/web/", "packages/client-boundary/")
        else:
            files.add("requirements.lock")
            if name == "api":
                files.add("alembic.ini")
            prefix = "services/api/"
        inputs = {entry["path"]: entry["sha256"] for entry in manifest
                  if entry["path"] in files or entry["path"].startswith(prefix)}
        digest = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        required = {"alpine", "node-pkg" if name == "web" else "python-pkg"}
        if not files.issubset(inputs) or digest != row.get("inputs_sha256"):
            issues.append(f"Stale container review for {name}")
        if not required.issubset(row.get("types", [])) or not (
            re.fullmatch(r"sha256:[0-9a-f]{64}", row.get("image_id", ""))
            and re.fullmatch(r"[0-9a-f]{64}", row.get("report_sha256", ""))
        ):
            issues.append(f"Incomplete scanner coverage for {name}")
        if any(row.get("counts", {}).get(level) != 0 for level in ("CRITICAL", "HIGH")):
            issues.append(f"Container findings require remediation or independent review for {name}")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report", action="store_true", help="Report open gates during development"
    )
    parser.add_argument(
        "--ci",
        action="store_true",
        help="Check source and audit evidence without approving release",
    )
    parser.add_argument("--json", action="store_true", help="List individual requirement IDs")
    args = parser.parse_args()
    pins = check_licenses()
    evidence = json.loads((ROOT / "docs/release/reviews.json").read_text())
    from stage_plan import reconcile

    rows = read("docs/requirements/traceability.csv")
    reconcile(ROOT / "docs/research/input", rows)
    gaps = blockers(rows, evidence)
    issues = quality_checks(pins)
    pending_notices = check_client_notices()
    audit = json.loads((ROOT / "docs/quality/python-audit.json").read_text())
    scanned = {canonical(d["name"]): d.get("version") for d in audit["dependencies"]}
    if any(scanned.get(k) != v for k, v in pins.items()):
        issues.append("Python audit does not cover current pins")
    if any(d.get("vulns") or d.get("skip_reason") for d in audit["dependencies"]):
        issues.append("Python audit requires review")
    if json.loads((ROOT / "docs/quality/npm-audit.json").read_text())["metadata"][
        "vulnerabilities"
    ]["total"]:
        issues.append("Web audit requires review")
    if any(
        r["status"] not in ("matches_notice_inventory", "project_license", "sdk_root_notice")
        for r in read("docs/compliance/mobile-lock-review.csv")
    ):
        issues.append("Mobile dependencies require review")
    if args.ci:
        issues.extend(check_current_services())
        print(f"Matched Python, web and mobile inventories. {pending_notices} open web notices.")
        if issues:
            raise SystemExit("\n".join(issues))
        return
    image_report = json.loads((ROOT / "docs/quality/container-scan.json").read_text())
    manifest = json.loads((ROOT / "release/source-manifest.json").read_text())
    issues.extend(image_issues(image_report, manifest))
    if pending_notices:
        noun = "entry" if pending_notices == 1 else "entries"
        issues.append(f"Web license inventory contains {pending_notices} {noun} awaiting review")
    if args.json:
        print(
            json.dumps(
                {"pinned_dependencies": len(pins), "issues": issues, "stages": gaps}, indent=2
            )
        )
    else:
        print(f"Matched {len(pins)} Python pins to notice records.")
        for gap in gaps:
            print(
                f"Stage {gap['stage']:02} · {len(gap['open'])} requirements open · {gap['missing_review'] or 'review recorded'}"
            )
        for issue in issues:
            print(issue)
        print(
            "BLOCKED"
            if gaps or issues
            else "Evidence recorded. Independent approval still required."
        )
    if (gaps or issues) and not args.report:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
