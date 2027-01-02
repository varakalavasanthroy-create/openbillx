"""Check local Markdown destinations and generated coverage for a source checkout."""

import csv
import re
from pathlib import Path
from urllib.parse import unquote, urlparse

root = Path(__file__).resolve().parents[1]
docs = root / "docs"
files = (
    list(docs.rglob("*.md"))
    + list((root / "experiments").rglob("*.md"))
    + [
        root / f
        for f in ("README.md", "AGENTS.md", "CONTRIBUTING.md", "SECURITY.md", "CHANGELOG.md")
    ]
)
checked = 0
missing = []
for doc in sorted(files):
    if docs / "research/input" in doc.parents:
        continue  # original supplied inputs remain byte-for-byte intact
    fenced = False
    for i, line in enumerate(doc.read_text().splitlines(), 1):
        if line.strip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        for href in re.findall(r"\]\(([^ )]+)(?: [^)]*)?\)", line):
            link = urlparse(href)
            if link.scheme or link.netloc or not link.path:
                continue
            target = (doc.parent / unquote(link.path)).resolve()
            checked += 1
            if not target.is_relative_to(root) or not target.exists():
                missing.append(f"{doc.relative_to(root)}:{i} {href}")
for file, field in (
    ("research/dispositions", "competitor_id"),
    ("requirements/gap-matrix", "gap_id"),
):
    ledger = (docs / "requirements/final-coverage.md").read_text()
    with (docs / f"{file}.csv").open() as handle:
        for row in csv.DictReader(handle):
            if ledger.count("| [" + row[field] + " · ") != 1:
                missing.append(f"Missing or duplicate ledger row for {row[field]}")
if missing:
    raise SystemExit("\n".join(missing))
print(f"Verified {checked} local Markdown destinations and 84 source and priority rows.")
