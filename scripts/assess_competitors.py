"""Extract a structured, source-aware assessment for each numbered competitor."""

import csv
import re
from pathlib import Path

RESEARCH = Path(__file__).resolve().parents[1] / "docs" / "research"


def records(name):
    with (RESEARCH / (name + ".csv")).open(newline="") as stream:
        return {r["competitor_id"]: r for r in csv.DictReader(stream)}


def assessments():
    products = records("competitors")
    profiles = records("profiles")
    disposition = records("dispositions")
    if (
        not set(products)
        == set(profiles)
        == set(disposition)
        == {"B000", *(f"C{i:03d}" for i in range(1, 69))}
    ):
        raise ValueError("Reconcile source identities before refreshing the assessment")
    for key in sorted(set(products) - {"B000"}):
        product, item = products[key], profiles[key]
        observation = item["observation"]
        platforms = [
            platform
            for platform, pattern in (
                ("Android", r"\bAndroid\b|Google Play"),
                ("iOS", r"\biOS\b|\biPhone\b"),
                ("Browser", r"\bbrowser\b|\bweb app\b"),
                ("Windows", r"\bWindows\b"),
                ("Linux", r"\bLinux\b"),
                ("macOS", r"\bmacOS\b"),
            )
            if re.search(pattern, observation, re.I)
        ]
        yield dict(
            competitor_id=key,
            name=item["name"],
            category=product["category"],
            source_line=product["source_line"],
            report_features=item["report_focus"],
            report_differentiator=item["report_focus"].partition(";")[0],
            report_market=item["report_market"],
            report_api=item["report_api"],
            report_pricing=item["report_pricing"],
            report_license=item["report_license"],
            platform_mentions=";".join(platforms) or "Unverified",
            observation=observation,
            observed_utc=item["retrieved_utc"],
            url=item["url"],
            classification=disposition[key]["classification"],
            limitations=item["limits"],
            user_feedback="No independently attributed customer complaint in this assessment",
            response=item["relationship"],
            candidate_gap=item["requirement_id"],
            target_platform=item["target_platform"],
        )


if __name__ == "__main__":
    rows = list(assessments())
    with (RESEARCH / "assessments.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
