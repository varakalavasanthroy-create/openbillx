# Stage 14 · Documentation and release

Gate is PARTIAL.

## Implemented or recorded

The project includes user, developer and operator guides, issue templates and stage handoffs.

PR #4 records the upgrade, dependency and regression evidence. The existing GitHub repository is public. This change does not publish a release.

## Current revision

The [completion plan](../../requirements/completion-plan.md) reconciles REQ-S01-012 and REQ-S14-001 against the original prompts. It lists the 50 remaining instructions, all 73 deliverable groups, 53 verification cases and 14 gates. Each case needs evidence for its full scope. A local handoff or a narrower test does not grant independent approval.

On Linux with Python 3.12.14, run `PYTHONPATH=services/api .venv/bin/pytest -q tests/test_stage_evidence.py`. All [17 checks](../../quality/requirements-tests.xml) passed, including deletion, duplication, reassignment and wording changes. The Starlette client issued a deprecation warning. Regenerate the reports with `python scripts/review_matrix.py` and check them with `make verify`. The changes affect review tooling only. They add no migration or runtime dependency. To roll back, revert the tooling and its generated reports together.

The [review matrix](../../requirements/review-matrix.csv) now records 43 additional locally tested requirements since e4a581a. The remaining 50 and the independent stage reviews are still required. Keep the release private and synthetic.

The [independent checkout](../../quality/connected-clients.md) reproduced the source ZIP digest, installed dependencies, migrated and seeded a separate database, compiled the web app and verified the three clients together. The [package comparison](../../quality/mobile/comparison.json) found that whole Android debug and iOS simulator packages differ between builds. Native binary reproducibility and release signing remain open.

The [current staging and build evidence](../../release/acceptance-report.md) covers a synthetic private deployment. Android debug and unsigned iOS simulator archives have individual checksums. No store package or live service is approved.

The [acceptance report](../../release/acceptance-report.md) separates automated checks from independent approvals. The [evidence register](../../requirements/evidence-summary.md) covers all 14 stages. Distribution, signing and real integrations remain outside the verified scope.

Run `make production-check` for a fail-closed checklist. The [release guide](../../quality/release-gates.md) describes the review evidence and the difference between checks and approval.

## Earlier work

The [coverage reports](../../requirements/coverage-report.md) distinguish tested scenarios from compound obligations. Run `make verify` in a clean checkout after bootstrap. This checks local documentation targets, evidence references, API and generated client drift, and every tracked source checksum. Release notes describe the 0010 and 0011 upgrade and rollback path.

## Remaining work

Full acceptance depends on the other gates, verified redistribution rights, signing, device and store review, support ownership and production evidence. Only private Cloud staging has been authorized.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.

## Checkout revision c7a962c

All four developer archives have a further same-source comparison using the Intel simulator option. See the [verification record](../../quality/mobile/checkout-comparison.json). Independent approval remains open.

## Self-host restart verification

Follow the [disposable Linux procedure](../../ops/deploy.md#disposable-restart-verification) for REQ-S14-002. The [two failure-path tests](../../quality/compose-restart-tests.xml) passed on Python 3.12 with a Starlette client deprecation warning. They cover missing and changed files, altered data, changed images and incomplete workflows. For each candidate, retain the separate Self-host restart workflow result for the exact commit and review native package differences and signing evidence before acceptance. The verifier changes no application data or schema outside its disposable project.

## Billing and reporting update

The six new local closures from 54c6f3e and the remaining independent decisions are described in the [acceptance report](../../release/acceptance-report.md). The current database revision is 0021. Back up documents and the database together and test restore before updating an existing installation.
