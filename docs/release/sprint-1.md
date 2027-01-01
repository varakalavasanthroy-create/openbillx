# Sprint 1 · Authentication and recovery

The upgrade path starts at [fa3391c](https://github.com/varakalavasanthroy-create/openbillx/commit/fa3391ced747da89dbbca082b12a37f726d9a573). Migration 0022 follows 0021. Earlier migrations already use 0007 and 0008. The existing row policies prevent a recipient from writing an owner's receipt, a new user from granting themselves merchant access and the OCR process from listing all personal documents. The security migration verifies that the six tables already have row security and policies, then protects the new rate table.

## Initial failure and correction

The [first API run](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53108748758/job/164457705927) reported `1 failed, 96 passed, 2 warnings, 164 errors in 21.47s`. The fixture attempted to patch a dynamic Starlette state attribute and the recorded static review still referenced old source hashes. The replacement sets the per-test database factory directly and restores it during teardown. The reviewed [service scan](../quality/sast.json) contains 19 findings and zero B607 entries. The executable lookup uses a fixed search path.

## Web and mobile results at 2b4b265

The [hosted jobs](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53109011637) ran TypeScript checks and production builds before Playwright. Each browser shard used a separate database. The Flutter jobs ran analysis and tests in each directory. Selected output follows verbatim.

[mobile (packages/mobile-core)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53109011637/job/164458526601)

```text
No issues found! (ran in 6.9s)
🎉 19 tests passed.
00:01 +2: All tests passed!
1 passed, 1 warning in 16.48s
```

[mobile (apps/mobile-merchant)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53109011637/job/164458526687)

```text
No issues found! (ran in 7.6s)
🎉 1 test passed.
```

[web (2)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53109011637/job/164458526690)

```text
> openbillx@0.1.0 typecheck
> @openbillx/web@0.1.0 typecheck
> tsc --noEmit
▲ Next.js 16.5.0 (Turbopack)
✓ Compiled successfully in 2.3s
  Running TypeScript ...
  Finished TypeScript in 4.1s ...
▲ Next.js 16.5.0
  7 passed (16.7s)
```

[web (1)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53109011637/job/164458526715)

```text
> openbillx@0.1.0 typecheck
> @openbillx/web@0.1.0 typecheck
> tsc --noEmit
▲ Next.js 16.5.0 (Turbopack)
✓ Compiled successfully in 2.5s
  Running TypeScript ...
  Finished TypeScript in 4.4s ...
▲ Next.js 16.5.0
  10 passed (25.0s)
```

[mobile (apps/mobile-consumer)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53109011637/job/164458526886)

```text
No issues found! (ran in 7.8s)
🎉 1 test passed.
```

## Security verification at 2b4b265

The [Linux API job](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53109011637/job/164458526634) used Python 3.12.14, PostgreSQL 17 and a clean project virtual environment. The [code and test change](https://github.com/varakalavasanthroy-create/openbillx/compare/fa3391c...2b4b265) has 7 added files, 14 modified files and no deletions, with 681 lines added and 120 removed. These numbers exclude the subsequent evidence update.

The job ran the following commands. The PostgreSQL URL is a disposable CI fixture. Do not point the suite at a retained database.

```sh
make migrate
.venv/bin/ruff check services scripts tests
.venv/bin/ruff check experiments
ty check --python "$(command -v python)" --extra-search-path services/api services/api/grove scripts
.venv/bin/bandit -r services/api/grove -ll
PYTHONPATH=services/api .venv/bin/pytest -q
TEST_DATABASE_URL=postgresql+psycopg://grove:synthetic-ci-only@localhost:5432/grove_test PYTHONPATH=services/api .venv/bin/pytest -q
docker compose -f compose.yaml -f compose.tls.yaml config --quiet
bash scripts/check_postgres_recovery.sh
python scripts/validate_traceability.py
python scripts/release_readiness.py --ci
pip-audit -r requirements.lock
```

Selected output in command order follows. The first two lint results are Ruff. The third is the type checker. The first pytest summary is SQLite. The second is PostgreSQL.

```text
PYTHONPATH=services/api .venv/bin/alembic upgrade head
All checks passed!
All checks passed!
All checks passed!
Test results:
	No issues identified.
239 passed, 22 skipped, 2 warnings in 52.95s
260 passed, 1 skipped, 1 warning in 81.50s (0:01:21)
Validated 68 competitors, B000, 15 priorities, 203 requirements and 235 passing test names.
Validated 29 benchmark mappings, 46 analysis candidates and 15 acceptance examples.
Matched all 69 source profiles to 96 retrieval records and the stage tracker.
Matched Python, web and mobile inventories. 1 open web notices.
No known vulnerabilities found
```

The [isolated restore](../quality/postgres-restore.txt) compared 37 populated tables and returned migration 0022 and 93 public schema policies. The [separate four-table test](../../tests/test_sprint1_security.py) uses an exported snapshot and compares row counts and ordered checksums. The [Compose job at 7bbc316](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53108743319) completed both passes of the 47-check restart drill. The following commit changed the fixture, scan records and CI only.

The Sprint 1 automated security scope is **VERIFIED_LOCAL** on hosted disposable runners. A successful TLS configuration check does not establish certificate issuance, DNS or a live production endpoint. Private staging was last verified on migration 0021. Deployment of 0022 to that environment remains unverified. Keep the [external gates](blockers.md) open.
