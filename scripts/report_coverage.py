import csv
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parents[1]
with (root / "docs/requirements/traceability.csv").open() as file:
    rows = list(csv.DictReader(file))
text = [
    "# Requirements coverage",
    "",
    "This report distinguishes recorded obligations from verified implemented behaviors. The full 14-stage product remains in development. No stage has full acceptance.",
    "",
    "| Stage | Tested API behaviors | In progress | Not started |",
    "|---|---|---|---|",
]
for stage in range(1, 15):
    counts = Counter(row["status"] for row in rows if int(row["stage"]) == stage)
    text.append(
        f"| {stage:02d} | {counts['tested']} | {counts['in_progress']} | {counts['not_started']} |"
    )
text.extend(
    [
        "",
        "Web evidence covers three Playwright workflows, including a scoped cashier invitation, encrypted offline reload and confirmed payouts. Mobile evidence covers shared client and outbox unit tests and signed-out widget tests. Native builds, device tests, full feature parity and live provider behavior require separate evidence.",
        "",
        "Every compound instruction in the original stage prompts remains an obligation. A tested atomic behavior contributes to that obligation and does not close every feature within it.",
    ]
)
for filename in ["coverage-report.md", "final-coverage.md"]:
    (root / "docs/requirements" / filename).write_text("\n".join(text) + "\n")
print("Generated platform and stage coverage.")
