"""Validate the saved benchmark and a deliberately wrong total."""

import importlib.util
import json
from pathlib import Path

import pytest

source = Path(__file__).resolve().parents[1] / "experiments/component-spikes/score_ocr.py"
spec = importlib.util.spec_from_file_location("score_ocr", source)
scores = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scores)


def test_ocr_metrics_separate_errors_and_abstentions():
    report = json.loads(scores.observations.read_text())
    assert scores.render(report) == scores.observations.with_name("ocr-scores.md").read_text()
    assert (
        len(
            {
                sample["image_sha256"]
                for group in report["languages"].values()
                for sample in group["cases"]
            }
        )
        == report["unique_images"]
        == 12
    )
    assert {name.split("+")[0] for name in report["languages"]} == {"eng", "hin", "tel", "tam"}
    sample = report["languages"]["eng"]["cases"][0]
    data = {
        "cases": [
            {**sample, "latency_ms": 100, "last_token_confidence": 1},
            {
                **sample,
                "latency_ms": 200,
                "last_token_confidence": 1,
                "recognized": sample["recognized"].replace("Total 21.00", "Total 91.00"),
                "total_exact": False,
            },
            {
                **sample,
                "latency_ms": 300,
                "last_token_confidence": None,
                "recognized": "",
                "total_exact": False,
                "date_exact": False,
                "line_exact": False,
            },
        ]
    }
    assert scores.score(data)[2:] == (1, 1)
    result = scores.metrics(data)
    assert result["p50"] == 200 and result["p95"] == 300
    assert result["reconciled"] == 1 and result["failures"] == 2
    assert result["f1"] == pytest.approx(0.8) and result["ece_proxy"] == 0.5
    assert result["precision"] == 1 and result["recall"] == pytest.approx(2 / 3)
