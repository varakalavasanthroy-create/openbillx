# Stage 10 · OCR and AI

Gate is PARTIAL.

## Implemented or recorded

Bounded local English Tesseract extraction processes validated images. A synthetic total extraction test passes. Safe analytics expose allowlisted metrics, and a simple forecast reports insufficient history explicitly.

Allowlisted PNG and JPEG decoders force decoding with a 16 MP limit. Both formats have Tesseract total tests and truncated-file rejection tests.

## Current revision

The [field schema](../../../services/api/grove/extraction.py) associates labeled candidates with OCR line coordinates and minimum word confidence. Conflicts, invalid dates and arithmetic discrepancies require review. Missing values carry reasons. The user supplies the final merchant, currency, date and total before a wallet entry is saved. [PDF rendering](../../ops/private-receipts.md) accepts a single unencrypted page. Language quality measurements below predate the new parser.

Store and SKU estimates compare seasonal and moving-average baselines with fixed weekday smoothing on completed India calendar days. Rolling errors, missing sales, override scope and calendar limitations are described in the [guide](../../user/guide.md). A separately approved forecasting candidate and festival inputs are still outstanding.

The [trial](../../quality/ocr-language-trial.json) measures exact field and line matches using Tesseract and four installed language packs. The parser recognizes date labels and checks quantity times unit price. Human review requires typing the amount. Hindi numeric errors remain a release risk.

## Earlier work

The parser handles Indic decimal characters, ISO dates, GSTIN checksums and conflicting values. Tesseract language selection is allowlisted. Only English image recognition was exercised. The forecast measures absolute and weighted percentage errors on prior observed days without using future observations.

## Remaining work

Extend the synthetic language trial to representative receipts, handwriting and item extraction. Model and dataset trials, calibrated quality metrics, voice billing, on-device runtimes and native translation reviews remain.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.

### Web dictation preview

Checkout offers a one-item draft with manual entry. English (India) recognition requires a browser with an already installed on-device model. The app does not install models, fall back to a remote provider or store audio. Review the transcript, select one product from the current store and confirm its unit and quantity before adding. Hiding the page or closing the draft aborts capture. Payment and invoice issuance require the existing checkout action. The [browser simulation](../../../tests/e2e/merchant-flows.spec.ts) covers unavailable and denied access, ambiguity and cancellation. Native apps, device microphone trials and language quality review remain open.

## Scan recovery and input limits

The upload handler holds untrusted bytes outside the durable document store while the inspection hook, declared type, actual file format and size are checked. It accepts JPEG, PNG or a single unencrypted PDF page up to 5 MiB. PDF inspection and rendering run with temporary files, process limits and a timeout. The structural check does not detect all malware. Only the re-encoded raster passes to private storage. The worker verifies each digest, including on retry. The [Compose configuration](../../../compose.yaml) limits the worker to one CPU and 512 MiB. Tesseract has a 25-second subprocess timeout. Its language list is restricted to installed English, Hindi, Tamil and Telugu packs. Output is treated as receipt data and validated against a fixed field schema. It cannot invoke network or tool actions.

The worker normalizes contrast and estimates up to four degrees of rotation using a bounded grayscale sample. It trims white borders with padding. A weak signal leaves the orientation unchanged. Evidence boxes refer to the processed raster, with the applied correction, origin and dimensions recorded with the result. The original sanitized preview is unchanged. Owners may retry an intact failed raster twice. A repeat of a pending retry does not queue additional work. A stale attempt, another account, deletion, corruption or the third failure blocks retry. Successful OCR always awaits manual review.

The [tests](../../../tests/test_scan_recovery.py) use synthetic printed receipts and simulated timeouts. They do not establish accuracy on handwriting or real-world regional receipts. Broader OCR evaluation and native camera acceptance remain open.
