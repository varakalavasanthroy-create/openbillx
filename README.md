<h1 align="center">
  <img src="docs/images/openbillx.svg" width="100%" alt="OpenBillX — from checkout to a private wallet">
</h1>

<p align="center">
  <a href="#quick-start"><strong>Quick start</strong></a> ·
  <a href="#sell-a-pack-of-tea">Try a sale</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="docs/implementation/status.md">Status</a>
</p>

**OpenBillX** connects a shop’s cash register to a shopper’s private receipt wallet. Record a sale, update stock and issue a QR receipt in one checkout. The shopper can save the receipt, add a warranty date or download a PDF.

<p align="center">
  <a href="docs/images/tea-dashboard.png"><img src="docs/images/tea-dashboard.png" width="59%" alt="Demo shop dashboard showing one ₹189 sale and 49 packs of tea remaining"></a>
  &nbsp;
  <a href="docs/images/tea-receipt.png"><img src="docs/images/tea-receipt.png" width="37%" alt="Private demo receipt for one pack of Assam breakfast tea, ₹180 plus ₹9 GST, total ₹189"></a>
</p>

<p align="center">
  <a href="docs/images/tea-dashboard.png">Dashboard</a> ·
  <a href="docs/quality/merchant-mobile.png">Mobile web</a> ·
  <a href="docs/images/tea-receipt.png">Receipt</a>
</p>

> [!IMPORTANT]
> **Developer build.** Use synthetic data. All 14 stages have [remaining work](docs/release/blockers.md), including tax compliance, security and device testing. Local checkout runs without paid providers. Live payments and message delivery are disabled.

## Quick start

The local setup uses SQLite. Tested tools include **Python 3.12.14**, **Node.js 24.22.3** and **npm 11.19.1**. Use Git and Make on Linux or macOS. For Windows, see the [developer guide](docs/developer/guide.md).

**1. Install dependencies and create the database.**

```sh
git clone https://github.com/varakalavasanthroy-create/openbillx.git
cd openbillx
make bootstrap
make migrate
```

**2. Choose a starting point.** For a demo shop with five stocked products, run the [seed script](scripts/seed.py) once before registering `owner@example.test`. Pick a unique local password of at least 12 characters. In Bash, enter it at the prompt.

```bash
read -rsp "Demo password: " SEED_PASSWORD && echo
SEED_PASSWORD="$SEED_PASSWORD" PYTHONPATH=services/api .venv/bin/python scripts/seed.py
unset SEED_PASSWORD
```

To start with an empty shop, skip the seed and register in the web app with a business name. Leave that field empty to create a consumer account.

**3. Start the API and the web app** from the repository root in separate terminals.

```sh
# Terminal 1
make api
```

```sh
# Terminal 2
npm run dev
```

