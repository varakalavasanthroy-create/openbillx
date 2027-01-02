import importlib.util
from pathlib import Path

import pytest

path = Path(__file__).resolve().parents[1] / "scripts/release_readiness.py"
spec = importlib.util.spec_from_file_location("release_readiness", path)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def test_release_evidence_is_required_for_every_stage(tmp_path, monkeypatch):
    assert len(release.check_licenses()) > 0
    monkeypatch.setattr(release, "ROOT", tmp_path)
    statuses = {
        str(i): {"status": "approved", "reviewer": "test", "path": "outside", "sha256": "a" * 64}
        for i in range(1, 15)
    }
    rows = [{"stage": str(i), "requirement_id": str(i), "status": "tested"} for i in range(1, 15)]
    assert len(release.blockers(rows, statuses)) == 14
    evidence = tmp_path / "docs/release/evidence"
    evidence.mkdir(parents=True)
    proof = evidence / "fixture.txt"
    proof.write_bytes(b"synthetic evidence")
    statuses["1"].update(
        path=str(proof.relative_to(tmp_path)),
        sha256=release.hashlib.sha256(proof.read_bytes()).hexdigest(),
    )
    assert len(release.blockers(rows, statuses)) == 13
    rows[0]["status"] = "in_progress"
    assert release.blockers(rows, statuses)[0]["open"] == ["1"]
    rows[0]["status"] = "tested"
    proof.write_text("changed")
    assert len(release.blockers(rows, statuses)) == 14
    with pytest.raises(ValueError):
        release.blockers(rows[1:], statuses)
    del statuses["1"]
    with pytest.raises(ValueError):
        release.blockers(rows, statuses)


def test_backup_envelope_integrity_and_no_overwrite(tmp_path):
    import secrets

    if not Path("/usr/bin/gpg").is_file():
        pytest.skip("Linux operator utility requires GnuPG")
    spec = importlib.util.spec_from_file_location(
        "backup_envelope", path.with_name("backup_envelope.py")
    )
    envelope = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(envelope)
    archive = tmp_path / "archive.dump"
    sealed = tmp_path / "archive.gpg"
    output = tmp_path / "opened.dump"
    key = tmp_path / "key"
    archive.write_bytes(b"synthetic backup" * 8192)
    for name in ["key", "wrong"]:
        f = tmp_path / name
        f.write_text(secrets.token_urlsafe(48))
        f.chmod(0o600)
    envelope.process("seal", archive, sealed, key)
    assert b"synthetic backup" not in sealed.read_bytes()
    with pytest.raises(ValueError):
        envelope.process("open", sealed, output, tmp_path / "wrong")
    assert not output.exists()
    envelope.process("open", sealed, output, key)
    assert output.read_bytes() == archive.read_bytes()
    assert output.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        envelope.process("open", sealed, output, key)
    output.unlink()
    sealed.write_bytes(sealed.read_bytes()[:-10])
    with pytest.raises(ValueError):
        envelope.process("open", sealed, output, key)
    assert not output.exists()
    key.chmod(0o644)
    with pytest.raises(ValueError):
        envelope.process("seal", archive, output, key)


