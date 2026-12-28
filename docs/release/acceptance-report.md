# OpenBillX developer build acceptance

[Draft PR 4](https://github.com/varakalavasanthroy-create/openbillx/pull/4) continues from e4a581a. The [application revision 8ba96df](https://github.com/varakalavasanthroy-create/openbillx/commit/8ba96dfdcf98a84381b754d1a5146a4401ca28a0) is deployed in private Cloud staging for synthetic testing. The [evidence summary](../requirements/evidence-summary.md) records 61 of 141 original instructions with local evidence and 80 open instructions. Another 62 narrower behavioral requirements overlap this scope. The five earlier local passes and nine partial stages in the [status register](../implementation/status.md) are limited to their named scopes. All 14 independent reviews are pending. Production remains blocked.

## Regression results

The [PR checks](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52234309713) and [branch checks](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52234303977) passed on application revision 8ba96df. Related checks cover the [register](../quality/requirements-tests.xml), [OCR scoring, contracts and release gates](../quality/release-tests.xml). The tests below include previously covered behavior and should not be added together.

| Check | Observed result | Evidence |
|---|---|---|
| SQLite | GitHub recorded 120 passes and two skips on the application revision. See the updated local suite separately. | [Database](../quality/api-tests.xml) and [hosted API tests](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52234309713/job/161529001173) |
| PostgreSQL 17 | GitHub recorded 121 passes and one skip on the application revision. Restricted-role tests exercise ownership, checkout and receipt privacy. | [Database](../quality/postgres-tests.xml) and [new workflows](../quality/pg-features.xml) |
| Chromium | Eight cases passed on the application revision, including personal item and warranty entry, a month-end subscription renewal, offline reload, provisional copy download, reconciliation, revocation, kitchen and wallet workflows. | [Hosted browser run](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52234309713/job/161529001306) |
| Flutter | Analysis passed for three packages with Flutter 3.50.2. Ten shared tests and one signed-out widget test per app passed. | [Instructions](../mobile/build.md) and [local output](../quality/mobile/mobile-test.log) |
| Connected clients | The web client and both Flutter entries used the same disposable API. Both app widgets displayed invalid sign-in messages. The web register confirmed one mobile sale and balanced journals. | [Clean checkout, test limits and reproduction](../quality/connected-clients.md) |
| Build and contracts | Web production build, generated API and TypeScript checks, four client tests, web lint, Python type checks and Ruff passed with Node 24.22.3 and Python 3.12.14. | [Setup](../../README.md#testing) |
| Dependencies | No reported npm or Python advisories at scan time. The preflight matched the Python pins and recovered 38 web notice records. Eleven web entries still need manual review. | [npm audit](../quality/npm-audit.json) and [Python audit](../quality/python-audit.json) |
| Security | Bandit reported eleven low findings. Gitleaks scanned the complete tracked tree. Account fixtures now generate unique synthetic passwords. | [Findings](../security/findings.csv) and [historical review](../security/remediation.md) |
| Recovery | SQLite ledger and private-file restore passed. PostgreSQL restored seventeen matching tables with 38 policies at 0014. | [Drill results](../quality/postgres-restore.txt) and [operator instructions](../ops/backup-restore.md) |
| OCR | Earlier baseline with four languages and seven pack combinations on 12 distinct synthetic receipts. Hindi missed two of three printed totals, also with English enabled. | [Field results](../quality/ocr-language-trial.json) and [error rates](../quality/ocr-scores.md) |
| Checkout load | Earlier local run issued 40 of 40 invoices. The p95 of 3.12 seconds during concurrent builds is historical. | [Limitations](../quality/performance-results.md) |

An earlier local Chromium run passed five scenarios. The sixth timed out waiting for a notification after the invoice already showed a full return. The test now waits for the recorded return, checks both confirmations and verifies the paid amount. The targeted rerun and the full six-scenario rerun passed.

The SQLite recovery command now verifies sanitized files against their stored raster digest and excludes pending deletions. It still accepts older uploads by original checksum. The database test client produced a Starlette HTTP transport deprecation warning. Test data is synthetic. The account export excludes authentication material. The [permission matrix](../architecture/permissions-matrix.csv) describes the intended application boundaries.

The earlier [load and recovery drill](../quality/recovery-and-load.md) preserved seven table snapshots and eight files on each run. Review the spread across three four-register trials before drawing capacity conclusions.

## Reproduction

1. In a clean checkout, install the [prerequisites](../../README.md#quick-start). Run `make bootstrap`, `make verify`, `make migrate`, `make test`, `make schema` and `make build`. Verify source checksums before changing generated output. Regenerating the source manifest is a maintainer operation.
2. Run `TEST_DATABASE_URL="${TEST_DATABASE_URL:?Use a disposable test database}" PYTHONPATH=services/api .venv/bin/pytest -q`. The suite recreates tables. Never point it at a shared database. Run `bash scripts/check_postgres_recovery.sh` separately with Docker for a seeded upgrade and fresh restoration.
3. Run `make api` and `npm run start -w apps/web` in separate shells. Run `CHROMIUM_PATH=/usr/bin/chromium npx playwright test` on Linux or install the Playwright browser and omit CHROMIUM_PATH. The local suite ran with `--timeout=120000` under shared load. Run `.venv/bin/python scripts/benchmark.py` against disposable data only.
4. Follow [mobile checks](../mobile/build.md) and run `.venv/bin/python scripts/mobile_inventory.py`. Use `.venv/bin/pip-audit -r requirements.lock`, `npm audit`, `.venv/bin/bandit -r services` and the [history scan](../security/remediation.md). Review any matches.
5. For the evidence indexes, run `python3 scripts/research_index.py`, `python3 scripts/review_matrix.py` and `python3 scripts/report_coverage.py`. Run `python3 scripts/check_docs.py` and `.venv/bin/python scripts/validate_traceability.py`. The link check covers local Markdown destinations, excluding supplied inputs. It does not test remote URLs.

## Upgrade and rollback

Back up the database and private documents together. Migration 0007 adds staff assignments and payment and refund events. Assign stores to existing multi-store staff. Review historical cash credits against till records. Migration 0008 adds optional per-store cost tracking for new products. Legacy quantity-only items retain unknown cost. Migration 0009 retains tax-exclusive prices for existing products. Older offline requests without quotes can still use the current catalog. Review them before reconnecting.

Migration 0014 adds private wallet profiles and care records, delivery clocks and alerts, append-only activity and raster digests. Migration 0013 adds audit and event correlation, scoped indexes and tenant module settings. See the [upgrade procedure](../ops/deploy.md) before maintenance. Migration 0010 adds wallet policies, reviewed scan imports and campaign audiences. Migration 0011 creates append-only bank entries. Migration 0012 adds account protection, reminder preferences, campaign limits and append-only split plans and events. Protect the [independent MFA key](../ops/account-security.md) before enrollment. Restore the matched prior database, documents and application revision to roll back. Reconcile any later transactions before accepting new writes. The isolated PostgreSQL drill upgraded 0009 through 0014. All seventeen tested tables matched, including the new private records.

## Private staging

The private deployment uses the existing Linux runtime images with the current application files, pinned Python additions and Debian Poppler utilities mounted read-only. A local rebuild stalled while handling large layers. A separate hosted job verified the committed Dockerfiles. Staging has an isolated PostgreSQL volume, private documents and a restricted runtime identity. Only the web port is published. The Cloud gateway is intended for the environment owner while the workspace is active. Use synthetic records only.

The [staging exercise](../../scripts/staging_check.py) passed [32 checks](../quality/staging-check.json) before and after restart and again after the workspace resumed. Coverage includes account rejection, session flags, buyer isolation, item and amount search, split tax reconciliation, pricing, journals, loyalty, returns, admin access, sparse demand, audit correlation, structured OCR, proof previews, single-page PDF deletion, private tags, warranty replay, calendar renewal and reminder delivery. The probe used the private network and configured HTTPS origin. Gateway login, certificate renewal and public availability are outside this test.

The service upgrade preserved all measured business counts, audit entries and outbox rows. Four additional owner policies brought the total to 38. The migration service was recreated before restarting the stack. The [restart record](../quality/staging-check.json) includes the retained counts and the check for a restricted runtime role. The home page returned 200 and the anonymous account endpoint returned 401.

## Developer stack

The [hosted container job](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52234303862/job/161528983008) built the developer stack and checked readiness, web rendering and denial of anonymous account access. A prior database restart interrupted the local OCR worker. The new regression test simulates successive connection errors, recovery, and delay reset. It also checks that a changed file fails before OCR. Actual unplanned failover remains open.

The production Compose merge passed a configuration-only test with ephemeral settings and rejected a missing key. The API accepted a synthetic secure configuration. No public production service was started. The [operator backup test](../ops/backup-restore.md) checked a synthetic round trip with GnuPG 2.4.7, a wrong key, truncated input, private permissions and overwrite protection. Neither an offsite restore nor a key-custody exercise was performed.

## Hosted artifacts

Both Android debug APKs and both iOS simulator builds passed. All four downloaded archive sizes and SHA-256 digests matched GitHub. The [native and container workflow](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52234303862) builds ARM64 debug APKs and unsigned iOS simulator apps. Hosted artifacts expire after seven days. [Mobile build notes](../mobile/build.md) cover API configuration, signing and file paths. [Artifact digests](../quality/mobile/build-artifacts.json) record the downloaded archives. The Android packages contained the ARM64 Flutter library, compiled classes and an Android manifest. Apple bundles identified themselves as iPhone simulator builds with distinct bundle IDs. Physical-device launch, sign-in, verified deep links, printing and recovery remain open.

## Limits

A developer preview is available for synthetic use. A release candidate requires passing build, security, license, device, restore and applicability reviews on the proposed revision. Production also requires an approved host, operating owner and explicit rollout decision. See the [remaining work per requirement](../requirements/review-matrix.csv), [risk review](../security/threat-model.md), [source limitations](../research/verification-recovery.md) and [cost assumptions](../architecture/adr/0004-delivery.md). The scan registry covers installed and optional libraries. Eleven web inventory rows still await manual review. Zero known advisories in one scan cannot establish production security.

A prior [API audit failure](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51169329838/job/158034782515) involved a dependency removed with Pillow and ReportLab. Redistribution of native libraries and SDK components still needs review. The [provider matrix](../integrations/provider-matrix.csv) distinguishes local records from test protocol and disabled external rails. No real funds, messages, production deployment, signing, store submission, tax approval or device validation are established by these results.