Open [OpenBillX](http://localhost:3000) or the [interactive API docs](http://localhost:8004/docs). Both development servers listen on all interfaces, so use a trusted network. Local records live in `grove.db` and private files in `data/documents/`.

## Sell a pack of tea

![A tea shop counter with a pack of tea, a receipt printer and a phone displaying a digital receipt](docs/images/tea-checkout.webp)

*AI illustration of the demo sale. The walkthrough uses a digital receipt, so you can try it without a printer.*

1. Sign in as `owner@example.test` with your demo password. Open **Checkout** and select **Assam breakfast tea** once.
2. Check the total of **₹189.00**. The demo store charges ₹180.00 before tax and adds 5% GST. Choose **Record cash sale**.
3. Select **Open customer receipt**. Choose **Download PDF** or sign in as the shopper and select **Save to my wallet**. Anyone with the private link can view the receipt. Replacing the link invalidates the old one.
4. Back in the merchant workspace, open **Invoices** and choose **Refund**. Check the returned stock and the reversal in **Accounting**. The original invoice stays intact.

[User guide](docs/user/guide.md) · [Checkout walkthrough test](tests/e2e/workflow.spec.ts)

<details>
<summary><strong>Try checkout without a connection</strong></summary>

While online, select **Enable offline checkout** to cache one store’s catalog on this device for 24 hours. Disconnect, add an item and choose **Save provisional sale**. Reload in the same browser profile to see the queue.

Reconnect and select **Sync now**. The server verifies the session and stock before issuing an invoice. Each retry keeps the same request identity. Review any conflicts and sync before signing out, since sign-out clears pending local requests after confirmation. [Offline reload test](tests/e2e/offline-reload.spec.ts)

</details>

## Architecture

![Online sales submit immediately and offline sales wait for sync. Server checks lead to an invoice and private receipt or a conflict for review.](docs/images/checkout-flow.svg)

An offline sale stays provisional until the server confirms the session and available stock. Once accepted, the sale updates the invoice, stock and journal together.

| Component | What it does |
| --- | --- |
| [Next.js web app](apps/web) | Merchant checkout, inventory, returns, accounting, consent, campaign previews and consumer wallets |
| [FastAPI service](services/api/grove) | Checks merchant membership and wallet ownership separately. Commits invoice snapshots, stock movements and journal entries together. |
| [SQLite and PostgreSQL](services/api/migrations) | SQLite supports local development. The PostgreSQL setup separates migration and runtime roles and uses row-level security for core records. |
| [Merchant](apps/mobile-merchant) and [consumer](apps/mobile-consumer) Flutter apps | The merchant app has a catalog, cart and persistent SQLite sale queue. Consumers can claim receipts, browse their wallet and request deletion. |
| [Local OCR worker](services/api/grove/ocr.py) | Extracts printed English text with Tesseract and suggests a total for human review. |

Additional API workflows include purchasing, partial returns, loyalty points, budgets, receipt sharing and trial balances. The API stores money in integer minor units and accepts quantities as decimal strings. Checkout and refund requests require an idempotency key. [Data model](docs/architecture/erd.md) · [API conventions](docs/architecture/api-contracts.md) · [OpenAPI schema](packages/api-client/openapi.json)

## Testing

Install Tesseract with English language data and DejaVu Sans for OCR and PDF checks. From the repository root, run the following with the development servers stopped.

```sh
make test
make build
.venv/bin/python scripts/validate_traceability.py
```

For the [Chromium walkthroughs](tests/e2e), start both servers again and use a disposable local database. These tests create synthetic accounts and transactions and refresh screenshots and reports in `docs/quality/`.

```sh
npx playwright install chromium
npx playwright test
```

If Chromium is already installed, use `CHROMIUM_PATH=/usr/bin/chromium npx playwright test` with the correct path. See the [latest recovery checks](docs/implementation/recovery-checkpoint.md) and [acceptance report](docs/release/acceptance-report.md) for platform coverage.

<details>
<summary><strong>PostgreSQL, Flutter and OCR checks</strong></summary>

**Use only a disposable PostgreSQL database.** The suite drops and recreates test tables. Set `TEST_DATABASE_URL` to a dedicated `postgresql+psycopg://` URL before running the suite.

```sh
TEST_DATABASE_URL="${TEST_DATABASE_URL:?Set a disposable test database URL}" \
  PYTHONPATH=services/api .venv/bin/pytest -q
```

For mobile checks, use Flutter 3.50.2 and Dart 3.14.2. Run `flutter pub get`, `flutter analyze` and `flutter test` in each app and in [mobile-core](packages/mobile-core). Native signing, device coverage and feature parity remain open. [Mobile build guide](docs/mobile/build.md)

Start the optional English OCR worker separately with `PYTHONPATH=services/api .venv/bin/python -m grove.ocr`.

</details>

## Self-hosting and limits

<details>
<summary><strong>Local Docker Compose setup</strong></summary>

Run `python3 scripts/configure.py` once if `.env` is absent. It creates random database passwords and refuses to overwrite an existing file.

```sh
docker compose config --quiet
docker compose up --build
```

Compose keeps database ports private. Full container assembly remains unverified in the [deployment guide](docs/ops/deploy.md). Before hosting, configure `PUBLIC_WEB_URL` and `ALLOWED_ORIGINS` for the actual web origin, HTTPS ingress, secure cookies, monitoring and [encrypted backups](docs/ops/backup-restore.md). Review the [release gates](docs/quality/release-gates.md).

</details>

- **Billing.** Prices are tax-exclusive INR. Merchants enter tax rates. The web default place of supply is Telangana (36) and issue dates use Asia/Kolkata. Statutory fields, applicable rates, correction documents and Invoice Registration Portal integration still require review.
- **External services.** Self-hosted cash recording, PDF receipts, wallets and local OCR need no paid provider. Live gateways, WhatsApp, SMS, email, push, wallet passes and Account Aggregator connections remain disabled. Activation can require paid accounts, authorization and [partner testing](docs/integrations/partner-requirements.md). Sandbox events leave actual invoice payment state unchanged.

## Contributing and licensing

Start with [contributing](CONTRIBUTING.md), the [requirements tracker](docs/requirements/traceability.csv) and the [code of conduct](CODE_OF_CONDUCT.md). Use synthetic data in [issues](https://github.com/varakalavasanthroy-create/openbillx/issues). Keep customer receipts, private links and credentials out of public reports. Follow the [security policy](SECURITY.md) for sensitive findings.

OpenBillX is an independent project with no affiliation to Billbox or other products in the [research inputs](docs/research/input). Consult the [verification notes](docs/research/verification-recovery.md) for source limitations.

Original code uses the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) and the [server](THIRD_PARTY_LICENSES.md), [web](THIRD_PARTY_WEB_LICENSES.md) and [mobile](THIRD_PARTY_MOBILE_LICENSES.md) dependency licenses.