def test_release_rejects_stale_inventories_and_incomplete_drills(tmp_path, monkeypatch):
    import json
    import shutil

    quality = tmp_path / "docs/quality"
    quality.mkdir(parents=True)
    pins = release.check_licenses()
    for name in (
        "web-sbom.json",
        "python-sbom.json",
        "sast.json",
        "api-tests.xml",
        "postgres-tests.xml",
        "restore-drill.json",
        "postgres-restore.txt",
    ):
        shutil.copyfile(release.ROOT / "docs/quality" / name, quality / name)
    shutil.copyfile(release.ROOT / "package-lock.json", tmp_path / "package-lock.json")
    (tmp_path / "docs/security").mkdir()
    shutil.copyfile(
        release.ROOT / "docs/security/findings.csv", tmp_path / "docs/security/findings.csv"
    )
    entrypoint = Path("services/api/grove/main.py")
    (tmp_path / entrypoint).parent.mkdir(exist_ok=True, parents=True)
    shutil.copyfile(release.ROOT / entrypoint, tmp_path / entrypoint)
    for row in release.read("docs/security/findings.csv"):
        source = tmp_path / row["path"]
        source.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(release.ROOT / row["path"], source)
    monkeypatch.setattr(release, "ROOT", tmp_path)
    assert not release.quality_checks(pins)
    policy = tmp_path / "services/api/migrations/versions/0017_identity_scope.py"
    original = policy.read_bytes()
    policy.write_bytes(original + b"\n")
    assert any("review is stale" in error for error in release.quality_checks(pins))
    policy.write_bytes(original)
    reviews = tmp_path / "docs/security/findings.csv"
    contents = reviews.read_text()
    reviews.write_text(contents.replace("reviewed_constant_sql", "reviewed_low"))
    assert any("no matching review" in error for error in release.quality_checks(pins))
    reviews.write_text(contents)
    assert not release.quality_checks(pins)
    drill = quality / "postgres-restore.txt"
    complete = drill.read_text()
    for item in (
        "audit_events",
        "wallet_profiles",
        "delivery_clock",
        "private_actions",
        "wallet_grants",
        "expense_allocations",
        "organizations",
        "devices",
        "service_credentials",
        "provision_actions",
        "sponsored_offers",
    ):
        drill.write_text(complete.replace(item, "other"))
        assert any("PostgreSQL restore" in error for error in release.quality_checks(pins))
    for changed in (
        complete.replace("Migration 0024", "Migration 0023"),
        complete + "Migration 0022\n",
        complete.replace("93 public", "193 public"),
        complete + "193 public schema policies\n",
        complete.replace("Restored invoice cess and device warranty verified", ""),
        complete.replace("Restored OCR retry schema verified", ""),
    ):
        assert changed != complete
        drill.write_text(changed)
        assert any("PostgreSQL restore" in error for error in release.quality_checks(pins))
    drill.write_text(complete)
    for name in ("web", "python"):
        target = quality / (name + "-sbom.json")
        report = json.loads(target.read_text())
        report["components"].pop()
        target.write_text(json.dumps(report))
    target = quality / "sast.json"
    data = json.loads(target.read_text())
    data["results"][0]["line_number"] += 1000
    target.write_text(json.dumps(data))
    assert any("no matching review" in error for error in release.quality_checks(pins))
    data["results"].append({"test_id": "synthetic", "issue_severity": "HIGH"})
    target.write_text(json.dumps(data))
    (quality / "restore-drill.json").write_text("{}")
    (quality / "postgres-restore.txt").write_text("Migration 0021")
    (quality / "api-tests.xml").write_text("<testsuite/>")
    (quality / "postgres-tests.xml").write_text(
        "<testsuite><testcase><skipped/></testcase></testsuite>"
    )
    errors = " ".join(release.quality_checks(pins))
    for reason in (
        "Web SBOM",
        "Python SBOM",
        "synthetic",
        "SQLite restore",
        "PostgreSQL restore",
        "api correctness",
        "postgres correctness",
    ):
        assert reason in errors


