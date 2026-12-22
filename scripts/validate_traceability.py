"""Validate research coverage, requirement references and passing test evidence."""

import csv
from pathlib import Path

from defusedxml import ElementTree as ET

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
requirements = read("docs/requirements/traceability.csv")
ids = {row["requirement_id"] for row in requirements}
assert len(ids) == len(requirements)
passed = set()
for file in (root / "docs/quality").glob("*tests.xml"):
    for case in ET.parse(file).iter("testcase"):
        if (
            case.find("failure") is None
            and case.find("error") is None
            and case.find("skipped") is None
        ):
            passed.add(case.attrib["name"])
for row in requirements:
    assert 1 <= int(row["stage"]) <= 14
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
    if row["status"] == "tested":
        assert row["implementation_paths"] and row["test_ids"]
        for path in row["implementation_paths"].split(";"):
            assert (root / path).exists(), path
        for test in row["test_ids"].split(";"):
            assert test in passed, f"Missing passing test evidence for {test}"
gaps = read("docs/requirements/gap-matrix.csv")
assert len(gaps) == 15 and len({row["gap_id"] for row in gaps}) == 15
assert {row["priority"] for row in gaps} == {"P0", "P1", "P2", "P3"}
for row in gaps:
    assert 1 <= int(row["owner_stage"]) <= 14 and row["acceptance"]
for row in read("docs/research/evidence.csv"):
    assert row["requirement_id"] in ids
    assert row["url"].startswith("https://")
print(
    f"Validated 68 competitors, B000, 15 priorities, {len(requirements)} requirements and {len(passed)} passing test names."
)
