# Sprint 2 · API and web separation

## Contract check

The [split from b807d61 to 00ffa6a](https://github.com/varakalavasanthroy-create/openbillx/compare/b807d616c7156ab04b07b3a912978be6a5941f77...00ffa6a458733be6295304844a3853a6b0406699) changed 28 files, with 19 added, nine modified and none removed. GitHub reported 6,436 insertions and 5,512 deletions. This includes the source manifest, scan record, reviewed findings and workflow changes.

The entry point now occupies 122 lines. Seven business routers use the shared access and output helpers. The application still exposes the internal functions used by older services. CI runs `make schema` and `git diff --exit-code` on the OpenAPI, TypeScript and lifecycle files. The split preserved all 227 operations on 188 paths and produced no generated diff. The web client uses two hooks and seven separate components. The checkout cache and queue continue to use the existing encryption and worker code.

## Corrections during the split

- At `daebb2b`, the restore mutation test still tried to change a 90-policy report. At `b807d61` the test checks that 93 policies were recorded before attempting to corrupt the count. The [PR run](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53109802176) passed all nine jobs. The full Sprint 1 diff including evidence spanned 36 files, eight added and 28 modified, with 857 insertions and 178 deletions.
- At `d8b2ca3`, Ruff caught a duplicate import and five import groups. The subsequent [API job](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53110121263/job/164461979703) reported `2 failed, 237 passed, 22 skipped, 2 warnings in 66.79s (0:01:06)`. Both clock fixtures now target receipt creation and link lookup separately.
- The first client split needed Prettier formatting. At `4603293` the [dictation scenario](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53110446494/job/164462959063) saw zero options instead of three. `00ffa6a` waits for a nonempty selected store and its loaded catalog. Stale refresh callbacks also return before cancelling another account's request.
- The [dependency experiment](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53110442141/job/164462945175) installed ReportLab 5.1.3 and Pillow 13.0.0 in an isolated runner. It reported `Found 1 known vulnerability in 1 package`. The Pillow entry for [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) had no fixed versions listed. The existing locked Cairo renderer remains in use. ReportLab selection remains **PARTIAL**.

## Verified output at 00ffa6a

The [push checks](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53110797078) and [disposable Compose restart](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53110797104) passed. Web and Flutter output below comes from the PR jobs at that same revision. The two database summaries appear in SQLite then PostgreSQL order. These are the split results before receipt features and migration 0023.

[Migration, Ruff, type checks, Bandit, SQLite, PostgreSQL 17 and traceability](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53110797078/job/164464052746)

```text
PYTHONPATH=services/api .venv/bin/alembic upgrade head
All checks passed!
All checks passed!
All checks passed!
Test results:
	No issues identified.
239 passed, 22 skipped, 2 warnings in 72.58s (0:01:12)
260 passed, 1 skipped, 1 warning in 100.79s (0:01:40)
Validated 68 competitors, B000, 15 priorities, 203 requirements and 235 passing test names.
Validated 29 benchmark mappings, 46 analysis candidates and 15 acceptance examples.
Matched all 69 source profiles to 96 retrieval records and the stage tracker.
Matched Python, web and mobile inventories. 1 open web notices.
No known vulnerabilities found
```

[web (2)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53110801713/job/164464066728)

```text
> openbillx@0.1.0 typecheck
> @openbillx/web@0.1.0 typecheck
> tsc --noEmit
▲ Next.js 16.5.0 (Turbopack)
✓ Compiled successfully in 1785ms
  Running TypeScript ...
  Finished TypeScript in 3.2s ...
▲ Next.js 16.5.0
  7 passed (13.5s)
```

[web (1)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53110801713/job/164464066867)

```text
> openbillx@0.1.0 typecheck
> @openbillx/web@0.1.0 typecheck
> tsc --noEmit
▲ Next.js 16.5.0 (Turbopack)
✓ Compiled successfully in 2.5s
  Running TypeScript ...
  Finished TypeScript in 4.2s ...
▲ Next.js 16.5.0
  10 passed (24.2s)
```

[mobile (packages/mobile-core)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53110801713/job/164464066900)

```text
No issues found! (ran in 9.5s)
🎉 19 tests passed.
00:02 +2: All tests passed!
1 passed, 1 warning in 21.20s
```

[mobile (apps/mobile-merchant)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53110801713/job/164464066991)

```text
No issues found! (ran in 8.8s)
🎉 1 test passed.
```

[mobile (apps/mobile-consumer)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53110801713/job/164464067000)

```text
No issues found! (ran in 6.9s)
🎉 1 test passed.
```
