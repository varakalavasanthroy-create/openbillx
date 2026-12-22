# Stage 02 · Component selection

Gate is PARTIAL.

## Implemented or recorded

Inventory contains 105 repository rows, 21 grouped model rows, four tool groups and 15 dataset rows. Selected installed Python dependencies have bundled license inventories. The stack uses Next.js, FastAPI, PostgreSQL or SQLite, Flutter, libvips, Cairo, Segno and Tesseract.

Pillow and ReportLab were removed. PNG and JPEG decoding uses libvips, receipt printing uses Cairo and QR encoding uses Segno. The lock, dependency report, SBOM and license inventory were regenerated.

## Remaining work

Complete candidate license and security review, grouped tool/model expansion, weighted comparison and multilingual model benchmarking remain. No third-party models or external datasets are bundled.

## Reproduction and evidence

See the [acceptance report](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
