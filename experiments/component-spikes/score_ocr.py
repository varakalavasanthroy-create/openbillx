"""Score saved, synthetic OCR observations without running recognition again."""

import json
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


if __name__ == "__main__":
    rows = [
        "# Synthetic printed receipt errors",
        "",
        "The [input observations](ocr-language-trial.json) contain three printed samples per configuration. This tiny, repeated layout does not estimate real receipt accuracy. A wrong amount is a nonempty suggestion that differs from the ground truth. An abstention means the parser withheld a suggestion.",
        "",
        "| Packs | Character error | Word error | Wrong totals | Abstentions |",
        "|---|---|---|---|---|",
    ]
    for name, group in json.loads(observations.read_text())["languages"].items():
        cer, wer, wrong, abstained = score(group)
        rows.append(f"| {name} | {cer:.1%} | {wer:.1%} | {wrong} | {abstained} |")
    rows.extend(
        [
            "",
            "Each error rate divides total edit distance by total reference length for that configuration. Unicode text uses NFC and collapsed whitespace. Character counts use code points, so Indic combining marks can count as separate edits. Word counts use whitespace boundaries. An arithmetic check cannot recover a missing leading digit.",
            "",
            "Run `PYTHONPATH=services/api .venv/bin/python experiments/component-spikes/score_ocr.py` to reproduce this table.",
        ]
    )
    observations.with_name("ocr-scores.md").write_text("\n".join(rows) + "\n")
