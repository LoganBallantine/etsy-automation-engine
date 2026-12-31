import json

from factory import build as F
from factory import verify


def test_build_stops_on_gate_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(verify, "gate", lambda *a, **k: verify.GateResult(False, ["forced failure"]))
    res = F.build("paycheck-budget-simple", "stone", out_root=tmp_path, assets=False)
    assert res["status"] == "failed" and not (tmp_path / "paycheck-budget-simple" / "images").exists()


def test_manifest_draft_status(tmp_path):
    res = F.build("paycheck-budget-simple", "stone", out_root=tmp_path, assets=False)
    m = json.loads((tmp_path / "paycheck-budget-simple" / "manifest.json").read_text())
    assert res["status"] == m["status"] == "draft" and m["gate"]["fixture"]["ok"] and m["gate"]["blank"]["ok"]
    assert (tmp_path / "paycheck-budget-simple" / "paycheck-budget-simple.xlsx").exists()
