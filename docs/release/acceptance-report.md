# OpenBillX developer build acceptance

[Draft PR 4](https://github.com/varakalavasanthroy-create/openbillx/pull/4) includes the [application revision 89701d3](https://github.com/varakalavasanthroy-create/openbillx/commit/89701d3d135438a277042dceda369dd119a7e56e). The [status register](../implementation/status.md) records five local acceptance scopes and nine partial stages. The [tracker](../requirements/traceability.csv) records 62 tested behaviors alongside 141 broader instructions in progress. These overlap. None of the fourteen stages has full production acceptance. The [release check](../quality/release-gates.md) blocks release until the [outstanding work](blockers.md) and independent reviews are resolved.

## Regression results

The [application PR checks](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51249018449) and [branch checks](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51249010594) passed on GitHub using synthetic data. The application revision includes one release-check test. A follow-up adds a second operator test for backup encryption. Local evidence records the database and release checks separately. These counts must not be added across suites.

| Check | Observed result | Evidence |
|---|---|---|
| SQLite | GitHub recorded 62 passes with two PostgreSQL skips. The local database run recorded 61 passes before the separate release tests. | [Database](../quality/api-tests.xml), [release checks](../quality/release-tests.xml) and [GitHub API run](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51249018449/job/158303552073) |
| PostgreSQL 17 | GitHub recorded 63 passes and one SQLite skip. The restricted application role exercises checkout, claim, recovery and private splits. | [Database](../quality/postgres-tests.xml) |
| Chromium | Six cases passed locally and on GitHub, including checkout, lost acknowledgements, store revocation, kitchen and wallet controls. | [GitHub browser run](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51249018449/job/158303551557) and [local results](../quality/browser-results.json) |
| Flutter | Analysis passed for three packages with Flutter 3.50.2. Seven shared tests and one signed-out widget test per app passed. | [Instructions](../mobile/build.md) and [local output](../quality/mobile/mobile-test.log) |
| Build and contracts | Web production build, generated API and TypeScript checks, typecheck and Ruff passed with Node 24.22.3 and Python 3.12.14. | [Setup](../../README.md#testing) |
| Dependencies | No reported npm or Python advisories at scan time. The preflight matched the Python pins to license records. | [npm audit](../quality/npm-audit.json) and [Python audit](../quality/python-audit.json) |
| Security | Bandit reported nine low findings. Gitleaks passed on the staged application changes after reusing the shared synthetic fixture. | [Findings](../security/findings.csv) and [historical review](../security/remediation.md) |
| Recovery | SQLite ledger and private-file restore passed. PostgreSQL restored ten matching tables with 34 policies at 0012. | [Drill results](../quality/postgres-restore.txt) and [operator instructions](../ops/backup-restore.md) |
| OCR | Four languages and seven pack combinations on 12 distinct synthetic receipts. Hindi missed two of three printed totals, also with English enabled. | [Field results](../quality/ocr-language-trial.json) and [error rates](../quality/ocr-scores.md) |
| Checkout load | Earlier local run issued 40 of 40 invoices. The p95 of 3.12 seconds during concurrent builds is historical. | [Limitations](../quality/performance-results.md) |

The first local Chromium run passed five scenarios. The sixth timed out waiting for a notification after the invoice already showed a full return. The test now waits for the recorded return, checks both confirmations and verifies the paid amount. The targeted rerun and the full six-scenario rerun passed.

The database test client produced a Starlette HTTP transport deprecation warning. Test data is synthetic. The account export excludes authentication material. The [permission matrix](../architecture/permissions-matrix.csv) describes the intended application boundaries.

## Reproduction

1. In a clean checkout, install the [prerequisites](../../README.md#quick-start). Run `make bootstrap`, `make verify`, `make migrate`, `make test`, `make schema` and `make build`. Verify source checksums before changing generated output. Regenerating the source manifest is a maintainer operation.
2. Run `TEST_DATABASE_URL="${TEST_DATABASE_URL:?Use a disposable test database}" PYTHONPATH=services/api .venv/bin/pytest -q`. The suite recreates tables. Never point it at a shared database. Run `bash scripts/check_postgres_recovery.sh` separately with Docker for a seeded upgrade and fresh restoration.
3. Run `make api` and `npm run start -w apps/web` in separate shells. Run `CHROMIUM_PATH=/usr/bin/chromium npx playwright test` on Linux or install the Playwright browser and omit CHROMIUM_PATH. The local suite ran with `--timeout=120000` under shared load. Run `.venv/bin/python scripts/benchmark.py` against disposable data only.
4. Follow [mobile checks](../mobile/build.md) and run `.venv/bin/python scripts/mobile_inventory.py`. Use `.venv/bin/pip-audit -r requirements.lock`, `npm audit`, `.venv/bin/bandit -r services` and the [history scan](../security/remediation.md). Review any matches.
5. For the evidence indexes, run `python3 scripts/research_index.py` and `python3 scripts/report_coverage.py`. Run `python3 scripts/check_docs.py` and `.venv/bin/python scripts/validate_traceability.py`. The link check covers local Markdown destinations, excluding supplied inputs. It does not test remote URLs.

## Upgrade and rollback

Back up the database and private documents together. Migration 0007 adds staff assignments and payment and refund events. Assign stores to existing multi-store staff. Review historical cash credits against till records. Migration 0008 adds optional per-store cost tracking for new products. Legacy quantity-only items retain unknown cost. Migration 0009 retains tax-exclusive prices for existing products. Older offline requests without quotes can still use the current catalog. Review them before reconnecting.

Migration 0010 adds wallet policies, reviewed scan imports and campaign audiences. Migration 0011 creates append-only bank entries. Migration 0012 adds account protection, reminder preferences, campaign limits and append-only split plans and events. Protect the [independent MFA key](../ops/account-security.md) before enrollment. Restore the matched prior database, documents and application revision to roll back. Reconcile any later transactions before accepting new writes. The isolated PostgreSQL drill upgraded 0009 through 0012. All ten tested tables matched, including the new private records.

## Developer stack

The [hosted container job](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51249010574/job/158303527701) built the developer stack and checked readiness, web rendering and denial of anonymous account access. A prior database restart interrupted the local OCR worker. The new regression test simulates successive connection errors, recovery, and delay reset. It also checks that a changed file fails before OCR. Actual unplanned failover remains open.

The production Compose merge passed a configuration-only test with ephemeral settings and rejected a missing key. The API accepted a synthetic secure configuration. No production service was started. The [operator backup test](../ops/backup-restore.md) checked a synthetic round trip with GnuPG 2.4.7, a wrong key, truncated input, private permissions and overwrite protection. Neither an offsite restore nor a key-custody exercise was performed.

## Hosted artifacts

Both Android debug APKs and both iOS simulator builds passed. All four downloaded archive sizes and SHA-256 digests matched GitHub. The [native and container workflow](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51249010574) builds ARM64 debug APKs and unsigned iOS simulator apps. Hosted artifacts expire after seven days. [Mobile build notes](../mobile/build.md) cover API configuration, signing and file paths. [Artifact digests](../quality/mobile/build-artifacts.json) record the downloaded archives. The Android packages contained the ARM64 Flutter library, compiled classes and an Android manifest. Apple bundles identified themselves as iPhone simulator builds with distinct bundle IDs. Physical-device launch, sign-in, verified deep links, printing and recovery remain open.

## Limits

A prior [API audit failure](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51169329838/job/158034782515) involved a dependency removed with Pillow and ReportLab. Redistribution of native libraries and SDK components still needs review. The [provider matrix](../integrations/provider-matrix.csv) distinguishes local records from test protocol and disabled external rails. No real funds, messages, production deployment, signing, store submission, tax approval or device validation are established by these results.
