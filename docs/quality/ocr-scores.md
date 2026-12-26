# Synthetic OCR baseline

tesseract 5.5.0 ran on Linux x86_64 with Python 3.12.14, 5 visible logical processors, CPU quota 400000 100000 and one thread per recognition process. [Trial data](ocr-language-trial.json) records the language files, rendered image digests, reference text and results.

The 12 unique printed receipts used a single layout and three font sizes for each script. The English fallback reuses the same images. Peak resident memory was 88.0 MiB for the driver and 88.0 MiB for the largest terminated child. These high-water marks include runtime overhead and must not be summed.

| Packs | Character error | Word error | Exact dates | Exact totals | Wrong totals | Abstentions |
|---|---:|---:|---:|---:|---:|---:|
| eng | 0.0% | 0.0% | 3/3 | 3/3 | 0 | 0 |
| hin | 8.1% | 40.0% | 2/3 | 1/3 | 2 | 0 |
| hin+eng | 4.0% | 20.0% | 2/3 | 1/3 | 2 | 0 |
| tel | 5.4% | 23.3% | 2/3 | 3/3 | 0 | 0 |
| tel+eng | 3.4% | 10.0% | 2/3 | 3/3 | 0 | 0 |
| tam | 7.9% | 43.3% | 3/3 | 3/3 | 0 | 0 |
| tam+eng | 5.5% | 30.0% | 3/3 | 3/3 | 0 | 0 |

| Packs | Item precision | Recall | F1 | Reconciled | Failure rate | p50 ms | p95 ms | Confidence gap | Rated |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| eng | 100.0% | 100.0% | 100.0% | 3/3 | 0.0% | 263 | 319 | 3.7% | 3/3 |
| hin | n/a | 0.0% | 0.0% | 0/3 | 100.0% | 135 | 162 | 1.5% | 3/3 |
| hin+eng | 100.0% | 33.3% | 50.0% | 1/3 | 66.7% | 319 | 444 | 2.5% | 3/3 |
| tel | n/a | 0.0% | 0.0% | 0/3 | 100.0% | 144 | 178 | 3.8% | 3/3 |
| tel+eng | 50.0% | 33.3% | 40.0% | 2/3 | 100.0% | 348 | 363 | 3.5% | 3/3 |
| tam | n/a | 0.0% | 0.0% | 0/3 | 100.0% | 102 | 115 | 4.8% | 3/3 |
| tam+eng | 100.0% | 66.7% | 80.0% | 2/3 | 33.3% | 270 | 309 | 4.3% | 3/3 |

## Scoring and limits

Character and word error rates divide total edit distance by reference length after NFC normalization and whitespace cleanup. Matching requires the exact ISO date and total with zero paise tolerance. A wrong nonempty suggestion and a withheld suggestion are counted separately. Each reference has one two-unit item. Match the description, quantity, unit price and extended amount together. Divide true matches by predictions for precision and by references for recall. F1 is their harmonic mean. Missing precision means no predictions. Reconciliation requires a nonempty item sum equal to both the suggested and true total. Any missing or incorrect item, date or amount fails the case.

Latency is nearest-rank end-to-end extraction time excluding image generation and a separate confidence pass. With three cases the 95th percentile is just the maximum. Confidence gap is a diagnostic proxy for expected calibration error. A second Tesseract pass returns the last word confidence scaled to 0–1, an imperfect proxy for total confidence on this fixed layout. Use five equal-width bins and weight the absolute difference between mean confidence and exact-total frequency by bin count. Report the denominator and omit missing scores. This is not a calibrated field probability.

## Proposed pilot gates

Keep human review mandatory. Before a pilot, test at least 300 independent licensed samples per script across clean, skewed and faded receipts. With zero observed wrong totals this gives an approximate one-sided 95% upper error bound of 1% for a representative independent sample. Target zero wrong nonempty totals, at least 95% date and total coverage, at least 90% item F1 and at most 10% failed receipts to limit correction burden. Require reconciliation on every proposed posting and withhold mismatches. Aim for p95 under 3 seconds and measured worker peak below 384 MiB to allow headroom within the 512 MiB worker. Investigate confidence gaps above 5 percentage points before using scores for triage. These operating targets require independent validation. The present experiment cannot establish performance on real handwriting or merchant documents.

With the four reviewed language packs installed, run `PYTHONPATH=services/api .venv/bin/python experiments/component-spikes/evaluate_ocr.py` and then `PYTHONPATH=services/api .venv/bin/python experiments/component-spikes/score_ocr.py`.
