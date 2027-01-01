# Stage 05 · Billing and receipts

Gate is PASS for local checkout and receipts.

Synthetic price, rounding, refund and concurrency tests passed on both databases. Chromium exercised encrypted offline reload, two separate registers, retry after lost acknowledgement and unauthenticated receipt recovery. The [receipt round trip](../../../experiments/component-spikes/README.md) compared the decoded QR URL and PDF text to the sale and rejected expired reads and claims. Server issuance is required. Legal offline issuance, government submission and live delivery remain blocked.

## Implemented or recorded

Exact tax-exclusive INR billing supports fractional quantities, explicit tax basis points, immutable snapshots, idempotent checkout, concurrent stock protection, full/item-level refunds, QR/PDF receipt links and buyer GSTIN correction requests. Web offline sales remain provisional until server acceptance.

Migration 0009 defaults old products to tax-exclusive pricing. New products may include tax. Mixed sales and discounted returns have an exact money test. Browser sales and catalogs are encrypted locally.

## Current revision

Receipt tests support a durable queue, separate delivery consent, capped retries, channel blocks and duplicate suppression. The WhatsApp formatter uses a local utility template. No provider acceptance or dispatch is claimed. The QR link remains independent.

New queued lines carry the price, tax rate and inclusion flag for server comparison. The two-register test interrupts the first acknowledgement. The review queue can reject a GSTIN request or escalate it without modifying the invoice. Receipt labels support four languages and 58 or 80 mm print layouts.

## Remaining work

Effective-dated tax rules, cess, reverse charge, full statutory particulars, correction documents, printer tests, Indic shaping and conflict resolution UI remain. IRP access and qualified tax review are required for statutory use.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.

## Checkout revision c7a962c

A 200-line cart issued once, preserved input order, rejected a changed store and exhausted stock, and retained a balanced journal through replay. See the [verification record](../../quality/checkout-deployment.json). Independent approval remains open.

## Billing and reporting update

See [checkout controls](../../architecture/adr/0006-billing-controls.md) for versioned store prices, declared classification, rounding examples, resumable held baskets and restricted transitions. The scanner test uses keyboard input. Validate the real devices, product classification, statutory notes and local cancellation rules before deployment.

## Thermal receipt regression

At cf851c1, Poppler found no text on either thermal size. Changing the PDF page height after drawing discarded the page contents. The renderer now records each page and sets the page size before painting it. The [receipt tests](../../../tests/test_sprint2_receipts.py) check the three widths, device data, tax labels and total. A 120-device run also checks that every page has text, all serial numbers appear in order and the total appears once.

On Linux with Python 3.12 and Poppler, run `PYTHONPATH=services/api .venv/bin/pytest -q tests/test_sprint2_receipts.py tests/test_compose_restart.py tests/test_release_readiness.py`. All 18 cases passed. Starlette reported its client deprecation and Alembic warned about an unnamed SQLite check during table recreation.

In a separate synthetic check, 58 mm, 80 mm and A4 each produced one page for one device. For 120 devices the respective counts were 6, 6 and 10 pages. Rasterizing the last page at 203 dpi with Poppler and decoding it with ZXing-C++ 3.2.3 returned the original example.test link in all six cases. The decoder ran outside the application environment. Actual printer margins, cutter behavior, paper quality, scans from printed copies and reviewed tax samples remain open.
