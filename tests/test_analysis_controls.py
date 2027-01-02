"""Check the captured outcomes of the isolated tool comparisons."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_analysis_positive_and_negative_controls():
    def result(case):
        return json.loads((ROOT / f"docs/quality/analysis-{case}.json").read_text())

    browser = result("browser")
    assert browser["network_requests"] == 0
    bad, good = browser["checks"]
    assert not bad["label"] and bad["violations"] == ["button-name"]
    assert good["label"] and good["violations"] == [] and good["keyboard_exercised"]
    source = result("source")
    assert source["functions"] == ["total"] and source["parse_error_on_malformed_control"]
    binary = result("bytecode")
    assert binary["target"] == "generated fixture.Label only"
    assert binary["button_literal"] and binary["count_signature"]
    assert binary["comment_in_output"] is False
    comparison = (ROOT / "docs/architecture/analysis-fixtures.md").read_text()
    for tool in ("Playwright", "axe-core", "Lighthouse", "Tree-sitter", "Repomix", "JADX", "MobSF"):
        assert tool in comparison
