# Synthetic printed receipt errors

The [input observations](ocr-language-trial.json) contain three printed samples per configuration. This tiny, repeated layout does not estimate real receipt accuracy. A wrong amount is a nonempty suggestion that differs from the ground truth. An abstention means the parser withheld a suggestion.

| Packs | Character error | Word error | Wrong totals | Abstentions |
|---|---|---|---|---|
| eng | 0.0% | 0.0% | 0 | 0 |
| hin | 8.1% | 40.0% | 2 | 0 |
| hin+eng | 4.0% | 20.0% | 2 | 0 |
| tel | 5.4% | 23.3% | 0 | 0 |
| tel+eng | 3.4% | 10.0% | 0 | 0 |
| tam | 7.9% | 43.3% | 0 | 0 |
| tam+eng | 5.5% | 30.0% | 0 | 0 |

Each error rate divides total edit distance by total reference length for that configuration. Unicode text uses NFC and collapsed whitespace. Character counts use code points, so Indic combining marks can count as separate edits. Word counts use whitespace boundaries. An arithmetic check cannot recover a missing leading digit.

Run `PYTHONPATH=services/api .venv/bin/python experiments/component-spikes/score_ocr.py` to reproduce this table.
