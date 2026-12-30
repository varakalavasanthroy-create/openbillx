# OpenBillX completion plan

The goal is to pass each stage on its intended platforms and preserve the evidence for an independent release decision. Follow the [master guide](../research/input/00_MASTER_EXECUTION_GUIDE.md) in order. Resolve dependencies or record their explicit acceptance before advancing.

Use the [review matrix](review-matrix.csv) for full instructions, implementation paths and test IDs. The [15 priority stories](gap-matrix.csv) overlap the stages. Count each original instruction once. Separate checks support those instructions and cannot replace them.

The 14 prompts specify 141 instructions, 73 deliverable groups, 53 mandatory verification cases and one acceptance gate per stage. The deliverable and case counts describe scope. The handoffs record what was verified.

| Stage and owner | Depends on | Tested locally | Open | Deliverables | Verification cases |
|---|---|---:|---:|---:|---:|
| [01 · Research](#stage-01) | None | 11/13 | 2 | 7 | 3 |
| [02 · Architecture](#stage-02) | 1 | 4/9 | 5 | 6 | 3 |
| [03 · Platform](#stage-03) | 2 | 9/9 | 0 | 5 | 3 |
| [04 · Identity](#stage-04) | 3 | 4/10 | 6 | 5 | 4 |
| [05 · Billing](#stage-05) | 4 | 1/9 | 8 | 5 | 4 |
| [06 · Retail](#stage-06) | 5 | 1/8 | 7 | 5 | 4 |
| [07 · CRM](#stage-07) | 4, 5 | 6/8 | 2 | 5 | 4 |
| [08 · Wallet](#stage-08) | 4, 5 | 9/9 | 0 | 5 | 4 |
| [09 · Mobile](#stage-09) | 5, 8 | 0/10 | 10 | 5 | 4 |
| [10 · Data](#stage-10) | 6, 8 | 4/11 | 7 | 5 | 4 |
| [11 · Finance](#stage-11) | 5, 6 | 3/10 | 7 | 5 | 4 |
| [12 · Integrations](#stage-12) | 5, 6, 7, 8, 9, 10, 11 | 4/12 | 8 | 5 | 4 |
| [13 · Operations](#stage-13) | 3, 4, 5, 6, 7, 8, 9, 10, 11, 12 | 6/11 | 5 | 5 | 4 |
| [14 · Release](#stage-14) | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13 | 9/12 | 3 | 5 | 4 |

## Closing a stage

1. Match every deliverable to its files or documented equivalent. Record the environment, command, revision, result and limitations of each mandatory case in the handoff. Keep skipped or externally dependent work visible.
2. Update [traceability](traceability.csv) and regenerate this plan with `python scripts/review_matrix.py`. Run `make verify` to check the source, contracts, inventories and recorded evidence.
3. Collect [independent reviews](../release/reviews.json). Run `make production-check` on the candidate and address the [release blockers](../release/blockers.md). A clean development check alone cannot authorize live payments, external messaging, publication or deployment.

## Stage 01

**Requirements extraction and all 68 competitor assessments** · P0 · [Original instructions](../research/input/01_requirements-extraction-and-all-68-competitor-assessments.md) · [Handoff](../implementation/handoffs/stage-01.md)

**Exit objective** — Verify all benchmark identifiers and document uncertainty for every claim

### Remaining instructions

- **REQ-S01-002** — Confirm publisher identity, region, plan, prices, user feedback and current status from dated primary records for each entry.
- **REQ-S01-004** — Complete per-product supported platform, differentiator and attributed limitation checks from primary evidence.

### Evidence to check

Check each deliverable against the handoff and record evidence for any equivalent paths.

- `docs/research/competitors.csv`
- `docs/research/competitors/C001.md through C068.md; B000.md`
- `docs/research/evidence.csv and source-verification.md`
- `docs/requirements/prd.md, glossary.md, personas.md, gap-matrix.csv, traceability.csv`
- `docs/requirements/user-stories/ and nonfunctional.md`
- `docs/implementation/backlog.md, risk-register.md`
- `scripts/validate_traceability.py`

### Mandatory verification cases

1. Verify all 68 unique report entries and separate B000. Reject duplicate IDs, orphan gaps, missing evidence status, unknown stage IDs.
2. Sample at least one direct receipt competitor, one GST POS, one CRM, one consumer wallet and one ERP; demonstrate raw evidence-to-requirement chain.
3. Validate each of 15 report opportunities has a disposition, owner stage and acceptance criteria; all platforms represented.

**Acceptance gate** — All 68 competitor assessments exist with evidence or explicit unverified status, the benchmark is separate, scope is deduplicated and traceable, and remaining source gaps are recorded. No coding claims.

## Stage 02

**License verification and open-source component selection** · P0 · [Original instructions](../research/input/02_license-verification-and-open-source-component-selection.md) · [Handoff](../implementation/handoffs/stage-02.md)

**Exit objective** — Record license decisions and isolate unapproved components

### Remaining instructions

- **REQ-S02-001** — Pin and check upstream maintenance, signatures and advisories for the longlist including grouped model entries.
- **REQ-S02-002** — Obtain redistribution decisions on transitive native licenses, bundled language packs and enterprise exceptions.
- **REQ-S02-003** — Verify current enterprise boundaries and self-host terms for optional commercial connector candidates.
- **REQ-S02-005** — Measure cold start, memory, Indic rendering and real printer recovery together on target hardware.
- **REQ-S02-008** — Evaluate each model's script coverage, data rights, CPU and output schema on licensed samples.

### Evidence to check

Check each deliverable against the handoff and record evidence for any equivalent paths.

- `docs/research/components.csv, analysis-tools.csv, models.csv, datasets.csv`
- `docs/architecture/adr/0001-stack.md, 0002-license.md, 0003-offline-sync.md`
- `docs/architecture/component-matrix.csv, dependency-audit.md`
- `docs/compliance/license-policy.md, external-services.md`
- `LICENSE (only if authorized for original code), NOTICE, THIRD_PARTY_LICENSES.md`
- `experiments/component-spikes/ with scripts and results`

### Mandatory verification cases

1. Reproduce each selected critical component spike or document runtime blocker.
2. Check license classification, version pin, evidence, known CVE decision and requirement mapping for each core dependency.
3. Verify local stack can run without paid credentials; optional adapter disabled by default.

**Acceptance gate** — A pinned, justified architecture and dependency register exists, critical license/security decisions are resolved or blocked, and no incompatible candidate is silently selected.

## Stage 03

**Repository setup and development environment** · P0 · [Original instructions](../research/input/03_repository-setup-and-development-environment.md) · [Handoff](../implementation/handoffs/stage-03.md)

**Exit objective** — Reproduce install with migrations and a persistent restart on clean infrastructure

### Remaining instructions

All original instructions are accounted for. Check the handoff and independent review before closing the stage.

### Evidence to check

Check each deliverable against the handoff and record evidence for any equivalent paths.

- `apps/web/, apps/mobile-merchant/, apps/mobile-consumer/, packages/mobile-core/`
- `services/api/, services/ai-worker/, services/pos-agent/`
- `compose.yaml, .env.example, .gitignore, README.md, AGENTS.md`
- `infra/docker/, scripts/bootstrap.*, scripts/dev.*, .github/workflows/ci.yml`
- `docs/development/setup.md, docs/architecture/api-contracts.md, docs/development/test-strategy.md`

### Mandatory verification cases

1. Start Compose and check API readiness and web render; restart services and verify persistent DB.
2. Run web build, API smoke tests, Flutter analyze and widget tests; check generated OpenAPI client.
3. Check no committed secrets, no unintended publicly bound DB, and documented clean setup commands.

**Acceptance gate** — A fresh developer can follow documented commands to start the local baseline, health checks pass, and unavailable SDKs/runners are explicitly recorded; no placeholders are labeled complete features.

## Stage 04

**Database, authentication and core APIs** · P0 · [Original instructions](../research/input/04_database-authentication-and-core-apis.md) · [Handoff](../implementation/handoffs/stage-04.md)

**Exit objective** — Exercise staff and consumer permission boundaries including revocation

### Remaining instructions

- **REQ-S04-001** — Complete organization, device, API credential and lifecycle boundaries with cross-store revocation examples.
- **REQ-S04-002** — The restricted runtime role can read but cannot write migration history. Review the nine tables outside row security and verify identity, device and background access controls.
- **REQ-S04-004** — Integrate a reviewed OIDC provider, PKCE and mobile token rotation and test revoked session recovery.
- **REQ-S04-005** — Finish organization provisioning, tenant management and device routes with contract and error tests.
- **REQ-S04-007** — Add lawful basis, policy receipts, processor propagation and independently reviewed erasure and retention handling.
- **REQ-S04-010** — Exercise web and native tenant changes, interruptions, revocation and offline identity recovery on shared devices.

### Evidence to check

Check each deliverable against the handoff and record evidence for any equivalent paths.

- `services/api/modules/identity/, tenancy/, authorization/, consent/, audit/, storage/`
- `services/api/migrations/ and tests/`
- `packages/api-client/, packages/mobile-core/auth/`
- `docs/architecture/erd.md, permissions-matrix.csv, event-catalog.md`
- `docs/compliance/data-map.md, consent-design.md, retention-policy-draft.md`

### Mandatory verification cases

1. Tenant A cannot read/write tenant B via API, DB, file URL, pagination, search or forged headers.
2. Verify role escalation rejected, expired/revoked sessions, invitation replay, idempotent mutation and conflicting payloads.
3. Verify consent withdrawal, export/deletion request flow, redacted audit, malicious upload rejection and signed URL expiry.
4. Run migrations on empty and prior DB; test concurrent operations and rollback strategy.

**Acceptance gate** — Identity, tenant isolation, core APIs and privacy controls have passing positive and negative tests. Any unconfigured identity provider or policy verification is explicitly blocked, not simulated as production-ready.

## Stage 05

**Digital receipts, GST billing and POS** · P0 · [Original instructions](../research/input/05_digital-receipts-gst-billing-and-pos.md) · [Handoff](../implementation/handoffs/stage-05.md)

**Exit objective** — Reconcile a concurrent sale and return with immutable stock tax and journals

### Remaining instructions

- **REQ-S05-001** — Finish alternate price lists, inventory units and jurisdiction-specific product tax validation.
- **REQ-S05-002** — Obtain qualified GST review for turnover, series, tax categories, rounding and statutory document exceptions.
- **REQ-S05-003** — Extend draft, cancellation and credit-note state transitions with reviewed legal controls and immutable correction links.
- **REQ-S05-004** — Exercise scanner, tender, draft and multi-register workflows end to end including supported hardware.
- **REQ-S05-005** — Test per-device SQLite migrations, conflict resolution and lost-response replay on signed native builds.
- **REQ-S05-007** — Compare Indic fonts and filed invoice content with approved GST samples and real receipt printers.
- **REQ-S05-008** — Test the utility formatter with a versioned official Meta sandbox, approved utility template and protected destination binding. The current sink uses synthetic destinations and supports no external delivery.
- **REQ-S05-009** — Validate buyer proof, eligibility, deadlines and credit-note or reissue process with an accountant and IRP partner.

### Evidence to check

Check each deliverable against the handoff and record evidence for any equivalent paths.

- `services/api/modules/billing/, tax/, receipts/, pos/, notifications/`
- `packages/tax-engine/ and golden monetary fixtures; packages/receipt-engine/`
- `apps/web/routes/pos/, receipts/, invoices/; packages/mobile-core/sync/`
- `integrations/whatsapp/, email/, sms/, irp/`
- `docs/compliance/gst-rule-matrix.md, invoice-lifecycle.md, offline-numbering.md`

### Mandatory verification cases

1. Run exact tax/rounding golden vectors; verify no duplicate invoice numbers under concurrency and replay.
2. Offline sale, reconnect twice, server conflict, crash recovery and outbox retry preserve totals and no duplicate documents.
3. Test expired/revoked QR, unauthorized receipt access, PDF snapshot integrity, and safe correction/refund state transitions.
4. Confirm missing provider credentials cause explicit pending/disabled states, never delivered/paid.

**Acceptance gate** — Core checkout, invoice, receipt PDF/web viewer and QR work end to end locally with accurate audited totals. Offline/legal issuance and paid rails have separate tested or blocked states.

## Stage 06

**Merchant dashboard and inventory** · P0 · [Original instructions](../research/input/06_merchant-dashboard-and-inventory.md) · [Handoff](../implementation/handoffs/stage-06.md)

**Exit objective** — Accept catalog counts purchase receipts and store comparisons with a merchant

### Remaining instructions

- **REQ-S06-001** — Review responsive navigation, independent public content, dashboard and legal links across target breakpoints.
- **REQ-S06-002** — Complete keyboard, screen-reader and contrast testing including modal focus and all localized error states.
- **REQ-S06-003** — Finish variant groups, barcode aliases, units, supplier and batch lifecycle controls across locations.
- **REQ-S06-004** — Complete partial PO and batch expiry traceability with cancellation, transfer receipt and reconciliation tests.
- **REQ-S06-005** — Add category and expiry reporting. Reconcile concurrent sales, partial returns and retries by batch and store.
- **REQ-S06-007** — Connect date, store and SKU comparisons to accessible chart tables and authorized full exports.
- **REQ-S06-008** — Finish merchant receipt customization, staff notification defaults and store-scoped operational preferences.

### Evidence to check

Check each deliverable against the handoff and record evidence for any equivalent paths.

- `apps/web/features/merchant/, inventory/, purchasing/, reports/, staff/`
- `services/api/modules/catalog/, inventory/, procurement/, shifts/, reporting/`
- `migrations for stock ledger, supplier, purchase order, batch and transfers`
- `docs/architecture/metric-dictionary.md, inventory-ledger.md, import-schema.md`
- `tests/e2e/merchant-inventory.*`

### Mandatory verification cases

1. Stock receipt → sale → refund → transfer → stocktake ledger reconciles; test duplicate event and concurrent last-unit sale.
2. Verify imports reject malformed rows and cross-tenant suppliers, rollback partial errors as designed.
3. Verify dashboard metrics match seeded invoice/payment/refund data across date/time boundaries and store roles.
4. Run keyboard/accessibility checks, responsive viewport tests and export authorization tests.

**Acceptance gate** — Merchant can onboard, manage inventory and purchases, operate POS and see real data-driven reports; tenant and staff restrictions pass tests.

## Stage 07

**CRM, marketing and loyalty** · P0 · [Original instructions](../research/input/07_crm-marketing-and-loyalty.md) · [Handoff](../implementation/handoffs/stage-07.md)

**Exit objective** — Demonstrate consent withdrawal and loyalty reversals with authorized delivery

### Remaining instructions

- **REQ-S07-004** — Verify provider-specific signed callbacks, timestamps, replay prevention, approved templates, throttling and remote delivery outcomes. Local formatting, suppression, retry and dead-letter handling are tested.
- **REQ-S07-007** — Review closed-loop credit terms, implement gift redemption and referral abuse controls and exercise concurrent spend.

### Evidence to check

Check each deliverable against the handoff and record evidence for any equivalent paths.

- `services/api/modules/crm/, segmentation/, campaigns/, loyalty/, feedback/`
- `integrations/notifications/, inbox/, webhook-verification/`
- `apps/web/features/crm/, marketing/, loyalty/; consumer preferences UI`
- `docs/architecture/loyalty-ledger.md, campaign-state-machine.md`
- `docs/compliance/messaging-consent.md, provider-setup.md`

### Mandatory verification cases

1. Consent revoked after scheduling prevents send; duplicate webhook does not resend or double count.
2. Campaign pause, budget cap, invalid recipient, failed provider and retry exhaustion show accurate state.
3. Concurrent redemption cannot overspend points or reuse coupon; return reverses according to policy.
4. Verify RFM output against hand-calculated fixtures; customer exports and conversations tenant-scoped.

**Acceptance gate** — CRM, segments, campaigns in local test mode and loyalty work end to end; live channels remain explicitly unverified until credentials and approvals are available.

## Stage 08

**Consumer receipt and warranty wallet** · P1 · [Original instructions](../research/input/08_consumer-receipt-and-warranty-wallet.md) · [Handoff](../implementation/handoffs/stage-08.md)

**Exit objective** — Claim and correct a receipt and verify private sharing revocation

### Remaining instructions

All original instructions are accounted for. Check the handoff and independent review before closing the stage.

### Evidence to check

Check each deliverable against the handoff and record evidence for any equivalent paths.

- `services/api/modules/wallet/, expense/, warranties/, sharing/, reminders/`
- `apps/web/features/wallet/, expenses/, warranties/, groups/`
- `packages/receipt-schema/ and packages/mobile-core/wallet/`
- `docs/architecture/receipt-provenance.md, consumer-sharing.md, export-schema.md`
- `tests/e2e/consumer-wallet.*`

### Mandatory verification cases

1. Claim same receipt twice; cross-consumer token misuse, expired claim, invalid upload and revoked family membership rejected.
2. Budget/split/refund calculations use exact totals; verify multi-currency separation and rounding residuals.
3. Warranty reminders respect timezone, user edits, opt-out and duplicate job replay.
4. Export/deletion tests, PWA cache isolation, wallet search authorization and upload quarantine.

**Acceptance gate** — Consumer can claim, upload, organize, search and export receipts, track warranties and budgets, and securely share/split bills; OCR and payment rails are pending their designated stages.

## Stage 09

**Android and iOS applications** · P1 · [Original instructions](../research/input/09_android-and-ios-applications.md) · [Handoff](../implementation/handoffs/stage-09.md)

**Exit objective** — Pass offline reconnect and device accessibility on signed builds

### Remaining instructions

- **REQ-S09-001** — Finish mobile environment flavors and verify role-specific navigation and accessibility on devices. Shared design tokens and four sets of account labels are available.
- **REQ-S09-002** — Check schema upgrades, key invalidation, encrypted register persistence and background replay on devices. Consumer pages are memory-only with stale request suppression.
- **REQ-S09-003** — Verify merchant scanning, shift transitions, queued conflict handling and register recovery on physical hardware.
- **REQ-S09-004** — Implement supported ESC/POS transport and prove widths, character sets and safe retry on selected devices.
- **REQ-S09-005** — Publish association files for a verified domain and confirm redirects, cold starts and duplicate claims on both OSes.
- **REQ-S09-006** — Register provider test devices and exercise consent withdrawal, token rotation and privacy-safe push handling.
- **REQ-S09-007** — Verify current Play policy and target SDK, supply owner signing identity and complete internal signed test.
- **REQ-S09-008** — Verify Apple entitlements, privacy manifest, review account and store declarations for both roles.
- **REQ-S09-009** — Run signed archives, simulator interactions and physical-device smoke tests with an authorized team identity.
- **REQ-S09-010** — Complete whole-app translations beyond the shared account labels. Verify pluralization, text scaling and accessibility with native speakers and devices.

### Evidence to check

Check each deliverable against the handoff and record evidence for any equivalent paths.

- `apps/mobile-merchant/, apps/mobile-consumer/, packages/mobile-core/`
- `packages/mobile-core/{auth,api,db,sync,printer,scanner,localization}/`
- `Android manifests, iOS Info.plist/entitlements/privacy manifests where applicable`
- `docs/mobile/build-android.md, build-ios.md, device-matrix.md, permissions.md`
- `tests/mobile/ and CI mobile jobs`

### Mandatory verification cases

1. Two-app login, receipt creation/claim, offline reconnect, token expiry, device revocation and local DB migration.
2. Printer simulator and actual printer only when available; record hardware evidence, QR/barcode scan and permission denial.
3. Run Flutter analyze/test and platform builds separately; record exact artifact paths and signing status.
4. Validate deep links, inaccessible cross-tenant records, logout data cleanup, font scaling and localization.

**Acceptance gate** — Merchant and consumer apps are implemented against real APIs with offline tests. Android/iOS artifacts and store readiness are reported separately; missing Mac, devices or signing are explicit blockers.

## Stage 10

**OCR, AI and multilingual functionality** · P1 · [Original instructions](../research/input/10_ocr-ai-and-multilingual-functionality.md) · [Handoff](../implementation/handoffs/stage-10.md)

**Exit objective** — Meet agreed field metrics on a licensed multilingual holdout

### Remaining instructions

- **REQ-S10-001** — Validate model cards, grouped counts, weight terms, privacy and evaluation rights on the original candidates.
- **REQ-S10-003** — Finish document quarantine, deskew, multilingual layout extraction and safe retry for PDFs and damaged scans.
- **REQ-S10-004** — Benchmark additional approved CPU engines on the same licensed and representative OCR corpus.
- **REQ-S10-006** — Exercise capture hints, multilingual recognition and fallback under device memory and network constraints.
- **REQ-S10-008** — Build voice input with explicit microphone consent, offline fallback and confirmation before changing a cart.
- **REQ-S10-009** — Review a licensed candidate model and calendar data with the operator and compare against the local weekday smoothing and seasonal baselines on representative approved history. No festival adjustment is enabled.
- **REQ-S10-011** — Finish reviewed English, Telugu, Hindi and Tamil output across web, mobile, PDFs and thermal printing.

### Evidence to check

Check each deliverable against the handoff and record evidence for any equivalent paths.

- `services/ai-worker/{ocr,preprocess,extract,categorize,forecast,voice}/`
- `services/api/modules/ai_jobs/, packages/receipt-schema/`
- `apps/web/features/ocr-review/, ai-analytics/; mobile capture/review UI`
- `tests/fixtures/synthetic-receipts/, scripts/evaluate_ocr.py, scripts/evaluate_forecast.py`
- `docs/ai/model-cards/, dataset-register.md, evaluation.md, privacy.md`

### Mandatory verification cases

1. Run OCR benchmark by language/layout, schema and amount checks, low-confidence review, duplicate job replay, malformed PDF and prompt-injection tests.
2. Verify model output cannot finalize financial mutation or access another tenant; test disabled/timeout/manual fallback.
3. Forecast rolling backtest vs baseline; report uncertainty, sparse data and resource limits.
4. Test voice ambiguity, permission denial, translation/font rendering and read-only analytics query limits.

**Acceptance gate** — Functional OCR and review workflow plus evaluated AI features; each model/license/runtime/accuracy claim backed by actual evidence, with unverified or hardware-dependent items flagged.

## Stage 11

**Payments, accounting and external integrations** · P1 · [Original instructions](../research/input/11_payments-accounting-and-external-integrations.md) · [Handoff](../implementation/handoffs/stage-11.md)

**Exit objective** — Reconcile external settlement and reversals against approved test statements

### Remaining instructions

- **REQ-S11-002** — Verify current gateway, RBI, NPCI and app-store obligations with an authorized merchant sandbox.
- **REQ-S11-003** — Implement the selected provider's documented callback verification, expiry, rotation and ordered reconciliation.
- **REQ-S11-004** — Integrate authorized split links and reconcile reversals without pooling customer funds.
- **REQ-S11-006** — Exercise all event types including partial provider reversals and accounting rebuild against immutable history.
- **REQ-S11-007** — Validate applicability, authorization, sandbox IRN issue, failure, cancellation and corrected GSTIN states.
- **REQ-S11-008** — Six manual comparison destinations share a tested invoice summary format. Verify native versioned vendor schemas, units, item taxes, credential scopes and reconciliation in approved sandboxes before supporting native files or posting.
- **REQ-S11-009** — Implement service account scopes, API key rotation, quotas, subscription delivery and replay controls.

### Evidence to check

Check each deliverable against the handoff and record evidence for any equivalent paths.

- `services/api/modules/payments/, ledger/, accounting/, reconciliation/, integrations/`
- `integrations/{upi,gateway,irp,erp,webhooks}/`
- `apps/web/features/accounting/, payment-settings/, integrations/`
- `docs/architecture/payment-state-machine.md, accounting-posting-rules.md, webhook-contract.md`
- `docs/integrations/provider-matrix.csv, API examples and sandbox instructions`

### Mandatory verification cases

1. Duplicate/out-of-order/forged webhook, mismatched amount, refund and partial settlement do not double post or falsely mark paid.
2. Every journal entry balances; trial balance and reports reconcile with deterministic fixtures; period locks and reversals work.
3. Connector import is idempotent with validation and conflict reporting; outbound webhooks reject unsafe destinations.
4. Test provider sandbox if authorized; record credentials/approval blockers and never count sandbox as live verification.

**Acceptance gate** — Core accounting and reconciliation pass deterministic tests. Each external rail is independently classified as local, sandbox-tested, live-verified or blocked; no false payment or compliance claims.

## Stage 12

**Advanced competitor gaps and industry-specific modules** · P0 · [Original instructions](../research/input/12_advanced-competitor-gaps-and-industry-specific-modules.md) · [Handoff](../implementation/handoffs/stage-12.md)

**Exit objective** — Validate each enabled adapter on its approved device and account

### Remaining instructions

- **REQ-S12-001** — Reconcile all residual claims with verified implementation, dependency, platform or precisely stated evidence gaps.
- **REQ-S12-003** — Test opt-in file import and explicit print adapters on merchant-approved Windows, Linux and macOS devices.
- **REQ-S12-004** — Finish short-lived pairing, encrypted durable queue, signed updates, diagnostics and device revocation.
- **REQ-S12-006** — Complete weighted stock, pharmacy batch safeguards, variant returns and service orders on vertical-specific fixtures.
- **REQ-S12-008** — Implement consent-aware ad placement, frequency limits, aggregate attribution and withdrawal with review.
- **REQ-S12-009** — Integrate official pass signing, updates and revocation and test on authorized Apple and Google devices.
- **REQ-S12-010** — Confirm regulated partner role and consent protocol, data minimization and revocation in an approved sandbox.
- **REQ-S12-011** — Finish device inference, localization, accessibility and offline acceptance across all supported verticals.

### Evidence to check

Check each deliverable against the handoff and record evidence for any equivalent paths.

- `services/pos-agent/, integrations/pos/{generic,vendor-adapters}/`
- `services/api/modules/verticals/, retail-media/, wallet-passes/`
- `integrations/account-aggregator/ and docs/partner-requirements.md`
- `docs/integrations/pos-compatibility.csv, vertical-compliance.md`
- `docs/requirements/coverage-report.md, scripts/report_coverage.py`

### Mandatory verification cases

1. POS agent duplicate replay, malformed input, revoked device, network outage, safe uninstall; actual device tests separately.
2. Run restaurant kitchen/split, pharmacy expiry/consent, supermarket stock and electronics warranty workflows.
3. Validate sponsored offer disclosures and privacy controls; pass adapter sandbox and AA synthetic tests clearly labeled.
4. All 68 competitor IDs and all 15 priorities have disposition; reject any tested status without passing evidence.

**Acceptance gate** — Remaining feasible gaps are implemented and tested, with a transparent platform-specific coverage report and explicit partner/hardware/legal blockers. No claim of universal POS or bank integration without evidence.

## Stage 13

**Security testing, performance optimization and deployment** · P0 · [Original instructions](../research/input/13_security-testing-performance-optimization-and-deployment.md) · [Handoff](../implementation/handoffs/stage-13.md)

**Exit objective** — Prove restoration alerting and incident response with severity review

### Remaining instructions

- **REQ-S13-002** — Complete endpoint-level authorization, operational key rotation and native SDK privacy review with independent sign-off.
- **REQ-S13-003** — Complete image and mobile scans, controlled staging assessment and severity-based remediation retests.
- **REQ-S13-004** — Run combined end-to-end fault scenarios for offline checkout, callbacks, consent withdrawal and recovery on target devices.
- **REQ-S13-006** — Exercise actual provider unavailability and physical device reconnection. Disabled sandbox callbacks and Chromium recovery passed.
- **REQ-S13-007** — Verify real TLS ingress, edge throttling, operational backup rotation and measured resource sizing on the target host.

### Evidence to check

Check each deliverable against the handoff and record evidence for any equivalent paths.

- `docs/security/threat-model.md, findings.csv, remediation.md`
- `tests/security/, tests/load/, tests/e2e/; test-result artifacts (redacted)`
- `infra/production/, compose.production.yaml, deployment and backup scripts`
- `docs/ops/{deploy,rollback,backup-restore,monitoring,incident-response}.md`
- `docs/quality/release-gates.md, performance-results.md, SBOM files`

### Mandatory verification cases

1. Run security scans and verify fixes; tests cannot access external targets except expressly authorized ones.
2. Run full local end-to-end suite, load benchmark and crash/recovery drill; report measurements and limitations.
3. Restore backup into isolated environment and compare ledger/receipt checksums; validate rollback instructions.
4. Install from clean checkout and production-profile dry run; record live deployment status separately.

**Acceptance gate** — Security and QA gates pass for tested scope, self-hosted deployment and restoration are reproducible, and live deployment or app-platform blockers remain explicit. Do not deploy without approval.

## Stage 14

**Documentation, distribution and public open-source release** · P0 · [Original instructions](../research/input/14_documentation-distribution-and-public-open-source-release.md) · [Handoff](../implementation/handoffs/stage-14.md)

**Exit objective** — Reproduce signed artifacts and collect independent release approval

### Remaining instructions

- **REQ-S14-002** — Source archive reproduced, clean installation and seed verified. Repeat self-host guide using the exact built images and compare native package reproducibility on the reviewed signing toolchains.
- **REQ-S14-003** — Perform release-tree, native binary, bundled asset and transitive license clearance before redistribution.
- **REQ-S14-009** — Produce signed release packages, checksums, image digests, notices and independent provenance for approved targets.

### Evidence to check

Check each deliverable against the handoff and record evidence for any equivalent paths.

- `README.md, CHANGELOG.md, CONTRIBUTING.md, CODE_OF_CONDUCT.md, GOVERNANCE.md, SECURITY.md`
- `docs/user/, docs/developer/, docs/ops/, docs/integrations/, docs/mobile/`
- `docs/requirements/final-coverage.md, docs/release/acceptance-report.md, blockers.md`
- `release/ artifact manifest, checksums, SBOM and notices; publication checklist`
- `scripts/verify_release.* and issue/PR templates`

### Mandatory verification cases

1. Clean install, full regression, artifact checksum verification, license/secret scan, backup/restore and demo run.
2. Validate every competitor and requirement disposition, no orphan or falsely tested records.
3. Verify docs commands on available environment, broken links, API schema and version consistency.
4. Confirm public release/store submission only if authorized; report unavailable signing or live providers separately.

**Acceptance gate** — Release candidate is documented, reproducible and audited for tested scope. Public publishing and store acceptance are distinct authorized actions; all blockers remain visible and no untested functionality is declared complete.
