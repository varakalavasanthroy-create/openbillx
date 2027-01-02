"""Keep the independent GitHub observations traceable to the original research rows."""

import csv
import re
from datetime import date
from pathlib import Path

RESEARCH = Path(__file__).resolve().parents[1] / "docs/research"


def records(name):
    with (RESEARCH / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def test_component_observations_are_complete_and_commit_bound():
    sources = records("components.csv")
    observations = records("upstream-observations.csv")
    assert len(sources) == len(observations) == 105
    assert len({o["source_id"] for o in observations}) == len(sources)
    for source, obs in zip(sources, observations, strict=True):
        assert (obs["source_id"], obs["source_url"]) == (source["source_id"], source["urls"])
        assert obs["review"] == "pending"
        date.fromisoformat(obs["observed_utc"])
        if obs["status"] != "commit_observed":
            assert obs["status"] in {"head_unconfirmed", "outside_github", "lookup_incomplete"}
            assert not any(obs[k] for k in (
                "commit_url", "commit_date", "license_path", "license_url", "git_blob_sha"
            ))
            continue
        repo, sha = obs["commit_url"].split("/commit/")
        assert re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+", repo)
        assert re.fullmatch("[0-9a-f]{40}", sha)
        if obs["commit_date"]:
            date.fromisoformat(obs["commit_date"])
        if obs["license_path"]:
            path = obs["license_path"]
            assert re.fullmatch(r"[A-Za-z0-9._-]+", path) and ".." not in path
            assert obs["license_url"] == f"{repo}/blob/{sha}/{path}"
            assert re.fullmatch("[0-9a-f]{40}", obs["git_blob_sha"])
        else:
            assert not obs["license_url"] and not obs["git_blob_sha"]
