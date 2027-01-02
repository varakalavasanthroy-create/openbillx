import json
from pathlib import Path

from grove.main import app

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT / path).read_text())


def test_contract_and_locale_key_parity(client):
    schema = read("packages/api-client/openapi.json")
    assert schema == app.openapi()
    assert (
        schema["info"]["version"]
        == read("package.json")["version"]
        == read("apps/web/package.json")["version"]
    )
    assert all(url.startswith(("/api/v1/", "/health/")) for url in schema["paths"])
    assert read("package.json")["scripts"]["pretypecheck"] == "node scripts/check_web_contract.mjs"
    assert (ROOT / "packages/api-client/schema.d.ts").is_file()
    english = read("packages/locales/en.json")
    assert {"checkout.sync", "wallet.claim", "account.sign_in"} <= english.keys()
    for lang in ("te", "hi", "ta"):
        region = read(f"packages/locales/{lang}.json")
        assert english.keys() == region.keys()
        assert all(
            isinstance(text, str) and text.strip()
            for key, fallback in english.items()
            if (text := region[key] or fallback) is not None
        )
    invalid = client.post(
        "/api/v1/auth/login", json={"email": "invalid", "password": "example-secret"}
    )
    assert invalid.status_code == 422 and "example-secret" not in invalid.text
    assert all(set(item) == {"loc", "type"} for item in invalid.json()["detail"])
    denied = client.get("/api/v1/me")
    assert denied.status_code == 401 and isinstance(denied.json()["detail"], str)
    assert denied.headers["X-Request-ID"] != invalid.headers["X-Request-ID"]


def test_component_decisions_and_payment_boundaries():
    root = ROOT / "docs"
    decision = (root / "architecture/adr/0004-delivery.md").read_text()
    assert all(
        item in decision
        for item in (
            "capacity",
            "monthly budget",
            "PostgreSQL",
            "Tesseract",
            "Flutter",
            "recovery",
            "SBOM",
            "rollback",
        )
    )
    policy = (root / "compliance/license-policy.md").read_text()
    assert "Screening allowlist" in policy and "explicit owner approval" in policy
    design = (root / "architecture/payment-state-machine.md").read_text()
    for record in (
        "Intent",
        "Attempt",
        "External transaction",
        "Tender allocation",
        "Settlement",
        "Refund",
        "Reconciliation",
        "Webhook event",
    ):
        assert f"| {record} |" in design
    assert "integer paise" in design and "UPI PINs" in design
    from grove import db
    from sqlalchemy import UniqueConstraint

    for table, fields in [
        (db.BankEntry, ("tenant_id", "reference")),
        (db.ProviderEvent, ("provider", "event_hash")),
        (db.SandboxPayment, ("tenant_id", "request_key")),
    ]:
        assert fields in {
            tuple(c.columns.keys())
            for c in table.__table__.constraints
            if isinstance(c, UniqueConstraint)
        }


def test_pinned_workspace_and_integration_contract():
    for directory in (
        "apps/web/app/(admin)",
        "apps/mobile-merchant",
        "apps/mobile-consumer",
        "services/api",
        "services/ai-worker",
        "services/pos-agent",
        "packages/mobile-core/lib",
        "integrations",
        "infra",
        "tests",
        "docs",
    ):
        assert (ROOT / directory).is_dir()
    for path in (
        ".editorconfig",
        "package-lock.json",
        "requirements.lock",
        "apps/mobile-merchant/pubspec.lock",
        "apps/mobile-consumer/pubspec.lock",
        "packages/mobile-core/lib/presentation.dart",
        "packages/mobile-core/lib/wallet_window.dart",
    ):
        assert (ROOT / path).is_file()
    pin = (ROOT / ".python-version").read_text().strip()
    assert f"python-version: '{pin}'" in (ROOT / ".github/workflows/ci.yml").read_text()
    event = read("integrations/lifecycle-event.schema.json")
    assert event.pop("$schema") == "https://json-schema.org/draft/2020-12/schema"
    assert event == app.openapi()["components"]["schemas"]["Change"]
    assert event["additionalProperties"] is False


def test_web_image_includes_generated_contract_before_compilation():
    build, runtime = (ROOT / "infra/docker/web.Dockerfile").read_text().split("\nFROM ", 1)
    schema = "packages/api-client/schema.d.ts"
    assert build.index(f"COPY {schema} ./{schema}") < build.index("RUN npm run build")
    assert schema not in runtime
