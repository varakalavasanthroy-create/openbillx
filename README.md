# OpenBillX

An independent retail workspace with merchant billing and private consumer receipts. This developer build contains a Next.js web app, FastAPI service and two Flutter apps. Original code uses Apache-2.0. The complete requested 14-stage product remains in progress.

![Actual merchant dashboard](docs/quality/merchant-desktop.png)

## Implemented workflows

Create a merchant account, add products and opening stock, record a cash sale, open its private QR receipt, save it to a consumer wallet and record a return and confirm any cash payout. Checkout snapshots, stock changes and journals commit together. Money uses integer minor units. Device-local provisional sales retain stable retry keys until server acceptance. APIs also cover item-level partial returns, purchasing, consent, local campaign previews, loyalty points, budgets, sharing and trial balance.

The Flutter merchant app supports login, catalog, cart and a persistent SQLite sale queue. The consumer app supports login, wallet listing, receipt claim and deletion requests. [Stage status](docs/implementation/status.md) and [remaining work](docs/release/blockers.md) describe the broader implementation and verification gaps.

See the [merchant guide](docs/user/guide.md) for store assignments, inventory costing and payouts. Back up the database and private images before upgrading through migrations 0007 through 0009. Existing multi-store staff need explicit store assignments from the owner.

## Local setup

Use Python 3.12.14, Node 24.22.3 and npm 11.19.1. Flutter 3.50.2 / Dart 3.14.2 was used for mobile checks. Install Cairo (libcairo2 on Debian), Tesseract with the English language pack and DejaVu Sans for the OCR/PDF checks.

```sh
python3 scripts/verify_release.py
make bootstrap
make migrate
make api
```

In a second terminal run `npm run dev`, then open http://localhost:3000. Create an account with a business name for merchant access. Leave the business name empty for a consumer account. The API listens on port 8004, with OpenAPI at http://localhost:8004/docs. SQLite records go to grove.db and private images to data/documents.

An optional synthetic catalog can be seeded before registering owner@example.test.

```sh
SEED_PASSWORD='choose-a-unique-long-local-password' PYTHONPATH=services/api .venv/bin/python scripts/seed.py
```

Run reviewed English OCR separately.

```sh
PYTHONPATH=services/api .venv/bin/python -m grove.ocr
```

## Verification

Run the source checksum check before building or regenerating evidence. After reviewing changes, stage new source files and run `python3 scripts/verify_release.py --write` to refresh the manifest.

```sh
make test
npm run build
CHROMIUM_PATH=/usr/bin/chromium npx playwright test
python scripts/validate_traceability.py
```

Browser tests require the API and web servers. Install Playwright Chromium with `npx playwright install chromium` if a local browser executable is unavailable. The walkthrough creates synthetic accounts and covers online checkout, offline replay, receipt claim, wallet, refund, accounting, responsive layout and automated overview accessibility.

For PostgreSQL tests, supply a disposable database. The suite recreates that database's test schema.

```sh
TEST_DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/DISPOSABLE_TEST_DB PYTHONPATH=services/api .venv/bin/pytest -q
```

Test evidence and platform limits appear in [acceptance](docs/release/acceptance-report.md). The API includes restricted PostgreSQL runtime-role tests. Mobile tests cover transport, exact display and durable outbox retry plus signed-out widgets.

## Containers

```sh
python scripts/configure.py
docker compose config --quiet
docker compose up --build
```

The configuration script generates local database credentials and preserves an existing .env. Database ports stay private. Migrations use an owner role and the API uses a separate runtime role with RLS. Container assembly exceeded this Cloud environment's disk capacity and remains unverified. Set PUBLIC_WEB_URL and ALLOWED_ORIGINS for the real web origin. Hosted operation also requires HTTPS ingress, secure cookies, monitored encrypted backups and the remaining release gates.

## Product scope

Local checkout uses tax-exclusive INR and merchant-entered tax rates. The web default place of supply is Telangana (36), and issuance dates use Asia/Kolkata. GSTIN correction records a merchant review request. Complete statutory invoice fields, effective tax rules, legal applicability and IRP access still require work and review. Live messaging, gateways, wallet issuers and AA connections remain disabled. Local sandbox payment events preserve actual invoice payment state.

The supplied research and all original prompts are preserved under docs/research/input. Most competitor and model claims still require verification. The project uses original branding and is independent of Billbox and other referenced products.

See the [recovery checkpoint](docs/implementation/recovery-checkpoint.md) for current verification and the [research supplement](docs/research/verification-recovery.md) for dated competitor evidence.
