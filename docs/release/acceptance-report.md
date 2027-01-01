# OpenBillX staging acceptance

The [post-0cbc259 review](../release/post-checkpoint.md) records 95 of 141 original instructions verified locally. The [checkpoint register](../requirements/post-0cbc259.csv) identifies 46 remaining rows with EXTERNAL_GATE_BLOCKED dependencies and outstanding engineering work. No stage has independent production approval.

The [candidate checks](../release/post-checkpoint.md#candidate-verification) cover 47 operations twice on private staging and on a separate clean Compose runner. [Trivy](../quality/container-scan.json) reported zero High or Critical package findings in each of the three rebuilt runtime images. The [download runbook](../release/downloads.md) covers previews and signing. Public distribution remains EXTERNAL_GATE_BLOCKED.

The [deployment checks](../release/operations-review.md) record the MFA and recovery aliases, optional scanner, metrics, offline payment contracts, benchmark and notice generation. Private staging passed 47 checks twice and both browser groups on schema 0024 at 07ac8a1. At e0fcba2 all 47 service checks passed before and after restart. Both Chromium groups passed again, covering 17 tests. The [partner trials](../../integrations/provider_trials/README.md) add limited evidence for stages 04, 07, 09 and 11. [Mobile capture](../mobile/capture.md) records the scanner, receipt link, printer simulation and connected client results. The historical image scan has been superseded by the [three-image review](../quality/container-scan.json). Commercial and device approvals remain open.

The [Sprint 2 report](sprint-2.md) records the modular split and migration 0023 receipt checks at a8ceceb. Hosted checks passed. A private staging run exposed a catalog form race. See the [Sprint 3 record](../release/sprint-3.md) for the correction, OCR and local POS tests.

[The Sprint 1 record](sprint-1.md) separates the 0022 security checks from the earlier 0021 private deployment. See [operator steps](../ops/sprint-1.md) for rate limits, TLS configuration and recovery. All live gates remain [blocked](blockers.md).

[Draft PR 4](https://github.com/varakalavasanthroy-create/openbillx/pull/4) continues from 0ee1baf. [Application baseline c7a962c](https://github.com/varakalavasanthroy-create/openbillx/commit/c7a962cbbb31e927d13d6ef942cf34126ba5a6e5) was an earlier private staging build with synthetic data. **Production remains blocked.**

The [requirement register](../requirements/review-matrix.csv) records 91 of 141 original instructions with complete local evidence. 43 of the 93 instructions open at e4a581a now have passing local coverage. The other 50 retain their next steps. The 62 narrower tests overlap the originals. All 14 independent reviews remain open. See the [stage handoffs](../implementation/status.md) for the limits of each local pass.

## Billing and reporting since 54c6f3e

Six of the 56 original items open at that revision now have local functional coverage. REQ-S05-001, REQ-S05-003 and REQ-S05-004 cover price lists, draft states, immutable issue and checkout. REQ-S06-001 and REQ-S06-002 cover owner onboarding, report filters, access and expiring jobs. REQ-S11-006 covers internal accounting and manual bank corrections.

The [focused PostgreSQL run](../quality/trade-tests.xml) contains 59 passing tests. The [ledger rerun](../quality/ledger-tests.xml) rechecked 18 cases after the cash report separated gross receipts, charges and reversals. See [checkout controls](../architecture/adr/0006-billing-controls.md) and [the ledger](../architecture/accounting-posting-rules.md). Reproduce the cross-client examples in tests/fixtures/tender-vectors.json with the Python trade tests, npm run test:web and flutter test from packages/mobile-core. Use tests/e2e/trade.spec.ts and tests/e2e/issued-sales.spec.ts for the web journeys.

Local acceptance covers a keyboard scanner, synthetic INR sales, programmatic accessibility checks, internal notes and manual bank records. Actual scanners and printers, human screen-reader and translation review, professional approval of GST and corrections, signed mobile builds, production bank and provider checks remain separate release conditions. The [delta register](../requirements/delta.csv) keeps outstanding product capabilities distinct from the source claims. Do not use the private instance for real financial or customer data.

## Scan recovery

[Scan tests](../quality/scan-tests.xml) exercise a tilted receipt, single-page PDF rasterization, file damage, ownership, retry limits and mandatory review. Receipt extraction remains local. The [OCR handoff](../implementation/handoffs/stage-10.md) lists the platform and language limitations. The readiness regression test compares the running API's expected schema with Alembic's migration head.

## Optional wallet offers at 0020

A local, first-party offer slot requires separate consent. [PostgreSQL checks](../quality/sponsored-tests.xml) cover owner approval, permission changes, daily frequency limits, disclosure and aggregate reporting. [Stage 12](../implementation/handoffs/stage-12.md) still requires native and policy review. No third-party advertising, credit or external delivery is enabled.

## Merchant operations at 0019

[Merchant transaction tests](../quality/merchant-tests.xml) and [administration checks](../quality/admin-tests.xml) exercise the five updated stage 6 requirements. See [the stage handoff](../implementation/handoffs/stage-06.md) for the valuation, authorization and release boundaries. The web speech draft requires device testing and remains open.

## Business provisioning at 0018

The [owner workflow](../ops/tenant-devices.md) supports creating a business, editing its profile, registering a device against one store and revoking the credential. [Ten database tests](../quality/provisioning-tests.xml) passed on PostgreSQL. The [restore drill](../quality/postgres-restore.txt) compared 36 populated tables and found 89 policies. The [browser case](../../tests/e2e/provisioning.spec.ts) covers switching businesses and device authorization at desktop and narrow widths. Service credentials grant only store metadata access. Production and independent review remain open.

## Database isolation at 0017

The [new access policies](../security/database-boundaries.md) cover all 53 application tables under the restricted role. The [staged upgrade](../quality/identity-grants.json) records before and after counts and the migration source digests. The [restore](../quality/identity-recovery.json) checks all ordered row digests and document contents in isolation. A [focused PostgreSQL run](../quality/identity-scope-tests.xml) passed 22 tests, including lock waits, registration, both invitation paths, document processing, alerts and dispatch. Independent security and infrastructure review remain open.

## Private browser exercise

The [12 browser cases](../quality/staging-browser-0017.json) passed in one run with one worker. Eleven used the private web and API stack. The twelfth exercised the separate consent demo on loopback. They covered a lost checkout response, offline reload, consumer claim, expense export and group revocation, staff access removal, campaign withdrawal and stock history. Test copies replaced the development origin, generated fresh synthetic credentials and redirected screenshots to the private test directory. The API test client and browser used the configured hostname with a temporary loopback certificate. No external ingress, live provider or actual customer data was involved.

## Mobile startup and recovery

[Both iOS roles](../quality/mobile/simulator-checks.json) passed a fresh simulator launch and relaunch at 4e315ab. The [four developer archives](../quality/mobile/simulator-artifacts.json) matched their GitHub sizes and digests. The [build guide](../mobile/build.md) explains the signed-out check, Linux tests and signing restrictions. REQ-S09-009 covers simulator work and conditional signing rules. Physical devices, TestFlight, distribution, native security and store approvals remain outstanding.

Four [migration 0017 trials](../quality/recovery-and-load.md) verified 480 sales and their retries. Every restore matched the original records. Some operations exceeded latency targets. Live capacity and provider recovery remain unverified.

## Staging at 6908627

The [schema 0018 staging record](../quality/staging-0018.json) covers synthetic tests only. All 42 core checks passed before and after restarting the web service, API, worker and database. The isolated backup restore verified 11,021 rows in 57 tables and checked all 48 retained documents. The restricted database role saw zero unscoped rows.

All 14 browser cases passed, including the two-session campaign conflict. Thirteen exercised private staging through a loopback TLS proxy and one used an isolated consent demo. The command-line POS test confirmed correction, duplicate suppression, key rotation, replay and revocation. Two invoices were posted and the revoked device could not issue a third.

Both extended runs denied reads and verification immediately after 20 revocations each. Each 200-line cart produced one invoice and a balanced ledger. The [four-register trials and web timings](../quality/recovery-and-load.md) still show latency misses. Hosted runners, simulators and private staging provide no independent production sign-off.

## Merchant-selected exports

[REQ-S12-003](../integrations/pos-compatibility.md) covers explicit file selection, a one-time drop folder and a print fixture preview. The hosted Windows, Linux and macOS checks use temporary synthetic inputs. A separate [local API test](../quality/pos-agent-tests.xml) committed a two-product sale, dropped the response and replayed the queue. One invoice and two sale movements remained. Session revocation stopped the next sale. REQ-S12-004 adds [23 passing tests](../quality/paired-tests.xml) across the export, pairing, provisioning and replay workflows. The encrypted queue requires a separate operator session for checkout. Printer hardware, licensed vendor exports and managed key storage remain open.

## Synthetic reconciliation

[REQ-S12-010](../integrations/account-aggregator.md) covers official consent and participant research, a provider-neutral interface, and an isolated synthetic sandbox. [Six Python tests](../quality/aa-tests.xml) and a [Chromium workflow](../quality/aa-browser.json) passed. No banking service is enabled. The simulator runs separately on loopback and the receipt wallet works with the service absent. Live access requires regulated participants and independent approval.

## Checkout and recovery at c7a962c

The c7a962c [private deployment](../quality/checkout-deployment.json) passed 42 synthetic checks on each side of a full restart. The [recovery drill](../quality/checkout-recovery.json) restored a stopped-write backup separately. All 28 retained files matched their digests. A repeat migration preserved 3,437 rows across 53 data tables. [Runtime checks](../quality/checkout-grants.json) retained 53 policies on 45 of 54 public tables and read-only migration history.

The [proxy probe](../quality/checkout-proxy.json) included 484 requests at 777 ms p95. All 20 receipt revocations immediately denied direct reads and verification. Across four workers, store read p95 was 712.38 ms and checkout replay p95 was 854.83 ms. All 120 replays returned one invoice. API middleware alone recorded p95 of 614 ms for those reads and 753 ms for those retries. For each route, the sample includes the 120 successful requests between the initial sale and replay and the summary read. It excludes readiness checks. That puts the API above target even before web proxy overhead. The prior replay p95 was 455.60 ms. The local target is 250 ms. The [monitoring check](../quality/checkout-monitor.json) recorded 816 requests and 0 server errors in its observation window. It rejected identifying input, raised the expected alarm on missing database data and cleared the alarm on recovery.

Checkout now prices the cart in request order using one scoped product query. A grouped query reads store quantities and costs. A separate retry path uses the original signed-in actor, permitted store and request digest. In the [cart regression tests](../../tests/test_cart_queries.py), a PostgreSQL owner retry used five database reads and retained both locks. On private staging, a 200-item sale for 39,900 paise exhausted exactly 200 balances. A retry returned the same invoice without a receipt token. Both a changed store and an attempt to sell the exhausted stock failed with HTTP 409. The trial balance remained balanced. A single issuance took 1,679 ms, compared with 4,034 ms on 63b5d20. These single observations on shared infrastructure cannot establish capacity.

A [repeat on the same revision](../quality/checkout-repeat.json) after the separate database trials recorded 448.02 ms p95 for 120 reads and 724.13 ms p95 for 120 replays. The second 200-item sale took 198 ms to issue. All 42 checks passed again. Every retry returned the original invoice, the journals balanced and both invalid requests returned 409. These samples vary on a shared host. The high-latency runs remain part of the release decision.

The [checkout runs](../quality/recovery-and-load.md) provide two new four-register samples. Production acceptance still needs sustained capacity, target devices, approved providers and independent reviews. The 64 open instructions include 41 P0 and 23 P1 items. Sixteen of the 80 open at 0ee1baf have since gained local test evidence.

## Changes since e4a581a

The web wallet now allocates current receipt totals by item, percentage or minor amount. [Currency-specific budgets and CSV exports](../user/guide.md) apply refunds exactly once. Private groups require one-time invitation acceptance. Owners choose which fields to send and can revoke a share or remove the member. Removing a membership clears its saved snapshots.

The [operator dashboard](../ops/monitoring.md) aggregates sanitized API records, queue delays, database connections, event acknowledgements, campaign estimates and local backup age. A [redaction and recovery exercise](../quality/ops-probe.json) triggered a local alarm and cleared it after valid data arrived. Four [local monitoring tests](../quality/ops-tests.xml) cover fault reporting, permissions, redaction and recovery. Remote paging, storage rotation and signed incident exercises remain open.

The [customer guide](../ops/customer-engagement.md) describes duplicate review, import, assigned support, recorded feedback, frozen campaign audiences, budget limits, channel blocks and local delivery. The loyalty policy covers points, coupon eligibility, concurrent use limits and returns. Linked consumers can export rewards, withdraw consent and remove the link. Owners can configure and reauthorize the messaging sandbox. External transport is disabled.

## Regression results at c7a962c

The [pull request checks](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52764722557), [branch checks](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52764714223) and [build jobs](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52765000408) passed. The database, browser, native and container reports cover c7a962c. The initial build run was cancelled. The manual replacement ran all five build jobs with the Intel simulator option. The [archive record](../quality/hosted-checks.json) lists the original SHA-256 values. The workflow keeps passing test reports for seven days.

| Check | Observed result | Evidence |
|---|---|---|
| SQLite | 151 passed, six PostgreSQL-only cases skipped | [JUnit](../quality/api-tests.xml) |
| PostgreSQL 17 | 156 passed, one SQLite-only case skipped | [JUnit](../quality/postgres-tests.xml) |
| Chromium | Eleven scenarios passed, including branch inventory, category allocation, group revocation, campaign scheduling, consent withdrawal, offline replay and checkout | [Browser report](../quality/browser-results.json) |
| Wallet | No installation eligibility errors, horizontal overflow or automated WCAG A and AA findings on the tested wallet page at 390 and 1280 pixels. Reward enrollment had keyboard focus coverage. | [Local Chromium check](../quality/wallet-pwa.json) |
| Android and iOS | Both Android debug and both unsigned iOS simulator bundles passed checksum and nested file inspection | [Mobile digests](../quality/mobile/checkout-artifacts.json) |
| Recovery | The isolated PostgreSQL restore matched 32 populated tables, migration 0017 and 80 public policies | [Restore record](../quality/postgres-restore.txt) |
| Security | Hosted pip-audit and npm audit reported no known vulnerabilities at scan time. The service scan recorded 12 low and six medium findings. The six medium checks concern constant SQL policy expressions in migration 0017. | [Findings](../security/findings.csv) |
| Redistribution | The upstream notice for ten sharp-libvips variants matched their recorded source commit. The client-only 0.0.1 attribution remains unresolved. Native redistribution requires independent review. | [License policy](../compliance/license-policy.md) |

The full hosted suites supersede the interrupted local database runs. An earlier local administration check timed out waiting for access on a loaded host. The prior nine cases completed against the standalone build with longer local waits. The current hosted runs used standard timeouts. Starlette issued a transport deprecation warning. Device installation, screen reader testing, store signing and real provider behavior remain unverified.

## Earlier private staging

The operator stopped writes, preserved a PostgreSQL dump and private documents, then applied migration 0016. The upgrade retained all measured counts and added seven access policies. The application uses existing runtime images with read-only application mounts, pinned Python additions and Poppler. The runtime database role has neither superuser nor row-security bypass privileges.

A [separate restore of that staging backup](../quality/staging-restore.json) reached 0015 on a disposable PostgreSQL 17 cluster. Seven original counts matched. The application verified all 18 retained document digests. Running the restricted migration again preserved the ordered row digests of all 1,632 records across 49 existing data tables. The four new tables were empty with active row security under the runtime role. The schema version table remained read-only to that role.

The 63b5d20 redeployment kept schema 0016 and retained the measured counts. A [second isolated restore](../quality/redeploy-restore.json) matched the saved counts, verified all 24 retained document digests and preserved 2,333 rows across all 53 data tables after reapplying the restricted migration. The new stock checks read the sale and opening balance on different pages. The catalog and valuation each showed one unit after replay, without assigning a price to missing cost data.

An early post-restart check exposed a receipt revocation race. FastAPI had sent success before the database committed. The [transaction tests](../../tests/test_commit_boundary.py) reproduced that ordering and verified that a failed commit can no longer acknowledge a write. The patched API now completes the transaction before response headers are sent. All 42 [staging checks](../quality/staging-check.json) passed before and after a service and database restart. That probe also passed all 42 checks.

The [web proxy probe](../quality/private-proxy.json) tested 20 receipt revocations and immediately received 404 for all 20 direct reads and all 20 verification attempts. Four clients sent 120 store reads and 120 checkout retries without issuing another invoice. Read p95 was 230.56 ms and retry p95 was 455.60 ms. The latter missed the 250 ms target. The full probe made 467 API requests. Its p95 was 312 ms and its maximum was 2,642 ms.

An earlier store read returned HTTP 500 through the web proxy when the upstream request took 30.6 seconds during competing local tests. The latest runs cannot rule out recurrence at higher load.

## Restricted database comparison

Two [fresh four-register trials](../quality/recovery-and-load.md) on schema 0016 retained all 240 sales and 240 retries. The second trial exceeded the 250 ms p95 target for dashboard reads, reconnects and sandbox callbacks. Both met the 500 ms checkout target.

The earlier benchmark covers eight trials of 120 sales each on a shared four-vCPU, 16 GiB host. A four-register reconnect trial exceeded the 250 ms retry target at 334.84 ms. The API now joins accounts to sessions and memberships to tenants. It still locks both rows and checks session validity after waiting. [Expiry and concurrent logout tests](../../tests/test_session_lock.py) verified that a waiting checkout cannot issue an invoice after session revocation. All four follow-up trials met the local p95 targets. Production sizing, sustained traffic and independent operational acceptance remain open.

A ninth four-register [migration trial](../quality/restricted-grants.json) preserved every checkout and replay. The callback p95 reached 300.93 ms against the 250 ms local target. This remains a performance risk.

## Migration permissions

Staging initially allowed the API role to change the Alembic version table through default grants. The [production migration command](../../scripts/migrate_runtime.py) runs the upgrade and restricts version access in one transaction. The [PostgreSQL tests](../../tests/test_runtime_migration.py) exercise repeat upgrades, denied writes, inherited access and row-security bypass. The [deployed check](../quality/runtime-grants.json) preserved record counts and verified read-only migration access before and after this upgrade. The 0016 baseline had 53 policies on 45 application tables. Migration 0017 covers all 53 application tables with 80 policies. Alembic history remains read-only to the application. Independent review of these rules and infrastructure permissions is outstanding.

## Developer builds

The [package comparison](../quality/mobile/comparison.json) found differences in every complete debug APK and simulator package across the two builds. See [build details](../mobile/build.md) for file-level results.

The [container job](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52765000408/job/163315239979) checked the development stack. For historical context, the prior [connected-client exercise](../quality/connected-clients.md) used one disposable API for the web and both Flutter clients. The [OCR language trial](../quality/ocr-language-trial.json) still requires human verification. Earlier Hindi samples missed two of three printed totals.

## Reproduction

1. In a clean checkout, install the [prerequisites](../../README.md#quick-start). Run `make bootstrap`, `make verify`, `make migrate`, `make test`, `make schema` and `make build`. Verify source checksums before changing generated output. Regenerating the source manifest is a maintainer operation.
2. Run `TEST_DATABASE_URL="${TEST_DATABASE_URL:?Use a disposable test database}" PYTHONPATH=services/api .venv/bin/pytest -q`. The suite recreates tables. Never point it at a shared database. Run `bash scripts/check_postgres_recovery.sh` separately with Docker for a seeded upgrade and fresh restoration.
3. Run `make api` and `npm run start -w apps/web` in separate shells. Run `CHROMIUM_PATH=/usr/bin/chromium npx playwright test` on Linux or install the Playwright browser and omit CHROMIUM_PATH. The local suite ran with `--timeout=120000` under shared load. Run `.venv/bin/python scripts/benchmark.py` against disposable data only.
4. Follow [mobile checks](../mobile/build.md) and run `.venv/bin/python scripts/mobile_inventory.py`. Use `.venv/bin/pip-audit -r requirements.lock`, `npm audit`, `.venv/bin/bandit -r services` and the [history scan](../security/remediation.md). Review any matches.
5. For the evidence indexes, run `python3 scripts/research_index.py`, `python3 scripts/review_matrix.py` and `python3 scripts/report_coverage.py`. Run `python3 scripts/check_docs.py` and `.venv/bin/python scripts/validate_traceability.py`. The link check covers local Markdown destinations, excluding supplied inputs. It does not test remote URLs.


6. With the synthetic web stack running, run `CHROMIUM_PATH=/usr/bin/chromium node scripts/check_wallet_pwa.mjs http://localhost:3000`. This check creates a private test account and purchase. It requires a regular temporary Chromium profile.
7. Run `bash scripts/check_postgres_recovery.sh` on an isolated Docker host. On synthetic private staging, run `.venv/bin/python scripts/staging_check.py --base "$PRIVATE_HTTP_BASE" --origin "$PUBLIC_WEB_URL" --revocation-cycles 20 --profile-stores`. The test creates synthetic history. Never use real customers.
8. Run `make production-check` and review the [remaining requirements](blockers.md). A passing CI build does not authorize a public launch.

## Upgrade and rollback

Back up the database and private documents together. Migration 0007 adds staff assignments and payment and refund events. Assign stores to existing multi-store staff. Review historical cash credits against till records. Migration 0008 adds optional per-store cost tracking for new products. Legacy quantity-only items retain unknown cost. Migration 0009 retains tax-exclusive prices for existing products. Older offline requests without quotes can still use the current catalog. Review them before reconnecting.

Migration 0014 adds private wallet profiles and care records, delivery clocks and alerts, append-only activity and raster digests. Migration 0013 adds audit and event correlation, scoped indexes and tenant module settings. See the [upgrade procedure](../ops/deploy.md) before maintenance. Migration 0010 adds wallet policies, reviewed scan imports and campaign audiences. Migration 0011 creates append-only bank entries. Migration 0012 adds account protection, reminder preferences, campaign limits and append-only split plans and events. Protect the [independent MFA key](../ops/account-security.md) before enrollment. Restore the matched prior database, documents and application revision to roll back. Reconcile any later transactions before accepting new writes. The isolated PostgreSQL drill upgraded 0009 through 0014. All seventeen tested tables matched, including the new private records.


Migration 0017 restricts identity and job access and adds five indexes. Migration 0016 adds allocation rules, expense splits, private memberships and snapshots. It preserves existing receipt categories. Migration 0015 adds the directory, scoped support records, reward links, immutable campaign reviews and delivery timers. See [deployment and rollback](../ops/deploy.md) and [recovery](../ops/backup-restore.md) before restarting workers.
