# Stage 06 · Merchant and inventory

Gate is PASS for core merchant workflow.

The browser suite onboarded merchant and cashier accounts and exercised stock and sales. The database suites checked supplier ownership, receipt replay, stocktake conflict, transfer cost, partial returns, store grants, last-unit contention, catalog error rollback and sales windows. The overview passed the scripted desktop and narrow viewport accessibility checks. Full accessibility and complex inventory lifecycles require separate review.

## Implemented or recorded

Web catalog, stock adjustment, low-stock view, invoice register and all-time sales summary are implemented. APIs cover suppliers, purchase receipt and immediate store transfers.

Migration 0008 adds optional per-store moving average valuation for new items. Purchase receipts, COGS, transfer and restock tests reconcile value. The web app supports purchase approval, partial receipt, stocktake and dispatch.

## Current revision

[Catalog import](../../architecture/import-schema.md) reports row errors and commits a validated batch atomically with a replay key. Store and date filters on the sales summary reject inaccessible stores and inverted intervals.

For REQ-S06-005, the [inventory ledger](../../architecture/inventory-ledger.md) documents the store report, scoped history cursor and one grouped balance query per catalog page. The [metric dictionary](../../architecture/metric-dictionary.md) describes the existing sales calculations for REQ-S06-006. The report preserves the distinction between an unknown value and a recorded zero. A cashier cannot read the cost endpoints. No schema migration or third-party dependency was added.

On Linux with Python 3.12.14, run `PYTHONPATH=services/api .venv/bin/pytest -q tests/test_inventory_ledger.py tests/test_store_operations.py`. The [eight SQLite tests](../../quality/inventory-tests.xml) passed. The new catalog and movement tests also passed on PostgreSQL 17.12. They verify one stock query for 200 products, exact fractions, permission denials and pagination across new arrivals. The accounting example ends with two units worth 301 paise and one transferred unit worth 151 paise. The combined value matches the 452 paise inventory account after a replayed stocktake.

With the migrated API and production web build running locally, `CHROMIUM_PATH=/usr/bin/chromium npx playwright test inventory.spec.ts` passed in Chromium using Node 24.22.3. It checked retry after a failed history request and a branch switch at mobile width. Roll back the web view, API and generated contracts together. Existing movements remain unchanged.

## Sales comparison

For REQ-S06-007, the merchant can compare issued amounts by date, store and SKU, open a group to inspect invoice lines, and export matching lines across all pages. See the [metric dictionary](../../architecture/metric-dictionary.md). The two [focused tests](../../quality/issued-tests.xml) in `tests/test_issued_sales.py` passed on SQLite and PostgreSQL 17. They reconcile a discounted sale after a partial return, reject oversized reports and check role, branch and account restrictions after a grant changes.

The Chromium scenario in `tests/e2e/issued-sales.spec.ts` passed with a production web build. It delays the first list of stores and checks keyboard opening, network retry, denied exports, branch and SKU filtering, paging, a CSV spanning pages and the visibility of gross sales at 375 pixels. The comparison becomes available after the initial store selection, so that selection cannot close the panel mid-request. Roll back the page, report router and generated contract together. This change adds no database migration. Shift controls and manager review remain open.

## Remaining work

Legacy cost conversion, purchase invoice matching, batch, serial and expiry tracking, shifts, advanced reporting and broader administration remain.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.

## Form contrast

On Chromium with a fresh SQLite database the [issued sales test](../../../tests/e2e/issued-sales.spec.ts) reproduced placeholder contrast of 2.75 to 1 on white at 3659382. The input border measured 1.34 to 1. The updated shared styles give 5.67 to 1 for the hint and 3.87 to 1 for the border. The test now reads computed colors, checks opacity and enforces minima of 4.5 and 3 respectively before exercising filtering, export and a simulated access denial. It passed on the rebuilt standalone web app. Repeat after theme changes. Review other backgrounds, focus states, screen readers and localized errors separately.
### Store operations at schema 0019

The [valuation decision](../../architecture/adr/0005-lot-costs.md) covers product variants, batches, approved adjustments, reservation timing and expiry. Purchase receipts carry the batch on each partial receipt. Cancel an unreceived order or dispatch using its recorded state. The import preview and atomic rollback retain the existing CSV format. Use product creation for new tracked SKUs. The [merchant tests](../../quality/merchant-tests.xml) include competing buyers, refund replay, transfer receipt, scoped visibility, cash count differences, independent review and immutable receipt defaults.

Each cash register is tied to a sign-in and store. A session may have one active shift at a location, including when used in multiple tabs. Count the opening float before sales. Only cash actually posted in that session while open is counted. A different supervisor can close an abandoned register with a reason and review discrepancies. Sign-ins identify sessions, not physical hardware. Reconcile offline sales before closing.

Store preferences apply to future receipts and new products. A staff warning preference changes what Overview shows. The messaging sandbox remains local. [Administrative checks](../../quality/admin-tests.xml) verify restricted summaries. The [merchant settings register](../../requirements/merchant-settings.csv) maps the source categories to OpenBillX controls. No third-party feature parity is asserted. The [browser workflow](../../../tests/e2e/merchant-flows.spec.ts) uses purely synthetic product and financial records.

## Billing and reporting update

The first-sale checklist links owner setup, inventory, staff and accounting. Seller confirmation checks the state and GSTIN checksum before a one-time lock. Issued-sales jobs bind the actor, filters, original rows and ten-minute lifetime. A changed result must be requested again. Test live localization, keyboard navigation with assistive technology and real user retention policy separately.
