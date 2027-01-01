# Sprint 3 · Local OCR and POS capture

Migration 0024 updates the existing PostgreSQL staff and worker boundaries for due OCR retries. The retry columns were already created in 0023. No existing migration was renumbered. A failed attempt waits 30 seconds, the second waits 120 seconds and the third enters dead_letter. The 600-second timestamp is diagnostic. It never schedules a fourth automatic run. A customer can explicitly request an earlier retry before the third attempt. Results require owner review.

The default engine uses eng+tel+hin with English fallback if an Indic pack is missing. The image already includes English, Telugu, Hindi and Tamil packs. VlmStructuredEngine accepts an injected inference callable and requires both OCR_VLM_ENABLED=true and explicit document consent. The background job uses local OCR. No remote model is configured.

The [POS guide](../../services/pos-agent/README.md) covers export profiles, print forwarding and daemon recovery. Printer captures stay in review. Vendor certification and physical printing remain open.

## Local evidence

- The [isolated restore rehearsal](../quality/upgrade-0024.json) compared the previous columns of 59 tables, preserving 17,691 rows and checking 62 file digests. The restricted role without a scope saw zero rows. The synthetic PostgreSQL restore checked cess, warranty links, the retry schema and 93 policies.
- Focused OCR, export and file tests reported `24 passed, 1 warning in 9.40s`. The restricted PostgreSQL and recovery suite reported `10 passed, 1 skipped, 1 warning in 29.99s`. The isolated run omitted the separate dump test.
- The contract regeneration produced no OpenAPI or TypeScript diff. The local build reported `✓ Compiled successfully in 743ms`. Ruff and ty each reported `All checks passed!`. Bandit at medium severity reported `No issues identified.` The full scan recorded ten low findings under the API package. Reviewed findings for the full services tree remain tracked separately.

## Verification correction at 9d67d3f

The first local SQLite run reported `1 failed, 261 passed, 23 skipped, 2 warnings in 270.18s (0:04:30)`. The compatibility table identified the synthetic profiles and lost the explicit native-version disclaimer. Restoring it for both affected entries left the test assertion intact. The targeted stage suite then reported `18 passed, 2 warnings in 14.81s`.

The [acceptance matrix](../requirements/gap-matrix.csv) now specifies preconditions, actions and observable outcomes for all 15 stories. The [weighted review](../architecture/component-matrix.csv) compares alternatives using 25% license, 25% fit, 20% security, 15% maintenance, 10% portability and 5% cost. These are design judgments. The [adapter inventory](../compliance/shop-adapters.csv) distinguishes distributed packages from external terms. The provider rows identify candidate contracts. Their live availability and licensing remain unverified.

## Results after the correction

From a8ceceb through 4061d5b, Git reports 53 files changed, six added, 47 modified, zero deleted, 1,438 insertions and 203 deletions. The latter commit changes records and evidence only. The deployed source is 9d67d3f. The [self-host restart job](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53140324028) passed. The updated [PR checks](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53140614534) and [branch checks](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53140609118) each passed all nine jobs. The original PR run at 9d67d3f reported `1 failed, 262 passed, 22 skipped, 2 warnings in 70.41s (0:01:10)` for the same missing documentation warning.

Local output excerpts follow in SQLite, PostgreSQL 17, then private staging order. The staging test ran twice around a full service restart. It checked authentication, checkout, journals, refunds, uploads and wallet isolation with synthetic data. No private hostname or tokens are included.

```text
262 passed, 23 skipped, 2 warnings in 189.61s (0:03:09)
283 passed, 2 skipped, 1 warning in 442.87s (0:07:22)
[47, 47]
0024|221|73|464|4941|63|276|93|t
home 200
Restart passed
```

Hosted command excerpts follow. The API job lists SQLite then PostgreSQL 17.

[api](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53140614534/job/164557296322)

```text
PYTHONPATH=services/api .venv/bin/alembic upgrade head
All checks passed!
All checks passed!
All checks passed!
Test results:
	No issues identified.
263 passed, 22 skipped, 2 warnings in 52.01s
284 passed, 1 skipped, 1 warning in 80.82s (0:01:20)
Validated 68 competitors, B000, 15 priorities, 203 requirements and 235 passing test names.
Validated 29 benchmark mappings, 46 analysis candidates and 15 acceptance examples.
Matched all 69 source profiles to 96 retrieval records and the stage tracker.
Matched Python, web and mobile inventories. 1 open web notices.
No known vulnerabilities found
```

[mobile (apps/mobile-consumer)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53140614534/job/164557296636)

```text
No issues found! (ran in 7.4s)
🎉 1 test passed.
```

[mobile (apps/mobile-merchant)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53140614534/job/164557296533)

```text
No issues found! (ran in 8.5s)
🎉 1 test passed.
```

[mobile (packages/mobile-core)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53140614534/job/164557296618)

```text
No issues found! (ran in 7.1s)
🎉 19 tests passed.
00:01 +2: All tests passed!
```

[web (1)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53140614534/job/164557296529)

```text
npm run typecheck
> openbillx@0.1.0 pretypecheck
> openbillx@0.1.0 typecheck
> @openbillx/web@0.1.0 typecheck
> tsc --noEmit
▲ Next.js 16.5.0 (Turbopack)
✓ Compiled successfully in 2.4s
  Running TypeScript ...
  Finished TypeScript in 4.0s ...
▲ Next.js 16.5.0
  10 passed (24.4s)
```

[web (2)](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/53140614534/job/164557296563)

```text
npm run typecheck
> openbillx@0.1.0 pretypecheck
> openbillx@0.1.0 typecheck
> @openbillx/web@0.1.0 typecheck
> tsc --noEmit
▲ Next.js 16.5.0 (Turbopack)
✓ Compiled successfully in 2.2s
  Running TypeScript ...
  Finished TypeScript in 3.3s ...
▲ Next.js 16.5.0
  7 passed (15.2s)
```

## Browser and recovery follow-up

The deployed code passed all 17 scenarios using Chromium and a local TLS bridge to the private web service. The launcher substituted the staging origin and unique synthetic passwords. It did not exercise the outer Cloud sign-in prompt. The workflow test held store preferences while navigating to the catalog, verified the form was unavailable, released the response and completed checkout, offline replay, wallet claim and accessibility checks.

```text
10 passed (1.2m)
7 passed (1.4m)
```

The [local PostgreSQL report](../quality/sprint-3-postgres.xml) omits the runner hostname and normalizes two local skip paths. Its two skips concern the Android SDK and a SQLite-only restore test. The snapshot consistency test ran with PostgreSQL 17 client binaries in the disposable database container.
