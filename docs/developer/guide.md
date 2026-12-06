# Developer guide

The API lives under services/api/grove. Models, authorization, schemas and monetary functions are separate files. A checkout commits invoice, stock and journals together. SQLite uses BEGIN IMMEDIATE. PostgreSQL locks the active merchant before financial mutation. Scoped lookups validate ownership. Database triggers protect issued snapshots and append-only stock, consent, points, journal and audit history.

Run make schema to regenerate OpenAPI and TypeScript declarations. Web requests use same-origin rewrites and HTTP-only sessions. Flutter stores bearer sessions in platform secure storage. Outbox rows retain account, merchant and stable request identity. The canonical file agent reads only an explicitly supplied JSON file and uses a private local queue.

Add numbered Alembic migrations and test both empty and previous schema states. Rollback uses an isolated verified backup. Sandbox signing covers exact raw bytes with HMAC-SHA256 and enforces a five-minute replay window. It requires authenticated merchant context and keeps actual money movement disabled.

Windows users can create a venv with py -3.12 -m venv .venv, install with .venv\Scripts\python -m pip install -r requirements.lock, set PYTHONPATH to services/api and run python -m alembic upgrade head. uvloop is excluded on Windows by a lockfile marker. macOS/Linux can use make. Follow docs/mobile/build.md for native work.
