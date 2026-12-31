import json

import pytest

from engine import build_next, state


def setup(tmp_path, cur):
    p = tmp_path / "state.json"; s = state.load(p); s["current"] = cur; state.save(s, p); return p


def test_ready_only_when_approved(tmp_path):
    assert build_next.ready(setup(tmp_path, None)) is None
    assert build_next.ready(setup(tmp_path, {"slug": "a", "status": "proposed", "notes": []})) is None
    assert build_next.ready(setup(tmp_path, {"slug": "a", "status": "approved", "notes": []}))["slug"] == "a"


def test_start_sets_building_and_a_rerun_keeps_the_same_slug(tmp_path):
    p = setup(tmp_path, {"slug": "a", "status": "approved", "notes": []})
    first = build_next.start(p)
    assert first["slug"] == "a" and state.load(p)["current"]["status"] == "building"
    again = build_next.start(p)  # a failed build is repaired by re-running, never a second product
    assert again["slug"] == "a"


def test_refuses_when_nothing_approved(tmp_path):
    with pytest.raises(build_next.NothingApproved):
        build_next.start(setup(tmp_path, {"slug": "a", "status": "proposed", "notes": []}))


def test_finish_marks_draft_and_moves_to_done(tmp_path):
    p = setup(tmp_path, {"slug": "a", "status": "building", "notes": []})
    build_next.finish("a", p)
    s = state.load(p)
    assert s["current"] is None and s["done"] == ["a"]


def test_playbook_names_every_gate():
    text = build_next.PLAYBOOK.read_text()
    for must in ("factory new", "factory contract", "factory build", "factory release", "sheets_matrix", "excel_check", "excel_typing",
                 "factory audit", "factory publish", "never run `factory approve`"):
        assert must in text, must
