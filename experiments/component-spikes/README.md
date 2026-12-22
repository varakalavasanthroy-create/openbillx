# Local component checks

Run `.venv/bin/python experiments/component-spikes/measure.py` from a bootstrapped Linux checkout. The [sample](measurements.json) records API import time, peak process RSS, CPU time and 100 operations for each of two local functions. The workspace was processing other builds. The results describe this run only. The text parser receives a synthetic printed total and date. QR generation uses an example domain. Neither a camera nor an image recognizer is involved in those timing measurements.

| Component | Reproduce from the repository root | Limit |
|---|---|---|
| PostgreSQL | Run `bash scripts/check_postgres_recovery.sh`. Run the [disposable database suite](../../README.md#testing) to exercise the restricted role. | The restore uses a second database on one host. |
| Local persistence | Run `flutter test test/outbox_test.dart` in packages/mobile-core. | SQLite replay after reopen. Device storage protection needs separate review. |
| OCR, file validation and PDF | Run `PYTHONPATH=services/api .venv/bin/pytest -q -k 'ocr or upload or privacy_and_pdf'`. | Synthetic English images, decoded file validation and PDF retrieval. |
| Consent and manual accounting | Run `PYTHONPATH=services/api .venv/bin/pytest -q -k 'consent or manual_collections'`. | Local previews, recorded events and test statement lines only. |
| Web | Run `npx playwright test` against the disposable API and web servers. | Browser rendering, print CSS and offline replay. Hardware and signed mobile builds are separate. |

See the [dependency comparison](../../docs/architecture/component-matrix.csv) and [release evidence](../../docs/release/acceptance-report.md). Physical printing, camera decode quality, Indic shaping and the remaining model candidates have no passing device evidence here.

## Receipt round trip

On Linux with system libzbar.so.0 and pdftotext, run `PYTHONPATH=services/api:tests .venv/bin/python experiments/component-spikes/receipt_check.py`. This uses a disposable SQLite database, local API test client, the existing libvips decoder and system ZBar. It reads back the encoded receipt URL, compares PDF text with the issued invoice, retries the sale, expires the link and confirms that the viewer, QR, PDF and claim routes all reject it. A fresh link must preserve the original financial snapshot. The check passed with libzbar 0.23.93 and Poppler 25.03.0. System test utilities are not bundled in the application.
