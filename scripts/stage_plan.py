"""Reconcile each original stage with the tracker before counting progress."""

import re
from dataclasses import dataclass
from pathlib import Path

# The supplied scope is fixed. Changing it requires an explicit review of the prompts.
INSTRUCTIONS = (13, 9, 9, 10, 9, 8, 8, 9, 10, 11, 10, 12, 11, 12)
DELIVERABLES = (7, 6) + (5,) * 12
CASES = (3,) * 3 + (4,) * 11
HEADINGS = (
    "Stage-specific implementation instructions",
    "Required deliverables",
    "Mandatory verification cases",
    "Stage acceptance gate",
)


@dataclass(frozen=True)
class Stage:
    number: int
    title: str
    source: str
    instructions: list[str]
    deliverables: list[str]
    cases: list[str]
    gate: str

    def ids(self):
        return [f"REQ-S{self.number:02}-{i:03}" for i in range(1, len(self.instructions) + 1)]


def parse_stage(path: Path, number: int) -> Stage:
    text = path.read_text(encoding="utf-8")
    prefix = f"# Stage {number:02} of 14 — "
    sections = text.split("\n## ")
    if not text.startswith(prefix) or [s.split("\n")[0] for s in sections[-4:]] != list(HEADINGS):
        raise ValueError(f"Unexpected stage or missing acceptance section in {path.name}")
    lists = []
    for section in sections[-4:-1]:
        items = []
        for line in section.splitlines()[1:]:
            if line.startswith("- ") and line[2:].strip():
                items.append(line[2:])
            elif line.strip() and not line.startswith("### "):
                raise ValueError(f"Untracked text in {path.name}: {line[:60]}")
        lists.append(items)
    gate = sections[-1].partition("\n")[2].partition("**Execute this stage now.**")[0].strip()
    sizes = (INSTRUCTIONS[number - 1], DELIVERABLES[number - 1], CASES[number - 1])
    if tuple(map(len, lists)) != sizes or not gate:
        raise ValueError(f"Incomplete stage scope in {path.name}")
    return Stage(
        number, text.splitlines()[0][len(prefix) :], path.name, lists[0], lists[1], lists[2], gate
    )


def reconcile(directory: Path, rows: list[dict[str, str]]) -> list[Stage]:
    """A narrower test can never replace or renumber an instruction from the source."""
    originals = {}
    for row in rows:
        key = row["requirement_id"]
        if re.match(r"REQ-S\d", key):
            if key in originals:
                raise ValueError(f"Repeated original instruction {key}")
            originals[key] = row
    result = []
    for number in range(1, len(INSTRUCTIONS) + 1):
        files = list(directory.glob(f"{number:02}_*.md"))
        if len(files) != 1:
            raise ValueError(f"Expected one prompt for stage {number:02}")
        stage = parse_stage(files[0], number)
        for key, instruction in zip(stage.ids(), stage.instructions, strict=True):
            row = originals.pop(key, None)
            if not row or (row["stage"], row["source_file"], row["requirement"]) != (
                str(number),
                stage.source,
                instruction,
            ):
                raise ValueError(f"Missing or changed original instruction {key} in {stage.source}")
        result.append(stage)
    if originals:
        raise ValueError(f"Unknown original instruction {next(iter(originals))}")
    return result


def outstanding(row):
    return row["status"] != "tested" and not (
        row["status"] == "not_applicable" and row["blocker"].strip()
    )


def completion_plan(stages, milestones, requirements):
    lines = [
        "# OpenBillX completion plan",
        "",
        "The goal is to pass each stage on its intended platforms and preserve the evidence for an independent release decision. Follow the [master guide](../research/input/00_MASTER_EXECUTION_GUIDE.md) in order. Resolve dependencies or record their explicit acceptance before advancing.",
        "",
        "Use the [review matrix](review-matrix.csv) for full instructions, implementation paths and test IDs. The [15 priority stories](gap-matrix.csv) overlap the stages. Count each original instruction once. Separate checks support those instructions and cannot replace them.",
        "",
        f"The {len(stages)} prompts specify {sum(len(s.instructions) for s in stages)} instructions, {sum(len(s.deliverables) for s in stages)} deliverable groups, {sum(len(s.cases) for s in stages)} mandatory verification cases and one acceptance gate per stage. The deliverable and case counts describe scope. The handoffs record what was verified.",
        "",
        "| Stage and owner | Depends on | Tested locally | Open | Deliverables | Verification cases |",
        "|---|---|---:|---:|---:|---:|",
    ]
    details = []
    for stage in stages:
        key = str(stage.number)
        label = f"{stage.number:02}"
        milestone = milestones[key]
        deps = ", ".join(milestone["depends"].split(";")) or "None"
        group = [requirements[rid] for rid in stage.ids()]
        tested = sum(row["status"] == "tested" for row in group)
        todo = [row for row in group if outstanding(row)]
        source = "../research/input/" + stage.source
        lines.append(
            f"| [{label} · {milestone['owner']}](#stage-{label}) | {deps} | {tested}/{len(group)} | {len(todo)} | {len(stage.deliverables)} | {len(stage.cases)} |"
        )
        details.extend(
            [
                "",
                f"## Stage {label}",
                "",
                f"**{stage.title}** · {milestone['priority']} · [Original instructions]({source}) · [Handoff](../implementation/handoffs/stage-{label}.md)",
                "",
                f"**Exit objective** — {milestone['exit']}",
                "",
                "### Remaining instructions",
                "",
            ]
        )
        if not todo:
            details.append(
                "All original instructions are accounted for. Check the handoff and independent review before closing the stage."
            )
        for row in todo:
            details.append(f"- **{row['requirement_id']}** — {row['blocker']}")
        details.extend(["", "### Evidence to check", ""])
        details.append(
            "Check each deliverable against the handoff and record evidence for any equivalent paths."
        )
        details.append("")
        details.extend(f"- {item}" for item in stage.deliverables)
        details.extend(["", "### Mandatory verification cases"])
        details.append("")
        for i, case in enumerate(stage.cases, 1):
            details.append(f"{i}. {case}")
        details.extend(["", f"**Acceptance gate** — {stage.gate}"])
    lines.extend(
        [
            "",
            "## Closing a stage",
            "",
            "1. Match every deliverable to its files or documented equivalent. Record the environment, command, revision, result and limitations of each mandatory case in the handoff. Keep skipped or externally dependent work visible.",
            "2. Update [traceability](traceability.csv) and regenerate this plan with `python scripts/review_matrix.py`. Run `make verify` to check the source, contracts, inventories and recorded evidence.",
            "3. Collect [independent reviews](../release/reviews.json). Run `make production-check` on the candidate and address the [release blockers](../release/blockers.md). A clean development check alone cannot authorize live payments, external messaging, publication or deployment.",
        ]
    )
    return "\n".join(lines + details) + "\n"
