"""Join the stage, platform, evidence and source registers without inventing parity."""

import csv
import io
from collections import Counter, defaultdict
from pathlib import Path

from gap_review import delta
from stage_plan import completion_plan, outstanding, reconcile

ROOT = Path(__file__).resolve().parents[1] / "docs"


def read(name):
    with (ROOT / name).open(newline="") as file:
        return list(csv.DictReader(file))


def csv_string(fields, rows):
    body = io.StringIO()
    out = csv.DictWriter(body, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
    out.writeheader()
    out.writerows(rows)
    return body.getvalue()


def render():
    tracker = read("requirements/traceability.csv")
    prompts = reconcile(ROOT / "research/input", tracker)
    requirements = {r["requirement_id"]: r for r in tracker}
    original_ids = {key for stage in prompts for key in stage.ids()}
    originals = [row for row in tracker if row["requirement_id"] in original_ids]
    checks = [row for row in tracker if row["requirement_id"] not in original_ids]
    stages = {r["stage"]: r for r in read("implementation/milestones.csv")}
    gaps = read("requirements/gap-matrix.csv")
    profiles = read("research/profiles.csv")
    entries = read("research/dispositions.csv")
    claims = {row["competitor_id"]: row for row in entries}
    assert len(requirements) == len(tracker)
    assert set(stages) == {str(i) for i in range(1, 15)}
    assert set(claims) == {"B000"} | {f"C{i:03}" for i in range(1, 69)}
    assert len(gaps) == 15
    surfaces = {
        "1": "Research",
        "2": "Dependencies",
        "3": "API;Web;Android;iOS;Linux",
        "4": "API;Web;Android;iOS",
        "5": "API;Web;Android;iOS;POS",
        "6": "API;Web",
        "7": "API;Web;Providers",
        "8": "API;Web;Android;iOS",
        "9": "Android;iOS",
        "10": "API;Worker;Android;iOS;Web",
        "11": "API;Providers;Web",
        "12": "POS;Providers;API;Android;iOS;Web",
        "13": "Linux;Web;API;Android;iOS;Worker",
        "14": "Documentation;Linux;Web;API;Android;iOS",
    }
    table = []
    scope = defaultdict(Counter)
    for row in tracker:
        stage = stages[row["stage"]]
        if row["status"] == "tested":
            assert row["test_ids"] and row["implementation_paths"]
        else:
            assert row["blocker"].strip() and "Compound stage instruction" not in row["blocker"], (
                row["requirement_id"]
            )
        table.append(
            {
                **row,
                "milestone_priority": stage["priority"],
                "depends_on_stages": stage["depends"],
                "owner": stage["owner"],
                "stage_surfaces": surfaces[row["stage"]],
                "live_verified": "no",
            }
        )
        scope[row["platform"]][row["status"]] += 1
    matrix = csv_string(
        "requirement_id stage milestone_priority depends_on_stages owner module requirement platform stage_surfaces status implementation_paths test_ids live_verified blocker handoff".split(),
        table,
    )
    related = []
    for profile in profiles:
        identifier = profile["competitor_id"]
        claim = claims[identifier]
        req = requirements[claim["requirement_id"]]
        assert profile["requirement_id"] == claim["requirement_id"]
        related.append(
            {
                **profile,
                **claim,
                **req,
                "source_id": identifier,
                "feature": profile["report_focus"],
                "evidence_scope": profile["limits"],
                "live_verified": "no",
            }
        )
    for gap in gaps:
        req = requirements[gap["requirement_id"]]
        related.append(
            {
                **gap,
                **req,
                "source_id": gap["gap_id"],
                "feature": gap["acceptance"],
                "evidence_scope": gap["evidence_status"],
                "target_platform": gap["platform"],
                "live_verified": "no",
            }
        )
    sources = csv_string(
        "source_id name priority feature relationship evidence_id classification url evidence_scope target_platform requirement_id stage requirement implementation_paths test_ids status live_verified blocker handoff".split(),
        related,
    )
    lines = [
        "# Evidence and deployment scope",
        "",
        "Use the [complete matrix](review-matrix.csv) to filter by owner, prerequisite, target, test or remaining work. The [source matrix](source-matrix.csv) joins the benchmark, every competitor and all priority stories to a specific requirement and its evidence. The [milestones](../implementation/milestones.csv) describe stage exits. A milestone priority applies to the exit, while individual opportunity priorities come from the research report.",
        "",
        f"The tracker has {len(tracker)} rows. Of the {len(originals)} original instructions, {sum(r['status'] == 'tested' for r in originals)} have local test evidence. Separate checks have evidence for {sum(r['status'] == 'tested' for r in checks)} of {len(checks)} narrower behaviors. These overlap and do not add up to product coverage. There are {sum(map(outstanding, tracker))} open rows. No live integration has been verified.",
        "",
        "Follow the [completion plan](completion-plan.md) for dependencies, remaining work, mandatory cases and acceptance gates.",
        "",
        "## Platform scopes",
        "",
        "Each row retains the original target label. Shared contracts, documents and local cases do not imply signed device coverage.",
        "",
        "| Scope | Tested | Implemented without passing evidence | Open or blocked | Live verified |",
        "|---|---:|---:|---:|---:|",
    ]
    for platform, count in sorted(scope.items()):
        lines.append(
            f"| {platform} | {count['tested']} | {count['implemented']} | {sum(count.values()) - count['tested'] - count['implemented']} | 0 |"
        )
    lines.extend(
        [
            "",
            "## Stage dependencies by target",
            "",
            "This view groups stages touching each target. A single requirement can belong to several targets through its stage. The counts below describe dependencies, not executed platform tests.",
            "",
            "| Target | Stages | Open instructions in those stages |",
            "|---|---|---:|",
        ]
    )
    for platform in sorted({name for group in surfaces.values() for name in group.split(";")}):
        group = [key for key, value in surfaces.items() if platform in value.split(";")]
        remaining = sum(outstanding(item) for item in originals if item["stage"] in group)
        lines.append(f"| {platform} | {', '.join(group)} | {remaining} |")
    lines.extend(
        [
            "",
            "## Source reconciliation",
            "",
            "The [delta register](delta.csv) covers each unresolved instruction, the 15 priority scenarios, the 68 competitor entries and 29 benchmark areas. A local test checks the linked product behavior only. The evidence limit identifies additional verification, including where the primary link has already passed. Review requirements identify dependencies and do not imply permission for payment, aggregation, messaging or clinical services.",
            "",
            "The archive contains 68 competitor entries plus one separate benchmark with 29 areas. Crater and InvoiceShelf share one source number. The report's 25 model references occupy 21 grouped rows. The inventory also has 105 software rows, 15 dataset rows and four tool groups expanded to 46 candidates. See the [hash and counts](../research/provenance.json), [section and URL index](../research/source-index.csv) and [observations](../research/verification-recovery.csv).",
            "",
            "All 69 profiles have limited evidence. A source can substantiate one observation while availability, limitations, pricing, user complaints or region remain unverified. Unsupported claims remain unverified. This report never infers that a competitor lacks a capability.",
            "",
            "| Source classification | Profiles |",
            "|---|---:|",
        ]
    )
    for kind, count in sorted(Counter(r["classification"] for r in entries).items()):
        lines.append(f"| {kind.replace('_', ' ')} | {count} |")
    lines.extend(
        [
            "",
            "## Original work and reused components",
            "",
            "The original application implements billing rules, tenant authorization, inventory and journal posting, wallet workflows and local provider simulations. It reuses FastAPI, SQLAlchemy, PostgreSQL, Next.js, Flutter, Cairo, Segno and Tesseract. Refer to the [weighted component review](../architecture/component-matrix.csv) and [license policy](../compliance/license-policy.md). The [stage report](../implementation/status.md) and [acceptance record](../release/acceptance-report.md) explain device and operating limits.",
            "",
        ]
    )
    return {
        "completion-plan.md": completion_plan(prompts, stages, requirements),
        "review-matrix.csv": matrix,
        "delta.csv": csv_string(
            "source feature scope requirement_id stage platform dependency_stages priority local_status evidence review_requirement review_owner next_check evidence_limit live_verified".split(),
            delta(table, related, read("research/benchmark.csv")),
        ),
        "source-matrix.csv": sources,
        "evidence-summary.md": "\n".join(lines),
    }


def check():
    for name, text in render().items():
        with (ROOT / "requirements" / name).open(newline="") as file:
            if text != file.read():
                raise ValueError("Stale coverage report: " + name)


if __name__ == "__main__":
    for name, text in render().items():
        (ROOT / "requirements" / name).write_text(text, newline="")
