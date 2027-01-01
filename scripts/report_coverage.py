"""Render a stage summary and a separate competitor and gap ledger from tracked evidence."""

import csv
import json
from collections import Counter
from pathlib import Path

docs = Path(__file__).resolve().parents[1] / "docs"


def read(path):
    with (docs / path).open(newline="") as file:
        return list(csv.DictReader(file))


rows = read("requirements/traceability.csv")
by_id = {row["requirement_id"]: row for row in rows}
gaps = read("requirements/gap-matrix.csv")
browser = json.loads((docs / "quality/browser-results.json").read_text())["stats"]
text = [
    "# Requirements coverage",
    "",
    "See the [50-row checkpoint](post-0cbc259.csv) and the [verification scope](../release/post-checkpoint.md). Four original instructions gained local evidence. External dependencies remain open for 26 P0 and 20 P1 rows. These rows can also include unfinished implementation work.",
    "",
    "The [deployment checks](../release/operations-review.md) record the MFA and recovery aliases, optional scanner, metrics, offline payment contracts, benchmark and notice generation. Private staging passed 47 checks twice and both browser groups on schema 0024 at 9d67d3f. Commercial and device approvals remain open.",
    "",
    "The [Sprint 2 report](../release/sprint-2.md) records the modular split and migration 0023 receipt checks at a8ceceb. Hosted checks passed. A private staging run exposed a catalog form race. See the [Sprint 3 record](../release/sprint-3.md) for the correction, OCR and local POS tests.",
    "",
    "The [Sprint 1 report](../release/sprint-1.md) records hosted verification for migration 0022 and the [security procedure](../ops/sprint-1.md). Independent approval and deployment evidence remain separate.",
    "",
    "Compound instructions and individually tested behaviors overlap. These counts do not measure a percentage of the product. See [stage gates](../implementation/status.md) for review decisions and [coverage by source](final-coverage.md) for the evidence trail.",
    "",
    "| Stage | Tested behaviors | In progress | Other |",
    "|---|---|---|---|",
]
for stage in range(1, 15):
    counts = Counter(row["status"] for row in rows if int(row["stage"]) == stage)
    other = sum(counts.values()) - counts["tested"] - counts["in_progress"]
    text.append(
        f"| [{stage:02d}](../implementation/handoffs/stage-{stage:02d}.md) | {counts['tested']} | {counts['in_progress']} | {other} |"
    )
text.extend(
    [
        "",
        "See the [deployment evidence](evidence-summary.md) for stage, platform and source counts. Test IDs include [feature checks](../quality/pg-features.xml), [requirement checks](../quality/requirements-tests.xml), [SQLite](../quality/api-tests.xml) and [PostgreSQL](../quality/postgres-tests.xml) reports. The same test may run on both databases.",
        "",
        f"The [Chromium run](../quality/browser-results.json) recorded {browser['expected']} expected outcomes, {browser['unexpected']} unexpected, {browser['flaky']} flaky and {browser['skipped']} skipped. Browser results apply to the web app only. [Mobile checks](../release/acceptance-report.md) distinguish package tests, native builds and physical device coverage.",
    ]
)
(docs / "requirements/coverage-report.md").write_text("\n".join(text) + "\n")

ledger = [
    "# Coverage by source",
    "",
    "Each row links a research input to a design decision and its primary requirement. The implementation status applies only to that requirement. It establishes neither feature parity nor verification of the original market claim. Read the [observation log](../research/verification-recovery.csv) for retrieval limits and the [tracker](traceability.csv) for the complete obligation, tests and open work.",
    "",
    "See the [joined source matrix](source-matrix.csv) for feature scope, code, test references, live status and unresolved evidence. The [platform breakdown](evidence-summary.md) reconciles actual source counts and the [complete register](review-matrix.csv) lists each requirement.",
    "",
    "## Priorities",
    "",
    "| Opportunity | Priority | Platforms | Stage | Related requirement | Scope |",
    "|---|---|---|---|---|---|",
]
for gap in gaps:
    key = gap["gap_id"]
    stage = int(gap["owner_stage"])
    ledger.append(
        f"| [{key} · {gap['name']}](user-stories/{key}.md) | {gap['priority']} | {gap['platform']} | [{stage:02d}](../implementation/handoffs/stage-{stage:02d}.md) | {gap['requirement_id']} | {gap['status']} |"
    )
ledger.extend(
    [
        "",
        "## Benchmark and competitors",
        "",
        "The [benchmark](../research/benchmark.csv) covers 29 separate areas. Source lines refer to the archived research report. An observation of pricing or metadata alone cannot establish implementation behavior.",
        "",
        "| Entry | Source line | Observation | Decision | Requirement | Implementation evidence or handoff |",
        "|---|---|---|---|---|---|",
    ]
)
for row in read("research/dispositions.csv"):
    key = row["competitor_id"]
    target = by_id[row["requirement_id"]]
    stage = int(target["stage"])
    if target["status"] == "tested":
        impl = target["implementation_paths"].split(";")[0]
        evidence = f"[{impl.split('/')[-1]}](../../{impl}) · " + ", ".join(
            f"`{test}`" for test in target["test_ids"].split(";")
        )
    else:
        evidence = f"[Stage {stage:02d} · {target['status']}](../implementation/handoffs/stage-{stage:02d}.md)"
    ledger.append(
        f"| [{key} · {row['name']}](../research/competitors/{key}.md) | {row['source_line']} | {row['evidence_id']} · {row['classification']} | {row['relationship']} | {row['requirement_id']} | {evidence} |"
    )
(docs / "requirements/final-coverage.md").write_text("\n".join(ledger) + "\n")
print(f"Rendered {len(rows)} requirements and {len(gaps)} opportunities.")
