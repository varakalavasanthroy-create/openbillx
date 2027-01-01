"""Reproducible inventory and contract checks. No external approval is implied."""

import csv
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from pathlib import Path

from grove.main import app

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def rows(filename):
    with (DOCS / filename).open(newline="") as f:
        return list(csv.DictReader(f))


def content(path):
    return (DOCS / path).read_text()


def test_report_inventoried_without_splitting_entities():
    raw = next((DOCS / "research/input").glob("Open_Source*.md")).read_bytes()
    assert (
        hashlib.sha256(raw).hexdigest() == json.loads(content("research/provenance.json"))["sha256"]
    )
    lines = raw.decode().splitlines()
    index = rows("research/source-index.csv")
    assert Counter(r["kind"] for r in index) == {"url": 695, "heading": 55, "table": 24}
    for record in index:
        original = lines[int(record["source_line"]) - 1]
        key = record["section"] if record["kind"] == "heading" else record["value"]
        assert key and key in original
    companies = rows("research/competitors.csv")
    assert [x["competitor_id"] for x in companies] == ["B000"] + [f"C{i:03}" for i in range(1, 69)]
    for i, r in enumerate(companies[1:], 1):
        assert int(lines[int(r["source_line"]) - 1].split("|")[1]) == i
    assert companies[0]["urls"].startswith("https://billbox.co.in")
    assert companies[-1]["name"] == "Crater / InvoiceShelf"


def test_benchmark_and_historical_scope():
    targets = {r["requirement_id"] for r in rows("requirements/traceability.csv")}
    entries = rows("research/benchmark.csv")
    assert [int(r["area"]) for r in entries] == list(range(1, 30))
    for row in entries:
        assert row["requirement_id"] in targets and row["targets"]
        assert row["reported_status"] and row["independent_status"] and row["observation"]
    assert entries[27]["independent_status"] == "unverified"
    profiles = rows("research/profiles.csv")
    assert len(profiles) == 69
    assert {p["competitor_id"] for p in profiles if p["relationship"] == "lesson"} == {
        "C002",
        "C006",
        "C068",
    }
    for row in profiles:
        doc = content(f"research/competitors/{row['competitor_id']}.md")
        assert row["limits"] and row["observation"] in doc and row["requirement_id"] in doc
        assert "next validation" in doc.lower() and row["retrieved_utc"]
    scope = content("requirements/prd.md")
    assert all(
        term in scope
        for term in (
            "**parity**",
            "**adopt**",
            "**address**",
            "Lending",
            "card issuance",
            "bank operation",
        )
    )


def test_domain_keys_and_story_decisions():
    keys = {r["requirement_id"] for r in rows("requirements/traceability.csv")}
    for r in rows("requirements/domain-keys.csv"):
        assert r["requirement_id"] in keys and r["alias"] not in keys
        keys.add(r["alias"])
    for name in (
        "BILL POS GST INV CRM MKT LOY WAL EXP PAY ACC AI I18N ADM INT SEC OPS WEB MOB VERT".split()
    ):
        assert any(re.fullmatch(f"REQ-{name}-[0-9]{{3}}", key) for key in keys)
    priorities = rows("requirements/priorities.csv")
    gaps = rows("requirements/gap-matrix.csv")
    assert [r["gap_id"] for r in priorities] == [g["gap_id"] for g in gaps] and len(gaps) == 15
    assert [g["priority"] for g in gaps] == ["P0"] * 4 + ["P1"] * 5 + ["P2"] * 4 + ["P3"] * 2
    stories = ""
    for item, gap in zip(priorities, gaps, strict=True):
        assert all(item.values()) and 1 <= int(item["dependency"]) <= 14
        story = content("requirements/user-stories/" + gap["gap_id"] + ".md")
        assert gap["requirement_id"] in story and gap["acceptance"] in story
        assert all(
            word in story.lower()
            for word in (
                "as a",
                "when",
                "accessibility",
                "permission",
                "precondition",
                "applies to",
            )
        )
        stories += story
    for persona in (
        "merchant owner",
        "cashier",
        "accountant",
        "store manager",
        "consumer",
        "support specialist",
        "platform administrator",
        "integrator",
    ):
        assert persona in stories


