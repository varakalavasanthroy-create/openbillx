import csv
from pathlib import Path


def data(name):
    with (Path(__file__).resolve().parents[1] / "docs" / "requirements" / name).open() as file:
        return list(csv.DictReader(file))


def test_priority_market_and_requirement_delta():
    items = data("delta.csv")
    req = {r["requirement_id"]: r for r in data("review-matrix.csv")}
    sources = {r["source"] for r in items}
    assert len(sources) == len(items)
    assert sources == {f"C{i:03}" for i in range(1, 69)} | {
        f"B000-{i:02}" for i in range(1, 30)
    } | {f"GAP-{i:03}" for i in range(1, 16)} | {
        k for k, r in req.items() if r["status"] != "tested"
    }
    for row in items:
        assert all(
            row[k].strip()
            for k in (
                "feature",
                "scope",
                "platform",
                "dependency_stages",
                "priority",
                "evidence_limit",
                "next_check",
                "review_owner",
            )
        )
        assert row["live_verified"] == "no"
        assert req[row["requirement_id"]]["test_ids"] == row["evidence"]
        assert req[row["review_requirement"]]["owner"] == row["review_owner"]
        if row["source"].startswith("GAP-"):
            assert row["review_requirement"].startswith("REQ-S")
