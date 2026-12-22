"""Derive traceable source indexes from the preserved report without promoting claims."""

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = ROOT / "docs/research"


def rows(name):
    with (RESEARCH / name).open() as file:
        return list(csv.DictReader(file))


def write(name, header, data):
    with (RESEARCH / name).open("w") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(header.split())
        writer.writerows(data)


def generate():
    report = next((RESEARCH / "input").glob("Open_Source*.md")).read_text().splitlines()
    records = []
    section = ""
    table = False
    for i, line in enumerate(report, 1):
        if line.startswith("#"):
            section = line.lstrip("# ")
            records.append((i, "heading", section, ""))
        if line.startswith("|") and not table:
            records.append((i, "table", section, line))
        table = line.startswith("|")
        for url in dict.fromkeys(re.findall(r"https?://[^\s)\]>`|]+", line)):
            records.append((i, "url", section, url))
    write("source-index.csv", "source_line kind section value", records)

    capabilities = """S03-004 S14-004 S12-006 S03-003 S06-001 S06-006 WAL-001
    RECEIPT-001 S05-007 S05-008 S07-004 S07-001 CRM-001 S07-006 S07-006
    MKT-001 S07-002 S07-005 WAL-002 WAL-001 PAY-001 INT-001 SEC-009 AI-002
    S06-006 S14-004 S06-002 S09-009 SEC-002""".split()
    benchmark = []
    for i, line in enumerate(report, 1):
        if 33 < i < 69 and re.match(r"^\| \d+ ", line):
            num, name, status = [cell.strip(" *") for cell in line.split("|")[1:4]]
            req = capabilities[int(num) - 1]
            benchmark.append(
                (
                    i,
                    int(num),
                    name,
                    status,
                    "unverified" if num == "28" else "report_only",
                    "REQ-" + req,
                    "web;API"
                    if num in {"2", "4", "26", "27"}
                    else "Android;iOS"
                    if num == "28"
                    else "web;API;Android;iOS",
                )
            )
    write(
        "benchmark.csv",
        "source_line area name reported_status independent_status requirement_id targets",
        benchmark,
    )

    tools = []
    for group in rows("analysis-tools.csv"):
        for match in re.findall(
            r"(?:^|, )\*\*(.+?)\*\*", group["source_row"].split("|")[2].strip()
        ):
            if match.startswith("Archived "):
                continue
            name = re.sub(r"\[(.*?)\]\(.*?\)", r"\1", match)
            tools.append((group["source_id"], name, "unverified"))
    write("analysis-candidates.csv", "source_id candidate review", tools)

    # Each item refers to the relevant design decision, never a claim of product equivalence.
    mapping = """RECEIPT-001 RECEIPT-001 S05-006 RECEIPT-001 S05-006 WAL-001 WAL-001
    S05-009 S05-008 CRM-001 S05-006 S12-009 S05-006 POS-001 INT-001 INV-003
    INV-004 S12-006 PAY-001 PAY-001 S12-006 POS-001 POS-001 GST-001 S10-011
    ACC-001 S05-009 S11-008 S12-006 INV-003 S12-006 S05-009 S11-009 S12-006
    S07-007 PAY-001 S07-006 MKT-001 MKT-001 S07-004 S07-004 S07-002 S07-002
    S07-002 S07-005 S07-005 AI-001 AI-001 AI-001 ACC-001 S11-008 S11-008
    ACC-002 WAL-001 S12-008 WAL-002 WAL-001 S08-001 WAL-001 S11-008 S11-008
    S11-008 S11-008 ACC-001 S11-008 BILL-001 ACC-001 INV-001 SEC-005""".split()
    sources = {r["competitor_id"]: r for r in rows("verification-recovery.csv")}
    matrix = []
    for c, key in zip(rows("competitors.csv"), mapping, strict=True):
        cid = c["competitor_id"]
        obs = sources[cid]
        relation = (
            "parity" if cid == "B000" else "lesson" if cid in ("C002", "C006", "C068") else "adopt"
        )
        matrix.append(
            (
                cid,
                c["name"],
                c["source_line"],
                obs["evidence_id"],
                obs["classification"],
                relation,
                "REQ-" + key,
            )
        )
    write(
        "dispositions.csv",
        "competitor_id name source_line evidence_id classification relationship requirement_id",
        matrix,
    )


if __name__ == "__main__":
    generate()
