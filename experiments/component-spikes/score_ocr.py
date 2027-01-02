"""Score saved, synthetic OCR observations without running recognition again."""

import json
import math
import unicodedata
from decimal import Decimal
from pathlib import Path

from grove.ocr import fields

root = Path(__file__).resolve().parents[2]
observations = root / "docs/quality/ocr-language-trial.json"


def distance(left, right):
    previous = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        current = [i]
        for j, b in enumerate(right, 1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + int(a != b)))
        previous = current
    return previous[-1]


def normalize(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def score(group):
    character_count = word_count = characters = words = wrong = abstained = 0
    for case in group["cases"]:
        reference = normalize(" ".join(case["source"]))
        text = normalize(case["recognized"])
        characters += distance(reference, text)
        character_count += len(reference)
        words += distance(reference.split(), text.split())
        word_count += len(reference.split())
        expected = int(Decimal(reference.split()[-1]) * 100)
        actual = fields(case["recognized"])["suggested_total_minor"]
        if (actual == expected) != case["total_exact"]:
            raise ValueError("Field extraction changed. Rerun the trial before scoring.")
        if actual is None:
            abstained += 1
        elif actual != expected:
            wrong += 1
    return (characters / character_count, words / word_count, wrong, abstained)


def metrics(group):
    samples = group["cases"]
    if not samples:
        raise ValueError("Need at least one labeled sample")
    tp = predictions = reconciled = errors = 0
    bins = [[] for _ in range(5)]
    latency = sorted(case["latency_ms"] for case in samples)
    for case in samples:
        actual = fields(case["recognized"])
        value = int(Decimal(case["source"][-1].split()[-1]) * 100)
        expected = {
            "name": case["source"][1].split()[0],
            "quantity": 2,
            "unit_minor": value // 2,
            "total_minor": value,
        }
        if value % 2 or " 2 x " not in case["source"][1]:
            raise ValueError("Expected the one-item, two-unit synthetic template")
        items = actual["suggested_items"]
        tp += int(expected in items)
        predictions += len(items)
        total = actual["suggested_total_minor"]
        reconciled += int(
            bool(items) and sum(line["total_minor"] for line in items) == total == value
        )
        date_ok = actual["suggested_purchased_on"] == case["source"][0].split()[-1]
        if date_ok != case["date_exact"] or (items == [expected]) != case["line_exact"]:
            raise ValueError("Field extraction changed. Rerun the trial.")
        errors += int(not (date_ok and total == value and items == [expected]))
        confidence = case["last_token_confidence"]
        if confidence is not None:
            if not 0 <= confidence <= 1:
                raise ValueError("Invalid token confidence")
            bins[min(4, int(5 * confidence))].append(confidence - int(total == value))
    n = len(samples)
    count = sum(map(len, bins))
    return {
        "precision": tp / predictions if predictions else None,
        "recall": tp / n,
        "f1": 2 * tp / (predictions + n),
        "reconciled": reconciled,
        "failures": errors,
        "date_matches": sum(c["date_exact"] for c in samples),
        "total_matches": sum(c["total_exact"] for c in samples),
        "p50": latency[math.ceil(n * 0.5) - 1],
        "p95": latency[math.ceil(n * 0.95) - 1],
        "ece_proxy": sum(abs(sum(bucket)) for bucket in bins) / count if count else None,
        "rated": count,
        "count": n,
    }


def rate(value):
    return "n/a" if value is None else f"{value:.1%}"


def render(report):
    host = report["host"]
    rows = [
        "# Synthetic OCR baseline",
        "",
        f"{report['engine']} ran on {host['os']} {host['architecture']} with Python {host['python']}, {host['logical_cpus_visible']} visible logical processors, CPU quota {host['cpu_quota']} and one thread per recognition process. [Trial data](ocr-language-trial.json) records the language files, rendered image digests, reference text and results.",
        "",
        f"The {report['unique_images']} unique printed receipts used a single layout and three font sizes for each script. The English fallback reuses the same images. Peak resident memory was {report['peak_driver_mib']} MiB for the driver and {report['peak_child_mib']} MiB for the largest terminated child. These high-water marks include runtime overhead and must not be summed.",
        "",
        "| Packs | Character error | Word error | Exact dates | Exact totals | Wrong totals | Abstentions |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    detail = [
        "",
        "| Packs | Item precision | Recall | F1 | Reconciled | Failure rate | p50 ms | p95 ms | Confidence gap | Rated |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, group in report["languages"].items():
        cer, wer, wrong, abstain = score(group)
        stats = metrics(group)
        n = stats["count"]
        rows.append(
            f"| {name} | {cer:.1%} | {wer:.1%} | {stats['date_matches']}/{n} | {stats['total_matches']}/{n} | {wrong} | {abstain} |"
        )
        detail.append(
            f"| {name} | {rate(stats['precision'])} | {rate(stats['recall'])} | {rate(stats['f1'])} | {stats['reconciled']}/{n} | {rate(stats['failures'] / n)} | {stats['p50']} | {stats['p95']} | {rate(stats['ece_proxy'])} | {stats['rated']}/{n} |"
        )
    return "\n".join(
        rows
        + detail
        + [
            "",
            "## Scoring and limits",
            "",
            "Character and word error rates divide total edit distance by reference length after NFC normalization and whitespace cleanup. Matching requires the exact ISO date and total with zero paise tolerance. A wrong nonempty suggestion and a withheld suggestion are counted separately. Each reference has one two-unit item. Match the description, quantity, unit price and extended amount together. Divide true matches by predictions for precision and by references for recall. F1 is their harmonic mean. Missing precision means no predictions. Reconciliation requires a nonempty item sum equal to both the suggested and true total. Any missing or incorrect item, date or amount fails the case.",
            "",
            "Latency is nearest-rank end-to-end extraction time excluding image generation and a separate confidence pass. With three cases the 95th percentile is just the maximum. Confidence gap is a diagnostic proxy for expected calibration error. A second Tesseract pass returns the last word confidence scaled to 0–1, an imperfect proxy for total confidence on this fixed layout. Use five equal-width bins and weight the absolute difference between mean confidence and exact-total frequency by bin count. Report the denominator and omit missing scores. This is not a calibrated field probability.",
            "",
            "## Proposed pilot gates",
            "",
            "Keep human review mandatory. Before a pilot, test at least 300 independent licensed samples per script across clean, skewed and faded receipts. With zero observed wrong totals this gives an approximate one-sided 95% upper error bound of 1% for a representative independent sample. Target zero wrong nonempty totals, at least 95% date and total coverage, at least 90% item F1 and at most 10% failed receipts to limit correction burden. Require reconciliation on every proposed posting and withhold mismatches. Aim for p95 under 3 seconds and measured worker peak below 384 MiB to allow headroom within the 512 MiB worker. Investigate confidence gaps above 5 percentage points before using scores for triage. These operating targets require independent validation. The present experiment cannot establish performance on real handwriting or merchant documents.",
            "",
            "With the four reviewed language packs installed, run `PYTHONPATH=services/api .venv/bin/python experiments/component-spikes/evaluate_ocr.py` and then `PYTHONPATH=services/api .venv/bin/python experiments/component-spikes/score_ocr.py`.",
            "",
        ]
    )


if __name__ == "__main__":
    observations.with_name("ocr-scores.md").write_text(render(json.loads(observations.read_text())))
