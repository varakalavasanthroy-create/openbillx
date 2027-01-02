<h1 align="center">
  <img src="docs/images/openbillx.svg" width="100%" alt="OpenBillX — from checkout to a private wallet">
</h1>

## Website & Downloads

The [web app](#quick-start) runs on your own server. For testing before publication, use the [platform build artifacts](https://github.com/varakalavasanthroy-create/openbillx/actions/workflows/release-artifacts.yml). GitHub sign-in is required for temporary artifacts. Use synthetic data only.

| Platform | Destination |
|---|---|
| Website | [OpenBillX on GitHub Pages](https://varakalavasanthroy-create.github.io/openbillx/) |
| GitHub Releases | [All platforms](https://github.com/varakalavasanthroy-create/openbillx/releases/latest) |
| Windows POS agent | [Windows x64 .exe](https://github.com/varakalavasanthroy-create/openbillx/releases/latest/download/openbillx-pos-agent-windows-x64.exe) · Check the release notes for signing status |
| Android merchant | [ARM64 .apk](https://github.com/varakalavasanthroy-create/openbillx/releases/latest/download/openbillx-merchant-android-arm64.apk) |
| Android consumer | [ARM64 .apk](https://github.com/varakalavasanthroy-create/openbillx/releases/latest/download/openbillx-consumer-android-arm64.apk) |
| Apple iOS merchant | [Merchant simulator archive](https://github.com/varakalavasanthroy-create/openbillx/releases/latest/download/openbillx-merchant-ios-simulator.tar.gz) |
| Apple iOS consumer | [Consumer simulator archive](https://github.com/varakalavasanthroy-create/openbillx/releases/latest/download/openbillx-consumer-ios-simulator.tar.gz) |
| Verify downloads | [SHA-256 checksums](https://github.com/varakalavasanthroy-create/openbillx/releases/latest/download/SHA256SUMS.txt) |
| Latest CI build artifacts | [Pre-release packages](https://github.com/varakalavasanthroy-create/openbillx/actions/workflows/release-artifacts.yml) |

**Signing and availability** · Download links activate when the `v0.1.0` tag workflow publishes its first release. Enable **Settings → Pages → Source → GitHub Actions** for the website.<br>
Read the signing status in each release. Unsigned Windows and debug APK previews are for local tests only. Physical iPhones require Apple Developer signing and [TestFlight](docs/release/downloads.md).

[Owner launch checklist](docs/release/owner-go-live-checklist.md)

<p align="center">
  <a href="#quick-start"><strong>Quick start</strong></a> ·
  <a href="#sell-a-pack-of-tea">Try a sale</a> ·
  <a href="docs/implementation/status.md">Status</a><br>
  <a href="#architecture">Architecture</a> ·
  <a href="#checkout-flow">Checkout</a> ·
  <a href="#development-roadmap">Roadmap</a>
</p>

**OpenBillX** connects a shop’s cash register to a shopper’s private receipt wallet. Record a sale, update stock and issue a QR receipt in one checkout. The shopper can save the receipt, add a warranty date or download a PDF.

<p align="center">
  <a href="docs/images/tea-dashboard.png"><img src="docs/images/tea-dashboard.png" width="59%" alt="Demo shop dashboard showing one ₹189 sale and 49 packs of tea remaining"></a>
  <a href="docs/images/tea-receipt.png"><img src="docs/images/tea-receipt.png" width="37%" alt="Private demo receipt for one pack of Assam breakfast tea, ₹180 plus ₹9 GST, total ₹189"></a>
</p>

<p align="center">
  <a href="docs/images/tea-dashboard.png">Dashboard</a> ·
  <a href="docs/quality/merchant-mobile.png">Mobile web</a> ·
  <a href="docs/images/tea-receipt.png">Receipt</a>
</p>

> [!IMPORTANT]
> **Developer build.** Use synthetic data. The [14-stage plan](docs/implementation/status.md) has [remaining work](docs/release/blockers.md), including tax compliance, security and device testing. Local checkout runs without paid providers. Live payments and message delivery are disabled.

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
4. Back in the merchant workspace, open **Invoices** and choose **Refund**. Check the returned stock and the reversal in **Accounting**. The original invoice snapshot stays intact.

[User guide](docs/user/guide.md) · [Checkout walkthrough test](tests/e2e/workflow.spec.ts)

<details>
<summary><strong>Try checkout without a connection</strong></summary>

While online, select **Enable offline checkout** to cache one store’s catalog on this device for 24 hours. Disconnect, add an item and choose **Save provisional sale**. Reload in the same browser profile to see the queue.

Reconnect and select **Sync now**. The server verifies the session, store access, quoted prices, tax settings and stock before issuing an invoice. Each retry keeps the same request identity. Review any conflicts and sync before signing out, since sign-out clears pending local requests after confirmation. [Offline reload test](tests/e2e/offline-reload.spec.ts)

</details>

## Architecture

The web and mobile apps share a [FastAPI service](services/api/grove/main.py) that checks merchant membership and role before issuing an invoice. A shopper who claims the receipt owns a separate wallet record, including their notes and warranty date.

![The Next.js web app and two Flutter apps use FastAPI and SQLAlchemy. Transactions go to SQLite or PostgreSQL. Private document uploads go to a local OCR worker.](docs/images/architecture.svg)

| Component | Responsibility |
| --- | --- |
| [Next.js web app](apps/web) | Handles checkout, inventory, returns, accounting and the receipt wallet. The [browser queue](apps/web/app/outbox.ts) stores provisional sales in IndexedDB. |
| Flutter apps for [merchants](apps/mobile-merchant) and [shoppers](apps/mobile-consumer) | Both apps use a [shared Dart client](packages/mobile-core/lib/mobile_core.dart). Merchants queue sales in SQLite. Shoppers claim receipts and browse their wallets. |
| [API and accounting](services/api/grove/domain.py) | The API accepts quantities as decimal strings and requires an idempotency key for checkout and refunds. The accounting code calculates amounts in paise and posts balanced entries. |
| [Database](services/api/migrations) | Use SQLite for local development or PostgreSQL in Compose. PostgreSQL separates migration and runtime roles and applies row-level security to core records. |
| [Local OCR worker](services/api/grove/ocr.py) | Reads private uploads with Tesseract and suggests printed totals, dates and checked item lines for human review. |

The API also supports purchasing, partial returns, loyalty points, budgets, receipt sharing, reviewed scan imports and trial balances. See the [workflow guide](docs/user/guide.md) for store reports, local campaigns and bank reconciliation.

[Data model](docs/architecture/erd.md) · [API conventions](docs/architecture/api-contracts.md) · [OpenAPI schema](packages/api-client/openapi.json)

## Checkout flow

An offline sale stays provisional until the server confirms the session and available stock. Once accepted, the sale updates the invoice, stock and journal in one transaction.

![Online sales submit immediately and offline sales wait for sync. Server checks lead to an invoice and private receipt or a conflict for review.](docs/images/checkout-flow.svg)

### What if the connection drops after checkout?

Suppose the server records the ₹189 tea sale but the register misses the response. Choose **Sync now** to retry the queued sale with the same `Idempotency-Key`. The API compares the cashier and sale details with the original request for that merchant.

![Retrying the same checkout returns the original invoice without another stock movement. Changing the request under the same key returns HTTP 409.](docs/images/retry-flow.svg)

The shop still has **49 packs** after a successful retry. The API returns the existing invoice without a new receipt token. To replace a lost link, open **Invoices** and select **Receipt**. This invalidates the previous link. [Checkout and refund tests](tests/test_workflows.py) · [Offline sync design](docs/architecture/adr/0003-offline-sync.md)

Owners and accountants can [record confirmed bank transfers](docs/architecture/accounting-posting-rules.md) against unpaid invoices, compare statement entries and review GSTIN requests. These actions record or review existing events. No funds or external messages are sent. See the [operator walkthrough](docs/user/guide.md) and [upgrade notes](docs/release/acceptance-report.md) before migrating data.

## Development roadmap

Three open issues cover the next checks for this developer build. The [product backlog](docs/requirements/gap-matrix.csv) groups longer-term work by priority.

| Next check | How to verify it |
| --- | --- |
| [Two offline registers](https://github.com/varakalavasanthroy-create/openbillx/issues/2) | Disconnect two tills, interrupt sync and retry. Confirm distinct invoice numbers, one stock movement per sale and access to the correct receipt from a second device. |
| [Android and iOS builds](https://github.com/varakalavasanthroy-create/openbillx/issues/1) | Build both apps from a clean checkout. Test checkout and receipt opening on each platform and document any signing requirements. |
| [Release review](https://github.com/varakalavasanthroy-create/openbillx/issues/3) | Review the source and Git history for credentials, customer data and proprietary assets. Confirm that dependency licenses permit redistribution. |

**Product priorities**

- **P0 · Checkout and consent.** Extend offline GST billing, connect existing point-of-sale systems and support WhatsApp receipts with consent and provider approval.
- **P1 · Receipts and languages.** Add warranty reminders, statutory correction documents and verified receipt recognition for Telugu, Hindi and Tamil.
- **P2 · Store tools.** Test split payments, on-device voice billing and demand forecasting with synthetic sales data.
- **P3 · Partner integrations.** Explore signed wallet passes and Account Aggregator reconciliation with [authorized partners](docs/integrations/partner-requirements.md).

[Completion plan](docs/requirements/completion-plan.md) · [Stage-by-stage blockers](docs/release/blockers.md) · [Release criteria](docs/quality/release-gates.md) · [Requirements tracker](docs/requirements/traceability.csv)

## Testing

Install Tesseract with English language data, Cairo and DejaVu Sans for OCR and PDF checks. From the repository root, run the following with the development servers stopped.

```sh
make verify
make test
make build
```

Run `make verify` on a clean checkout. It checks research links, test references, API and TypeScript contract drift, and source checksums. After an intentional API change, use `make schema` and review both generated files.

On Linux with Flutter available, run `.venv/bin/pytest -q -s tests/connected/verify.py` to exercise the web client and both mobile entry points against one temporary local API. The [setup and limits](docs/quality/connected-clients.md) describe the fixture and platform substitutions.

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

Compose keeps database ports private. Check the [deployment guide](docs/ops/deploy.md) for container verification and limits. Before hosting, configure `PUBLIC_WEB_URL` and `ALLOWED_ORIGINS` for the actual web origin, HTTPS ingress, secure cookies, monitoring and [encrypted backups](docs/ops/backup-restore.md). Review the [release gates](docs/quality/release-gates.md).

</details>

- **Billing.** INR prices can include or exclude tax per product. Merchants enter tax rates. The web default place of supply is Telangana (36) and issue dates use Asia/Kolkata. Statutory fields, applicable rates, correction documents and Invoice Registration Portal integration still require review.
- **External services.** Self-hosted cash recording, PDF receipts, wallets and local OCR need no paid provider. Live gateways, WhatsApp, SMS, email, push, wallet passes and Account Aggregator connections remain disabled. Activation can require paid accounts, authorization and [partner testing](docs/integrations/partner-requirements.md). Sandbox events leave actual invoice payment state unchanged.

## Contributing and licensing

Start with [contributing](CONTRIBUTING.md), the [requirements tracker](docs/requirements/traceability.csv) and the [code of conduct](CODE_OF_CONDUCT.md). Use synthetic data in [issues](https://github.com/varakalavasanthroy-create/openbillx/issues). Keep customer receipts, private links and credentials out of public reports. Follow the [security policy](SECURITY.md) for sensitive findings.

OpenBillX is an independent project with no affiliation to Billbox or other products in the [research inputs](docs/research/input). Consult the [verification notes](docs/research/verification-recovery.md) for source limitations.

Original code uses the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) and the [server](THIRD_PARTY_LICENSES.md), [web](THIRD_PARTY_WEB_LICENSES.md) and [mobile](THIRD_PARTY_MOBILE_LICENSES.md) dependency licenses.

## Production review

Use `make verify` for source, contract and evidence checks. Run `make production-check` for the [release gate](docs/quality/release-gates.md). It currently blocks release. Review [authentication and recovery](docs/ops/account-security.md), [mobile configuration](docs/mobile/build.md) and the [OCR trial](experiments/component-spikes/README.md) before testing this revision with synthetic records. The [user guide](docs/user/guide.md) covers kitchen tickets, campaign controls, deadline reminders and private split settlements.

### Private staging and review

For synthetic testing use the [staging checklist](docs/ops/deploy.md). Review the [receipt format, sales questions and customer segments](docs/architecture/receipt-and-insights.md) and [POS compatibility](docs/integrations/pos-compatibility.md) before importing any data. The local simulator records only synthetic callbacks. The [stage dependencies](docs/implementation/milestones.csv) and [requirement evidence](docs/requirements/traceability.csv) identify work that remains before a public rollout.
