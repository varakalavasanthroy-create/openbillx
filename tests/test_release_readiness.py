import importlib.util
from pathlib import Path

import pytest

path = Path(__file__).resolve().parents[1] / "scripts/release_readiness.py"
spec = importlib.util.spec_from_file_location("release_readiness", path)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def test_release_evidence_is_required_for_every_stage(tmp_path, monkeypatch):
    assert len(release.check_licenses()) > 0
    monkeypatch.setattr(release, "ROOT", tmp_path)
    statuses = {
        str(i): {"status": "approved", "reviewer": "test", "path": "outside", "sha256": "a" * 64}
        for i in range(1, 15)
    }
    rows = [{"stage": str(i), "requirement_id": str(i), "status": "tested"} for i in range(1, 15)]
    assert len(release.blockers(rows, statuses)) == 14
    evidence = tmp_path / "docs/release/evidence"
    evidence.mkdir(parents=True)
    proof = evidence / "fixture.txt"
    proof.write_bytes(b"synthetic evidence")
    statuses["1"].update(
        path=str(proof.relative_to(tmp_path)),
        sha256=release.hashlib.sha256(proof.read_bytes()).hexdigest(),
    )
    assert len(release.blockers(rows, statuses)) == 13
    rows[0]["status"] = "in_progress"
    assert release.blockers(rows, statuses)[0]["open"] == ["1"]
    rows[0]["status"] = "tested"
    proof.write_text("changed")
    assert len(release.blockers(rows, statuses)) == 14
    with pytest.raises(ValueError):
        release.blockers(rows[1:], statuses)
    del statuses["1"]
    with pytest.raises(ValueError):
        release.blockers(rows, statuses)