def test_stage_order_risks_and_ownership():
    stages = rows("implementation/milestones.csv")
    assert [int(row["stage"]) for row in stages] == list(range(1, 15))
    done = set()
    for row in stages:
        assert set(filter(None, row["depends"].split(";"))) <= done
        assert (
            row["priority"] in {"P0", "P1", "P2", "P3"} and row["owner"] and len(row["exit"]) >= 45
        )
        done.add(row["stage"])
    assert set(stages[-1]["depends"].split(";")) == done - {"14"}
    assert len(re.findall(r"^\| P[01] ", content("implementation/risk-register.md"), re.M)) >= 7
    scope = content("requirements/prd.md")
    assert all(
        event in scope
        for event in (
            "tenant.created",
            "membership.revoked",
            "consent.changed",
            "invoice.issued",
            "P1–P3",
        )
    )
    assert all(
        word in content("requirements/glossary.md").lower()
        for word in ("invoice", "receipt", "tenant", "payment", "consumer", "provisional sale")
    )
    assert all(
        term in content("requirements/nonfunctional.md")
        for term in ("99.5%", "p95", "24 hours", "reconciled")
    )


def test_weighted_component_decisions():
    weights = dict(license=25, fit=25, security=20, maintainability=15, portability=10, cost=5)
    candidates = rows("architecture/component-matrix.csv")
    areas = Counter(r["job"] for r in candidates)
    assert len(areas) >= 16 and min(areas.values()) >= 2
    for c in candidates:
        assert c["decision"] and sum(w * int(c[k]) for k, w in weights.items()) == round(
            100 * float(c["weighted_score"])
        )
    assert {
        "Next.js",
        "Flutter",
        "React Native",
        "separate native clients",
        "PostgreSQL",
        "SQLite",
        "Tesseract",
        "FastAPI",
    } <= {c["option"] for c in candidates}
    policies = content("architecture/dependency-audit.md")
    assert all(
        s in policies
        for s in (
            "Alembic",
            "Cairo",
            "transactional SQL queue",
            "stable key",
            "critical security",
            "license permission",
        )
    )


def test_service_and_mobile_entry_points(client):
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200
    assert client.get("/api/v1/me").status_code == 401
    assert "/api/v1/auth/login" in app.openapi()["paths"]
    for name in ("merchant", "consumer"):
        appdir = ROOT / "apps" / ("mobile-" + name)
        identity = "dev.openbillx." + name
        assert identity in (appdir / "android/app/build.gradle.kts").read_text()
        assert identity in (appdir / "ios/Runner.xcodeproj/project.pbxproj").read_text()
        assert "testWidgets" in (appdir / "test/widget_test.dart").read_text()
        assert "All tests passed!" in content("quality/mobile/" + name + "-tests.log")
    assert (ROOT / "apps/web/app/page.tsx").is_file()


