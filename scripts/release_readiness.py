"""Validate component evidence and report blockers across all fourteen stages.

This tool can deny a release. It cannot approve or publish one.
"""

import argparse
import csv
import hashlib
import json
import re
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
    for result in scan["results"]:
        if result["issue_severity"] not in {"LOW", "MEDIUM"}:
            issues.append("Unresolved high or unknown static finding: " + result["test_id"])
    if any(
        row["severity"].upper() in {"HIGH", "CRITICAL"} and row["status"] != "fixed_and_retested"
        for row in read("docs/security/findings.csv")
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
        }
        if db == "postgres":
            required.add("test_postgres_rls_without_owner_bypass")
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
    restored = set(re.findall(r"^(\w+) [1-9]\d* rows matched$", postgres, re.MULTILINE))
    if (
        not {
            "invoices",
            "stock_movements",
            "journals",
            "bank_entries",
            "wallet_receipts",
            "account_security",
        }
        <= restored
        or "Migration 0012" not in postgres
        or "34 public schema policies" not in postgres
    ):
        issues.append("PostgreSQL restore must cover the reviewed schema and private tables")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report", action="store_true", help="Report open gates during development"
    )
    parser.add_argument("--json", action="store_true", help="List individual requirement IDs")
    args = parser.parse_args()
    pins = check_licenses()
    evidence = json.loads((ROOT / "docs/release/reviews.json").read_text())
    gaps = blockers(read("docs/requirements/traceability.csv"), evidence)
    issues = quality_checks(pins)
    pending_notices = sum(
        r["status"] == "manual_review_pending" for r in read("docs/compliance/web-dependencies.csv")
    )
    if pending_notices:
        issues.append(f"Web license inventory contains {pending_notices} entries awaiting review")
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
