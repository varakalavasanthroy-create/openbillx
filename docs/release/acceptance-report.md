# OpenBillX acceptance report

Status is a tested developer build. The full requested product remains incomplete and all 14 stage gates are PARTIAL. Stage handoffs distinguish implemented behavior, unfinished development, source uncertainty and external access. No production readiness or app-store acceptance has been established.

## Working product

The web app supports merchant registration, catalog and stock, server-validated cash checkout, private QR/PDF receipts, invoice register, full refund, consent-aware local campaign previews, consumer wallet, manual receipts, warranty dates, budgets and trial balance. APIs also provide item returns, purchasing, private sharing, equal splits, period locks, safe metric queries, local payment protocol tests and canonical file import. Flutter merchant and consumer apps contain focused shared-client workflows, with their remaining parity recorded separately.

## Executed tests

| Suite | Passed | Failed | Skipped |
|---|---|---|---|
| api-tests.xml | 20 | 0 | 2 |
| postgres-tests.xml | 22 | 0 | 0 |
| runtime-role-tests.xml | 3 | 0 | 0 |

SQLite skips the PostgreSQL-specific role checks. PostgreSQL tests include both raw RLS checks and full checkout/consumer claim through a non-owner runtime role. Browser verification passed one end-to-end walkthrough that covers checkout, offline replay, receipt claim, wallet display, refund, accounting, responsive overflow and automated WCAG overview checks on desktop and phone. Accessibility checks are limited to the tested screens.

Flutter shared package analysis has no findings and four tests pass, including SQLite queue reopen and stable retry identity. Merchant and consumer analysis has no findings and each signed-out widget test passes. Full device integration and native feature parity remain incomplete. Node production build, TypeScript and Python lint/format checks pass. The API test client emits a deprecation warning about its HTTP transport package.

Python and npm dependency scans reported no known vulnerabilities at the recorded check. Bandit reported six low-severity findings, reviewed in docs/security/findings.csv. Full container, mobile, DAST and broader production security scans remain open. Scanner results establish the scope and date of those checks.

## Recovery and performance

The isolated SQLite backup restore preserved every compared invoice, stock and journal row. A small local benchmark completed 40 requests at concurrency four. Measured throughput was 8.56 requests/second, p50 92.68 ms and p95 1724.06 ms. It used synthetic SQLite data and supplies no production capacity or SLO guarantee. The worker was outside that benchmark. PostgreSQL crash recovery and full document-consistent hosted restore remain unverified.

## Build and access blockers

The Android SDK installation succeeded after temporary files were cleared. APK assembly encountered Java trust/proxy configuration problems. A retry with the environment CA and proxy settings reached Gradle extraction and exhausted the Cloud disk. Container assembly also exhausted the approximately 8 GB workspace on retry. Temporary caches were cleared to preserve source and test records. No APK, AAB, iOS archive or verified container image is included. iOS needs a Mac/Xcode environment. Release signing, devices and printer hardware are unavailable.

The current repository and Project target is openbillx. Before the rename, creation of receipt-grove was attempted with both GraphQL and REST and rejected by GitHub, including HTTP 403 Resource not accessible by integration. GitHub Project creation was also rejected. A connection recheck and a permitted retry did not resolve this. The browser fallback failed to initialize even after reset. No remote repository or Project was created. ResumeForge-ATS received no changes.

The designated /codex output directory is unavailable to the selected Cloud execution user. Normal and escalated directory creation failed with permission denied, and sudo is unavailable. Source and a local archive are preserved inside the writable project workspace. Export into the designated output directory remains blocked by that filesystem constraint.

## Remaining implementation

Outstanding work includes effective tax rules and full statutory invoicing, OIDC/MFA/recovery, store-specific roles, privacy request fulfillment, complete inventory/purchasing/shift workflows, CRM segmentation and inbox, coupons and loyalty policies, durable reminders/groups/subscriptions, complete offline startup, mobile feature parity, Indic OCR/voice/on-device models and translations, full accounting/provider adapters, actual vertical workflows, vendor/printer integration, wallet passes, AA partner work and production operations. All original obligations remain in traceability.csv and the supplied prompts.

## Decisions made

The project is named OpenBillX (`openbillx`) following the requested rename. Private repository visibility was selected for the attempted creation while development is incomplete. Original code uses Apache-2.0 provisionally, in line with the requested open-source direction. Next.js/FastAPI/PostgreSQL/SQLite/Flutter form the selected baseline. Tax calculation is exclusive, issuance dates use Asia/Kolkata and offline sales remain provisional until server acceptance. These choices are recorded in the architecture decisions.
