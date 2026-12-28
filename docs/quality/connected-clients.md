# Local client installation and interoperability

## Reproduce the test

Use a clean Linux checkout with Python 3.12.14, Node 24.22.3, Flutter 3.50.2 and Dart 3.14.2. Install the [development prerequisites](../../README.md#quick-start). Run from the repository root.

```sh
make bootstrap
make migrate
npm run test:web
npm run typecheck
make build
.venv/bin/pytest -q -s tests/connected/verify.py
```

For a populated Flutter cache, use `OPENBILLX_OFFLINE_PUB=1` for the final command. Run the two Flutter applications separately with their own pinned resolutions as described in the [mobile instructions](../mobile/build.md). The connected test copies both entry files unchanged into a temporary copy of mobile-core and uses that package's test dependencies. The Flutter runner executes the real app widgets and networking client with a test secure store and host SQLite. The Node harness supplies the origin for relative web API paths and runs the application's TypeScript client. Normal browser sessions and accessibility are exercised separately in [Chromium](browser-results.json).

[The runner](../../tests/connected/run.sh) starts Alembic and one FastAPI process on an ephemeral IPv4 loopback port. It supplies a temporary SQLite database, a private directory and random synthetic credentials. It never needs a staging account. The runner terminates the API and removes its fixture on exit. Use a development shell without production settings.

## Verification scope

The reference run used Linux and a fresh clone of [8ba96df](https://github.com/varakalavasanthroy-create/openbillx/commit/8ba96dfdcf98a84381b754d1a5146a4401ca28a0) with the test harness added. The clone used a fresh virtual environment and npm installation with shared package caches. A fresh database reached 0014. All four Node client tests, TypeScript checks and the Next.js build passed. Each application's signed-out widget test passed after enforcing its lockfile. Ten mobile-core tests passed, including outbox reopening and replay.

Two exports of the same application commit produced identical bytes with `git archive --format=zip --prefix=OpenBillX/ 8ba96df`. Their SHA-256 was `00ab3469491af609cd45b7364bc2eaa30b2dbc2d58bfb41dee876f3d12000b9d`. This is a source reproducibility check at that revision. The review branch's source archive changes with later evidence commits. Check the current [native artifact hashes](mobile/build-artifacts.json) separately. Reproducibility of compiled binaries, physical device use, real keychain access, signed builds and store acceptance remain unverified.

An initial test configuration forced the unversioned system SQLite library name on a runner that only supplied a versioned shared library. The merchant app displayed a database error and made no checkout request. The test now uses the regular Flutter SQLite dependency, as in the shared outbox test. The application dependency locks are unchanged.

## Observed results

The separate synthetic seed passed after two successive upgrades. It created one owner, one store, five products and five opening stock entries. Use an ephemeral password in the SEED_PASSWORD environment variable for `make seed`. Remove it from the environment after the run.

The [connected client test](connected-tests.xml) used real HTTP. The web client rejected anonymous access and created separate merchant and consumer accounts. Each mobile entry displayed the invalid login error before successful sign-in. The merchant saw stock and recorded one cash sale of INR 12.50. The consumer saw the seeded personal purchase. The web client then read exactly one invoice for the expected amount and a balanced trial balance. The merchant's personal wallet stayed empty. SQLite on the test host is independent of the phone's storage, encryption and lifecycle behavior.