def test_client_lock_coverage_cannot_drop_or_replace_notices(tmp_path, monkeypatch):
    import shutil

    assert release.check_client_notices() >= 0
    files = [
        "docs/compliance/web-dependencies.csv",
        "docs/compliance/mobile-lock-review.csv",
        "apps/mobile-merchant/pubspec.lock",
        "apps/mobile-consumer/pubspec.lock",
        "package-lock.json",
        "LICENSE",
    ]
    extra = "docs/compliance/web-notices"
    shutil.copytree(release.ROOT / extra, tmp_path / extra)
    for item in files:
        target = tmp_path / item
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(release.ROOT / item, target)
    monkeypatch.setattr(release, "ROOT", tmp_path)
    web = tmp_path / files[0]
    original = web.read_text()
    web.write_text(original.splitlines()[0] + "\n")
    with pytest.raises(ValueError, match="Web notice inventory"):
        release.check_client_notices()
    web.write_text(original)
    notice = next((tmp_path / extra).glob("*.txt"))
    text = notice.read_bytes()
    notice.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed archived web notice"):
        release.check_client_notices()
    notice.write_bytes(text)
    package_lock = tmp_path / "package-lock.json"
    lock = package_lock.read_text()
    package_lock.write_text(lock.replace('"resolved": "apps/web"', '"resolved": "elsewhere"'))
    with pytest.raises(ValueError, match="Unexpected web workspace"):
        release.check_client_notices()
    package_lock.write_text(lock)
    app = tmp_path / files[3]
    data = app.read_text()
    app.write_text(data.replace("https://pub.dev", "https://example.test", 1))
    with pytest.raises(ValueError, match="Mobile archive mismatch"):
        release.check_client_notices()
    app.write_text(data.replace("../../packages/mobile-core", "../../other"))
    with pytest.raises(ValueError, match="mobile project path"):
        release.check_client_notices()


