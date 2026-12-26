# Developer guide

The API lives under services/api/grove. Models, authorization, schemas and monetary functions are separate files. A checkout commits invoice, stock and journals together. SQLite uses BEGIN IMMEDIATE. PostgreSQL locks the active merchant before financial mutation. Scoped lookups validate ownership. Database triggers protect issued snapshots and append-only stock, consent, points, journal and audit history.

Run make schema to regenerate OpenAPI and TypeScript declarations. Web requests use same-origin rewrites and HTTP-only sessions. Flutter stores bearer sessions in platform secure storage. Outbox rows retain account, merchant and stable request identity. The canonical file agent reads only an explicitly supplied JSON file and uses a private local queue.

Add numbered Alembic migrations and test both empty and previous schema states. Rollback uses an isolated verified backup. Sandbox signing covers exact raw bytes with HMAC-SHA256 and enforces a five-minute replay window. It requires authenticated merchant context and keeps actual money movement disabled.

Windows users can create a venv with py -3.12 -m venv .venv, install with .venv\Scripts\python -m pip install -r requirements.lock, set PYTHONPATH to services/api and run python -m alembic upgrade head. uvloop is excluded on Windows by a lockfile marker. macOS/Linux can use make. Follow docs/mobile/build.md for native work.

## Checking a draft

From a clean checkout run `make bootstrap` followed by `make verify`. The verification target checks the evidence and stage references, local Markdown paths, API definition, generated TypeScript and tracked file checksums. Run it before a build or a screenshot refresh modifies generated files. Use `make schema` for intentional contract changes. Inspect both generated diffs. Package changes require a fresh notice and dependency review.

Run the SQLite, disposable PostgreSQL and browser suites described in the [acceptance report](../release/acceptance-report.md). Resolve both Flutter app lockfiles before refreshing [mobile evidence](../mobile/build.md). A successful app compile alone cannot establish login, offline recovery or store acceptance.

When preparing a new source snapshot, review all staged paths and ensure there are no unrelated unstaged changes. Regenerate `release/source-manifest.json` with `python3 scripts/verify_release.py --write`, stage that manifest and rerun `make verify`. Extract the final source archive in a separate directory and run `python3 scripts/verify_release.py` again there. The checksum list detects changed tracked files. It is unsigned and does not authenticate the origin of an archive.

## Disposable demo and recovery

Run `make bootstrap` once with Python 3.12 and Node 24, then `make up`, `make health` and `make down` to manage the Compose environment. Stopping preserves named volumes. Run `make schema` and `make verify` after contract edits and review both generated files. Set SEED_PASSWORD privately to a fresh test-only passphrase. Keep DATABASE_URL and TEST_DATABASE_URL unset. Run `make reset-dev` or `make seed`. Each invocation creates a new temporary SQLite fixture, upgrades it twice and creates the same five synthetic opening movements. The last line gives its path. Older databases are untouched.

With writes stopped, use a new absolute directory for each destination. Run `make backup-dev FIXTURE=/path/to/demo DESTINATION=/path/to/new-backup` and then `make restore-dev BACKUP=/path/to/new-backup DESTINATION=/path/to/new-restore`. Compare the checksum and movement counts. This developer utility does not back up the PostgreSQL deployment.

On Windows PowerShell with Docker Desktop, run `py -3.12 scripts/configure.py` in a fresh checkout, `docker compose config --quiet`, `docker compose up -d --build --wait`, `docker compose ps` and `docker compose down`. Use WSL2 for the Bash test commands. macOS and Linux operators can use `python3 scripts/configure.py` followed by the same Compose commands. The Linux path was exercised in Cloud. Verify native Windows and macOS tooling separately.

## Contract and module map

The [requirements boundaries](../requirements/prd.md) assign authoritative writers. The browser calls the same-origin API. Inspect [OpenAPI](../../packages/api-client/openapi.json) and the [generated types](../../packages/api-client/schema.d.ts). From a signed-in web session use the existing client for requests. For example, an authorized report reader can call the following with the selected membership's tenant ID.

```ts
import { api } from "./api";
const report = await api<{ value: number; unit: string }>(
  "/analytics/ask?question=net%20sales%20today",
  {},
  tenant,
);
```

A local Python client can exercise the same contract using a short-lived test session. Keep credentials in the environment and out of exception reports.

```python
import os
import httpx
headers = {
    "Authorization": "Bearer " + os.environ["GROVE_ACCESS_TOKEN"],
    "X-Tenant": os.environ["GROVE_TENANT"],
}
with httpx.Client(base_url="http://127.0.0.1:3000", trust_env=False, timeout=10) as client:
    response = client.get("/api/v1/stores", headers=headers)
    response.raise_for_status()
```

### Extending the system

For an input adapter, declare the source schema and conflict owner, supply a synthetic fixture and use the [vendor checklist](../integrations/pos-compatibility.md). Never post stock or invoices directly. For asynchronous events use [consumer acknowledgements](../architecture/receipt-and-insights.md). Follow the [sandbox signature contract](../architecture/webhook-contract.md) exactly. A provider needs its own documented signature, delivery, consent and replay review. Test migrations from a blank database, the last supported version and a restored snapshot. Check generated schema and both databases after each change.

Read the [configuration sample](../../.env.example) for the database, allowed browser origins, private uploads, authentication key, receipt lifetime and optional simulator secret. Never use wildcard credential origins. The default worker uses Tesseract. Set OCR_LANGUAGES to a plus-separated installed set such as eng+hin and verify with `tesseract --list-langs`. Use `PYTHONPATH=services/api .venv/bin/pytest -q tests/test_ocr_agent.py` on the synthetic fixtures. Keep the [model inventory](../research/models.csv) and [dataset inventory](../research/datasets.csv) separate from runtime files. Require a license decision and checksummed, private, consented evaluation corpus before loading any additional weights. Preserve holdouts. No training is required for checkout.

### Compatibility and troubleshooting

| Target | Evidence and recovery |
|---|---|
| Browser | Chromium scenarios include offline reload. A 403 on a mutation calls for a check of the exact origin, tenant, store grant and current session. |
| Android | See [debug package requirements](../mobile/build.md). Install only on approved test hardware. A device's loopback is the device itself. |
| iOS | Simulator bundles require macOS and a compatible Xcode simulator. A signed device application requires a separate build. |
| Thermal printer | No certified device. Save a PDF and check layout before testing on a named printer. |
| POS | Use the [version matrix](../integrations/pos-compatibility.md). Review a 409 against the original quote or source event. |
| Provider | Consult [credential requirements](../integrations/partner-requirements.md). No real provider credentials are required for local checkout. |
| Database or OCR | For a readiness error inspect migration status before restarting writes. For a pending scan check worker health, file permissions and language packs. Never put the receipt into a public issue. |

For review see the [design decisions](../architecture/dependency-audit.md), [license policy](../compliance/license-policy.md) and [contribution process](../../CONTRIBUTING.md).
