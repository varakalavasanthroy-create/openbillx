# OpenBillX developer build acceptance

[Draft PR 4](https://github.com/varakalavasanthroy-create/openbillx/pull/4) contains application changes through [dc73f07](https://github.com/varakalavasanthroy-create/openbillx/commit/dc73f076f45cb6f093424f2a21fb0f1734c3cffe). The [status register](../implementation/status.md) records stage decisions. The [tracker](../requirements/traceability.csv) has 50 individually tested behaviors and 141 broader instructions in progress. The 14 new behaviors overlap with some compound instructions. Counts are not a completion percentage. The [remaining requirements](blockers.md) block production use.

## Regression results

Checks used synthetic data, Python 3.12.14, Node 24.22.3, Flutter 3.50.2 and Dart 3.14.2. GitHub ran the [full PR checks](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51185292512) on Linux. The following commands exited successfully unless stated otherwise.

| Check | Observed result | Evidence |
|---|---|---|
| SQLite | 52 passed and 2 PostgreSQL-only cases skipped | [Local JUnit](../quality/api-tests.xml) |
| PostgreSQL 17 | 53 passed and 1 SQLite-only case skipped | [Local JUnit](../quality/postgres-tests.xml) |
| Chromium | Five workflows passed locally and in the hosted web job | [Local browser results](../quality/browser-results.json) and [hosted results](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51185292512/job/158090094221) |
| Flutter | Analysis passed for three packages. Five shared tests and one signed-out widget test per app passed. | [Mobile instructions](../mobile/build.md) and [hosted checks](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51185292512) |
| Build and contracts | Web production build, generated API and TypeScript checks, typecheck, Python formatting and Ruff passed | [Setup](../../README.md#testing) |
| Dependencies | No reported npm or Python advisories at the time of these scans | [npm audit](../quality/npm-audit.json) and [Python audit](../quality/python-audit.json) |
| Security | Eight low Bandit findings and two Gitleaks test fixture matches were reviewed. Both scanners returned nonzero. | [Findings](../security/findings.csv) and [review](../security/remediation.md) |
| Recovery | SQLite ledger and private-file restore passed. PostgreSQL restored five matching tables with 30 policies at 0011. | [Recovery instructions](../ops/backup-restore.md) |
| Checkout load | 40 of 40 issued, p95 3.12 s during concurrent builds | [Limitations](../quality/performance-results.md) |

The database suites share test methods. The PostgreSQL cases include restricted roles, tenant isolation, competing last-unit sales and exclusive receipt claims. The test client emitted an HTTP transport deprecation warning. The web checks include offline startup, two isolated tills, lost acknowledgement, distinct invoice numbers and stock movements, a fresh buyer browser, scoped invitation and revocation, Telugu print styles, tax review, cash payout, bank matching and overview accessibility. An initial selector timeout was corrected. The longer browser walkthrough now has a larger timeout. The final hosted and local runs passed.

The [receipt round trip](../../experiments/component-spikes/README.md) decoded a locally generated QR, checked PDF text against a ₹118.01 sale and verified expired links and renewal. [Component measurements](../../experiments/component-spikes/measurements.json) cover local encoding and parsing only. English image OCR was tested. Indic digits were checked with text input. No accuracy claim for Indic images, hardware printer or camera follows from these checks.

## Reproduction

1. In a clean checkout, install the [prerequisites](../../README.md#quick-start). Run `make bootstrap`, `make verify`, `make migrate`, `make test`, `make schema` and `make build`. Verify source checksums before changing generated output. Regenerating the source manifest is a maintainer operation.
2. Run `TEST_DATABASE_URL="${TEST_DATABASE_URL:?Use a disposable test database}" PYTHONPATH=services/api .venv/bin/pytest -q`. The suite recreates tables. Never point it at a shared database. Run `bash scripts/check_postgres_recovery.sh` separately with Docker for a seeded upgrade and fresh restoration.
3. Run `make api` and `npm run start -w apps/web` in separate shells. Run `CHROMIUM_PATH=/usr/bin/chromium npx playwright test` on Linux or install the Playwright browser and omit CHROMIUM_PATH. The local suite ran with `--timeout=120000` under shared load. Run `.venv/bin/python scripts/benchmark.py` against disposable data only.
4. Follow [mobile checks](../mobile/build.md) and run `.venv/bin/python scripts/mobile_inventory.py`. Use `.venv/bin/pip-audit -r requirements.lock`, `npm audit`, `.venv/bin/bandit -r services` and the [history scan](../security/remediation.md). Review any matches.
5. For the evidence indexes, run `python3 scripts/research_index.py` and `python3 scripts/report_coverage.py`. Run `python3 scripts/check_docs.py` and `.venv/bin/python scripts/validate_traceability.py`. The link check covers local Markdown destinations, excluding supplied inputs. It does not test remote URLs.

## Upgrade and rollback

Back up the database and private documents together. Migration 0007 adds staff assignments and payment and refund events. Assign stores to existing multi-store staff. Review historical cash credits against till records. Migration 0008 adds optional per-store cost tracking for new products. Legacy quantity-only items retain unknown cost. Migration 0009 retains tax-exclusive prices for existing products. Older offline requests without quotes can still use the current catalog. Review them before reconnecting.

Migration 0010 adds wallet policies, reviewed scan imports and campaign audiences. Migration 0011 creates append-only bank entries. Restore the matched prior database, documents and application revision to roll back. Reconcile any later transactions before accepting new writes. The isolated PostgreSQL drill upgraded 0009 through 0011 and compared 6 products, 1 invoice, 2 journals, 7 stock movements and 1 bank entry after restore.

## Developer stack

The hosted container run used unmodified Dockerfiles. The local [Compose test](../ops/deploy.md) used a build-only CA bundle, loopback port 3005 and a fresh database volume after correcting the public initialization script permissions. The restricted-role API created a synthetic store and product. The product ID and price survived a direct database restart. That interruption also stopped the development OCR worker. The ordered `make restart-dev` test then preserved the row and returned all four services to running state. The worker polled the restored database, the home page rendered and the protected identity route returned 401. The production override received a configuration-only dry run.

## Hosted artifacts

The [native and container workflow](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51185280915) builds ARM64 debug APKs and unsigned iOS simulator apps. Hosted artifacts expire after seven days. [Mobile build notes](../mobile/build.md) cover API configuration and file paths. The Linux container job passed readiness, web rendering and anonymous access denial.

The merchant and consumer Android builds and the consumer iOS simulator build passed. The merchant simulator was waiting for a hosted macOS runner after the first job was cancelled in the queue. See the [retried job](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51185280915/job/158100381721) for its latest state. [Artifact digests](../quality/mobile/build-artifacts.json) record the three downloaded builds. The Android packages contained an ARM64 Flutter library, compiled classes and an Android manifest. The consumer Apple bundle identified itself as an iPhone simulator build. Launch, sign-in, deep links and recovery on a physical device remain unverified.

## Limits

A prior [API audit failure](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51169329838/job/158034782515) involved a dependency removed with Pillow and ReportLab. Redistribution of native libraries and SDK components still needs review. The [provider matrix](../integrations/provider-matrix.csv) distinguishes local records from test protocol and disabled external rails. No real funds, messages, production deployment, signing, store submission, tax approval or device validation are established by these results.
