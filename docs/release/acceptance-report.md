# OpenBillX staging acceptance

[Draft PR 4](https://github.com/varakalavasanthroy-create/openbillx/pull/4) continues from 0ee1baf. [Application revision 69b3f85](https://github.com/varakalavasanthroy-create/openbillx/commit/69b3f8510f1651b7965e6d59881b430bbe23868f) is running on private staging for synthetic tests. **Production remains blocked.**

The [requirement register](../requirements/review-matrix.csv) records 69 of 141 original instructions with complete local evidence. Eight of the 80 previously open instructions now have passing local coverage. The other 72 retain their next steps. The 62 narrower tests overlap the originals. All 14 independent reviews remain open. See the [stage handoffs](../implementation/status.md) for the limits of each local pass.

## Changes since 0ee1baf

The [customer guide](../ops/customer-engagement.md) describes duplicate review, import, assigned support, recorded feedback, frozen campaign audiences, budget limits, channel blocks and local delivery. The loyalty policy covers points, coupon eligibility, concurrent use limits and returns. Linked consumers can export rewards, withdraw consent and remove the link. Owners can configure and reauthorize the messaging sandbox. External transport is disabled.

## Regression results

The [pull request checks](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52700394617), [branch checks](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52700388943) and [build jobs](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52700388993) passed. The database and browser evidence comes from GitHub's complete runs. The [archive record](../quality/hosted-checks.json) lists the original SHA-256 values. The workflow keeps passing test reports for seven days.

| Check | Observed result | Evidence |
|---|---|---|
| SQLite | 134 passed, three PostgreSQL-only cases skipped | [JUnit](../quality/api-tests.xml) |
| PostgreSQL 17 | 136 passed, one SQLite-only case skipped | [JUnit](../quality/postgres-tests.xml) |
| Chromium | Nine scenarios passed, including campaign scheduling, withdrawal, offline replay, merchant and consumer flows | [Browser report](../quality/browser-results.json) |
| Wallet | No installation eligibility errors, horizontal overflow or automated WCAG A and AA findings on the tested wallet page at 390 and 1280 pixels. Reward enrollment had keyboard focus coverage. | [Local Chromium check](../quality/wallet-pwa.json) |
| Android and iOS | Both Android debug and both unsigned iOS simulator bundles passed checksum and nested file inspection | [Mobile digests](../quality/mobile/build-artifacts.json) |
| Recovery | The isolated PostgreSQL restore matched 28 populated tables, migration 0015 and 46 public policies | [Restore record](../quality/postgres-restore.txt) |
| Security | Hosted pip-audit and npm audit reported no known vulnerabilities at scan time. Eleven low-severity Bandit findings remain reviewed. | [Findings](../security/findings.csv) |
| Redistribution | The upstream notice for ten sharp-libvips variants matched their recorded source commit. The client-only 0.0.1 attribution remains unresolved. Native redistribution requires independent review. | [License policy](../compliance/license-policy.md) |

The full hosted suites supersede the interrupted local database runs. An earlier local administration check timed out waiting for access on a loaded host. All nine cases completed against the standalone build with longer local waits, and the hosted runs passed with standard timeouts. Starlette issued a transport deprecation warning. Device installation, screen reader testing, store signing and real provider behavior remain unverified.

## Private staging

The operator stopped writes, preserved a PostgreSQL dump and private documents, then applied migration 0015. The upgrade retained all measured counts and added eight access policies. The application uses existing runtime images with read-only application mounts, pinned Python additions and Poppler. The runtime database role has neither superuser nor row-security bypass privileges.

An early post-restart check exposed a receipt revocation race. FastAPI had sent success before the database committed. The [transaction tests](../../tests/test_commit_boundary.py) reproduced that ordering and verified that a failed commit can no longer acknowledge a write. The patched API now completes the transaction before response headers are sent. All 37 [staging checks](../quality/staging-check.json) passed before and after a service and database restart. The final probe passed all 37 again.

The [web proxy probe](../quality/private-proxy.json) tested 20 receipt revocations and immediately received 404 for all 20 direct reads and all 20 verification attempts. Four clients sent 120 store reads and 120 checkout retries without issuing another invoice. Read p95 was 42.14 ms and retry p95 was 68.97 ms. The full probe made 441 API requests. Its p95 was 58 ms and its maximum was 226 ms.

An earlier store read returned HTTP 500 through the web proxy when the upstream request took 30.6 seconds during competing local tests. The latest runs cannot rule out recurrence at higher load.

## Restricted database comparison

The [benchmark](../quality/recovery-and-load.md) covers eight trials of 120 sales each on a shared four-vCPU, 16 GiB host. A four-register reconnect trial exceeded the 250 ms retry target at 334.84 ms. The API now joins accounts to sessions and memberships to tenants. It still locks both rows and checks session validity after waiting. [Expiry and concurrent logout tests](../../tests/test_session_lock.py) verified that a waiting checkout cannot issue an invoice after session revocation. All four follow-up trials met the local p95 targets. Production sizing, sustained traffic and independent operational acceptance remain open.

A ninth four-register [migration trial](../quality/restricted-grants.json) preserved every checkout and replay. The callback p95 reached 300.93 ms against the 250 ms local target. This remains a performance risk.

## Migration permissions

Staging initially allowed the API role to change the Alembic version table through default grants. The [production migration command](../../scripts/migrate_runtime.py) runs the upgrade and restricts version access in one transaction. The [PostgreSQL tests](../../tests/test_runtime_migration.py) exercise repeat upgrades, denied writes, inherited access and row-security bypass. The [deployed check](../quality/runtime-grants.json) preserved record counts and verified that the runtime role could still read the version after losing write access. All 37 checks passed again over 444 API requests. Review the nine tables outside row security before release.

## Developer builds

The [container job](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52700388993/job/163098089815) checked the development stack. For historical context, the prior [connected-client exercise](../quality/connected-clients.md) used one disposable API for the web and both Flutter clients. The [OCR language trial](../quality/ocr-language-trial.json) still requires human verification. Earlier Hindi samples missed two of three printed totals.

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


Migration 0015 adds the directory, scoped support records, reward links, immutable campaign reviews and delivery timers. See [deployment and rollback](../ops/deploy.md) and [recovery](../ops/backup-restore.md) before restarting workers.
