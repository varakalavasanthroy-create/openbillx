# Stage 03 · Development environment

Gate is PASS for the local developer environment. The hosted Linux container build passed. A second stack on an isolated local port retained a synthetic product ID and price across restart. A planned restart using `make restart-dev` brought back the database, API, web service and OCR worker. Anonymous identity requests were denied. The [deployment guide](../../ops/deploy.md) explains the temporary trust override and script permissions needed on this host.

## Implemented or recorded

Web production build, API startup, migrations, schema generation and Flutter package analysis are available. Compose files, task commands and CI are prepared.

Clean bootstrap, Alembic upgrade, generated API contracts and Next.js build ran locally. Hosted jobs include Chromium workflows, container readiness and mobile debug builds.

## Current revision

The [clean checkout and client test](../../quality/connected-clients.md) exercised the web client and both Flutter entries against one loopback API. It covered sign-in errors, isolated records, a mobile checkout and a balanced trial balance. The Linux host used test secure storage and SQLite. Platform acceptance is separate.

The pinned Python toolchain, shared mobile network and presentation package, owner route group and generated [event schema](../../../integrations/README.md) are covered by contract tests. The isolated web builder includes the declarations used by administration.

The local environment used Python 3.12.14, Node 24.22.3 and Flutter 3.50.2. Alembic upgrades new and seeded databases through 0014. The production Compose override parses with synthetic settings. See the [deployment guide](../../ops/deploy.md) for runtime evidence.

The [hosted checks](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52234309713) now lint the web source, test the client without a server, compare the API schema and TypeScript output, and check types across the API and scripts. They scan the tracked tree with a digest-verified Gitleaks binary and compare Python, web and mobile dependency records to lockfiles. The [client setup](../../mobile/build.md) covers emulator and simulator launch. The workflows use read-only repository access and omit stored checkout credentials.

Run `npm run lint:web`, `npm run test:web` and `.venv/bin/python scripts/release_readiness.py --ci` locally. On Linux x86-64 install the pinned checker in a separate tool directory with `.venv/bin/pip install --only-binary=:all: --require-hashes --target .venv/ci-tools -r scripts/ci-tools.txt`. Use `.venv/ci-tools/bin/ty check --python .venv --extra-search-path services/api services/api/grove scripts`. The CI mode checks dependency coverage and test evidence. The production check additionally rejects open reviews and pending notices.

## Remaining work

Verify first-run behavior on other developer platforms and unattended failover. Confirm the SDK and runner setup before device work.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