def test_demo_fixture_refuses_overrides_and_preserves_source(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        from dev_fixture import fixture
        from recovery import restore, snapshot
    finally:
        sys.path.pop(0)
    import pytest

    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(ValueError):
        fixture()
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///unrelated.db")
    with pytest.raises(ValueError):
        fixture()
    for key in ("DATABASE_URL", "TEST_DATABASE_URL"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("SEED_PASSWORD", "local-temporary-fixture-password")
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    source = fixture()
    assert source.parent == tmp_path
    before = snapshot(source / "grove.db", source / "documents", tmp_path / "backup")
    after = restore(tmp_path / "backup", tmp_path / "restored")
    assert before == after and before["rows"]["stock_movements"] == 5
    with sqlite3.connect(tmp_path / "restored/grove.db") as db:
        assert db.execute("SELECT count(*) FROM products").fetchone() == (5,)
        assert db.execute("SELECT sum(quantity) FROM stock_movements").fetchone() == (250,)
    with pytest.raises(FileExistsError):
        restore(tmp_path / "backup", tmp_path / "restored")


def test_operator_and_vendor_contracts():
    for path in (
        "README.md",
        "AGENTS.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "LICENSE",
        "NOTICE",
        ".env.example",
        ".gitignore",
    ):
        assert (ROOT / path).is_file()
    for line in (ROOT / ".env.example").read_text().splitlines():
        if re.search(r"(PASSWORD|SECRET|KEY)=", line):
            assert line.endswith("=")
    docker = (ROOT / "compose.yaml").read_text()
    assert (
        "127.0.0.1:3000:3000" in docker and "internal: true" in docker and "5432:5432" not in docker
    )
    assert docker.count("healthcheck:") == 4
    assert docker.count("grove_runtime:") == 2 and "documents:/app/data/documents:ro" in docker
    for service in ("api", "web"):
        for line in (ROOT / f"infra/docker/{service}.Dockerfile").read_text().splitlines():
            if line.startswith("FROM "):
                assert re.search(r"@sha256:[a-f0-9]{64}", line)
    contract = content("integrations/pos-compatibility.md")
    assert all(
        x in contract
        for x in (
            "Tally",
            "Marg",
            "Petpooja",
            "GoFrugal",
            "CSV",
            "JSON",
            "Linux",
            "Windows",
            "macOS",
        )
    )
    assert contract.count("No native version verified") == 4


def test_threats_have_named_owners():
    document = content("security/threat-model.md")
    assert "flowchart LR" in document and document.count("subgraph") >= 3
    cases = [line.split("|")[1:-1] for line in document.splitlines() if line.startswith("| ")][1:]
    assert len(cases) == len({case[0] for case in cases}) == 13
    for risk, likelihood, impact, owner, control in cases:
        assert likelihood.strip() in {"High", "Medium", "Low"} and impact.strip() in {
            "High",
            "Medium",
            "Low",
        }
        assert risk.strip() and owner.strip() and len(control) > 60


def test_release_guidance_and_independent_branding():
    readme = (ROOT / "README.md").read_text()
    assert all(
        phrase in readme
        for phrase in (
            "Quick start",
            "Architecture",
            "no affiliation",
            "paid provider",
            "limits",
            "Android",
            "iOS",
        )
    )
    for shot in ("tea-dashboard.png", "tea-receipt.png"):
        assert shot in readme and (DOCS / "images" / shot).read_bytes().startswith(b"\x89PNG")
    publication = content("release/publication-checklist.md")
    assert (
        "gh pr checks 4" in publication
        and "gh release create" in publication
        and "--draft" in publication
    )
    assert "make production-check" in content("ops/deploy.md")
    assert "synthetic" in content("user/staging-demo.md").lower()
    subprocess.run([sys.executable, str(ROOT / "scripts/check_docs.py")], check=True, cwd=ROOT)


def test_plan_preserves_original_scope_and_detects_tracking_drift(tmp_path, monkeypatch):
    import pytest

    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from stage_plan import parse_stage, reconcile

    prompts = DOCS / "research/input"
    tracker = rows("requirements/traceability.csv")
    stages = reconcile(prompts, tracker)
    plan = content("requirements/completion-plan.md")
    assert len(stages) == 14 and sum(len(s.ids()) for s in stages) == 141
    assert sum(len(s.deliverables) for s in stages) == 73
    assert sum(len(s.cases) for s in stages) == 53
    for stage in stages:
        assert stage.gate in plan
        assert all(item in plan for item in stage.deliverables + stage.cases)
    original = next(r for r in tracker if r["requirement_id"] == "REQ-S05-001")
    others = [r for r in tracker if r is not original]
    for replacement in (
        [],
        [original, original],
        [dict(original, requirement="Only part of the original task")],
        [dict(original, stage="3")],
        [dict(original, source_file=stages[0].source)],
        [original, dict(original, requirement_id="REQ-S05-099")],
    ):
        with pytest.raises(ValueError, match="REQ-S05-"):
            reconcile(prompts, others + replacement)

    first = stages[0]
    fixture = tmp_path / first.source
    source = (prompts / first.source).read_text()
    for mandatory in (first.deliverables[0], first.cases[0], first.gate):
        fixture.write_text(source.replace(mandatory, ""))
        with pytest.raises(ValueError):
            parse_stage(fixture, 1)


def test_review_matrix_all_sources_and_evidence():
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        from review_matrix import check
    finally:
        sys.path.pop(0)
    check()
    requirements = rows("requirements/review-matrix.csv")
    links = rows("requirements/source-matrix.csv")
    assert len(requirements) == len(rows("requirements/traceability.csv")) >= 203
    assert {row["source_id"] for row in links} == {"B000"} | {f"C{i:03}" for i in range(1, 69)} | {
        f"GAP-{i:03}" for i in range(1, 16)
    }
    assert all(row["test_ids"] or row["blocker"] for row in requirements + links)
    assert all(row["live_verified"] == "no" for row in requirements + links)


def test_role_expiry_disable_and_tenant_switch(client, shop):
    from conftest import register
    from grove.auth import database
    from sqlalchemy import text

    owner, store, _, _ = shop
    staff = register(client, "employee@example.test", "Separate shop")

    def invite():
        return client.post(
            "/api/v1/invitations",
            headers=owner,
            json={"email": "employee@example.test", "role": "support", "store_ids": [store["id"]]},
        ).json()["token"]

    def apply(statement):
        handle = app.dependency_overrides[database]()
        db = next(handle)
        try:
            db.execute(text(statement))
            db.commit()
        finally:
            handle.close()

    first = invite()
    apply("UPDATE invitations SET expires_at=1")
    join = "/api/v1/memberships/join"
    assert client.post(join, headers=staff, json={"token": first}).status_code == 400
    member = client.post(join, headers=staff, json={"token": invite()}).json()
    as_staff = {**staff, "X-Tenant": member["tenant_id"]}
    assert client.get("/api/v1/stores", headers=as_staff).json()[0]["id"] == store["id"]
    assert client.get("/api/v1/stores", headers=staff).json()[0]["id"] != store["id"]
    assert client.get("/api/v1/memberships", headers=as_staff).status_code == 403
    apply("UPDATE users SET disabled=true WHERE email='employee@example.test'")
    for h in (staff, as_staff):
        assert client.get("/api/v1/stores", headers=h).status_code == 401
    assert client.get("/api/v1/stores", headers=owner).status_code == 200
    roles = " ".join(row["actor"] for row in rows("architecture/permissions-matrix.csv"))
    assert all(
        s in roles
        for s in (
            "owner",
            "manager",
            "inventory",
            "cashier",
            "accountant",
            "support",
            "consumer",
            "platform admin",
        )
    )


def test_link_expiry_and_rotation(client, shop, monkeypatch):
    import time
    from types import SimpleNamespace

    from grove import http_helpers
    from grove.routers import pos
    from test_workflows import checkout

    h, _, _, sale = shop
    now = int(time.time())
    clock = SimpleNamespace(time=lambda: now, monotonic=time.monotonic)
    monkeypatch.setattr(pos, "time", clock)
    monkeypatch.setattr(http_helpers, "time", clock)
    monkeypatch.setattr(pos, "RECEIPT_TTL", 90)
    invoice = checkout(client, h, sale)
    token = invoice["receipt_token"]
    assert len(token) >= 40 and invoice["receipt_expires"] == now + 90

    def check(key):
        response = client.get("/api/v1/receipts/" + key)
        assert "no-store" in response.headers["cache-control"]
        assert "no-referrer" in response.headers["referrer-policy"]
        return response

    assert check(token).is_success
    now += 90
    assert check(token).status_code == 404
    assert check(token).json() == check("unknown").json()
    link = "/api/v1/invoices/" + invoice["id"] + "/receipt-link"
    new = client.post(link, headers=h).json()["receipt_token"]
    assert new != token and check(new).is_success and check(token).status_code == 404
    assert client.delete(link, headers=h).is_success
    assert check(new).status_code == 404


def test_segment_refresh_job_scope_and_audit(client, shop):
    import pytest
    from conftest import register
    from grove.auth import database
    from sqlalchemy import text

    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        from refresh_segments import refresh
    finally:
        sys.path.pop(0)
    owner, store, _, _ = shop
    for name in ["Recent", "Frequent"]:
        assert client.post(
            "/api/v1/segments",
            headers=owner,
            json={
                "name": name,
                "days": 30,
                "rules": [{"field": "frequency", "operator": "at_least", "value": 1}],
            },
        ).is_success
    token = owner["Authorization"].removeprefix("Bearer ")
    assert refresh(client, store["tenant_id"], token) == 2
    other = register(client, "outside@example.test")
    with pytest.raises(RuntimeError, match="403"):
        refresh(client, store["tenant_id"], other["Authorization"].removeprefix("Bearer "))
    handle = app.dependency_overrides[database]()
    db = next(handle)
    try:
        assert (
            db.scalar(text("select count(*) from audit_events where action='segment.refresh'")) == 2
        )
    finally:
        handle.close()


def test_contribution_and_release_policy():
    for name in [
        "GOVERNANCE.md",
        "SECURITY.md",
        "CODE_OF_CONDUCT.md",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        ".github/pull_request_template.md",
        ".github/ISSUE_TEMPLATE/bug.md",
        ".github/ISSUE_TEMPLATE/feature.md",
    ]:
        assert (ROOT / name).read_text().strip()
    assert "semantic versioning" in (ROOT / "GOVERNANCE.md").read_text()
    assert all(
        term in (ROOT / "CONTRIBUTING.md").read_text()
        for term in ["Apache-2.0", "Translations", "Dependency changes", "screen reader"]
    )


def test_gap_scenarios_and_operations_coverage():
    scenarios = rows("requirements/acceptance-cases.csv")
    assert len(scenarios) == len({r["exercise"] for r in scenarios}) == 15
    assert [case["gap_id"] for case in scenarios] == [
        g["gap_id"] for g in rows("requirements/gap-matrix.csv")
    ]
    assert all(all(s.values()) and len(s["expected"]) > 45 for s in scenarios)
    requirements = {
        "ops/deploy.md": [
            "residency",
            "renewal",
            "replica",
            "object storage",
            "rotation",
            "rollback",
            "withdrawal",
        ],
        "ops/privacy-template.md": ["lawful basis", "takes effect", "complaint", "retention"],
        "ops/monitoring.md": ["offsite", "certificate", "worker", "readiness"],
        "developer/guide.md": [
            "httpx",
            "OpenAPI",
            "Windows",
            "macOS",
            "Linux",
            "Thermal printer",
            "TypeScript",
            "Flutter",
            "weights",
            "sandbox",
        ],
        "user/guide.md": [
            "handover",
            "mobile",
            "loyalty",
            "offline",
            "screen reader",
            "Hindi",
            "Accounting",
            "campaign",
            "warranty",
            "consumer",
        ],
        "architecture/accounting-posting-rules.md": [
            "opening equity",
            "liabilities",
            "receivable",
            "Discounts",
            "refund",
            "inventory",
            "supplier",
            "tax",
        ],
    }
    for doc, terms in requirements.items():
        for term in terms:
            assert term.lower() in content(doc).lower(), (doc, term)


def test_readiness_tracks_the_current_migration():
    from alembic.script import ScriptDirectory
    from grove.main import SCHEMA

    assert SCHEMA == ScriptDirectory(str(ROOT / "services/api/migrations")).get_current_head()
