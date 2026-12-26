# Stage 02 · Component selection

Gate is PARTIAL.

## Implemented or recorded

Inventory contains 105 repository rows, 21 grouped model rows, four tool groups and 15 dataset rows. Selected installed Python dependencies have bundled license inventories. The stack uses Next.js, FastAPI, PostgreSQL or SQLite, Flutter, libvips, Cairo, Segno and Tesseract.

Pillow and ReportLab were removed. PNG and JPEG decoding uses libvips, receipt printing uses Cairo and QR encoding uses Segno. The lock, dependency report, SBOM and license inventory were regenerated.

## Current revision

The dependency preflight matches each Python pin to a notice record. Missing wheel notices now refer to versioned upstream evidence. The printed-receipt [language trial](../../quality/ocr-language-trial.json) includes actual CPU measurements, model hashes and exact matches for totals, dates and items.

## Earlier work

The [weighted comparison](../../architecture/component-matrix.csv) documents selected tradeoffs and the [dependency review](../../architecture/dependency-audit.md) distinguishes candidate tools from installed dependencies. The earlier inventory predates the addition of PyOTP and cryptography. The [lockfile review](../../compliance/mobile-lock-review.csv) covers both mobile apps. See the [local measurements](../../../experiments/component-spikes/README.md).

## Remaining work

Finish implementation spikes and review individual model and dataset terms, redistribution of native libraries, platform SDK terms and representative device and multilingual trials. The API image installs Debian Tesseract language packs. The repository contains no trained weights or external training data.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
