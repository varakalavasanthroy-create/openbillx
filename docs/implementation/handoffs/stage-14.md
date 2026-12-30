# Stage 14 · Documentation and release

Gate is PARTIAL.

## Implemented or recorded

The project includes user, developer and operator guides, issue templates and stage handoffs.

PR #4 records the upgrade, dependency and regression evidence. The existing GitHub repository is public. This change does not publish a release.

## Current revision

The [review matrix](../../requirements/review-matrix.csv) now records 23 additional locally tested requirements since e4a581a. The remaining 70 and the independent stage reviews are still required. Keep the release private and synthetic.

The [independent checkout](../../quality/connected-clients.md) reproduced the source ZIP digest, installed dependencies, migrated and seeded a separate database, compiled the web app and verified the three clients together. Native binary reproducibility and release signing remain open.

The [current staging and build evidence](../../release/acceptance-report.md) covers a synthetic private deployment. Android debug and unsigned iOS simulator archives have individual checksums. No store package or live service is approved.

The [acceptance report](../../release/acceptance-report.md) separates automated checks from independent approvals. The [evidence register](../../requirements/evidence-summary.md) covers all 14 stages. Distribution, signing and real integrations remain outside the verified scope.

Run `make production-check` for a fail-closed checklist. The [release guide](../../quality/release-gates.md) describes the review evidence and the difference between checks and approval.

## Earlier work

The [coverage reports](../../requirements/coverage-report.md) distinguish tested scenarios from compound obligations. Run `make verify` in a clean checkout after bootstrap. This checks local documentation targets, evidence references, API and generated client drift, and every tracked source checksum. Release notes describe the 0010 and 0011 upgrade and rollback path.

## Remaining work

Full acceptance depends on the other gates, verified redistribution rights, signing, device and store review, support ownership and production evidence. Only private Cloud staging has been authorized.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
