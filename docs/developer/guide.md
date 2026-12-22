# Developer guide

The API lives under services/api/grove. Models, authorization, schemas and monetary functions are separate files. A checkout commits invoice, stock and journals together. SQLite uses BEGIN IMMEDIATE. PostgreSQL locks the active merchant before financial mutation. Scoped lookups validate ownership. Database triggers protect issued snapshots and append-only stock, consent, points, journal and audit history.

Run make schema to regenerate OpenAPI and TypeScript declarations. Web requests use same-origin rewrites and HTTP-only sessions. Flutter stores bearer sessions in platform secure storage. Outbox rows retain account, merchant and stable request identity. The canonical file agent reads only an explicitly supplied JSON file and uses a private local queue.

Add numbered Alembic migrations and test both empty and previous schema states. Rollback uses an isolated verified backup. Sandbox signing covers exact raw bytes with HMAC-SHA256 and enforces a five-minute replay window. It requires authenticated merchant context and keeps actual money movement disabled.

Windows users can create a venv with py -3.12 -m venv .venv, install with .venv\Scripts\python -m pip install -r requirements.lock, set PYTHONPATH to services/api and run python -m alembic upgrade head. uvloop is excluded on Windows by a lockfile marker. macOS/Linux can use make. Follow docs/mobile/build.md for native work.

## Checking a draft

From a clean checkout run `make bootstrap` followed by `make verify`. The verification target checks the evidence and stage references, local Markdown paths, API definition, generated TypeScript and tracked file checksums. Run it before a build or a screenshot refresh modifies generated files. Use `make schema` for intentional contract changes. Inspect both generated diffs. Package changes require a fresh notice and dependency review.

Run the SQLite, disposable PostgreSQL and browser suites described in the [acceptance report](../release/acceptance-report.md). Resolve both Flutter app lockfiles before refreshing [mobile evidence](../mobile/build.md). A successful app compile alone cannot establish login, offline recovery or store acceptance.

When preparing a new source snapshot, review all staged paths and ensure there are no unrelated unstaged changes. Regenerate `release/source-manifest.json` with `python3 scripts/verify_release.py --write`, stage that manifest and rerun `make verify`. Extract the final source archive in a separate directory and run `python3 scripts/verify_release.py` again there. The checksum list detects changed tracked files. It is unsigned and does not authenticate the origin of an archive.
