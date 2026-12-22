"""Derive traceable source indexes from the preserved report without promoting claims."""

import csv
import json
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
    components = rows("../architecture/component-matrix.csv")
    weights = {
        "license": 25,
        "fit": 25,
        "security": 20,
        "maintainability": 15,
        "portability": 10,
        "cost": 5,
    }
    for component in components:
        total = sum(int(component[key]) * weight for key, weight in weights.items())
        component["weighted_score"] = f"{total // 100}.{total % 100:02}"
    write(
        "../architecture/component-matrix.csv",
        " ".join(components[0]),
        [r.values() for r in components],
    )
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
    recovered = json.loads((RESEARCH / "verification-recovery-sources.json").read_text())
    observations = {o["area_number"]: o for o in recovered["benchmark_capabilities"]}
    sources_by_id = {o["source_id"]: o for o in recovered["sources"]}
    benchmark = []
    for i, line in enumerate(report, 1):
        if 33 < i < 69 and re.match(r"^\| \d+ ", line):
            num, name, status = [cell.strip(" *") for cell in line.split("|")[1:4]]
            req = capabilities[int(num) - 1]
            observation = observations[int(num)]
            assert observation["area"] == name
            benchmark.append(
                (
                    i,
                    int(num),
                    name,
                    status,
                    "unverified" if num == "28" else observation["verification"],
                    observation["source_id"] or "",
                    observation["observed_scope"],
                    observation["related_openbillx_requirement"],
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
        "source_line area name reported_status independent_status evidence_id observation original_mapping requirement_id targets",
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
    design_targets = {
        "S05-006": "Protect private receipt links with expiry and revocation.",
        "S05-009": "Route proposed buyer tax corrections through merchant review.",
        "S05-008": "Check receipt delivery consent independently of marketing permission.",
        "S12-009": "Require signing and revocation support before issuing mobile wallet passes.",
        "S12-006": "Keep specialized stock and service rules within the shared accounting boundary.",
        "S10-011": "Validate translated screens and receipts with native speakers and printers.",
        "S11-008": "Require a documented connector contract before exchanging ERP data.",
        "S11-009": "Scope and rotate integrator credentials independently of personal logins.",
        "S07-007": "Review liability and eligibility before issuing store credits or referral awards.",
        "S07-006": "Record earning and reversal of loyalty points in an auditable ledger.",
        "S07-004": "Exercise consent and provider errors locally before enabling a delivery channel.",
        "S07-002": "Evaluate audience membership from scoped purchase history on a defined date.",
        "S07-005": "Restrict conversations and assignment history to authorized staff.",
        "S12-008": "Label paid placements and require separate consent before measuring them.",
        "S08-001": "Keep personal receipt data under the consumer's control across stores.",
    }
    sources = {r["competitor_id"]: r for r in rows("verification-recovery.csv")}
    matrix = []
    requirements = {r["requirement_id"]: r for r in rows("../requirements/traceability.csv")}
    profiles = []
    for c, key in zip(rows("competitors.csv"), mapping, strict=True):
        cid = c["competitor_id"]
        if cid in {"C017", "C020", "C028", "C033"}:
            key = "VERT-001"
        elif cid == "C011":
            key = "BILL-001"
        obs = sources[cid]
        relation = (
            "parity" if cid == "B000" else "lesson" if cid in ("C002", "C006", "C068") else "adopt"
        )
        evidence = sources_by_id[obs["evidence_id"]]
        requirement = requirements["REQ-" + key]
        if cid == "B000":
            market = lifecycle = price = license_note = api = "See benchmark.csv"
            focus = "Benchmark only"
        else:
            # The last report table moves the category before price and drops strengths.
            cells = [cell.strip() for cell in c["source_row"].strip("|").split("|")]
            market, lifecycle = cells[2:4]
            if c["category"] == "engagement_expenses_erp":
                focus, price, license_note, api = cells[4:]
            else:
                price, license_note, api, focus = cells[4:]
        profiles.append(
            (
                cid,
                c["name"],
                market,
                lifecycle,
                price,
                license_note,
                api,
                focus,
                obs["evidence_id"],
                evidence["retrieved_at_executor_utc"],
                evidence["url"],
                obs["primary_observation"],
                obs["scope"],
                relation,
                requirement["requirement_id"],
                requirement["platform"],
                requirement["stage"],
            )
        )
        doc = RESEARCH / "competitors" / (cid + ".md")
        marker = "## Observation and design response"
        intro = doc.read_text().split(marker)[0].rstrip()
        task = design_targets.get(key, requirement["requirement"].removesuffix(".") + ".")
        if relation == "lesson":
            task = (
                "Review continuity risk and keep the following OpenBillX requirement independent of this vendor. "
                + task
            )
        doc.write_text(
            f"{intro}\n\n{marker}\n\n"
            f"**{obs['classification'].replace('_', ' ')} · {evidence['retrieved_at_executor_utc'][:10]} · "
            f"[{obs['evidence_id']}](../verification-recovery-sources.json)**\n\n"
            f"{obs['primary_observation']}\n\n{obs['scope']}\n\n"
            f"**OpenBillX · {relation} · [{requirement['requirement_id']}](../../requirements/traceability.csv)**\n\n"
            f"{task} See the [stage handoff](../../implementation/handoffs/stage-{int(requirement['stage']):02d}.md) for implementation limits.\n"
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
        "profiles.csv",
        "competitor_id name report_market report_lifecycle report_pricing report_license report_api report_focus evidence_id retrieved_utc url observation limits relationship requirement_id target_platform stage",
        profiles,
    )
    write(
        "dispositions.csv",
        "competitor_id name source_line evidence_id classification relationship requirement_id",
        matrix,
    )


if __name__ == "__main__":
    generate()