def test_ci_workflows_keep_checks_unprivileged_and_pinned():
    import re

    import yaml

    root = release.ROOT
    workflows = root / ".github/workflows"
    commands = []
    for workflow in workflows.glob("*.yml"):
        raw = workflow.read_text()
        config = yaml.safe_load(raw)
        assert config["permissions"] == {"contents": "read"}
        assert "pull_request_target" not in raw
        secrets = re.compile(r"\bsecrets\s*[.\[]", re.I)
        packages = workflow.name == "release-artifacts.yml"
        if packages:
            triggers = config.get("on", config.get(True))
            assert triggers["push"] == {"tags": ["v*"]}
            assert set(triggers) == {"push", "pull_request", "workflow_dispatch"}
            assert set(config["jobs"]) == {
                "windows-exe", "android-apk", "ios-simulator", "checksums", "publish",
            }
        else:
            assert not secrets.search(raw)
        # No pull request may obtain a write token, environment or signing material.
        guard = ("github.event_name != 'pull_request' && "
                 "(github.ref_type == 'tag' || github.ref == 'refs/heads/main')")
        expected_secrets = 0
        for name, job in config["jobs"].items():
            if packages and name == "publish":
                assert job["if"] == "github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')"
                assert job["needs"] == "checksums"
                assert job["permissions"] == {"contents": "write"}
                assert "environment" not in job
                assert all("checkout@" not in s.get("uses", "") for s in job["steps"])
            elif workflow.name == "pages.yml" and name == "deploy":
                assert job["if"] == "github.ref == 'refs/heads/main' && github.event_name != 'pull_request'"
                assert job["environment"]["name"] == "github-pages"
                assert job["permissions"] == {"pages": "write", "id-token": "write"}
                assert job["needs"] == "build"
                assert [s["uses"].split("@")[0] for s in job["steps"]] == [
                    "actions/configure-pages", "actions/deploy-pages",
                ]
            else:
                assert "permissions" not in job and "environment" not in job
            for step in job["steps"]:
                for value in step.get("env", {}).values():
                    if secrets.search(str(value)):
                        assert packages
                        expected_secrets += 1
                        if name == "ios-simulator":
                            assert step["if"] == guard
                            assert re.fullmatch(r"\$\{\{ secrets\.[A-Z0-9_]+ \}\}", value)
                        else:
                            assert name in {"windows-exe", "android-apk"}
                            prefix = "${{ " + guard + " && "
                            assert value.startswith(prefix)
                            assert re.fullmatch(r"secrets\.[A-Z0-9_]+ \|\| '' \}\}", value[len(prefix):])
                if "uses" in step:
                    assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", step["uses"])
                    if step["uses"].startswith("actions/checkout@"):
                        assert step["with"]["persist-credentials"] is False
                commands.append(step.get("run", ""))
        assert len(secrets.findall(raw)) == expected_secrets
    for name in (
        "npm run lint:web",
        "npm run test:web",
        "npm run typecheck",
        "npm run build",
        "ruff check",
        "ty check",
        "pytest -q",
        "flutter analyze",
        "flutter test",
        "scripts/check_contracts.py",
        "scripts/check_secrets.sh",
        "npm audit",
        "pip-audit",
        "scripts/release_readiness.py --ci",
    ):
        assert any(name in line for line in commands), name
    checks = yaml.safe_load((workflows / "ci.yml").read_text())
    pos = checks["jobs"]["pos-files"]
    assert set(pos["strategy"]["matrix"]["os"]) == {
        "macos-26",
        "ubuntu-latest",
        "windows-latest",
    }
    pos_commands = [step.get("run", "") for step in pos["steps"]]
    assert any(
        "--only-binary=:all: -c requirements.lock httpx cryptography" in cmd for cmd in pos_commands
    )
    for suite in ["tests/test_pos_files.py", "tests/test_paired_files.py"]:
        assert any(suite in cmd for cmd in pos_commands)
    builds = yaml.safe_load((workflows / "build-artifacts.yml").read_text())
    # PyYAML reads the unquoted workflow key "on" as True.
    triggers = builds.get("on", builds.get(True))
    selector = triggers["workflow_dispatch"]["inputs"]["intel_simulator"]
    assert selector["type"] == "boolean" and selector["default"] is False
    ios = builds["jobs"]["ios-simulator"]
    assert ios["runs-on"] == "macos-26${{ inputs.intel_simulator && '-intel' || '' }}"
    assert "ENABLE_MACOS_BUILDS" in ios["if"]
    assert set(ios["strategy"]["matrix"]["app"]) == {"mobile-merchant", "mobile-consumer"}
    assert any("--simulator --debug --no-codesign" in step.get("run", "") for step in ios["steps"])
    ios_commands = [step.get("run", "") for step in ios["steps"]]
    build = next(i for i, cmd in enumerate(ios_commands) if "flutter build ios" in cmd)
    smoke = next(i for i, cmd in enumerate(ios_commands) if "scripts/smoke_ios.py" in cmd)
    package = next(i for i, cmd in enumerate(ios_commands) if "tar -czf" in cmd)
    assert build < smoke < package
    assert not ios["steps"][smoke].get("continue-on-error", False)
    assert {"scripts/smoke_ios.py", "scripts/check_login.swift"} <= set(triggers["push"]["paths"])
    setup = (root / "docs/mobile/build.md").read_text()
    assert "flutter emulators --launch" in setup and "xcrun simctl boot" in setup


def test_current_service_findings_must_match_reviewed_scan():
    import json

    report = json.loads((release.ROOT / "docs/quality/sast.json").read_text())
    assert not release.current_scan_issues(report, {**report, "generated_at": "later"})
    for change in [
        {"errors": ["scan interrupted"]},
        {"metrics": {}},
        {"results": report["results"][:-1]},
        {"results": report["results"] + [{**report["results"][0], "filename": "changed.py"}]},
    ]:
        assert release.current_scan_issues(report, {**report, **change})


def test_container_gate_requires_current_worker_and_package_coverage():
    import json

    review = json.loads((release.ROOT / "docs/quality/container-scan.json").read_text())
    files = json.loads((release.ROOT / "release/source-manifest.json").read_text())
    assert release.image_issues(review, files) == []
    worker = review["images"].pop("worker")
    assert release.image_issues(review, files)
    review["images"]["worker"] = worker
    assert release.image_issues(review, files + [{"path": "services/api/example.py", "sha256": "f" * 64}])
    worker["counts"]["HIGH"] = 1
    assert release.image_issues(review, files)
    worker["counts"]["HIGH"] = 0
    worker["types"].remove("python-pkg")
    assert release.image_issues(review, files)
