# Stage 03 · Development environment

Gate is PARTIAL.

## Implemented or recorded

Web production build, API startup, migrations, schema generation and Flutter package analysis are available. Compose files, task commands and CI are prepared.

Clean bootstrap, Alembic upgrade, generated API contracts and Next.js build ran locally. Hosted jobs include Chromium workflows, container readiness and mobile debug builds.

## Current revision

The local environment used Python 3.12.14, Node 24.22.3 and Flutter 3.50.2. Alembic upgrades new and seeded databases through 0011. The production Compose override parses with synthetic settings. See the [deployment guide](../../ops/deploy.md) for runtime evidence.

## Remaining work

Verify persistent restart of the entire Compose stack and first-run behavior on other developer platforms. Confirm the SDK and runner setup before device work.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
