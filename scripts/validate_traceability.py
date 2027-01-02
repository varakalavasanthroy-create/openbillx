"""Validate research coverage, requirement references and passing test evidence."""

import csv
import hashlib
import json
from pathlib import Path

from defusedxml import ElementTree as ET
from review_matrix import check

root = Path(__file__).resolve().parents[1]


def read(path):
    with (root / path).open() as file:
        return list(csv.DictReader(file))


competitors = read("docs/research/competitors.csv")
expected = {"B000"} | {f"C{number:03d}" for number in range(1, 69)}
assert {row["competitor_id"] for row in competitors} == expected
assert len(competitors) == 69
for row in competitors:
    assert (root / f"docs/research/competitors/{row['competitor_id']}.md").is_file()
    assert row["disposition"] and row["evidence_status"]
observations = read("docs/research/verification-recovery.csv")
assert (
    len(observations) == len(expected)
    and {row["competitor_id"] for row in observations} == expected
)
assert all(row["classification"] and row["scope"] for row in observations)
source = (
    root / "docs/research/input/Open_Source_Billbox_Alternative_Research_Report.md"
).read_bytes()
provenance = json.loads((root / "docs/research/provenance.json").read_text())
assert len(source) == provenance["source_bytes"]
assert hashlib.sha256(source).hexdigest() == provenance["sha256"]
requirements = read("docs/requirements/traceability.csv")
assert {int(row["stage"]) for row in requirements} == set(range(1, 15))
ids = {row["requirement_id"] for row in requirements}
assert len(ids) == len(requirements)
passed = set()
for name in (
    "api-tests.xml",
    "partner-recovery-tests.xml",
    "postgres-tests.xml",
    "release-tests.xml",
    "feature-tests.xml",
    "trading-tests.xml",
    "pg-features.xml",
    "requirements-tests.xml",
    "inventory-tests.xml",
    "issued-tests.xml",
    "provisioning-tests.xml",
    "connected-tests.xml",
    "ops-tests.xml",
    "aa-tests.xml",
    "pos-agent-tests.xml",
    "paired-tests.xml",
    "compose-restart-tests.xml",
    "merchant-tests.xml",
    "admin-tests.xml",
    "sponsored-tests.xml",
    "scan-tests.xml",
    "trade-tests.xml",
    "ledger-tests.xml",
    "identity-scope-tests.xml",
    "simulator-runner-tests.xml",
    "sprint-3-postgres.xml",
    "provider-trials.xml",
    "checkpoint-contract.xml",
    "checkpoint-local.xml",
):
    suite = ET.parse(root / "docs/quality" / name)
    assert not list(suite.iter("failure")) and not list(suite.iter("error")), name
    for case in suite.iter("testcase"):
        if (
            case.find("failure") is None
            and case.find("error") is None
            and case.find("skipped") is None
        ):
            passed.add(case.attrib["name"])
for row in requirements:
    assert 1 <= int(row["stage"]) <= 14
    assert row["platform"] and row["requirement"] and row["module"]
    assert row["handoff"] == f"docs/implementation/handoffs/stage-{int(row['stage']):02}.md"
    for field in ("handoff", "license_review", "dependency_review"):
        for path in row[field].split(";"):
            assert (root / path).is_file(), path
    if row["requirement_id"].startswith("REQ-S") and row["requirement_id"][5].isdigit():
        assert (root / "docs/research/input" / row["source_file"]).is_file()
    for competitor in filter(None, row["competitor_ids"].split(";")):
        assert competitor in expected
    assert row["status"] in {
        "not_started",
        "in_progress",
        "implemented",
        "tested",
        "external_credentials",
        "regulatory_approval",
        "blocked",
        "not_applicable",
    }
    if row["status"] == "not_applicable":
        assert row["blocker"].strip(), "Explain each exclusion"
    if row["status"] == "tested" or row["test_ids"]:
        assert row["implementation_paths"] and row["test_ids"]
        for path in row["implementation_paths"].split(";"):
            assert (root / path).exists(), path
        for test in row["test_ids"].split(";"):
            assert test in passed, f"Missing passing test evidence for {test}"
checkpoint = read("docs/requirements/post-0cbc259.csv")
assert len(checkpoint) == len({r["requirement_id"] for r in checkpoint}) == 50
tracked = {r["requirement_id"]: r for r in requirements}
for item in checkpoint:
    current = tracked[item["requirement_id"]]
    assert item["group"] == current["checkpoint_group"] in {"A", "B"}
    assert item["tests"] == current["test_ids"]
    assert item["evidence"] == current["implementation_paths"]
    assert (item["local"] == "VERIFIED_LOCAL") == (current["status"] == "tested")
    if item["group"] == "B":
        assert current["external_gate"] == item["external_gate"] == "EXTERNAL_GATE_BLOCKED"
        assert current["external_dependency"] == item["required_input"] and item["required_input"]
