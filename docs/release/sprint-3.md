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