gaps = read("docs/requirements/gap-matrix.csv")
assert len(gaps) == 15 and len({row["gap_id"] for row in gaps}) == 15
assert {row["priority"] for row in gaps} == {"P0", "P1", "P2", "P3"}
for row in gaps:
    assert row["external_gate"] == "EXTERNAL_GATE_BLOCKED" and row["external_dependency"]
    assert 1 <= int(row["owner_stage"]) <= 14 and row["acceptance"]
for row in read("docs/research/evidence.csv"):
    assert row["requirement_id"] in ids
    assert row["url"].startswith("https://")
print(
    f"Validated 68 competitors, B000, 15 priorities, {len(requirements)} requirements and {len(passed)} passing test names."
)

# The research indexes retain the report's assertions separately from observations.
dispositions = read("docs/research/dispositions.csv")
assert len(dispositions) == len(expected)
observed = {r["competitor_id"]: r for r in observations}
assert {r["competitor_id"] for r in dispositions} == expected
for row in dispositions:
    obs = observed[row["competitor_id"]]
    assert row["requirement_id"] in ids and row["relationship"] in {"adopt", "lesson", "parity"}
    assert (
        row["evidence_id"] == obs["evidence_id"] and row["classification"] == obs["classification"]
    )
benchmark = read("docs/research/benchmark.csv")
assert len(benchmark) == 29 and {int(r["area"]) for r in benchmark} == set(range(1, 30))
for row in benchmark:
    assert row["requirement_id"] in ids and row["targets"] and row["independent_status"]
tools = read("docs/research/analysis-candidates.csv")
assert len(tools) == len({r["candidate"] for r in tools}) == 46
for i, row in enumerate(gaps, 1):
    assert row["gap_id"] == f"GAP-{i:03}"
    assert row["priority"] == ("P0" if i <= 4 else "P1" if i <= 9 else "P2" if i <= 13 else "P3")
    assert row["platform"] and row["requirement_id"] in ids
    story = (root / "docs/requirements/user-stories" / (row["gap_id"] + ".md")).read_text()
    assert row["acceptance"] in story and row["requirement_id"] in story
assert len({row["acceptance"] for row in gaps}) == 15
for row in read("docs/research/evidence.csv"):
    assert row["status"] and (not row["competitor_id"] or row["competitor_id"] in expected)
print("Validated 29 benchmark mappings, 46 analysis candidates and 15 acceptance examples.")

profiles = read("docs/research/profiles.csv")
retrievals = json.loads((root / "docs/research/verification-recovery-sources.json").read_text())
assert retrievals["input_report_sha256"] == provenance["sha256"]
sources = {record["source_id"]: record for record in retrievals["sources"]}
assert len(sources) == len(retrievals["sources"])
assert len(profiles) == len(expected) and {p["competitor_id"] for p in profiles} == expected
assert [p["competitor_id"] for p in profiles] == ["B000"] + sorted(expected - {"B000"})
design = {d["competitor_id"]: d for d in dispositions}
by_id = {r["requirement_id"]: r for r in requirements}
for profile in profiles:
    cid = profile["competitor_id"]
    original = observed[cid]
    item = sources[original["evidence_id"]]
    assert profile["retrieved_utc"] == item["retrieved_at_executor_utc"]
    assert profile["url"] == item["url"]
    assert profile["observation"] == original["primary_observation"]
    assert profile["limits"] == original["scope"]
    assert profile["requirement_id"] == design[cid]["requirement_id"]
    related = by_id[profile["requirement_id"]]
    assert (
        profile["target_platform"] == related["platform"] and profile["stage"] == related["stage"]
    )
    content = (root / "docs/research/competitors" / f"{cid}.md").read_text()
    assert profile["observation"] in content and profile["requirement_id"] in content
for area in benchmark:
    assert area["original_mapping"] in ids
    assert not area["evidence_id"] or area["evidence_id"] in sources
    assert area["observation"]
assert next(r for r in benchmark if r["area"] == "28")["independent_status"] == "unverified"
for component in read("docs/architecture/component-matrix.csv"):
    assert component["requirement_id"] in ids
    assert all(
        1 <= int(component[k]) <= 5
        for k in ("license", "fit", "security", "maintainability", "portability", "cost")
    )
print(f"Matched all 69 source profiles to {len(sources)} retrieval records and the stage tracker.")

check()
